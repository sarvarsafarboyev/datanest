# Data checks

Regions: 14 of 14 complete; districts: 206 of 206 with all age groups; district sums equal to region values: 42 of 42; empty values: 0.

## Empty, negative or non-numeric values

None.

## Territory names or codes not found in mapping.yaml

None.

## Places and pupils: identical values for one year (SIAT)

- Indicator 1420 (2.04.01.0011, `orinlar`) and 1413 (2.04.01.0021, `tarbiyalanuvchilar`) have the same 2025 value in all 15 rows. In other years the two series coincide in all rows: never.
- Files: `siat/sdmx_data_1420.xlsx` sha256 `291c19bb42cebff4a1970dae07290fda4c4a9454381e3d657abaeda2ef2b7fb7`; `siat/sdmx_data_1413.xlsx` sha256 `0aa00587ab49ab42eef4bab97a80e9a455d91e0cd2f53616d28841ecd0d605e7`.
- 1703 Andijon viloyati: 1420 2024=303822, 2025=263771 (cell U4); 1413 2024=246139, 2025=263771 (cell U4)
- 1726 Toshkent shahri: 1420 2024=194169, 2025=180394 (cell U16); 1413 2024=162083, 2025=180394 (cell U16)
- Decision: `orinlar` uses 1420 for the latest other year (2024); `tarbiyalanuvchilar` keeps 1413 2025.

## Pupils: SIAT compared with the press release (S3)

None.

## Pupils: rows confirmed by the press release (S3)

- 15 of 15 rows match after rounding SIAT 1413 values to thousands with one decimal (`manual/maktabgacha-talim-lotin-2025_p29489.pdf`, page 3, sha256 `ae889580ec1e1b1f25313f3327ab1049e23081ab3d705ee14e263575ebf1615d`): Oʻzbekiston Respublikasi, Qoraqalpogʻiston Resp., Andijon viloyati, Buxoro viloyati, Jizzax viloyati, Qashqadaryo viloyati, Navoiy viloyati, Namangan viloyati, Samarqand viloyati, Surxondaryo viloyati, Sirdaryo viloyati, Toshkent viloyati, Fargʻona viloyati, Xorazm viloyati, Toshkent shahri

## Republic figures: press release compared with SIAT

None.

## Republic figures from the press release (S3)

- 3-6 yoshli bolalar soni, 2026-yil 1-yanvar holatiga: 3 423 (thousand, 2026-01-01); `manual/maktabgacha-talim-lotin-2025_p29489.pdf` page 4, footnote 1 under the coverage chart; no matching column in hududlar.csv, kept for reference
- 3-6 yoshli bolalarning maktabgacha ta'lim bilan qamrab olinishi, 2025-yil yakuni: 74,0 (percent, 2025-12-31); `manual/maktabgacha-talim-lotin-2025_p29489.pdf` page 5, regional coverage table, row Oʻzbekiston Respublikasi, column Jami bolalar qamrovi; equals `rasmiy_qamrov` 74.0 (`siat/sdmx_data_767.xlsx` Ma'lumot!S2)
- Faoliyat yuritayotgan maktabgacha ta'lim tashkilotlari soni, Toshkent shahri, 2025-yil yakuni: 1 350 (organizations, 2025-12-31); `manual/maktabgacha-talim-lotin-2025_p29489.pdf` page 2, regional table of operating preschool organizations, row Toshkent shahri, column jami; no matching column in hududlar.csv, kept for reference
- Shundan, oilaviy nodavlat maktabgacha ta'lim tashkilotlari soni, Toshkent shahri, 2025-yil yakuni: 105 (organizations, 2025-12-31); `manual/maktabgacha-talim-lotin-2025_p29489.pdf` page 2, regional table of operating preschool organizations, row Toshkent shahri, column oilaviy nodavlat, jami; no matching column in hududlar.csv, kept for reference

## Districts: sum of districts against the region value

None.

## Districts: sums equal to the region value

- 42 of 42 region and column pairs (yosh_0_2, yosh_3_5, yosh_6_7); region values are taken from the region rows of the source files, not summed

## Districts: columns not published in open sources

- `orinlar, tarbiyalanuvchilar, rasmiy_qamrov`: not published by district in SIAT. The stored files for indicators 1420, 1413 and 767 hold the Republic and region rows only, and the 1420 and 1413 indicator cards report `show_districts: false`. These cells stay empty in every district row.

## OpenStreetMap points without a district code

- 2 points: in polygon relation/17389398 'Yangi Toshkent Tumani', which is not in SIAT
- 36 points: in polygon relation/5497131 'Сарыағаш ауданы', which is not in SIAT

## OpenStreetMap kindergartens (S5, not official)

- 534 points in `manual/osm/bogchalar_raw.json` (OSM data as of 2026-12-19T05:06:51Z); 496 assigned to a district code, 38 not.
- Polygon names are matched to SIAT codes in `data/reports/osm_tumanlar_moslik.csv`.
- Tashkent city (1726): 483 OSM points in its 12 districts against 1 350 operating preschool organizations at the end of 2025 (`manual/maktabgacha-talim-lotin-2025_p29489.pdf` page 2); OSM holds 35.8% of the official count. OSM is incomplete and is used for locations only, never as a count.

## data.egov.uz preschool points (egov_0006, egov_0007)

- The data refer to 2024, as noted when the files were downloaded from data.egov.uz on 2026-12-19; the CSV files carry no date. Positions are kept as published, swapped back when latitude and longitude are in each other's column, or dropped; nothing else is corrected. Only points inside the OSM district polygons (the study area) are added to `bogchalar.csv`; rows are not merged with OSM and not deduplicated.
- `manual/egov/1-017-0007.csv` (egov_0007) holds 14-digit IDs that look like personal identification numbers and full names of sole proprietors (YaTT); the file is not committed to the repository (.gitignore). The manifest keeps its URL and SHA-256; see SOURCES.md for how to download it.
- `manual/egov/1-017-0006.csv` (egov_0006, davlat): 6780 rows; correct 443 (6.5%); swapped back 5905 (87.1%); dropped as 0, empty or out of range 432 (6.4%); outside the study area, not added 5681 (83.8%); added 667 (9.8%), of which 9 lie in a polygon without a SIAT code.
- `manual/egov/1-017-0007.csv` (egov_0007, nodavlat): 27162 rows; correct 317 (1.2%); swapped back 20409 (75.1%); dropped as 0, empty or out of range 6436 (23.7%); outside the study area, not added 20314 (74.8%); added 412 (1.5%), of which 25 lie in a polygon without a SIAT code.
- Tashkent city (1726), points in its 12 districts: egov_0006 476, egov_0007 92, OSM 483; official 1 350 operating preschool organizations at the end of 2025 (`manual/maktabgacha-talim-lotin-2025_p29489.pdf` page 2). The egov files are for 2024, so the periods differ.

## Empty cells in hududlar.csv (columns the sources publish)

None.

## Checks not run

None.
