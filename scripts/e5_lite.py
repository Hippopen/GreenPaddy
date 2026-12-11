"""E5-lite: emission-factor mismatch between the true reduction and the 1.5 rule, and the on-chain
cost per tonne. Exploratory, not pre-registered (DEVIATIONS D29); registered results are unchanged.

    python scripts/e5_lite.py run      # -> results/raw/E5_factor_mismatch.csv, results/logs/E5_check.txt
    python scripts/e5_lite.py table    # -> results/tables/Tab_E5.csv/.tex
    python scripts/e5_lite.py figure   # -> results/figures/Fig_E5.pdf/.png
    python scripts/e5_lite.py cost     # -> results/tables/Tab_cost_per_tonne.csv/.tex (from results/raw/T5_gas.csv)

`run` imports Data/generate_reports.py unchanged and runs its own steps (seed 42, ERA5 rain cache,
season length, rain factor f(R), lognormal(0, 0.15) noise, 5% reporting noise, the same fraud
injection). Only the factors behind the true reduction are swapped: the generator's module-level
EF_SOUTH and SF_WATER are replaced by the true set t from configs/T7-03.yaml for the duration of one
generation and restored afterwards. The number of random draws does not depend on the factors, so
every t gives the same fields, seasons, rain, noise and fraud picks; only the scale of the true
reduction differs. The 1.5 rule is then computed with the screening set s:
claim_per_ha / (EF_s x (1 - SFw_s) x days x 28 / 1000) > 1.5, rounded to 3 decimals as in the
registered data. Before writing anything, `run` checks that t = s = Tier 2 regenerates the committed
dataset and reproduces the registered T1-01 rule results; it stops if not.
"""
import argparse
import hashlib
import importlib.util
import io
import os
import subprocess
import sys
from datetime import date

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

RAW = os.path.join(ROOT, "results", "raw", "E5_factor_mismatch.csv")
CHECK_LOG = os.path.join(ROOT, "results", "logs", "E5_check.txt")
TABLE_DIR = os.path.join(ROOT, "results", "tables")
FACTOR_CONFIG = "configs/T7-03.yaml"
SPLIT_CONFIG = "configs/T1-01.yaml"
REGISTERED_DATA = "Data/data/field_reports.csv"
RAIN_CACHE = os.path.join("Data", "data", "rainfall_cache.csv")
SETS = ["tier1", "tier2", "field_study"]
SET_LABEL = {"tier1": "Tier 1", "tier2": "Tier 2", "field_study": "Field study"}
SEASONS = ["early", "mid", "late"]
TYPES = ["inflated_claim", "slight_inflation"]
THRESHOLD = 1.5
GEN_SEED, FRAUD_RATE = 42, 0.05
GWP_CH4 = 28


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def load_generator():
    spec = importlib.util.spec_from_file_location("generate_reports", os.path.join(ROOT, "Data", "generate_reports.py"))
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    return gen


def factor_maps(fs):
    ef = fs["ef"] if isinstance(fs["ef"], dict) else {s: fs["ef"] for s in SEASONS}
    return {s: float(ef[s]) for s in SEASONS}, {k: float(v) for k, v in fs["sf_water"].items()}


def generate(gen, fs):
    """The generator's own steps (as in its main(), seed 42, 5% fraud) with the true factors fs.
    Returns the data before rounding (claims unrounded) and the finalised data."""
    ef_orig, sf_orig = gen.EF_SOUTH, gen.SF_WATER
    ef, sf = factor_maps(fs)
    gen.EF_SOUTH = {s: ef[s] for s in ef_orig}                # same keys and order: same season slots
    gen.SF_WATER = {**sf_orig, **sf}
    try:
        rng = np.random.default_rng(GEN_SEED)
        rain, source = gen.load_rainfall(rng, True, os.path.join(ROOT, RAIN_CACHE), False)
        registry = gen.build_registry(rng, 50, 20)
        df = gen.make_base_reports(rng, rain, source, registry, 5)
        df = gen.inject_fraud(rng, df, FRAUD_RATE)
        raw = df.copy()
        fin = gen.finalise(df)
        gen.validate(fin, 50, 20, FRAUD_RATE)
    finally:
        gen.EF_SOUTH, gen.SF_WATER = ef_orig, sf_orig
    if (raw["rain_source"] != "era5").any():
        raise RuntimeError("rainfall is not all ERA5")
    return raw, fin


def csv_sha(fin, eol="\n"):
    """sha256 of the dataset as the generator writes it; eol="\r\n" is a Windows checkout of the same file."""
    return hashlib.sha256(fin.to_csv(index=False, lineterminator=eol).encode()).hexdigest()


def screening_formula(raw, fs):
    ef, sf = factor_maps(fs)
    return raw["season"].map(ef) * (1 - raw["water_regime"].map(sf)) * raw["days"] * GWP_CH4 / 1000


def test_split(n, is_fraud, split_cfg):
    """The registered T1-01 split (run_ml.prepare): stratified 60/20/20 with split_seed."""
    from sklearn.model_selection import train_test_split
    idx = np.arange(n)
    seed = split_cfg["split_seed"]
    _, tmp = train_test_split(idx, test_size=1 - split_cfg["train"], stratify=is_fraud, random_state=seed)
    rel = split_cfg["test"] / (split_cfg["validation"] + split_cfg["test"])
    _, te = train_test_split(tmp, test_size=rel, stratify=is_fraud[tmp], random_state=seed)
    return te


def metrics(d, flag):
    """Rule metrics on the rows of d (flag aligned with d). Each value has its numerator/denominator."""
    honest = d["is_fraud"].to_numpy() == 0
    fraud = ~honest
    out = [("honest_flagged_pct", int(flag[honest].sum()), int(honest.sum()), 100),
           ("review_share", int(flag.sum()), len(d), 1),
           ("recall_all_fraud", int(flag[fraud].sum()), int(fraud.sum()), 1),
           ("precision", int(flag[fraud].sum()), int(flag.sum()), 1)]
    for ft in TYPES:
        sel = d["fraud_type"].to_numpy() == ft
        out.append((f"recall_{ft}", int(flag[sel].sum()), int(sel.sum()), 1))
    return [(m, round(scale * num / den, 6) if den else float("nan"), num, den) for m, num, den, scale in out]


def cmd_run(a):
    import yaml
    cfg = yaml.safe_load(open(os.path.join(ROOT, FACTOR_CONFIG), encoding="utf-8"))
    split_cfg = yaml.safe_load(open(os.path.join(ROOT, SPLIT_CONFIG), encoding="utf-8"))["split"]
    sets = {k: cfg["factor_sets"][k] for k in SETS}
    gen = load_generator()
    data = {t: generate(gen, sets[t]) for t in SETS}
    commit = git("rev-parse", "--short", "HEAD")
    dirty = bool(git("status", "--porcelain", "--untracked-files=no"))

    # ---- check (item 2): t = s = Tier 2 is the registered dataset and the registered rule results
    log, ok = [], True
    raw2, fin2 = data["tier2"]
    committed = pd.read_csv(io.StringIO(git("show", f"HEAD:{REGISTERED_DATA}") + "\n"))
    same_data = pd.read_csv(io.StringIO(fin2.to_csv(index=False))).equals(committed)
    reg = pd.read_csv(os.path.join(ROOT, "results", "raw", "T1-01_runs.csv"))
    reg = reg[(reg["method"] == "rule") & (reg["dataset"] == "v2-seed42") & (reg["split"] == "test")]
    reg_sha = set(reg["data_sha256"].astype(str))
    sha_lf, sha_crlf = csv_sha(fin2)[:12], csv_sha(fin2, "\r\n")[:12]
    blob_sha = hashlib.sha256(subprocess.run(["git", "show", f"HEAD:{REGISTERED_DATA}"], cwd=ROOT,
                                             capture_output=True).stdout).hexdigest()[:12]
    log.append(f"regenerated Tier 2 dataset equals committed {REGISTERED_DATA}: {same_data}")
    log.append(f"sha256 of regenerated dataset: {sha_lf} (LF) = committed blob {blob_sha}: {sha_lf == blob_sha}; "
               f"{sha_crlf} (CRLF, Windows checkout); registered T1-01 data_sha256 {sorted(reg_sha)}: "
               f"{'match' if reg_sha & {sha_lf, sha_crlf} else 'MISMATCH'}")
    ok &= same_data and sha_lf == blob_sha and bool(reg_sha & {sha_lf, sha_crlf})
    formula22 = screening_formula(raw2, sets["tier2"])
    same_formula = bool((formula22 == raw2["expected_per_ha"]).all())
    cvf22 = (raw2["claim_per_ha"] / formula22).round(3)
    same_flags = bool(((cvf22 > THRESHOLD).to_numpy() == (committed["claim_vs_formula"] > THRESHOLD).to_numpy()).all())
    log.append(f"Tier 2 screening formula equals the generator's expected_per_ha on every row: {same_formula}")
    log.append(f"rule flags (Tier 2, Tier 2) equal the committed claim_vs_formula > 1.5 on all 5,000 rows: {same_flags}")
    ok &= same_formula and same_flags
    te = test_split(len(raw2), raw2["is_fraud"].to_numpy(), split_cfg)
    got = {m: (v, num, den) for m, v, num, den in metrics(raw2.iloc[te], (cvf22 > THRESHOLD).to_numpy()[te])}
    want = {"precision": ("precision", "all"), "recall_all_fraud": ("recall", "all"),
            "review_share": ("review_share", "all"), "recall_inflated_claim": ("recall", "inflated_claim"),
            "recall_slight_inflation": ("recall", "slight_inflation")}
    for m, (rm, ft) in want.items():
        rows = reg[(reg["metric"] == rm) & (reg["fraud_type"] == ft)]
        vals = set(rows["value"].round(6))
        match = vals == {round(got[m][0], 6)}
        if ft != "all":                                      # per-type rows carry detected/total
            match &= set(zip(rows["detected"], rows["total"])) == {(got[m][1], got[m][2])}
        log.append(f"test split {m}: E5 {got[m][0]:.6f} ({got[m][1]}/{got[m][2]}); registered T1-01 rule "
                   f"{sorted(vals)} over {rows['seed'].nunique()} seeds -> {'match' if match else 'MISMATCH'}")
        ok &= match
    log.append("CHECK " + ("PASSED" if ok else "FAILED"))
    os.makedirs(os.path.dirname(CHECK_LOG), exist_ok=True)
    header = (f"E5-lite check, {date.today().isoformat()}, commit {commit}{' (dirty)' if dirty else ''}; "
              f"factor sets {FACTOR_CONFIG}, split {SPLIT_CONFIG}, generator Data/generate_reports.py seed {GEN_SEED}")
    with open(CHECK_LOG, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join([header, *log]) + "\n")
    print("\n".join(log))
    if not ok:
        sys.exit("stopped: the (Tier 2, Tier 2) cell does not reproduce the registered results; no raw file written")

    # ---- the matrix
    rows = []
    for t in SETS:
        raw, fin = data[t]
        sha = csv_sha(fin)[:12]
        for s in SETS:
            flag_all = ((raw["claim_per_ha"] / screening_formula(raw, sets[s])).round(3) > THRESHOLD).to_numpy()
            parts = [("all", "all", np.arange(len(raw)))]
            parts += [("all", season, np.flatnonzero(raw["season"].to_numpy() == season)) for season in SEASONS]
            parts += [("test", "all", te)]
            for split, season, sel in parts:
                for m, v, num, den in metrics(raw.iloc[sel], flag_all[sel]):
                    rows.append({"scenario_id": "E5", "true_factors": t, "screen_factors": s, "season": season,
                                 "split": split, "metric": m, "value": v, "numerator": num, "denominator": den,
                                 "rule_threshold": THRESHOLD, "generator_seed": GEN_SEED, "fraud_rate": FRAUD_RATE,
                                 "data_sha256": sha, "factor_config": FACTOR_CONFIG, "git_commit": commit,
                                 "run_type": "exploratory", "run_date": date.today().isoformat(), "status": "ok"})
    pd.DataFrame(rows).to_csv(RAW, index=False, lineterminator="\n")
    print(f"wrote {os.path.relpath(RAW, ROOT)} ({len(rows)} rows)")


# ----------------------------------------------------------------------------- table and figure
def load_raw():
    df = pd.read_csv(RAW)
    return df[df["split"] == "all"]


def wide(df):
    w = df.pivot_table(index=["true_factors", "screen_factors", "season"], columns="metric", values="value").reset_index()
    cnt = df.pivot_table(index=["true_factors", "screen_factors", "season"], columns="metric",
                         values=["numerator", "denominator"]).reset_index()
    for m in ["honest_flagged_pct"] + [f"recall_{t}" for t in TYPES]:
        w[m + "_n"] = cnt[("numerator", m)].astype(int).astype(str) + "/" + cnt[("denominator", m)].astype(int).astype(str)
    key = {k: i for i, k in enumerate(SETS)}
    skey = {k: i for i, k in enumerate(["all"] + SEASONS)}
    w = w.sort_values(by=["true_factors", "screen_factors", "season"],
                      key=lambda c: c.map(key) if c.name != "season" else c.map(skey)).reset_index(drop=True)
    return w


def cmd_table(a):
    w = wide(load_raw())
    out = pd.DataFrame({
        "true_factors": w["true_factors"], "screen_factors": w["screen_factors"], "season": w["season"],
        "honest_flagged_pct": w["honest_flagged_pct"].round(2), "honest_flagged": w["honest_flagged_pct_n"],
        "recall_inflated_claim": w["recall_inflated_claim"].round(3), "inflated_claim_detected": w["recall_inflated_claim_n"],
        "recall_slight_inflation": w["recall_slight_inflation"].round(3),
        "slight_inflation_detected": w["recall_slight_inflation_n"],
        "review_share_pct": (100 * w["review_share"]).round(2)})
    os.makedirs(TABLE_DIR, exist_ok=True)
    out.to_csv(os.path.join(TABLE_DIR, "Tab_E5.csv"), index=False)
    lines = [r"\begin{table}[htbp]", r"\centering\small",
             r"\caption{E5 (exploratory, D29): the 1.5 rule when the true reduction follows factor set $t$ and the "
             r"rule uses set $s$ (\texttt{configs/T7-03.yaml}); seed-42 data, all 5,000 reports, by season. Honest: \% of "
             r"honest reports flagged; IC, SI: recall of inflated-claim and slight-inflation reports; review: \% of all "
             r"reports flagged. $t=s=$ Tier 2 is the registered setting. Counts: \texttt{results/tables/Tab\_E5.csv}.}"
             r"\label{tab:E5}",
             r"\begin{tabular}{@{}lllrrrr@{}}", r"\toprule",
             r"True $t$ & Screening $s$ & Season & Honest (\%) & IC recall & SI recall & Review (\%) \\", r"\midrule"]
    prev = None
    for r in out.itertuples():
        cell = (r.true_factors, r.screen_factors)
        if prev is not None and cell != prev:
            lines.append(r"\addlinespace")
        first = cell != prev
        lines.append(" & ".join([SET_LABEL[r.true_factors] if first else "", SET_LABEL[r.screen_factors] if first else "",
                                 r.season, f"{r.honest_flagged_pct:.2f}", f"{r.recall_inflated_claim:.2f}",
                                 f"{r.recall_slight_inflation:.2f}", f"{r.review_share_pct:.2f}"]) + r" \\")
        prev = cell
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    with open(os.path.join(TABLE_DIR, "Tab_E5.tex"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"wrote Tab_E5.csv and Tab_E5.tex ({len(out)} rows)")


def cmd_figure(a):
    import matplotlib.colors as mcolors
    from matplotlib.cm import ScalarMappable
    from matplotlib.patches import Rectangle
    from paper_style import GREY, save, setup
    import matplotlib.pyplot as plt
    w = wide(load_raw())
    fig, axes = setup("lncs", height_ratio=0.36, ncols=3, gridspec_kw={"wspace": 0.12})
    plt.rcParams.update({"mathtext.fontset": "custom", "mathtext.it": "Times New Roman:italic",
                         "mathtext.rm": "Times New Roman"})       # serif italic t, s like the text
    cmap = mcolors.LinearSegmentedColormap.from_list("seq_blue", ["#F7FBFF", "#9ECAE1", "#3182BD", "#08306B"])
    norm = mcolors.Normalize(0, 100)
    for k, (ax, season) in enumerate(zip(axes, SEASONS)):
        g = w[w["season"] == season].set_index(["true_factors", "screen_factors"])
        m = np.array([[g.loc[(t, s), "honest_flagged_pct"] for s in SETS] for t in SETS])
        n = int(g["honest_flagged_pct_n"].iloc[0].split("/")[1])
        ax.imshow(m, cmap=cmap, norm=norm, aspect="equal")
        for i in range(3):
            for j in range(3):
                v = m[i, j]
                ax.text(j, i, f"{v:.1f}" if v < 99.95 else "100", ha="center", va="center", fontsize=7,
                        color="white" if v > 55 else "#111827")
            ax.add_patch(Rectangle((i - 0.5, i - 0.5), 1, 1, fill=False, edgecolor="#111827", linewidth=0.9))  # t = s
        ax.set_xticks(range(3), [SET_LABEL[s].replace("Field study", "Field\nstudy") for s in SETS], fontsize=6.5)
        ax.set_yticks(range(3), [SET_LABEL[t].replace("Field study", "Field\nstudy") for t in SETS] if k == 0 else [],
                      fontsize=6.5)
        ax.tick_params(length=0)
        ax.grid(False)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.set_title(f"{season.capitalize()} season ({n:,} honest)", fontsize=7)
        if k == 1:
            ax.set_xlabel("Screening factors (s)", fontsize=7)
        if k == 0:
            ax.set_ylabel("True factors (t)", fontsize=7)
    sm = ScalarMappable(norm=norm, cmap=cmap)
    cb = fig.colorbar(sm, ax=list(axes), fraction=0.025, pad=0.02)
    cb.set_label("Honest reports flagged (%)", fontsize=7)
    cb.outline.set_linewidth(0.5)
    cb.ax.tick_params(labelsize=6.5)
    fig.text(0.5, -0.1, "Outlined: $t = s$ (Tier 2 = registered). Rule: claim / formula($s$) > 1.5; seed-42 data.",
             ha="center", va="top", fontsize=6, color=GREY)
    save(fig, "Fig_E5")


# ----------------------------------------------------------------------------- cost per tonne
LIFECYCLE = [("submitReport", "first report of a field-season"),
             ("approveAndMint", "later mint, after 100 earlier mints"),
             ("retire", "beneficiary of 32 byte(s)")]
MARKET = [("list", "later listing"), ("buy", "full fill, repeat buyer and seller")]
NETWORKS = [("anvil", "Default (registered)"), ("anvil-amsterdam", "Amsterdam (addition)")]


def sepolia_price_gwei():
    rec = pd.read_csv(os.path.join(ROOT, "results", "logs", "sepolia_flow_receipts.csv"))
    rec = rec[rec["status"] == "success"]
    return float(rec["effective_gas_price"].median()) / 1e9


def cmd_cost(a):
    gas = pd.read_csv(os.path.join(ROOT, a.file))
    gwei = [float(x) for x in a.gwei.split(",")]
    tonnes = a.area_ha * a.t_per_ha
    mean = gas.groupby(["network", "function", "configuration"])["gas_used"].agg(["mean", "size"])
    rows = []
    for net, net_label in NETWORKS:
        for scope, calls in (("lifecycle", LIFECYCLE), ("lifecycle, list, buy", LIFECYCLE + MARKET)):
            g = sum(mean.loc[(net, f, c), "mean"] for f, c in calls)
            n = {int(mean.loc[(net, f, c), "size"]) for f, c in calls}
            r = {"network": net, "hardfork": net_label, "scope": scope,
                 "calls": "; ".join(f"{f} ({c})" for f, c in calls), "calls_per_config": "/".join(map(str, sorted(n))),
                 "gas_per_field_season": round(g, 1), "tonnes_per_field_season": tonnes,
                 "gas_per_tonne": round(g / tonnes, 1)}
            for p in gwei:
                r[f"eth_per_field_season_at_{p:g}gwei"] = g * p * 1e-9
                r[f"eth_per_tonne_at_{p:g}gwei"] = g * p * 1e-9 / tonnes
            rows.append(r)
    out = pd.DataFrame(rows)
    os.makedirs(TABLE_DIR, exist_ok=True)
    out.to_csv(os.path.join(TABLE_DIR, "Tab_cost_per_tonne.csv"), index=False)
    sep = sepolia_price_gwei()
    approve = gas[gas["function"] == "approve"].groupby(["network", "configuration"])["gas_used"].mean()
    ap_def = approve.loc[("anvil", "new allowance")]

    def sci(v):
        mant, e = f"{v:.2e}".split("e")
        return f"${mant}\\times10^{{{int(e)}}}$"

    lines = [r"\begin{table}[htbp]", r"\centering\small",
             r"\caption{On-chain cost per tonne (exploratory, D29), from the mean gas of T5 (results/raw/T5\_gas.csv, "
             rf"10 calls per configuration) for one field-season of {a.area_ha:g}~ha at {a.t_per_ha:g}~t/ha "
             rf"({tonnes:g}~t). Default hardfork: Bpo1 of Anvil 1.10.1. Lifecycle: submitReport (first report of a field-season), approveAndMint (later mint, "
             r"after 100 earlier mints), retire (32-byte beneficiary); market adds list (later listing) and buy (full "
             r"fill, repeat buyer and seller). The two ERC-20 approvals before list and buy are not included "
             rf"(about {ap_def:,.0f} gas each for a new allowance, default hardfork). Sepolia's effective gas price in the "
             rf"W5-23 flow (median {sep:.4f}~gwei, R24) is a testnet price and not a cost reference.}}"
             r"\label{tab:cost_per_tonne}",
             r"\begin{tabular}{@{}llrr" + "r" * len(gwei) + r"@{}}", r"\toprule",
             r"Hardfork & Calls & Gas/field-season & Gas/t & "
             + " & ".join(f"ETH/t at {p:g} gwei" for p in gwei) + r" \\", r"\midrule"]
    for r in out.itertuples():
        lines.append(" & ".join([r.hardfork, r.scope, f"{r.gas_per_field_season:,.0f}", f"{r.gas_per_tonne:,.0f}"]
                                + [sci(getattr(r, f"eth_per_tonne_at_{p:g}gwei")) for p in gwei]) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    with open(os.path.join(TABLE_DIR, "Tab_cost_per_tonne.tex"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"wrote Tab_cost_per_tonne.csv and Tab_cost_per_tonne.tex ({len(out)} rows); Sepolia W5-23 median "
          f"{sep:.4f} gwei")
    print(out[["hardfork", "scope", "gas_per_field_season", "gas_per_tonne"]
              + [f"eth_per_tonne_at_{p:g}gwei" for p in gwei]].to_string(index=False))


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    sub.add_parser("table")
    sub.add_parser("figure")
    c = sub.add_parser("cost")
    c.add_argument("file", nargs="?", default="results/raw/T5_gas.csv")
    c.add_argument("--area-ha", type=float, default=5.0)
    c.add_argument("--t-per-ha", type=float, default=1.75, help="about the honest median of H1 (1.724-1.751 t/ha)")
    c.add_argument("--gwei", default="1,5,20")
    a = p.parse_args()
    {"run": cmd_run, "table": cmd_table, "figure": cmd_figure, "cost": cmd_cost}[a.cmd](a)


if __name__ == "__main__":
    main()
