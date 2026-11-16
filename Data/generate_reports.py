#!/usr/bin/env python3
"""
GreenPaddy - simulated field-report generator
=============================================

Creates a labelled dataset of rice-field carbon-credit reports for training and
testing the AI fraud check (Isolation Forest) and the rule-based baseline (RQ2).

Honest reports follow the IPCC rice-methane equation as Vietnam applies it:

    avoided CH4 per ha (kg) = EF_season x (1 - SF_water) x days
    avoided CO2e (tonnes)   = avoided CH4 per ha x area x GWP / 1000

Sources (cite these in the report)
  [1] Nguyen et al. (2026), Environmental Challenges 23, 101524:
      Vietnam Tier 2 baseline factors for the South, early 1.95 / mid 1.83 / late 2.20 kg CH4/ha/day.
  [2] IPCC 2019 Refinement, Vol. 4, Ch. 5, Eq. 5.1: water-regime scaling factors,
      continuous flooding 1.00 / single drainage 0.71 / multiple drainage 0.55.
  [3] Open-Meteo Historical Weather API (ERA5 reanalysis): real daily rainfall per site.
  [4] RiceAtlas (Laborte et al., 2017): use it to check SEASON_WINDOWS below.
  [5] Thi Bach Thuong et al. (2023), International Rice Congress, doi:10.5281/zenodo.10398652:
      Mekong Delta field trial, flooded EF 2.92-3.00 kg CH4/ha/day and AWD scaling factor 0.38-0.41.
      Used as a calibration check only: it shows the values in [1] and [2] are conservative.

Assumptions (state these in the report, they are not measured facts)
  * Season windows are approximate; "early/mid/late" in [1] are mapped to
    Winter-Spring / Summer-Autumn / Autumn-Winter.
  * GWP of CH4 = 28 (IPCC AR5, 100-year).
  * Heavy rain makes drying harder, so honest AWD fields achieve less reduction in wet seasons
    ([5] notes AWD may be impractical in wet seasons). The exact rain_factor curve is our choice.
  * Field-to-field variability and reporting noise are random.

Fraud types injected (labelled in `is_fraud` and `fraud_type`)
  inflated_claim      claim multiplied by 1.6-3.0x                 -> numbers too big
  phantom_awd         field stayed flooded but claims full AWD     -> plausible numbers, odd context
                      reduction; few water-level logs; more likely
                      in rainy seasons
  duplicate_evidence  reuses another report's evidence hash        -> caught by a hash check, not AI

Feature columns for the model:
  area_ha, days, drain_events, season_rain_mm, log_entries, claim_per_ha, claim_vs_formula
  (one-hot encode `season` if you want). Never feed is_fraud, fraud_type, report_id or
  evidence_hash to the model: they are labels or identifiers.

Usage
  pip install pandas numpy requests
  python generate_reports.py                    # real rainfall from Open-Meteo, 5,000 reports
  python generate_reports.py --offline          # no internet: synthetic rainfall
  python generate_reports.py --n 10000 --fraud-rate 0.05 --seed 7
  python generate_reports.py --refresh-rain     # re-download all rainfall, ignoring the cache

The rainfall cache (data/rainfall_cache.csv) only stores real ERA5 data. If a site fails to
download, the run uses synthetic rainfall for it (marked in the rain_source column) and the
next run retries that site automatically.
"""

import argparse
import hashlib
import os
from datetime import date, timedelta

import numpy as np
import pandas as pd

# ----------------------------------------------------------------------------- constants
GWP_CH4 = 28
EF_SOUTH = {"early": 1.95, "mid": 1.83, "late": 2.20}                         # [1]
SF_WATER = {"flooded": 1.00, "single_drainage": 0.71, "multiple_drainage": 0.55}  # [2]

# season -> (start month, start day, year offset relative to the season's year)
SEASON_WINDOWS = {
    "early": (12, 1, -1),   # Winter-Spring (Dong Xuan), roughly Dec -> Mar
    "mid":   (4, 15, 0),    # Summer-Autumn (He Thu), roughly Apr -> Jul
    "late":  (8, 15, 0),    # Autumn-Winter (Thu Dong), roughly Aug -> Nov
}

SITES = {  # approximate town-centre coordinates in the Mekong Delta
    "Long Xuyen": (10.38, 105.42),
    "Rach Gia":   (10.01, 105.08),
    "Cao Lanh":   (10.46, 105.63),
    "Can Tho":    (10.03, 105.78),
    "Soc Trang":  (9.60, 105.97),
    "Vi Thanh":   (9.78, 105.47),
    "Tra Vinh":   (9.93, 106.34),
    "Tan An":     (10.54, 106.41),
}
YEARS = list(range(2019, 2026))
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

# rough Mekong Delta monthly rainfall (mm/day), only used in --offline mode
MONTHLY_MEAN_MM_DAY = {1: 0.5, 2: 0.3, 3: 0.5, 4: 1.5, 5: 5.5, 6: 7.0,
                       7: 7.4, 8: 7.4, 9: 9.0, 10: 9.0, 11: 4.5, 12: 1.5}


# ----------------------------------------------------------------------------- rainfall
def fetch_daily_rain(lat, lon, start, end):
    """Daily precipitation (mm) from Open-Meteo's ERA5 archive. Free, no API key."""
    import requests
    params = {"latitude": lat, "longitude": lon, "start_date": start, "end_date": end,
              "daily": "precipitation_sum", "timezone": "Asia/Ho_Chi_Minh"}
    r = requests.get(ARCHIVE_URL, params=params, timeout=60)
    r.raise_for_status()
    daily = r.json()["daily"]
    return pd.Series(daily["precipitation_sum"], index=pd.to_datetime(daily["time"])).fillna(0.0)


def synthetic_daily_rain(rng, start, end):
    idx = pd.date_range(start, end, freq="D")
    means = np.array([MONTHLY_MEAN_MM_DAY[m] for m in idx.month])
    return pd.Series(rng.gamma(0.6, np.maximum(means, 0.05) / 0.6), index=idx)


def fetch_with_retries(lat, lon, start, end, attempts=4):
    """Retry with growing pauses: Open-Meteo sometimes times out on bursts of requests."""
    import time
    for k in range(attempts):
        try:
            return fetch_daily_rain(lat, lon, start, end)
        except Exception as exc:
            if k == attempts - 1:
                raise
            wait = 5 * (k + 1)
            print(f"  attempt {k + 1} failed ({type(exc).__name__}); retrying in {wait}s")
            time.sleep(wait)


def load_rainfall(rng, offline, cache_path, refresh=False):
    """Return ({site: daily rainfall Series}, {site: "era5" | "synthetic"}).

    Only real ERA5 data is written to the cache. Sites that could not be fetched use
    synthetic rainfall for this run and are retried automatically on the next run.
    """
    import time
    start, end = f"{YEARS[0] - 1}-12-01", f"{YEARS[-1]}-12-31"
    rain, source = {}, {}

    if os.path.exists(cache_path) and not refresh:
        cached = pd.read_csv(cache_path, index_col=0, parse_dates=True)
        for site in cached.columns:
            if site in SITES:
                rain[site], source[site] = cached[site], "era5"
        print(f"Loaded real rainfall for {len(rain)} site(s) from {cache_path}")

    missing = [s for s in SITES if s not in rain]
    for site in missing:
        lat, lon = SITES[site]
        if not offline:
            try:
                rain[site], source[site] = fetch_with_retries(lat, lon, start, end), "era5"
                print(f"Fetched rainfall for {site}")
                time.sleep(1)  # be gentle with the free API
                continue
            except Exception as exc:  # network down, rate limit, etc.
                print(f"WARNING: could not fetch {site} ({type(exc).__name__}); "
                      f"using synthetic rainfall for this run only")
        rain[site], source[site] = synthetic_daily_rain(rng, start, end), "synthetic"

    real = {s: rain[s] for s in SITES if source[s] == "era5"}
    if real:
        pd.DataFrame(real).to_csv(cache_path)
        print(f"Saved real rainfall for {len(real)} site(s) to {cache_path}")
    n_syn = sum(v == "synthetic" for v in source.values())
    if n_syn:
        print(f"NOTE: {n_syn} site(s) use synthetic rainfall; run the script again to retry them.")
    return rain, source


def season_rain_mm(rain, site, season, year, days):
    m, d, off = SEASON_WINDOWS[season]
    start = date(year + off, m, d)
    end = start + timedelta(days=int(days) - 1)
    return float(rain[site].loc[str(start):str(end)].sum())


# ----------------------------------------------------------------------------- emissions model
def expected_per_ha(season, regime, days):
    """Formula value a verifier would compute from the claimed regime (t CO2e per ha)."""
    kg_ch4 = EF_SOUTH[season] * (1 - SF_WATER[regime]) * days
    return kg_ch4 * GWP_CH4 / 1000


def rain_factor(season_rain):
    """Share of the ideal reduction an honest farmer achieves: 1.0 when dry, down to 0.6 when very wet."""
    return float(np.clip(1 - (season_rain - 400) / 1500, 0.6, 1.0))


def evidence_hash(rng, report_id):
    """Stand-in for the IPFS hash of the water-level logs and photos."""
    return hashlib.sha256(f"{report_id}-{rng.random()}".encode()).hexdigest()


# ----------------------------------------------------------------------------- generation
def make_honest(rng, rain, n, source):
    rows = []
    sites = list(SITES)
    for i in range(n):
        site = rng.choice(sites)
        season = rng.choice(list(EF_SOUTH))
        year = int(rng.choice(YEARS))
        area = float(np.clip(rng.lognormal(np.log(5), 0.6), 0.5, 25))
        regime = "multiple_drainage" if rng.random() < 0.75 else "single_drainage"
        drains = 1 if regime == "single_drainage" else int(rng.integers(2, 6))
        days = int(rng.integers(90, 111))
        rain_mm = season_rain_mm(rain, site, season, year, days)

        formula = expected_per_ha(season, regime, days)
        true_per_ha = formula * rain_factor(rain_mm) * rng.lognormal(0, 0.15)  # field variability
        claim_per_ha = true_per_ha * (1 + rng.normal(0, 0.05))                 # reporting noise
        logs = max(1, int(round(days / rng.uniform(4, 8) + rng.normal(0, 2))))

        report_id = f"R{i:05d}"
        rows.append({
            "report_id": report_id, "site": site, "lat": SITES[site][0], "lon": SITES[site][1],
            "season": season, "year": year, "area_ha": area, "days": days,
            "water_regime": regime, "drain_events": drains, "season_rain_mm": rain_mm,
            "rain_source": source[site],
            "log_entries": logs, "claim_per_ha": claim_per_ha, "expected_per_ha": formula,
            "evidence_hash": evidence_hash(rng, report_id),
            "is_fraud": 0, "fraud_type": "none",
        })
    return pd.DataFrame(rows)


def inject_fraud(rng, df, fraud_rate):
    n_fraud = int(round(len(df) * fraud_rate))
    counts = rng.multinomial(n_fraud, [0.50, 0.35, 0.15])  # inflated, phantom, duplicate
    taken = set()

    # phantom AWD: more likely in wet seasons (that is when skipping drainage is tempting)
    weights = df["season_rain_mm"].to_numpy() + 50
    phantom = rng.choice(df.index, size=counts[1], replace=False, p=weights / weights.sum())
    taken.update(phantom)
    for i in phantom:
        days, season = df.at[i, "days"], df.at[i, "season"]
        df.at[i, "water_regime"] = "multiple_drainage"
        df.at[i, "drain_events"] = int(rng.integers(2, 6))
        # claims the full ideal reduction, ignoring rain, although the field stayed flooded
        df.at[i, "expected_per_ha"] = expected_per_ha(season, "multiple_drainage", days)
        df.at[i, "claim_per_ha"] = df.at[i, "expected_per_ha"] * (1 + rng.normal(0, 0.05))
        df.at[i, "log_entries"] = max(0, int(round(df.at[i, "log_entries"] * rng.uniform(0.2, 0.5))))
        df.at[i, "is_fraud"], df.at[i, "fraud_type"] = 1, "phantom_awd"

    free = df.index.difference(list(taken))
    inflated = rng.choice(free, size=counts[0], replace=False)
    taken.update(inflated)
    for i in inflated:
        df.at[i, "claim_per_ha"] *= rng.uniform(1.6, 3.0)
        df.at[i, "is_fraud"], df.at[i, "fraud_type"] = 1, "inflated_claim"

    free = df.index.difference(list(taken))
    dup = rng.choice(free, size=counts[2], replace=False)
    honest_pool = df.index.difference(list(taken | set(dup)))
    for i in dup:
        df.at[i, "evidence_hash"] = df.at[rng.choice(honest_pool), "evidence_hash"]
        df.at[i, "is_fraud"], df.at[i, "fraud_type"] = 1, "duplicate_evidence"
    return df


def finalise(df):
    df["claim_t"] = df["claim_per_ha"] * df["area_ha"]
    df["claim_vs_formula"] = df["claim_per_ha"] / df["expected_per_ha"]
    for col, dp in [("area_ha", 2), ("season_rain_mm", 1), ("claim_per_ha", 3),
                    ("expected_per_ha", 3), ("claim_t", 3), ("claim_vs_formula", 3)]:
        df[col] = df[col].round(dp)
    order = ["report_id", "site", "lat", "lon", "season", "year", "area_ha", "days",
             "water_regime", "drain_events", "season_rain_mm", "log_entries",
             "claim_t", "claim_per_ha", "expected_per_ha", "claim_vs_formula",
             "rain_source", "evidence_hash", "is_fraud", "fraud_type"]
    return df[order]


def summary(df):
    syn = (df["rain_source"] == "synthetic").mean()
    if syn:
        print(f"\nWARNING: {syn:.0%} of reports use synthetic rainfall (see rain_source column)")
    print(f"\n{len(df):,} reports, {df['is_fraud'].sum():,} fraudulent "
          f"({df['is_fraud'].mean():.1%})")
    print(df.groupby("fraud_type")[["claim_per_ha", "claim_vs_formula", "log_entries", "season_rain_mm"]]
            .median().round(2).to_string())
    # preview: what a simple rule ("claim > 1.5x formula") would catch per fraud type
    rule = df["claim_vs_formula"] > 1.5
    dup = df["evidence_hash"].duplicated(keep=False)
    print("\nShare flagged by the simple rule (claim > 1.5x formula):")
    print(rule.groupby(df["fraud_type"]).mean().round(2).to_string())
    print(f"\nReports sharing an evidence hash: {dup.sum()} (a hash check catches these, no AI needed)")


def main():
    ap = argparse.ArgumentParser(description="Generate simulated GreenPaddy field reports")
    ap.add_argument("--n", type=int, default=5000, help="number of reports")
    ap.add_argument("--fraud-rate", type=float, default=0.05, help="share of fraudulent reports")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--offline", action="store_true", help="skip Open-Meteo, use synthetic rainfall")
    ap.add_argument("--refresh-rain", action="store_true", help="ignore the cache and re-download rainfall")
    ap.add_argument("--out", default="data/field_reports.csv")
    args = ap.parse_args()

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    rng = np.random.default_rng(args.seed)
    cache = os.path.join(os.path.dirname(args.out) or ".", "rainfall_cache.csv")

    rain, source = load_rainfall(rng, args.offline, cache, args.refresh_rain)
    df = make_honest(rng, rain, args.n, source)
    df = inject_fraud(rng, df, args.fraud_rate)
    df = finalise(df)
    df.to_csv(args.out, index=False)
    print(f"Saved {args.out}")
    summary(df)


if __name__ == "__main__":
    main()
