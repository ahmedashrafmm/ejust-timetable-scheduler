import shutil
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def tiny_dir() -> Path:
    return FIXTURES / "tiny"


@pytest.fixture
def tiny(tiny_dir):
    from ejust_timetable.loader import load_semester

    return load_semester(tiny_dir)


@pytest.fixture
def tiny_copy(tmp_path, tiny_dir) -> Path:
    """A writable copy of the tiny fixture (folder name 'tiny')."""
    dst = tmp_path / "tiny"
    shutil.copytree(tiny_dir, dst)
    return dst


def rewrite(folder: Path, name: str, text: str) -> None:
    (folder / name).write_text(text, encoding="utf-8", newline="")


def excelify(folder: Path) -> None:
    """Rewrite every CSV the way Excel saves it: BOM, CRLF, padded cells, blank rows."""
    for p in folder.glob("*.csv"):
        lines = p.read_text(encoding="utf-8").splitlines()
        out = []
        for i, line in enumerate(lines):
            cells = line.split(",") if '"' not in line else [line]
            out.append(",".join(f" {c} " if i and c and '"' not in c else c for c in cells))
        p.write_bytes(("﻿" + "\r\n".join(out) + "\r\n,,,\r\n\r\n").encode("utf-8"))
