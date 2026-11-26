"""Typed records and results. Everything the tools read or return is defined here."""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field

Country = Literal["IT", "DE", "AT", "NO", "DK", "US", "CA", "AU", "IN"]
Field_ = Literal["cs", "ai", "ds", "se", "ee", "comm", "embedded", "automation", "materials", "robotics", "it"]
# verified        = checked against the official page for the intake in `intake`
# previous_cycle  = real data, but from an earlier intake; re-check for the new one
# needs_details   = we know it exists; eligibility/coverage not collected yet
# draft           = collected, not yet checked by hand
Status = Literal["verified", "partially_verified", "unavailable", "outdated", "previous_cycle", "needs_details", "draft"]


class Source(BaseModel):
    url: str
    retrieved: date
    note: str = ""


class Money(BaseModel):
    amount: Optional[float] = None  # None = not found, or not announced yet
    currency: str = "EUR"
    note: str = ""


class Requirements(BaseModel):
    min_cgpa_4: Optional[float] = None  # on a 4.0 scale; None = not stated
    cgpa_note: str = ""
    english_tests: dict[str, float] = Field(default_factory=dict)  # {"IELTS": 6.5}
    english_cefr_min: Optional[str] = None  # e.g. "B2" when only a CEFR level is stated
    english_note: str = ""
    gre_required: Optional[bool] = None  # None = not stated
    prerequisite_note: str = ""


class Programme(BaseModel):
    id: str
    university: str
    name: str
    country: Country
    city: str = ""
    fields: list[Field_]
    language: str = "en"
    duration_months: Optional[int] = None
    intake: str  # the intake this record's dates refer to, e.g. "2025-autumn"
    deadline: Optional[date] = None
    deadline_note: str = ""
    application_periods: list[dict] = Field(default_factory=list)
    programme_url: Optional[str] = None
    tuition_per_year: Money = Field(default_factory=Money)
    semester_contribution: Money = Field(default_factory=Money)
    living_cost_monthly: Money = Field(default_factory=Money)
    application_fee: Money = Field(default_factory=Money)
    requirements: Requirements = Field(default_factory=Requirements)
    contact_email: Optional[str] = None
    joint_programme: bool = False
    partner_countries: list[Country] = Field(default_factory=list)
    scholarship_ids: list[str] = Field(default_factory=list)
    sources: list[Source]
    last_verified: date
    status: Status = "draft"


class Scholarship(BaseModel):
    id: str
    name: str
    provider: str
    scope: Literal["national", "university", "multi_country", "regional"]
    countries: list[Country] = Field(default_factory=list)
    applies_to_programmes: list[str] = Field(default_factory=list)
    applies_to_all: bool = False  # any programme in `countries`
    eligible_nationalities: Optional[list[str]] = None  # ISO2; None = not collected
    min_cgpa_4: Optional[float] = None
    min_work_experience_years: Optional[float] = None
    covers_tuition: Optional[bool] = None
    monthly_stipend: Money = Field(default_factory=Money)
    stipend_months: int = 12
    deadline: Optional[date] = None
    deadline_note: str = ""
    combinable: Literal["yes", "no", "not_stated"] = "not_stated"
    combinable_note: str = ""
    sources: list[Source]
    last_verified: date
    status: Status = "draft"


class StudentProfile(BaseModel):
    nationality: str = "BD"
    degree: str = "BSc"
    field_of_study: str = "CSE"
    cgpa: float
    cgpa_scale: float = 4.0
    english: dict[str, float] = Field(default_factory=dict)  # tests the student HAS
    gre: Optional[int] = None
    work_experience_years: float = 0.0
    budget_eur_per_year: Optional[float] = None
    countries: list[Country] = Field(default_factory=list)
    fields: list[Field_] = Field(default_factory=list)

    @property
    def cgpa_4(self) -> float:
        return round(self.cgpa / self.cgpa_scale * 4.0, 2)


CheckStatus = Literal["met", "missing", "not_met", "unknown"]


class RuleCheck(BaseModel):
    rule: str
    status: CheckStatus
    detail: str
    source_url: Optional[str] = None


class EligibilityResult(BaseModel):
    programme_id: str
    overall: Literal["eligible", "eligible_after_fix", "not_eligible", "unknown"]
    checks: list[RuleCheck]
    fixes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class CostBreakdown(BaseModel):
    programme_id: str
    currency: str = "EUR"
    tuition: Optional[float] = None
    living: Optional[float] = None
    application_fee: Optional[float] = None
    total_before_funding: Optional[float] = None  # only when EVERY component was priced
    known_subtotal: Optional[float] = None  # sum of the components that were priced (a lower bound)
    funding: float = 0.0
    total_after_funding: Optional[float] = None
    missing: list[str] = Field(default_factory=list)  # what we could not price
    notes: list[str] = Field(default_factory=list)


class ScholarshipMatch(BaseModel):
    scholarship_id: str
    name: str
    source_url: Optional[str] = None
    overall: Literal["likely", "not_eligible", "unknown"]
    checks: list[RuleCheck]
    deadline: Optional[date] = None
    combinable: str = "not_stated"
    combinable_note: str = ""
    warnings: list[str] = Field(default_factory=list)


class Task(BaseModel):
    due: Optional[date] = None  # None = date not announced
    title: str
    programme_id: Optional[str] = None
    kind: Literal["deadline", "test", "scholarship", "check"]
    note: str = ""
