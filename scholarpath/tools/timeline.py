"""build_timeline: dated tasks from deadlines. Lead times are ASSUMPTIONS (see config.py)."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Sequence

from scholarpath.config import ENGLISH_TEST_LEAD_DAYS
from scholarpath.schemas import Programme, Scholarship, StudentProfile, Task
from scholarpath.tools.scholarships import applies_to


def build_timeline(profile: StudentProfile, programmes: Sequence[Programme],
                   scholarships: Sequence[Scholarship], today: date) -> list[Task]:
    tasks: list[Task] = []
    for p in programmes:
        if p.deadline is None:
            tasks.append(Task(due=None, kind="check", programme_id=p.id,
                              title=f"{p.id}: deadline not announced in my record; check the official page",
                              note=p.deadline_note))
        else:
            note = p.deadline_note
            if p.status == "previous_cycle":
                note = (note + " " if note else "") + f"Date is from the {p.intake} intake; expect a similar window, confirm for yours."
            tasks.append(Task(due=p.deadline, kind="deadline", programme_id=p.id,
                              title=f"{p.id}: application deadline", note=note))
            if p.requirements.english_tests and not any(
                    profile.english.get(t, 0) >= m for t, m in p.requirements.english_tests.items()):
                tasks.append(Task(due=p.deadline - timedelta(days=ENGLISH_TEST_LEAD_DAYS), kind="test",
                                  programme_id=p.id,
                                  title=f"{p.id}: hold an English-test result by this date",
                                  note=f"Assumption: {ENGLISH_TEST_LEAD_DAYS} days before the deadline."))
        for s in scholarships:
            if applies_to(s, p) and s.deadline is not None:
                tasks.append(Task(due=s.deadline, kind="scholarship", programme_id=p.id,
                                  title=f"{s.id} ({s.name}): scholarship deadline"))
    tasks.sort(key=lambda t: (t.due is None, t.due or date.max, t.title))
    return tasks
