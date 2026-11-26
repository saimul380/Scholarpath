# Submission checklist

- [ ] `.env` contains local credentials and is not tracked by Git.
- [ ] `uv sync --python 3.13` completes successfully.
- [ ] `uv run --python 3.13 pytest -q` passes in the configured project environment.
- [ ] `uv run --python 3.13 python scripts/validate_data.py` reports valid data files.
- [ ] The local RAG index is built if document-grounded questions are part of the demo.
- [ ] FastAPI starts with `uv run --python 3.13 uvicorn api.main:app --host 127.0.0.1 --port 8000`.
- [ ] `http://127.0.0.1:8000/docs` opens and the health endpoint reports ready.
- [ ] The React frontend starts with `npm ci` and `npm run dev`.
- [ ] Chat, profile sharing, programme exploration, and the database audit have been manually checked in the browser.
- [ ] `npm run build` completes successfully from `frontend/`.
- [ ] `.env`, `.venv/`, `.state/`, `node_modules/`, `frontend/dist/`, caches, and `outbox/` are not committed.
- [ ] Review the rendered GitHub README and ensure no credentials or personal generated files are present.
- [ ] Rehearse the walkthrough in [DEMO.md](DEMO.md).
