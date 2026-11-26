# ScholarPath v11 — budget and comparison fixes

Based on the v10 showcase build and the user's acceptance-test transcripts.

## Changes

- Budget-aware shortlist output now shows a source-backed monthly living-cost estimate/range, an estimated annual total where the stored data supports it, and an affordability assessment for the supplied annual budget.
- Annual estimates include recorded annual tuition, 12 months of the supported living-cost estimate, and annualize a recorded per-semester contribution over two semesters. The output explicitly says this assumes the same fee in both semesters and must be verified. Missing semester contributions are excluded and flagged.
- Emden's living-cost component note is converted to a clearly labelled calculated range (€670–€920/month); the response states this is not an official all-in university total.
- German visa proof of funds (€11,904/year in the stored source note) is shown as a separate financial-evidence benchmark, not misrepresented as typical living costs.
- Programmes with incomplete/unknown cost data are no longer ranked as cheapest merely because their known subtotal is low or zero.
- Generic "compare the two cheapest from the programmes you recommended" requests are routed to the current shortlist rather than matching a generic phrase such as "Data Science" to an unrelated catalogue record.
- Comparison tables now include annual tuition, semester fee, monthly living cost, estimated annual total, English requirement, admission requirements, and application deadline; unknowns remain labelled.
- Corrected the invalid `doc_type: costs` value in `data/doc_sources.json` to `fees`, and rewrote the file as UTF-8 without BOM.

## Verification

- `python -m compileall -q scholarpath` — passed.
- Focused tests: `python -m pytest -q tests/test_chatbot_output_quality.py tests/test_cost.py tests/test_eligibility.py tests/test_budget_comparison_regressions.py` — 36 passed.
- `data/doc_sources.json` — 36 records validated; all `doc_type` values are in the Pydantic schema's allowed set; UTF-8 without BOM.
- Full test suite was not run: dependency installation via `uv sync` timed out downloading `xxhash` from the package index in this environment. Run the full suite locally after `uv sync`.
- LangSmith configuration and tracing code were not changed. `.env` and API keys are not included in the ZIP.

## Important limitation

Affordability is an estimate based on the programme records. It is not a guarantee of admission, actual rent, visa approval, or complete cost coverage. If the programme's mandatory semester fee or another cost component is not verified, the output says so rather than inventing it.
