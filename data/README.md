# Semester data

Each folder here is one semester (`fall/` = Fall 2026). Change a CSV, commit, and GitHub Actions
rebuilds the timetable and republishes the site. If something is wrong, **nothing is published** —
the old timetable stays online and the failed run's summary says exactly what to fix.

You can edit everything on github.com: open a file → ✏️ → edit → *Commit changes*. Files saved
from Excel (with BOM, CRLF, extra spaces, blank rows) are fine.

**Add a semester** = add a folder with the six CSVs and a `semester.yaml`.

## Time grid

`TimeSlots.csv` lists **blocks**. Every block is split into two equal halves:

| Block | Halves |
|---|---|
| 9:00 – 10:40 | 9:00–9:50 · 9:50–10:40 |
| 10:45 – 12:25 | 10:45–11:35 · 11:35–12:25 |
| … | … |

Lectures and labs take a whole block. Tutorials take one half (50 min) unless the offering says
`tutorial_length = full`.

## Files

### `TimeSlots.csv`
| Column | Meaning | Example |
|---|---|---|
| Day | day name | `Sunday` |
| StartTime / EndTime | block start/end (`9:00 AM` or `09:00`) | `9:00 AM`, `10:40 AM` |

### `Rooms.csv`
| Column | Meaning | Example |
|---|---|---|
| RoomID | unique id | `B18-G08` |
| Type | `Lecture` (lectures, tutorials) or `Lab` | `Lecture` |
| Capacity | seats | `60` |

### `instructors.csv`
| Column | Meaning | Example |
|---|---|---|
| InstructorID | unique id | `INS012` |
| Name | as shown on the site; offerings refer to people by this name (or by id) | `Dr. Ahmed Arafa` |
| Role | `Professor`, `Doctor`, `Instructor`, `Teaching Assistant`, or `Pool` | `Doctor` |
| PreferredSlots | `Any`, or days they cannot teach: `Not on Monday, Not on Tuesday` | `Not on Thursday` |
| QualifiedCourses | used only when an offering names no teacher; `CSC111(lab)` = tutorials/labs only | `CSC111,CSC211` |

`Pool` is a department stand-in (e.g. `Eng. BAS`, the basic-sciences TAs): it can be in several
places at once.

### `Courses.csv`
| Column | Meaning | Example |
|---|---|---|
| CourseID | code | `CSC211` |
| CourseName | name | `Software Engineering` |
| Credits, Type | informational | `3`, `Lecture and Lab` |

### `groups.csv` — lecture groups
A group is the set of sections that attend a lecture together.

| Column | Meaning | Example |
|---|---|---|
| group_id | unique id used in offerings | `Y2-G3` |
| year | 1–4 | `2` |
| program | blank for Years 1–2; `CNC`, `AID`, `CSC`, `BIF` | `AID` |
| sections | number of sections | `3` |
| students_per_section | students in each section | `30` |
| first_section | number of the group's first section (numbers run across a year) | `7` |
| label | display name | `CSIT Group 3` |

Sections are named `Y<year>[-<program>]-S<number>`, e.g. `Y2-S7`, `Y3-AID-S2`.

### `offerings.csv` — what each group takes
| Column | Meaning | Example |
|---|---|---|
| groups | one or more group ids, `;`-separated — they share the lecture | `Y3-AID-4;Y3-CSC;Y3-BIF` |
| course_id | course code | `CNC311` |
| lectures / tutorials / labs | sessions per week | `1`, `1`, `1` |
| tutorial_length | `half` (50 min, default) or `full` | `full` |
| practicals_per | `section` (default): tutorials/labs per section; `lecture`: one practical group for the whole row (split automatically if no room is big enough) | `lecture` |
| elective_block | rows with the same id run **at the same time** (students pick one) | `Y1-G1-UR1` |
| students | attendees, when only part of the groups take it (optional) | `30` |
| lecturers | names, `;`-separated; all teach the lecture together | `Dr. Amena;Dr. Ahmed Bayumi` |
| tas | names, `;`-separated; one is chosen per section | `Eng. Hadeel Khattab;Eng. Salma Waleed` |
| lab_room | force labs into this room | `COE-PHY-LAB` |
| label | display name for joint lectures | `AID328 / CSC414` |
| notes | free text | |

### `semester.yaml`
```yaml
name: Fall 2026        # shown on the site (required)
hidden: false          # true = solved but not listed on the site
time_limit_s: 300      # solver time limit
avoid_blocks: []       # e.g. [4] to avoid the last block of the day when possible
weights:               # optional preference weights
  gaps: 3
  spread: 2
  slot_penalty: 1
  ta_balance: 1
```

## When a run fails

Open the repository's **Actions** tab → the red run → its summary. You'll see one of:

- a CSV problem (`offerings.csv row 12: unknown teacher 'Dr. X'`),
- a pre-check problem (`section Y1-S2 needs 42 half-blocks a week but the week has only 40`),
- or an explanation of which rules conflict, with a suggestion of what to change.
