from __future__ import annotations

import re

from dataclasses import replace
from pathlib import Path

from collectors import validate
from collectors.build import territory_rows
from collectors.manifest import Entry, Manifest
from collectors.mapping import Mapping
from collectors.paths import DATA, MAPPING_FILE
from collectors.records import Record
from collectors.sources import siat
from tests.conftest import fixture_bytes


def fixture_records() -> list[Record]:
    out = []
    for indicator_id in (561, 1420, 1413, 767):
        indicator = siat.BY_ID[indicator_id]
        entry = Entry(indicator.raw_path, indicator.url, f"sha-{indicator_id}", 1, "x", False)
        out.extend(siat.records(indicator, fixture_bytes(f"siat_{indicator_id}.xlsx"), entry))
    return out


def test_value_checks_name_the_cell() -> None:
    base = fixture_records()[0]
    found = validate.check_values(
        [
            replace(base, value=None, raw=None),
            replace(base, value=None, raw="n/a"),
            replace(base, value=-1, raw="-1"),
            base,
        ]
    )
    assert len(found) == 3
    assert "empty cell" in found[0] and base.cell in found[0]
    assert "not a number ('n/a')" in found[1]
    assert "negative value -1" in found[2]


def test_unknown_code_and_name_are_reported() -> None:
    mapping = Mapping.load(MAPPING_FILE)
    base = next(r for r in fixture_records() if r.soato == "1703")
    found = validate.check_codes(
        [replace(base, soato="1799", file="a"), replace(base, name="Andijan oblast", file="b"), base],
        mapping,
    )
    assert len(found) == 2
    assert "code 1799" in found[0]
    assert "'Andijan oblast'" in found[1]


def test_exclusion_is_rechecked_against_stored_files() -> None:
    evidence, stale = validate.check_exclusions(Manifest(DATA.raw), DATA.raw)
    assert stale == []
    assert "same 2025 value in all 15 rows" in evidence[0]
    assert "coincide in all rows: never" in evidence[0]


def test_exclusion_that_no_longer_holds_is_flagged(tmp_path: Path) -> None:
    manifest = Manifest(tmp_path)
    manifest.store(siat.BY_ID[1420].raw_path, fixture_bytes("siat_1420.xlsx"), "u1")
    manifest.store(siat.BY_ID[1413].raw_path, fixture_bytes("siat_561.xlsx"), "u2")
    _, stale = validate.check_exclusions(manifest, tmp_path)
    assert stale and "should be reviewed" in stale[0]


def test_report_counts_complete_regions_and_empty_values(tmp_path: Path) -> None:
    mapping = Mapping.load(MAPPING_FILE)
    records = fixture_records()
    rows = territory_rows(records, mapping)
    report = validate.validate(records, rows, mapping, Manifest(DATA.raw), DATA.raw)
    assert report.total_regions == 14
    assert report.complete_regions == 0
    assert report.total_districts == 206
    # Regions: 3 fixture regions miss 2 of 6 columns, 11 regions miss all 6.
    # Districts: only age columns count; 1735233 has 0-2 only, 205 districts have none.
    assert report.empty_values == (3 * 2 + 11 * 6) + (2 + 205 * 3)
    text = validate.render(report)
    assert text.startswith("# Data checks")
    assert "## Checks not run" in text
    path = validate.write(report, tmp_path)
    assert path.name == "muammolar.md"


def row(soato: str, daraja: str, parent: str, a: str, b: str = "1", c: str = "1") -> dict:
    return {"soato": soato, "daraja": daraja, "ota_soato": parent, "nomi": soato,
            "yosh_0_2": a, "yosh_3_5": b, "yosh_6_7": c}


def test_district_sums_report_differences_without_changing_values() -> None:
    rows = [
        row("1735", "viloyat", "", "30", "2", "2"),
        row("1735201", "tuman", "1735", "10"),
        row("1735202", "tuman", "1735", "20"),
        row("1703", "viloyat", "", "31", "2", "2"),
        row("1703201", "tuman", "1703", "10"),
        row("1703202", "tuman", "1703", ""),
    ]
    matched, mismatched = validate.check_district_sums(rows, ("yosh_0_2", "yosh_3_5"))
    assert matched == ["1735 `yosh_0_2`", "1735 `yosh_3_5`", "1703 `yosh_3_5`"]
    assert len(mismatched) == 1
    assert "region 31, sum of 1 districts 10, difference -21" in mismatched[0]
    assert "districts without a value: 1703202" in mismatched[0]
    assert rows[3]["yosh_0_2"] == "31"


def test_egov_report_gives_counts_and_shares_per_file() -> None:
    from collectors.sources import egov, osm

    mapping = Mapping.load(MAPPING_FILE)
    kindergartens = osm.collect(DATA.raw, Manifest(DATA.raw), mapping)
    state = egov.read(fixture_bytes("egov_0006.csv"), egov.DATASETS[0])
    state.located = osm.locate(state.points, [])
    lines = validate.check_egov([state], kindergartens, mapping, {"references": []})
    assert "2024" in lines[0]
    (line,) = [x for x in lines if x.startswith("`manual/egov/1-017-0006.csv` (egov_0006, davlat)")]
    assert line == (
        "`manual/egov/1-017-0006.csv` (egov_0006, davlat): 4 rows; correct 1 (25.0%); swapped "
        "back 1 (25.0%); dropped as 0, empty or out of range 2 (50.0%); outside the study area, "
        "not added 2 (50.0%); added 0 (0.0%), of which 0 lie in a polygon without a SIAT code."
    )


def test_egov_report_names_the_uncommitted_file_without_its_values() -> None:
    from collectors.sources import egov, osm

    mapping = Mapping.load(MAPPING_FILE)
    kindergartens = osm.collect(DATA.raw, Manifest(DATA.raw), mapping)
    lines = validate.check_egov([], kindergartens, mapping, {"references": []}, [egov.DATASETS[1]])
    text = "\n".join(lines)
    assert "14-digit IDs" in text and "not committed" in text
    assert "registered but not on disk" in text
    assert not re.search(r"\d{14}", text)
