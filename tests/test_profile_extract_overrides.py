from scholarpath.profile_extract import ProfileDraft, _explicit_numeric_overrides, merge_draft


def test_explicit_profile_values_override_stale_or_misread_model_values():
    draft = ProfileDraft(degree="BSc", field_of_study="CSE", cgpa=3.8, cgpa_scale=4.0, english=[{"test": "IELTS", "score": 6.5}],
                         work_experience_years=0)
    exact = _explicit_numeric_overrides(
        "My profile: BSc CSE, CGPA: 3.6/4.0, IELTS 7.0, work experience 1 years", draft)
    result = merge_draft(exact)
    assert result.profile.cgpa == 3.6
    assert result.profile.cgpa_scale == 4.0
    assert result.profile.english["IELTS"] == 7.0
    assert result.profile.work_experience_years == 1.0


def test_profile_override_keeps_existing_values_when_not_repeated():
    draft = ProfileDraft()
    exact = _explicit_numeric_overrides("I want Germany", draft)
    result = merge_draft(exact, {"degree": "BSc", "field_of_study": "CSE", "cgpa": 3.6,
                                 "cgpa_scale": 4.0, "work_experience_years": 1.0})
    assert result.profile.cgpa == 3.6
    assert result.profile.work_experience_years == 1.0


def test_explicit_cgpa_without_scale_is_still_overridden():
    draft = ProfileDraft(degree="BSc", field_of_study="CSE", cgpa=3.8, cgpa_scale=4.0)
    exact = _explicit_numeric_overrides("My CGPA is 3.6", draft)
    result = merge_draft(exact)
    assert result.profile.cgpa == 3.6
    assert result.profile.cgpa_scale == 4.0


def test_mixed_university_and_scholarship_request_is_detected():
    from scholarpath.routing import is_mixed_programme_funding_request, looks_like_scholarship_question
    q = "suggest one university with zero tuition and minimum living cost and recommend scholarship"
    assert is_mixed_programme_funding_request(q)
    assert looks_like_scholarship_question(q)


def test_scholarship_comparison_is_not_a_university_search():
    from scholarpath.routing import is_mixed_programme_funding_request
    assert not is_mixed_programme_funding_request("compare these scholarships in a table")


def test_explicit_euro_budget_overrides_model_and_parses_k_suffix():
    draft = ProfileDraft(cgpa=3.65, cgpa_scale=4.0, budget_eur_per_year=0)
    exact = _explicit_numeric_overrides(
        "My annual budget is €12,000", draft)
    assert merge_draft(exact).profile.budget_eur_per_year == 12000

    increased = _explicit_numeric_overrides(
        "Now increase my annual budget from €9,000 to €15,000", draft)
    assert merge_draft(increased).profile.budget_eur_per_year == 15000

    shorthand = _explicit_numeric_overrides("My budget is €15k per year", draft)
    assert merge_draft(shorthand).profile.budget_eur_per_year == 15000


def test_detailed_recommendation_with_prioritize_word_keeps_full_shortlist():
    from scholarpath.graph import _is_priority_only_request
    detailed = ("Recommend suitable programmes. For each option include admission requirements, "
                "tuition fees, semester contribution, living costs, application deadline and official university source. "
                "Prioritize academically eligible programmes.")
    assert not _is_priority_only_request(detailed)
    assert _is_priority_only_request("Rank my top 3 programmes by eligibility")
