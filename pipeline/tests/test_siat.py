from __future__ import annotations

import io

import openpyxl
import pytest

from collectors.sources import siat
from tests.conftest import fixture_bytes


def cells_by_key(name: str) -> dict[tuple[str, int], siat.Cell]:
    return {(c.soato, c.year): c for c in siat.read_cells(fixture_bytes(name))}


def test_reads_values_with_their_position() -> None:
    cells = cells_by_key("siat_561.xlsx")
    andijan = cells[("1703", 2026)]
    assert andijan.value == 258455
    assert andijan.sheet == "Ma'lumot"
    assert (andijan.row, andijan.cell) == (5, "V5")
    assert andijan.names["uz"] == "Andijon viloyati"
    assert andijan.names["uzc"] == "Aндижон вилояти"


def test_keeps_every_year_and_district_rows() -> None:
    cells = cells_by_key("siat_561.xlsx")
    assert {year for _, year in cells} == set(range(2010, 2027))
    assert cells[("1735233", 2026)].value == 15111


def test_places_and_pupils_files_share_layout() -> None:
    places = cells_by_key("siat_1420.xlsx")
    pupils = cells_by_key("siat_1413.xlsx")
    assert places[("1726", 2024)].value == 194169
    assert pupils[("1726", 2024)].value == 162083
    assert max(year for _, year in places) == 2025


def test_metadata_note_is_read() -> None:
    meta = siat.read_metadata(fixture_bytes("siat_561.xlsx"))
    assert "PF-173" in meta["Izoh"]


def test_unexpected_header_stops_parsing() -> None:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Ma'lumot"
    sheet.append(["Region", "Name", "2025"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    with pytest.raises(siat.SourceFormatError):
        list(siat.read_cells(buffer.getvalue()))


def test_indicator_urls_and_periods() -> None:
    ages = siat.BY_ID[561]
    assert ages.url == "https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_561.xlsx"
    assert ages.period_date(2026) == "2026-01-01"
    assert siat.BY_ID[1413].period_date(2025) == "2025-12-31"
