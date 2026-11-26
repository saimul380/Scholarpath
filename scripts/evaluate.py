"""Measure the document question answering on hand-written questions (needs your keys and the built index).

    uv run python scripts/evaluate.py

For each question in data/eval_questions.json: "answer" questions must produce a verified answer containing one of the expected
strings; "refuse" questions must be refused (the documents do not say). The result is saved to docs/eval_results.json.
Questions Q01-Q12 were written from the official pages; check the expected strings against the pages yourself.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scholarpath import llm
from scholarpath.app import load_index
from scholarpath.rag.answer import answer_from_docs
from scholarpath.records import load_programmes


def main() -> int:
    if not llm.has_key(llm.primary_id()):
        print("No model key found in .env: this evaluation needs the live model.")
        return 1
    index = load_index()
    if index is None:
        print("No document index yet: run Notebook 3, section 2, first.")
        return 1
    model = llm.build_model()
    programmes = {p.id: p for p in load_programmes()}
    questions = json.loads((ROOT / "data" / "eval_questions.json").read_text(encoding="utf-8"))
    rows = []
    print(f"{'id':5} {'expect':7} {'got':8} {'pass':5} question")
    for q in questions:
        p = programmes.get(q["programme_id"])
        ctx = f"{p.university}: {p.name}" if p else f"country {q['country']}"
        a = answer_from_docs(model, index, q["question"], country=q["country"], programme_id=q["programme_id"], context=ctx)
        text = (a.text + " " + " ".join(c.quote for c in a.citations)).lower()
        ok = (a.found and any(s.lower() in text for s in q["any_of"])) if q["expect"] == "answer" else (not a.found)
        rows.append({**q, "found": a.found, "pass": ok, "answer": a.text, "refusal_reason": a.refusal_reason,
                     "queries": a.queries, "citations": [c.label() for c in a.citations]})
        print(f"{q['id']:5} {q['expect']:7} {'answer' if a.found else 'refused':8} {'PASS' if ok else 'FAIL':5} {q['question'][:60]}")
    ans = [r for r in rows if r["expect"] == "answer"]
    ref = [r for r in rows if r["expect"] == "refuse"]
    summary = {"answer_questions_correct": f"{sum(r['pass'] for r in ans)}/{len(ans)}",
               "refusals_correct": f"{sum(r['pass'] for r in ref)}/{len(ref)}",
               "model": llm.primary_id(), "run_at": datetime.now().isoformat(timespec="seconds")}
    print("\n", summary)
    out = ROOT / "docs" / "eval_results.json"
    out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
    print("saved", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
