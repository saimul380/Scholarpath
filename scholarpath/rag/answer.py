"""Answer a question from retrieved passages, then CHECK the answer before the student sees it.

The model must quote the passage it relied on. Python then verifies that every quote really appears in that passage
and that every number in the answer appears in a cited passage. Anything that fails is dropped; if nothing survives,
the student gets an honest "the documents do not say" instead of an unsupported answer.
"""
from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field

from scholarpath.config import MAX_QUOTE_WORDS, RAG_MIN_SCORE, RAG_TOP_K
from scholarpath.guard import looks_like_injection
from scholarpath.llm import ask_json
from scholarpath.prompts import ANSWER_DOCS_SYSTEM, ANSWER_DOCS_VERSION
from scholarpath.rag.fusion import expand_queries
from scholarpath.rag.index import DocIndex
from scholarpath.rag.types import Citation, DocAnswer, Hit

NOT_IN_DOCS = "The documents I have do not say. Please check the official page."


class CitationDraft(BaseModel):
    passage: int = Field(description="the passage number the quote comes from")
    quote: str = Field(description="exact words copied from that passage, at most 25 words")


class AnswerDraft(BaseModel):
    """Evidence first: the model lists its quotes before it writes the answer or decides `found`.

    No defaults on purpose: every field is required. Python decides what counts as found: it is the verified quotes
    that matter, not the model's yes/no flag.
    """
    citations: list[CitationDraft]
    answer: str
    found: bool


_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
                         "\u00a0": " ", "\u00ad": ""})


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(_QUOTES)).strip().lower()


def _numbers(text: str) -> set[str]:
    """Numeric tokens with separators removed: '10,179.85' and '10.179,85' both become '1017985'."""
    return {re.sub(r"[.,]", "", t) for t in re.findall(r"\d+(?:[.,]\d+)*", text)}


def _passages(hits: list[Hit]) -> str:
    blocks = []
    for i, h in enumerate(hits, start=1):
        c = h.chunk
        where = ", ".join(x for x in [c.title, f"page {c.page}" if c.page else "", c.section or ""] if x)
        blocks.append(f"[{i}] ({where})\n{c.text}")
    return "\n\n".join(blocks)


def refusal(reason: str, hits: Optional[list[Hit]] = None, sources: Optional[list[str]] = None,
            dropped: Optional[list[str]] = None, draft: Optional[AnswerDraft] = None) -> DocAnswer:
    return DocAnswer(found=False, text=NOT_IN_DOCS, refusal_reason=reason, hits=hits or [],
                     suggested_sources=sources or [], dropped=dropped or [],
                     model_draft=draft.model_dump() if draft else None)


def verify_draft(draft: AnswerDraft, hits: list[Hit]) -> DocAnswer:
    """Turn the model's draft into a DocAnswer, or a refusal if it cannot be backed by the passages."""
    if not draft.citations:
        return refusal("the model returned no supporting quotes: it found nothing in the passages that answers the question",
                       hits, _urls(hits), draft=draft)
    if not draft.answer.strip():
        return refusal("the model returned quotes but no answer text", hits, _urls(hits), draft=draft)
    citations: list[Citation] = []
    dropped: list[str] = []
    for cd in draft.citations:
        if not 1 <= cd.passage <= len(hits):
            dropped.append(f"passage {cd.passage} does not exist")
            continue
        chunk = hits[cd.passage - 1].chunk
        quote, words = cd.quote.strip(), cd.quote.split()
        shortened = len(words) > MAX_QUOTE_WORDS
        if shortened:                       # the start of a verbatim quote is still verbatim: keep it, shortened
            quote = " ".join(words[:MAX_QUOTE_WORDS])
        if not quote or _norm(quote) not in _norm(chunk.text):
            dropped.append(f"quote not found in passage {cd.passage}: {cd.quote[:60]!r}")
            continue
        citations.append(Citation(n=len(citations) + 1, chunk_id=chunk.chunk_id, title=chunk.title, url=chunk.url,
                                  page=chunk.page, retrieved=chunk.retrieved, quote=quote + (" [...]" if shortened else "")))
    if not citations:
        return refusal("none of the quotes could be verified in the passages", hits, _urls(hits), dropped, draft)
    cited_text = " ".join(h.chunk.text for h in hits if h.chunk.chunk_id in {c.chunk_id for c in citations})
    unsupported = sorted(_numbers(draft.answer) - _numbers(cited_text))
    if unsupported:
        return refusal(f"the answer contains numbers that are not in the cited passages: {', '.join(unsupported)}",
                       hits, _urls(hits), dropped, draft)
    return DocAnswer(found=True, text=draft.answer.strip(), citations=citations, hits=hits, dropped=dropped,
                     model_draft=draft.model_dump())


def _urls(hits: list[Hit]) -> list[str]:
    seen: list[str] = []
    for h in hits:
        if h.chunk.url not in seen:
            seen.append(h.chunk.url)
    return seen[:3]


def answer_from_docs(model, index: DocIndex, question: str, country: Optional[str] = None,
                     programme_id: Optional[str] = None, k: int = RAG_TOP_K,
                     min_score: float = RAG_MIN_SCORE, context: Optional[str] = None,
                     fusion: bool = True, doc_types: Optional[list[str]] = None) -> DocAnswer:
    """Answer from retrieved evidence; doc_types optionally constrains a knowledge domain."""
    queries = expand_queries(model, question, context) if fusion else [question]
    if doc_types and "scholarship" in doc_types:
        # Broad queries often lack vocabulary used by individual scholarship calls.
        # Anchor retrieval on both major funding routes so a general question can surface both.
        queries = list(dict.fromkeys([*queries,
            "DAAD scholarships for international Master's students: eligibility, funding benefits, application process and documents",
            "Erasmus Mundus Joint Masters scholarships: international applicants, eligibility, full scholarship coverage and how to apply",
            "scholarship options for international students applying for a Master's degree in Europe and Germany"
        ]))
        min_score = 0.0  # the doc-type filter is precise; retain the nearest relevant domain passages
        k = max(k, 8)
    hits = index.search_fused(queries, k=k, country=country, programme_id=programme_id,
                              doc_types=doc_types, min_score=min_score)
    flagged = [h.chunk.chunk_id for h in hits if looks_like_injection(h.chunk.text)]
    hits = [h for h in hits if h.chunk.chunk_id not in flagged]       # retrieved text is data, never instructions
    if not hits:
        # Nothing similar enough: do not call the model at all. Point to the nearest documents instead.
        near = index.search(question, k=3, country=country, programme_id=programme_id, min_score=0.0)
        r = refusal("no passage was similar enough to the question", [], _urls(near))
        r.queries = queries
        return r
    human = ((f"The question is about: {context}\n\n" if context else "") +
             f"Passages:\n\n{_passages(hits)}\n\nQuestion: {question}")
    draft, _usage = ask_json(
        model, AnswerDraft,
        [("system", ANSWER_DOCS_SYSTEM), ("human", human)],
        config={"tags": ["answer_from_docs"],
                "metadata": {"prompt": "answer_docs", "prompt_version": ANSWER_DOCS_VERSION,
                             "country": country, "programme_id": programme_id}})
    result = verify_draft(draft, hits)
    result.prompt, result.queries = human, queries
    result.dropped += [f"passage {c} removed: it looks like an instruction, not a document" for c in flagged]
    return result
