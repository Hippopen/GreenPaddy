"""Example figure builders. Copy the one you need and adapt it.

Every figure is generated from results/raw/ or results/tables/ by a script,
never drawn or edited by hand, so it can be regenerated for the paper.

python scripts/make_figures.py runs    results/raw/T1-01_runs.csv --metric pr_auc --baseline baseline
python scripts/make_figures.py gas     results/raw/T5-01_gas.csv
python scripts/make_figures.py latency results/raw/T5-02_latency.csv
python scripts/make_figures.py latency results/raw/T5-L_latency.csv --expect-windows W1,W2  # GreenPaddy T5-L
python scripts/make_figures.py gas_vs_size results/raw/T1-05_gas.csv     # GreenPaddy T1-05
python scripts/make_figures.py t5_gas results/raw/T5_gas.csv              # GreenPaddy T5 (W5-27)
python scripts/make_figures.py paper_chain results/raw/T1-05_gas.csv results/raw/T5-L_latency.csv  # paper
python scripts/make_figures.py paper_ml results/tables/Tab_T1-01_summary.csv                          # paper
"""
import argparse

import numpy as np
import pandas as pd
from scipy import stats

from paper_style import COLORS, GREY, LINES, MARKERS, save, setup


def fig_runs(a):
    """Per-run dots + mean and 95% CI: shows the spread, not only the mean."""
    df = pd.read_csv(a.file)
    df = df[df["metric"] == a.metric]
    sid = df["scenario_id"].iloc[0]
    methods = list(dict.fromkeys(df["method"]))  # keep file order = fixed colour order
    if a.baseline in methods:
        methods.remove(a.baseline)
        methods.insert(0, a.baseline)
    fig, ax = setup("single")
    rng = np.random.default_rng(0)
    for i, m in enumerate(methods):
        v = df.loc[df["method"] == m, "value"].to_numpy()
        ax.scatter(i + rng.uniform(-0.12, 0.12, len(v)), v, s=10, alpha=0.55,
                   color=COLORS[i % 6], marker=MARKERS[i % 6], linewidths=0)
        h = stats.t.ppf(0.975, len(v) - 1) * v.std(ddof=1) / np.sqrt(len(v))
        ax.errorbar(i + 0.28, v.mean(), yerr=h, fmt=MARKERS[i % 6], color=COLORS[i % 6],
                    capsize=2, markersize=5)
    ax.set_xticks(range(len(methods)), methods)
    ax.set_ylabel(a.metric.replace("_", "-").upper())
    ax.set_xlim(-0.5, len(methods) - 0.3)
    ax.text(0.99, 0.02, f"dots: runs (n={len(v)}); bar: mean ± 95% CI",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=6, color=GREY)
    save(fig, f"Fig_{sid}_{a.metric}_by_method")


def fig_gas(a):
    """Gas per item vs input size, log-log: shows how each design scales."""
    df = pd.read_csv(a.file)
    sid = df["scenario_id"].iloc[0]
    g = df.groupby(["function", "input_size"], sort=False)["gas_used"].mean().reset_index()
    g["per_item"] = g["gas_used"] / g["input_size"].clip(lower=1)
    fig, ax = setup("single")
    for i, (fn, d) in enumerate(g.groupby("function", sort=False)):
        ax.plot(d["input_size"], d["per_item"], color=COLORS[i % 6], marker=MARKERS[i % 6],
                linestyle=LINES[i % 6], label=fn)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("Input size (records per call)")
    ax.set_ylabel("Gas per record")
    ax.legend()
    save(fig, f"Fig_{sid}_gas_per_record")


def fig_latency(a):
    """ECDF of confirmation latency per function: median and tail in one view."""
    df = pd.read_csv(a.file)
    sid = df["scenario_id"].iloc[0]
    fig, ax = setup("single")
    for i, (fn, d) in enumerate(df.groupby("function", sort=False)):
        x = np.sort(d["latency_s"].to_numpy())
        y = np.arange(1, len(x) + 1) / len(x)
        ax.step(x, y, where="post", color=COLORS[i % 6], linestyle=LINES[i % 6],
                label=f"{fn} (n={len(x)})")
    pending = [w for w in (a.expect_windows or "").split(",") if w and "window" in df.columns
               and w not in set(df["window"])]
    title = None
    if pending:                                       # GreenPaddy T5-L: say which windows are missing
        title = f"Window {', '.join(dict.fromkeys(df['window']))}; {', '.join(pending)} pending"
    elif a.expect_windows and "window" in df.columns:   # all windows present: say they are pooled
        title = f"Windows {', '.join(sorted(set(df['window'])))} pooled"
    ax.axhline(0.95, color=GREY, linewidth=0.6, linestyle=":")
    ax.text(ax.get_xlim()[1], 0.95, " p95", va="center", fontsize=6, color=GREY)
    ax.set_xlabel("Confirmation latency on Sepolia (s)")
    ax.set_ylabel("Fraction of transactions")
    ax.legend(loc="lower right", title=title, title_fontsize=7)
    save(fig, f"Fig_{sid}_latency_ecdf")


def fig_gas_vs_size(a):
    """T1-05: gas per submitReport against evidence size, ours vs the full-data baseline.
    Log-log, mean of n calls per point with min-max bars; the saving is written at each size."""
    df = pd.read_csv(a.file)
    sid = df["scenario_id"].iloc[0]
    d = df[(df["metric"] == "gas_used") & (df["function"] == "submitReport") & (df["network"] == a.network)]
    labels = {"baseline": "Baseline: full report on-chain", "ours": "Ours: hashes only"}
    fig, ax = setup("single")
    means = {}
    for i, m in enumerate(["baseline", "ours"]):      # baseline COLORS[0], ours COLORS[1] (paper_style)
        g = d[d["method"] == m].groupby("input_size")["value"].agg(["mean", "min", "max", "size"]).sort_index()
        g.index = g.index.astype(int)
        means[m] = g
        ax.errorbar(g.index, g["mean"], yerr=[g["mean"] - g["min"], g["max"] - g["mean"]],
                    color=COLORS[i], marker=MARKERS[i], linestyle=LINES[i], capsize=2, markersize=5,
                    label=labels[m])
    for x in means["ours"].index:
        o, b = means["ours"].loc[x, "mean"], means["baseline"].loc[x, "mean"]
        ax.text(x, (o * b) ** 0.5, f"−{100 * (1 - o / b):.0f}%", ha="center", va="center",
                fontsize=7, color=GREY)
    for m in means:                                   # value at the largest size, in text ink
        x, y = means[m].index[-1], means[m]["mean"].iloc[-1]
        ax.annotate(f"{y / 1e6:.2f}M" if y >= 1e6 else f"{y / 1e3:.1f}k", (x, y), textcoords="offset points",
                    xytext=(6, 0), ha="left", va="center", fontsize=7)
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    ax.set_ylim(3e4, 1.5e7)
    sizes = sorted(means["ours"].index)
    ax.set_xticks(sizes, [f"{s} B" if s < 1024 else f"{s // 1024} KB" for s in sizes])
    ax.minorticks_off()
    ax.set_xlim(sizes[0] / 1.6, sizes[-1] * 2.2)
    ax.set_xlabel("Evidence file size")
    ax.set_ylabel("Gas per submitReport call")
    ax.legend(loc="upper left")
    n = int(means["ours"]["size"].min())
    ax.text(0.99, 0.02, f"n = {n} calls per point; bars: min–max; % = gas saved by ours",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=6, color=GREY)
    save(fig, f"Fig_{sid}_gas_vs_size")


def fig_t5_gas(a):
    """T5 (W5-27): measured mean gas of every function and configuration against its Week 4
    estimate, in %, with the H3a band of +-50 %; one marker per network, bars = min-max."""
    df = pd.read_csv(a.file)
    keys = ["function", "configuration"]
    rows = list(dict.fromkeys(map(tuple, df[keys].to_numpy())))      # raw file order, top to bottom
    nets = list(dict.fromkeys(df["network"]))                        # registered run first
    names = {"anvil": "Anvil, default hardfork (registered)", "anvil-amsterdam": "Anvil --hardfork amsterdam (addition)"}
    fork = df.groupby("network")["hardfork"].first()
    fig, ax = setup("double", height_ratio=0.82)
    y = np.arange(len(rows))[::-1].astype(float)
    ax.axvspan(-50, 50, color="#F3F4F6", zorder=0, linewidth=0)
    ax.axvline(0, color=GREY, linewidth=0.6, zorder=1)
    for k in range(1, len(rows)):                                    # thin rule between functions
        if rows[k][0] != rows[k - 1][0]:
            ax.axhline(y[k] + 0.5, color="#E5E7EB", linewidth=0.5, zorder=1)
    offsets = np.linspace(0.17, -0.17, len(nets)) if len(nets) > 1 else [0.0]   # registered on top
    n = []
    for j, net in enumerate(nets):
        g = (df[df["network"] == net].groupby(keys, sort=False)
             .agg(mean=("gas_used", "mean"), lo=("gas_used", "min"), hi=("gas_used", "max"),
                  est=("estimated_gas", "first"), n=("gas_used", "size")).reindex(rows))
        pct = 100 * (g["mean"] / g["est"] - 1)
        err = [pct - 100 * (g["lo"] / g["est"] - 1), 100 * (g["hi"] / g["est"] - 1) - pct]
        ax.errorbar(pct, y + offsets[j], xerr=err, fmt=MARKERS[j], color=COLORS[j], markersize=3.5,
                    elinewidth=0.8, capsize=0, zorder=3, label=f"{names.get(net, net)}: {fork[net]}")
        n += list(g["n"])
    ax.set_yticks(y, [f"{fn}: {cfg}" for fn, cfg in rows])
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="y", visible=False)
    ax.set_ylim(-0.7, len(rows) - 0.3)
    ax.set_xlabel("Measured mean gas vs Week 4 estimate (%)")
    ax.text(0, len(rows) - 0.25, "H3a band ±50 %", ha="center", va="bottom", fontsize=6, color=GREY)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=len(nets))
    ns = f"{min(n)}" if min(n) == max(n) else f"{min(n)}–{max(n)}"
    ax.text(0.99, 0.005, f"n = {ns} calls per marker; bars: min–max",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=6, color=GREY)
    save(fig, f"Fig_{a.stem}_gas")


# ---------------------------------------------------------------- compact paper figures (LNCS width)
# One style for both: paper_style at the LNCS text width (12.2 cm), two panels side by side,
# Okabe-Ito colours (checked for colour-vision deficiency) always paired with a marker or line style.

def _panel_label(ax, text):
    ax.text(-0.02, 1.02, text, transform=ax.transAxes, ha="right", va="bottom", fontsize=8, fontweight="bold")


def fig_paper_chain(a):
    """Fig_paper_chain: (a) T1-05 submitReport gas vs evidence size, ours vs BaselineReport, log y,
    registered network only; (b) T5-L latency ECDF per window (all functions pooled per window)
    with the H3d 12 s and 24 s median bounds."""
    gas = pd.read_csv(a.gas_file)
    lat = pd.read_csv(a.latency_file)
    fig, (ax1, ax2) = setup("lncs", height_ratio=0.40, ncols=2, gridspec_kw={"wspace": 0.38})

    d = gas[(gas["metric"] == "gas_used") & (gas["function"] == "submitReport") & (gas["network"] == a.network)]
    labels = {"baseline": "BaselineReport", "ours": "Ours (hashes)"}
    means, n_gas = {}, set()
    for i, m in enumerate(["baseline", "ours"]):      # baseline COLORS[0], ours COLORS[1] as in Fig_T1-05
        g = d[d["method"] == m].groupby("input_size")["value"].agg(["mean", "min", "max", "size"]).sort_index()
        g.index = g.index.astype(int)
        means[m] = g
        n_gas |= set(g["size"])
        ax1.errorbar(g.index, g["mean"], yerr=[g["mean"] - g["min"], g["max"] - g["mean"]], color=COLORS[i],
                     marker=MARKERS[i], linestyle=LINES[i], capsize=2, markersize=4, label=labels[m])
    for x in means["ours"].index:                     # saving at each size, between the two lines
        o, b = means["ours"].loc[x, "mean"], means["baseline"].loc[x, "mean"]
        ax1.text(x, (o * b) ** 0.5, f"−{100 * (1 - o / b):.1f}%", ha="center", va="center", fontsize=7, color=GREY)
    sizes = sorted(means["ours"].index)
    ax1.set_xscale("log", base=2)
    ax1.set_yscale("log")
    ax1.set_ylim(3e4, 1e7)
    ax1.set_xticks(sizes, [f"{s} B" if s < 1024 else f"{s // 1024} KB" for s in sizes])
    ax1.minorticks_off()
    ax1.set_xlim(sizes[0] / 1.6, sizes[-1] * 1.6)
    ax1.set_xlabel("Evidence file size")
    ax1.set_ylabel("Gas per submitReport")
    ax1.legend(loc="upper left", handlelength=2.2)
    _panel_label(ax1, "(a)")

    lo, hi = a.bounds
    ax2.axvspan(lo, hi, color="#F3F4F6", zorder=0, linewidth=0)
    for b in (lo, hi):
        ax2.axvline(b, color=GREY, linewidth=0.7, linestyle=":", zorder=1)
    ax2.text((lo + hi) / 2, 1.03, f"H3d median {lo:g}–{hi:g} s", ha="center", va="bottom", fontsize=6,
             color=GREY, transform=ax2.get_xaxis_transform())
    xmax = float(np.ceil(lat["latency_s"].max() / 5) * 5)
    for j, w in enumerate(sorted(set(lat["window"]))):  # W1 COLORS[2], W2 COLORS[3]: not the method colours
        x = np.sort(lat.loc[lat["window"] == w, "latency_s"].to_numpy())
        y = np.arange(1, len(x) + 1) / len(x)
        c = COLORS[2 + j]
        ax2.step(np.r_[0, x, xmax], np.r_[0, y, 1], where="post", color=c, linestyle=LINES[j],
                 label=f"{w} (n={len(x)})\nmedian {np.median(x):.1f} s")
    ax2.set_xlim(0, xmax)
    ax2.set_ylim(0, 1.02)
    ax2.set_xlabel("Confirmation latency on Sepolia (s)")
    ax2.set_ylabel("Fraction of transactions")
    ax2.legend(loc="center left", bbox_to_anchor=(0.5, 0.5), handlelength=2.2, fontsize=6.5)  # empty area, x 25-50 s
    _panel_label(ax2, "(b)")
    save(fig, "Fig_paper_chain")


def fig_paper_ml(a):
    """Fig_paper_ml: recall and review share at 5% fraud for the 1.5 rule, Isolation Forest, registry
    and combined detector: mean over the model seeds with the 95% t interval from the T1-01
    aggregates (Tab_T1-01_summary), and the H2a thresholds (recall >= .65, review <= 10%)."""
    t = pd.read_csv(a.file).set_index(["method", "metric"])
    methods = [("rule", "Rule 1.5"), ("isolation_forest", "IF"), ("registry", "Registry"), ("combined", "Combined")]
    panels = [("recall", "Recall", a.recall_min, "≥"), ("review_share", "Review share", a.review_max, "≤")]
    fig, axes = setup("lncs", height_ratio=0.40, ncols=2, gridspec_kw={"wspace": 0.32})
    ns = set()
    for k, (ax, (metric, ylabel, thr, op)) in enumerate(zip(axes, panels)):
        x = np.arange(len(methods))
        for i, (m, _) in enumerate(methods):
            r = t.loc[(m, metric)]
            ns.add(int(r["n"]))
            ax.errorbar(i, r["mean"], yerr=[[r["mean"] - r["ci95_low"]], [r["ci95_high"] - r["mean"]]],
                        fmt=MARKERS[i], color=COLORS[i], capsize=2.5, markersize=4.5, elinewidth=1)
            ax.annotate(f"{r['mean']:.2f}".lstrip("0") if metric == "recall" else f"{100 * r['mean']:.1f}%",
                        (i, r["ci95_high"]), textcoords="offset points", xytext=(0, 3), ha="center",
                        va="bottom", fontsize=6.5)
        ax.axhline(thr, color=GREY, linewidth=0.8, linestyle="--", zorder=1)
        top = 1.0 if metric == "recall" else 0.12
        ax.set_ylim(0, top)
        label = f"H2a {op} {thr:.2f}".replace("0.", ".") if metric == "recall" else f"H2a {op} {100 * thr:.0f}%"
        ax.text(-0.45, thr, label, ha="left", va="bottom",
                fontsize=6.5, color=GREY)
        if metric == "review_share":
            ax.yaxis.set_major_formatter(lambda v, _: f"{100 * v:.0f}%")
        ax.set_xticks(x, [lab for _, lab in methods])
        ax.set_xlim(-0.5, len(methods) - 0.5)
        ax.grid(axis="x", visible=False)
        ax.set_ylabel(ylabel)
        _panel_label(ax, f"({'ab'[k]})")
    n = next(iter(ns)) if len(ns) == 1 else f"{min(ns)}–{max(ns)}"
    fig.text(0.99, -0.02, f"5% fraud; n = {n} model seeds; bars: 95% CI (rule and registry are deterministic)",
             ha="right", va="top", fontsize=6, color=GREY)
    save(fig, "Fig_paper_ml")


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("runs"); r.add_argument("file"); r.add_argument("--metric", required=True)
    r.add_argument("--baseline", default="baseline")
    g = sub.add_parser("gas"); g.add_argument("file")
    lt = sub.add_parser("latency"); lt.add_argument("file")
    lt.add_argument("--expect-windows", default="", help="e.g. W1,W2: windows without rows are marked pending")
    gs = sub.add_parser("gas_vs_size"); gs.add_argument("file")
    gs.add_argument("--network", default="anvil", help="network column to plot (default: anvil)")
    t5 = sub.add_parser("t5_gas"); t5.add_argument("file"); t5.add_argument("--stem", default="T5")
    pc = sub.add_parser("paper_chain"); pc.add_argument("gas_file"); pc.add_argument("latency_file")
    pc.add_argument("--network", default="anvil", help="T1-05 network to plot (default: anvil, registered)")
    pc.add_argument("--bounds", type=float, nargs=2, default=(12.0, 24.0), help="H3d median bounds in s")
    pm = sub.add_parser("paper_ml"); pm.add_argument("file", help="results/tables/Tab_T1-01_summary.csv")
    pm.add_argument("--recall-min", type=float, default=0.65); pm.add_argument("--review-max", type=float, default=0.10)
    a = p.parse_args()
    {"runs": fig_runs, "gas": fig_gas, "latency": fig_latency, "gas_vs_size": fig_gas_vs_size,
     "t5_gas": fig_t5_gas, "paper_chain": fig_paper_chain, "paper_ml": fig_paper_ml}[a.cmd](a)


if __name__ == "__main__":
    main()
