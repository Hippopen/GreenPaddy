"""
W5-23: one end-to-end GreenPaddy flow on the deployed contracts, logged per transaction.

Ape script, run from the repo root after deploy, register_fields and mint_testusd on the same network:

    ape run sepolia_flow --network ethereum:sepolia:node
    ape run sepolia_flow --network ethereum:local:foundry      # rehearsal on Anvil

Seven transactions, 25 t on the first field of configs/demo_fields.yaml, 2026 early season:

    1  coop   GreenPaddyCredit.submitReport    evidence = SHA-256 of docs/week5/demo/water_log_demo.csv
    2  coop   GreenPaddyCredit.approveAndMint  signed by the verifier with greenpaddy/onchain.py sign_approval
    3  coop   GreenPaddyCredit.approve         the marketplace may take the 25 t into escrow
    4  coop   Marketplace.list                 25 t at 6.53 TestUSD per t
    5  buyer  TestUSD.approve                  the marketplace may take the cost, 163.25 TestUSD
    6  buyer  Marketplace.buy                  all 25 t
    7  buyer  GreenPaddyCredit.retire          25 t for "Company X 2026"

The flow runs once per deployment: a field and season is credited once, and an evidence hash is
used once. If a run stops part-way, run the same command again. The script reads from the chain
which steps are already done (report, credit, allowances, Listed/Sold/CreditRetired events) and
sends only the remaining ones. The events are read from the deployment's start_block; an RPC that
has pruned those logs ("pruned history unavailable") stops the script before anything is sent,
because the sale and retirement cannot be told from view calls alone (use an RPC that serves them).

Each transaction appends one row to results/logs/<network>_flow.csv (sepolia_flow.csv on Sepolia):
    tx_hash, function, block, gas_used, status, timestamp (block time, UTC), contract, network, git_commit
A failed attempt is logged too (status reverted or not_sent), and then the script stops.

Confirmations: each transaction waits for its receipt and, on Sepolia, one more block (Ape's
required_confirmations=1) before the next step. That gives every node behind a load-balanced
public RPC time to see the new state. If a gas estimate still fails before anything is sent
(a node that is behind), it is retried twice, 15 s apart, before the step is logged as not_sent.

Environment (from .env):
    COOP_ALIAS, BUYER_ALIAS  Ape accounts of the cooperative and the buyer (`ape accounts import <alias>`).
                             On Anvil they may be unset: the registered cooperative's test account and
                             the BUYER_ADDRESS test account are used.
    VERIFIER_KEY             the verifier's private key, used only to sign the approval in memory;
                             never printed, logged or written (needed only while step 2 is pending)
    GREENPADDY_SALT          to compute the demo field's hash (as register_fields.py)

Nothing is sent unless the checks for the remaining steps pass:
    - no modified tracked files, and deployments.json matches the chain;
    - the verifier key belongs to a trusted verifier, and the evidence is unused;
    - the field is registered to the coop;
    - the coop holds the credits to list, and the buyer holds the TestUSD to pay or the credits to retire;
    - each account that still has to send holds ETH for gas.
On Sepolia the script then shows the plan and asks once. Each Ape account that still has to send
asks for its passphrase once and signs this run's transactions without further prompts (Ape
autosign, switched off again when the script ends).
"""
import csv
import importlib.util
import os
import secrets
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))                     # for the greenpaddy package

import click  # noqa: E402
from ape import accounts, chain, project  # noqa: E402
from ape.api import ReceiptAPI  # noqa: E402
from ape.exceptions import ContractLogicError  # noqa: E402
from eth_account import Account  # noqa: E402

from greenpaddy.deployments import entry, git_commit, network_key, required_address  # noqa: E402
from greenpaddy.onchain import (  # noqa: E402
    evidence_hash, field_hash, field_season_key, registry_salt, season_code, sign_approval,
)

EVIDENCE_FILE = ROOT / "docs" / "week5" / "demo" / "water_log_demo.csv"
LOG_DIR = ROOT / "results" / "logs"
LOG_COLUMNS = ("tx_hash", "function", "block", "gas_used", "status", "timestamp",
               "contract", "network", "git_commit")

CREDIT = 10**18                                   # 1 credit = 1 t CO2e, 18 decimals
AMOUNT = 25 * CREDIT
PRICE = 6_530_000_000_000_000_000                 # 6.53 TestUSD per credit
SEASON = season_code(2026, "early")
BENEFICIARY = "Company X 2026"
ZERO = "0x0000000000000000000000000000000000000000"

STEPS = (                                         # (sender, contract, function), in order
    ("coop", "GreenPaddyCredit", "submitReport"),
    ("coop", "GreenPaddyCredit", "approveAndMint"),
    ("coop", "GreenPaddyCredit", "approve"),
    ("coop", "Marketplace", "list"),
    ("buyer", "TestUSD", "approve"),
    ("buyer", "Marketplace", "buy"),
    ("buyer", "GreenPaddyCredit", "retire"),
)
RETRIES = 2                                       # extra gas-estimate attempts on a live network
RETRY_DELAY_S = 15


def tx_options(net: str) -> dict:
    """Ape counts confirmations as blocks after the transaction's own block. Anvil mines only on
    demand, so there the receipt is enough; on Sepolia wait for one block on top."""
    return {"required_confirmations": 0 if net == "local" else 1}


def cost(amount: int, price: int = PRICE) -> int:
    """Marketplace price rule: ceil(amount * price / 10**18)."""
    return (amount * price + CREDIT - 1) // CREDIT


def first_demo_field() -> tuple[str, int]:
    """(canonical ID, area) of the first demo field, with register_fields.py's own validation."""
    spec = importlib.util.spec_from_file_location("gp_register_fields", ROOT / "scripts" / "register_fields.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.read_fields()[0]


def verifier_account():
    """The verifier as an in-memory eth_account; stops without echoing anything about the key."""
    key = os.environ.get("VERIFIER_KEY", "").strip()
    if not key:
        raise SystemExit("VERIFIER_KEY is not set (put it in .env)")
    try:
        return Account.from_key(key)
    except Exception:
        raise SystemExit("VERIFIER_KEY is not a valid private key") from None


def flow_account(alias_var: str, local_address: str | None):
    """The Ape account named by <alias_var>; on Anvil without an alias, the test account at local_address."""
    alias = os.environ.get(alias_var, "").strip()
    if alias:
        return accounts.load(alias)
    if network_key() == "local" and local_address:
        for acct in accounts.test_accounts:
            if acct.address == local_address:
                return acct
    raise SystemExit(f"set {alias_var} to an Ape account (ape accounts import <alias>)")


def flow_state(credit, market, usd, key: bytes, evidence: bytes, coop, buyer, start_block: int):
    """Which of the 7 steps are already on chain (list of bools), and the flow's listing ID (0 if none)."""
    stop = chain.blocks.head.number + 1
    credited = bool(credit.credited(key))
    reported = credited or (credit.reportedAmount(key) == AMOUNT and credit.reportedEvidence(key) == evidence)

    try:
        listing_id = 0
        for log in market.Listed.range(start_block, stop, search_topics={"seller": coop.address}):
            a = log.event_arguments
            if a["amount"] == AMOUNT and a["price"] == PRICE:
                listing_id = a["listingId"]       # the latest listing of the flow's size and price
        bought = bool(listing_id) and any(
            log.event_arguments["amount"] == AMOUNT
            for log in market.Sold.range(start_block, stop, search_topics={"listingId": listing_id,
                                                                           "buyer": buyer.address}))
        retired = bought and any(
            log.event_arguments["amount"] == AMOUNT and log.event_arguments["beneficiary"] == BENEFICIARY
            for log in credit.CreditRetired.range(start_block, stop, search_topics={"buyer": buyer.address}))
    except Exception as error:
        # The RPC's own message is not repeated: an error from a keyed RPC can contain its URL.
        why = "it has pruned that history" if "pruned history" in str(error).lower() else type(error).__name__
        raise SystemExit(f"Nothing sent: the RPC does not serve the event logs from block {start_block} "
                         f"({why}), so the flow's state cannot be read. Use an RPC that serves them.") from None

    done = [
        reported,
        credited,
        bool(listing_id) or credit.allowance(coop, market.address) >= AMOUNT,
        bool(listing_id),
        bought or usd.allowance(buyer, market.address) >= cost(AMOUNT),
        bought,
        retired,
    ]
    return done, listing_id


def utc(ts: int | float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hexstr(value) -> str:
    return value if isinstance(value, str) else "0x" + bytes(value).hex()


class FlowLog:
    """Sends one transaction at a time and appends its outcome to the CSV log."""

    def __init__(self, path: Path, network: str, commit: str, options: dict, retries: int):
        self.path, self.network, self.commit = path, network, commit
        self.options, self.retries = options, retries
        self.sent = 0
        self.total_gas = 0

    def _write(self, row: dict):
        new = not self.path.exists()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=LOG_COLUMNS, lineterminator="\n")
            if new:
                writer.writeheader()
            writer.writerow(row)

    def _row(self, contract: str, function: str, status: str, receipt=None) -> dict:
        row = {"contract": contract, "function": function, "status": status,
               "network": self.network, "git_commit": self.commit}
        if receipt is None:
            return {**row, "tx_hash": "", "block": "", "gas_used": "",
                    "timestamp": utc(datetime.now(timezone.utc).timestamp())}
        return {**row, "tx_hash": hexstr(receipt.txn_hash), "block": receipt.block_number,
                "gas_used": receipt.gas_used, "timestamp": utc(chain.blocks[receipt.block_number].timestamp)}

    def send(self, step: int, contract: str, function: str, method, *args, sender):
        name = f"{contract}.{function}"
        for attempt in range(self.retries + 1):
            try:
                receipt = method(*args, sender=sender, **self.options)
                break
            except Exception as error:
                mined = getattr(error, "txn", None)
                if isinstance(mined, ReceiptAPI):             # sent and reverted on chain: never retried
                    self._write(self._row(contract, function, "reverted", mined))
                    print(f"  {step}. {name} reverted; logged in {self.path.name}")
                    raise
                # Only a failed gas estimate (nothing sent) is retried: it can come from an RPC
                # node that has not seen the previous transaction yet.
                if isinstance(error, ContractLogicError) and attempt < self.retries:
                    print(f"  {step}. {name}: gas estimate failed ({error}); "
                          f"retrying in {RETRY_DELAY_S} s, nothing was sent")
                    time.sleep(RETRY_DELAY_S)
                    continue
                self._write(self._row(contract, function, "not_sent"))
                print(f"  {step}. {name} failed before sending; logged in {self.path.name}")
                raise
        status = "success" if int(receipt.status) == 1 else "reverted"
        self._write(self._row(contract, function, status, receipt))
        if status != "success":
            raise SystemExit(f"{name} reverted in tx {hexstr(receipt.txn_hash)}")
        self.sent += 1
        self.total_gas += receipt.gas_used
        print(f"  {step}. {name:<32} block {receipt.block_number:<9} "
              f"gas {receipt.gas_used:>7,}  tx {hexstr(receipt.txn_hash)}")
        return receipt


def main():
    commit = git_commit()
    if commit.endswith("-dirty"):
        raise SystemExit("tracked files are modified: commit or stash them first, "
                         "so the log names the exact code")
    net = network_key()
    dep = entry(net)
    if chain.chain_id != dep["chain_id"]:
        raise SystemExit(f"connected to chain {chain.chain_id}, but the '{net}' entry of "
                         f"deployments.json is chain {dep['chain_id']}")
    credit = project.GreenPaddyCredit.at(dep["GreenPaddyCredit"])
    market = project.Marketplace.at(dep["Marketplace"])
    usd = project.TestUSD.at(dep["TestUSD"])

    try:
        salt = registry_salt()
    except RuntimeError as e:                     # GREENPADDY_SALT missing; the message has no salt
        raise SystemExit(str(e))
    fid, _ = first_demo_field()
    fh = field_hash(fid, salt)
    evidence = evidence_hash(EVIDENCE_FILE.read_bytes())
    key = field_season_key(fh, SEASON)
    pay = cost(AMOUNT)

    registered_to = credit.fieldCooperative(fh)
    if registered_to == ZERO:
        raise SystemExit("the first demo field is not registered: run scripts/register_fields.py first")
    coop = flow_account("COOP_ALIAS", registered_to)
    buyer_hint = None
    if net == "local" and not os.environ.get("BUYER_ALIAS", "").strip():
        buyer_hint = required_address("BUYER_ADDRESS")
    buyer = flow_account("BUYER_ALIAS", buyer_hint)

    done, listing_id = flow_state(credit, market, usd, key, evidence, coop, buyer, dep["start_block"])
    pending = [i for i, d in enumerate(done) if not d]
    if not pending:
        raise SystemExit("Nothing sent: the flow already completed on this deployment "
                         "(report, mint, sale and retirement are on chain)")
    verifier = verifier_account() if not done[1] else None

    problems = []
    if coop.address != registered_to:
        problems.append(f"the demo field is registered to {registered_to}, not to COOP_ALIAS ({coop.address})")
    if not done[1]:
        if not credit.isVerifier(verifier.address):
            problems.append(f"VERIFIER_KEY's address {verifier.address} is not a verifier on GreenPaddyCredit")
        if credit.usedEvidence(evidence):
            problems.append("the evidence hash was already used for another report on this deployment")
    if not done[0] and AMOUNT > credit.registeredArea(fh) * credit.MAX_PER_HA() // 100:
        problems.append("25 t is over the demo field's cap")
    if done[1] and not done[3] and credit.balanceOf(coop) < AMOUNT:
        problems.append("the coop holds less than 25 t to list")
    if done[3] and not done[5] and market.listings(listing_id).amount < AMOUNT:
        problems.append(f"listing {listing_id} no longer holds 25 t (cancelled or partly sold); finish in the DApp")
    if not done[5] and usd.balanceOf(buyer) < pay:
        problems.append(f"the buyer holds less than {pay / 10**18:,.2f} TestUSD: run scripts/mint_testusd.py")
    if done[5] and not done[6] and credit.balanceOf(buyer) < AMOUNT:
        problems.append("the buyer holds less than 25 t to retire")
    senders = {"coop": coop, "buyer": buyer}
    active = {STEPS[i][0] for i in pending}
    for who in sorted(active):
        if senders[who].balance == 0:
            problems.append(f"the {who} account {senders[who].address} has no ETH for gas")
    if problems:
        raise SystemExit("Nothing sent:\n  - " + "\n  - ".join(problems))

    path = LOG_DIR / f"{net}_flow.csv"
    print(f"GreenPaddy flow on {net} (chain {chain.chain_id}), commit {commit}")
    print(f"  field     fieldHash 0x{fh.hex()}, season {SEASON}")
    print(f"  evidence  SHA-256 0x{evidence.hex()} of {EVIDENCE_FILE.relative_to(ROOT).as_posix()}")
    print(f"  coop      {coop.address}  ({coop.balance / 10**18:.4f} ETH)")
    print(f"  buyer     {buyer.address}  ({buyer.balance / 10**18:.4f} ETH, {usd.balanceOf(buyer) / 10**18:,.2f} TestUSD)")
    if verifier is not None:
        print(f"  verifier  {verifier.address}")
    print(f"  plan      report 25 t, approve and mint, list at 6.53 TestUSD/t, buy for {pay / 10**18:,.2f} "
          f"TestUSD, retire for \"{BENEFICIARY}\"")
    if len(pending) < len(STEPS):
        already = ", ".join(str(i + 1) for i, d in enumerate(done) if d)
        print(f"  resuming  steps {already} are already on chain")
    print("  to send   " + ", ".join(f"{i + 1} {STEPS[i][1]}.{STEPS[i][2]}" for i in pending))
    print(f"  log       {path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path}")

    autosigned = []
    if net != "local":
        click.confirm(f"Send these {len(pending)} transactions on {net}?", abort=True)
        from ape_accounts import KeyfileAccount
        for who in ("coop", "buyer"):
            acct = senders[who]
            if who in active and isinstance(acct, KeyfileAccount) and acct not in autosigned:
                acct.set_autosign(True)           # asks for this account's passphrase once
                autosigned.append(acct)

    log = FlowLog(path, net, commit, tx_options(net), 0 if net == "local" else RETRIES)
    try:
        if not done[0]:
            log.send(1, "GreenPaddyCredit", "submitReport", credit.submitReport,
                     fh, SEASON, AMOUNT, evidence, sender=coop)
        if not done[1]:
            nonce = secrets.token_bytes(32)
            v, r, s = sign_approval(verifier.key, fh, SEASON, AMOUNT, evidence, nonce,
                                    dep["chain_id"], dep["GreenPaddyCredit"])
            log.send(2, "GreenPaddyCredit", "approveAndMint", credit.approveAndMint,
                     fh, SEASON, AMOUNT, evidence, nonce, v, r, s, sender=coop)
        if not done[2]:
            log.send(3, "GreenPaddyCredit", "approve", credit.approve, market.address, AMOUNT, sender=coop)
        if not done[3]:
            receipt = log.send(4, "Marketplace", "list", market.list, AMOUNT, PRICE, sender=coop)
            listing_id = receipt.decode_logs(market.Listed)[0].event_arguments["listingId"]
        if not done[4]:
            log.send(5, "TestUSD", "approve", usd.approve, market.address, pay, sender=buyer)
        if not done[5]:
            log.send(6, "Marketplace", "buy", market.buy, listing_id, AMOUNT, sender=buyer)
        if not done[6]:
            log.send(7, "GreenPaddyCredit", "retire", credit.retire, AMOUNT, BENEFICIARY, sender=buyer)
    finally:
        for acct in autosigned:
            acct.set_autosign(False)

    print(f"Done: {log.sent} transactions, {log.total_gas:,} gas in total. The flow is complete: "
          f"listing {listing_id} sold, 25 t retired for \"{BENEFICIARY}\"")
    print(f"Appended to {path}")
