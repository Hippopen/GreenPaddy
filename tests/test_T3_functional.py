"""
T3 functional tests (W5-13, milestone M1): Week 4 report, Table 2, rows T3-01 to T3-22.

Each test checks the valid case (state change and event fields) and the rejected case (the exact
revert message from docs/interfaces.md, and no change to any balance, allowance, listing or
mapping read before the call: H3b). Set-up from conftest.py: field 5.25 ha registered to
cooperative A, demo verifier set, buyer holds 1,000 TestUSD.

Run (Anvil):     ape test tests/test_T3_functional.py --network ethereum:local:foundry
Registered run:  after the m2-freeze tag, see scripts/run_chain_tests.sh
"""
import ape

from gp_helpers import (
    AREA, BUYER_FUNDS, CAP, CREDIT, EVIDENCE, EVIDENCE2, FH, PRICE, REPORT, SEASON, SEASON2, USD,
    VERIFIER, ZERO, STRANGER, args, cost, evidence_hash, field_hash, field_season_key, nonce, DEMO_SALT,
)

KEY = field_season_key(FH, SEASON)
KEY2 = field_season_key(FH, SEASON2)


def list_ten(credit, market, coop, mint):
    """Coop A gets 20 credits and lists 10 at 6.53 TestUSD (listing 1)."""
    mint()
    credit.approve(market.address, 10 * CREDIT, sender=coop)
    market.list(10 * CREDIT, PRICE, sender=coop)


# ---------------------------------------------------------------- admin and registry

def test_T3_01_set_verifier(credit, admin, coop, rejects):
    receipt = credit.setVerifier(STRANGER.address, True, sender=admin)
    assert credit.isVerifier(STRANGER.address)
    logs = receipt.decode_logs(credit.VerifierSet)
    assert [args(l) for l in logs] == [{"verifier": STRANGER.address, "allowed": True}]

    rejects("not admin", lambda: credit.setVerifier(coop.address, True, sender=coop))
    assert not credit.isVerifier(coop.address)


def test_T3_02_register_field(credit, admin, coop, coop_b, rejects):
    h = field_hash("99999/12/458", DEMO_SALT)
    receipt = credit.registerField(h, coop.address, AREA, sender=admin)
    assert credit.fieldCooperative(h) == coop.address
    assert credit.registeredArea(h) == AREA
    logs = receipt.decode_logs(credit.FieldRegistered)
    assert [args(l) for l in logs] == [{"fieldHash": h, "cooperative": coop.address, "registeredArea": AREA}]

    # The same plot for a second cooperative (B1).
    rejects("field exists", lambda: credit.registerField(h, coop_b.address, AREA, sender=admin),
            extra_fields=[h])
    assert credit.fieldCooperative(h) == coop.address


# ---------------------------------------------------------------- reports

def test_T3_03_submit_report(credit, coop, coop_b, rejects):
    receipt = credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop)
    assert credit.reportedAmount(KEY) == REPORT
    assert credit.reportedEvidence(KEY) == EVIDENCE
    logs = receipt.decode_logs(credit.ReportSubmitted)
    assert [args(l) for l in logs] == [{"fieldSeasonKey": KEY, "cooperative": coop.address,
                                        "amount": REPORT, "evidenceHash": EVIDENCE}]

    # Cooperative B reports on A's field (B5).
    rejects("not cooperative", lambda: credit.submitReport(FH, SEASON2, REPORT, EVIDENCE2, sender=coop_b))


def test_T3_04_submit_report_cap(credit, coop, rejects):
    assert CAP == 31_500_000_000_000_000_000
    credit.submitReport(FH, SEASON, CAP, EVIDENCE, sender=coop)     # exactly the cap
    assert credit.reportedAmount(KEY) == CAP

    rejects("over cap", lambda: credit.submitReport(FH, SEASON2, CAP + 1, EVIDENCE2, sender=coop))
    assert credit.reportedAmount(KEY2) == 0


def test_T3_05_resubmit_report(credit, coop, sign, rejects):
    credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop)
    receipt = credit.submitReport(FH, SEASON, 18 * CREDIT, EVIDENCE2, sender=coop)
    assert credit.reportedAmount(KEY) == 18 * CREDIT
    assert credit.reportedEvidence(KEY) == EVIDENCE2
    assert len(receipt.decode_logs(credit.ReportSubmitted)) == 1

    v, r, s = sign(18 * CREDIT, EVIDENCE2, nonce(1))
    credit.approveAndMint(FH, SEASON, 18 * CREDIT, EVIDENCE2, nonce(1), v, r, s, sender=coop)
    # A new report after the field-season is minted (B6).
    rejects("already credited", lambda: credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop),
            extra_nonces=[nonce(1)])


# ---------------------------------------------------------------- minting

def test_T3_06_approve_and_mint(credit, coop, sign, rejects):
    credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop)
    n = nonce(1)
    v, r, s = sign(REPORT, EVIDENCE, n)
    receipt = credit.approveAndMint(FH, SEASON, REPORT, EVIDENCE, n, v, r, s, sender=coop)
    assert credit.balanceOf(coop) == REPORT
    assert credit.totalSupply() == REPORT
    assert credit.credited(KEY) and credit.usedEvidence(EVIDENCE) and credit.usedNonces(n)
    assert [args(l) for l in receipt.decode_logs(credit.Transfer)] == [
        {"sender": ZERO, "receiver": coop.address, "value": REPORT}]
    assert [args(l) for l in receipt.decode_logs(credit.CreditsMinted)] == [
        {"fieldSeasonKey": KEY, "cooperative": coop.address, "amount": REPORT,
         "evidenceHash": EVIDENCE, "verifier": VERIFIER.address, "nonce": n}]

    # A field-season with no report (A6).
    v2, r2, s2 = sign(REPORT, EVIDENCE2, nonce(2), season=SEASON2)
    rejects("no report",
            lambda: credit.approveAndMint(FH, SEASON2, REPORT, EVIDENCE2, nonce(2), v2, r2, s2, sender=coop),
            extra_nonces=[n, nonce(2)])


def test_T3_07_partial_mint(credit, coop, sign, rejects):
    credit.submitReport(FH, SEASON, REPORT, EVIDENCE, sender=coop)

    # Approving more than the report (A7).
    v, r, s = sign(25 * CREDIT, EVIDENCE, nonce(1))
    rejects("report mismatch",
            lambda: credit.approveAndMint(FH, SEASON, 25 * CREDIT, EVIDENCE, nonce(1), v, r, s, sender=coop),
            extra_nonces=[nonce(1)])

    v, r, s = sign(15 * CREDIT, EVIDENCE, nonce(2))
    credit.approveAndMint(FH, SEASON, 15 * CREDIT, EVIDENCE, nonce(2), v, r, s, sender=coop)
    assert credit.balanceOf(coop) == 15 * CREDIT
    assert credit.credited(KEY)
    # The remaining 5 t can never be minted: the field-season is closed.
    v, r, s = sign(5 * CREDIT, EVIDENCE, nonce(3))
    rejects("already credited",
            lambda: credit.approveAndMint(FH, SEASON, 5 * CREDIT, EVIDENCE, nonce(3), v, r, s, sender=coop),
            extra_nonces=[nonce(2), nonce(3)])


# ---------------------------------------------------------------- retire and ERC-20

def test_T3_08_retire(credit, coop, mint, rejects):
    mint()
    receipt = credit.retire(10 * CREDIT, "Acme Rice Co.", sender=coop)
    assert credit.balanceOf(coop) == REPORT - 10 * CREDIT
    assert credit.totalSupply() == REPORT - 10 * CREDIT
    assert [args(l) for l in receipt.decode_logs(credit.Transfer)] == [
        {"sender": coop.address, "receiver": ZERO, "value": 10 * CREDIT}]
    assert [args(l) for l in receipt.decode_logs(credit.CreditRetired)] == [
        {"buyer": coop.address, "amount": 10 * CREDIT, "beneficiary": "Acme Rice Co."}]

    # C2: more than the balance (10 left).
    rejects("insufficient balance", lambda: credit.retire(11 * CREDIT, "Acme Rice Co.", sender=coop))


def test_T3_09_transfer(credit, coop, holder_c, mint, rejects):
    mint()
    receipt = credit.transfer(holder_c.address, 5 * CREDIT, sender=coop)
    assert credit.balanceOf(coop) == 15 * CREDIT
    assert credit.balanceOf(holder_c) == 5 * CREDIT
    assert [args(l) for l in receipt.decode_logs(credit.Transfer)] == [
        {"sender": coop.address, "receiver": holder_c.address, "value": 5 * CREDIT}]

    rejects("insufficient balance", lambda: credit.transfer(holder_c.address, 16 * CREDIT, sender=coop))


def test_T3_10_approve_transfer_from(credit, coop, spender, holder_c, mint, rejects):
    mint()
    receipt = credit.approve(spender.address, 10 * CREDIT, sender=coop)
    assert [args(l) for l in receipt.decode_logs(credit.Approval)] == [
        {"owner": coop.address, "spender": spender.address, "value": 10 * CREDIT}]
    receipt = credit.transferFrom(coop.address, holder_c.address, 4 * CREDIT, sender=spender)
    assert credit.allowance(coop, spender) == 6 * CREDIT
    assert credit.balanceOf(coop) == 16 * CREDIT
    assert credit.balanceOf(holder_c) == 4 * CREDIT
    assert [args(l) for l in receipt.decode_logs(credit.Transfer)] == [
        {"sender": coop.address, "receiver": holder_c.address, "value": 4 * CREDIT}]

    rejects("insufficient allowance",
            lambda: credit.transferFrom(coop.address, holder_c.address, 7 * CREDIT, sender=spender))


# ---------------------------------------------------------------- marketplace

def test_T3_11_list(credit, market, coop, mint, rejects):
    mint()
    # D8: listing without approving the credits first; the credit token reverts.
    rejects("insufficient allowance", lambda: market.list(10 * CREDIT, PRICE, sender=coop))

    assert market.nextListingId() == 1
    credit.approve(market.address, 10 * CREDIT, sender=coop)
    assert market.list.call(10 * CREDIT, PRICE, sender=coop) == 1    # return value (simulated call)
    receipt = market.list(10 * CREDIT, PRICE, sender=coop)
    assert market.nextListingId() == 2
    assert credit.balanceOf(market) == 10 * CREDIT
    assert credit.balanceOf(coop) == 10 * CREDIT
    row = market.listings(1)
    assert (row.seller, row.amount, row.price) == (coop.address, 10 * CREDIT, PRICE)
    assert [args(l) for l in receipt.decode_logs(market.Listed)] == [
        {"listingId": 1, "seller": coop.address, "amount": 10 * CREDIT, "price": PRICE}]


def test_T3_12_cancel(credit, usd, market, coop, buyer, attacker, mint, rejects):
    list_ten(credit, market, coop, mint)
    usd.approve(market.address, cost(4 * CREDIT), sender=buyer)
    market.buy(1, 4 * CREDIT, sender=buyer)                       # 6 left

    # D7: another account cancels.
    rejects("not seller", lambda: market.cancel(1, sender=attacker))

    receipt = market.cancel(1, sender=coop)
    assert credit.balanceOf(coop) == 16 * CREDIT                  # 10 kept + 6 returned
    assert market.listings(1).amount == 0
    assert credit.balanceOf(market) == 0
    assert [args(l) for l in receipt.decode_logs(market.Cancelled)] == [{"listingId": 1}]


def test_T3_13_buy_partial(credit, usd, market, coop, buyer, mint, rejects):
    list_ten(credit, market, coop, mint)
    assert cost(4 * CREDIT) == 26_120_000_000_000_000_000        # 4 x 6.53 = 26.12 exactly
    usd.approve(market.address, 26_120_000_000_000_000_000, sender=buyer)
    receipt = market.buy(1, 4 * CREDIT, sender=buyer)
    assert credit.balanceOf(buyer) == 4 * CREDIT
    assert usd.balanceOf(coop) == 26_120_000_000_000_000_000
    assert usd.balanceOf(buyer) == BUYER_FUNDS - 26_120_000_000_000_000_000
    assert market.listings(1).amount == 6 * CREDIT
    assert credit.balanceOf(market) == 6 * CREDIT
    assert [args(l) for l in receipt.decode_logs(market.Sold)] == [
        {"listingId": 1, "buyer": buyer.address, "amount": 4 * CREDIT, "paid": 26_120_000_000_000_000_000}]

    # D5: 7 when only 6 are left.
    usd.approve(market.address, cost(7 * CREDIT), sender=buyer)
    rejects("not enough listed", lambda: market.buy(1, 7 * CREDIT, sender=buyer))


def test_T3_14_buy_full_fill(credit, usd, market, coop, buyer, mint, rejects):
    list_ten(credit, market, coop, mint)
    usd.approve(market.address, 100 * USD, sender=buyer)
    market.buy(1, 4 * CREDIT, sender=buyer)
    receipt = market.buy(1, 6 * CREDIT, sender=buyer)             # the remaining 6
    assert market.listings(1).amount == 0
    assert credit.balanceOf(market) == 0
    assert credit.balanceOf(buyer) == 10 * CREDIT
    assert usd.balanceOf(coop) == 26_120_000_000_000_000_000 + 39_180_000_000_000_000_000
    assert args(receipt.decode_logs(market.Sold)[0])["paid"] == 39_180_000_000_000_000_000

    # D9: zero amount.
    rejects("zero amount", lambda: market.buy(1, 0, sender=buyer))


# ---------------------------------------------------------------- TestUSD

def test_T3_15_testusd_mint(usd, admin, buyer, attacker, rejects):
    supply = usd.totalSupply()
    receipt = usd.mint(buyer.address, 1_000 * USD, sender=admin)
    assert usd.balanceOf(buyer) == BUYER_FUNDS + 1_000 * USD
    assert usd.totalSupply() == supply + 1_000 * USD
    assert [args(l) for l in receipt.decode_logs(usd.Transfer)] == [
        {"sender": ZERO, "receiver": buyer.address, "value": 1_000 * USD}]

    # E2: a non-admin mints.
    rejects("not admin", lambda: usd.mint(attacker.address, 1_000 * USD, sender=attacker))


def test_T3_16_testusd_erc20(project, admin, credit, usd, market, coop, buyer, spender, holder_c, mint,
                             rejects):
    # Same cases as T3-09 and T3-10, on TestUSD.
    receipt = usd.transfer(holder_c.address, 5 * USD, sender=buyer)
    assert usd.balanceOf(holder_c) == 5 * USD
    assert [args(l) for l in receipt.decode_logs(usd.Transfer)] == [
        {"sender": buyer.address, "receiver": holder_c.address, "value": 5 * USD}]
    rejects("insufficient balance", lambda: usd.transfer(buyer.address, 6 * USD, sender=holder_c))

    receipt = usd.approve(spender.address, 10 * USD, sender=buyer)
    assert [args(l) for l in receipt.decode_logs(usd.Approval)] == [
        {"owner": buyer.address, "spender": spender.address, "value": 10 * USD}]
    usd.transferFrom(buyer.address, holder_c.address, 4 * USD, sender=spender)
    assert usd.allowance(buyer, spender) == 6 * USD
    assert usd.balanceOf(holder_c) == 9 * USD
    rejects("insufficient allowance",
            lambda: usd.transferFrom(buyer.address, holder_c.address, 7 * USD, sender=spender))

    # D3: the buyer pays with too small an allowance; TestUSD reverts, not "payment failed".
    list_ten(credit, market, coop, mint)
    usd.approve(market.address, cost(4 * CREDIT) - 1, sender=buyer)
    rejects("insufficient allowance", lambda: market.buy(1, 4 * CREDIT, sender=buyer))

    # "payment failed" only appears with a token that returns False (interfaces section 3).
    false_token = project.FalseToken.deploy(sender=admin)
    odd_market = project.Marketplace.deploy(credit.address, false_token.address, sender=admin)
    credit.approve(odd_market.address, 5 * CREDIT, sender=coop)
    odd_market.list(5 * CREDIT, PRICE, sender=coop)
    balance_before = credit.balanceOf(buyer)
    with ape.reverts("payment failed"):
        odd_market.buy(1, 1 * CREDIT, sender=buyer)
    assert odd_market.listings(1).amount == 5 * CREDIT
    assert credit.balanceOf(buyer) == balance_before


# ---------------------------------------------------------------- views

def test_T3_17_views(credit, usd, market, admin, coop, buyer, mint, snapshot):
    unknown = field_hash("99999/99/999", DEMO_SALT)
    unknown_key = field_season_key(unknown, SEASON)
    # Before anything is reported, listed or minted.
    assert market.nextListingId() == 1
    empty = market.listings(0)
    assert (empty.seller, empty.amount, empty.price) == (ZERO, 0, 0)
    assert credit.fieldCooperative(unknown) == ZERO and credit.registeredArea(unknown) == 0
    assert not credit.credited(unknown_key) and credit.reportedAmount(unknown_key) == 0
    assert credit.reportedEvidence(unknown_key) == b"\x00" * 32
    assert not credit.usedEvidence(EVIDENCE2) and not credit.usedNonces(nonce(99))
    assert not credit.isVerifier(STRANGER.address)
    assert credit.balanceOf(STRANGER.address) == 0 and credit.allowance(coop, buyer) == 0

    # After a flow: the views return the values the calls set.
    list_ten(credit, market, coop, mint)
    assert credit.admin() == admin.address and usd.admin() == admin.address
    assert credit.isVerifier(VERIFIER.address)
    assert credit.fieldCooperative(FH) == coop.address and credit.registeredArea(FH) == AREA
    assert credit.credited(KEY) and credit.reportedAmount(KEY) == REPORT
    assert credit.reportedEvidence(KEY) == EVIDENCE
    assert credit.usedEvidence(EVIDENCE) and credit.usedNonces(nonce(SEASON))
    assert credit.balanceOf(coop) == 10 * CREDIT and credit.totalSupply() == REPORT
    assert credit.allowance(coop, market) == 0                    # used up by list()
    assert market.nextListingId() == 2
    row = market.listings(1)
    assert (row.seller, row.amount, row.price) == (coop.address, 10 * CREDIT, PRICE)
    assert market.credit() == credit.address and market.payment() == usd.address
    assert credit.name() == "GreenPaddy Credit" and credit.decimals() == 18
    assert usd.decimals() == 18
    assert credit.MAX_PER_HA() == 6 * CREDIT
    # Views never revert, whatever the key (a full snapshot reads every getter).
    snapshot(extra_fields=[unknown], extra_keys=[unknown_key])
    assert market.listings(2**256 - 1).seller == ZERO


# ---------------------------------------------------------------- admin role (v0.6)

def test_T3_18_transfer_admin(credit, admin, new_admin, attacker, rejects):
    # Rejected first: a non-admin hands the role to D.
    rejects("not admin", lambda: credit.transferAdmin(new_admin.address, sender=attacker))
    assert credit.admin() == admin.address

    receipt = credit.transferAdmin(new_admin.address, sender=admin)
    assert credit.admin() == new_admin.address
    assert [args(l) for l in receipt.decode_logs(credit.AdminChanged)] == [
        {"previousAdmin": admin.address, "newAdmin": new_admin.address}]
    # The old admin is now an ordinary account.
    rejects("not admin", lambda: credit.setVerifier(STRANGER.address, True, sender=admin))


def test_T3_19_transfer_admin_zero_address(credit, admin, new_admin, rejects):
    credit.transferAdmin(new_admin.address, sender=admin)
    receipt = credit.transferAdmin(admin.address, sender=new_admin)  # D hands the role back
    assert credit.admin() == admin.address
    assert [args(l) for l in receipt.decode_logs(credit.AdminChanged)] == [
        {"previousAdmin": new_admin.address, "newAdmin": admin.address}]

    rejects("zero address", lambda: credit.transferAdmin(ZERO, sender=admin))
    assert credit.admin() == admin.address


def test_T3_20_register_field_zero_area(credit, admin, coop, attacker, rejects):
    small = field_hash("99999/12/459", DEMO_SALT)
    zero = field_hash("99999/12/460", DEMO_SALT)
    credit.registerField(small, coop.address, 1, sender=admin)   # 0.01 ha
    assert credit.registeredArea(small) == 1
    credit.submitReport(small, SEASON, 6 * 10**16, EVIDENCE, sender=coop)   # cap 0.06 t
    with_key = field_season_key(small, SEASON2)
    rejects("over cap", lambda: credit.submitReport(small, SEASON2, 6 * 10**16 + 1, EVIDENCE2, sender=coop),
            extra_fields=[small], extra_keys=[with_key])

    rejects("zero area", lambda: credit.registerField(zero, coop.address, 0, sender=admin), extra_fields=[zero])
    assert credit.fieldCooperative(zero) == ZERO
    # Check order: not admin -> zero area -> field exists.
    rejects("not admin", lambda: credit.registerField(zero, coop.address, 0, sender=attacker), extra_fields=[zero])
    rejects("zero area", lambda: credit.registerField(FH, coop.address, 0, sender=admin))


def test_T3_21_evidence_used(credit, coop, sign, mint, rejects):
    mint()                                                         # 20261 with evidence e
    credit.submitReport(FH, SEASON2, REPORT, EVIDENCE, sender=coop)  # 20262 reuses e
    v, r, s = sign(REPORT, EVIDENCE, nonce(SEASON2), season=SEASON2)
    rejects("evidence used",
            lambda: credit.approveAndMint(FH, SEASON2, REPORT, EVIDENCE, nonce(SEASON2), v, r, s, sender=coop))
    assert not credit.credited(KEY2)

    credit.submitReport(FH, SEASON2, REPORT, EVIDENCE2, sender=coop)  # resubmitted with new evidence e2
    v, r, s = sign(REPORT, EVIDENCE2, nonce(SEASON2), season=SEASON2)
    credit.approveAndMint(FH, SEASON2, REPORT, EVIDENCE2, nonce(SEASON2), v, r, s, sender=coop)
    assert credit.usedEvidence(EVIDENCE2) and credit.credited(KEY2)
    assert credit.balanceOf(coop) == 2 * REPORT


def test_T3_22_buy_rounding_up(credit, usd, market, coop, buyer, mint, rejects):
    list_ten(credit, market, coop, mint)
    assert cost(1) == 7                                            # (6.53e18 + 1e18 - 1) // 1e18

    # Allowance of 6 base units (the rounded-down cost) is not enough.
    usd.approve(market.address, 6, sender=buyer)
    rejects("insufficient allowance", lambda: market.buy(1, 1, sender=buyer))
    assert market.listings(1).amount == 10 * CREDIT

    usd.approve(market.address, 7, sender=buyer)
    receipt = market.buy(1, 1, sender=buyer)
    assert usd.balanceOf(coop) == 7
    assert credit.balanceOf(buyer) == 1
    assert [args(l) for l in receipt.decode_logs(market.Sold)] == [
        {"listingId": 1, "buyer": buyer.address, "amount": 1, "paid": 7}]
