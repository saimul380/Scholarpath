# ScholarPath HTTP API

The FastAPI application is defined in `api/main.py` and wraps the existing assistant assembled by `scholarpath.app.make_assistant()`. It does not implement a second chatbot.

Start the backend from the repository root:

```powershell
uv run --python 3.13 uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` for interactive Swagger documentation.

## Routes

| Method | Route | Description |
|---|---|---|
| `GET` | `/api/health` | Reports whether the assistant has started |
| `POST` | `/api/chat` | Sends a message to the existing assistant |
| `GET` | `/api/pending/{thread_id}` | Checks for a pending human-approval interrupt |
| `POST` | `/api/approval` | Approves/rejects or edits and resumes a pending workflow |

## Chat request

```http
POST /api/chat
Content-Type: application/json
```

```json
{
  "message": "Suggest some MSc Computer Science programmes in Germany.",
  "thread_id": "demo-session-001",
  "profile": null
}
```

`message` and `thread_id` are required. `profile` is optional and accepts the explicitly shared profile fields supported by the adapter.

The response contains the assistant turn fields:

```json
{
  "reply": "Assistant response...",
  "interrupt": null,
  "path": "..."
}
```

The exact `path` value depends on the assistant workflow. If an approval interrupt is pending, the client should preserve the `thread_id`, inspect `/api/pending/{thread_id}`, and submit the user's decision to `/api/approval`.

## Approval request

```json
{
  "thread_id": "demo-session-001",
  "decision": "approve",
  "edited_body": null
}
```

`decision` must be `approve` or `reject`. `edited_body` is optional and is used when submitting an edited approved message.

## Local frontend integration

The Vite development server proxies `/api/*` requests to `http://127.0.0.1:8000`. Start FastAPI and Vite in separate terminals. The browser frontend therefore uses the same HTTP API routes documented above.

## Current limitations

This adapter is a local demonstration/development integration, not a production public API. It currently uses one local assistant identity (`local-student`) and does not implement API-key authentication, per-customer data isolation, rate limiting, quotas, or deployment-specific HTTPS controls. Do not expose it directly to the public internet until those controls are implemented and tested.

The assistant uses local state/checkpoint files and a local Qdrant index. Run only one process against the same local embedded index/state unless the persistence architecture is deliberately changed and tested.
