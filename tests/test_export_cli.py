import json
import shutil

import pytest

from conftest import FIXTURES, rewrite

pytestmark = pytest.mark.solver


@pytest.fixture
def site_src(tmp_path):
    d = tmp_path / "site"
    d.mkdir()
    (d / "index.html").write_text("<html></html>", encoding="utf-8")
    return d


@pytest.fixture
def data_root(tmp_path):
    root = tmp_path / "data"
    shutil.copytree(FIXTURES / "tiny", root / "tiny")
    return root


def test_semester_json_shape(tiny):
    from ejust_timetable.export import semester_json
    from ejust_timetable.sessions import expand_sessions
    from ejust_timetable.solver import solve

    ss = expand_sessions(tiny)
    doc = semester_json(tiny, ss, solve(tiny, ss, time_limit_s=10))
    for key in ("semester", "generated_at", "days", "blocks", "halves", "sections", "teachers",
                "rooms", "courses", "sessions", "breakdown"):
        assert key in doc
    assert doc["semester"] == {"id": "tiny", "name": "Tiny Demo"}
    assert doc["blocks"][0] == {"id": "Sun-1", "day": "Sunday", "index": 1, "start": "09:00", "end": "10:40"}
    assert doc["halves"][1] == {"id": "Sun-1b", "block": "Sun-1", "start": "09:50", "end": "10:40"}
    assert [s["key"] for s in doc["sections"]] == ["Y1-S1", "Y1-S2"]
    assert len(doc["sessions"]) == 6
    halves = {h["id"] for h in doc["halves"]}
    for s in doc["sessions"]:
        assert s["start"] in halves and s["room"] and s["teachers"]
        assert (s["section"] is None) == (s["kind"] == "lecture")
    json.dumps(doc)


def test_build_ok(data_root, site_src, tmp_path):
    from ejust_timetable.export import build_site

    out = tmp_path / "out"
    rep = build_site(data_root, site_src, out)
    assert rep.ok, rep.messages
    assert (out / "data" / "tiny.json").exists()
    assert json.loads((out / "data" / "index.json").read_text()) == [{"id": "tiny", "name": "Tiny Demo"}]
    assert (out / "index.html").exists()


def test_build_hidden_semester_not_indexed(data_root, site_src, tmp_path):
    from ejust_timetable.export import build_site

    rewrite(data_root / "tiny", "semester.yaml", "name: Tiny Demo\nhidden: true\n")
    out = tmp_path / "out"
    assert build_site(data_root, site_src, out).ok
    assert json.loads((out / "data" / "index.json").read_text()) == []


def test_build_failure_reports_and_exits_1(data_root, site_src, tmp_path, monkeypatch, capsys):
    from ejust_timetable.cli import main

    rewrite(data_root / "tiny", "TimeSlots.csv", "Day,StartTime,EndTime\nSunday,9:00 AM,10:40 AM\n")
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    code = main(["build", str(data_root), str(tmp_path / "out"), "--site", str(site_src)])
    assert code == 1
    text = summary.read_text(encoding="utf-8")
    assert "❌" in text and "tiny" in text
    assert "Y1-S" in text or "half-blocks" in text
    assert not (tmp_path / "out" / "data" / "tiny.json").exists()


def test_cli_solve_writes_json(tmp_path, tiny_dir):
    from ejust_timetable.cli import main

    out = tmp_path / "t.json"
    assert main(["solve", str(tiny_dir), "-o", str(out)]) == 0
    assert len(json.loads(out.read_text())["sessions"]) == 6
