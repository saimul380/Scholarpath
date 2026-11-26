from scholarpath.schemas import Money
from scholarpath.tools import estimate_total_cost
from tests.conftest import make_programme, make_scholarship


def test_total_when_everything_is_known(prog, costs):
    r = estimate_total_cost(prog, costs)
    assert r.total_before_funding == 10850
    assert r.missing == []


def test_city_overrides_country_living_cost(costs):
    p = make_programme(city="Munich")
    assert estimate_total_cost(p, costs).living == 14400


def test_visa_proof_of_funds_is_not_counted_as_living_cost(prog, costs):
    costs.living_notes = {"DE": "official visa proof of funds minimum; not typical living costs"}
    result = estimate_total_cost(prog, costs)
    assert result.living is None
    assert any("living cost" in item for item in result.missing)


def test_unknown_tuition_gives_no_total(costs):
    p = make_programme(tuition_per_year=Money(amount=None, note="announced in June"))
    r = estimate_total_cost(p, costs)
    assert r.total_before_funding is None
    assert any("tuition" in m and "announced in June" in m for m in r.missing)


def test_missing_exchange_rate_is_reported(costs):
    p = make_programme(tuition_per_year=Money(amount=100, currency="CAD"))
    r = estimate_total_cost(p, costs)
    assert r.total_before_funding is None and any("CAD" in m for m in r.missing)


def test_currency_conversion(costs):
    p = make_programme(tuition_per_year=Money(amount=1000, currency="USD"))
    assert estimate_total_cost(p, costs).tuition == 900


def test_missing_living_cost_is_reported(costs):
    p = make_programme(country="IT", city="Pisa")
    assert any("living cost" in m for m in estimate_total_cost(p, costs).missing)


def test_scholarship_reduces_total_never_below_zero(costs):
    p = make_programme(tuition_per_year=Money(amount=2000, currency="EUR"))
    s = make_scholarship()                        # covers tuition + 500/month
    r = estimate_total_cost(p, costs, [s])
    assert r.total_before_funding == 2000 + 10800 + 50
    assert r.funding == 2000 + 6000
    assert r.total_after_funding == r.total_before_funding - r.funding
    big = make_scholarship(monthly_stipend=Money(amount=5000, currency="EUR"))
    assert estimate_total_cost(p, costs, [big]).total_after_funding == 0.0


def test_living_cost_note_is_attached(prog, costs):
    costs.living_notes = {"DE": "typical student living estimate"}
    notes = " ".join(estimate_total_cost(prog, costs).notes)
    assert "typical student living estimate" in notes


def test_known_subtotal_is_a_labelled_lower_bound(costs):
    p = make_programme(tuition_per_year=Money(amount=None))          # tuition unknown, living + fee known
    r = estimate_total_cost(p, costs)
    assert r.total_before_funding is None
    assert r.known_subtotal == 10800 + 50
    assert any("Partial" in n for n in r.notes)
    full = estimate_total_cost(make_programme(), costs)
    assert full.known_subtotal == full.total_before_funding == 10850


def test_real_german_visa_funds_record_is_not_used_as_a_living_cost():
    from scholarpath.records import load_costs
    from scholarpath.schemas import Money
    from tests.conftest import make_programme

    real_costs = load_costs()
    german_programme = make_programme(country="DE", tuition_per_year=Money(amount=0, currency="EUR"))
    result = estimate_total_cost(german_programme, real_costs)
    assert result.living is None
    assert any("living cost" in item for item in result.missing)
