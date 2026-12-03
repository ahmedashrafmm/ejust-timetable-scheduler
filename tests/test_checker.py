"""Checker tests: one hand-made valid timetable for the tiny fixture, then one break per rule.

Tiny week: Sun-1, Sun-2, Mon-1, Mon-2 (each = halves a/b). T2 is not available on Monday.
Valid layout: lectures on Monday; section labs on Sunday (T1); while one section is in its lab,
the other has its tutorial (T2).
"""
import pytest

from conftest import rewrite
from ejust_timetable.checker import check
from ejust_timetable.loader import load_semester
from ejust_timetable.model import Placement as P
from ejust_timetable.sessions import expand_sessions

VALID = [
    P("C101-R1-L1", "Mon-1a", "H1", ("P1",)),
    P("C102-R2-L1", "Mon-2a", "H1", ("P1",)),
    P("C102-R2-Y1-S1-B1", "Sun-1a", "L1", ("T1",)),
    P("C101-R1-Y1-S2-T1", "Sun-1a", "C1", ("T2",)),
    P("C102-R2-Y1-S2-B1", "Sun-2a", "L1", ("T1",)),
    P("C101-R1-Y1-S1-T1", "Sun-2b", "C1", ("T2",)),
]


@pytest.fixture
def ss(tiny):
    return expand_sessions(tiny)


def swap(pl, sid, **kw):
    out = []
    for p in pl:
        if p.session_id == sid:
            d = dict(session_id=p.session_id, start=p.start, room_id=p.room_id, teachers=p.teachers)
            d.update(kw)
            p = P(**d)
        out.append(p)
    return out


def errors(sem, pl):
    return check(sem, expand_sessions(sem), pl)


def test_valid_hand_timetable(tiny, ss):
    assert check(tiny, ss, VALID) == []


def test_allows_parallel_sections(tiny, ss):
    # VALID already has S1's lab and S2's tutorial in the same half
    assert check(tiny, ss, VALID) == []


def test_detects_missing_session(tiny, ss):
    errs = check(tiny, ss, VALID[:-1])
    assert any("C101-R1-Y1-S1-T1" in e and "not placed" in e for e in errs)


def test_detects_unknown_or_duplicate_placement(tiny, ss):
    errs = check(tiny, ss, VALID + [VALID[0]])
    assert any("more than once" in e for e in errs)


def test_detects_unit_clash(tiny, ss):
    errs = check(tiny, ss, swap(VALID, "C101-R1-Y1-S1-T1", start="Sun-1b"))   # inside S1's lab
    assert any("Y1-S1" in e for e in errs)


def test_detects_full_session_on_second_half(tiny, ss):
    errs = check(tiny, ss, swap(VALID, "C101-R1-L1", start="Mon-1b"))
    assert any("C101-R1-L1" in e and "start of a block" in e for e in errs)


def test_detects_unknown_half(tiny, ss):
    errs = check(tiny, ss, swap(VALID, "C101-R1-L1", start="Fri-9a"))
    assert any("Fri-9a" in e for e in errs)


def test_detects_teacher_clash(tiny, ss):
    errs = check(tiny, ss, swap(VALID, "C101-R1-Y1-S2-T1", teachers=("T1",)))
    assert any("Eng. Demo Two" in e for e in errs)


def test_detects_teacher_not_allowed(tiny, ss):
    errs = check(tiny, ss, swap(VALID, "C101-R1-L1", teachers=("T1",)))
    assert any("C101-R1-L1" in e and "not one of" in e for e in errs)


def test_detects_capacity(tiny, ss):
    errs = check(tiny, ss, swap(VALID, "C101-R1-L1", room_id="C2"))
    assert any("C2" in e and "40" in e for e in errs)


def test_detects_room_type(tiny, ss):
    errs = check(tiny, ss, swap(VALID, "C102-R2-Y1-S1-B1", room_id="C2"))
    assert any("C2" in e and "Lab" in e for e in errs)


# --- rules that need a slightly different semester -------------------------------------------

def tutorials_only(tiny_copy, tas, extra=""):
    rewrite(tiny_copy, "offerings.csv",
            "groups,course_id,lectures,tutorials,labs,tas\n" f"G1,C101,0,1,0,{tas}\n" + extra)
    return load_semester(tiny_copy)


def test_pool_teacher_may_overlap(tiny_copy):
    sem = tutorials_only(tiny_copy, "B1")
    pl = [P("C101-R1-Y1-S1-T1", "Sun-1a", "C1", ("B1",)), P("C101-R1-Y1-S2-T1", "Sun-1a", "C2", ("B1",))]
    assert errors(sem, pl) == []


def test_detects_unavailable_teacher(tiny_copy):
    sem = tutorials_only(tiny_copy, "T1;T2")
    pl = [P("C101-R1-Y1-S1-T1", "Mon-1a", "C1", ("T2",)), P("C101-R1-Y1-S2-T1", "Sun-1a", "C2", ("T1",))]
    errs = errors(sem, pl)
    assert any("Eng. Demo Three" in e and "Monday" in e for e in errs)


def test_detects_room_clash(tiny_copy):
    sem = tutorials_only(tiny_copy, "T1;T2")
    pl = [P("C101-R1-Y1-S1-T1", "Sun-1a", "C1", ("T1",)), P("C101-R1-Y1-S2-T1", "Sun-1a", "C1", ("T2",))]
    errs = errors(sem, pl)
    assert len(errs) == 1 and "room C1" in errs[0]


def test_detects_half_overlap_with_full(tiny_copy):
    rewrite(tiny_copy, "offerings.csv",
            "groups,course_id,lectures,tutorials,labs,lecturers,tas\nG1,C101,1,1,0,P1,T1;T2\n")
    sem = load_semester(tiny_copy)
    pl = [P("C101-R1-L1", "Sun-1a", "H1", ("P1",)),
          P("C101-R1-Y1-S1-T1", "Sun-1b", "C1", ("T1",)),
          P("C101-R1-Y1-S2-T1", "Sun-2a", "C1", ("T1",))]
    errs = errors(sem, pl)
    assert len(errs) == 1 and "Y1-S1" in errs[0] and "Sun-1b" in errs[0]


def test_detects_split_ta(tiny_copy):
    rewrite(tiny_copy, "offerings.csv",
            "groups,course_id,lectures,tutorials,labs,tas\nG1,C101,0,1,1,T1;T2\n")
    sem = load_semester(tiny_copy)
    pl = [P("C101-R1-Y1-S1-T1", "Sun-1a", "C1", ("T1",)),
          P("C101-R1-Y1-S1-B1", "Sun-2a", "L1", ("T2",)),
          P("C101-R1-Y1-S2-T1", "Sun-1b", "C1", ("T1",)),
          P("C101-R1-Y1-S2-B1", "Mon-1a", "L1", ("T1",))]
    errs = errors(sem, pl)
    assert len(errs) == 1 and "same teacher" in errs[0] and "Y1-S1" in errs[0]


def test_elective_block_must_share_start(tiny_copy):
    rewrite(tiny_copy, "offerings.csv",
            "groups,course_id,lectures,elective_block,students,lecturers\n"
            "G1,C101,1,E1,20,P1\nG1,C102,1,E1,20,T1\n")
    sem = load_semester(tiny_copy)
    same = [P("C101-R1-L1", "Sun-1a", "H1", ("P1",)), P("C102-R2-L1", "Sun-1a", "C1", ("T1",))]
    assert errors(sem, same) == []          # parallel options are not a student clash
    apart = [P("C101-R1-L1", "Sun-1a", "H1", ("P1",)), P("C102-R2-L1", "Sun-2a", "C1", ("T1",))]
    errs = errors(sem, apart)
    assert any("E1" in e and "same time" in e for e in errs)
