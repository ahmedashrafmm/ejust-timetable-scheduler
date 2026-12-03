"""build_site must never delete folders it does not own. No solver needed: it refuses before solving."""
import pytest

from ejust_timetable.export import build_site, unsafe_output


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "site").mkdir()
    (tmp_path / "site" / "index.html").write_text("x", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("out", [".", "data", "site", ".."])
def test_refuses_dangerous_output(tree, out, monkeypatch):
    monkeypatch.chdir(tree)
    rep = build_site(tree / "data", tree / "site", tree / out)
    assert not rep.ok and any("refusing" in m for m in rep.messages)
    assert (tree / "site" / "index.html").exists()


def test_refuses_existing_folder_not_made_by_build(tree, monkeypatch):
    monkeypatch.chdir(tree)
    other = tree / "notes"
    other.mkdir()
    (other / "keep.txt").write_text("keep", encoding="utf-8")
    assert unsafe_output(tree / "data", tree / "site", other)
    assert (other / "keep.txt").exists()


def test_allows_fresh_or_previous_build_folder(tree, monkeypatch):
    monkeypatch.chdir(tree)
    assert unsafe_output(tree / "data", tree / "site", tree / "_site") is None
    prev = tree / "_old"
    prev.mkdir()
    (prev / ".ejust-build").write_text("", encoding="utf-8")
    assert unsafe_output(tree / "data", tree / "site", prev) is None
