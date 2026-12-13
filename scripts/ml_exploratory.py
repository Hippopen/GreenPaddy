#!/usr/bin/env python3
"""Exploratory ML analyses added after the lecturer's feedback of 11/12 (DEVIATIONS D28; not pre-registered).

    # 1. per-report predictions of T1-01 (frozen code, registered seeds 1-5), run with the
    #    m2-freeze worktree's pinned venv; written only if the registered aggregates are reproduced
    ../gp-freeze/.venv/Scripts/python scripts/ml_exploratory.py predictions --frozen ../gp-freeze
    # 2-4. tables and figure from results/predictions/T1-01_predictions.csv
    python scripts/ml_exploratory.py split       # Tab_E2_recall_split, Tab_E2_lecturer_check
    python scripts/ml_exploratory.py bootstrap   # Tab_E1_bootstrap_ci
    python scripts/ml_exploratory.py figure      # Fig_E2_recall_split

Group (a), prevented by design: duplicate_evidence, duplicate_field, inflated_area (registry
checks are deterministic). Group (b), needs learning: inflated_claim, slight_inflation, phantom_awd.

The field-level bootstrap resamples the test set's field_ids with replacement (2,000 resamples,
seed 20261212); every resample is applied to all five model seeds and the metric is the mean over
the seeds, so the interval reflects test-set sampling with reports of one field kept together.
Registered results, raw files, the generator and the contracts are not changed.
"""
import argparse
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from ml_results import (COLORS, GREY, STYLE, ci95, f, paired, save, setup, write)  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results" / "raw"
PRED = ROOT / "results" / "predictions" / "T1-01_predictions.csv"
PROCESSED = ROOT / "results" / "processed"
LOGS = ROOT / "results" / "logs"

GROUP_A = ["duplicate_evidence", "duplicate_field", "inflated_area"]   # prevented by design
GROUP_B = ["inflated_claim", "slight_inflation", "phantom_awd"]        # needs learning
LAYERS = ["rule", "if", "registry", "combined"]
LAYER_METHOD = {"rule": "rule", "if": "isolation_forest", "registry": "registry", "combined": "combined"}
LAYER_LABEL = {"rule": "Rule 1.5", "if": "IF", "registry": "Registry", "combined": "Combined"}
# lecturer's back-calculated test-set counts (feedback of 11/12): flagged, TP, FP
LECTURER = {"rule": (11, 8, 3), "if": (38, 17.5, 20.5), "registry": (34, 22, 12), "combined": (69, 35.6, 33.4)}
N_BOOT = 2000
BOOT_SEED = 20261212
H2A_RECALL = 0.65


# ----------------------------------------------------------------------------- 1. predictions
def load_frozen(frozen):
    scripts = Path(frozen).resolve() / "scripts"
    sys.path.insert(0, str(scripts))
    spec = importlib.util.spec_from_file_location("run_ml_frozen", scripts / "run_ml.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cmd_predictions(args):
    import sklearn
    import yaml
    frozen = Path(args.frozen).resolve()
    rm = load_frozen(frozen)
    commit = subprocess.run(["git", "-C", str(frozen), "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
    tag = subprocess.run(["git", "-C", str(frozen), "describe", "--tags", "--exact-match"], capture_output=True,
                         text=True).stdout.strip()
    cfg = yaml.safe_load((frozen / "configs" / "T1-01.yaml").read_text(encoding="utf-8"))
    df, digest = rm.get_dataset(cfg["data"], cfg["data"]["generator_seed"], cfg["data"]["fraud_rate"])
    P = rm.prepare(df, cfg["split"])
    te = P["te"]
    y = P["y_te"]
    types = df.loc[te, "fraud_type"].to_numpy()
    reg = pd.read_csv(RAW / "T1-01_runs.csv")
    reg = reg[(reg["status"] == "ok") & (reg["dataset"] == "v2-seed42")]
    rows, log, ok, compared = [], [], True, 0
    log.append(f"frozen code {commit} (tag {tag or 'none'}), python {sys.version.split()[0]}, "
               f"scikit-learn {sklearn.__version__}, numpy {np.__version__}, pandas {pd.__version__}")
    log.append(f"dataset {cfg['data']['path']} sha256 {digest[:12]}; test reports {len(te)}, fraud {int(y.sum())}")
    for seed in cfg["seeds"]:
        model, c = rm.fit_if(cfg, P, seed)
        outs = rm.detector_outputs(cfg, df, P, model, None)
        if_score = -model.score_samples(P["X_te"])
        flags = {k: outs[LAYER_METHOD[k]][0].astype(int) for k in LAYERS}
        # check against the registered rows of this seed (values are rounded to 6 decimals there)
        for k in LAYERS:
            m = LAYER_METHOD[k]
            r = reg[(reg["method"] == m) & (reg["seed"] == seed)]
            got = {row["metric"] + "|" + row["fraud_type"]: (row["value"], row.get("detected"))
                   for row in rm.score_method(y, flags[k], outs[m][1], types, cfg["metrics"])}
            for _, want in r.iterrows():
                key = want["metric"] + "|" + want["fraud_type"]
                if key not in got:
                    continue
                gv, gd = got[key]
                compared += 1
                same = round(float(gv), 6) == round(float(want["value"]), 6) and \
                    (pd.isna(want["detected"]) or int(gd) == int(want["detected"]))
                if not same:
                    ok = False
                    log.append(f"MISMATCH seed {seed} {m} {key}: registered {want['value']} "
                               f"({want['detected']}), rerun {gv} ({gd})")
            rc = set(r["contamination"].dropna().round(6))
            if rc and rc != {round(c, 6)}:
                ok = False
                log.append(f"MISMATCH seed {seed} {m} contamination: registered {rc}, rerun {c}")
        log.append(f"seed {seed}: contamination {c}; flagged rule/if/registry/combined = "
                   + "/".join(str(int(flags[k].sum())) for k in LAYERS)
                   + f"; combined recall {flags['combined'][y == 1].mean():.6f}, review {flags['combined'].mean():.6f}")
        rows.append(pd.DataFrame({
            "report_id": df.loc[te, "report_id"].to_numpy(), "field_id": df.loc[te, "field_id"].to_numpy(),
            "season": df.loc[te, "season"].to_numpy(), "year": df.loc[te, "year"].to_numpy(),
            "fraud_type": types, "is_fraud": y, "seed": seed,
            **{k: flags[k] for k in LAYERS}, "if_score": if_score.round(6),
            "contamination": c, "if_threshold": round(float(-model.offset_), 6)}))
    ok = ok and compared > 0
    log.append(f"compared {compared} registered values (rows of results/raw/T1-01_runs.csv)")
    log.append("RESULT: " + ("all registered T1-01 aggregates reproduced exactly (precision, recall, f1, "
                             "pr_auc, review_share, per-type detected counts, contamination; 4 layers x 5 seeds)"
                             if ok else "NOT reproduced; predictions not written"))
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / "E1_E2_predictions_check.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    print("\n".join(log))
    if not ok:
        raise SystemExit(1)
    out = pd.concat(rows, ignore_index=True)
    out.insert(len(out.columns), "git_commit", commit)
    out.insert(len(out.columns), "run_type", "exploratory")
    PRED.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(PRED, index=False)
    print(f"wrote {PRED.relative_to(ROOT)} ({len(out)} rows)")


# ----------------------------------------------------------------------------- 2. recall split
def load_pred():
    p = pd.read_csv(PRED)
    assert set(GROUP_A) | set(GROUP_B) == set(p.loc[p.is_fraud == 1, "fraud_type"]), "fraud types changed"
    return p


def layer_stats(g, k):
    """Counts and rates of one layer on one seed's test set (g = rows of that seed)."""
    fl, y = g[k].to_numpy(), g["is_fraud"].to_numpy()
    tp, fp = int((fl & y).sum()), int((fl & (1 - y)).sum())
    n, pos, neg = len(g), int(y.sum()), int((1 - y).sum())
    rec = {"flagged": int(fl.sum()), "tp": tp, "fp": fp, "precision": tp / fl.sum() if fl.sum() else np.nan,
           "recall_all": tp / pos, "review_share": fl.mean(),
           "fp_per_1000_reports": 1000 * fp / n, "fp_per_1000_honest": 1000 * fp / neg}
    for name, types in (("a", GROUP_A), ("b", GROUP_B)):
        sel = g["fraud_type"].isin(types).to_numpy()
        rec[f"recall_group_{name}"] = fl[sel].mean()
        rec[f"n_group_{name}"] = int(sel.sum())
    for t in GROUP_A + GROUP_B:
        sel = (g["fraud_type"] == t).to_numpy()
        rec[f"recall_{t}"] = fl[sel].mean()
        rec[f"n_{t}"] = int(sel.sum())
    p, r = rec["precision"], rec["recall_all"]
    rec["f1"] = 2 * p * r / (p + r) if p + r else 0.0
    return rec


def split_by_seed(p):
    return pd.DataFrame([{"layer": k, "seed": s, **layer_stats(g, k)} for s, g in p.groupby("seed") for k in LAYERS])


def cmd_split(args):
    p = load_pred()
    d = split_by_seed(p)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    d.to_csv(PROCESSED / "E2_recall_split_by_seed.csv", index=False)
    mean = d.groupby("layer").mean(numeric_only=True).reindex(LAYERS)
    lo = d.groupby("layer").min(numeric_only=True).reindex(LAYERS)
    hi = d.groupby("layer").max(numeric_only=True).reindex(LAYERS)
    n = d[d.layer == "combined"].iloc[0]
    # long CSV: one row per quantity and layer (mean and range over the 5 seeds)
    qty = (["recall_group_a"] + [f"recall_{t}" for t in GROUP_A] + ["recall_group_b"]
           + [f"recall_{t}" for t in GROUP_B]
           + ["recall_all", "precision", "f1", "flagged", "tp", "fp_per_1000_reports",
              "fp_per_1000_honest", "review_share"])
    # fp (count) equals fp_per_1000_reports on this 1,000-report test set: CSV only
    csv = pd.DataFrame([{"quantity": q, "layer": k, "mean": mean.loc[k, q], "min": lo.loc[k, q],
                         "max": hi.loc[k, q], "n_seeds": 5} for q in qty + ["fp"] for k in LAYERS])
    label = {"recall_group_a": f"(a) Prevented by design (n={n.n_group_a})",
             "recall_group_b": f"(b) Needs learning (n={n.n_group_b})",
             "recall_all": f"All fraud (n={int(n.n_group_a + n.n_group_b)})", "precision": "Precision",
             "f1": "F1", "flagged": "Flagged reports", "tp": "True positives", "fp": "Honest reports flagged",
             "fp_per_1000_reports": "Honest flagged per 1,000 reports",
             "fp_per_1000_honest": "Honest flagged per 1,000 honest", "review_share": "Review share"}
    for t in GROUP_A + GROUP_B:
        label[f"recall_{t}"] = rf"\quad {t.replace('_', chr(92) + '_')} (n={int(n['n_' + t])})"
    tex = []
    for q in qty:
        cells = []
        for k in LAYERS:
            m = mean.loc[k, q]
            if q in ("flagged", "tp", "fp", "fp_per_1000_reports", "fp_per_1000_honest"):
                same = lo.loc[k, q] == hi.loc[k, q]
                cells.append(f"{m:.1f}" if same else f"{m:.1f} ({lo.loc[k, q]:.0f}--{hi.loc[k, q]:.0f})")
            elif q == "review_share":
                same = abs(lo.loc[k, q] - hi.loc[k, q]) < 1e-12
                cells.append(f"{100 * m:.1f}\\%" if same
                             else f"{100 * m:.1f}\\% ({100 * lo.loc[k, q]:.1f}--{100 * hi.loc[k, q]:.1f})")
            else:
                same = abs(lo.loc[k, q] - hi.loc[k, q]) < 1e-12
                cells.append(f(m) if same else f"{f(m)} ({f(lo.loc[k, q], 2)}--{f(hi.loc[k, q], 2)})")
        tex.append([label[q]] + cells)
    write(csv, "Tab_E2_recall_split",
          "Exploratory (D28): recall by fraud group, type and layer on the T1-01 test set (1,000 reports, "
          "950 honest), mean over the five model seeds (range in brackets when the seeds differ). Group (a) is "
          "blocked by the registry by design; group (b) has to be learned or caught by the rule.",
          pd.DataFrame(tex, columns=["", "Rule 1.5", "IF", "Registry", "Combined"]),
          colspec="lrrrr", size=r"\scriptsize")
    # lecturer's back-calculated counts vs ours
    lc = []
    for k in LAYERS:
        fl_, tp_, fp_ = LECTURER[k]
        lc.append({"layer": k, "lecturer_flagged": fl_, "lecturer_tp": tp_, "lecturer_fp": fp_,
                   "flagged": mean.loc[k, "flagged"], "tp": mean.loc[k, "tp"], "fp": mean.loc[k, "fp"],
                   "review_share": mean.loc[k, "review_share"], "precision": mean.loc[k, "precision"]})
    lc = pd.DataFrame(lc)
    write(lc, "Tab_E2_lecturer_check",
          "Exploratory (D28): the lecturer's back-calculated test-set counts against the counts recomputed "
          "from the per-report predictions (mean over five seeds; 1,000 test reports, 50 fraud).",
          pd.DataFrame([[LAYER_LABEL[r.layer], f"{r.lecturer_flagged:g} / {r.lecturer_tp:g} / {r.lecturer_fp:g}",
                         f"{r.flagged:.1f} / {r.tp:.1f} / {r.fp:.1f}", f"{100 * r.review_share:.1f}\\%",
                         f(r.precision)] for r in lc.itertuples()],
                       columns=["Layer", "Lecturer: flagged / TP / FP", "Ours: flagged / TP / FP", "Review",
                                "Precision"]),
          colspec="lrrrr", size=r"\scriptsize")
    print(mean[["flagged", "tp", "fp", "precision", "recall_all", "recall_group_a", "recall_group_b",
                "fp_per_1000_reports", "review_share"]].round(3).to_string())


# ----------------------------------------------------------------------------- 3. bootstrap
def boot_weights(fields, n_boot=N_BOOT, seed=BOOT_SEED):
    """(n_boot x n_reports) weights: how often each report's field is drawn in each resample."""
    codes, uniq = pd.factorize(fields)
    rng = np.random.default_rng(seed)
    counts = rng.multinomial(len(uniq), np.full(len(uniq), 1 / len(uniq)), size=n_boot)  # = draws with replacement
    return counts[:, codes].astype(float), len(uniq)


def weighted_metrics(W, fl, y):
    """Metrics of one layer and seed under each resample's report weights W (n_boot x n)."""
    tp, fp = W @ (fl * y), W @ (fl * (1 - y))
    pos, n = W @ y, W.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        prec = np.where(tp + fp > 0, tp / (tp + fp), 0.0)
        rec = tp / pos
        f1 = np.where(prec + rec > 0, 2 * prec * rec / (prec + rec), 0.0)
    return {"recall": rec, "precision": prec, "f1": f1, "review_share": (tp + fp) / n}


def cmd_bootstrap(args):
    p = load_pred()
    seeds = sorted(p.seed.unique())
    base = p[p.seed == seeds[0]]
    order = base["report_id"].to_numpy()
    W, n_fields = boot_weights(base["field_id"].to_numpy())
    y = base["is_fraud"].to_numpy().astype(float)
    per = {}  # (layer, metric) -> (n_boot x n_seeds) and point values per seed
    for s in seeds:
        g = p[p.seed == s].set_index("report_id").loc[order]
        assert (g["is_fraud"].to_numpy() == y).all()
        for k in ("rule", "combined", "if", "registry"):
            fl = g[k].to_numpy().astype(float)
            for m, v in weighted_metrics(W, fl, y).items():
                per.setdefault((k, m), []).append(v)
            pt = weighted_metrics(np.ones((1, len(fl))), fl, y)
            for m, v in pt.items():
                per.setdefault((k, m, "point"), []).append(float(v[0]))
    rows = []
    regp = pd.read_csv(ROOT / "results" / "tables" / "Tab_T1-01_paired.csv")
    for k in ("combined", "rule", "if", "registry"):
        for m in ("recall", "precision", "f1", "review_share"):
            boot = np.mean(np.column_stack(per[(k, m)]), axis=1)      # mean over seeds per resample
            pts = per[(k, m, "point")]
            mean, sd, lo, hi = ci95(pts)
            rows.append({"layer": k, "metric": m, "mean_5_seeds": mean, "seed_t_ci95_low": lo,
                         "seed_t_ci95_high": hi, "boot_ci95_low": np.nanpercentile(boot, 2.5),
                         "boot_ci95_high": np.nanpercentile(boot, 97.5), "boot_sd": np.nanstd(boot, ddof=1)})
    d_boot = np.mean(np.column_stack(per[("combined", "f1")]) - np.column_stack(per[("rule", "f1")]), axis=1)
    d_pts = np.array(per[("combined", "f1", "point")]) - np.array(per[("rule", "f1", "point")])
    pr = paired(pd.Series(per[("combined", "f1", "point")]), pd.Series(per[("rule", "f1", "point")]))
    rows.append({"layer": "combined-rule", "metric": "f1_difference", "mean_5_seeds": float(d_pts.mean()),
                 "seed_t_ci95_low": pr["ci95_low"], "seed_t_ci95_high": pr["ci95_high"],
                 "boot_ci95_low": np.percentile(d_boot, 2.5), "boot_ci95_high": np.percentile(d_boot, 97.5),
                 "boot_sd": np.std(d_boot, ddof=1)})
    out = pd.DataFrame(rows)
    out["n_boot"], out["boot_seed"], out["n_fields"] = N_BOOT, BOOT_SEED, n_fields
    rec = out[(out.layer == "combined") & (out.metric == "recall")].iloc[0]
    h2a_registered = rec.mean_5_seeds >= H2A_RECALL
    h2a_boot = rec.boot_ci95_low > H2A_RECALL
    out["note"] = ""
    out.loc[(out.layer == "combined") & (out.metric == "recall"), "note"] = (
        f"H2a registered rule (mean recall >= {H2A_RECALL}): {'met' if h2a_registered else 'not met'}; "
        f"bootstrap lower bound {'above' if h2a_boot else 'not above'} {H2A_RECALL}")
    # the registered seed-only CI must equal Tab_T1-01_paired (F1 difference)
    want = regp[(regp["metric"] == "f1") & (regp["comparison"] == "combined - rule")]
    assert len(want) == 1, "R38 row combined - rule / f1 not found"
    for col in ("mean_diff", "ci95_low", "ci95_high"):
        got = d_pts.mean() if col == "mean_diff" else pr[col]
        assert abs(want[col].iloc[0] - got) < 1e-6, f"seed-only {col} differs from R38"
    tex = []
    name = {"recall": "Recall", "precision": "Precision", "f1": "F1", "review_share": "Review share",
            "f1_difference": "F1 difference"}
    for r in out[out.layer.isin(["combined", "rule", "combined-rule"])].itertuples():
        lay = {"combined": "Combined", "rule": "Rule 1.5", "combined-rule": "Combined $-$ rule"}[r.layer]
        tex.append([lay, name[r.metric], f(r.mean_5_seeds), f"[{f(r.seed_t_ci95_low)}, {f(r.seed_t_ci95_high)}]",
                    f"[{f(r.boot_ci95_low)}, {f(r.boot_ci95_high)}]"])
    write(out, "Tab_E1_bootstrap_ci",
          f"Exploratory (D28): registered seed-only 95\\% $t$ intervals (five model seeds) next to a field-level "
          f"bootstrap on the T1-01 test set ({n_fields} fields resampled with replacement, {N_BOOT} resamples, "
          f"seed {BOOT_SEED}, each resample averaged over the five seeds). The rule has no seed variation, so its "
          f"seed-only interval is a point. H2a stays judged by its registered rule (mean recall $\\geq$ .65: "
          f"{'met' if h2a_registered else 'not met'}); the bootstrap lower bound is "
          f"{'above' if h2a_boot else 'not above'} .65.",
          pd.DataFrame(tex, columns=["Layer", "Metric", "Mean (5 seeds)", "Seed-only 95\\% CI",
                                     "Field bootstrap 95\\% CI"]),
          colspec="llrrr", size=r"\scriptsize")
    print(out.drop(columns=["n_boot", "boot_seed", "n_fields", "note"]).round(4).to_string())
    print(out.loc[(out.layer == "combined") & (out.metric == "recall"), "note"].iloc[0])


# ----------------------------------------------------------------------------- 4. figure
def cmd_figure(args):
    d = split_by_seed(load_pred())
    fig, ax = setup("single")
    groups = [("recall_group_a", "(a) prevented\nby design"), ("recall_group_b", "(b) needs\nlearning")]
    w = 0.19
    for i, k in enumerate(LAYERS):
        st = STYLE["isolation_forest" if k == "if" else k]
        for j, (q, _) in enumerate(groups):
            v = d[d.layer == k][q].to_numpy()
            x = j + (i - 1.5) * w
            ax.bar(x, v.mean(), w * 0.9, color=COLORS[st], label=LAYER_LABEL[k] if j == 0 else None)
            if v.max() == 0:
                ax.text(x, 0.01, "0", ha="center", va="bottom", fontsize=6, color=COLORS[st])
            if v.max() > v.min():
                ax.plot([x, x], [v.min(), v.max()], color="black", lw=0.8)
    ax.set_xticks(range(len(groups)), [g[1] for g in groups])
    ax.set_ylabel("Recall on the test set")
    ax.set_ylim(0, 1.05)
    ax.legend(ncol=4, fontsize=6, loc="upper center", frameon=False, bbox_to_anchor=(0.5, 1.13))
    ax.text(0.99, 0.97, "bar: mean of 5 seeds; line: seed range", transform=ax.transAxes, ha="right", va="top",
            fontsize=6, color=GREY)
    save(fig, "Fig_E2_recall_split")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    pp = sub.add_parser("predictions")
    pp.add_argument("--frozen", default=str(ROOT.parent / "gp-freeze"), help="worktree at tag m2-freeze")
    sub.add_parser("split")
    sub.add_parser("bootstrap")
    sub.add_parser("figure")
    a = ap.parse_args()
    {"predictions": cmd_predictions, "split": cmd_split, "bootstrap": cmd_bootstrap, "figure": cmd_figure}[a.cmd](a)


if __name__ == "__main__":
    main()
