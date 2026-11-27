#!/usr/bin/env python3
"""W4-02 pilot: the Week 3 evaluation repeated with model seeds 1-5 on the same split.

The split stays fixed (seed 42, 3000/1000/1000), exactly as in Week 3. Only the
Isolation Forest random_state changes, and contamination is re-tuned on validation
for every seed with the same 6-value budget. The rule (claim_vs_formula > 1.5) and
the registry checks are deterministic, so their scores do not vary between seeds.

Outputs (docs/week4/):
  pilot_seeds.csv          one row per seed x detector x fraud type (P, R, F1, TP/positives)
  pilot_seeds_tuning.csv   validation F1 per seed x contamination, and per rule threshold
  pilot_seeds_summary.json mean and SD per metric, s_d of the paired F1 difference,
                           the run-count calculation, manual-review share and timings

    python scripts/pilot_seeds.py --data Data/data/field_reports.csv
"""
import argparse
import json
import math
import os
import platform
import sys
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import OneHotEncoder

sys.path.insert(0, os.path.dirname(__file__))
from evaluate_detectors import (  # noqa: E402  same features, budget and helpers as Week 3
    CATEGORICAL_FEATURES, CONTAMINATIONS, FRAUD_TYPES, NUMERIC_FEATURES, prf, registry_flags_full,
)

SPLIT_SEED = 42
MODEL_SEEDS = [1, 2, 3, 4, 5]
RULE_THRESHOLD = 1.5                       # fixed in Week 3
RULE_GRID = [1.1, 1.2, 1.3, 1.4, 1.5, 2.0]  # Section 1.4: same 6-value budget as contamination
FORBIDDEN = {"report_id", "coop_id", "field_id", "evidence_hash", "is_fraud", "fraud_type",
             "site", "lat", "lon", "year", "rain_source", "water_regime", "expected_per_ha", "claim_t"}
DELTA = 0.05                               # smallest F1 difference worth detecting
Z = 2.8                                    # z(0.975) + z(0.80) = 1.96 + 0.84


def split(df):
    idx = np.arange(len(df))
    tr, tmp = train_test_split(idx, test_size=0.4, stratify=df["is_fraud"], random_state=SPLIT_SEED)
    va, te = train_test_split(tmp, test_size=0.5, stratify=df.loc[tmp, "is_fraud"], random_state=SPLIT_SEED)
    return tr, va, te


def score_rows(seed, test_df, detectors):
    rows = []
    for ft in FRAUD_TYPES + ["All fraud"]:
        if ft == "All fraud":
            mask = np.ones(len(test_df), dtype=bool)
            y = test_df["is_fraud"].to_numpy()
        else:  # same as Week 3: this fraud type against honest reports
            mask = ((test_df["fraud_type"] == ft) | (test_df["is_fraud"] == 0)).to_numpy()
            y = (test_df.loc[mask, "fraud_type"] == ft).astype(int).to_numpy()
        for name, pred_all in detectors.items():
            pred = pred_all[mask]
            p, r, f = prf(y, pred)
            rows.append({"model_seed": seed, "detector": name, "fraud_type": ft,
                         "precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4),
                         "tp": int(((pred == 1) & (y == 1)).sum()), "n_positive": int(y.sum()),
                         "n_flagged": int(pred.sum())})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="Data/data/field_reports.csv")
    ap.add_argument("--out-dir", default="docs/week4")
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    t0 = time.perf_counter()
    df = pd.read_csv(args.data)
    tr, va, te = split(df)
    pre = ColumnTransformer(
        [("num", "passthrough", NUMERIC_FEATURES),
         ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL_FEATURES)],
        remainder="drop", verbose_feature_names_out=False)
    X_tr = pre.fit_transform(df.loc[tr])
    X_va, X_te = pre.transform(df.loc[va]), pre.transform(df.loc[te])
    feats = list(pre.get_feature_names_out())
    t_step2 = time.perf_counter() - t0

    # Step 2 correctness checks
    assert (len(tr), len(va), len(te)) == (3000, 1000, 1000)
    for part in (tr, va, te):
        assert abs(df.loc[part, "is_fraud"].mean() - 0.05) < 1e-9
    assert not FORBIDDEN.intersection(feats), FORBIDDEN.intersection(feats)
    assert len(feats) == 12  # 9 numeric + 3 season dummies

    y_va = df.loc[va, "is_fraud"].to_numpy()
    rule_full = (df["claim_vs_formula"] > RULE_THRESHOLD).to_numpy()
    reg_full = registry_flags_full(df)
    rule_te, reg_te = rule_full[te].astype(int), reg_full[te].astype(int)
    test_df = df.loc[te].reset_index(drop=True)

    tuning = [{"model_seed": "-", "method": "rule", "setting": th,
               **dict(zip(["precision", "recall", "f1"],
                          map(lambda v: round(v, 4), prf(y_va, (df.loc[va, "claim_vs_formula"] > th).astype(int)))))}
              for th in RULE_GRID]
    # Week 3 fixed the rule at 1.5 without tuning; the fair version picks it on validation too
    best_th = max((r for r in tuning), key=lambda r: (r["f1"], r["recall"], -r["setting"]))["setting"]
    rule_tuned_te = (df["claim_vs_formula"] > best_th).to_numpy()[te].astype(int)
    rows, runs = [], []
    for seed in MODEL_SEEDS:
        t1 = time.perf_counter()
        best = None
        for c in CONTAMINATIONS:
            m = IsolationForest(n_estimators=300, contamination=c, random_state=seed, n_jobs=-1).fit(X_tr)
            p, r, f = prf(y_va, (m.predict(X_va) == -1).astype(int))
            tuning.append({"model_seed": seed, "method": "isolation_forest", "setting": c,
                           "precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4)})
            if best is None or (f, r, -c) > (best[0], best[1], -best[2]):
                best = (f, r, c)
        model = IsolationForest(n_estimators=300, contamination=best[2], random_state=seed, n_jobs=-1).fit(X_tr)
        ai_te = (model.predict(X_te) == -1).astype(int)
        t_step3 = time.perf_counter() - t1
        combined = ai_te | rule_te | reg_te
        detectors = {
            "Isolation Forest": ai_te, "Rule": rule_te, "Registry checks": reg_te, "Combined": combined,
            # ablation (T2-01 pilot): drop one detector from the OR
            "Combined without IF": rule_te | reg_te,
            "Combined without rule": ai_te | reg_te,
            "Combined without registry": ai_te | rule_te,
            # fairness check: the rule threshold tuned on validation like the IF
            f"Rule (tuned {best_th})": rule_tuned_te,
            f"Combined (rule tuned {best_th})": ai_te | rule_tuned_te | reg_te,
        }
        rows += score_rows(seed, test_df, detectors)
        runs.append({"model_seed": seed, "best_contamination": best[2], "validation_f1": round(best[0], 4),
                     "manual_review_share": float(combined.mean()), "step3_seconds": round(t_step3, 2)})

    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(args.out_dir, "pilot_seeds.csv"), index=False)
    pd.DataFrame(tuning).to_csv(os.path.join(args.out_dir, "pilot_seeds_tuning.csv"), index=False)

    agg = (res.groupby(["detector", "fraud_type"], sort=False)[["precision", "recall", "f1", "tp"]]
              .agg(["mean", "std"]).round(4))
    agg.columns = [f"{a}_{b}" for a, b in agg.columns]
    allf = res[res.fraud_type == "All fraud"].pivot(index="model_seed", columns="detector", values="f1")
    diff = allf["Combined"] - allf["Rule"]
    s_d = float(diff.std(ddof=1))
    n_raw = (Z * s_d / DELTA) ** 2
    share = pd.Series([r["manual_review_share"] for r in runs])
    summary = {
        "pilot_run": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "setting": {"data": args.data.replace("\\", "/"), "split_seed": SPLIT_SEED, "model_seeds": MODEL_SEEDS,
                    "split": [len(tr), len(va), len(te)], "features": feats,
                    "contamination_grid": CONTAMINATIONS, "rule_threshold": RULE_THRESHOLD,
                    "rule_grid": RULE_GRID, "rule_threshold_tuned_on_validation": best_th,
                    "python": platform.python_version(), "scikit_learn": sklearn.__version__,
                    "numpy": np.__version__, "pandas": pd.__version__, "machine": platform.processor()},
        "runs": runs,
        "manual_review_share": {"mean": round(float(share.mean()), 4), "sd": round(float(share.std(ddof=1)), 4)},
        "combined_minus_rule_f1": {"per_seed": [round(float(v), 4) for v in diff],
                                   "mean": round(float(diff.mean()), 4), "s_d": round(s_d, 4)},
        "run_count": {"formula": "n = (2.8 * s_d / delta)^2", "delta": DELTA, "n_raw": round(n_raw, 3),
                      "n_rounded_up": math.ceil(n_raw), "n_used": max(5, math.ceil(n_raw) + 2)},
        "step2_seconds": round(t_step2, 3),
        "metrics": {f"{d} | {ft}": v for (d, ft), v in agg.to_dict("index").items()},
    }
    with open(os.path.join(args.out_dir, "pilot_seeds_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    show = agg.reset_index()
    show = show[show.detector.isin(["Isolation Forest", "Rule", "Registry checks", "Combined"])]
    print(show[["detector", "fraud_type", "recall_mean", "recall_std", "f1_mean", "f1_std"]].to_string(index=False))
    print("\nruns:", runs)
    print("combined - rule F1:", summary["combined_minus_rule_f1"])
    print("run count:", summary["run_count"], "| review share:", summary["manual_review_share"])
    print("step 2 seconds:", summary["step2_seconds"])


if __name__ == "__main__":
    main()
