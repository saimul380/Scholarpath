# ScholarPath v16 — targeted end-to-end audit fixes

Based on the v15 conversation audit:

1. **Preserve explicit EUR budgets.** Profile extraction now deterministically reads EUR amounts such as `€12,000`, `€15k`, and budget changes such as `from €9,000 to €15,000` (the final amount is treated as the new budget). This overrides a conflicting model-extracted budget.
2. **Remove the false €0 budget claim.** The compact priority renderer now receives the actual profile budget, displays the amount, and only shows the zero-budget warning when the budget really is zero.
3. **Do not truncate detailed recommendation requests.** A message that asks for admission requirements, tuition, semester contribution, living costs, deadlines and sources continues to use the full shortlist renderer even if it contains the word “prioritize”. The compact ranking view is reserved for ranking-only requests.
4. **Explain academic checks.** Shortlist output now includes the recorded CGPA rule detail alongside the English-test detail so an updated score can be evaluated transparently.
5. **Hide successful-retry internals.** Pydantic validation messages from a first model attempt are no longer appended to the student's answer when the structured-output retry succeeds.

## Validation

- Python compile check: passed.
- ZIP integrity check: passed after packaging.
- Full pytest suite could not be run in this build environment because external package downloads are unavailable. Run `uv run --python 3.13 pytest -q` locally after extracting this ZIP. Do not interpret the prior v15 result (168 passed) as a v16 test run.

LangSmith configuration and tracing code were not disabled or changed.
