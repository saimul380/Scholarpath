# Database-wide German fee audit fix (v17)

## What changed
- Added a deterministic `database_audit` workflow for exhaustive German programme fee audits.
- Audit requests are detected before the LLM router and question rewriter. They do not invoke profile extraction, ranking, or shortlist limits.
- The audit reads every `country == "DE"` record from `data/programmes.json`; the uploaded catalogue currently contains 21 German programmes out of 24 total.
- The audit shows stored non-EU tuition/year, semester contribution, monthly living estimate, programme-record source URLs, record verification status, and whether Winter Semester 2027/28 applicability is confirmed.
- `null` tuition is displayed as missing/not verified, never as €0.
- Semester charges that exist only inside a note are labelled as parsed from a note and not as a dedicated structured field.
- Living-cost notes are preserved so midpoints and derived estimates are not presented as official fixed totals.
- The audit does not use the student's budget, CGPA, IELTS, or other profile fields.

## Data limitations intentionally exposed
- `Programme.sources` is a programme-level list; the schema does not map a particular source URL to each fee field.
- Most fee fields do not contain a target-intake validity field, so Winter Semester 2027/28 is not asserted without explicit evidence.
- Some semester contribution amounts remain missing or unquantified.
- Some tuition amounts are `null` and require verification. The database values were not silently replaced with assumptions.

## Validation
- Confirmed that the loaded catalogue has 24 programmes, including 21 German programmes.
- Confirmed the audit renderer emits 21 programme rows, includes TUM's stored €12,000/year tuition and €97 semester student fee, Emden's €435.80 contribution, Augsburg's €180 contribution, and retains missing tuition values as missing.
- Python AST/compile validation is run during packaging.
- Full pytest could not be run in this environment because project dependencies `langchain_core` and `qdrant_client` are not installed. Run the full suite locally with `uv run pytest -q`.
