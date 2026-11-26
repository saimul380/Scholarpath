from datetime import date

from scholarpath.schemas import Money, Programme, Source
from scholarpath.tools.database_audit import _tuition, render_german_fee_audit


def _programme(**overrides):
    data = dict(
        id="DE-TEST", university="Test University", name="Test MSc", country="DE",
        city="Test City", fields=["cs"], intake="not_confirmed", sources=[
            Source(url="https://example.edu/programme", retrieved=date(2026, 11, 23))
        ], last_verified=date(2026, 11, 23),
    )
    data.update(overrides)
    return Programme(**data)


def test_missing_numeric_tuition_but_explicit_non_eu_charge_is_not_reported_as_unknown_only():
    p = _programme(
        tuition_per_year=Money(amount=None, note="Tuition fee not verified."),
        living_cost_monthly=Money(amount=1072, note="Tuition is separately charged to non-EU students."),
    )
    status, evidence = _tuition(p)
    assert status == "Tuition charged to non-EU students; amount not verified"
    assert "exact amount" in evidence


def test_zero_tuition_is_not_claimed_as_verified_without_explicit_no_tuition_note():
    p = _programme(tuition_per_year=Money(amount=0, note="Zero stored from initial catalogue import."))
    status, _ = _tuition(p)
    assert "not independently verified" in status


def test_explicit_no_tuition_note_is_disclosed_but_not_claimed_future_verified():
    p = _programme(tuition_per_year=Money(amount=0, note="No tuition fees (DAAD listing)."))
    status, evidence = _tuition(p)
    assert "note states no tuition" in status
    assert "not independently" in evidence


def test_record_metadata_date_is_not_presented_as_fee_verification_date():
    p = _programme()
    reply = render_german_fee_audit([p])
    assert "Record metadata date" in reply
    assert "not proof that each fee field" in reply


def test_audit_uses_compact_vertical_sections_instead_of_wide_markdown_table():
    reply = render_german_fee_audit([_programme()])
    assert "### 1. Test University — Test MSc" in reply
    assert "| University and exact programme |" not in reply
    assert "Programme record sources" in reply
    assert "Audit total: 1 German programmes" in reply
