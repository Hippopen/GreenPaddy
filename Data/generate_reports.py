#!/usr/bin/env python3
"""
GreenPaddy - Week 3 simulated field-report generator (v2)
=========================================================

Week 3 changes owned by Role 4 (Data & AI):
  * persistent cooperatives and registered fields;
  * repeated field-season reports across 2019-2025;
  * registered_area_ha vs reported_area_ha;
  * six balanced fraud types;
  * AI features area_ratio and logs_per_day.

The emissions assumptions follow the same project baseline as v1:
  - Vietnam South Tier-2 CH4 EFs: early 1.95, mid 1.83, late 2.20 kg CH4/ha/day.
  - Water scaling: flooded 1.00, single drainage 0.71, multiple drainage 0.55.
  - CH4 GWP100 = 28.
  - Rain factor is a project modelling assumption, not a measured relationship.

Default structure: 50 cooperatives x 20 fields = 1,000 registered fields.
Each field is sampled for 5 distinct season-year combinations from 2019-2025,
producing exactly 5,000 base reports before fraud labels are injected.
"""

import argparse
import hashlib
import os
from datetime import date, timedelta

import numpy as np
import pandas as pd

GWP_CH4 = 28
EF_SOUTH = {"early": 1.95, "mid": 1.83, "late": 2.20}
SF_WATER = {"flooded": 1.00, "single_drainage": 0.71, "multiple_drainage": 0.55}

SEASON_WINDOWS = {
    "early": (12, 1, -1),
    "mid":   (4, 15, 0),
    "late":  (8, 15, 0),
}

SITES = {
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
MONTHLY_MEAN_MM_DAY = {
    1: 0.5, 2: 0.3, 3: 0.5, 4: 1.5, 5: 5.5, 6: 7.0,
    7: 7.4, 8: 7.4, 9: 9.0, 10: 9.0, 11: 4.5, 12: 1.5,
}

FRAUD_TYPES = [
    "inflated_claim",
    "phantom_awd",
    "duplicate_evidence",
    "inflated_area",
    "slight_inflation",
    "duplicate_field",
]


def fetch_daily_rain(lat, lon, start, end):
    import requests
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start,
        "end_date": end,
        "daily": "precipitation_sum",
        "timezone": "Asia/Ho_Chi_Minh",
    }
    r = requests.get(ARCHIVE_URL, params=params, timeout=60)
    r.raise_for_status()
    daily = r.json()["daily"]
    return pd.Series(
        daily["precipitation_sum"], index=pd.to_datetime(daily["time"])
    ).fillna(0.0)


def synthetic_daily_rain(rng, start, end):
    idx = pd.date_range(start, end, freq="D")
    means = np.array([MONTHLY_MEAN_MM_DAY[m] for m in idx.month])
    return pd.Series(rng.gamma(0.6, np.maximum(means, 0.05) / 0.6), index=idx)


def fetch_with_retries(lat, lon, start, end, attempts=4):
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
                time.sleep(1)
                continue
            except Exception as exc:
                print(
                    f"WARNING: could not fetch {site} ({type(exc).__name__}); "
                    "using synthetic rainfall for this run only"
                )
        rain[site], source[site] = synthetic_daily_rain(rng, start, end), "synthetic"

    real = {s: rain[s] for s in SITES if source[s] == "era5"}
    if real and missing:  # only rewrite the cache when something new was fetched
        pd.DataFrame(real).to_csv(cache_path)
    return rain, source


def season_rain_mm(rain, site, season, year, days):
    m, d, off = SEASON_WINDOWS[season]
    start = date(year + off, m, d)
    end = start + timedelta(days=int(days) - 1)
    return float(rain[site].loc[str(start):str(end)].sum())


def expected_per_ha(season, regime, days):
    kg_ch4 = EF_SOUTH[season] * (1 - SF_WATER[regime]) * days
    return kg_ch4 * GWP_CH4 / 1000


def rain_factor(season_rain):
    return float(np.clip(1 - (season_rain - 400) / 1500, 0.6, 1.0))


def evidence_hash(rng, report_id):
    return hashlib.sha256(f"{report_id}-{rng.random()}".encode()).hexdigest()


def build_registry(rng, n_coops, fields_per_coop):
    """Create fixed cooperative/site assignments and registered fields."""
    sites = list(SITES)
    site_assignments = [sites[i % len(sites)] for i in range(n_coops)]
    rng.shuffle(site_assignments)

    rows = []
    field_counter = 0
    for c in range(n_coops):
        coop_id = f"C{c + 1:03d}"
        site = site_assignments[c]
        for _ in range(fields_per_coop):
            field_counter += 1
            registered = float(np.clip(rng.lognormal(np.log(5), 0.6), 0.5, 25))
            rows.append(
                {
                    "coop_id": coop_id,
                    "field_id": f"F{field_counter:05d}",
                    "site": site,
                    "lat": SITES[site][0],
                    "lon": SITES[site][1],
                    "registered_area_ha": registered,
                }
            )
    return pd.DataFrame(rows)


def make_base_reports(rng, rain, source, registry, seasons_per_field):
    """Generate unique honest field-season reports before fraud injection."""
    all_slots = [(year, season) for year in YEARS for season in EF_SOUTH]
    if seasons_per_field > len(all_slots):
        raise ValueError("seasons_per_field exceeds available year-season combinations")

    rows = []
    report_counter = 0
    for field in registry.itertuples(index=False):
        chosen = rng.choice(len(all_slots), size=seasons_per_field, replace=False)
        for slot_idx in chosen:
            year, season = all_slots[int(slot_idx)]
            days = int(rng.integers(90, 111))
            regime = "multiple_drainage" if rng.random() < 0.75 else "single_drainage"
            drains = 1 if regime == "single_drainage" else int(rng.integers(2, 6))
            rain_mm = season_rain_mm(rain, field.site, season, year, days)
            formula = expected_per_ha(season, regime, days)
            true_per_ha = formula * rain_factor(rain_mm) * rng.lognormal(0, 0.15)
            claim_per_ha = max(0.001, true_per_ha * (1 + rng.normal(0, 0.05)))
            logs = max(1, int(round(days / rng.uniform(4, 8) + rng.normal(0, 2))))
            report_id = f"R{report_counter:05d}"
            report_counter += 1

            rows.append(
                {
                    "report_id": report_id,
                    "coop_id": field.coop_id,
                    "field_id": field.field_id,
                    "site": field.site,
                    "lat": field.lat,
                    "lon": field.lon,
                    "season": season,
                    "year": year,
                    "registered_area_ha": field.registered_area_ha,
                    "reported_area_ha": field.registered_area_ha,
                    "days": days,
                    "water_regime": regime,
                    "drain_events": drains,
                    "season_rain_mm": rain_mm,
                    "rain_source": source[field.site],
                    "log_entries": logs,
                    "claim_per_ha": claim_per_ha,
                    "expected_per_ha": formula,
                    "evidence_hash": evidence_hash(rng, report_id),
                    "is_fraud": 0,
                    "fraud_type": "none",
                }
            )

    df = pd.DataFrame(rows)
    if df.duplicated(["field_id", "season", "year"]).any():
        raise AssertionError("Base generator produced duplicate field-season reports")
    return df


def _balanced_counts(n_total, n_types):
    base, rem = divmod(n_total, n_types)
    return [base + (1 if i < rem else 0) for i in range(n_types)]


def inject_fraud(rng, df, fraud_rate):
    """Inject six non-overlapping fraud types with approximately equal counts."""
    n_fraud = int(round(len(df) * fraud_rate))
    counts = dict(zip(FRAUD_TYPES, _balanced_counts(n_fraud, len(FRAUD_TYPES))))
    available = set(df.index)

    # Make phantom AWD preferentially occur in wet reports.
    n = counts["phantom_awd"]
    pool = np.array(sorted(available))
    weights = df.loc[pool, "season_rain_mm"].to_numpy() + 50
    idxs = rng.choice(pool, size=n, replace=False, p=weights / weights.sum())
    for i in idxs:
        days, season = int(df.at[i, "days"]), df.at[i, "season"]
        df.at[i, "water_regime"] = "multiple_drainage"
        df.at[i, "drain_events"] = int(rng.integers(2, 6))
        df.at[i, "expected_per_ha"] = expected_per_ha(season, "multiple_drainage", days)
        # Fraud claims near ideal AWD reduction even when wet; sparse logs are the subtle signal.
        df.at[i, "claim_per_ha"] = df.at[i, "expected_per_ha"] * (1 + rng.normal(0, 0.04))
        df.at[i, "log_entries"] = max(0, int(round(df.at[i, "log_entries"] * rng.uniform(0.2, 0.5))))
        df.at[i, "is_fraud"], df.at[i, "fraud_type"] = 1, "phantom_awd"
    available.difference_update(map(int, idxs))

    # Big claim inflation: easy for the >1.5x formula rule.
    idxs = rng.choice(sorted(available), size=counts["inflated_claim"], replace=False)
    for i in idxs:
        df.at[i, "claim_per_ha"] *= rng.uniform(1.6, 3.0)
        df.at[i, "is_fraud"], df.at[i, "fraud_type"] = 1, "inflated_claim"
    available.difference_update(map(int, idxs))

    # Small claim inflation: intentionally below the 1.5x rule threshold.
    idxs = rng.choice(sorted(available), size=counts["slight_inflation"], replace=False)
    for i in idxs:
        df.at[i, "claim_per_ha"] *= rng.uniform(1.10, 1.20)
        df.at[i, "is_fraud"], df.at[i, "fraud_type"] = 1, "slight_inflation"
    available.difference_update(map(int, idxs))

    # Inflated area: per-ha claim remains plausible, total claim rises through reported area.
    idxs = rng.choice(sorted(available), size=counts["inflated_area"], replace=False)
    for i in idxs:
        df.at[i, "reported_area_ha"] = df.at[i, "registered_area_ha"] * rng.uniform(1.3, 2.0)
        df.at[i, "is_fraud"], df.at[i, "fraud_type"] = 1, "inflated_area"
    available.difference_update(map(int, idxs))

    # Duplicate evidence: reuse a hash from a clean, non-selected report.
    idxs = rng.choice(sorted(available), size=counts["duplicate_evidence"], replace=False)
    source_pool = np.array(sorted(available.difference(map(int, idxs))))
    for i in idxs:
        src = int(rng.choice(source_pool))
        df.at[i, "evidence_hash"] = df.at[src, "evidence_hash"]
        df.at[i, "is_fraud"], df.at[i, "fraud_type"] = 1, "duplicate_evidence"
    available.difference_update(map(int, idxs))

    # Duplicate physical field-season: a different cooperative claims an already-reported field.
    idxs = rng.choice(sorted(available), size=counts["duplicate_field"], replace=False)
    reserved_targets = set(map(int, idxs))
    source_candidates = sorted(available.difference(reserved_targets))
    for i in idxs:
        row = df.loc[i]
        same_slot = df.loc[source_candidates]
        same_slot = same_slot[
            (same_slot["season"] == row["season"])
            & (same_slot["year"] == row["year"])
            & (same_slot["site"] == row["site"])
            & (same_slot["coop_id"] != row["coop_id"])
        ]
        if same_slot.empty:
            same_slot = df.loc[source_candidates]
            same_slot = same_slot[
                (same_slot["season"] == row["season"])
                & (same_slot["year"] == row["year"])
                & (same_slot["coop_id"] != row["coop_id"])
            ]
        if same_slot.empty:
            raise RuntimeError("Could not find source field for duplicate_field fraud")
        src = same_slot.iloc[int(rng.integers(0, len(same_slot)))]
        df.at[i, "field_id"] = src["field_id"]
        df.at[i, "registered_area_ha"] = src["registered_area_ha"]
        # Fraudster reports a plausible area for the stolen field so area check alone does not catch it.
        df.at[i, "reported_area_ha"] = src["registered_area_ha"]
        df.at[i, "site"] = src["site"]
        df.at[i, "lat"] = src["lat"]
        df.at[i, "lon"] = src["lon"]
        df.at[i, "is_fraud"], df.at[i, "fraud_type"] = 1, "duplicate_field"
    available.difference_update(map(int, idxs))

    return df


def finalise(df):
    df["area_ratio"] = df["reported_area_ha"] / df["registered_area_ha"]
    df["logs_per_day"] = df["log_entries"] / df["days"]
    df["claim_t"] = df["claim_per_ha"] * df["reported_area_ha"]
    df["claim_vs_formula"] = df["claim_per_ha"] / df["expected_per_ha"]

    for col, dp in [
        ("registered_area_ha", 2),
        ("reported_area_ha", 2),
        ("area_ratio", 3),
        ("season_rain_mm", 1),
        ("logs_per_day", 4),
        ("claim_per_ha", 3),
        ("expected_per_ha", 3),
        ("claim_t", 3),
        ("claim_vs_formula", 3),
    ]:
        df[col] = df[col].round(dp)

    order = [
        "report_id", "coop_id", "field_id", "site", "lat", "lon",
        "season", "year", "registered_area_ha", "reported_area_ha", "area_ratio",
        "days", "water_regime", "drain_events", "season_rain_mm", "log_entries",
        "logs_per_day", "claim_t", "claim_per_ha", "expected_per_ha", "claim_vs_formula",
        "rain_source", "evidence_hash", "is_fraud", "fraud_type",
    ]
    return df[order]


def validate(df, n_coops, fields_per_coop, fraud_rate):
    expected_fields = n_coops * fields_per_coop
    assert df["coop_id"].nunique() == n_coops
    assert df.loc[df["fraud_type"] != "duplicate_field", "field_id"].nunique() <= expected_fields
    assert set(df.loc[df.is_fraud == 1, "fraud_type"].unique()) == set(FRAUD_TYPES)
    actual_rate = df["is_fraud"].mean()
    assert abs(actual_rate - fraud_rate) <= 1 / len(df) + 1e-9

    counts = df.loc[df.is_fraud == 1, "fraud_type"].value_counts()
    assert counts.max() - counts.min() <= 1

    # Among honest rows there must never be two reports for the same physical field-season.
    honest = df[df.is_fraud == 0]
    assert not honest.duplicated(["field_id", "season", "year"]).any()


def summary(df):
    print(f"\n{len(df):,} reports; {df['coop_id'].nunique()} coops; {df['field_id'].nunique()} field IDs")
    print(f"Fraud: {df['is_fraud'].sum():,} ({df['is_fraud'].mean():.1%})")
    print(df["fraud_type"].value_counts().to_string())
    print("\nMedian registered area:", round(df.drop_duplicates("field_id")["registered_area_ha"].median(), 2), "ha")
    print("Rain sources:", df["rain_source"].value_counts().to_dict())


def main():
    ap = argparse.ArgumentParser(description="Generate GreenPaddy Week 3 v2 reports")
    ap.add_argument("--n-coops", type=int, default=50)
    ap.add_argument("--fields-per-coop", type=int, default=20)
    ap.add_argument("--seasons-per-field", type=int, default=5)
    ap.add_argument("--fraud-rate", type=float, default=0.05)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--refresh-rain", action="store_true")
    ap.add_argument("--out", default="Data/field_reports.csv")
    ap.add_argument("--rain-cache", default="",
                    help="rainfall cache CSV (default: rainfall_cache.csv next to --out)")
    args = ap.parse_args()

    out_dir = os.path.dirname(args.out) or "."
    os.makedirs(out_dir, exist_ok=True)
    rng = np.random.default_rng(args.seed)
    cache = args.rain_cache or os.path.join(out_dir, "rainfall_cache.csv")

    rain, source = load_rainfall(rng, args.offline, cache, args.refresh_rain)
    registry = build_registry(rng, args.n_coops, args.fields_per_coop)
    df = make_base_reports(rng, rain, source, registry, args.seasons_per_field)
    df = inject_fraud(rng, df, args.fraud_rate)
    df = finalise(df)
    validate(df, args.n_coops, args.fields_per_coop, args.fraud_rate)
    df.to_csv(args.out, index=False)
    print(f"Saved {args.out}")
    summary(df)


if __name__ == "__main__":
    main()
