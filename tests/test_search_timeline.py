from datetime import date, timedelta

from scholarpath.tools import build_timeline, search_programmes
from tests.conftest import make_programme, make_scholarship


def test_search_filters():
    ps = [make_programme(id="A", country="DE", fields=["ai"]),
          make_programme(id="B", country="IT", fields=["ds"]),
          make_programme(id="C", country="IT", fields=["se"], intake="2026-autumn", language="it")]
    assert [p.id for p in search_programmes(ps, countries=["IT"])] == ["B", "C"]
    assert [p.id for p in search_programmes(ps, fields=["ai", "ds"])] == ["A", "B"]
    assert [p.id for p in search_programmes(ps, intake="2027-autumn", language="en")] == ["A", "B"]
    assert len(search_programmes(ps)) == 3


def test_timeline_adds_english_test_task_and_sorts(student, prog, today):
    sch = make_scholarship(deadline=date(2026, 11, 25))   # earlier than the test date (2026-12-01)
    tasks = build_timeline(student, [prog], [sch], today)
    kinds = [t.kind for t in tasks]
    assert kinds == ["scholarship", "test", "deadline"]            # sorted by date
    test = next(t for t in tasks if t.kind == "test")
    assert test.due == prog.deadline - timedelta(days=45) and "Assumption" in test.note


def test_no_test_task_when_student_already_qualifies(student, prog, today):
    student.english = {"IELTS": 7.0}
    assert [t.kind for t in build_timeline(student, [prog], [], today)] == ["deadline"]


def test_unannounced_deadline_goes_last_as_check(student, today):
    p = make_programme(id="NODL", deadline=None)
    q = make_programme(id="WITHDL")
    tasks = build_timeline(student, [p, q], [], today)
    assert tasks[-1].kind == "check" and tasks[-1].due is None


def test_previous_cycle_deadline_is_labelled(student, today):
    p = make_programme(status="previous_cycle", deadline=date(2025, 2, 15), intake="2025-autumn")
    t = next(x for x in build_timeline(student, [p], [], today) if x.kind == "deadline")
    assert "2025-autumn" in t.note
