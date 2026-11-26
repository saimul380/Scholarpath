"""Small synthetic records for the tests. Ids start with TEST- so they can never be mistaken for real data."""
from datetime import date

import pytest

from scholarpath.records import CostTable
from scholarpath.schemas import Money, Programme, Requirements, Scholarship, Source, StudentProfile

TODAY = date(2026, 11, 17)
SRC = [Source(url="https://example.org/test", retrieved=date(2026, 11, 1))]


@pytest.fixture
def today():
    return TODAY


@pytest.fixture
def costs():
    return CostTable(as_of=date(2026, 11, 1),
                     fx_to_eur={"EUR": 1.0, "USD": 0.9, "CAD": None},
                     living_eur_per_month={"DE": 900, "DE:Munich": 1200})


def make_programme(**kw) -> Programme:
    base = dict(
        id="TEST-DE-01", university="Test University", name="MSc Test AI", country="DE", city="Berlin",
        fields=["ai", "cs"], intake="2027-autumn", deadline=date(2027, 1, 15),
        tuition_per_year=Money(amount=0, currency="EUR"),
        application_fee=Money(amount=50, currency="EUR"),
        requirements=Requirements(min_cgpa_4=3.0, english_tests={"IELTS": 6.5, "TOEFL": 90}, gre_required=False),
        contact_email="coordinator@example.org", sources=SRC, last_verified=date(2026, 11, 1), status="verified")
    base.update(kw)
    return Programme(**base)


def make_scholarship(**kw) -> Scholarship:
    base = dict(
        id="TEST-SCH-01", name="Test Award", provider="Test Foundation", scope="national", countries=["DE"],
        applies_to_all=True, eligible_nationalities=["BD", "IN"], min_cgpa_4=3.2,
        covers_tuition=True, monthly_stipend=Money(amount=500, currency="EUR"), stipend_months=12,
        deadline=date(2026, 12, 1), sources=SRC, last_verified=date(2026, 11, 1), status="verified")
    base.update(kw)
    return Scholarship(**base)


@pytest.fixture
def prog():
    return make_programme()


@pytest.fixture
def sch():
    return make_scholarship()


@pytest.fixture
def student():
    return StudentProfile(cgpa=3.6, cgpa_scale=4.0, english={}, countries=["DE"], fields=["ai"])
