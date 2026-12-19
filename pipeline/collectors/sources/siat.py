"""SIAT (api.siat.stat.uz): indicator tables published as open XLSX files.

Each file has a data sheet "Ma'lumot" with one row per territory: the SOATO code, the territory
name in four scripts/languages and one column per year. A second sheet "Metama'lumot" holds the
methodology notes. The parser reads the stored file and keeps the sheet, row and cell of every
value, so each figure can be traced back to its place in the original file.
"""

from __future__ import annotations

import io
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

from collectors.http import PoliteClient
from collectors.manifest import Entry, Manifest
from collectors.records import Record, raw_text, to_int, to_percent

DATA_SHEET = "Ma'lumot"
META_SHEET = "Metama'lumot"
NAME_HEADERS = ("Klassifikator", "Klassifikator_ru", "Klassifikator_en", "Klassifikator_uzc")
NAME_KEYS = ("uz", "ru", "en", "uzc")


class SourceFormatError(ValueError):
    """The file does not have the layout the parser was written for."""


@dataclass(frozen=True, slots=True)
class Indicator:
    id: int
    code: str
    column: str
    source: str
    title: str
    # "start": values are as of 1 January of the year; "end": as of the end of the year.
    period: str
    # "count": whole numbers; "percent": published percentages, decimals kept as published.
    kind: str = "count"

    @property
    def url(self) -> str:
        return f"https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_{self.id}.xlsx"

    @property
    def raw_path(self) -> str:
        return f"siat/sdmx_data_{self.id}.xlsx"

    @property
    def page(self) -> str:
        return f"https://siat.stat.uz/data/{self.id}/"

    def period_date(self, year: int) -> str:
        return f"{year}-01-01" if self.period == "start" else f"{year}-12-31"


INDICATORS: tuple[Indicator, ...] = (
    Indicator(561, "2.01.02.0006", "yosh_0_2", "S1", "0-2 yoshli doimiy aholi soni", "start"),
    Indicator(2838, "2.01.02.3410", "yosh_3_5", "S1", "3-5 yoshli doimiy aholi soni", "start"),
    Indicator(589, "2.01.02.0008", "yosh_6_7", "S1", "6-7 yoshli doimiy aholi soni", "start"),
    Indicator(
        1420,
        "2.04.01.0011",
        "orinlar",
        "S2",
        "Maktabgacha ta'lim tashkilotlaridagi o'rinlar soni (jami)",
        "end",
    ),
    Indicator(
        1413,
        "2.04.01.0021",
        "tarbiyalanuvchilar",
        "S2",
        "Maktabgacha ta'lim tashkilotlarida tarbiyalanuvchilar soni (jami)",
        "end",
    ),
    Indicator(
        767,
        "2.04.01.0028",
        "rasmiy_qamrov",
        "S4",
        "3-6 yoshli bolalarni maktabgacha ta'lim bilan qamrab olinishi (yil oxiriga, foizda)",
        "end",
        "percent",
    ),
)
BY_ID = {indicator.id: indicator for indicator in INDICATORS}

# Years left out of the selection, with the reason. The validation report re-checks each reason
# against the stored files on every run and says when it no longer holds.
EXCLUDED_YEARS: dict[int, dict[int, str]] = {
    1420: {
        2025: "values equal indicator 1413 (pupils) for 2025 in every row; "
        "the 1413 values are confirmed by the 2026-09-30 press release",
    },
}
# Indicator whose values the exclusion above is checked against.
EXCLUSION_TWIN = {1420: 1413}


@dataclass(frozen=True, slots=True)
class Cell:
    """One value of the data sheet with its position in the file."""

    soato: str
    names: dict[str, str]
    year: int
    value: object
    sheet: str
    row: int
    cell: str


def fetch(client: PoliteClient, manifest: Manifest) -> list[Entry]:
    entries = []
    for indicator in INDICATORS:
        response = client.get(indicator.url)
        entries.append(manifest.store(indicator.raw_path, response.content, indicator.url))
    return entries


def _open(content: bytes):
    return openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)


def read_cells(content: bytes) -> Iterator[Cell]:
    """Every (territory, year) value of the data sheet, in file order."""
    workbook = _open(content)
    if DATA_SHEET not in workbook.sheetnames:
        raise SourceFormatError(f"sheet {DATA_SHEET!r} not found: {workbook.sheetnames}")
    rows = workbook[DATA_SHEET].iter_rows(values_only=True)
    header = next(rows, None)
    if header is None or header[0] != "Code" or tuple(header[1:5]) != NAME_HEADERS:
        raise SourceFormatError(f"unexpected header: {header!r}")
    years: dict[int, int] = {}
    for index, label in enumerate(header[5:], start=5):
        if label is None:
            continue
        text = str(label).strip()
        if not text.isdigit():
            raise SourceFormatError(f"unexpected year column {label!r}")
        years[index] = int(text)
    for row_number, row in enumerate(rows, start=2):
        if row[0] is None:
            continue
        soato = str(row[0]).strip()
        names = {
            key: str(value).strip()
            for key, value in zip(NAME_KEYS, row[1:5], strict=True)
            if value is not None
        }
        for index, year in years.items():
            yield Cell(
                soato=soato,
                names=names,
                year=year,
                value=row[index] if index < len(row) else None,
                sheet=DATA_SHEET,
                row=row_number,
                cell=f"{get_column_letter(index + 1)}{row_number}",
            )


def selected_year(indicator: Indicator, cells: Iterable[Cell]) -> int:
    """Latest year of the file that is not excluded for this indicator."""
    excluded = EXCLUDED_YEARS.get(indicator.id, {})
    years = {cell.year for cell in cells} - set(excluded)
    if not years:
        raise SourceFormatError(f"indicator {indicator.id}: no usable year")
    return max(years)


def records(indicator: Indicator, content: bytes, entry: Entry) -> list[Record]:
    """Records of the selected year for every territory row of a stored file."""
    cells = list(read_cells(content))
    year = selected_year(indicator, cells)
    return [
        Record(
            soato=cell.soato,
            ustun=indicator.column,
            value=(to_percent if indicator.kind == "percent" else to_int)(cell.value),
            raw=raw_text(cell.value),
            period=indicator.period_date(year),
            source=indicator.source,
            indicator=f"{indicator.id} ({indicator.code})",
            name=cell.names.get("uz", ""),
            file=entry.path,
            sha256=entry.sha256,
            url=entry.url,
            sheet=cell.sheet,
            row=cell.row,
            cell=cell.cell,
        )
        for cell in cells
        if cell.year == year
    ]


def collect(manifest: Manifest, raw_dir: Path) -> list[Record]:
    """Records of all indicators from the files registered in the manifest."""
    out: list[Record] = []
    for indicator in INDICATORS:
        entry = manifest.get(indicator.raw_path)
        out.extend(records(indicator, (raw_dir / entry.path).read_bytes(), entry))
    return out


def read_metadata(content: bytes) -> dict[str, str]:
    """Uzbek metadata fields by their Uzbek name, for example "Izoh"."""
    workbook = _open(content)
    if META_SHEET not in workbook.sheetnames:
        return {}
    rows = workbook[META_SHEET].iter_rows(values_only=True)
    header = next(rows, ())
    try:
        name_col, value_col = header.index("name_uz"), header.index("value_uz")
    except ValueError:
        raise SourceFormatError(f"unexpected metadata header: {header!r}") from None
    return {
        str(row[name_col]).strip(): str(row[value_col] or "").strip()
        for row in rows
        if row[name_col]
    }
