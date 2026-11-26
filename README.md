# ScholarPath

**AI-powered MSc study-abroad advisor** built with FastAPI, React, LangGraph, retrieval-augmented generation (RAG), and structured programme data.

ScholarPath helps students explore international master's programmes, understand admission requirements and costs, compare scholarships, and ask source-grounded questions. The assistant is designed to distinguish verified facts from missing or uncertain information rather than inventing fees, deadlines, or eligibility rules.

## Features

- Conversational study-abroad guidance through a React interface.
- LangGraph assistant workflow with conversation checkpoints and profile-aware context.
- Gemini primary model with configured fallback providers.
- RAG over locally indexed programme and scholarship documents using Qdrant.
- Structured programme, scholarship, and cost records.
- Admission, cost, scholarship, shortlist, and timeline tools.
- Human approval step for the existing email-draft workflow.
- FastAPI HTTP adapter with interactive OpenAPI/Swagger documentation.
- LangSmith tracing when enabled in the local environment.

## Architecture

```text
React + Vite frontend
        |
        | HTTP (/api/*)
        v
FastAPI adapter (api/main.py)
        |
        v
Existing ScholarPath assistant (scholarpath/)
        |
        +-- LangGraph workflow and memory/checkpoints
        +-- Gemini / configured fallback models
        +-- RAG + Qdrant document index
        +-- deterministic programme, cost and scholarship tools
        +-- JSON data and source documents
```

The FastAPI layer is an adapter around the existing `make_assistant()` entry point. The assistant logic is not reimplemented in the frontend.

## Technology stack

| Layer | Technology |
|---|---|
| Backend API | FastAPI, Uvicorn, Pydantic |
| Agent workflow | LangGraph |
| LLM providers | Gemini, Groq (optional Ollama fallback) |
| Retrieval | Qdrant, FastEmbed, LangChain |
| Frontend | React, Vite, Tailwind CSS |
| Persistence | SQLite checkpoints and memory |
| Observability | LangSmith (optional) |
| Python environment | `uv` |

## Requirements

- Python 3.13 (recommended; see `.python-version`)
- `uv`
- Node.js and npm
- API credentials for the model providers you intend to use

## Setup (Windows PowerShell)

Run commands from the repository root.

```powershell
# Install Python dependencies using the lockfile
uv sync --python 3.13

# Create your local environment file (only if it does not already exist)
Copy-Item .env.example .env

# Build the local document index when raw documents are available
uv run --python 3.13 python scripts/build_index.py

# Run automated tests
uv run --python 3.13 pytest -q
```

Add your provider credentials and optional LangSmith settings to `.env`. Never commit `.env` or share API keys. Keep `LANGSMITH_TRACING=true` if you want traces sent to the configured LangSmith project.

### Start the backend

From the repository root, in Terminal 1:

```powershell
uv run --python 3.13 uvicorn api.main:app --host 127.0.0.1 --port 8000
```

The API creates the assistant during application startup. Model credentials and the local document index must be configured as needed.

### Start the frontend

In Terminal 2:

```powershell
cd frontend
npm ci
npm run dev
```

Open the local Vite URL shown in the terminal (normally `http://localhost:5173`).

## API documentation

With the backend running:

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- OpenAPI schema: `http://127.0.0.1:8000/openapi.json`
- Health check: `http://127.0.0.1:8000/api/health`

Current API routes:

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/api/health` | Backend/assistant readiness |
| `POST` | `/api/chat` | Send a message to the assistant |
| `GET` | `/api/pending/{thread_id}` | Check a pending approval |
| `POST` | `/api/approval` | Resume the approval workflow |

See [`docs/API.md`](docs/API.md) for request examples and integration notes.

**Deployment/security note:** the current adapter is intended for local demonstration/development. It does not yet provide production API-key authentication, per-user isolation, rate limiting, or public deployment configuration. Do not expose it directly to the public internet without adding and testing those controls.

## Project structure

```text
.
├── api/                    # FastAPI application and HTTP routes
├── data/                   # Programme, scholarship and cost datasets
├── docs/                   # Setup, demo, data, RAG and API documentation
├── frontend/               # React + Vite user interface
├── notebooks/              # Industrial-training development notebooks
├── raw_docs/               # Source documents used to build the local RAG index
├── scripts/                # Indexing, validation, chat and evaluation scripts
├── scholarpath/            # Reusable assistant package (Python imports)
│   ├── rag/                 # Retrieval, indexing and answer verification
│   └── tools/               # Deterministic domain tools
├── tests/                  # Automated tests
├── .env.example            # Safe configuration template
├── pyproject.toml           # Python dependencies and project configuration
└── uv.lock                  # Locked Python dependency versions
```

The inner `scholarpath/` directory is the Python package imported by the application. It is intentionally named this way; renaming it would require changing Python imports and is not part of this cleanup.

## Data and verification notes

The catalogue currently contains 24 programme records and 9 scholarship records. The amount of verified information varies by record and intake. A record's presence does not imply that every fee, deadline, or requirement has been freshly verified for a future intake. The assistant should communicate missing data and source limitations explicitly.

## Demo

See [`docs/DEMO.md`](docs/DEMO.md) for a suggested walkthrough and [`docs/SUBMISSION.md`](docs/SUBMISSION.md) for the submission checklist.

## Development notes

- Do not commit `.env`, `.venv/`, `.state/`, `node_modules/`, build output, caches, or generated email outbox files.
- `raw_docs/` is retained in a local project copy for rebuilding the document index, but is excluded from Git by `.gitignore`.
- Install frontend dependencies with `npm ci`; `node_modules/` is generated locally.
- Run tests and a frontend production build before submission.

## Application Screenshots

### Main Chat Interface
![Main Chat Interface](/scholarpath/docs/screenshots/home.png)

### University Recommendations
![University Recommendations](/scholarpath/docs/screenshots/recommendations.png)

### Additional University Recommendations
![University Recommendations 2](/scholarpath/docs/screenshots/recommendations-2.png)

### Scholarship Recommendations
![Scholarship Recommendations](/scholarpath/docs/screenshots/scholarship-recommendations.png)

### RAG Answers with Citations
![RAG with Citations](/scholarpath/docs/screenshots/rag-sources.png)