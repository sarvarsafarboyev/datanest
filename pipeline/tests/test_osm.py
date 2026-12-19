from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from collectors.mapping import Mapping
from collectors.paths import MAPPING_FILE
from collectors.sources import osm
from tests.conftest import fixture_bytes

ROOT = Path(__file__).resolve().parents[1]
OSM_RAW = ROOT / "data" / "raw" / "manual" / "osm"
SQUARE = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0), (0.0, 0.0)]
HOLE = [(4.0, 4.0), (6.0, 4.0), (6.0, 6.0), (4.0, 6.0), (4.0, 4.0)]


def test_rings_join_segments_in_any_direction() -> None:
    ways = [[(0.0, 0.0), (10.0, 0.0)], [(10.0, 10.0), (10.0, 0.0)], [(10.0, 10.0), (0.0, 10.0), (0.0, 0.0)]]
    (ring,) = osm.build_rings(ways)
    assert ring[0] == ring[-1]
    assert set(ring) == {(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)}


def test_point_in_polygon_respects_holes() -> None:
    assert osm.in_polygon((1.0, 1.0), [SQUARE, HOLE])
    assert not osm.in_polygon((5.0, 5.0), [SQUARE, HOLE])
    assert not osm.in_polygon((11.0, 5.0), [SQUARE])


def test_kind_only_from_explicit_tags() -> None:
    assert osm.kind({"operator:type": "government"}) == "davlat"
    assert osm.kind({"ownership": "private"}) == "xususiy"
    assert osm.kind({"name": "DMTT No 5"}) == "noma'lum"


def test_points_use_node_position_or_overpass_centre() -> None:
    points = {p.id: p for p in osm.read_points(fixture_bytes("osm_bogchalar.json"))}
    assert set(points) == {"node/1814500520", "way/32899147", "relation/1954323"}
    way = points["way/32899147"]
    assert (way.lat, way.lon) == (41.3196644, 69.2948598)
    assert way.name == 'Детский сад №547 "Солнышко"'


def test_districts_skip_relations_without_area_and_keep_holes() -> None:
    districts = {d.name: d for d in osm.read_districts(fixture_bytes("osm_tumanlar.json"))}
    assert set(districts) == {"Bektemir Tumani", "O'rtachirchiq Tumani"}
    assert len(districts["O'rtachirchiq Tumani"].polygons[0]) == 2


def test_names_match_by_any_spelling_and_conflicts_stay_unmatched() -> None:
    mapping = Mapping.load(MAPPING_FILE)
    sergeli = osm.District("relation/1", "Sergeli tumani", {"name": "Sergeli tumani", "name:ru": "Сергелийский район"})
    unknown = osm.District("relation/2", "Yangi Toshkent Tumani", {"name": "Yangi Toshkent Tumani"})
    mixed = osm.District("relation/3", "x", {"name": "Bektemir tumani", "name:ru": "Учтепинский район"})
    osm.match([sergeli, unknown, mixed], mapping)
    assert (sergeli.soato, sergeli.matched_by) == ("1726283", "name:ru")
    assert unknown.soato is None and unknown.note == "no name of this polygon is in mapping.yaml"
    assert mixed.soato is None and "different codes" in mixed.note


def test_point_in_two_polygons_stops() -> None:
    a = osm.District("relation/1", "A", {}, [[SQUARE]])
    b = osm.District("relation/2", "B", {}, [[SQUARE]])
    point = osm.Kindergarten("node/1", "", "noma'lum", 5.0, 5.0)
    with pytest.raises(osm.AmbiguousPointError, match="relation/1 A, relation/2 B"):
        osm.locate([point], [a, b])


def geojson_polygons() -> dict[str, list[list]]:
    features = json.loads((OSM_RAW / "tumanlar.geojson").read_text(encoding="utf-8"))["features"]
    out = {}
    for f in features:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        out[f["id"]] = [[[tuple(p) for p in ring] for ring in poly] for poly in polys]
    return out


def test_assignment_agrees_with_the_shared_geojson_polygons() -> None:
    """Polygons assembled here and those in tumanlar.geojson put every point in the same place."""
    points = osm.read_points((OSM_RAW / "bogchalar_raw.json").read_bytes())
    districts = osm.read_districts((OSM_RAW / "tumanlar_raw.json").read_bytes())
    other = geojson_polygons()
    assert {d.id for d in districts} == set(other)
    for p in points:
        ours = {d.id for d in districts if any(osm.in_polygon((p.lon, p.lat), x) for x in d.polygons)}
        theirs = {i for i, polys in other.items() if any(osm.in_polygon((p.lon, p.lat), x) for x in polys)}
        assert ours == theirs, p.id


def test_bogchalar_csv() -> None:
    mapping = Mapping.load(MAPPING_FILE)
    with (ROOT / "data" / "clean" / "bogchalar.csv").open(encoding="utf-8", newline="") as fh:
        all_rows = list(csv.DictReader(fh))
    assert len({r["id"] for r in all_rows}) == len(all_rows)
    rows = [r for r in all_rows if r["manba"] == "osm"]
    assert all_rows[: len(rows)] == rows  # OSM rows come first
    assert len(rows) == 534
    assert all(r["orinlar"] == "" and r["koordinata_almashtirildi"] == "" for r in rows)
    assert all(r["tuman_soato"] == "" or r["tuman_soato"] in mapping.territories for r in rows)
    linked = [r for r in rows if r["tuman_soato"]]
    assert len(linked) == 496
    city = [r for r in linked if mapping.territories[r["tuman_soato"]].parent == "1726"]
    assert len(city) == 483


def test_alias_match_is_labelled() -> None:
    mapping = Mapping.load(MAPPING_FILE)
    city = osm.District("relation/7163853", "Yangiyo'l shahri", {"name": "Yangiyo'l shahri", "name:ru": "Янгиюль"})
    osm.match([city], mapping)
    assert (city.soato, city.matched_by) == ("1727424", "name (alias)")


def test_bbox_covers_outer_rings_only() -> None:
    assert osm.bbox([[SQUARE, HOLE], [[(20.0, 1.0), (21.0, 1.0), (21.0, 2.0), (20.0, 1.0)]]]) == (0.0, 0.0, 21.0, 10.0)


def test_bogchalar_csv_egov_rows() -> None:
    mapping = Mapping.load(MAPPING_FILE)
    with (ROOT / "data" / "clean" / "bogchalar.csv").open(encoding="utf-8", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r["manba"] != "osm"]
    by_source = {s: [r for r in rows if r["manba"] == s] for s in ("egov_0006", "egov_0007")}
    assert {s: len(r) for s, r in by_source.items()} == {"egov_0006": 667, "egov_0007": 412}
    assert all(r["turi"] == "davlat" for r in by_source["egov_0006"])
    assert all(r["turi"] == "nodavlat" and r["nomi"] == "" for r in by_source["egov_0007"])
    assert all(r["koordinata_almashtirildi"] in ("ha", "yo'q") for r in rows)
    city = {
        s: sum(1 for x in r if x["tuman_soato"] and mapping.territories[x["tuman_soato"]].parent == "1726")
        for s, r in by_source.items()
    }
    assert city == {"egov_0006": 476, "egov_0007": 92}
