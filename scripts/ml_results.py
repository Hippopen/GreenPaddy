#!/usr/bin/env python3
"""W5-29 / W5-31: ML tables and figures from results/raw/ (T1-01, T1-02, T2-01, T2-02, T7-01..T7-03, RQ1).

Every number in the ML part of the paper comes from a table or figure written here. One sub-command
per output, so the Makefile has one line per output:

    python scripts/ml_results.py table  T1-01      # Tab_T1-01_summary + Tab_T1-01_paired
    python scripts/ml_results.py table  T1-02      # Tab_T1-02_phantom
    python scripts/ml_results.py table  T2-01      # Tab_T2-01_ablation
    python scripts/ml_results.py table  T2-02      # Tab_T2-02_contamination (if the raw file exists)
    python scripts/ml_results.py table  T7-01      # Tab_T7-01_fraud_rate
    python scripts/ml_results.py table  T7-02      # Tab_T7-02_datasets + Tab_T7-02_per_type
    python scripts/ml_results.py table  T7-03      # Tab_T7-03_factors (if the raw file exists)
    python scripts/ml_results.py table  RQ1        # Tab_T7-02_income (credits x sourced prices)
    python scripts/ml_results.py table  errors     # Tab_T1-01_error_cases (error analysis)
    python scripts/ml_results.py figure T1-01      # Fig_T1-01_f1_by_method
    python scripts/ml_results.py figure T2-02      # Fig_T2-02_contamination
    python scripts/ml_results.py figure T7-02      # Fig_T7-02_recall_by_type

Statistics, as registered in Week 4: mean +- SD over n runs with a t-based 95% CI; paired
differences on the same seed with a t-based 95% CI (df = n - 1) and the paired t-test; per-fraud-type
counts pooled over datasets with a Wilson 95% interval. Pooling over model seeds counts every test
case once per seed, so the Wilson interval uses the number of distinct cases (pooled recall x
distinct cases), not the inflated seed x case count (DEVIATIONS D25).
"""
import argparse
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, os.path.dirname(__file__))
from paper_style import COLORS, GREY, LINES, MARKERS, save, setup  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results" / "raw"
TABLES = ROOT / "results" / "tables"
PROCESSED = ROOT / "results" / "processed"
DATA = ROOT / "Data" / "data" / "field_reports.csv"

LABEL = {"rule": "Rule (1.5)", "rule_tuned": "Rule (tuned)", "isolation_forest": "Isolation Forest",
         "registry": "Registry checks", "combined": "Combined", "combined_rule_tuned": "Combined (rule tuned)",
         "combined_no_if": "without IF", "combined_no_rule": "without rule",
         "combined_no_registry": "without registry", "random_reference": "Random reference"}
METRIC = {"precision": "Precision", "recall": "Recall", "f1": "F1", "pr_auc": "PR-AUC",
          "review_share": "Review share"}
# one colour/marker per method in every ML figure (paper_style Okabe-Ito order)
STYLE = {"rule": 0, "isolation_forest": 1, "registry": 2, "combined": 3, "rule_tuned": 4}
FRAUD_TYPES = ["inflated_claim", "phantom_awd", "duplicate_evidence", "inflated_area",
               "slight_inflation", "duplicate_field"]
# Week 3 price scenarios (docs/week3/rq1_income_table.csv), USD per t CO2e
PRICES = [("World Bank Vietnam FCPF ERPA (US$51.5m for 10.3m t)", 5.00, "worldbank2020"),
          ("Voluntary carbon market average 2023 (Ecosystem Marketplace)", 6.53, "ecosystem2024")]


# ----------------------------------------------------------------------------- helpers
def load(sid):
    path = RAW / f"{sid}_runs.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path, dtype={"git_commit": str})
    df = df[df["status"] == "ok"]
    if (df["run_type"] != "final").any():
        raise SystemExit(f"{path.name}: contains non-final (pilot) rows; only m2-freeze runs are results")
    return df


def all_rows(df, metrics=None):
    d = df[(df["fraud_type"] == "all") & (df["method"] != "random_reference")]
    return d[d["metric"].isin(metrics)] if metrics else d


def ci95(x):
    x = np.asarray(x, dtype=float)
    n, m = len(x), float(np.mean(x))
    if n < 2:
        return m, float("nan"), float("nan"), float("nan")
    sd = float(np.std(x, ddof=1))
    h = stats.t.ppf(0.975, n - 1) * sd / math.sqrt(n)
    return m, sd, m - h, m + h


def paired(a, b):
    """Mean of a - b paired on the index (seed), with 95% t-CI and paired t-test p."""
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1).dropna()
    d = (j["a"] - j["b"]).to_numpy()
    m, sd, lo, hi = ci95(d)
    if len(d) > 1 and sd > 0:
        p = float(stats.ttest_rel(j["a"], j["b"]).pvalue)
    else:
        p = 0.0 if len(d) > 1 and m != 0 else float("nan")
    return {"n_pairs": len(d), "mean_diff": m, "sd_diff": sd, "ci95_low": lo, "ci95_high": hi, "p_ttest": p,
            "wins": int((d > 0).sum()), "losses": int((d < 0).sum())}


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


def f(v, d=3):
    return "--" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:.{d}f}"


def pm(m, sd, d=3):
    return f"{f(m, d)} $\\pm$ {f(sd, d)}"


def rng(lo, hi, d=3):
    return f"[{f(lo, d)}, {f(hi, d)}]"


def tex_escape(s):
    return str(s).replace("_", r"\_").replace("%", r"\%")


def write(csv_df, stem, caption, tex_df=None, colspec=None, note=None, size=r"\footnotesize"):
    """CSV with full precision; .tex as a booktabs table with formatted cells."""
    TABLES.mkdir(parents=True, exist_ok=True)
    csv_df.to_csv(TABLES / f"{stem}.csv", index=False)
    t = tex_df if tex_df is not None else csv_df
    cols = list(t.columns)
    keep = lambda c: isinstance(c, str) and ("$" in c or "\\" in c)  # already LaTeX: leave as written
    spec = colspec or ("l" + "r" * (len(cols) - 1))
    lines = [r"\begin{table}[t]", r"\centering", f"\\caption{{{caption}}}\\label{{tab:{stem}}}", size,
             r"\setlength{\tabcolsep}{3.5pt}", f"\\begin{{tabular}}{{{spec}}}", r"\toprule",
             " & ".join(c if keep(c) else tex_escape(c) for c in cols) + r" \\", r"\midrule"]
    for _, row in t.iterrows():
        cells = [c if keep(c) else tex_escape(c) for c in row.tolist()]
        lines.append(" & ".join(cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    if note:
        lines.append(f"\\par\\smallskip\\parbox{{0.95\\linewidth}}{{\\scriptsize {note}}}")
    lines.append(r"\end{table}")
    (TABLES / f"{stem}.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {stem}.csv and {stem}.tex")


def summary_rows(d, methods, metrics, group=()):
    rows = []
    for key, g in d.groupby(list(group) + ["method", "metric"], sort=False):
        key = key if isinstance(key, tuple) else (key,)
        rec = dict(zip(list(group) + ["method", "metric"], key))
        if rec["method"] not in methods or rec["metric"] not in metrics:
            continue
        m, sd, lo, hi = ci95(g["value"])
        rows.append({**rec, "n": len(g), "mean": m, "sd": sd, "ci95_low": lo, "ci95_high": hi,
                     "min": g["value"].min(), "max": g["value"].max()})
    return pd.DataFrame(rows)


def by_seed(d, method, metric, **eq):
    s = d[(d["method"] == method) & (d["metric"] == metric)]
    for k, v in eq.items():
        s = s[s[k] == v]
    return s.set_index("seed")["value"]


def verdict(ok):
    return "supported" if ok else "rejected"


# ----------------------------------------------------------------------------- tables
def t1_01():
    df = load("T1-01")
    d = all_rows(df)
    methods = ["rule", "rule_tuned", "isolation_forest", "registry", "combined", "combined_rule_tuned"]
    mets = list(METRIC)
    s = summary_rows(d, methods, mets)
    rr = df[df["method"] == "random_reference"]["value"].iloc[0]
    tex = []
    for m in methods:
        g = s[s.method == m].set_index("metric")
        tex.append([LABEL[m]] + [pm(g.loc[k, "mean"], g.loc[k, "sd"]) for k in mets])
    tex.append([LABEL["random_reference"], "--", "--", "--", f(rr), "--"])
    th = df.loc[df.method == "rule_tuned", "note"].dropna().iloc[0].split()[2]
    write(s, "Tab_T1-01_summary",
          f"T1-01: test-set results (all fraud types, 1,000 reports, 50 fraud), mean $\\pm$ SD over "
          f"$n=5$ model seeds. Rule thresholds: 1.5 (registered) and {th} (tuned on validation). "
          "The random reference is the positive rate.",
          pd.DataFrame(tex, columns=["Method"] + [METRIC[k] for k in mets]))

    rows, tex = [], []
    for base in ["rule", "rule_tuned"]:
        for met in ["f1", "recall", "pr_auc", "review_share"]:
            r = paired(by_seed(d, "combined", met), by_seed(d, base, met))
            rows.append({"comparison": f"combined - {base}", "metric": met, **r})
            tex.append([f"Combined $-$ {LABEL[base]}", METRIC[met], f(r["mean_diff"]),
                        rng(r["ci95_low"], r["ci95_high"]), f"{r['wins']}/{r['n_pairs']}"])
    out = pd.DataFrame(rows)
    rec = ci95(by_seed(d, "combined", "recall"))
    rev = ci95(by_seed(d, "combined", "review_share"))
    f1d = out[(out.comparison == "combined - rule") & (out.metric == "f1")].iloc[0]
    h2b = f1d["ci95_low"] > 0
    h2a = rec[0] >= 0.65 and rev[0] <= 0.10
    out["H2b_supported"] = h2b
    out["H2a_supported"] = h2a
    out["combined_recall_mean"], out["combined_review_share_mean"] = rec[0], rev[0]
    write(out, "Tab_T1-01_paired",
          "T1-01: paired differences over the same 5 model seeds, with 95\\% t-intervals (df 4). "
          f"H2b (F1 difference $>0$): {verdict(h2b)}. H2a (recall $\\geq 0.65$ at $\\leq$10\\% review): "
          f"{verdict(h2a)}, recall {f(rec[0])} {rng(rec[2], rec[3])}, review {f(100 * rev[0], 1)}\\%.",
          pd.DataFrame(tex, columns=["Comparison", "Metric", "Mean diff.", "95\\% CI", "Wins"]))


def pooled_types(df, methods, types):
    """Pool detected/total over datasets x seeds; Wilson on distinct cases (= total / seeds)."""
    rows = []
    t = df[(df["metric"] == "recall") & df["fraud_type"].isin(types) & df["method"].isin(methods)]
    for (m, ft), g in t.groupby(["method", "fraud_type"], sort=False):
        det, tot = int(g["detected"].sum()), int(g["total"].sum())
        n_seeds = g["seed"].nunique()
        cases = tot // n_seeds
        p = det / tot
        lo, hi = wilson(p * cases, cases)
        per_ds = g.groupby("dataset").apply(lambda x: x["detected"].sum() / x["total"].sum(), include_groups=False)
        rows.append({"method": m, "fraud_type": ft, "detected_runs": det, "total_runs": tot, "seeds": n_seeds,
                     "distinct_cases": cases, "recall": p, "wilson_low": lo, "wilson_high": hi,
                     "min_dataset_recall": per_ds.min(), "max_dataset_recall": per_ds.max(),
                     "datasets": g["dataset"].nunique()})
    return pd.DataFrame(rows)


def t1_02():
    df = load("T1-02")
    p = pooled_types(df, ["isolation_forest", "rule"], ["phantom_awd"])
    ifr = p[p.method == "isolation_forest"].iloc[0]
    ru = p[p.method == "rule"].iloc[0]
    ok = ifr["recall"] >= 0.5 and ru["detected_runs"] == 0
    tex = [[LABEL[r.method], f"{r.detected_runs}/{r.total_runs}", f(r.recall), rng(r.wilson_low, r.wilson_high),
            f"{f(r.min_dataset_recall)}--{f(r.max_dataset_recall)}"] for r in p.itertuples()]
    write(p, "Tab_T1-02_phantom",
          f"T1-02: phantom\\_awd cases detected, pooled over 5 datasets (data seeds 101--105) $\\times$ 5 "
          f"model seeds ({int(ifr.distinct_cases)} distinct test cases). Wilson 95\\% interval on the distinct "
          f"cases. H2c: {verdict(ok)}.",
          pd.DataFrame(tex, columns=["Detector", "Detected (runs)", "Recall", "Wilson 95\\% CI",
                                     "Range over datasets"]))


def t2_01():
    df = load("T2-01")
    d = all_rows(df)
    rows, tex = [], []
    full = {m: ci95(by_seed(d, "combined", m)) for m in ["recall", "f1", "review_share"]}
    tex.append(["Combined (full)"] + [pm(full[m][0], full[m][1]) for m in ["recall", "f1", "review_share"]]
               + ["--", "--", "--"])
    for v in ["combined_no_registry", "combined_no_if", "combined_no_rule"]:
        r = {m: paired(by_seed(d, v, m), by_seed(d, "combined", m)) for m in ["recall", "f1", "review_share"]}
        means = {m: ci95(by_seed(d, v, m)) for m in ["recall", "f1", "review_share"]}
        for m in r:
            rows.append({"variant": v, "metric": m, "variant_mean": means[m][0], "variant_sd": means[m][1],
                         **r[m]})
        tex.append([LABEL[v]] + [pm(means[m][0], means[m][1]) for m in ["recall", "f1", "review_share"]]
                   + [f"{f(r[m]['mean_diff'])} {rng(r[m]['ci95_low'], r[m]['ci95_high'])}"
                      for m in ["recall", "f1", "review_share"]])
    out = pd.DataFrame(rows)
    reg = out[(out.variant == "combined_no_registry") & (out.metric == "recall")].iloc[0]
    nif = out[(out.variant == "combined_no_if") & (out.metric == "recall")].iloc[0]
    ok = -reg["mean_diff"] >= 0.2 and -nif["mean_diff"] >= 0.05
    out["registered_criteria_met"] = ok
    write(out, "Tab_T2-01_ablation",
          "T2-01: ablation over $n=26$ model seeds; mean $\\pm$ SD, and the paired change against the full "
          "combination with its 95\\% t-interval (df 25). Registered: removing the registry lowers recall by "
          f"$\\geq 0.2$ and removing the IF by $\\geq 0.05$: {'met' if ok else 'not met'}.",
          pd.DataFrame(tex, columns=["Variant", "Recall", "F1", "Review", "$\\Delta$ recall", "$\\Delta$ F1",
                                     "$\\Delta$ review"]),
          colspec="lrrrrrr", size=r"\scriptsize")


def t2_02():
    df = load("T2-02")
    if df is None:
        print("T2-02: no raw file (not run yet), skipped")
        return
    d = all_rows(df)
    rows, tex = [], []
    for c, g in d.groupby("contamination"):
        rec = {}
        for m, met in [("isolation_forest", "precision"), ("isolation_forest", "recall"), ("isolation_forest", "f1"),
                       ("combined", "recall"), ("combined", "review_share")]:
            x = g[(g.method == m) & (g.metric == met)]["value"]
            mean, sd, lo, hi = ci95(x)
            rec[f"{m}_{met}"] = (mean, sd, lo, hi, len(x))
            rows.append({"contamination": c, "method": m, "metric": met, "n": len(x), "mean": mean, "sd": sd,
                         "ci95_low": lo, "ci95_high": hi})
        tex.append([f(c, 2)] + [pm(rec[k][0], rec[k][1]) for k in rec])
    out = pd.DataFrame(rows)
    f1 = out[(out.method == "isolation_forest") & (out.metric == "f1")].set_index("contamination")["mean"]
    rev = out[(out.method == "combined") & (out.metric == "review_share")].set_index("contamination")["mean"]
    peak = float(f1.idxmax())
    flat = f1.max() - f1.min() < 0.05
    over = bool((rev[rev.index <= 0.05] > 0.10).any())
    ok = (not over) and (not flat) and 0.02 <= peak <= 0.05
    out["if_f1_peak_c"], out["if_f1_range"], out["registered_criteria_met"] = peak, f1.max() - f1.min(), ok
    write(out, "Tab_T2-02_contamination",
          f"T2-02: contamination fixed to each value, mean $\\pm$ SD over $n=8$ model seeds. IF F1 peaks at "
          f"$c={f(peak, 2)}$ (range {f(f1.max() - f1.min())}); review share at $c\\leq0.05$ "
          f"{'exceeds' if over else 'stays within'} 10\\%. Registered criteria: {'met' if ok else 'not met'}.",
          pd.DataFrame(tex, columns=["$c$", "IF precision", "IF recall", "IF F1", "Comb. recall", "Review"]),
          size=r"\scriptsize")


def t7_01():
    df = load("T7-01")
    d = all_rows(df)
    rows, tex = [], []
    base = by_seed(d, "combined", "recall", fraud_rate=0.05)
    ok = True
    for rate, g in d.groupby("fraud_rate"):
        rec = {}
        for m, met in [("combined", "recall"), ("combined", "precision"), ("combined", "f1"), ("rule", "f1"),
                       ("combined", "review_share")]:
            rec[(m, met)] = ci95(by_seed(g, m, met))
        drec = paired(by_seed(g, "combined", "recall"), base) if rate != 0.05 else None
        df1 = paired(by_seed(g, "combined", "f1"), by_seed(g, "rule", "f1"))
        if drec and abs(drec["mean_diff"]) > 0.15:
            ok = False
        if df1["mean_diff"] <= 0:
            ok = False
        rr = df[(df.method == "random_reference") & (df.fraud_rate == rate)]["value"].iloc[0]
        rows.append({"fraud_rate": rate, **{f"{m}_{met}_mean": v[0] for (m, met), v in rec.items()},
                     **{f"{m}_{met}_sd": v[1] for (m, met), v in rec.items()},
                     "recall_diff_vs_5pct": drec["mean_diff"] if drec else 0.0,
                     "recall_diff_ci95_low": drec["ci95_low"] if drec else float("nan"),
                     "recall_diff_ci95_high": drec["ci95_high"] if drec else float("nan"),
                     "f1_combined_minus_rule": df1["mean_diff"], "f1_diff_ci95_low": df1["ci95_low"],
                     "f1_diff_ci95_high": df1["ci95_high"], "random_pr_auc": rr,
                     "test_fraud_cases": int(g[(g.method == 'combined') & (g.metric == 'recall')]["total"].iloc[0])})
        tex.append([f"{int(round(rate * 100))}\\% ({rows[-1]['test_fraud_cases']})",
                    pm(*rec[("combined", "recall")][:2]),
                    f"{f(drec['mean_diff'])} {rng(drec['ci95_low'], drec['ci95_high'])}" if drec else "ref.",
                    pm(*rec[("combined", "precision")][:2]), pm(*rec[("combined", "f1")][:2]),
                    pm(*rec[("rule", "f1")][:2]), f"{f(100 * rec[('combined', 'review_share')][0], 1)}\\%"])
    out = pd.DataFrame(rows)
    out["registered_criteria_met"] = ok
    write(out, "Tab_T7-01_fraud_rate",
          "T7-01: test-set results at three fraud rates (fraud cases in the test set in brackets), mean "
          "$\\pm$ SD over $n=5$ model seeds; recall change against 5\\% paired by seed with its 95\\% "
          f"t-interval. Registered (change $\\leq 0.15$ and combined F1 $>$ rule F1 at every rate): "
          f"{'met' if ok else 'not met'}.",
          pd.DataFrame(tex, columns=["Fraud rate", "Comb. recall", "$\\Delta$ vs 5\\%", "Comb. precision",
                                     "Comb. F1", "Rule F1", "Review"]),
          size=r"\scriptsize")


def t7_02():
    df = load("T7-02")
    d = all_rows(df)
    rows, tex = [], []
    med = df[df.metric == "honest_median_t_ha"].set_index("dataset")["value"]
    for ds, g in d.groupby("dataset"):
        r = {met: ci95(by_seed(g, "combined", met)) for met in ["f1", "recall", "pr_auc", "review_share"]}
        rf1 = ci95(by_seed(g, "rule", "f1"))
        rows.append({"dataset": ds, **{f"combined_{k}_mean": v[0] for k, v in r.items()},
                     **{f"combined_{k}_sd": v[1] for k, v in r.items()}, "rule_f1_mean": rf1[0],
                     "honest_median_t_ha": med[ds]})
        tex.append([ds, pm(r["f1"][0], r["f1"][1]), pm(r["recall"][0], r["recall"][1]),
                    f(r["pr_auc"][0]), f"{f(100 * r['review_share'][0], 1)}\\%", f(rf1[0]), f(med[ds], 3)])
    out = pd.DataFrame(rows)
    between = float(out["combined_f1_mean"].std(ddof=1))
    h1 = bool(((med >= 1.54) & (med <= 4.82)).all())
    pt = pooled_types(df, ["rule", "isolation_forest", "registry", "combined"], FRAUD_TYPES)
    ph = pt[(pt.method == "isolation_forest") & (pt.fraud_type == "phantom_awd")].iloc[0]
    h2c = ph["recall"] >= 0.5 and pt[(pt.method == "rule") & (pt.fraud_type == "phantom_awd")]["detected_runs"].iloc[0] == 0
    sl = pt[pt.fraud_type == "slight_inflation"]
    h2d = bool((sl["recall"] < 0.2).all())
    ok = between <= 0.08 and h1 and h2c and h2d
    out["between_dataset_sd_f1"], out["H1_supported"], out["H2c_supported"], out["H2d_supported"] = between, h1, h2c, h2d
    out["registered_criteria_met"] = ok
    tex.append(["SD between datasets", f(between), "", "", "", "", ""])
    write(out, "Tab_T7-02_datasets",
          "T7-02: five regenerated datasets (data seeds 101--105), mean $\\pm$ SD over $n=5$ model seeds per "
          f"dataset, and the honest median credit (t CO$_2$e/ha). Between-dataset SD of combined F1 "
          f"{f(between)} (registered limit 0.08). H1: {verdict(h1)}; H2c: {verdict(h2c)}; H2d: {verdict(h2d)}.",
          pd.DataFrame(tex, columns=["Dataset", "Comb. F1", "Comb. recall", "PR-AUC", "Review", "Rule F1",
                                     "Honest median"]),
          size=r"\scriptsize")

    tex = []
    piv = pt.set_index(["fraud_type", "method"])
    for ft in FRAUD_TYPES:
        cells = [ft.replace("_", r"\_") + f" ({int(piv.loc[(ft, 'combined'), 'distinct_cases'])})"]
        for m in ["rule", "isolation_forest", "registry", "combined"]:
            r = piv.loc[(ft, m)]
            cells.append(f"{f(r.recall, 2)} {rng(r.wilson_low, r.wilson_high, 2)}")
        tex.append(cells)
    write(pt, "Tab_T7-02_per_type",
          "T7-02: recall per fraud type pooled over 5 datasets $\\times$ 5 model seeds, with Wilson 95\\% "
          "intervals on the distinct test cases (in brackets). Each type is scored against the honest reports.",
          pd.DataFrame(tex, columns=["Fraud type (cases)", "Rule", "Isolation Forest", "Registry", "Combined"]),
          size=r"\scriptsize")


def t7_03():
    df = load("T7-03")
    if df is None:
        print("T7-03: no raw file (not run yet), skipped")
        return
    med = df[df.metric == "median_credit_t_ha"].pivot(index="dataset", columns="method", values="value")
    bias = df[df.metric.str.startswith("bias_pct")].pivot(index="dataset", columns="method", values="value")
    out = med.add_suffix("_median_t_ha").join(bias.add_suffix("_bias_pct")).reset_index()
    closer = (bias["tier2"].abs() < bias["tier1"].abs())
    ok = bool(closer.all())
    out["tier2_closer"] = closer.to_numpy()
    tex = [[r.dataset, f(r.tier1_median_t_ha, 2), f(r.tier2_median_t_ha, 2), f(r.field_study_median_t_ha, 2),
            f"{f(r.tier1_bias_pct, 1)}\\%", f"{f(r.tier2_bias_pct, 1)}\\%"] for r in out.itertuples()]
    b1, b2 = ci95(bias["tier1"]), ci95(bias["tier2"])
    tex.append(["Mean bias [95\\% CI]", "", "", "", f"{f(b1[0], 1)}\\% {rng(b1[2], b1[3], 1)}",
                f"{f(b2[0], 1)}\\% {rng(b2[2], b2[3], 1)}"])
    out["tier1_mean_bias"], out["tier2_mean_bias"] = b1[0], b2[0]
    out["tier1_bias_ci_low"], out["tier1_bias_ci_high"] = b1[2], b1[3]
    out["tier2_bias_ci_low"], out["tier2_bias_ci_high"] = b2[2], b2[3]
    write(out, "Tab_T7-03_factors",
          "T7-03: median credits of the honest reports (t CO$_2$e/ha/season) under three emission-factor sets "
          "and the bias of Tier~1 and Tier~2 against the field-study set; the field-study set keeps the IPCC "
          f"single-drainage factor (DEVIATIONS D06). H1b ($|$Tier 2 bias$|<|$Tier 1 bias$|$ in 5/5): "
          f"{verdict(ok)} ({int(closer.sum())}/5).",
          pd.DataFrame(tex, columns=["Dataset", "Tier 1", "Tier 2", "Field study", "Bias Tier 1", "Bias Tier 2"]),
          size=r"\scriptsize")


def rq1():
    df = load("T7-02")
    med = df[df.metric == "honest_median_t_ha"]["value"]
    bases = [("Simulated honest median, Tier 2 (T7-02)", med.min(), med.max())]
    t3 = load("T7-03")
    if t3 is not None:
        m = t3[t3.metric == "median_credit_t_ha"].groupby("method")["value"]
        bases.append(("Same reports, Tier 1 factors (T7-03)", m.min()["tier1"], m.max()["tier1"]))
        bases.append(("Same reports, field-study factors (T7-03)", m.min()["field_study"], m.max()["field_study"]))
    rows, tex = [], []
    for name, lo, hi in bases:
        for src, price, key in PRICES:
            rows.append({"credit_basis": name, "credits_low_t_ha": lo, "credits_high_t_ha": hi,
                         "price_source": src, "price_bibkey": key, "price_usd_per_t": price,
                         "income_low_usd_ha": lo * price, "income_high_usd_ha": hi * price})
            tex.append([name, f"{f(lo, 2)}--{f(hi, 2)}", f"{src.replace('$', chr(92) + '$')} \\cite{{{key}}}",
                        f"{price:.2f}",
                        f"{f(lo * price, 2)}--{f(hi * price, 2)}"])
    out = pd.DataFrame(rows)
    h1 = bool(((med >= 1.54) & (med <= 4.82)).all())
    out["H1_supported"] = h1
    write(out, "Tab_T7-02_income",
          "RQ1: income per hectare per season = credits (range of the medians over data seeds 101--105) "
          f"$\\times$ credit price. H1 (honest median within 1.54--4.82 t/ha): {verdict(h1)}.",
          pd.DataFrame(tex, columns=["Credit basis", "t CO$_2$e/ha", "Price source", "US\\$/t", "US\\$/ha"]),
          colspec="p{0.28\\linewidth}rp{0.3\\linewidth}rr", size=r"\scriptsize")


def error_cases():
    """3-5 typical misses and false alarms of the combined detector (T1-01 config, model seed 1)."""
    risk = pd.read_csv(RAW / "risk_scores.csv")
    data = pd.read_csv(DATA)
    t = data.merge(risk, on="report_id")
    t = t[t["split"] == "test"]
    thr = float(risk["risk_threshold"].iloc[0])
    ph = t[t.fraud_type == "phantom_awd"]
    ph_miss = ph[ph.flag == 0].sort_values("logs_per_day", ascending=False)
    ph_hit = ph[ph.flag == 1]
    m0 = ph_miss.iloc[0]                                   # the case shown in the table
    near = ph_hit[ph_hit.logs_per_day >= m0.logs_per_day]  # caught despite logs at least as dense
    other_miss = ph_miss.iloc[1:]
    why_phantom = (
        f"Claim at the AWD formula (ratio {m0.claim_vs_formula:.2f}), so rule and registry are silent and only the IF "
        f"can see it; phantom IF scores sit close to the threshold ({ph.risk_score.min():.3f}-{ph.risk_score.max():.3f} "
        f"vs {thr:.3f}) and log density alone does not separate caught from missed cases"
        + (f" ({near.iloc[0].report_id} at {near.iloc[0].logs_per_day:.3f} logs/day was caught" if len(near) else "")
        + (f"; {other_miss.iloc[0].report_id} at {other_miss.iloc[0].logs_per_day:.3f} was also missed)"
           if len(other_miss) else (")" if len(near) else "")))
    picks = []

    def take(mask, order, why, n=1, asc=True):
        c = t[mask].sort_values(order, ascending=asc).head(n)
        for _, r in c.iterrows():
            picks.append({**r[["report_id", "fraud_type", "season", "season_rain_mm", "claim_vs_formula",
                               "area_ratio", "logs_per_day", "risk_score", "flag_rule", "flag_ai",
                               "flag_registry", "flag"]].to_dict(), "outcome": "missed" if r.is_fraud else
                          "false alarm", "why": why})

    miss = (t.is_fraud == 1) & (t.flag == 0)
    fa = (t.is_fraud == 0) & (t.flag == 1)
    take(miss & (t.fraud_type == "slight_inflation"), "claim_vs_formula",
         "Dry season (rain factor 1) puts the honest base above the formula; +10-20% keeps the ratio below 1.5 and inside the honest range; no registry signal", asc=False)
    take(miss & (t.fraud_type == "inflated_claim"), "claim_vs_formula",
         "Wet season lowers the honest base (rain factor < 1), so even a 1.6-3x inflation ends below the 1.5 ratio; features otherwise normal",
         asc=False)
    take(miss & (t.fraud_type == "phantom_awd"), "logs_per_day",
         why_phantom, asc=False)
    take(fa & (t.flag_registry == 1) & (t.flag_rule == 0) & (t.flag_ai == 0), "risk_score",
         "Honest original whose evidence hash was reused by a duplicate_evidence report: the registry flags both by design", asc=False)
    take(fa & (t.flag_ai == 1) & (t.flag_registry == 0), "risk_score",
         "Honest but unusual: large field and sparse water logs, which the IF reads like phantom_awd", asc=False)
    out = pd.DataFrame(picks)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    out.to_csv(PROCESSED / "T1-01_error_cases.csv", index=False)
    tex = [[r.report_id, r.fraud_type, r.outcome, f(r.claim_vs_formula, 2), f(r.logs_per_day, 3),
            f(r.season_rain_mm, 0), f(r.risk_score, 3), f"{int(r.flag_rule)}/{int(r.flag_ai)}/{int(r.flag_registry)}"]
           for r in out.itertuples()]
    write(out, "Tab_T1-01_error_cases",
          "Error analysis: typical misses and false alarms of the combined detector on the test set (T1-01 "
          "configuration, model seed 1, IF threshold "
          f"{f(thr, 3)}). Flags: rule/IF/registry.",
          pd.DataFrame(tex, columns=["Report", "Type", "Outcome", "Claim/formula", "Logs/day", "Rain (mm)",
                                     "Risk", "Flags"]),
          size=r"\scriptsize")


# ----------------------------------------------------------------------------- figures
def fig_t1_01():
    d = all_rows(load("T1-01"), ["f1"])
    methods = ["rule", "rule_tuned", "isolation_forest", "registry", "combined"]
    names = ["Rule\n1.5", "Rule\ntuned", "IF", "Registry", "Combined"]
    fig, ax = setup("single")
    r = np.random.default_rng(0)
    for x0, m in enumerate(methods):
        i = STYLE[m]
        v = d[d.method == m]["value"].to_numpy()
        ax.scatter(x0 + r.uniform(-0.1, 0.1, len(v)) - 0.12, v, s=10, alpha=0.6, color=COLORS[i],
                   marker=MARKERS[i], linewidths=0)
        mean, sd, lo, hi = ci95(v)
        ax.errorbar(x0 + 0.15, mean, yerr=[[mean - lo], [hi - mean]], fmt=MARKERS[i], color=COLORS[i],
                    capsize=2, markersize=5)
    ax.set_xticks(range(len(methods)), names)
    ax.set_ylabel("F1 on the test set")
    ax.set_ylim(0, 0.75)
    ax.text(0.01, 0.98, "dots: model seeds (n = 5); marker: mean ± 95% CI", transform=ax.transAxes,
            ha="left", va="top", fontsize=6, color=GREY)
    save(fig, "Fig_T1-01_f1_by_method")


def fig_t2_02():
    df = load("T2-02")
    if df is None:
        print("T2-02: no raw file (not run yet), skipped")
        return
    d = all_rows(df)
    series = [("isolation_forest", "precision", "IF precision"), ("isolation_forest", "recall", "IF recall"),
              ("isolation_forest", "f1", "IF F1"), ("combined", "review_share", "Review share (combined)")]
    fig, ax = setup("single")
    for i, (m, met, lab) in enumerate(series):
        g = d[(d.method == m) & (d.metric == met)].groupby("contamination")["value"]
        st = g.apply(lambda x: pd.Series(ci95(x), index=["mean", "sd", "lo", "hi"])).unstack()
        ax.plot(st.index, st["mean"], color=COLORS[i], marker=MARKERS[i], linestyle=LINES[i], label=lab)
        ax.fill_between(st.index, st["lo"], st["hi"], color=COLORS[i], alpha=0.15, linewidth=0)
    ax.axhline(0.10, color=GREY, linewidth=0.6, linestyle=":")
    ax.text(0.035, 0.105, "10% review share", fontsize=6, color=GREY, ha="center", va="bottom")
    ax.set_xlabel("Contamination $c$ (fixed)")
    ax.set_ylabel("Value on the test set")
    ax.set_ylim(0, 1)
    ax.legend(loc="upper right", fontsize=6)
    ax.text(0.01, 0.99, "n = 8 model seeds per point; bands: 95% CI", transform=ax.transAxes, ha="left",
            va="top", fontsize=6, color=GREY)
    save(fig, "Fig_T2-02_contamination")


def fig_t7_02():
    pt = pooled_types(load("T7-02"), ["rule", "isolation_forest", "registry", "combined"], FRAUD_TYPES)
    methods = ["rule", "isolation_forest", "registry", "combined"]
    fig, ax = setup("double", height_ratio=0.32)
    w = 0.18
    for j, m in enumerate(methods):
        i = STYLE[m]
        g = pt[pt.method == m].set_index("fraud_type").loc[FRAUD_TYPES]
        x = np.arange(len(FRAUD_TYPES)) + (j - 1.5) * w
        ax.errorbar(x, g["recall"], yerr=[(g["recall"] - g["wilson_low"]).clip(lower=0),
                                          (g["wilson_high"] - g["recall"]).clip(lower=0)],
                    fmt=MARKERS[i], color=COLORS[i], capsize=1.5, markersize=4, linestyle="none",
                    label=LABEL[m].replace(" checks", ""))
    ax.set_xticks(range(len(FRAUD_TYPES)), [t.replace("_", " ") for t in FRAUD_TYPES])
    ax.set_ylabel("Recall (pooled)")
    ax.set_ylim(-0.03, 1.05)
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.18))
    ax.text(0.995, 0.5, "5 datasets × 5 seeds;\nbars: Wilson 95% CI", transform=ax.transAxes, ha="right",
            va="center", fontsize=6, color=GREY)
    save(fig, "Fig_T7-02_recall_by_type")


TABLE = {"T1-01": t1_01, "T1-02": t1_02, "T2-01": t2_01, "T2-02": t2_02, "T7-01": t7_01, "T7-02": t7_02,
         "T7-03": t7_03, "RQ1": rq1, "errors": error_cases}
FIGURE = {"T1-01": fig_t1_01, "T2-02": fig_t2_02, "T7-02": fig_t7_02}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=["table", "figure"])
    ap.add_argument("what")
    a = ap.parse_args()
    (TABLE if a.kind == "table" else FIGURE)[a.what]()


if __name__ == "__main__":
    main()
