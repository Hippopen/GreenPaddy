"""Turn raw result files into paper-ready tables (CSV + LaTeX).

Raw files are never edited by hand. Every table in the slides and in the paper
must be produced by this script (or your own script) from results/raw/.

Sub-commands
------------
runs     ML / simulation runs in long format (one row = one run x one metric)
         columns: scenario_id, method, config_id, seed, fold, metric, value, ...
         -> mean, SD, n, 95% CI per method; paired difference vs the baseline
            with 95% CI, paired t-test, Wilcoxon, Holm-adjusted p.
gas      gas measurements, one row per call
         columns: scenario_id, contract, function, input_size, state, gas_used, ...
latency  Sepolia latency, one row per transaction
         columns: scenario_id, function, window, tx_hash, latency_s, ...
attacks  T1-03 (scripts/run_t1_baselines.py): blocked per attack and method, Hypothesis cases, mint gas
reuse    T1-04: reuses of retired tonnes per method, retire gas
gas_size T1-05: gas, storage bytes and personal fields per method and evidence size
t5_gas   T5 (scripts/run_t5_gas.py): gas per function x configuration x state x network vs the
         Week 4 estimate, ETH cost, and the H3a / H3c checks
t5_gas_main  T5 main-text table: selected configurations and the Sepolia flow receipts

Examples
--------
python scripts/aggregate.py runs    results/raw/T1-01_runs.csv --baseline baseline
python scripts/aggregate.py runs    results/raw/T1-01_runs.csv --baseline baseline --nb-ratio 0.25
python scripts/aggregate.py gas     results/raw/T5-01_gas.csv --gas-price-gwei 20
python scripts/aggregate.py latency results/raw/T5-02_latency.csv
python scripts/aggregate.py latency results/raw/T5-L_latency.csv --expect-windows W1,W2   # GreenPaddy T5-L
python scripts/aggregate.py attacks  results/raw/T1-03_attacks.csv
python scripts/aggregate.py reuse    results/raw/T1-04_sequences.csv
python scripts/aggregate.py gas_size results/raw/T1-05_gas.csv
python scripts/aggregate.py t5_gas   results/raw/T5_gas.csv --gas-price-gwei 3
python scripts/aggregate.py t5_gas_main results/raw/T5_gas.csv --receipts results/logs/sepolia_flow_receipts.csv
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

TABLE_DIR = Path(__file__).resolve().parents[1] / "results" / "tables"


def ci95(x):
    """Mean and 95% t confidence interval of a 1-D sample."""
    x = np.asarray(x, dtype=float)
    n, m = len(x), x.mean()
    if n < 2:
        return m, np.nan, np.nan
    h = stats.t.ppf(0.975, n - 1) * x.std(ddof=1) / np.sqrt(n)
    return m, m - h, m + h


def holm(pvals):
    """Holm-Bonferroni adjusted p-values (same order as input)."""
    p = np.asarray(pvals, dtype=float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (len(p) - rank) * p[i])
        adj[i] = min(1.0, running)
    return adj


def write(df, stem, caption):
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    csv, tex = TABLE_DIR / f"{stem}.csv", TABLE_DIR / f"{stem}.tex"
    df.to_csv(csv, index=False)
    with open(tex, "w", encoding="utf-8") as f:
        f.write(df.to_latex(index=False, float_format="%.4g", caption=caption, label=f"tab:{stem}", na_rep="--",
                            header=[str(c).replace("_", r"\_") for c in df.columns]).replace("±", r"$\pm$"))
    print(f"wrote {csv.name} and {tex.name}")


def cmd_runs(a):
    df = pd.read_csv(a.file)
    sid = a.stem or df["scenario_id"].iloc[0]
    key = [c for c in ("seed", "fold") if c in df.columns]
    # 1) summary per method x metric
    rows = []
    for (meth, met), g in df.groupby(["method", "metric"], sort=False):
        m, lo, hi = ci95(g["value"])
        rows.append(dict(method=meth, metric=met, n=len(g), mean=m,
                         sd=g["value"].std(ddof=1), ci95_low=lo, ci95_high=hi,
                         min=g["value"].min(), max=g["value"].max()))
    write(pd.DataFrame(rows), f"Tab_{sid}_summary",
          f"{sid}: mean, SD and 95\\% CI over runs")
    # 2) paired differences vs baseline (same seed / fold)
    base = df[df["method"] == a.baseline]
    if base.empty:
        print(f"no rows for baseline '{a.baseline}', skipping paired table")
        return
    rows = []
    for (meth, met), g in df[df["method"] != a.baseline].groupby(["method", "metric"], sort=False):
        b = base[base["metric"] == met]
        j = g.merge(b, on=key, suffixes=("", "_b"))
        d = (j["value"] - j["value_b"]).to_numpy()
        n = len(d)
        if n < 2:
            continue
        sd = d.std(ddof=1)
        # Nadeau-Bengio corrected variance for repeated CV (ratio = n_test / n_train)
        var_factor = (1.0 / n + a.nb_ratio) if a.nb_ratio else 1.0 / n
        se = sd * np.sqrt(var_factor)
        tq = stats.t.ppf(0.975, n - 1)
        t_stat = d.mean() / se if se > 0 else np.inf
        p_t = 2 * stats.t.sf(abs(t_stat), n - 1)
        try:
            p_w = stats.wilcoxon(d).pvalue
        except ValueError:
            p_w = np.nan
        rows.append(dict(method=meth, baseline=a.baseline, metric=met, n_pairs=n,
                         mean_diff=d.mean(), sd_diff=sd,
                         ci95_low=d.mean() - tq * se, ci95_high=d.mean() + tq * se,
                         p_ttest=p_t, p_wilcoxon=p_w,
                         wins=int((d > 0).sum()), losses=int((d < 0).sum())))
    out = pd.DataFrame(rows)
    if not out.empty:
        out["p_holm"] = holm(out["p_ttest"])
        out["ci_excludes_0"] = (out["ci95_low"] > 0) | (out["ci95_high"] < 0)
    write(out, f"Tab_{sid}_paired_vs_{a.baseline}",
          f"{sid}: paired difference vs {a.baseline} (95\\% CI, Holm-adjusted p)")


def cmd_gas(a):
    df = pd.read_csv(a.file)
    sid = a.stem or df["scenario_id"].iloc[0]
    by = [c for c in ("contract", "function", "input_size", "state") if c in df.columns]
    g = df.groupby(by, sort=False)["gas_used"]
    out = g.agg(n="count", mean="mean", min="min", max="max").reset_index()
    if "estimated_gas" in df.columns:
        est = df.groupby(by, sort=False)["estimated_gas"].first().reset_index()
        out = out.merge(est, on=by)
        out["diff_vs_estimate_pct"] = 100 * (out["mean"] / out["estimated_gas"] - 1)
    if "input_size" in out.columns:
        out["gas_per_item"] = out["mean"] / out["input_size"].clip(lower=1)
    out[f"cost_eth_at_{a.gas_price_gwei:g}gwei"] = out["mean"] * a.gas_price_gwei * 1e-9
    write(out, f"Tab_{sid}_gas",
          f"{sid}: gas per call (cost at {a.gas_price_gwei:g} gwei)")


def cmd_latency(a):
    df = pd.read_csv(a.file)
    sid = a.stem or df["scenario_id"].iloc[0]
    by = [c for c in ("function", "window") if c in df.columns]
    rows = []
    for k, g in df.groupby(by, sort=False):
        x = g["latency_s"]
        k = k if isinstance(k, tuple) else (k,)
        row = dict(zip(by, k), n=len(x), median=x.median(), p95=x.quantile(0.95), mean=x.mean(),
                   std=x.std(ddof=1), min=x.min(), max=x.max())
        if "included_within_3min" in g.columns:          # GreenPaddy T5-L columns, if present
            row["within_3min_share"] = g["included_within_3min"].astype(str).str.lower().eq("true").mean()
        if "effective_gas_price" in g.columns:
            row["median_gas_price_gwei"] = g["effective_gas_price"].median() / 1e9
            if "gas_used" in g.columns:
                row["total_fee_eth"] = (g["gas_used"] * g["effective_gas_price"]).sum() / 1e18
        rows.append(row)
    out = pd.DataFrame(rows)
    pending = [w for w in (a.expect_windows or "").split(",") if w and "window" in df.columns
               and w not in set(df["window"])]
    write(out, f"Tab_{sid}_latency",
          f"{sid}: confirmation latency on Sepolia in seconds (median, p95, mean and sample std, min, max; n per row)"
          + (f"; {', '.join(pending)} pending" if pending else ""))
    if pending:
        print(f"note: {', '.join(pending)} pending (no rows yet)")
    if (out["n"] < 100).any():
        print("note: p95 from fewer than 100 transactions is indicative only")


# ---------------------------------------------------------------- GreenPaddy chain scenarios
# T1-03/T1-04/T1-05 raw files are in the long format of scripts/run_t1_baselines.py
# (metric/value per row, plus contract, function, input_size, tx_hash, detail).

def _short_result(detail):
    """'(1) replay ...: replay of the used approval reverted: already credited' -> 'reverted: already credited'."""
    text = str(detail).split(": ", 1)[1] if ": " in str(detail) else str(detail)
    if "credits: " in text:                               # attack (7): where the credits went
        return text[text.index("credits: "):]
    if " reverted: " in text:
        return "reverted: " + text.split(" reverted: ", 1)[1].split(";")[0]
    if " accepted, " in text:
        return "accepted, " + text.split(" accepted, ", 1)[1].split(";")[0]
    return text


def _gas_summary(g):
    """'mean ± sample std (min-max)'; the std uses ddof=1."""
    return f"{g.mean():,.0f} ± {g.std(ddof=1):,.1f} ({g.min():,.0f}-{g.max():,.0f})"


def cmd_attacks(a):
    """T1-03: blocked yes/no per attack and method, totals, Hypothesis cases, mint gas."""
    df = pd.read_csv(a.file)
    sid = a.stem or df["scenario_id"].iloc[0]
    methods = ["ours", "baseline"]
    b = df[df["metric"] == "blocked"]
    rows = []
    for case, g in b.groupby("case", sort=False):
        r = {"attack": str(g["detail"].iloc[0]).split(": ", 1)[0]}
        for m in methods:
            x = g[g["method"] == m].iloc[0]
            r[f"{m}_blocked"] = "yes" if x["value"] == 1 else "no"
            r[f"{m}_result"] = _short_result(x["detail"])
        rows.append(r)
    n = b["case"].nunique()
    rows.append({"attack": "Blocked", **{f"{m}_blocked": f"{int(b.loc[b['method'] == m, 'value'].sum())}/{n}"
                                         for m in methods}})
    p = df[df["metric"] == "property_case_rejected"]
    for prefix, g in p.groupby(p["case"].str.split("_").str[0], sort=False):
        rows.append({"attack": f"Hypothesis cases, attack ({prefix[1:]})",
                     "ours_blocked": f"{int(g['value'].sum())}/{len(g)} rejected"})
    gas = df[df["metric"] == "gas_used"]
    if not gas.empty:
        row = {"attack": f"Mint gas, mean ± std (min-max), n={gas.groupby('method').size().min()}"}
        for m in methods:
            row[f"{m}_blocked"] = _gas_summary(gas.loc[gas["method"] == m, "value"])
        overhead = gas.loc[gas["method"] == "ours", "value"].mean() - gas.loc[gas["method"] == "baseline", "value"].mean()
        row["ours_result"] = f"overhead {overhead:+,.0f} gas per mint"
        rows.append(row)
    out = pd.DataFrame(rows).fillna("")
    out.columns = ["Attack", "Ours blocked", "Ours result", "Baseline blocked", "Baseline result"]
    write(out, f"Tab_{sid}_attacks",
          f"{sid}: attacks blocked by GreenPaddyCredit (ours) and BaselineMint (baseline) on Anvil")


def cmd_reuse(a):
    """T1-04: reuses of retired tonnes per method over all sequences, and retire gas."""
    df = pd.read_csv(a.file)
    sid = a.stem or df["scenario_id"].iloc[0]
    rows = []
    for m in dict.fromkeys(df["method"]):
        d = df[df["method"] == m]
        wide = d[d["case"].str.startswith("S")].pivot(index="case", columns="metric", values="value")
        after = wide["action_after_retirement"] == 1
        gas = d.loc[d["metric"] == "gas_used", "value"]
        rows.append(dict(
            method=m, sequences=len(wide),
            sequences_with_reuse=int((wide["reuses"] > 0).sum()),
            reuses=int(wide["reuses"].sum()), reused_tonnes=int(wide["reused_tonnes"].sum()),
            sequences_with_forced_reuse=int((wide["forced_reuses"] > 0).sum()),
            sequences_with_action_after_retirement=int(after.sum()),
            of_which_with_reuse=int((after & (wide["reuses"] > 0)).sum()),
            actions_ok=int(wide["actions_ok"].sum()), actions_failed=int(wide["actions_failed"].sum()),
            retire_gas_n=len(gas), retire_gas_mean=round(gas.mean()), retire_gas_std=round(gas.std(ddof=1), 1),
            retire_gas_min=int(gas.min()),
            retire_gas_max=int(gas.max()),
        ))
    out = pd.DataFrame(rows)
    out.columns = ["Method", "Sequences", "With a reuse", "Reuses", "Reused tonnes", "With a forced reuse",
                   "With an action after a retirement", "Of which with a reuse", "Actions ok", "Actions failed",
                   "Retire gas n", "Retire gas mean", "Retire gas std", "Retire gas min", "Retire gas max"]
    write(out, f"Tab_{sid}_reuse",
          f"{sid}: reuses of retired tonnes over random action sequences, and retire gas (Anvil)")


def cmd_gas_size(a):
    """T1-05: gas, storage and personal fields per network x method x function x evidence size;
    spread of our mean across sizes and the saving vs the baseline at each size."""
    df = pd.read_csv(a.file)
    sid = a.stem or df["scenario_id"].iloc[0]
    by = ["network", "method", "function", "input_size"]
    w = df.pivot_table(index=by + ["case"], columns="metric", values="value", aggfunc="first",
                       dropna=False).reset_index()
    w = w.dropna(subset=["gas_used"])
    out = w.groupby(by, sort=False, dropna=False).agg(
        n=("gas_used", "size"), gas_mean=("gas_used", "mean"), gas_std=("gas_used", "std"), gas_min=("gas_used", "min"),
        gas_max=("gas_used", "max"), storage_bytes_mean=("storage_bytes", "mean"),
        personal_fields_readable=("personal_fields_readable", "max"),
        personal_fields_calldata=("personal_fields_calldata", "max")).reset_index()
    out["spread_across_sizes_pct"] = np.nan
    out[f"saving_vs_{a.baseline}_pct"] = np.nan
    sized = out["input_size"].notna()
    for (net, meth, fn), g in out[sized].groupby(["network", "method", "function"], sort=False):
        out.loc[g.index, "spread_across_sizes_pct"] = 100 * (g["gas_mean"].max() - g["gas_mean"].min()) / g["gas_mean"].min()
        if meth == a.baseline:
            continue
        for i, row in g.iterrows():
            base = out[sized & (out["network"] == net) & (out["method"] == a.baseline) & (out["function"] == fn)
                       & (out["input_size"] == row["input_size"])]
            if len(base) == 1:
                out.loc[i, f"saving_vs_{a.baseline}_pct"] = 100 * (1 - row["gas_mean"] / base["gas_mean"].iloc[0])
    out["input_size"] = out["input_size"].map(lambda v: "--" if pd.isna(v) else int(v))
    for c in ("gas_mean", "gas_min", "gas_max", "storage_bytes_mean", "personal_fields_readable",
              "personal_fields_calldata"):
        out[c] = out[c].round().astype(int)
    out["gas_std"] = out["gas_std"].round(1)
    out.columns = ["Network", "Method", "Function", "Evidence size (B)", "n", "Gas mean", "Gas std", "Gas min", "Gas max",
                   "Storage bytes", "Personal fields readable", "Personal fields in calldata",
                   "Spread across sizes (pct)", f"Saving vs {a.baseline} (pct)"]
    write(out, f"Tab_{sid}_gas",
          f"{sid}: gas per call (mean, sample std, min, max over n calls), storage bytes per field-season and personal "
          "fields on-chain, by evidence size")


def sepolia_median_price(path):
    """Median effective gas price (wei) of the successful transactions in a Sepolia log, or None
    if the log has no effective_gas_price column."""
    if not path or not Path(path).exists():
        return None
    log = pd.read_csv(path)
    if "effective_gas_price" not in log.columns:
        return None
    ok = log[log["status"] == "success"] if "status" in log.columns else log
    return float(ok["effective_gas_price"].median()) if len(ok) else None


def tex_sci(v, digits=3):
    """1.53e-07 -> $1.53\\times10^{-7}$; NaN -> --."""
    if pd.isna(v):
        return "--"
    m, e = f"{v:.{digits - 1}e}".split("e")
    return f"${m}\\times10^{{{int(e)}}}$"


def tex_pct(d):
    s = f"{d:+.1f}"
    return ("$-$" + s[1:] if s.startswith("-") else s) + "\\%"


def t5_gas_summary(df):
    """One row per function x configuration x state x network, in the raw file's order, the
    networks of one configuration next to each other."""
    keys = ["scenario_id", "function", "configuration", "state"]
    out = (df.groupby(keys + ["network"], sort=False)
             .agg(n=("gas_used", "size"), estimate=("estimated_gas", "first"), mean=("gas_used", "mean"),
                  min=("gas_used", "min"), max=("gas_used", "max")).reset_index())
    order = {k: i for i, k in enumerate(dict.fromkeys(map(tuple, df[keys].to_numpy())))}
    nets = {k: i for i, k in enumerate(dict.fromkeys(df["network"]))}
    out["_o"] = [order[tuple(r)] for r in out[keys].to_numpy()]
    out["_n"] = out["network"].map(nets)
    out = out.sort_values(["_o", "_n"]).drop(columns=["_o", "_n"]).reset_index(drop=True)
    out["diff_pct"] = 100 * (out["mean"] / out["estimate"] - 1)
    return out


# Main-text rows (W5-27 follow-up); the full table goes to the appendix.
T5_MAIN = [("submitReport", "first report of a field-season"),
           ("approveAndMint", "very first mint of the contract"),
           ("approveAndMint", "later mint, after 100 earlier mints"),
           ("list", "first listing of the marketplace"),
           ("buy", "partial fill, new buyer, seller's first sale"),
           ("retire", "beneficiary of 32 byte(s)")]


def cmd_t5_gas_main(a):
    """T5 main-text table: selected configurations, mean gas on the default hardfork (registered) and
    on amsterdam (addition) with the difference from the Week 4 estimate, and the Sepolia receipt of
    the W5-23 flow for the same function. A receipt of another configuration of that function is
    shown with a note; a configuration whose Sepolia call is already shown gets none."""
    raw = pd.read_csv(a.file)
    s = t5_gas_summary(raw)
    sd = raw.groupby(["function", "configuration", "network"], sort=False)["gas_used"].std(ddof=1).to_dict()
    rec = pd.read_csv(a.receipts)
    rec = rec[rec["status"] == "success"]
    exact = {(r.function, r.configuration): r for r in rec.itertuples()}
    rows, notes = [], []
    for fn, cfg in T5_MAIN:
        g = s[(s["function"] == fn) & (s["configuration"] == cfg)].set_index("network")
        r = {"function": fn, "configuration": cfg, "estimate": int(g["estimate"].iloc[0])}
        for net, col in (("anvil", "default"), ("anvil-amsterdam", "amsterdam")):
            r[f"{col}_n"] = int(g.loc[net, "n"]) if net in g.index else np.nan
            r[f"{col}_mean"] = g.loc[net, "mean"] if net in g.index else np.nan
            r[f"{col}_std"] = sd.get((fn, cfg, net), np.nan)
            r[f"{col}_diff_pct"] = g.loc[net, "diff_pct"] if net in g.index else np.nan
        hit = exact.get((fn, cfg))
        if hit is None:                     # another configuration of this function, not shown elsewhere
            shown = {c for f, c in T5_MAIN if f == fn}
            other = rec[(rec["function"] == fn) & ~rec["configuration"].isin(shown)]
            hit = next(other.itertuples(), None) if len(other) == 1 else None
        r["sepolia_gas"] = hit.gas_used if hit is not None else np.nan
        r["sepolia_configuration"] = "" if hit is None or hit.configuration == cfg else hit.configuration
        r["sepolia_vs_amsterdam_pct"] = (100 * (hit.gas_used / r["amsterdam_mean"] - 1)
                                         if hit is not None and hit.configuration == cfg else np.nan)
        rows.append(r)
    out = pd.DataFrame(rows)
    stem = a.stem or "T5"
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    out.round({"default_mean": 1, "amsterdam_mean": 1, "default_std": 1, "amsterdam_std": 1,
               "default_diff_pct": 3, "amsterdam_diff_pct": 3,
               "sepolia_vs_amsterdam_pct": 3}).to_csv(TABLE_DIR / f"Tab_{stem}_gas_main.csv", index=False)

    def sep_cell(r):
        if pd.isna(r["sepolia_gas"]):
            return "--"
        if not r["sepolia_configuration"]:
            return f"{r['sepolia_gas']:,.0f}"
        notes.append(r["sepolia_configuration"])
        return f"{r['sepolia_gas']:,.0f}\\textsuperscript{{{chr(96 + len(notes))}}}"

    tex = pd.DataFrame({
        "Function": out["function"], "Configuration": out["configuration"],
        "Estimate": out["estimate"].map("{:,}".format),
        "Default hardfork": [rf"{m:,.0f} $\pm$ {v:,.1f} ({tex_pct(d)})"
                             for m, v, d in zip(out["default_mean"], out["default_std"], out["default_diff_pct"])],
        "Amsterdam": [rf"{m:,.0f} $\pm$ {v:,.1f} ({tex_pct(d)})"
                      for m, v, d in zip(out["amsterdam_mean"], out["amsterdam_std"], out["amsterdam_diff_pct"])],
        "Sepolia receipt": [sep_cell(r) for _, r in out.iterrows()],
    })
    ns = set(out["default_n"].dropna()) | set(out["amsterdam_n"].dropna())
    n_text = f"$n={int(next(iter(ns)))}$ calls per cell" if len(ns) == 1 else "$n$ calls per cell (CSV)"
    note_text = "; ".join(f"\\textsuperscript{{{chr(97 + i)}}} {n}" for i, n in enumerate(notes))
    caption = ("T5, main configurations: mean $\\pm$ sample std of the gas of " + n_text
               + " on Anvil 1.10.1 with its default hardfork (Bpo1, "
               "registered) and with the amsterdam hardfork (addition), with the difference from the Week 4 "
               "estimate, and the gas of the Sepolia receipt of the same function in the W5-23 flow (25 t). "
               + (f"Sepolia call of another configuration: {note_text}. " if notes else "")
               + "All 41 configurations: \\texttt{results/tables/Tab\\_T5\\_gas.csv} in the repository.")
    with open(TABLE_DIR / f"Tab_{stem}_gas_main.tex", "w", encoding="utf-8") as f:
        f.write(tex.to_latex(index=False, column_format="llrrrr", caption=caption, label=f"tab:{stem}_gas_main"))
    print(f"wrote Tab_{stem}_gas_main.csv and Tab_{stem}_gas_main.tex ({len(out)} rows)")
    print(out.to_string(index=False))


def cmd_t5_gas(a):
    """T5 (W5-27): gas per function x configuration x state x network against the Week 4 estimate,
    ETH cost at a fixed price and at the median effective gas price of the Sepolia flow; prints the
    H3a and H3c checks (Week 4 Table 4)."""
    df = pd.read_csv(a.file)
    out = t5_gas_summary(df)
    sep_wei = sepolia_median_price(a.sepolia_log)
    out[f"eth_at_{a.gas_price_gwei:g}gwei"] = out["mean"] * a.gas_price_gwei * 1e-9
    out["eth_at_sepolia_median"] = out["mean"] * sep_wei * 1e-18 if sep_wei else np.nan
    sep_text = (f"median effective gas price of {Path(a.sepolia_log).name}: {sep_wei / 1e9:.4g} gwei" if sep_wei
                else f"Sepolia median price not available ({Path(a.sepolia_log).name} has no effective gas price)")
    stem = a.stem or "T5"
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    out.round({"mean": 1, "diff_pct": 3, f"eth_at_{a.gas_price_gwei:g}gwei": 10,
               "eth_at_sepolia_median": 16}).to_csv(TABLE_DIR / f"Tab_{stem}_gas.csv", index=False)
    tex = pd.DataFrame({
        "Function": out["function"],
        "Configuration": out["configuration"].str.replace("->", r"$\rightarrow$", regex=False),
        "State": out["state"], "Network": out["network"], "n": out["n"], "Estimate": out["estimate"].map("{:,.0f}".format),
        "Mean": out["mean"].map("{:,.1f}".format), "Min": out["min"].map("{:,.0f}".format),
        "Max": out["max"].map("{:,.0f}".format), "Diff (pct)": out["diff_pct"].map("{:+.1f}".format),
        f"ETH at {a.gas_price_gwei:g} gwei": out[f"eth_at_{a.gas_price_gwei:g}gwei"].map(tex_sci),
        "ETH at Sepolia median": out["eth_at_sepolia_median"].map(tex_sci),
    })
    caption = (f"T5: gas per call (n calls per row) against the Week 4 estimate, by function, configuration, "
               f"state and network; Diff = mean vs estimate. ETH cost at {a.gas_price_gwei:g} gwei; "
               f"{sep_text}.").replace("%", "\\%").replace("_", "\\_")
    with open(TABLE_DIR / f"Tab_{stem}_gas.tex", "w", encoding="utf-8") as f:
        f.write(tex.to_latex(index=False, longtable=True, caption=caption, label=f"tab:{stem}_gas"))
    print(f"wrote Tab_{stem}_gas.csv and Tab_{stem}_gas.tex ({len(out)} rows; {sep_text})")

    # H3a: every configuration's mean within +-50 % of its estimate (rejected if any is outside).
    # H3c: approveAndMint after 1 vs after 100 earlier mints differs by < 1 % (Table 4); the T5-01
    # card rejects it if the mean after 100 is more than 1 % above the mean after 1.
    for net, g in out.groupby("network", sort=False):
        within = g["diff_pct"].abs() <= 50
        print(f"\nH3a [{net}]: {int(within.sum())}/{len(g)} configurations within +-50 % "
              f"(diff from {g['diff_pct'].min():+.1f} % to {g['diff_pct'].max():+.1f} %)")
        for fn, f in g.groupby("function", sort=False):
            w = f["diff_pct"].abs() <= 50
            verdict = "Supported" if w.all() else "Partly supported" if w.any() else "Not supported"
            print(f"  {fn:15} {verdict:17} {int(w.sum())}/{len(f)} within; diff "
                  + ", ".join(f"{d:+.1f}" for d in f["diff_pct"]))
        m = g[g["function"] == "approveAndMint"].set_index("configuration")["mean"]
        m1, m100 = m.get("later mint, after 1 earlier mints"), m.get("later mint, after 100 earlier mints")
        if m1 is not None and m100 is not None:
            d = 100 * (m100 / m1 - 1)
            print(f"H3c [{net}]: approveAndMint after 1 earlier mint {m1:,.1f}, after 100 {m100:,.1f}: "
                  f"{d:+.3f} % ({'< 1 %' if abs(d) < 1 else '>= 1 %'})")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("runs"); r.add_argument("file"); r.add_argument("--baseline", required=True)
    r.add_argument("--nb-ratio", type=float, default=0.0,
                   help="n_test/n_train for the Nadeau-Bengio correction (k-fold CV); 0 = off")
    g = sub.add_parser("gas"); g.add_argument("file"); g.add_argument("--gas-price-gwei", type=float, default=20)
    lt = sub.add_parser("latency"); lt.add_argument("file")
    lt.add_argument("--expect-windows", default="", help="e.g. W1,W2: windows without rows are marked pending")
    at = sub.add_parser("attacks", help="T1-03 attack table"); at.add_argument("file")
    ru = sub.add_parser("reuse", help="T1-04 reuse table"); ru.add_argument("file")
    gs = sub.add_parser("gas_size", help="T1-05 gas vs evidence size table"); gs.add_argument("file")
    gs.add_argument("--baseline", default="baseline")
    t5 = sub.add_parser("t5_gas", help="T5 gas table vs the Week 4 estimates, H3a/H3c checks")
    t5.add_argument("file")
    t5.add_argument("--gas-price-gwei", type=float, default=3, help="fixed price for the ETH column (Week 4: 3)")
    t5.add_argument("--sepolia-log", default=str(Path(__file__).resolve().parents[1] / "results" / "logs"
                                                 / "sepolia_flow_receipts.csv"),
                    help="Sepolia log whose median effective_gas_price gives the second ETH column")
    t5m = sub.add_parser("t5_gas_main", help="T5 main-text table with the Sepolia receipts")
    t5m.add_argument("file")
    t5m.add_argument("--receipts", default=str(Path(__file__).resolve().parents[1] / "results" / "logs"
                                               / "sepolia_flow_receipts.csv"))
    for s in (r, g, lt, at, ru, gs, t5, t5m):
        s.add_argument("--stem", help="scenario id used in output names (default: from file)")
    a = p.parse_args()
    {"runs": cmd_runs, "gas": cmd_gas, "latency": cmd_latency, "attacks": cmd_attacks,
     "reuse": cmd_reuse, "gas_size": cmd_gas_size, "t5_gas": cmd_t5_gas,
     "t5_gas_main": cmd_t5_gas_main}[a.cmd](a)


if __name__ == "__main__":
    main()
