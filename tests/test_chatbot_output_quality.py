from datetime import date

from scholarpath.records import load_costs, load_programmes, load_scholarships
from scholarpath.schemas import StudentProfile
from scholarpath.prompts import ANSWER_DOCS_SYSTEM
from scholarpath.tools.shortlist import (
    build_shortlist, find_named_programmes, render_comparison,
    render_cost_report, render_priority, render_scholarship_assessment, render_scholarship_comparison, render_shortlist, render_best_low_cost,
)


def profile():
    return StudentProfile(
        nationality="BD", degree="BSc", field_of_study="CSE",
        cgpa=3.8, cgpa_scale=4.0, english={"IELTS": 6.5},
        budget_eur_per_year=0,
    )


def test_named_comparison_uses_exactly_the_three_requested_programmes():
    programmes = load_programmes()
    query = ("Compare MSc Embedded Systems Engineering at Dortmund, MSc Data Science at TU Dortmund, "
             "and MSc Software Engineering at University of Augsburg.")
    found = find_named_programmes(query, programmes)
    assert [p.id for p in found] == ["DE-FHDO-ESE", "DE-TUD-DS", "DE-AUG-SE"]
    answer = render_comparison(found, profile())
    assert "TU Dortmund" in answer and "University of Augsburg" in answer
    assert "CEFR B2" in answer or "B2" in answer
    assert "| Programme / university |" in answer
    assert "| --- | --- | --- | --- | --- | --- |" in answer
    assert answer.count("| [") >= 3


def test_cost_report_does_not_invent_missing_fees_and_covers_all_records():
    programmes = load_programmes()
    answer = render_cost_report(programmes, load_costs())
    assert len(programmes) == 24
    assert "uni-assist / VPD fee: not verified" in answer
    assert "€11,904" in answer
    assert "does not mean fully funded" in answer


def test_priority_and_scholarship_assessment_are_cautious():
    programmes = load_programmes()
    scholarships = load_scholarships()
    shortlist = build_shortlist(profile(), programmes, scholarships, load_costs(), date(2026, 11, 22))
    assert "Your top priorities" in render_priority(shortlist.items)
    funding = render_scholarship_assessment(profile(), scholarships)
    assert "Bangladesh-specific eligibility and deadline" in funding or "Bangladesh eligibility" in funding
    assert "requires at least two years" in funding  # EPOS is excluded because profile has 0 years
    assert "Erasmus Mundus" in funding


def test_shortlist_is_compact_and_uses_clickable_markdown_links():
    programmes = load_programmes()
    scholarships = load_scholarships()
    shortlist = build_shortlist(profile(), programmes, scholarships, load_costs(), date(2026, 11, 22))
    answer = render_shortlist(shortlist)
    assert "[Official programme page](" in answer
    assert "not_confirmed" not in answer
    assert "€0.00 EUR/year" not in answer
    assert len(answer) < 9000


def test_emden_industrial_informatics_has_verified_intake_and_tuition():
    programmes = load_programmes()
    p = next(x for x in programmes if x.id == "DE-HS-EMDEN-INDINF")
    assert p.tuition_per_year.amount == 0
    assert p.intake == "winter_and_summer"
    assert p.duration_months == 18
    assert len(p.application_periods) == 4
    assert p.programme_url.startswith("https://www.hs-emden-leer.de/")


def test_document_answer_prompt_requires_real_markdown_tables_when_requested():
    assert "MUST return a valid Markdown table" in ANSWER_DOCS_SYSTEM
    assert "Do not replace a requested table with bullets or prose" in ANSWER_DOCS_SYSTEM


def test_tu_ilmenau_daAD_costs_are_recorded_separately():
    p = next(x for x in load_programmes() if x.id == "DE-TUI-CSP")
    assert p.tuition_per_year.amount == 0
    assert p.semester_contribution.amount == 320
    assert p.living_cost_monthly.amount == 860
    assert p.duration_months == 24
    assert p.intake == "winter"


def test_tu_ilmenau_comparison_shows_semester_contribution():
    p = next(x for x in load_programmes() if x.id == "DE-TUI-CSP")
    answer = render_comparison([p], profile())
    assert "€0/year" in answer
    assert "Semester contribution: €320/semester" in answer



def test_scholarship_comparison_is_a_real_table_and_uses_current_profile_values():
    p = StudentProfile(nationality="BD", degree="BSc", field_of_study="CSE",
                       cgpa=3.6, cgpa_scale=4.0, english={"IELTS": 7.0},
                       work_experience_years=1.0)
    answer = render_scholarship_comparison(p, load_scholarships())
    assert "| Scholarship | Profile fit | Stipend | Duration | Tuition / costs | Deadline |" in answer
    assert "3.6/4" in answer and "1 year(s)" in answer
    assert "Not eligible on recorded experience" in answer


def test_scholarship_assessment_does_not_hardcode_cgpa():
    p = StudentProfile(nationality="BD", degree="BSc", field_of_study="CSE",
                       cgpa=3.6, cgpa_scale=4.0, work_experience_years=1.0)
    answer = render_scholarship_assessment(p, load_scholarships())
    assert "CGPA 3.6/4" in answer
    assert "CGPA 3.80" not in answer


def test_low_cost_single_recommendation_refuses_to_guess_missing_city_costs():
    items = build_shortlist(profile(), load_programmes(), load_scholarships(),
                            load_costs(), date(2026, 11, 22)).items
    answer = render_best_low_cost(items)
    assert "cannot reliably name the lowest-living-cost university" in answer or "lowest recorded estimate" in answer
