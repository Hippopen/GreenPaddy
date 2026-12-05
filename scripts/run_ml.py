#!/usr/bin/env python3
"""W5-09: run one registered ML scenario from its config and write the Results Kit long format.

One row per scenario x method x seed x metric (plus per-fraud-type count rows), with the
config_id, git commit, run date and machine on every row. Failed runs are written too, with
status "failed", so nothing silently disappears.

    python scripts/run_ml.py --config configs/T1-01.yaml
    python scripts/run_ml.py --config configs/T2-01.yaml --seeds 1-26
    python scripts/run_ml.py --config configs/T1-01.yaml --risk-out results/raw/risk_scores.csv

Same features, split, tuning budget and tie-breaks as Week 3-4 (scripts/evaluate_detectors.py,
scripts/pilot_seeds.py). Additions in Week 5:
  * --config / --seeds; datasets are regenerated from the config with Data/generate_reports.py;
  * PR-AUC per method and the random reference (= positive rate of the test set);
  * fixed-contamination mode (T2-02) and the emission-factor calculation (T7-03);
  * run_type: "final" only when HEAD is the m2-freeze tag and the tree is clean, else "pilot".
"""
import argparse
import ctypes
import hashlib
import os
import platform
import subprocess
import sys
import time
import traceback
from datetime import date

import numpy as np
import pandas as pd
import yaml
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import OneHotEncoder

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from evaluate_detectors import (  # noqa: E402
    CATEGORICAL_FEATURES, FRAUD_TYPES, NUMERIC_FEATURES, prf, registry_flags_full,
)

KIT_COLUMNS = ["scenario_id", "hypothesis", "method", "config_id", "seed", "fold", "metric", "value",
               "dataset", "split", "git_commit", "run_date", "machine"]
EXTRA_COLUMNS = ["fraud_type", "detected", "total", "contamination", "fraud_rate", "run_type",
                 "status", "seconds", "data_sha256", "note"]
FORBIDDEN = {"report_id", "coop_id", "field_id", "evidence_hash", "is_fraud", "fraud_type",
             "site", "lat", "lon", "year", "rain_source", "water_regime", "expected_per_ha", "claim_t"}
GENERATED_DIR = os.path.join("Data", "data", "generated")
RAIN_CACHE = os.path.join("Data", "data", "rainfall_cache.csv")
GWP_CH4 = 28


# ----------------------------------------------------------------------------- run metadata
def git(*args):
    try:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except Exception:
        return ""


def run_context():
    commit = git("rev-parse", "--short=7", "HEAD") or "unknown"
    dirty = bool(git("status", "--porcelain", "--untracked-files=no"))
    frozen = "m2-freeze" in git("tag", "--points-at", "HEAD").split()
    return {"git_commit": commit + ("-dirty" if dirty else ""),
            "run_type": "final" if frozen and not dirty else "pilot",
            "run_date": date.today().isoformat(), "machine": machine_label()}


def machine_label():
    ram = ""
    try:
        if os.name == "nt":
            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MS()
            m.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            ram = f"{m.ullTotalPhys / 2**30:.1f}GB"
        else:
            ram = f"{os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 2**30:.1f}GB"
    except Exception:
        pass
    cpu = (platform.processor() or platform.machine()).replace(",", " ")
    return f"{cpu} / {os.cpu_count()} threads / {ram}".strip(" /")


def parse_seeds(text):
    seeds = []
    for part in str(text).split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-")
            seeds += list(range(int(a), int(b) + 1))
        elif part:
            seeds.append(int(part))
    return seeds


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


# ----------------------------------------------------------------------------- data
def dataset_label(gen_seed, fraud_rate):
    label = f"v2-seed{gen_seed}"
    return label if abs(fraud_rate - 0.05) < 1e-12 else f"{label}-fr{fraud_rate:.2f}"


def get_dataset(data_cfg, gen_seed, fraud_rate):
    """The committed file for seed 42 at 5%; anything else is regenerated (deterministic)."""
    committed = os.path.join(ROOT, data_cfg["path"])
    if gen_seed == data_cfg.get("generator_seed", 42) and abs(fraud_rate - data_cfg.get("fraud_rate", 0.05)) < 1e-12:
        path = committed
    else:
        path = os.path.join(ROOT, GENERATED_DIR, dataset_label(gen_seed, fraud_rate) + ".csv")
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            subprocess.check_call([sys.executable, os.path.join(ROOT, "Data", "generate_reports.py"),
                                   "--seed", str(gen_seed), "--fraud-rate", str(fraud_rate),
                                   "--out", path, "--rain-cache", os.path.join(ROOT, RAIN_CACHE),
                                   "--offline"], cwd=ROOT, stdout=subprocess.DEVNULL)
    df = pd.read_csv(path)
    if (df["rain_source"] != "era5").any():
        raise RuntimeError(f"{path}: rainfall is not all ERA5 (rain_source)")
    return df, sha256(path)


def datasets_for(cfg):
    d = cfg["data"]
    seeds = d.get("generator_seeds", [d.get("generator_seed", 42)])
    rates = d.get("fraud_rates", [d.get("fraud_rate", 0.05)])
    return [(s, r) for r in rates for s in seeds]


def prepare(df, split_cfg):
    idx = np.arange(len(df))
    seed = split_cfg["split_seed"]
    tr, tmp = train_test_split(idx, test_size=1 - split_cfg["train"], stratify=df["is_fraud"], random_state=seed)
    rel = split_cfg["test"] / (split_cfg["validation"] + split_cfg["test"])
    va, te = train_test_split(tmp, test_size=rel, stratify=df.loc[tmp, "is_fraud"], random_state=seed)
    pre = ColumnTransformer(
        [("num", "passthrough", NUMERIC_FEATURES),
         ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL_FEATURES)],
        remainder="drop", verbose_feature_names_out=False)
    X_tr = pre.fit_transform(df.loc[tr])
    assert not FORBIDDEN.intersection(pre.get_feature_names_out())
    assert len(tr) + len(va) + len(te) == len(df)
    return {"tr": tr, "va": va, "te": te, "pre": pre, "X_tr": X_tr,
            "X_va": pre.transform(df.loc[va]), "X_te": pre.transform(df.loc[te]),
            "y_va": df.loc[va, "is_fraud"].to_numpy(), "y_te": df.loc[te, "is_fraud"].to_numpy()}


# ----------------------------------------------------------------------------- detectors
def fit_if(cfg, P, seed, fixed_c=None):
    """Tune contamination on validation (ties: higher recall, then smaller c), or use fixed_c."""
    ifc = cfg["isolation_forest"]
    grid = ifc["contamination_grid"]
    best = None
    if fixed_c is None:
        for c in grid:
            m = IsolationForest(n_estimators=ifc["n_estimators"], contamination=c, random_state=seed,
                                n_jobs=-1).fit(P["X_tr"])
            p, r, f = prf(P["y_va"], (m.predict(P["X_va"]) == -1).astype(int))
            if best is None or (f, r, -c) > (best[0], best[1], -best[2]):
                best = (f, r, c)
        c = best[2]
    else:
        c = fixed_c
    model = IsolationForest(n_estimators=ifc["n_estimators"], contamination=c, random_state=seed,
                            n_jobs=-1).fit(P["X_tr"])
    return model, c


def tune_rule(cfg, df, P):
    best = None
    for th in cfg.get("rule_grid", []):
        p, r, f = prf(P["y_va"], (df.loc[P["va"], "claim_vs_formula"] > th).astype(int).to_numpy())
        if best is None or (f, r, -th) > (best[0], best[1], -best[2]):
            best = (f, r, th)
    return best[2] if best else None


def detector_outputs(cfg, df, P, model, rule_tuned_th):
    """Binary test-set flags and a ranking score per method (the score is used for PR-AUC only)."""
    te = P["te"]
    th = cfg["rule_threshold"]
    cvf = df["claim_vs_formula"].to_numpy()
    rule_full = cvf > th
    reg_full = registry_flags_full(df)
    ai = (model.predict(P["X_te"]) == -1).astype(int)
    risk = -model.score_samples(P["X_te"])                      # higher = more unusual
    rule, reg = rule_full[te].astype(int), reg_full[te].astype(int)
    risk01 = (risk - risk.min()) / (risk.max() - risk.min() + 1e-12)
    cvf_te = cvf[te]
    cvf01 = np.clip(cvf_te / (cvf_te.max() + 1e-12), 0, 1)

    def comb(flags, parts):
        # Ranking for an OR-combination: reports flagged by any layer first, ordered inside each
        # group by the continuous scores of the layers that have one (IF risk, claim_vs_formula).
        cont = np.mean(parts, axis=0) if parts else np.zeros(len(te))
        return flags.astype(int), flags + cont

    out = {
        "rule": (rule, cvf_te),
        "isolation_forest": (ai, risk),
        "registry": (reg, reg.astype(float)),
        "combined": comb(ai | rule | reg, [risk01, cvf01]),
        "combined_no_if": comb(rule | reg, [cvf01]),
        "combined_no_rule": comb(ai | reg, [risk01]),
        "combined_no_registry": comb(ai | rule, [risk01, cvf01]),
    }
    if rule_tuned_th is not None:
        rt = (cvf > rule_tuned_th)[te].astype(int)
        out["rule_tuned"] = (rt, cvf_te)
        out["combined_rule_tuned"] = comb(ai | rt | reg, [risk01, cvf01])
    return out


def score_method(y, flags, score, types, metrics):
    """All-fraud metrics plus per-fraud-type detected/total counts (type vs honest, as in Week 3)."""
    p, r, f = prf(y, flags)
    vals = {"precision": p, "recall": r, "f1": f, "review_share": float(flags.mean()),
            "pr_auc": float(average_precision_score(y, score)) if y.sum() else float("nan")}
    rows = [{"metric": m, "value": round(vals[m], 6), "fraud_type": "all",
             "detected": int(((flags == 1) & (y == 1)).sum()), "total": int(y.sum())} for m in metrics]
    for ft in FRAUD_TYPES:
        sel = types == ft
        rows.append({"metric": "recall", "fraud_type": ft, "detected": int(flags[sel].sum()),
                     "total": int(sel.sum()),
                     "value": round(flags[sel].mean(), 6) if sel.any() else float("nan")})
    return rows


# ----------------------------------------------------------------------------- scenarios
def run_detection(cfg, seeds, base, emit):
    methods = cfg["methods"]
    metrics = cfg["metrics"]
    fixed = cfg["isolation_forest"].get("fixed_contamination")
    c_values = fixed if fixed else [None]
    per_type_only = cfg.get("fraud_type_filter")
    for gen_seed, rate in datasets_for(cfg):
        df, digest = get_dataset(cfg["data"], gen_seed, rate)
        P = prepare(df, cfg["split"])
        rule_tuned_th = tune_rule(cfg, df, P) if any("rule_tuned" in m for m in methods) else None
        types = df.loc[P["te"], "fraud_type"].to_numpy()
        ds = dataset_label(gen_seed, rate)
        common = {**base, "dataset": ds, "split": "test", "fraud_rate": rate, "data_sha256": digest[:12]}
        # random reference: PR-AUC of a random classifier = positive rate of the test set
        emit({**common, "method": "random_reference", "seed": "", "metric": "pr_auc",
              "value": round(float(P["y_te"].mean()), 6), "fraud_type": "all", "status": "ok",
              "total": int(P["y_te"].sum()), "note": "positive rate of the test set"})
        for c_fixed in c_values:
            for seed in seeds:
                t0 = time.perf_counter()
                try:
                    model, c = fit_if(cfg, P, seed, c_fixed)
                    outs = detector_outputs(cfg, df, P, model, rule_tuned_th)
                    secs = round(time.perf_counter() - t0, 3)
                    for m in methods:
                        flags, score = outs[m]
                        for row in score_method(P["y_te"], flags, score, types, metrics):
                            if per_type_only and row["fraud_type"] != per_type_only:
                                continue
                            note = f"rule threshold {rule_tuned_th} (tuned on validation)" if "rule_tuned" in m else ""
                            emit({**common, **row, "method": m, "seed": seed, "contamination": c,
                                  "status": "ok", "seconds": secs, "note": note})
                except Exception as exc:  # keep failed runs
                    emit({**common, "method": "all", "seed": seed, "metric": "status", "value": "",
                          "contamination": c_fixed, "status": "failed",
                          "seconds": round(time.perf_counter() - t0, 3),
                          "note": f"{type(exc).__name__}: {exc}".replace("\n", " ")[:300]})
                    traceback.print_exc()
        if cfg.get("honest_median"):
            honest = df[df.is_fraud == 0]
            emit({**common, "split": "all", "method": "data", "seed": "", "metric": "honest_median_t_ha",
                  "value": round(float(honest["claim_per_ha"].median()), 6), "fraud_type": "none",
                  "total": len(honest), "status": "ok"})


def run_factors(cfg, base, emit):
    """T7-03: credits per ha of honest reports under three emission-factor sets."""
    sets = cfg["factor_sets"]
    ref = cfg["reference_set"]
    for gen_seed, rate in datasets_for(cfg):
        t0 = time.perf_counter()
        df, digest = get_dataset(cfg["data"], gen_seed, rate)
        common = {**base, "dataset": dataset_label(gen_seed, rate), "split": "all", "seed": "",
                  "fraud_rate": rate, "data_sha256": digest[:12], "fraud_type": "none", "status": "ok"}
        h = df[df.is_fraud == 0]
        # claim / Tier-2 formula keeps each report's rain factor and noise; swap only the factors
        mult = h["claim_per_ha"] / h["expected_per_ha"]
        medians = {}
        for name, fs in sets.items():
            ef = h["season"].map(fs["ef"]) if isinstance(fs["ef"], dict) else fs["ef"]
            sf = h["water_regime"].map(fs["sf_water"])
            credits = ef * (1 - sf) * h["days"] * GWP_CH4 / 1000 * mult
            medians[name] = float(credits.median())
        secs = round(time.perf_counter() - t0, 3)
        for name, med in medians.items():
            emit({**common, "method": name, "metric": "median_credit_t_ha", "value": round(med, 6),
                  "total": len(h), "seconds": secs})
            if name != ref:
                emit({**common, "method": name, "metric": "bias_pct_vs_" + ref,
                      "value": round(100 * (med - medians[ref]) / medians[ref], 4), "total": len(h),
                      "seconds": secs})


def risk_scores(cfg, seed, out):
    """risk_scores.csv for the verifier page (interfaces v0.8 section 5 columns, then extras)."""
    df, _ = get_dataset(cfg["data"], cfg["data"].get("generator_seed", 42), cfg["data"].get("fraud_rate", 0.05))
    P = prepare(df, cfg["split"])
    model, c = fit_if(cfg, P, seed)
    X_all = P["pre"].transform(df)
    flag_ai = (model.predict(X_all) == -1).astype(int)
    flag_rule = (df["claim_vs_formula"] > cfg["rule_threshold"]).to_numpy().astype(int)
    flag_registry = registry_flags_full(df).astype(int)
    split = np.empty(len(df), dtype=object)
    split[P["tr"]], split[P["va"]], split[P["te"]] = "train", "validation", "test"
    pd.DataFrame({
        "report_id": df["report_id"], "risk_score": (-model.score_samples(X_all)).round(4),
        "flag": flag_ai | flag_rule | flag_registry, "flag_rule": flag_rule,
        "flag_registry": flag_registry, "flag_ai": flag_ai, "split": split,
        "risk_threshold": round(float(-model.offset_), 4), "model_seed": seed, "contamination": c,
    }).to_csv(out, index=False)
    print(f"risk scores -> {out} (model seed {seed}, contamination {c})")


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--seeds", default="", help='override the config seeds, e.g. "1-5" or "1,2,3"')
    ap.add_argument("--out", default="", help="default: results/raw/<config_id>_runs.csv")
    ap.add_argument("--risk-out", default="", help="also write risk_scores.csv (first seed)")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cid = cfg["config_id"]
    seeds = parse_seeds(args.seeds) if args.seeds else cfg.get("seeds", [])
    out = args.out or os.path.join(ROOT, "results", "raw", f"{cid}_runs.csv")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)

    ctx = run_context()
    base = {"scenario_id": cid, "hypothesis": cfg.get("hypothesis", ""), "config_id": cid, "fold": "",
            "git_commit": ctx["git_commit"], "run_date": ctx["run_date"], "machine": ctx["machine"],
            "run_type": ctx["run_type"]}
    print(f"{cid}: {cfg.get('scenario', '')} | seeds {seeds} | commit {ctx['git_commit']} | {ctx['run_type']}")
    if ctx["run_type"] != "final":
        print("NOTE: HEAD is not a clean m2-freeze checkout, so these rows are a PILOT, not results.")

    rows = []
    t0 = time.perf_counter()
    if cfg.get("kind", "detection") == "factors":
        run_factors(cfg, base, rows.append)
    else:
        run_detection(cfg, seeds, base, rows.append)
    res = pd.DataFrame(rows).reindex(columns=KIT_COLUMNS + EXTRA_COLUMNS)
    for col in ("seed", "detected", "total"):
        res[col] = pd.to_numeric(res[col], errors="coerce").astype("Int64")
    res.to_csv(out, index=False)
    n_fail = int((res["status"] == "failed").sum())
    print(f"{len(res)} rows -> {out} ({n_fail} failed runs) in {time.perf_counter() - t0:.1f} s")

    if args.risk_out:
        risk_scores(cfg, seeds[0] if seeds else 1, args.risk_out)

    summ = res[(res.fraud_type == "all") & res.metric.isin(["f1", "recall", "pr_auc", "review_share"])]
    if len(summ):
        summ = summ.assign(value=pd.to_numeric(summ["value"]))
        keys = ["dataset", "method"] + (["contamination"] if cfg["isolation_forest"].get("fixed_contamination") else [])
        print(summ.pivot_table(index=keys, columns="metric", values="value", aggfunc="mean").round(3).to_string())


if __name__ == "__main__":
    main()
