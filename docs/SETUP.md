# Setup and run guide

For the current end-to-end setup, follow the root [README](../README.md).

## Windows PowerShell quick start

From the repository root:

```powershell
uv sync --python 3.13
Copy-Item .env.example .env   # only if .env does not already exist
uv run --python 3.13 pytest -q
uv run --python 3.13 python scripts/validate_data.py
```

Add model-provider credentials to `.env`. Never commit or share `.env`.

Build the local RAG index when the source documents are available:

```powershell
uv run --python 3.13 python scripts/build_index.py
```

Start the backend in Terminal 1:

```powershell
uv run --python 3.13 uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Start the frontend in Terminal 2:

```powershell
cd frontend
npm ci
npm run dev
```

Open the Vite URL shown in the terminal. FastAPI's interactive API documentation is available at `http://127.0.0.1:8000/docs`.

For API request/response examples and current limitations, see [API documentation](API.md). For Windows environment recovery, see [WINDOWS_SETUP.md](WINDOWS_SETUP.md).
