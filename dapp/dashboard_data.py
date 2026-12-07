"""Read-only Dashboard accounting. Amounts stay in integer token base units.

No signing, transaction submission, Streamlit or Web3 imports in this module.
The caller supplies the existing DApp contract objects.
"""
from __future__ import annotations

import csv
import hashlib
import io
import time
from decimal import Decimal, localcontext
from pathlib import Path

EVENTS = {
    "ReportSubmitted": "GreenPaddyCredit",
    "CreditsMinted": "GreenPaddyCredit",
    "CreditRetired": "GreenPaddyCredit",
    "Listed": "Marketplace",
    "Sold": "Marketplace",
    "Cancelled": "Marketplace",
}
HEAD_LAG = 3
MAX_CHUNK_SIZE = 2000


def units(value: int, decimals: int = 18) -> Decimal:
    with localcontext() as context:
        context.prec = 100
        return Decimal(value) / Decimal(10) ** decimals


def _uint(value, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")
    return value


def _hex(value) -> str:
    if isinstance(value, str):
        return value.lower()
    return "0x" + bytes(value).hex()


def aggregate_events(events: dict[str, list]) -> dict:
    """Reconstruct listings in log order, including partial buys and cancellations.

    Missing event groups or an incomplete listing history are errors. Empty, successfully
    fetched groups are valid. Cumulative listed/sold volumes can exceed total issuance
    because credits may be relisted; active listings are a separate stock.
    """
    if set(EVENTS) - events.keys():
        raise ValueError("All activity event groups are required")
    timeline, identities = [], {}
    for event_name in EVENTS:
        for log in events[event_name]:
            if log.get("removed"):
                raise ValueError("Removed/reorganised log encountered; refresh the snapshot")
            key = (_hex(log["transactionHash"]), int(log["logIndex"]))
            record = (event_name, dict(log["args"]))
            if key in identities:
                if identities[key] != record:
                    raise ValueError("Conflicting duplicate event log")
                continue
            identities[key] = record
            timeline.append((int(log["blockNumber"]), int(log.get("transactionIndex", 0)),
                             int(log["logIndex"]), event_name, log))
    timeline.sort(key=lambda row: row[:3])
    totals = {key: 0 for key in ("minted", "listed", "sold", "retired", "income", "active_listed",
                                "reports_submitted")}
    listings, income, audit_rows = {}, {}, []
    for block, _, index, name, log in timeline:
        args = log["args"]
        amount = _uint(args.get("amount", 0), "amount")
        listing_id = args.get("listingId")
        if name == "ReportSubmitted":
            totals["reports_submitted"] += 1
        elif name == "CreditsMinted":
            totals["minted"] += amount
        elif name == "CreditRetired":
            totals["retired"] += amount
        elif name == "Listed":
            listing_id = _uint(listing_id, "listingId")
            if listing_id in listings:
                raise ValueError("Listing ID appeared more than once")
            listings[listing_id] = {"seller": str(args["seller"]), "remaining": amount,
                                    "price": _uint(args["price"], "price")}
            totals["listed"] += amount
        elif name == "Sold":
            if listing_id not in listings:
                raise ValueError("Sold event has no Listed event; check deployment/start block")
            state = listings[listing_id]
            if amount > state["remaining"]:
                raise ValueError("Sold amount exceeds remaining listing; history is inconsistent")
            paid = _uint(args["paid"], "paid")
            state["remaining"] -= amount
            totals["sold"] += amount
            totals["income"] += paid
            seller = state["seller"].lower()
            income[seller] = income.get(seller, 0) + paid
        elif name == "Cancelled":
            if listing_id not in listings:
                raise ValueError("Cancelled event has no Listed event; check start block")
            listings[listing_id]["remaining"] = 0
        audit_rows.append({"block": block, "log_index": index, "event": name,
                           "tx_hash": _hex(log["transactionHash"]),
                           "amount_base_units": amount,
                           "paid_base_units": args.get("paid", ""),
                           "listing_id": "" if listing_id is None else listing_id})
    totals["active_listed"] = sum(state["remaining"] for state in listings.values())
    if totals["retired"] > totals["minted"]:
        raise ValueError("Retirements exceed issuance; the event history is incomplete")
    return {"totals": totals, "income_by_seller": income,
            "listings": listings, "events": audit_rows}


def _read_log_range(event, name: str, first: int, last: int) -> list:
    """Retry a lagging-head error once after 5 s, then bisect without skipping blocks.

    Each child range follows the same bounded policy. A persistently unavailable single
    block fails the whole snapshot; other RPC errors fail immediately with a redacted message.
    """
    for attempt in range(2):
        try:
            logs = event.get_logs(from_block=first, to_block=last)
            break
        except Exception as exc:
            if "block range extends beyond current head" not in str(exc).lower():
                raise RuntimeError(f"Could not fetch {name} logs in blocks {first}--{last}; "
                                   "check RPC availability and log-range limits") from None
            if attempt == 0:
                time.sleep(5)
    else:
        if first == last:
            raise RuntimeError(f"Block {first} is still unavailable for {name}; "
                               "refresh when the RPC has caught up") from None
        middle = (first + last) // 2
        return (_read_log_range(event, name, first, middle)
                + _read_log_range(event, name, middle + 1, last))
    if any(int(log["blockNumber"]) < first or int(log["blockNumber"]) > last for log in logs):
        raise ValueError("RPC returned a log outside the requested range")
    return list(logs)


def read_snapshot(w3, contracts: dict, *, chain_id: int, start_block: int,
                  to_block: int | None = None, chunk_size: int = 500) -> dict:
    """Fetch a complete fixed block range, then reconcile with state at that block.

    RPC failures never become an empty successful result. A changed end-block hash invalidates
    the snapshot. No RPC URL, account or credential is included in the returned data.
    """
    if int(w3.eth.chain_id) != int(chain_id):
        raise ValueError("Connected chain does not match the selected deployment")
    if (isinstance(chunk_size, bool) or not isinstance(chunk_size, int)
            or not 1 <= chunk_size <= MAX_CHUNK_SIZE or start_block < 0):
        raise ValueError("Invalid scan range/chunk size")
    credit, market, payment = (contracts.get(k) for k in
                               ("GreenPaddyCredit", "Marketplace", "TestUSD"))
    if any(c is None for c in (credit, market, payment)):
        raise ValueError("Contract addresses and compiled ABIs are required")
    for name, contract_name in EVENTS.items():
        if not any(a.get("type") == "event" and a.get("name") == name
                   for a in contracts[contract_name].abi):
            raise ValueError(f"ABI for {contract_name} is missing {name}; run ape compile")
    head = int(w3.eth.block_number)
    safe_head = head - HEAD_LAG
    end = safe_head if to_block is None else min(int(to_block), safe_head)
    if end < start_block:
        raise ValueError("No confirmed scan range yet; wait for three blocks after deployment")
    before = w3.eth.get_block(end)
    for token in (credit, payment):
        if token.functions.decimals().call(block_identifier=end) != 18:
            raise ValueError("This deployment does not use the expected 18 token decimals")
    if (market.functions.credit().call(block_identifier=end).lower() != credit.address.lower()
            or market.functions.payment().call(block_identifier=end).lower() != payment.address.lower()):
        raise ValueError("Marketplace token addresses do not match the deployment")
    collected = {name: [] for name in EVENTS}
    for name, contract_name in EVENTS.items():
        event = getattr(contracts[contract_name].events, name)()
        for first in range(start_block, end + 1, chunk_size):
            last = min(first + chunk_size - 1, end)
            collected[name].extend(_read_log_range(event, name, first, last))
    summary = aggregate_events(collected)
    supply = int(credit.functions.totalSupply().call(block_identifier=end))
    escrow = int(credit.functions.balanceOf(market.address).call(block_identifier=end))
    if _hex(before["hash"]) != _hex(w3.eth.get_block(end)["hash"]):
        raise ValueError("Snapshot block changed during the scan; refresh")
    t = summary["totals"]
    summary.update({"chain_id": int(chain_id), "from_block": start_block, "to_block": end,
                    "observed_head": head, "head_lag_blocks": HEAD_LAG,
                    "block_hash": _hex(before["hash"]), "block_timestamp": int(before["timestamp"]),
                    "credit_address": credit.address, "marketplace_address": market.address,
                    "supply_base_units": supply, "escrow_base_units": escrow,
                    "supply_matches": supply == t["minted"] - t["retired"],
                    "escrow_matches": escrow == t["active_listed"]})
    return summary


def risk_summary(path: Path, split: str | None = None) -> dict:
    """Count unique reports using the exported OR flag, never a guessed score threshold."""
    raw = Path(path).read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not {"report_id", "flag"} <= set(reader.fieldnames or []):
        raise ValueError("Risk CSV must have report_id and flag columns")
    if split is not None and "split" not in reader.fieldnames:
        raise ValueError("Risk CSV has no split column")
    seen, rows, flagged, provenance = set(), 0, 0, set()
    for row in reader:
        report_id = (row.get("report_id") or "").strip()
        if not report_id or report_id in seen:
            raise ValueError("Risk CSV contains an empty/duplicate report_id; do not pool model seeds")
        seen.add(report_id)
        flag = (row.get("flag") or "").strip().lower()
        if flag not in {"0", "1", "false", "true"}:
            raise ValueError("Risk flags must be 0/1 or true/false")
        provenance.add((row.get("run_type", ""), row.get("git_commit", "")))
        if split is None or (row.get("split") or "").strip() == split:
            rows += 1
            flagged += flag in {"1", "true"}
    if len(provenance) > 1:
        raise ValueError("Risk CSV mixes run provenance")
    run_type, commit = next(iter(provenance), ("", ""))
    return {"reports": rows, "flagged": flagged,
            "share": None if rows == 0 else flagged / rows, "split": split or "all",
            "sha256": hashlib.sha256(raw).hexdigest(), "source": str(Path(path)),
            "run_type": run_type or "not embedded", "git_commit": commit or "not embedded"}
