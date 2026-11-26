"""FastAPI adapter for the existing ScholarPath Assistant.

Run from the project root:
    uv run uvicorn api.main:app --reload
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from scholarpath.app import make_assistant

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    thread_id: str = Field(min_length=1, max_length=128)
    profile: dict[str, Any] | None = None


class ApprovalRequest(BaseModel):
    thread_id: str = Field(min_length=1, max_length=128)
    decision: str = Field(pattern="^(approve|reject)$")
    edited_body: str | None = Field(default=None, max_length=20000)


def turn_payload(turn: Any) -> dict[str, Any]:
    return {
        "reply": turn.reply,
        "interrupt": turn.interrupt,
        "path": turn.path,
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    # One Assistant instance per API process. Reuses the existing assembly function.
    # Do not run another process using the same local Qdrant index at the same time.
    app.state.assistant = make_assistant(user_id="local-student")
    yield
    # Assistant's SQLite connections are owned by the existing Assistant class.


app = FastAPI(
    title="ScholarPath API",
    version="0.1.0",
    description="HTTP adapter around the existing ScholarPath assistant.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    assistant = getattr(app.state, "assistant", None)
    return {"status": "ok" if assistant is not None else "starting"}


@app.post("/api/chat")
def chat(request: ChatRequest):
    assistant = getattr(app.state, "assistant", None)
    if assistant is None:
        raise HTTPException(status_code=503, detail="ScholarPath assistant is not ready.")
    try:
        message = request.message.strip()
        # Only explicitly saved profile fields from the UI are supplied as context.
        # Keep the original user question intact and never invent missing profile values.
        if request.profile:
            p = request.profile
            facts = []
            for key, label in (("name", "Name"), ("degree", "Degree"), ("field_of_study", "Field of study"),
                               ("cgpa", "CGPA"), ("cgpa_scale", "CGPA scale"), ("nationality", "Nationality"),
                               ("english_test", "English test"), ("english_score", "English score"),
                               ("preferred_countries", "Preferred countries"), ("annual_budget", "Annual budget EUR")):
                value = p.get(key)
                if value is not None and str(value).strip():
                    facts.append(f"{label}: {str(value).strip()}")
            if facts:
                message = "[Student profile explicitly saved by the user; use only these facts and do not infer missing values]\n" + "\n".join(facts) + "\n\n[User's question]\n" + message
            else:
                # A new chat must not silently inherit stale profile values from an old backend thread.
                # The student can explicitly share My Profile or type their facts in the message.
                message = "[NO PROFILE SHARED FROM MY PROFILE IN THIS CHAT]\n" + message
        else:
            message = "[NO PROFILE SHARED FROM MY PROFILE IN THIS CHAT]\n" + message
        turn = assistant.ask(message, thread_id=request.thread_id)
        return turn_payload(turn)
    except Exception as exc:
        # Keep internal exception details in the server terminal, not in the browser.
        print(f"[ScholarPath API] chat failed: {type(exc).__name__}: {exc}")
        raise HTTPException(
            status_code=500,
            detail=f"ScholarPath could not process this message ({type(exc).__name__}). Check the API terminal.",
        ) from exc


@app.get("/api/pending/{thread_id}")
def pending(thread_id: str):
    assistant = getattr(app.state, "assistant", None)
    if assistant is None:
        raise HTTPException(status_code=503, detail="ScholarPath assistant is not ready.")
    try:
        return {"interrupt": assistant.pending(thread_id)}
    except Exception as exc:
        print(f"[ScholarPath API] pending check failed: {type(exc).__name__}: {exc}")
        raise HTTPException(status_code=500, detail="Could not check pending approval.") from exc


@app.post("/api/approval")
def approval(request: ApprovalRequest):
    assistant = getattr(app.state, "assistant", None)
    if assistant is None:
        raise HTTPException(status_code=503, detail="ScholarPath assistant is not ready.")
    decision: str | dict[str, str] = request.decision
    if request.decision == "approve" and request.edited_body is not None:
        decision = {"decision": "edit", "body": request.edited_body}
    try:
        turn = assistant.resume(decision, thread_id=request.thread_id)
        return turn_payload(turn)
    except Exception as exc:
        print(f"[ScholarPath API] approval failed: {type(exc).__name__}: {exc}")
        raise HTTPException(status_code=500, detail="Could not resume the approval workflow.") from exc
