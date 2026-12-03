# EJUST Timetable Scheduler

**Live timetable:** https://ahmedashrafmm.github.io/ejust-timetable-scheduler/

[![The 3rd Year timetable on the site, laid out like the official CSIT sheet](docs/images/site-year3.png)](https://ahmedashrafmm.github.io/ejust-timetable-scheduler/#fall/year/3)

A constraint-programming timetable generator for the CSIT school at **Egypt-Japan University of
Science and Technology (E-JUST)**. It turns a semester's data — rooms, staff, courses, student
groups — into a clash-free weekly timetable for **every section, professor, TA and room**, and
publishes it as a phone-friendly website.

The repo ships the real **Fall 2026** semester: 17 lecture groups, 35 sections, 87 course
offerings, 346 weekly sessions. It solves to a provably **optimal** timetable in about 20 seconds.

## Why

A first version, built two years ago, produced one big combined timetable. Students had to dig
through it, and the solver did not know which students attend which courses together, so it
could not guarantee a student was never double-booked. This rebuild models the real structure:

- **Lecture groups and sections.** Year 1 has 5 sections in 2 lecture groups, and Year 2 has 12
  sections in 4. Years 3–4 are split into CNC, AID, CSC and BIF. Lectures are given to a lecture
  group; tutorials and labs are given per section.
- **Common courses given several times.** The Year 3 common courses are taught 3 times (CNC /
  AID / AID + CSC + BIF).
- **The real time grid.** There are 4 blocks of 1 h 40 min per day. Lectures and labs take a block;
  50-minute tutorials take half a block.
- **Electives.** Options that run in parallel share one slot, and joint lectures span programs.
- **Named teachers.** Lecturers and TAs come from the official timetable. The solver chooses one TA
  per section, and that TA teaches all of the section's tutorials and labs.

## How it works

```
data/fall/*.csv ──push──► GitHub Actions ─► validate ─► CP-SAT solve ─► independent checker ─► GitHub Pages
                                         (any failure: nothing deployed, the run summary says why)
```

1. **Load and pre-check** (`loader.py`, `validate.py`): every CSV problem is reported with its
   file and row. Cheap checks catch the obvious impossibilities: a room that is too small, a
   teacher with too few available days, a section with more sessions than the week has.
2. **Solve** (`solver.py`, Google OR-Tools CP-SAT):
   - Boolean start variables per session and half-block, plus a teacher-option choice per section.
   - Hard rules: no clash for any section, teacher or room; teacher availability; one TA per
     section; parallel electives together.
   - Rooms are handled by capacity counting, so the model stays small. Concrete rooms are then
     assigned block by block.
   - Soft goals: no idle gaps in a section's day; spread a course's sessions over different days;
     avoid chosen blocks; balance TA load.
3. **Explain** (`explain.py`): if no timetable exists, every rule family is guarded by an
   assumption literal. CP-SAT's infeasible core, shrunk by a deletion pass, becomes plain English,
   e.g. "Dr. X is only available on some days + section Y1-S2 cannot attend two sessions at once".
4. **Check** (`checker.py`): an independent verifier, which never imports the solver, re-checks
   every hard rule before anything is published.
5. **Publish** (`export.py`, `site/`): JSON plus a static HTML/CSS/JS site with no build step and
   no login. Every view has a shareable URL (`#fall/section/Y3-CSC-S1`), and phones get a per-day
   list.

## Update the timetable

Edit the CSVs in [`data/fall/`](data/fall) (on github.com: open a file, click ✏️, commit). The
format is documented in [`data/README.md`](data/README.md). To add a semester, add a folder.

## Run locally

```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .[dev]
pytest -q                                          # 78 tests
python -m ejust_timetable solve data/fall -o fall.json
python -m ejust_timetable build data _site && python -m http.server -d _site
```

## Credits

A rebuild of a 2025 EJUST project, co-developed by Ahmed Ashraf. Course and staff data are from
the CSIT Fall 2026 timetable.
