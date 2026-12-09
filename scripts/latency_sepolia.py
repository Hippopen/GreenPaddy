"""
W5-28: T5-L transaction latency on Sepolia (Week 4 card T5-L, reduced plan: 10 tx per function per window).

Run from the repo root in environment 2 (Ape). The script reads .env itself (python-dotenv) and
never overrides a variable that is already set:

    python scripts/latency_sepolia.py --window W1              # Sepolia: shows the plan, asks once
    python scripts/latency_sepolia.py --window W1 --dry-run    # rehearsal on the Anvil at 127.0.0.1:8545
    python scripts/latency_sepolia.py --window W1 --check      # Sepolia, read-only: fields and seasons, sends nothing

Per window, measured one at a time, on the contracts in deployments.json:
    10 x GreenPaddyCredit.submitReport    1 t each, on the coop's registered demo fields (the fields
                                          of configs/demo_fields.yaml whose fieldCooperative is the coop),
                                          each with a new season code (no report, not credited) and
                                          new evidence (SHA-256 of a text naming the window and season)
    10 x GreenPaddyCredit.approveAndMint  1 t each, the verifier's approval signed with
                                          greenpaddy/onchain.py sign_approval, sent by the coop
    10 x Marketplace.buy                  1 t each, by the buyer, from one listing of 10 t by the coop
    10 x GreenPaddyCredit.retire          1 t each, by the buyer, beneficiary "T5-L"
Setup, not measured: the coop approves the marketplace and lists the 10 t (6.53 TestUSD/t); the
buyer approves the TestUSD for the 10 buys. Setup transactions go to results/logs/T5-L_setup_<network>.csv.

Every transaction (setup too): priority fee 1.5 gwei, max fee 2 x base fee + 1.5 gwei. Latency is
the time from sending the signed transaction (eth_sendRawTransaction) to the moment its receipt is
seen; the receipt is polled every 1 s (so the resolution is about 1 s), for at most 10 min. The
receipt is the one confirmation; then the script waits for one more block before the next transaction.

No event logs are read (public RPCs prune old logs: "pruned history unavailable"). Fields and free
seasons come from view calls: fieldCooperative, registeredArea, reportedAmount and credited; the
listing ID comes from the list transaction's own receipt.
RPC lag (load-balanced public RPC): a failed gas estimate (nothing sent) is retried twice, 15 s apart.
The script keeps each account's nonce itself after the first read.

Output: one row per measured transaction, appended to results/raw/T5-L_latency.csv (Sepolia) or
results/logs/T5-L_latency_anvil.csv (--dry-run; git-ignored, never a result):
    scenario_id, function, window, tx_hash, latency_s, included_within_3min, block, gas_used,
    effective_gas_price, network, rpc, contracts_commit, git_commit, run_date, status
rpc is the RPC host only (no path or key); contracts_commit is the deployment's git_commit in
deployments.json; run_date is the UTC time the transaction was sent; status is success, reverted,
timeout (no receipt within 10 min) or not_sent. The first transaction that does not succeed is
logged and the run stops. Running the same window again measures a new set (new season codes and
evidence); the rows already written stay as they are.

Environment (.env):
    COOP_ALIAS, BUYER_ALIAS  Ape accounts of the cooperative and the buyer (`ape accounts import <alias>`).
                             --dry-run ignores them and uses the Anvil test accounts at
                             COOPERATIVE_ADDRESS and BUYER_ADDRESS (set those to Anvil accounts for
                             the rehearsal, as for deploy/register/mint on Anvil)
    VERIFIER_KEY             the verifier's private key, only to sign the approvals in memory;
                             never printed, logged or written
    GREENPADDY_SALT          to compute the demo fields' hashes (as register_fields.py); never printed
    SEPOLIA_RPC_URL          used as WEB3_PROVIDER_URI unless that is set (Ape picks a public RPC otherwise)
Nothing is sent unless: no tracked file is modified; deployments.json matches the chain; the
verifier is trusted; the coop has a registered demo field; the buyer holds the TestUSD for 10 buys;
both accounts hold the ETH for the window at the maximum fee. On Sepolia each Ape account then asks
for its passphrase once (Ape autosign, switched off when the script ends).
"""
import argparse
import csv
import hashlib
import importlib.util
import os
import secrets
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))                     # for the greenpaddy package

import click  # noqa: E402
from ape import accounts, chain, project  # noqa: E402
from eth_utils import keccak  # noqa: E402
from web3.exceptions import TransactionNotFound  # noqa: E402

from greenpaddy.deployments import entry, git_commit, network_key, required_address  # noqa: E402
from greenpaddy.onchain import (  # noqa: E402
    evidence_hash, field_hash, field_season_key, registry_salt, season_code, sign_approval,
)


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


flow = _load("gp_sepolia_flow", ROOT / "scripts" / "sepolia_flow.py")   # accounts, verifier key, price rule
register = _load("gp_register_fields_t5l", ROOT / "scripts" / "register_fields.py")   # demo field list

SCENARIO = "T5-L"
WINDOWS = ("W1", "W2")
N_PER_FUNCTION = 10
CREDIT = flow.CREDIT                              # 1 t = 10**18
AMOUNT = 1 * CREDIT                               # every measured transaction moves 1 t
PRICE = flow.PRICE                                # 6.53 TestUSD per t, as in the W5-23 flow
BENEFICIARY = "T5-L"
FIRST_YEAR = 2027                                 # season codes from 2027 on (the demo flow used 2026 early)
PRIORITY_FEE = 1_500_000_000                      # 1.5 gwei
POLL_S = 1.0
RECEIPT_TIMEOUT_S = 600
INCLUDED_LIMIT_S = 180
RETRIES = 2
RETRY_DELAY_S = 15
# Upper bounds per call for the ETH check (Sepolia receipts of W5-23 were 245,596 / 586,613 /
# 127,759 / 479,661 / 272,898 / 35,953 gas).
GAS_BOUND = {"submitReport": 260_000, "approveAndMint": 620_000, "approve": 140_000, "list": 500_000,
             "buy": 290_000, "retire": 60_000}
LISTED_TOPIC = keccak(text="Listed(uint256,address,uint256,uint256)")

RAW_DIR = ROOT / "results" / "raw"
LOG_DIR = ROOT / "results" / "logs"
COLUMNS = ("scenario_id", "function", "window", "tx_hash", "latency_s", "included_within_3min", "block",
           "gas_used", "effective_gas_price", "network", "rpc", "contracts_commit", "git_commit",
           "run_date", "status")
SETUP_COLUMNS = ("function", "window", "tx_hash", "block", "gas_used", "effective_gas_price", "status",
                 "network", "git_commit", "run_date")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rpc_host(provider) -> str:
    """Host (and port) of the RPC only: never its path or query, which may hold an API key."""
    try:
        parsed = urlparse(str(provider.uri))
    except Exception:
        return "unknown"
    return parsed.hostname + (f":{parsed.port}" if parsed.port else "") if parsed.hostname else "unknown"


def append_csv(path: Path, columns: tuple, row: dict):
    new = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        if new:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in columns})


def registered_fields(credit, coop: str) -> list[tuple[str, bytes, int]]:
    """(field ID, fieldHash, on-chain area) of the demo fields of configs/demo_fields.yaml that are
    registered to the coop, in the file's order. View calls only (fieldCooperative, registeredArea):
    no event logs, so it works on an RPC that has pruned the deployment's history."""
    try:
        salt = registry_salt()
    except RuntimeError as error:                 # GREENPADDY_SALT missing; the message has no salt
        raise SystemExit(str(error)) from None
    out = []
    for fid, _ in register.read_fields():
        fh = field_hash(fid, salt)
        if credit.fieldCooperative(fh) == coop:
            area = int(credit.registeredArea(fh))
            if area > 0:
                out.append((fid, fh, area))
    return out


def pick_account(alias_var: str, address_var: str, dry_run: bool):
    """Sepolia: the Ape account named by <alias_var>. --dry-run: the Anvil test account at
    <address_var> (aliases are ignored there: they name the Sepolia wallets)."""
    if dry_run:
        address = required_address(address_var)
        for acct in accounts.test_accounts:
            if acct.address == address:
                return acct
        raise SystemExit(f"--dry-run: {address_var} ({address}) is not one of Anvil's test accounts")
    alias = os.environ.get(alias_var, "").strip()
    if not alias:
        raise SystemExit(f"set {alias_var} to an Ape account (ape accounts import <alias>)")
    return accounts.load(alias)


def free_field_seasons(credit, fields: list[bytes], n: int) -> list[tuple[bytes, int, bytes]]:
    """n (fieldHash, season, key) never reported nor credited, from 2027 early on, fields in turn."""
    out = []
    for year in range(FIRST_YEAR, FIRST_YEAR + 500):
        for part in ("early", "mid", "late"):
            season = season_code(year, part)
            for fh in fields:
                key = field_season_key(fh, season)
                if credit.credited(key) or credit.reportedAmount(key) > 0:
                    continue
                out.append((fh, season, key))
                if len(out) == n:
                    return out
    raise SystemExit("no free field-season keys left")


class Sender:
    """Sends one transaction at a time, measures it, and waits for one more block."""

    def __init__(self, net: str, window: str, commit: str, contracts_commit: str, latency_path: Path,
                 setup_path: Path):
        self.local = net == "local"
        self.network = "anvil" if self.local else net
        self.window, self.commit, self.contracts_commit = window, commit, contracts_commit
        self.latency_path, self.setup_path = latency_path, setup_path
        self.provider = chain.provider
        self.w3 = self.provider.web3
        self.rpc = rpc_host(self.provider)
        self.retries = 0 if self.local else RETRIES
        self.nonces: dict[str, int] = {}
        self.rows: list[dict] = []
        self.spent: dict[str, int] = {}

    def _prepare(self, label: str, method, args: tuple, sender):
        """The prepared (gas-estimated) transaction; a failed estimate sends nothing and is retried."""
        if sender.address not in self.nonces:
            self.nonces[sender.address] = self.w3.eth.get_transaction_count(sender.address, "pending")
        for attempt in range(self.retries + 1):
            try:
                base = int(self.w3.eth.get_block("latest")["baseFeePerGas"])
                return method.as_transaction(*args, sender=sender, nonce=self.nonces[sender.address],
                                             max_priority_fee=PRIORITY_FEE, max_fee=2 * base + PRIORITY_FEE)
            except Exception as error:
                if attempt < self.retries:
                    print(f"    {label}: gas estimate failed ({type(error).__name__}); retrying in "
                          f"{RETRY_DELAY_S} s, nothing was sent")
                    time.sleep(RETRY_DELAY_S)
                    continue
                return None

    def _wait_next_block(self, block: int):
        if self.local:                            # Anvil mines on demand
            chain.mine(1)
            return
        while self.w3.eth.block_number < block + 1:
            time.sleep(POLL_S)

    def send(self, label: str, method, *args, sender, measured: bool) -> dict:
        txn = self._prepare(label, method, args, sender)
        sent_at = utc_now()
        if txn is None:
            return self._stop(label, measured, {"status": "not_sent", "run_date": sent_at},
                              "the gas estimate failed 3 times; nothing was sent")
        signed = sender.sign_transaction(txn)
        if signed is None:
            return self._stop(label, measured, {"status": "not_sent", "run_date": sent_at}, "not signed")
        raw = signed.serialize_transaction()
        sent_at = utc_now()
        t0 = time.perf_counter()
        try:
            tx_hash = self.w3.eth.send_raw_transaction(raw)
        except Exception as error:
            return self._stop(label, measured, {"status": "not_sent", "run_date": sent_at},
                              f"the RPC refused the transaction ({type(error).__name__})")
        self.nonces[sender.address] += 1
        receipt = None
        while True:
            try:
                receipt = self.w3.eth.get_transaction_receipt(tx_hash)
                break
            except TransactionNotFound:
                pass
            if time.perf_counter() - t0 > RECEIPT_TIMEOUT_S:
                break
            time.sleep(POLL_S)
        latency = time.perf_counter() - t0
        row = {"tx_hash": "0x" + bytes(tx_hash).hex(), "run_date": sent_at}
        if receipt is None:
            return self._stop(label, measured, {**row, "status": "timeout"},
                              f"no receipt within {RECEIPT_TIMEOUT_S} s")
        row.update({"latency_s": f"{latency:.3f}", "included_within_3min": str(latency <= INCLUDED_LIMIT_S).lower(),
                    "block": receipt["blockNumber"], "gas_used": receipt["gasUsed"],
                    "effective_gas_price": receipt["effectiveGasPrice"],
                    "status": "success" if receipt["status"] == 1 else "reverted"})
        self.spent[sender.address] = (self.spent.get(sender.address, 0)
                                      + receipt["gasUsed"] * receipt["effectiveGasPrice"])
        if row["status"] != "success":
            return self._stop(label, measured, row, "the transaction reverted")
        self._write(label, measured, row)
        what = f"latency {latency:7.3f} s" if measured else "setup          "
        print(f"    {label:<24} {what}  block {receipt['blockNumber']:<9} gas {receipt['gasUsed']:>7,}  "
              f"tx {row['tx_hash']}")
        self._wait_next_block(receipt["blockNumber"])
        return {**row, "logs": receipt["logs"]}

    def _write(self, label: str, measured: bool, row: dict):
        function = label.split(" ")[0]
        if measured:
            full = {"scenario_id": SCENARIO, "function": function, "window": self.window, "network": self.network,
                    "rpc": self.rpc, "contracts_commit": self.contracts_commit, "git_commit": self.commit, **row}
            append_csv(self.latency_path, COLUMNS, full)
            self.rows.append(full)
        else:
            append_csv(self.setup_path, SETUP_COLUMNS, {"function": function, "window": self.window,
                                                        "network": self.network, "git_commit": self.commit, **row})

    def _stop(self, label: str, measured: bool, row: dict, why: str):
        self._write(label, measured, row)
        raise SystemExit(f"Stopped at {label}: {why}. Logged with status {row['status']}; "
                         f"the rows before it are kept. Run the window again for a new set.")


def run(window: str, dry_run: bool, count: int = N_PER_FUNCTION, ask: bool = True, check: bool = False):
    """One window of T5-L on the connected network (Anvil only with dry_run, Sepolia only without).
    check: run every check, show the plan (fields, areas, seasons) and stop; nothing is signed or sent."""
    if window not in WINDOWS:
        raise SystemExit(f"--window must be one of {', '.join(WINDOWS)}")
    commit = git_commit()
    if commit.endswith("-dirty"):
        raise SystemExit("tracked files are modified: commit or stash them first, so the log names the exact code")
    net = network_key()
    if dry_run != (net == "local"):
        raise SystemExit("--dry-run runs on Anvil (ethereum:local:foundry) and only there; without it, Sepolia")
    dep = entry(net)
    if chain.chain_id != dep["chain_id"]:
        raise SystemExit(f"connected to chain {chain.chain_id}, but the '{net}' entry of deployments.json "
                         f"is chain {dep['chain_id']}")
    w3 = chain.provider.web3
    for name in ("GreenPaddyCredit", "TestUSD", "Marketplace"):
        if not w3.eth.get_code(dep[name]):
            raise SystemExit(f"no {name} code at {dep[name]} on {net}: run scripts/deploy.py first")
    credit = project.GreenPaddyCredit.at(dep["GreenPaddyCredit"])
    market = project.Marketplace.at(dep["Marketplace"])
    usd = project.TestUSD.at(dep["TestUSD"])

    coop = pick_account("COOP_ALIAS", "COOPERATIVE_ADDRESS", dry_run)
    buyer = pick_account("BUYER_ALIAS", "BUYER_ADDRESS", dry_run)
    verifier = flow.verifier_account()

    registered = [(fid, fh, area) for fid, fh, area in registered_fields(credit, coop.address)
                  if area * credit.MAX_PER_HA() // 100 >= AMOUNT]
    fields = [fh for _, fh, _ in registered]
    pay_each = flow.cost(AMOUNT)
    base = int(w3.eth.get_block("latest")["baseFeePerGas"])
    max_fee = 2 * base + PRIORITY_FEE
    coop_gas = count * (GAS_BOUND["submitReport"] + GAS_BOUND["approveAndMint"]) + GAS_BOUND["approve"] + GAS_BOUND["list"]
    buyer_gas = GAS_BOUND["approve"] + count * (GAS_BOUND["buy"] + GAS_BOUND["retire"])

    problems = []
    if not credit.isVerifier(verifier.address):
        problems.append(f"VERIFIER_KEY's address {verifier.address} is not a verifier on GreenPaddyCredit")
    if not fields:
        problems.append(f"no demo field is registered to the coop {coop.address} (fieldCooperative of "
                        f"the fields in configs/demo_fields.yaml): run scripts/register_fields.py first")
    if usd.balanceOf(buyer) < count * pay_each:
        problems.append(f"the buyer holds less than {count * pay_each / 10**18:,.2f} TestUSD: run scripts/mint_testusd.py")
    for who, acct, gas in (("coop", coop, coop_gas), ("buyer", buyer, buyer_gas)):
        if acct.balance < gas * max_fee:
            problems.append(f"the {who} account {acct.address} holds {acct.balance / 10**18:.5f} ETH, less "
                            f"than {gas * max_fee / 10**18:.5f} ETH for this window at the maximum fee")
    if problems:
        raise SystemExit("Nothing sent:\n  - " + "\n  - ".join(problems))
    plan = free_field_seasons(credit, fields, count)

    latency_path = (LOG_DIR / "T5-L_latency_anvil.csv") if dry_run else (RAW_DIR / "T5-L_latency.csv")
    setup_path = LOG_DIR / f"T5-L_setup_{'anvil' if dry_run else net}.csv"
    s = Sender(net, window, commit, str(dep.get("git_commit", "")), latency_path, setup_path)
    earlier = 0
    if latency_path.exists():
        with open(latency_path, newline="", encoding="utf-8") as f:
            earlier = sum(1 for r in csv.DictReader(f) if r["window"] == window and r["network"] == s.network)

    print(f"T5-L window {window} on {s.network} (chain {chain.chain_id}), RPC host {s.rpc}, commit {commit}, "
          f"contracts {s.contracts_commit}")
    print(f"  coop      {coop.address}  ({coop.balance / 10**18:.5f} ETH)")
    print(f"  buyer     {buyer.address}  ({buyer.balance / 10**18:.5f} ETH, {usd.balanceOf(buyer) / 10**18:,.2f} TestUSD)")
    print(f"  verifier  {verifier.address}")
    print(f"  fields    {len(fields)} registered to the coop; seasons {plan[0][1]}..{plan[-1][1]}")
    print(f"  plan      {count} x submitReport, {count} x approveAndMint, list {count} t (setup), "
          f"{count} x buy, {count} x retire; 1 t each, tip 1.5 gwei")
    print(f"  max cost  coop {coop_gas * max_fee / 10**18:.5f} ETH, buyer {buyer_gas * max_fee / 10**18:.5f} ETH "
          f"(base fee {base / 1e9:.6f} gwei)")
    print(f"  log       {latency_path}" + (f"  (already {earlier} rows for {window})" if earlier else ""))
    if check:
        names = {fh: fid for fid, fh, _ in registered}
        for fid, _, area in registered:
            print(f"  field     {fid:<14} area {area / 100:.2f} ha (cap {area * credit.MAX_PER_HA() // 100 / CREDIT:g} t)")
        for i, (fh, season, key) in enumerate(plan, 1):
            print(f"  season {i:>2}  {names[fh]:<14} {season}  reported {credit.reportedAmount(key)}  "
                  f"credited {credit.credited(key)}")
        print("Check only: nothing was signed or sent.")
        return []

    autosigned = []
    if not dry_run:
        if ask:
            click.confirm(f"Send {4 * count + 3} transactions on {net} ({4 * count} measured)?", abort=True)
        from ape_accounts import KeyfileAccount
        for acct in (coop, buyer):
            if isinstance(acct, KeyfileAccount) and acct not in autosigned:
                acct.set_autosign(True)           # asks for this account's passphrase once
                autosigned.append(acct)

    started = utc_now()
    try:
        print("  submitReport")
        evidence = []
        for i, (fh, season, key) in enumerate(plan, 1):
            ev = evidence_hash(f"GreenPaddy T5-L {s.network} {window} {started} season {season} "
                               f"field 0x{fh.hex()}".encode())
            evidence.append(ev)
            s.send(f"submitReport {i}/{count}", credit.submitReport, fh, season, AMOUNT, ev,
                   sender=coop, measured=True)
        print("  approveAndMint")
        for i, ((fh, season, key), ev) in enumerate(zip(plan, evidence), 1):
            nonce = secrets.token_bytes(32)
            v, r, sig_s = sign_approval(verifier.key, fh, season, AMOUNT, ev, nonce,
                                        dep["chain_id"], dep["GreenPaddyCredit"])
            s.send(f"approveAndMint {i}/{count}", credit.approveAndMint, fh, season, AMOUNT, ev, nonce, v, r, sig_s,
                   sender=coop, measured=True)
        print("  setup (not measured)")
        s.send("GreenPaddyCredit.approve", credit.approve, market.address, count * AMOUNT, sender=coop, measured=False)
        listed = s.send("Marketplace.list", market.list, count * AMOUNT, PRICE, sender=coop, measured=False)
        listing_id = next(int.from_bytes(bytes(log["topics"][1]), "big") for log in listed["logs"]
                          if log["address"].lower() == market.address.lower()
                          and bytes(log["topics"][0]) == LISTED_TOPIC)
        s.send("TestUSD.approve", usd.approve, market.address, count * pay_each, sender=buyer, measured=False)
        print(f"  buy (listing {listing_id})")
        for i in range(1, count + 1):
            s.send(f"buy {i}/{count}", market.buy, listing_id, AMOUNT, sender=buyer, measured=True)
        print("  retire")
        for i in range(1, count + 1):
            s.send(f"retire {i}/{count}", credit.retire, AMOUNT, BENEFICIARY, sender=buyer, measured=True)
    finally:
        for acct in autosigned:
            acct.set_autosign(False)

    print(f"Done: window {window}, {len(s.rows)} measured transactions appended to {latency_path}")
    for function in ("submitReport", "approveAndMint", "buy", "retire"):
        lat = [float(r["latency_s"]) for r in s.rows if r["function"] == function]
        within = sum(r["included_within_3min"] == "true" for r in s.rows if r["function"] == function)
        print(f"  {function:<15} n {len(lat):>2}  median {statistics.median(lat):7.3f} s  max {max(lat):7.3f} s  "
              f"within 3 min {within}/{len(lat)}")
    for who, acct in (("coop", coop), ("buyer", buyer)):
        print(f"  ETH spent by {who}: {s.spent.get(acct.address, 0) / 10**18:.6f}")
    return s.rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--window", required=True, choices=WINDOWS)
    ap.add_argument("--dry-run", action="store_true", help="rehearse on the Anvil at 127.0.0.1:8545")
    ap.add_argument("--check", action="store_true", help="read-only: show the fields and seasons, send nothing")
    a = ap.parse_args(argv)
    os.chdir(ROOT)
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env", override=False)
    except ImportError:
        pass
    if not a.dry_run and os.environ.get("SEPOLIA_RPC_URL", "").strip() and not os.environ.get("WEB3_PROVIDER_URI"):
        os.environ["WEB3_PROVIDER_URI"] = os.environ["SEPOLIA_RPC_URL"].strip()
    import ape
    from ape.logging import logger
    logger.set_level("WARNING")                   # no "Confirmed <tx>" line per transaction
    choice = "ethereum:local:foundry" if a.dry_run else "ethereum:sepolia:node"
    with ape.networks.parse_network_choice(choice):
        run(a.window, a.dry_run, check=a.check)


if __name__ == "__main__":
    main()
