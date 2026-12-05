"""
Shared constants and helpers for the T3/T4 tests (not a test module).

Values follow the Week 4 report, Table 2 set-up: field 5.25 ha (registeredArea 525), season 20261,
report 20 t, evidence e = SHA-256 of the evidence file, price 6.53 TestUSD.

The verifier key is a PUBLIC demo key derived from a fixed text (same as tests/test_signature.py).
Never use it, or any key written in code, on a real network.
"""
import sys
from contextlib import contextmanager
from pathlib import Path

from eth_account import Account
from eth_utils import keccak

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for the greenpaddy package
from greenpaddy.onchain import (  # noqa: E402
    evidence_hash, field_hash, field_season_key, season_code, sign_approval,
)

ZERO = "0x0000000000000000000000000000000000000000"
CREDIT = 10**18                       # 1 credit = 1 t CO2e, 18 decimals
USD = 10**18                          # 1 TestUSD, 18 decimals
DEMO_SALT = "DEMO-SALT-NOT-REAL"
FIELD_ID = "99999/12/457"
FH = field_hash(FIELD_ID, DEMO_SALT)
AREA = 525                            # 5.25 ha in hundredths of a hectare
CAP = AREA * 6 * 10**16               # 31.5 t
SEASON = season_code(2026, "early")   # 20261
SEASON2 = season_code(2026, "mid")    # 20262
REPORT = 20 * CREDIT
EVIDENCE = evidence_hash(b"water_log_99999-12-457_2026-early.csv (test bytes)")
EVIDENCE2 = evidence_hash(b"water_log_99999-12-457_2026-mid.csv (test bytes)")
PRICE = 6_530_000_000_000_000_000     # 6.53 TestUSD per credit
BUYER_FUNDS = 1_000 * USD

VERIFIER = Account.from_key(keccak(text="greenpaddy demo verifier"))
STRANGER = Account.from_key(keccak(text="greenpaddy demo stranger"))


def nonce(i: int) -> bytes:
    return keccak(text=f"approval-{i:04d}")


def cost(amount: int, price: int = PRICE) -> int:
    """Marketplace price rule (interfaces section 3): rounded up."""
    return (amount * price + 10**18 - 1) // 10**18


@contextmanager
def isolated(chain):
    """Snapshot, run the block, restore. Unlike Ape's chain.isolate() (eth-ape 0.8.55), which
    catches and silently drops every exception raised in its block, this lets assertion errors
    and reverts propagate, so a failing property example really fails the test."""
    snap = chain.snapshot()
    try:
        yield
    finally:
        chain.restore(snap)


def args(log) -> dict:
    """Event arguments of a decoded Ape log as a plain dict."""
    return dict(log.event_arguments)
