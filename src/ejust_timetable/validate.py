"""Cheap checks before solving, with messages a timetable maintainer can act on."""
from __future__ import annotations

from collections import Counter, defaultdict

from .model import Issue, Semester
from .sessions import Session, expand_sessions, lecture_options, practical_options

OFF = "offerings.csv"


def _halves(s: Session) -> int:
    return 2 if s.length == "full" else 1


def _reference_issues(sem: Semester) -> list[Issue]:
    issues: list[Issue] = []
    group_ids = {g.id for g in sem.groups}
    room_ids = {r.id for r in sem.rooms}

    keys = Counter(k for g in sem.groups for k in g.section_keys)
    for k, n in keys.items():
        if n > 1:
            issues.append(Issue("groups.csv", None, f"section {k} is defined by more than one group "
                                                    "(check year/program/first_section)"))

    block_lectures: dict[str, set[int]] = defaultdict(set)
    for o in sem.offerings:
        for g in o.groups:
            if g not in group_ids:
                issues.append(Issue(OFF, o.row, f"unknown group '{g}' (not in groups.csv)"))
        if not o.groups:
            issues.append(Issue(OFF, o.row, "no groups given"))
        if o.course_id not in sem.courses:
            issues.append(Issue(OFF, o.row, f"unknown course '{o.course_id}' (not in Courses.csv)"))
        if o.lab_room and o.lab_room not in room_ids:
            issues.append(Issue(OFF, o.row, f"unknown lab_room '{o.lab_room}' (not in Rooms.csv)"))
        if o.elective_block:
            block_lectures[o.elective_block].add(o.lectures)
    for b, counts in block_lectures.items():
        if len(counts) > 1:
            issues.append(Issue(OFF, None, f"elective block '{b}': all its rows must have the same number "
                                           f"of lectures (found {sorted(counts)})"))
    if issues:
        return issues

    for o in sem.offerings:
        if o.lectures and not lecture_options(sem, o):
            issues.append(Issue(OFF, o.row, f"no one can teach the {o.course_id} lecture: list lecturers "
                                            "or qualify someone in instructors.csv"))
        if (o.tutorials or o.labs) and not practical_options(sem, o):
            issues.append(Issue(OFF, o.row, f"no one can teach {o.course_id} tutorials/labs: list tas "
                                            "or qualify someone in instructors.csv"))
    return issues


def precheck(sem: Semester) -> list[Issue]:
    issues = _reference_issues(sem)
    if issues:
        return issues

    sessions = expand_sessions(sem)
    row_of = {}
    for r, o in enumerate(sem.offerings, start=1):
        row_of[f"{o.course_id}-R{r}"] = o.row

    def row(s: Session) -> int | None:
        return row_of.get(s.id.rsplit("-", 1)[0]) or row_of.get(s.unit.split("|")[0])

    # rooms
    reported = set()
    for s in sessions:
        if s.pinned_room:
            room = sem.room(s.pinned_room)
            if room.capacity < s.size and (s.unit, "pin") not in reported:
                reported.add((s.unit, "pin"))
                issues.append(Issue(OFF, row(s), f"{s.course} {s.kind} has {s.size} students but its "
                                                  f"lab_room {room.id} holds {room.capacity}"))
            continue
        fitting = [r for r in sem.rooms if r.type == s.room_type]
        if not fitting:
            if s.room_type not in reported:
                reported.add(s.room_type)
                issues.append(Issue("Rooms.csv", None, f"no room of type '{s.room_type}' "
                                                       f"(needed for {s.course} {s.kind})"))
            continue
        biggest = max(r.capacity for r in fitting)
        if biggest < s.size and (s.course, s.kind, s.size) not in reported:
            reported.add((s.course, s.kind, s.size))
            issues.append(Issue(OFF, row(s), f"{s.course} {s.kind} has {s.size} students but the biggest "
                                              f"'{s.room_type}' room holds {biggest}"))

    # teacher load (only where the teacher has no alternative)
    week = sem.halves
    need: Counter[str] = Counter()
    for s in sessions:
        if len(s.teacher_options) == 1:
            for t in s.teacher_options[0]:
                need[t] += _halves(s)
    for tid, n in need.items():
        t = sem.teachers[tid]
        if t.is_pool:
            continue
        avail = sum(1 for h in week if h.day not in t.unavailable_days)
        if n > avail:
            issues.append(Issue("instructors.csv", None, f"{t.name} must teach {n} half-blocks a week but is "
                                                         f"available for only {avail}"))

    # section load (an elective block's parallel lectures count once)
    load: Counter[str] = Counter()
    counted = set()
    for s in sessions:
        if s.elective_block:
            if (s.elective_block, s.block_seq) in counted:
                continue
            counted.add((s.elective_block, s.block_seq))
        for u in s.student_units:
            load[u] += _halves(s)
    for u, n in sorted(load.items()):
        if n > len(week):
            issues.append(Issue(OFF, None, f"section {u} needs {n} half-blocks a week but the week has "
                                           f"only {len(week)}"))
    return issues
