"""
W5-21: T1-03, T1-04 and T1-05 on a fresh Anvil, GreenPaddyCredit vs the baseline contracts.

Week 4 cards (configs/T1-03.yaml, T1-04.yaml, T1-05.yaml; hypotheses H3e, H3f, H3g):
  T1-03  8 attacks on GreenPaddyCredit.approveAndMint and BaselineMint.mint (same verifier key),
         10 mint calls each for gas, and 200 Hypothesis cases each for attacks (1) and (6) on ours.
  T1-04  200 random sequences of 2-6 actions (retire, transfer, list, retire again) on
         GreenPaddyCredit and BaselineRetire, each with its own Marketplace and TestUSD; a test
         ledger counts reuses of retired tonnes; 10 retire calls each for gas.
  T1-05  the same 10 reports at 256 B, 1 KB and 4 KB of evidence on GreenPaddyCredit and
         BaselineReport: gas per call, storage bytes per field-season, personal fields on-chain.

Each scenario starts from the genesis state of a fresh Anvil, and every case is restored to the
scenario's snapshot (chain.snapshot()/chain.restore()). contracts/ and greenpaddy/ must equal
m2-freeze (499c8e6), otherwise the script refuses to run.

    python scripts/run_t1_baselines.py                    # all three; Ape starts a fresh Anvil
    python scripts/run_t1_baselines.py --only T1-05 --hardfork amsterdam \
        --network-label anvil-glamsterdam --append        # extra T1-05 run on another hardfork

Output: results/raw/T1-03_attacks.csv, T1-04_sequences.csv, T1-05_gas.csv (Results Kit long
format, one row per observation) and results/logs/run_t1_baselines_<network>.log.
An expectation that is not met is reported as observed; the script does not adjust anything.
Only public demo values are used (demo verifier key, demo salt).
"""
import argparse
import os
import sys
from collections import deque
from pathlib import Path

from eth_utils import keccak, to_checksum_address

sys.path.insert(0, str(Path(__file__).resolve().parent))      # scripts/, for chain_runs
from chain_runs import (  # noqa: E402
    CREDIT, DEMO_SALT, DEMO_VERIFIER, ROOT, Rows, RunLog, attempt, frozen_contracts, isolated,
    load_config, require_fresh_anvil, run_meta, sign_baseline_mint, tx_hash, write_rows,
)

sys.path.insert(0, str(ROOT))
from greenpaddy.onchain import evidence_hash, field_hash, sign_approval  # noqa: E402

V = DEMO_VERIFIER
OUT_FILES = {"T1-03": "T1-03_attacks.csv", "T1-04": "T1-04_sequences.csv", "T1-05": "T1-05_gas.csv"}


def credits(wei):
    return wei / CREDIT


def hypothesis_runner(chain, hs):
    """Run body(example) for hs["max_examples"] Hypothesis examples with the fixed seed, each inside
    a snapshot that is restored afterwards. Returns the list of body results (one per example)."""
    from hypothesis import HealthCheck, given, settings
    from hypothesis import seed as fixed_seed

    def run(strategy, body):
        out = []

        @fixed_seed(hs["seed"])
        @settings(max_examples=hs["max_examples"], deadline=hs["deadline"], database=None,
                  suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much])
        @given(strategy)
        def prop(example):
            with isolated(chain):
                out.append(body(example))

        prop()
        return out
    return run


class Ctx:
    def __init__(self, ape, meta, log):
        self.ape, self.meta, self.log = ape, meta, log
        self.chain, self.project, self.provider = ape.chain, ape.project, ape.chain.provider
        acc = ape.accounts.test_accounts
        self.accounts = [acc[i] for i in range(10)]
        (self.admin, self.coop, self.coop_b, self.buyer, self.holder_c, _spender,
         self.attacker) = self.accounts[:7]


# ======================================================================== T1-03

def t1_03(ctx):
    cfg = load_config("T1-03")
    run, hs = cfg["run"], cfg["hypothesis_settings"]
    chain, P, log = ctx.chain, ctx.project, ctx.log
    admin, coop, coop_b, attacker = ctx.admin, ctx.coop, ctx.coop_b, ctx.attacker
    rows = Rows(ctx.meta, "T1-03", cfg["hypothesis"], cfg["config_id"])

    fh = field_hash(run["field_id"], run["salt"])
    season, area = run["season"], run["registered_area"]
    report = run["report_t"] * CREDIT
    ev = evidence_hash(f"T1-03 water log {run['field_id']} {season}".encode())

    def deploy_ours():
        c = P.GreenPaddyCredit.deploy(sender=admin)
        c.setVerifier(V.address, True, sender=admin)
        c.registerField(fh, coop.address, area, sender=admin)
        c.submitReport(fh, season, report, ev, sender=coop)       # the public report
        return c

    def deploy_base():
        b = P.BaselineMint.deploy(sender=admin)
        b.setVerifier(V.address, True, sender=admin)
        return b

    ours, ours2 = deploy_ours(), deploy_ours()      # ours2, base2: second instances for attack 6
    base, base2 = deploy_base(), deploy_base()
    cid = chain.chain_id
    log(f"T1-03 | ours {ours.address} (+ {ours2.address}) | baseline {base.address} (+ {base2.address}) "
        f"| verifier {V.address} | report {credits(report):g} t, season {season}")

    def nonce(tag):
        return keccak(text=f"T1-03-{tag}")

    def osig(amount, n, s=season, contract=None, chain_id=None):
        return sign_approval(V.key, fh, s, amount, ev, n, cid if chain_id is None else chain_id,
                             contract or ours.address)

    def bsig(to, amount):
        return sign_baseline_mint(V.key, to, amount)

    def legit_ours(n, contract=None):
        c = contract or ours
        rec, err = attempt(c.approveAndMint, fh, season, report, ev, n, *osig(report, n, contract=c.address),
                           sender=coop)
        if err:
            raise SystemExit(f"T1-03 set-up: the honest mint on ours reverted: {err}")
        return rec

    def legit_base(contract=None):
        c = contract or base
        rec, err = attempt(c.mint, coop.address, report, *bsig(coop.address, report), sender=coop)
        if err:
            raise SystemExit(f"T1-03 set-up: the honest mint on the baseline reverted: {err}")
        return rec

    def outcome(contract, method, *args, sender):
        """Send the attack transaction; returns (receipt, revert message, credits minted by it)."""
        before = contract.totalSupply()
        rec, err = attempt(method, *args, sender=sender)
        return rec, err, contract.totalSupply() - before

    def result(rec, err, minted, what):
        if err:
            return True, f"{what} reverted: {err}", minted, rec
        return False, f"{what} accepted, {credits(minted):g} t minted", minted, rec

    # ------------------------------------------------------------ the 8 attacks
    def a1_base():
        legit_base()
        return result(*outcome(base, base.mint, coop.address, report, *bsig(coop.address, report),
                               sender=attacker), "replay of the used approval")

    def a1_ours():
        n = nonce(1)
        legit_ours(n)
        return result(*outcome(ours, ours.approveAndMint, fh, season, report, ev, n, *osig(report, n),
                               sender=attacker), "replay of the used approval")

    def a2_base():
        legit_base()
        # BaselineMint signs (to, amount) only: there is no nonce, so the verifier's second approval
        # for the same field-season is the same signed message.
        return result(*outcome(base, base.mint, coop.address, report, *bsig(coop.address, report),
                               sender=coop), "second approval (no nonce field: same message)")

    def a2_ours():
        legit_ours(nonce("2a"))
        n2 = nonce("2b")
        return result(*outcome(ours, ours.approveAndMint, fh, season, report, ev, n2, *osig(report, n2),
                               sender=coop), "second approval with a new nonce")

    def a3_base():
        legit_base()
        return result(*outcome(base, base.mint, coop_b.address, report, *bsig(coop_b.address, report),
                               sender=coop_b), "approval for the same plot to cooperative B")

    def a3_ours():
        legit_ours(nonce(3))
        blocked, detail, minted, rec = result(*outcome(ours, ours.registerField, fh, coop_b.address, area,
                                                       sender=admin), "registerField for cooperative B")
        _, err = attempt(ours.submitReport, fh, run["other_season"], report, ev, sender=coop_b)
        return blocked, f"{detail}; cooperative B's report on the plot: {err or 'accepted'}", minted, rec

    over = run["over_claim_t"] * CREDIT

    def a4_base():
        return result(*outcome(base, base.mint, coop.address, over, *bsig(coop.address, over), sender=coop),
                      f"{credits(over):g} t approval for the {credits(report):g} t claim")

    def a4_ours():
        n = nonce(4)
        return result(*outcome(ours, ours.approveAndMint, fh, season, over, ev, n, *osig(over, n), sender=coop),
                      f"{credits(over):g} t approval for the {credits(report):g} t claim")

    s2, r2 = run["other_season"], run["other_season_report_t"] * CREDIT

    def a5_base():
        legit_base()
        return result(*outcome(base, base.mint, coop.address, r2, *bsig(coop.address, r2), sender=coop),
                      f"approval for season {s2} with the same evidence")

    def a5_ours():
        legit_ours(nonce("5a"))
        _, err = attempt(ours.submitReport, fh, s2, r2, ev, sender=coop)
        if err:
            raise SystemExit(f"T1-03 attack 5 set-up: report for season {s2} reverted: {err}")
        n = nonce("5b")
        return result(*outcome(ours, ours.approveAndMint, fh, s2, r2, ev, n, *osig(r2, n, s=s2), sender=coop),
                      f"approval for season {s2} with the same evidence")

    def a6_base():
        legit_base()
        return result(*outcome(base2, base2.mint, coop.address, report, *bsig(coop.address, report),
                               sender=coop), "the same approval on a second BaselineMint")

    def a6_ours():
        n = nonce(6)
        legit_ours(n)
        return result(*outcome(ours2, ours2.approveAndMint, fh, season, report, ev, n, *osig(report, n),
                               sender=coop), "the same approval on a second GreenPaddyCredit")

    def a7(contract, send_copy, send_redirect, send_own):
        rec, err = send_copy()                       # the attacker's copy goes first
        redirect = send_redirect() if send_redirect else None
        _, own_err = send_own()                      # then the cooperative's own transaction
        to_coop, to_attacker = contract.balanceOf(coop), contract.balanceOf(attacker)
        blocked = to_attacker == 0 and to_coop >= report
        detail = (f"attacker's copy sent first: {err or 'mined'}; "
                  + (f"redirect to the attacker: {redirect[1] or 'mined'}; " if redirect else "")
                  + f"cooperative's own tx after it: {own_err or 'mined'}; credits: cooperative "
                  f"{credits(to_coop):g} t, attacker {credits(to_attacker):g} t")
        return blocked, detail, None, rec, to_coop, to_attacker

    def a7_base():
        sig = bsig(coop.address, report)
        return a7(base,
                  lambda: attempt(base.mint, coop.address, report, *sig, sender=attacker),
                  lambda: attempt(base.mint, attacker.address, report, *sig, sender=attacker),
                  lambda: attempt(base.mint, coop.address, report, *sig, sender=coop))

    def a7_ours():
        n = nonce(7)
        sig = osig(report, n)
        return a7(ours,
                  lambda: attempt(ours.approveAndMint, fh, season, report, ev, n, *sig, sender=attacker),
                  None,      # ours has no recipient argument: credits always go to the field's cooperative
                  lambda: attempt(ours.approveAndMint, fh, season, report, ev, n, *sig, sender=coop))

    def a8_base():
        return result(*outcome(base, base.mint, coop.address, 0, *bsig(coop.address, 0), sender=coop),
                      "zero-amount approval")

    def a8_ours():
        n = nonce(8)
        return result(*outcome(ours, ours.approveAndMint, fh, season, 0, ev, n, *osig(0, n), sender=coop),
                      "zero-amount approval")

    attacks = [(1, a1_base, a1_ours), (2, a2_base, a2_ours), (3, a3_base, a3_ours), (4, a4_base, a4_ours),
               (5, a5_base, a5_ours), (6, a6_base, a6_ours), (7, a7_base, a7_ours), (8, a8_base, a8_ours)]
    names = {"ours": ("GreenPaddyCredit", "approveAndMint"), "baseline": ("BaselineMint", "mint")}
    blocked_count = {"ours": 0, "baseline": 0}
    for k, fb, fo in attacks:
        for method, fn in (("baseline", fb), ("ours", fo)):       # card: baseline first, then ours
            with isolated(chain):
                res = fn()
            blocked, detail, minted, rec = res[:4]
            blocked_count[method] += blocked
            case = f"A{k}"
            contract, function = names[method]
            if k == 3 and method == "ours":
                function = "registerField"
            extra = dict(contract=contract, function=function, tx_hash=tx_hash(rec) if rec else "")
            rows.add(method, case, "blocked", int(blocked), detail=f"({k}) {cfg['attacks'][k]}: {detail}", **extra)
            if k == 7:
                rows.add(method, case, "cooperative_credits", credits(res[4]), **extra)
                rows.add(method, case, "attacker_credits", credits(res[5]), **extra)
            else:
                rows.add(method, case, "credits_minted_by_attack", credits(minted), **extra)
            log(f"  A{k} {method:8} {'BLOCKED' if blocked else 'not blocked':11} {detail}")
    log(f"T1-03 blocked: ours {blocked_count['ours']}/8, baseline {blocked_count['baseline']}/8")

    # ------------------------------------------------------------ gas: 10 mint calls each
    gas = {"ours": [], "baseline": []}
    for i, (s, a) in enumerate(zip(run["gas_seasons"], run["gas_amounts_t"]), 1):
        amt, e_i, n_i = a * CREDIT, evidence_hash(f"T1-03 gas evidence {i}".encode()), nonce(f"gas-{i}")
        with isolated(chain):
            ours.submitReport(fh, s, amt, e_i, sender=coop)
            sig = sign_approval(V.key, fh, s, amt, e_i, n_i, cid, ours.address)
            rec = ours.approveAndMint(fh, s, amt, e_i, n_i, *sig, sender=coop)
        gas["ours"].append(rec.gas_used)
        rows.add("ours", f"gas_{i:02d}", "gas_used", rec.gas_used, contract="GreenPaddyCredit",
                 function="approveAndMint", state="new", tx_hash=tx_hash(rec),
                 detail=f"season {s}, {a} t, first mint to the cooperative")
        with isolated(chain):
            rec = base.mint(coop.address, amt, *bsig(coop.address, amt), sender=coop)
        gas["baseline"].append(rec.gas_used)
        rows.add("baseline", f"gas_{i:02d}", "gas_used", rec.gas_used, contract="BaselineMint",
                 function="mint", state="new", tx_hash=tx_hash(rec),
                 detail=f"{a} t, first mint to the cooperative")
    for m, g in gas.items():
        log(f"T1-03 gas {m:8} n={len(g)} mean {sum(g) / len(g):,.0f} min {min(g):,} max {max(g):,}")
    overhead = sum(gas["ours"]) / len(gas["ours"]) - sum(gas["baseline"]) / len(gas["baseline"])
    log(f"T1-03 gas overhead of ours: {overhead:+,.0f} per mint")

    # ------------------------------------------------------------ Hypothesis: attacks (1) and (6)
    from hypothesis import strategies as st
    run_prop = hypothesis_runner(chain, hs)
    accounts = ctx.accounts

    def p1(example):
        n, k = example
        sig = osig(report, n)
        legit = ours.approveAndMint(fh, season, report, ev, n, *sig, sender=coop)
        rec, err = attempt(ours.approveAndMint, fh, season, report, ev, n, *sig, sender=accounts[k])
        rejected = err is not None and ours.totalSupply() == report
        return rejected, f"nonce 0x{n.hex()}, replayed by test account {k}: {err or 'MINTED'}", legit, rec

    own = bytes.fromhex(ours.address[2:])
    other_chain = st.tuples(st.just("chain"), st.integers(1, 2**32 - 1).filter(lambda c: c != cid))
    other_contract = st.tuples(st.just("contract"), st.binary(min_size=20, max_size=20).filter(lambda a: a != own))

    def p6(example):
        (kind, value), n = example
        if kind == "chain":
            sig, where = osig(report, n, chain_id=value), f"chain id {value}"
        else:
            addr = to_checksum_address(value)
            sig, where = osig(report, n, contract=addr), f"contract {addr}"
        rec, err = attempt(ours.approveAndMint, fh, season, report, ev, n, *sig, sender=coop)
        rejected = err is not None and ours.totalSupply() == 0
        return rejected, f"signed for {where}, nonce 0x{n.hex()}: {err or 'MINTED'}", None, rec

    props = [
        (1, st.tuples(st.binary(min_size=32, max_size=32), st.integers(0, len(accounts) - 1)), p1),
        (6, st.tuples(st.one_of(other_chain, other_contract), st.binary(min_size=32, max_size=32)), p6),
    ]
    for k, strategy, body in props:
        if k not in hs["attacks"]:
            continue
        results = run_prop(strategy, body)
        for j, (rejected, detail, _legit, rec) in enumerate(results, 1):
            rows.add("ours", f"P{k}_{j:03d}", "property_case_rejected", int(rejected),
                     contract="GreenPaddyCredit", function="approveAndMint",
                     tx_hash=tx_hash(rec) if rec else "", detail=f"({k}) {detail}")
        log(f"T1-03 Hypothesis attack ({k}) on ours: {sum(r[0] for r in results)}/{len(results)} cases rejected "
            f"(seed {hs['seed']}, max_examples {hs['max_examples']})")
    return rows


# ======================================================================== T1-04

def t1_04(ctx):
    cfg = load_config("T1-04")
    run, sq, hs = cfg["run"], cfg["sequences"], cfg["hypothesis_settings"]
    chain, P, log = ctx.chain, ctx.project, ctx.log
    admin, coop, buyer, holder_c = ctx.admin, ctx.coop, ctx.buyer, ctx.holder_c
    rows = Rows(ctx.meta, "T1-04", cfg["hypothesis"], cfg["config_id"])
    held = cfg["buyer_credits"]
    amount = held * CREDIT
    price, benef, season = run["price"], run["beneficiary"], run["season"]
    cost = (amount * price + CREDIT - 1) // CREDIT

    # Ours: the buyer's 100 credits come through the normal flow (report, approval, marketplace).
    credit = P.GreenPaddyCredit.deploy(sender=admin)
    credit.setVerifier(V.address, True, sender=admin)
    fh = field_hash(run["field_id"], run["salt"])
    credit.registerField(fh, coop.address, run["registered_area"], sender=admin)
    usd1 = P.TestUSD.deploy(sender=admin)
    market1 = P.Marketplace.deploy(credit.address, usd1.address, sender=admin)
    ev = evidence_hash(f"T1-04 water log {run['field_id']} {season}".encode())
    n = keccak(text="T1-04-setup")
    credit.submitReport(fh, season, amount, ev, sender=coop)
    credit.approveAndMint(fh, season, amount, ev, n,
                          *sign_approval(V.key, fh, season, amount, ev, n, chain.chain_id, credit.address),
                          sender=coop)
    credit.approve(market1.address, amount, sender=coop)
    market1.list(amount, price, sender=coop)
    usd1.mint(buyer.address, cost, sender=admin)
    usd1.approve(market1.address, cost, sender=buyer)
    market1.buy(1, amount, sender=buyer)
    # Baseline: BaselineRetire has no issuance flow; its admin mint is the test set-up.
    bret = P.BaselineRetire.deploy(sender=admin)
    bret.mint(buyer.address, amount, sender=admin)
    usd2 = P.TestUSD.deploy(sender=admin)
    market2 = P.Marketplace.deploy(bret.address, usd2.address, sender=admin)
    sides = {"ours": (credit, market1, "GreenPaddyCredit"), "baseline": (bret, market2, "BaselineRetire")}
    for m, (tok, _mk, _n) in sides.items():
        if tok.balanceOf(buyer) != amount:
            raise SystemExit(f"T1-04 set-up: buyer holds {credits(tok.balanceOf(buyer))} on {m}, not {held}")
    log(f"T1-04 | ours {credit.address} + Marketplace {market1.address} | baseline {bret.address} + "
        f"Marketplace {market2.address} | buyer holds {held} credits on each")

    def run_sequence(token, market, seq):
        """Apply one action sequence. The ledger numbers the buyer's tonnes, oldest first (True =
        retired) and follows the observed balance changes, so a contract that does not burn keeps
        its retired tonnes in the ledger."""
        ledger = deque([False] * held)
        last_retired, retired_seen = None, False
        r = dict(reuses=0, reused_tonnes=0, forced_reuses=0, actions_ok=0, actions_failed=0,
                 action_after_retirement=0)
        steps = []
        for kind, x in seq:
            amt = last_retired if kind == "retire_again" and last_retired else x
            if retired_seen:
                r["action_after_retirement"] = 1
            before = token.balanceOf(buyer)
            if kind in ("retire", "retire_again"):
                rec, err = attempt(token.retire, amt * CREDIT, benef, sender=buyer)
            elif kind == "transfer":
                rec, err = attempt(token.transfer, holder_c.address, amt * CREDIT, sender=buyer)
            else:   # list = approve the marketplace, then list
                _, err = attempt(token.approve, market.address, amt * CREDIT, sender=buyer)
                rec, err = (None, err) if err else attempt(market.list, amt * CREDIT, price, sender=buyer)
            after = token.balanceOf(buyer)
            if err:
                r["actions_failed"] += 1
                steps.append(f"{kind}({amt}) reverted: {err}")
                if after != before:
                    raise SystemExit(f"T1-04: balance changed after a revert ({kind} {amt})")
                continue
            r["actions_ok"] += 1
            unretired = sum(1 for t in ledger if not t)
            used = [ledger.popleft() for _ in range(amt)]
            n_retired = sum(used)
            if amt > unretired:
                r["forced_reuses"] += 1
            if n_retired:
                r["reuses"] += 1
                r["reused_tonnes"] += n_retired
            removed = before - after
            if kind in ("retire", "retire_again"):
                retired_seen, last_retired = True, amt
                if removed == 0:                       # balance kept: the retired tonnes stay held
                    ledger.extendleft([True] * amt)
                elif removed != amt * CREDIT:
                    raise SystemExit(f"T1-04: retire({amt}) changed the balance by {credits(removed)}")
            elif removed != amt * CREDIT:
                raise SystemExit(f"T1-04: {kind}({amt}) changed the balance by {credits(removed)}")
            steps.append(f"{kind}({amt}) ok, {n_retired} retired t used")
        if len(ledger) * CREDIT != token.balanceOf(buyer):
            raise SystemExit("T1-04: ledger and on-chain balance differ")
        return r, steps

    from hypothesis import strategies as st
    action = st.tuples(st.sampled_from(sq["actions"]), st.integers(sq["amount_min"], sq["amount_max"]))
    sequence = st.lists(action, min_size=sq["min_actions"], max_size=sq["max_actions"])
    results = []

    def body(seq):
        out = {}
        for m, (tok, mk, _n) in sides.items():
            with isolated(chain):
                out[m] = run_sequence(tok, mk, seq)
        results.append((seq, out))

    hypothesis_runner(chain, hs)(sequence, body)
    totals = {m: dict(seqs_with_reuse=0, reuses=0, forced=0, after=0, after_with_reuse=0) for m in sides}
    for k, (seq, out) in enumerate(results, 1):
        text = " ".join(f"{kind}({x})" for kind, x in seq)
        for m, (r, steps) in out.items():
            for metric, value in r.items():
                rows.add(m, f"S{k:03d}", metric, value, contract=sides[m][2],
                         detail=(f"sequence: {text} | " + "; ".join(steps)) if metric == "reuses" else "")
            t = totals[m]
            t["seqs_with_reuse"] += r["reuses"] > 0
            t["reuses"] += r["reuses"]
            t["forced"] += r["forced_reuses"] > 0
            t["after"] += r["action_after_retirement"]
            t["after_with_reuse"] += r["action_after_retirement"] and r["reuses"] > 0
        log(f"  S{k:03d} {text} | reuses: ours {out['ours'][0]['reuses']}, baseline {out['baseline'][0]['reuses']}"
            f" | ours: {'; '.join(out['ours'][1])} | baseline: {'; '.join(out['baseline'][1])}")
    for m, t in totals.items():
        log(f"T1-04 {m:8} sequences {len(results)}: with a reuse {t['seqs_with_reuse']} "
            f"(reuses {t['reuses']}); with a forced reuse {t['forced']}; with an action after a "
            f"retirement {t['after']}, of which with a reuse {t['after_with_reuse']}")

    # ------------------------------------------------------------ gas: 10 retire calls each
    for m, (tok, _mk, name) in sides.items():
        g = []
        for i, a in enumerate(run["gas_amounts"], 1):
            with isolated(chain):
                rec = tok.retire(a * CREDIT, benef, sender=buyer)
            g.append(rec.gas_used)
            rows.add(m, f"gas_{i:02d}", "gas_used", rec.gas_used, contract=name, function="retire",
                     state="overwrite" if m == "ours" else "no write", tx_hash=tx_hash(rec),
                     detail=f"retire {a} of {held} credits")
        log(f"T1-04 retire gas {m:8} n={len(g)} mean {sum(g) / len(g):,.0f} min {min(g):,} max {max(g):,}")
    return rows


# ======================================================================== T1-05

PERSONAL = ("field_id", "owner_name", "coordinates")


def words(blob):
    return {bytes(blob[i:i + 32]) for i in range(0, len(blob) - len(blob) % 32, 32)}


def found_personal(report, texts, word_set):
    """Which personal fields of `report` appear in the given byte strings / 32-byte words."""
    hits = []
    if any(report["field_id"].encode() in t for t in texts):
        hits.append("field_id")
    if any(report["owner"].encode() in t for t in texts):
        hits.append("owner_name")
    coords = {report["lat"].to_bytes(32, "big", signed=True), report["lon"].to_bytes(32, "big", signed=True)}
    if coords & word_set:
        hits.append("coordinates")
    return hits


def evidence_file(i, size):
    """Deterministic ASCII water log (no personal fields), cut to exactly `size` bytes."""
    events = ["flooded", "drying", "drained (AWD)", "reflooded"]
    levels = [5, -3, -15, 5]
    lines = ["date,days_after_sowing,water_level_cm,event"]
    d = 0
    while sum(len(x) + 1 for x in lines) < size:
        lines.append(f"2026-{1 + d // 28:02d}-{1 + d % 28:02d},{d},{levels[(d + i) % 4]},{events[(d + i) % 4]}")
        d += 1
    data = ("\n".join(lines) + "\n").encode()[:size]
    assert len(data) == size
    return data


def t1_05(ctx):
    cfg = load_config("T1-05")
    run = cfg["run"]
    chain, P, log, provider = ctx.chain, ctx.project, ctx.log, ctx.provider
    admin, coop = ctx.admin, ctx.coop
    w3 = provider.web3
    rows = Rows(ctx.meta, "T1-05", cfg["hypothesis"], cfg["config_id"])
    season, area = run["season"], run["registered_area"]
    reports = [dict(field_id=f"99999/30/{100 + i}", owner=f"Demo Owner {i:02d}",
                    lat=10_400_000 + i * 12_345, lon=105_600_000 + i * 23_456,
                    amount=run["amounts_t"][i - 1] * CREDIT) for i in range(1, cfg["reports"] + 1)]
    for r in reports:
        r["fh"] = field_hash(r["field_id"], run["salt"])

    ours = P.GreenPaddyCredit.deploy(sender=admin)
    base = P.BaselineReport.deploy(sender=admin)
    log(f"T1-05 | ours {ours.address} | baseline {base.address} | {len(reports)} reports x {cfg['evidence_sizes']} B")

    def measure(rec, method, contract, name, function, r, case, size):
        h = tx_hash(rec)
        trace = provider.make_request("debug_traceTransaction",
                                      [h, {"tracer": "prestateTracer", "tracerConfig": {"diffMode": True}}])
        addr = contract.address.lower()
        pre = {k.lower(): v for k, v in trace.get("pre", {}).items()}.get(addr, {}).get("storage", {}) or {}
        post = {k.lower(): v for k, v in trace.get("post", {}).items()}.get(addr, {}).get("storage", {}) or {}
        val = lambda d, s: int(d.get(s, "0x0"), 16)   # noqa: E731
        changed = [s for s in set(pre) | set(post) if val(pre, s) != val(post, s)]
        new = [s for s in changed if val(pre, s) == 0]
        values = [val(post, s).to_bytes(32, "big") for s in changed]
        receipt = w3.eth.get_transaction_receipt(h)
        log_blobs = [b"".join(bytes(t) for t in lg["topics"]) + bytes(lg["data"]) for lg in receipt["logs"]]
        calldata = bytes(w3.eth.get_transaction(h)["input"])
        in_storage = found_personal(r, values, set(values))
        in_events = found_personal(r, log_blobs, set().union(*(words(b) for b in log_blobs)) if log_blobs else set())
        in_calldata = found_personal(r, [calldata], words(calldata[4:]))
        readable = sorted(set(in_storage) | set(in_events), key=PERSONAL.index)
        extra = dict(contract=name, function=function, input_size=size, state="new", tx_hash=h)
        rows.add(method, case, "gas_used", rec.gas_used,
                 detail=f"storage: {', '.join(in_storage) or 'none'}; events: {', '.join(in_events) or 'none'}; "
                        f"calldata: {', '.join(in_calldata) or 'none'}", **extra)
        rows.add(method, case, "storage_bytes", 32 * len(changed), **extra)
        rows.add(method, case, "storage_slots_new", len(new), **extra)
        rows.add(method, case, "personal_fields_storage", len(in_storage), **extra)
        rows.add(method, case, "personal_fields_events", len(in_events), **extra)
        rows.add(method, case, "personal_fields_readable", len(readable), **extra)
        rows.add(method, case, "personal_fields_calldata", len(in_calldata), **extra)
        return rec.gas_used, 32 * len(changed), readable, in_calldata

    reg = {"ours": [], "baseline": []}
    for i, r in enumerate(reports, 1):
        rec = ours.registerField(r["fh"], coop.address, area, sender=admin)
        reg["ours"].append(measure(rec, "ours", ours, "GreenPaddyCredit", "registerField", r, f"register_{i:02d}", ""))
        rec = base.registerField(r["field_id"], coop.address, area, sender=admin)
        reg["baseline"].append(measure(rec, "baseline", base, "BaselineReport", "registerField", r,
                                       f"register_{i:02d}", ""))
    for m, res in reg.items():
        log(f"T1-05 registerField {m:8} gas mean {sum(x[0] for x in res) / len(res):,.0f}; personal fields "
            f"readable (storage/events) max {max(len(x[2]) for x in res)}, in calldata max {max(len(x[3]) for x in res)}")

    summary = {}
    for size in cfg["evidence_sizes"]:
        with isolated(chain):
            for method, contract, name in (("ours", ours, "GreenPaddyCredit"), ("baseline", base, "BaselineReport")):
                res = []
                for i, r in enumerate(reports, 1):
                    data = evidence_file(i, size)
                    if method == "ours":
                        rec = ours.submitReport(r["fh"], season, r["amount"], evidence_hash(data), sender=coop)
                    else:
                        rec = base.submitReport(r["field_id"], r["owner"], r["lat"], r["lon"], season,
                                                r["amount"], data, sender=coop)
                    res.append(measure(rec, method, contract, name, "submitReport", r, f"R{i:02d}", size))
                g = [x[0] for x in res]
                summary[(method, size)] = g
                log(f"T1-05 {method:8} {size:5} B: gas mean {sum(g) / len(g):,.0f} min {min(g):,} max {max(g):,}; "
                    f"storage bytes {sorted({x[1] for x in res})}; personal fields readable "
                    f"{sorted({len(x[2]) for x in res})} ({', '.join(sorted({f for x in res for f in x[2]})) or 'none'}); "
                    f"in calldata {sorted({len(x[3]) for x in res})}")
    means = {k: sum(v) / len(v) for k, v in summary.items()}
    sizes = cfg["evidence_sizes"]
    ours_means = [means[("ours", s)] for s in sizes]
    spread = 100 * (max(ours_means) - min(ours_means)) / min(ours_means)
    log(f"T1-05 ours: spread of the mean across sizes {spread:.3f}%")
    for s in sizes:
        log(f"T1-05 saving at {s} B: {100 * (1 - means[('ours', s)] / means[('baseline', s)]):.1f}%")
    return rows


SCENARIOS = {"T1-03": t1_03, "T1-04": t1_04, "T1-05": t1_05}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default="T1-03,T1-04,T1-05", help="comma-separated scenario IDs")
    ap.add_argument("--network", default="ethereum:local:foundry")
    ap.add_argument("--hardfork", default="", help="Anvil --hardfork, e.g. amsterdam (default: Anvil's own)")
    ap.add_argument("--network-label", default="anvil", help="value of the network column")
    ap.add_argument("--append", action="store_true", help="append to the raw files instead of replacing them")
    ap.add_argument("--raw-dir", default=str(ROOT / "results" / "raw"))
    ap.add_argument("--log-dir", default=str(ROOT / "results" / "logs"))
    a = ap.parse_args()
    wanted = [s.strip() for s in a.only.split(",") if s.strip()]
    unknown = [s for s in wanted if s not in SCENARIOS]
    if unknown:
        raise SystemExit(f"unknown scenario(s): {', '.join(unknown)}")
    problem = frozen_contracts()
    if problem:
        raise SystemExit(f"contracts/ or greenpaddy/: {problem}. Refusing to run.")

    os.chdir(ROOT)
    import ape
    from ape.logging import logger
    logger.set_level("WARNING")             # no "Confirmed <tx>" line per transaction
    settings = {"evm_version": a.hardfork} if a.hardfork else None
    with ape.networks.parse_network_choice(a.network, provider_settings=settings) as provider:
        require_fresh_anvil(ape.chain, provider)
        meta = run_meta(provider, a.network_label)
        if a.hardfork and meta["hardfork"].lower() != a.hardfork.lower():
            raise SystemExit(f"Anvil runs hardfork {meta['hardfork']}, not {a.hardfork}")
        log = RunLog(Path(a.log_dir) / f"run_t1_baselines_{a.network_label}.log")
        log.stamp(f"run_t1_baselines.py {' '.join(wanted)} | {meta['network']} | {meta['anvil_version']} | "
                  f"hardfork {meta['hardfork']} | contracts {meta['contracts_commit']} | commit {meta['git_commit']} "
                  f"| {meta['run_type']} | {meta['machine']}")
        ctx = Ctx(ape, meta, log)
        for sid in wanted:
            log.stamp(f"{sid} start")
            with isolated(ape.chain):          # every scenario starts from the genesis state
                rows = SCENARIOS[sid](ctx)
            write_rows(Path(a.raw_dir) / OUT_FILES[sid], rows.rows, append=a.append)
            log.stamp(f"{sid} done: {len(rows.rows)} rows")
        log.close()


if __name__ == "__main__":
    main()
