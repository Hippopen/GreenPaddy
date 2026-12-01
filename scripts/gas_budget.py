#!/usr/bin/env python3
"""GreenPaddy W4-15: expected gas per function and the Sepolia budget.

The gas numbers here are EXPECTED values from a calculation (EIP-2929 / EIP-2200 /
EIP-3529 opcode costs), not measurements. Replace them with Dat's Anvil pilot
(W4-05) and, later, with the T5 measurements; the budget then updates itself.

Usage:
    python scripts/gas_budget.py                      # default 3 gwei, 2x margin
    python scripts/gas_budget.py --gwei 10 --margin 2
    python scripts/gas_budget.py --rpc https://ethereum-sepolia-rpc.publicnode.com
"""
import argparse
import json
import statistics
import urllib.request

# --- cost constants (Cancun/Prague EVM, same on Anvil and Sepolia) -----------
TX = 21_000            # intrinsic cost of a transaction
COLD_SLOAD = 2_100     # first read of a storage slot in a transaction
SET = 20_000           # SSTORE zero -> non-zero on a warm slot
SET_COLD = SET + COLD_SLOAD
UPDATE_COLD = 2_900 + COLD_SLOAD   # SSTORE non-zero -> non-zero, cold slot
UPDATE_WARM = 2_900
COLD_ACCOUNT = 2_600   # first CALL to another contract in a transaction
ECRECOVER = 3_000
CALL_OVERHEAD = 700    # ABI encode/decode, return-value check of an external call


def log_cost(topics: int, data_bytes: int) -> int:
    """LOG opcode: 375 + 375 per topic (event signature counts as one) + 8 per data byte."""
    return 375 + 375 * topics + 8 * data_bytes


def calldata(nonzero: int, zero: int) -> int:
    return 16 * nonzero + 4 * zero


TRANSFER_EVENT = log_cost(3, 32)          # Transfer(from, to, value)

# --- expected gas per function and configuration -----------------------------
# Each entry: (function, configuration, expected gas, short derivation)
def estimates():
    e = []

    # setVerifier(verifier, allowed)
    base = TX + calldata(25, 43) + COLD_SLOAD + log_cost(2, 32) + 1_000
    e.append(("setVerifier", "add a new key", base + SET_COLD, "admin read + isVerifier 0->1 + VerifierSet"))
    e.append(("setVerifier", "revoke a key", base + UPDATE_COLD - 4_800, "isVerifier 1->0, refund 4,800"))
    e.append(("setVerifier", "re-add a revoked key", base + SET_COLD, "isVerifier 0->1 again"))

    # transferAdmin(newAdmin) (interfaces v0.6): read admin, check non-zero, overwrite, AdminChanged
    ta = TX + calldata(24, 12) + COLD_SLOAD + log_cost(3, 0) + 800
    e.append(("transferAdmin", "to a new address", ta + UPDATE_WARM, "admin x->y + AdminChanged"))
    e.append(("transferAdmin", "back to the previous admin", ta + UPDATE_WARM, "same shape"))
    e.append(("transferAdmin", "to the current admin (no-op)", ta + 100, "SSTORE of the same value"))

    # registerField(fieldHash, cooperative, registeredArea); the v0.6 zero-area check costs ~20 gas
    rf = (TX + calldata(58, 42) + COLD_SLOAD            # admin
          + COLD_SLOAD + SET                            # fieldCooperative read then 0->addr
          + SET_COLD                                    # registeredArea 0->area
          + log_cost(3, 32) + 1_500 + 20)
    for cfg in ("first field of the registry", "10 new fields (each)", "after 100 fields"):
        e.append(("registerField", cfg, rf, "2 new slots + FieldRegistered; HashMap, so flat"))

    # submitReport(fieldHash, season, amount, evidenceHash)
    sr_common = (TX + calldata(80, 52) + 3 * COLD_SLOAD   # fieldCooperative, credited, registeredArea
                 + 300 + log_cost(3, 64) + 2_000)
    e.append(("submitReport", "first report of a field-season", sr_common + 2 * SET_COLD,
              "reportedAmount and reportedEvidence 0->x"))
    e.append(("submitReport", "resubmission, new amount and evidence", sr_common + 2 * UPDATE_COLD,
              "both slots x->y"))
    e.append(("submitReport", "resubmission, same evidence", sr_common + UPDATE_COLD + COLD_SLOAD + 100,
              "evidence slot unchanged (no-op SSTORE)"))

    # approveAndMint(fieldHash, season, amount, evidenceHash, nonce, v, r, s)
    am_common = (TX + calldata(177, 83) + 7 * COLD_SLOAD   # fieldCooperative, credited, reportedAmount,
                                                          # reportedEvidence, usedEvidence, usedNonces, isVerifier
                 + 800 + ECRECOVER + 100                  # keccak, abi_encode, precompile call
                 + 3 * SET                                # credited, usedEvidence, usedNonces 0->1 (warm)
                 + log_cost(3, 128) + TRANSFER_EVENT + 3_000)
    # v0.6 added usedEvidence: one more cold read and one more new slot = +22,100 per mint
    first_coop = am_common + SET_COLD + UPDATE_COLD          # balanceOf[coop] 0->x, totalSupply x->y
    later = am_common + UPDATE_COLD + UPDATE_COLD
    e.append(("approveAndMint", "very first mint of the contract", am_common + 2 * SET_COLD,
              "balanceOf and totalSupply 0->x"))
    e.append(("approveAndMint", "cooperative's first mint", first_coop, "balanceOf[coop] 0->x"))
    for n in (1, 10, 100):
        e.append(("approveAndMint", f"later mint, after {n} earlier mints", later,
                  "balanceOf[coop] x->y; HashMap, so flat in n"))

    # retire(amount, beneficiary: String[64])
    for nbytes in (1, 32, 64):
        words = -(-nbytes // 32)
        data = 4 + 32 * 3 + 32 * words
        nz = 4 + 9 + 1 + 1 + nbytes
        g = (TX + calldata(nz, data - nz) + 2 * UPDATE_COLD           # balanceOf, totalSupply
             + log_cost(2, 96 + 32 * words) + TRANSFER_EVENT + 2_000 + 20 * words)
        e.append(("retire", f"beneficiary of {nbytes} byte(s)", g, "2 updates + CreditRetired + Transfer"))

    # transfer / approve / transferFrom (credit token; TestUSD is the same code shape)
    t_common = TX + calldata(30, 38) + UPDATE_COLD + TRANSFER_EVENT + 1_000
    e.append(("transfer", "to a new holder", t_common + SET_COLD, "recipient 0->x"))
    e.append(("transfer", "to an existing holder", t_common + UPDATE_COLD, "recipient x->y"))
    e.append(("transfer", "whole balance to an existing holder", t_common + UPDATE_COLD - 4_800, "sender x->0, refund"))
    a_common = TX + calldata(30, 38) + log_cost(3, 32) + 800
    e.append(("approve", "new allowance", a_common + SET_COLD, "allowance 0->x"))
    e.append(("approve", "change an allowance", a_common + UPDATE_COLD, "allowance x->y"))
    e.append(("approve", "set allowance to 0", a_common + UPDATE_COLD - 4_800, "allowance x->0, refund"))
    tf_common = TX + calldata(50, 50) + 2 * UPDATE_COLD + TRANSFER_EVENT + 1_000
    e.append(("transferFrom", "to a new holder", tf_common + SET_COLD, "allowance, sender, recipient 0->x"))
    e.append(("transferFrom", "to an existing holder", tf_common + UPDATE_COLD, ""))
    e.append(("transferFrom", "uses the whole allowance", tf_common + UPDATE_COLD - 4_800, "allowance x->0"))

    # TestUSD.mint(to, amount)
    m_common = TX + calldata(30, 38) + COLD_SLOAD + UPDATE_COLD + TRANSFER_EVENT + 800
    e.append(("TestUSD.mint", "to a new holder", m_common + SET_COLD, ""))
    e.append(("TestUSD.mint", "to an existing holder", m_common + UPDATE_COLD, ""))
    e.append(("TestUSD.mint", "very first mint", m_common - UPDATE_COLD + SET_COLD + SET_COLD, "totalSupply 0->x"))

    # list(amount, price): credit.transferFrom(seller -> marketplace) + new listing (3 slots) + counter
    pull_common = COLD_ACCOUNT + CALL_OVERHEAD + 2 * UPDATE_COLD + TRANSFER_EVENT   # allowance, seller balance
    l_common = TX + calldata(20, 48) + pull_common + 3 * SET_COLD + log_cost(3, 64) + 2_500
    e.append(("list", "first listing of the marketplace", l_common + SET_COLD + SET_COLD,
              "escrow balance 0->x, listing counter 0->1"))
    e.append(("list", "later listing", l_common + UPDATE_COLD + UPDATE_COLD, "escrow and counter x->y"))
    e.append(("list", "later listing, seller lists whole balance", l_common + 2 * UPDATE_COLD - 4_800,
              "seller balance x->0, refund"))

    # cancel(listingId): read listing, set amount 0, credit.transfer(seller)
    c = (TX + calldata(5, 31) + 2 * COLD_SLOAD + UPDATE_WARM - 4_800
         + COLD_ACCOUNT + CALL_OVERHEAD + 2 * UPDATE_COLD + TRANSFER_EVENT + log_cost(2, 0) + 2_000)
    e.append(("cancel", "untouched listing", c, "refund for amount x->0"))
    e.append(("cancel", "partly sold listing", c, "same shape"))
    e.append(("cancel", "last listing (escrow balance -> 0)", c - 4_800, "second refund"))

    # buy(listingId, amount): lock, read listing, update amount, TestUSD.transferFrom, credit.transfer
    # cost = (amount * price + 10**18 - 1) // 10**18 (rounded up, v0.6): ~20 gas more than rounding down
    b_common = (TX + calldata(15, 53) + 300 + 20 + 3 * COLD_SLOAD
                + COLD_ACCOUNT + CALL_OVERHEAD + 2 * UPDATE_COLD + TRANSFER_EVENT     # TestUSD: allowance, buyer
                + COLD_ACCOUNT + CALL_OVERHEAD + UPDATE_COLD + TRANSFER_EVENT         # credit: escrow balance
                + log_cost(3, 64) + 3_000)
    e.append(("buy", "partial fill, new buyer, seller's first sale",
              b_common + UPDATE_WARM + SET_COLD + SET_COLD, "seller TestUSD and buyer credits 0->x"))
    e.append(("buy", "partial fill, repeat buyer and seller", b_common + UPDATE_WARM + 2 * UPDATE_COLD, ""))
    e.append(("buy", "full fill, repeat buyer and seller", b_common + UPDATE_WARM + 2 * UPDATE_COLD - 4_800,
              "listing amount x->0, refund"))
    return e


# --- Sepolia budget ----------------------------------------------------------
def pick(est, fn, cfg_start):
    for f, c, g, _ in est:
        if f == fn and c.startswith(cfg_start):
            return g
    raise KeyError((fn, cfg_start))


DEPLOY_SET = 3_100_000   # credit 1.6M + marketplace 0.8M + TestUSD 0.7M (expected)
T6_RUNS = 3              # Loc's T6-01: 3 end-to-end runs on Sepolia (Week 6)


def full_flow(est):
    """One T6-01 flow after deployment: setVerifier, registerField, TestUSD.mint, submitReport,
    approveAndMint, credit approve, list, TestUSD approve, buy, retire (upper configurations)."""
    return (pick(est, "setVerifier", "add") + pick(est, "registerField", "10 new")
            + pick(est, "TestUSD.mint", "very first") + pick(est, "submitReport", "first")
            + pick(est, "approveAndMint", "very first") + 2 * pick(est, "approve", "new")
            + pick(est, "list", "first") + pick(est, "buy", "partial fill, new buyer")
            + pick(est, "retire", "beneficiary of 64"))


def budget(est):
    sr = pick(est, "submitReport", "first")
    am = pick(est, "approveAndMint", "cooperative's first")      # upper value used for every mint
    by = pick(est, "buy", "partial fill, new buyer")             # upper value used for every buy
    rt = pick(est, "retire", "beneficiary of 64")
    rf = pick(est, "registerField", "10 new")
    ls = pick(est, "list", "first")
    ap = pick(est, "approve", "new")
    mt = pick(est, "TestUSD.mint", "very first")
    sv = pick(est, "setVerifier", "add")
    ff = full_flow(est)
    rows = [
        ("Latency runs (T5)", "30 x (submitReport + approveAndMint + buy + retire)", 30 * (sr + am + by + rt)),
        ("Set-up for latency runs", "1 setVerifier + 30 registerField + 30 list + 30 credit approve "
         "+ 3 TestUSD mint + 3 TestUSD approve", sv + 30 * (rf + ls + ap) + 3 * (mt + ap)),
        ("Deployments", "3 contracts x 2 attempts (credit 1.6M, marketplace 0.8M, TestUSD 0.7M)", 2 * DEPLOY_SET),
        ("T4 re-runs on Sepolia", "37 attack cases ~60k each", 37 * 60_000),
        ("T6 end-to-end on Sepolia (Loc)", f"{T6_RUNS} full flows, each on a fresh deployment as T6-01 sets up: "
         f"{T6_RUNS} x (3.10M deploy + {ff / 1e6:.2f}M flow)", T6_RUNS * (DEPLOY_SET + ff)),
    ]
    return rows


def sepolia_fees(rpc):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_feeHistory",
                       "params": ["0x400", "latest", [50, 90]]}).encode()
    req = urllib.request.Request(rpc, body, {"Content-Type": "application/json",
                                             "User-Agent": "gas-budget-script"})
    d = json.load(urllib.request.urlopen(req, timeout=20))["result"]
    base = [int(x, 16) for x in d["baseFeePerGas"]]
    p50 = [int(r[0], 16) for r in d["reward"]]
    p90 = [int(r[1], 16) for r in d["reward"]]
    return {
        "blocks": len(d["reward"]), "oldest_block": int(d["oldestBlock"], 16),
        "base_median_gwei": statistics.median(base) / 1e9, "base_max_gwei": max(base) / 1e9,
        "tip_p50_median_gwei": statistics.median(p50) / 1e9, "tip_p90_max_gwei": max(p90) / 1e9,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gwei", type=float, default=3.0, help="assumed effective gas price")
    ap.add_argument("--margin", type=float, default=2.0, help="safety factor")
    ap.add_argument("--rpc", help="Sepolia RPC URL to read the current fee history")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    est = estimates()
    rows = budget(est)
    total = sum(r[2] for r in rows)
    out = {"estimates": est, "budget_rows": rows, "total_gas": total,
           "gwei": a.gwei, "margin": a.margin,
           "eth": total * a.gwei / 1e9, "eth_with_margin": total * a.gwei / 1e9 * a.margin}
    if a.rpc:
        out["fees"] = sepolia_fees(a.rpc)
    if a.json:
        print(json.dumps(out, indent=1))
        return
    print(f"{'function':16} {'configuration':45} {'gas':>8}")
    for f, c, g, _ in est:
        print(f"{f:16} {c:45} {g:>8,}")
    print()
    for item, calc, g in rows:
        print(f"{item:40} {g/1e6:6.2f}M  {calc}")
    print(f"{'Total':40} {total/1e6:6.2f}M gas x {a.gwei} gwei = {out['eth']:.3f} ETH;"
          f" x {a.margin} margin = {out['eth_with_margin']:.3f} SepoliaETH")
    if a.rpc:
        print("Sepolia fees:", out["fees"])


if __name__ == "__main__":
    main()
