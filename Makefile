# Regenerate every table and figure from results/raw/ with one command:  make results
# Replace the EXAMPLE_* lines with your own scenarios. Keep one line per output.
# GreenPaddy: the kit's EXAMPLE_* lines are commented out (example data deleted after the
# check on 05/12/2026). Owners add one line per output when the final raw files exist:
# ML T1/T2/T7 (Nhi, W5-29), gas (T5-01) and Sepolia latency (T5-02).
# On Windows without GNU make: mingw32-make results
PY ?= python

results: tables figures

tables:
	@echo "tables: no scenario lines yet"
#	$(PY) scripts/aggregate.py runs    results/raw/EXAMPLE_T1-01_runs.csv --baseline baseline
#	$(PY) scripts/aggregate.py gas     results/raw/EXAMPLE_T5-01_gas.csv --gas-price-gwei 20
#	$(PY) scripts/aggregate.py latency results/raw/EXAMPLE_T5-02_latency.csv

figures:
	@echo "figures: no scenario lines yet"
#	$(PY) scripts/make_figures.py runs    results/raw/EXAMPLE_T1-01_runs.csv --metric pr_auc --baseline baseline
#	$(PY) scripts/make_figures.py gas     results/raw/EXAMPLE_T5-01_gas.csv
#	$(PY) scripts/make_figures.py latency results/raw/EXAMPLE_T5-02_latency.csv

example-data:
	$(PY) scripts/make_example_data.py

.PHONY: results tables figures example-data
