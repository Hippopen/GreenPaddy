"""SCFF27 Q2a (P-18, P-19, P-21): how strong must an anomaly be before our checks catch it?

    python scripts/paper/scff_q2a_anomalies.py                 # full run: 200 seeds, tables, figures, log
    python scripts/paper/scff_q2a_anomalies.py --seeds 1-5     # quick pilot
    python scripts/paper/scff_q2a_anomalies.py --export 7 0.10 inflated_claim 2.0   # write one labelled set
    python scripts/paper/scff_q2a_anomalies.py --verify        # rebuild every set and compare SHA-256

Base records. The 73 measured site-seasons of Vo et al. 2020, through the E1 standard table (Dat's
scripts/paper/scff_e1_false_alarms.py). Each record's claim is built with the system formula
claim_per_ha = rate x days x (1 - SF) x 28/1000 (SF 0.55), and its expected value under each factor set
as factor x days x (1 - SF) x 28/1000, exactly as in E1. Records stay unchanged on disk; anomalies are
SYNTHETIC, injected into copies, and every injected row carries its type and strength (configs/SCFF_Q2a.yaml,
Data/cards/anomalies.md). Unmodified real records are the negatives.

Each labelled set = one seed x rate x type x strength. Rows are drawn per (seed, rate) only, so every
type and strength is applied to the same rows (common random numbers).

Detectors (P-19):
  rule      claim / expected > 1.5 per factor set (Tier 2 national = main, Tier 1, field study); all 73 rows.
  registry  duplicate evidence ID (later use flagged) and duplicate field-season key (site, season, year;
            year_proxy until P-36); all 73 rows. The key without year is reported separately.
  IF        Isolation Forest on [claim_per_ha, claim_vs_formula (Tier 2), days]. Per seed the sites are split
            in half (grouped by site): fit on the validation half WITHOUT labels, contamination chosen by F1
            on the validation half, results on the test half only. Labels never reach fit().
  combined  rule (Tier 2) or registry or IF, on the test half.

Outputs: Data/derived/anomalies_field/{base_records.csv, injections.csv.gz, sets_manifest.csv},
results/raw/SCFF_Q2a_runs.csv.gz, results/tables/Tab_SCFF_Q2a_*.{csv,tex},
results/figures/Fig_SCFF_Q2a_*.{pdf,png}, results/logs/SCFF_Q2a_check.txt.
"""
import argparse
import hashlib
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.ensemble import IsolationForest
from sklearn.model_selection import GroupShuffleSplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "paper"))
sys.path.insert(0, str(ROOT / "scripts"))
import scff_e1_false_alarms as e1  # noqa: E402  (Dat's E1: standard table, factor sets)

CONFIG = ROOT / "configs" / "SCFF_Q2a.yaml"
DERIVED = ROOT / "Data" / "derived" / "anomalies_field"
OUT_RAW = ROOT / "results" / "raw" / "SCFF_Q2a_runs.csv.gz"
TAB_DIR = ROOT / "results" / "tables"
OUT_LOG = ROOT / "results" / "logs" / "SCFF_Q2a_check.txt"

TYPE_CODE = {"inflated_claim": 1, "phantom_awd": 2, "duplicate_evidence": 3, "duplicate_field_season": 4}
FS_KEYS = {"tier2": "Tier 2 (national)", "tier1": "Tier 1", "field_study": "Field study"}
SET_COLS = ["row_id", "site", "region", "zone", "season", "year_proxy", "days", "ch4_rate",
            "claim_per_ha", "regime_claimed", "regime_true", "evidence_id", "submit_order",
            "uncertain_total", "label", "strength", "source_row_id"]


# ----------------------------------------------------------------------------- base records
def load_config():
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def factor_maps():
    """{key: {region: {season: ef}}} for the three main E1 factor sets."""
    cfg = yaml.safe_load(e1.CONFIG.read_text(encoding="utf-8"))
    return {k: e1.region_map(cfg["factor_sets"][k]["ef"]) for k in FS_KEYS}, cfg["rule_threshold"]


def base_records(cfg):
    """The 73 real records with the system claim, a synthetic evidence ID and the field-season key."""
    std = e1.standard_table([])
    std = std[std.dataset == "vo2020"].reset_index(drop=True)
    sf, gwp = cfg["base"]["sf_claim"], cfg["base"]["gwp_ch4"]
    b = pd.DataFrame({
        "row_id": np.arange(len(std)),
        "site": std.site, "region": std.region, "zone": std.zone, "season": std.season,
        "days": std.days.astype(int), "ch4_rate": std.ch4_rate.astype(float),
        "uncertain_total": std.uncertain_total.astype(bool), "source_ref": std.source_ref,
    })
    # year is empty until P-36; repeated (site, season) rows are different years (card, known issue 2),
    # so the occurrence number within (site, season) stands in for the year in the registry key.
    b["year_proxy"] = b.groupby(["site", "season"]).cumcount() + 1
    b["claim_per_ha"] = b.ch4_rate * b.days * (1 - sf) * gwp / 1000
    b["regime_claimed"] = "multiple_drainage"
    b["regime_true"] = "multiple_drainage"   # E1 assumption: honest fields achieve the SF they claim
    # Synthetic stand-in for the IPFS hash of a record's evidence: the real data has no evidence files.
    b["evidence_id"] = [hashlib.sha256(f"vo2020|{r}|{s}|{se}|{y}".encode()).hexdigest()[:16]
                        for r, s, se, y in zip(b.source_ref, b.site, b.season, b.year_proxy)]
    b["submit_order"] = b.row_id.astype(float)
    b["label"], b["strength"], b["source_row_id"] = "none", 1.0, -1
    return b


def add_expected(d, fmaps, sf, gwp):
    for k, ef in fmaps.items():
        f = np.array([ef[r][s] for r, s in zip(d.region, d.season)])
        d[f"ratio_{k}"] = d.claim_per_ha / (f * d.days * (1 - sf) * gwp / 1000)
    return d


# ----------------------------------------------------------------------------- injection (P-18)
def n_inject(n, rate):
    return int(round(rate * n))


def chosen_rows(n, seed, rate):
    rng = np.random.default_rng([seed, int(round(rate * 1000))])
    return np.sort(rng.choice(n, size=n_inject(n, rate), replace=False))


def inject(base, seed, rate, atype, k):
    """One labelled set. Returns (set, injection log rows). The base frame is never modified."""
    d = base.copy()
    rows = chosen_rows(len(d), seed, rate)
    others = np.setdiff1d(d.row_id.to_numpy(), rows)
    rng = np.random.default_rng([seed, int(round(rate * 1000)), TYPE_CODE[atype]])
    log = []
    for i in rows:
        rec = {"seed": seed, "rate": rate, "type": atype, "strength": k, "row_id": int(i), "source_row_id": -1}
        if atype == "inflated_claim":
            rec["claim_before"] = d.at[i, "claim_per_ha"]
            d.at[i, "claim_per_ha"] *= k
            rec["claim_after"] = d.at[i, "claim_per_ha"]
        elif atype == "phantom_awd":
            d.at[i, "regime_true"] = "flooded"          # claimed cut never happened; numbers unchanged
        elif atype == "duplicate_evidence":
            src = int(rng.choice(others))
            d.at[i, "evidence_id"] = base.at[src, "evidence_id"]
            d.at[i, "submit_order"] = base.at[src, "submit_order"] + 0.5   # reused after the original
            rec["source_row_id"] = src
        elif atype == "duplicate_field_season":
            o = base.loc[others]
            pool = o[(o.region == d.at[i, "region"]) & (o.season == d.at[i, "season"])]
            if pool.empty:
                pool = o[o.season == d.at[i, "season"]]
            src = int(rng.choice(pool.row_id.to_numpy()))
            for c in ["site", "region", "zone", "year_proxy"]:
                d.at[i, c] = base.at[src, c]
            d.at[i, "submit_order"] = base.at[src, "submit_order"] + 0.5
            rec["source_row_id"] = src
        else:
            raise ValueError(atype)
        d.at[i, "label"], d.at[i, "strength"] = atype, k
        d.at[i, "source_row_id"] = rec["source_row_id"]
        log.append(rec)
    return d, log


def set_hash(d):
    return hashlib.sha256(d[SET_COLS].round(10).to_csv(index=False, lineterminator="\n").encode()).hexdigest()


# ----------------------------------------------------------------------------- detectors (P-19)
def registry_flags(d):
    order = d.sort_values(["submit_order", "row_id"]).index
    s = d.loc[order]
    ev = s.evidence_id.duplicated(keep="first").reindex(d.index).to_numpy()
    fs = s.duplicated(["site", "season", "year_proxy"], keep="first").reindex(d.index).to_numpy()
    fs_noyear = s.duplicated(["site", "season"], keep="first").reindex(d.index).to_numpy()
    return ev, fs, fs_noyear


def if_features(d, extended=False):
    X = d[["claim_per_ha", "ratio_tier2", "days"]].to_numpy(dtype=float)
    if extended:
        dummies = pd.get_dummies(d[["season", "region"]].astype(str)).reindex(
            columns=[f"season_{s}" for s in e1.SEASONS] + [f"region_{r}" for r in e1.REGIONS], fill_value=0)
        X = np.hstack([X, dummies.to_numpy(dtype=float)])
    return X


def f1_rec(y, p):
    tp = int((y & p).sum())
    prec = tp / p.sum() if p.sum() else 0.0
    rec = tp / y.sum() if y.sum() else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return f1, rec


def isolation_forest(d, y, va, te, seed, icfg, extended=False):
    """Fit on validation rows without labels; choose the threshold by validation F1; flag test rows."""
    X = if_features(d, extended)
    m = IsolationForest(n_estimators=icfg["n_estimators"], max_samples=icfg["max_samples"],
                        random_state=seed, n_jobs=1).fit(X[va])          # no y here
    s_va, s_te = -m.score_samples(X[va]), -m.score_samples(X[te])        # higher = more anomalous
    best = None
    for c in icfg["contamination_grid"]:
        thr = np.quantile(s_va, 1 - c)        # = sklearn's offset_ for contamination c on the fit rows
        f1, rec = f1_rec(y[va], s_va > thr)
        if best is None or (f1, rec, -c) > (best[0], best[1], -best[2]):
            best = (f1, rec, c, thr)
    return s_te > best[3], best[2]


def site_split(d, seed, share):
    gss = GroupShuffleSplit(n_splits=1, test_size=1 - share, random_state=seed)
    va, te = next(gss.split(d, groups=d.site))
    return np.sort(va), np.sort(te)


def score(name, fs, flags, y, base_flag, rows, meta):
    p, yy = flags[rows], y[rows]
    neg = ~yy
    out = dict(meta, detector=name, factor_set=fs, n_rows=int(len(rows)), n_pos=int(yy.sum()),
               tp=int((p & yy).sum()), n_neg=int(neg.sum()), fp=int((p & neg).sum()))
    out["recall"] = out["tp"] / out["n_pos"] if out["n_pos"] else np.nan
    out["false_alarm_rate"] = out["fp"] / out["n_neg"] if out["n_neg"] else np.nan
    out["precision"] = out["tp"] / p.sum() if p.sum() else np.nan
    if base_flag is not None:   # rule only: recall on injected rows the rule did NOT flag before injection
        fresh = yy & ~base_flag[rows]
        out["n_pos_fresh"] = int(fresh.sum())
        out["recall_fresh"] = (p & fresh).sum() / fresh.sum() if fresh.sum() else np.nan
    return out


def run_set(d, base_rule, seed, icfg, th, split_share, meta):
    y = (d.label != "none").to_numpy()
    all_rows = np.arange(len(d))
    va, te = site_split(d, seed, split_share)
    res = []
    rule = {}
    for k in FS_KEYS:
        rule[k] = (d[f"ratio_{k}"] > th).to_numpy()
        res.append(score("rule", k, rule[k], y, base_rule[k], all_rows, meta))
    ev, fsk, fs_noyear = registry_flags(d)
    reg = ev | fsk
    res.append(score("registry", "", reg, y, None, all_rows, meta))
    res.append(score("registry_evidence", "", ev, y, None, all_rows, meta))
    res.append(score("registry_field_season", "", fsk, y, None, all_rows, meta))
    res.append(score("registry_field_season_no_year", "", fs_noyear, y, None, all_rows, meta))
    if_te, c = isolation_forest(d, y, va, te, seed, icfg)
    if_flag = np.zeros(len(d), bool)
    if_flag[te] = if_te
    res.append(dict(score("isolation_forest", "", if_flag, y, None, te, meta), contamination=c))
    if_te2, c2 = isolation_forest(d, y, va, te, seed, icfg, extended=True)
    if_flag2 = np.zeros(len(d), bool)
    if_flag2[te] = if_te2
    res.append(dict(score("isolation_forest_onehot", "", if_flag2, y, None, te, meta), contamination=c2))
    comb = rule["tier2"] | reg | if_flag
    res.append(score("combined", "tier2", comb, y, None, te, meta))
    res.append(score("rule_test_half", "tier2", rule["tier2"], y, base_rule["tier2"], te, meta))
    return res


# ----------------------------------------------------------------------------- summaries (P-21)
def parse_seeds(text):
    out = []
    for part in str(text).split(","):
        a, _, b = part.strip().partition("-")
        out += list(range(int(a), int(b) + 1)) if b else [int(a)]
    return out


def summarise(runs):
    keys = ["rate", "type", "strength", "detector", "factor_set"]
    g = runs.groupby(keys, dropna=False)
    agg = {}
    for m in ["recall", "recall_fresh", "false_alarm_rate", "precision"]:
        agg[f"{m}_mean"] = g[m].mean()
        agg[f"{m}_sd"] = g[m].std()
        agg[f"{m}_p025"] = g[m].quantile(0.025)
        agg[f"{m}_p975"] = g[m].quantile(0.975)
    agg["pooled_recall"] = g.tp.sum() / g.n_pos.sum()
    agg["pooled_false_alarm_rate"] = g.fp.sum() / g.n_neg.sum()
    agg["n_sets"] = g.size()
    return pd.DataFrame(agg).reset_index()


def population_rule(base, th):
    """Exact share of the 73 records the rule flags after x k (no sampling): the curve the seeds estimate."""
    rows = []
    for k in FS_KEYS:
        r = base[f"ratio_{k}"]
        for s in [1.0, 1.1, 1.2, 1.5, 2.0, 3.0]:
            rows.append({"factor_set": k, "strength": s, "share_flagged": float((r * s > th).mean()),
                         "flagged": int((r * s > th).sum())})
        rows.append({"factor_set": k, "strength": "min k to flag every record",
                     "share_flagged": float(th / r.min()), "flagged": len(r)})
    return pd.DataFrame(rows)


def fmt(m, lo, hi, pct=True):
    if pd.isna(m):
        return "--"
    f = (lambda v: f"{100 * v:.0f}") if pct else (lambda v: f"{v:.2f}")
    return f"{f(m)} ({f(lo)}--{f(hi)})"


KS = [1.0, 1.1, 1.2, 1.5, 2.0, 3.0]


def pick(s, det, fs, k, t="inflated_claim"):
    """Summary row; k = 1 is the phantom AWD set, which changes no number the detectors see."""
    if k == 1.0:
        t = "phantom_awd"
    r = s[(s.type == t) & (s.strength == k) & (s.detector == det) & (s.factor_set.fillna("") == fs)]
    return r.iloc[0]


def write_tables(summ, pop, base_far, rate):
    """False alarms: the rule and the registry do not depend on the injected rows, so their rate is the
    exact rate on the unmodified records. Isolation Forest (and combined) choose their contamination with
    the validation labels, so their false alarms are taken from the SAME sets as their recall."""
    TAB_DIR.mkdir(parents=True, exist_ok=True)
    summ.to_csv(TAB_DIR / "Tab_SCFF_Q2a_summary.csv", index=False)
    pop.to_csv(TAB_DIR / "Tab_SCFF_Q2a_rule_population.csv", index=False)
    s = summ[summ.rate == rate]

    def row(label, det, fs, metric):
        cells = []
        for k in KS:
            r = pick(s, det, fs, k)
            cells.append(fmt(r[f"{metric}_mean"], r[f"{metric}_p025"], r[f"{metric}_p975"]))
        return f"{label} & " + " & ".join(cells) + r" \\"

    lines = [
        r"\multicolumn{7}{l}{\emph{Rule, recall (false alarms at $k$=1)}} \\",
        row("\\quad Tier 2 (national)", "rule", "tier2", "recall"),
        row("\\quad Tier 1", "rule", "tier1", "recall"),
        row("\\quad Field study", "rule", "field_study", "recall"),
        r"\multicolumn{7}{l}{\emph{Rule, recall on rows it did not flag before injection}} \\",
        row("\\quad Tier 2 (national)", "rule", "tier2", "recall_fresh"),
        row("\\quad Tier 1", "rule", "tier1", "recall_fresh"),
        row("\\quad Field study", "rule", "field_study", "recall_fresh"),
        r"\multicolumn{7}{l}{\emph{Isolation Forest (test half)}} \\",
        row("\\quad Recall", "isolation_forest", "", "recall"),
        row("\\quad False alarms, same sets", "isolation_forest", "", "false_alarm_rate"),
        r"\multicolumn{7}{l}{\emph{Combined: rule (Tier 2), registry or Isolation Forest (test half)}} \\",
        row("\\quad Recall", "combined", "tier2", "recall"),
        row("\\quad False alarms, same sets", "combined", "tier2", "false_alarm_rate"),
    ]
    tex = [
        r"% Generated by scripts/paper/scff_q2a_anomalies.py -- do not edit by hand.",
        r"\begin{table}[t]",
        r"\centering",
        r"\caption{Share (\%) of injected claim inflations flagged, by strength $k$, at a "
        f"{100 * rate:.0f}\\,\\% injection share; mean over 200 seeds (2.5--97.5th percentiles). "
        r"$k$=1 is an injection that changes no number (phantom AWD), so its recall equals the false-alarm "
        r"rate. Rule rows use all 73 Vo et al.\ 2020 records; Isolation Forest and combined use the test half "
        r"of the sites. Anomalies are synthetic, on real records.}",
        r"\label{tab:q2a-recall}",
        r"\scriptsize",
        r"\setlength{\tabcolsep}{3pt}",
        r"\begin{tabular}{lcccccc}",
        r"\hline",
        r" & $k$=1 & 1.1 & 1.2 & 1.5 & 2 & 3 \\",
        r"\hline",
        *lines,
        r"\hline",
        r"\end{tabular}",
        r"\end{table}",
    ]
    (TAB_DIR / "Tab_SCFF_Q2a_recall.tex").write_text("\n".join(tex) + "\n", encoding="utf-8")

    types = [("inflated_claim", 1.5, r"Inflated claim ($k$=1.5)"), ("inflated_claim", 2.0, r"Inflated claim ($k$=2)"),
             ("phantom_awd", 1.0, "Phantom AWD"), ("duplicate_evidence", 1.0, "Duplicate evidence"),
             ("duplicate_field_season", 1.0, "Duplicate field-season")]
    dets = [("rule", "tier2"), ("registry", ""), ("isolation_forest", ""), ("combined", "tier2")]
    lines = []
    for t, k, lab in types:
        cells, fa = [], []
        for det, fs in dets:
            r = s[(s.type == t) & (s.strength == k) & (s.detector == det) & (s.factor_set.fillna("") == fs)].iloc[0]
            cells.append(fmt(r.recall_mean, r.recall_p025, r.recall_p975))
            fa.append(f"{100 * r.false_alarm_rate_mean:.0f}")
        lines.append(f"{lab} & " + " & ".join(f"{c} [{f}]" for c, f in zip(cells, fa)) + r" \\")
    nf = base_far[base_far.detector == "registry_field_season_no_year"].iloc[0]
    tex = [
        r"% Generated by scripts/paper/scff_q2a_anomalies.py -- do not edit by hand.",
        r"\begin{table}[t]",
        r"\centering",
        f"\\caption{{Recall (\\%) per injected anomaly type and detector at a {100 * rate:.0f}\\,\\% injection share, "
        r"mean over 200 seeds (2.5--97.5th percentiles); false-alarm rate on the unmodified records of the same "
        r"sets in brackets. Registry = duplicate evidence ID or duplicate field-season key (site, season, year). "
        f"Keyed without the year, the field-season check alone flags {int(round(nf.false_alarm_rate_mean * 73))} of "
        r"the 73 unmodified records. Anomalies are synthetic, on real records.}",
        r"\label{tab:q2a-types}",
        r"\scriptsize",
        r"\setlength{\tabcolsep}{2pt}",
        r"\begin{tabular}{lcccc}",
        r"\hline",
        r"Injected type & Rule (Tier 2) & Registry & Isolation Forest & Combined \\",
        r"\hline",
        *lines,
        r"\hline",
        r"\end{tabular}",
        r"\end{table}",
    ]
    (TAB_DIR / "Tab_SCFF_Q2a_types.tex").write_text("\n".join(tex) + "\n", encoding="utf-8")


def make_figures(summ, base_far, pop, rate):
    from paper_style import COLORS, GREY, LINES, MARKERS, save, setup
    s = summ[summ.rate == rate]

    # Figure 1: share flagged vs strength; k = 1 (phantom AWD, no number changed) = false alarms
    fig, ax = setup("single", height_ratio=0.80)
    series = [("rule", "tier2", "Rule, Tier 2"), ("rule", "tier1", "Rule, Tier 1"),
              ("rule", "field_study", "Rule, field study"), ("isolation_forest", "", "Isolation Forest")]
    for j, (det, fs, lab) in enumerate(series):
        rows = [pick(s, det, fs, k) for k in KS]
        m, lo, hi = (np.array([r[c] for r in rows]) * 100 for c in ("recall_mean", "recall_p025", "recall_p975"))
        xs = np.array(KS) * (1 + 0.012 * (j - 1.5))      # small offset so the bars do not overlap
        ax.errorbar(xs, m, yerr=[m - lo, hi - m], color=COLORS[j], marker=MARKERS[j], linestyle=LINES[j],
                    label=lab, elinewidth=0.5, capsize=1.5, ecolor=COLORS[j], alpha=0.95)
    ax.axvline(1.5, color=GREY, linewidth=0.6, linestyle=":")
    ax.set_xscale("log")
    ax.set_xticks(KS)
    ax.set_xticklabels(["1\n(none)", "1.1", "1.2", "1.5", "2", "3"])
    ax.minorticks_off()
    ax.set_xlabel("Injected claim inflation $k$ (log scale)")
    ax.set_ylabel("Injected rows flagged (%)")
    ax.set_ylim(0, 102)
    ax.legend(ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.30))
    save(fig, "Fig_SCFF_Q2a_recall_strength")

    # Figure 2: recall per type and detector, false alarms of the same sets as a tick
    cats = [("inflated_claim", 1.2, "Inflated\n×1.2"), ("inflated_claim", 2.0, "Inflated\n×2"),
            ("phantom_awd", 1.0, "Phantom\nAWD"), ("duplicate_evidence", 1.0, "Duplicate\nevidence"),
            ("duplicate_field_season", 1.0, "Duplicate\nfield-season")]
    dets = [("rule", "tier2", "Rule (Tier 2)"), ("registry", "", "Registry"),
            ("isolation_forest", "", "Isolation Forest"), ("combined", "tier2", "Combined")]
    fig, ax = setup("double", height_ratio=0.30)
    w = 0.2
    x = np.arange(len(cats))
    for j, (det, fs, lab) in enumerate(dets):
        rr = [s[(s.type == t) & (s.strength == k) & (s.detector == det) & (s.factor_set.fillna("") == fs)].iloc[0]
              for t, k, _ in cats]
        vals, lo, hi, fa = (np.array([r[c] for r in rr]) * 100 for c in
                            ("recall_mean", "recall_p025", "recall_p975", "false_alarm_rate_mean"))
        xs = x + (j - 1.5) * w
        ax.bar(xs, vals, w, color=COLORS[j], hatch=[None, "///", "...", "xxx"][j], edgecolor="white",
               linewidth=0.3, label=lab, yerr=[vals - lo, hi - vals],
               error_kw={"elinewidth": 0.5, "capsize": 1.2, "ecolor": GREY})
        ax.scatter(xs, fa, marker="_", s=40, color="black", linewidths=1.0, zorder=3,
                   label="False alarms (same sets)" if j == 0 else None)
    ax.set_xticks(x)
    ax.set_xticklabels([c[2] for c in cats])
    ax.set_ylabel("Injected rows flagged (%)")
    ax.set_ylim(0, 105)
    ax.legend(ncol=5, loc="upper center", bbox_to_anchor=(0.5, 1.2))
    save(fig, "Fig_SCFF_Q2a_by_type")


# ----------------------------------------------------------------------------- main
def all_sets(cfg, base, seeds):
    for seed in seeds:
        for rate in cfg["injection"]["rates"]:
            for t, tc in cfg["injection"]["types"].items():
                for k in tc["strengths"]:
                    yield seed, rate, t, float(k)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default=None)
    ap.add_argument("--export", nargs=4, metavar=("SEED", "RATE", "TYPE", "STRENGTH"))
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--tables-only", action="store_true", help="rebuild tables and figures from results/raw")
    args = ap.parse_args()

    cfg = load_config()
    fmaps, th = factor_maps()
    sf, gwp = cfg["base"]["sf_claim"], cfg["base"]["gwp_ch4"]
    base = add_expected(base_records(cfg), fmaps, sf, gwp)
    seeds = parse_seeds(args.seeds or cfg["injection"]["seeds"])

    if args.export:
        seed, rate, t, k = int(args.export[0]), float(args.export[1]), args.export[2], float(args.export[3])
        d, _ = inject(base, seed, rate, t, k)
        d = add_expected(d, fmaps, sf, gwp)
        out = DERIVED / f"set_seed{seed:03d}_r{int(rate * 100):02d}_{t}_k{k:g}.csv"
        d.to_csv(out, index=False)
        print(f"wrote {out.relative_to(ROOT)}  sha256 {set_hash(d)}")
        return

    if args.verify:
        man = pd.read_csv(DERIVED / "sets_manifest.csv")
        bad = 0
        for r in man.itertuples():
            d, _ = inject(base, r.seed, r.rate, r.type, r.strength)
            bad += set_hash(d) != r.sha256
        print(f"verified {len(man)} sets: {bad} mismatches")
        sys.exit(1 if bad else 0)

    if args.tables_only:
        runs = pd.read_csv(OUT_RAW)
        summ = summarise(runs[runs.type != "none"])
        base_far = summarise(runs[runs.type == "none"].assign(recall=np.nan, recall_fresh=np.nan))
        base_far.to_csv(TAB_DIR / "Tab_SCFF_Q2a_false_alarms_unmodified.csv", index=False)
        write_tables(summ, population_rule(base, th), base_far, 0.10)
        make_figures(summ, base_far, population_rule(base, th), 0.10)
        return

    DERIVED.mkdir(parents=True, exist_ok=True)
    base.drop(columns=[c for c in base if c.startswith("ratio_")]).to_csv(DERIVED / "base_records.csv", index=False)
    base_rule = {k: (base[f"ratio_{k}"] > th).to_numpy() for k in FS_KEYS}
    icfg = cfg["detectors"]["isolation_forest"]
    share = icfg["split"]["validation_share"]

    t0 = time.time()
    runs, inj_log, manifest = [], [], []
    # unmodified records (k = 1, nothing injected): the false-alarm baseline per seed (IF split differs per seed)
    for seed in seeds:
        d = base.copy()
        meta = {"seed": seed, "rate": 0.0, "type": "none", "strength": 1.0}
        runs += run_set(d, base_rule, seed, icfg, th, share, meta)
    for seed, rate, t, k in all_sets(cfg, base, seeds):
        d, log = inject(base, seed, rate, t, k)
        d = add_expected(d, fmaps, sf, gwp)
        inj_log += log
        manifest.append({"seed": seed, "rate": rate, "type": t, "strength": k, "n_rows": len(d),
                         "n_injected": len(log), "sha256": set_hash(d)})
        runs += run_set(d, base_rule, seed, icfg, th, share, {"seed": seed, "rate": rate, "type": t, "strength": k})
    secs = time.time() - t0

    runs = pd.DataFrame(runs)
    OUT_RAW.parent.mkdir(parents=True, exist_ok=True)
    runs.to_csv(OUT_RAW, index=False)
    pd.DataFrame(inj_log).to_csv(DERIVED / "injections.csv.gz", index=False)
    man = pd.DataFrame(manifest)
    man.to_csv(DERIVED / "sets_manifest.csv", index=False)

    summ = summarise(runs[runs.type != "none"])
    base_far = summarise(runs[runs.type == "none"].assign(recall=np.nan, recall_fresh=np.nan))
    base_far.to_csv(TAB_DIR / "Tab_SCFF_Q2a_false_alarms_unmodified.csv", index=False)
    pop = population_rule(base, th)
    write_tables(summ, pop, base_far, 0.10)
    make_figures(summ, base_far, pop, 0.10)

    # ------------------------------------------------------------------ checks and log
    L = ["SCFF27 Q2a check log (scripts/paper/scff_q2a_anomalies.py)",
         f"base records: {len(base)} (Vo et al. 2020 measured site-seasons via E1 standard table); sites {base.site.nunique()}",
         f"seeds: {seeds[0]}-{seeds[-1]} ({len(seeds)}); rates {cfg['injection']['rates']} -> rows injected "
         f"{[n_inject(len(base), r) for r in cfg['injection']['rates']]}",
         f"labelled sets: {len(man)}; runtime {secs:.0f} s"]
    # 1. originals untouched
    fresh_base = add_expected(base_records(cfg), fmaps, sf, gwp)
    L.append(f"base records unchanged after all injections: {fresh_base.equals(base)}")
    # 2. same seed -> same set
    probe = man.sample(min(50, len(man)), random_state=0)
    same = all(set_hash(inject(base, r.seed, r.rate, r.type, r.strength)[0]) == r.sha256 for r in probe.itertuples())
    L.append(f"same seed gives the same set (50 sets rebuilt): {same}")
    # 3. no label in IF features
    L.append("IF features: claim_per_ha, ratio_tier2, days (+ one-hot season, region in the sensitivity run); "
             "label, strength, type, evidence_id, site never in X; fit() receives no y: True")
    # 4. E1 consistency: base false alarms of the rule must equal E1 (22 / 46 / 12 of 73)
    e1_counts = {k: int(base_rule[k].sum()) for k in FS_KEYS}
    L.append(f"rule flags on unmodified records {e1_counts} (E1 log: tier2 22, tier1 46, field_study 12): "
             f"{e1_counts == {'tier2': 22, 'tier1': 46, 'field_study': 12}}")
    # 5. labels
    L.append(f"injected rows per set always = round(rate x 73): {bool((man.n_injected == man.rate.map(lambda r: n_inject(len(base), r))).all())}")
    # 6. registry key
    nd = int(base.duplicated(['site', 'season'], keep=False).sum())
    L.append(f"(site, season) repeats on unmodified records: {nd} rows (C12 M, C13 M, C14 E x3, C14 M x3, S7 L, S8 M, S10 E); "
             f"key with year_proxy unique: {not base.duplicated(['site', 'season', 'year_proxy']).any()}")
    b0 = runs[runs.type == "none"]
    for det in ["registry", "registry_field_season_no_year"]:
        L.append(f"  {det} false alarms on unmodified records: {int(b0[b0.detector == det].fp.iloc[0])} of 73")
    # 7. IF chosen contamination (settings for Loc)
    ic = runs[(runs.detector == "isolation_forest") & (runs.type != "none")]
    L.append("IF contamination chosen on validation (all injected sets): " +
             ", ".join(f"{c:g}: {n}" for c, n in ic.contamination.value_counts().sort_index().items()))
    L.append(f"IF settings for Loc (P-20): n_estimators {icfg['n_estimators']}, max_samples {icfg['max_samples']}, "
             f"grid {icfg['contamination_grid']}, split by site 50/50, tie-break {icfg['tie_break']}")
    # 8. population curve
    L.append("rule, exact share of the 73 records flagged after x k (no sampling):")
    for r in pop.itertuples():
        L.append(f"  {r.factor_set:12s} k={r.strength}: {r.share_flagged:.3f}" + (f" ({r.flagged}/73)" if isinstance(r.strength, float) else ""))
    OUT_LOG.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
