"""estimate_total_cost: add up what is known, list what is not. Never fills a gap with a guess."""
from __future__ import annotations

from typing import Optional, Sequence

from scholarpath.records import CostTable
from scholarpath.schemas import CostBreakdown, Money, Programme, Scholarship


def _to_eur(m: Money, costs: CostTable) -> tuple[Optional[float], Optional[str]]:
    """(amount in EUR, reason it is missing)."""
    if m.amount is None:
        return None, "amount not found"
    rate = costs.fx_to_eur.get(m.currency)
    if rate is None:
        return None, f"no exchange rate for {m.currency}"
    return round(m.amount * rate, 2), None


def _living(p: Programme, costs: CostTable) -> Optional[float]:
    # Exclude values explicitly labelled as visa proof-of-funds thresholds; those are
    # financial-evidence requirements, not estimates of actual living expenses.
    city_key = f"{p.country}:{p.city}"
    note = costs.living_notes.get(city_key) or costs.living_notes.get(p.country, "")
    if "visa" in note.lower() and ("proof" in note.lower() or "minimum" in note.lower()):
        return None
    monthly = costs.living_eur_per_month.get(city_key)
    if monthly is None:
        monthly = costs.living_eur_per_month.get(p.country)
    return None if monthly is None else round(monthly * 12, 2)


def estimate_total_cost(p: Programme, costs: CostTable,
                        scholarships: Sequence[Scholarship] = ()) -> CostBreakdown:
    """Yearly cost in EUR. total_* is None unless every component could be priced."""
    out = CostBreakdown(programme_id=p.id)
    tuition, why = _to_eur(p.tuition_per_year, costs)
    if tuition is None:
        out.missing.append(f"tuition ({why}). {p.tuition_per_year.note}".strip())
    out.tuition = tuition
    fee, why = _to_eur(p.application_fee, costs)
    if fee is None:
        out.missing.append(f"application fee ({why}). {p.application_fee.note}".strip())
    out.application_fee = fee
    living = _living(p, costs)
    if living is None:
        out.missing.append(f"living cost for {p.country}/{p.city or 'country default'} (not in the cost table)")
    out.living = living
    if living is not None:
        note = costs.living_notes.get(f"{p.country}:{p.city}") or costs.living_notes.get(p.country)
        if note:
            out.notes.append("Living cost: " + note)

    priced = [x for x in (tuition, living, fee) if x is not None]
    if priced:
        out.known_subtotal = round(sum(priced), 2)
    if not out.missing:
        out.total_before_funding = out.known_subtotal
    elif priced:
        out.notes.append(f"Partial: {out.known_subtotal} EUR is the sum of the parts I could price; the real total is higher "
                         f"by whatever is listed as missing.")

    funding = 0.0
    for s in scholarships:
        if s.covers_tuition and tuition is not None:
            funding += tuition
            out.notes.append(f"{s.id} covers tuition (as stated in its rules).")
        stipend, why = _to_eur(s.monthly_stipend, costs)
        if stipend is not None:
            funding += stipend * s.stipend_months
            out.notes.append(f"{s.id} adds {stipend} EUR x {s.stipend_months} months of stipend.")
        elif s.monthly_stipend.amount is not None:
            out.notes.append(f"{s.id} stipend not counted ({why}).")
    if len(scholarships) > 1:
        out.notes.append("Several scholarships were added together; check each one's combination rules.")
    out.funding = round(funding, 2)
    if out.total_before_funding is not None:
        out.total_after_funding = round(max(out.total_before_funding - funding, 0.0), 2)
    if costs.as_of:
        out.notes.append(f"Exchange rates and living costs as of {costs.as_of.isoformat()}.")
    return out
