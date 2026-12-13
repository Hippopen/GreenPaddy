# Regenerate every table and figure from results/raw/ with one command:  make results
# Replace the EXAMPLE_* lines with your own scenarios. Keep one line per output.
# GreenPaddy: the kit's EXAMPLE_* lines are commented out (example data deleted after the
# check on 05/12/2026). Owners add one line per output when the final raw files exist:
# ML T1/T2/T7 (Nhi, W5-29), gas (T5-01) and Sepolia latency (T5-02).
# Chain T1-03/04/05 (W5-21): raw files from scripts/run_t1_baselines.py (fresh Anvil).
# Gas T5-01..T5-07 (W5-27): raw file from scripts/run_t5_gas.py (fresh Anvil per scenario; default
# hardfork = registered, --hardfork amsterdam = addition, DEVIATIONS D23).
# Sepolia receipts of the W5-23 flow: python scripts/fetch_sepolia_receipts.py (read-only; not run by make).
# T5-L latency (W5-28): raw rows from scripts/latency_sepolia.py on Sepolia, one window at a time (D12).
# ML T1/T2/T7 + RQ1 (W5-29/30/31, Nhi): raw files from scripts/run_ml.py in the m2-freeze worktree;
# tables and figures from scripts/ml_results.py (one line per output).
# E5-lite factor mismatch and cost per tonne (exploratory, DEVIATIONS D29): raw file from
# python scripts/e5_lite.py run (regenerates the seed-42 data with swapped factors; not run by make).
# E1/E2 recall split and field bootstrap (exploratory, DEVIATIONS D28): per-report predictions from
# ../gp-freeze/.venv/Scripts/python scripts/ml_exploratory.py predictions --frozen ../gp-freeze (not run by make).
# On Windows without GNU make: mingw32-make results
PY ?= python

results: tables figures

tables:
	$(PY) scripts/aggregate.py attacks  results/raw/T1-03_attacks.csv
	$(PY) scripts/aggregate.py reuse    results/raw/T1-04_sequences.csv
	$(PY) scripts/aggregate.py gas_size results/raw/T1-05_gas.csv
	$(PY) scripts/aggregate.py t5_gas   results/raw/T5_gas.csv --gas-price-gwei 3 --sepolia-log results/logs/sepolia_flow_receipts.csv
	$(PY) scripts/aggregate.py t5_gas_main results/raw/T5_gas.csv --receipts results/logs/sepolia_flow_receipts.csv
	$(PY) scripts/aggregate.py latency results/raw/T5-L_latency.csv --expect-windows W1,W2
	$(PY) scripts/ml_results.py table  T1-01
	$(PY) scripts/ml_results.py table  T1-02
	$(PY) scripts/ml_results.py table  T2-01
	$(PY) scripts/ml_results.py table  T2-02
	$(PY) scripts/ml_results.py table  T7-01
	$(PY) scripts/ml_results.py table  T7-02
	$(PY) scripts/ml_results.py table  T7-03
	$(PY) scripts/ml_results.py table  RQ1
	$(PY) scripts/ml_results.py table  errors
	$(PY) scripts/e5_lite.py table
	$(PY) scripts/e5_lite.py cost
	$(PY) scripts/ml_exploratory.py split
	$(PY) scripts/ml_exploratory.py bootstrap
#	$(PY) scripts/aggregate.py runs    results/raw/EXAMPLE_T1-01_runs.csv --baseline baseline
#	$(PY) scripts/aggregate.py gas     results/raw/EXAMPLE_T5-01_gas.csv --gas-price-gwei 20
#	$(PY) scripts/aggregate.py latency results/raw/EXAMPLE_T5-02_latency.csv

figures:
	$(PY) scripts/make_figures.py gas_vs_size results/raw/T1-05_gas.csv
	$(PY) scripts/make_figures.py t5_gas results/raw/T5_gas.csv
	$(PY) scripts/make_figures.py latency results/raw/T5-L_latency.csv --expect-windows W1,W2
	$(PY) scripts/ml_results.py figure T1-01
	$(PY) scripts/ml_results.py figure T2-02
	$(PY) scripts/ml_results.py figure T7-02
	$(PY) scripts/make_figures.py paper_chain results/raw/T1-05_gas.csv results/raw/T5-L_latency.csv
	$(PY) scripts/make_figures.py paper_ml results/tables/Tab_T1-01_summary.csv
	$(PY) scripts/e5_lite.py figure
	$(PY) scripts/ml_exploratory.py figure
#	$(PY) scripts/make_figures.py runs    results/raw/EXAMPLE_T1-01_runs.csv --metric pr_auc --baseline baseline
#	$(PY) scripts/make_figures.py gas     results/raw/EXAMPLE_T5-01_gas.csv
#	$(PY) scripts/make_figures.py latency results/raw/EXAMPLE_T5-02_latency.csv

example-data:
	$(PY) scripts/make_example_data.py

.PHONY: results tables figures example-data
