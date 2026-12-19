from __future__ import annotations

import pytest

from collectors import mapping
from collectors.manifest import Entry
from collectors.sources import siat
from tests.conftest import fixture_bytes

ENTRY = Entry("siat/sdmx_data_561.xlsx", "https://x/561.xlsx", "abc", 1, "2026-12-19", False)


def built() -> mapping.Mapping:
    cells = siat.read_cells(fixture_bytes("siat_561.xlsx"))
    aliases = [{"name": "Qoraqalpogʻiston Resp.", "soato": "1735", "source": "press release"}]
    return mapping.Mapping(mapping.build(cells, ENTRY, aliases))


def test_codes_and_levels_come_from_the_file() -> None:
    result = built()
    assert set(result.territories) == {"1700", "1735", "1735233", "1703", "1726"}
    assert result.territories["1700"].daraja == "respublika"
    assert [t.soato for t in result.regions()] == ["1735", "1703", "1726"]
    district = result.territories["1735233"]
    assert (district.daraja, district.parent) == ("tuman", "1735")
    assert [t.soato for t in result.table_order()] == ["1735", "1735233", "1703", "1726"]
    source = result.raw["territories"]["1703"]["source"]
    assert source == {
        "file": "siat/sdmx_data_561.xlsx",
        "sha256": "abc",
        "url": "https://x/561.xlsx",
        "sheet": "Ma'lumot",
        "row": 5,
    }


def test_resolves_latin_cyrillic_russian_and_alias_names() -> None:
    result = built()
    assert result.resolve("Andijon viloyati") == "1703"
    assert result.resolve("Andijon  VILOYATI") == "1703"
    assert result.resolve("Тошкент шаҳри") == "1726"
    assert result.resolve("город Ташкент") == "1726"
    assert result.resolve("Qoraqalpogʻiston Respublikasi") == "1735"
    assert result.resolve("Qoraqalpog'iston Resp.") == "1735"
    assert result.resolve("Atlantis") is None


def test_normalize_name_unifies_apostrophes() -> None:
    variants = ["Farg‘ona", "Fargʻona", "Farg’ona", "Farg`ona", "Farg'ona", "Farg՚ona"]
    assert len({mapping.normalize_name(v) for v in variants}) == 1


def cell(soato: str, row: int, name: str) -> siat.Cell:
    return siat.Cell(soato, {"uz": name}, 2026, 1, "Ma'lumot", row, f"V{row}")


def test_district_under_the_wrong_region_stops() -> None:
    cells = [cell("1735", 2, "A"), cell("1703201", 3, "B tumani")]
    with pytest.raises(mapping.MappingError):
        mapping.build(cells, ENTRY, [])


def test_unknown_code_length_stops() -> None:
    with pytest.raises(mapping.MappingError):
        mapping.build([cell("17", 2, "X")], ENTRY, [])


def test_shared_spelling_resolves_to_nothing() -> None:
    cells = [cell("1735", 2, "A"), cell("1735201", 3, "Same"), cell("1703", 4, "B"),
             cell("1703202", 5, "Same")]
    result = mapping.Mapping(mapping.build(cells, ENTRY, []))
    assert result.resolve("Same") is None
    assert result.resolve("A") == "1735"
