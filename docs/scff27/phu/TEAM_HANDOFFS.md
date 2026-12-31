# Current hand-offs after Git scan

24 December 2026; Phu's P-36 row and the Nhi row updated 31 December 2026.

| Member | Input / decision | Due | Consequence |
|---|---|---|---|
| Phu | Visually checked Vo year and residue annotations with row/source-page identity | P36 was due 23 Dec | 73/73 checked 29 Dec, ready for Dat's review; Dat's sensitivities and Nhi's true-year rerun remain pending |
| Loc | One row per project claim: project_id, registry, area_ha, claim_t, period_start, period_end, number of seasons, region/country | P24, 10 Jan | P20 project-level run cannot start without it; exact interface awaits anomalies.md section 8 |
| Loc | Q2a G1 design review: one type x level, phantom-AWD negative control, injected-set false alarms, IF feature restriction | Before 27 Dec | Nhi's D33/card decisions remain pending reviewer acceptance |
| Dat | E1 final factor sets, SF and claim formula | 26 Dec | Nhi imports E1 directly; any change requires rerun |
| Bao | Apply PR55 review: labelled annual/k-season mapping, placeholder guard and cap-boundary wording | Before final replay/cap paper use | Pilot gas is not the complete 154-row replay or final cap experiment |
| Nhi | nhi/p17-q2a-anomalies available on the remote (b47bca2, card approved by Loc 28/12) | Received | Code and card can be read from the branch |

## P20 receiving schema, for coordination only

`P20_project_claims_header.csv` contains a header and no fabricated project records. The proposed identifier for "number of seasons" is `n_seasons`; confirm that exact column name and the region/country convention against Nhi's unavailable card before use. Every claim needs a documented period and area source. Do not fill a missing area or season count from the placeholder replay mapping.

## ID allocation

- Dat: D31, R76--R80 and R86.
- Bao: D32, R81--R85.
- Nhi: D33, R87--R93 (per team update).
- Phu package: **D34 (budget approved by Dat 27/12), R94--R96**. Verify allocation again at merge time.
