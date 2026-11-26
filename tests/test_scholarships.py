from datetime import date

from scholarpath.tools import find_scholarships
from scholarpath.tools.scholarships import applies_to
from tests.conftest import make_programme, make_scholarship


def test_applies_to_by_country_programme_or_link():
    p = make_programme()
    assert applies_to(make_scholarship(), p)
    assert not applies_to(make_scholarship(countries=["IT"]), p)
    assert applies_to(make_scholarship(applies_to_all=False, applies_to_programmes=["TEST-DE-01"]), p)
    assert applies_to(make_scholarship(applies_to_all=False, countries=[]), make_programme(scholarship_ids=["TEST-SCH-01"]))


def test_joint_programme_matches_partner_countries():
    joint = make_programme(id="TEST-EM-01", joint_programme=True, partner_countries=["IT", "DE"], country="DE")
    assert applies_to(make_scholarship(countries=["IT"]), joint)


def test_likely_when_rules_met(student, prog, sch, today):
    m = find_scholarships(student, prog, [sch], today)[0]
    assert m.overall == "likely"


def test_not_eligible_on_nationality_or_cgpa(student, prog, today):
    assert find_scholarships(student, prog, [make_scholarship(eligible_nationalities=["IN"])], today)[0].overall == "not_eligible"
    student.cgpa = 3.0
    assert find_scholarships(student, prog, [make_scholarship()], today)[0].overall == "not_eligible"


def test_work_experience_requirement(student, prog, today):
    s = make_scholarship(min_work_experience_years=2)
    m = find_scholarships(student, prog, [s], today)[0]
    assert m.overall == "not_eligible"
    assert any(c.rule == "Work experience" and c.status == "not_met" for c in m.checks)
    student.work_experience_years = 3
    assert find_scholarships(student, prog, [s], today)[0].overall == "likely"


def test_unknown_when_rules_not_collected(student, prog, today):
    s = make_scholarship(eligible_nationalities=None, status="needs_details")
    m = find_scholarships(student, prog, [s], today)[0]
    assert m.overall == "unknown"
    assert any("not fully collected" in w for w in m.warnings)


def test_combination_rule_defaults_to_not_stated(student, prog, sch, today):
    m = find_scholarships(student, prog, [sch], today)[0]
    assert m.combinable == "not_stated" and "do not say" in m.combinable_note


def test_passed_deadline_warns(student, prog, today):
    s = make_scholarship(deadline=date(2026, 1, 1))
    assert any("passed" in w for w in find_scholarships(student, prog, [s], today)[0].warnings)
