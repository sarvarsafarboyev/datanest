"""OpenStreetMap kindergartens and district boundaries (source S5), from hand-run Overpass queries.

The query results were saved by hand from overpass-turbo.eu (see the files in
data/raw/manual/osm). OSM is not an official source: it gives locations only, never counts that
stand for official figures. Data (c) OpenStreetMap contributors, ODbL 1.0.

Points come from the raw Overpass answer: a node's own position, or the centre Overpass computed
for a way or relation (`out center`). District polygons are assembled here from the member ways
of each boundary relation, and each point is assigned to the district polygon that contains it.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from collectors.manifest import Manifest
from collectors.mapping import Mapping

POINTS_FILE = "manual/osm/bogchalar_raw.json"
BOUNDARIES_FILE = "manual/osm/tumanlar_raw.json"
SOURCE = "osm"
QUERY_URL = "https://overpass-turbo.eu"

type Point = tuple[float, float]  # (lon, lat)
type Ring = list[Point]


class AmbiguousPointError(ValueError):
    """A point lies inside more than one district polygon."""


@dataclass(frozen=True, slots=True)
class Kindergarten:
    id: str
    name: str
    turi: str
    lat: float
    lon: float


@dataclass
class District:
    id: str
    name: str
    tags: dict[str, str]
    polygons: list[list[Ring]] = field(default_factory=list)  # each: outer ring, then holes
    soato: str | None = None
    matched_by: str = ""
    note: str = ""


def _name(tags: dict[str, str]) -> str:
    return tags.get("name") or tags.get("name:uz") or tags.get("name:ru") or ""


def kind(tags: dict[str, str]) -> str:
    """davlat / xususiy only from an explicit OSM ownership tag; otherwise noma'lum."""
    value = (tags.get("operator:type") or tags.get("ownership") or "").lower()
    if value in ("government", "public", "state", "municipal"):
        return "davlat"
    if value in ("private", "private_nonprofit", "commercial"):
        return "xususiy"
    return "noma'lum"


def read_points(content: bytes) -> list[Kindergarten]:
    out = []
    for element in json.loads(content)["elements"]:
        position = element if element["type"] == "node" else element.get("center")
        if not position:
            continue
        tags = element.get("tags", {})
        out.append(
            Kindergarten(
                id=f"{element['type']}/{element['id']}",
                name=_name(tags),
                turi=kind(tags),
                lat=position["lat"],
                lon=position["lon"],
            )
        )
    return sorted(out, key=lambda k: k.id)


def build_rings(ways: Iterable[list[Point]]) -> list[Ring]:
    """Join way segments end to end into closed rings; open leftovers are closed as they are."""
    segments = [list(way) for way in ways if len(way) >= 2]
    rings = []
    while segments:
        ring = segments.pop(0)
        while ring[0] != ring[-1]:
            end = ring[-1]
            index = next(
                (i for i, s in enumerate(segments) if s[0] == end or s[-1] == end), None
            )
            if index is None:
                break
            segment = segments.pop(index)
            if segment[0] != end:
                segment.reverse()
            ring.extend(segment[1:])
        if ring[0] != ring[-1]:
            ring.append(ring[0])
        if len(ring) >= 4:
            rings.append(ring)
    return rings


def in_ring(point: Point, ring: Ring) -> bool:
    """Ray casting: is the point inside the closed ring?"""
    x, y = point
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def in_polygon(point: Point, polygon: list[Ring]) -> bool:
    outer, *holes = polygon
    return in_ring(point, outer) and not any(in_ring(point, hole) for hole in holes)


def read_districts(content: bytes) -> list[District]:
    """Boundary relations with at least one outer ring; others (no area) are left out."""
    out = []
    for element in json.loads(content)["elements"]:
        if element["type"] != "relation":
            continue

        def ways(role: str, members=element.get("members", [])) -> list[list[Point]]:
            return [
                [(p["lon"], p["lat"]) for p in m["geometry"]]
                for m in members
                if m["type"] == "way" and m.get("geometry") and (m.get("role") or "outer") == role
            ]

        outers = build_rings(ways("outer"))
        if not outers:
            continue
        polygons = [[outer] for outer in outers]
        for hole in build_rings(ways("inner")):
            owner = next((p for p in polygons if in_ring(hole[0], p[0])), None)
            if owner is not None:
                owner.append(hole)
        tags = element.get("tags", {})
        out.append(District(f"relation/{element['id']}", _name(tags), tags, polygons))
    return out


def match(districts: list[District], mapping: Mapping) -> None:
    """Set each district's SOATO code from its OSM names; codes come only from mapping.yaml."""
    for district in districts:
        found = {
            key: mapping.resolve(district.tags[key])
            for key in ("name", "name:uz", "name:ru")
            if key in district.tags
        }
        codes = {code for code in found.values() if code}
        if len(codes) == 1:
            district.soato = codes.pop()
            district.matched_by = ", ".join(
                f"{k} (alias)" if mapping.is_alias(district.tags[k]) else k
                for k, c in found.items()
                if c == district.soato
            )
        elif len(codes) > 1:
            district.note = f"names point to different codes: {found}"
        else:
            district.note = "no name of this polygon is in mapping.yaml"


def bbox(polygons: list[list[Ring]]) -> tuple[float, float, float, float]:
    """(min lon, min lat, max lon, max lat) of the outer rings."""
    xs = [x for polygon in polygons for x, _ in polygon[0]]
    ys = [y for polygon in polygons for _, y in polygon[0]]
    return min(xs), min(ys), max(xs), max(ys)


def locate(points: Iterable[Any], districts: list[District]) -> dict[str, District | None]:
    """District polygon of every point (anything with id, lat, lon); stops when a point lies in
    two polygons. The bounding box only skips polygons that cannot hold the point."""
    boxes = [(d, bbox(d.polygons)) for d in districts]
    out: dict[str, District | None] = {}
    for point in points:
        xy = (point.lon, point.lat)
        hits = [
            d
            for d, (x0, y0, x1, y1) in boxes
            if x0 <= xy[0] <= x1 and y0 <= xy[1] <= y1
            and any(in_polygon(xy, p) for p in d.polygons)
        ]
        if len(hits) > 1:
            raise AmbiguousPointError(
                f"{point.id} ({point.lat}, {point.lon}) lies in "
                + ", ".join(f"{d.id} {d.name}" for d in hits)
            )
        out[point.id] = hits[0] if hits else None
    return out


def rows(points: list[Kindergarten], located: dict[str, District | None]) -> list[dict[str, Any]]:
    out = []
    for point in points:
        district = located[point.id]
        out.append(
            {
                "id": point.id,
                "tuman_soato": district.soato if district and district.soato else "",
                "nomi": point.name,
                "turi": point.turi,
                "orinlar": "",
                "lat": point.lat,
                "lon": point.lon,
                "manba": SOURCE,
                "koordinata_almashtirildi": "",
                "asl_turi": "",
            }
        )
    return out


def matching_rows(districts: list[District], mapping: Mapping) -> list[dict[str, str]]:
    out = []
    for d in sorted(districts, key=lambda d: d.id):
        siat_name = mapping.territories[d.soato].names.get("uz", "") if d.soato else ""
        out.append(
            {
                "osm_id": d.id,
                "osm_nomi": d.name,
                "osm_nomi_ru": d.tags.get("name:ru", ""),
                "soato": d.soato or "",
                "siat_nomi": siat_name,
                "usul": d.matched_by,
                "izoh": d.note,
            }
        )
    return out


@dataclass
class Result:
    points: list[Kindergarten]
    districts: list[District]
    located: dict[str, District | None]
    points_sha256: str
    boundaries_sha256: str
    timestamp: str

    def unlinked(self) -> dict[str, int]:
        """Points without a district code, counted by reason."""
        out: dict[str, int] = {}
        for point in self.points:
            district = self.located[point.id]
            if district is None:
                reason = "outside every district polygon of the query"
            elif district.soato is None:
                reason = f"in polygon {district.id} {district.name!r}, which is not in SIAT"
            else:
                continue
            out[reason] = out.get(reason, 0) + 1
        return out

    def count_under(self, parent: str, mapping: Mapping) -> int:
        return sum(
            1
            for d in self.located.values()
            if d and d.soato and mapping.territories[d.soato].parent == parent
        )


def collect(raw_dir: Path, manifest: Manifest, mapping: Mapping) -> Result | None:
    """OSM result from the registered files; None when they are not registered."""
    if POINTS_FILE not in manifest or BOUNDARIES_FILE not in manifest:
        return None
    points_entry, boundaries_entry = manifest.get(POINTS_FILE), manifest.get(BOUNDARIES_FILE)
    points_raw = (raw_dir / POINTS_FILE).read_bytes()
    points = read_points(points_raw)
    districts = read_districts((raw_dir / BOUNDARIES_FILE).read_bytes())
    match(districts, mapping)
    return Result(
        points=points,
        districts=districts,
        located=locate(points, districts),
        points_sha256=points_entry.sha256,
        boundaries_sha256=boundaries_entry.sha256,
        timestamp=json.loads(points_raw).get("osm3s", {}).get("timestamp_osm_base", ""),
    )


MATCHING_HEADER = ("osm_id", "osm_nomi", "osm_nomi_ru", "soato", "siat_nomi", "usul", "izoh")


def write_matching(path: Path, matching: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=MATCHING_HEADER, lineterminator="\n")
        writer.writeheader()
        writer.writerows(matching)
