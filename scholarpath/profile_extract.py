"""Turn a student's free-text message into a StudentProfile, without letting the model guess.

The model fills a form (ProfileDraft) where every field may be null. Python then validates the numbers, merges the
draft into any profile we already have, and reports what is still missing so the assistant can ask for it.
"""
from __future__ import annotations

from typing import Literal, Optional
import re

from pydantic import BaseModel, Field, field_validator, model_validator

from scholarpath.llm import ask_json
from scholarpath.prompts import EXTRACT_PROFILE_SYSTEM, EXTRACT_PROFILE_VERSION
from scholarpath.schemas import Country, Field_, StudentProfile

# Valid score ranges for the English tests we know. A score outside its range is a mistake, not data.
SCORE_RANGE = {"IELTS": (0, 9), "TOEFL": (0, 120), "Duolingo": (10, 160), "PTE": (10, 90)}


class EnglishScore(BaseModel):
    test: Literal["IELTS", "TOEFL", "Duolingo", "PTE"]
    score: float

    @model_validator(mode="after")
    def _in_range(self):
        lo, hi = SCORE_RANGE[self.test]
        if not lo <= self.score <= hi:
            raise ValueError(f"{self.test} score {self.score} is outside {lo} to {hi}")
        return self


class ProfileDraft(BaseModel):
    """Everything is optional: null means the student did not say."""
    nationality: Optional[str] = Field(default=None, description="2-letter country code, e.g. BD")
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    cgpa: Optional[float] = Field(default=None, description="as written by the student")
    cgpa_scale: Optional[float] = Field(default=None, description="the scale the student gave, e.g. 4.0 or 5.0")
    english: list[EnglishScore] = Field(default_factory=list)
    gre: Optional[int] = Field(default=None, description="GRE total score")
    work_experience_years: Optional[float] = None
    budget_eur_per_year: Optional[float] = None
    countries: list[Country] = Field(default_factory=list)
    countries_action: Literal["replace", "add"] = Field(
        default="replace", description='"add" if the student says also/too/as well/add; otherwise "replace"')
    fields: list[Field_] = Field(default_factory=list)
    fields_action: Literal["replace", "add"] = "replace"

    @field_validator("cgpa_scale")
    @classmethod
    def _scale(cls, v):
        if v is not None and v <= 0:
            raise ValueError("cgpa_scale must be positive")
        return v

    @field_validator("gre")
    @classmethod
    def _gre(cls, v):
        if v is not None and not 260 <= v <= 340:
            raise ValueError("GRE total must be between 260 and 340")
        return v

    @field_validator("work_experience_years", "budget_eur_per_year")
    @classmethod
    def _non_negative(cls, v):
        if v is not None and v < 0:
            raise ValueError("must not be negative")
        return v

    @model_validator(mode="after")
    def _cgpa_within_scale(self):
        if self.cgpa is not None and self.cgpa_scale is not None and not 0 <= self.cgpa <= self.cgpa_scale:
            raise ValueError(f"cgpa {self.cgpa} is outside the scale 0 to {self.cgpa_scale}")
        if self.cgpa is not None and self.cgpa < 0:
            raise ValueError("cgpa must not be negative")
        return self


def _explicit_numeric_overrides(text: str, draft: ProfileDraft) -> ProfileDraft:
    """Prefer unambiguous numeric facts stated by the student over model-extracted values."""
    value = (text or "").lower()
    updates = {}
    cgpa = re.search(r"\b(?:cgpa|gpa)\s*(?:is\s*)?[:=]?\s*(\d+(?:\.\d+)?)(?:\s*(?:/|out of)\s*(\d+(?:\.\d+)?))?", value)
    if cgpa:
        updates["cgpa"] = float(cgpa.group(1))
        if cgpa.group(2):
            updates["cgpa_scale"] = float(cgpa.group(2))
    ielts = re.search(r"\bielts\s*(?:score)?\s*[:=]?\s*(\d+(?:\.\d+)?)", value)
    if ielts:
        scores = [e for e in draft.english if e.test != "IELTS"]
        scores.append(EnglishScore(test="IELTS", score=float(ielts.group(1))))
        updates["english"] = scores
    work = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:years?|yrs?)\s*(?:of\s*)?(?:relevant\s*)?(?:work\s*)?experience\b|\bwork\s*experience\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?)", value)
    if work:
        updates["work_experience_years"] = float(next(x for x in work.groups() if x is not None))
    # Parse explicit EUR budgets deterministically. For a stated change such as
    # "increase from €9,000 to €15,000", the final amount is the new budget.
    amounts = re.findall(r"(?:€|eur\s*)\s*(\d[\d,]*(?:\.\d+)?)\s*(k)?", value, re.I)
    if amounts:
        number, suffix = amounts[-1]
        amount = float(number.replace(",", ""))
        updates["budget_eur_per_year"] = amount * (1000 if suffix else 1)

    return draft.model_copy(update=updates) if updates else draft


class ProfileResult(BaseModel):
    profile: Optional[StudentProfile] = None   # None until the required facts are known
    needs: list[str] = Field(default_factory=list)  # what to ask the student for
    data: dict = Field(default_factory=dict)  # everything known so far, even while the profile is incomplete
    changed: list[str] = Field(default_factory=list)  # which fields this message set or changed
    warnings: list[str] = Field(default_factory=list)  # values the model gave that were rejected (tell the student)


def merge_draft(draft: ProfileDraft, existing: Optional[StudentProfile | dict] = None) -> ProfileResult:
    """Merge what the student just said into what we already knew. Never invents a value.

    `existing` may be a complete StudentProfile or a partial dict from an earlier turn."""
    data = existing.model_dump() if isinstance(existing, StudentProfile) else dict(existing or {})
    changed: list[str] = []

    def put(key, value):
        if value is None or value == [] or value == "":
            return
        if data.get(key) != value:
            data[key] = value
            changed.append(key)

    put("nationality", draft.nationality.upper() if draft.nationality else None)
    put("degree", draft.degree)
    put("field_of_study", draft.field_of_study)
    put("cgpa", draft.cgpa)
    put("cgpa_scale", draft.cgpa_scale)
    put("gre", draft.gre)
    put("work_experience_years", draft.work_experience_years)
    put("budget_eur_per_year", draft.budget_eur_per_year)
    def combine(key, new, action):
        if not new:
            return
        old = data.get(key) or []
        put(key, [*old, *[x for x in new if x not in old]] if action == "add" else list(new))

    combine("countries", draft.countries, draft.countries_action)
    combine("fields", draft.fields, draft.fields_action)
    if draft.english:
        merged = {**data.get("english", {}), **{e.test: e.score for e in draft.english}}
        if merged != data.get("english"):
            data["english"] = merged
            changed.append("english")

    needs = []
    if data.get("cgpa") is None:
        needs.append("cgpa")
    elif data.get("cgpa_scale") is None and data["cgpa"] > 4.0:
        needs.append("cgpa_scale")   # 3.6 is clearly out of 4, but 7.8 could be out of 10: ask, do not assume
    if needs:
        return ProfileResult(profile=None, needs=needs, changed=changed, data=data)
    data.setdefault("cgpa_scale", 4.0)
    if data["cgpa_scale"] is None:
        data["cgpa_scale"] = 4.0
    profile = StudentProfile(**data)
    return ProfileResult(profile=profile, needs=[], changed=changed, data=profile.model_dump())


def extract_profile(model, text: str, existing: Optional[StudentProfile | dict] = None) -> ProfileResult:
    """One model call (a form-filling job), then plain Python."""
    problems: list[str] = []
    draft, _usage = ask_json(
        model, ProfileDraft,
        [("system", EXTRACT_PROFILE_SYSTEM), ("human", text)],
        config={"tags": ["extract_profile"], "metadata": {"prompt": "extract_profile", "prompt_version": EXTRACT_PROFILE_VERSION}},
        problems_out=problems,
    )
    draft = _explicit_numeric_overrides(text, draft)
    result = merge_draft(draft, existing)
    # A successful schema retry means the first malformed model draft was corrected;
    # do not expose internal Pydantic validation messages to the student.
    result.warnings = [
        f"I couldn't use part of the information in your message: {problem}. Please check it."
        for problem in problems
    ]
    return result
