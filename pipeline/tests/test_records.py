from __future__ import annotations

from pathlib import Path

import pytest

from collectors.manifest import Entry
from collectors.records import format_value, read_jsonl, to_int, to_percent, write_jsonl
from collectors.sources import siat
from tests.conftest import fixture_bytes


def entry(indicator_id: int) -> Entry:
    indicator = siat.BY_ID[indicator_id]
    return Entry(indicator.raw_path, indicator.url, f"sha-{indicator_id}", 1, "2026-12-19", False)


def by_code(indicator_id: int) -> dict:
    content = fixture_bytes(f"siat_{indicator_id}.xlsx")
    records = siat.records(siat.BY_ID[indicator_id], content, entry(indicator_id))
    return {r.soato: r for r in records}


@pytest.mark.parametrize(
    ("value", "expected"),
    [(258455, 258455), (258455.0, 258455), ("1 234", 1234), (None, None), ("", None),
     ("n/a", None), (-5, -5), (1.5, None), (True, None)],
)
def test_to_int(value: object, expected: int | None) -> None:
    assert to_int(value) == expected


def test_age_records_use_latest_year_and_keep_cell() -> None:
    andijan = by_code(561)["1703"]
    assert (andijan.ustun, andijan.value, andijan.period) == ("yosh_0_2", 258455, "2026-01-01")
    assert (andijan.file, andijan.sha256, andijan.sheet, andijan.cell) == (
        "siat/sdmx_data_561.xlsx", "sha-561", "Ma'lumot", "V5"
    )
    assert andijan.source == "S1"
    assert andijan.indicator == "561 (2.01.02.0006)"


def test_places_skip_the_excluded_year() -> None:
    tashkent = by_code(1420)["1726"]
    assert (tashkent.value, tashkent.period) == (194169, "2024-12-31")


def test_pupils_use_latest_year() -> None:
    tashkent = by_code(1413)["1726"]
    assert (tashkent.value, tashkent.period) == (180394, "2025-12-31")


def test_jsonl_is_sorted_and_round_trips(tmp_path: Path) -> None:
    records = list(by_code(1413).values()) + list(by_code(561).values())
    path = tmp_path / "siat.jsonl"
    write_jsonl(path, reversed(records))
    first = path.read_bytes()
    write_jsonl(path, records)
    assert path.read_bytes() == first
    loaded = read_jsonl(path)
    assert sorted(loaded, key=lambda r: (r.ustun, r.soato)) == loaded
    assert set(loaded) == set(records)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(81.6, 81.6), (74, 74.0), ("74,0", 74.0), (None, None), ("", None), ("nan", None)],
)
def test_to_percent(value: object, expected: float | None) -> None:
    assert to_percent(value) == expected


@pytest.mark.parametrize(
    ("value", "text"), [(74.0, "74.0"), (81.6, "81.6"), (258455, "258455"), (None, "")]
)
def test_format_value(value: int | float | None, text: str) -> None:
    assert format_value(value) == text


def test_coverage_records_keep_published_decimals() -> None:
    rows = by_code(767)
    assert (rows["1703"].value, rows["1703"].period, rows["1703"].source) == (81.6, "2025-12-31", "S4")
    assert rows["1700"].value == 74.0
