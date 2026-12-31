# P-36 year and residue check: visually verified (73/73)

Owner: Huynh Le Duc Phu. Reviewer: Le Thien Dat. Status on 29 December 2026: **Verified, 73/73 visually checked against Vo et al. (2020) Supplement Tables S4--S6 (pp. 4--6)** (66 exact matches; 7 paper-vs-supplement discrepancies recorded with both values preserved and no auto-correction).

## Source verification

- Supplement file inspected: `climate-08-00074-s001.pdf` (8 pages), provided by Le Thien Dat for P-36 review.
- File size: `535,732` bytes.
- SHA-256: `a6c7d816a9cae4e5777d8a49574da9d92d5ac59e8650b22a5c7fc72e02eaa9c8` (exact match to the expected source manifest hash).
- Inspected tables and pages: Table S4 (North, 20 rows, p. 4), Table S5 (Central, 29 rows, pp. 4--5; C1--C5 on p. 4, C6--C14 on p. 5), Table S6 (South, 24 rows, p. 6).
- Base inventory pinned to `paper/real-data` commit `e421e2ec9792a0df79679903a504fd72bc48336d` (`Data/real/vo2020/vo2020_p36_review_pending.csv`, stable key `(source_table, source_row, season)`).

## Summary of verified annotations (`Data/real/vo2020/vo2020_p36_review_pending.csv`)

- **Coverage**: 73/73 measured rows populated with `year`, `residue`, `supplement_page`, literal `source_label`, `review_status`, and `note`.
- **Regions**: North = 20, Central = 29, South = 24.
- **Years**: 2011 (3), 2012 (11), 2013 (7), 2014 (7), 2015 (2), 2016 (3), 2017 (1), 2018 (39).
- **Normalized residues**: `removed` (38), `nd` (11), `burnt` (10), `incorporated` (10), `compost` (4). Literal supplement wording (`Removed`, `Burnt`, `Incorpor.`, `Compost`, `n.d.`, `n.d`) is preserved in `source_label`.
- **11 `nd` residue rows**:
  - Table S5 (9 rows, literal `"n.d."`): `P36-024` (C3 `E_'18`, p. 4), `P36-026` (C4 `E_'18`, p. 4), `P36-027` (C4 `M_'18`, p. 4), `P36-028` (C5 `E_'14`, p. 4), `P36-029` (C6 `E_'14`, p. 5), `P36-030` (C7 `E_'14`, p. 5), `P36-031` (C8 `E_'14`, p. 5), `P36-032` (C9 `E_'18`, p. 5), `P36-033` (C9 `M_'18`, p. 5).
  - Table S6 (2 rows, literal `"n.d"`): `P36-056` (S4 `E_'18`, p. 6), `P36-057` (S4 `M_'18`, p. 6).

## Repeated-site row resolutions

All repeated `(site, season)` rows were matched one-to-one using `(source_table, source_row, season)` and verified against seasonal CH4 (`ch4_kg_ha_day * cultivation_days` vs. supplement `Seasonal CH4 emission rate`):

- **C12** (Table S5, p. 5): `P36-038` (row 12, M, 696.0) -> `M_'11` (696, `removed`); `P36-039` (row 13, E, 461.0) -> `E_'12` (461, `removed`); `P36-040` (row 13, M, 103.0) -> `M_'12` (103, `removed`).
- **C13** (Table S5, p. 5): `P36-041` (row 14, M, 224.0) -> `M_'11` (224, `removed`); `P36-042` (row 15, E, 304.0) -> `E_'12` (304, `removed`); `P36-043` (row 15, M, 83.0) -> `M_'12` (83, `removed`).
- **C14** (Table S5, p. 5): `P36-044`/`P36-045` (row 16, E/M, 510.9/1029.0) -> `E_'14`/`M_'14` (511/1029, `removed`); `P36-046`/`P36-047` (row 17, E/M, 485.0/343.0) -> `E_'15`/`M_'15` (485/343, `removed`); `P36-048`/`P36-049` (row 18, E/M, 502.0/560.0) -> `E_'16`/`M_'16` (502/560, `removed`).
- **S7** (Table S6, p. 6): `P36-063` (row 7, L, 31.0) -> `L_'12` (31, `incorporated`); `P36-064` (row 8, L, 130.0) -> `L_'13` (130, `incorporated`).
- **S8** (Table S6, p. 6): `P36-065` (row 9, E, 213.0) -> `E_'13` (213, `burnt`); `P36-066` (row 9, M, 422.0) -> `M_'12` (422, `incorporated`); `P36-067` (row 10, M, 408.0) -> `M_'13` (408, `burnt`).
- **S10** (Table S6, p. 6): `P36-070` (row 12, A, E, 167.0) -> `E_'16` (167, `burnt`); `P36-071` (row 13, F, E, 75.0) -> `E_'17` (75, `burnt`).

## Paper-vs-supplement discrepancies (7 rows; both recorded, not auto-corrected)

Per review instructions, wherever the main paper (Tables 1--3) and the supplement (Tables S4--S6) disagree on season label or seasonal CH4 total, **both values are recorded** and neither source is silently overwritten:

| review_id | Site | Paper (`source_table`, row, `season`) | Paper seasonal CH4 (`rate x days`) | Supplement (`table`, page, label, residue) | Supplement seasonal CH4 | Discrepancy type |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `P36-011` | N6 | Table 1, row 6, `E` | `2.245 x 125 = 280.6` | S4, p. 4, `E_'18`, `Incorpor.` (`incorporated`) | `274` | Seasonal CH4 differs (`280.6` vs. `274`) |
| `P36-013` | N7 | Table 1, row 7, `E` | `2.328 x 124 = 288.7` | S4, p. 4, `E_'18`, `Removed` (`removed`) | `291` | Seasonal CH4 differs (`288.7` vs. `291`) |
| `P36-015` | N8 | Table 1, row 8, `E` | `4.763 x 125 = 595.4` | S4, p. 4, `L_'18`, `Removed` (`removed`) | `595` | Season swapped (`E` in Table 1 vs. `L` in S4) |
| `P36-016` | N8 | Table 1, row 8, `L` | `2.824 x 110 = 310.6` | S4, p. 4, `E_'18`, `Removed` (`removed`) | `311` | Season swapped (`L` in Table 1 vs. `E` in S4) |
| `P36-062` | S6 | Table 3, row 6, `M` | `3.571 x 98 = 350.0` | S6, p. 6, `L_'12`, `Incorpor.` (`incorporated`) | `350` | Season differs (`M` in Table 3 vs. `L` in S6) |
| `P36-068` | S9 | Table 3, row 11, `E` | `2.65 x 95 = 251.8` | S6, p. 6, `E_'13`, `Incorpor.` (`incorporated`) | `265` | Seasonal CH4 differs (`251.8` vs. `265`) |
| `P36-069` | S9 | Table 3, row 11, `M` | `3.76 x 95 = 357.2` | S6, p. 6, `M_'12`, `Burnt` (`burnt`) | `376` | Seasonal CH4 differs (`357.2` vs. `376`) |

## Next-step handoff (E1 and Q2a)

1. Join annotations one-to-one onto the 73 original rows using `(source_table, source_row, season)`. **Do not use PR54's `--extra` to annotate them**: that option appends new observations and would duplicate the 73 records.
2. Dat reviews the 7 flagged discrepancies above and wires the reviewed annotations into E1 (without-2018 and residues-removed-only sensitivities).
3. Hand off the verified years and source-page log to Nhi so Q2a can replace `year_proxy` with observed years and rerun the 200-seed analysis.
