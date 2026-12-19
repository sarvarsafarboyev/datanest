"""Every file listed in data/raw/manifest.json matches the stored file in size and SHA-256."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
ENTRIES = json.loads((RAW / "manifest.json").read_text(encoding="utf-8"))["files"]


# Registered files kept out of git (see .gitignore and SOURCES.md); absent after a fresh clone.
NOT_COMMITTED = {"manual/egov/1-017-0007.csv"}


@pytest.mark.parametrize("entry", ENTRIES, ids=[e["path"] for e in ENTRIES])
def test_manifest_size_and_hash_match_the_file(entry: dict) -> None:
    path = RAW / entry["path"]
    if entry["path"] in NOT_COMMITTED and not path.exists():
        pytest.skip("not committed; download it by hand to check")
    assert path.stat().st_size == entry["size"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]


def test_every_stored_file_is_in_the_manifest() -> None:
    listed = {e["path"] for e in ENTRIES}
    stored = {
        p.relative_to(RAW).as_posix()
        for p in RAW.rglob("*")
        if p.is_file() and p.name != "manifest.json"
    }
    assert stored <= listed
    assert listed - stored <= NOT_COMMITTED


def test_not_committed_files_are_ignored_by_git() -> None:
    import subprocess

    for path in NOT_COMMITTED:
        result = subprocess.run(
            ["git", "check-ignore", "-q", f"data/raw/{path}"], cwd=RAW.parents[1]
        )
        assert result.returncode == 0, path
