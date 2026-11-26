import json

from scholarpath.config import DATA_DIR
from scholarpath.records import load_programmes


def test_eval_questions_are_well_formed():
    qs = json.loads((DATA_DIR / "eval_questions.json").read_text(encoding="utf-8"))
    pids = {p.id for p in load_programmes()}
    assert len({q["id"] for q in qs}) == len(qs) >= 10
    for q in qs:
        assert q["expect"] in ("answer", "refuse") and q["question"].endswith("?")
        assert q["programme_id"] is None or q["programme_id"] in pids
        assert (q["expect"] == "answer") == bool(q["any_of"])        # answers need expected strings, refusals need none
    assert {q["expect"] for q in qs} == {"answer", "refuse"}
