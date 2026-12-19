# Test fixtures

Small slices of the stored source files. Values are copied unchanged; only rows were dropped.

- `siat_561.xlsx`: from `data/raw/siat/sdmx_data_561.xlsx`
  (sha256 `679894c5f988f909760949ef3c7709c4988cba51251ac83c13aea1b770f15d67`). Header and source
  rows 2, 3, 16, 21, 210 (codes 1700, 1735, 1735233, 1703, 1726), full metadata sheet.
- `siat_1420.xlsx`: from `data/raw/siat/sdmx_data_1420.xlsx`
  (sha256 `291c19bb42cebff4a1970dae07290fda4c4a9454381e3d657abaeda2ef2b7fb7`). Header and source
  rows 2, 3, 4, 16 (codes 1700, 1735, 1703, 1726), full metadata sheet.
- `siat_1413.xlsx`: from `data/raw/siat/sdmx_data_1413.xlsx`
  (sha256 `0aa00587ab49ab42eef4bab97a80e9a455d91e0cd2f53616d28841ecd0d605e7`). Same rows as
  `siat_1420.xlsx`.
- `siat_767.xlsx`: from `data/raw/siat/sdmx_data_767.xlsx`
  (sha256 `21977529c0863951dc0975dd586ba46ce74a3fdfa93042d5f9160e697be597d8`). Header and source
  rows 2, 3, 4, 16 (codes 1700, 1735, 1703, 1726), full metadata sheet.

Row numbers inside a fixture differ from the source file because rows were dropped.
- `osm_bogchalar.json`: from `data/raw/manual/osm/bogchalar_raw.json`
  (sha256 `43bb0f1d0059180dc24d777a62e7c0cf8ba1d90fa819b2ba1c7fb8668cc85504`). The answer header
  and the first node, way and relation, unchanged.
- `osm_tumanlar.json`: from `data/raw/manual/osm/tumanlar_raw.json`
  (sha256 `b8dcbcfe42b40d032523e7a81ff651f4cc20f9be04aa564cdcb48dd46b8df161`). Relations 2447560
  (Bektemir), 5748378 (O'rtachirchiq, has an inner ring) and 2666276 (a street without an area),
  unchanged. OSM data (c) OpenStreetMap contributors, ODbL 1.0.
- `egov_0006.csv`: from `data/raw/manual/egov/1-017-0006.csv`
  (sha256 `5af9da94c28be866ea1ba86618b928f4d0c50380b17329e347a2c5a211cbfe72`). Header and the rows
  numbered 1 (columns swapped), 4 (broken latitude), 14 (0, 0) and 28 (correct), unchanged bytes.
- `egov_0007.csv`: from `data/raw/manual/egov/1-017-0007.csv`
  (sha256 `0ddae6985b60e35f02c0dfd2db70529708aad4d9065270812bb4bdad42acd950`). Header and the rows
  numbered 5 (swapped), 33 (0, 0) and 1899 (correct); rows of organizations with a legal entity ID,
  so no personal names or personal ID numbers are copied.
