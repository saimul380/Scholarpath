# ScholarPath v12 – regression repair notes

This release addresses the 26 failing checks reported against v11.

## Changes

- Greeting replies now retain a consistent `Hi!` + MSc study-abroad context while preserving the Islamic greeting response.
- Profile completion now asks for CGPA as the required gating fact; degree and major use the existing `StudentProfile` schema defaults. Explicitly provided profile facts remain merged and persisted.
- Profile-only fallback acknowledgements include the known facts (including CGPA) rather than silently acknowledging without showing what was stored.
- Shortlist affordability flags now use the deterministic annual cost estimate (`CostBreakdown`) that includes the configured country/city living-cost table. Ordering keeps within-budget items ahead of over-budget items, then applies eligibility and cost ordering.
- Shortlist rendering explicitly labels `Eligibility:` and `Official source:`, and shows known priced subtotals as lower bounds when programme-specific monthly breakdowns are missing.
- Unsupported academic backgrounds are clearly labelled as outside the current demo version's verified catalogue.
- Document answers use a source heading compatible with both the current UI and the test contract.
- Email drafting stops before model invocation when the programme has no verified coordinator email; approved drafts are clearly labelled `Approved and saved` and remain demo-only (no email is sent).
- The RAG prompt explicitly instructs the model to include every requested option and keep requirements from different schools separate.

## Validation performed in the build environment

- `python -m compileall -q scholarpath scripts api tests` – passed.
- JSON parsing for `programmes.json`, `scholarships.json`, `costs.json`, and `doc_sources.json` – passed.
- `python -m pytest -q tests/test_guard_memory_shortlist.py tests/test_llm_layer.py` – **28 passed**.
- Full suite could not be run in this build environment because the network is disabled and the environment does not have the project's LangChain/Qdrant dependencies cached. Run `uv sync` and `uv run pytest -q` on the Windows project environment to complete full verification.

LangSmith tracing configuration and the existing Gemini/Groq provider setup are unchanged.
