from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from collectors.mapping import Mapping
from collectors.paths import MAPPING_FILE
from collectors.records import Record
from collectors.sources import stat_press


def record(soato: str, value: int | None) -> Record:
    return Record(soato, "tarbiyalanuvchilar", value, str(value), "2025-12-31", "S2",
                  "1413", "", "siat/sdmx_data_1413.xlsx", "sha", "u", "Ma'lumot", 2, "U2")


def test_printed_numbers_are_parsed() -> None:
    assert stat_press.parse_printed("2 533,3") == Decimal("2533.3")
    assert stat_press.parse_printed("68,9") == Decimal("68.9")


def test_rounding_to_thousands() -> None:
    assert stat_press.to_thousands(263771) == Decimal("263.8")
    assert stat_press.to_thousands(183025) == Decimal("183.0")
    assert stat_press.to_thousands(2533314) == Decimal("2533.3")


def test_every_table_name_resolves_to_a_code() -> None:
    mapping = Mapping.load(MAPPING_FILE)
    rows = stat_press.rows(stat_press.load_table(), mapping)
    assert len(rows) == 15
    assert all(row.soato for row in rows)
    assert {row.soato for row in rows} == {"1700"} | {t.soato for t in mapping.regions()}


def test_table_points_at_the_registered_pdf() -> None:
    table = stat_press.load_table()
    manifest = Path(__file__).parents[1] / "data/raw/manifest.json"
    assert table["sha256"] in manifest.read_text()
    assert table["page"] == 3


def test_compare_flags_match_and_mismatch() -> None:
    mapping = Mapping.load(MAPPING_FILE)
    rows = [r for r in stat_press.rows(stat_press.load_table(), mapping) if r.soato in ("1703", "1726")]
    andijan, tashkent = rows[0], rows[1]
    results = stat_press.compare(rows, [record("1703", 263771), record("1726", 170000)],
                                 "tarbiyalanuvchilar")
    assert [c.matches for c in results] == [True, False]
    assert results[0].row == andijan and results[1].row == tashkent
    missing = stat_press.compare([replace(andijan, soato=None)], [], "tarbiyalanuvchilar")
    assert not missing[0].matches and missing[0].record is None
