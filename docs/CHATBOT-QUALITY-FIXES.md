# ScholarPath chatbot quality fixes

Updated: 2026-11-21

## Changes

1. **Scholarship intent routing:** added a deterministic routing backstop for common wording such as “some scholarships”, “fully funded MSc”, DAAD, Erasmus Mundus, funding, stipend and grants. Explicit programme-search requests remain programme-search requests.
2. **Scholarship RAG scope:** scholarship questions search only `doc_type=scholarship`, do not inherit a destination-country filter (which could hide Erasmus Mundus), and use topic-anchored queries for DAAD and Erasmus Mundus. The retrieval score floor is disabled only within this constrained scholarship-document search so broad wording does not discard the relevant scholarship passages.
3. **Scholarship source coverage:** added separate DAAD STEM and DAAD EPOS source documents to the existing `doc_sources.json` manifest and `raw_docs` pipeline. The STEM record now points to the programme-specific DAAD call. DAAD awards remain separate; amounts and conditions are not treated as universal.
4. **IELTS matching:** IELTS and IELTS Academic are treated as equivalent test-name variants during deterministic eligibility checks. The numeric minimum remains exact: an IELTS 6.5 does not meet a verified IELTS Academic 7.0 requirement.
5. **Recommendation clarity:** recommendations now display the student's English eligibility result, not only the programme's published minimum.
6. **German cost handling:** a figure explicitly described as German visa proof-of-funds is no longer included as a city-specific living-cost estimate or as part of an estimated annual cost. The recommendation labels living cost as unavailable and directs the student to check the current visa proof requirement separately.

## Source verification note

The DAAD listing for TU Ilmenau's MSc Communications and Signal Processing states IELTS Academic 7 and English C1. Therefore, the prior recommendation's IELTS 7 was not a database error; an applicant with IELTS 6.5 is below that stated minimum. The current DAAD page also lists the programme as four semesters, winter intake, no tuition fee, and an approximate semester contribution; current application periods must be checked on the programme portal.

## Rebuild requirement

After replacing the project folder, install dependencies and rebuild the existing RAG index so the newly added DAAD STEM and EPOS Markdown documents are embedded and searchable:

```bash
uv sync
uv run python scripts/build_index.py
```

Do not copy a local Qdrant storage directory between processes. The project uses saved index files and process-local in-memory Qdrant instances.

## Tests executed in the implementation environment

- `python -m compileall -q scholarpath tests`: passed.
- Selected deterministic suites: 55 passed.
- `python scripts/validate_data.py`: passed; 24 programmes and 9 scholarships validated.
- Full test collection and live Qdrant/RAG execution were not completed because this environment lacked `langchain_core` and `qdrant_client`; `uv sync --dev` could not download dependencies because package-index connections timed out. The added RAG filtering test is included for execution after local dependency installation.


## Conversation/profile correctness update

7. **Profile is required before recommendations:** a programme-search request with no profile now asks for the student's degree, subject/major and CGPA (plus English-test score if available). It does not fabricate an EEE/CSE background or use the `StudentProfile` schema defaults as evidence.
8. **Conversation isolation:** saved profile memory is scoped to the chat thread. The checkpoint and memory namespace were versioned (`scholarpath-v2`) so old shared demo profiles/checkpoints cannot silently leak into new conversations.
9. **Cleaner scholarship answers:** verified RAG answers are requested as concise summaries with grouped bullets. The chat shows distinct official source links instead of a long dump of repeated quotations. Unsupported/unknown details are omitted.
10. **Cleaner programme cards in chat:** unavailable IELTS, tuition, application fee, intake and deadline fields are omitted. English eligibility is shown only when the student's score can actually be compared with a recorded requirement. Unknown scholarship matches are omitted. Visa proof of funds is not presented as tuition or living cost.

## Additional checks

- Python syntax compilation for `scholarpath` and `tests`: passed after this update.
- Full pytest could not be collected in this environment because `langchain_core` and `qdrant_client` are not installed. Offline dependency installation also stopped because the `onnxruntime` wheel was not cached and network access was unavailable. Do not treat the integration suite as passed until run locally after `uv sync`.
