import pytest

from conftest import make_sem
from ejust_timetable.checker import check
from ejust_timetable.sessions import expand_sessions

pytestmark = pytest.mark.solver


def only(term, extra=""):
    w = {"gaps": 0, "spread": 0, "slot_penalty": 0, "ta_balance": 0, term: 10}
    return "name: Soft\nweights:\n" + "".join(f"  {k}: {v}\n" for k, v in w.items()) + extra


def run(sem):
    from ejust_timetable.solver import solve

    ss = expand_sessions(sem)
    res = solve(sem, ss, time_limit_s=20, soft=True)
    assert res.status == "optimal"
    assert check(sem, ss, res.placements) == []
    return {p.session_id: p for p in res.placements}, res


def test_avoids_gap(tiny_copy):
    sem = make_sem(tiny_copy, yaml_text=only("gaps"),
                   slots="Sunday,9:00 AM,10:40 AM\nSunday,10:45 AM,12:25 PM\nSunday,12:30 PM,2:10 PM\n",
                   offerings="G1,C101,2,0,,0,,,,P1,,\n")
    pl, res = run(sem)
    blocks = sorted(int(p.start[4]) for p in pl.values())
    assert blocks[1] - blocks[0] == 1
    assert res.breakdown["gaps"] == 0


def test_spreads_course(tiny_copy):
    sem = make_sem(tiny_copy, yaml_text=only("spread"), offerings="G1,C101,1,1,half,0,,,,P1,T1,\n")
    pl, res = run(sem)
    lec_day = pl["C101-R1-L1"].start[:3]
    assert all(p.start[:3] != lec_day for sid, p in pl.items() if "-T" in sid)
    assert res.breakdown["spread"] == 0


def test_avoids_penalised_block(tiny_copy):
    sem = make_sem(tiny_copy, yaml_text=only("slot_penalty", "avoid_blocks: [1]\n"),
                   offerings="G1,C101,1,0,,0,,,,P1,,\n")
    pl, res = run(sem)
    assert pl["C101-R1-L1"].start.endswith("-2a")
    assert res.breakdown["slot_penalty"] == 0


def test_balances_tas(tiny_copy):
    sem = make_sem(tiny_copy, yaml_text=only("ta_balance"), groups="G1,1,,4,20,1,\n",
                   rooms="C1,Lecture,30\nC2,Lecture,30\n",
                   offerings="G1,C101,0,1,half,0,,,,,T1;T2,\n")
    pl, res = run(sem)
    loads = [sum(1 for p in pl.values() if p.teachers == (t,)) for t in ("T1", "T2")]
    assert loads == [2, 2]
    assert res.breakdown["ta_balance"] == 0


def test_soft_never_breaks_hard(tiny):
    pl, res = run(tiny)
    assert set(res.breakdown) == {"gaps", "spread", "slot_penalty", "ta_balance"}
