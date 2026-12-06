# IS355 – Week 5 Results Kit

A starting point for the **results package** your group submits in Week 5
(see `IS355_Week5_Project_Requirements_VIE.docx`, Part 4). The goal: every
number, table and figure in your slides can be traced to a raw file and a
command, and can be reused unchanged in a paper later.

Copy these folders into your project repository (keep your own code where it is).

```
configs/                 one YAML per scenario (frozen at M2)
results/
  raw/                   output of experiment runs: CSV/JSONL, never edited by hand
  processed/             intermediate files produced by scripts
  tables/                Tab_<ScenarioID>_<content>.csv + .tex  (generated)
  figures/               Fig_<ScenarioID>_<content>.pdf + .png  (generated)
  logs/                  console logs, tx receipts, run metadata
  RESULTS_MANIFEST.csv   R-ID -> file -> source data -> command -> commit -> slide
  DEVIATIONS.md          changes from the registered Week 4 plan
scripts/
  paper_style.py         one figure style for all figures (column widths, fonts, colours)
  aggregate.py           raw -> tables: mean, SD, 95% CI, paired difference, Holm
  make_figures.py        raw -> figures: per-run dots, gas vs size, latency ECDF
  make_example_data.py   synthetic EXAMPLE_* data to test the scripts
Makefile                 `make results` regenerates all tables and figures
```

## Quick start

```bash
pip install -r requirements-results.txt
make example-data      # writes synthetic EXAMPLE_* files (random numbers, test only)
make results           # builds the example tables and figures
```

Then replace the `EXAMPLE_*` lines in the `Makefile` with your own scenarios and
**delete every `EXAMPLE_*` file** before you submit.

## Naming rules

| What | Pattern | Example |
|---|---|---|
| Raw runs | `<ScenarioID>_<content>.csv` | `T1-01_runs.csv`, `T5-02_latency.csv` |
| Table | `Tab_<ScenarioID>_<content>.csv/.tex` | `Tab_T1-01_paired_vs_baseline.csv` |
| Figure | `Fig_<ScenarioID>_<content>.pdf/.png` | `Fig_T5-01_gas_per_record.pdf` |
| Result ID | `R1, R2, …` in the manifest | shown on the slide next to the figure |
| Git tag | `v1.0-report` | commit hash written on the reproducibility slide |

Scenario IDs are the ones you registered in Week 4 (T1-01, T4-03, …).

## Raw file formats (long format: one row = one observation)

**Runs** (ML experiments, simulations, backtests)
`scenario_id, hypothesis, method, config_id, seed, fold, metric, value, dataset, split, git_commit, run_date, machine`

**Gas** (one row per call)
`scenario_id, contract, function, input_size, state, gas_used, estimated_gas, network, git_commit, run_date`
(`state` = `new` for a write to an empty slot, `overwrite` for an update)

**Latency** (one row per Sepolia transaction)
`scenario_id, function, window, tx_hash, latency_s, network, rpc, git_commit, run_date`
(add `sent_utc, receipt_utc, block_number, effective_gas_price_gwei` if you have them)

Add columns if you need them; do not remove these. Write every run, not only the
best one. Never paste private keys, mnemonics or `.env` files into `results/`.

## What the scripts report

* `aggregate.py runs`: per method and metric: n, mean, SD, 95% CI (t), min, max;
  per method vs baseline: mean paired difference on the same seed/fold, its 95% CI,
  paired t-test, Wilcoxon signed-rank, Holm-adjusted p, wins/losses.
  For repeated k-fold CV pass `--nb-ratio n_test/n_train` (Nadeau–Bengio correction).
* `aggregate.py gas`: mean/min/max gas per function × input size × state,
  difference vs your Week 4 estimate (%), gas per record, cost in ETH at a stated gas price.
* `aggregate.py latency`: median, p95, max per function × time window
  (warns when p95 rests on fewer than 100 transactions).

## Figure rules (built into `paper_style.py`)

* PDF (vector) for the paper, PNG 300 dpi for slides — same file name.
* Width 3.5 in (one column) or 7.16 in (two columns); text ≥ 7–8 pt at that size.
* Colour-blind-safe Okabe–Ito colours, each method also has its own marker / line
  style; a method keeps the same colour in every figure.
* Axis labels with units; error bars say whether they are SD or 95% CI and give n.
* No title inside the figure: the message goes in the slide headline and the caption.
