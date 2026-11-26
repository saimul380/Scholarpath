# ScholarPath v5 fixes (2026-11-23)

## Fixed
- Explicit profile values in the latest student message now override stale/misread model-extracted CGPA, IELTS and work-experience values.
- Scholarship comparison requests are routed to scholarship comparison rather than the generic programme-comparison branch.
- Added a real Markdown scholarship comparison table with profile-fit, stipend, duration, tuition/cost coverage and deadline columns.
- Removed the hard-coded CGPA 3.80 from scholarship assessment; it now prints the actual profile value.
- Mixed requests asking for a university and scholarship are handled together instead of silently dropping one half.
- Single-best / lowest-living-cost requests return one evidence-backed option only when comparable monthly living-cost data exists; otherwise the assistant explicitly says the catalogue cannot establish the cheapest option rather than guessing.
- Added regression tests for profile overrides, scholarship comparison, mixed-intent detection and missing living-cost evidence.

## Validation
- `compileall` passed for `scholarpath` and `api`.
- Focused tests: 22 passed (`test_chatbot_output_quality.py`, `test_profile_extract_overrides.py`, `test_data_files.py`).
- `scripts/validate_data.py` passed: 24 programmes and 9 scholarships.
- Dataset warnings remain: living-cost values are entered for only 2 programmes; scholarship catalogue has 9 records and no fully detailed records. Therefore a reliable cheapest-city ranking and confirmed Bangladesh-specific scholarship eligibility cannot yet be claimed.
- Full test suite / graph integration tests were not run successfully in this environment because `qdrant_client` is not installed. The graph modules pass syntax compilation, but end-to-end route execution still needs testing in the project environment.
