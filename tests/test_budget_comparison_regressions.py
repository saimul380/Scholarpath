from datetime import date

from scholarpath.records import load_costs, load_programmes, load_scholarships
from scholarpath.schemas import StudentProfile
from scholarpath.tools.shortlist import (
    _annual_cost_range,
    build_shortlist,
    render_comparison,
    render_shortlist,
)


def _profile(budget):
    return StudentProfile(
        nationality="BD", degree="BSc", field_of_study="CSE",
        cgpa=3.40, cgpa_scale=4.0, english={"IELTS": 6.5},
        budget_eur_per_year=budget, countries=["DE"],
    )


def test_budget_changes_affordability_assessment_not_just_header():
    programmes = load_programmes()
    scholarships = load_scholarships()
    costs = load_costs()
    low = build_shortlist(_profile(9000), programmes, scholarships, costs, date(2026, 11, 23))
    mid = build_shortlist(_profile(12000), programmes, scholarships, costs, date(2026, 11, 23))
    high = build_shortlist(_profile(15000), programmes, scholarships, costs, date(2026, 11, 23))
    low_text = render_shortlist(low)
    mid_text = render_shortlist(mid)
    high_text = render_shortlist(high)
    assert "below Germany's €11,904 visa proof-of-funds benchmark" in low_text
    assert "Within budget on recorded estimate" in mid_text
    assert "Within budget on recorded estimate" in high_text
    assert "Estimated annual total" in low_text
    assert low_text != mid_text != high_text


def test_annual_cost_uses_living_range_and_two_semester_fees():
    programmes = load_programmes()
    emden = next(p for p in programmes if p.id == "DE-HS-EMDEN-INDINF")
    low, high, note = _annual_cost_range(emden)
    assert round(low, 1) == 8911.6
    assert round(high, 1) == 11911.6
    assert "Not an official all-in total" in note


def test_comparison_has_two_cost_rows_and_all_requested_columns():
    programmes = load_programmes()
    profile = _profile(12000)
    selected = [next(p for p in programmes if p.id == pid) for pid in ("DE-HS-EMDEN-INDINF", "DE-HOF-AIR")]
    answer = render_comparison(selected, profile)
    assert answer.count("| [") == 2
    for header in ("Semester fee", "Monthly living cost", "Estimated annual total", "Admission requirements", "Application deadline"):
        assert header in answer
    assert "Cheaper on the recorded estimate" in answer
    assert "€11,904" in answer or "€12,000" in answer
