"""Command line: `python -m ejust_timetable solve <folder> -o out.json` / `build <data> <out>`."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .export import BuildReport, SemesterReport, build_site, solve_semester


def _summary(reports: list[SemesterReport]) -> str:
    lines = ["# Timetable build", ""]
    for r in reports:
        lines.append(f"## {'✅' if r.ok else '❌'} `{r.id}`" + (f" ({r.status})" if r.status else ""))
        lines += [f"- {m}" if not m.startswith("- ") else m for m in r.messages]
        if r.breakdown:
            lines += ["", "| preference | count |", "|---|---|"]
            lines += [f"| {k} | {v} |" for k, v in r.breakdown.items()]
        lines.append("")
    return "\n".join(lines) + "\n"


def _write_summary(reports: list[SemesterReport]) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(_summary(reports))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ejust_timetable", description="EJUST timetable scheduler")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("solve", help="solve one semester folder and write its JSON")
    s.add_argument("folder", type=Path)
    s.add_argument("-o", "--out", type=Path, required=True)
    s.add_argument("--time-limit", type=int, default=None)
    b = sub.add_parser("build", help="solve every semester and build the static site")
    b.add_argument("data_root", type=Path)
    b.add_argument("out_dir", type=Path)
    b.add_argument("--site", type=Path, default=Path("site"))
    a = p.parse_args(argv)

    if a.cmd == "solve":
        rep, doc = solve_semester(a.folder, a.time_limit)
        reports = [rep]
        if doc is not None:
            a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        br: BuildReport = build_site(a.data_root, a.site, a.out_dir)
        reports = br.semesters
    sys.stdout.write(_summary(reports))
    _write_summary(reports)
    return 0 if reports and all(r.ok for r in reports) else 1
