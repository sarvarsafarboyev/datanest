"""data/clean/hududlar.csv against the original XLSX files in data/raw.

The check does not use the collectors' parser: it opens each source file named in manbalar.csv,
verifies its SHA-256 against the manifest, finds the row by its SOATO code and the column by the
year of the source date, and compares that cell with the published CSV value.
"""

from __future__ import annotations

import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
REGIONS = ("1735", "1703", "1726")  # Karakalpakstan, Andijan, Tashkent city
COLUMNS = ("yosh_0_2", "yosh_3_5", "yosh_6_7", "orinlar", "tarbiyalanuvchilar", "rasmiy_qamrov")


def read_csv(name: str) -> list[dict[str, str]]:
    with (CLEAN / name).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def manifest_by_url() -> dict[str, dict]:
    files = json.loads((RAW / "manifest.json").read_text(encoding="utf-8"))["files"]
    return {item["url"]: item for item in files}


def source_cell(column: str, soato: str) -> tuple[object, str]:
    source = next(
        s for s in read_csv("manbalar.csv") if s["ustun"] == column and s["kod"] != "S3"
    )
    entry = manifest_by_url()[source["havola"]]
    content = (RAW / entry["path"]).read_bytes()
    assert hashlib.sha256(content).hexdigest() == source["sha256"] == entry["sha256"]

    sheet = openpyxl.load_workbook(RAW / entry["path"], read_only=True)["Ma'lumot"]
    rows = list(sheet.iter_rows())
    year = source["sana"][:4]
    col = [str(c.value) for c in rows[0]].index(year)
    for row in rows[1:]:
        if str(row[0].value) == soato:
            return row[col].value, f"{entry['path']} {row[col].coordinate}"
    raise AssertionError(f"{soato} not found in {entry['path']}")


@pytest.mark.parametrize("column", COLUMNS)
@pytest.mark.parametrize("soato", REGIONS)
def test_csv_value_equals_source_cell(soato: str, column: str) -> None:
    row = next(r for r in read_csv("hududlar.csv") if r["soato"] == soato)
    value, where = source_cell(column, soato)
    # Compared as decimals: a percentage stored as 74 in the file is written as 74.0.
    assert Decimal(row[column]) == Decimal(str(value)), (
        f"{soato} {column}: csv {row[column]!r}, {where} {value!r}"
    )


AGE_COLUMNS = ("yosh_0_2", "yosh_3_5", "yosh_6_7")


@pytest.mark.parametrize("column", AGE_COLUMNS)
def test_districts_sum_to_each_region(column: str) -> None:
    rows = read_csv("hududlar.csv")
    regions = [r for r in rows if r["daraja"] == "viloyat"]
    assert len(regions) == 14
    for region in regions:
        children = [r for r in rows if r["daraja"] == "tuman" and r["ota_soato"] == region["soato"]]
        assert children, region["soato"]
        total = sum(int(r[column]) for r in children)
        assert total == int(region[column]), (
            f"{region['soato']} {column}: districts {total}, region {region[column]}"
        )


def test_district_rows_have_only_age_values() -> None:
    districts = [r for r in read_csv("hududlar.csv") if r["daraja"] == "tuman"]
    assert len(districts) == 206
    for row in districts:
        assert all(row[c] != "" for c in AGE_COLUMNS), row["soato"]
        assert row["orinlar"] == row["tarbiyalanuvchilar"] == row["rasmiy_qamrov"] == ""
        assert row["ota_soato"] == row["soato"][:4]
