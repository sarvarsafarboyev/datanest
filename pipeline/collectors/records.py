"""Raw records: one official value with everything needed to find it again in the source file.

Records are written as JSON Lines under data/interim, sorted by column and territory, so a
repeated run over the same files produces byte-identical output.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Record:
    soato: str
    ustun: str
    value: int | float | None
    raw: str | None
    period: str
    source: str
    indicator: str
    name: str
    file: str
    sha256: str
    url: str
    sheet: str
    row: int
    cell: str


def to_int(value: object) -> int | None:
    """Integer for a numeric cell; None for an empty or non-numeric one."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip().replace("\u00a0", "").replace(" ", "")
        if text.lstrip("-").isdigit():
            return int(text)
    return None


def to_percent(value: object) -> float | None:
    """Percentage as published (81.6, 74); None for an empty or non-numeric cell."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            number = float(value.strip().replace(",", "."))
        except ValueError:
            return None
        return number if math.isfinite(number) else None
    return None


def format_value(value: int | float | None) -> str:
    """CSV text: counts as integers, percentages with at least one decimal (74 -> 74.0)."""
    if value is None:
        return ""
    if isinstance(value, float):
        text = repr(value)
        return text if "." in text or "e" in text else f"{text}.0"
    return str(value)


def raw_text(value: object) -> str | None:
    return None if value is None else str(value)


def write_jsonl(path: Path, records: Iterable[Record]) -> int:
    ordered = sorted(records, key=lambda r: (r.ustun, r.soato))
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(asdict(r), ensure_ascii=False, sort_keys=True) for r in ordered]
    path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    return len(ordered)


def read_jsonl(path: Path) -> list[Record]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        return [Record(**json.loads(line)) for line in fh if line.strip()]
