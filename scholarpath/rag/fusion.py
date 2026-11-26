"""RAG-Fusion: search with several queries and merge the rankings.

A student's question often lacks the words the official page uses ("which English test" versus "IELTS Academic ... band score").
The model proposes a few alternative queries; we search with each and merge the rankings by reciprocal rank fusion (RRF).
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator

from scholarpath.llm import ask_json
from scholarpath.prompts import EXPAND_QUERIES_SYSTEM, EXPAND_QUERIES_VERSION

RRF_K = 60  # the usual constant: dampens the advantage of rank 1 over rank 2


class QueryPlan(BaseModel):
    queries: list[str] = Field(description="3 short search queries")

    @field_validator("queries")
    @classmethod
    def _clean(cls, v):
        v = [q.strip() for q in v if q and q.strip()]
        if not v:
            raise ValueError("give at least one query")
        return v[:4]


def expand_queries(model, question: str, context: Optional[str] = None, n_extra: int = 3) -> list[str]:
    """[the original question, then up to n_extra model-written queries]. If the model call fails, just the question."""
    try:
        plan, _ = ask_json(
            model, QueryPlan,
            [("system", EXPAND_QUERIES_SYSTEM),
             ("human", (f"About: {context}\n" if context else "") + f"Question: {question}")],
            config={"tags": ["expand_queries"], "metadata": {"prompt": "expand_queries", "prompt_version": EXPAND_QUERIES_VERSION}})
        extra = plan.queries
    except Exception:          # a failed expansion must never break the answer
        extra = []
    out: list[str] = []
    for q in [question, *extra]:
        q = q.strip()
        if q and q.lower() not in {x.lower() for x in out}:
            out.append(q)
    return out[: n_extra + 1]


def rrf(rankings: list[list[str]], k: int = RRF_K) -> dict[str, float]:
    """Reciprocal rank fusion: each list adds 1/(k + rank) to every id it contains (rank starts at 1)."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, ident in enumerate(ranking, start=1):
            scores[ident] = scores.get(ident, 0.0) + 1.0 / (k + rank)
    return scores
