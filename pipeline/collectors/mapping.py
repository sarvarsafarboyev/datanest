"""Territory names to SOATO codes.

mapping.yaml is generated from a stored source file: every code, its level and its names are
copied from one row of that file, and the row is recorded next to the code. Name variants that
appear in other sources (for example abbreviations in press releases) are kept under `aliases`
with the document they come from; regenerating the file keeps them.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from collectors.manifest import Entry
from collectors.sources.siat import Cell

REPUBLIC_CODE = "1700"
# SOATO codes: 4 digits for a region (including Tashkent city), 7 digits for a district.
LEVEL_BY_LENGTH = {4: "viloyat", 7: "tuman"}

# Apostrophe variants used in Uzbek Latin text (o‘, oʻ, o’, o`, the Armenian ՚ seen in SIAT).
_APOSTROPHES = re.compile(r"[‘’ʻʼ`´՚']")


def normalize_name(value: str) -> str:
    return " ".join(_APOSTROPHES.sub("'", value).casefold().split())


def level_of(code: str) -> str | None:
    if code == REPUBLIC_CODE:
        return "respublika"
    return LEVEL_BY_LENGTH.get(len(code))


@dataclass(frozen=True, slots=True)
class Territory:
    soato: str
    daraja: str
    names: dict[str, str]
    parent: str | None


class Mapping:
    def __init__(self, raw: dict[str, Any]) -> None:
        self.raw = raw
        self.territories: dict[str, Territory] = {}
        self._by_name: dict[str, str | None] = {}
        for code, spec in (raw.get("territories") or {}).items():
            code = str(code)
            territory = Territory(
                soato=code,
                daraja=spec["daraja"],
                names=dict(spec["names"]),
                parent=spec.get("ota_soato"),
            )
            self.territories[code] = territory
            for name in territory.names.values():
                key = normalize_name(name)
                # A spelling shared by two territories resolves to neither.
                if key in self._by_name and self._by_name[key] != code:
                    self._by_name[key] = None
                else:
                    self._by_name[key] = code
        self._aliases: set[str] = set()
        for alias in raw.get("aliases") or []:
            self._by_name[normalize_name(alias["name"])] = str(alias["soato"])
            self._aliases.add(normalize_name(alias["name"]))

    @classmethod
    def load(cls, path: Path) -> Mapping:
        with path.open(encoding="utf-8") as fh:
            return cls(yaml.safe_load(fh) or {})

    def resolve(self, name: str) -> str | None:
        """SOATO code for a territory name in any known spelling; None when unknown."""
        return self._by_name.get(normalize_name(name))

    def is_alias(self, name: str) -> bool:
        """True when the name resolves only through a hand-kept alias."""
        return normalize_name(name) in self._aliases

    def regions(self) -> list[Territory]:
        return [t for t in self.territories.values() if t.daraja == "viloyat"]

    def districts(self) -> list[Territory]:
        return [t for t in self.territories.values() if t.daraja == "tuman"]

    def table_order(self) -> list[Territory]:
        """Regions and districts in source file order: each region followed by its districts."""
        return [t for t in self.territories.values() if t.daraja in ("viloyat", "tuman")]


class MappingError(ValueError):
    """The source rows do not give a consistent territory hierarchy."""


def build(cells: Iterable[Cell], entry: Entry, aliases: list[dict[str, Any]]) -> dict[str, Any]:
    """mapping.yaml content from the rows of one stored file.

    A district's parent is the region row above it in the file; its code must start with that
    region's code, so the file order and the SOATO code agree on the parent.
    """
    territories: dict[str, Any] = {}
    region: str | None = None
    for cell in sorted(cells, key=lambda c: c.row):
        if cell.soato in territories:
            continue
        level = level_of(cell.soato)
        if level is None:
            raise MappingError(f"code {cell.soato!r} in row {cell.row} has no known level")
        parent = None
        if level == "viloyat":
            region = cell.soato
        elif level == "tuman":
            if region is None or not cell.soato.startswith(region):
                raise MappingError(
                    f"district {cell.soato} in row {cell.row} follows region {region}; "
                    "file order and code disagree"
                )
            parent = region
        territories[cell.soato] = {
            "daraja": level,
            "ota_soato": parent,
            "names": cell.names,
            "source": {
                "file": entry.path,
                "sha256": entry.sha256,
                "url": entry.url,
                "sheet": cell.sheet,
                "row": cell.row,
            },
        }
    return {"territories": territories, "aliases": aliases}


def write(path: Path, content: dict[str, Any]) -> None:
    header = (
        "# Generated by `python -m collectors mapping` from the stored source file named in each\n"
        "# entry. Only `aliases` is edited by hand; every alias names the document it comes from.\n"
    )
    body = yaml.safe_dump(content, allow_unicode=True, sort_keys=False, width=100)
    path.write_text(header + body, encoding="utf-8")
