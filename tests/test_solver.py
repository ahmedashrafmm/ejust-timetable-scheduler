import pytest

from conftest import make_sem
from ejust_timetable.checker import check
from ejust_timetable.sessions import expand_sessions

pytestmark = pytest.mark.solver

ONE_BLOCK = "Sunday,9:00 AM,10:40 AM\n"


def solve_checked(sem, soft=False):
    from ejust_timetable.solver import solve

    ss = expand_sessions(sem)
    res = solve(sem, ss, time_limit_s=20, soft=soft)
    return ss, res


def test_tiny_solves_and_checks(tiny):
    ss, res = solve_checked(tiny)
    assert res.status in ("optimal", "feasible")
    assert check(tiny, ss, res.placements) == []


def test_infeasible_status(tiny_copy):
    sem = make_sem(tiny_copy, slots=ONE_BLOCK,
                   offerings="G1,C101,1,0,,0,,,,P1,,\nG1,C102,1,0,,0,,,,P1,,\n")
    _, res = solve_checked(sem)
    assert res.status == "infeasible" and res.placements == []


def test_half_tutorials_share_a_block(tiny_copy):
    sem = make_sem(tiny_copy, slots=ONE_BLOCK, offerings="G1,C101,0,2,half,0,,,,,T1;T2,\n")
    ss, res = solve_checked(sem)
    assert check(sem, ss, res.placements) == []
    for sec in ("Y1-S1", "Y1-S2"):
        starts = {p.start for p in res.placements if sec in p.session_id}
        assert starts == {"Sun-1a", "Sun-1b"}


def test_pool_teacher_never_clashes(tiny_copy):
    sem = make_sem(tiny_copy, slots=ONE_BLOCK, groups="G1,1,,6,20,1,\n",
                   rooms="H1,Lecture,100\nC1,Lecture,30\nC2,Lecture,30\n",
                   offerings="G1,C101,0,1,half,0,,,,,B1,\n")
    ss, res = solve_checked(sem)
    assert res.status in ("optimal", "feasible")
    assert check(sem, ss, res.placements) == []


def test_elective_block_same_start(tiny_copy):
    sem = make_sem(tiny_copy, offerings=(
        "G1,C101,1,0,,0,,E1,20,P1,,\n"
        "G1,C102,1,0,,0,,E1,20,T1,,\n"
        "G1,C102,1,0,,0,,,,P1,,\n"))
    ss, res = solve_checked(sem)
    assert check(sem, ss, res.placements) == []
    starts = {p.session_id: p.start for p in res.placements}
    assert starts["C101-R1-L1"] == starts["C102-R2-L1"]


def test_joint_lecture_blocks_both_groups(tiny_copy):
    sem = make_sem(tiny_copy, groups="A,3,AID,1,20,1,\nB,3,CSC,1,20,1,\n", offerings=(
        "A;B,C101,1,0,,0,,,,P1,,\n"
        "A,C102,0,1,half,0,,,,,T1,\n"
        "B,C102,0,1,half,0,,,,,T1,\n"))
    ss, res = solve_checked(sem)
    assert check(sem, ss, res.placements) == []
    lec = next(p for p in res.placements if p.session_id.endswith("-L1"))
    block = lec.start[:-1]
    assert all(not p.start.startswith(block) for p in res.placements if "-T" in p.session_id)


def test_same_input_gives_same_timetable(tiny):
    from ejust_timetable.solver import solve

    ss = expand_sessions(tiny)
    a = solve(tiny, ss, time_limit_s=20, soft=True).placements
    b = solve(tiny, ss, time_limit_s=20, soft=True).placements
    assert a == b


def test_rooms_respect_capacity_and_pins(tiny_copy):
    sem = make_sem(tiny_copy, offerings="G1,C102,1,0,,1,,,,P1,T1,L1\n")
    ss, res = solve_checked(sem)
    assert check(sem, ss, res.placements) == []
    rooms = {p.session_id: p.room_id for p in res.placements}
    assert rooms["C102-R1-L1"] == "H1"
    assert all(r == "L1" for sid, r in rooms.items() if "-B" in sid)
