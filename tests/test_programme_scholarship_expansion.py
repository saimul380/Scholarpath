import json
from pathlib import Path

from scholarpath.config import DATA_DIR, RAW_DOCS_DIR
from scholarpath.records import load_programmes, load_scholarships
from scholarpath.schemas import StudentProfile
from scholarpath.tools.shortlist import _supported_background_fields


def test_sixteen_requested_german_programmes_and_four_expansions_exist():
    programmes = load_programmes()
    ids = {p.id for p in programmes}
    requested = {
        "DE-HS-EMDEN-INDINF", "DE-FHDO-ESE", "DE-TUI-CSP", "DE-FRA-UAS-IT",
        "DE-OWL-IT", "DE-TUHH-ICS", "DE-RPTU-ESY", "DE-SIEGEN-EE",
        "DE-BAYREUTH-DSSMSE", "DE-RWTH-CE", "DE-ROSTOCK-CSE", "DE-RWTH-COMM",
        "DE-BREMEN-CIT", "DE-THK-AIT", "DE-HOF-AIR", "DE-RWTH-SA",
    }
    assert requested <= ids
    assert {"DE-AUG-SE", "DE-TUD-DS", "DE-THI-AI", "DE-HHU-AIDS"} <= ids
    assert len(ids) == len(programmes)


def test_rptu_cgpa_rule_and_hof_language_rules_are_recorded():
    programmes = {p.id: p for p in load_programmes()}
    rptu = programmes["DE-RPTU-ESY"]
    assert rptu.requirements.min_cgpa_4 is None
    assert "3.5/4.0" in rptu.requirements.cgpa_note
    hof = programmes["DE-HOF-AIR"]
    assert hof.requirements.english_tests["IELTS Academic"] == 6.5
    assert "German A1" in hof.requirements.english_note


def test_scholarship_documents_are_in_existing_manifest_and_raw_docs():
    manifest = json.loads((DATA_DIR / "doc_sources.json").read_text(encoding="utf-8"))
    docs = {d["doc_id"] for d in manifest}
    assert {"daad-scholarships-overview", "erasmus-mundus-joint-masters"} <= docs
    for doc_id in ("daad-scholarships-overview", "daad-stem-scholarship", "daad-epos-scholarship", "erasmus-mundus-joint-masters"):
        assert list(RAW_DOCS_DIR.glob(doc_id + ".md"))


def test_scholarship_types_are_separate_and_amounts_not_universal():
    scholarships = {s.id: s for s in load_scholarships()}
    assert {"SCH-DE-DAAD-MASTER-ALL", "SCH-DE-DAAD-STEM", "SCH-DE-DAAD-EPOS", "SCH-EMJM-FULL"} <= scholarships.keys()
    assert scholarships["SCH-DE-DAAD-EPOS"].min_work_experience_years == 2
    assert scholarships["SCH-EMJM-FULL"].monthly_stipend.amount is None


def test_subject_matching_supports_cse_and_eee_but_not_civil_or_pharmacy():
    cse = _supported_background_fields(StudentProfile(cgpa=3.5, field_of_study="CSE"))
    assert cse == ["cs"]
    programme_fields = {p.id: p.fields for p in load_programmes()}
    assert "cs" in programme_fields["DE-THI-AI"]
    assert "cs" in programme_fields["DE-AUG-SE"]
    assert "ee" in _supported_background_fields(StudentProfile(cgpa=3.5, field_of_study="EEE"))
    assert _supported_background_fields(StudentProfile(cgpa=3.5, field_of_study="Civil Engineering")) == []
    assert _supported_background_fields(StudentProfile(cgpa=3.5, field_of_study="Pharmacy")) == []


def test_common_funding_phrases_are_deterministically_routed_to_scholarships():
    from scholarpath.routing import looks_like_scholarship_question
    assert looks_like_scholarship_question("can you tell me about some scholarships?")
    assert looks_like_scholarship_question("how can I get fully funded MSc study?")
    assert looks_like_scholarship_question("what is Erasmus Mundus funding?")
    assert not looks_like_scholarship_question("find MSc AI programmes in Germany")
