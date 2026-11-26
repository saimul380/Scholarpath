# Audit Fixes v9 — Programme living-cost RAG and routing

Checked: 2026-11-23

## Root cause identified from LangSmith
The TU Dortmund question mentioned a "DAAD minimum". The deterministic router treated the bare word
"DAAD" as a scholarship signal, even though the question was about living costs. That changed the
intent to `scholarship_question`, which activated the scholarship-only document filter and removed the
TU Dortmund programme filter. As a result, the RAG answer step could not see the TU Dortmund cost
passages and returned "The documents I have do not say."

## Changes
- `scholarpath/routing.py`: a DAAD living-cost / monthly-budget question is no longer routed to the
  scholarship-only path unless it actually mentions scholarship/funding concepts. Explicit DAAD
  scholarship questions still route as scholarship questions.
- `scholarpath/rag/answer.py`: adds deterministic, programme-specific search vocabulary for TU Dortmund
  living-cost questions (€940 2021 survey average, €861 DAAD minimum, health insurance and semester fee)
  and Emden living-cost questions. These narrowly programme-filtered searches bypass the generic
  semantic score floor so relevant official passages are not discarded by wording mismatch.
- `scholarpath/prompts.py`: query expansion prompt now preserves explicit amounts, years, institution
  names and distinctions such as "minimum" vs "average".
- `data/doc_sources.json` and `raw_docs/`: added separate, correctly attributed official source records
  for Hochschule Emden/Leer living expenses, TU Dortmund Study Costs, and the DAAD TU Dortmund minimum.
  This corrects the Emden citation, which previously inherited the DAAD programme listing URL.

## Rebuild required
The three new source documents must be embedded into the local Qdrant index:
`uv run python scripts/build_index.py`

Then restart the API:
`uv run uvicorn api.main:app --host 127.0.0.1 --port 8000`

Keep LangSmith tracing enabled. No API keys or `.env` values are included in this ZIP.

## Validation
- Python compile check: passed.
- Routing regression checks: passed (DAAD living-cost query is not a scholarship query; explicit DAAD scholarship query remains one).
- Manifest JSON / source-file consistency checks: passed.
- Full pytest suite could not be run in the build environment because `qdrant_client` is not installed here.
  Run `uv run pytest tests/test_graph.py tests/test_rag.py -q` in the project's synced environment.
