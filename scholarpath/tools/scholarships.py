"""find_scholarships: which awards apply to this programme, and does this student meet the written rules?"""
from __future__ import annotations

from datetime import date
from typing import Optional, Sequence

from scholarpath.records import stale_warning
from scholarpath.schemas import Programme, RuleCheck, Scholarship, ScholarshipMatch, StudentProfile


def applies_to(s: Scholarship, p: Programme) -> bool:
    if p.id in s.applies_to_programmes or s.id in p.scholarship_ids:
        return True
    countries = set(p.partner_countries) | {p.country} if p.joint_programme else {p.country}
    return s.applies_to_all and bool(countries & set(s.countries))


def _src(s: Scholarship) -> Optional[str]:
    return s.sources[0].url if s.sources else None


def match_scholarship(profile: StudentProfile, s: Scholarship, today: date) -> ScholarshipMatch:
    checks: list[RuleCheck] = []
    if s.eligible_nationalities is None:
        checks.append(RuleCheck(rule="Nationality", status="unknown",
                                detail="Eligible nationalities not collected yet.", source_url=_src(s)))
    elif profile.nationality in s.eligible_nationalities:
        checks.append(RuleCheck(rule="Nationality", status="met",
                                detail=f"{profile.nationality} is on the eligible list.", source_url=_src(s)))
    else:
        checks.append(RuleCheck(rule="Nationality", status="not_met",
                                detail=f"{profile.nationality} is not on the eligible list.", source_url=_src(s)))
    if s.min_cgpa_4 is not None:
        ok = profile.cgpa_4 >= s.min_cgpa_4
        checks.append(RuleCheck(rule="CGPA", status="met" if ok else "not_met",
                                detail=f"Your CGPA is about {profile.cgpa_4}; minimum {s.min_cgpa_4}.",
                                source_url=_src(s)))
    if s.min_work_experience_years is not None:
        ok = profile.work_experience_years >= s.min_work_experience_years
        checks.append(RuleCheck(rule="Work experience", status="met" if ok else "not_met",
                                detail=f"Required {s.min_work_experience_years} years; you have "
                                       f"{profile.work_experience_years}.", source_url=_src(s)))
    statuses = {c.status for c in checks}
    overall = "not_eligible" if "not_met" in statuses else ("unknown" if "unknown" in statuses else "likely")
    warnings = []
    if s.status in ("needs_details", "draft"):
        warnings.append("Conditions for this scholarship are not fully collected; read its official page.")
    w = stale_warning("Scholarship", s.id, s.last_verified, today)
    if w:
        warnings.append(w)
    if s.deadline is not None and s.deadline < today:
        warnings.append(f"The deadline in this record ({s.deadline.isoformat()}) has passed; check the next call.")
    return ScholarshipMatch(scholarship_id=s.id, name=s.name, source_url=_src(s), overall=overall, checks=checks,
                            deadline=s.deadline, combinable=s.combinable,
                            combinable_note=s.combinable_note or
                            ("The rules I have do not say whether it can be combined." if s.combinable == "not_stated" else ""),
                            warnings=warnings)


def find_scholarships(profile: StudentProfile, p: Programme, scholarships: Sequence[Scholarship],
                      today: date) -> list[ScholarshipMatch]:
    return [match_scholarship(profile, s, today) for s in scholarships if applies_to(s, p)]
