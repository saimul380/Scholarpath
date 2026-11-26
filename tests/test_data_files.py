"""The real data files must always load and be internally consistent."""
from collections import Counter
from datetime import date

from scholarpath.records import load_costs, load_programmes, load_scholarships


def test_files_load():
    assert load_programmes() and load_scholarships()
    load_costs()


def test_ids_unique_and_references_resolve():
    ps, ss = load_programmes(), load_scholarships()
    assert not [i for i, n in Counter(p.id for p in ps).items() if n > 1]
    sids = {s.id for s in ss}
    assert all(sid in sids for p in ps for sid in p.scholarship_ids)
    pids = {p.id for p in ps}
    assert all(pid in pids for s in ss for pid in s.applies_to_programmes)


def test_every_record_has_a_source_and_a_sane_date():
    for r in [*load_programmes(), *load_scholarships()]:
        assert r.sources, r.id
        assert all(s.url.startswith("http") for s in r.sources), r.id
        assert r.last_verified <= date.today(), r.id


def test_programme_id_prefix_matches_country():
    for p in load_programmes():
        assert p.id.startswith(p.country + "-"), p.id


def test_dortmund_ese_has_applicant_specific_application_periods():
    programme = next(p for p in load_programmes() if p.id == "DE-FHDO-ESE")
    periods = {p["applicant_group"]: p["display"] for p in programme.application_periods}
    assert periods["non-EU countries"] == "1 March – 15 June"
    assert periods["EU countries"] == "15 May – 15 July"
    assert programme.programme_url == "https://www.fh-dortmund.de/ese?loc=en-US"


def test_frontend_catalogue_matches_canonical_programme_database():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    canonical = json.loads((root / "data/programmes.json").read_text(encoding="utf-8"))
    frontend = json.loads((root / "frontend/src/data/programmes.json").read_text(encoding="utf-8"))
    assert [p["id"] for p in frontend] == [p["id"] for p in canonical]
