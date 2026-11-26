# ScholarPath demo walkthrough

## Before the demo

1. Confirm the local `.env` has the required model credentials and desired LangSmith settings.
2. Build the RAG index if the demo includes document-grounded questions.
3. Run the backend and frontend in separate terminals.
4. Open the frontend and `http://127.0.0.1:8000/docs` in browser tabs.
5. Have the latest automated test and frontend build results available.

## Suggested walkthrough

1. **Project overview.** Explain the React frontend, FastAPI adapter, existing LangGraph assistant, RAG/Qdrant, structured data, and deterministic tools.
2. **FastAPI.** Show `/docs`, `/api/health`, and the request schema for `/api/chat`. Explain that FastAPI calls the existing assistant rather than implementing a second chatbot.
3. **Profile handling.** Start without a shared profile. Show that the assistant asks for missing academic information rather than inventing CGPA, English scores, or budget.
4. **Recommendations.** Ask for suitable MSc programmes and show how the assistant communicates requirements, costs, and uncertainty.
5. **Database audit.** Ask for a complete Germany programme audit. Explain that stored values, missing values, and future-intake verification caveats are kept distinct.
6. **RAG and sources.** Ask a question supported by an indexed official document and show the source/citation details.
7. **Human approval workflow.** If the approval path is included in the live demo, show the pending approval and the approve/reject flow.
8. **Honest limitations.** Explain that catalogue coverage and verification depth vary by programme and intake. The current API adapter is for local demonstration/development and is not yet a secured public production API.

## Useful demo endpoints

- Swagger UI: `http://127.0.0.1:8000/docs`
- Health: `http://127.0.0.1:8000/api/health`
- OpenAPI schema: `http://127.0.0.1:8000/openapi.json`
