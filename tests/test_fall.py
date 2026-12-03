import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.solver, pytest.mark.slow]

DATA = Path(__file__).resolve().parents[1] / "data"


def test_fall_builds(tmp_path):
    from ejust_timetable.export import build_site

    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("<html></html>", encoding="utf-8")
    out = tmp_path / "out"
    rep = build_site(DATA, site, out)
    print("\n".join(rep.messages))
    for s in rep.semesters:
        print(s.id, s.status, s.breakdown)
    assert rep.ok, "\n".join(rep.messages)

    doc = json.loads((out / "data" / "fall.json").read_text(encoding="utf-8"))
    assert len(doc["sections"]) == 35
    cnc311 = [s for s in doc["sessions"] if s["course"] == "CNC311" and s["kind"] == "lecture"]
    assert len(cnc311) == 3            # Y3 common course given three times
    assert sorted(len(s["groups"]) for s in cnc311) == [1, 3, 3]
