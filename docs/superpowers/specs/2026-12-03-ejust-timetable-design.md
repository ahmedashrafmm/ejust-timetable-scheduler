# EJUST Timetable Scheduler — Design

*Date: 2026-12-03 · Author: Ahmed Ashraf (with Claude)*

## 1. Intent and why

Two years ago Ahmed co-built a Python constraint-satisfaction scheduler for EJUST: it read a CSV of
rooms, TAs, time slots and professors and produced **one big combined timetable**. The biggest gap
was that there was **no timetable per student group** — a student had to dig through the combined
sheet, and the solver had no notion of which courses the same students attend, so it could not
guarantee students were never double-booked.

This rebuild has two purposes:

1. **A tool real people can use.** Whoever maintains it puts the semester's CSV data in the GitHub
   repo; the timetable is generated and published automatically; **students and staff open a web
   page and see their own week**. There is **no admin app** (Ahmed: "there is no need for admin in
   this project").
2. **A portfolio project** that backs up the CV entry "EJUST Timetable Scheduler (CSP)" with
   working, well-engineered, publicly visible code (GitHub repo + live site).

## 2. Goals

- Model EJUST's real structure: **student groups**, **shared lectures**, and **tutorial sections**
  (details in §5).
- Never produce a timetable that breaks a hard rule (§6).
- Among valid timetables, prefer better ones (soft preferences, §6.2).
- When no valid timetable exists, **explain why** in plain language.
- Give every student group/section, professor, TA and room its own weekly timetable.
- Students view it instantly, on a phone, with no login.
- Run entirely on **free hosting**, with published data never lost.

## 3. Non-goals

- **Manual editing** of a generated timetable (confirmed by Ahmed: no edits; change the data and
  regenerate instead).
- Student accounts, logins, or personalised timetables for individual students (electives per
  student).
- Exam scheduling.
- **Keeping a republished timetable close to the previous one.** Mid-semester changes don't happen at
  EJUST (confirmed by Ahmed); publishing a semester again simply overwrites it.
- **Any admin app, upload page, password or server.** Data changes are made by editing/uploading
  the CSVs in the GitHub repo (possible from the GitHub website, no tools needed).
- Arabic UI (English only for v1).

## 4. Anti-goals (failure even if it "works")

- A published timetable with **any clash** for a student group, section, person or room.
- Students having to sign in, install anything, or wait for a server to wake up.
- A published timetable **disappearing** (e.g. lost when a free server restarts).
- Any personal data beyond staff **names and roles**. (Published timetables show real professor and
  TA names — confirmed by Ahmed; normal for a university timetable. The repo ships Ahmed's real
  **Fall** semester data, built with him from his CSVs and the CSIT handbook; test fixtures use
  fictional names.)

## 5. Domain model (decided with Ahmed)

**Semester.** Each run schedules **one semester** (e.g. "Fall 2026"). Fall and spring have different
courses, so each has its own input files and its own published timetable.

*The Fall data was rebuilt from EJUST's real "CSIT Fall 2026" timetable PDF (Ahmed: "use the PDF");
the model below matches it.*

**Time grid (real EJUST grid, confirmed by Ahmed).** Sunday–Thursday, **4 blocks a day**: 9:00–10:40,
10:45–12:25, 12:30–2:10, 2:15–3:55 — each block is **1 h 40 min**, with a **5-minute break** between
blocks. Each block splits into **two 50-minute halves** (9:00–9:50, 9:50–10:40, …).
- **Lectures and labs** take a **full block**.
- **Tutorials** take **half a block** (50 min) by default; an offering can make its tutorials a
  full block (`tutorial_length = full`, e.g. MTH111, ACM215).
- A full-block session occupies both halves of one block (never straddles two blocks).

**Student groups = lecture groups.** A group is the set of sections that attend a lecture together:
- **Year 1**: 5 sections in two lecture groups — G1 (sections 1–3), G2 (sections 4–5).
- **Year 2**: 12 sections in four lecture groups of 3 (G1 = 1–3 … G4 = 10–12).
- **Years 3 and 4**: one group per program — **CNC, AID, CSC, BIF** — except that Year 3 AID is
  split into four one-section groups (`Y3-AID-1…4`) because its common lectures are split 3 + 1.
- Each group row gives its number of sections, students per section, and the number of its first
  section, so section numbers run across a year (Y1 sections 1–5). Groups are data, not code.

**Sections.** A section is named `Y<year>[-<program>]-S<number>` (e.g. `Y1-S4`, `Y3-AID-S2`); a
student belongs to exactly one section, and every view on the site is per section.

**Offerings (what a group takes this semester).** The course catalogue lists every course; the
**offerings** file says, per row, which groups (one or more, `;`-separated) take which course, with
weekly counts of **lectures, tutorials and labs**. Graduation Projects and Field Training are **not
scheduled** (Ahmed).
- A **lecture** is attended by all students of every group on the row (or `students`, if set).
- **Tutorials and labs** are one per section of each group on the row (`practicals_per = section`),
  or — for an elective only part of the groups takes — one for the whole row
  (`practicals_per = lecture`, sized by `students`).
- A row may carry a display `label` for a joint lecture (e.g. "AID328 Game Theory / CSC414 Game
  Design").

**Common courses given several times.** In Year 3 fall, the 4 common courses are each given **3
times**, as in the real timetable: to CNC, to AID sections 1–3, and to AID section 4 + CSC + BIF.
In the data this is three offering rows for the same course.

**Elective blocks.** Offering rows with the same `elective_block` id run **in the same slot** in
different rooms (each student attends one), and do not clash with each other for students — e.g.
Y1 UR Elective (Philosophy / Music / Theater), Y4 CNC Elective 4 (CNC418 / CNC324). Alternative
electives with no shared block (Y2 BIO111 vs ACM215, CSC114 vs CNC111) are treated
conservatively: they may not overlap anything their groups attend.

**Who teaches (from the real timetable).** Each offering row names its **lecturers** and its
**TAs** (names as in `instructors.csv`, `;`-separated):
- All listed lecturers teach each lecture together (co-taught), so all are busy.
- For tutorials and labs the solver picks **one of the listed TAs per section**, the same TA for
  all of that section's tutorials and labs.
- If a row lists no lecturers / no TAs, the solver falls back to qualified staff from
  `instructors.csv` (`QualifiedCourses`; a `(lab)` suffix qualifies a non-TA for tutorials/labs
  only).
- Staff with `Role = Pool` (e.g. "Eng. BAS", the basic-sciences TA pool) stand for a department, not
  one person: they never clash with themselves.
- Availability is by **day** (`Not on Monday`, or `Any`).

**Rooms** have a capacity and a **type**: `Lecture` (lectures and tutorials) and `Lab`. The solver
chooses rooms from `Rooms.csv`; an offering may pin its labs to a **specific room** (Physics labs →
`COE-PHY-LAB`). Room names in the PDF are not used.

## 6. Rules

### 6.1 Hard rules (must never break)

1. Every required session (each lecture, each section's tutorial) is placed in exactly one slot and
   one room.
2. A **group** can't have its lecture at the same time as any other session that group attends
   (another lecture or any of its sections' tutorials).
3. A **section** can't have two sessions at once. Different sections of the same group *may* have
   tutorials at the same time.
4. A **professor or TA** can't be in two places at once, and only teaches in slots they are
   available.
5. A **room** holds one session at a time, must have capacity ≥ attendees
   (lecture: sum of the row's groups' students; tutorial/lab: one section's students), and must be
   of the right type: lectures and tutorials in `Lecture` rooms, labs in `Lab` rooms (or the pinned
   room).
6. Every session is taught by its listed teacher(s), or by someone **qualified** when none is listed
   (see §5 "Who teaches"). **One TA per section per course** for all of that section's tutorials
   and labs. *(Claude's call.)*
7. All lectures of one **elective block** share the same slot (and are not a student clash with each
   other).
8. Clashes are checked per **half-block**: a full-block session occupies both halves of its block.

### 6.2 Soft preferences (optimised, weighted — Claude's call)

- Minimise **idle gaps** in a section's day.
- **Spread** a course's sessions across different days (no lecture and tutorial of the same course
  on the same day where avoidable).
- Avoid very **early/late slots** where possible.
- Balance **TA load** across a course's TAs.

Weights are configurable; defaults are a builder's call.

## 7. Approaches considered

| Approach | Trade-off | Verdict |
|---|---|---|
| **A. Web app on Hugging Face Spaces only** (admin + student pages in one FastAPI app) | Free, real link; but free Spaces **sleep after ~48 h idle** (30–60 s wake-up for students) and have **no persistent storage** — a published timetable could vanish on restart. | Rejected. |
| **B. CSVs in the repo → GitHub Actions solves → static site on GitHub Pages** | Instant, never sleeps, permanent, free, no server or secrets; data is changed by editing CSVs in GitHub. | **Chosen** (after Ahmed dropped the admin). |
| **C. Streamlit app** | Fastest to build; looks like a demo, clunky on phones. | Rejected. |
| **D. Hybrid: admin app on Hugging Face Spaces + student site on GitHub Pages** | Gives a web upload UI, but needs a second host, a password and a GitHub token. | First chosen; **dropped** — Ahmed: no admin needed. |

## 8. Architecture (chosen: B)

```
 Maintainer edits / uploads CSVs in   ──push──►  GitHub Actions workflow (free runner)
 data/<semester>/ in the GitHub repo              ├─ validate CSVs     → precise errors
                                                  ├─ CP-SAT solver     → timetable or explanation
                                                  ├─ independent checker (all hard rules)
                                                  └─ build site + JSON → deploy to GitHub Pages
                                                            │  (on failure: nothing deployed,
                                                            │   last good timetable stays live,
                                                            ▼   run log + job summary explain why)
 Students / staff (phone or PC) ◄──── static site: pick semester → view type → entity → weekly grid
```

### 8.1 Solver (Python package)
- Google **OR-Tools CP-SAT**. Hard rules as constraints; soft preferences as a weighted objective.
- Time limit configurable (default ~60 s); returns the best timetable found plus status
  (optimal / feasible / infeasible).
- Runs in GitHub Actions, which allows long jobs, so real semester size is not a hosting problem;
  the time limit is set in a small config file next to the CSVs. If a full-size solve proves too
  slow, the builder may split it into stages (slots first, then rooms/TAs). *(Claude's call.)*
- Also runnable locally via a **CLI** (`python -m ejust_timetable solve data/fall-2026 -o out.json`)
  for development and tests.

### 8.2 Validation and "why it failed"
- **Before solving**, cheap pre-checks with precise messages, e.g.:
  - a group/lecture with more students than the biggest room;
  - a professor/TA with fewer available slots than sessions assigned;
  - a group needing more sessions per week than there are slots;
  - unknown IDs referenced between CSVs, duplicates, missing columns.
- **If the solver proves it infeasible**, identify which rule families conflict (e.g. by solving with
  rule groups switched on via assumption literals and reporting a minimal conflicting set) and
  report it in plain language ("Dr. P07's availability + rooms with capacity ≥ 240 leave no slot for
  Y3 shared lecture CSE301").
- Exact algorithm is the builder's call; the requirement is an **actionable** human-readable reason.

### 8.3 GitHub Actions workflow (replaces the admin app)
- Triggers on any push that changes `data/**` (and on manual "Run workflow").
- Steps: install deps → validate → solve every semester folder → run the independent checker →
  build the site with all semesters' JSON → deploy to GitHub Pages.
- **On failure** (invalid CSV, impossible timetable, or checker failure) nothing is deployed, so
  the last good timetable stays live. The run is marked failed and its **job summary** shows the
  plain-language explanation (§8.2).
- Generated timetable JSON is a build artifact deployed to Pages; it does not need to be committed
  back to the repo (the CSVs are the source of truth and the run is reproducible). Exact mechanism
  is the builder's call.
- The repo's `data/` README documents the CSV format with the Fall semester as a worked example.

### 8.4 Student site (GitHub Pages)
- Static HTML/CSS/vanilla JS, no build step. Reads `data/index.json` and the semester JSON.
- Choose **semester → view (Group & Section / Professor / TA / Room) → entity** → weekly grid
  (days × time slots), colour-coded by course; lecture vs tutorial clearly marked.
- Shareable URL per view (e.g. `…/#fall-2026/section/Y3-CSC-2`), mobile-friendly, printable
  (print CSS).

### 8.5 Repository
- New public repo **`ahmedashrafmm/ejust-timetable-scheduler`** containing: solver package,
  `data/<semester>/` CSV folders, static site, GitHub Actions workflow, tests, README with
  screenshots and the live link.
- GitHub Pages is deployed by the workflow (Pages source: GitHub Actions).
- Ships Ahmed's real **Fall** semester (17 lecture groups, 35 sections, 87 offering rows, Year 3
  common courses, electives, labs), so the live site shows a full timetable from day one.

## 9. Input format (agreed with Ahmed's data)

Each semester is a folder `data/<semester-id>/` (e.g. `data/fall/`) containing these CSVs plus a
small `semester.yaml` (display name, `hidden: true/false`, solver time limit, optional weights):

The first four files keep **Ahmed's existing EJUST format** (so his data loads unchanged); two
files are new.

| File | Columns |
|---|---|
| `TimeSlots.csv` | `Day, StartTime, EndTime` — one row per **block** (e.g. `Sunday, 9:00 AM, 10:40 AM`); each block is split into two equal halves |
| `Rooms.csv` | `RoomID, Type, Capacity` (`Type` = `Lecture` or `Lab`) |
| `instructors.csv` | `InstructorID, Name, Role, PreferredSlots, QualifiedCourses` — `Role` ∈ Professor / Doctor / Instructor / Teaching Assistant / Pool; `PreferredSlots` = `Not on <Day>` (repeatable) or `Any`; `QualifiedCourses` comma-separated, optional `(lab)` suffix |
| `Courses.csv` | `CourseID, CourseName, Credits, Type` (catalogue) |
| `groups.csv` *(new)* | `group_id, year, program, sections, students_per_section, first_section, label` |
| `offerings.csv` *(new)* | `groups` (`;`-separated), `course_id, lectures, tutorials, tutorial_length` (`half`/`full`), `labs, practicals_per` (`section`/`lecture`), `elective_block, students` (optional attendee override), `lecturers, tas` (`;`-separated names or IDs, optional), `lab_room, label, notes` |

The shipped semester is `data/fall/` (Fall 2026, real data from the EJUST timetable).

## 10. Output format

Semester JSON containing the semester id/name, generation time, the slot grid, and a list of
placed sessions: `{course, type: lecture|tutorial|lab, groups, section, professor|ta, room, slot}`.
The student site derives every view (group-section, professor, TA, room) from this one list.

## 11. Quality

- Unit tests for validation and each hard rule (small hand-made datasets, including deliberately
  impossible ones).
- A checker that independently verifies any generated timetable against all hard rules (used in
  tests and in the workflow before every deploy — deploying is blocked if it fails).
- The same tests run in CI on every pull request/push.
- README: problem, model, screenshots, live links, how to run locally.

## 12. Left to the builder

- Exact soft-preference weights and solver time limit.
- Infeasibility-explanation algorithm details (must be actionable).
- Styling of the grids; colour scheme.
- Exact CSV column names (keep them simple and documented).

## 13. Hosting

- Everything on GitHub **`ahmedashrafmm`**: code, data, Actions, and the Pages site
  (`https://ahmedashrafmm.github.io/ejust-timetable-scheduler/`) — the links that go on the CV.
- No Hugging Face or other host.
