"""data/clean tables from the records.

Values are copied from records as they are: a region's value comes from the region row of its
source file and is never summed from districts. A value missing from the sources stays an empty
cell. Derived figures (coverage, shortfall) are not part of these tables.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from collectors.manifest import Manifest
from collectors.mapping import Mapping
from collectors.records import Record, format_value
from collectors.sources import egov, osm, siat, stat_press

VALUE_COLUMNS = (
    "yosh_0_2",
    "yosh_3_5",
    "yosh_6_7",
    "orinlar",
    "tarbiyalanuvchilar",
    "rasmiy_qamrov",
)
HUDUDLAR_HEADER = ("soato", "ota_soato", "daraja", "nomi", *VALUE_COLUMNS, "manba")
# The first eight columns and their order are fixed: the team's code reads them by position.
BOGCHALAR_HEADER = (
    "id",
    "tuman_soato",
    "nomi",
    "turi",
    "orinlar",
    "lat",
    "lon",
    "manba",
    "koordinata_almashtirildi",
    "asl_turi",
)
MANBALAR_HEADER = ("kod", "ustun", "manba_nomi", "havola", "sana", "sha256")


@dataclass(frozen=True, slots=True)
class BuildResult:
    rows: list[dict[str, str]]
    sources: list[dict[str, str]]


def _write(path: Path, header: Iterable[str], rows: Iterable[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(header), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def territory_rows(records: list[Record], mapping: Mapping) -> list[dict[str, str]]:
    values = {(r.soato, r.ustun): r for r in records if r.value is not None}
    rows = []
    for territory in mapping.table_order():
        row = {
            "soato": territory.soato,
            "ota_soato": territory.parent or "",
            "daraja": territory.daraja,
            # Repeated spaces in source names ("Farg‘ona  viloyati") are collapsed; mapping.yaml
            # keeps the name exactly as the source file has it.
            "nomi": " ".join(territory.names.get("uz", "").split()),
        }
        codes = set()
        for column in VALUE_COLUMNS:
            record = values.get((territory.soato, column))
            row[column] = "" if record is None else format_value(record.value)
            if record is not None:
                codes.add(record.source)
        row["manba"] = ";".join(sorted(codes))
        rows.append(row)
    return rows


def source_rows(records: list[Record], manifest: Manifest) -> list[dict[str, str]]:
    seen: dict[tuple[str, str, str, str], dict[str, str]] = {}
    for record in records:
        indicator = siat.BY_ID[int(record.indicator.split()[0])]
        key = (record.source, record.ustun, record.period, record.sha256)
        seen.setdefault(
            key,
            {
                "kod": record.source,
                "ustun": record.ustun,
                "manba_nomi": f"SIAT {record.indicator}: {indicator.title}",
                "havola": record.url,
                "sana": record.period,
                "sha256": record.sha256,
            },
        )
    out = list(seen.values())
    table = stat_press.load_table()
    press = manifest.get(table["file"])
    out.append(
        {
            "kod": stat_press.SOURCE,
            "ustun": table["compares_with"],
            "manba_nomi": (
                "Statqo'm press-relizi \"Maktabgacha ta'lim\" "
                f"({table['published']}), {table['page']}-sahifa, ming kishi; tasdiqlovchi manba"
            ),
            "havola": press.url,
            "sana": table["period"],
            "sha256": press.sha256,
        }
    )
    return sorted(out, key=lambda r: (r["kod"], VALUE_COLUMNS.index(r["ustun"])))


def osm_source_rows(result: osm.Result) -> list[dict[str, str]]:
    date = result.timestamp[:10]
    return [
        {
            "kod": osm.SOURCE,
            "ustun": "bogchalar.csv: id, nomi, turi, lat, lon",
            "manba_nomi": (
                "OpenStreetMap amenity=kindergarten, Overpass query run by hand "
                f"(data as of {result.timestamp}); not official, locations only; "
                "(c) OpenStreetMap contributors, ODbL 1.0"
            ),
            "havola": osm.QUERY_URL,
            "sana": date,
            "sha256": result.points_sha256,
        },
        {
            "kod": osm.SOURCE,
            "ustun": "bogchalar.csv: tuman_soato",
            "manba_nomi": (
                "OpenStreetMap boundary=administrative admin_level=6 polygons, Overpass query "
                "run by hand; polygon names matched to mapping.yaml; "
                "(c) OpenStreetMap contributors, ODbL 1.0"
            ),
            "havola": osm.QUERY_URL,
            "sana": date,
            "sha256": result.boundaries_sha256,
        },
    ]


def egov_source_rows(results: list[egov.FileResult], manifest: Manifest) -> list[dict[str, str]]:
    out = []
    for result in results:
        dataset = result.dataset
        entry = manifest.get(dataset.raw_path)
        columns = "id, nomi, turi, lat, lon, asl_turi" if dataset.keep_name else "id, turi, lat, lon, asl_turi"
        out.append(
            {
                "kod": dataset.source,
                "ustun": f"bogchalar.csv: {columns}",
                "manba_nomi": (
                    f"{dataset.title}; CSV downloaded by hand on {entry.fetched_at}; "
                    "data year 2024; locations only, no places"
                ),
                "havola": entry.url,
                "sana": "2024",
                "sha256": entry.sha256,
            }
        )
    return out


def build(
    records: list[Record],
    mapping: Mapping,
    manifest: Manifest,
    clean_dir: Path,
    kindergartens: osm.Result | None = None,
    egov_results: list[egov.FileResult] | None = None,
) -> BuildResult:
    rows = territory_rows(records, mapping)
    sources = source_rows(records, manifest)
    if kindergartens is not None:
        sources += osm_source_rows(kindergartens)
    sources += egov_source_rows(egov_results or [], manifest)
    _write(clean_dir / "hududlar.csv", HUDUDLAR_HEADER, rows)
    _write(clean_dir / "manbalar.csv", MANBALAR_HEADER, sources)
    kindergarten_rows = (
        osm.rows(kindergartens.points, kindergartens.located) if kindergartens else []
    )
    for result in egov_results or []:
        kindergarten_rows += egov.rows(result)
    _write(clean_dir / "bogchalar.csv", BOGCHALAR_HEADER, kindergarten_rows)
    return BuildResult(rows=rows, sources=sources)
