"""Explain an infeasible semester in plain English.

Every rule family of the hard model (one teacher's availability, one section's clash rule, one
room type's capacity, ...) is guarded by an assumption literal. CP-SAT returns a set of those
assumptions that is already infeasible; we shrink it (deletion pass) and describe what is left.
"""
from __future__ import annotations

import time

from ortools.sat.python import cp_model

from .model import Semester
from .sessions import Session
from .solver import build


def _describe(sem: Semester, name: str) -> str:
    kind, _, what = name.partition(":")
    if kind == "availability":
        return f"{what} is only available on some days (PreferredSlots in instructors.csv)"
    if kind == "students":
        return f"section {what} cannot attend two sessions at once"
    if kind == "teacher":
        return f"{what} cannot teach two sessions at once"
    if kind == "room":
        return f"room {what} holds one session at a time"
    if kind == "rooms":
        ids = [r.id for r in sem.rooms if r.type == what]
        shown = ", ".join(ids[:8]) + (", ..." if len(ids) > 8 else "")
        return f"there are only {len(ids)} '{what}' room(s) big enough ({shown})"
    if kind == "block":
        return f"the options of elective block {what} must run at the same time"
    return name


def _hint(kind: str) -> str:
    return {
        "availability": "free another day for that teacher, or give the course another teacher",
        "students": "that section has too many sessions for the free time; move a course or add a time slot",
        "teacher": "split that teacher's load with someone else",
        "room": "pin fewer sessions to that room or add another room",
        "rooms": "add rooms of that type, or spread those sessions over more time slots",
        "block": "check the elective block's teachers and rooms",
    }.get(kind, "")


def _infeasible_with(sem, sessions, keep: set[str], limit: float) -> tuple[bool, list[str]]:
    lits: dict[str, object] = {}
    b = build(sem, sessions, relax=lits)
    for name, v in lits.items():
        if name not in keep:
            b.model.Add(v == 0)
    b.model.AddAssumptions([v for n, v in lits.items() if n in keep])
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(limit, 1.0)
    solver.parameters.num_workers = 1
    st = solver.Solve(b.model)
    if st != cp_model.INFEASIBLE:
        return False, []
    index = {v.Index(): n for n, v in lits.items()}
    core = [index[i] for i in solver.SufficientAssumptionsForInfeasibility() if i in index]
    return True, core


def explain_infeasible(sem: Semester, sessions: list[Session], time_limit_s: int = 30) -> list[str]:
    deadline = time.monotonic() + time_limit_s
    lits: dict[str, object] = {}
    build(sem, sessions, relax=lits)
    ok, core = _infeasible_with(sem, sessions, set(lits), time_limit_s / 2)
    if not ok or not core:
        return ["No timetable exists, but no short explanation was found within the time limit. "
                "Check the pre-check messages and try relaxing teacher days or adding time slots."]

    # deletion pass: drop rules that are not needed for the conflict
    core_set = list(dict.fromkeys(core))
    for name in list(core_set):
        if time.monotonic() > deadline or len(core_set) <= 1:
            break
        trial = set(core_set) - {name}
        still, _ = _infeasible_with(sem, sessions, trial, min(5.0, deadline - time.monotonic()))
        if still:
            core_set.remove(name)

    lines = ["No timetable can satisfy these rules together:"]
    for name in core_set:
        lines.append(f"- {_describe(sem, name)}")
    hints = list(dict.fromkeys(_hint(n.partition(':')[0]) for n in core_set if _hint(n.partition(':')[0])))
    if hints:
        lines.append("Try: " + "; or ".join(hints) + ".")
    return lines
