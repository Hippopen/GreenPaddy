"""
W5-06 smoke tests for the three baseline contracts (experimental controls for T1-03, T1-04, T1-05).

These only check that each control compiles, deploys and behaves as the Week 4 cards describe.
The registered T1-03/T1-04/T1-05 runs are made after the m2-freeze tag (W5-21), not here.

Run: ape test tests/test_baselines.py --network ethereum:local:foundry
The verifier key is a PUBLIC demo key; never use a key written in code on a real network.
"""
import sys
from pathlib import Path

import ape
import pytest
from eth_abi import encode
from eth_account import Account
from eth_account.messages import encode_defunct
from eth_utils import keccak

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for the greenpaddy package
from greenpaddy.onchain import evidence_hash, field_hash, season_code  # noqa: E402

VERIFIER = Account.from_key(keccak(text="greenpaddy demo verifier"))
STRANGER = Account.from_key(keccak(text="greenpaddy demo stranger"))
CREDIT = 10**18
SEASON = season_code(2026, "early")


def sign_baseline_mint(key, to: str, amount: int):
    """BaselineMint's message: keccak256(abi_encode(to, amount)) with the EIP-191 prefix."""
    h = keccak(encode(["address", "uint256"], [to, amount]))
    sig = Account.sign_message(encode_defunct(primitive=h), key)
    return sig.v, sig.r.to_bytes(32, "big"), sig.s.to_bytes(32, "big")


@pytest.fixture
def admin(accounts):
    return accounts[0]


@pytest.fixture
def coop(accounts):
    return accounts[1]


@pytest.fixture
def other(accounts):
    return accounts[2]


# ---------------------------------------------------------------- BaselineMint

def test_baseline_mint_checks_only_the_signature(project, admin, coop, other):
    bm = project.BaselineMint.deploy(sender=admin)
    bm.setVerifier(VERIFIER.address, True, sender=admin)
    v, r, s = sign_baseline_mint(VERIFIER.key, coop.address, 25 * CREDIT)

    bm.mint(coop.address, 25 * CREDIT, v, r, s, sender=other)
    assert bm.balanceOf(coop) == 25 * CREDIT

    # No nonce or once-per-field-season rule: the same approval mints again.
    bm.mint(coop.address, 25 * CREDIT, v, r, s, sender=other)
    assert bm.balanceOf(coop) == 50 * CREDIT

    # The one thing it does check.
    v2, r2, s2 = sign_baseline_mint(STRANGER.key, coop.address, 25 * CREDIT)
    with ape.reverts("bad signature"):
        bm.mint(coop.address, 25 * CREDIT, v2, r2, s2, sender=other)


# ---------------------------------------------------------------- BaselineRetire

def test_baseline_retire_keeps_the_balance(project, admin, coop, other):
    br = project.BaselineRetire.deploy(sender=admin)
    br.mint(coop.address, 100 * CREDIT, sender=admin)

    receipt = br.retire(40 * CREDIT, "Company X 2026", sender=coop)
    assert len(receipt.decode_logs(br.CreditRetired)) == 1
    assert br.balanceOf(coop) == 100 * CREDIT       # nothing burned
    assert br.totalSupply() == 100 * CREDIT

    # The "retired" tonnes can still move and be retired again: the reuse T1-04 counts.
    br.transfer(other.address, 100 * CREDIT, sender=coop)
    br.retire(100 * CREDIT, "Company Y 2026", sender=other)
    assert br.balanceOf(other) == 100 * CREDIT


def test_ours_burns_on_retire_for_comparison(project, chain, admin, coop):
    """Same retire call on GreenPaddyCredit burns the credits (needs a mint through the normal flow)."""
    from greenpaddy.onchain import sign_approval

    c = project.GreenPaddyCredit.deploy(sender=admin)
    c.setVerifier(VERIFIER.address, True, sender=admin)
    fh = field_hash("99999/12/457", "DEMO-SALT-NOT-REAL")
    ev = evidence_hash(b"retire comparison")
    c.registerField(fh, coop.address, 2000, sender=admin)
    c.submitReport(fh, SEASON, 100 * CREDIT, ev, sender=coop)
    n = keccak(text="retire-cmp")
    v, r, s = sign_approval(VERIFIER.key, fh, SEASON, 100 * CREDIT, ev, n, chain.chain_id, c.address)
    c.approveAndMint(fh, SEASON, 100 * CREDIT, ev, n, v, r, s, sender=coop)

    c.retire(40 * CREDIT, "Company X 2026", sender=coop)
    assert c.balanceOf(coop) == 60 * CREDIT
    assert c.totalSupply() == 60 * CREDIT


# ---------------------------------------------------------------- BaselineReport

def test_baseline_report_stores_personal_data(project, admin, coop):
    rep = project.BaselineReport.deploy(sender=admin)
    rep.registerField("99999/12/457", coop.address, 525, sender=admin)
    evidence = bytes(range(256)) * 4                 # 1 KB
    rep.submitReport("99999/12/457", "Nguyen Van A", 10_036_000, 105_788_000, SEASON,
                     25 * CREDIT, evidence, sender=coop)

    key = keccak(encode(["bytes32", "uint256"], [keccak(text="99999/12/457"), SEASON]))
    stored = rep.reports(key)
    assert stored.fieldId == "99999/12/457"           # readable by anyone
    assert stored.ownerName == "Nguyen Van A"
    assert stored.evidence == evidence


def test_report_gas_pilot(project, admin, coop):
    """Pilot only (before m2-freeze): one first report per evidence size, ours vs BaselineReport."""
    ours = project.GreenPaddyCredit.deploy(sender=admin)
    rep = project.BaselineReport.deploy(sender=admin)
    gas = {}
    for i, size in enumerate((256, 1024, 4096)):
        fid = f"99999/12/{460 + i}"
        evidence = bytes([i]) * size
        fh = field_hash(fid, "DEMO-SALT-NOT-REAL")
        ours.registerField(fh, coop.address, 525, sender=admin)
        rep.registerField(fid, coop.address, 525, sender=admin)
        g_ours = ours.submitReport(fh, SEASON, 25 * CREDIT, evidence_hash(evidence), sender=coop).gas_used
        g_base = rep.submitReport(fid, "Nguyen Van A", 10_036_000, 105_788_000, SEASON, 25 * CREDIT,
                                  evidence, sender=coop).gas_used
        gas[size] = (g_ours, g_base)
    print("submitReport gas (pilot), size: (ours, baseline):", gas)
    ours_gas = [g for g, _ in gas.values()]
    assert max(ours_gas) <= 1.01 * min(ours_gas)          # ours stays flat whatever the file size
    assert all(base > ours for ours, base in gas.values())
    ours_1kb, base_1kb = gas[1024]
    assert 1 - ours_1kb / base_1kb >= 0.80                # H3g: at least 80% saving at 1 KB
