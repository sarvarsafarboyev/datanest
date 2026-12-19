"""Official 3-6 coverage for the Republic: SIAT 767 against the press release (74,0 %)."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from collectors.paths import DATA
from collectors.records import read_jsonl
from collectors.sources import stat_press


def test_republic_coverage_in_records_equals_press_release() -> None:
    records = read_jsonl(DATA.interim / "siat.jsonl")
    republic = next(r for r in records if r.soato == "1700" and r.ustun == "rasmiy_qamrov")
    assert republic.period == "2025-12-31"
    assert republic.source == "S4"
    assert Decimal(str(republic.value)) == Decimal("74.0")

    checks = stat_press.check_references(stat_press.load_table(), records)
    coverage = next(c for c in checks if c.spec.get("compares_with") == "rasmiy_qamrov")
    assert coverage.spec["printed"] == "74,0" and coverage.spec["page"] == 5
    assert coverage.matches is True


def test_population_3_6_is_reference_only() -> None:
    checks = stat_press.check_references(stat_press.load_table(), [])
    population = next(c for c in checks if c.spec["unit"] == "thousand")
    assert population.printed == Decimal("3423")
    assert population.spec["period"] == "2026-01-01"
    assert population.matches is None


def test_mismatch_is_detected() -> None:
    records = read_jsonl(DATA.interim / "siat.jsonl")
    changed = [
        replace(r, value=73.9) if (r.soato, r.ustun) == ("1700", "rasmiy_qamrov") else r
        for r in records
    ]
    checks = stat_press.check_references(stat_press.load_table(), changed)
    assert next(c for c in checks if "compares_with" in c.spec).matches is False


def test_tashkent_preschool_counts_from_page_2() -> None:
    checks = stat_press.check_references(stat_press.load_table(), [])
    page_2 = [c for c in checks if c.spec["page"] == 2]
    assert [(c.spec["soato"], c.printed) for c in page_2] == [
        ("1726", Decimal("1350")),
        ("1726", Decimal("105")),
    ]
    assert all(c.spec["period"] == "2025-12-31" and c.matches is None for c in page_2)
