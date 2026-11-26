"""Types shared by the RAG code."""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field

from scholarpath.schemas import Country

DocType = Literal["admission", "language", "scholarship", "visa_funds", "fees", "country_guide"]


class DocSource(BaseModel):
    """One official document we index. The manifest (data/doc_sources.json) is a list of these."""
    doc_id: str
    title: str
    url: str
    doc_type: DocType
    country: Country
    programme_ids: list[str] = Field(default_factory=list)   # empty = applies to the whole country
    scholarship_ids: list[str] = Field(default_factory=list)
    note: str = ""


class Chunk(BaseModel):
    chunk_id: str                 # "<doc_id>:<number>"
    doc_id: str
    text: str
    title: str
    url: str
    doc_type: str
    country: str
    programme_ids: list[str] = Field(default_factory=list)
    page: Optional[int] = None    # PDF page, when known
    section: Optional[str] = None  # nearest heading, when known
    retrieved: Optional[str] = None  # ISO date the file was downloaded


class Hit(BaseModel):
    chunk: Chunk
    score: float                  # best cosine similarity over the queries
    rrf: Optional[float] = None   # reciprocal-rank-fusion score when several queries were used


class Citation(BaseModel):
    n: int                        # the number the student sees: [1], [2]
    chunk_id: str
    title: str
    url: str
    page: Optional[int] = None
    retrieved: Optional[str] = None
    quote: str

    def label(self) -> str:
        where = f", p. {self.page}" if self.page else ""
        when = f" (downloaded {self.retrieved})" if self.retrieved else ""
        return f"[{self.n}] {self.title}{where}{when} {self.url}"


class DocAnswer(BaseModel):
    found: bool
    text: str
    citations: list[Citation] = Field(default_factory=list)
    refusal_reason: Optional[str] = None
    suggested_sources: list[str] = Field(default_factory=list)   # where to look when we could not answer
    hits: list[Hit] = Field(default_factory=list)                # what was retrieved (for the trace)
    dropped: list[str] = Field(default_factory=list)             # citations that failed verification
    model_draft: Optional[dict] = None                           # what the model returned (for debugging a refusal)
    queries: list[str] = Field(default_factory=list)             # the search queries used (question + expansions)
    prompt: Optional[str] = None                                 # the exact passages + question sent to the model
