"""SCFF27 E1 (P-09): thresholds and false alarms on real fields (Vo et al. 2020).

    python scripts/paper/scff_e1_false_alarms.py [--extra more_rows.csv ...]

Reads Data/real/vo2020/vo2020_sites.csv (the 73 measured site-seasons), builds the standard table
and applies the contract's 1.5 rule to every honest field under each factor set.

Rule. An honest claim is rate x days x (1 - SF) x 28/1000; the rule expects factor x days x (1 - SF)
x 28/1000 and flags claim / expected > 1.5. Days and SF cancel, so a field is flagged exactly when
rate > 1.5 x factor (checked row by row below, with SF 0.55 and the row's own days).
Paid share = factor / rate, capped at 1: the part of a field's real baseline (and so of its real cut
at the same SF) that the factor pays. Reported for all rows (as in the plan) and for the rows
emitting more than the factor (where the cap does not bind).

Factor sets (configs/SCFF_E1.yaml, DEVIATIONS D31):
  main: Tier 2 national (MONRE Decision 2626/QD-BTNMT 2020, via Nguyen et al. 2026 Sect. 2.2) for all
        three regions; Tier 1 (IPCC 2019 Vol. 4 Ch. 5 Table 5.11, 1.22); field study (Vo et al. 2024, 2.96).
  sensitivity: Tier 2 South only (option A); Tier 2 with the Central seasons swapped; Tier 2 without
        the 2018 rows (TODO P-36: runs only once the year column is filled).
Vo et al. 2020's own Table 4 factors are never used: they were fitted on these same rows.

Intervals: share flagged, exact (Clopper-Pearson) 95 %; median paid share, distribution-free
order-statistic interval with exact coverage >= 95 % (empty when n is too small to reach 95 %).
Every result is given with and without the 4 rows whose seasonal totals are uncertain
(N6 early, N7 early, S9 early, S9 mid; Data/real/README.md, section 4).

--extra: CSV files in the standard-table columns (STD_COLS), appended as more rows (emailed data).
Outputs: results/processed/SCFF_E1_standard_table.csv, results/tables/Tab_SCFF_E1_false_alarms.csv
and .tex, results/logs/SCFF_E1_check.txt. Deterministic: no random draws.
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
OUT_LOG = ROOT / "results" / "logs" / "SCFF_E1_check.txt"

GWP_CH4 = 28
SF_CHECK = 0.55            # any SF works: it cancels (IPCC Table 5.12 multiple drainage used for the check)
SEASON = {"E": "early", "M": "mid", "L": "late"}
UNCERTAIN = {("North", "N6", "early"), ("North", "N7", "early"), ("South", "S9", "early"), ("South", "S9", "mid")}
STD_COLS = ["dataset", "site", "region", "zone", "season", "year", "days", "ch4_rate", "ch4_se",
            "water_regime", "measured_reduction", "uncertain_total", "source_ref"]
REGIONS = ["North", "Central", "South"]
SEASONS = ["early", "mid", "late"]
MAIN_TEX = ["Tier 2 (national)", "Tier 1", "Field study"]


def standard_table(extra):
    vo = pd.read_csv(VO)
    vo = vo[vo.status == "measured"].copy()
    std = pd.DataFrame({
        "dataset": "vo2020",
        "site": vo.site,
        "region": vo.region,
        "zone": vo.zone,
        "season": vo.season.map(SEASON),
        "year": pd.NA,                 # from supplement Tables S4-S6 after Phu's check (P-36)
        "days": vo.cultivation_days,
        "ch4_rate": vo.ch4_kg_ha_day,
        "ch4_se": vo.se_kg_ha_day,
        "water_regime": pd.NA,         # not reported per row in Vo et al. 2020
        "measured_reduction": pd.NA,   # Vo et al. 2020 has baseline rates only
        "source_ref": vo.source_table + " row " + vo.source_row.astype(str),
    })
    std["uncertain_total"] = [(r, s, se) in UNCERTAIN for r, s, se in zip(std.region, std.site, std.season)]
    std = std[STD_COLS]
    for path in extra:
        more = pd.read_csv(path)
        missing = [c for c in STD_COLS if c not in more.columns]
        if missing:
            sys.exit(f"{path}: missing columns {missing}")
        std = pd.concat([std, more[STD_COLS]], ignore_index=True)
    return std.reset_index(drop=True)


def region_map(ef):
    """ef as a number or a {region: {season: value}} dict -> {region: {season: value}}."""
    if isinstance(ef, dict):
        return {r: dict(v) for r, v in ef.items()}
    return {r: {s: ef for s in SEASONS} for r in REGIONS}


def factor_sets(cfg):
    """List of (label, kind, {region: {season: ef}}, drop_year)."""
    out = []
    for key, v in cfg["factor_sets"].items():
        out.append((v["label"], "main", region_map(v["ef"]), None))
    for key, v in cfg["sensitivity"].items():
        ef = copy.deepcopy(region_map(cfg["factor_sets"][v["base"]]["ef"]))
        if "regions" in v:
            ef = {r: ef[r] for r in v["regions"]}
        for r, seasons in v.get("override", {}).items():
            ef[r].update(seasons)
        out.append((v["label"], "sensitivity", ef, v.get("drop_year")))
    return out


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
    """Order-statistic interval [x_(r), x_(n-r+1)] with the largest r whose coverage is >= conf."""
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


def apply_factors(std, ef):
    d = std[std.region.isin(list(ef))].copy()
    d["factor"] = [ef[r].get(s, np.nan) for r, s in zip(d.region, d.season)]
    if d.factor.isna().any():
        bad = d[d.factor.isna()][["region", "season"]].drop_duplicates().values.tolist()
        sys.exit(f"no factor for {bad}")
    return d


def evaluate(std, sets, threshold):
    rows, skipped = [], []
    for label, kind, ef, drop_year in sets:
        if drop_year is not None:
            if std.year.isna().all():
                skipped.append(f"{label}: skipped, year column empty (TODO P-36)")
                continue
            std_use = std[pd.to_numeric(std.year, errors="coerce") != drop_year]
        else:
            std_use = std
        d = apply_factors(std_use, ef)
        d["flag"] = d.ch4_rate > threshold * d.factor
        d["paid_share"] = (d.factor / d.ch4_rate).clip(upper=1)
        d["above"] = d.ch4_rate > d.factor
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
                m_lo, m_hi, cover = median_interval(g.paid_share)
                ga = g[g.above]
                ma_lo, ma_hi, _ = median_interval(ga.paid_share) if len(ga) else (np.nan, np.nan, np.nan)
                rows.append({
                    "factor_set": label, "kind": kind, "rows": subset, "region": region, "season": season,
                    "factor": g.factor.iloc[0] if g.factor.nunique() == 1 else np.nan,
                    "n": n, "flagged": k, "share_flagged": k / n, "share_ci_lo": lo, "share_ci_hi": hi,
                    "median_paid_share": g.paid_share.median(), "median_ci_lo": m_lo, "median_ci_hi": m_hi,
                    "median_ci_coverage": cover,
                    "n_above_factor": len(ga),
                    "median_paid_share_above": ga.paid_share.median() if len(ga) else np.nan,
                    "median_above_ci_lo": ma_lo, "median_above_ci_hi": ma_hi,
                })
    return pd.DataFrame(rows), skipped


def rule_check(std, sets, threshold):
    """The full claim-vs-formula rule equals rate > threshold x factor on every row and factor set."""
    bad = 0
    for _, _, ef, _ in sets:
        d = apply_factors(std, ef)
        claim = d.ch4_rate * d.days * (1 - SF_CHECK) * GWP_CH4 / 1000
        expected = d.factor * d.days * (1 - SF_CHECK) * GWP_CH4 / 1000
        bad += int(((claim / expected > threshold) != (d.ch4_rate > threshold * d.factor)).sum())
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--extra", nargs="*", default=[], help="more rows in the standard-table columns")
    args = ap.parse_args()

    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    threshold = cfg["rule_threshold"]
    std = standard_table(args.extra)
    sets = factor_sets(cfg)
    tab, skipped = evaluate(std, sets, threshold)

    vo = std[std.dataset == "vo2020"]
    counts = vo.groupby("region").size().to_dict()
    mismatches = rule_check(std, sets, threshold)
    same_as_course = course_check(cfg)
    log = [
        "SCFF27 E1 (P-09) check log",
        f"input: {VO.relative_to(ROOT).as_posix()} ; factors: {CONFIG.relative_to(ROOT).as_posix()}",
        f"rows in standard table: {len(std)} (vo2020 {len(vo)}; extra {len(std) - len(vo)})",
        f"vo2020 measured rows by region: {counts} (expected North 20, Central 29, South 24)",
        f"uncertain seasonal totals flagged: {int(vo.uncertain_total.sum())} (expected 4)",
        f"year filled: {int(std.year.notna().sum())} of {len(std)} (years pending P-36)",
        f"Tier 1, Tier 2 South and field study equal configs/T7-03.yaml: {same_as_course}",
    ]
    log += [f"factor set {label} ({kind}): {ef}" for label, kind, ef, _ in sets]
    log += skipped
    log.append(f"rows where the full rule (SF {SF_CHECK}, own days, GWP {GWP_CH4}) differs from "
               f"rate > {threshold} x factor: {mismatches} (expected 0)")
    ok = (counts == {"Central": 29, "North": 20, "South": 24} and int(vo.uncertain_total.sum()) == 4
          and mismatches == 0 and same_as_course)
    log.append("all checks passed" if ok else "CHECK FAILED")

    OUT_STD.parent.mkdir(parents=True, exist_ok=True)
    std.to_csv(OUT_STD, index=False, lineterminator="\n")
    tab.round(4).to_csv(OUT_TAB, index=False, lineterminator="\n")

    t = tab[(tab.rows == "all rows") & (tab.kind == "main") & (tab.season != "all") & (tab.region != "All")].copy()
    t["order"] = t.factor_set.map({s: i for i, s in enumerate(MAIN_TEX)})
    t = t.sort_values(["order"], kind="stable")
    fmt = lambda a, b, c: "" if pd.isna(a) else f"{a:.2f} [{b:.2f}, {c:.2f}]" if not pd.isna(b) else f"{a:.2f} [--]"
    t["Flagged"] = [f"{k}/{n}" for k, n in zip(t.flagged, t.n)]
    t["Share flagged [95% CI]"] = [fmt(a, b, c) for a, b, c in zip(t.share_flagged, t.share_ci_lo, t.share_ci_hi)]
    t["Median paid share [95% CI]"] = [fmt(a, b, c) for a, b, c in zip(t.median_paid_share, t.median_ci_lo, t.median_ci_hi)]
    t = t.rename(columns={"factor_set": "Factor set", "region": "Region", "season": "Season", "factor": "Factor"})
    cols = ["Factor set", "Region", "Season", "Factor", "Flagged", "Share flagged [95% CI]", "Median paid share [95% CI]"]
    tex = t[cols].to_latex(index=False, float_format="%.2f", escape=True)
    OUT_TAB.with_suffix(".tex").write_text(
        "% SCFF27 E1 (P-09), main factor sets, all 73 rows; built by scripts/paper/scff_e1_false_alarms.py\n" + tex,
        encoding="utf-8")

    OUT_LOG.parent.mkdir(parents=True, exist_ok=True)
    OUT_LOG.write_text("\n".join(log) + "\n", encoding="utf-8")
    print("\n".join(log))
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
