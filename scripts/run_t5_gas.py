#!/usr/bin/env python3
"""
W5-27: T5 gas (T5-01 ... T5-07) with the frozen measurement code, one fresh Anvil per scenario.

The calls are made by scripts/measure_gas.py of the m2-freeze checkout (499c8e6): every
configuration of the Week 4 T5 cards, 10 calls each, every call from the same chain snapshot,
with the Week 4 estimate from scripts/gas_budget.py on the same row. That script runs all
scenarios in one Anvil session, has no hardfork option and writes one file per scenario. This
runner adds only those parts (DEVIATIONS D23):
  * a fresh Anvil for every scenario (Ape starts a new process; head block 0 and a new
    process id are checked);
  * --hardfork (Anvil's --hardfork; default: Anvil's own), with the node's version and hardfork
    on every row;
  * one raw file, results/raw/T5_gas.csv, in the Results Kit gas format (kit columns first),
    with contracts_commit, the network label and the runner commit; --append adds a network.

measure_gas.py, gas_budget.py, greenpaddy/ and contracts/ are imported and compiled from a clean
checkout of the tag (--freeze, default ../gp-freeze), so calls, estimates and contracts are the
frozen ones; the run stops if that checkout is not clean at m2-freeze.

    git worktree add ../gp-freeze m2-freeze
    python scripts/run_t5_gas.py                                         # network "anvil"
    python scripts/run_t5_gas.py --hardfork amsterdam --network-label anvil-amsterdam --append

Columns: scenario_id, contract, function, input_size (calldata bytes), state (new / overwrite),
gas_used, estimated_gas, network, git_commit (this runner's commit), run_date, then
configuration, call, input_note, run_type, contracts_commit, measure_commit (the checkout that
made the calls), anvil_version, hardfork, machine. run_type is "final" only if measure_gas.py
calls it final (clean m2-freeze, Anvil) and this checkout is clean too; a pilot goes to
results/logs/pilot/ unless --out is given.
"""
import argparse
import csv
import importlib
import os
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from chain_runs import CONTRACTS_COMMIT, FREEZE_TAG, RunLog, git, machine_label  # noqa: E402

SCENARIOS = ("T5-01", "T5-02", "T5-03", "T5-04", "T5-05", "T5-06", "T5-07")
KIT = ["scenario_id", "contract", "function", "input_size", "state", "gas_used", "estimated_gas",
       "network", "git_commit", "run_date"]
COLUMNS = KIT + ["configuration", "call", "input_note", "run_type", "contracts_commit", "measure_commit",
                 "anvil_version", "hardfork", "machine"]


def freeze_git(freeze, *args):
    try:
        return subprocess.check_output(["git", "-C", str(freeze), *args], text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except Exception:
        return ""


def check_freeze(freeze):
    """'' if `freeze` is a clean checkout of m2-freeze at 499c8e6, else the reason."""
    if not (freeze / "scripts" / "measure_gas.py").is_file():
        return f"{freeze} has no scripts/measure_gas.py (git worktree add {freeze} {FREEZE_TAG})"
    head = freeze_git(freeze, "rev-parse", "--short=7", "HEAD")
    if head != CONTRACTS_COMMIT:
        return f"{freeze} is at {head or 'unknown'}, expected {CONTRACTS_COMMIT}"
    if FREEZE_TAG not in freeze_git(freeze, "tag", "--points-at", "HEAD").split():
        return f"tag {FREEZE_TAG} does not point at {freeze}'s HEAD"
    status = freeze_git(freeze, "status", "--porcelain", "--untracked-files=all")
    if status:
        return f"{freeze} is not clean: " + " ".join(status.split())
    return ""


def runner_commit():
    commit = git("rev-parse", "--short=7", "HEAD") or "unknown"
    dirty = bool(git("status", "--porcelain", "--untracked-files=no")
                 or git("status", "--porcelain", "--untracked-files=all", "--", "scripts"))
    return commit + ("-dirty" if dirty else ""), dirty


def anvil_cli_version():
    try:
        out = subprocess.check_output(["anvil", "--version"], text=True, stderr=subprocess.STDOUT)
        return " | ".join(line.strip() for line in out.splitlines() if line.strip())
    except Exception as e:
        return f"unavailable ({e})"


def import_frozen(freeze):
    """Import measure_gas from the freeze checkout. It chdirs there and puts that checkout first
    on sys.path, so gas_budget, greenpaddy and Ape's project (contracts/) are the frozen ones."""
    sys.path.insert(0, str(freeze / "scripts"))
    mg = importlib.import_module("measure_gas")
    for mod in ("measure_gas", "gas_budget", "greenpaddy.onchain"):
        path = Path(sys.modules[mod].__file__).resolve()
        if freeze.resolve() not in path.parents:
            raise SystemExit(f"{mod} was imported from {path}, not from {freeze}")
    return mg


def existing_networks(path):
    if not path.exists():
        return set()
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        if r.fieldnames != COLUMNS:
            raise SystemExit(f"{path}: columns differ from this script's; not appending")
        return {row["network"] for row in r}


def summary(rows, log):
    groups = {}
    for r in rows:
        groups.setdefault((r["scenario_id"], r["function"], r["configuration"], r["state"]), []).append(r)
    log(f"{'scenario':8} {'function':14} {'configuration':46} {'state':9} {'n':>3} {'mean':>9} {'min':>8} "
        f"{'max':>8} {'est':>8} {'diff%':>7}")
    for (sc, fn, cfg, st), rs in groups.items():
        g = [int(r["gas_used"]) for r in rs]
        mean = sum(g) / len(g)
        est = rs[0]["estimated_gas"]
        diff = f"{100 * (mean - est) / est:+.1f}" if est else ""
        log(f"{sc:8} {fn:14} {cfg[:46]:46} {st:9} {len(g):3} {mean:9.1f} {min(g):8} {max(g):8} {est!s:>8} {diff:>7}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--freeze", default=str(ROOT.parent / "gp-freeze"),
                    help="clean checkout of m2-freeze (default: ../gp-freeze)")
    ap.add_argument("--network", default="ethereum:local:foundry")
    ap.add_argument("--hardfork", default="", help="Anvil --hardfork, e.g. amsterdam (default: Anvil's own)")
    ap.add_argument("--network-label", default="anvil", help="value of the network column")
    ap.add_argument("--calls", type=int, default=10, help="calls per configuration (cards: 10)")
    ap.add_argument("--only", default=",".join(SCENARIOS), help="comma-separated scenario IDs")
    ap.add_argument("--append", action="store_true", help="add rows to the raw file instead of replacing it")
    ap.add_argument("--out", default="", help="raw file (default: results/raw/T5_gas.csv for a final run)")
    ap.add_argument("--log-dir", default=str(ROOT / "results" / "logs"))
    a = ap.parse_args()
    wanted = [s.strip() for s in a.only.split(",") if s.strip()]
    unknown = [s for s in wanted if s not in SCENARIOS]
    if unknown:
        raise SystemExit(f"unknown scenario(s): {', '.join(unknown)}")
    freeze = Path(a.freeze).resolve()
    problem = check_freeze(freeze)
    if problem:
        raise SystemExit(f"freeze checkout: {problem}. Refusing to run.")
    commit, dirty = runner_commit()
    cli_version = anvil_cli_version()
    machine = machine_label()

    mg = import_frozen(freeze)               # chdirs to the freeze checkout
    import ape
    from ape.logging import logger
    logger.set_level("WARNING")              # no "Confirmed <tx>" line per transaction

    log = RunLog(Path(a.log_dir) / f"run_t5_gas_{a.network_label}.log")
    log.stamp(f"run_t5_gas.py {' '.join(wanted)} | network label {a.network_label} | hardfork "
              f"{a.hardfork or 'Anvil default'} | {a.calls} calls per configuration | runner commit {commit} | "
              f"calls by {freeze.name}/scripts/measure_gas.py at {CONTRACTS_COMMIT} ({FREEZE_TAG}) | {machine}")
    log(f"anvil --version: {cli_version}")

    settings = {"evm_version": a.hardfork} if a.hardfork else None
    rows, pids, run_types, versions, forks = [], [], set(), set(), set()
    for sid in wanted:
        t0 = time.time()
        with ape.networks.parse_network_choice(a.network, provider_settings=settings,
                                               disconnect_after=True) as provider:
            if provider.name != "foundry":
                raise SystemExit(f"needs Anvil (ape-foundry), not {provider.name}")
            head = ape.chain.blocks.head.number
            proc = getattr(provider, "process", None)
            pid = getattr(proc, "pid", None)
            if head != 0 or pid is None or pid in pids:
                raise SystemExit(f"{sid}: not a fresh Anvil started by Ape (head {head}, pid {pid}, "
                                 f"earlier pids {pids}). Stop any Anvil on port 8545 and run again.")
            pids.append(pid)
            node = provider.make_request("anvil_nodeInfo", [])
            fork = node.get("hardFork", "")
            version = provider.make_request("web3_clientVersion", [])
            if a.hardfork and fork.lower() != a.hardfork.lower():
                raise SystemExit(f"Anvil runs hardfork {fork}, not {a.hardfork}")
            run = mg.Run(ape, a.network, a.calls)
            getattr(run, sid.lower().replace("-", "_"))()
            run_types.add(run.meta["run_type"])
            versions.add(version)
            forks.add(fork)
            for r in run.rows:
                rows.append({**{c: r.get(c, "") for c in COLUMNS},
                             "network": a.network_label, "git_commit": commit,
                             "run_date": date.today().isoformat(),
                             "run_type": "final" if r["run_type"] == "final" and not dirty else "pilot",
                             "contracts_commit": CONTRACTS_COMMIT, "measure_commit": r["git_commit"],
                             "anvil_version": version, "hardfork": fork, "machine": machine})
            log.stamp(f"{sid}: {len(run.rows)} calls | fresh Anvil pid {pid}, head 0 at start | {version} | "
                      f"hardfork {fork} | chain {ape.chain.chain_id} | measure_gas {run.meta['git_commit']} "
                      f"{run.meta['run_type']} | {time.time() - t0:.0f} s")
    final = all(r["run_type"] == "final" for r in rows)
    out = Path(a.out) if a.out else ROOT / "results" / ("raw" if final else "logs/pilot") / "T5_gas.csv"
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    if a.append and out.exists():
        if a.network_label in existing_networks(out):
            raise SystemExit(f"{out} already has rows for network {a.network_label}; not appending")
        mode = "a"
    else:
        mode = "w"
    with open(out, mode, newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        if mode == "w":
            w.writeheader()
        w.writerows(rows)
    log.stamp(f"{'appended' if mode == 'a' else 'wrote'} {len(rows)} rows ({'final' if final else 'pilot'}) "
              f"to {out.relative_to(ROOT) if ROOT in out.parents else out} | Anvil {sorted(versions)} | "
              f"hardfork {sorted(forks)} | {len(set(pids))} fresh Anvil processes")
    summary(rows, log)
    log.close()


if __name__ == "__main__":
    main()
