from __future__ import annotations

import json
from pathlib import Path

import pytest

from collectors import __main__ as cli
from collectors.paths import DataDirs


@pytest.fixture
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> DataDirs:
    dirs = DataDirs(tmp_path)
    monkeypatch.setattr(cli, "DATA", dirs)
    return dirs


def test_register_manual_writes_manifest_entry(data: DataDirs) -> None:
    pdf = data.raw / "manual" / "reliz.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF-1.7")
    code = cli.main(
        [
            "register-manual",
            str(pdf),
            "--url",
            "https://stat.uz/img/news/reliz.pdf",
            "--downloaded-on",
            "2026-12-18",
        ]
    )
    assert code == 0
    files = json.loads((data.raw / "manifest.json").read_text())["files"]
    assert files == [
        {
            "path": "manual/reliz.pdf",
            "url": "https://stat.uz/img/news/reliz.pdf",
            "sha256": "86edbaa24831badfa0a8b04bb410141e2ee4182b6d0014493fe262a7a331c20b",
            "size": 8,
            "fetched_at": "2026-12-18",
            "manual": True,
        }
    ]


def test_register_manual_refuses_files_outside_raw(data: DataDirs, tmp_path: Path) -> None:
    outside = tmp_path.parent / "elsewhere.pdf"
    outside.write_bytes(b"x")
    code = cli.main(
        ["register-manual", str(outside), "--url", "https://x", "--downloaded-on", "2026-12-18"]
    )
    assert code == 2
