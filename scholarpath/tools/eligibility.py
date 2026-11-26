"""check_eligibility: rule-by-rule, never a bare yes/no. 'unknown' is a real answer."""
from __future__ import annotations

from datetime import date
from typing import Optional

from scholarpath.config import CGPA_CONVERSION_NOTE
from scholarpath.records import stale_warning
from scholarpath.schemas import EligibilityResult, Programme, RuleCheck, StudentProfile


def _src(p: Programme) -> Optional[str]:
    return p.sources[0].url if p.sources else None


def _check_cgpa(profile: StudentProfile, p: Programme) -> RuleCheck:
    need = p.requirements.min_cgpa_4
    if need is None:
        return RuleCheck(rule="CGPA", status="unknown",
                         detail="No minimum CGPA found in the sources. " + p.requirements.cgpa_note,
                         source_url=_src(p))
    have = profile.cgpa_4
    if have >= need:
        return RuleCheck(rule="CGPA", status="met",
                         detail=f"Your CGPA is about {have} on a 4.0 scale; the minimum is {need}. {CGPA_CONVERSION_NOTE}",
                         source_url=_src(p))
    return RuleCheck(rule="CGPA", status="not_met",
                     detail=f"Your CGPA is about {have} on a 4.0 scale; the minimum is {need}. {CGPA_CONVERSION_NOTE}",
                     source_url=_src(p))


def _check_english(profile: StudentProfile, p: Programme) -> RuleCheck:
    req = p.requirements.english_tests
    cefr = p.requirements.english_cefr_min
    if not req and cefr:
        if profile.english:
            have = ", ".join(f"{t} {s}" for t, s in profile.english.items())
            return RuleCheck(rule="English", status="unknown",
                             detail=f"The programme asks for CEFR {cefr} or higher. I cannot convert your {have} to a CEFR "
                                    f"level; check the programme's list of accepted certificates. " + p.requirements.english_note,
                             source_url=_src(p))
        return RuleCheck(rule="English", status="missing",
                         detail=f"You have no English certificate yet. The programme asks for CEFR {cefr} or higher. "
                                + p.requirements.english_note, source_url=_src(p))
    if not req:
        return RuleCheck(rule="English", status="unknown",
                         detail="No English-test minimum found in the sources. " + p.requirements.english_note,
                         source_url=_src(p))
    def canonical(test_name: str) -> str:
        value = " ".join(test_name.lower().replace("academic", "").split())
        if value in {"ielts", "ielts academic"}:
            return "ielts"
        if value in {"toefl", "toefl ibt"}:
            return "toefl"
        if value in {"pte", "pte academic"}:
            return "pte"
        return value

    scores = {canonical(name): (name, score) for name, score in profile.english.items()}
    for test, minimum in req.items():
        match = scores.get(canonical(test))
        if match is not None and match[1] >= minimum:
            return RuleCheck(rule="English", status="met",
                             detail=f"Your {match[0]} {match[1]} meets the minimum {minimum}.", source_url=_src(p))
    wanted = ", ".join(f"{t} {m}" for t, m in req.items())
    if not profile.english:
        return RuleCheck(rule="English", status="missing",
                         detail=f"You have no English test yet. Accepted: {wanted}.", source_url=_src(p))
    return RuleCheck(rule="English", status="missing",
                     detail=f"Your scores are below the minimum. Accepted: {wanted}.", source_url=_src(p))


def _check_gre(profile: StudentProfile, p: Programme) -> RuleCheck:
    need = p.requirements.gre_required
    if need is None:
        return RuleCheck(rule="GRE", status="unknown", detail="GRE requirement not stated in the sources.",
                         source_url=_src(p))
    if not need:
        return RuleCheck(rule="GRE", status="met", detail="GRE is not required.", source_url=_src(p))
    if profile.gre is not None:
        return RuleCheck(rule="GRE", status="met", detail=f"You have a GRE score ({profile.gre}).",
                         source_url=_src(p))
    return RuleCheck(rule="GRE", status="missing", detail="GRE is required and you have no score yet.",
                     source_url=_src(p))


def check_eligibility(profile: StudentProfile, p: Programme, today: date) -> EligibilityResult:
    checks = [_check_cgpa(profile, p), _check_english(profile, p), _check_gre(profile, p)]
    statuses = {c.status for c in checks}
    if "not_met" in statuses:
        overall = "not_eligible"
    elif "missing" in statuses:
        overall = "eligible_after_fix"
    elif "unknown" in statuses:
        overall = "unknown"
    else:
        overall = "eligible"
    fixes = [c.detail for c in checks if c.status == "missing"]
    warnings = []
    w = stale_warning("Programme", p.id, p.last_verified, today)
    if w:
        warnings.append(w)
    if p.status == "previous_cycle":
        warnings.append(f"This record describes the {p.intake} intake; rules and dates for your intake may differ.")
    if p.requirements.prerequisite_note:
        warnings.append("Prerequisites to check by hand: " + p.requirements.prerequisite_note)
    return EligibilityResult(programme_id=p.id, overall=overall, checks=checks, fixes=fixes, warnings=warnings)
