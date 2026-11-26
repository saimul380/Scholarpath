# Final submission stability patch (v18)

This is a narrow, low-risk patch on top of v17. No graph routing, LLM, RAG, profile extraction, recommendation, frontend, or LangSmith configuration was changed.

## Fee-audit corrections
- If a tuition amount is missing but a stored programme note explicitly says tuition is separately charged to non-EU students, report **charged; amount not verified** rather than only `Missing`.
- A stored `0` is no longer presented as independently verified. If the note explicitly says there is no tuition, the output says the note states no tuition but still discloses that non-EU applicability and the target intake were not independently rechecked.
- A `0` without explicit no-tuition evidence is labelled **recorded; not independently verified**.
- The record's `last_verified` date is labelled as record metadata, not proof that every fee field was officially re-verified on that date.
- Added focused regression tests for the above cases.

## Validation
- Focused tests: `pytest -q tests/test_database_audit.py` — 4 passed.
- Loaded catalogue: 24 total programmes, 21 German programmes.
- Direct audit renderer check: emitted 21 German programme rows.
- TH Ingolstadt now reports: `Tuition charged to non-EU students; amount not verified`, based on its stored note; exact amount remains unknown.
- Full test suite could not be collected in this packaging environment because `langchain_core` and `qdrant_client` are not installed. The project owner previously ran 175 tests successfully on v17. Run `uv run --python 3.13 pytest -q` on the Windows project environment for final confirmation after this patch.

## Scope / safety
- No fee amount was invented or externally asserted as verified.
- No programme record was removed or added.
- No `.env`, `.venv`, `node_modules`, caches, compiled Python files, or `outbox` files are included in the ZIP.
- LangSmith tracing settings are unchanged.
