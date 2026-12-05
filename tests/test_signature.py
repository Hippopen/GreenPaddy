"""
W5-05 signature spike: an approval signed in Python must be accepted by GreenPaddyCredit.approveAndMint,
and any change to what was signed must be rejected.

Run: ape test tests/test_signature.py --network ethereum:local:foundry

The verifier key below is a PUBLIC demo key (derived from a fixed text, as in
docs/week3/onchain_example.py). Never use it, or any key written in code, on a real network.
"""
import sys
from pathlib import Path

import ape
import pytest
from eth_account import Account
from eth_utils import keccak

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for the greenpaddy package
from greenpaddy.onchain import evidence_hash, field_hash, field_season_key, season_code, sign_approval  # noqa: E402

DEMO_SALT = "DEMO-SALT-NOT-REAL"
VERIFIER = Account.from_key(keccak(text="greenpaddy demo verifier"))
STRANGER = Account.from_key(keccak(text="greenpaddy demo stranger"))
CREDIT = 10**18
AREA = 525                                   # 5.25 ha, in hundredths of a hectare -> cap 31.5 t
SEASON = season_code(2026, "early")          # 20261
FH = field_hash("99999/12/457", DEMO_SALT)
EVIDENCE = evidence_hash(b"water_log_99999-12-457_2026-early.csv (test bytes)")
AMOUNT = 25 * CREDIT


@pytest.fixture
def admin(accounts):
    return accounts[0]


@pytest.fixture
def coop(accounts):
    return accounts[1]


@pytest.fixture
def attacker(accounts):
    return accounts[2]


@pytest.fixture
def credit(project, admin, coop):
    c = project.GreenPaddyCredit.deploy(sender=admin)
    c.setVerifier(VERIFIER.address, True, sender=admin)
    c.registerField(FH, coop.address, AREA, sender=admin)
    c.submitReport(FH, SEASON, AMOUNT, EVIDENCE, sender=coop)
    return c


def nonce(i: int) -> bytes:
    return keccak(text=f"approval-{i:04d}")


def sign(credit, chain, amount=AMOUNT, n=nonce(1), key=VERIFIER.key, chain_id=None, contract=None,
         fh=FH, season=SEASON, evidence=EVIDENCE):
    return sign_approval(key, fh, season, amount, evidence, n,
                         chain_id if chain_id is not None else chain.chain_id,
                         contract if contract is not None else credit.address)


def test_python_signature_mints_to_cooperative(credit, chain, coop):
    v, r, s = sign(credit, chain)
    receipt = credit.approveAndMint(FH, SEASON, AMOUNT, EVIDENCE, nonce(1), v, r, s, sender=coop)

    assert credit.balanceOf(coop) == AMOUNT
    assert credit.totalSupply() == AMOUNT
    assert credit.credited(field_season_key(FH, SEASON))
    assert credit.usedNonces(nonce(1)) and credit.usedEvidence(EVIDENCE)
    minted = receipt.decode_logs(credit.CreditsMinted)
    assert len(minted) == 1 and minted[0].verifier == VERIFIER.address and minted[0].amount == AMOUNT


def test_lower_amount_with_same_signature_rejected(credit, chain, coop):
    v, r, s = sign(credit, chain)                 # signed for 25 credits
    with ape.reverts("bad signature"):
        credit.approveAndMint(FH, SEASON, 20 * CREDIT, EVIDENCE, nonce(1), v, r, s, sender=coop)


def test_higher_amount_stops_at_report_check(credit, chain, coop):
    v, r, s = sign(credit, chain, amount=30 * CREDIT)
    with ape.reverts("report mismatch"):          # check 5 comes before the signature check
        credit.approveAndMint(FH, SEASON, 30 * CREDIT, EVIDENCE, nonce(1), v, r, s, sender=coop)


def test_signature_for_other_chain_rejected(credit, chain, coop):
    v, r, s = sign(credit, chain, chain_id=11155111)  # signed for Sepolia, sent on Anvil
    with ape.reverts("bad signature"):
        credit.approveAndMint(FH, SEASON, AMOUNT, EVIDENCE, nonce(1), v, r, s, sender=coop)


def test_signature_for_other_contract_rejected(credit, chain, coop):
    v, r, s = sign(credit, chain, contract="0x00000000000000000000000000000000000C0de1")
    with ape.reverts("bad signature"):
        credit.approveAndMint(FH, SEASON, AMOUNT, EVIDENCE, nonce(1), v, r, s, sender=coop)


def test_untrusted_signer_rejected(credit, chain, coop):
    v, r, s = sign(credit, chain, key=STRANGER.key)
    with ape.reverts("bad signature"):
        credit.approveAndMint(FH, SEASON, AMOUNT, EVIDENCE, nonce(1), v, r, s, sender=coop)


def test_replay_stops_at_already_credited(credit, chain, coop):
    v, r, s = sign(credit, chain)
    credit.approveAndMint(FH, SEASON, AMOUNT, EVIDENCE, nonce(1), v, r, s, sender=coop)
    with ape.reverts("already credited"):         # check 3 comes before the nonce check
        credit.approveAndMint(FH, SEASON, AMOUNT, EVIDENCE, nonce(1), v, r, s, sender=coop)


def test_copied_approval_still_pays_the_cooperative(credit, chain, coop, attacker):
    v, r, s = sign(credit, chain)
    credit.approveAndMint(FH, SEASON, AMOUNT, EVIDENCE, nonce(1), v, r, s, sender=attacker)
    assert credit.balanceOf(coop) == AMOUNT
    assert credit.balanceOf(attacker) == 0


def test_mint_gas_pilot(credit, chain, admin, coop):
    """Pilot only (before m2-freeze): 10 later mints, compared with the Week 4 estimate band."""
    first = sign(credit, chain)
    credit.approveAndMint(FH, SEASON, AMOUNT, EVIDENCE, nonce(1), *first, sender=coop)  # coop's first mint
    gas = []
    for i in range(2, 12):
        season = season_code(2026 + i, "early")
        ev = evidence_hash(f"evidence {i}".encode())
        credit.submitReport(FH, season, 10 * CREDIT, ev, sender=coop)
        v, r, s = sign(credit, chain, amount=10 * CREDIT, n=nonce(i), season=season, evidence=ev)
        receipt = credit.approveAndMint(FH, season, 10 * CREDIT, ev, nonce(i), v, r, s, sender=coop)
        gas.append(receipt.gas_used)
    print("approveAndMint gas, later mints (pilot):", gas)
    # Week 4 estimate for a later mint is about 120,044 gas; H3a allows +-50%.
    assert all(60_022 <= g <= 180_066 for g in gas)
