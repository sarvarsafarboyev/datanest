# Data sources

Survey of the sources behind `data/clean/`. Checked on 2026-12-18 with the collectors'
User-Agent (`EhtiyojCollectors/0.1`), one request at a time, at least 2.5 seconds apart per host.
robots.txt is read first and evaluated with Protego; a host that answers 401, 403 or 429 stops the
run. Every file the collectors read is stored unchanged under `data/raw/` and listed in
`data/raw/manifest.json` with its URL, SHA-256, size and fetch time.

## Usage

- `python -m collectors run`: downloads the open files, regenerates `mapping.yaml`, writes
  `data/interim/siat.jsonl`, `data/clean/*.csv` and `data/reports/muammolar.md`.
- `python -m collectors explain <soato> <column>`: prints the value, its source, URL, file,
  sheet, row and cell, SHA-256 and download time, read from `data/interim/siat.jsonl` and the
  manifest. An empty cell is reported as having no source.
- `python -m collectors register-manual <file under data/raw> --url <original URL>
  --downloaded-on YYYY-MM-DD`: registers a file downloaded by hand.
- Dates in `manbalar.csv`: `YYYY-01-01` for values as of the start of a year, `YYYY-12-31` for
  values at the end of a year.

## Summary

- **S1, population by age** (api.siat.stat.uz, Statistics Agency): open XLSX files, downloaded
  automatically. Regions and districts.
- **S2, preschool places and pupils** (api.siat.stat.uz): open XLSX files, downloaded
  automatically. Region level only (`show_districts: false`).
- **S3, preschool press release** (stat.uz, published 2026-09-30): PDF, downloaded manually.
- **S4, official 3-6 preschool coverage** (api.siat.stat.uz): open XLSX file, downloaded
  automatically. Region level.
- **S5, kindergarten locations** (OpenStreetMap): Overpass query results saved by hand from
  overpass-turbo.eu; not official, locations only.
- **S6, district boundaries** (HDX): not surveyed yet.
- **egov_0006, egov_0007, preschool locations** (data.egov.uz): CSV files downloaded by hand;
  locations only, no places.

## api.siat.stat.uz (SIAT, Statistics Agency)

- Portal: https://siat.stat.uz ("Statistika axborot-tahlil tizimi"). The single-page app reads a
  public JSON API at https://api.siat.stat.uz.
- robots.txt (siat.stat.uz and api.siat.stat.uz): `User-agent: *` / `Allow: /`. No terms-of-use
  page was found on the portal.
- Endpoints used:
  - `GET /sdmx/{id}/`: indicator card (code, name, `updated_xlsx`, `show_districts`).
  - `GET /sdmx/{id}/metadata/`: methodology, source, notes, responsible department.
  - `GET /sdmx/{id}/table/`: JSON array, one object per territory with `code` (SOATO), names in
    uz/uzc/ru/en and `data: [{"<year>": value}, ...]`.
  - `GET /media/uploads/sdmx/sdmx_data_{id}.xlsx`: the same table as an XLSX file. stat.uz links
    these files from https://stat.uz/uz/rasmiy-statistika/bolalarga-oid-statistika.
- XLSX layout: sheet `Ma'lumot` has columns `Code`, `Klassifikator` (uz), `Klassifikator_ru`,
  `Klassifikator_en`, `Klassifikator_uzc` and one column per year; sheet `Metama'lumot` repeats
  the metadata. The collectors read the XLSX files; the JSON endpoints serve the same tables.
- Territory codes: every row carries its SOATO code (classifier "MHOBT"), for example `1700`
  Republic, `1735` Karakalpakstan, `1726` Tashkent city; 4 digits for a region, 7 for a
  district. `mapping.yaml` is generated from `sdmx_data_561.xlsx` and records the row of each code.

### Population by age (S1)

- Indicators (permanent population, total, at the start of the year):
  - `561`, code 2.01.02.0006: 0–2 years
  - `2838`, code 2.01.02.3410: 3–5 years
  - `589`, code 2.01.02.0008: 6–7 years
- Latest year: 2026 (as of 1 January). Rows: the Republic, 14 regions and 206 districts and
  cities of regional subordination (7-digit codes; 12 of them in Tashkent city). District rows
  follow their region row; `mapping.yaml` takes a district's parent from that order and checks it
  against the first four digits of the code. For 2026 the districts of every region sum exactly to
  the region row in all three age groups; region values are still taken from the region rows.
- Metadata note: 2010–2026 values were recalculated on the basis of the population census held as
  of 15 January 2026 (Presidential Decree PF-173 of 19 September 2025). Source: census results and
  administrative data of the Ministries of Justice and Internal Affairs.

### Preschool places and pupils (S2)

- Indicators (annual, at the end of the year):
  - `1420`, code 2.04.01.0011: places in preschool organizations, total
  - `1413`, code 2.04.01.0021: pupils in preschool organizations, total
- Primary source: administrative data of the Ministry of Preschool and School Education.
- Metadata note (`1420`): data up to 2023 were based on statistical reports and did not include
  family non-state preschool organizations set up under public-private partnership. The series
  is therefore not comparable across that break.
- District level: not published. The files hold the Republic and region rows only; in
  `hududlar.csv` these columns are empty for district rows.
- Known issue: for 2025 the `1420` (places) table holds exactly the `1413` (pupils) values in
  all 15 rows. The two tables differ in every row for 2010–2024. The press release (S3) confirms
  the pupils figures. See `data/reports/muammolar.md`.

### Official 3-6 coverage (S4)

- Indicator `767`, code 2.04.01.0028: share of children aged 3-6 attending preschool
  organizations, percent, at the end of the year. Latest year: 2025. Rows: the Republic and
  14 regions.
- Published as a percentage with one decimal; a whole value is stored as a number without
  decimals in the XLSX (74) and written as 74.0 in `hududlar.csv`.
- A population count for ages 3-6 is not published in SIAT (only 0-2, 3-5, 6-7 and wider
  groups); it is not derived from other age groups.

## stat.uz press release "Maktabgacha ta'lim" (S3)

- Files:
  - https://stat.uz/img/news/maktabgacha-talim-lotin-2025_p29489.pdf (Latin script)
  - https://stat.uz/img/news/maktabgacha-talim-kiril-2025_p57078.pdf (Cyrillic script)
- Published 2026-09-30, data at the end of 2025.
- Page 3 has a table "Maktabgacha ta'lim tashkilotlaridagi bolalar sonining hududlar kesimida
  taqsimlanishi" (children by region). Values are in thousands with one decimal.
- Places are not published in this release.
- Page 4 (footnote 1) gives the Republic's population aged 3-6 as of 2026-01-01 (3 423
  thousand); page 5 has 3-6 coverage by region for 2025. Both are listed in the validation
  report; the Republic coverage is compared with S4.
- robots.txt on stat.uz disallows only Joomla system folders (`/administrator/`, `/cache/`, ...).
  These files were downloaded manually through a browser.

## OpenStreetMap (S5)

- Code in `bogchalar.csv` (`manba`) and `manbalar.csv` (`kod`): `osm`.
- Not an official source. Used only for kindergarten locations (`bogchalar.csv`); OSM counts are
  never used as official figures. The official number of preschool organizations comes from
  the Statistics Agency (for Tashkent city: 1 350 at the end of 2025, press release page 2).
- License: Open Database License (ODbL) 1.0. Attribution: "© OpenStreetMap contributors".
  Published derived data must carry the same attribution and stay under ODbL.
- How the files were obtained: two Overpass queries were run by hand in the overpass-turbo.eu
  web interface on 2026-12-19 and the answers saved under `data/raw/manual/osm/`, together with
  the query texts (`sorov_1_bogchalar.txt`, `sorov_2_tumanlar.txt`), a README with SHA-256
  values and the converter used for the GeoJSON copies (`convert.js`). All eight files are
  registered in the manifest with the URL https://overpass-turbo.eu.
  - Kindergartens: `nwr["amenity"="kindergarten"](41.15,69.00,41.50,69.50); out center tags;`
    534 objects, OSM data as of 2026-12-19T05:06:51Z.
  - Districts: `rel["boundary"="administrative"]["admin_level"="6"](same bbox); out geom;`
    24 relations, one of them a street without an area.
- The collectors do not send requests to Overpass. The public instance (overpass-api.de)
  disallows `/api/` in robots.txt for automated clients, and Geofabrik's robots.txt disallows
  `*.osm.pbf` for all user agents except `pyosmium`.
- Processing (`collectors/sources/osm.py`):
  - point: a node's position, or the centre Overpass returned for a way or relation;
  - `id`: the OSM object, for example `way/32899147`;
  - `turi`: `davlat` or `xususiy` only from an explicit `operator:type` or `ownership` tag,
    otherwise `noma'lum` (no object in this query has such a tag);
  - `orinlar`: empty, OSM has no capacity tag on these objects;
  - `tuman_soato`: district polygons are assembled from the relation's member ways (outer and
    inner rings), and a point gets the code of the one polygon that contains it. Polygon names
    (`name`, `name:uz`, `name:ru`) are matched to `mapping.yaml`; the result is in
    `data/reports/osm_tumanlar_moslik.csv`. A polygon not in SIAT (Yangi Toshkent, two districts
    of Kazakhstan) gives no code; a point inside two polygons stops the run.
  - A test checks that the polygons assembled here and those in `tumanlar.geojson` place every
    point in the same polygon.

## data.egov.uz open data sets (egov_0006, egov_0007)

- Downloaded by hand from https://data.egov.uz on 2026-12-19 and stored under
  `data/raw/manual/egov/`; the manifest note of each file gives its data set ID. The data refer
  to 2024 (noted at download; the CSV files carry no date).
- `1-017-0006.csv` (egov_0006): state preschool organizations. Columns `№`, `ID`, `Nomi`, `Turi`,
  `Manzili`, `Kenglik`, `Uzunlik`, `Geopozitsiyasi`.
- `1-017-0007.csv` (egov_0007): non-state preschool organizations. Same columns without
  `Geopozitsiyasi`. Many rows are sole proprietors: `Nomi` holds a person's full name and `ID` a
  14-digit personal number. `bogchalar.csv` leaves `nomi` empty for these rows and its `id` is
  the file's row number (`egov_0007:<№>`), not `ID`.
- Positions: most rows have the longitude in `Kenglik` and the latitude in `Uzunlik`. A row with
  `Kenglik` in 37-46 and `Uzunlik` in 55-74 is kept; the reverse is swapped back and marked
  `koordinata_almashtirildi=ha`; any other position (0, empty, out of range) is dropped and
  counted in `muammolar.md`. Only points inside the OSM district polygons are added to
  `bogchalar.csv`, with the SOATO code of that polygon from `osm_tumanlar_moslik.csv`. The original
  `Turi` value is kept in `asl_turi`. Rows are not merged with OSM and not deduplicated.
- `1-017-0007.csv` is not in the repository (`.gitignore`), because of the personal names and
  ID numbers above. `data/raw/manifest.json` keeps its URL and SHA-256. To get it:
  1. Open https://data.egov.uz and find the data set with ID `1-017-0007` (non-state preschool
     organizations).
  2. Download it as CSV and save it unchanged as `data/raw/manual/egov/1-017-0007.csv`.
  3. Check the hash: `shasum -a 256 data/raw/manual/egov/1-017-0007.csv` must print
     `0ddae6985b60e35f02c0dfd2db70529708aad4d9065270812bb4bdad42acd950` (the value in the
     manifest; size 2621262 bytes). If it differs, the portal now serves another version: do not
     re-register it over the old entry, tell the team.
  4. Run `python -m collectors build`.

  Without the file, `build` skips it and `muammolar.md` says it is missing; the `egov_0007` rows
  then disappear from a rebuilt `bogchalar.csv`.
- Not used in the analysis, notes only:
  - `1-017-0008.xml`: contacts of the regional preschool and school education departments.
  - `1-017-0009.csv`: Republic level; state preschool construction and reconstruction projects
    for 2024 under PQ-404.
  - `1-017-0020.csv`: Republic level; preschool coverage by year, 2019 to the first quarter of
    2024.

## HDX district boundaries (S6)

Not surveyed yet. Only administrative boundaries will be taken; modelled population estimates
(for example Kontur) are not used.
