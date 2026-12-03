"""CP-SAT timetable model.

Stage 1 (one CP-SAT model) decides, for every session, its start half and its teacher option.
Rooms are handled by *counting*: in every half, for every room type and every size n, the
sessions needing a room of at least n seats must not outnumber such rooms. That keeps the model
small at real size. Stage 2 then assigns concrete rooms block by block with a tiny exact model.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Literal

from ortools.sat.python import cp_model

from .model import Placement, Semester, occupied
from .sessions import Session

Status = Literal["optimal", "feasible", "infeasible", "unknown"]


@dataclass
class SolveResult:
    status: Status
    placements: list[Placement] = field(default_factory=list)
    objective: int | None = None
    breakdown: dict[str, int] = field(default_factory=dict)
    message: str = ""


@dataclass
class Built:
    """The stage-1 model and the handles explain.py and the soft terms need."""
    model: cp_model.CpModel
    x: dict[str, dict[str, cp_model.IntVar]]          # session -> start half -> bool
    y: dict[str, dict[tuple[str, ...], object]]        # unit -> option -> bool (or True)
    unit_options: dict[str, tuple[tuple[str, ...], ...]]
    halves: list
    student_occ: dict[tuple[str, str], list]          # (section, half) -> vars
    families: dict[str, list[cp_model.Constraint]] = field(default_factory=dict)


def allowed_starts(sem: Semester, s: Session) -> list[str]:
    out = []
    for h in sem.halves:
        if s.length == "full" and not h.id.endswith("a"):
            continue
        if any(all(h.day not in sem.teachers[t].unavailable_days for t in opt) for opt in s.teacher_options):
            out.append(h.id)
    return out


def build(sem: Semester, sessions: list[Session], *, relax: dict[str, object] | None = None) -> Built:
    """Hard-rule model. With `relax`, each rule family is enforced only if its literal is true
    (used by explain.py); keys are family names such as 'students:Y1-S1'."""
    m = cp_model.CpModel()
    halves = sem.halves
    day_of = {h.id: h.day for h in halves}
    relax = relax if relax is not None else None

    def lit(name: str):
        if relax is None:
            return None
        if name not in relax:
            relax[name] = m.NewBoolVar(name)
        return relax[name]

    def add(ct, name: str):
        lv = lit(name)
        if lv is not None:
            ct.OnlyEnforceIf(lv)
        return ct

    x: dict[str, dict[str, cp_model.IntVar]] = {}
    for s in sessions:
        starts = [h.id for h in halves if not (s.length == "full" and not h.id.endswith("a"))] \
            if relax is not None else allowed_starts(sem, s)
        x[s.id] = {t: m.NewBoolVar(f"x[{s.id},{t}]") for t in starts}
        m.AddExactlyOne(x[s.id].values())

    # teacher option per unit
    unit_options: dict[str, tuple[tuple[str, ...], ...]] = {}
    unit_sessions: dict[str, list[Session]] = defaultdict(list)
    for s in sessions:
        unit_options[s.unit] = s.teacher_options
        unit_sessions[s.unit].append(s)
    y: dict[str, dict[tuple[str, ...], object]] = {}
    for u, opts in unit_options.items():
        if len(opts) == 1:
            y[u] = {opts[0]: True}
        else:
            y[u] = {o: m.NewBoolVar(f"y[{u},{'+'.join(o)}]") for o in opts}
            m.AddExactlyOne(y[u].values())

    # availability: an option unavailable that day cannot be chosen with that start
    for u, ss in unit_sessions.items():
        for o, yv in y[u].items():
            bad_days = {d for t in o for d in sem.teachers[t].unavailable_days}
            if not bad_days:
                continue
            for s in ss:
                for t, xv in x[s.id].items():
                    if day_of[t] in bad_days:
                        tname = ", ".join(sem.teachers[k].name for k in o)
                        if yv is True:
                            add(m.Add(xv == 0), f"availability:{tname}")
                        else:
                            add(m.AddBoolOr([xv.Not(), yv.Not()]), f"availability:{tname}")

    # occupancy lists
    student_occ: dict[tuple[str, str], list] = defaultdict(list)
    teacher_occ: dict[tuple[str, str], list] = defaultdict(list)
    pinned_occ: dict[tuple[str, str], list] = defaultdict(list)
    type_occ: dict[tuple[str, str], list[tuple[int, object]]] = defaultdict(list)

    # elective blocks: one representative per (block, seq); members start together
    reps: dict[tuple[str, int], Session] = {}
    rep_units: dict[tuple[str, int], set[str]] = defaultdict(set)
    for s in sessions:
        if s.elective_block:
            key = (s.elective_block, s.block_seq)
            rep_units[key].update(s.student_units)
            if key not in reps:
                reps[key] = s
            else:
                r = reps[key]
                for t in set(x[r.id]) | set(x[s.id]):
                    a, b = x[r.id].get(t), x[s.id].get(t)
                    add(m.Add((a if a is not None else 0) == (b if b is not None else 0)),
                        f"block:{s.elective_block}")

    for s in sessions:
        is_member = s.elective_block and reps[(s.elective_block, s.block_seq)].id != s.id
        units = rep_units[(s.elective_block, s.block_seq)] if s.elective_block else s.student_units
        for t, xv in x[s.id].items():
            for h in occupied(s.length, t):
                if not is_member:
                    for u in units:
                        student_occ[(u, h)].append(xv)
                if s.pinned_room:
                    pinned_occ[(s.pinned_room, h)].append(xv)
                else:
                    type_occ[(s.room_type, h)].append((s.size, xv))
                for o, yv in y[s.unit].items():
                    for k in o:
                        if sem.teachers[k].is_pool:
                            continue
                        if yv is True:
                            teacher_occ[(k, h)].append(xv)
                        else:
                            z = m.NewBoolVar("")
                            m.AddBoolOr([xv.Not(), yv.Not(), z])
                            teacher_occ[(k, h)].append(z)

    for (u, h), vs in student_occ.items():
        if len(vs) > 1:
            add(m.AddAtMostOne(vs), f"students:{u}")
    for (k, h), vs in teacher_occ.items():
        if len(vs) > 1:
            add(m.AddAtMostOne(vs), f"teacher:{sem.teachers[k].name}")
    for (r, h), vs in pinned_occ.items():
        if len(vs) > 1:
            add(m.AddAtMostOne(vs), f"room:{r}")

    pinned_rooms = {s.pinned_room for s in sessions if s.pinned_room}
    for (rtype, h), items in type_occ.items():
        caps = [r.capacity for r in sem.rooms if r.type == rtype and r.id not in pinned_rooms]
        for n in sorted({size for size, _ in items}):
            vs = [v for size, v in items if size >= n]
            limit = sum(1 for c in caps if c >= n)
            if len(vs) > limit:
                add(m.Add(sum(vs) <= limit), f"rooms:{rtype}")

    return Built(m, x, y, unit_options, halves, student_occ)


def add_soft(sem: Semester, sessions: list[Session], b: Built) -> dict[str, object]:
    """Soft preference terms (spec §6.2). Returns term name -> linear expression."""
    m = b.model
    days = sem.days
    halves_by_day = {d: [h.id for h in b.halves if h.day == d] for d in days}
    terms: dict[str, object] = {}

    # gaps: idle halves between a section's first and last session of a day
    gap_vars = []
    units = sorted({u for (u, _) in b.student_occ})
    for u in units:
        for d in days:
            hs = halves_by_day[d]
            occ = []
            for h in hs:
                vs = b.student_occ.get((u, h), [])
                o = m.NewBoolVar("")
                m.Add(o == sum(vs)) if vs else m.Add(o == 0)
                occ.append(o)
            if sum(1 for h in hs if b.student_occ.get((u, h))) < 2:
                continue
            for i in range(1, len(hs) - 1):
                before, after = m.NewBoolVar(""), m.NewBoolVar("")
                m.AddMaxEquality(before, occ[:i])
                m.AddMaxEquality(after, occ[i + 1:])
                g = m.NewBoolVar("")
                m.Add(g >= before + after - 1 - occ[i])
                gap_vars.append(g)
    terms["gaps"] = sum(gap_vars)

    # spread: a row's sessions for one section on the same day
    day_of = {h.id: h.day for h in b.halves}
    per: dict[tuple[str, str, str], list] = defaultdict(list)
    for s in sessions:
        tag = s.unit.split("|")[0] if "|" in s.unit else s.id.rsplit("-", 1)[0]
        for u in s.student_units:
            for t, xv in b.x[s.id].items():
                per[(tag, u, day_of[t])].append(xv)
    excess = []
    for vs in per.values():
        if len(vs) > 1:
            e = m.NewIntVar(0, len(vs), "")
            m.Add(e >= sum(vs) - 1)
            excess.append(e)
    terms["spread"] = sum(excess)

    # slot penalty: blocks the semester wants to avoid
    avoid = set(sem.config.avoid_blocks)
    block_index = {h.id: sem.block(h.block).index for h in b.halves}
    terms["slot_penalty"] = sum(xv for s in sessions for t, xv in b.x[s.id].items() if block_index[t] in avoid)

    # TA balance: sections per option within one offering row
    rows: dict[str, list[str]] = defaultdict(list)
    for u in b.y:
        if "|" in u and not u.endswith("|LEC") and len(b.y[u]) > 1:
            rows[u.split("|")[0]].append(u)
    spans = []
    for tag, us in rows.items():
        opts = b.unit_options[us[0]]
        loads = []
        for o in opts:
            ld = m.NewIntVar(0, len(us), "")
            m.Add(ld == sum(b.y[u][o] for u in us))
            loads.append(ld)
        hi, lo = m.NewIntVar(0, len(us), ""), m.NewIntVar(0, len(us), "")
        m.AddMaxEquality(hi, loads)
        m.AddMinEquality(lo, loads)
        spans.append(hi - lo)
    terms["ta_balance"] = sum(spans)
    return terms


def assign_rooms(sem: Semester, sessions: list[Session], starts: dict[str, str]) -> dict[str, str] | None:
    """Concrete rooms per block (tiny exact model per block). None if some block cannot be fitted."""
    by_block: dict[str, list[Session]] = defaultdict(list)
    for s in sessions:
        by_block[starts[s.id][:-1]].append(s)
    pinned = {s.pinned_room for s in sessions if s.pinned_room}
    out: dict[str, str] = {}
    for blk, ss in by_block.items():
        m = cp_model.CpModel()
        r: dict[tuple[str, str], cp_model.IntVar] = {}
        for s in ss:
            if s.pinned_room:
                fits = [s.pinned_room]
            else:
                fits = [rm.id for rm in sem.rooms
                        if rm.type == s.room_type and rm.capacity >= s.size and rm.id not in pinned]
            if not fits:
                return None
            for rid in fits:
                r[(s.id, rid)] = m.NewBoolVar("")
            m.AddExactlyOne(r[(s.id, rid)] for rid in fits)
        for half in ("a", "b"):
            use: dict[str, list] = defaultdict(list)
            for s in ss:
                if blk + half in occupied(s.length, starts[s.id]):
                    for (sid, rid), v in r.items():
                        if sid == s.id:
                            use[rid].append(v)
            for vs in use.values():
                m.AddAtMostOne(vs)
        # prefer the smallest room that fits (keeps big halls free, looks sensible)
        cap = {rm.id: rm.capacity for rm in sem.rooms}
        m.Minimize(sum(cap[rid] * v for (_, rid), v in r.items()))
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 10
        if solver.Solve(m) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None
        for (sid, rid), v in r.items():
            if solver.Value(v):
                out[sid] = rid
    return out


def solve(sem: Semester, sessions: list[Session], time_limit_s: int | None = None, *,
          soft: bool = True, seed: int = 0) -> SolveResult:
    b = build(sem, sessions)
    terms: dict[str, object] = {}
    if soft:
        terms = add_soft(sem, sessions, b)
        w = sem.config.weights
        b.model.Minimize(sum(w.get(k, 0) * v for k, v in terms.items()))

    solver = cp_model.CpSolver()
    # Deterministic search: the same data always gives the same timetable, so a republish never
    # moves anyone's classes unless the data changed. Wall-clock limit is only a safety net.
    limit = float(time_limit_s or sem.config.time_limit_s)
    solver.parameters.num_workers = 8
    solver.parameters.interleave_search = True
    solver.parameters.max_deterministic_time = limit
    solver.parameters.max_time_in_seconds = limit * 4
    solver.parameters.random_seed = seed
    st = solver.Solve(b.model)
    if st == cp_model.INFEASIBLE:
        return SolveResult("infeasible", message="no timetable satisfies all hard rules")
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return SolveResult("unknown", message="no timetable found within the time limit")

    starts = {sid: next(t for t, v in xs.items() if solver.Value(v)) for sid, xs in b.x.items()}
    chosen = {u: next(o for o, v in opts.items() if v is True or solver.Value(v)) for u, opts in b.y.items()}
    rooms = assign_rooms(sem, sessions, starts)
    if rooms is None:
        return SolveResult("unknown", message="times were found but rooms could not be assigned in some block")

    placements = [Placement(s.id, starts[s.id], rooms[s.id], chosen[s.unit]) for s in sessions]
    breakdown = {k: int(solver.Value(v)) if not isinstance(v, int) else v for k, v in terms.items()}
    return SolveResult("optimal" if st == cp_model.OPTIMAL else "feasible", placements,
                       int(solver.ObjectiveValue()) if soft else None, breakdown)
