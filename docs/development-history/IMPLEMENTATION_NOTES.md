# ScholarPath implementation update

## Recommendation flow
- Shortlisting now ranks real programme records by preferred country, normalized study-field match, English requirement fit, and known budget fit.
- Country preferences remain respected. If no programme exists in the selected country, the shortlist explains that the current database has no match.
- Unknown subject-credit equivalence or missing admission details do not remove a programme from the shortlist.
- EEE/Electrical/Electronics is mapped to the `ee` field category; it is not silently treated as Computer Science.
- Recommendations explain why each programme may match the student's profile.

## Recommendation details
Each result now displays the programme/university, language and English requirement, preliminary eligibility checks, academic/prerequisite notes, tuition, living-cost benchmark and its caveat, application fee, known first-year cost or partial estimate, scholarships, intake/deadline, and an official university source link where one is recorded.

The response ends by telling the student to verify detailed admission requirements and current deadlines on the university's official website. It does not claim admission eligibility.

## Current dataset limitation
The uploaded `data/programmes.json` contains only four records: one German programme (TUM Informatics) and three Italian programme records (two Pisa and one Sapienza). The implementation does not invent additional programmes or their costs/IELTS requirements. Add verified programme records to `data/programmes.json` to broaden coverage.

## Validation
- Python source compilation: passed.
- Tests excluding `tests/test_graph.py` and `tests/test_rag.py`: 62 passed.
- The full suite could not be run in this Linux validation environment because the graph/RAG test imports require `langchain_core` and `qdrant_client`, which are not installed in this environment.
- Frontend production build was not verified; `npm ci` did not complete within the available validation window.

## Run locally
Backend (from the project root):
```powershell
uv run uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend (from `frontend`):
```powershell
npm ci
npm run dev
```

## Follow-up fixes from UI test (2026-11-21)
- Explicit `field_of_study` now overrides stale extracted category tags. This prevents a previous CSE profile tag from making an EEE profile look like Computer Science.
- Past programme and scholarship deadlines are no longer shown as upcoming suggested next steps. Past programme dates are labelled as previous-cycle deadlines, and the next intake is marked unconfirmed where applicable.
- Cost wording distinguishes a visa financial-proof benchmark from actual city living expenses and avoids presenting the subtotal as a complete budget.
- Application-fee output includes the recorded fee note and distinguishes an unconfirmed fee from a known amount.
- RAG answer instructions now distinguish general fee rules from subgroup-specific procedures and prohibit treating one university's fee as a country-wide fee.
- Validation: 46 focused tests passed; Python compilation passed. Full graph/RAG test collection still requires project dependencies (`langchain_core`, `qdrant_client`) in the environment.

## UI and conversation workspace update (2026-11-21)

- Removed the static right-side study snapshot panel from the chat screen; academic details are now managed in the editable My profile page.
- Added a locally persisted profile form (name, degree, field, CGPA/scale, nationality, English test/score, preferences and optional budget). Saved fields are sent as explicit context with chat requests; blank fields are omitted.
- Added locally persisted recent conversations with automatic titles, restore/open, rename and delete controls. Chat history, profile and shortlist are stored in this browser's localStorage; they are not synced between devices or accounts.
- Added source website links to programme cards in Explore programmes and My shortlist, using URLs already present in each programme record.
- Updated FastAPI chat request schema to accept the optional saved profile object.

Frontend build was not run in this environment because npm dependencies were not installed and the package registry request timed out. Python source compilation passed.

## Follow-up fixes (2026-11-22)
- Fixed the Explore/Shortlist frontend catalogue: it now uses the complete canonical `data/programmes.json` dataset instead of a stale four-record copy. Current catalogue: 24 records (21 Germany, 3 Italy); the country filter is generated from the dataset.
- Programme cards now prefer a recorded university programme page and otherwise link to the official DAAD programme listing; additional official sources remain available as secondary links.
- Added applicant-group-specific winter application periods for Dortmund ESE to the structured programme record and shortlist renderer: non-EU 1 March–15 June; EU 15 May–15 July. The raw RAG source text now includes the same dates and source links, with a warning to verify the intended intake year.
- Deadline references checked against DAAD My GUIDE, the DAAD merged programme PDF, and FH Dortmund's official deadline calendar on 2026-11-22.
- Python compilation passed. Frontend production build was not run because `frontend/node_modules` is absent in this environment. Rebuild the local RAG index after updating raw_docs: `uv run python scripts/build_index.py`.
- The Explore catalogue reflects all 24 records currently present in the project's canonical database; it does not claim that the database covers every MSc programme in Germany or Italy.


## DAAD application-period audit (2026-11-22)
- Rechecked the DAAD detail pages for the German programmes in the 24-record catalogue. Added explicitly published DAAD application periods to `application_periods` in both backend and frontend programme JSON.
- Periods are stored by semester and applicant group; yearless DAAD windows are labelled recurring and are not converted into a cycle-specific `deadline`. TH Ingolstadt dates retain the explicit 2026/27 calendar years.
- Added `raw_docs/daad-deadline-audit-2026-11-22.md` and updated programme-specific raw markdown deadline notes so RAG can retrieve the same dates. Added the audit document to `data/doc_sources.json`.
- DAAD pages that redirect to university sites (TU Ilmenau, OWL, TH Köln, HHU) do not expose exact dates in the DAAD excerpt; those remain explicitly unverified rather than guessed. University of Siegen DAAD URL returned 404 and remains flagged for source repair.
- After replacing the project, rebuild the RAG index with `uv run python scripts/build_index.py`.

## Explicit profile sharing and response quality update (2026-11-22)
- Profile form now separates **Save profile** from **Send profile to chat**. Saving persists the profile locally and keeps the user on the profile page; it does not share profile data with the assistant.
- Only the explicit **Send profile to chat** action enables profile context for the current conversation. New chats start with profile sharing disabled; chat-level sharing state is restored when reopening a chat.
- The chat header indicates when a profile has been shared with that conversation.
- Updated answer-generation guidance for professional, evidence-grounded replies: cost categories are separated, scholarship benefits/coverage are distinguished, and generic scholarship lists or unsupported grand totals are discouraged.
- Validation: Python compilation passed. 69 tests passed in the dependency-light test subset; 7 failed due existing test/data contract mismatches. Full graph/RAG test collection was blocked because `langchain_core` and `qdrant_client` are not installed. Frontend production build was not run because dependencies are not installed.

## Follow-up chatbot quality fixes (2026-11-22)

- Explicit `compare` requests now resolve the named programme records and render a side-by-side comparison rather than returning the generic top-five shortlist.
- Cost-breakdown requests now use the structured programme cost records. They separate tuition, application fee, semester/additional charges, uni-assist/VPD, German proof of funds, visa fee, insurance and travel; unknown amounts remain explicitly unverified. Requests for every programme render the full catalogue, not only the CSE shortlist.
- Scholarship questions with a known profile now use a profile-aware structured assessment: DAAD STEM and general Master's awards are marked as conditional pending Bangladesh-specific call checks; EPOS is excluded as a current match when the profile has fewer than two years' work experience; Erasmus Mundus is explained as a separate joint-programme route.
- Priority/ranking requests now return a concise top-three planning order rather than a generic RAG link list.
- A zero EUR annual budget is preserved as zero available funds and is not paraphrased as a preference for tuition-free study.
- Added focused output-quality tests. Python compilation and direct helper-level checks pass. Full pytest/graph execution could not be run in this environment because dependency installation requires network access and the package index was unavailable; frontend production build was not run.

## 2026-11-22: final response/UI polish pass

- Shortened shortlist, named-programme comparison, top-three priority and scholarship assessment outputs. Comparison now renders as compact programme blocks rather than a wide Markdown table that the frontend did not display well.
- Converted programme/cost/scholarship source references to Markdown links. Frontend message rendering now also linkifies plain URLs and normalizes escaped URL punctuation, so legacy/raw source URLs are clickable.
- Explore Programme cards no longer display the internal `not_confirmed` enum. They derive available semester labels from recorded DAAD application windows; missing tuition displays `Not verified`, while recorded zero tuition displays `No tuition`.
- Verified Emden/Leer Industrial Informatics against the official university page and DAAD listing on 2026-11-22. Updated both backend and frontend datasets: tuition €0, semester contribution approx. €400 (DAAD listing; confirm current amount), winter and summer intake, 3-semester duration, official recurring EU/non-EU deadlines, and official university programme URL. Updated its RAG raw document accordingly.
- Dataset validation: 24 programmes and 9 scholarships; passed.
- Focused chatbot output/data tests: 11 passed.
- Python compileall passed.
- Full test suite not completed: environment lacks `langchain_core` and `qdrant_client`; additional LLM-layer tests are sensitive to the local test/mock environment.
- Frontend production build not run because `frontend/node_modules` is absent. Run `npm ci` then `npm run build` in the frontend folder after extraction.
- Rebuild the RAG index after replacing this ZIP because the Emden raw document changed: `uv run python scripts/build_index.py`.
