"""Statistics Agency press release "Maktabgacha ta'lim" (published 2026-09-30), source S3.

The release is a PDF with figures rounded to thousands. It is not a source of values in
data/clean; it confirms the SIAT pupil counts. The regional table is transcribed in
stat_press_2025.yaml together with the page and the SHA-256 of the PDF it was read from.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import yaml

from collectors.mapping import Mapping
from collectors.records import Record

TABLE_FILE = Path(__file__).with_name("stat_press_2025.yaml")
SOURCE = "S3"


@dataclass(frozen=True, slots=True)
class PressRow:
    name: str
    soato: str | None
    printed: str
    thousands: Decimal
    table_row: int


@dataclass(frozen=True, slots=True)
class Comparison:
    row: PressRow
    record: Record | None
    rounded: Decimal | None

    @property
    def matches(self) -> bool:
        return self.rounded is not None and self.rounded == self.row.thousands


def load_table(path: Path = TABLE_FILE) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def parse_printed(text: str) -> Decimal:
    """'2 533,3' -> Decimal('2533.3'): space as thousands separator, comma as decimal mark."""
    return Decimal(text.replace("\u00a0", "").replace(" ", "").replace(",", "."))


def rows(table: dict[str, Any], mapping: Mapping) -> list[PressRow]:
    return [
        PressRow(
            name=name,
            soato=mapping.resolve(name),
            printed=printed,
            thousands=parse_printed(printed),
            table_row=index,
        )
        for index, (name, printed) in enumerate(table["rows"], start=1)
    ]


def to_thousands(value: int) -> Decimal:
    return (Decimal(value) / 1000).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def compare(press_rows: list[PressRow], records: list[Record], column: str) -> list[Comparison]:
    """Each press release row against the record of the same territory and column."""
    by_code = {r.soato: r for r in records if r.ustun == column}
    out = []
    for row in press_rows:
        record = by_code.get(row.soato) if row.soato else None
        rounded = to_thousands(record.value) if record and record.value is not None else None
        out.append(Comparison(row=row, record=record, rounded=rounded))
    return out


@dataclass(frozen=True, slots=True)
class ReferenceCheck:
    spec: dict[str, Any]
    record: Record | None

    @property
    def printed(self) -> Decimal:
        return parse_printed(self.spec["printed"])

    @property
    def matches(self) -> bool | None:
        """None when the figure is not compared with any column."""
        if "compares_with" not in self.spec:
            return None
        if self.record is None or self.record.value is None:
            return False
        return Decimal(str(self.record.value)) == self.printed


def check_references(table: dict[str, Any], records: list[Record]) -> list[ReferenceCheck]:
    by_key = {(r.soato, r.ustun): r for r in records}
    return [
        ReferenceCheck(spec, by_key.get((spec["soato"], spec.get("compares_with", ""))))
        for spec in table.get("references") or []
    ]
