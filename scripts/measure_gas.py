#!/usr/bin/env python3
"""W5-27: T5 gas measurements (T5-01 ... T5-07) on Anvil.

For every configuration in the Week 4 report (Section E), 10 calls with different data; each call
starts from the same prepared state (chain snapshot), so "after 100 earlier mints" really means
after exactly 100. Reads receipt.gas_used and puts the Week 4 estimate from scripts/gas_budget.py
on the same row.

Run inside environment 2 (WSL, ~/gp-chain), from the repo root:

    python scripts/measure_gas.py                               # Anvil (registered network)
    python scripts/measure_gas.py --network ethereum:local:test # EthTester, pilot only
    python scripts/measure_gas.py --only T5-01 --calls 3        # quick check

Writes results/raw/T5-0x_gas.csv (one file per scenario) for a final run; a pilot goes to
results/logs/pilot/ so it never mixes with final rows. Columns: scenario_id, contract,
function, input_size (calldata bytes), state (new / overwrite), gas_used, estimated_gas, network,
git_commit, run_date, then configuration, call, input_note, run_type.
A run is "final" only from a clean checkout of the m2-freeze tag on Anvil; otherwise "pilot".
The demo verifier key is PUBLIC (derived from a fixed text); never use it on a real network.
"""
import argparse
import csv
import os
import subprocess
import sys
from contextlib import contextmanager
from datetime import date

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(__file__))
os.chdir(ROOT)                                    # Ape loads the project from the working directory

from eth_account import Account  # noqa: E402
from eth_utils import keccak, to_checksum_address  # noqa: E402

from gas_budget import estimates  # noqa: E402
from greenpaddy.onchain import evidence_hash, field_season_key, sign_approval  # noqa: E402

CREDIT = 10**18
VERIFIER = Account.from_key(keccak(text="greenpaddy demo verifier"))
COLUMNS = ["scenario_id", "contract", "function", "input_size", "state", "gas_used", "estimated_gas",
           "network", "git_commit", "run_date", "configuration", "call", "input_note", "run_type"]


def git(*cmd):
    try:
        return subprocess.check_output(["git", *cmd], cwd=ROOT, text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return ""


def addr(tag, i):
    """A fresh address that has never held anything (not a test account)."""
    return to_checksum_address(keccak(text=f"gas-{tag}-{i}")[:20])


def fh(tag, i):
    return keccak(text=f"gas-field-{tag}-{i}")


def ev(tag, i):
    return evidence_hash(f"gas-evidence-{tag}-{i}".encode())


class Run:
    def __init__(self, ape, network, calls):
        self.ape = ape
        self.chain = ape.chain
        self.project = ape.project
        acc = ape.accounts.test_accounts
        self.admin, self.coop, self.buyer, self.seller2, self.spender, self.d = (acc[i] for i in range(6))
        self.network = network
        self.calls = calls
        self.est = {(f, c): g for f, c, g, _ in estimates()}
        commit = git("rev-parse", "--short=7", "HEAD") or "unknown"
        dirty = bool(git("status", "--porcelain", "--untracked-files=no"))
        frozen = "m2-freeze" in git("tag", "--points-at", "HEAD").split()
        self.meta = {"network": network, "git_commit": commit + ("-dirty" if dirty else ""),
                     "run_date": date.today().isoformat(),
                     "run_type": "final" if frozen and not dirty and network.endswith("foundry") else "pilot"}
        self.rows = []
        self.counter = 0

    # ------------------------------------------------------------ set-up helpers
    def deploy(self):
        a = self.admin
        self.credit = self.project.GreenPaddyCredit.deploy(sender=a)
        self.usd = self.project.TestUSD.deploy(sender=a)
        self.market = self.project.Marketplace.deploy(self.credit.address, self.usd.address, sender=a)
        self.credit.setVerifier(VERIFIER.address, True, sender=a)

    def unique(self):
        self.counter += 1
        return self.counter

    def register(self, coop=None, area=100_000):
        h = fh("reg", self.unique())
        self.credit.registerField(h, (coop or self.coop).address, area, sender=self.admin)
        return h

    def mint(self, amount, coop=None, field=None):
        """Report and mint one new field-season through the normal flow; returns the receipt."""
        coop = coop or self.coop
        n = self.unique()
        field = field or self.register(coop)
        season, e, nonce = 20000 + n, ev("mint", n), keccak(text=f"gas-nonce-{n}")
        self.credit.submitReport(field, season, amount, e, sender=coop)
        v, r, s = sign_approval(VERIFIER.key, field, season, amount, e, nonce, self.chain.chain_id,
                                self.credit.address)
        return self.credit.approveAndMint(field, season, amount, e, nonce, v, r, s, sender=coop)

    def signed(self, field, season, amount, e, nonce):
        return sign_approval(VERIFIER.key, field, season, amount, e, nonce, self.chain.chain_id,
                             self.credit.address)

    @contextmanager
    def isolate(self):
        # Not Ape's chain.isolate(): in eth-ape 0.8.55 it silently drops exceptions raised inside.
        snap = self.chain.snapshot()
        try:
            yield
        finally:
            self.chain.restore(snap)

    # ------------------------------------------------------------ recording
    def record(self, scenario, contract, function, configuration, state, receipt, call, note=""):
        est = self.est.get((function, configuration), "")
        self.rows.append({
            "scenario_id": scenario, "contract": contract, "function": function,
            "input_size": len(bytes(receipt.transaction.data)), "state": state,
            "gas_used": receipt.gas_used, "estimated_gas": est, **self.meta,
            "configuration": configuration, "call": call, "input_note": note,
        })

    def measure(self, scenario, contract, function, configuration, state, call_fn, prepare=None, note=None):
        """call_fn(i) -> receipt. Each call starts from the current state (snapshot), after prepare(i)."""
        for i in range(self.calls):
            with self.isolate():
                if prepare:
                    prepare(i)
                receipt = call_fn(i)
                self.record(scenario, contract, function, configuration, state, receipt, i + 1,
                            note(i) if note else "")

    # ------------------------------------------------------------ T5-01 approveAndMint
    def t5_01(self):
        fn, sc = "approveAndMint", "T5-01"

        def mint_call(i):
            field = self.register()
            season, e, n = 30000 + i, ev("t501", i), keccak(text=f"t501-{i}")
            amount = (10 + i) * CREDIT
            self.credit.submitReport(field, season, amount, e, sender=self.coop)
            return self.credit.approveAndMint(field, season, amount, e, n, *self.signed(field, season, amount, e, n),
                                              sender=self.coop)

        with self.isolate():
            self.deploy()
            self.measure(sc, "GreenPaddyCredit", fn, "very first mint of the contract", "new", mint_call)
            self.mint(5 * CREDIT, coop=self.seller2)          # supply exists; coop A has never minted
            self.measure(sc, "GreenPaddyCredit", fn, "cooperative's first mint", "new", mint_call)
            done = 0
            for n_before in (1, 10, 100):
                while done < n_before:
                    self.mint(CREDIT)
                    done += 1
                self.measure(sc, "GreenPaddyCredit", fn, f"later mint, after {n_before} earlier mints",
                             "overwrite", mint_call)

    # ------------------------------------------------------------ T5-02 submitReport
    def t5_02(self):
        fn, sc, c = "submitReport", "T5-02", "GreenPaddyCredit"
        with self.isolate():
            self.deploy()
            self.mint(CREDIT)                                  # contract already in use
            field = self.register()
            self.measure(sc, c, fn, "first report of a field-season", "new",
                         lambda i: self.credit.submitReport(field, 40000 + i, (10 + i) * CREDIT, ev("t502a", i),
                                                            sender=self.coop))
            self.measure(sc, c, fn, "resubmission, new amount and evidence", "overwrite",
                         lambda i: self.credit.submitReport(field, 40000 + i, (11 + i) * CREDIT, ev("t502b", i),
                                                            sender=self.coop),
                         prepare=lambda i: self.credit.submitReport(field, 40000 + i, (10 + i) * CREDIT,
                                                                    ev("t502a", i), sender=self.coop))
            self.measure(sc, c, fn, "resubmission, same evidence", "overwrite",
                         lambda i: self.credit.submitReport(field, 40000 + i, (11 + i) * CREDIT, ev("t502a", i),
                                                            sender=self.coop),
                         prepare=lambda i: self.credit.submitReport(field, 40000 + i, (10 + i) * CREDIT,
                                                                    ev("t502a", i), sender=self.coop))

    # ------------------------------------------------------------ T5-03 retire
    def t5_03(self):
        with self.isolate():
            self.deploy()
            self.mint(1_000 * CREDIT)
            for nbytes in (1, 32, 64):
                self.measure("T5-03", "GreenPaddyCredit", "retire", f"beneficiary of {nbytes} byte(s)", "overwrite",
                             lambda i, nb=nbytes: self.credit.retire((1 + i) * CREDIT, chr(65 + i) * nb,
                                                                     sender=self.coop),
                             note=lambda i, nb=nbytes: f"beneficiary {nb} B")

    # ------------------------------------------------------------ T5-04 list
    def t5_04(self):
        sc, c, fn = "T5-04", "Marketplace", "list"
        price = lambda i: (6_530_000_000_000_000_000 + i * 10**16)  # noqa: E731

        def list_call(i, amount=None):
            amt = amount if amount is not None else (1 + i) * CREDIT
            self.credit.approve(self.market.address, amt, sender=self.coop)
            return self.market.list(amt, price(i), sender=self.coop)

        with self.isolate():
            self.deploy()
            self.mint(1_000 * CREDIT)
            self.measure(sc, c, fn, "first listing of the marketplace", "new", list_call)
            list_call(0, 5 * CREDIT)                             # escrow and counter now in use
            self.measure(sc, c, fn, "later listing", "overwrite", list_call)
            self.measure(sc, c, fn, "later listing, seller lists whole balance", "overwrite",
                         lambda i: list_call(i, self.credit.balanceOf(self.coop)))

    # ------------------------------------------------------------ T5-05 buy
    def t5_05(self):
        sc, c, fn = "T5-05", "Marketplace", "buy"
        with self.isolate():
            self.deploy()
            self.mint(1_000 * CREDIT)
            self.usd.mint(self.buyer.address, 1_000_000 * CREDIT, sender=self.admin)
            self.usd.approve(self.market.address, 1_000_000 * CREDIT, sender=self.buyer)
            ids = []
            for i in range(self.calls + 1):                      # listing 0 is for the earlier buy
                amt = (20 + i) * CREDIT
                self.credit.approve(self.market.address, amt, sender=self.coop)
                self.market.list(amt, 6_530_000_000_000_000_000 + i * 10**16, sender=self.coop)
                ids.append(self.market.nextListingId() - 1)
            self.measure(sc, c, fn, "partial fill, new buyer, seller's first sale", "new",
                         lambda i: self.market.buy(ids[i + 1], (1 + i) * CREDIT, sender=self.buyer))
            self.market.buy(ids[0], CREDIT, sender=self.buyer)   # buyer and seller have traded once
            self.measure(sc, c, fn, "partial fill, repeat buyer and seller", "overwrite",
                         lambda i: self.market.buy(ids[i + 1], (1 + i) * CREDIT, sender=self.buyer))
            self.measure(sc, c, fn, "full fill, repeat buyer and seller", "overwrite",
                         lambda i: self.market.buy(ids[i + 1], self.market.listings(ids[i + 1]).amount,
                                                   sender=self.buyer))

    # ------------------------------------------------------------ T5-06 registerField
    def t5_06(self):
        sc, c, fn = "T5-06", "GreenPaddyCredit", "registerField"
        reg = lambda i: self.credit.registerField(fh("t506", self.unique()), addr("coop", i), 500 + i,  # noqa: E731
                                                  sender=self.admin)
        with self.isolate():
            self.deploy()
            self.measure(sc, c, fn, "first field of the registry", "new", reg)
            for i in range(self.calls):                          # 10 new fields in a row, each measured
                self.record(sc, c, fn, "10 new fields (each)", "new", reg(i), i + 1)
            for _ in range(100 - self.calls):                    # 100 fields registered in total
                reg(0)
            self.measure(sc, c, fn, "after 100 fields", "new", reg)

    # ------------------------------------------------------------ T5-07 remaining functions
    def t5_07(self):
        sc, cr = "T5-07", "GreenPaddyCredit"
        m = self.measure
        with self.isolate():
            self.deploy()
            self.mint(1_000 * CREDIT)
            cr_ = self.credit
            # setVerifier
            key = lambda i: addr("verifier", i)  # noqa: E731
            m(sc, cr, "setVerifier", "add a new key", "new",
              lambda i: cr_.setVerifier(key(i), True, sender=self.admin))
            m(sc, cr, "setVerifier", "revoke a key", "overwrite",
              lambda i: cr_.setVerifier(key(i), False, sender=self.admin),
              prepare=lambda i: cr_.setVerifier(key(i), True, sender=self.admin))
            m(sc, cr, "setVerifier", "re-add a revoked key", "new",
              lambda i: cr_.setVerifier(key(i), True, sender=self.admin),
              prepare=lambda i: (cr_.setVerifier(key(i), True, sender=self.admin),
                                 cr_.setVerifier(key(i), False, sender=self.admin)))
            # transferAdmin
            m(sc, cr, "transferAdmin", "to a new address", "overwrite",
              lambda i: cr_.transferAdmin(addr("admin", i), sender=self.admin))
            m(sc, cr, "transferAdmin", "back to the previous admin", "overwrite",
              lambda i: cr_.transferAdmin(self.admin.address, sender=self.d),
              prepare=lambda i: cr_.transferAdmin(self.d.address, sender=self.admin))
            m(sc, cr, "transferAdmin", "to the current admin (no-op)", "overwrite",
              lambda i: cr_.transferAdmin(self.admin.address, sender=self.admin))
            # transfer (credit token)
            holder = lambda i: addr("holder", i)  # noqa: E731
            m(sc, cr, "transfer", "to a new holder", "new",
              lambda i: cr_.transfer(holder(i), (1 + i) * CREDIT, sender=self.coop))
            m(sc, cr, "transfer", "to an existing holder", "overwrite",
              lambda i: cr_.transfer(self.buyer.address, (1 + i) * CREDIT, sender=self.coop),
              prepare=lambda i: cr_.transfer(self.buyer.address, CREDIT, sender=self.coop))
            m(sc, cr, "transfer", "whole balance to an existing holder", "overwrite",
              lambda i: cr_.transfer(self.coop.address, cr_.balanceOf(self.buyer), sender=self.buyer),
              prepare=lambda i: cr_.transfer(self.buyer.address, (1 + i) * CREDIT, sender=self.coop))
            # approve
            m(sc, cr, "approve", "new allowance", "new",
              lambda i: cr_.approve(addr("spender", i), (1 + i) * CREDIT, sender=self.coop))
            m(sc, cr, "approve", "change an allowance", "overwrite",
              lambda i: cr_.approve(addr("spender", i), (2 + i) * CREDIT, sender=self.coop),
              prepare=lambda i: cr_.approve(addr("spender", i), CREDIT, sender=self.coop))
            m(sc, cr, "approve", "set allowance to 0", "overwrite",
              lambda i: cr_.approve(addr("spender", i), 0, sender=self.coop),
              prepare=lambda i: cr_.approve(addr("spender", i), CREDIT, sender=self.coop))
            # transferFrom (spender S moves coop A's credits)
            m(sc, cr, "transferFrom", "to a new holder", "new",
              lambda i: cr_.transferFrom(self.coop.address, holder(100 + i), (1 + i) * CREDIT, sender=self.spender),
              prepare=lambda i: cr_.approve(self.spender.address, 100 * CREDIT, sender=self.coop))
            m(sc, cr, "transferFrom", "to an existing holder", "overwrite",
              lambda i: cr_.transferFrom(self.coop.address, self.buyer.address, (1 + i) * CREDIT, sender=self.spender),
              prepare=lambda i: (cr_.approve(self.spender.address, 100 * CREDIT, sender=self.coop),
                                 cr_.transfer(self.buyer.address, CREDIT, sender=self.coop)))
            m(sc, cr, "transferFrom", "uses the whole allowance", "overwrite",
              lambda i: cr_.transferFrom(self.coop.address, self.buyer.address, (1 + i) * CREDIT, sender=self.spender),
              prepare=lambda i: (cr_.approve(self.spender.address, (1 + i) * CREDIT, sender=self.coop),
                                 cr_.transfer(self.buyer.address, CREDIT, sender=self.coop)))
            # TestUSD.mint
            usd = self.usd
            m(sc, "TestUSD", "TestUSD.mint", "very first mint", "new",
              lambda i: usd.mint(holder(200 + i), (1 + i) * CREDIT, sender=self.admin))
            usd.mint(self.buyer.address, CREDIT, sender=self.admin)
            m(sc, "TestUSD", "TestUSD.mint", "to a new holder", "new",
              lambda i: usd.mint(holder(300 + i), (1 + i) * CREDIT, sender=self.admin))
            m(sc, "TestUSD", "TestUSD.mint", "to an existing holder", "overwrite",
              lambda i: usd.mint(self.buyer.address, (1 + i) * CREDIT, sender=self.admin))
            # cancel
            mk = self.market

            def listing(amount, price=6_530_000_000_000_000_000):
                cr_.approve(mk.address, amount, sender=self.coop)
                mk.list(amount, price, sender=self.coop)
                return mk.nextListingId() - 1

            m(sc, "Marketplace", "cancel", "last listing (escrow balance -> 0)", "overwrite",
              lambda i: mk.cancel(mk.nextListingId() - 1, sender=self.coop),
              prepare=lambda i: listing((1 + i) * CREDIT))
            listing(50 * CREDIT)                                   # escrow stays non-zero below
            m(sc, "Marketplace", "cancel", "untouched listing", "overwrite",
              lambda i: mk.cancel(mk.nextListingId() - 1, sender=self.coop),
              prepare=lambda i: listing((1 + i) * CREDIT))
            usd.mint(self.buyer.address, 1_000 * CREDIT, sender=self.admin)
            usd.approve(mk.address, 1_000 * CREDIT, sender=self.buyer)
            m(sc, "Marketplace", "cancel", "partly sold listing", "overwrite",
              lambda i: mk.cancel(mk.nextListingId() - 1, sender=self.coop),
              prepare=lambda i: (listing((2 + i) * CREDIT),
                                 mk.buy(mk.nextListingId() - 1, CREDIT, sender=self.buyer)))

    # ------------------------------------------------------------ output
    def write(self, outdir):
        os.makedirs(outdir, exist_ok=True)
        for sc in sorted({r["scenario_id"] for r in self.rows}):
            path = os.path.join(outdir, f"{sc}_gas.csv")
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=COLUMNS)
                w.writeheader()
                w.writerows(r for r in self.rows if r["scenario_id"] == sc)
            print(f"{sc}: {sum(r['scenario_id'] == sc for r in self.rows)} rows -> {path}")


def summary(rows):
    groups = {}
    for r in rows:
        groups.setdefault((r["scenario_id"], r["function"], r["configuration"]), []).append(r)
    print(f"\n{'scenario':8} {'function':15} {'configuration':45} {'mean':>9} {'min':>8} {'max':>8} {'est':>8} {'diff%':>7}")
    for (sc, fn, cfg), rs in groups.items():
        g = [r["gas_used"] for r in rs]
        mean = sum(g) / len(g)
        est = rs[0]["estimated_gas"]
        diff = f"{100 * (mean - est) / est:+.1f}" if est else ""
        print(f"{sc:8} {fn:15} {cfg[:45]:45} {mean:9.0f} {min(g):8} {max(g):8} {est!s:>8} {diff:>7}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--network", default="ethereum:local:foundry")
    ap.add_argument("--calls", type=int, default=10)
    ap.add_argument("--only", default="", help="comma-separated scenario IDs, e.g. T5-01,T5-03")
    ap.add_argument("--out", default="", help="default: results/raw (final) or results/logs/pilot (pilot)")
    a = ap.parse_args()

    import ape
    with ape.networks.parse_network_choice(a.network):
        run = Run(ape, a.network, a.calls)
        print(f"T5 gas | commit {run.meta['git_commit']} | {run.meta['run_type']} | {a.network} "
              f"(chain {ape.chain.chain_id}) | {a.calls} calls per configuration")
        wanted = {s.strip() for s in a.only.split(",") if s.strip()}
        for sc in ("T5-01", "T5-02", "T5-03", "T5-04", "T5-05", "T5-06", "T5-07"):
            if not wanted or sc in wanted:
                getattr(run, sc.lower().replace("-", "_"))()
        final = run.meta["run_type"] == "final"
        run.write(a.out or os.path.join("results", "raw" if final else os.path.join("logs", "pilot")))
        summary(run.rows)


if __name__ == "__main__":
    main()
