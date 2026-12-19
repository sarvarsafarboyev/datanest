"""Where a value of hududlar.csv comes from, read from the records and the manifest only.

Nothing is recomputed: the value, file, sheet, row and cell come from the record written when
the file was parsed, and the download details from the manifest entry of that file.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from collectors.build import VALUE_COLUMNS
from collectors.manifest import Manifest
from collectors.mapping import Mapping
from collectors.records import Record, format_value, read_jsonl
from collectors.sources import siat

RECORDS_FILE = "siat.jsonl"
NO_SOURCE = "bu ustun uchun manba yo'q, sababi data/reports/muammolar.md da"


class ExplainError(ValueError):
    """The territory code or the column is not known."""


@dataclass(frozen=True, slots=True)
class Explanation:
    text: str
    found: bool


def find_record(records: list[Record], soato: str, column: str) -> Record | None:
    return next((r for r in records if r.soato == soato and r.ustun == column), None)


def explain(
    soato: str, column: str, interim_dir: Path, raw_dir: Path, mapping: Mapping
) -> Explanation:
    if column not in VALUE_COLUMNS:
        raise ExplainError(f"unknown column {column!r}; expected one of {', '.join(VALUE_COLUMNS)}")
    territory = mapping.territories.get(soato)
    if territory is None:
        raise ExplainError(f"unknown SOATO code {soato!r}")

    title = f"{soato} {' '.join(territory.names.get('uz', '').split())} ({territory.daraja}), {column}"
    record = find_record(read_jsonl(interim_dir / RECORDS_FILE), soato, column)
    if record is None:
        return Explanation(f"{title}\n  {NO_SOURCE}", found=False)

    indicator = siat.BY_ID[int(record.indicator.split()[0])]
    location = f"varaq {record.sheet!r}, qator {record.row}, katak {record.cell}"
    if record.value is None:
        cell = "bo'sh" if record.raw in (None, "") else f"son emas: {record.raw!r}"
        return Explanation(
            f"{title}\n  manbadagi katak {cell} ({record.file}, {location})\n  {NO_SOURCE}",
            found=False,
        )

    manifest = Manifest(raw_dir)
    entry = manifest.get(record.file) if record.file in manifest else None
    if entry is None:
        stored = "manifestda yo'q"
        integrity = "tekshirib bo'lmadi: fayl manifestda yo'q"
    else:
        how = "qo'lda yuklangan" if entry.manual else "avtomatik yuklangan"
        stored = f"{entry.fetched_at} ({how}, {entry.size} bayt)"
        integrity = (
            "yozuvdagi sha256 manifest bilan mos"
            if entry.sha256 == record.sha256
            else f"yozuvdagi sha256 manifestdagidan farq qiladi ({entry.sha256})"
        )
    lines = [
        title,
        f"  qiymat:      {format_value(record.value)}",
        f"  sana:        {record.period}",
        f"  manba:       {record.source}, SIAT {record.indicator}: {indicator.title}",
        f"  havola:      {record.url}",
        f"  fayl:        data/raw/{record.file}",
        f"  joyi:        {location}",
        f"  sha256:      {record.sha256}",
        f"  yuklangan:   {stored}",
        f"  tekshiruv:   {integrity}",
    ]
    return Explanation("\n".join(lines), found=True)
