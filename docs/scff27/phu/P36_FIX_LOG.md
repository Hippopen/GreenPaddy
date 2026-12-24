# P-36 year and residue check: blocked pending approved source access

Owner: Huynh Le Duc Phu. Reviewer: Le Thien Dat. Status on 24 December 2026: **Blocked, 0/73 visually verified**. Original due date: 23 December 2026.

## What is ready

- `Data/real/vo2020/vo2020_p36_review_pending.csv`: all 73 measured rows from the pinned `paper/real-data` source (`e421e2ec9792a0df79679903a504fd72bc48336d`).
- Stable review key: `(source_table, source_row, season)`. Using only `(site, season)` would merge distinct repeated observations.
- North / Central / South are mapped to supplement Tables S4 / S5 / S6. The final year and residue cells remain blank.
- Rebuild command: `python scripts/paper/scff_p36_prepare.py`.

## Access blocker

The publisher supplement was unavailable for visual review.

An organization-approved copy of `climate-08-00074-s001.pdf` or approved access is needed for the visual check. The retained source manifest expects SHA-256 `a6c7d816a9cae4e5777d8a49574da9d92d5ac59e8650b22a5c7fc72e02eaa9c8` (535,732 bytes). If an approved copy differs, record its provenance and compare versions before annotating.

## Review protocol once access is available

1. Inspect every measured row in S4--S6 at readable scale; record the PDF page, literal season/year label and residue wording.
2. Match with site, season, region/zone, rate, duration and repeated source row. Do not infer chronological order from the HTML table order.
3. Fill `year`; normalize residues only to `removed`, `burnt`, `incorporated`, `compost`, retaining the literal wording in `source_label` or a note. Ambiguities stay unresolved.
4. Resolve repeated C12/C13/C14, S7/S8 and S10 rows explicitly. Preserve source evidence for every resolution.
5. Join annotations one-to-one onto the 73 original rows. **Do not use PR54's `--extra` to annotate them**: that option appends new observations and would duplicate the 73 records.
6. Dat reviews the fix log and wires the reviewed annotations into E1. The without-2018 and residues-removed-only sensitivities then need fresh outputs and manifest rows.

PR54 expands the original year-only wording to include residues. Its note that N2--N4 have 2018 seasons is owner-reported context, not a replacement for this visual verification. No year has been copied from that note into the checked field.

## Q2a dependency

Nhi currently uses `year_proxy`, the ordinal of repeated `(site, season)` observations, in the field-season key. It is not an observed year. The annotation sheet uses `(source_table, source_row, season)` to preserve record identity while the supplement is unavailable. Once all years are verified, hand off the annotations and source-page log so Nhi can rerun the 200-seed Q2a analysis. No proxy value is copied into the final year column.
