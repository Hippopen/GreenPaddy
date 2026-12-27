#!/usr/bin/env python3
"""
SCFF27 P-29 (Q3): replay the real VROD rice registry rows through GreenPaddyCredit on Anvil.

    python scripts/replay/replay_vrod.py plan                          # all 154 rows: event plan + checks, no chain
    python scripts/replay/replay_vrod.py run --hardfork amsterdam      # the 5 pilot rows (configs/SCFF_P29.yaml)
    python scripts/replay/replay_vrod.py run --all --areas areas.csv --hardfork amsterdam      # P-31, P-32
    ... --season-rule pdd_else_1 | pdd_else_2                          # k seasons per year (P-32 bounds)
    ... run --all --pilot                                              # trial run without real areas

Mapping (docs/scff27/P29_replay_mapping.md; configs/SCFF_P29.yaml):
  project     -> registerField(keccak256("<salt>:<project id>"), its own cooperative account, area)
  issuance    -> submitReport + approveAndMint, one per registry batch (a Verra batch is split into
                 several VROD rows when it was retired in steps; the batch is never minted per row).
                 season = vintage year x 10 + n; amount = credits x 10^18;
                 evidence = SHA-256 of "<registry>:<project>:<first sheet row of the batch>".
                 Season rule (season_rules in the config, fixed before the real areas arrived):
                 "strict" (main) mints a vintage once with n = 1, so the per-season cap acts as a
                 per-year cap; "pdd_else_1" and "pdd_else_2" split it evenly over k season keys
                 (n = 1..k; evidence + ":s<n>"), k from the project document, else 1 or 2.
  retirement  -> transfer(cooperative -> test buyer) + retire(amount, "<type> (replay)"), one per
                 dated row. type is retirement, cancellation, or "retirement or cancellation" where
                 no registry export says which (VROD merges both in one date column).
Events run in date order (same day: registration, issuance, retirement). Nothing is isolated: the
chain state builds up as it did on the registry. A contract check is never changed or skipped:
every revert is logged with its message; an approveAndMint whose report was refused is not sent
(logged as skipped).

Placeholder areas put each project's largest batch at the cap (rounded up to 0.01 ha), so they say
nothing about the cap. A run is "final" only if every registered area comes from an areas file that
is committed to git; "run --all" stops without one unless --pilot is given.

Outputs (a season rule other than strict adds _<rule> to the names)
  plan: results/processed/SCFF_P29_replay_events.csv, results/logs/SCFF_P29_plan_check.txt
  run:  results/raw/SCFF_P29_replay_<label>.csv (one row per call) and
        results/logs/SCFF_P29_replay_<label>.log; a pilot run (--pilot, a placeholder or
        uncommitted area, a dirty checkout, or contracts not equal to m2-freeze) writes both to
        results/logs/pilot/ instead.
Only public Anvil values are used (demo verifier key, the replay salt in the config).
"""
import argparse
import csv
import hashlib
import math
import os
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

CONFIG = ROOT / "configs" / "SCFF_P29.yaml"
PLACEHOLDER = "placeholder_at_cap"
MAX_SEASONS = 3                       # season codes 1-3 (docs/interfaces.md, section 1)
CREDIT = 10**18
MAX_PER_HA_T = 6                      # GreenPaddyCredit.MAX_PER_HA, in t CO2e per ha per season
KIND_ORDER = {"register": 0, "issuance": 1, "retirement": 2}
REGISTRY = {"ACR Issuances": "ACR", "ACR Retirements": "ACR", "ACR Cancelations": "ACR",
            "Gold Issuances": "Gold", "Gold Retirements": "Gold", "Verra VCUS": "Verra"}
# Issued totals per registry, as stated in Data/real/README.md section 2.
EXPECTED_ISSUED = {"ACR": 597, "Gold": 64_767, "Verra": 4_560_000}
EXPECTED_RETIRED = 3_354_111          # the 382 projects' "retired" total in the database (same section)
EVENT_COLS = ["event_id", "date", "kind", "registry", "project", "batch", "vintage", "season",
              "credits", "retire_type", "area_ha", "area_source", "evidence_text", "source_rows",
              "vrod_retirement_reason"]


def rowkey(sheet, row):
    return f"{sheet}:{int(row)}"


def day(value):
    return str(value)[:10]


def as_int(x, what):
    f = float(x)
    if f != int(f):
        raise SystemExit(f"{what}: {x} is not a whole number of credits")
    return int(f)


def suffix(rule):
    return "" if rule == "strict" else f"_{rule}"


# ------------------------------------------------------------------ event plan (no chain)
def seasons_per_year(cfg, rule, project):
    """k for one project: how many season keys its vintage is split over."""
    r = cfg["season_rules"][rule]
    pdd = (cfg.get("pdd_seasons") or {}).get(project)
    if r["use_pdd"] and pdd:
        if not str(pdd.get("source") or "").strip():
            raise SystemExit(f"pdd_seasons {project}: no source")
        k = pdd["k"]
    else:
        k = r["k"]
    if not isinstance(k, int) or not 1 <= k <= MAX_SEASONS:
        raise SystemExit(f"{project}: k = {k}, expected 1 to {MAX_SEASONS}")
    return k


def split_even(credits, k):
    """Whole credits, as even as possible; the first keys take the remainder. No zero parts."""
    q, r = divmod(credits, k)
    return [c for c in (q + (i < r) for i in range(k)) if c]


def batches_and_retirements(t, types):
    """-> (issuance batches, retirement rows). Every batch: registry, project, batch, vintage,
    date, credits, rows; every retirement: the same keys plus its own row, date and type."""
    issues, rets = [], []

    v = t[t.source_sheet == "Verra VCUS"].copy()
    v["batch"] = v["Serial Number"].str.split("-").str[0]
    for (proj, b), g in v.groupby(["vrod_project_id", "batch"], sort=False):
        years = {day(x)[:4] for x in g["Vintage Start"]} | {day(x)[:4] for x in g["Vintage End"]}
        if len(years) != 1 or g["Issuance Date"].nunique() != 1 or g["Total Vintage Quantity"].nunique() != 1:
            raise SystemExit(f"Verra batch {proj}/{b}: vintage year, issuance date or total differ between rows")
        credits = sum(as_int(q, f"{proj}/{b}") for q in g["Quantity Issued"])
        if credits != as_int(g["Total Vintage Quantity"].iloc[0], f"{proj}/{b}"):
            raise SystemExit(f"Verra batch {proj}/{b}: rows add up to {credits}, not the vintage total")
        rows = [rowkey("Verra VCUS", r) for r in sorted(g.sheet_row)]
        issues.append(dict(registry="Verra", project=proj, batch=b, vintage=int(years.pop()),
                           date=day(g["Issuance Date"].iloc[0]), credits=credits, rows=rows,
                           evidence_row=int(g.sheet_row.min())))
        for _, r in g[g["Retirement/Cancellation Date"].notna()].iterrows():
            k = rowkey("Verra VCUS", r.sheet_row)
            rets.append(dict(registry="Verra", project=proj, batch=b, date=day(r["Retirement/Cancellation Date"]),
                             credits=as_int(r["Quantity Issued"], k), rows=[k],
                             retire_type=types.get(k, "retirement or cancellation"),
                             reason="" if pd.isna(r["Retirement Reason"]) else str(r["Retirement Reason"])))

    for _, r in t[t.source_sheet == "ACR Issuances"].iterrows():
        k = rowkey("ACR Issuances", r.sheet_row)
        credits = as_int(r["Credits Issued to Project"], k)
        if credits != as_int(r["Total Credits Issued"], k) - as_int(r["Credits Issued to Buffer Pool"], k):
            raise SystemExit(f"{k}: credits to project differ from total minus buffer")
        issues.append(dict(registry="ACR", project=r.vrod_project_id, batch=f"{int(r.Vintage)}",
                           vintage=int(r.Vintage), date=day(r["Date Issued (GMT)"]), credits=credits,
                           rows=[k], evidence_row=int(r.sheet_row)))
    for _, r in t[t.source_sheet == "ACR Retirements"].iterrows():
        k = rowkey("ACR Retirements", r.sheet_row)
        rets.append(dict(registry="ACR", project=r.vrod_project_id, batch=f"{int(r.Vintage)}",
                         date=day(r["Status Effective (GMT)"]), credits=as_int(r["Quantity of Credits"], k),
                         rows=[k], retire_type=types.get(k, "retirement"),
                         reason="" if pd.isna(r["Retirement Reason"]) else str(r["Retirement Reason"])))
    if (t.source_sheet == "ACR Cancelations").any():
        raise SystemExit("ACR Cancelations rows are not mapped yet (README: there are none)")

    gold_batch = lambda serial: str(serial).split("-")[6]          # GS1-1-IN-GS12383-21-2023-30023-...
    for _, r in t[t.source_sheet == "Gold Issuances"].iterrows():
        k = rowkey("Gold Issuances", r.sheet_row)
        issues.append(dict(registry="Gold", project=r.vrod_project_id, batch=gold_batch(r["Serial Number"]),
                           vintage=int(r.Vintage), date=day(r["Issuance Date"]), credits=as_int(r.Quantity, k),
                           rows=[k], evidence_row=int(r.sheet_row)))
    for _, r in t[t.source_sheet == "Gold Retirements"].iterrows():
        k = rowkey("Gold Retirements", r.sheet_row)
        rets.append(dict(registry="Gold", project=r.vrod_project_id, batch=gold_batch(r["Serial Number"]),
                         date=day(r["Retirement Date"]), credits=as_int(r.Quantity, k), rows=[k],
                         retire_type=types.get(k, "retirement"), reason=""))
    return issues, rets


def build_plan(cfg, areas, rule="strict"):
    t = pd.read_csv(ROOT / cfg["input"], low_memory=False)
    types = {rowkey(e["source_sheet"], e["sheet_row"]): e["type"] for e in cfg["event_types"]}
    issues, rets = batches_and_retirements(t, types)
    by_batch = {(i["registry"], i["project"], i["batch"]): i for i in issues}

    # Registration: one field per project, at its first issuance, with the real or placeholder area.
    first = {}
    largest = defaultdict(int)
    for i in issues:
        p = i["project"]
        first[p] = min(first.get(p, i["date"]), i["date"])
        largest[p] = max(largest[p], i["credits"])
    events = []
    for p in sorted(first):
        if p in areas:
            area_ha, source = areas[p]
        else:
            area_ha, source = math.ceil(largest[p] * 100 / MAX_PER_HA_T) / 100, PLACEHOLDER
        events.append(dict(date=first[p], kind="register", registry=next(i["registry"] for i in issues if i["project"] == p),
                           project=p, batch="", vintage="", season="", credits="", retire_type="",
                           area_ha=area_ha, area_source=source, evidence_text="", rows=[], reason=""))
    for i in issues:
        k = seasons_per_year(cfg, rule, i["project"])
        for n, credits in enumerate(split_even(i["credits"], k), 1):
            events.append(dict(date=i["date"], kind="issuance", registry=i["registry"], project=i["project"],
                               batch=i["batch"], vintage=i["vintage"], season=i["vintage"] * 10 + n,
                               credits=credits, retire_type="", area_ha="", area_source="",
                               evidence_text=f"{i['registry']}:{i['project']}:{i['evidence_row']}"
                                             + (f":s{n}" if k > 1 else ""),
                               rows=i["rows"], reason=""))
    for r in rets:
        b = by_batch.get((r["registry"], r["project"], r["batch"]))
        if b is None:
            raise SystemExit(f"{r['rows'][0]}: no issuance batch {r['project']}/{r['batch']}")
        events.append(dict(date=r["date"], kind="retirement", registry=r["registry"], project=r["project"],
                           batch=r["batch"], vintage=b["vintage"],
                           season=b["vintage"] * 10 + 1 if seasons_per_year(cfg, rule, r["project"]) == 1 else "",
                           credits=r["credits"], retire_type=r["retire_type"], area_ha="", area_source="",
                           evidence_text="", rows=r["rows"], reason=r["reason"]))
    events.sort(key=lambda e: (e["date"], KIND_ORDER[e["kind"]], e["project"], str(e["batch"]),
                               e["rows"][0] if e["rows"] else "", e["season"] or 0))
    for k, e in enumerate(events, 1):
        e["event_id"] = f"E{k:03d}"
    return t, issues, rets, events


def check_plan(t, issues, rets, events, cfg, rule="strict"):
    """Lines of the check log and whether every check passed."""
    lines, ok = [], True

    def check(cond, text):
        nonlocal ok
        ok &= bool(cond)
        lines.append(("ok    " if cond else "FAIL  ") + text)

    covered = Counter(k for e in events for k in e["rows"])
    all_rows = {rowkey(s, r) for s, r in zip(t.source_sheet, t.sheet_row)}
    check(set(covered) == all_rows, f"every input row is in at least one event: {len(set(covered))} of {len(all_rows)}")
    check(len(t) == 154, f"input rows: {len(t)} (expected 154)")
    projects = {e["project"] for e in events}
    check(len(projects) == 29, f"projects: {len(projects)} (expected 29, the projects with issued credits)")
    issued = Counter()
    for i in issues:
        issued[i["registry"]] += i["credits"]
    check(dict(issued) == EXPECTED_ISSUED, f"credits issued per registry: {dict(issued)} (expected {EXPECTED_ISSUED})")
    split = Counter()
    for e in events:
        if e["kind"] == "issuance":
            split[(e["registry"], e["project"], e["batch"])] += e["credits"]
    check(split == Counter({(i["registry"], i["project"], i["batch"]): i["credits"] for i in issues}),
          f"the season keys of each batch add up to the batch ({len(split)} batches)")
    ret_by_batch = Counter()
    for r in rets:
        ret_by_batch[(r["registry"], r["project"], r["batch"])] += r["credits"]
    over = [k for k, q in ret_by_batch.items()
            if q > next(i["credits"] for i in issues if (i["registry"], i["project"], i["batch"]) == k)]
    check(not over, f"no batch retires more than it issued ({len(over)} do)")
    late = [r for r in rets for i in issues
            if (i["registry"], i["project"], i["batch"]) == (r["registry"], r["project"], r["batch"]) and r["date"] < i["date"]]
    check(not late, f"no retirement dated before its issuance ({len(late)} are)")
    keys = Counter((e["project"], e["season"]) for e in events if e["kind"] == "issuance")
    repeated = {k: c for k, c in keys.items() if c > 1}
    lines.append(f"info  issuances sharing a project and season (refused 'already credited' by design): "
                 f"{sum(c - 1 for c in repeated.values())} {repeated or ''}".rstrip())
    known = {rowkey(e["source_sheet"], e["sheet_row"]) for e in cfg["event_types"]}
    check(known <= all_rows, f"every row in event_types exists ({len(known)} rows)")
    for kind in ("register", "issuance", "retirement"):
        lines.append(f"info  {kind} events: {sum(e['kind'] == kind for e in events)}")
    lines.append("info  retirement types: " + str(dict(Counter(e["retire_type"] for e in events if e["kind"] == "retirement"))))
    k_of = {p: seasons_per_year(cfg, rule, p) for p in projects}
    lines.append(f"info  season rule: {rule}; projects per k: {dict(sorted(Counter(k_of.values()).items()))}; "
                 f"k from a project document: {sum(p in (cfg.get('pdd_seasons') or {}) for p in projects)} projects")
    sizes = Counter(i["credits"] for i in issues if i["registry"] == "Verra")
    need = sorted({max(split_even(i["credits"], k_of[i["project"]])) / MAX_PER_HA_T for i in issues if i["registry"] == "Verra"})
    lines.append(f"info  Verra batch sizes: {dict(sizes)}; area at which the cap accepts them: "
                 + " / ".join(f"{x:,.0f}" for x in need) + " ha")
    lines.append("info  area sources: " + str(dict(Counter(e["area_source"] for e in events if e["kind"] == "register"))))
    retired = sum(r["credits"] for r in rets)
    check(retired == EXPECTED_RETIRED, f"credits retired or cancelled: {retired:,} (expected {EXPECTED_RETIRED:,}, "
          "the database's retired total)")
    return lines, ok


def plan_rows(events):
    for e in events:
        yield {**{c: e.get(c, "") for c in EVENT_COLS}, "source_rows": ";".join(e["rows"]),
               "vrod_retirement_reason": e["reason"]}


def read_areas(path):
    if not path:
        return {}
    a = pd.read_csv(path)
    missing = {"vrod_project_id", "area_ha", "source"} - set(a.columns)
    if missing:
        raise SystemExit(f"{path}: missing columns {sorted(missing)}")
    if a.vrod_project_id.duplicated().any():
        raise SystemExit(f"{path}: a project has more than one area")
    bad = a[~(a.area_ha > 0) | a.source.isna() | (a.source.astype(str).str.strip() == "")]
    if len(bad):
        raise SystemExit(f"{path}: no positive area or no source for {bad.vrod_project_id.tolist()}")
    return {r.vrod_project_id: (float(r.area_ha), str(r.source)) for r in a.itertuples()}


def committed(path):
    """True if the file is in this repository's HEAD and unchanged since."""
    try:
        rel = Path(path).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return False
    git = lambda *x: subprocess.run(["git", *x], cwd=ROOT, capture_output=True, text=True)
    return (git("cat-file", "-e", f"HEAD:{rel}").returncode == 0
            and git("status", "--porcelain", "--", rel).stdout.strip() == "")


def area_problem(events, areas_path):
    """'' if every area these events register may enter a final result, else the reason."""
    tmp = [e["project"] for e in events if e["kind"] == "register"
           and str(e["area_source"]).strip().lower().startswith("placeholder")]
    if tmp:
        return f"{len(tmp)} project(s) still have a placeholder area: {', '.join(tmp)}"
    if not committed(areas_path):
        return f"the areas file {areas_path} is not committed to this repository"
    return ""


def cmd_plan(cfg, a):
    t, issues, rets, events = build_plan(cfg, read_areas(a.areas), a.season_rule)
    lines, ok = check_plan(t, issues, rets, events, cfg, a.season_rule)
    out_events = ROOT / "results" / "processed" / f"SCFF_P29_replay_events{suffix(a.season_rule)}.csv"
    out_log = ROOT / "results" / "logs" / f"SCFF_P29_plan_check{suffix(a.season_rule)}.txt"
    out_events.parent.mkdir(parents=True, exist_ok=True)
    with open(out_events, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=EVENT_COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(plan_rows(events))
    head = ["SCFF27 P-29 replay plan check", f"input: {cfg['input']} ; config: configs/SCFF_P29.yaml",
            f"events: {len(events)} -> {out_events.relative_to(ROOT).as_posix()}"]
    text = "\n".join(head + lines + ["all checks passed" if ok else "CHECK FAILED"]) + "\n"
    out_log.parent.mkdir(parents=True, exist_ok=True)
    out_log.write_text(text, encoding="utf-8")
    print(text, end="")
    if not ok:
        sys.exit(1)


# ------------------------------------------------------------------ replay on Anvil
RUN_COLS = ["event_id", "event_date", "kind", "registry", "project", "batch", "season", "credits",
            "retire_type", "function", "status", "revert_message", "gas_used", "input_size", "tx_hash",
            "area_ha", "area_source", "season_rule", "source_rows",
            "network", "anvil_version", "hardfork", "contracts_commit", "git_commit", "run_date",
            "machine", "run_type"]


def select(events, cfg, use_all):
    """Events of the chosen rows: a batch's issuance needs all of its rows chosen, a retirement
    its own row and its batch's issuance; registrations follow the chosen issuances."""
    if use_all:
        return events
    chosen = {rowkey(r["source_sheet"], r["sheet_row"]) for r in cfg["pilot_rows"]}
    issues = [e for e in events if e["kind"] == "issuance" and set(e["rows"]) & chosen]
    partial = [e["event_id"] for e in issues if not set(e["rows"]) <= chosen]
    if partial:
        raise SystemExit(f"pilot_rows cover only part of the batch of {partial}: choose all its rows")
    batches = {(e["registry"], e["project"], e["batch"]) for e in issues}
    rets = [e for e in events if e["kind"] == "retirement" and set(e["rows"]) & chosen]
    orphan = [e["event_id"] for e in rets if (e["registry"], e["project"], e["batch"]) not in batches]
    if orphan:
        raise SystemExit(f"retirements {orphan} need their batch's issuance rows in pilot_rows")
    projects = {e["project"] for e in issues}
    regs = [e for e in events if e["kind"] == "register" and e["project"] in projects]
    picked = {e["event_id"] for e in regs + issues + rets}
    out = [e for e in events if e["event_id"] in picked]
    rows = {k for e in out for k in e["rows"]}
    if rows != chosen:
        raise SystemExit(f"pilot rows not replayed: {sorted(chosen - rows)}")
    return out


def cmd_run(cfg, a):
    from chain_runs import (DEMO_VERIFIER, RunLog, attempt, frozen_contracts, require_fresh_anvil,
                            run_meta, tx_hash)
    from eth_utils import keccak
    from greenpaddy.onchain import sign_approval

    t, issues, rets, all_events = build_plan(cfg, read_areas(a.areas), a.season_rule)
    lines, ok = check_plan(t, issues, rets, all_events, cfg, a.season_rule)
    if not ok:
        raise SystemExit("plan checks failed:\n" + "\n".join(lines))
    events = select(all_events, cfg, a.all)
    label = (a.label or ("all" if a.all else f"pilot{len({k for e in events for k in e['rows']})}")) + suffix(a.season_rule)
    not_final = "--pilot was given" if a.pilot else area_problem(events, a.areas)
    if a.all and not_final and not a.pilot:
        raise SystemExit(f"no final result: {not_final}. Give --areas with a committed file of real areas, "
                         "or --pilot for a trial run.")
    problem = frozen_contracts()
    if problem:
        raise SystemExit(f"contracts/ or greenpaddy/: {problem}. Refusing to run.")

    os.chdir(ROOT)                              # Ape loads the project from the working directory
    import ape
    from ape.logging import logger
    logger.set_level("WARNING")
    settings = {"evm_version": a.hardfork} if a.hardfork else None
    with ape.networks.parse_network_choice(a.network, provider_settings=settings) as provider:
        require_fresh_anvil(ape.chain, provider)
        meta = run_meta(provider, a.network_label)
        if a.hardfork and meta["hardfork"].lower() != a.hardfork.lower():
            raise SystemExit(f"Anvil runs hardfork {meta['hardfork']}, not {a.hardfork}")
        if not_final:
            meta["run_type"] = "pilot"
        final = meta["run_type"] == "final"
        raw_dir = ROOT / "results" / ("raw" if final else "logs/pilot")
        log_dir = ROOT / "results" / ("logs" if final else "logs/pilot")
        log = RunLog(log_dir / f"SCFF_P29_replay_{label}.log")
        log.stamp(f"replay_vrod.py run {label} | {len(events)} events from "
                  f"{len({k for e in events for k in e['rows']})} rows | {meta['network']} | {meta['anvil_version']} | "
                  f"hardfork {meta['hardfork']} | contracts {meta['contracts_commit']} | commit {meta['git_commit']} | "
                  f"{meta['run_type']} | {meta['machine']}")

        log(f"season rule: {a.season_rule}" + (f" | pilot, not a final result: {not_final}" if not_final else ""))
        acc = ape.accounts.test_accounts
        admin, buyer = acc[0], acc[1]
        credit = ape.project.GreenPaddyCredit.deploy(sender=admin)
        credit.setVerifier(DEMO_VERIFIER.address, True, sender=admin)
        log(f"set-up: GreenPaddyCredit at {credit.address}, demo verifier {DEMO_VERIFIER.address}, "
            f"admin {admin.address}, test buyer {buyer.address}")

        coops, fields, minted, rows = {}, {}, set(), []
        salt = cfg["field_salt"]

        def record(e, function, rec, err, skipped=""):
            status = "skipped" if skipped else ("revert" if err else "ok")
            rows.append({
                "event_id": e["event_id"], "event_date": e["date"], "kind": e["kind"], "registry": e["registry"],
                "project": e["project"], "batch": e["batch"], "season": e["season"], "credits": e["credits"],
                "retire_type": e["retire_type"], "function": function, "status": status,
                "revert_message": skipped or (err or ""),
                "gas_used": rec.gas_used if rec is not None else "",
                "input_size": len(bytes(rec.transaction.data)) if rec is not None else "",
                "tx_hash": tx_hash(rec) if rec is not None else "",
                "area_ha": e["area_ha"], "area_source": e["area_source"],
                "season_rule": a.season_rule, "source_rows": ";".join(e["rows"]),
                **{k: meta[k] for k in ("network", "anvil_version", "hardfork", "contracts_commit",
                                        "git_commit", "run_date", "machine", "run_type")},
            })
            gas = rec.gas_used if rec is not None else "-"
            log(f"  {e['event_id']} {e['date']} {e['project']:8} {function:14} {status:7} gas {gas!s:>7}"
                + (f" | {skipped or err}" if (skipped or err) else ""))

        for e in events:
            p = e["project"]
            if e["kind"] == "register":
                coop = acc.generate_test_account()
                provider.set_balance(coop.address, 10**21)
                coops[p], fields[p] = coop, keccak(text=f"{salt}:{p}")
                area = round(float(e["area_ha"]) * 100)          # hundredths of a hectare
                rec, err = attempt(credit.registerField, fields[p], coop.address, area, sender=admin)
                record(e, "registerField", rec, err)
            elif e["kind"] == "issuance":
                coop, fh = coops[p], fields[p]
                amount = int(e["credits"]) * 10**18
                ev = hashlib.sha256(e["evidence_text"].encode()).digest()
                nonce = keccak(text=f"gp-replay nonce {e['event_id']}")
                rec, err = attempt(credit.submitReport, fh, e["season"], amount, ev, sender=coop)
                record(e, "submitReport", rec, err)
                if err:
                    record(e, "approveAndMint", None, None, skipped="not sent: report refused")
                    continue
                v, r, s = sign_approval(DEMO_VERIFIER.key, fh, e["season"], amount, ev, nonce,
                                        ape.chain.chain_id, credit.address)
                rec, err = attempt(credit.approveAndMint, fh, e["season"], amount, ev, nonce, v, r, s, sender=coop)
                record(e, "approveAndMint", rec, err)
                if not err:
                    minted.add((p, e["batch"]))
            else:
                amount = int(e["credits"]) * 10**18
                rec, err = attempt(credit.transfer, buyer.address, amount, sender=coops[p])
                record(e, "transfer", rec, err)
                note = f"{e['retire_type']} (replay)"
                rec, err = attempt(credit.retire, amount, note, sender=buyer)
                record(e, "retire", rec, err)

        out = raw_dir / f"SCFF_P29_replay_{label}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=RUN_COLS, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)

        log("summary (gas of calls that succeeded):")
        by_fn = defaultdict(list)
        for r in rows:
            if r["status"] == "ok":
                by_fn[r["function"]].append(int(r["gas_used"]))
        for fn, g in by_fn.items():
            log(f"  {fn:14} n {len(g):3}  mean {sum(g) / len(g):9.1f}  min {min(g):7}  max {max(g):7}")
        st = Counter(r["status"] for r in rows)
        log(f"calls: {len(rows)} | ok {st['ok']} | revert {st['revert']} | skipped {st['skipped']}")
        for r in rows:
            if r["status"] != "ok":
                log(f"  not ok: {r['event_id']} {r['project']} {r['function']}: {r['revert_message']}")
        supply = credit.totalSupply()
        log(f"end state: totalSupply {supply / 10**18:,.0f} t; buyer balance {credit.balanceOf(buyer.address) / 10**18:,.0f} t")
        log.stamp(f"wrote {out.relative_to(ROOT).as_posix()} ({len(rows)} rows)")
        log.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="build and check the event plan for all rows (no chain)")
    p.add_argument("--areas", default="", help="CSV with vrod_project_id, area_ha, source (default: placeholder)")
    r = sub.add_parser("run", help="replay on a fresh Anvil")
    r.add_argument("--all", action="store_true", help="every row (default: the pilot rows of the config)")
    r.add_argument("--areas", default="", help="CSV with vrod_project_id, area_ha, source (default: placeholder)")
    r.add_argument("--pilot", action="store_true", help="trial run: never final, writes to results/logs/pilot/")
    r.add_argument("--network", default="ethereum:local:foundry")
    r.add_argument("--hardfork", default="", help="Anvil --hardfork, e.g. amsterdam (default: Anvil's own)")
    r.add_argument("--network-label", default="anvil", help="value of the network column")
    r.add_argument("--label", default="", help="output name part (default: pilot<rows> or all)")
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    for x in (p, r):
        x.add_argument("--season-rule", default="strict", choices=list(cfg["season_rules"]),
                       help="seasons per vintage year (config season_rules; default: strict)")
    a = ap.parse_args()
    (cmd_plan if a.cmd == "plan" else cmd_run)(cfg, a)


if __name__ == "__main__":
    main()
