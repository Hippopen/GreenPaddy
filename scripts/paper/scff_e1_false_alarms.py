"""SCFF27 E1 (P-09): thresholds and false alarms on real fields (Vo et al. 2020).

    python scripts/paper/scff_e1_false_alarms.py [--extra more_rows.csv ...]

Reads Data/real/vo2020/vo2020_sites.csv (the 73 measured site-seasons), builds the standard table
and applies the contract's 1.5 rule to every honest field under each factor set.

Rule. An honest claim is rate x days x (1 - SF) x 28/1000; the rule expects factor x days x (1 - SF)
x 28/1000 and flags claim / expected > 1.5 (strict). Days, (1 - SF) and 28/1000 cancel, so a field is
flagged exactly when rate > 1.5 x factor (checked row by row below, with SF 0.55 and the row's own days;
E5's rounding of the ratio to 3 decimals is checked too). Assumptions: the honest claim uses the same SF
as the rule, and Vo's rate is the field's own baseline. E1 therefore measures false alarms caused by
baseline variation only, not by variation in the SF a field achieves.

Paid ratio = factor / rate, not capped: what a credit computed from the default factor pays, relative to
a credit computed from the field's own baseline (same SF and days). It is not what GreenPaddy pays: the
verifier mints the claimed amount, at most reportedAmount. Reported in two parts: under-credited rows
(rate > factor, ratio < 1) and over-credited rows (rate < factor, ratio > 1), each with its median; plus
the median over all rows and the pooled ratio sum(factor x days) / sum(rate x days).

Factor sets (configs/SCFF_E1.yaml, DEVIATIONS D31):
  main: Tier 2 national (MONRE Decision 2626/QD-BTNMT 2020, via Nguyen et al. 2026 Sect. 2.2) for all
        three regions; Tier 1 (IPCC 2019 Vol. 4 Ch. 5 Table 5.11, 1.22); field study (Vo et al. 2024, 2.96).
  sensitivity: Tier 2 South only (option A); Central seasons swapped; N8 and S6 with the supplement's
        season labels; without N2-N4 (the overlap with the national dataset); without the 2018 rows and
        residues-removed only (year and residue labels from P-36; run only if every row has one).
Vo et al. 2020's own Table 4 factors are never used: they were fitted on these same rows.

Intervals: share flagged, exact (Clopper-Pearson) 95 %; medians, distribution-free order-statistic
interval with exact coverage >= 95 % (empty when n <= 5). Both treat the records as independent; they
come from 36 sites and repeat sites across seasons and years, so for region totals and All the script
also gives the number of sites with at least one flag and a site-cluster bootstrap interval (seeded).
Per region that interval rests on 10-14 sites and is only approximate (it can be narrower than
Clopper-Pearson), so the paper table shows it for All only; the CSV keeps every region.
A site is identified by dataset + site name, so a same-named site in emailed data stays separate.
Measurement uncertainty: flags recomputed at rate - SE and rate + SE (rows without SE keep their flag).
Every result is given with and without the 6 rows whose seasonal totals are uncertain
(N6 early, N7 early, N8 early, N8 late, S9 early, S9 mid; Data/real/README.md, section 4).

--extra: CSV files in the standard-table columns (STD_COLS), appended as more rows (emailed data).
Outputs: results/processed/SCFF_E1_standard_table.csv, results/tables/Tab_SCFF_E1_false_alarms.csv
and .tex, results/tables/Tab_SCFF_E1_paid_ratio.tex, results/logs/SCFF_E1_check.txt.
"""
import argparse
import copy
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import beta, binom

ROOT = Path(__file__).resolve().parents[2]
VO = ROOT / "Data" / "real" / "vo2020" / "vo2020_sites.csv"
CONFIG = ROOT / "configs" / "SCFF_E1.yaml"
COURSE_FACTORS = ROOT / "configs" / "T7-03.yaml"
OUT_STD = ROOT / "results" / "processed" / "SCFF_E1_standard_table.csv"
OUT_TAB = ROOT / "results" / "tables" / "Tab_SCFF_E1_false_alarms.csv"
OUT_PAID = ROOT / "results" / "tables" / "Tab_SCFF_E1_paid_ratio.tex"
OUT_LOG = ROOT / "results" / "logs" / "SCFF_E1_check.txt"
LABELS = ROOT / "Data" / "real" / "vo2020" / "vo2020_p36_review_pending.csv"   # year and residue (P-36, Phu)
LABEL_KEY = ["source_table", "source_row", "season"]

GWP_CH4 = 28
SF_CHECK = 0.55            # any SF works: it cancels (IPCC Table 5.12 multiple drainage used for the check)
SEASON = {"E": "early", "M": "mid", "L": "late"}
# supplement total differs from rate x days by more than 1 kg/ha; N8: the two totals are swapped between seasons
UNCERTAIN = {("North", "N6", "early"), ("North", "N7", "early"), ("North", "N8", "early"), ("North", "N8", "late"),
             ("South", "S9", "early"), ("South", "S9", "mid")}
STD_COLS = ["dataset", "site", "region", "zone", "season", "year", "days", "ch4_rate", "ch4_se",
            "water_regime", "residue", "measured_reduction", "uncertain_total", "source_ref"]
REGIONS = ["North", "Central", "South"]
SEASONS = ["early", "mid", "late"]
RESIDUE = {"removed", "burnt", "incorporated", "compost", "nd"}   # nd = "n.d." in the supplement: checked, not determined
MAIN_TEX = ["Tier 2 (national)", "Tier 1", "Field study"]
BOOL = {"true": True, "false": False, "1": True, "0": False}


def validate_extra(more, path):
    """Rows appended with --extra: known regions and seasons, numeric rates, a real boolean flag."""
    missing = [c for c in STD_COLS if c not in more.columns]
    if missing:
        sys.exit(f"{path}: missing columns {missing}")
    more = more[STD_COLS].copy()
    bad = sorted(set(more.region.dropna()) - set(REGIONS)) + sorted(set(more.season.dropna()) - set(SEASONS))
    if bad or more.region.isna().any() or more.season.isna().any() or more.site.isna().any():
        sys.exit(f"{path}: empty site/region/season or unknown values {bad}")
    flag = more.uncertain_total.astype(str).str.strip().str.lower().map(BOOL)
    if flag.isna().any():
        sys.exit(f"{path}: uncertain_total must be true/false, got {sorted(set(more.uncertain_total[flag.isna()].astype(str)))}")
    more["uncertain_total"] = flag.astype(bool)
    for c in ["days", "ch4_rate", "ch4_se", "year"]:
        more[c] = pd.to_numeric(more[c], errors="raise")
    if more.days.isna().any() or (more.days <= 0).any():
        sys.exit(f"{path}: days must be a positive number on every row")
    if more.dataset.isna().any() or (more.dataset.astype(str).str.strip().isin(["", "vo2020"])).any():
        sys.exit(f"{path}: dataset must be filled and must not be vo2020 (sites are grouped by dataset + site)")
    if more.ch4_rate.isna().any() or (more.ch4_rate <= 0).any():
        sys.exit(f"{path}: ch4_rate must be a positive number on every row")
    res = set(more.residue.dropna().astype(str).str.lower()) - RESIDUE
    if res:
        sys.exit(f"{path}: unknown residue values {sorted(res)}")
    return more


def p36_labels(vo):
    """Year and residue per measured row, joined one-to-one on (source_table, source_row, season).
    The article's own season label is the key; the supplement's label stays in the sheet's source_label."""
    lab = pd.read_csv(LABELS, dtype={"year": "Int64"})
    keys = lab[LABEL_KEY].astype(str).agg("|".join, axis=1)
    want = vo[LABEL_KEY].astype(str).agg("|".join, axis=1)
    if keys.duplicated().any() or want.duplicated().any() or set(keys) != set(want):
        sys.exit(f"{LABELS.name}: keys do not match the {len(vo)} measured rows one-to-one")
    lab = lab.set_index(keys).loc[want]
    if not np.allclose(lab.ch4_kg_ha_day.to_numpy(float), vo.ch4_kg_ha_day.to_numpy(float), atol=1e-9) or \
            not (lab.cultivation_days.to_numpy(float) == vo.cultivation_days.to_numpy(float)).all():
        sys.exit(f"{LABELS.name}: rates or days differ from {VO.name}")
    if lab.year.isna().any() or not lab.residue.isin(RESIDUE).all() or not lab.review_status.str.startswith("verified").all():
        sys.exit(f"{LABELS.name}: a row has no year, an unknown residue or no review")
    return lab


def standard_table(extra):
    vo = pd.read_csv(VO)
    vo = vo[vo.status == "measured"].copy()
    lab = p36_labels(vo)
    std = pd.DataFrame({
        "dataset": "vo2020",
        "site": vo.site,
        "region": vo.region,
        "zone": vo.zone,
        "season": vo.season.map(SEASON),
        "year": lab.year.to_numpy(),   # supplement Tables S4-S6 (P-36)
        "days": vo.cultivation_days,
        "ch4_rate": vo.ch4_kg_ha_day,
        "ch4_se": vo.se_kg_ha_day,
        "water_regime": pd.NA,         # not reported per row in Vo et al. 2020
        "residue": lab.residue.to_numpy(),   # supplement Tables S4-S6 (P-36)
        "measured_reduction": pd.NA,   # Vo et al. 2020 has baseline rates only
        "source_ref": vo.source_table + " row " + vo.source_row.astype(str),
    })
    std["uncertain_total"] = [(r, s, se) in UNCERTAIN for r, s, se in zip(std.region, std.site, std.season)]
    std = std[STD_COLS]
    if std.duplicated(["region", "site", "season", "year"]).any():
        sys.exit("site + season + year is not a unique key")
    for path in extra:
        std = pd.concat([std, validate_extra(pd.read_csv(path), path)], ignore_index=True)
    return std.reset_index(drop=True)


def region_map(ef):
    """ef as a number or a {region: {season: value}} dict -> {region: {season: value}}."""
    if isinstance(ef, dict):
        return {r: dict(v) for r, v in ef.items()}
    return {r: {s: ef for s in SEASONS} for r in REGIONS}


def factor_sets(cfg):
    """List of (label, kind, {region: {season: ef}}, row filter spec)."""
    out = []
    for key, v in cfg["factor_sets"].items():
        out.append((v["label"], "main", region_map(v["ef"]), {}))
    for key, v in cfg["sensitivity"].items():
        ef = copy.deepcopy(region_map(cfg["factor_sets"][v["base"]]["ef"]))
        if "regions" in v:
            ef = {r: ef[r] for r in v["regions"]}
        for r, seasons in v.get("override", {}).items():
            ef[r].update(seasons)
        spec = {k: v[k] for k in ("relabel", "drop_sites", "drop_year", "keep_residue") if k in v}
        out.append((v["label"], "sensitivity", ef, spec))
    return out


def select_rows(std, spec):
    """Apply a sensitivity run's row filter. Returns (rows, note); rows is None when the run must wait
    because the column it needs is not filled on every row (no silent keeping of unlabelled rows)."""
    std = std.copy()
    notes = []
    if "relabel" in spec:
        season = std.season.copy()     # read the old labels, so that a swap within a site works
        for r in spec["relabel"]:
            hit = (std.dataset == "vo2020") & (std.site == r["site"]) & (std.season == r["from"])
            if hit.sum() != 1:
                sys.exit(f"relabel {r}: expected 1 row, found {int(hit.sum())}")
            season[hit] = r["to"]
        std["season"] = season
        notes.append(f"relabelled {len(spec['relabel'])} rows")
    keep = pd.Series(True, index=std.index)
    if "drop_sites" in spec:
        drop = (std.dataset == "vo2020") & std.site.isin(spec["drop_sites"])
        keep &= ~drop
        notes.append(f"dropped {int(drop.sum())} rows of sites {spec['drop_sites']}")
    if "drop_year" in spec:
        filled = int(std.year.notna().sum())
        if filled < len(std):
            return None, f"skipped, year filled on {filled} of {len(std)} rows"
        drop = pd.to_numeric(std.year) == spec["drop_year"]
        keep &= ~drop
        notes.append(f"dropped {int(drop.sum())} rows of year {spec['drop_year']}")
    if "keep_residue" in spec:
        filled = int(std.residue.notna().sum())
        if filled < len(std):
            return None, f"skipped, residue filled on {filled} of {len(std)} rows"
        drop = ~std.residue.astype(str).str.lower().isin(spec["keep_residue"])
        keep &= ~drop
        nd = int((std.residue.astype(str).str.lower() == "nd").sum())
        notes.append(f"dropped {int(drop.sum())} rows with residue not in {spec['keep_residue']} ({nd} of them nd)")
    return std[keep], "; ".join(notes)


def course_check(cfg):
    """Tier 1, Tier 2 South and field study must equal the course config T7-03."""
    t7 = yaml.safe_load(COURSE_FACTORS.read_text(encoding="utf-8"))["factor_sets"]
    fs = cfg["factor_sets"]
    return (fs["tier1"]["ef"] == t7["tier1"]["ef"] and fs["field_study"]["ef"] == t7["field_study"]["ef"]
            and fs["tier2"]["ef"]["South"] == t7["tier2"]["ef"])


def cp_interval(k, n, conf=0.95):
    a = 1 - conf
    lo = 0.0 if k == 0 else beta.ppf(a / 2, k, n - k + 1)
    hi = 1.0 if k == n else beta.ppf(1 - a / 2, k + 1, n - k)
    return lo, hi


def median_interval(x, conf=0.95):
    """Order-statistic interval [x_(r), x_(n-r+1)] with the largest r whose coverage is >= conf
    (coverage 1 - 2 Bin(r-1; n, 1/2)); empty for n <= 5, where even r = 1 gives less than 95 %."""
    x = np.sort(np.asarray(x, dtype=float))
    n = len(x)
    best = None
    for r in range(1, n // 2 + 1):
        cover = 1 - 2 * binom.cdf(r - 1, n, 0.5)
        if cover >= conf:
            best = (r, cover)
    if best is None:
        return np.nan, np.nan, np.nan
    r, cover = best
    return x[r - 1], x[n - r], cover


def n_sites(g):
    """Distinct sites, identified by dataset + site name."""
    return len(g[["dataset", "site"]].drop_duplicates())


def cluster_interval(g, draws, seed, conf=0.95):
    """Percentile interval of the share flagged when whole sites are resampled with replacement."""
    per_site = g.groupby(["dataset", "site"]).agg(k=("flag", "sum"), n=("flag", "size"))
    k, n = per_site.k.to_numpy(), per_site.n.to_numpy()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(k), size=(draws, len(k)))
    share = k[idx].sum(axis=1) / n[idx].sum(axis=1)
    a = (1 - conf) / 2
    return float(np.quantile(share, a)), float(np.quantile(share, 1 - a))


def apply_factors(std, ef):
    d = std[std.region.isin(list(ef))].copy()
    d["factor"] = [ef[r].get(s, np.nan) for r, s in zip(d.region, d.season)]
    if d.factor.isna().any():
        bad = d[d.factor.isna()][["region", "season"]].drop_duplicates().values.tolist()
        sys.exit(f"no factor for {bad}")
    return d


def median_cols(prefix, x):
    lo, hi, _ = median_interval(x) if len(x) else (np.nan, np.nan, np.nan)
    return {f"n_{prefix}": len(x), f"median_paid_{prefix}": x.median() if len(x) else np.nan,
            f"median_{prefix}_ci_lo": lo, f"median_{prefix}_ci_hi": hi}


def evaluate(std, sets, threshold, boot):
    rows, notes = [], []
    for label, kind, ef, spec in sets:
        std_use, note = select_rows(std, spec)
        if note:
            notes.append(f"{label}: {note}")
        if std_use is None:
            continue
        d = apply_factors(std_use, ef)
        limit = threshold * d.factor
        d["flag"] = d.ch4_rate > limit
        se = d.ch4_se.fillna(0)
        d["flag_minus_se"] = (d.ch4_rate - se) > limit
        d["flag_plus_se"] = (d.ch4_rate + se) > limit
        d["paid"] = d.factor / d.ch4_rate
        regions = [r for r in REGIONS if r in ef]
        for subset, dd in [("all rows", d), ("without uncertain totals", d[~d.uncertain_total])]:
            groups = [(r, s) for r in regions for s in SEASONS] + [(r, "all") for r in regions]
            groups += [("All", "all")] if len(regions) > 1 else []
            for region, season in groups:
                g = dd
                if region != "All":
                    g = g[g.region == region]
                if season != "all":
                    g = g[g.season == season]
                n = len(g)
                if n == 0:
                    continue
                k = int(g.flag.sum())
                lo, hi = cp_interval(k, n)
                c_lo, c_hi = cluster_interval(g, boot["draws"], boot["seed"]) if season == "all" else (np.nan, np.nan)
                m_lo, m_hi, cover = median_interval(g.paid)
                row = {
                    "factor_set": label, "kind": kind, "rows": subset, "region": region, "season": season,
                    "factor": g.factor.iloc[0] if g.factor.nunique() == 1 else np.nan,
                    "n": n, "flagged": k, "share_flagged": k / n, "share_ci_lo": lo, "share_ci_hi": hi,
                    "sites": n_sites(g), "sites_flagged": n_sites(g[g.flag]),
                    "cluster_ci_lo": c_lo, "cluster_ci_hi": c_hi,
                    "n_no_se": int(g.ch4_se.isna().sum()),
                    "flagged_minus_se": int(g.flag_minus_se.sum()), "flagged_plus_se": int(g.flag_plus_se.sum()),
                    "n_flip_1se": int((g.flag_minus_se != g.flag_plus_se).sum()),
                    "median_paid_all": g.paid.median(), "median_all_ci_lo": m_lo, "median_all_ci_hi": m_hi,
                    "median_all_ci_coverage": cover,
                }
                row.update(median_cols("under", g.paid[g.ch4_rate > g.factor]))
                row.update(median_cols("over", g.paid[g.ch4_rate < g.factor]))
                row["pooled_paid_ratio"] = (g.factor * g.days).sum() / (g.ch4_rate * g.days).sum()
                rows.append(row)
    return pd.DataFrame(rows), notes


def rule_check(std, sets, threshold):
    """Mismatches between rate > threshold x factor and (a) the full claim-vs-formula rule, (b) the same
    rule with the ratio rounded to 3 decimals as in e5_lite.py; plus the rows nearest the threshold."""
    bad_full = bad_e5 = 0
    near = []
    for label, kind, ef, _ in sets:
        d = apply_factors(std, ef)
        simple = d.ch4_rate > threshold * d.factor
        claim = d.ch4_rate * d.days * (1 - SF_CHECK) * GWP_CH4 / 1000
        expected = d.factor * d.days * (1 - SF_CHECK) * GWP_CH4 / 1000
        bad_full += int(((claim / expected > threshold) != simple).sum())
        bad_e5 += int((((claim / expected).round(3) > threshold) != simple).sum())
        if kind == "main":
            ratio = d.ch4_rate / d.factor
            for _, r in d[(ratio - threshold).abs() < 0.01].iterrows():
                near.append(f"{label}: {r.site} {r.season} rate/factor {r.ch4_rate / r.factor:.4f}")
    return bad_full, bad_e5, near


def fmt_ci(a, b, c, pct=False):
    if pd.isna(a):
        return ""
    f = (lambda v: f"{100 * v:.0f}") if pct else (lambda v: f"{v:.2f}")
    return f"{f(a)} [{f(b)}, {f(c)}]" if not pd.isna(b) else f"{f(a)} [--]"


def write_tex(tab):
    main = tab[(tab.rows == "all rows") & (tab.kind == "main")].copy()
    main["order"] = main.factor_set.map({s: i for i, s in enumerate(MAIN_TEX)})
    main["r_order"] = main.region.map({r: i for i, r in enumerate(REGIONS + ["All"])})
    main["s_order"] = main.season.map({s: i for i, s in enumerate(SEASONS + ["all"])})
    main = main.sort_values(["order", "r_order", "s_order"], kind="stable")
    total = main.season == "all"

    t = pd.DataFrame({
        "Factor set": main.factor_set,
        "Region": main.region,
        "Season": main.season.replace({"all": "total"}),
        "Factor": [f"{v:.2f}" if not pd.isna(v) else "" for v in main.factor],
        "Flagged": [f"{k}/{n}" for k, n in zip(main.flagged, main.n)],
        "% flagged [95% CI]": [fmt_ci(a, b, c, pct=True) for a, b, c in zip(main.share_flagged, main.share_ci_lo, main.share_ci_hi)],
        "Flagged at rate -/+ 1 SE": [f"{a}--{b}" for a, b in zip(main.flagged_minus_se, main.flagged_plus_se)],
        "Sites flagged": [f"{a}/{b}" if tt else "" for a, b, tt in zip(main.sites_flagged, main.sites, total)],
        "% flagged, site-cluster CI": [f"[{100 * a:.0f}, {100 * b:.0f}]" if r == "All" else "" for a, b, r in zip(main.cluster_ci_lo, main.cluster_ci_hi, main.region)],
    })
    head = ("% SCFF27 E1 (P-09): share of honest fields flagged by the 1.5 rule; main factor sets, all 73 rows.\n"
            "% Built by scripts/paper/scff_e1_false_alarms.py. CI: Clopper-Pearson, records treated as independent;\n"
            "% site-cluster CI: bootstrap over sites, All only (10-14 sites per region are too few). -/+ 1 SE: flags at rate - SE and rate + SE.\n")
    OUT_TAB.with_suffix(".tex").write_text(head + t.to_latex(index=False, escape=True), encoding="utf-8")

    p = main[total]
    t = pd.DataFrame({
        "Factor set": p.factor_set,
        "Region": p.region,
        "n": p.n,
        "Under-credited n": p.n_under,
        "Median ratio [95% CI]": [fmt_ci(a, b, c) for a, b, c in zip(p.median_paid_under, p.median_under_ci_lo, p.median_under_ci_hi)],
        "Over-credited n": p.n_over,
        "Median ratio [95% CI] ": [fmt_ci(a, b, c) for a, b, c in zip(p.median_paid_over, p.median_over_ci_lo, p.median_over_ci_hi)],
        "All-row median [95% CI]": [fmt_ci(a, b, c) for a, b, c in zip(p.median_paid_all, p.median_all_ci_lo, p.median_all_ci_hi)],
        "Pooled ratio": [f"{v:.2f}" for v in p.pooled_paid_ratio],
    })
    head = ("% SCFF27 E1 (P-09): paid ratio = factor / measured rate (not capped), i.e. a credit from the default factor\n"
            "% relative to a credit from the field's own baseline at the same SF and days. Under-credited: rate > factor;\n"
            "% over-credited: rate < factor. Caption must say: rows are split by whether the ratio is below or above 1, so\n"
            "% the under- and over-credited medians and their CIs cannot cross 1; the all-row median can. Pooled: sum(factor x days) / sum(rate x days). All 73 rows.\n"
            "% Built by scripts/paper/scff_e1_false_alarms.py.\n")
    OUT_PAID.write_text(head + t.to_latex(index=False, escape=True), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--extra", nargs="*", default=[], help="more rows in the standard-table columns")
    args = ap.parse_args()

    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    threshold = cfg["rule_threshold"]
    std = standard_table(args.extra)
    sets = factor_sets(cfg)
    tab, notes = evaluate(std, sets, threshold, cfg["bootstrap"])

    vo = std[std.dataset == "vo2020"]
    counts = vo.groupby("region").size().to_dict()
    bad_full, bad_e5, near = rule_check(std, sets, threshold)
    same_as_course = course_check(cfg)
    log = [
        "SCFF27 E1 (P-09) check log",
        f"input: {VO.relative_to(ROOT).as_posix()} ; factors: {CONFIG.relative_to(ROOT).as_posix()}",
        f"rows in standard table: {len(std)} (vo2020 {len(vo)}; extra {len(std) - len(vo)}); sites: {n_sites(std)}",
        f"vo2020 measured rows by region: {counts} (expected North 20, Central 29, South 24)",
        f"uncertain seasonal totals flagged: {int(vo.uncertain_total.sum())} (expected 6)",
        f"rows without SE: {int(std.ch4_se.isna().sum())}",
        f"year filled: {int(std.year.notna().sum())} of {len(std)}; residue filled: "
        f"{int(std.residue.notna().sum())} of {len(std)} (labels: {LABELS.name}, P-36)",
        f"Tier 1, Tier 2 South and field study equal configs/T7-03.yaml: {same_as_course}",
    ]
    log += [f"factor set {label} ({kind}): {ef}" + (f" rows: {spec}" if spec else "") for label, kind, ef, spec in sets]
    log += notes
    log.append(f"rows where the full rule (SF {SF_CHECK}, own days, GWP {GWP_CH4}) differs from "
               f"rate > {threshold} x factor: {bad_full} (expected 0)")
    log.append(f"rows where the rule with the ratio rounded to 3 decimals (as in e5_lite.py) differs: {bad_e5} (expected 0)")
    log += [f"near the threshold (|rate/factor - {threshold}| < 0.01): {x}" for x in near]
    t = tab[(tab.rows == "all rows") & (tab.kind == "main") & (tab.region == "All")]
    log += [f"{r.factor_set}: flagged {r.flagged}/{r.n}; at rate -/+ 1 SE {r.flagged_minus_se}--{r.flagged_plus_se} "
            f"({r.n_flip_1se} rows flip, {r.n_no_se} without SE); sites flagged {r.sites_flagged}/{r.sites}"
            for r in t.itertuples()]
    log.append(f"site-cluster bootstrap: {cfg['bootstrap']['draws']} draws, seed {cfg['bootstrap']['seed']}")
    ok = (counts == {"Central": 29, "North": 20, "South": 24} and int(vo.uncertain_total.sum()) == 6
          and bad_full == 0 and bad_e5 == 0 and same_as_course)
    log.append("all checks passed" if ok else "CHECK FAILED")

    OUT_STD.parent.mkdir(parents=True, exist_ok=True)
    std.to_csv(OUT_STD, index=False, lineterminator="\n")
    tab.round(4).to_csv(OUT_TAB, index=False, lineterminator="\n")
    write_tex(tab)

    OUT_LOG.parent.mkdir(parents=True, exist_ok=True)
    OUT_LOG.write_text("\n".join(log) + "\n", encoding="utf-8")
    print("\n".join(log))
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
