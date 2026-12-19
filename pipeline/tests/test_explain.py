from __future__ import annotations

from pathlib import Path

import pytest

from collectors import __main__ as cli
from collectors import explain
from collectors.manifest import Manifest
from collectors.mapping import Mapping
from collectors.paths import DataDirs, MAPPING_FILE
from collectors.records import write_jsonl
from collectors.sources import siat
from tests.conftest import fixture_bytes


@pytest.fixture
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> DataDirs:
    """Records and manifest built from the fixtures, in a temporary data folder."""
    dirs = DataDirs(tmp_path)
    manifest = Manifest(dirs.raw)
    records = []
    for indicator_id in (561, 1413, 767):
        indicator = siat.BY_ID[indicator_id]
        name = f"siat_{indicator_id}.xlsx"
        entry = manifest.store(indicator.raw_path, fixture_bytes(name), indicator.url,
                               "2026-12-19T00:29:47+00:00")
        records.extend(siat.records(indicator, fixture_bytes(name), entry))
    manifest.save()
    write_jsonl(dirs.interim / explain.RECORDS_FILE, records)
    monkeypatch.setattr(cli, "DATA", dirs)
    return dirs


def run(data: DataDirs, soato: str, column: str) -> explain.Explanation:
    return explain.explain(soato, column, data.interim, data.raw, Mapping.load(MAPPING_FILE))


def test_value_is_traced_to_file_cell_and_download(data: DataDirs) -> None:
    result = run(data, "1726", "rasmiy_qamrov")
    assert result.found
    text = result.text
    assert "qiymat:      71.3" in text
    assert "sana:        2025-12-31" in text
    assert "S4, SIAT 767 (2.04.01.0028)" in text
    assert "https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_767.xlsx" in text
    assert "fayl:        data/raw/siat/sdmx_data_767.xlsx" in text
    assert "varaq \"Ma'lumot\", qator 5, katak S5" in text
    assert "2026-12-19T00:29:47+00:00 (avtomatik yuklangan" in text
    assert "sha256 manifest bilan mos" in text


def test_district_value(data: DataDirs) -> None:
    result = run(data, "1735233", "yosh_0_2")
    assert result.found
    assert "qiymat:      15111" in result.text
    assert "(tuman)" in result.text


def test_missing_source_points_to_the_report(data: DataDirs) -> None:
    result = run(data, "1735233", "orinlar")
    assert not result.found
    assert explain.NO_SOURCE in result.text


def test_changed_manifest_is_reported(data: DataDirs) -> None:
    manifest = Manifest(data.raw)
    manifest.store(siat.BY_ID[767].raw_path, b"other bytes", "u")
    manifest.save()
    assert "farq qiladi" in run(data, "1726", "rasmiy_qamrov").text


def test_unknown_inputs_are_refused(data: DataDirs) -> None:
    with pytest.raises(explain.ExplainError):
        run(data, "1726", "qamrov")
    with pytest.raises(explain.ExplainError):
        run(data, "9999", "orinlar")


def test_cli_exit_codes(data: DataDirs, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["explain", "1726", "rasmiy_qamrov"]) == 0
    assert "71.3" in capsys.readouterr().out
    assert cli.main(["explain", "1735233", "orinlar"]) == 1
    assert cli.main(["explain", "1726", "nope"]) == 2
