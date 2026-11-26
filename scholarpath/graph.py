"""The ScholarPath workflow as an explicit LangGraph graph.

    guard_input -> rewrite_question -> route -> [update_profile] -> shortlist | doc_answer | draft_email | other_reply
    draft_email -> approval (interrupt) -> send_email | reject_reply          every branch ends in finalize

Plain Python does the facts and the arithmetic; the model only routes, rewrites, extracts and drafts.
"""
from __future__ import annotations

import sqlite3
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Literal, Optional, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.errors import GraphInterrupt
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field, field_validator

from scholarpath.config import RAG_MIN_SCORE
from scholarpath.guard import find_promises, looks_like_injection, redact
from scholarpath.llm import ask_json
from scholarpath.memory import MemoryStore
from scholarpath.profile_extract import extract_profile
from scholarpath.prompts import (EMAIL_SYSTEM, EMAIL_VERSION, REWRITE_SYSTEM, REWRITE_VERSION, ROUTE_SYSTEM,
                                 ROUTE_VERSION, CONVERSATION_SYSTEM, CONVERSATION_VERSION)
from scholarpath.rag.answer import NOT_IN_DOCS, answer_from_docs
from scholarpath.records import CostTable
from scholarpath.routing import looks_like_scholarship_question, is_mixed_programme_funding_request
from scholarpath.schemas import Country, Programme, Scholarship, StudentProfile
from scholarpath.tools.shortlist import (build_shortlist, render_shortlist, find_named_programmes, render_comparison, render_cost_report, render_priority, render_scholarship_assessment, render_scholarship_comparison, render_best_low_cost, _annual_cost_range)
from scholarpath.tools.database_audit import render_german_fee_audit

MAX_MODEL_CALLS = 12     # per student message: a runaway loop or a very long chain stops here
HISTORY_TURNS = 6


# ---- what the model decides (small forms; Python validates them) -------------------------------------------------
class RouteDecision(BaseModel):
    intent: Literal["shortlist", "document_question", "scholarship_question", "contact_programme", "profile_update_only", "other"]
    has_profile_facts: bool
    programme_id: Optional[str] = None
    country: Optional[Country] = None


class StandaloneQuestion(BaseModel):
    question: str


class ConversationReply(BaseModel):
    reply: str = Field(min_length=1, max_length=500)


class EmailDraft(BaseModel):
    subject: str
    body: str

    @field_validator("subject", "body")
    @classmethod
    def _no_promises(cls, v):
        found = find_promises(v)
        if found:
            raise ValueError(f"the email must not promise an outcome (found: {', '.join(found)})")
        return v

    @field_validator("body")
    @classmethod
    def _short(cls, v):
        if not 20 <= len(v) <= 1800:
            raise ValueError("the email body must be between 20 and 1800 characters")
        return v


# ---- state and dependencies ---------------------------------------------------------------------------------------
class State(TypedDict, total=False):
    user_text: str
    clean_text: str
    standalone: str
    history: list            # [[student, assistant], ...] the last few turns (kept between messages)
    profile_data: dict       # everything known about the student, even while incomplete (kept)
    profile: Optional[dict]  # the complete StudentProfile, once the CGPA is known (kept)
    needs: list
    intent: str
    update_needed: bool
    programme_id: Optional[str]
    country: Optional[str]
    email: Optional[dict]
    decision: Optional[dict]
    reply: str
    warnings: list
    calls: int
    stop: bool
    path: list


@dataclass
class Deps:
    model: Any
    index: Any                      # DocIndex or None (document questions then say the index is missing)
    store: MemoryStore
    programmes: list[Programme]
    scholarships: list[Scholarship]
    costs: CostTable
    outbox_dir: Path = Path("outbox")
    today: date = field(default_factory=date.today)
    max_calls: int = MAX_MODEL_CALLS
    min_score: float = RAG_MIN_SCORE          # retrieval floor for document questions


def label(p: Programme) -> str:
    return f"{p.university}: {p.name}"


def _is_priority_only_request(text: str) -> bool:
    """Use the compact ranking view only when the student asks for ranking alone.

    A detailed recommendation request may say "prioritize", but must still receive
    the requested admission, fee, living-cost, deadline and source fields.
    """
    q = (text or "").lower()
    detail_markers = (
        "admission requirements", "tuition fees", "semester contribution",
        "living costs", "application deadline", "official university source",
        "for each option", "for each programme", "for each program",
    )
    if any(marker in q for marker in detail_markers):
        return False
    return any(marker in q for marker in ("prioritize", "prioritise", "priority", "rank", "which 3", "top 3"))


def _is_database_fee_audit_request(text: str) -> bool:
    """Recognise exhaustive catalogue fee audits; these must bypass profile ranking."""
    q = re.sub(r"\\s+", " ", (text or "").lower())
    audit_terms = (
        "compare the fee information", "fee information for every german programme",
        "every german programme currently stored", "all german programmes in the database",
        "every german programme in the database", "database fee audit", "audit all german programmes",
        "all german programmes currently stored",
    )
    exhaustive = any(term in q for term in audit_terms) or (
        ("every" in q or "all" in q) and "german" in q and "programme" in q
        and any(word in q for word in ("fee", "tuition", "semester contribution"))
        and any(word in q for word in ("database", "catalogue", "catalog", "stored"))
    )
    return exhaustive


def _uid(config: RunnableConfig) -> str:
    """Conversation-scoped memory key (keeps separate chat threads isolated)."""
    return (config or {}).get("configurable", {}).get("user_id", "student:v2:main")


def _student_uid(config: RunnableConfig) -> str:
    """Stable student identity used only as a cross-thread long-term profile fallback."""
    configurable = (config or {}).get("configurable", {})
    return configurable.get("student_id", "student")


def _step(state: State, name: str, **updates) -> dict:
    return {"path": [*state.get("path", []), name], **updates}


def _is_affirmative_email_followup(text: str, history: list) -> bool:
    """Treat a short yes/prepare reply as consent to draft when the prior assistant offered it."""
    value = re.sub(r"[^a-z\s]", " ", (text or "").lower())
    value = " ".join(value.split())
    affirmative = bool(re.fullmatch(r"(yes|yeah|yep|sure|okay|ok|please|go ahead|do it|prepare|prepare it|yes please|yes prepare|yes prepare it|yes please prepare|yes please prepare it|please prepare|please prepare it|yes draft|yes please draft|please draft)( email| the email)?", value))
    if not affirmative:
        return False
    previous_assistant = " ".join(str(a) for _, a in (history or [])[-3:]).lower()
    return any(phrase in previous_assistant for phrase in (
        "draft a short email", "prepare an email", "draft an email", "would you like me to prepare",
        "would you like me to draft", "email to the admissions", "write to the admissions",
    ))


def _programme_from_history(history: list, programmes: list[Programme]) -> Optional[str]:
    """Resolve the programme referred to in an email follow-up from recent chat context."""
    context = " ".join(str(part) for pair in (history or [])[-4:] for part in pair).lower()
    aliases = {
        "DE-TUI-CSP": ("tu ilmenau", "technische universitat ilmenau", "communications and signal processing"),
    }
    matches = []
    for p in programmes:
        terms = [p.name.lower(), p.university.lower(), *aliases.get(p.id, ())]
        score = max((len(term) for term in terms if term and term in context), default=0)
        if score:
            matches.append((score, p.id))
    return max(matches)[1] if matches else None


def _email_request_from_history(history: list, latest_text: str) -> str:
    """Recover the student's original question when they accept an email-draft offer with a short yes."""
    if not _is_affirmative_email_followup(latest_text, history):
        return latest_text
    for user_text, assistant_text in reversed(history or []):
        user_value = str(user_text).strip()
        assistant_value = str(assistant_text).lower()
        if user_value and not _is_affirmative_email_followup(user_value, history):
            if any(phrase in assistant_value for phrase in (
                "draft a short email", "prepare an email", "draft an email",
                "would you like me to prepare", "would you like me to draft",
            )):
                return user_value
    return "Please ask the admissions team to confirm the programme's tuition fees and mandatory semester contribution."


def _has_explicit_profile_signal(text: str) -> bool:
    """Avoid calling an LLM profile extractor on a bare recommendation request."""
    q = (text or "").lower()
    patterns = (
        r"\b(cgpa|gpa)\b", r"\b(ielts|toefl|duolingo|pte|gre)\b",
        r"\b(bachelor|bsc|b\.s\.|undergraduate|graduate|graduated|degree)\b",
        r"\b(cse|computer science|computer engineering|eee|electrical engineering)\b",
        r"\b(budget|eur|€\s*\d|\d+\s*k)\b",
        r"\b(bangladeshi|nationality|citizen of)\b",
    )
    return any(re.search(pattern, q) for pattern in patterns)


def _facts(profile: Optional[dict]) -> list[str]:
    if not profile:
        return []
    p = StudentProfile(**profile)
    out = [f"{p.degree} in {p.field_of_study}, CGPA {p.cgpa} out of {p.cgpa_scale:g}"]
    if p.english:
        out.append("English: " + ", ".join(f"{t} {s:g}" for t, s in p.english.items()))
    if p.gre:
        out.append(f"GRE {p.gre}")
    if p.work_experience_years:
        out.append(f"{p.work_experience_years:g} years of work experience")
    if p.budget_eur_per_year is not None:
        out.append(f"Annual budget: EUR {p.budget_eur_per_year:g} (available budget, not tuition preference)")
    return out


NEED_TEXT = {"degree": "your current degree (for example BSc)", "field_of_study": "your Bachelor subject or major (for example CSE, EEE or Civil Engineering)", "cgpa": "your CGPA (for example 3.6 out of 4.0)", "cgpa_scale": "the scale of your CGPA (out of 4, 5 or 10?)"}




def _is_standalone_greeting(text: str) -> bool:
    """Recognise standalone English and Bangla-transliterated greetings."""
    value = (text or "").lower().strip()
    value = re.sub(r"['’]", "", value)
    value = re.sub(r"[^a-z\s]", " ", value)
    value = " ".join(value.split())

    greeting_phrases = {
        "hi", "hello", "hey", "hiya",
        "hi there", "hello there", "hey there",
        "assalamualaikum", "assalamu alaikum",
        "assalamualikum", "assalamu alikum",
        "assalamu alaikum wa rahmatullah",
        "salam", "salaam",
        "good morning", "good afternoon", "good evening",
        "how are you", "how are you doing",
        "how is it going", "whats up", "what is up",
    }

    bangla_smalltalk = {
        "kmn asen", "kemon asen", "kemon achen",
        "kmn acho", "kemon acho", "bhalo asen",
        "bhalo achen", "ki obostha",
    }

    words = set(value.split())

    # Accept one or more greeting phrases in the same message.
    if value in greeting_phrases or value in bangla_smalltalk:
        return True

    # Accept greeting + simple small talk, but not an actual study question.
    allowed_words = {
        "hi", "hello", "hey", "hiya", "there",
        "assalamualaikum", "assalamu", "alaikum",
        "assalamualikum", "alikum", "salam", "salaam",
        "good", "morning", "afternoon", "evening",
        "how", "are", "you", "doing", "is", "it", "going",
        "what", "whats", "up",
        "kmn", "kemon", "asen", "achen", "acho",
        "bhalo", "ki", "obostha",
    }

    return bool(words) and words.issubset(allowed_words)

def _greeting_reply(text: str) -> str:
    """Return a short reply matching the greeting's language and tone."""
    value = (text or "").lower().strip()
    value = re.sub(r"['’]", "", value)
    value = re.sub(r"[^a-z\s]", " ", value)
    value = " ".join(value.split())

    islamic_greetings = (
        "assalamualaikum", "assalamu alaikum", "assalamualikum",
        "assalamu alikum", "salam", "salaam",
    )
    if any(phrase in value for phrase in islamic_greetings):
        if any(word in value.split() for word in ("kmn", "kemon", "asen", "achen", "acho")):
            return "Wa alaikum assalam! Alhamdulillah, bhalo achi. Apni kemon achen?"
        return "Hi! Wa alaikum assalam! How can I help you with your MSc study-abroad plans?"

    if any(word in value.split() for word in ("kmn", "kemon", "asen", "achen", "acho", "bhalo")):
        return "Alhamdulillah, bhalo achi! Apni kemon achen?"

    if value in {"how are you", "how are you doing", "how is it going", "whats up", "what is up"}:
        return "Hi! I'm doing well, thank you! How can I help you with your MSc study-abroad plans?"

    if value in {"good morning", "good afternoon", "good evening"}:
        return f"Hi! {value.capitalize()}! How can I help you with your MSc study-abroad plans?"

    return "Hi! How can I help you with your MSc study-abroad plans?"



def build_graph(deps: Deps, checkpointer=None):
    model = deps.model
    known = {p.id: p for p in deps.programmes}

    def safe(fn):
        """A model or network failure becomes a polite message, never a crash. Interrupts must pass through."""
        def wrapper(state, config=None):
            try:
                return fn(state, config)
            except GraphInterrupt:
                raise
            except Exception as e:                                                   # noqa: BLE001
                return _step(state, fn.__name__ + " (failed)", stop=True,
                             reply=f"I could not finish that: the language model call failed ({type(e).__name__}). Please try again in a minute.")
        wrapper.__name__ = fn.__name__
        return wrapper

    def over_budget(state) -> bool:
        return state.get("calls", 0) >= deps.max_calls

    LIMIT_REPLY = "I reached my limit of model calls for one message. Please ask again, more simply."

    # ---- nodes ---------------------------------------------------------------------------------------------------
    def guard_input(state: State, config: RunnableConfig = None):
        clean, found = redact(state["user_text"])
        out = {"clean_text": clean, "standalone": clean, "path": ["guard_input"], "calls": 0, "reply": "",
               "email": None, "decision": None, "warnings": [], "stop": False, "needs": [], "intent": "",
               "update_needed": False, "programme_id": None, "country": None}
        if found:
            out["warnings"] = [f"I removed your {', '.join(found)} from the message before using it. "
                               "Please do not share ID or contact details here."]
        if looks_like_injection(clean):
            out.update(stop=True, reply="I can only help with MSc study-abroad questions, and I cannot change how I work.")
            out["path"].append("injection refused")
        elif _is_standalone_greeting(clean):
            out.update(stop=True, reply=_greeting_reply(clean))
            out["path"].append("greeting")
        return out

    @safe
    def rewrite_question(state: State, config=None):
        if _is_database_fee_audit_request(state.get("clean_text", "")):
            return _step(state, "rewrite_question (database audit; no rewrite)", standalone=state.get("clean_text", ""))
        history = state.get("history") or []
        if _is_affirmative_email_followup(state.get("clean_text", ""), history):
            return _step(state, "rewrite_question (email confirmation)",
                         standalone="Prepare the email draft for the programme and question discussed in the previous messages.")
        if not history:
            return _step(state, "rewrite_question (nothing to rewrite)")
        if over_budget(state):
            return _step(state, "rewrite_question", stop=True, reply=LIMIT_REPLY)
        turns = "\n".join(f"Student: {u}\nAssistant: {a[:300]}" for u, a in history[-3:])
        q, _ = ask_json(model, StandaloneQuestion,
                        [("system", REWRITE_SYSTEM), ("human", f"Earlier messages:\n{turns}\n\nLatest message: {state['clean_text']}")],
                        config={"tags": ["rewrite_question"], "metadata": {"prompt": "rewrite", "prompt_version": REWRITE_VERSION}})
        return _step(state, "rewrite_question", standalone=q.question, calls=state.get("calls", 0) + 1)

    @safe
    def route(state: State, config=None):
        if _is_database_fee_audit_request(state.get("clean_text", "")):
            return _step(state, "route -> database_audit (deterministic)", intent="database_audit",
                         programme_id=None, country="DE", update_needed=False)
        if _is_affirmative_email_followup(state.get("clean_text", ""), state.get("history") or []):
            pid = _programme_from_history(state.get("history") or [], deps.programmes)
            if not pid:
                return _step(state, "route -> contact_programme (programme needed)", intent="contact_programme",
                             programme_id=None, country=None, update_needed=False)
            return _step(state, "route -> contact_programme (affirmative follow-up)", intent="contact_programme",
                         programme_id=pid, country=known[pid].country, update_needed=False)
        if over_budget(state):
            return _step(state, "route", stop=True, reply=LIMIT_REPLY)
        listing = "\n".join(f"- {p.id}: {label(p)} ({p.country})" for p in deps.programmes)
        d, _ = ask_json(model, RouteDecision,
                        [("system", ROUTE_SYSTEM),
                         ("human", f"Known programmes:\n{listing}\n\nLatest message: {state['clean_text']}\n"
                                   f"Standalone version: {state['standalone']}")],
                        config={"tags": ["route"], "metadata": {"prompt": "route", "prompt_version": ROUTE_VERSION}})
        pid = d.programme_id if d.programme_id in known else None           # the model may only pick a real id
        q = state["standalone"].lower()
        priority_request = _is_priority_only_request(q)
        compare_request = "compare" in q or "comparison" in q or ("cheapest" in q and any(x in q for x in ("two", "2", "table")))
        cost_request = any(w in q for w in ("cost breakdown", "total cost", "application fees", "from application to enrolment", "blocked account"))
        scholarship_request = (looks_like_scholarship_question(state["standalone"]) or
                              looks_like_scholarship_question(state["clean_text"]))
        mixed_request = (is_mixed_programme_funding_request(state["standalone"]) or
                         is_mixed_programme_funding_request(state["clean_text"]))
        # Scholarship comparison takes precedence over generic compare; mixed requests answer both tasks.
        intent = ("shortlist" if mixed_request else
                  "scholarship_question" if scholarship_request else
                  "shortlist" if (priority_request or compare_request or cost_request) else d.intent)
        country = known[pid].country if pid else d.country
        update = d.has_profile_facts or intent in ("shortlist", "profile_update_only")
        return _step(state, f"route -> {intent}", intent=intent, programme_id=pid, country=country,
                     update_needed=update, calls=state.get("calls", 0) + 1)

    @safe
    def update_profile(state: State, config=None):
        uid = _uid(config)
        existing = state.get("profile_data")
        no_shared_profile = "[NO PROFILE SHARED FROM MY PROFILE IN THIS CHAT]" in (state.get("clean_text") or "")
        if no_shared_profile and not existing:
            # Do not silently reuse stale cross-chat profile data when the UI says none was shared.
            existing = None
        elif not existing:
            # Keep the existing opt-in long-term profile behaviour for ordinary CLI/chat sessions.
            saved = deps.store.load_profile(uid)
            if saved is None:
                saved = deps.store.load_profile(_student_uid(config))
            existing = saved.model_dump() if saved else None
        if over_budget(state):
            return _step(state, "update_profile", stop=True, reply=LIMIT_REPLY)
        if no_shared_profile and not _has_explicit_profile_signal(state.get("clean_text", "")):
            return _step(state, "update_profile (no profile facts supplied)", profile_data={}, profile=None,
                         needs=["degree", "field_of_study", "cgpa", "cgpa_scale"],
                         calls=state.get("calls", 0))
        r = extract_profile(model, state["clean_text"], existing)
        out = _step(state, "update_profile", profile_data=r.data, profile=r.profile.model_dump() if r.profile else None,
                    needs=r.needs, calls=state.get("calls", 0) + 1,
                    warnings=[*state.get("warnings", []), *r.warnings])
        return out

    def database_audit(state: State, config=None):
        return _step(state, "database_audit (all German catalogue records)",
                     reply=render_german_fee_audit(deps.programmes))

    def shortlist(state: State, config=None):
        uid = _uid(config)
        if not state.get("profile"):
            data = state.get("profile_data") or {}
            has_background = any(data.get(k) not in (None, "", [], {}) for k in
                                 ("nationality", "degree", "field_of_study", "cgpa", "english", "gre",
                                  "work_experience_years", "budget_eur_per_year", "countries", "fields"))
            if not has_background:
                message = ("Thanks for asking! I'd be happy to suggest suitable German MSc programmes. "
                           "I don't have your academic profile yet (academic background or profile details), so I don't want to guess your CGPA, IELTS score, or budget. "
                           "Please open **My Profile** in the sidebar, add your academic details, and choose **Send profile to chat**. "
                           "The key details I need are: **Current degree**, **Bachelor subject or major**, **CGPA and grading scale**, "
                           "**Nationality**, **English-test type and score** (IELTS/TOEFL, if available), and **annual budget**. "
                           "Once you share them, I'll recommend programmes that fit your background and explain the admission requirements, costs, and deadlines. "
                           "You can also type these details directly in this chat.")
            else:
                missing = [key for key in ("cgpa",) if data.get(key) is None]
                missing.extend(n for n in (state.get("needs") or []) if n not in missing)
                need = ", ".join(NEED_TEXT.get(n, n) for n in missing) or "the remaining academic details"
                message = (f"I have some of your background, but still need {need} to assess eligibility. "
                           "Please share the missing details. If available, also include your IELTS/English-test "
                           "score and its type.")
            return _step(state, "shortlist (need more facts)", reply=message)
        profile = StudentProfile(**state["profile"])
        q = " ".join([state.get("standalone") or "", state.get("clean_text") or ""]).lower()
        all_programmes = any(w in q for w in ("every programme", "every program", "all programmes", "all programs", "entire database",
                                                   "best one", "one university", "single best", "minimum living cost",
                                                   "lowest living cost", "cheapest"))
        s = build_shortlist(profile, deps.programmes, deps.scholarships, deps.costs, deps.today, top=len(deps.programmes) if all_programmes else 5)
        deps.store.put(uid, "last_shortlist", [i.programme.id for i in s.items])
        if is_mixed_programme_funding_request(q):
            programme_part = render_best_low_cost(s.items)
            scholarship_part = render_scholarship_assessment(profile, deps.scholarships)
            return _step(state, "shortlist (combined university and scholarship recommendation)",
                         reply=programme_part + "\n\n" + scholarship_part)
        if "compare" in q or "comparison" in q or ("cheapest" in q and any(x in q for x in ("two", "2", "table"))):
            generic_previous_shortlist = any(phrase in q for phrase in (
                "from the universities you recommended", "from the programmes you recommended",
                "among the universities you recommended", "among the programmes you recommended",
                "from your recommendations", "previously recommended"))
            named = [] if generic_previous_shortlist else find_named_programmes(q, deps.programmes)
            if named:
                return _step(state, "shortlist (named comparison)", reply=render_comparison(named, profile))
            if "cheapest" in q and any(x in q for x in ("two", "2", "table")):
                comparable = [it for it in s.items if _annual_cost_range(it.programme)[0] is not None]
                comparable.sort(key=lambda it: (_annual_cost_range(it.programme)[0], _annual_cost_range(it.programme)[1], it.programme.name))
                chosen = [it.programme for it in comparable[:2]]
                if len(chosen) == 2:
                    return _step(state, "shortlist (two lowest recorded-cost comparison)",
                                 reply=render_comparison(chosen, profile) + "\n\n**How ranked:** lowest recorded comparable cost subtotal in the current shortlist; excluded or unverified cost components may change the real total.")
                return _step(state, "shortlist (comparison needs comparable costs)",
                             reply="I cannot safely identify the cheapest two because fewer than two shortlisted programmes have comparable recorded cost subtotals. I can still compare named programmes if you tell me which two.")
        if any(w in q for w in ("cost breakdown", "total cost", "application fees", "from application to enrolment", "blocked account")):
            return _step(state, "shortlist (cost report)", reply=render_cost_report(deps.programmes if all_programmes else s.items, deps.costs))
        if any(w in q for w in ("best one", "one university", "single best", "minimum living cost", "lowest living cost", "cheapest")):
            return _step(state, "shortlist (single low-cost recommendation)", reply=render_best_low_cost(s.items))
        if _is_priority_only_request(q):
            return _step(state, "shortlist (priority ranking)", reply=render_priority(s.items, profile.budget_eur_per_year))
        return _step(state, "shortlist", reply=render_shortlist(s))

    @safe
    def doc_answer(state: State, config=None):
        if deps.index is None or deps.index.count() == 0:
            return _step(state, "doc_answer (no index)", reply="The document index is not built yet. Run Notebook 3, section 2, first.")
        if over_budget(state):
            return _step(state, "doc_answer", stop=True, reply=LIMIT_REPLY)
        pid, country = state.get("programme_id"), state.get("country")
        is_scholarship = state.get("intent") == "scholarship_question"
        if is_scholarship and state.get("profile"):
            profile = StudentProfile(**state["profile"])
            q = " ".join([state.get("standalone") or "", state.get("clean_text") or ""]).lower()
            if "compare" in q or "comparison" in q or "table" in q:
                return _step(state, "doc_answer (scholarship comparison table)",
                             reply=render_scholarship_comparison(profile, deps.scholarships))
            return _step(state, "doc_answer (profile-aware scholarship assessment)",
                         reply=render_scholarship_assessment(profile, deps.scholarships))
        # Funding sources are cross-country; a destination-country filter must not hide Erasmus.
        if not is_scholarship and not country and state.get("profile"):
            cs = StudentProfile(**state["profile"]).countries
            country = cs[0] if len(cs) == 1 else None
        context = label(known[pid]) if pid else ("scholarship and funding options" if is_scholarship else (f"country {country}" if country else None))
        a = answer_from_docs(model, deps.index, state["standalone"], country=None if is_scholarship else country,
                             programme_id=None if is_scholarship else pid,
                             doc_types=["scholarship"] if is_scholarship else None,
                             context=context, min_score=0.0 if is_scholarship else deps.min_score,
                             k=8 if is_scholarship else 6)
        if a.found:
            lines = [a.text.strip(), "", "**Sources:**"]
            seen_urls = set()
            for c in a.citations:
                if c.url and c.url not in seen_urls:
                    seen_urls.add(c.url)
                    lines.append(f"- [{c.title}]({c.url})")
        else:
            lines = [NOT_IN_DOCS] + [f"Check: {u}" for u in a.suggested_sources]
        return _step(state, "doc_answer", reply="\n".join(lines), calls=state.get("calls", 0) + 2)

    @safe
    def draft_email(state: State, config=None):
        pid = state.get("programme_id")
        if not pid:
            options = ", ".join(p.id for p in deps.programmes)
            return _step(state, "draft_email (which programme?)", stop=True,
                         reply=f"Which programme should I write to? I know: {options}.")
        p = known[pid]
        # Never create an email workflow without a verified official recipient.
        if not p.contact_email:
            return _step(state, "draft_email (no official coordinator email)", stop=True,
                         reply="There is no official coordinator email in the verified programme record. Please use the university's official contact page to confirm the address first.")
        if over_budget(state):
            return _step(state, "draft_email", stop=True, reply=LIMIT_REPLY)
        facts = _facts(state.get("profile"))
        email_request = _email_request_from_history(state.get("history") or [], state.get("clean_text", state["standalone"]))
        d, _ = ask_json(model, EmailDraft,
                        [("system", EMAIL_SYSTEM),
                         ("human", f"Programme: {label(p)}\nStudent facts: {'; '.join(facts) or 'none given'}\n"
                                   f"What the student wants to ask or say: {email_request}")],
                        config={"tags": ["draft_email"], "metadata": {"prompt": "email", "prompt_version": EMAIL_VERSION}})
        email = {"programme_id": pid, "to": p.contact_email, "subject": d.subject, "body": d.body, "facts": facts}
        return _step(state, "draft_email", email=email, calls=state.get("calls", 0) + 1)

    def approval(state: State, config=None):
        e = state["email"]
        decision = interrupt({"type": "approve_email", "to": e["to"], "subject": e["subject"], "body": e["body"],
                              "programme": label(known[e["programme_id"]]), "facts_used": e["facts"],
                              "options": ["approve", "edit", "reject"]})
        if isinstance(decision, str):
            decision = {"decision": decision}
        return _step(state, f"approval ({decision.get('decision')})", decision=decision)

    def send_email(state: State, config=None):
        uid, e, dec = _student_uid(config), state["email"], state["decision"]
        body = dec.get("body") if dec.get("decision") == "edit" and dec.get("body") else e["body"]
        promises = find_promises(body)
        if promises:
            return _step(state, "send_email (blocked)", reply=f"I did not send it: the text promises an outcome ({', '.join(promises)}). "
                                                              "Please remove that and approve again.")
        msg = EmailMessage()
        if e.get("to"):
            msg["To"] = e["to"]
        msg["Subject"], msg["Date"] = e["subject"], datetime.now().astimezone()
        msg["From"] = "student@example.invalid (demo mode)"
        msg.set_content(body)
        deps.outbox_dir.mkdir(parents=True, exist_ok=True)
        path = deps.outbox_dir / f"{datetime.now():%Y%m%d-%H%M%S}_{e['programme_id']}.eml"
        path.write_bytes(bytes(msg))
        deps.store.log_email(uid, {"to": e["to"], "subject": e["subject"], "file": str(path), "at": datetime.now().isoformat()})
        recipient_note = "" if e.get("to") else " No official admissions email was found in the programme record, so add the university's verified address before sending it yourself."
        return _step(state, "send_email", reply=f"Approved and saved: your email draft was saved to {path} (demo mode: nothing was sent over the internet).{recipient_note}")

    def reject_reply(state: State, config=None):
        return _step(state, "reject_reply", reply="Okay, I did not send anything.")

    def other_reply(state: State, config=None):
        # Keep factual programme recommendations deterministic. Gemini is used only
        # for ordinary conversation so acknowledgements sound natural rather than templated.
        if over_budget(state):
            return _step(state, "other_reply", stop=True, reply=LIMIT_REPLY)

        history = state.get("history") or []
        recent = "\n".join(f"Student: {u}\nScholarPath: {a[:250]}" for u, a in history[-3:])
        facts = "; ".join(_facts(state.get("profile"))) or "No student profile facts are currently available."
        try:
            d, _ = ask_json(
                model, ConversationReply,
                [("system", CONVERSATION_SYSTEM),
                 ("human", f"Recent conversation:\n{recent or '(no earlier conversation)'}\n\n"
                           f"Student's latest message: {state.get('clean_text', '')}\n"
                           f"Known profile facts (use only if relevant): {facts}")],
                config={"tags": ["conversation_reply"],
                        "metadata": {"prompt": "conversation", "prompt_version": CONVERSATION_VERSION}})
            return _step(state, "other_reply", reply=d.reply.strip(), calls=state.get("calls", 0) + 1)
        except Exception:
            # A conversational response is non-critical; keep a polite fallback if Gemini is unavailable.
            if state.get("intent") == "profile_update_only":
                if state.get("profile"):
                    facts = _facts(state.get("profile"))
                    fallback = "Thanks, noted. " + "; ".join(facts) + ". Ask me whenever you'd like to compare programmes."
                else:
                    need = " and ".join(NEED_TEXT.get(n, n) for n in (state.get("needs") or ["cgpa"]))
                    fallback = f"Thanks, noted. To compare programmes, I'll also need {need}."
            else:
                fallback = "You're welcome! Let me know if you'd like help with your MSc plans."
            return _step(state, "other_reply (fallback)", reply=fallback)

    def finalize(state: State, config=None):
        uid = _uid(config)
        reply = state.get("reply") or "Sorry, I could not produce an answer."
        if state.get("warnings"):
            reply += "\n\nNotes:\n" + "\n".join(f"- {w}" for w in state["warnings"])
        history = [*(state.get("history") or []), [state.get("clean_text", ""), reply]][-HISTORY_TURNS:]
        if state.get("profile"):
            profile = StudentProfile(**state["profile"])
            deps.store.save_profile(uid, profile)
            # Keep a stable student-level copy for future chat threads while
            # retaining the thread-scoped copy for isolation checks.
            deps.store.save_profile(_student_uid(config), profile)
        return _step(state, "finalize", reply=reply, history=history)

    # ---- edges ---------------------------------------------------------------------------------------------------
    targets = {"shortlist": "shortlist", "document_question": "doc_answer", "scholarship_question": "doc_answer", "contact_programme": "draft_email", "database_audit": "database_audit"}

    def to_finalize_if_stopped(nxt):
        return lambda s: "finalize" if s.get("stop") else nxt

    def after_route(s):
        if s.get("stop"):
            return "finalize"
        return "update_profile" if s.get("update_needed") else targets.get(s.get("intent"), "other_reply")

    def after_profile(s):
        return "finalize" if s.get("stop") else targets.get(s.get("intent"), "other_reply")

    def after_approval(s):
        return "send_email" if (s.get("decision") or {}).get("decision") in ("approve", "edit") else "reject_reply"

    g = StateGraph(State)
    for name, fn in [("guard_input", guard_input), ("rewrite_question", rewrite_question), ("route", route),
                     ("update_profile", update_profile), ("database_audit", database_audit), ("shortlist", shortlist), ("doc_answer", doc_answer),
                     ("draft_email", draft_email), ("approval", approval), ("send_email", send_email),
                     ("reject_reply", reject_reply), ("other_reply", other_reply), ("finalize", finalize)]:
        g.add_node(name, fn)
    g.add_edge(START, "guard_input")
    g.add_conditional_edges("guard_input", to_finalize_if_stopped("rewrite_question"), ["rewrite_question", "finalize"])
    g.add_conditional_edges("rewrite_question", to_finalize_if_stopped("route"), ["route", "finalize"])
    g.add_conditional_edges("route", after_route, ["update_profile", "database_audit", "shortlist", "doc_answer", "draft_email", "other_reply", "finalize"])
    g.add_conditional_edges("update_profile", after_profile, ["shortlist", "doc_answer", "draft_email", "other_reply", "finalize"])
    g.add_conditional_edges("draft_email", to_finalize_if_stopped("approval"), ["approval", "finalize"])
    g.add_conditional_edges("approval", after_approval, ["send_email", "reject_reply"])
    for node in ("database_audit", "shortlist", "doc_answer", "send_email", "reject_reply", "other_reply"):
        g.add_edge(node, "finalize")
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer)


# ---- a small wrapper: one object the notebook, the CLI and (later) FastAPI can use ---------------------------------
class Turn(BaseModel):
    reply: Optional[str] = None
    interrupt: Optional[dict] = None     # set when an email waits for the student's decision
    path: list[str] = Field(default_factory=list)


class Assistant:
    def __init__(self, deps: Deps, checkpoint_path: Optional[str | Path] = None, user_id: str = "student"):
        conn = sqlite3.connect(str(checkpoint_path) if checkpoint_path else ":memory:", check_same_thread=False, timeout=30)
        conn.execute("PRAGMA journal_mode=WAL")      # several programs may share the checkpoint file
        self.deps, self.user_id = deps, user_id
        self.graph = build_graph(deps, SqliteSaver(conn))

    def _cfg(self, thread_id: str) -> dict:
        return {"configurable": {
            "thread_id": f"scholarpath-v2:{thread_id}",
            "user_id": f"{self.user_id}:v2:{thread_id}",
            "student_id": self.user_id,
        }}

    def pending(self, thread_id: str) -> Optional[dict]:
        """The email waiting for approval on this thread, if any (survives a restart when a checkpoint file is used)."""
        snap = self.graph.get_state(self._cfg(thread_id))
        for task in snap.tasks:
            if task.interrupts:
                return task.interrupts[0].value
        return None

    def _turn(self, result: dict) -> Turn:
        if result.get("__interrupt__"):
            return Turn(interrupt=result["__interrupt__"][0].value, path=result.get("path", []))
        return Turn(reply=result.get("reply"), path=result.get("path", []))

    def ask(self, text: str, thread_id: str = "main") -> Turn:
        waiting = self.pending(thread_id)
        if waiting:
            return Turn(reply="An email is waiting for your decision: approve, edit or reject it first.", interrupt=waiting)
        return self._turn(self.graph.invoke({"user_text": text}, self._cfg(thread_id)))

    def resume(self, decision: dict | str, thread_id: str = "main") -> Turn:
        return self._turn(self.graph.invoke(Command(resume=decision), self._cfg(thread_id)))
