"""Load one semester folder (EJUST CSV format + semester.yaml) into a Semester.

All problems found are collected and raised together as one DataError, so whoever edits
the CSVs sees every mistake at once.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime, time
from pathlib import Path

import yaml

from .model import (DEFAULT_WEIGHTS, Block, Course, Group, Issue, Offering, Room, Semester,
                    SemesterConfig, Teacher, sort_blocks)


class DataError(Exception):
    def __init__(self, issues: list[Issue]):
        self.issues = issues
        super().__init__("\n".join(str(i) for i in issues))


def _norm_name(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace(".", " ")).strip().lower()


def _split(s: str, sep: str) -> tuple[str, ...]:
    return tuple(p.strip() for p in s.split(sep) if p.strip())


class _Reader:
    def __init__(self, folder: Path):
        self.folder = folder
        self.issues: list[Issue] = []

    def rows(self, name: str, required: list[str]) -> list[tuple[int, dict[str, str]]]:
        path = self.folder / name
        if not path.exists():
            self.issues.append(Issue(name, None, "file is missing"))
            return []
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")   # Excel's default "CSV (Comma delimited)"
        with io.StringIO(text, newline="") as f:
            reader = csv.reader(f)
            try:
                header = [h.strip().lower() for h in next(reader)]
            except StopIteration:
                self.issues.append(Issue(name, None, "file is empty"))
                return []
            missing = [c for c in required if c.lower() not in header]
            if missing:
                self.issues.append(Issue(name, 1, f"missing column(s): {', '.join(missing)}"))
                return []
            out = []
            for n, cells in enumerate(reader, start=2):
                cells = [c.strip() for c in cells]
                if not any(cells):
                    continue
                out.append((n, {h: (cells[i] if i < len(cells) else "") for i, h in enumerate(header)}))
            return out

    def int_(self, name: str, row: int, col: str, value: str, default: int | None = None) -> int | None:
        if value == "" and default is not None:
            return default
        try:
            return int(value)
        except ValueError:
            self.issues.append(Issue(name, row, f"{col} must be a whole number, got '{value}'"))
            return None

    def time_(self, name: str, row: int, value: str) -> time | None:
        for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M"):
            try:
                return datetime.strptime(value.upper(), fmt).time()
            except ValueError:
                pass
        self.issues.append(Issue(name, row, f"cannot read time '{value}' (use 9:00 AM or 09:00)"))
        return None


def _parse_unavailable(s: str) -> frozenset[str]:
    return frozenset(m.capitalize() for m in re.findall(r"not\s+on\s+([a-z]+)", s, re.I))


def _parse_qualified(s: str) -> tuple[frozenset[str], frozenset[str]]:
    qualified, lab_only = set(), set()
    for item in _split(s, ","):
        m = re.fullmatch(r"(.+?)\s*\(lab\)", item, re.I)
        (lab_only if m else qualified).add((m.group(1) if m else item).strip())
    return frozenset(qualified), frozenset(lab_only)


def _read_config(folder: Path, issues: list[Issue]) -> SemesterConfig:
    F = "semester.yaml"
    path = folder / F
    raw: object = {}
    if path.exists():
        try:
            raw = yaml.safe_load(path.read_bytes().decode("utf-8-sig", errors="replace")) or {}
        except yaml.YAMLError as e:
            issues.append(Issue(F, None, f"not valid YAML ({str(e).splitlines()[0]})"))
            raw = {}
    if not isinstance(raw, dict):
        issues.append(Issue(F, None, "must be a list of 'key: value' lines"))
        raw = {}
    if not raw.get("name"):
        issues.append(Issue(F, None, "'name' is required"))

    def whole(key: str, value: object) -> int | None:
        if isinstance(value, bool) or not isinstance(value, int):
            issues.append(Issue(F, None, f"'{key}' must be a whole number, got {value!r}"))
            return None
        return value

    weights = dict(DEFAULT_WEIGHTS)
    w = raw.get("weights") or {}
    if not isinstance(w, dict):
        issues.append(Issue(F, None, "'weights' must be 'name: number' lines"))
        w = {}
    for k, v in w.items():
        if k not in DEFAULT_WEIGHTS:
            issues.append(Issue(F, None, f"unknown weight '{k}' (use {', '.join(DEFAULT_WEIGHTS)})"))
        elif (n := whole(f"weights.{k}", v)) is not None:
            weights[k] = n
    limit = whole("time_limit_s", raw.get("time_limit_s", 120))
    avoid = raw.get("avoid_blocks") or []
    if not isinstance(avoid, list):
        issues.append(Issue(F, None, f"'avoid_blocks' must be a list like [4], got {avoid!r}"))
        avoid = []
    avoid_ints = [n for i, x in enumerate(avoid) if (n := whole(f"avoid_blocks[{i}]", x)) is not None]
    return SemesterConfig(id=folder.name, name=str(raw.get("name", folder.name)),
                          hidden=bool(raw.get("hidden", False)), time_limit_s=limit or 120,
                          weights=weights, avoid_blocks=tuple(avoid_ints))


def _overlap_issues(blocks: list[Block]) -> list[Issue]:
    out = []
    by_day: dict[str, list[Block]] = {}
    for b in blocks:
        by_day.setdefault(b.day, []).append(b)
    for day, bs in by_day.items():
        bs.sort(key=lambda b: b.start)
        for a, b in zip(bs, bs[1:]):
            if b.start < a.end:
                out.append(Issue("TimeSlots.csv", None,
                                 f"{day}: {a.start:%H:%M}-{a.end:%H:%M} and {b.start:%H:%M}-{b.end:%H:%M} "
                                 "overlap (duplicate or overlapping row)"))
    return out


def load_semester(folder: Path) -> Semester:
    folder = Path(folder)
    r = _Reader(folder)

    # --- semester.yaml
    cfg_path = folder / "semester.yaml"
    config = _read_config(folder, r.issues)

    # --- TimeSlots.csv
    blocks = []
    for n, row in r.rows("TimeSlots.csv", ["Day", "StartTime", "EndTime"]):
        s, e = r.time_("TimeSlots.csv", n, row["starttime"]), r.time_("TimeSlots.csv", n, row["endtime"])
        if s and e:
            if e <= s:
                r.issues.append(Issue("TimeSlots.csv", n, "EndTime must be after StartTime"))
            else:
                blocks.append(Block("", row["day"].capitalize(), 0, s, e))
    r.issues += _overlap_issues(blocks)

    # --- Rooms.csv
    rooms, seen = [], set()
    for n, row in r.rows("Rooms.csv", ["RoomID", "Type", "Capacity"]):
        cap = r.int_("Rooms.csv", n, "Capacity", row["capacity"])
        if row["roomid"] in seen:
            r.issues.append(Issue("Rooms.csv", n, f"duplicate RoomID '{row['roomid']}'"))
        seen.add(row["roomid"])
        if cap is not None:
            rooms.append(Room(row["roomid"], row["type"].capitalize(), cap))

    # --- instructors.csv
    teachers: dict[str, Teacher] = {}
    for n, row in r.rows("instructors.csv", ["InstructorID", "Name", "Role"]):
        tid = row["instructorid"]
        if tid in teachers:
            r.issues.append(Issue("instructors.csv", n, f"duplicate InstructorID '{tid}'"))
            continue
        q, lab = _parse_qualified(row.get("qualifiedcourses", ""))
        teachers[tid] = Teacher(tid, row["name"], row["role"],
                                _parse_unavailable(row.get("preferredslots", "")), q, lab)
    by_name: dict[str, str] = {}
    for t in teachers.values():
        by_name.setdefault(_norm_name(t.name), t.id)

    # --- Courses.csv
    courses: dict[str, Course] = {}
    for n, row in r.rows("Courses.csv", ["CourseID", "CourseName"]):
        cr = r.int_("Courses.csv", n, "Credits", row.get("credits", ""), default=0)
        if row["courseid"] in courses:
            r.issues.append(Issue("Courses.csv", n, f"duplicate CourseID '{row['courseid']}'"))
        courses[row["courseid"]] = Course(row["courseid"], row["coursename"], cr or 0, row.get("type", ""))

    # --- groups.csv
    groups, gseen = [], set()
    for n, row in r.rows("groups.csv", ["group_id", "year", "sections", "students_per_section"]):
        vals = [r.int_("groups.csv", n, c, row.get(c, ""), default=d) for c, d in
                [("year", None), ("sections", None), ("students_per_section", None), ("first_section", 1)]]
        if row["group_id"] in gseen:
            r.issues.append(Issue("groups.csv", n, f"duplicate group_id '{row['group_id']}'"))
        gseen.add(row["group_id"])
        if None not in vals:
            groups.append(Group(row["group_id"], vals[0], row.get("program", ""), vals[1], vals[2],
                                vals[3], row.get("label", "")))

    # --- offerings.csv
    def resolve(n: int, refs: str) -> tuple[str, ...]:
        out = []
        for ref in _split(refs, ";"):
            tid = ref if ref in teachers else by_name.get(_norm_name(ref))
            if tid is None:
                r.issues.append(Issue("offerings.csv", n, f"unknown teacher '{ref}' (not in instructors.csv)"))
            else:
                out.append(tid)
        return tuple(out)

    offerings = []
    for n, row in r.rows("offerings.csv", ["groups", "course_id"]):
        g = row.get
        ints = [r.int_("offerings.csv", n, c, g(c, ""), default=0) for c in ("lectures", "tutorials", "labs")]
        students = r.int_("offerings.csv", n, "students", g("students", "")) if g("students") else None
        tl = (g("tutorial_length") or "half").lower()
        pp = (g("practicals_per") or "section").lower()
        if tl not in ("half", "full"):
            r.issues.append(Issue("offerings.csv", n, f"tutorial_length must be 'half' or 'full', got '{tl}'"))
        if pp not in ("section", "lecture"):
            r.issues.append(Issue("offerings.csv", n, f"practicals_per must be 'section' or 'lecture', got '{pp}'"))
        lecturers, tas = resolve(n, g("lecturers", "")), resolve(n, g("tas", ""))
        if None in ints:
            continue
        offerings.append(Offering(
            row=n, groups=_split(row["groups"], ";"), course_id=row["course_id"],
            lectures=ints[0], tutorials=ints[1], tutorial_length=tl, labs=ints[2], practicals_per=pp,
            elective_block=g("elective_block", ""), students=students, lecturers=lecturers, tas=tas,
            lab_room=g("lab_room", ""), label=g("label", ""), notes=g("notes", "")))

    if r.issues:
        raise DataError(r.issues)
    return Semester(config, sort_blocks(blocks), tuple(rooms), teachers, courses, tuple(groups), tuple(offerings))
