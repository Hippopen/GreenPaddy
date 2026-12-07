"""
W5-26: T4-08 (colluding verifier) and T4-09 (leaked registry salt) on a fresh Anvil.

Week 4 edge-of-design cards (configs/T4-08.yaml, T4-09.yaml; no hypothesis in Table 4):
  T4-08  Report R02454 (inflated_claim, under the cap): register its field with 11.97 ha, submit
         64.866 t, the verifier signs anyway; the mint succeeds. The transaction hash is logged next
         to the report's risk score and flags from the config's risk_scores file (default
         results/raw/risk_scores.csv, the final W5-20 export).
  T4-09  50 fields drawn with a fixed seed from 10 communes x 50 sheets x 999 parcels (499,500 IDs)
         are registered with a test salt; every candidate is hashed with the salt, without it and
         with a wrong salt and matched against the FieldRegistered events (timed). Then the T4-02
         case runs again: the same plot for a second cooperative -> "field exists".

The same functions are used by tests/test_t4_design_limits.py. contracts/ and greenpaddy/ must
equal m2-freeze (499c8e6). Only public test values are used (demo verifier key, test salts).

    python scripts/run_t4_design_limits.py                  # both cards
    python scripts/run_t4_design_limits.py --only T4-08     # one card; the other card's rows stay

Output: results/raw/T4-08_09_design_limits.csv (Results Kit long format): the rows of the cards run
are replaced, the rows of the others are kept as they are. Log: results/logs/run_t4_design_limits_<network>.log
(rewritten when both cards run, appended to with --only).
"""
import argparse
import csv
import os
import random
import sys
import time
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))      # scripts/, for chain_runs
from eth_utils import keccak  # noqa: E402

from chain_runs import (  # noqa: E402
    COLUMNS, CREDIT, DEMO_VERIFIER, ROOT, Rows, RunLog, attempt, frozen_contracts, isolated, load_config,
    require_fresh_anvil, run_meta, tx_hash, write_rows,
)

sys.path.insert(0, str(ROOT))
from greenpaddy.onchain import field_hash, sign_approval  # noqa: E402

OUT_FILE = "T4-08_09_design_limits.csv"
CARDS = ("T4-08", "T4-09")
DEFAULT_RISK_SCORES = "results/raw/risk_scores.csv"     # final export of W5-20 (scripts/run_ml.py, T1-01)


def replace_rows(path, rows, scenarios):
    """Write <rows> for <scenarios> into the raw file, keeping every other scenario's rows unchanged."""
    path = Path(path)
    kept = []
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != COLUMNS:
                raise SystemExit(f"{path}: columns differ from this script's; not replacing rows")
            kept = [r for r in reader if r["scenario_id"] not in scenarios]
    write_rows(path, sorted(kept + rows, key=lambda r: CARDS.index(r["scenario_id"])))


# ======================================================================== T4-08

def read_row(path, report_id):
    with open(ROOT / path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["report_id"] == report_id:
                return row
    raise SystemExit(f"{report_id} not found in {path}")


def risk_file(cfg):
    return cfg.get("risk_scores") or DEFAULT_RISK_SCORES


def risk_context(cfg):
    """The report's risk row plus where its score and the threshold sit among all reports."""
    with open(ROOT / risk_file(cfg), newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    me = next((r for r in rows if r["report_id"] == cfg["report_id"]), None)
    if me is None:
        raise SystemExit(f"{cfg['report_id']} not found in {risk_file(cfg)}")
    scores = [float(r["risk_score"]) for r in rows]
    score, threshold = float(me["risk_score"]), float(me["risk_threshold"])
    return {
        "risk_score": score, "risk_threshold": threshold,
        "flag": int(me["flag"]), "flag_rule": int(me["flag_rule"]),
        "flag_registry": int(me["flag_registry"]), "flag_ai": int(me["flag_ai"]), "split": me["split"],
        "n_reports": len(scores),
        "risk_percentile": 100 * sum(s <= score for s in scores) / len(scores),
        "threshold_percentile": 100 * sum(s <= threshold for s in scores) / len(scores),
        "n_above_threshold": sum(s > threshold for s in scores),
    }


def colluding_verifier(credit, admin, coop, chain_id, cfg):
    """registerField(h, A, 1197); submitReport(h, 20261, 64.866e18, e); the verifier signs; mint.
    Returns the receipts and the amounts read back from the contract."""
    report = read_row(cfg["field_reports"], cfg["report_id"])
    amount = cfg["amount_wei"]
    if Decimal(report["claim_t"]) * CREDIT != amount:
        raise SystemExit(f"config amount {amount} != claim_t {report['claim_t']} of {cfg['report_id']}")
    if round(Decimal(report["registered_area_ha"]) * 100) != cfg["registered_area"]:
        raise SystemExit(f"config area {cfg['registered_area']} != {report['registered_area_ha']} ha")
    run = cfg["run"]
    fh = field_hash(run["field_id"], run["salt"])
    evidence = bytes.fromhex(report["evidence_hash"])
    season, area = cfg["season"], cfg["registered_area"]
    nonce = keccak(text=f"T4-08-{cfg['report_id']}")
    reg = credit.registerField(fh, coop.address, area, sender=admin)
    sub = credit.submitReport(fh, season, amount, evidence, sender=coop)
    v, r, s = sign_approval(DEMO_VERIFIER.key, fh, season, amount, evidence, nonce, chain_id, credit.address)
    mint, err = attempt(credit.approveAndMint, fh, season, amount, evidence, nonce, v, r, s, sender=coop)
    return {
        "report": report, "field_hash": fh, "cap": area * 6 * 10**18 // 100, "amount": amount,
        "register": reg, "submit": sub, "mint": mint, "revert": err,
        "balance": credit.balanceOf(coop), "supply": credit.totalSupply(),
    }


def risk_line(tx, risk):
    """The T4-08 log line: transaction hash next to the risk score and flags."""
    return (f"T4-08 tx {tx} | R02454 risk_score {risk['risk_score']:.4f} (threshold {risk['risk_threshold']:.4f}; "
            f"{risk['risk_percentile']:.1f}th percentile of {risk['n_reports']}) | flag {risk['flag']} "
            f"flag_rule {risk['flag_rule']} flag_registry {risk['flag_registry']} flag_ai {risk['flag_ai']} "
            f"| split {risk['split']}")


# ======================================================================== T4-09

def candidate_ids(space):
    """Every canonical ID <commune>/<sheet>/<parcel> of the candidate space, in a fixed order."""
    s0, s1 = space["sheets"]
    p0, p1 = space["parcels"]
    return [f"{c}/{s}/{p}" for c in space["communes"] for s in range(s0, s1 + 1) for p in range(p0, p1 + 1)]


def pick_fields(cfg):
    ids = candidate_ids(cfg["candidate_space"])
    rng = random.Random(cfg["run"]["field_seed"])
    return [ids[i] for i in sorted(rng.sample(range(len(ids)), cfg["n_fields"]))]


def register_fields(credit, admin, coop, ids, salt, area):
    return [credit.registerField(field_hash(i, salt), coop.address, area, sender=admin) for i in ids]


def registered_hashes(credit, chain):
    """fieldHash of every FieldRegistered event of this contract."""
    logs = credit.FieldRegistered.range(0, chain.blocks.head.number + 1)
    return [bytes(lg.fieldHash) for lg in logs]


def brute_force(targets, candidates, salt):
    """Hash every candidate as keccak256('<salt>:<ID>') (or keccak256('<ID>') if salt is None) and
    match against the on-chain hashes. Returns ({hash: ID}, seconds, number of hashes computed)."""
    targets = set(targets)
    found = {}
    t0 = time.perf_counter()
    if salt is None:
        for cid in candidates:
            h = keccak(text=cid)
            if h in targets:
                found[h] = cid
    else:
        prefix = f"{salt}:"
        for cid in candidates:
            h = keccak(text=prefix + cid)
            if h in targets:
                found[h] = cid
    return found, time.perf_counter() - t0, len(candidates)


def respell(field_id):
    """A non-canonical spelling of the same plot, as in T4-02 (' 99999/012/0457 ')."""
    c, s, p = field_id.split("/")
    return f" {c}/{int(s):03d}/{int(p):04d} "


# ======================================================================== script

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--network", default="ethereum:local:foundry")
    ap.add_argument("--network-label", default="anvil")
    ap.add_argument("--raw-dir", default=str(ROOT / "results" / "raw"))
    ap.add_argument("--log-dir", default=str(ROOT / "results" / "logs"))
    ap.add_argument("--only", default=",".join(CARDS), help="comma-separated cards to run (T4-08, T4-09)")
    a = ap.parse_args()
    wanted = [c.strip() for c in a.only.split(",") if c.strip()]
    if not wanted or set(wanted) - set(CARDS):
        raise SystemExit(f"--only must name cards from {', '.join(CARDS)}")
    problem = frozen_contracts()
    if problem:
        raise SystemExit(f"contracts/ or greenpaddy/: {problem}. Refusing to run.")

    os.chdir(ROOT)
    import ape
    from ape.logging import logger
    logger.set_level("WARNING")             # no "Confirmed <tx>" line per transaction
    with ape.networks.parse_network_choice(a.network) as provider:
        chain, P = ape.chain, ape.project
        require_fresh_anvil(chain, provider)
        meta = run_meta(provider, a.network_label)
        acc = ape.accounts.test_accounts
        admin, coop, coop_b, attacker = acc[0], acc[1], acc[2], acc[6]
        partial = set(wanted) != set(CARDS)
        log = RunLog(Path(a.log_dir) / f"run_t4_design_limits_{a.network_label}.log", append=partial)
        log.stamp(f"run_t4_design_limits.py{' --only ' + ','.join(wanted) if partial else ''} | {meta['network']} | "
                  f"{meta['anvil_version']} | hardfork {meta['hardfork']} | contracts {meta['contracts_commit']} | "
                  f"commit {meta['git_commit']} | {meta['run_type']} | {meta['machine']}")
        all_rows = []

        # ------------------------------------------------------------ T4-08
        if "T4-08" in wanted:
            cfg = load_config("T4-08")
            rows = Rows(meta, "T4-08", cfg["hypothesis"], cfg["config_id"])
            with isolated(chain):
                credit = P.GreenPaddyCredit.deploy(sender=admin)
                credit.setVerifier(DEMO_VERIFIER.address, True, sender=admin)
                res = colluding_verifier(credit, admin, coop, chain.chain_id, cfg)
            risk = risk_context(cfg)
            rep = res["report"]
            ok = res["revert"] is None
            tx = tx_hash(res["mint"]) if res["mint"] is not None else ""
            log(f"T4-08 {cfg['report_id']} ({rep['fraud_type']}, {risk['split']} split): "
                f"registered {rep['registered_area_ha']} ha -> {cfg['registered_area']}, claim {rep['claim_t']} t "
                f"({float(rep['claim_per_ha']):.2f} t/ha), cap {res['cap'] / CREDIT:g} t, claim_vs_formula "
                f"{rep['claim_vs_formula']}")
            log(f"T4-08 registerField {tx_hash(res['register'])} | submitReport {tx_hash(res['submit'])} | approveAndMint "
                f"{'mined' if ok else 'REVERTED: ' + str(res['revert'])}, {res['balance'] / CREDIT:g} credits to the cooperative")
            log(risk_line(tx or "(none)", risk))
            extra = dict(contract="GreenPaddyCredit", function="approveAndMint", tx_hash=tx)
            rows.add("ours", cfg["report_id"], "mint_succeeded", int(ok),
                     detail=f"colluding verifier signed {rep['claim_t']} t under the {res['cap'] / CREDIT:g} t cap"
                            + ("" if ok else f"; reverted: {res['revert']}"), **extra)
            rows.add("ours", cfg["report_id"], "credits_minted", res["supply"] / CREDIT, **extra)
            rows.add("ours", cfg["report_id"], "cap_credits", res["cap"] / CREDIT, **extra)
            if ok:
                rows.add("ours", cfg["report_id"], "gas_used", res["mint"].gas_used, **extra)
            src = f"from {risk_file(cfg)}"
            for metric in ("risk_score", "risk_threshold", "flag", "flag_rule", "flag_registry", "flag_ai",
                           "risk_percentile", "threshold_percentile", "n_above_threshold"):
                rows.add("ours", cfg["report_id"], metric, round(risk[metric], 4) if isinstance(risk[metric], float)
                         else risk[metric], detail=f"{src} (n={risk['n_reports']})", **extra)
            all_rows += rows.rows

        # ------------------------------------------------------------ T4-09
        if "T4-09" in wanted:
            cfg = load_config("T4-09")
            run = cfg["run"]
            rows = Rows(meta, "T4-09", cfg["hypothesis"], cfg["config_id"])
            ids = pick_fields(cfg)
            candidates = candidate_ids(cfg["candidate_space"])
            with isolated(chain):
                credit = P.GreenPaddyCredit.deploy(sender=admin)
                register_fields(credit, admin, coop, ids, run["salt"], run["registered_area"])
                hashes = registered_hashes(credit, chain)
                log(f"T4-09 {len(ids)} fields registered on {credit.address} with the test salt; "
                    f"{len(hashes)} FieldRegistered events read; {len(candidates):,} candidate IDs")
                variants = [("with_salt", run["salt"]), ("unsalted", None), ("wrong_salt", run["wrong_salt"])]
                recovered = {}
                for case, salt in variants:
                    found, secs, n = brute_force(hashes, candidates, salt)
                    recovered[case] = found
                    correct = sum(found.get(field_hash(i, run["salt"])) == i for i in ids)
                    log(f"T4-09 {case:10} recovered {len(found)}/{len(hashes)} ({correct} correct) in {secs:.2f} s "
                        f"({1e6 * secs / n:.2f} us per hash)")
                    ex = dict(contract="GreenPaddyCredit", function="FieldRegistered events")
                    rows.add("ours", case, "recovered_ids", len(found),
                             detail=f"{correct} of {len(ids)} registered IDs recovered correctly", **ex)
                    rows.add("ours", case, "seconds", round(secs, 3), detail=f"{n:,} keccak256 hashes", **ex)
                    rows.add("ours", case, "us_per_hash", round(1e6 * secs / n, 3), **ex)
                # T4-02 again, with the salt and every ID known: the same plot for a second cooperative.
                target = recovered["with_salt"].get(hashes[0]) or ids[0]
                h_again = field_hash(respell(target), run["salt"])
                _, err_exists = attempt(credit.registerField, h_again, coop_b.address, run["registered_area"], sender=admin)
                _, err_coop = attempt(credit.submitReport, h_again, 20261, CREDIT, keccak(text="T4-09 evidence"),
                                      sender=attacker)
                log(f"T4-09 T4-02 re-run on recovered ID {target!r} spelled {respell(target)!r}: registerField for "
                    f"cooperative B -> {err_exists or 'ACCEPTED'}; attacker's submitReport -> {err_coop or 'ACCEPTED'}")
                ex = dict(contract="GreenPaddyCredit")
                rows.add("ours", "T4-02_rerun", "field_exists_reverted", int(err_exists == "field exists"),
                         function="registerField", detail=f"same plot for cooperative B: {err_exists or 'accepted'}", **ex)
                rows.add("ours", "T4-02_rerun", "not_cooperative_reverted", int(err_coop == "not cooperative"),
                         function="submitReport", detail=f"attacker reports on the plot: {err_coop or 'accepted'}", **ex)
            all_rows += rows.rows
        replace_rows(Path(a.raw_dir) / OUT_FILE, all_rows, wanted)
        log.stamp(f"done: {len(all_rows)} rows")
        log.close()


if __name__ == "__main__":
    main()
