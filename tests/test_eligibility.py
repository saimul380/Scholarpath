from scholarpath.tools import check_eligibility
from scholarpath.schemas import Requirements
from tests.conftest import make_programme


def test_all_met(student, prog, today):
    student.english = {"IELTS": 7.0}
    r = check_eligibility(student, prog, today)
    assert r.overall == "eligible"
    assert {c.status for c in r.checks} == {"met"}


def test_missing_english_is_fixable(student, prog, today):
    r = check_eligibility(student, prog, today)  # no English test
    assert r.overall == "eligible_after_fix"
    assert any("no English test" in f for f in r.fixes)


def test_low_english_score_is_missing_not_failed(student, prog, today):
    student.english = {"IELTS": 5.5}
    r = check_eligibility(student, prog, today)
    eng = next(c for c in r.checks if c.rule == "English")
    assert eng.status == "missing" and "below" in eng.detail


def test_cgpa_below_minimum_is_not_eligible(student, prog, today):
    student.cgpa = 2.5
    student.english = {"IELTS": 7.0}
    assert check_eligibility(student, prog, today).overall == "not_eligible"


def test_cgpa_scale_is_converted(student, prog, today):
    student.cgpa, student.cgpa_scale = 8.0, 10.0   # 3.2 on a 4.0 scale
    student.english = {"IELTS": 7.0}
    cgpa = next(c for c in check_eligibility(student, prog, today).checks if c.rule == "CGPA")
    assert cgpa.status == "met" and "3.2" in cgpa.detail


def test_unknown_rules_never_become_eligible(student, today):
    p = make_programme(requirements=Requirements())      # nothing stated
    r = check_eligibility(student, p, today)
    assert r.overall == "unknown"
    assert all(c.status == "unknown" for c in r.checks)


def test_gre_required_and_missing(student, today):
    p = make_programme(requirements=Requirements(min_cgpa_4=3.0, english_tests={"IELTS": 6.5}, gre_required=True))
    student.english = {"IELTS": 7.0}
    r = check_eligibility(student, p, today)
    assert r.overall == "eligible_after_fix"
    student.gre = 320
    assert check_eligibility(student, p, today).overall == "eligible"


def test_stale_and_previous_cycle_warnings(student, today):
    from datetime import date
    p = make_programme(last_verified=date(2026, 1, 1), status="previous_cycle")
    w = " ".join(check_eligibility(student, p, today).warnings)
    assert "last verified" in w and "intake" in w


def test_cefr_only_requirement_missing_then_unknown(student, today):
    p = make_programme(requirements=Requirements(min_cgpa_4=None, english_cefr_min="B2", gre_required=False))
    eng = lambda: next(c for c in check_eligibility(student, p, today).checks if c.rule == "English")
    assert eng().status == "missing" and "CEFR B2" in eng().detail      # no certificate yet
    student.english = {"IELTS": 7.0}
    assert eng().status == "unknown" and "cannot convert" in eng().detail  # we do not guess a CEFR mapping


def test_ielts_academic_requirement_matches_profile_ielts_alias(today):
    from tests.conftest import make_programme
    from scholarpath.schemas import Requirements, StudentProfile
    from scholarpath.tools.eligibility import check_eligibility

    programme = make_programme(requirements=Requirements(english_tests={"IELTS Academic": 6.5}, gre_required=False))
    profile = StudentProfile(cgpa=3.7, cgpa_scale=4.0, field_of_study="EEE", english={"IELTS": 6.5})
    result = check_eligibility(profile, programme, today)
    english = next(item for item in result.checks if item.rule == "English")
    assert english.status == "met"


def test_ielts_below_verified_minimum_is_not_marked_met(today):
    from tests.conftest import make_programme
    from scholarpath.schemas import Requirements, StudentProfile
    from scholarpath.tools.eligibility import check_eligibility

    programme = make_programme(requirements=Requirements(english_tests={"IELTS Academic": 7.0}, gre_required=False))
    profile = StudentProfile(cgpa=3.7, cgpa_scale=4.0, field_of_study="EEE", english={"IELTS": 6.5})
    result = check_eligibility(profile, programme, today)
    english = next(item for item in result.checks if item.rule == "English")
    assert english.status == "missing"
    assert "IELTS Academic 7" in english.detail
