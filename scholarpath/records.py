"""Load the JSON records and answer the one question every tool asks: is this stale?"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from scholarpath.config import DATA_DIR, STALE_AFTER_DAYS
from scholarpath.schemas import Programme, Scholarship, Source


class CostTable(BaseModel):
    as_of: Optional[date] = None
    fx_to_eur: dict[str, Optional[float]] = Field(default_factory=lambda: {"EUR": 1.0})
    living_eur_per_month: dict[str, Optional[float]] = Field(default_factory=dict)  # "IT" or "IT:Pisa"
    living_notes: dict[str, str] = Field(default_factory=dict)  # same keys: what the figure is
    sources: list[Source] = Field(default_factory=list)


def _load(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_programmes(path: Path | None = None) -> list[Programme]:
    return [Programme(**r) for r in _load(path or DATA_DIR / "programmes.json")]


def load_scholarships(path: Path | None = None) -> list[Scholarship]:
    return [Scholarship(**r) for r in _load(path or DATA_DIR / "scholarships.json")]


def load_costs(path: Path | None = None) -> CostTable:
    p = path or DATA_DIR / "costs.json"
    return CostTable(**json.loads(p.read_text(encoding="utf-8")))


def is_stale(last_verified: date, today: date, days: int = STALE_AFTER_DAYS) -> bool:
    return (today - last_verified).days > days


def stale_warning(kind: str, ident: str, last_verified: date, today: date) -> Optional[str]:
    if is_stale(last_verified, today):
        return (f"{kind} {ident} was last verified on {last_verified.isoformat()}; "
                "check the official page before relying on it.")
    return None
