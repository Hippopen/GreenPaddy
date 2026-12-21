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

Factor sets (configs/T7-03.yaml): Tier 1 (IPCC 2019, 1.22) and field study (Vo et al. 2024, 2.96)
for every region; Tier 2 (Nguyen et al. 2026, 1.95 / 1.83 / 2.20 for early / mid / late) for the
South only: no North or Central Tier 2 source is available (DEVIATIONS D31).

Intervals: share flagged, exact (Clopper-Pearson) 95 %; median paid share, distribution-free
order-statistic interval with exact coverage >= 95 % (empty when n is too small to reach 95 %).
Every result is given with and without the 4 rows whose seasonal totals are uncertain
(N6 early, N7 early, S9 early, S9 mid; Data/real/README.md, section 4).

--extra: CSV files in the standard-table columns (STD_COLS), appended as more rows (emailed data).
Outputs: results/processed/SCFF_E1_standard_table.csv, results/tables/Tab_SCFF_E1_false_alarms.csv
and .tex, results/logs/SCFF_E1_check.txt. Deterministic: no random draws.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import beta, binom

ROOT = Path(__file__).resolve().parents[2]
VO = ROOT / "Data" / "real" / "vo2020" / "vo2020_sites.csv"
FACTORS = ROOT / "configs" / "T7-03.yaml"
OUT_STD = ROOT / "results" / "processed" / "SCFF_E1_standard_table.csv"
OUT_TAB = ROOT / "results" / "tables" / "Tab_SCFF_E1_false_alarms.csv"
OUT_LOG = ROOT / "results" / "logs" / "SCFF_E1_check.txt"

THRESHOLD = 1.5
GWP_CH4 = 28
SF_CHECK = 0.55            # any SF works: it cancels (IPCC multiple drainage used for the check)
SEASON = {"E": "early", "M": "mid", "L": "late"}
UNCERTAIN = {("North", "N6", "early"), ("North", "N7", "early"), ("South", "S9", "early"), ("South", "S9", "mid")}
TIER2_REGIONS = {"South"}  # D31: Tier 2 factors exist for the South only
STD_COLS = ["dataset", "site", "region", "zone", "season", "year", "days", "ch4_rate", "ch4_se",
            "water_regime", "measured_reduction", "uncertain_total", "source_ref"]
SET_LABEL = {"tier1": "Tier 1", "tier2": "Tier 2", "field_study": "Field study"}
REGIONS = ["North", "Central", "South"]
SEASONS = ["early", "mid", "late"]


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


def factor_sets():
    fs = yaml.safe_load(FACTORS.read_text(encoding="utf-8"))["factor_sets"]
    out = {}
    for name, v in fs.items():
        ef = v["ef"]
        out[name] = ef if isinstance(ef, dict) else {s: ef for s in SEASONS}
    return out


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


def evaluate(std, sets):
    rows = []
    for name, ef in sets.items():
        regions = [r for r in REGIONS if name != "tier2" or r in TIER2_REGIONS]
        d = std[std.region.isin(regions)].copy()
        d["factor"] = d.season.map(ef)
        d["flag"] = d.ch4_rate > THRESHOLD * d.factor
        d["paid_share"] = (d.factor / d.ch4_rate).clip(upper=1)
        d["above"] = d.ch4_rate > d.factor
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
                    "factor_set": SET_LABEL[name], "rows": subset, "region": region, "season": season,
                    "factor": g.factor.iloc[0] if g.factor.nunique() == 1 else np.nan,
                    "n": n, "flagged": k, "share_flagged": k / n, "share_ci_lo": lo, "share_ci_hi": hi,
                    "median_paid_share": g.paid_share.median(), "median_ci_lo": m_lo, "median_ci_hi": m_hi,
                    "median_ci_coverage": cover,
                    "n_above_factor": len(ga),
                    "median_paid_share_above": ga.paid_share.median() if len(ga) else np.nan,
                    "median_above_ci_lo": ma_lo, "median_above_ci_hi": ma_hi,
                })
    return pd.DataFrame(rows), d


def rule_check(std, sets):
    """The full claim-vs-formula rule equals rate > 1.5 x factor on every row and factor set."""
    bad = 0
    for ef in sets.values():
        f = std.season.map(ef)
        claim = std.ch4_rate * std.days * (1 - SF_CHECK) * GWP_CH4 / 1000
        expected = f * std.days * (1 - SF_CHECK) * GWP_CH4 / 1000
        bad += int(((claim / expected > THRESHOLD) != (std.ch4_rate > THRESHOLD * f)).sum())
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--extra", nargs="*", default=[], help="more rows in the standard-table columns")
    args = ap.parse_args()

    std = standard_table(args.extra)
    sets = factor_sets()
    tab, _ = evaluate(std, sets)

    vo = std[std.dataset == "vo2020"]
    counts = vo.groupby("region").size().to_dict()
    log = [
        "SCFF27 E1 (P-09) check log",
        f"input: {VO.relative_to(ROOT).as_posix()} ; factors: {FACTORS.relative_to(ROOT).as_posix()}",
        f"rows in standard table: {len(std)} (vo2020 {len(vo)}; extra {len(std) - len(vo)})",
        f"vo2020 measured rows by region: {counts} (expected North 20, Central 29, South 24)",
        f"uncertain seasonal totals flagged: {int(vo.uncertain_total.sum())} (expected 4)",
        f"year filled: {int(std.year.notna().sum())} of {len(std)} (years pending P-36)",
        f"factor sets: { {SET_LABEL[k]: v for k, v in sets.items()} }; Tier 2 regions: {sorted(TIER2_REGIONS)}",
        f"rows where the full rule (SF {SF_CHECK}, own days, GWP {GWP_CH4}) differs from rate > {THRESHOLD} x factor: "
        f"{rule_check(std, sets)} (expected 0)",
    ]
    ok = (counts == {"Central": 29, "North": 20, "South": 24} and int(vo.uncertain_total.sum()) == 4
          and rule_check(std, sets) == 0)
    log.append("all checks passed" if ok else "CHECK FAILED")

    OUT_STD.parent.mkdir(parents=True, exist_ok=True)
    std.to_csv(OUT_STD, index=False, lineterminator="\n")
    tab.round(4).to_csv(OUT_TAB, index=False, lineterminator="\n")

    t = tab[(tab.rows == "all rows") & (tab.season != "all") & (tab.region != "All")].copy()
    fmt = lambda a, b, c: "" if pd.isna(a) else f"{a:.2f} [{b:.2f}, {c:.2f}]" if not pd.isna(b) else f"{a:.2f} [--]"
    t["Flagged"] = [f"{k}/{n}" for k, n in zip(t.flagged, t.n)]
    t["Share flagged [95% CI]"] = [fmt(a, b, c) for a, b, c in zip(t.share_flagged, t.share_ci_lo, t.share_ci_hi)]
    t["Median paid share [95% CI]"] = [fmt(a, b, c) for a, b, c in zip(t.median_paid_share, t.median_ci_lo, t.median_ci_hi)]
    t = t.rename(columns={"factor_set": "Factor set", "region": "Region", "season": "Season", "factor": "Factor"})
    cols = ["Factor set", "Region", "Season", "Factor", "Flagged", "Share flagged [95% CI]", "Median paid share [95% CI]"]
    tex = t[cols].to_latex(index=False, float_format="%.2f", escape=True)
    OUT_TAB.with_suffix(".tex").write_text(
        "% SCFF27 E1 (P-09), all 73 rows; built by scripts/paper/scff_e1_false_alarms.py\n" + tex, encoding="utf-8")

    OUT_LOG.parent.mkdir(parents=True, exist_ok=True)
    OUT_LOG.write_text("\n".join(log) + "\n", encoding="utf-8")
    print("\n".join(log))
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
