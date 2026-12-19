from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from collectors.manifest import Manifest, sha256_bytes


def test_store_writes_file_and_entry(tmp_path: Path) -> None:
    manifest = Manifest(tmp_path)
    entry = manifest.store("siat/a.xlsx", b"abc", "https://x/a.xlsx", "2026-12-18T00:00:00+00:00")
    manifest.save()

    assert (tmp_path / "siat/a.xlsx").read_bytes() == b"abc"
    assert entry.sha256 == sha256_bytes(b"abc")
    assert entry.size == 3
    assert not entry.manual
    saved = json.loads((tmp_path / "manifest.json").read_text())
    assert saved["files"][0]["url"] == "https://x/a.xlsx"


def test_storing_same_bytes_again_changes_nothing(tmp_path: Path) -> None:
    manifest = Manifest(tmp_path)
    first = manifest.store("a.json", b"{}", "https://x/a", "2026-12-18T00:00:00+00:00")
    manifest.save()
    before = (tmp_path / "manifest.json").read_text()

    again = Manifest(tmp_path)
    second = again.store("a.json", b"{}", "https://x/a", "2026-12-19T00:00:00+00:00")
    again.save()

    assert second == first
    assert len(again.entries()) == 1
    assert (tmp_path / "manifest.json").read_text() == before


def test_new_bytes_replace_file_and_entry(tmp_path: Path) -> None:
    manifest = Manifest(tmp_path)
    manifest.store("a.json", b"old", "https://x/a")
    entry = manifest.store("a.json", b"new", "https://x/a")
    assert (tmp_path / "a.json").read_bytes() == b"new"
    assert entry.sha256 == sha256_bytes(b"new")
    assert len(manifest.entries()) == 1


def test_register_manual_records_url_and_download_date(tmp_path: Path) -> None:
    (tmp_path / "manual").mkdir()
    (tmp_path / "manual/r.pdf").write_bytes(b"%PDF")
    manifest = Manifest(tmp_path)
    entry = manifest.register_manual("manual/r.pdf", "https://stat.uz/r.pdf", date(2026, 12, 18))
    assert entry.manual
    assert entry.fetched_at == "2026-12-18"
    assert entry.sha256 == sha256_bytes(b"%PDF")


def test_register_manual_needs_the_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        Manifest(tmp_path).register_manual("manual/none.pdf", "https://x", date(2026, 1, 1))


def test_verify_reports_changed_files(tmp_path: Path) -> None:
    manifest = Manifest(tmp_path)
    manifest.store("a.json", b"1", "https://x/a")
    manifest.store("b.json", b"2", "https://x/b")
    (tmp_path / "b.json").write_bytes(b"tampered")
    assert manifest.verify() == ["b.json"]


def test_note_is_saved_only_when_given(tmp_path: Path) -> None:
    (tmp_path / "manual").mkdir()
    (tmp_path / "manual" / "a.csv").write_bytes(b"x")
    (tmp_path / "manual" / "b.csv").write_bytes(b"y")
    manifest = Manifest(tmp_path)
    manifest.register_manual("manual/a.csv", "https://data.egov.uz", date(2026, 12, 19), "1-017-0006")
    manifest.register_manual("manual/b.csv", "https://data.egov.uz", date(2026, 12, 19))
    manifest.save()
    files = {f["path"]: f for f in json.loads((tmp_path / "manifest.json").read_text())["files"]}
    assert files["manual/a.csv"]["note"] == "1-017-0006"
    assert "note" not in files["manual/b.csv"]
    assert Manifest(tmp_path).get("manual/a.csv").note == "1-017-0006"
