"""
W5-23 prep: one end-to-end GreenPaddy flow on the deployed contracts, logged per transaction.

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

Each transaction waits for 1 confirmation (its receipt in a block) and appends one row to
results/logs/<network>_flow.csv (sepolia_flow.csv on Sepolia):
    tx_hash, function, block, gas_used, status, timestamp (block time, UTC), contract, network, git_commit
A failed attempt is logged too (status reverted or not_sent); then the script stops.

Environment (from .env):
    COOP_ALIAS, BUYER_ALIAS  Ape accounts of the cooperative and the buyer (`ape accounts import <alias>`).
                             On Anvil they may be unset: the registered cooperative's test account and
                             the BUYER_ADDRESS test account are used.
    VERIFIER_KEY             the verifier's private key, used only to sign the approval in memory;
                             never printed, logged or written
    GREENPADDY_SALT          to compute the demo field's hash (as register_fields.py)

Nothing is sent unless every check passes: no modified tracked files, deployments.json matches the
chain, the verifier key belongs to a trusted verifier, the field is registered to the coop, this field
and season are not credited yet and the evidence is unused, the buyer holds enough TestUSD, and both
accounts hold ETH for gas. On Sepolia the script then shows the plan and asks once; each Ape account
asks for its passphrase once and signs this run's transactions without further prompts (Ape autosign,
switched off again when the script ends).
"""
import csv
import importlib.util
import os
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))                     # for the greenpaddy package

import click  # noqa: E402
from ape import accounts, chain, project  # noqa: E402
from ape.api import ReceiptAPI  # noqa: E402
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

# "1 confirmation" = the receipt is in a block (the count Etherscan shows). Ape counts the blocks
# *after* the receipt's block, so that is Ape's required_confirmations=0, which still waits for the
# receipt. (Ape's own Sepolia default would wait for 2 more blocks per transaction.)
TX_OPTIONS = {"required_confirmations": 0}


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


def utc(ts: int | float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hexstr(value) -> str:
    return value if isinstance(value, str) else "0x" + bytes(value).hex()


class FlowLog:
    """Sends one transaction at a time and appends its outcome to the CSV log."""

    def __init__(self, path: Path, network: str, commit: str):
        self.path, self.network, self.commit = path, network, commit
        self.step = 0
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

    def send(self, contract: str, function: str, method, *args, sender):
        self.step += 1
        try:
            receipt = method(*args, sender=sender, **TX_OPTIONS)
        except Exception as error:
            mined = getattr(error, "txn", None)
            if isinstance(mined, ReceiptAPI):
                self._write(self._row(contract, function, "reverted", mined))
            else:
                self._write(self._row(contract, function, "not_sent"))
            print(f"  {self.step}. {contract}.{function} failed; logged in {self.path.name}")
            raise
        status = "success" if int(receipt.status) == 1 else "reverted"
        self._write(self._row(contract, function, status, receipt))
        if status != "success":
            raise SystemExit(f"{contract}.{function} reverted in tx {hexstr(receipt.txn_hash)}")
        self.total_gas += receipt.gas_used
        name = f"{contract}.{function}"
        print(f"  {self.step}. {name:<32} block {receipt.block_number:<9} "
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

    verifier = verifier_account()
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

    problems = []
    if coop.address != registered_to:
        problems.append(f"the demo field is registered to {registered_to}, not to COOP_ALIAS ({coop.address})")
    if not credit.isVerifier(verifier.address):
        problems.append(f"VERIFIER_KEY's address {verifier.address} is not a verifier on GreenPaddyCredit")
    if AMOUNT > credit.registeredArea(fh) * credit.MAX_PER_HA() // 100:
        problems.append("25 t is over the demo field's cap")
    if credit.credited(key) or credit.usedEvidence(evidence):
        problems.append("the flow already ran on this deployment (field and season credited, or evidence used)")
    if usd.balanceOf(buyer) < pay:
        problems.append(f"the buyer holds less than {pay / 10**18:,.2f} TestUSD: run scripts/mint_testusd.py")
    for who, acct in (("cooperative", coop), ("buyer", buyer)):
        if acct.balance == 0:
            problems.append(f"the {who} account {acct.address} has no ETH for gas")
    if problems:
        raise SystemExit("Nothing sent:\n  - " + "\n  - ".join(problems))

    path = LOG_DIR / f"{net}_flow.csv"
    print(f"GreenPaddy flow on {net} (chain {chain.chain_id}), commit {commit}")
    print(f"  field     fieldHash 0x{fh.hex()}, season {SEASON}")
    print(f"  evidence  SHA-256 0x{evidence.hex()} of {EVIDENCE_FILE.relative_to(ROOT).as_posix()}")
    print(f"  coop      {coop.address}  ({coop.balance / 10**18:.4f} ETH)")
    print(f"  buyer     {buyer.address}  ({buyer.balance / 10**18:.4f} ETH, {usd.balanceOf(buyer) / 10**18:,.2f} TestUSD)")
    print(f"  verifier  {verifier.address}")
    print(f"  plan      report 25 t, approve and mint, list at 6.53 TestUSD/t, buy for {pay / 10**18:,.2f} "
          f"TestUSD, retire for \"{BENEFICIARY}\": 7 transactions")
    print(f"  log       {path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path}")

    autosigned = []
    if net != "local":
        click.confirm(f"Send these 7 transactions on {net}?", abort=True)
        from ape_accounts import KeyfileAccount
        for acct in {coop.address: coop, buyer.address: buyer}.values():
            if isinstance(acct, KeyfileAccount):
                acct.set_autosign(True)           # asks for this account's passphrase once
                autosigned.append(acct)

    log = FlowLog(path, net, commit)
    try:
        log.send("GreenPaddyCredit", "submitReport", credit.submitReport,
                 fh, SEASON, AMOUNT, evidence, sender=coop)
        nonce = secrets.token_bytes(32)
        v, r, s = sign_approval(verifier.key, fh, SEASON, AMOUNT, evidence, nonce,
                                dep["chain_id"], dep["GreenPaddyCredit"])
        log.send("GreenPaddyCredit", "approveAndMint", credit.approveAndMint,
                 fh, SEASON, AMOUNT, evidence, nonce, v, r, s, sender=coop)
        log.send("GreenPaddyCredit", "approve", credit.approve, market.address, AMOUNT, sender=coop)
        receipt = log.send("Marketplace", "list", market.list, AMOUNT, PRICE, sender=coop)
        listing_id = receipt.decode_logs(market.Listed)[0].event_arguments["listingId"]
        log.send("TestUSD", "approve", usd.approve, market.address, pay, sender=buyer)
        log.send("Marketplace", "buy", market.buy, listing_id, AMOUNT, sender=buyer)
        log.send("GreenPaddyCredit", "retire", credit.retire, AMOUNT, BENEFICIARY, sender=buyer)
    finally:
        for acct in autosigned:
            acct.set_autosign(False)

    print(f"Done: 7 transactions, {log.total_gas:,} gas in total; listing {listing_id} sold, "
          f"25 t retired for \"{BENEFICIARY}\"")
    print(f"Appended to {path}")
