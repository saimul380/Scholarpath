"""The shortlist pipeline: search -> eligibility -> cost -> scholarships -> timeline. Deterministic, no model."""
from __future__ import annotations

from datetime import date
from typing import Optional, Sequence

from pydantic import BaseModel, Field

from scholarpath.records import CostTable
from scholarpath.schemas import (CostBreakdown, EligibilityResult, Programme, Scholarship, ScholarshipMatch,
                                 StudentProfile, Task)
from scholarpath.tools.cost import estimate_total_cost
from scholarpath.tools.eligibility import check_eligibility
from scholarpath.tools.scholarships import find_scholarships
from scholarpath.tools.search import search_programmes
from scholarpath.tools.timeline import build_timeline

_ORDER = {"eligible": 0, "eligible_after_fix": 1, "unknown": 2, "not_eligible": 3}


class ShortlistItem(BaseModel):
    programme: Programme
    match_reason: str = ""
    eligibility: EligibilityResult
    cost: CostBreakdown
    scholarships: list[ScholarshipMatch] = Field(default_factory=list)
    within_budget: Optional[bool] = None      # None = cannot tell (a cost part is unknown and the known part fits)


class Shortlist(BaseModel):
    items: list[ShortlistItem]
    timeline: list[Task] = Field(default_factory=list)
    budget_eur: Optional[float] = None
    unsupported_background: bool = False


def _within_budget(cost: CostBreakdown, budget: Optional[float]) -> Optional[bool]:
    if budget is None:
        return None
    total = cost.total_after_funding if cost.total_after_funding is not None else cost.total_before_funding
    if total is not None:
        return total <= budget
    if cost.known_subtotal is not None and cost.known_subtotal > budget:
        return False                          # even the part we could price is already over budget
    return None


def _supported_background_fields(profile: StudentProfile) -> list[str]:
    """Map only the demo's supported academic backgrounds to dataset tags.

    The declared major takes precedence over saved interest tags so an old CSE
    tag cannot make an EEE/Civil student receive CS recommendations.
    """
    value = (profile.field_of_study or "").lower().replace("&", "and")
    value = " ".join(value.replace("-", " ").replace("/", " ").split())
    tokens = set(value.split())
    if value in {"cse", "cs", "computer science", "computer science and engineering", "computer engineering"} \
            or "cse" in tokens or "computer science" in value or "computer engineering" in value:
        return ["cs"]
    if value == "ai" or "ai" in tokens or "artificial intelligence" in value:
        return ["ai"]
    if value == "se" or "software engineering" in value:
        return ["se"]
    if value == "ds" or "data science" in value:
        return ["ds"]
    if value in {"eee", "ee", "electrical engineering", "electrical and electronic engineering",
                 "electrical electronics engineering", "electronics and communication engineering"} \
            or "electrical engineering" in value or value.startswith("eee "):
        return ["ee", "comm", "embedded", "automation"]
    return []


def build_shortlist(profile: StudentProfile, programmes: Sequence[Programme], scholarships: Sequence[Scholarship],
                    costs: CostTable, today: date, top: int = 5) -> Shortlist:
    # Demo scope: only recommend programmes for backgrounds represented in our data.
    supported_fields = _supported_background_fields(profile)
    if not supported_fields:
        found = []
    else:
        found = search_programmes(programmes, countries=profile.countries or None, fields=supported_fields)
    items = []
    for p in found:
        linked = [s for s in scholarships if s.id in p.scholarship_ids
                  or (s.applies_to_all and p.country in s.countries)]
        cost = estimate_total_cost(p, costs)
        if supported_fields == ["cs"]:
            reason = "Your computing background has a preliminary subject-tag match with this programme."
        elif "ee" in supported_fields:
            reason = "Your Electrical/Electronic Engineering background aligns with this programme's engineering subject tags."
        else:
            reason = "Preliminary subject-tag match; detailed module equivalence still needs university review."
        items.append(ShortlistItem(
            programme=p, match_reason=reason, eligibility=check_eligibility(profile, p, today), cost=cost,
            scholarships=find_scholarships(profile, p, linked, today),
            within_budget=_within_budget(cost, profile.budget_eur_per_year)))
    items.sort(key=lambda i: (i.within_budget is False, _ORDER[i.eligibility.overall],
                              _annual_cost_range(i.programme)[0] is None,
                              _annual_cost_range(i.programme)[0] if _annual_cost_range(i.programme)[0] is not None else float("inf"),
                              i.programme.name))
    items = items[:top]
    timeline = build_timeline(profile, [i.programme for i in items], list(scholarships), today)
    return Shortlist(items=items, timeline=timeline, budget_eur=profile.budget_eur_per_year,
                     unsupported_background=not bool(supported_fields))


def _eur(x: float) -> str:
    return f"{x:,.2f}".rstrip("0").rstrip(".")



def _source_url(p: Programme) -> str:
    return p.programme_url or (p.sources[0].url if p.sources else "")


def find_named_programmes(query: str, programmes: Sequence[Programme]) -> list[Programme]:
    q = query.lower()
    aliases = {
        "DE-FHDO-ESE": ("fh dortmund", "dortmund university of applied sciences", "embedded systems engineering", "ese"),
        "DE-TUD-DS": ("tu dortmund", "data science"),
        "DE-AUG-SE": ("augsburg", "software engineering"),
    }
    found = []
    for p in programmes:
        terms = aliases.get(p.id, (p.name.lower(), p.university.lower()))
        if any(term in q for term in terms):
            found.append(p)
    positions = {}
    for p in found:
        terms = aliases.get(p.id, (p.name.lower(), p.university.lower()))
        hits = [q.find(t) for t in terms if q.find(t) >= 0]
        positions[p.id] = min(hits) if hits else 10**9
    return sorted(found, key=lambda p: positions[p.id])


def _living_range(p: Programme) -> tuple[Optional[float], Optional[float], str]:
    """Return a supported monthly EUR range; do not turn visa proof into living costs."""
    money = p.living_cost_monthly
    note = money.note or ""
    if money.amount is not None:
        low = high = float(money.amount)
        # A stored midpoint is only a rough comparison value when the source note says so.
        if "midpoint recorded" in note.lower() or "midpoint" in note.lower():
            import re
            vals = [float(x.replace(",", "")) for x in re.findall(r"€\s*([\d,]+(?:\.\d+)?)", note)]
            if len(vals) >= 2:
                low, high = min(vals), max(vals)
        return low, high, note
    # Emden's official component note supports two calculated ranges; keep them explicitly labelled.
    if "dorm rent" in note.lower() and "private rent" in note.lower():
        return 670.0, 920.0, "Calculated from the university's listed monthly components; dorm estimate €670–€710, private estimate €770–€920. Not an official all-in total."
    return None, None, note


def _semester_fee(p: Programme) -> tuple[Optional[float], str]:
    if p.semester_contribution.amount is not None:
        return float(p.semester_contribution.amount), p.semester_contribution.note
    import re
    candidates = [p.tuition_per_year.note, p.semester_contribution.note]
    for text in candidates:
        if not text:
            continue
        # Only extract amounts explicitly tied to a semester.
        match = re.search(r"(?:€|EUR\s*)([\d,]+(?:\.\d+)?)\s*(?:per\s+semester|/\s*semester|semester contribution)", text, re.I)
        if not match:
            match = re.search(r"semester contribution(?: is)?\s*(?:€|EUR\s*)([\d,]+(?:\.\d+)?)", text, re.I)
        if not match:
            match = re.search(r"semester social fee\s*(?:of\s*)?(?:€|EUR\s*)([\d,]+(?:\.\d+)?)", text, re.I)
        if match:
            return float(match.group(1).replace(",", "")), "Extracted from the programme's stored fee note; verify the current amount."
    return None, "Semester contribution not verified"


def _annual_cost_range(p: Programme) -> tuple[Optional[float], Optional[float], str]:
    """Annual tuition + 12 months living + 2 semester charges, only when priced."""
    if p.tuition_per_year.amount is None or p.tuition_per_year.currency != "EUR":
        return None, None, "Tuition is not verified in EUR"
    low, high, living_note = _living_range(p)
    if low is None or high is None:
        return None, None, "Monthly living cost is not verified; no annual total calculated"
    fee, fee_note = _semester_fee(p)
    if fee is None:
        return (p.tuition_per_year.amount + 12 * low,
                p.tuition_per_year.amount + 12 * high,
                "Excludes unverified semester contribution. " + living_note)
    base = p.tuition_per_year.amount + 2 * fee
    return (base + 12 * low, base + 12 * high,
            living_note + " " + fee_note + " Annualized using two semesters at the recorded per-semester amount; the next term's fee may change.")


def _within_budget_programme(p: Programme, budget: Optional[float]) -> Optional[bool]:
    if budget is None:
        return None
    low, high, note = _annual_cost_range(p)
    if low is None or high is None:
        return None
    if p.country == "DE" and budget < 11904:
        return False  # below the German visa proof-of-funds benchmark unless extra funding is secured
    # Treat this as a comparison of the priced subtotal, not an all-in guarantee.
    # The renderer separately discloses any unverified semester contribution.
    if high <= budget:
        return True
    if low > budget:
        return False
    return None


def _budget_label(p: Programme, budget: Optional[float]) -> str:
    if budget is None:
        return "Budget not provided"
    low, high, note = _annual_cost_range(p)
    # German visa minimum is a separate upfront financial-evidence threshold.
    visa_floor = 11904 if p.country == "DE" else None
    if low is None or high is None:
        result = "Cannot classify: key annual cost data missing"
    elif high <= budget:
        result = "Within budget on recorded estimate"
    elif low <= budget < high:
        result = "Tight / housing-dependent; not reliably within budget"
    else:
        result = "Above the yearly budget on the recorded estimate"
    if visa_floor and budget < visa_floor:
        result += f". Also below Germany's €{visa_floor:,} visa proof-of-funds benchmark; this is not a living-cost estimate and funding evidence may be required."
    return result


def render_comparison(programmes: Sequence[Programme], profile: StudentProfile) -> str:
    """Render requested comparison with both annual cost and unknowns explicit."""
    if not programmes:
        return "I could not identify the programmes to compare. Please include each university or programme name."

    def cell(value: str) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ").strip()

    rows = []
    for p in programmes:
        req = p.requirements
        if req.english_tests:
            en = "; ".join(f"{k} {v:g}" for k, v in req.english_tests.items())
            min_ielts = next((v for k, v in req.english_tests.items() if "IELTS" in k), None)
            if min_ielts is not None and "IELTS" in profile.english:
                en += f" (your IELTS {profile.english['IELTS']:g}: {'meets' if profile.english['IELTS'] >= min_ielts else 'below'} recorded minimum)"
        else:
            en = req.english_cefr_min or req.english_note or "Not verified"
        tuition = f"€{p.tuition_per_year.amount:,.0f}/year" if p.tuition_per_year.amount is not None else "Not verified"
        fee, fee_note = _semester_fee(p)
        semester = (f"Semester contribution: €{fee:,.0f}/semester" if float(fee).is_integer() else f"Semester contribution: €{fee:,.2f}/semester") if fee is not None else "Not verified"
        low, high, living_note = _living_range(p)
        living = f"€{low:,.0f}–€{high:,.0f}/month" if low is not None and high is not None and low != high else (f"€{low:,.0f}/month" if low is not None else "Not verified")
        annual_low, annual_high, annual_note = _annual_cost_range(p)
        annual = (f"€{annual_low:,.0f}–€{annual_high:,.0f}/year" if annual_low is not None and annual_high is not None and annual_low != annual_high
                  else (f"€{annual_low:,.0f}/year" if annual_low is not None else "Not reliably calculable"))
        periods = "; ".join(f"{x.get('applicant_group','Applicants')}: {x.get('display','')} ({x.get('semester','')})" for x in p.application_periods) or (p.deadline.isoformat() if p.deadline else "Not verified")
        admission = req.prerequisite_note or "Not verified"
        url = _source_url(p)
        name = f"{p.name} — {p.university}"
        if url:
            name = f"[{name}]({url})"
        rows.append([name, tuition, semester, living, annual, en, admission, periods])

    headers = ["Programme / university", "Annual tuition", "Semester fee", "Monthly living cost", "Estimated annual total", "English requirement", "Admission requirements", "Application deadline"]
    lines = ["## Programme comparison", "", "| " + " | ".join(headers) + " |",
             "| " + " | ".join(["---"] * len(headers)) + " |"]
    lines.extend("| " + " | ".join(cell(v) for v in row) + " |" for row in rows)
    lines += ["", "**Cost method:** annual estimate = recorded annual tuition + 12 months of the listed living-cost estimate + two semester contributions where a per-semester amount is recorded. This assumes the same contribution applies in both semesters; verify the next term's fee. Unknown fees are excluded and labelled; ranges are estimates, not guarantees."]
    if profile.budget_eur_per_year is not None:
        lines.append(f"**Your annual budget: €{profile.budget_eur_per_year:,.0f}.**")
        for p in programmes:
            lines.append(f"- **{p.name}:** {_budget_label(p, profile.budget_eur_per_year)}")
    if len(programmes) >= 2:
        priced = [(p, *_annual_cost_range(p)[:2]) for p in programmes]
        priced = [x for x in priced if x[1] is not None]
        if len(priced) >= 2:
            priced.sort(key=lambda x: (x[1], x[2]))
            lines.append(f"**Cheaper on the recorded estimate:** {priced[0][0].name} (lower annual estimate). This is not a definitive ranking if any mandatory fee or living-cost component is missing.")
        else:
            lines.append("**Cheapest overall:** cannot be determined reliably because fewer than two options have comparable annual cost data.")
    lines.append("**Important:** A subject-tag match is not an admission decision. Check transcript module equivalence and confirm current intake dates with the university.")
    return "\n".join(lines)


def render_cost_report(items: Sequence[ShortlistItem] | Sequence[Programme], costs: CostTable) -> str:
    lines = ["## Cost planning", "Only amounts recorded in the source-backed dataset are shown. Unknown fees are not guessed.", ""]
    for item in items:
        p = item if isinstance(item, Programme) else item.programme
        cost = estimate_total_cost(p, costs) if isinstance(item, Programme) else item.cost
        lines.append(f"### {p.name} — {p.university}")
        lines.append(f"- Application fee: €{cost.application_fee:,.2f}" if cost.application_fee is not None else "- Application fee: not verified")
        lines.append(f"- Tuition: €{cost.tuition:,.2f}/year" if cost.tuition is not None else f"- Tuition: {p.tuition_per_year.note or 'not verified'}")
        note = p.tuition_per_year.note
        if note and any(x in note.lower() for x in ("semester", "contribution", "administrative fee", "assessment fee")):
            lines.append(f"- Semester / additional charges: {note}")
        lines.append("- uni-assist / VPD fee: not verified for this programme")
        if p.country == "DE":
            lines.append("- German student-visa proof of funds: €11,904 for 12 months (€992/month) in the stored German mission source. This is a financial-evidence threshold, not a university fee or a city-specific living-cost estimate.")
        lines += ["- Visa application fee: not verified for the Bangladesh application route", "- Health insurance: current premium not verified", "- Initial travel: airfare varies and is not priced in this database"]
        if _source_url(p):
            lines.append(f"- Official source: [Programme page]({_source_url(p)})")
        lines.append("")
    lines += ["### Important for a zero budget", "Tuition-free does not mean fully funded. Semester contributions, proof of funds, insurance, visa processing and travel may still require upfront money. The current records do not support a reliable all-in total.", "A scholarship should only be deducted from costs when its specific call confirms that benefit and your eligibility."]
    return "\n".join(lines)


def render_best_low_cost(items: Sequence[ShortlistItem]) -> str:
    """Choose one tuition-free option only when recorded living-cost evidence supports it."""
    candidates = [it for it in items if it.programme.country == "DE"
                  and it.programme.tuition_per_year.amount == 0
                  and it.programme.living_cost_monthly.amount is not None]
    if not candidates:
        return ("I cannot reliably name the lowest-living-cost university from the current catalogue: "
                "monthly living-cost figures are missing for the tuition-free German options. "
                "I won't rank cities using guessed estimates. I can confirm tuition separately, but "
                "the dataset needs comparable, source-backed monthly living costs first.")
    candidates.sort(key=lambda it: (it.programme.living_cost_monthly.amount,
                                    it.cost.known_subtotal if it.cost.known_subtotal is not None else float("inf")))
    best = candidates[0]
    p = best.programme
    url = _source_url(p)
    lines = ["## Best recorded low-cost option (one recommendation)",
             f"**{p.name} — {p.university}**, {p.city}, Germany",
             f"- Tuition: €0/year recorded.",
             f"- Published living-cost estimate in the database: {p.living_cost_monthly.currency} "
             f"{p.living_cost_monthly.amount:,.0f}/month ({p.living_cost_monthly.note or 'source note not recorded'}).",
             "- This is the lowest recorded estimate among tuition-free German programmes in the current shortlist; it is not proof that it is the cheapest city overall.",
             "- Semester contribution and personal expenses are additional."]
    if url:
        lines.append(f"- **Official source:** [Official programme page]({url})")
    lines.append("**Funding warning:** a €0-tuition programme does not solve living expenses. Apply only with a realistic funding plan.")
    return "\n".join(lines)


def render_priority(items: Sequence[ShortlistItem], budget_eur: Optional[float] = None) -> str:
    if not items:
        return "I could not rank programmes from the current records."
    lines = ["## Your top priorities", "Based on recorded subject fit and tuition—not a prediction of admission or funding:"]
    if budget_eur is not None:
        lines.append(f"**Annual budget:** €{budget_eur:,.0f}. Affordability is assessed against recorded costs only.")
    for i, it in enumerate(items[:3], 1):
        p = it.programme
        tuition = "€0 tuition recorded" if p.tuition_per_year.amount == 0 else "tuition not verified"
        english = next((c.detail for c in it.eligibility.checks if c.rule == "English" and c.status in ("met", "not_met")), "English requirement needs confirmation")
        lines.append(f"\n{i}. **{p.name} — {p.university}**")
        lines.append(f"- Cost: {tuition}; semester charges may apply. English: {english}")
        if budget_eur is not None:
            lines.append(f"- Budget assessment: {_budget_label(p, budget_eur)}")
        lines.append("- Next step: check subject prerequisites and the target intake. No scholarship award is confirmed.")
        url = _source_url(p)
        if url:
            lines.append(f"- **Official source:** [Official programme page]({url})")
    if budget_eur == 0:
        lines.append("\nWith a €0 budget, tuition-free alone is not financially sufficient; you need confirmed living-cost funding before enrolment.")
    return "\n".join(lines)


def render_scholarship_comparison(profile: StudentProfile, scholarships: Sequence[Scholarship]) -> str:
    """Render an actual side-by-side table; label incomplete evidence rather than inferring eligibility."""
    selected = [s for s in scholarships if s.id in {
        "SCH-DE-DAAD-STEM", "SCH-DE-DAAD-MASTER-ALL", "SCH-DE-DAAD-EPOS", "SCH-EMJM-FULL"
    }]
    if not selected:
        return "I could not find scholarship records to compare in the current catalogue."
    headers = ["Scholarship", "Profile fit", "Stipend", "Duration", "Tuition / costs", "Deadline"]
    rows = []
    for s in selected:
        if s.id == "SCH-DE-DAAD-EPOS" and profile.work_experience_years < (s.min_work_experience_years or 2):
            fit = f"Not eligible on recorded experience ({profile.work_experience_years:g} year(s); requires {s.min_work_experience_years or 2:g}+)"
        elif s.eligible_nationalities is not None and "BD" not in s.eligible_nationalities:
            fit = "Bangladesh not listed"
        elif s.eligible_nationalities is None:
            fit = "Unconfirmed: Bangladesh eligibility not recorded"
        else:
            fit = "Potential fit; call-specific checks remain"
        stipend = (f"{s.monthly_stipend.currency} {s.monthly_stipend.amount:,.0f}/month"
                   if s.monthly_stipend.amount is not None else "Not recorded")
        duration = f"{s.stipend_months} months" if s.stipend_months else "Not recorded"
        tuition = ("Tuition covered" if s.covers_tuition is True else
                   "Tuition not covered" if s.covers_tuition is False else "Tuition coverage unconfirmed")
        if s.monthly_stipend.note:
            tuition += "; " + s.monthly_stipend.note
        deadline = s.deadline.isoformat() if s.deadline else (s.deadline_note or "Not confirmed")
        name = s.name
        if s.sources:
            name = f"[{name}]({s.sources[0].url})"
        rows.append([name, fit, stipend, duration, tuition, deadline])
    lines = ["## Scholarship comparison", "", "| " + " | ".join(headers) + " |",
             "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ") for x in row) + " |")
    lines += ["", f"**Profile used:** {profile.field_of_study}, CGPA {profile.cgpa:g}/{profile.cgpa_scale:g}, "
              f"{profile.work_experience_years:g} year(s) of work experience, nationality {profile.nationality}.",
              "Eligibility and deadlines marked unconfirmed must be checked in the current Bangladesh-specific call; a listed stipend is not a guarantee of award."]
    return "\n".join(lines)


def render_scholarship_assessment(profile: StudentProfile, scholarships: Sequence[Scholarship]) -> str:
    """Concise profile-aware funding assessment; missing eligibility remains unconfirmed."""
    by_id = {x.id: x for x in scholarships}
    lines = ["## Scholarship assessment", f"Your {profile.field_of_study} degree and CGPA {profile.cgpa:g}/{profile.cgpa_scale:g} are academic context, but they do not establish scholarship eligibility."]
    stem = by_id.get("SCH-DE-DAAD-STEM")
    if stem:
        lines += ["\n**DAAD STEM — promising, not yet confirmed**",
                  "- CSE subject fit; stored call describes €992/month for 10–24 months, insurance and a travel allowance on application.",
                  "- The call requires a tuition-free, full-time, on-campus Master's and a qualifying first-degree date. Bangladesh-specific eligibility and deadline still need confirmation."]
        if stem.sources:
            lines.append(f"- [Official DAAD STEM call]({stem.sources[0].url})")
    general = by_id.get("SCH-DE-DAAD-MASTER-ALL")
    if general:
        lines += ["\n**DAAD Master's — eligibility not established**",
                  "- Stored listing describes €992/month, insurance, travel allowance and €460 annual study allowance. Tuition coverage is not confirmed.",
                  "- Check the Bangladesh call, eligible start date and deadline before treating this as an option."]
        if general.sources:
            lines.append(f"- [Official DAAD Master's call]({general.sources[0].url})")
    epos = by_id.get("SCH-DE-DAAD-EPOS")
    if epos and profile.work_experience_years < 2:
        lines += ["\n**DAAD EPOS — not eligible on the recorded profile**",
                  "- The stored call requires at least two years of relevant professional experience; your profile records fewer than two."]
        if epos.sources:
            lines.append(f"- [Official EPOS call]({epos.sources[0].url})")
    emjm = by_id.get("SCH-EMJM-FULL")
    if emjm:
        lines += ["\n**Erasmus Mundus — separate route**",
                  "- You can explore eligible joint Master's programmes; scholarship terms and deadlines are set by each consortium, not by your German shortlist."]
        if emjm.sources:
            lines.append(f"- [Official Erasmus Mundus overview]({emjm.sources[0].url})")
    lines += ["\n**Next step:** verify Bangladesh eligibility and the current deadline in the exact call before applying. Do not count an award until it is granted."]
    return "\n".join(lines)


def render_shortlist(s: Shortlist) -> str:
    """Compact programme shortlist: fit, key eligibility, cost, deadline and link."""
    if not s.items:
        if s.unsupported_background:
            return ("ScholarPath's current demo version catalogue focuses on CSE, CS, AI, or Software Engineering, "
                    "Data Science and selected electrical/automation fields. I do not yet have enough verified programmes for your background.")
        return "I couldn't find a suitable programme in the countries and study areas currently covered by the database."
    lines = ["Based on your profile, these are the closest matches in the current catalogue."]
    # Make the academic profile actually used for this ranking visible to the student.
    # This prevents silent reuse of stale scores from being mistaken for a fresh assessment.
    # CGPA is normalized to a 4.0 scale by StudentProfile.
    # IELTS is shown only when the student has supplied that test.
    # profile values are attached to eligibility checks; show each programme's
    # CGPA and English rule details below so score changes have an explainable effect.
    if s.budget_eur == 0:
        lines.append("**Budget:** Your available annual budget is €0. Tuition-free does not cover living costs or upfront expenses.")
    elif s.budget_eur is not None:
        lines.append(f"**Budget:** €{s.budget_eur:,.0f}/year available; comparison uses recorded costs only.")
    for n, it in enumerate(s.items, 1):
        p, e = it.programme, it.eligibility
        country = {"DE": "Germany", "IT": "Italy"}.get(p.country, p.country)
        lines.append(f"\n### {n}. {p.name}")
        lines.append(f"**{p.university}** · {p.city}, {country}")
        # Keep the match explanation short and avoid repeating unknown fields.
        if e.overall == "eligible":
            elig = "Recorded minimum requirements appear met; admission is not guaranteed."
        elif e.overall == "not_eligible":
            elig = "At least one recorded requirement is not met; review the details before applying."
        else:
            elig = "Potential subject match; some admission requirements remain unverified."
        english_check = next((c for c in e.checks if c.rule == "English" and c.status in ("met", "not_met")), None)
        cgpa_check = next((c for c in e.checks if c.rule == "CGPA"), None)
        if english_check:
            elig += " " + english_check.detail
        lines.append(f"- **Eligibility:** {elig}")
        if cgpa_check:
            lines.append(f"- **CGPA check:** {cgpa_check.detail}")
        if p.tuition_per_year.amount == 0:
            tuition = "€0 tuition recorded"
        elif p.tuition_per_year.amount is not None:
            tuition = f"€{_eur(p.tuition_per_year.amount)} {p.tuition_per_year.currency}/year"
        else:
            tuition = "Tuition not verified"
        extra = p.tuition_per_year.note
        if extra and extra.lower() not in ("unknown", "not available in our database", "not stated"):
            tuition += f"; {extra}"
        lines.append(f"- **Cost:** {tuition}")
        annual_low, annual_high, annual_note = _annual_cost_range(p)
        if annual_low is not None and annual_high is not None:
            annual_text = f"€{annual_low:,.0f}–€{annual_high:,.0f}/year" if annual_low != annual_high else f"€{annual_low:,.0f}/year"
            lines.append(f"- **Estimated annual total:** {annual_text}. {annual_note}")
        else:
            lines.append(f"- **Estimated annual total:** Not reliably calculable. {annual_note}")
            known = it.cost.known_subtotal
            if known is not None and known > 0:
                missing_parts = ", ".join(it.cost.missing) or "the programme-specific monthly cost breakdown is not recorded"
                lines.append(f"- **Known priced subtotal:** at least €{known:,.0f}; {missing_parts}.")
        low, high, living_note = _living_range(p)
        if low is not None and high is not None:
            living_text = f"€{low:,.0f}–€{high:,.0f}/month" if low != high else f"€{low:,.0f}/month"
            lines.append(f"- **Living cost:** {living_text}. {living_note}")
        elif living_note and "visa" not in living_note.lower():
            lines.append(f"- **Living cost:** Not verified as a comparable monthly total. {living_note}")
        if s.budget_eur is not None:
            if it.within_budget is True:
                budget_text = "Within budget on the priced annual subtotal; this is not an all-in affordability guarantee."
            elif it.within_budget is False:
                budget_text = "This is above the yearly budget based on known annual costs; missing costs may increase the gap."
            else:
                budget_text = _budget_label(p, s.budget_eur)
            lines.append(f"- **Budget assessment:** {budget_text}")
        if p.application_periods:
            period_text = "; ".join(
                f"{x.get('applicant_group', 'Applicants')}: {x.get('display', '')} ({x.get('semester', 'semester')})"
                for x in p.application_periods if x.get('display'))
            if period_text:
                lines.append(f"- **Application window:** {period_text}. Confirm the year with the university.")
        elif p.deadline:
            lines.append(f"- **Deadline:** {p.deadline.isoformat()} (recorded cycle; verify current intake).")
        url = p.programme_url or (p.sources[0].url if p.sources else None)
        if url:
            lines.append(f"- **Official source:** [Official programme page]({url})")
    lines.append("\n**Note:** CSE subject-tag matches are preliminary. Check module equivalence, current intake and funding before applying.")
    return "\n".join(lines)

