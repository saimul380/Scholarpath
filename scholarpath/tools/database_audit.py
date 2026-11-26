"""Deterministic database-wide programme fee audit (no profile filtering or LLM-generated records)."""
from __future__ import annotations

import re
from typing import Sequence

from scholarpath.schemas import Programme


def _urls(p: Programme) -> str:
    urls = list(dict.fromkeys(s.url for s in p.sources if s.url))
    return "<br>".join(f"[source {i}]({url})" for i, url in enumerate(urls, 1)) or "Not recorded"


def _money(amount, currency="EUR") -> str:
    if amount is None:
        return "Not recorded"
    formatted = f"{amount:,.0f}" if float(amount).is_integer() else f"{amount:,.2f}"
    return f"{currency} {formatted}"


def _semester_fee(p: Programme) -> tuple[str, str]:
    fee = p.semester_contribution
    if fee.amount is not None:
        return _money(fee.amount, fee.currency), fee.note or "Amount stored in semester_contribution field"
    notes = " ".join([p.tuition_per_year.note or "", p.living_cost_monthly.note or ""])
    patterns = (
        r"(?:EUR|€)\s*([\d,]+(?:\.\d+)?)\s*(?:(?:per|/)\s*semester|semester(?:\s+(?:fee|contribution))?)",
        r"(?:semester(?:\s+(?:social|student))?\s+(?:fee|contribution)|administrative fee|student services contribution)[^;]{0,70}?(?:approx\.?\s*)?(?:EUR|€)\s*([\d,]+(?:\.\d+)?)",
    )
    for pattern in patterns:
        match = re.search(pattern, notes, re.I)
        if match:
            value = float(match.group(1).replace(",", ""))
            return _money(value), "Parsed from a programme fee note; not stored in the dedicated semester_contribution field"
    if re.search(r"semester (?:social )?(?:fee|contribution)|administrative fee|student services contribution", notes, re.I):
        return "Amount mentioned, not quantified", "Note mentions a semester/administrative charge but the dedicated amount field is empty"
    return "Missing", "No semester contribution amount recorded"


def _tuition(p: Programme) -> tuple[str, str]:
    fee = p.tuition_per_year
    note = fee.note or ""
    # Preserve an explicit non-EU charge signal even when the numeric amount is absent.
    # This catches records where a living-cost note says tuition is separately charged.
    if fee.amount is None and re.search(
        r"tuition.{0,100}(?:charged|payable)|(?:charged|payable).{0,100}tuition",
        note + " " + (p.living_cost_monthly.note or ""), re.I,
    ):
        return (
            "Tuition charged to non-EU students; amount not verified",
            "Stored programme note explicitly says tuition is separately charged to non-EU students; exact amount and current intake applicability are not recorded.",
        )
    if fee.amount is None:
        return "Missing / not verified", note or "No tuition amount recorded; missing does not mean €0"
    if fee.amount == 0:
        explicit_no_tuition = bool(re.search(
            r"no tuition fee|no tuition fees|tuition fees?\s+(?:per\s+semester\s+)?(?:is|are)?\s*none|tuition.{0,30}free",
            note, re.I,
        ))
        if explicit_no_tuition:
            return (
                f"{_money(fee.amount, fee.currency)}/year recorded; note states no tuition",
                "The stored note states no tuition fee, but this audit has not independently re-checked non-EU applicability or Winter Semester 2027/28.",
            )
        return (
            f"{_money(fee.amount, fee.currency)}/year recorded; not independently verified",
            note or "Zero is stored in the programme record; no field-specific official verification is linked.",
        )
    return f"{_money(fee.amount, fee.currency)}/year recorded", note or "Amount stored in programme record; non-EU applicability and target intake need confirmation"


def _living(p: Programme) -> tuple[str, str]:
    fee = p.living_cost_monthly
    if fee.amount is None:
        return "Missing numeric estimate", fee.note or "No monthly living-cost amount recorded"
    note = fee.note or ""
    kind = "Estimated / derived" if re.search(r"midpoint|estimate|estimated|calculated|approx|range|rough comparison", note, re.I) else "Recorded estimate"
    return f"{_money(fee.amount, fee.currency)}/month ({kind})", note


def render_german_fee_audit(programmes: Sequence[Programme]) -> str:
    """Render the full audit as compact, readable programme sections (not a wide table)."""
    items = sorted((p for p in programmes if p.country == "DE"), key=lambda p: (p.university.lower(), p.name.lower()))
    lines = [
        f"## Germany database fee audit — {len(items)} stored programmes",
        "This audit covers every German programme currently loaded from the catalogue. No profile, budget, CGPA, IELTS score, or shortlist filter was applied.",
        "**Evidence limitation:** amounts are stored database values/notes, not fresh official-source verification. Source links belong to the programme record; the schema does not map each fee field to its own source URL.",
        "**Winter Semester 2027/28:** fee applicability is **Not confirmed** unless the record explicitly identifies that intake.",
        "",
    ]
    for i, p in enumerate(items, 1):
        tuition, tuition_note = _tuition(p)
        semester, semester_note = _semester_fee(p)
        living, living_note = _living(p)
        urls = [s.url for s in p.sources if s.url]
        unique_urls = list(dict.fromkeys(urls))
        links = ", ".join(f"[Source {j}]({url})" for j, url in enumerate(unique_urls, 1)) or "Not recorded"
        lines.extend([
            f"### {i}. {p.university} — {p.name}",
            f"- **Location:** {p.city}",
            f"- **Non-EU tuition/year:** {tuition}",
            f"- **Semester contribution:** {semester}",
            f"- **Estimated living cost/month:** {living}",
            f"- **Evidence notes:** Tuition — {tuition_note} Semester — {semester_note} Living — {living_note}",
            f"- **Record status/date:** {p.status}; Record metadata date {p.last_verified} (not proof that each fee field was officially re-verified)",
            f"- **Programme record sources:** {links}",
            "- **WS 2027/28:** Not confirmed",
            "",
        ])
    lines += [
        "### Data-quality findings",
        "- **Missing tuition:** a null amount is reported as missing/not verified, never as €0.",
        "- **Recorded zero tuition:** shown as a stored value; a note may state no tuition, but non-EU applicability and the target intake still need confirmation.",
        "- **Tuition charged, amount missing:** explicitly identified where the stored note says non-EU tuition is charged but gives no amount.",
        "- **Semester contribution:** some amounts are parsed from notes rather than the dedicated structured field; unquantified charges remain unquantified.",
        "- **Living costs:** some figures are estimates, midpoints, or calculations rather than official fixed totals.",
        "- **Source mapping:** the database does not link individual fee fields to individual source URLs, so field-specific evidence remains incomplete.",
        "- **Intake and verification dates:** fee records do not consistently store intake-specific applicability or separate official verification dates for tuition, semester contribution, and living costs.",
        "",
        f"**Audit total: {len(items)} German programmes.**",
    ]
    return "\n".join(lines)
