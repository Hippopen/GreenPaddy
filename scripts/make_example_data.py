"""Write small SYNTHETIC example files (EXAMPLE_*.csv) so you can test the
scripts before you have real results. The numbers are random and mean nothing.
Delete every EXAMPLE_* file and figure before you submit."""
from pathlib import Path

import numpy as np
import pandas as pd

RAW = Path(__file__).resolve().parents[1] / "results" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(42)
common = dict(git_commit="abc1234", run_date="2026-12-01", machine="laptop-8c")

rows = []
for seed in range(5):
    for fold in range(5):
        shared = rng.normal(0, 0.010)            # run-level noise shared by both methods
        for meth, mu in (("baseline", 0.80), ("ours", 0.815)):
            for met, off in (("pr_auc", 0.0), ("f1", -0.05)):
                rows.append(dict(scenario_id="EXAMPLE_T1-01", hypothesis="H1", method=meth,
                                 config_id="M2-frozen", seed=seed, fold=fold, metric=met,
                                 value=round(mu + off + shared + rng.normal(0, 0.006), 4),
                                 dataset="example", split="temporal", **common))
pd.DataFrame(rows).to_csv(RAW / "EXAMPLE_T1-01_runs.csv", index=False)

rows = []
for fn, base, per in (("recordEach", 21000, 110000), ("recordBatchRoot", 75000, 0)):
    for size in (1, 10, 100):
        for k in range(10):
            calls = size if fn == "recordEach" else 1
            gas = calls * (base + per) if fn == "recordEach" else base + 40 * size
            rows.append(dict(scenario_id="EXAMPLE_T5-01", contract="Registry", function=fn,
                             input_size=size, state="new", gas_used=int(gas + rng.integers(0, 300)),
                             estimated_gas=int(gas), network="anvil", **common))
pd.DataFrame(rows).to_csv(RAW / "EXAMPLE_T5-01_gas.csv", index=False)

rows = []
for fn in ("recordEach", "recordBatchRoot"):
    for w in ("09-11h", "20-22h"):
        for k in range(30):
            lat = rng.uniform(0, 12) + 1.5 + 12 * rng.binomial(2, 0.08)
            rows.append(dict(scenario_id="EXAMPLE_T5-02", function=fn, window=w,
                             tx_hash=f"0x{rng.integers(0, 2**63):016x}", latency_s=round(lat, 2),
                             network="sepolia", rpc="example-rpc", **common))
pd.DataFrame(rows).to_csv(RAW / "EXAMPLE_T5-02_latency.csv", index=False)
print("wrote EXAMPLE_T1-01_runs.csv, EXAMPLE_T5-01_gas.csv, EXAMPLE_T5-02_latency.csv")
