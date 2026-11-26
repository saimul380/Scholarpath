"""The model layer: one function to get a chat model (with a fallback), one to get trustworthy JSON.

    uv run python -m scholarpath.llm      # shows which model, fallback and tracing are configured

Models are named the way LangChain's init_chat_model wants: "<provider>:<model>".
Set them in .env (see .env.example):

    SCHOLARPATH_MODEL=google_genai:gemini-3.5-flash-lite      # primary (Gemini free tier)
    SCHOLARPATH_FALLBACK=groq:openai/gpt-oss-20b              # used if the primary call fails
    SCHOLARPATH_FALLBACK2=                                    # optional, e.g. ollama:llama3.2 (local, no key)

Check Google AI Studio for the exact Gemini model name your key can use on the free tier, and put it in .env.
"""
from __future__ import annotations

import json
import os
from typing import Any, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from scholarpath.config import ROOT

# Must run before the first LangChain call: LangSmith reads LANGSMITH_* from the environment.
load_dotenv(ROOT / ".env")

DEFAULT_MODEL = "google_genai:gemini-3.5-flash-lite"
DEFAULT_FALLBACK = "groq:openai/gpt-oss-20b"

# The environment variable each provider reads its key from. None = no key needed.
KEY_NAMES = {"google_genai": "GEMINI_API_KEY", "groq": "GROQ_API_KEY", "ollama": None,
             "openrouter": "OPENROUTER_API_KEY", "openai": "OPENAI_API_KEY"}

REQUEST_TIMEOUT_S = 60
MAX_RETRIES = 2
MAX_OUTPUT_TOKENS = 2048
REQUESTS_PER_SECOND = 0.25  # free tiers allow a few requests a minute; each provider gets its own limiter


class ModelReturnedNothing(RuntimeError):
    """The call came back without a usable answer (cut off, blocked, empty)."""


def primary_id() -> str:
    return os.getenv("SCHOLARPATH_MODEL") or DEFAULT_MODEL


def fallback_ids() -> list[str]:
    """Fallbacks in order. An empty SCHOLARPATH_FALLBACK= turns the default off."""
    first = os.getenv("SCHOLARPATH_FALLBACK")
    first = DEFAULT_FALLBACK if first is None else first
    second = os.getenv("SCHOLARPATH_FALLBACK2", "")
    return [m.strip() for m in (first, second) if m and m.strip()]


def has_key(model_id: str) -> bool:
    key_name = KEY_NAMES.get(model_id.split(":", 1)[0])
    return key_name is None or bool(os.getenv(key_name))


def make_model(model_id: str):
    """One chat model with our timeout, retries, output cap and its own rate limit."""
    from langchain.chat_models import init_chat_model
    from langchain_core.rate_limiters import InMemoryRateLimiter

    return init_chat_model(
        model_id,
        timeout=REQUEST_TIMEOUT_S,
        max_retries=MAX_RETRIES,
        max_tokens=MAX_OUTPUT_TOKENS,
        rate_limiter=InMemoryRateLimiter(requests_per_second=REQUESTS_PER_SECOND),
    )


def build_model(primary: Optional[str] = None, fallbacks: Optional[list[str]] = None, verbose: bool = True):
    """The primary model with every usable fallback attached.

    If the primary call still fails after its retries (an outage, a spent free-tier quota), the same request
    goes to the next fallback. A fallback with no key in the environment is skipped, and we say so.
    """
    primary = primary or primary_id()
    fallbacks = fallbacks_ids_or(fallbacks)
    model = make_model(primary)
    usable = []
    for fb in fallbacks:
        if has_key(fb):
            usable.append(make_model(fb))
        elif verbose:
            print(f"(fallback {fb} is off: no key for it in .env)")
    return model.with_fallbacks(usable) if usable else model


def fallbacks_ids_or(fallbacks: Optional[list[str]]) -> list[str]:
    return fallback_ids() if fallbacks is None else fallbacks


def ask_json(model: Any, schema: type[BaseModel], messages: list, config: Optional[dict] = None,
             context: Optional[dict] = None, problems_out: Optional[list] = None) -> tuple[BaseModel, dict]:
    """One structured call. Returns (validated object, usage metadata).

    We ask for plain JSON with the schema's JSON schema (method="json_schema"), which providers hand back the same
    way, and validate it ourselves with Pydantic. If validation fails we ask once more, showing the model its
    answer and what was wrong. `config` goes to LangChain (run name, tags, metadata for LangSmith).
    If `problems_out` is a list, the reason for every rejected answer is appended to it, so the caller can tell the
    student that something was not usable instead of dropping it silently.
    """
    structured = model.with_structured_output(schema.model_json_schema(), method="json_schema", include_raw=True)
    cfg = {"run_name": schema.__name__, **(config or {})}
    for attempt in (1, 2):
        out = structured.invoke(messages, config=cfg)
        if out["parsed"] is None:
            if out["raw"].response_metadata.get("finish_reason") == "length":
                raise ModelReturnedNothing(f"cut off at max_tokens={MAX_OUTPUT_TOKENS} before any answer")
            raise ModelReturnedNothing(f"no usable answer ({out.get('parsing_error') or 'empty reply'})")
        try:
            return schema.model_validate(out["parsed"], context=context), (out["raw"].usage_metadata or {})
        except ValidationError as err:
            if attempt == 2:
                raise
            problems = "; ".join(e["msg"] for e in err.errors())
            if problems_out is not None:
                problems_out.append(problems)
            messages = [*messages, ("ai", json.dumps(out["parsed"])),
                        ("human", f"That answer was rejected: {problems}. Return a corrected answer.")]
    raise AssertionError("unreachable")


def status() -> dict:
    """What is configured, without printing any secret."""
    return {
        "primary": primary_id(), "primary_key_present": has_key(primary_id()),
        "fallbacks": [{"model": m, "key_present": has_key(m)} for m in fallback_ids()],
        "langsmith_tracing": os.getenv("LANGSMITH_TRACING", "false").lower() == "true",
        "langsmith_key_present": bool(os.getenv("LANGSMITH_API_KEY")),
        "langsmith_project": os.getenv("LANGSMITH_PROJECT", "default"),
    }


if __name__ == "__main__":
    st = status()
    print(f"primary   : {st['primary']}  (key {'found' if st['primary_key_present'] else 'MISSING'})")
    for fb in st["fallbacks"]:
        print(f"fallback  : {fb['model']}  (key {'found' if fb['key_present'] else 'MISSING, will be skipped'})")
    print(f"langsmith : tracing {'ON' if st['langsmith_tracing'] else 'off'}, project {st['langsmith_project']}, "
          f"key {'found' if st['langsmith_key_present'] else 'missing'}")
