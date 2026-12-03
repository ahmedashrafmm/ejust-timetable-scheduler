"""Expand offering rows into the individual weekly sessions the solver places."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .model import Offering, Semester


@dataclass(frozen=True)
class Session:
    id: str
    course: str
    kind: Literal["lecture", "tutorial", "lab"]
    length: Literal["full", "half"]
    groups: tuple[str, ...]
    section: str | None
    size: int
    room_type: str
    pinned_room: str | None
    teacher_options: tuple[tuple[str, ...], ...]
    unit: str                       # sessions sharing a unit share their teacher
    student_units: tuple[str, ...]  # section keys whose students attend
    elective_block: str | None = None
    block_seq: int | None = None
    label: str = ""


def lecture_options(sem: Semester, o: Offering) -> tuple[tuple[str, ...], ...]:
    if o.lecturers:
        return (o.lecturers,)
    return tuple((t.id,) for t in sem.teachers.values()
                 if not t.is_ta and not t.is_pool and o.course_id in t.qualified)


def practical_options(sem: Semester, o: Offering) -> tuple[tuple[str, ...], ...]:
    if o.tas:
        return tuple((t,) for t in o.tas)
    tas = [t.id for t in sem.teachers.values() if t.is_ta and o.course_id in t.qualified]
    if tas:
        return tuple((t,) for t in tas)
    return tuple((t.id,) for t in sem.teachers.values()
                 if not t.is_ta and (o.course_id in t.lab_only or o.course_id in t.qualified))


def row_sections(sem: Semester, o: Offering) -> tuple[str, ...]:
    return tuple(k for gid in o.groups for k in sem.group(gid).section_keys)


def expand_sessions(sem: Semester) -> list[Session]:
    out: list[Session] = []
    for r, o in enumerate(sem.offerings, start=1):
        tag = f"{o.course_id}-R{r}"
        groups = [sem.group(g) for g in o.groups]
        keys = row_sections(sem, o)
        whole = o.students if o.students is not None else sum(g.size for g in groups)
        block = o.elective_block or None

        for n in range(1, o.lectures + 1):
            sid = f"{tag}-L{n}"   # all lectures of a row share one unit -> one lecturer choice
            out.append(Session(sid, o.course_id, "lecture", "full", o.groups, None, whole, "Lecture", None,
                               lecture_options(sem, o), f"{tag}|LEC", keys, block, n if block else None,
                               o.label))

        if o.tutorials == 0 and o.labs == 0:
            continue
        opts = practical_options(sem, o)
        if o.practicals_per == "lecture":
            # one practical group for the whole row, split if no room of the right type holds it
            n = 1
            for kind_count, rtype in ((o.tutorials, "Lecture"), (o.labs, "Lab")):
                if not kind_count:
                    continue
                if rtype == "Lab" and o.lab_room:
                    caps = [r.capacity for r in sem.rooms if r.id == o.lab_room]
                else:
                    caps = [r.capacity for r in sem.rooms if r.type == rtype]
                if caps and max(caps) > 0:
                    n = max(n, -(-whole // max(caps)))
            size = -(-whole // n)
            targets = [(None, "ALL" if n == 1 else f"ALL{i}", size, keys) for i in range(1, n + 1)]
        else:
            targets = [(k, k, g.students_per_section, (k,)) for g in groups for k in g.section_keys]
        for section, key, size, units in targets:
            unit = f"{tag}|{key}"
            for n in range(1, o.tutorials + 1):
                out.append(Session(f"{tag}-{key}-T{n}", o.course_id, "tutorial", o.tutorial_length, o.groups,
                                   section, size, "Lecture", None, opts, unit, units, label=o.label))
            for n in range(1, o.labs + 1):
                out.append(Session(f"{tag}-{key}-B{n}", o.course_id, "lab", "full", o.groups, section, size,
                                   "Lab", o.lab_room or None, opts, unit, units, label=o.label))
    return out
