# EJUST Timetable Scheduler Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A CP-SAT timetable generator for EJUST that turns per-semester CSVs in a GitHub repo into per-section / professor / TA / room weekly timetables, published automatically to GitHub Pages.

**Architecture:** A Python package `ejust_timetable` loads `data/<semester>/` CSVs (Ahmed's EJUST format), expands offerings into sessions, validates, solves with OR-Tools CP-SAT (times + teachers + room-capacity counts), assigns concrete rooms per block, independently checks the result, and writes JSON + a static site. A GitHub Actions workflow runs this on every data push and deploys to Pages only if everything passes.

**Tech Stack:** Python 3.12, OR-Tools (CP-SAT), PyYAML, pytest; vanilla HTML/CSS/JS; GitHub Actions + GitHub Pages.

**Spec:** `docs/superpowers/specs/2026-12-03-ejust-timetable-design.md`

## Global Constraints

- Repo: public `ahmedashrafmm/ejust-timetable-scheduler`; site `https://ahmedashrafmm.github.io/ejust-timetable-scheduler/`.
- Free hosting only: GitHub Actions + GitHub Pages. No server, no admin app, no secrets beyond the default `GITHUB_TOKEN`.
- Never deploy a timetable that breaks a hard rule (spec §6.1); on any failure nothing is deployed and the last good site stays live.
- Shipped data: the real Fall semester in `data/fall/` (real staff names allowed). Test fixtures use **fictional** names only.
- Time grid: rows of `TimeSlots.csv` are **blocks**; each block = two equal **halves** (ids `Sun-1a`, `Sun-1b`). Lectures and labs = full block; tutorials = half unless `tutorial_length = full`. Clashes are per half; a full session occupies both halves of one block.
- One TA per (course row, section) for all its tutorials and labs. Listed lecturers co-teach (all busy). `Role = Pool` staff never clash.
- Student site: no login, no build step, works on phones, shareable URL per view. English UI only.
- Commits authored as `Ahmed Ashraf <250242653+ahmedashrafmm@users.noreply.github.com>` (repo-local git config).
- Python: `C:\Users\Shifo\AppData\Local\Programs\Python\Python312\python.exe` (already installed).

## Review Focus

1. **CSVs saved from Excel** (UTF-8 BOM, CRLF, quoted cells, trailing spaces, blank rows) load exactly like clean files. → Task 1 `test_excel_style_csv_loads`.
2. **Teacher names written slightly differently** (`Eng.  Nour Taha`, case, an InstructorID instead of a name) resolve; a truly unknown name is a row-level issue naming the row and the name. → Task 1 `test_teacher_name_matching`.
3. **Elective block rows with different lecture counts or an unknown group/course/lab room** give a plain `Issue`, never a stack trace. → Task 3 `test_reference_errors_are_issues`.
4. **"Pool" staff (Eng. BAS) teaching more halves than exist** must not make the semester infeasible. → Task 5 `test_pool_teacher_never_clashes`.
5. **A full-block session never starts on a second half** and never straddles blocks; half tutorials can sit in either half. → Task 4 `test_detects_full_session_on_second_half`, Task 5 `test_half_tutorials_share_a_block`.

---

## File Structure

```
pyproject.toml                       package + deps + pytest config
src/ejust_timetable/__init__.py
src/ejust_timetable/__main__.py      `python -m ejust_timetable` → cli.main
src/ejust_timetable/model.py         dataclasses + time-grid helpers
src/ejust_timetable/loader.py        CSV + semester.yaml → Semester, DataError
src/ejust_timetable/sessions.py      Semester → list[Session]
src/ejust_timetable/validate.py      cheap pre-solve checks → list[Issue]
src/ejust_timetable/checker.py       independent hard-rule verifier
src/ejust_timetable/solver.py        CP-SAT model (hard + soft) + room assignment → SolveResult
src/ejust_timetable/explain.py       infeasibility explanation
src/ejust_timetable/export.py        SolveResult → semester JSON; build_site
src/ejust_timetable/cli.py           `solve` and `build` commands, step summary
data/README.md                       CSV format docs (Fall as worked example)
data/fall/*.csv, semester.yaml       real Fall 2026 semester
site/index.html, site/app.js, site/style.css
.github/workflows/deploy.yml         test → build → deploy Pages
.github/workflows/tests.yml          tests on pull requests / branches
tests/conftest.py, tests/fixtures/tiny/...   fictional hand-made semester
tests/test_*.py
README.md, .gitignore
```

---

### Task 0: Repository skeleton

**Files:** Create `pyproject.toml`, `src/ejust_timetable/__init__.py`, `.gitignore`, `tests/test_smoke.py`

- [ ] **Step 1:** `git init` in the session folder; repo-local `user.name`/`user.email` per Global Constraints; `.gitignore`: `__pycache__/`, `.venv/`, `_site/`, `*.egg-info/`, `.pytest_cache/`, `data-draft/`.
- [ ] **Step 2:** `python -m venv .venv`; `pyproject.toml`: name `ejust-timetable`, `requires-python = ">=3.11"`, deps `ortools>=9.10`, `pyyaml>=6`; optional `dev = ["pytest>=8"]`; src layout; `[tool.pytest.ini_options] testpaths = ["tests"]`. `.venv\Scripts\pip install -e .[dev]`.
- [ ] **Step 3:** `test_import`: `import ejust_timetable; from ortools.sat.python import cp_model`. `pytest -q` → 1 passed.
- [ ] **Step 4: Commit** `chore: project skeleton` (include `docs/`).

---

### Task 1: Data model and loader

**Files:** Create `src/ejust_timetable/model.py`, `src/ejust_timetable/loader.py`, `tests/test_loader.py`, `tests/conftest.py`, `tests/fixtures/tiny/{TimeSlots,Rooms,instructors,Courses,groups,offerings}.csv` + `semester.yaml`

**Interfaces — Produces (`model.py`, `@dataclass(frozen=True)`):**
- `Block(id: str, day: str, index: int, start: time, end: time)`; `halves -> tuple[Half, Half]`, ids `f"{id}a"`, `f"{id}b"`, split at the midpoint. Block id `f"{day[:3]}-{index}"` (index 1-based by start time within the day).
- `Half(id: str, block: str, day: str, start: time, end: time)`
- `Room(id: str, type: str, capacity: int)`
- `Teacher(id: str, name: str, role: str, unavailable_days: frozenset[str], qualified: frozenset[str], lab_only: frozenset[str])`; properties `is_ta` (role == "Teaching Assistant"), `is_pool` (role == "Pool").
- `Course(id: str, name: str, credits: int, type: str)`
- `Group(id: str, year: int, program: str, sections: int, students_per_section: int, first_section: int, label: str)`; `size -> int`; `section_keys -> tuple[str, ...]` = `f"Y{year}" + (f"-{program}" if program else "") + f"-S{n}"` for n in `first_section .. first_section+sections-1`.
- `Offering(row: int, groups: tuple[str,...], course_id: str, lectures: int, tutorials: int, tutorial_length: Literal["half","full"], labs: int, practicals_per: Literal["section","lecture"], elective_block: str, students: int | None, lecturers: tuple[str,...], tas: tuple[str,...], lab_room: str, label: str, notes: str)` — `lecturers`/`tas` hold **teacher ids**.
- `SemesterConfig(id: str, name: str, hidden: bool = False, time_limit_s: int = 120, weights: Mapping[str,int], avoid_blocks: tuple[int,...] = ())` — default weights `{"gaps": 3, "spread": 2, "slot_penalty": 1, "ta_balance": 1}`.
- `Semester(config, blocks: tuple[Block,...], rooms: tuple[Room,...], teachers: Mapping[str,Teacher], courses: Mapping[str,Course], groups: tuple[Group,...], offerings: tuple[Offering,...])`; properties `days -> list[str]` (Sunday→Thursday order of first appearance), `halves -> list[Half]` (day order, then time), `group(id)`, `room(id)`, `block(id)`, `half(id)`.
- `Issue(file: str, row: int | None, message: str)`; `__str__` → `"offerings.csv row 4: unknown group 'Y3-XYZ'"`.

**Produces (`loader.py`):** `class DataError(Exception)` with `.issues: list[Issue]`; `load_semester(folder: Path) -> Semester` (collects **all** issues, then raises).

Parsing rules: `open(encoding="utf-8-sig", newline="")`, `csv.DictReader`, header names stripped (keep case-insensitive lookup), every cell stripped, all-empty rows skipped; row numbers = data row + 1. Times `"9:00 AM"` (`%I:%M %p`) or `"09:00"` (`%H:%M`). `PreferredSlots`: every `Not on <Day>` occurrence → unavailable day; `Any`/empty → none. `QualifiedCourses`: comma list; `X(lab)` → `lab_only`. Offering defaults: `tutorial_length=half`, `practicals_per=section`, blank ints → 0, blank `students` → None. Teacher refs (`;` lists) resolve by InstructorID, else by name normalised (lower-case, collapse whitespace, drop `.`); unknown → Issue. `semester.yaml`: `name` required; others optional. Semester id = folder name.

Tiny fixture (fictional): Sunday & Monday × blocks 9:00–10:40, 10:45–12:25; rooms `H1` Lecture 100, `C1`/`C2` Lecture 30, `L1` Lab 30; instructors `P1 Dr. Demo One` Doctor, `T1 Eng. Demo Two` TA, `T2 Eng. Demo Three` TA `Not on Monday`, `B1 Eng. Pool` Pool; courses `C101`, `C102`; group `G1` (year 1, 2 sections × 20, first 1); offerings `G1,C101,1 lecture,1 tutorial half, lecturers P1, tas T1;T2` and `G1,C102,1 lecture,1 lab, lecturers Dr. Demo One, tas T1`.

- [ ] **Step 1: Failing tests** (`tests/test_loader.py`):
  - `test_loads_tiny`: 4 blocks, 8 halves, `sem.days == ["Sunday","Monday"]`, `sem.half("Sun-1a").end == time(9,50)`, `sem.group("G1").section_keys == ("Y1-S1","Y1-S2")`, `teachers["T2"].unavailable_days == {"Monday"}`, C102 row `lecturers == ("P1",)` (resolved from name).
  - `test_excel_style_csv_loads`: BOM + CRLF + quoted + padded + trailing blank lines copy → equal `Semester`.
  - `test_teacher_name_matching`: `"eng.  demo two"` → `T1`; `"P1"` → `P1`; `"Dr. Nobody"` → `DataError` issue mentioning `offerings.csv`, row and `Dr. Nobody`.
  - `test_qualifications_parse`: `"C101,C102(lab)"` → `qualified={"C101"}`, `lab_only={"C102"}`.
  - `test_missing_column_and_bad_int_collect_all_issues`: Rooms without `Capacity` + groups `sections="two"` → one `DataError`, issues from both files.
  - `test_ampm_and_24h_times`: `"2:15 PM"` → `time(14,15)`, `"09:00"` → `time(9,0)`; blocks indexed by start time, not row order.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** run → PASS.
- [ ] **Step 5: Commit** `feat: semester data model and CSV loader`.

---

### Task 2: Session expansion

**Files:** Create `src/ejust_timetable/sessions.py`, `tests/test_sessions.py`

**Interfaces:**
- `Session(id: str, course: str, kind: Literal["lecture","tutorial","lab"], length: Literal["full","half"], groups: tuple[str,...], section: str | None, size: int, room_type: str, pinned_room: str | None, teacher_options: tuple[tuple[str,...],...], unit: str, student_units: tuple[str,...], elective_block: str | None, block_seq: int | None, label: str)`
- `expand_sessions(sem: Semester) -> list[Session]` (deterministic order).

Rules: offering row index `r`. Lecture `n` (1-based): id `f"{course}-R{r}-L{n}"`, length full, size = `students` or Σ group sizes, room_type `Lecture`, student_units = all section keys of the row's groups, teacher_options = `(lecturers,)` if listed else one option per qualified non-TA non-pool teacher, unit = id, `elective_block`/`block_seq=n` set when row has a block. Practicals: per section key (practicals_per=section; size = students_per_section; student_units `(key,)`; section = key) or once for the row (practicals_per=lecture; section None; size = `students` or Σ; student_units = all keys); tutorials id `…-{key or 'ALL'}-T{n}` (length = tutorial_length, room_type `Lecture`), labs `…-B{n}` (full, room_type `Lab`, pinned_room = lab_room or None); teacher_options = one per listed TA, else one per qualified TA, else one per teacher with the course in `lab_only` or `qualified`; unit = `f"{course}-R{r}|{key or 'ALL'}"`.

- [ ] **Step 1: Failing tests:** `test_tiny_counts` (2 lectures + 2 tutorials + 2 labs; lecture size 40, student_units `("Y1-S1","Y1-S2")`; tutorial length half); `test_joint_row_spans_groups` (row `Y3-AID-1;Y3-CSC` → one lecture, units `Y3-AID-S1`,`Y3-CSC-S1`); `test_practicals_per_lecture` (students 40 → one lab of size 40 with all units); `test_tutorial_and_lab_share_unit`; `test_co_taught_lecture` (lecturers `P1;P2` → `teacher_options == (("P1","P2"),)`); `test_fallback_to_qualified` (no TAs listed, T1 qualified → options `(("T1",),)`); `test_lecture_only_row` (CSC414-style `lectures=0` → practicals only).
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: expand offerings into sessions`.

---

### Task 3: Pre-solve validation

**Files:** Create `src/ejust_timetable/validate.py`, `tests/test_validate.py`

**Interfaces:** `precheck(sem: Semester) -> list[Issue]`. Checks references first and returns early (so `expand_sessions` never sees bad ids): unknown group / course / lab_room; duplicate section keys across groups; elective-block rows with different `lectures`; `tutorials+labs > 0` with no possible teacher; lecture with no possible teacher. Then, on sessions: no room of the type / pinned room type mismatch; no room big enough (message has size and largest capacity); teacher (non-pool) with more required halves than available halves (only counting sessions where they are the sole option); a section with more required halves than the week has.

- [ ] **Step 1: Failing tests:** `test_tiny_is_clean`; `test_reference_errors_are_issues` (unknown group, unknown course, block rows with 1 vs 2 lectures → 3 issues with `file=="offerings.csv"` and row numbers, no exception); `test_room_too_small` (lecture of 250, biggest 100 → message contains `250` and `100`); `test_teacher_overbooked`; `test_section_overloaded`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: pre-solve validation`.

---

### Task 4: Independent checker

**Files:** Create `src/ejust_timetable/checker.py`, `tests/test_checker.py`; Modify `model.py` (add `Placement`)

**Interfaces:** `Placement(session_id: str, start: str, room_id: str, teachers: tuple[str,...])` — `start` is a half id; `occupied(sem, length, start) -> tuple[str,...]` in `model.py` (full → both halves of the block, start must be an `a` half). `check(sem, sessions, placements) -> list[str]` (empty = valid; must not import `solver`).

Verifies spec §6.1: each session placed once; full sessions start on an `a` half; teachers ∈ `teacher_options`, available that day; no student unit / non-pool teacher / room in two sessions in one half — except lectures of the same `elective_block` and `block_seq`, which must share a start and are not a student clash; room capacity ≥ size, room type matches (or is the pinned room); all sessions of one `unit` have the same teachers.

- [ ] **Step 1: Failing tests:** `test_valid_hand_timetable` (→ `[]`) plus one mutation per rule: `test_detects_missing_session`, `test_detects_unit_clash`, `test_allows_parallel_sections`, `test_detects_full_session_on_second_half`, `test_detects_half_overlap_with_full`, `test_detects_teacher_clash`, `test_pool_teacher_may_overlap`, `test_detects_unavailable_teacher`, `test_detects_room_clash`, `test_detects_capacity`, `test_detects_room_type`, `test_detects_split_ta`, `test_elective_block_must_share_start`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: independent timetable checker`.

---

### Task 5: Solver — hard rules and rooms

**Files:** Create `src/ejust_timetable/solver.py`, `tests/test_solver.py`

**Interfaces:** `SolveResult(status: Literal["optimal","feasible","infeasible","unknown"], placements: list[Placement], objective: int | None, breakdown: dict[str,int])`; `solve(sem, sessions, time_limit_s: int | None = None, *, soft: bool = True, seed: int = 0) -> SolveResult` (`num_workers=8`, `random_seed=seed`).

Model (rooms aggregated so the model stays small at real size):
- `x[s,t]` bool for each allowed start `t` (full: `a` halves; half: any half) where at least one teacher option is available that day; `Σ_t x == 1`. `y[s,o]` bool per teacher option when >1 option, `Σ_o y == 1`; sessions sharing a `unit` share the same `y` (one TA per section). `z[s,t,o] = x ∧ y` only for options containing a non-pool teacher; option unavailable on that day → `z = 0`.
- Occupancy per half `h`: student unit — `Σ x[s,t] (t covers h) ≤ 1`, counting each elective block's `block_seq` group once (use its first session; block lectures forced to equal starts); non-pool teacher — `Σ z ≤ 1`; pinned room — `Σ x ≤ 1`.
- Room capacity counts per room type and half (unpinned sessions, rooms not pinned by any row): for every distinct session size `n` of that type, `#sessions in that half with size ≥ n` ≤ `#rooms of that type with capacity ≥ n`.
- After solving, `assign_rooms(sem, sessions, starts) -> dict[str,str]`: per block, a tiny CP-SAT (session × fitting free room, full sessions keep one room over both halves). If it fails, status `"unknown"` with a message (checker would catch anything else).

- [ ] **Step 1: Failing tests:** `test_tiny_solves_and_checks` (soft=False → optimal/feasible, `check == []`); `test_infeasible_status` (tiny with one block → `"infeasible"`, no placements); `test_half_tutorials_share_a_block` (2 sections, 1 block-pair only free → both tutorials in the same block's two halves, or parallel); `test_pool_teacher_never_clashes` (B1 sole TA of 6 sections' tutorials in 2 halves → solves); `test_elective_block_same_start`; `test_joint_lecture_blocks_both_groups`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: CP-SAT solver with hard rules and room assignment`.

---

### Task 6: Solver — soft preferences

**Files:** Modify `solver.py`; Test `tests/test_solver_soft.py`

`solve(..., soft=True)` minimises `Σ weight[k]·term[k]`; `breakdown` = unweighted `{"gaps","spread","slot_penalty","ta_balance"}`.
Terms: occupancy `o[u,h]` per student unit and half. **gaps**: per unit/day, half `h` strictly inside the day, `gap ≥ before + after − 1 − o[h]` (`before`/`after` via `AddMaxEquality`); the 5-min break between blocks is **not** a gap. **spread**: per (course row, unit, day) `excess ≥ count − 1`. **slot_penalty**: `Σ x` on blocks whose index ∈ `config.avoid_blocks`. **ta_balance**: per row with ≥2 TA options, `max − min` sections per TA.

- [ ] **Step 1: Failing tests:** `test_avoids_gap`, `test_spreads_course`, `test_avoids_penalised_block`, `test_balances_tas`, `test_soft_never_breaks_hard`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: soft preferences in solver objective`.

---

### Task 7: Infeasibility explanation

**Files:** Create `src/ejust_timetable/explain.py`, `tests/test_explain.py`

`explain_infeasible(sem, sessions, time_limit_s: int = 30) -> list[str]` — plain English, naming entities. Relaxed copy of the Task 5 model where each rule instance has an assumption literal (`availability:<teacher>`, `students:<section>`, `teacher:<teacher>`, `rooms:<type>`, `block:<elective_block>`), `AddAssumptions`, then `SufficientAssumptionsForInfeasibility()`; map the core to sentences, e.g. `"Not enough time: Dr. Demo One's availability and section Y1-S1's sessions cannot both be met. Try freeing another day for Dr. Demo One."` Empty core → one line saying no explanation was found in the time limit.

- [ ] **Step 1: Failing tests:** `test_explains_availability`, `test_explains_room_shortage` (3 labs, one Lab room, 2 blocks), `test_always_returns_text`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: explain infeasible timetables`.

---

### Task 8: Export and CLI

**Files:** Create `export.py`, `cli.py`, `__main__.py`, `tests/test_export_cli.py`

- `semester_json(sem, sessions, result) -> dict`: `semester {id,name}`, `generated_at` (ISO UTC), `days`, `blocks [{id,day,index,start:"09:00",end}]`, `halves [{id,block,start,end}]`, `sections [{key,group,year,program,label}]`, `teachers [{id,name,role}]`, `rooms [{id,type,capacity}]`, `courses [{id,name}]`, `sessions [{id,course,label,kind,length,groups,section|null,student_units,teachers,room,start}]`, `breakdown`.
- `build_site(data_root, site_src, out) -> BuildReport(ok: bool, messages: list[str])`: per semester folder: load → precheck → expand → solve → check; write `out/data/<id>.json`; copy `site_src/*`; `out/data/index.json` = `[{id,name}]` for non-hidden semesters. Any failure → `ok=False` with messages.
- `cli.main(argv=None) -> int`: `solve <folder> -o <file>` and `build <data_root> <out_dir> [--site site]`; exit 0/1; append Markdown to `$GITHUB_STEP_SUMMARY` when set (✅/❌ per semester, messages, breakdown table).

- [ ] **Step 1: Failing tests:** `test_semester_json_shape`, `test_build_ok`, `test_build_hidden_semester_not_indexed`, `test_build_failure_reports_and_exits_1`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: JSON export, site build and CLI`.

---

### Task 9: Real Fall semester and data docs

**Files:** Create `data/fall/{TimeSlots,Rooms,instructors,Courses,groups,offerings}.csv` (from `data-draft/fall/`), `data/fall/semester.yaml`, `data/README.md`, `tests/test_fall.py`

- Copy the six CSVs from `data-draft/fall/`. Add to `instructors.csv` every name used in `offerings.csv` that is missing (role from title: `Dr.`→Doctor, `Prof.`→Professor, `Eng.`→Teaching Assistant, `TBA`→Teaching Assistant; `Eng. BAS` → `Pool`), each `PreferredSlots=Any`.
- `semester.yaml`: `name: "Fall 2026"`, `time_limit_s: 300`.
- Run `python -m ejust_timetable solve data/fall -o out.json`; fix data issues the precheck reports (report any that need Ahmed's decision instead of guessing).
- `data/README.md`: one table per CSV, `;`-lists, `half/full`, `section/lecture`, elective blocks, Pool role, `semester.yaml` keys, "add a semester = add a folder", editing on github.com, what a failed run looks like.

- [ ] **Step 1: Failing test** `test_fall_builds` (marked `slow`): `build_site(Path("data"), Path("site"), tmp)` → `ok`; JSON has 35 sections; a Y3 common lecture lists 3 groups; `check` clean.
- [ ] **Step 2:** FAIL → **Step 3:** add data + README → **Step 4:** PASS; `python -m ejust_timetable build data _site` exits 0 and prints the breakdown.
- [ ] **Step 5: Commit** `feat: real Fall 2026 semester data and docs`.

---

### Task 10: Student site

**Files:** Create `site/index.html`, `site/app.js`, `site/style.css`

Behaviour (spec §8.4): load `data/index.json`; pickers **Semester → View (Section / Professor / TA / Room) → Entity**; grid = days as columns, **blocks as rows**, each block cell showing a full session, or its two halves stacked (9:00–9:50 / 9:50–10:40) for tutorials; cell shows course code + name (or `label`), kind badge, room and teachers (section view) or sections (teacher/room views); colour per course (stable hash → hue). Hash routing `#<semester>/<view>/<id>` (`section|teacher|room`). Under 700 px → per-day list. Print CSS hides pickers. Empty → "No sessions"; fetch failure → visible error. Relative URLs only.

- [ ] **Step 1:** `python -m ejust_timetable build data _site`; serve `python -m http.server 8000 -d _site`.
- [ ] **Step 2:** implement.
- [ ] **Step 3: Verify in the browser pane** at `http://localhost:8000/#fall/section/Y3-CSC-S1`: 5 days × 4 blocks, half tutorials shown in halves, Y3 common lectures appear, URL round-trips after reload, teacher/room views render, 375 px shows per-day list, no console errors.
- [ ] **Step 4: Commit** `feat: student timetable site`.

---

### Task 11: CI, Pages deploy, README, publish

**Files:** Create `.github/workflows/deploy.yml`, `.github/workflows/tests.yml`, `README.md`

- `tests.yml`: on `pull_request` and pushes to non-main branches: setup-python 3.12, `pip install .[dev]`, `pytest -q`.
- `deploy.yml`: on push to `main` and `workflow_dispatch`; `permissions: contents: read, pages: write, id-token: write`; `concurrency: pages`; job `build`: checkout, setup-python 3.12 (pip cache), `pip install .[dev]`, `pytest -q`, `python -m ejust_timetable build data _site`, `actions/upload-pages-artifact` (`_site`); job `deploy`: `actions/deploy-pages`.
- `README.md`: problem, live link, screenshot, model (lecture groups, sections, half-block tutorials, electives, hard/soft rules), how to update data, run locally, tests, credits ("Rebuild of a 2025 project co-developed at EJUST").

- [ ] **Step 1:** workflows + README; `pytest -q` → all pass.
- [ ] **Step 2:** `gh repo create ahmedashrafmm/ejust-timetable-scheduler --public --source . --push`; `gh api -X POST repos/ahmedashrafmm/ejust-timetable-scheduler/pages -f build_type=workflow`.
- [ ] **Step 3:** `gh run watch` → success; open the live URL in the browser pane, repeat Task 10 Step 3 checks; screenshot to `docs/screenshot.png`, reference in README, commit, push.
- [ ] **Step 4: Failure path:** on a branch, break data (one time slot), push, confirm the run fails with the explanation in the job summary; delete the branch; live site unchanged.
- [ ] **Step 5:** add the repo to the profile README featured table (`ahmedashrafmm/ahmedashrafmm`); description + topics (`timetable, scheduling, constraint-programming, or-tools, cp-sat, python, github-pages`).
