"""
Fixtures for the T3 functional and T4 security tests (W5-13, W5-22).

Every test starts from the same deployed state (Ape isolates each test with a chain snapshot):
TestUSD, GreenPaddyCredit and Marketplace deployed by the admin, the demo verifier set, one field
(5.25 ha) registered to cooperative A, and 1,000 TestUSD given to the buyer.

Test modules that define their own fixtures with the same names (test_signature.py,
test_baselines.py) keep their own: pytest uses the closest definition.
"""
import subprocess
from datetime import date
from pathlib import Path

import ape
import pytest

from gp_helpers import (
    AREA, BUYER_FUNDS, EVIDENCE, EVIDENCE2, FH, REPORT, SEASON, SEASON2, VERIFIER,
    field_season_key, nonce, sign_approval,
)

ROOT = Path(__file__).resolve().parents[1]


def _git(*cmd):
    try:
        return subprocess.check_output(["git", *cmd], cwd=ROOT, text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return ""


@pytest.fixture(scope="session", autouse=True)
def run_metadata(record_testsuite_property):
    """Write commit, run type and network into the JUnit file, so every result is traceable.
    A run is "final" only from a clean checkout of the m2-freeze tag on Anvil; anything else is a pilot."""
    commit = _git("rev-parse", "--short=7", "HEAD") or "unknown"
    dirty = bool(_git("status", "--porcelain", "--untracked-files=no"))
    frozen = "m2-freeze" in _git("tag", "--points-at", "HEAD").split()
    try:
        p = ape.chain.provider
        anvil = p.name == "foundry"
        network = f"{p.network.ecosystem.name}:{p.network.name}:{p.name} (chain {ape.chain.chain_id})"
    except Exception:
        anvil, network = False, "unknown"
    record_testsuite_property("git_commit", commit + ("-dirty" if dirty else ""))
    record_testsuite_property("run_type", "final" if frozen and not dirty and anvil else "pilot")
    record_testsuite_property("run_date", date.today().isoformat())
    record_testsuite_property("network", network)


# ---------------------------------------------------------------- accounts

@pytest.fixture
def admin(accounts):
    return accounts[0]


@pytest.fixture
def coop(accounts):
    """Cooperative A, owner of the registered field."""
    return accounts[1]


@pytest.fixture
def coop_b(accounts):
    """Cooperative B, owns no field."""
    return accounts[2]


@pytest.fixture
def buyer(accounts):
    return accounts[3]


@pytest.fixture
def holder_c(accounts):
    """Account C, receiver in transfer tests."""
    return accounts[4]


@pytest.fixture
def spender(accounts):
    """Account S, spender in approve/transferFrom tests."""
    return accounts[5]


@pytest.fixture
def attacker(accounts):
    return accounts[6]


@pytest.fixture
def new_admin(accounts):
    """Account D, receives the admin role in T3-18/T3-19."""
    return accounts[7]


# ---------------------------------------------------------------- contracts

@pytest.fixture
def usd(project, admin, buyer):
    token = project.TestUSD.deploy(sender=admin)
    token.mint(buyer.address, BUYER_FUNDS, sender=admin)
    return token


@pytest.fixture
def credit(project, admin, coop):
    c = project.GreenPaddyCredit.deploy(sender=admin)
    c.setVerifier(VERIFIER.address, True, sender=admin)
    c.registerField(FH, coop.address, AREA, sender=admin)
    return c


@pytest.fixture
def market(project, admin, credit, usd):
    return project.Marketplace.deploy(credit.address, usd.address, sender=admin)


# ---------------------------------------------------------------- helpers

@pytest.fixture
def sign(chain, credit):
    """sign(amount, evidence, nonce, season=..., fh=..., key=...) -> (v, r, s) for approveAndMint."""
    def _sign(amount, evidence, n, season=SEASON, fh=FH, key=VERIFIER.key, chain_id=None, contract=None):
        return sign_approval(key, fh, season, amount, evidence, n,
                             chain.chain_id if chain_id is None else chain_id,
                             credit.address if contract is None else contract)
    return _sign


@pytest.fixture
def mint(credit, coop, sign):
    """Report and mint through the normal flow; returns the approveAndMint receipt."""
    def _mint(amount=REPORT, season=SEASON, evidence=EVIDENCE, n=None, fh=FH, sender=None,
              approve=None):
        n = nonce(season) if n is None else n
        credit.submitReport(fh, season, amount, evidence, sender=coop)
        approved = amount if approve is None else approve
        v, r, s = sign(approved, evidence, n, season=season, fh=fh)
        return credit.approveAndMint(fh, season, approved, evidence, n, v, r, s,
                                     sender=sender or coop)
    return _mint


@pytest.fixture
def snapshot(credit, usd, market, accounts):
    """Read every value a revert could change (balances, allowances, listings, mappings)."""
    def _snapshot(extra_fields=(), extra_keys=(), extra_evidence=(), extra_nonces=()):
        holders = [a.address for a in list(accounts)[:8]] + [market.address, VERIFIER.address]
        fields = [FH, *extra_fields]
        keys = [field_season_key(FH, s) for s in (SEASON, SEASON2)] + list(extra_keys)
        evidence = [EVIDENCE, EVIDENCE2, *extra_evidence]
        nonces = [nonce(SEASON), nonce(SEASON2), *extra_nonces]
        next_id = market.nextListingId()
        listing_rows = []
        for i in range(0, next_id + 1):
            row = market.listings(i)
            listing_rows.append((row.seller, row.amount, row.price))
        return {
            "credit_admin": credit.admin(),
            "credit_supply": credit.totalSupply(),
            "credit_balances": [credit.balanceOf(h) for h in holders],
            "credit_allowances": [credit.allowance(o, s) for o in holders for s in holders],
            "verifiers": [credit.isVerifier(h) for h in holders],
            "fields": [(credit.fieldCooperative(f), credit.registeredArea(f)) for f in fields],
            "keys": [(credit.credited(k), credit.reportedAmount(k), credit.reportedEvidence(k))
                     for k in keys],
            "used_evidence": [credit.usedEvidence(e) for e in evidence],
            "used_nonces": [credit.usedNonces(n) for n in nonces],
            "usd_admin": usd.admin(),
            "usd_supply": usd.totalSupply(),
            "usd_balances": [usd.balanceOf(h) for h in holders],
            "usd_allowances": [usd.allowance(o, s) for o in holders for s in holders],
            "next_listing": next_id,
            "listings": listing_rows,
        }
    return _snapshot


@pytest.fixture
def rejects(snapshot):
    """rejects(message, call, **snapshot_kwargs): the call reverts with exactly `message`
    and every value read by `snapshot` is unchanged (H3b: no state change after a revert)."""
    def _rejects(message, call, **kw):
        before = snapshot(**kw)
        with ape.reverts(message):
            call()
        after = snapshot(**kw)
        assert after == before, "state changed after a revert"
    return _rejects
