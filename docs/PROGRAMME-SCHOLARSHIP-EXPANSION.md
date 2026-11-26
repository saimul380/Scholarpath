# ScholarPath programme and scholarship expansion

Last source review: 2026-11-21

## Dataset changes

- `data/programmes.json`: original records preserved; 16 requested German MSc programmes added; four additional DAAD-listed programmes added (Augsburg Software Engineering, TU Dortmund Data Science, TH Ingolstadt Artificial Intelligence, Heinrich Heine University Düsseldorf Artificial Intelligence and Data Science).
- `data/scholarships.json`: DAAD Master's study, DAAD STEM, DAAD EPOS, Erasmus Mundus Joint Masters and a narrowly scoped DAAD In-Country/In-Region IIT Delhi award added. Existing Italian and TUM scholarship records preserved.
- `data/doc_sources.json` and `raw_docs/`: scholarship summaries and programme-source documents added to the existing ingestion manifest. The scholarship summaries are designed for the existing RAG pipeline and carry official source URLs in their metadata.
- `scholarpath/graph.py` and `scholarpath/prompts.py`: scholarship questions have a distinct route intent and reuse the existing document-answer/RAG node. Natural conversation remains on the existing Gemini conversational route.
- `scholarpath/tools/shortlist.py`: CSE remains mapped through the CS prerequisite tag (to preserve the stale-interest-tag safeguard); verified AI/DS/SE programmes that accept computing backgrounds are also tagged `cs`. EEE maps to electrical, communications, embedded and automation tags. Civil and Pharmacy remain unsupported rather than receiving unrelated CS recommendations. Recommendations now include a preliminary match reason and scholarship source URL.

## Verification and status rules

A programme record uses the existing `needs_details` status when some details remain incomplete. `intake` is `not_confirmed` where the next intake cycle has not been checked. Current deadlines are not inferred from old cycles. Missing fees and requirements remain null and are rendered as "Not available in our database".

The RPTU ESY DAAD listing states a minimum CGPA of 3.5/4.0 or equivalent and recommends GRE. This is stored as a note rather than converting it into a universal Bangladesh CGPA equivalence. Hof AI & Robotics lists IELTS 6.5 and German A1. TUHH Information and Communication Systems lists IELTS 6.5. Frankfurt IT lists IELTS 5.5. TH Köln Automation & IT lists IELTS 6.0. Other numeric IELTS leads are stored only where confirmed by the DAAD listing excerpt used in this update.

The DAAD Study Scholarships – Master Studies for All Academic Disciplines entry gives EUR 992/month for funding beginning in 2027, insurance payments, travel allowance upon application, and EUR 460 annual study allowance. These are specific to that award entry, not a universal DAAD package. EPOS is limited to listed postgraduate courses and its entry states at least two years of professional experience. Erasmus Mundus scholarships contribute to participation costs, travel, visa and living allowance; the European Commission overview does not specify a universal monthly amount or deadline. The DAAD In-Region IIT Delhi award is explicitly India-based and must not be represented as funding for study in Germany.

## Rebuild the existing RAG index

From the project root, after installing dependencies:

```bash
uv sync
uv run python scripts/build_index.py
```

The script reads `data/doc_sources.json`, loads the corresponding `raw_docs/` files, chunks them, embeds them and writes the saved index under `.state/index`. The existing `DocIndex` uses an in-memory Qdrant client per process and a shared plain-file snapshot; no shared Qdrant local-storage lock is introduced.

Then start the API using the existing command:

```bash
uv run uvicorn api.main:app --reload
```

The API loads the saved index at startup. Rebuild the index after changing `raw_docs/` or `data/doc_sources.json`, then restart the API process.

## Test status for this update

The data, eligibility, cost, evaluation-data, shortlist, LLM-layer, scholarship and search/timeline test groups were run successfully in the available environment. The graph and RAG test modules could not be collected because `langchain_core`, `qdrant_client` and `langchain_text_splitters` are not installed in this execution environment. The full RAG embedding/index build was therefore not executed here. Do not treat the scholarship documents as live-searchable until the index rebuild above completes successfully.
