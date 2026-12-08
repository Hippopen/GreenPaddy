# Week 5 notes (Nhi, Role 4) — branch `Nhi-week5`

Status on Sat 05/12/2026.

| Task | Status | Where |
|---|---|---|
| W5-02 Results Kit into repo | Done 05/12: kit from PR #12 unpacked; `make results` ran on the example data, then every `EXAMPLE_*` file was deleted | `Makefile`, `results/`, `scripts/aggregate.py`, `make_figures.py`, `paper_style.py`, `make_example_data.py`, `requirements-results.txt` |
| W5-08 Seven configs | Done, needs Lộc's review before Mon 07/12 12:00 | `configs/T1-01.yaml` … `T7-03.yaml` |
| W5-09 Run script | Done; dry run of T1-01 checked and deleted (pilot) | `scripts/run_ml.py` |
| W5-18 Dataset section | Draft ready to paste into Overleaf §4 | `docs/week5/nhi/dataset_section.tex` (refs in `docs/week5/nhi/nhi_refs.bib`) |
| W5-20 … W5-31 | Wait for tag `m2-freeze` (Mon 07/12, 12:00) | — |

## How to run (after `m2-freeze`)

```
python scripts/run_ml.py --config configs/T1-01.yaml --risk-out results/raw/risk_scores.csv
python scripts/run_ml.py --config configs/T1-02.yaml
python scripts/run_ml.py --config configs/T2-01.yaml
python scripts/run_ml.py --config configs/T2-02.yaml
python scripts/run_ml.py --config configs/T7-01.yaml
python scripts/run_ml.py --config configs/T7-02.yaml
python scripts/run_ml.py --config configs/T7-03.yaml
```

Each writes `results/raw/<ID>_runs.csv` in the kit's long format (13 kit columns, then
`fraud_type, detected, total, contamination, fraud_rate, run_type, status, seconds, data_sha256, note`).
`run_type` is `final` only when HEAD is the `m2-freeze` tag and the tree is clean; otherwise `pilot`.
Failed runs are written with `status = failed`. Save console output to `results/logs/<ID>.log`.

Datasets other than seed 42 / 5% are regenerated into `Data/data/generated/` (git-ignored,
deterministic; SHA-256 prefix in `data_sha256`). The generator got an optional `--rain-cache` flag and
no longer rewrites the cache when nothing was fetched; seed 42 output is still byte-identical
(SHA-256 0edf399b…).

## Checks done on 05/12 (pilot, not results)

- T1-01 dry run reproduces the Week 4 pilot per seed: combined F1 0.614 / 0.552 / 0.605 / 0.603 / 0.614,
  rule 0.262, recall 0.712, review 6.9%. Random reference PR-AUC = 0.05.
- All seven configs ran with one seed without errors; honest medians for data seeds 101–105:
  1.724 / 1.735 / 1.746 / 1.751 / 1.734 t/ha (as in Week 4).

## For DEVIATIONS.md once the kit is in

- T7-03: Vo et al. give no single-drainage factor, so the field-study set keeps the IPCC 0.71 for
  single-drainage reports (25% of honest reports). Registered card did not say.
- PR-AUC of OR-combinations uses a ranking score: reports flagged by any layer first, ordered by the
  mean of the scaled IF risk and claim_vs_formula. Registry PR-AUC uses its binary flag.
- T1-01 also reports `rule_tuned` / `combined_rule_tuned` (threshold chosen on validation), as the
  Week 4 card says; the registered comparison stays combined vs rule 1.5.
- Environment: this laptop has scikit-learn 1.6.1 / numpy 2.2.5 (not the pinned 1.9.1 / 2.5.5); the
  T1-01 numbers were identical. Final runs should use the pinned `.venv` (machine is recorded per row).

## Results Kit notes (W5-02)

- Unpacked the contents of `is355-week5-results/` into the repo root. Two exceptions: the kit's
  `README.md` went to `results/README_ResultsKit.md` (the repo README is kept), and the kit's
  `configs/T1-01.example.yaml` was not kept (our real `configs/T1-01.yaml` replaces it).
- The Makefile's `EXAMPLE_*` lines are commented out; `make results` runs and prints a placeholder
  until the scenario lines are added. Windows without GNU make: `mingw32-make results`.
- For W5-29: `aggregate.py runs` groups by method × metric over all rows, so the ML raw files must be
  filtered first (fraud_type = all, no random_reference / data rows; T2-02 per contamination) into
  `results/processed/`, then aggregated with `--baseline rule` (T1-01, T7) or `--baseline combined` (T2-01).

## Status on Tue 08/12/2026

| Task | Status | Where |
|---|---|---|
| W5-20 Final ML runs | Done 07/12 (PR #24): T1-01, T1-02, T2-01, T7-01, T7-02 from `m2-freeze` (499c8e6), pinned `.venv` | `results/raw/`, `results/logs/`, D13 |
| W5-30 T2-02, T7-03 | Done 08/12, same worktree and `.venv` | `results/raw/T2-02_runs.csv`, `T7-03_runs.csv` |
| W5-29 Tables, figures, error analysis | Done; `make results` rebuilds all ML outputs | `scripts/ml_results.py`, `results/tables/Tab_T*`, `results/figures/Fig_T1-01_*`, `Fig_T2-02_*`, `Fig_T7-02_*` |
| W5-31 RQ1 income | Done | `results/tables/Tab_T7-02_income.*` |
| ML .tex | Done | `docs/week5/nhi/results_ml.tex`, `discussion_ml_errors.tex`, `dataset_section.tex`, `nhi_refs.bib` |

Manifest rows R29-R50; deviations D25 (Wilson on distinct cases) and D26 (T7-01 at 10%: borderline).
IDs chosen to avoid Phu's open branch, which already uses D14-D21 and R7-R20.

Verdicts: H1, H1b, H2a, H2b, H2c, H2d supported; T2-01 and T2-02 registered criteria met;
T7-01 met on the mean but borderline at 10% (D26).

For Phu: `results_ml.tex` replaces the "pending" ML parts of Results; `discussion_ml_errors.tex` fills the
per-type error analysis in "Failure Analysis"; `dataset_section.tex` is the fuller dataset explanation the
lecturer asked for. Add `nhi_refs.bib` (worldbank2020, ecosystem2024) to the bibliography.
