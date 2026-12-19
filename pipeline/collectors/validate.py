"""Checks over the stored files, records and clean tables; findings go to data/reports/muammolar.md.

Every finding names the file, sheet and cell (or page) it is based on. Checks that need data not
collected yet are listed as not run, with the reason, instead of being skipped silently.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from collectors.build import VALUE_COLUMNS

DISTRICT_COLUMNS = ("yosh_0_2", "yosh_3_5", "yosh_6_7")
TASHKENT_CITY = "1726"
DISTRICT_UNPUBLISHED = tuple(c for c in VALUE_COLUMNS if c not in DISTRICT_COLUMNS)
from collectors.manifest import Manifest
from collectors.mapping import REPUBLIC_CODE, Mapping
from collectors.records import Record
from collectors.sources import egov, osm, siat, stat_press


@dataclass
class Report:
    sections: list[tuple[str, list[str]]] = field(default_factory=list)
    not_run: list[str] = field(default_factory=list)
    complete_regions: int = 0
    total_regions: int = 0
    complete_districts: int = 0
    total_districts: int = 0
    district_sums_matched: int = 0
    district_sums_total: int = 0
    # Empty cells in columns the sources publish for that level.
    empty_values: int = 0

    def add(self, title: str, lines: list[str]) -> None:
        self.sections.append((title, lines))


def where(record: Record) -> str:
    return f"`{record.file}` {record.sheet}!{record.cell}"


def check_values(records: Iterable[Record]) -> list[str]:
    """Empty, negative or non-numeric source values."""
    out = []
    for r in records:
        if r.value is None and r.raw in (None, ""):
            out.append(f"{r.soato} {r.name}, `{r.ustun}`: empty cell, {where(r)}")
        elif r.value is None:
            out.append(f"{r.soato} {r.name}, `{r.ustun}`: not a number ({r.raw!r}), {where(r)}")
        elif r.value < 0:
            out.append(f"{r.soato} {r.name}, `{r.ustun}`: negative value {r.value}, {where(r)}")
    return out


def check_codes(records: Iterable[Record], mapping: Mapping) -> list[str]:
    """Codes of the sources that mapping.yaml does not know, or knows by another name."""
    out = []
    seen = set()
    for r in records:
        if r.soato == REPUBLIC_CODE or (r.soato, r.file) in seen:
            continue
        seen.add((r.soato, r.file))
        territory = mapping.territories.get(r.soato)
        if territory is None:
            out.append(f"code {r.soato} ({r.name}) not in mapping.yaml, {where(r)}")
        elif mapping.resolve(r.name) != r.soato:
            out.append(f"name {r.name!r} of code {r.soato} not in mapping.yaml, {where(r)}")
    return out


def check_district_sums(
    rows: list[dict[str, str]], columns: Iterable[str]
) -> tuple[list[str], list[str]]:
    """Each region's published value against the sum of its districts' published values."""
    regions = {row["soato"]: row for row in rows if row["daraja"] == "viloyat"}
    districts: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        if row["daraja"] == "tuman":
            districts.setdefault(row["ota_soato"], []).append(row)
    matched, mismatched = [], []
    for column in columns:
        for code, region in regions.items():
            children = districts.get(code, [])
            if not children or region[column] == "":
                mismatched.append(f"{code} {region['nomi']}, `{column}`: no districts or no region value")
                continue
            empty = [c["soato"] for c in children if c[column] == ""]
            total = sum(int(c[column]) for c in children if c[column] != "")
            if empty or total != int(region[column]):
                mismatched.append(
                    f"{code} {region['nomi']}, `{column}`: region {region[column]}, sum of "
                    f"{len(children) - len(empty)} districts {total}, difference "
                    f"{total - int(region[column])}"
                    + (f"; districts without a value: {', '.join(empty)}" if empty else "")
                )
            else:
                matched.append(f"{code} `{column}`")
    return matched, mismatched


def check_osm(
    result: osm.Result, mapping: Mapping, table: dict
) -> tuple[list[str], list[str]]:
    """Points left without a district, by reason; OSM count in Tashkent city against the release."""
    unlinked = [
        f"{count} points: {reason}" for reason, count in sorted(result.unlinked().items())
    ]
    total = len(result.points)
    linked = total - sum(result.unlinked().values())
    facts = [
        f"{total} points in `{osm.POINTS_FILE}` (OSM data as of {result.timestamp}); "
        f"{linked} assigned to a district code, {total - linked} not.",
        "Polygon names are matched to SIAT codes in `data/reports/osm_tumanlar_moslik.csv`.",
    ]
    official = next(
        (r for r in table.get("references") or [] if r.get("id") == "tashkent_city_preschools"),
        None,
    )
    city = result.count_under(TASHKENT_CITY, mapping)
    if official:
        printed = stat_press.parse_printed(official["printed"])
        share = (Decimal(city) / printed * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        facts.append(
            f"Tashkent city (1726): {city} OSM points in its 12 districts against "
            f"{official['printed']} operating preschool organizations at the end of 2025 "
            f"(`{table['file']}` page {official['page']}); OSM holds {share}% of the official "
            "count. OSM is incomplete and is used for locations only, never as a count."
        )
    return unlinked, facts


def _share(part: int, whole: int | Decimal) -> str:
    if not whole:
        return "0.0"
    return str((Decimal(part) / Decimal(whole) * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def check_egov(
    results: list[egov.FileResult],
    kindergartens: osm.Result,
    mapping: Mapping,
    table: dict,
    absent: list[egov.Dataset] | None = None,
) -> list[str]:
    """Rows kept, swapped back, dropped and outside the study area, per data.egov.uz file."""
    lines = [
        "The data refer to 2024, as noted when the files were downloaded from data.egov.uz on "
        "2026-12-19; the CSV files carry no date. Positions are kept as published, swapped back "
        "when latitude and longitude are in each other's column, or dropped; nothing else is "
        "corrected. Only points inside the OSM district polygons (the study area) are added to "
        "`bogchalar.csv`; rows are not merged with OSM and not deduplicated."
    ]
    for dataset in egov.DATASETS:
        if dataset.not_committed:
            lines.append(f"`{dataset.raw_path}` ({dataset.source}) {dataset.not_committed}.")
    for dataset in absent or []:
        lines.append(
            f"`{dataset.raw_path}` ({dataset.source}) is registered but not on disk; its rows are "
            "missing from `bogchalar.csv` until it is downloaded."
        )
    for r in results:
        added = len(r.inside())
        lines.append(
            f"`{r.dataset.raw_path}` ({r.dataset.source}, {r.dataset.turi}): {r.total} rows; "
            f"correct {r.ok} ({_share(r.ok, r.total)}%); swapped back {r.swapped} "
            f"({_share(r.swapped, r.total)}%); dropped as 0, empty or out of range {r.dropped} "
            f"({_share(r.dropped, r.total)}%); outside the study area, not added {r.outside} "
            f"({_share(r.outside, r.total)}%); added {added} ({_share(added, r.total)}%), of "
            f"which {r.in_unmatched_polygon()} lie in a polygon without a SIAT code."
        )
    official = next(
        (x for x in table.get("references") or [] if x.get("id") == "tashkent_city_preschools"),
        None,
    )
    if official and results:
        counts = ", ".join(
            f"{r.dataset.source} {egov.count_under(r, TASHKENT_CITY, mapping)}" for r in results
        )
        lines.append(
            f"Tashkent city (1726), points in its 12 districts: {counts}, "
            f"OSM {kindergartens.count_under(TASHKENT_CITY, mapping)}; official "
            f"{official['printed']} operating preschool organizations at the end of 2025 "
            f"(`{table['file']}` page {official['page']}). The egov files are for 2024, so the "
            "periods differ."
        )
    return lines


def check_press_names(press_rows: list[stat_press.PressRow], table: dict) -> list[str]:
    return [
        f"press release name {row.name!r} (table row {row.table_row}) not in mapping.yaml, "
        f"`{table['file']}` page {table['page']}"
        for row in press_rows
        if row.soato is None
    ]


def check_exclusions(manifest: Manifest, raw_dir: Path) -> tuple[list[str], list[str]]:
    """Re-check each excluded year: is it still identical to its twin indicator in every row?"""
    evidence, stale = [], []
    for indicator_id, years in siat.EXCLUDED_YEARS.items():
        twin_id = siat.EXCLUSION_TWIN[indicator_id]
        a = siat.BY_ID[indicator_id]
        b = siat.BY_ID[twin_id]
        entry_a, entry_b = manifest.get(a.raw_path), manifest.get(b.raw_path)
        cells_a = {(c.soato, c.year): c for c in siat.read_cells((raw_dir / entry_a.path).read_bytes())}
        cells_b = {(c.soato, c.year): c for c in siat.read_cells((raw_dir / entry_b.path).read_bytes())}
        all_years = sorted({year for _, year in cells_a})
        for year, reason in years.items():
            codes = sorted(code for code, y in cells_a if y == year)
            equal = [
                code for code in codes
                if (code, year) in cells_b and cells_a[(code, year)].value == cells_b[(code, year)].value
            ]
            if len(equal) != len(codes):
                stale.append(
                    f"{a.id} {year} is excluded ({reason}), but only {len(equal)} of {len(codes)} "
                    f"rows equal {b.id}; the exclusion should be reviewed"
                )
                continue
            other_years = [
                y for y in all_years
                if y != year and all(
                    cells_a[(c, y)].value == cells_b[(c, y)].value for c in codes if (c, y) in cells_b
                )
            ]
            evidence.append(
                f"Indicator {a.id} ({a.code}, `{a.column}`) and {b.id} ({b.code}, `{b.column}`) "
                f"have the same {year} value in all {len(codes)} rows. In other years the two "
                f"series coincide in all rows: {', '.join(map(str, other_years)) or 'never'}."
            )
            evidence.append(f"Files: `{entry_a.path}` sha256 `{entry_a.sha256}`; "
                            f"`{entry_b.path}` sha256 `{entry_b.sha256}`.")
            for code in ("1703", "1726"):
                ca, cb = cells_a.get((code, year)), cells_b.get((code, year))
                if ca and cb:
                    prev_a = cells_a.get((code, year - 1))
                    prev_b = cells_b.get((code, year - 1))
                    evidence.append(
                        f"{code} {ca.names.get('uz', '')}: {a.id} {year - 1}={prev_a.value if prev_a else ''}, "
                        f"{year}={ca.value} (cell {ca.cell}); {b.id} {year - 1}="
                        f"{prev_b.value if prev_b else ''}, {year}={cb.value} (cell {cb.cell})"
                    )
            evidence.append(
                f"Decision: `{a.column}` uses {a.id} for the latest other year "
                f"({max(y for y in all_years if y != year)}); `{b.column}` keeps {b.id} {year}."
            )
    return evidence, stale


def check_press(
    comparisons: list[stat_press.Comparison], table: dict
) -> tuple[list[str], list[str]]:
    """SIAT values rounded to thousands against the press release table."""
    matches, mismatches = [], []
    for c in comparisons:
        place = f"`{table['file']}` page {table['page']}, table row {c.row.table_row}"
        if c.record is None:
            mismatches.append(f"{c.row.name}: printed {c.row.printed}, no SIAT value; {place}")
        elif not c.matches:
            mismatches.append(
                f"{c.row.name}: printed {c.row.printed} thousand; SIAT {c.record.value} "
                f"({where(c.record)}) rounds to {c.rounded}; {place}"
            )
        else:
            matches.append(c.row.name)
    return matches, mismatches


def validate(
    records: list[Record],
    rows: list[dict[str, str]],
    mapping: Mapping,
    manifest: Manifest,
    raw_dir: Path,
    kindergartens: osm.Result | None = None,
    egov_results: list[egov.FileResult] | None = None,
) -> Report:
    report = Report()

    changed = manifest.verify()
    if changed:
        report.add(
            "Stored files that no longer match the manifest",
            [f"`{path}`: file missing or SHA-256 differs" for path in changed],
        )

    report.add("Empty, negative or non-numeric values", check_values(records))

    table = stat_press.load_table()
    press_rows = stat_press.rows(table, mapping)
    report.add(
        "Territory names or codes not found in mapping.yaml",
        check_codes(records, mapping) + check_press_names(press_rows, table),
    )

    evidence, stale = check_exclusions(manifest, raw_dir)
    if stale:
        report.add("Excluded years to review", stale)
    report.add("Places and pupils: identical values for one year (SIAT)", evidence)

    matches, mismatches = check_press(
        stat_press.compare(press_rows, records, table["compares_with"]), table
    )
    report.add("Pupils: SIAT compared with the press release (S3)", mismatches)
    report.add(
        "Pupils: rows confirmed by the press release (S3)",
        [
            f"{len(matches)} of {len(press_rows)} rows match after rounding SIAT 1413 values to "
            f"thousands with one decimal (`{table['file']}`, page {table['page']}, "
            f"sha256 `{table['sha256']}`): {', '.join(matches)}"
        ]
        if matches
        else [],
    )

    figures, figure_mismatches = [], []
    for check in stat_press.check_references(table, records):
        spec = check.spec
        place = f"`{table['file']}` page {spec['page']}, {spec['where']}"
        line = f"{spec['label']}: {spec['printed']} ({spec['unit']}, {spec['period']}); {place}"
        if check.matches is None:
            figures.append(line + "; no matching column in hududlar.csv, kept for reference")
        elif check.matches:
            figures.append(
                line + f"; equals `{spec['compares_with']}` {check.record.value} ({where(check.record)})"
            )
        else:
            found = "no value" if check.record is None else f"{check.record.value} ({where(check.record)})"
            figure_mismatches.append(line + f"; `{spec['compares_with']}` has {found}")
    report.add("Republic figures: press release compared with SIAT", figure_mismatches)
    report.add("Republic figures from the press release (S3)", figures)

    matched, mismatched = check_district_sums(rows, DISTRICT_COLUMNS)
    report.add("Districts: sum of districts against the region value", mismatched)
    report.district_sums_matched = len(matched)
    report.district_sums_total = len(matched) + len(mismatched)
    report.add(
        "Districts: sums equal to the region value",
        [f"{len(matched)} of {len(matched) + len(mismatched)} region and column pairs "
         f"({', '.join(DISTRICT_COLUMNS)}); region values are taken from the region rows of the "
         "source files, not summed"] if matched else [],
    )
    report.add(
        "Districts: columns not published in open sources",
        [f"`{', '.join(DISTRICT_UNPUBLISHED)}`: not published by district in SIAT. The stored files "
         "for indicators 1420, 1413 and 767 hold the Republic and region rows only, and the 1420 and "
         "1413 indicator cards report `show_districts: false`. These cells stay empty in every "
         "district row."],
    )

    if kindergartens is None:
        report.not_run = [
            "OpenStreetMap kindergartens: the OSM files are not registered in the manifest.",
        ]
    else:
        unlinked, facts = check_osm(kindergartens, mapping, table)
        report.add("OpenStreetMap points without a district code", unlinked)
        report.add("OpenStreetMap kindergartens (S5, not official)", facts)
        absent = egov.missing(raw_dir, manifest)
        if egov_results or absent:
            report.add(
                "data.egov.uz preschool points (egov_0006, egov_0007)",
                check_egov(egov_results or [], kindergartens, mapping, table, absent),
            )

    regions = [row for row in rows if row["daraja"] == "viloyat"]
    districts = [row for row in rows if row["daraja"] == "tuman"]
    report.total_regions = len(regions)
    report.complete_regions = sum(1 for r in regions if all(r[c] != "" for c in VALUE_COLUMNS))
    report.total_districts = len(districts)
    report.complete_districts = sum(
        1 for r in districts if all(r[c] != "" for c in DISTRICT_COLUMNS)
    )
    expected_columns = {"viloyat": VALUE_COLUMNS, "tuman": DISTRICT_COLUMNS}
    empty_rows = []
    for row in rows:
        missing = [c for c in expected_columns[row["daraja"]] if row[c] == ""]
        report.empty_values += len(missing)
        if missing:
            empty_rows.append(f"{row['soato']} {row['nomi']}: {', '.join(missing)}")
    report.add("Empty cells in hududlar.csv (columns the sources publish)", empty_rows)
    return report


# Sections that record evidence rather than problems; they are not counted as findings.
INFORMATIONAL = {
    "Places and pupils: identical values for one year (SIAT)",
    "Pupils: rows confirmed by the press release (S3)",
    "Republic figures from the press release (S3)",
    "Districts: sums equal to the region value",
    "Districts: columns not published in open sources",
    "OpenStreetMap kindergartens (S5, not official)",
    "data.egov.uz preschool points (egov_0006, egov_0007)",
}


def summary(report: Report) -> str:
    return (
        f"Regions: {report.complete_regions} of {report.total_regions} complete; "
        f"districts: {report.complete_districts} of {report.total_districts} with all age groups; "
        f"district sums equal to region values: {report.district_sums_matched} of "
        f"{report.district_sums_total}; empty values: {report.empty_values}"
    )


def render(report: Report) -> str:
    lines = ["# Data checks", ""]
    lines.append(summary(report) + ".")
    for title, items in report.sections:
        lines += ["", f"## {title}", ""]
        if not items:
            lines.append("None." if title not in INFORMATIONAL else "No entries.")
        else:
            lines += [f"- {item}" for item in items]
    lines += ["", "## Checks not run", ""]
    lines += [f"- {item}" for item in report.not_run] or ["None."]
    return "\n".join(lines) + "\n"


def write(report: Report, reports_dir: Path) -> Path:
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / "muammolar.md"
    path.write_text(render(report), encoding="utf-8")
    return path
