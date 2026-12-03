"""Independent verifier of every hard rule (spec §6.1). Deliberately does not import the solver:
a solver bug must not be able to hide itself from this check."""
from __future__ import annotations

from collections import defaultdict

from .model import Placement, Semester, occupied
from .sessions import Session


def check(sem: Semester, sessions: list[Session], placements: list[Placement]) -> list[str]:
    errs: list[str] = []
    by_id = {s.id: s for s in sessions}
    halves = {h.id: h for h in sem.halves}
    rooms = {r.id: r for r in sem.rooms}

    placed: dict[str, Placement] = {}
    for p in placements:
        if p.session_id not in by_id:
            errs.append(f"unknown session {p.session_id}")
        elif p.session_id in placed:
            errs.append(f"{p.session_id} is placed more than once")
        else:
            placed[p.session_id] = p
    for sid in by_id:
        if sid not in placed:
            errs.append(f"{sid} is not placed")

    students: dict[tuple[str, str], dict[object, str]] = defaultdict(dict)
    teachers: dict[tuple[str, str], list[str]] = defaultdict(list)
    room_use: dict[tuple[str, str], list[str]] = defaultdict(list)
    unit_teachers: dict[str, set[tuple[str, ...]]] = defaultdict(set)
    block_starts: dict[tuple[str, int], set[str]] = defaultdict(set)

    for sid, p in placed.items():
        s = by_id[sid]
        if p.start not in halves:
            errs.append(f"{sid}: unknown start '{p.start}'")
            continue
        if s.length == "full" and not p.start.endswith("a"):
            errs.append(f"{sid} is a full-block session and must begin at the start of a block (got {p.start})")
            continue
        day = halves[p.start].day

        if tuple(p.teachers) not in s.teacher_options:
            errs.append(f"{sid}: teachers {', '.join(p.teachers)} are not one of the allowed options")
        for tid in p.teachers:
            t = sem.teachers.get(tid)
            if t and day in t.unavailable_days:
                errs.append(f"{t.name} is not available on {day} ({sid})")
        unit_teachers[s.unit].add(tuple(p.teachers))

        room = rooms.get(p.room_id)
        if room is None:
            errs.append(f"{sid}: unknown room '{p.room_id}'")
        else:
            if s.pinned_room and p.room_id != s.pinned_room:
                errs.append(f"{sid} must be in room {s.pinned_room}, not {p.room_id}")
            if not s.pinned_room and room.type != s.room_type:
                errs.append(f"{sid}: room {room.id} is a {room.type} room, needs a {s.room_type} room")
            if room.capacity < s.size:
                errs.append(f"{sid}: room {room.id} holds {room.capacity} but {s.size} students attend")

        if s.elective_block:
            block_starts[(s.elective_block, s.block_seq)].add(p.start)
        key = (s.elective_block, s.block_seq) if s.elective_block else sid
        for h in occupied(s.length, p.start):
            for u in s.student_units:
                students[(u, h)].setdefault(key, sid)
            for tid in p.teachers:
                t = sem.teachers.get(tid)
                if t and not t.is_pool:
                    teachers[(tid, h)].append(sid)
            room_use[(p.room_id, h)].append(sid)

    for (u, h), ids in sorted(students.items()):
        if len(ids) > 1:
            errs.append(f"section {u} has two sessions at {h}: {', '.join(sorted(ids.values()))}")
    for (tid, h), ids in sorted(teachers.items()):
        if len(ids) > 1:
            errs.append(f"{sem.teachers[tid].name} teaches two sessions at {h}: {', '.join(sorted(ids))}")
    for (rid, h), ids in sorted(room_use.items()):
        if len(ids) > 1:
            errs.append(f"room {rid} has two sessions at {h}: {', '.join(sorted(ids))}")
    for unit, opts in sorted(unit_teachers.items()):
        if len(opts) > 1:
            errs.append(f"{unit}: one section's tutorials/labs must all have the same teacher")
    for (b, seq), starts in sorted(block_starts.items()):
        if len(starts) > 1:
            errs.append(f"elective block {b}: lecture {seq} options must run at the same time")
    return errs
