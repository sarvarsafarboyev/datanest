from __future__ import annotations

import pytest

from collectors.sources import egov, osm
from tests.conftest import fixture_bytes

STATE, NON_STATE = egov.DATASETS


@pytest.mark.parametrize(
    ("kenglik", "uzunlik", "expected"),
    [
        ("37.69328689575195", "66.77034759521484", ("ok", "37.69328689575195", "66.77034759521484")),
        ("71.5080642700195", "40.8443908691406", ("swapped", "40.8443908691406", "71.5080642700195")),
        ("46", "55", ("ok", "46", "55")),
        ("0", "0", ("dropped", "", "")),
        ("69291688", "41.28596496582031", ("dropped", "", "")),
        ("39.415618896484375", "39.415618896484375", ("dropped", "", "")),
        ("", "", ("dropped", "", "")),
        ("nan", "inf", ("dropped", "", "")),
    ],
)
def test_classify_keeps_swaps_or_drops(kenglik: str, uzunlik: str, expected: tuple) -> None:
    assert egov.classify(kenglik, uzunlik) == expected


def test_read_counts_and_keeps_source_text() -> None:
    result = egov.read(fixture_bytes("egov_0006.csv"), STATE)
    assert (result.total, result.ok, result.swapped, result.dropped) == (4, 1, 1, 2)
    first = result.points[0]
    assert first.id == "egov_0006:1" and first.swapped
    assert (first.lat_text, first.lon_text) == ("40.8443908691406", "71.5080642700195")
    assert first.name == "20" and first.asl_turi == "при МДО "


def test_non_state_names_are_not_copied() -> None:
    result = egov.read(fixture_bytes("egov_0007.csv"), NON_STATE)
    assert (result.total, result.ok, result.swapped, result.dropped) == (3, 1, 1, 1)
    assert all(p.name == "" for p in result.points)
    assert [p.asl_turi for p in result.points] == ["ГЧП", "ГЧП"]


def _square_around(lat: float, lon: float, soato: str | None) -> osm.District:
    ring = [(lon - 0.01, lat - 0.01), (lon + 0.01, lat - 0.01), (lon + 0.01, lat + 0.01),
            (lon - 0.01, lat + 0.01), (lon - 0.01, lat - 0.01)]
    return osm.District(f"relation/{soato}", "test", {}, [[ring]], soato=soato)


def test_rows_only_inside_polygons_with_new_columns_last() -> None:
    result = egov.read(fixture_bytes("egov_0006.csv"), STATE)
    result.located = osm.locate(result.points, [_square_around(40.8443908691406, 71.5080642700195, "1726283")])
    assert result.outside == 1
    (row,) = egov.rows(result)
    assert row == {
        "id": "egov_0006:1",
        "tuman_soato": "1726283",
        "nomi": "20",
        "turi": "davlat",
        "orinlar": "",
        "lat": "40.8443908691406",
        "lon": "71.5080642700195",
        "manba": "egov_0006",
        "koordinata_almashtirildi": "ha",
        "asl_turi": "при МДО ",
    }


def test_point_in_polygon_without_code_is_kept_with_empty_code() -> None:
    result = egov.read(fixture_bytes("egov_0007.csv"), NON_STATE)
    result.located = osm.locate(result.points, [_square_around(39.075538635253906, 66.85404968261719, None)])
    assert result.in_unmatched_polygon() == 1
    (row,) = egov.rows(result)
    assert row["tuman_soato"] == "" and row["nomi"] == "" and row["koordinata_almashtirildi"] == "yo'q"


def test_missing_file_is_skipped_and_named(tmp_path) -> None:
    from datetime import date

    from collectors.manifest import Manifest

    (tmp_path / "manual" / "egov").mkdir(parents=True)
    (tmp_path / STATE.raw_path).write_bytes(fixture_bytes("egov_0006.csv"))
    (tmp_path / NON_STATE.raw_path).write_bytes(fixture_bytes("egov_0007.csv"))
    manifest = Manifest(tmp_path)
    for d in egov.DATASETS:
        manifest.register_manual(d.raw_path, egov.URL, date(2026, 12, 19))
    (tmp_path / NON_STATE.raw_path).unlink()
    assert egov.missing(tmp_path, manifest) == [NON_STATE]
    assert [r.dataset for r in egov.collect(tmp_path, manifest, [])] == [STATE]
