"""Plain data types for one semester, plus the time-grid helpers.

Time grid: each row of TimeSlots.csv is a *block* (e.g. 9:00-10:40). A block is split
into two equal *halves* ("Sun-1a" = 9:00-9:50, "Sun-1b" = 9:50-10:40). Lectures and labs
take a whole block; tutorials usually take one half.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Literal, Mapping

DEFAULT_WEIGHTS: Mapping[str, int] = {"gaps": 3, "spread": 2, "slot_penalty": 1, "ta_balance": 1}
DAY_ORDER = ["Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]


def _mid(a: time, b: time) -> time:
    d = datetime(2000, 1, 1)
    sa, sb = datetime.combine(d, a), datetime.combine(d, b)
    return (sa + (sb - sa) / 2).time().replace(microsecond=0)


@dataclass(frozen=True)
class Half:
    id: str
    block: str
    day: str
    start: time
    end: time


@dataclass(frozen=True)
class Block:
    id: str
    day: str
    index: int
    start: time
    end: time

    @property
    def halves(self) -> tuple[Half, Half]:
        m = _mid(self.start, self.end)
        return (Half(f"{self.id}a", self.id, self.day, self.start, m),
                Half(f"{self.id}b", self.id, self.day, m, self.end))


@dataclass(frozen=True)
class Room:
    id: str
    type: str
    capacity: int


@dataclass(frozen=True)
class Teacher:
    id: str
    name: str
    role: str
    unavailable_days: frozenset[str] = frozenset()
    qualified: frozenset[str] = frozenset()
    lab_only: frozenset[str] = frozenset()

    @property
    def is_ta(self) -> bool:
        return self.role.lower() == "teaching assistant"

    @property
    def is_pool(self) -> bool:
        return self.role.lower() == "pool"


@dataclass(frozen=True)
class Course:
    id: str
    name: str
    credits: int
    type: str


@dataclass(frozen=True)
class Group:
    id: str
    year: int
    program: str
    sections: int
    students_per_section: int
    first_section: int = 1
    label: str = ""

    @property
    def size(self) -> int:
        return self.sections * self.students_per_section

    @property
    def section_keys(self) -> tuple[str, ...]:
        prefix = f"Y{self.year}" + (f"-{self.program}" if self.program else "")
        return tuple(f"{prefix}-S{n}" for n in range(self.first_section, self.first_section + self.sections))


@dataclass(frozen=True)
class Offering:
    row: int
    groups: tuple[str, ...]
    course_id: str
    lectures: int = 0
    tutorials: int = 0
    tutorial_length: Literal["half", "full"] = "half"
    labs: int = 0
    practicals_per: Literal["section", "lecture"] = "section"
    elective_block: str = ""
    students: int | None = None
    lecturers: tuple[str, ...] = ()
    tas: tuple[str, ...] = ()
    lab_room: str = ""
    label: str = ""
    notes: str = ""


@dataclass(frozen=True)
class SemesterConfig:
    id: str
    name: str
    hidden: bool = False
    time_limit_s: int = 120
    weights: Mapping[str, int] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    avoid_blocks: tuple[int, ...] = ()


@dataclass(frozen=True)
class Issue:
    file: str
    row: int | None
    message: str

    def __str__(self) -> str:
        where = f"{self.file} row {self.row}" if self.row is not None else self.file
        return f"{where}: {self.message}"


@dataclass(frozen=True)
class Placement:
    session_id: str
    start: str          # half id where the session starts
    room_id: str
    teachers: tuple[str, ...]


@dataclass(frozen=True)
class Semester:
    config: SemesterConfig
    blocks: tuple[Block, ...]
    rooms: tuple[Room, ...]
    teachers: Mapping[str, Teacher]
    courses: Mapping[str, Course]
    groups: tuple[Group, ...]
    offerings: tuple[Offering, ...]

    @property
    def days(self) -> list[str]:
        seen: list[str] = []
        for b in self.blocks:
            if b.day not in seen:
                seen.append(b.day)
        return seen

    @property
    def halves(self) -> list[Half]:
        return [h for b in self.blocks for h in b.halves]

    def group(self, gid: str) -> Group:
        return next(g for g in self.groups if g.id == gid)

    def room(self, rid: str) -> Room:
        return next(r for r in self.rooms if r.id == rid)

    def block(self, bid: str) -> Block:
        return next(b for b in self.blocks if b.id == bid)

    def half(self, hid: str) -> Half:
        return next(h for h in self.halves if h.id == hid)


def occupied(length: str, start: str) -> tuple[str, ...]:
    """Half ids a session of `length` starting at half `start` occupies."""
    if length == "full":
        return (start, start[:-1] + "b")
    return (start,)


def sort_blocks(blocks: list[Block]) -> tuple[Block, ...]:
    """Order blocks by day (week order, else first appearance) then start; re-index per day."""
    first_seen: dict[str, int] = {}
    for b in blocks:
        first_seen.setdefault(b.day, len(first_seen))

    def day_key(d: str):
        return (DAY_ORDER.index(d), 0) if d in DAY_ORDER else (len(DAY_ORDER), first_seen[d])

    out: list[Block] = []
    for day in sorted(first_seen, key=day_key):
        todays = sorted((b for b in blocks if b.day == day), key=lambda b: b.start)
        for i, b in enumerate(todays, 1):
            out.append(Block(f"{day[:3]}-{i}", day, i, b.start, b.end))
    return tuple(out)
