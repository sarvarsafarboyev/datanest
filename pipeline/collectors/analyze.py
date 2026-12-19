"""Ratio of children aged 0-2 to children aged 3-5, read from hududlar.csv.

Both age groups are official 2026-01-01 counts of the same source (S1) and cover three birth
years each, so the ratio shows whether the cohort that will reach preschool age is larger (above
1) or smaller (below 1) than the one in it now. The ratio is a computed figure, so it is written
to data/analysis and never to data/clean, which holds official values only.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

RATIO_COLUMN = "signal_3yil"
HEADER = ("soato", "nomi", "yosh_0_2", "yosh_3_5", RATIO_COLUMN)
CSV_PLACES = Decimal("0.0001")
REPORT_PLACES = Decimal("0.01")
TASHKENT_CITY = "1726"
TASHKENT_DISTRICT = "1727265"


@dataclass(frozen=True, slots=True)
class Ratio:
    soato: str
    nomi: str
    daraja: str
    parent: str
    age_0_2: int | None
    age_3_5: int | None
    value: Decimal | None


@dataclass(frozen=True, slots=True)
class Check:
    """An expected rounded ratio, and optionally the claim that a district has the highest one."""

    soato: str
    label: str
    expected: Decimal
    highest_district: bool = False


CHECKS: tuple[Check, ...] = (
    Check("1726", "Toshkent shahri", Decimal("0.85")),
    Check("1726277", "Shayxontoxur tumani", Decimal("0.72")),
    Check("1726266", "Yunusobod tumani", Decimal("0.78")),
    Check("1726280", "Olmazor tumani", Decimal("0.97")),
    Check("1727265", "Toshkent tumani", Decimal("1.40"), highest_district=True),
)


def ratio(age_0_2: int | None, age_3_5: int | None) -> Decimal | None:
    if age_0_2 is None or not age_3_5:
        return None
    return Decimal(age_0_2) / Decimal(age_3_5)


def rounded(value: Decimal | None, places: Decimal) -> Decimal | None:
    return None if value is None else value.quantize(places, rounding=ROUND_HALF_UP)


def _int(text: str) -> int | None:
    return int(text) if text.strip() else None


def load(hududlar: Path) -> list[Ratio]:
    with hududlar.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    out = []
    for row in rows:
        a, b = _int(row["yosh_0_2"]), _int(row["yosh_3_5"])
        out.append(
            Ratio(row["soato"], row["nomi"], row["daraja"], row["ota_soato"], a, b, ratio(a, b))
        )
    return out


def write_table(ratios: list[Ratio], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(HEADER)
        for r in ratios:
            value = rounded(r.value, CSV_PLACES)
            writer.writerow(
                [
                    r.soato,
                    r.nomi,
                    "" if r.age_0_2 is None else r.age_0_2,
                    "" if r.age_3_5 is None else r.age_3_5,
                    "" if value is None else value,
                ]
            )


def ranked_districts(ratios: list[Ratio]) -> list[Ratio]:
    districts = [r for r in ratios if r.daraja == "tuman" and r.value is not None]
    return sorted(districts, key=lambda r: (-r.value, r.soato))


@dataclass(frozen=True, slots=True)
class CheckResult:
    check: Check
    computed: Decimal | None
    value_matches: bool
    is_highest: bool | None


def run_checks(ratios: list[Ratio], checks: tuple[Check, ...] = CHECKS) -> list[CheckResult]:
    by_code = {r.soato: r for r in ratios}
    ranked = ranked_districts(ratios)
    top = ranked[0].soato if ranked else None
    results = []
    for check in checks:
        found = by_code.get(check.soato)
        computed = rounded(found.value, REPORT_PLACES) if found else None
        results.append(
            CheckResult(
                check=check,
                computed=computed,
                value_matches=computed == check.expected,
                is_highest=(top == check.soato) if check.highest_district else None,
            )
        )
    return results


def _fmt(value: Decimal | None) -> str:
    return "" if value is None else str(rounded(value, REPORT_PLACES))


def _table(ratios: list[Ratio], numbered: bool = False) -> list[str]:
    columns = ["SOATO", "Name", "0-2", "3-5", "Ratio"]
    if numbered:
        columns.insert(0, "#")
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for i, r in enumerate(ratios, start=1):
        cells = [r.soato, r.nomi, str(r.age_0_2), str(r.age_3_5), _fmt(r.value)]
        if numbered:
            cells.insert(0, str(i))
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def render(ratios: list[Ratio], results: list[CheckResult], hududlar_name: str) -> str:
    ranked = ranked_districts(ratios)
    rank = {r.soato: i for i, r in enumerate(ranked, start=1)}
    by_code = {r.soato: r for r in ratios}
    tashkent = [r for r in ratios if r.parent == TASHKENT_CITY and r.daraja == "tuman"]
    tashkent.sort(key=lambda r: (-(r.value or Decimal(0)), r.soato))
    extra = [by_code[c] for c in (TASHKENT_CITY, TASHKENT_DISTRICT) if c in by_code]
    missing = [r for r in ratios if r.value is None]

    lines = [
        "# Ratio of children aged 0-2 to children aged 3-5",
        "",
        f"`{RATIO_COLUMN}` = `yosh_0_2` / `yosh_3_5`, both official counts as of 2026-01-01 "
        f"(source S1, SIAT 561 and 2838), read from `{hududlar_name}`. Above 1: the younger "
        "cohort is larger than the one now of preschool age. Shown rounded half up to two "
        f"decimals; `data/analysis/tahlil_tumanlar.csv` keeps four. {len(ranked)} districts and "
        f"{sum(r.daraja == 'viloyat' and r.value is not None for r in ratios)} regions have both "
        "counts.",
        "",
        "## Highest district in the Republic",
        "",
    ]
    if ranked:
        top = ranked[0]
        lines.append(f"{top.soato} {top.nomi}: {_fmt(top.value)} ({top.age_0_2} / {top.age_3_5}).")
    lines += ["", "## Top 10 districts", "", *_table(ranked[:10], numbered=True), ""]
    lines += [
        "## Tashkent city districts and Tashkent district",
        "",
        "The 12 districts of Tashkent city (1726), highest ratio first, then the city row and "
        "Tashkent district (1727265, Tashkent region) for comparison. Rank is among all "
        f"{len(ranked)} districts.",
        "",
        "| SOATO | Name | 0-2 | 3-5 | Ratio | Rank |",
        "|---|---|---|---|---|---|",
    ]
    for r in [*tashkent, *extra]:
        lines.append(
            f"| {r.soato} | {r.nomi} | {r.age_0_2} | {r.age_3_5} | {_fmt(r.value)} | "
            f"{rank.get(r.soato, '')} |"
        )
    lines += [
        "",
        "## Checked figures",
        "",
        "| SOATO | Name | Expected | Computed | Result |",
        "|---|---|---|---|---|",
    ]
    for res in results:
        verdict = "matches" if res.value_matches else "does not match"
        lines.append(
            f"| {res.check.soato} | {res.check.label} | {res.check.expected} | "
            f"{'' if res.computed is None else res.computed} | {verdict} |"
        )
        if res.is_highest is not None:
            top = ranked[0] if ranked else None
            claim = "matches" if res.is_highest else (
                f"does not match: the highest is {top.soato} {top.nomi} ({_fmt(top.value)})"
                if top else "does not match"
            )
            lines.append(
                f"| {res.check.soato} | {res.check.label}: highest district in the Republic | "
                f"rank 1 | rank {rank.get(res.check.soato, '')} | {claim} |"
            )
    if missing:
        lines += ["", "## Rows without a ratio", ""]
        lines += [f"- {r.soato} {r.nomi}: an age count is empty or zero" for r in missing]
    return "\n".join(lines) + "\n"


def analyze(hududlar: Path, analysis_dir: Path, reports_dir: Path) -> tuple[Path, Path]:
    ratios = load(hududlar)
    table = analysis_dir / "tahlil_tumanlar.csv"
    write_table(ratios, table)
    report = reports_dir / "tahlil.md"
    reports_dir.mkdir(parents=True, exist_ok=True)
    report.write_text(render(ratios, run_checks(ratios), hududlar.name), encoding="utf-8")
    return table, report
