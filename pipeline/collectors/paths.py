"""Locations of the data folders, relative to the repository root."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAPPING_FILE = ROOT / "mapping.yaml"


@dataclass(frozen=True, slots=True)
class DataDirs:
    root: Path

    @property
    def raw(self) -> Path:
        return self.root / "raw"

    @property
    def interim(self) -> Path:
        return self.root / "interim"

    @property
    def clean(self) -> Path:
        return self.root / "clean"

    @property
    def analysis(self) -> Path:
        """Computed figures; data/clean holds official values only."""
        return self.root / "analysis"

    @property
    def reports(self) -> Path:
        return self.root / "reports"


DATA = DataDirs(ROOT / "data")
