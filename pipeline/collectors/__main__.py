"""Command line: python -m collectors <command>."""

from __future__ import annotations

import argparse
import logging
import shutil
import sys
from datetime import date
from pathlib import Path

from collectors import analyze, build, explain, validate
from collectors import mapping as mapping_mod
from collectors.http import BlockedError, PoliteClient
from collectors.manifest import Manifest
from collectors.mapping import Mapping
from collectors.paths import DATA, MAPPING_FILE
from collectors.records import write_jsonl
from collectors.sources import egov, osm, siat

MAPPING_SOURCE = siat.BY_ID[561]


def cmd_fetch(_: argparse.Namespace) -> int:
    manifest = Manifest(DATA.raw)
    with PoliteClient() as client:
        try:
            siat.fetch(client, manifest)
        finally:
            manifest.save()
    return 0


def cmd_mapping(_: argparse.Namespace) -> int:
    manifest = Manifest(DATA.raw)
    entry = manifest.get(MAPPING_SOURCE.raw_path)
    content = (DATA.raw / entry.path).read_bytes()
    aliases = []
    if MAPPING_FILE.exists():
        aliases = mapping_mod.Mapping.load(MAPPING_FILE).raw.get("aliases") or []
    built = mapping_mod.build(siat.read_cells(content), entry, aliases)
    mapping_mod.write(MAPPING_FILE, built)
    print(f"{MAPPING_FILE.name}: {len(built['territories'])} territories from {entry.path}")
    return 0


def rebuild() -> int:
    """Records, clean tables, OSM assignment, report and analysis from the stored files."""
    manifest = Manifest(DATA.raw)
    mapping = Mapping.load(MAPPING_FILE)
    records = siat.collect(manifest, DATA.raw)
    write_jsonl(DATA.interim / "siat.jsonl", records)
    try:
        kindergartens = osm.collect(DATA.raw, manifest, mapping)
    except osm.AmbiguousPointError as exc:
        print(f"stopped: {exc}", file=sys.stderr)
        return 4
    egov_results = []
    if kindergartens is not None:
        try:
            egov_results = egov.collect(DATA.raw, manifest, kindergartens.districts)
        except osm.AmbiguousPointError as exc:
            print(f"stopped: {exc}", file=sys.stderr)
            return 4
    result = build.build(records, mapping, manifest, DATA.clean, kindergartens, egov_results)
    if kindergartens is not None:
        osm.write_matching(
            DATA.reports / "osm_tumanlar_moslik.csv", osm.matching_rows(kindergartens.districts, mapping)
        )
    report = validate.validate(
        records,
        result.rows,
        mapping,
        manifest,
        DATA.raw,
        kindergartens=kindergartens,
        egov_results=egov_results,
    )
    path = validate.write(report, DATA.reports)
    analyze.analyze(DATA.clean / "hududlar.csv", DATA.analysis, DATA.reports)
    print(
        f"Summary: {validate.summary(report)}; {len(records)} records; "
        f"report: {path.relative_to(DATA.root.parent)}"
    )
    return 0


def cmd_build(_: argparse.Namespace) -> int:
    return rebuild()


def cmd_run(_: argparse.Namespace) -> int:
    """Rebuild everything from scratch: download, mapping, records, clean tables, report."""
    for folder in (DATA.interim, DATA.clean, DATA.analysis, DATA.reports):
        if folder.exists():
            shutil.rmtree(folder)
    code = cmd_fetch(_)
    if code:
        return code
    cmd_mapping(_)
    return rebuild()


def cmd_analyze(_: argparse.Namespace) -> int:
    table, report = analyze.analyze(DATA.clean / "hududlar.csv", DATA.analysis, DATA.reports)
    root = DATA.root.parent
    print(f"{table.relative_to(root)}; {report.relative_to(root)}")
    return 0


def cmd_explain(args: argparse.Namespace) -> int:
    try:
        result = explain.explain(
            args.soato, args.ustun, DATA.interim, DATA.raw, Mapping.load(MAPPING_FILE)
        )
    except explain.ExplainError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(result.text)
    return 0 if result.found else 1


def cmd_register_manual(args: argparse.Namespace) -> int:
    path = Path(args.file).resolve()
    try:
        relative = path.relative_to(DATA.raw.resolve()).as_posix()
    except ValueError:
        print(f"{path} is not under {DATA.raw}", file=sys.stderr)
        return 2
    manifest = Manifest(DATA.raw)
    entry = manifest.register_manual(
        relative, args.url, date.fromisoformat(args.downloaded_on), args.note
    )
    manifest.save()
    print(f"{entry.path} sha256={entry.sha256} size={entry.size} manual")
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="python -m collectors")
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="download open source files into data/raw").set_defaults(
        func=cmd_fetch
    )
    commands.add_parser("mapping", help="regenerate mapping.yaml from the stored file").set_defaults(
        func=cmd_mapping
    )
    commands.add_parser("run", help="rebuild everything from scratch").set_defaults(func=cmd_run)
    commands.add_parser("build", help="records and data/clean tables from stored files").set_defaults(
        func=cmd_build
    )
    commands.add_parser(
        "analyze", help="0-2 to 3-5 ratio table and report from hududlar.csv"
    ).set_defaults(func=cmd_analyze)
    why = commands.add_parser("explain", help="show where a value of hududlar.csv comes from")
    why.add_argument("soato", help="SOATO code, for example 1726")
    why.add_argument("ustun", help="column of hududlar.csv, for example rasmiy_qamrov")
    why.set_defaults(func=cmd_explain)
    manual = commands.add_parser("register-manual", help="register a hand-downloaded file")
    manual.add_argument("file", help="path of the file under data/raw")
    manual.add_argument("--url", required=True, help="original URL of the file")
    manual.add_argument("--downloaded-on", required=True, help="download date, YYYY-MM-DD")
    manual.add_argument("--note", default="", help="free text, for example the data set ID")
    manual.set_defaults(func=cmd_register_manual)
    return root


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = parser().parse_args(argv)
    try:
        return args.func(args)
    except BlockedError as exc:
        print(f"stopped: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
