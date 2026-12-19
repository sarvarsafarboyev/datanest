"""Preschool organizations from data.egov.uz data sets 1-017-0006 (state) and 1-017-0007 (non-state).

The CSV files were downloaded by hand (see data/raw/manifest.json). They give a name, a type and
a position for each organization, but no capacity. Positions are used as they are, with one rule:

- `Kenglik` (latitude) within 37-46 and `Uzunlik` (longitude) within 55-74: kept;
- the reverse (the two columns hold each other's value): swapped back and flagged;
- anything else (0, empty, out of range, not a number): dropped and counted.

No other correction is made. Only points inside an OpenStreetMap district polygon (the study
area) are kept; each gets the SOATO code of that polygon from the OSM matching table.
"""

from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from collectors.manifest import Manifest
from collectors.sources import osm

URL = "https://data.egov.uz"
LAT_RANGE = (37.0, 46.0)
LON_RANGE = (55.0, 74.0)


@dataclass(frozen=True, slots=True)
class Dataset:
    source: str
    raw_path: str
    title: str
    turi: str
    keep_name: bool
    # Why the raw file is kept out of the repository, if it is.
    not_committed: str = ""


DATASETS = (
    Dataset(
        "egov_0006",
        "manual/egov/1-017-0006.csv",
        "data.egov.uz 1-017-0006: state preschool organizations",
        "davlat",
        keep_name=True,
    ),
    # Names of family preschools are often a sole proprietor's full name, so they are not copied.
    Dataset(
        "egov_0007",
        "manual/egov/1-017-0007.csv",
        "data.egov.uz 1-017-0007: non-state preschool organizations",
        "nodavlat",
        keep_name=False,
        not_committed=(
            "holds 14-digit IDs that look like personal identification numbers and full names of "
            "sole proprietors (YaTT); the file is not committed to the repository (.gitignore). "
            "The manifest keeps its URL and SHA-256; see SOURCES.md for how to download it"
        ),
    ),
)


@dataclass(frozen=True, slots=True)
class Point:
    id: str
    name: str
    asl_turi: str
    lat: float
    lon: float
    lat_text: str
    lon_text: str
    swapped: bool


def _number(text: str) -> float | None:
    try:
        value = float(text.strip())
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _within(value: float | None, bounds: tuple[float, float]) -> bool:
    return value is not None and bounds[0] <= value <= bounds[1]


def classify(kenglik: str, uzunlik: str) -> tuple[str, str, str]:
    """('ok' | 'swapped' | 'dropped', latitude text, longitude text), texts kept as in the file."""
    lat, lon = _number(kenglik), _number(uzunlik)
    if _within(lat, LAT_RANGE) and _within(lon, LON_RANGE):
        return "ok", kenglik.strip(), uzunlik.strip()
    if _within(lon, LAT_RANGE) and _within(lat, LON_RANGE):
        return "swapped", uzunlik.strip(), kenglik.strip()
    return "dropped", "", ""


@dataclass
class FileResult:
    dataset: Dataset
    sha256: str
    total: int = 0
    ok: int = 0
    swapped: int = 0
    dropped: int = 0
    points: list[Point] = field(default_factory=list)  # every point with a usable position
    located: dict[str, osm.District | None] = field(default_factory=dict)

    def inside(self) -> list[Point]:
        return [p for p in self.points if self.located.get(p.id) is not None]

    @property
    def outside(self) -> int:
        return len(self.points) - len(self.inside())

    def in_unmatched_polygon(self) -> int:
        return sum(1 for p in self.inside() if self.located[p.id].soato is None)


def read(content: bytes, dataset: Dataset, sha256: str = "") -> FileResult:
    result = FileResult(dataset, sha256)
    for row in csv.DictReader(io.StringIO(content.decode("utf-8-sig"))):
        result.total += 1
        status, lat, lon = classify(row["Kenglik"], row["Uzunlik"])
        if status == "dropped":
            result.dropped += 1
            continue
        if status == "swapped":
            result.swapped += 1
        else:
            result.ok += 1
        result.points.append(
            Point(
                id=f"{dataset.source}:{row['№']}",
                name=row["Nomi"] if dataset.keep_name else "",
                asl_turi=row["Turi"],
                lat=float(lat),
                lon=float(lon),
                lat_text=lat,
                lon_text=lon,
                swapped=status == "swapped",
            )
        )
    return result


def rows(result: FileResult) -> list[dict[str, Any]]:
    """bogchalar.csv rows for the points inside a district polygon, in file order."""
    out = []
    for point in result.inside():
        district = result.located[point.id]
        out.append(
            {
                "id": point.id,
                "tuman_soato": district.soato or "",
                "nomi": point.name,
                "turi": result.dataset.turi,
                "orinlar": "",
                "lat": point.lat_text,
                "lon": point.lon_text,
                "manba": result.dataset.source,
                "koordinata_almashtirildi": "ha" if point.swapped else "yo'q",
                "asl_turi": point.asl_turi,
            }
        )
    return out


def count_under(result: FileResult, parent: str, mapping: Any) -> int:
    return sum(
        1
        for p in result.inside()
        if result.located[p.id].soato
        and mapping.territories[result.located[p.id].soato].parent == parent
    )


def missing(raw_dir: Path, manifest: Manifest) -> list[Dataset]:
    """Registered data sets whose file is not on disk (for example not downloaded after a clone)."""
    return [
        d for d in DATASETS if d.raw_path in manifest and not (raw_dir / d.raw_path).is_file()
    ]


def collect(
    raw_dir: Path, manifest: Manifest, districts: list[osm.District]
) -> list[FileResult]:
    """Results of the registered data sets that are on disk, located in the given (already
    matched) polygons. A registered file that is missing is skipped; validate reports it."""
    out = []
    absent = missing(raw_dir, manifest)
    for dataset in DATASETS:
        if dataset.raw_path not in manifest or dataset in absent:
            continue
        entry = manifest.get(dataset.raw_path)
        result = read((raw_dir / dataset.raw_path).read_bytes(), dataset, entry.sha256)
        result.located = osm.locate(result.points, districts)
        out.append(result)
    return out
