"""
T4 security tests (W5-22): Week 4 report, Section D.

Core cards (must be blocked): T4-01 to T4-06 and T4-11 to T4-13.
Edge-of-design cards done here: T4-07 (leaked verifier key) and T4-10 (compromised admin).
T4-08 and T4-09 (Đạt) are in tests/test_t4_design_limits.py.

Property tests use Hypothesis with max_examples=200, deadline=None, no example database (so a run
never replays examples from an earlier run) and a fixed seed passed on the command line
(--hypothesis-seed=20261125, see scripts/run_chain_tests.sh). Each example runs inside a chain
snapshot that is restored afterwards (gp_helpers.isolated, not Ape's chain.isolate(), which
silently drops assertion errors), so it starts from the same state. The number of examples
actually run is written into the JUnit file (record_property "examples").

Run (Anvil):  ape test tests/test_T4_security.py --network ethereum:local:foundry --hypothesis-seed=20261125
T4-06 needs Anvil (real ordering of pending transactions by tip); it is skipped on other providers.
"""
import ape
import pytest
from eth_utils import keccak, to_checksum_address
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from gp_helpers import (
    AREA, CAP, CREDIT, DEMO_SALT, EVIDENCE, EVIDENCE2, FH, PRICE, REPORT, SEASON, SEASON2, STRANGER,
    VERIFIER, ZERO, args, cost, field_hash, field_season_key, isolated, nonce,
)
from greenpaddy.onchain import canonical_field_id, sign_approval

KEY = field_season_key(FH, SEASON)
KEY2 = field_season_key(FH, SEASON2)

PROPERTY = settings(
    max_examples=200,
    deadline=None,
    database=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)


class Counter:
    """Counts the examples Hypothesis really ran, for the "200/200" claim."""
    def __init__(self):
        self.n = 0


@pytest.fixture
def examples(record_property):
    c = Counter()
    yield c
    record_property("examples", c.n)


# ================================================================ T4-01 replay and nonce reuse

def test_T4_01_replayed_signature_rejected(credit, coop, sign, rejects):
    credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop)
    v, r, s = sign(REPORT, EVIDENCE, nonce(1))
    credit.approveAndMint(FH, SEASON, REPORT, EVIDENCE, nonce(1), v, r, s, sender=coop)
    assert credit.balanceOf(coop) == REPORT
    # The same approval again stops at check 3, before the nonce check.
    rejects("already credited",
            lambda: credit.approveAndMint(FH, SEASON, REPORT, EVIDENCE, nonce(1), v, r, s, sender=coop),
            extra_nonces=[nonce(1)])


def test_T4_01_reused_nonce_rejected(credit, coop, sign, rejects):
    credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop)
    v, r, s = sign(REPORT, EVIDENCE, nonce(1))
    credit.approveAndMint(FH, SEASON, REPORT, EVIDENCE, nonce(1), v, r, s, sender=coop)
    # Second field-season, new evidence (with e1 it would stop at "evidence used"), old nonce.
    credit.submitReport(FH, SEASON2, REPORT, EVIDENCE2, sender=coop)
    v, r, s = sign(REPORT, EVIDENCE2, nonce(1), season=SEASON2)
    rejects("nonce used",
            lambda: credit.approveAndMint(FH, SEASON2, REPORT, EVIDENCE2, nonce(1), v, r, s, sender=coop),
            extra_nonces=[nonce(1)])
    # A fresh nonce mints.
    v, r, s = sign(REPORT, EVIDENCE2, nonce(2), season=SEASON2)
    credit.approveAndMint(FH, SEASON2, REPORT, EVIDENCE2, nonce(2), v, r, s, sender=coop)
    assert credit.balanceOf(coop) == 2 * REPORT


@PROPERTY
@given(n1=st.binary(min_size=32, max_size=32), n2=st.binary(min_size=32, max_size=32))
def test_T4_01_nonce_property(chain, credit, coop, sign, examples, n1, n2):
    assume(n1 != n2)
    examples.n += 1
    with isolated(chain):
        credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop)
        a1 = sign(REPORT, EVIDENCE, n1)
        credit.approveAndMint(FH, SEASON, REPORT, EVIDENCE, n1, *a1, sender=coop)          # 1) mints
        assert credit.balanceOf(coop) == REPORT
        with ape.reverts("already credited"):                                               # 2) replay
            credit.approveAndMint(FH, SEASON, REPORT, EVIDENCE, n1, *a1, sender=coop)
        credit.submitReport(FH, SEASON2, REPORT, EVIDENCE2, sender=coop)
        a2 = sign(REPORT, EVIDENCE2, n1, season=SEASON2)
        with ape.reverts("nonce used"):                                                     # 3) same n1
            credit.approveAndMint(FH, SEASON2, REPORT, EVIDENCE2, n1, *a2, sender=coop)
        assert credit.totalSupply() == REPORT and credit.balanceOf(coop) == REPORT
        a3 = sign(REPORT, EVIDENCE2, n2, season=SEASON2)
        credit.approveAndMint(FH, SEASON2, REPORT, EVIDENCE2, n2, *a3, sender=coop)          # 4) fresh n2
        assert credit.totalSupply() == 2 * REPORT


# ================================================================ T4-02 same plot, two cooperatives

def test_T4_02_duplicate_field_rejected(credit, admin, coop, coop_b, rejects):
    # The admin script receives B's spelling of A's plot and canonicalises it first.
    assert canonical_field_id(" 99999/012/0457 ") == "99999/12/457"
    h_b = field_hash(" 99999/012/0457 ", DEMO_SALT)
    assert h_b == FH
    rejects("field exists", lambda: credit.registerField(h_b, coop_b.address, AREA, sender=admin))
    assert credit.fieldCooperative(FH) == coop.address


def test_T4_02_report_only_by_field_cooperative(credit, coop, coop_b, rejects):
    rejects("not cooperative", lambda: credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop_b))
    assert credit.fieldCooperative(FH) == coop.address


@PROPERTY
@given(caller=st.integers(min_value=0, max_value=9),
       function=st.sampled_from(["registerField", "setVerifier", "submitReport", "TestUSD.mint"]),
       salt=st.binary(min_size=32, max_size=32))
def test_T4_02_access_control_property(chain, accounts, credit, usd, admin, coop, examples,
                                       caller, function, salt):
    """A call succeeds exactly when the caller holds the role; otherwise the exact role message.
    Callers: the 10 Ape test accounts (0 admin, 1 coop A, 2 coop B, 3 buyer, 4-9 no role)."""
    examples.n += 1
    who = accounts[caller]
    with isolated(chain):
        if function == "registerField":
            ok, msg = who == admin, "not admin"
            call = lambda: credit.registerField(keccak(salt), coop.address, AREA, sender=who)  # noqa: E731
        elif function == "setVerifier":
            ok, msg = who == admin, "not admin"
            call = lambda: credit.setVerifier(to_checksum_address(keccak(salt)[:20]), True, sender=who)  # noqa: E731
        elif function == "submitReport":
            ok, msg = who == coop, "not cooperative"
            call = lambda: credit.submitReport(FH, SEASON, REPORT, keccak(salt), sender=who)  # noqa: E731
        else:
            ok, msg = who == admin, "not admin"
            call = lambda: usd.mint(who.address, CREDIT, sender=who)  # noqa: E731
        if ok:
            call()
        else:
            with ape.reverts(msg):
                call()
        assert credit.fieldCooperative(FH) == coop.address and credit.admin() == admin.address


# ================================================================ T4-03 cap boundary

def test_T4_03_report_at_cap_accepted(credit, coop):
    receipt = credit.submitReport(FH, SEASON, CAP, EVIDENCE, sender=coop)
    assert credit.reportedAmount(KEY) == 31_500_000_000_000_000_000
    assert len(receipt.decode_logs(credit.ReportSubmitted)) == 1


def test_T4_03_report_over_cap_rejected(credit, coop, rejects):
    rejects("over cap", lambda: credit.submitReport(FH, SEASON, CAP + 1, EVIDENCE, sender=coop))
    assert credit.reportedAmount(KEY) == 0


@st.composite
def area_amount(draw):
    area = draw(st.integers(min_value=1, max_value=100_000))       # 0.01 to 1,000 ha
    cap = area * 6 * 10**16
    kind = draw(st.sampled_from(["cap", "cap-1", "cap+1", "uniform"]))
    amount = {"cap": cap, "cap-1": cap - 1, "cap+1": cap + 1}.get(kind)
    if amount is None:
        amount = draw(st.integers(min_value=1, max_value=2 * cap))
    return area, amount


@PROPERTY
@given(pair=area_amount(), salt=st.binary(min_size=32, max_size=32))
def test_T4_03_cap_property(chain, credit, admin, coop, examples, pair, salt):
    area, amount = pair
    examples.n += 1
    h = keccak(salt)
    key = field_season_key(h, SEASON)
    with isolated(chain):
        credit.registerField(h, coop.address, area, sender=admin)
        if amount <= area * 6 * 10**16:                              # the Python rule
            credit.submitReport(h, SEASON, amount, EVIDENCE, sender=coop)
            assert credit.reportedAmount(key) == amount
        else:
            with ape.reverts("over cap"):
                credit.submitReport(h, SEASON, amount, EVIDENCE, sender=coop)
            assert credit.reportedAmount(key) == 0


# ================================================================ T4-04 reentrancy through the payment token

@pytest.mark.parametrize("variant", ["bubble", "swallow"])
def test_T4_04_reentrancy_blocked(project, admin, credit, coop, attacker, mint, variant):
    evil = project.MaliciousToken.deploy(sender=admin)
    market = project.Marketplace.deploy(credit.address, evil.address, sender=admin)
    mint()                                                          # coop A: 20 credits
    credit.approve(market.address, 10 * CREDIT, sender=coop)
    market.list(10 * CREDIT, PRICE, sender=coop)                    # listing 1: 10 credits
    evil.mint(attacker.address, 1_000 * CREDIT, sender=attacker)
    evil.approve(market.address, 1_000 * CREDIT, sender=attacker)
    evil.arm(market.address, 1, 1 * CREDIT, variant == "swallow", sender=attacker)

    def state():
        return (credit.balanceOf(attacker), credit.balanceOf(market), credit.balanceOf(coop),
                market.listings(1).amount, evil.balanceOf(coop), evil.balanceOf(attacker))

    before = state()
    if variant == "bubble":
        # Only the revert matters: its message comes from the lock and depends on the Vyper version.
        with pytest.raises(ape.exceptions.ContractLogicError):
            market.buy(1, 4 * CREDIT, sender=attacker)
        assert state() == before
        assert market.listings(1).amount == 10 * CREDIT and credit.balanceOf(market) == 10 * CREDIT
    else:
        market.buy(1, 4 * CREDIT, sender=attacker)
        assert evil.reentryAttempted() and not evil.innerCallSucceeded()
        assert credit.balanceOf(attacker) == 4 * CREDIT              # one sale, never two
        assert market.listings(1).amount == 6 * CREDIT
        assert credit.balanceOf(market) == 6 * CREDIT
        assert evil.balanceOf(coop) == cost(4 * CREDIT)


# ================================================================ T4-05 signature bound to chain and contract

@PROPERTY
@given(other_chain=st.integers(min_value=1, max_value=2**32 - 1))
def test_T4_05_signature_bound_to_chain(chain, credit, coop, examples, other_chain):
    assume(other_chain != chain.chain_id)
    examples.n += 1
    with isolated(chain):
        credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop)   # checks 1-7 pass
        v, r, s = sign_approval(VERIFIER.key, FH, SEASON, REPORT, EVIDENCE, nonce(1), other_chain,
                                credit.address)
        with ape.reverts("bad signature"):
            credit.approveAndMint(FH, SEASON, REPORT, EVIDENCE, nonce(1), v, r, s, sender=coop)
        assert not credit.credited(KEY) and credit.totalSupply() == 0


def test_T4_05_signature_bound_to_contract(project, admin, credit, coop, sign, rejects):
    twin = project.GreenPaddyCredit.deploy(sender=admin)              # a second, real deployment
    credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop)
    v, r, s = sign(REPORT, EVIDENCE, nonce(1), contract=twin.address)
    rejects("bad signature",
            lambda: credit.approveAndMint(FH, SEASON, REPORT, EVIDENCE, nonce(1), v, r, s, sender=coop))
    assert not credit.credited(KEY)


# ================================================================ T4-06 front-running a pending approval

def test_T4_06_frontrun_approval_cannot_redirect_credits(chain, credit, coop, attacker, sign):
    if chain.provider.name != "foundry":
        pytest.skip("needs Anvil: pending transactions ordered by tip (automine off)")
    credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop)
    v, r, s = sign(REPORT, EVIDENCE, nonce(1))
    data = credit.approveAndMint.encode_input(FH, SEASON, REPORT, EVIDENCE, nonce(1), v, r, s)
    w3 = chain.provider.web3
    gwei = 10**9

    def tx(sender, tip):
        return {"from": sender.address, "to": credit.address, "data": "0x" + bytes(data).hex(),
                "gas": 300_000, "maxPriorityFeePerGas": tip, "maxFeePerGas": 100 * gwei,
                "chainId": chain.chain_id}

    chain.provider.auto_mine = False
    try:
        honest = w3.eth.send_transaction(tx(coop, 1 * gwei))           # the DApp's transaction
        copied = w3.eth.send_transaction(tx(attacker, 10 * gwei))      # copied from the mempool
        chain.mine(1)
    finally:
        chain.provider.auto_mine = True
    r_honest = w3.eth.get_transaction_receipt(honest)
    r_copied = w3.eth.get_transaction_receipt(copied)

    assert r_copied["blockNumber"] == r_honest["blockNumber"]
    assert r_copied["transactionIndex"] < r_honest["transactionIndex"]  # higher tip goes first
    assert r_copied["status"] == 1 and r_honest["status"] == 0          # DApp's: already credited
    assert credit.balanceOf(coop) == REPORT                              # credits still reach A
    assert credit.balanceOf(attacker) == 0
    print(f"T4-06: attacker paid {r_copied['gasUsed']} gas; honest relayer lost {r_honest['gasUsed']} gas")


# ================================================================ T4-07 leaked verifier key (design limit)

def test_T4_07_leaked_verifier_key_limits(credit, admin, coop, attacker, rejects):
    k = VERIFIER.key                                                  # what the attacker holds
    credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop)    # public report R1: 20 t
    chain_id = credit.provider.chain_id

    def approval(amount, season, n):
        return sign_approval(k, FH, season, amount, EVIDENCE, n, chain_id, credit.address)

    # Above the public report: report mismatch.
    a = approval(25 * CREDIT, SEASON, nonce(1))
    rejects("report mismatch",
            lambda: credit.approveAndMint(FH, SEASON, 25 * CREDIT, EVIDENCE, nonce(1), *a, sender=attacker))
    # A field-season nobody reported: no report.
    a = approval(10 * CREDIT, SEASON2, nonce(2))
    rejects("no report",
            lambda: credit.approveAndMint(FH, SEASON2, 10 * CREDIT, EVIDENCE, nonce(2), *a, sender=attacker))
    # Up to the public report: minted, but to cooperative A, never to the attacker.
    a = approval(REPORT, SEASON, nonce(3))
    credit.approveAndMint(FH, SEASON, REPORT, EVIDENCE, nonce(3), *a, sender=attacker)
    assert credit.balanceOf(coop) == REPORT and credit.balanceOf(attacker) == 0

    # Signed before the revocation, for the next (honest) report.
    credit.submitReport(FH, SEASON2, 10 * CREDIT, EVIDENCE2, sender=coop)
    pre = sign_approval(k, FH, SEASON2, 10 * CREDIT, EVIDENCE2, nonce(4), chain_id, credit.address)
    receipt = credit.setVerifier(VERIFIER.address, False, sender=admin)
    assert [args(l) for l in receipt.decode_logs(credit.VerifierSet)] == [
        {"verifier": VERIFIER.address, "allowed": False}]
    post = sign_approval(k, FH, SEASON2, 10 * CREDIT, EVIDENCE2, nonce(5), chain_id, credit.address)
    rejects("bad signature",
            lambda: credit.approveAndMint(FH, SEASON2, 10 * CREDIT, EVIDENCE2, nonce(5), *post, sender=attacker))
    rejects("bad signature",
            lambda: credit.approveAndMint(FH, SEASON2, 10 * CREDIT, EVIDENCE2, nonce(4), *pre, sender=coop))
    assert credit.totalSupply() == REPORT                             # never above the public report


# ================================================================ T4-10 compromised admin key (design limit)

def test_T4_10_admin_actions_are_auditable(credit, admin, attacker):
    """The stolen admin key can create credits from nothing; every step leaves a public event."""
    published_verifiers = {VERIFIER.address}
    published_admins = {admin.address}
    x = attacker                                                      # address the attacker controls
    fake = keccak(text="fake field")
    admin_receipts = [
        credit.registerField(fake, x.address, 100_000, sender=admin),   # 1,000 ha
        credit.setVerifier(STRANGER.address, True, sender=admin),       # attacker's key K
        credit.transferAdmin(x.address, sender=admin),
    ]
    credit.submitReport(fake, SEASON, 6_000 * CREDIT, EVIDENCE, sender=x)   # exactly the cap
    v, r, s = sign_approval(STRANGER.key, fake, SEASON, 6_000 * CREDIT, EVIDENCE, nonce(1),
                            credit.provider.chain_id, credit.address)
    credit.approveAndMint(fake, SEASON, 6_000 * CREDIT, EVIDENCE, nonce(1), v, r, s, sender=x)
    assert credit.balanceOf(x) == 6_000 * CREDIT                      # the design cannot stop this

    events = []
    for rc in admin_receipts:
        events += [("FieldRegistered", args(l)) for l in rc.decode_logs(credit.FieldRegistered)]
        events += [("VerifierSet", args(l)) for l in rc.decode_logs(credit.VerifierSet)]
        events += [("AdminChanged", args(l)) for l in rc.decode_logs(credit.AdminChanged)]
    assert len(events) == len(admin_receipts)                         # 100 % of admin actions auditable

    # Off-chain monitor: compare the events with the published lists.
    flagged = {e["verifier"] for name, e in events if name == "VerifierSet"
               and e["allowed"] and e["verifier"] not in published_verifiers}
    flagged |= {e["newAdmin"] for name, e in events if name == "AdminChanged"
                and e["newAdmin"] not in published_admins}
    assert flagged == {STRANGER.address, x.address}
    blocks = {rc.block_number for rc in admin_receipts}
    print(f"T4-10: monitor flags {sorted(flagged)} from blocks {sorted(blocks)}")


def test_T4_10_admin_rotation(credit, admin, new_admin, rejects):
    """Variant 3: the real admin rotates to a safe key first; the stolen key is then useless."""
    receipt = credit.transferAdmin(new_admin.address, sender=admin)
    assert len(receipt.decode_logs(credit.AdminChanged)) == 1
    rejects("not admin", lambda: credit.setVerifier(STRANGER.address, True, sender=admin))
    rejects("not admin", lambda: credit.transferAdmin(admin.address, sender=admin))
    assert credit.admin() == new_admin.address


# ================================================================ T4-11 same evidence for two field-seasons

def test_T4_11_duplicate_evidence_rejected(credit, admin, coop, sign, rejects):
    f2 = field_hash("99999/12/458", DEMO_SALT)
    credit.registerField(f2, coop.address, AREA, sender=admin)
    credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop)
    credit.submitReport(f2, SEASON, 18 * CREDIT, EVIDENCE, sender=coop)   # stored: no evidence check here
    v, r, s = sign(REPORT, EVIDENCE, nonce(1))
    credit.approveAndMint(FH, SEASON, REPORT, EVIDENCE, nonce(1), v, r, s, sender=coop)
    assert credit.usedEvidence(EVIDENCE)
    v, r, s = sign(18 * CREDIT, EVIDENCE, nonce(2), fh=f2)
    k2 = field_season_key(f2, SEASON)
    rejects("evidence used",
            lambda: credit.approveAndMint(f2, SEASON, 18 * CREDIT, EVIDENCE, nonce(2), v, r, s, sender=coop),
            extra_fields=[f2], extra_keys=[k2], extra_nonces=[nonce(1), nonce(2)])
    assert not credit.credited(k2) and credit.balanceOf(coop) == REPORT


@PROPERTY
@given(e=st.binary(min_size=32, max_size=32),
       seasons=st.tuples(st.integers(2019, 2030), st.integers(1, 3), st.integers(2019, 2030), st.integers(1, 3)),
       second_field=st.booleans(),
       amounts=st.tuples(st.integers(1, 31), st.integers(1, 31)))
def test_T4_11_evidence_property(chain, credit, admin, coop, examples, e, seasons, second_field, amounts):
    s1 = seasons[0] * 10 + seasons[1]
    s2 = seasons[2] * 10 + seasons[3]
    f2 = field_hash("99999/12/458", DEMO_SALT) if second_field else FH
    assume((f2, s2) != (FH, s1))
    examples.n += 1
    a1, a2 = amounts[0] * CREDIT, amounts[1] * CREDIT
    cid = chain.chain_id
    with isolated(chain):
        if second_field:
            credit.registerField(f2, coop.address, AREA, sender=admin)
        credit.submitReport(FH, s1, a1, e, sender=coop)
        credit.submitReport(f2, s2, a2, e, sender=coop)
        sig1 = sign_approval(VERIFIER.key, FH, s1, a1, e, nonce(1), cid, credit.address)
        credit.approveAndMint(FH, s1, a1, e, nonce(1), *sig1, sender=coop)
        sig2 = sign_approval(VERIFIER.key, f2, s2, a2, e, nonce(2), cid, credit.address)
        with ape.reverts("evidence used"):
            credit.approveAndMint(f2, s2, a2, e, nonce(2), *sig2, sender=coop)
        assert credit.balanceOf(coop) == a1 and credit.totalSupply() == a1
        assert not credit.credited(field_season_key(f2, s2))


# ================================================================ T4-12 resale or reuse of retired credits

def give_buyer(credit, coop, buyer, mint, amount):
    mint(amount=amount)
    credit.transfer(buyer.address, amount, sender=coop)


def test_T4_12_retired_credits_cannot_move(credit, market, coop, buyer, holder_c, mint, rejects):
    give_buyer(credit, coop, buyer, mint, 25 * CREDIT)
    receipt = credit.retire(25 * CREDIT, "Company X 2026", sender=buyer)
    assert [args(l) for l in receipt.decode_logs(credit.Transfer)] == [
        {"sender": buyer.address, "receiver": ZERO, "value": 25 * CREDIT}]
    assert len(receipt.decode_logs(credit.CreditRetired)) == 1
    assert credit.balanceOf(buyer) == 0 and credit.totalSupply() == 0

    rejects("insufficient balance", lambda: credit.transfer(holder_c.address, 25 * CREDIT, sender=buyer))
    rejects("insufficient allowance", lambda: market.list(25 * CREDIT, PRICE, sender=buyer))   # no approve
    credit.approve(market.address, 25 * CREDIT, sender=buyer)
    rejects("insufficient balance", lambda: market.list(25 * CREDIT, PRICE, sender=buyer))
    rejects("insufficient balance", lambda: credit.retire(25 * CREDIT, "Company Y 2026", sender=buyer))
    assert market.nextListingId() == 1 and credit.totalSupply() == 0


@PROPERTY
@given(data=st.data())
def test_T4_12_retire_property(chain, credit, market, coop, buyer, holder_c, mint, examples, data):
    balance = data.draw(st.integers(1, 31), label="balance (credits)") * CREDIT
    retired = data.draw(st.integers(1, balance), label="retired")
    left = balance - retired
    action = data.draw(st.sampled_from(["transfer", "list_approved", "list_unapproved", "retire"]), label="action")
    amount = data.draw(st.integers(left + 1, 2 * balance), label="amount")
    examples.n += 1
    with isolated(chain):
        give_buyer(credit, coop, buyer, mint, balance)
        credit.retire(retired, "Company X 2026", sender=buyer)
        if action == "transfer":
            msg, call = "insufficient balance", lambda: credit.transfer(holder_c.address, amount, sender=buyer)
        elif action == "retire":
            msg, call = "insufficient balance", lambda: credit.retire(amount, "again", sender=buyer)
        elif action == "list_approved":
            credit.approve(market.address, amount, sender=buyer)
            msg, call = "insufficient balance", lambda: market.list(amount, PRICE, sender=buyer)
        else:
            msg, call = "insufficient allowance", lambda: market.list(amount, PRICE, sender=buyer)
        with ape.reverts(msg):
            call()
        assert credit.totalSupply() == balance - retired              # minted - retired
        assert credit.balanceOf(buyer) == left and market.nextListingId() == 1


# ================================================================ T4-13 seller retires or moves listed credits

def test_T4_13_listed_credits_cannot_be_retired(credit, market, coop, holder_c, mint, rejects):
    mint(amount=10 * CREDIT)
    credit.approve(market.address, 6 * CREDIT, sender=coop)
    market.list(6 * CREDIT, PRICE, sender=coop)                       # escrow 6, A keeps 4
    rejects("insufficient balance", lambda: credit.retire(5 * CREDIT, "Company X 2026", sender=coop))
    rejects("insufficient balance", lambda: credit.transfer(holder_c.address, 5 * CREDIT, sender=coop))
    assert market.listings(1).amount == 6 * CREDIT and credit.balanceOf(market) == 6 * CREDIT

    market.cancel(1, sender=coop)
    assert credit.balanceOf(coop) == 10 * CREDIT
    credit.retire(5 * CREDIT, "Company X 2026", sender=coop)
    assert credit.balanceOf(coop) == 5 * CREDIT and credit.totalSupply() == 5 * CREDIT
