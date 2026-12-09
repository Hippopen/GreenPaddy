#!/usr/bin/env python3
"""
Receipts of the Sepolia flow (W5-23) for the T5 cost columns: results/logs/sepolia_flow.csv lists
the seven transactions; this script fetches each receipt and writes
results/logs/sepolia_flow_receipts.csv. sepolia_flow.csv is not changed.

Read-only: eth_getTransactionReceipt, eth_getTransactionByHash, eth_getBlockByNumber and eth_getLogs
on a public RPC. Nothing is signed or sent; no .env, key or salt is read. Contract addresses and
the deployment block come from the "sepolia" entry of deployments.json.

    python scripts/fetch_sepolia_receipts.py                    # public Sepolia RPC
    python scripts/fetch_sepolia_receipts.py --rpc https://...  # another read-only endpoint

Columns: step (1-7 as in scripts/sepolia_flow.py), contract, function, tx_hash, block, status,
gas_used, effective_gas_price (wei), fee_wei, fee_eth, base_fee_per_gas (wei, of the block),
input_size (calldata bytes), configuration (the call in the words of scripts/measure_gas.py, from
the contracts' events since deployment), detail, rpc (host only), fetched_at (UTC).

The configuration needs eth_getLogs from the deployment block. Since 09/12/2026 the default public
RPC refuses that range ("pruned history unavailable"); the script then stops without writing, and the
committed CSV (fetched 08/12/2026) stays as it is. Pass --rpc with an endpoint that serves old logs.
"""
import argparse
import csv
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

from eth_abi import decode
from web3 import Web3

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_RPC = "https://ethereum-sepolia-rpc.publicnode.com"
STEPS = (("GreenPaddyCredit", "submitReport"), ("GreenPaddyCredit", "approveAndMint"),   # sepolia_flow.py
         ("GreenPaddyCredit", "approve"), ("Marketplace", "list"), ("TestUSD", "approve"),
         ("Marketplace", "buy"), ("GreenPaddyCredit", "retire"))
COLUMNS = ["step", "contract", "function", "tx_hash", "block", "status", "gas_used", "effective_gas_price",
           "fee_wei", "fee_eth", "base_fee_per_gas", "input_size", "configuration", "detail", "rpc", "fetched_at"]
SIG = {name: Web3.keccak(text=sig) for name, sig in {
    "Transfer": "Transfer(address,address,uint256)",
    "Approval": "Approval(address,address,uint256)",
    "ReportSubmitted": "ReportSubmitted(bytes32,address,uint256,bytes32)",
    "CreditsMinted": "CreditsMinted(bytes32,address,uint256,bytes32,address,bytes32)",
    "CreditRetired": "CreditRetired(address,uint256,string)",
    "Listed": "Listed(uint256,address,uint256,uint256)",
    "Sold": "Sold(uint256,address,uint256,uint256)",
}.items()}


def topic_addr(a):
    return "0x" + "0" * 24 + a[2:].lower()


def addr_of(topic):
    return Web3.to_checksum_address(bytes(topic)[-20:])


class Chain:
    def __init__(self, w3, deployment):
        self.w3, self.d = w3, deployment
        self.start = int(deployment["start_block"])

    def logs(self, contract, event, receipt, topics=()):
        """Logs of `event` on `contract` from the deployment block up to, not including, `receipt`'s
        transaction (earlier transactions of the same block count)."""
        flt = {"address": self.d[contract], "fromBlock": self.start, "toBlock": receipt["blockNumber"],
               "topics": [SIG[event].to_0x_hex(), *topics]}
        here = (receipt["blockNumber"], receipt["transactionIndex"])
        try:
            logs = self.w3.eth.get_logs(flt)
        except Exception as error:
            if "pruned history" not in str(error).lower():
                raise
            raise SystemExit(f"the RPC no longer serves event logs from block {self.start} (pruned history); "
                             f"nothing written. Use --rpc with an endpoint that serves them.") from None
        return [lg for lg in logs if (lg["blockNumber"], lg["transactionIndex"]) < here]

    def balance_before(self, contract, holder, receipt):
        t = topic_addr(holder)
        inflow = sum(decode(["uint256"], bytes(lg["data"]))[0] for lg in self.logs(contract, "Transfer", receipt, [None, t]))
        outflow = sum(decode(["uint256"], bytes(lg["data"]))[0] for lg in self.logs(contract, "Transfer", receipt, [t]))
        return inflow - outflow

    @staticmethod
    def own(receipt, contract_addr, event):
        return [lg for lg in receipt["logs"] if lg["address"].lower() == contract_addr.lower()
                and bytes(lg["topics"][0]) == bytes(SIG[event])]


def describe(ch, contract, function, receipt, tx):
    """(configuration, detail) of one flow call, from its own events and the events before it."""
    d, sender = ch.d, tx["from"]
    if function == "submitReport":
        (lg,) = ch.own(receipt, d["GreenPaddyCredit"], "ReportSubmitted")
        key = bytes(lg["topics"][1]).hex()
        earlier = ch.logs("GreenPaddyCredit", "ReportSubmitted", receipt, ["0x" + key])
        amount = decode(["uint256", "bytes32"], bytes(lg["data"]))[0]
        return ("first report of a field-season" if not earlier else "resubmission",
                f"{amount / 10**18:g} t; {len(earlier)} earlier report(s) of this field-season")
    if function == "approveAndMint":
        (lg,) = ch.own(receipt, d["GreenPaddyCredit"], "CreditsMinted")
        earlier = ch.logs("GreenPaddyCredit", "CreditsMinted", receipt)
        mine = [e for e in earlier if addr_of(e["topics"][2]) == addr_of(lg["topics"][2])]
        conf = ("very first mint of the contract" if not earlier else "cooperative's first mint" if not mine
                else f"later mint, after {len(mine)} earlier mints")
        amount = decode(["uint256", "bytes32", "address", "bytes32"], bytes(lg["data"]))[0]
        return conf, f"{amount / 10**18:g} t; {len(earlier)} earlier mint(s) on the contract"
    if function == "approve":
        (lg,) = ch.own(receipt, d[contract], "Approval")
        spender = addr_of(lg["topics"][2])
        value = decode(["uint256"], bytes(lg["data"]))[0]
        earlier = ch.logs(contract, "Approval", receipt, [topic_addr(sender), topic_addr(spender)])
        conf = "set allowance to 0" if value == 0 else "new allowance" if not earlier else "change an allowance"
        return conf, f"value {value / 10**18:g}; {len(earlier)} earlier Approval event(s) for this owner and spender"
    if function == "list":
        (lg,) = ch.own(receipt, d["Marketplace"], "Listed")
        listing_id = int.from_bytes(bytes(lg["topics"][1]), "big")
        amount, price = decode(["uint256", "uint256"], bytes(lg["data"]))
        before = ch.balance_before("GreenPaddyCredit", sender, receipt)
        conf = ("first listing of the marketplace" if listing_id == 1 else "later listing") + (
            ", seller lists whole balance" if amount == before else "")
        return conf, (f"listing {listing_id}: {amount / 10**18:g} t at {price / 10**18:g} TestUSD/t; "
                      f"seller held {before / 10**18:g} t before")
    if function == "buy":
        (lg,) = ch.own(receipt, d["Marketplace"], "Sold")
        listing_id = int.from_bytes(bytes(lg["topics"][1]), "big")
        amount, paid = decode(["uint256", "uint256"], bytes(lg["data"]))
        tid = "0x" + listing_id.to_bytes(32, "big").hex()
        listed = ch.logs("Marketplace", "Listed", receipt, [tid])
        sold = ch.logs("Marketplace", "Sold", receipt, [tid])
        remaining = (sum(decode(["uint256", "uint256"], bytes(x["data"]))[0] for x in listed)
                     - sum(decode(["uint256", "uint256"], bytes(x["data"]))[0] for x in sold))
        seller = addr_of(listed[0]["topics"][2]) if listed else None
        buyer_credits = ch.balance_before("GreenPaddyCredit", sender, receipt)
        seller_usd = ch.balance_before("TestUSD", seller, receipt) if seller else None
        allowance = ch.logs("TestUSD", "Approval", receipt, [topic_addr(sender), topic_addr(d["Marketplace"])])
        last_allowance = decode(["uint256"], bytes(allowance[-1]["data"]))[0] if allowance else None
        conf = ", ".join([
            "full fill" if amount == remaining else "partial fill",
            "new buyer" if buyer_credits == 0 else "repeat buyer",
            "seller's first sale" if seller_usd == 0 else "repeat seller"])
        return conf, (f"listing {listing_id}: bought {amount / 10**18:g} of {remaining / 10**18:g} t for "
                      f"{paid / 10**18:g} TestUSD; buyer's allowance {last_allowance / 10**18:g} TestUSD "
                      f"({'used up' if last_allowance == paid else 'not used up'})")
    if function == "retire":
        (lg,) = ch.own(receipt, d["GreenPaddyCredit"], "CreditRetired")
        amount, beneficiary = decode(["uint256", "string"], bytes(lg["data"]))
        before = ch.balance_before("GreenPaddyCredit", sender, receipt)
        n = len(beneficiary.encode("utf-8"))
        return (f"beneficiary of {n} byte(s)" + (", whole balance" if amount == before else ""),
                f"{amount / 10**18:g} t of {before / 10**18:g} t held")
    return "", ""


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().split("\n")[0])
    ap.add_argument("--rpc", default=PUBLIC_RPC, help="read-only Sepolia RPC (default: a public endpoint)")
    ap.add_argument("--flow-log", default=str(ROOT / "results" / "logs" / "sepolia_flow.csv"))
    ap.add_argument("--out", default=str(ROOT / "results" / "logs" / "sepolia_flow_receipts.csv"))
    a = ap.parse_args()
    deployment = json.loads((ROOT / "deployments.json").read_text(encoding="utf-8"))["sepolia"]
    w3 = Web3(Web3.HTTPProvider(a.rpc, request_kwargs={"timeout": 30}))
    if w3.eth.chain_id != int(deployment["chain_id"]):
        raise SystemExit(f"RPC chain id {w3.eth.chain_id}, expected {deployment['chain_id']} (Sepolia)")
    ch = Chain(w3, deployment)
    with open(a.flow_log, newline="", encoding="utf-8") as f:
        sent = [r for r in csv.DictReader(f) if r["tx_hash"]]
    rows, host = [], urlparse(a.rpc).hostname
    for r in sent:
        step = STEPS.index((r["contract"], r["function"])) + 1
        receipt = w3.eth.get_transaction_receipt(r["tx_hash"])
        tx = w3.eth.get_transaction(r["tx_hash"])
        block = w3.eth.get_block(receipt["blockNumber"])
        gas, price = receipt["gasUsed"], receipt["effectiveGasPrice"]
        if receipt["blockNumber"] != int(r["block"]) or gas != int(r["gas_used"]):
            raise SystemExit(f"step {step} {r['tx_hash']}: receipt block {receipt['blockNumber']} gas {gas} "
                             f"differ from sepolia_flow.csv ({r['block']}, {r['gas_used']})")
        conf, detail = describe(ch, r["contract"], r["function"], receipt, tx)
        rows.append({
            "step": step, "contract": r["contract"], "function": r["function"], "tx_hash": r["tx_hash"],
            "block": receipt["blockNumber"], "status": "success" if receipt["status"] == 1 else "failed",
            "gas_used": gas, "effective_gas_price": price, "fee_wei": gas * price,
            "fee_eth": f"{Decimal(gas * price) / Decimal(10**18):f}",
            "base_fee_per_gas": block.get("baseFeePerGas", ""), "input_size": len(bytes(tx["input"])),
            "configuration": conf, "detail": detail, "rpc": host,
            "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
        print(f"{step} {r['function']:15} block {receipt['blockNumber']} gas {gas:,} price {price:,} wei "
              f"fee {rows[-1]['fee_eth']} ETH | {conf} | {detail}")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} receipts to {out.relative_to(ROOT) if ROOT in out.parents else out}")


if __name__ == "__main__":
    main()
