"""search_programmes: filter the records. Pure Python, no model involved."""
from __future__ import annotations

from datetime import date
from typing import Optional, Sequence

from scholarpath.records import is_stale
from scholarpath.schemas import Programme


def search_programmes(
    programmes: Sequence[Programme],
    countries: Optional[Sequence[str]] = None,
    fields: Optional[Sequence[str]] = None,
    language: Optional[str] = None,
    intake: Optional[str] = None,
    today: Optional[date] = None,
) -> list[Programme]:
    """Return programmes matching every filter that is given.

    countries: ISO2 codes. fields: any of cs/ai/ds/se (match if the programme has one).
    intake: exact string such as "2027-autumn"; records for other intakes are kept
    only if intake is None (the caller sees `intake` and `status` on each record).
    Budget is NOT applied here, because tuition can be unknown; use cost.estimate_total_cost.
    """
    out = []
    for p in programmes:
        if countries and p.country not in countries:
            continue
        if fields and not set(fields) & set(p.fields):
            continue
        if language and p.language.lower() != language.lower():
            continue
        if intake and p.intake != intake:
            continue
        out.append(p)
    return out


def freshness(p: Programme, today: date) -> str:
    """'fresh', 'stale' (older than the limit) or 'previous_cycle' (data from an earlier intake)."""
    if p.status == "previous_cycle":
        return "previous_cycle"
    return "stale" if is_stale(p.last_verified, today) else "fresh"
