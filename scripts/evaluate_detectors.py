#!/usr/bin/env python3
"""GreenPaddy Week 3: 60/20/20 split, Isolation Forest tuning, per-fraud evaluation."""

import argparse
import json
import os

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest
from sklearn.metrics import precision_recall_fscore_support
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import OneHotEncoder

NUMERIC_FEATURES = [
    "reported_area_ha",
    "area_ratio",
    "days",
    "drain_events",
    "season_rain_mm",
    "log_entries",
    "logs_per_day",
    "claim_per_ha",
    "claim_vs_formula",
]
CATEGORICAL_FEATURES = ["season"]
CONTAMINATIONS = [0.01, 0.02, 0.03, 0.05, 0.08, 0.10]
FRAUD_TYPES = [
    "inflated_claim",
    "phantom_awd",
    "duplicate_evidence",
    "inflated_area",
    "slight_inflation",
    "duplicate_field",
]


def prf(y_true, y_pred):
    p, r, f, _ = precision_recall_fscore_support(
        y_true, y_pred, average="binary", zero_division=0
    )
    return float(p), float(r), float(f)


def registry_flags_full(df):
    duplicate_evidence = df["evidence_hash"].duplicated(keep=False)
    duplicate_field = df.duplicated(["field_id", "season", "year"], keep=False)
    inflated_area = df["reported_area_ha"] > df["registered_area_ha"] + 1e-9
    return (duplicate_evidence | duplicate_field | inflated_area).to_numpy(dtype=bool)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="Data/field_reports.csv")
    ap.add_argument("--out-dir", default="docs/week3")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--risk-out", default="",
                    help="optional CSV with risk score and flags for every report (what the verifier sees)")
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    df = pd.read_csv(args.data)
    idx = np.arange(len(df))
    train_idx, temp_idx = train_test_split(
        idx,
        test_size=0.4,
        stratify=df["is_fraud"],
        random_state=args.seed,
    )
    val_idx, test_idx = train_test_split(
        temp_idx,
        test_size=0.5,
        stratify=df.loc[temp_idx, "is_fraud"],
        random_state=args.seed,
    )

    split = pd.Series(index=df.index, dtype="object")
    split.loc[train_idx] = "train"
    split.loc[val_idx] = "validation"
    split.loc[test_idx] = "test"
    split_df = df[["report_id", "is_fraud", "fraud_type"]].copy()
    split_df["split"] = split
    split_df.to_csv(os.path.join(args.out_dir, "split_assignments.csv"), index=False)

    pre = ColumnTransformer(
        [
            ("num", "passthrough", NUMERIC_FEATURES),
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL_FEATURES),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
    )
    X_train = pre.fit_transform(df.loc[train_idx])
    X_val = pre.transform(df.loc[val_idx])
    X_test = pre.transform(df.loc[test_idx])
    y_val = df.loc[val_idx, "is_fraud"].to_numpy()
    y_test = df.loc[test_idx, "is_fraud"].to_numpy()

    tuning_rows = []
    best = None
    for c in CONTAMINATIONS:
        model = IsolationForest(
            n_estimators=300,
            contamination=c,
            random_state=args.seed,
            n_jobs=-1,
        )
        model.fit(X_train)  # unsupervised: no labels used here
        pred = (model.predict(X_val) == -1).astype(int)
        p, r, f = prf(y_val, pred)
        row = {"contamination": c, "precision": p, "recall": r, "f1": f}
        tuning_rows.append(row)
        if best is None or (f, r, -c) > (best["f1"], best["recall"], -best["contamination"]):
            best = row

    pd.DataFrame(tuning_rows).to_csv(
        os.path.join(args.out_dir, "contamination_tuning.csv"), index=False
    )

    best_c = best["contamination"]
    final_model = IsolationForest(
        n_estimators=300,
        contamination=best_c,
        random_state=args.seed,
        n_jobs=-1,
    ).fit(X_train)
    ai_test = (final_model.predict(X_test) == -1).astype(int)

    # Deterministic detectors. Registry checks use the full report registry so a duplicate
    # can be detected even if the counterpart falls outside the held-out test sample.
    rule_full = (df["claim_vs_formula"] > 1.5).to_numpy(dtype=bool)
    registry_full = registry_flags_full(df)
    test_pos = {int(v): i for i, v in enumerate(test_idx)}
    rule_test = rule_full[test_idx].astype(int)
    registry_test = registry_full[test_idx].astype(int)
    combined_test = ((ai_test == 1) | (rule_test == 1) | (registry_test == 1)).astype(int)

    if args.risk_out:
        # Columns follow docs/interfaces.md section 5 (read by the verifier screen), then two extras.
        # risk_score = -score_samples: higher is more unusual; flag_ai is risk_score > -offset_
        # (same as predict == -1).
        X_all = pre.transform(df)
        flag_ai = (final_model.predict(X_all) == -1).astype(int)
        flag_rule, flag_registry = rule_full.astype(int), registry_full.astype(int)
        risk_df = pd.DataFrame({
            "report_id": df["report_id"],
            "risk_score": (-final_model.score_samples(X_all)).round(4),
            "flag": flag_ai | flag_rule | flag_registry,
            "flag_rule": flag_rule, "flag_registry": flag_registry, "flag_ai": flag_ai,
            "split": split, "risk_threshold": round(float(-final_model.offset_), 4),
        })
        os.makedirs(os.path.dirname(args.risk_out) or ".", exist_ok=True)
        risk_df.to_csv(args.risk_out, index=False)

    detectors = {
        "Isolation Forest": ai_test,
        "Rule": rule_test,
        "Registry checks": registry_test,
        "Combined": combined_test,
    }

    test_df = df.loc[test_idx].copy().reset_index(drop=True)
    results = []
    for fraud_type in FRAUD_TYPES + ["All fraud"]:
        if fraud_type == "All fraud":
            mask = np.ones(len(test_df), dtype=bool)
            y = test_df["is_fraud"].to_numpy()
        else:
            # Type-specific evaluation compares this fraud type against honest reports.
            mask = ((test_df["fraud_type"] == fraud_type) | (test_df["is_fraud"] == 0)).to_numpy()
            y = (test_df.loc[mask, "fraud_type"] == fraud_type).astype(int).to_numpy()
        for name, pred_all in detectors.items():
            pred = pred_all[mask]
            p, r, f = prf(y, pred)
            results.append(
                {
                    "fraud_type": fraud_type,
                    "detector": name,
                    "precision": p,
                    "recall": r,
                    "f1": f,
                    "n_eval": int(mask.sum()),
                    "n_positive": int(y.sum()),
                }
            )

    results_df = pd.DataFrame(results)
    results_df.to_csv(os.path.join(args.out_dir, "detection_results_long.csv"), index=False)

    # Compact table exactly matching the requested report layout.
    compact = []
    for fraud_type in FRAUD_TYPES + ["All fraud"]:
        row = {"Fraud type": fraud_type}
        sub = results_df[results_df.fraud_type == fraud_type]
        for detector in detectors:
            r = sub[sub.detector == detector].iloc[0]
            row[detector] = f"{r.precision:.2f} / {r.recall:.2f} / {r.f1:.2f}"
        compact.append(row)
    compact_df = pd.DataFrame(compact)
    compact_df.to_csv(os.path.join(args.out_dir, "detection_results_table.csv"), index=False)

    manual_share = float(combined_test.mean())
    meta = {
        "seed": args.seed,
        "split": {"train": len(train_idx), "validation": len(val_idx), "test": len(test_idx)},
        "train_fraud_rate": float(df.loc[train_idx, "is_fraud"].mean()),
        "validation_fraud_rate": float(df.loc[val_idx, "is_fraud"].mean()),
        "test_fraud_rate": float(df.loc[test_idx, "is_fraud"].mean()),
        "numeric_features": NUMERIC_FEATURES,
        "categorical_features": CATEGORICAL_FEATURES,
        "best_contamination": best_c,
        "validation_best_f1": best["f1"],
        "manual_review_share": manual_share,
        "note": "Isolation Forest fit uses X_train only; labels are used only for validation tuning and final test scoring.",
    }
    with open(os.path.join(args.out_dir, "evaluation_summary.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    print("Split:", meta["split"])
    print("Best contamination:", best_c, "validation F1:", round(best["f1"], 3))
    print("Manual review share:", f"{manual_share:.1%}")
    print("\nResults (P / R / F1):")
    print(compact_df.to_string(index=False))


if __name__ == "__main__":
    main()
