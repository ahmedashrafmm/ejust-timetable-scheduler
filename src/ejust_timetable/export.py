"""Semester JSON for the site, and the whole-site build used by CI."""
from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .loader import DataError, load_semester
from .model import Semester
from .sessions import Session, expand_sessions


def _t(t) -> str:
    return t.strftime("%H:%M")


def semester_json(sem: Semester, sessions: list, result) -> dict:
    placed = {p.session_id: p for p in result.placements}
    group_of = {k: g for g in sem.groups for k in g.section_keys}
    used_teachers = {t for p in result.placements for t in p.teachers}
    return {
        "semester": {"id": sem.config.id, "name": sem.config.name},
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "days": sem.days,
        "blocks": [{"id": b.id, "day": b.day, "index": b.index, "start": _t(b.start), "end": _t(b.end)}
                   for b in sem.blocks],
        "halves": [{"id": h.id, "block": h.block, "start": _t(h.start), "end": _t(h.end)} for h in sem.halves],
        "sections": [{"key": k, "group": g.id, "year": g.year, "program": g.program, "label": g.label}
                     for k, g in group_of.items()],
        "teachers": [{"id": t.id, "name": t.name, "role": t.role}
                     for t in sem.teachers.values() if t.id in used_teachers],
        "rooms": [{"id": r.id, "type": r.type, "capacity": r.capacity} for r in sem.rooms],
        "courses": [{"id": c.id, "name": c.name} for c in sem.courses.values()
                    if any(s.course == c.id for s in sessions)],
        "sessions": [{
            "id": s.id, "course": s.course, "label": s.label, "kind": s.kind, "length": s.length,
            "groups": list(s.groups), "section": s.section, "student_units": list(s.student_units),
            "teachers": list(placed[s.id].teachers), "room": placed[s.id].room_id, "start": placed[s.id].start,
        } for s in sessions if s.id in placed],
        "breakdown": result.breakdown,
    }


@dataclass
class SemesterReport:
    id: str
    ok: bool
    messages: list[str] = field(default_factory=list)
    breakdown: dict[str, int] = field(default_factory=dict)
    status: str = ""


@dataclass
class BuildReport:
    ok: bool
    messages: list[str] = field(default_factory=list)
    semesters: list[SemesterReport] = field(default_factory=list)


def solve_semester(folder: Path, time_limit_s: int | None = None) -> tuple[SemesterReport, dict | None]:
    from .checker import check
    from .explain import explain_infeasible
    from .solver import solve
    from .validate import precheck

    rep = SemesterReport(folder.name, False)
    try:
        sem = load_semester(folder)
    except DataError as e:
        rep.messages = [str(i) for i in e.issues]
        return rep, None
    issues = precheck(sem)
    if issues:
        rep.messages = [str(i) for i in issues]
        return rep, None
    sessions: list[Session] = expand_sessions(sem)
    res = solve(sem, sessions, time_limit_s)
    rep.status = res.status
    if res.status == "infeasible":
        rep.messages = explain_infeasible(sem, sessions)
        return rep, None
    if res.status not in ("optimal", "feasible"):
        rep.messages = [res.message]
        return rep, None
    violations = check(sem, sessions, res.placements)
    if violations:
        rep.messages = ["internal error: the checker rejected the solver's timetable"] + violations[:20]
        return rep, None
    rep.ok, rep.breakdown = True, res.breakdown
    rep.messages = [f"{len(sessions)} sessions placed ({res.status})"]
    return rep, semester_json(sem, sessions, res)


MARKER = ".ejust-build"


def unsafe_output(data_root: Path, site_src: Path, out: Path) -> str | None:
    """Why `out` must not be wiped and rebuilt, or None if it is safe."""
    o = Path(out).resolve()
    for p in (data_root, site_src, Path.cwd()):
        rp = Path(p).resolve()
        if o == rp or o in rp.parents:
            return f"refusing to build into {out}: it is or contains {p}"
    if o.exists() and any(o.iterdir()) and not (o / MARKER).exists():
        return f"refusing to replace {out}: it already exists and was not made by a previous build"
    return None


def build_site(data_root: Path, site_src: Path, out: Path) -> BuildReport:
    data_root, site_src, out = Path(data_root), Path(site_src), Path(out)
    problem = unsafe_output(data_root, site_src, out)
    if problem:
        return BuildReport(False, [problem])
    report = BuildReport(True)
    docs: dict[str, dict] = {}
    for folder in sorted(p for p in data_root.iterdir() if p.is_dir() and (p / "semester.yaml").exists()):
        rep, doc = solve_semester(folder)
        report.semesters.append(rep)
        report.messages += [f"[{rep.id}] {m}" for m in rep.messages]
        if rep.ok:
            docs[rep.id] = doc
        else:
            report.ok = False
    if not report.semesters:
        report.ok = False
        report.messages.append(f"no semester folders (with semester.yaml) found in {data_root}")
    if not report.ok:
        return report

    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(site_src, out)
    (out / MARKER).write_text("made by `python -m ejust_timetable build`; safe to delete\n", encoding="utf-8")
    (out / "data").mkdir(exist_ok=True)
    index = []
    for sid, doc in docs.items():
        (out / "data" / f"{sid}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        hidden = load_semester(data_root / sid).config.hidden
        if not hidden:
            index.append({"id": sid, "name": doc["semester"]["name"]})
    (out / "data" / "index.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    return report
