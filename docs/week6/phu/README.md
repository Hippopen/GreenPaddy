# Week 6 course paper — review revision, 12 December 2026

This is the 15-page LNCS revision assembled after the lecturer's three specialist feedback PDFs of 11 December. It is ready for Dat/team review, not a claim that `v2.0-final` has already been released.

- `main.tex`: compile from repository root; figure and bibliography paths are repository-relative.
- `main_overleaf.tex`: exact saved Overleaf `main.tex`; rename to `main.tex` in a standalone Overleaf project, with `references.bib` and the two `figures/Fig_paper_*.pdf` assets.
- `references.bib`: corrected World Bank forest ERPA, all-credit VCM price, Forster AR6 Chapter 7, official Glamsterdam testnet announcement, bootstrap reference.
- The checked PDF is delivered to Phu in chat; the Overleaf project below holds the live compiled copy.
- Current Overleaf: https://www.overleaf.com/project/6b13ba06b0e7561057969190 . Compiler pdfLaTeX; unchanged LNCS class/fonts/margins.

## Source snapshots and merge order

1. Dat E5/cost: main `df62a45977db2132c394500dcb901261e8877769`, merged PR #46; R66–R70, D29.
2. Nhi: PR #48 `0f8dd465b2790f5e9a02d228f94a4eac1c3dc97c`; D28, R56–R62, exact 220-value reproduction log and field bootstrap. Sufficient to integrate now. PR was still open when this paper was assembled: owner review/merge is required before tagging the final release.
3. Bao: PR #47 `d50a50b789ef0a65f036693b96bbfe83d9888030`; `docs/week6/bao/central_registry.tex`. Same-constraint design comparison, not a running PostgreSQL benchmark. The complete owner table remains in that PR; this PDF condenses it without changing the trust/cost conclusions. PR was still open at assembly.

This paper PR does not merge either owner PR or rewrite their work. Merge #47/#48 before the final tag so all paper result IDs resolve on main. D28/R56–R62 are intentionally not duplicated in this paper PR; D29/R66–R70 are retained from main; D30 and R71–R75 document Phu's assembly and derived context tables. Reserved R63–R65 stay free.

## Boundary of completion

Done in this revision: corrected prices/unit-price income, GWP 27/28 arithmetic, H1 sanity-check interpretation (11 supported), restrained I1 claim, Nhi E1/E2 outputs, Dat E5 and cost sensitivities, Bao registry comparison/admin attack, privacy alternatives, feedback-to-response-to-location table, one paragraph each for course DApp and latency. No contract/config/registered raw-result edit or experiment rerun.

Still SCFF27 work, explicitly scheduled in the response table: grouped and temporal training/test evaluation (bootstrap alone is not this), arrival-order registry, noisier honest-area/phantom-log generator variants, independent SAR proxy, MRV net/break-even analysis, a running central-registry baseline and formula-cap contract. G1 27/12/2026, G2 31/01/2027, G3 21/02/2027, G4 draft 01/03/2027.

Before release: Dat reviews/merges owner and paper PRs; each author reads their part 13/12 14:00–18:00, Loc supplies the demo; the leader creates `v2.0-final` at 20:00 and submits at 21:00. These are team actions, not automated by this revision.

The legacy `scripts/build_phu_paper.py` still produces Week 5 tables/scaffold. Its H1 interpretation and historical milestone text are corrected here; the authoritative Week 6 paper is this directory, not a regeneration of the old Week 5 draft.
