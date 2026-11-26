"""Model-layer tests that never call a real model: a fake model stands in for Gemini/Groq."""
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from scholarpath import llm
from scholarpath.llm import ModelReturnedNothing, ask_json
from scholarpath.profile_extract import ProfileDraft, extract_profile, merge_draft
from scholarpath.schemas import StudentProfile


class FakeStructured:
    def __init__(self, replies, log):
        self.replies, self.log = list(replies), log

    def invoke(self, messages, config=None):
        self.log.append({"messages": messages, "config": config})
        return self.replies.pop(0)


class FakeModel:
    """Looks like a chat model to ask_json: with_structured_output(...).invoke(...) -> {raw, parsed, ...}."""
    def __init__(self, replies):
        self.log = []
        self.replies = replies
        self.fallbacks = None

    def with_structured_output(self, schema, method=None, include_raw=False):
        assert method == "json_schema" and include_raw is True
        return FakeStructured(self.replies, self.log)

    def with_fallbacks(self, fbs):
        self.fallbacks = fbs
        return self


def ok(parsed, finish="stop"):
    raw = SimpleNamespace(response_metadata={"finish_reason": finish}, usage_metadata={"total_tokens": 7})
    return {"raw": raw, "parsed": parsed, "parsing_error": None}


# ---- ask_json -------------------------------------------------------------------------------------------------
def test_ask_json_returns_validated_object_and_usage():
    m = FakeModel([ok({"cgpa": 3.6, "cgpa_scale": 4.0})])
    obj, usage = ask_json(m, ProfileDraft, [("human", "hi")], config={"tags": ["t"]})
    assert obj.cgpa == 3.6 and usage == {"total_tokens": 7}
    assert m.log[0]["config"]["run_name"] == "ProfileDraft" and m.log[0]["config"]["tags"] == ["t"]


def test_ask_json_asks_once_more_when_validation_fails():
    bad = {"english": [{"test": "IELTS", "score": 12}]}          # IELTS tops out at 9
    good = {"english": [{"test": "IELTS", "score": 7.0}]}
    m = FakeModel([ok(bad), ok(good)])
    obj, _ = ask_json(m, ProfileDraft, [("human", "IELTS 7")])
    assert obj.english[0].score == 7.0
    second_call = m.log[1]["messages"]
    assert second_call[-1][0] == "human" and "rejected" in second_call[-1][1]
    assert json.loads(second_call[-2][1]) == bad                  # the model is shown its own wrong answer


def test_ask_json_gives_up_after_two_bad_answers():
    bad = {"cgpa": 5, "cgpa_scale": 4}
    with pytest.raises(ValidationError):
        ask_json(FakeModel([ok(bad), ok(bad)]), ProfileDraft, [("human", "x")])


def test_ask_json_reports_nothing_and_cut_off():
    empty = {"raw": SimpleNamespace(response_metadata={}, usage_metadata={}), "parsed": None, "parsing_error": "empty"}
    with pytest.raises(ModelReturnedNothing, match="empty"):
        ask_json(FakeModel([empty]), ProfileDraft, [("human", "x")])
    cut = {"raw": SimpleNamespace(response_metadata={"finish_reason": "length"}, usage_metadata={}), "parsed": None}
    with pytest.raises(ModelReturnedNothing, match="cut off"):
        ask_json(FakeModel([cut]), ProfileDraft, [("human", "x")])


# ---- configuration and fallbacks ------------------------------------------------------------------------------
def test_fallback_ids_defaults_and_overrides(monkeypatch):
    monkeypatch.delenv("SCHOLARPATH_FALLBACK", raising=False)
    monkeypatch.delenv("SCHOLARPATH_FALLBACK2", raising=False)
    assert llm.fallback_ids() == [llm.DEFAULT_FALLBACK]
    monkeypatch.setenv("SCHOLARPATH_FALLBACK", "")                 # empty turns the default off
    assert llm.fallback_ids() == []
    monkeypatch.setenv("SCHOLARPATH_FALLBACK", "groq:x")
    monkeypatch.setenv("SCHOLARPATH_FALLBACK2", "ollama:llama3.2")
    assert llm.fallback_ids() == ["groq:x", "ollama:llama3.2"]


def test_has_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert not llm.has_key("google_genai:g")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert llm.has_key("google_genai:g")
    assert llm.has_key("ollama:anything")                           # local, no key needed


def test_build_model_skips_fallbacks_without_a_key(monkeypatch):
    made = []
    monkeypatch.setattr(llm, "make_model", lambda mid: made.append(mid) or FakeModel([]))
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    m = llm.build_model("google_genai:p", ["groq:fb"], verbose=False)
    assert made == ["google_genai:p"] and m.fallbacks is None      # fallback not even built


def test_build_model_attaches_fallbacks_that_have_keys(monkeypatch):
    monkeypatch.setattr(llm, "make_model", lambda mid: FakeModel([]))
    monkeypatch.setenv("GROQ_API_KEY", "k")
    m = llm.build_model("google_genai:p", ["groq:fb", "ollama:local"], verbose=False)
    assert len(m.fallbacks) == 2


def test_status_never_contains_a_secret(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "SECRET-VALUE")
    assert "SECRET-VALUE" not in json.dumps(llm.status())


# ---- profile extraction ---------------------------------------------------------------------------------------
def test_draft_rejects_impossible_numbers():
    with pytest.raises(ValidationError):
        ProfileDraft(english=[{"test": "IELTS", "score": 11}])
    with pytest.raises(ValidationError):
        ProfileDraft(cgpa=4.5, cgpa_scale=4.0)
    with pytest.raises(ValidationError):
        ProfileDraft(gre=500)
    with pytest.raises(ValidationError):
        ProfileDraft(countries=["FR"])                              # not one of the eight


def test_merge_needs_a_cgpa():
    r = merge_draft(ProfileDraft(countries=["DE"]))
    assert r.profile is None and r.needs == ["cgpa"] and r.changed == ["countries"]


def test_merge_defaults_scale_for_a_cgpa_up_to_4_but_asks_above_4():
    r = merge_draft(ProfileDraft(cgpa=3.6))
    assert r.profile.cgpa_scale == 4.0 and r.needs == []
    r = merge_draft(ProfileDraft(cgpa=7.8))
    assert r.profile is None and r.needs == ["cgpa_scale"]          # could be out of 10: ask, do not assume
    r = merge_draft(ProfileDraft(cgpa=7.8, cgpa_scale=10))
    assert r.profile.cgpa_4 == 3.12


def test_merge_keeps_old_facts_and_updates_changed_ones():
    first = merge_draft(ProfileDraft(cgpa=3.6, countries=["IT", "DE"], fields=["ai"])).profile
    r = merge_draft(ProfileDraft(english=[{"test": "IELTS", "score": 7.0}], countries=["DE"]), first)
    assert r.profile.cgpa == 3.6 and r.profile.english == {"IELTS": 7.0}
    assert r.profile.countries == ["DE"] and set(r.changed) == {"english", "countries"}
    again = merge_draft(ProfileDraft(), r.profile)                  # an empty message changes nothing
    assert again.changed == [] and again.profile == r.profile


def test_extract_profile_sends_the_rules_and_uses_the_models_form():
    m = FakeModel([ok({"cgpa": 3.6, "cgpa_scale": 4.0, "countries": ["IT"], "fields": ["ai", "ds"],
                       "english": [], "budget_eur_per_year": 8000})])
    r = extract_profile(m, "CGPA 3.6/4.0, no IELTS yet, Italy, AI or data science, 8000 euro a year")
    assert isinstance(r.profile, StudentProfile) and r.profile.budget_eur_per_year == 8000
    assert r.profile.english == {}
    sent = m.log[0]["messages"]
    assert sent[0][0] == "system" and "Never guess" in sent[0][1]
    assert m.log[0]["config"]["metadata"]["prompt"] == "extract_profile"


def test_ask_json_reports_rejected_answers_to_the_caller():
    bad = {"english": [{"test": "TOEFL", "score": 150}]}
    problems = []
    obj, _ = ask_json(FakeModel([ok(bad), ok({"english": []})]), ProfileDraft, [("human", "TOEFL 150")], problems_out=problems)
    assert len(problems) == 1 and "outside 0 to 120" in problems[0] and obj.english == []


def test_also_adds_and_only_replaces():
    first = merge_draft(ProfileDraft(cgpa=3.6, countries=["IT", "DE"], fields=["ai"])).profile
    r = merge_draft(ProfileDraft(countries=["AT"], countries_action="add"), first)
    assert r.profile.countries == ["IT", "DE", "AT"] and r.changed == ["countries"]
    r = merge_draft(ProfileDraft(countries=["DE", "AT"], countries_action="add"), first)   # DE already there
    assert r.profile.countries == ["IT", "DE", "AT"]
    r = merge_draft(ProfileDraft(countries=["DE"], countries_action="replace"), first)
    assert r.profile.countries == ["DE"]
    r = merge_draft(ProfileDraft(fields=["ds"], fields_action="add"), first)
    assert r.profile.fields == ["ai", "ds"]


def test_extract_profile_warns_when_the_first_answer_was_rejected():
    bad = {"english": [{"test": "TOEFL", "score": 150}]}
    m = FakeModel([ok(bad), ok({"english": []})])
    r = extract_profile(m, "I have TOEFL 150")
    assert r.changed == [] and len(r.warnings) == 1 and "TOEFL" in r.warnings[0]
    clean = extract_profile(FakeModel([ok({"cgpa": 3.6})]), "CGPA 3.6")
    assert clean.warnings == []
