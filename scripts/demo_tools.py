"""Run the five tools on the real data with a sample student. No API key needed.

    uv run python scripts/demo_tools.py
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scholarpath.records import load_costs, load_programmes, load_scholarships
from scholarpath.schemas import StudentProfile
from scholarpath.tools import (build_timeline, check_eligibility, estimate_total_cost, find_scholarships,
                               search_programmes)

today = date.today()
programmes, scholarships, costs = load_programmes(), load_scholarships(), load_costs()
student = StudentProfile(cgpa=3.6, cgpa_scale=4.0, english={}, fields=["ai", "ds"], countries=["IT"])

print(f"Student: CGPA {student.cgpa_4}/4.0, no English test, interested in {student.fields} in {student.countries}\n")
found = search_programmes(programmes, countries=student.countries, fields=student.fields)
print(f"search_programmes -> {[p.id for p in found]}\n")
for p in found:
    print("=" * 78)
    print(f"{p.id}  {p.university}: {p.name}   [{p.status}, intake {p.intake}]")
    e = check_eligibility(student, p, today)
    print(f"\ncheck_eligibility -> {e.overall}")
    for c in e.checks:
        print(f"  - {c.rule:8} {c.status:8} {c.detail[:110]}")
    for w in e.warnings:
        print(f"  ! {w[:150]}")
    c = estimate_total_cost(p, costs)
    print(f"\nestimate_total_cost -> total {c.total_before_funding}; could not price:")
    for m in c.missing:
        print(f"  - {m[:130]}")
    linked = [s for s in scholarships if s.id in p.scholarship_ids]
    print("\nfind_scholarships ->")
    for m in find_scholarships(student, p, linked, today):
        print(f"  - {m.scholarship_id}: {m.overall}. {m.combinable_note}")
    print("\nbuild_timeline ->")
    for t in build_timeline(student, [p], linked, today):
        print(f"  - {str(t.due or 'no date'):10} [{t.kind}] {t.title[:70]}")
    print()
