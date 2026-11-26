# ScholarPath frontend

React + Vite interface for the ScholarPath FastAPI-backed assistant.

## Run locally

Start the FastAPI backend from the repository root in a separate terminal:

```powershell
uv run --python 3.13 uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Then, from this directory:

```powershell
npm ci
npm run dev
```

Open the local URL printed by Vite (normally `http://localhost:5173`). The Vite development server proxies `/api/*` requests to the FastAPI backend.

## Production build

```powershell
npm run build
```

The generated `dist/` directory is build output and is not committed to source control.

For API routes and request/response examples, see [`../docs/API.md`](../docs/API.md).
