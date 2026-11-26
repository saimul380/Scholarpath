"""Check the data files and print how far the collection has got.

    uv run python scripts/validate_data.py

Errors (exit code 1): broken JSON/schema, duplicate ids, missing sources, bad references.
Warnings: stale records, and counts below the targets in config.py.
"""
from __future__ import annotations

import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so `scholarpath` imports from scripts/

from pydantic import ValidationError

from scholarpath.config import (STALE_AFTER_DAYS, TARGET_COUNTRIES, TARGET_PROGRAMMES_PER_COUNTRY,
                                TARGET_SCHOLARSHIPS)
from scholarpath.records import is_stale, load_costs, load_programmes, load_scholarships


def main() -> int:
    errors: list[str] = []
    try:
        programmes, scholarships, costs = load_programmes(), load_scholarships(), load_costs()
    except (ValidationError, ValueError, FileNotFoundError) as e:
        print("DATA ERROR:", e)
        return 1
    today = date.today()
    ids = [p.id for p in programmes]
    errors += [f"duplicate programme id {i}" for i, n in Counter(ids).items() if n > 1]
    sids = [s.id for s in scholarships]
    errors += [f"duplicate scholarship id {i}" for i, n in Counter(sids).items() if n > 1]
    for p in programmes:
        if not p.sources:
            errors.append(f"{p.id}: no source")
        if p.last_verified > today:
            errors.append(f"{p.id}: last_verified is in the future")
        for sid in p.scholarship_ids:
            if sid not in sids:
                errors.append(f"{p.id}: unknown scholarship id {sid}")
    for s in scholarships:
        if not s.sources:
            errors.append(f"{s.id}: no source")
        for pid in s.applies_to_programmes:
            if pid not in ids:
                errors.append(f"{s.id}: unknown programme id {pid}")

    print(f"\nProgrammes: {len(programmes)}   Scholarships: {len(scholarships)}   (checked {today})\n")
    print(f"{'country':8}{'have':>5}{'target':>8}   verified/previous/draft")
    for c in TARGET_COUNTRIES:
        ps = [p for p in programmes if p.country == c]
        st = Counter(p.status for p in ps)
        print(f"{c:8}{len(ps):>5}{TARGET_PROGRAMMES_PER_COUNTRY:>8}   "
              f"{st['verified']}/{st['previous_cycle']}/{st['draft'] + st['needs_details']}")
    print(f"\nScholarships {len(scholarships)}/{TARGET_SCHOLARSHIPS}; "
          f"detailed (not needs_details): {sum(s.status != 'needs_details' for s in scholarships)}")
    stale = [r.id for r in [*programmes, *scholarships] if is_stale(r.last_verified, today)]
    if stale:
        print(f"\nWARNING: older than {STALE_AFTER_DAYS} days: {', '.join(stale)}")
    missing_fx = [k for k, v in costs.fx_to_eur.items() if v is None]
    if missing_fx or not costs.living_eur_per_month:
        print(f"WARNING: cost table incomplete (no rate: {', '.join(missing_fx) or 'none'}; "
              f"living costs entered: {len(costs.living_eur_per_month)})")
    if errors:
        print("\nERRORS:")
        print("\n".join("  - " + e for e in errors))
        return 1
    print("\nData files are valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
