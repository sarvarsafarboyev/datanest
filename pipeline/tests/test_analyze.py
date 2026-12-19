from __future__ import annotations

import csv
import hashlib
import shutil
from decimal import Decimal
from pathlib import Path

from collectors import analyze

ROOT = Path(__file__).resolve().parents[1]
HUDUDLAR = ROOT / "data" / "clean" / "hududlar.csv"


def ratio_row(soato: str, daraja: str, parent: str, a: int | None, b: int | None):
    return analyze.Ratio(soato, soato, daraja, parent, a, b, analyze.ratio(a, b))


def test_ratio_and_rounding() -> None:
    assert analyze.ratio(58563, 41910) == Decimal(58563) / Decimal(41910)
    assert analyze.rounded(analyze.ratio(58563, 41910), analyze.REPORT_PLACES) == Decimal("1.40")
    assert analyze.rounded(Decimal("0.845"), analyze.REPORT_PLACES) == Decimal("0.85")
    assert analyze.ratio(10, 0) is None
    assert analyze.ratio(None, 5) is None


def test_ranking_uses_districts_only() -> None:
    ratios = [
        ratio_row("1703", "viloyat", "", 300, 100),
        ratio_row("1703201", "tuman", "1703", 12, 10),
        ratio_row("1703202", "tuman", "1703", 15, 10),
        ratio_row("1703203", "tuman", "1703", None, 10),
    ]
    assert [r.soato for r in analyze.ranked_districts(ratios)] == ["1703202", "1703201"]


def test_checks_report_mismatch_and_wrong_highest_claim() -> None:
    ratios = [
        ratio_row("1703201", "tuman", "1703", 12, 10),
        ratio_row("1703202", "tuman", "1703", 15, 10),
    ]
    checks = (
        analyze.Check("1703201", "A", Decimal("1.20"), highest_district=True),
        analyze.Check("1703202", "B", Decimal("1.40")),
    )
    first, second = analyze.run_checks(ratios, checks)
    assert first.value_matches and first.is_highest is False
    assert not second.value_matches and second.computed == Decimal("1.50")
    text = analyze.render(ratios, [first, second], "hududlar.csv")
    assert "does not match: the highest is 1703202" in text


def test_analyze_leaves_hududlar_unchanged_and_recomputes_every_row(tmp_path: Path) -> None:
    source = tmp_path / "hududlar.csv"
    shutil.copy(HUDUDLAR, source)
    before = hashlib.sha256(source.read_bytes()).hexdigest()

    table, report = analyze.analyze(source, tmp_path / "analysis", tmp_path / "reports")
    assert table.parent.name == "analysis"

    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
    with source.open(encoding="utf-8", newline="") as fh:
        official = {r["soato"]: r for r in csv.DictReader(fh)}
    with table.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert tuple(rows[0]) == analyze.HEADER
    assert len(rows) == 220
    for row in rows:
        base = official[row["soato"]]
        assert (row["yosh_0_2"], row["yosh_3_5"]) == (base["yosh_0_2"], base["yosh_3_5"])
        expected = (Decimal(base["yosh_0_2"]) / Decimal(base["yosh_3_5"])).quantize(
            Decimal("0.0001")
        )
        assert Decimal(row["signal_3yil"]) == expected
    assert report.read_text(encoding="utf-8").startswith("# Ratio of children")
