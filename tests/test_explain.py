import pytest

from conftest import make_sem, rewrite
from ejust_timetable.sessions import expand_sessions
from ejust_timetable.validate import precheck

pytestmark = pytest.mark.solver

TWO_DAYS = "Sunday,9:00 AM,10:40 AM\nMonday,9:00 AM,10:40 AM\n"


def explain(sem):
    from ejust_timetable.explain import explain_infeasible
    from ejust_timetable.solver import solve

    ss = expand_sessions(sem)
    assert precheck(sem) == []
    assert solve(sem, ss, time_limit_s=10, soft=False).status == "infeasible"
    return explain_infeasible(sem, ss, time_limit_s=10)


def test_explains_availability(tiny_copy):
    rewrite(tiny_copy, "instructors.csv",
            "InstructorID,Name,Role,PreferredSlots\n"
            "P1,Dr. Demo One,Doctor,Not on Monday\nP2,Dr. Demo Four,Doctor,Not on Monday\n")
    sem = make_sem(tiny_copy, slots=TWO_DAYS,
                   offerings="G1,C101,1,0,,0,,,,P1,,\nG1,C102,1,0,,0,,,,P2,,\n")
    text = "\n".join(explain(sem))
    assert "Dr. Demo One" in text or "Dr. Demo Four" in text
    assert "Y1-S1" in text or "Y1-S2" in text


def test_explains_room_shortage(tiny_copy):
    sem = make_sem(tiny_copy, slots=TWO_DAYS,
                   groups="A,3,AID,1,20,1,\nB,3,CSC,1,20,1,\nC,3,BIF,1,20,1,\n",
                   offerings="A,C102,0,0,,1,,,,,B1,\nB,C102,0,0,,1,,,,,B1,\nC,C102,0,0,,1,,,,,B1,\n")
    text = "\n".join(explain(sem))
    assert "L1" in text and "Lab" in text


def test_always_returns_text(tiny_copy):
    sem = make_sem(tiny_copy, slots="Sunday,9:00 AM,10:40 AM\nMonday,9:00 AM,10:40 AM\n",
                   offerings="G1,C101,1,0,,0,,,,P1,,\nG1,C102,1,0,,0,,,,T1,,\nG1,C101,0,1,half,0,,,,,T2,\n")
    from ejust_timetable.explain import explain_infeasible

    lines = explain_infeasible(sem, expand_sessions(sem), time_limit_s=10)
    assert len(lines) >= 1 and all(isinstance(line, str) and line for line in lines)
