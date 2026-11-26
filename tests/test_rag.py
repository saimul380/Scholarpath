"""RAG tests with a fake embedder and fake model: no downloads, no API keys."""
import hashlib
import json
import math
import re
from pathlib import Path

import pytest

from scholarpath.rag.answer import AnswerDraft, NOT_IN_DOCS, answer_from_docs, verify_draft
from scholarpath.rag.chunk import make_chunks
from scholarpath.rag.index import DocIndex
from scholarpath.rag.ingest import build_chunks, load_manifest
from scholarpath.rag.loader import looks_blocked, read_file, read_html
from scholarpath.rag.types import Chunk, DocSource, Hit
from scholarpath.records import load_programmes, load_scholarships
from functools import partial

from tests.test_llm_layer import FakeModel, ok
from scholarpath.prompts import ANSWER_DOCS_SYSTEM as ANSWER_DOCS_SYSTEM_TEXT


class FakeEmbedder:
    """Bag-of-words hashing vectors: texts that share words get a high cosine score."""
    dim = 128

    def _vec(self, text):
        v = [0.0] * self.dim
        for w in re.findall(r"[a-z0-9]+", text.lower()):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % self.dim] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_docs(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)


def src(doc_id="d1", country="IT", programme_ids=(), doc_type="admission"):
    return DocSource(doc_id=doc_id, title=f"Doc {doc_id}", url=f"https://example.org/{doc_id}", doc_type=doc_type,
                     country=country, programme_ids=list(programme_ids))


def chunk(text, doc_id="d1", country="IT", programme_ids=(), page=3, n=0):
    return Chunk(chunk_id=f"{doc_id}:{n}", doc_id=doc_id, text=text, title=f"Doc {doc_id}", url=f"https://example.org/{doc_id}",
                 doc_type="admission", country=country, programme_ids=list(programme_ids), page=page, retrieved="2026-11-18")


# ---- loader and chunker ---------------------------------------------------------------------------------------
def test_html_drops_navigation_and_keeps_heading_sections():
    html = ("<html><nav>Home About Contact</nav><script>var x=1;</script><h1>Admission</h1><p>Applications open on 1 February.</p>"
            "<h2>Fees</h2><p>The student fee is 97 euro per semester.</p><footer>Cookie policy</footer></html>")
    units = read_html(html)
    text = " ".join(u.text for u in units)
    assert "Home About" not in text and "var x" not in text and "Cookie" not in text
    assert [(u.section, "1 February" in u.text or "97 euro" in u.text) for u in units] == [("Admission", True), ("Fees", True)]


def test_read_file_and_make_chunks_keep_metadata(tmp_path):
    f = tmp_path / "d1.txt"
    f.write_text("Applicants must hold a three-year degree in computer science. " * 40 + "\n\n7", encoding="utf-8")
    chunks = make_chunks(src(programme_ids=["IT-PI-01"]), read_file(f), retrieved="2026-11-18", size=300, overlap=50)
    assert len(chunks) > 3 and [c.chunk_id for c in chunks][:2] == ["d1:0", "d1:1"]
    assert all(c.country == "IT" and c.programme_ids == ["IT-PI-01"] and c.retrieved == "2026-11-18" for c in chunks)
    assert all(len(c.text) >= 40 for c in chunks)        # the lone "7" was dropped


# ---- index ----------------------------------------------------------------------------------------------------
@pytest.fixture
def index():
    idx = DocIndex(FakeEmbedder())
    idx.build([
        chunk("The application fee for non-EU applicants is 10 euro paid online.", "pisa", "IT", ["IT-PI-01"]),
        chunk("Tuition for the Informatics master is 6000 euro per semester for third country students.", "tum", "DE", ["DE-TUM-01"]),
        chunk("Minimum financial means for the Italian study visa is 10179.85 euro per year.", "itvisa", "IT", []),
        chunk("Applicants to the Data Science programme must submit a motivation letter.", "pisa2", "IT", ["IT-PI-02"]),
    ])
    return idx


def test_search_ranks_the_matching_chunk_first(index):
    hits = index.search("application fee non-EU applicants", min_score=0.1)
    assert hits[0].chunk.doc_id == "pisa" and hits[0].score > hits[-1].score


def test_country_filter_excludes_other_countries(index):
    hits = index.search("euro per year per semester fee", country="DE", min_score=0.0)
    assert {h.chunk.country for h in hits} == {"DE"}


def test_programme_filter_keeps_that_programme_and_country_level_docs(index):
    ids = {h.chunk.doc_id for h in index.search("euro fee motivation letter visa", country="IT", programme_id="IT-PI-01", min_score=0.0)}
    assert ids == {"pisa", "itvisa"}                      # not pisa2 (another programme), not tum (another country)


def test_min_score_and_empty_index(index):
    assert index.search("quantum chromodynamics lagrangian", min_score=0.5) == []
    assert DocIndex(FakeEmbedder()).search("anything") == []


answer_plain = partial(answer_from_docs, fusion=False)   # the older tests check one model call, no query expansion


# ---- answer verification --------------------------------------------------------------------------------------
HIT = Hit(chunk=chunk("Tuition for the Informatics master is 6,000 euro per semester\nfor third country students."), score=0.8)


def draft(**kw):
    base = dict(found=True, answer="Tuition is 6000 euro per semester.", citations=[{"passage": 1, "quote": "6,000 euro per semester"}])
    base.update(kw)
    return AnswerDraft(**base)


def test_verified_answer_gets_a_numbered_citation_with_source_and_date():
    a = verify_draft(draft(), [HIT])
    assert a.found and a.citations[0].n == 1 and "https://example.org/d1" in a.citations[0].label()
    assert "downloaded 2026-11-18" in a.citations[0].label() and ", p. 3" in a.citations[0].label()


def test_quote_matching_ignores_case_line_breaks_and_curly_quotes():
    h = Hit(chunk=chunk("The student\u2019s fee is 97 euro\nper semester."), score=0.9)
    a = verify_draft(draft(answer="The fee is 97 euro.", citations=[{"passage": 1, "quote": "STUDENT'S fee is 97 euro per semester"}]), [h])
    assert a.found


def test_invented_quote_is_dropped_and_the_answer_refused():
    a = verify_draft(draft(citations=[{"passage": 1, "quote": "tuition is waived for all students"}]), [HIT])
    assert not a.found and a.text == NOT_IN_DOCS and "none of the quotes" in a.refusal_reason and "verified" in a.refusal_reason
    assert a.dropped and "quote not found" in a.dropped[0]


def test_number_not_in_the_cited_passage_is_refused():
    a = verify_draft(draft(answer="Tuition is 7000 euro per semester."), [HIT])
    assert not a.found and "7000" in a.refusal_reason


def test_number_formats_do_not_cause_false_refusals():
    assert verify_draft(draft(answer="Tuition is 6000 euro per semester."), [HIT]).found        # 6,000 in the passage
    h = Hit(chunk=chunk("Means required: 10.179,85 euro per year."), score=0.9)
    assert verify_draft(draft(answer="You need 10,179.85 euro.", citations=[{"passage": 1, "quote": "10.179,85 euro per year"}]), [h]).found


def test_bad_citations_are_dropped_but_good_ones_survive():
    cites = [{"passage": 9, "quote": "x"}, {"passage": 1, "quote": "6,000 euro per semester"},
             {"passage": 1, "quote": " ".join(["word"] * 40)}]
    a = verify_draft(draft(citations=cites), [HIT])
    assert a.found and len(a.citations) == 1 and len(a.dropped) == 2


def test_not_found_is_an_honest_refusal_with_sources():
    a = verify_draft(AnswerDraft(found=False, answer="", citations=[]), [HIT])
    assert not a.found and a.text == NOT_IN_DOCS and a.suggested_sources == ["https://example.org/d1"]


def test_answer_from_docs_does_not_call_the_model_when_nothing_is_similar(index):
    model = FakeModel([])
    a = answer_plain(model, index, "quantum chromodynamics lagrangian", min_score=0.5)
    assert not a.found and model.log == [] and "no passage" in a.refusal_reason
    assert a.suggested_sources                               # still points somewhere useful


def test_answer_from_docs_end_to_end(index):
    model = FakeModel([ok({"found": True, "answer": "The application fee is 10 euro.",
                           "citations": [{"passage": 1, "quote": "fee for non-EU applicants is 10 euro"}]})])
    a = answer_plain(model, index, "application fee for non-EU applicants", country="IT", programme_id="IT-PI-01", min_score=0.1)
    assert a.found and a.citations[0].chunk_id == "pisa:0"
    sent = model.log[0]["messages"]
    assert "Never state a number" in sent[0][1] and "[1]" in sent[1][1] and "application fee" in sent[1][1]
    assert model.log[0]["config"]["metadata"]["programme_id"] == "IT-PI-01"


# ---- manifest and ingest --------------------------------------------------------------------------------------
def test_manifest_is_consistent_with_the_records():
    manifest = load_manifest()
    assert len({m.doc_id for m in manifest}) == len(manifest)
    pids = {p.id for p in load_programmes()}
    sids = {s.id for s in load_scholarships()}
    for m in manifest:
        assert m.url.startswith("https://") and set(m.programme_ids) <= pids and set(m.scholarship_ids) <= sids, m.doc_id
        assert all(pid.startswith(m.country + "-") for pid in m.programme_ids), m.doc_id


def test_build_chunks_reports_missing_and_indexed_files(tmp_path):
    manifest = [src("have"), src("lack")]
    (tmp_path / "have.txt").write_text("Official admission text about the programme requirements. " * 10, encoding="utf-8")
    (tmp_path / "have.meta.json").write_text(json.dumps({"retrieved": "2026-11-01"}), encoding="utf-8")
    chunks, report = build_chunks(manifest, tmp_path)
    assert chunks and chunks[0].retrieved == "2026-11-01"
    assert [(r["doc_id"], r["status"]) for r in report] == [("have", "indexed"), ("lack", "MISSING FILE")]


def test_two_indexes_on_the_same_folder_can_be_open_together(tmp_path):
    a = DocIndex(FakeEmbedder(), path=str(tmp_path / "q"))
    a.build([chunk("Some official text about application deadlines and fees for applicants.")])
    b = DocIndex(FakeEmbedder(), path=str(tmp_path / "q"))       # no folder lock: both stay open and both work
    assert a.count() == b.count() == 1 and b.search("application deadlines fees", min_score=0.0)


def test_model_must_return_every_field():
    with pytest.raises(Exception):
        AnswerDraft(found=True, citations=[])                    # answer left out: rejected, so ask_json asks again


def test_refusal_says_why_and_keeps_the_models_draft():
    a = verify_draft(AnswerDraft(found=True, answer="Some claim.", citations=[]), [HIT])
    assert not a.found and "no supporting quotes" in a.refusal_reason and a.model_draft["found"] is True
    b = verify_draft(AnswerDraft(found=True, answer="  ", citations=[{"passage": 1, "quote": "6,000 euro per semester"}]), [HIT])
    assert not b.found and "no answer text" in b.refusal_reason


def test_context_line_reaches_the_model(index):
    model = FakeModel([ok({"found": False, "answer": "", "citations": []})])
    answer_plain(model, index, "application fee non-EU applicants", min_score=0.1, context="Pisa: MSc Computer Science")
    assert "The question is about: Pisa: MSc Computer Science" in model.log[0]["messages"][1][1]


def test_bot_check_pages_are_recognised_and_never_indexed(tmp_path):
    page = "<html><h1>Access temporarily restricted</h1><p>Your traffic to this service was classified as potentially automated. Incident ID: 123</p></html>"
    assert looks_blocked(page)
    assert not looks_blocked("Application fee for non-EU applicants is 10 euro. " * 200)   # long real text with no marker
    (tmp_path / "blocked.html").write_text(page, encoding="utf-8")
    chunks, report = build_chunks([src("blocked")], tmp_path)
    assert chunks == [] and report[0]["status"] == "BLOCKED PAGE" and "save the real page by hand" in report[0]["fix"]


def test_prompt_asks_for_complete_answers_and_scope_filtering():
    from scholarpath.prompts import ANSWER_DOCS_SYSTEM
    assert "every option" in ANSWER_DOCS_SYSTEM and "different school" in ANSWER_DOCS_SYSTEM


def test_evidence_beats_the_models_found_flag():
    """A model that lists good quotes but sets found=false is not refused: the verified quotes decide."""
    a = verify_draft(AnswerDraft(found=False, answer="Tuition is 6000 euro per semester.",
                                 citations=[{"passage": 1, "quote": "6,000 euro per semester"}]), [HIT])
    assert a.found and a.citations


def test_answer_keeps_the_exact_prompt_for_debugging(index):
    model = FakeModel([ok({"citations": [], "answer": "", "found": False})])
    a = answer_plain(model, index, "application fee non-EU applicants", min_score=0.1, context="Pisa: MSc CS")
    assert not a.found and "Passages:" in a.prompt and "Question: application fee" in a.prompt
    assert "citations" in ANSWER_DOCS_SYSTEM_TEXT and ANSWER_DOCS_SYSTEM_TEXT.index("citations") < ANSWER_DOCS_SYSTEM_TEXT.index("found")


# ---- RAG-Fusion -----------------------------------------------------------------------------------------------
from scholarpath.rag.fusion import expand_queries, rrf


def test_rrf_rewards_chunks_that_appear_in_several_rankings():
    scores = rrf([["a", "b", "c"], ["b", "d"]])
    assert max(scores, key=scores.get) == "b" and scores["a"] > scores["c"]


def test_expand_queries_keeps_the_question_first_and_removes_duplicates():
    m = FakeModel([ok({"queries": ["IELTS band", "ielts band", "TOEFL iBT score", "extra one", "extra two"]})])
    qs = expand_queries(m, "which english test?")
    assert qs[0] == "which english test?" and qs[1:3] == ["IELTS band", "TOEFL iBT score"] and len(qs) == 4


def test_a_failed_expansion_falls_back_to_the_plain_question():
    assert expand_queries(FakeModel([]), "which english test?") == ["which english test?"]   # no reply at all: model error


@pytest.fixture
def lang_index():
    idx = DocIndex(FakeEmbedder())
    idx.build([
        chunk("Language certificates: general information about accepted tests and English proof for applicants.", "gen", "DE", [], n=0),
        chunk("IELTS Academic overall band 6.5 certificate for master applicants.", "gen", "DE", [], n=1),
        chunk("Student fee per semester is paid at enrolment.", "gen", "DE", [], n=2),
    ])
    return idx


def test_fusion_finds_a_chunk_the_plain_question_misses(lang_index):
    plain = lang_index.search("which English test is accepted", k=1, min_score=0.0)
    assert plain[0].chunk.chunk_id == "gen:0"
    fused = lang_index.search_fused(["which English test is accepted", "IELTS Academic band"], k=2, min_score=0.0)
    assert {h.chunk.chunk_id for h in fused} == {"gen:0", "gen:1"} and all(h.rrf for h in fused)


def test_answer_from_docs_with_fusion_uses_the_expanded_queries(lang_index):
    model = FakeModel([ok({"queries": ["IELTS Academic band"]}),
                       ok({"citations": [{"passage": 2, "quote": "IELTS Academic overall band 6.5"}],
                           "answer": "IELTS Academic with an overall band of 6.5 is accepted.", "found": True})])
    a = answer_from_docs(model, lang_index, "which English test is accepted", country="DE", min_score=0.0, k=2)
    assert a.queries == ["which English test is accepted", "IELTS Academic band"]
    assert a.found and a.citations[0].chunk_id == "gen:1"


def test_over_long_quotes_are_shortened_not_dropped():
    words = [f"term{i}" for i in range(40)]
    h = Hit(chunk=chunk("Intro. " + " ".join(words) + " end."), score=0.9)
    a = verify_draft(AnswerDraft(found=True, answer="The text lists terms.", citations=[{"passage": 1, "quote": " ".join(words)}]), [h])
    assert a.found and a.citations[0].quote.endswith("[...]") and len(a.citations[0].quote.split()) == 31


# ---- the saved index can be shared by several programs at once ------------------------------------------------------
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_saved_index_round_trips_through_files(tmp_path):
    a = DocIndex(FakeEmbedder(), path=tmp_path / "idx")
    a.build([chunk("Student fee per semester is paid at enrolment.", "x", n=0), chunk("IELTS Academic overall band 6.5.", "x", n=1)])
    assert {p.name for p in (tmp_path / "idx").iterdir()} == {"chunks.jsonl", "vectors.npy", "meta.json"}   # no leftover temp files
    b = DocIndex(FakeEmbedder(), path=tmp_path / "idx")
    assert b.count() == 2
    top = b.search("IELTS band", k=1, min_score=0.0)[0]
    assert top.chunk.chunk_id == "x:1" and top.score == a.search("IELTS band", k=1, min_score=0.0)[0].score


def test_another_program_rebuilding_is_picked_up_without_a_restart(tmp_path):
    reader = DocIndex(FakeEmbedder(), path=tmp_path / "idx")
    writer = DocIndex(FakeEmbedder(), path=tmp_path / "idx")
    writer.build([chunk("Old text about the application fee.", "old", n=0)])
    assert reader.count() == 1 and reader.search("application fee", min_score=0.0)[0].chunk.doc_id == "old"
    writer.build([chunk("New text about visa funds per month.", "new", n=0), chunk("More new text about visa funds.", "new", n=1)])
    assert reader.count() == 2 and reader.search("visa funds", min_score=0.0)[0].chunk.doc_id == "new"


def test_an_index_built_with_another_embedding_size_is_rejected_with_a_clear_message(tmp_path):
    class Wide(FakeEmbedder):
        dim = 64
    DocIndex(Wide(), path=tmp_path / "idx").build([chunk("Some official text about fees for applicants.")])
    with pytest.raises(RuntimeError, match="Rebuild the index"):
        DocIndex(FakeEmbedder(), path=tmp_path / "idx")


def test_several_processes_can_open_and_search_the_same_index_at_once(tmp_path):
    held_open = DocIndex(FakeEmbedder(), path=tmp_path / "idx")           # this program keeps the index open throughout
    held_open.build([chunk("IELTS Academic overall band 6.5 for master applicants.", "tum", "DE", n=0)])
    script = ("import sys\n"
              "from tests.test_rag import FakeEmbedder\n"
              "from scholarpath.rag.index import DocIndex\n"
              "idx = DocIndex(FakeEmbedder(), path=sys.argv[1])\n"
              "print(idx.count(), idx.search('IELTS band', min_score=0.0)[0].chunk.doc_id)\n")
    procs = [subprocess.Popen([sys.executable, "-c", script, str(tmp_path / "idx")], cwd=ROOT, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) for _ in range(3)]
    results = [p.communicate(timeout=60) + (p.returncode,) for p in procs]
    for out, err, code in results:
        assert code == 0 and out.strip() == "1 tum", err[-300:]            # no "already accessed" error, anywhere
    assert held_open.count() == 1


def test_two_memory_stores_can_share_one_file(tmp_path):
    from scholarpath.memory import MemoryStore
    a, b = MemoryStore(tmp_path / "m.sqlite"), MemoryStore(tmp_path / "m.sqlite")
    a.put("u", "k1", 1)
    b.put("u", "k2", 2)
    assert a.get("u", "k2") == 2 and b.get("u", "k1") == 1


def test_scholarship_retrieval_can_filter_to_scholarship_documents():
    idx = DocIndex(FakeEmbedder())
    idx.build([
        Chunk(chunk_id="daad:0", doc_id="daad", text="DAAD STEM scholarship for Master's students provides a monthly stipend and insurance.",
              title="DAAD STEM", url="https://daad.de/stem", doc_type="scholarship", country="DE"),
        Chunk(chunk_id="emjm:0", doc_id="emjm", text="Erasmus Mundus Joint Masters scholarships contribute to travel visa and living allowance.",
              title="Erasmus Mundus", url="https://europa.eu/emjm", doc_type="scholarship", country="DE"),
        Chunk(chunk_id="admission:0", doc_id="admission", text="Applicants need a bachelor's degree and an English language certificate.",
              title="Admission", url="https://university.example/admission", doc_type="admission", country="DE"),
    ])
    hits = idx.search_fused([
        "DAAD scholarships for international Master's students eligibility and benefits",
        "Erasmus Mundus Joint Masters scholarship coverage and application",
    ], k=8, doc_types=["scholarship"], min_score=0.0)
    assert {hit.chunk.doc_id for hit in hits} == {"daad", "emjm"}
