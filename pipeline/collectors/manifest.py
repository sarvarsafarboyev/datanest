"""Registry of the original files under data/raw: where each came from and what it contained.

Every file is stored unchanged and described by its URL, SHA-256, size and fetch time. Storing
the same bytes again changes nothing, so repeated runs leave the manifest as it was; new bytes
under the same path replace the file and its entry.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path

MANIFEST_NAME = "manifest.json"


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def now_utc() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


@dataclass(frozen=True, slots=True)
class Entry:
    path: str
    url: str
    sha256: str
    size: int
    fetched_at: str
    manual: bool
    # Free text about the file, such as the data set ID on a portal; left out of the JSON when empty.
    note: str = ""

    def as_json(self) -> dict:
        data = asdict(self)
        if not data["note"]:
            del data["note"]
        return data


class Manifest:
    def __init__(self, raw_dir: Path) -> None:
        self.raw_dir = raw_dir
        self.file = raw_dir / MANIFEST_NAME
        self._entries: dict[str, Entry] = {}
        if self.file.exists():
            data = json.loads(self.file.read_text(encoding="utf-8"))
            self._entries = {item["path"]: Entry(**item) for item in data["files"]}

    def __contains__(self, path: str) -> bool:
        return path in self._entries

    def get(self, path: str) -> Entry:
        try:
            return self._entries[path]
        except KeyError:
            raise KeyError(f"{path} is not registered in {self.file}") from None

    def entries(self) -> list[Entry]:
        return [self._entries[path] for path in sorted(self._entries)]

    def save(self) -> None:
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        payload = {"files": [entry.as_json() for entry in self.entries()]}
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        if not self.file.exists() or self.file.read_text(encoding="utf-8") != text:
            self.file.write_text(text, encoding="utf-8")

    def store(
        self, path: str, content: bytes, url: str, fetched_at: str | None = None
    ) -> Entry:
        """Write downloaded bytes under raw_dir/path and register them."""
        digest = sha256_bytes(content)
        known = self._entries.get(path)
        target = self.raw_dir / path
        if known and known.sha256 == digest and target.exists():
            return known
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        entry = Entry(
            path=path,
            url=url,
            sha256=digest,
            size=len(content),
            fetched_at=fetched_at or now_utc(),
            manual=False,
        )
        self._entries[path] = entry
        return entry

    def register_manual(
        self, path: str, url: str, downloaded_on: date, note: str = ""
    ) -> Entry:
        """Register a file placed under raw_dir by hand, with its original URL and download date."""
        target = self.raw_dir / path
        if not target.is_file():
            raise FileNotFoundError(target)
        content = target.read_bytes()
        entry = Entry(
            path=path,
            url=url,
            sha256=sha256_bytes(content),
            size=len(content),
            fetched_at=downloaded_on.isoformat(),
            manual=True,
            note=note,
        )
        self._entries[path] = entry
        return entry

    def verify(self) -> list[str]:
        """Paths whose file is missing or no longer matches its recorded SHA-256."""
        problems = []
        for entry in self.entries():
            target = self.raw_dir / entry.path
            if not target.is_file() or sha256_bytes(target.read_bytes()) != entry.sha256:
                problems.append(entry.path)
        return problems
