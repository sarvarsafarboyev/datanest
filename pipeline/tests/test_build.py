from __future__ import annotations

import csv
from pathlib import Path

from collectors import build
from collectors.manifest import Entry, Manifest
from collectors.mapping import Mapping
from collectors.paths import DATA, MAPPING_FILE
from collectors.sources import siat
from tests.conftest import fixture_bytes


def fixture_records() -> list:
    out = []
    for indicator_id in (561, 1420, 1413, 767):
        indicator = siat.BY_ID[indicator_id]
        entry = Entry(indicator.raw_path, indicator.url, f"sha-{indicator_id}", 1, "x", False)
        out.extend(siat.records(indicator, fixture_bytes(f"siat_{indicator_id}.xlsx"), entry))
    return out


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def test_tables_follow_the_agreed_layout(tmp_path: Path) -> None:
    build.build(fixture_records(), Mapping.load(MAPPING_FILE), Manifest(DATA.raw), tmp_path)
    for name, header in [
        ("hududlar.csv", build.HUDUDLAR_HEADER),
        ("bogchalar.csv", build.BOGCHALAR_HEADER),
        ("manbalar.csv", build.MANBALAR_HEADER),
    ]:
        first_line = (tmp_path / name).read_text(encoding="utf-8").splitlines()[0]
        assert first_line == ",".join(header)


def test_territory_rows_copy_values_and_leave_missing_empty(tmp_path: Path) -> None:
    build.build(fixture_records(), Mapping.load(MAPPING_FILE), Manifest(DATA.raw), tmp_path)
    rows = {r["soato"]: r for r in read(tmp_path / "hududlar.csv")}
    assert sum(r["daraja"] == "viloyat" for r in rows.values()) == 14
    assert sum(r["daraja"] == "tuman" for r in rows.values()) == 206
    assert "1700" not in rows
    turtkul = rows["1735233"]
    assert (turtkul["daraja"], turtkul["ota_soato"], turtkul["yosh_0_2"]) == ("tuman", "1735", "15111")
    assert all(turtkul[c] == "" for c in ("orinlar", "tarbiyalanuvchilar", "rasmiy_qamrov"))
    assert turtkul["manba"] == "S1"
    andijan = rows["1703"]
    assert andijan == {
        "soato": "1703",
        "ota_soato": "",
        "daraja": "viloyat",
        "nomi": "Andijon viloyati",
        "yosh_0_2": "258455",
        "yosh_3_5": "",
        "yosh_6_7": "",
        "orinlar": "303822",
        "tarbiyalanuvchilar": "263771",
        "rasmiy_qamrov": "81.6",
        "manba": "S1;S2;S4",
    }
    bukhara = rows["1706"]
    assert all(bukhara[c] == "" for c in build.VALUE_COLUMNS)
    assert bukhara["manba"] == ""


def test_sources_table_has_one_row_per_column_and_the_press_release(tmp_path: Path) -> None:
    build.build(fixture_records(), Mapping.load(MAPPING_FILE), Manifest(DATA.raw), tmp_path)
    sources = read(tmp_path / "manbalar.csv")
    keys = [(s["kod"], s["ustun"], s["sana"]) for s in sources]
    assert keys == [
        ("S1", "yosh_0_2", "2026-01-01"),
        ("S2", "orinlar", "2024-12-31"),
        ("S2", "tarbiyalanuvchilar", "2025-12-31"),
        ("S3", "tarbiyalanuvchilar", "2025-12-31"),
        ("S4", "rasmiy_qamrov", "2025-12-31"),
    ]
    assert sources[3]["havola"].endswith("maktabgacha-talim-lotin-2025_p29489.pdf")
    assert sources[0]["sha256"] == "sha-561"


def test_rebuild_is_byte_identical(tmp_path: Path) -> None:
    args = (fixture_records(), Mapping.load(MAPPING_FILE), Manifest(DATA.raw), tmp_path)
    build.build(*args)
    first = (tmp_path / "hududlar.csv").read_bytes(), (tmp_path / "manbalar.csv").read_bytes()
    build.build(*args)
    assert first == ((tmp_path / "hududlar.csv").read_bytes(), (tmp_path / "manbalar.csv").read_bytes())


def test_names_lose_repeated_spaces_but_values_stay(tmp_path: Path) -> None:
    build.build(fixture_records(), Mapping.load(MAPPING_FILE), Manifest(DATA.raw), tmp_path)
    rows = {r["soato"]: r for r in read(tmp_path / "hududlar.csv")}
    assert rows["1730"]["nomi"] == "Farg‘ona viloyati"
    assert all("  " not in r["nomi"] and r["nomi"] == r["nomi"].strip() for r in rows.values())
    assert rows["1703"]["orinlar"] == "303822"


def test_bogchalar_keeps_the_first_eight_columns_and_adds_new_ones_last() -> None:
    assert build.BOGCHALAR_HEADER[:8] == (
        "id", "tuman_soato", "nomi", "turi", "orinlar", "lat", "lon", "manba"
    )
    assert build.BOGCHALAR_HEADER[8:] == ("koordinata_almashtirildi", "asl_turi")


def test_egov_rows_follow_osm_rows_and_get_a_source_row(tmp_path: Path) -> None:
    from collectors.sources import egov, osm

    manifest = Manifest(DATA.raw)
    mapping = Mapping.load(MAPPING_FILE)
    kindergartens = osm.collect(DATA.raw, manifest, mapping)
    state = egov.read(fixture_bytes("egov_0006.csv"), egov.DATASETS[0])
    ring = [(71.5, 40.8), (71.6, 40.8), (71.6, 40.9), (71.5, 40.9), (71.5, 40.8)]
    state.located = osm.locate(state.points, [osm.District("relation/x", "x", {}, [[ring]], soato="1726283")])
    build.build(fixture_records(), mapping, manifest, tmp_path, kindergartens, [state])
    rows = read(tmp_path / "bogchalar.csv")
    osm_rows = [r for r in rows if r["manba"] == "osm"]
    assert len(osm_rows) == len(kindergartens.points)
    assert all(r["koordinata_almashtirildi"] == "" and r["asl_turi"] == "" for r in osm_rows)
    assert rows[-1]["id"] == "egov_0006:1" and rows[-1]["koordinata_almashtirildi"] == "ha"
    sources = {r["kod"]: r for r in read(tmp_path / "manbalar.csv")}
    assert sources["egov_0006"]["havola"] == "https://data.egov.uz"
    assert sources["egov_0006"]["sana"] == "2024"
    assert sources["egov_0006"]["sha256"] == manifest.get("manual/egov/1-017-0006.csv").sha256
