# ScholarPath v19 — final interaction and audit presentation fixes

- When the UI does not explicitly share a saved profile, the API marks that fact for the workflow. A bare recommendation request no longer silently reuses an old backend profile or asks the profile extractor to infer CGPA, IELTS, or budget.
- For a profile-free recommendation request, ScholarPath now responds conversationally, thanks the student, explains that it does not yet know their background, and directs them to **My Profile** → **Send profile to chat**. It also allows students to type profile facts directly in chat.
- Existing opt-in long-term profile reuse remains available for non-UI/CLI sessions; explicitly shared profile data continues to work.
- Germany's exhaustive fee audit now renders as compact vertical programme sections instead of a seven-column Markdown table. All 21 records and their fee/evidence/source/intake caveats remain included, without requiring horizontal scrolling.
- Corrected the graph test assertion to check for `database_audit` within a path step rather than requiring an exact path item.
- Added a test that guards the vertical audit presentation.

Validation in the build container: Python compilation passed. Full pytest could not be collected here because `langchain_core` and `qdrant_client` are not installed in this container. Frontend build could not be completed because `npm ci` did not finish installing Vite before timeout. Re-run the project's Windows checks with its existing `.venv` and run `npm ci` in `frontend` before `npm run build`.
