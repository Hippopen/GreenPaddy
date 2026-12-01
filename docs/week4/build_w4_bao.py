#!/usr/bin/env python3
"""Build docs/week4/W4_Bao.docx: Bao's Week 4 sections (W4-03, W4-04, W4-13, W4-14, W4-15).

    .venv\\Scripts\\python docs\\week4\\build_w4_bao.py

Gas and budget numbers are imported from scripts/gas_budget.py, so a pilot update there
flows into the document. Names and revert messages follow docs/interfaces.md v0.8.
"""
import os
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import gas_budget as gb  # noqa: E402

OUT = os.path.join(HERE, "W4_Bao.docx")
FONT = "Times New Roman"
DARK = "0D172C"
LIGHT = "F2F2F2"

EST = gb.estimates()
ROWS = gb.budget(EST)
TOTAL = sum(r[2] for r in ROWS)
ASSUMED_GWEI, STRESS_GWEI, MARGIN = 3.0, 10.0, 2.0


def g(fn, cfg):
    return gb.pick(EST, fn, cfg)


def k(n):
    return f"{n / 1000:.1f}k"


def eth(gas, gwei, margin=1.0):
    return gas * gwei / 1e9 * margin


# reduced plan if the faucets fall short: 20 latency calls per function, one deployment,
# the 3 T6 flows on that same deployment instead of 3 fresh ones
def reduced_total(n=20):
    sr, am, by, rt = g("submitReport", "first"), g("approveAndMint", "cooperative's first"), \
        g("buy", "partial fill, new buyer"), g("retire", "beneficiary of 64")
    setup = g("setVerifier", "add") + n * (g("registerField", "10 new") + g("list", "first") + g("approve", "new")) \
        + 3 * (g("TestUSD.mint", "very first") + g("approve", "new"))
    return n * (sr + am + by + rt) + setup + gb.DEPLOY_SET + ROWS[3][2] + gb.T6_RUNS * gb.full_flow(EST)


REDUCED = reduced_total()
WALLET = "0x14DA655d38Dbb7Ec7Cd67fA7B0f09987E6509123"   # test-only funding wallet, created 01/12/2026
WALLET_BALANCE = "0.0000 SepoliaETH on 01/12/2026 06:15 UTC (read via PublicNode)"
AM_LATER, AM_FIRST = g("approveAndMint", "later mint, after 1 "), g("approveAndMint", "cooperative's first")

# ----------------------------------------------------------------------------- helpers
doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
    setattr(sec, side, Cm(2.0))

st = doc.styles["Normal"]
st.font.name = FONT
st.font.size = Pt(11)
st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
st.paragraph_format.space_after = Pt(4)
st.paragraph_format.line_spacing = 1.1
for lvl, size in ((1, 14), (2, 12.5), (3, 11.5)):
    hs = doc.styles[f"Heading {lvl}"]
    hs.font.name, hs.font.size, hs.font.bold = FONT, Pt(size), True
    hs.font.color.rgb = RGBColor(0x0D, 0x17, 0x2C)
    hs.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    hs.element.rPr.rFonts.set(qn("w:ascii"), FONT)
    hs.element.rPr.rFonts.set(qn("w:hAnsi"), FONT)
    for theme_attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        hs.element.rPr.rFonts.attrib.pop(qn(theme_attr), None)
    hs.paragraph_format.space_before = Pt(10 if lvl > 1 else 14)
    hs.paragraph_format.space_after = Pt(4)
    hs.paragraph_format.keep_with_next = True

CONTENT_W = 17.0  # cm


def shade(cell, fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def add_runs(p, text, size=None, color=None, bold_all=False):
    """Text with **bold** and `code` spans."""
    import re
    for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
        if not part:
            continue
        if part.startswith("**"):
            r = p.add_run(part[2:-2])
            r.bold = True
        elif part.startswith("`"):
            r = p.add_run(part[1:-1])
            r.font.name = "Consolas"
            r._element.rPr.rFonts.set(qn("w:hAnsi"), "Consolas")
            r.font.size = Pt((size or 11) - 1)
        else:
            r = p.add_run(part)
            r.bold = bold_all or None
        if size and not part.startswith("`"):
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = color
    return p


def para(text, size=None, italic=False, after=4, align=None):
    p = doc.add_paragraph()
    add_runs(p, text, size)
    if italic:
        for r in p.runs:
            r.italic = True
    p.paragraph_format.space_after = Pt(after)
    if align:
        p.alignment = align
    return p


def bullet(text, size=None):
    p = doc.add_paragraph(style="List Bullet")
    add_runs(p, text, size)
    p.paragraph_format.space_after = Pt(2)
    return p


def caption(text):
    p = para(text, size=10, italic=True, after=8, align=WD_ALIGN_PARAGRAPH.CENTER)
    return p


def cell_text(cell, text, size=9.5, bold=False, white=False, mono=False):
    cell.text = ""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        if mono:
            r = p.add_run(line)
            r.font.name = "Consolas"
            r._element.rPr.rFonts.set(qn("w:hAnsi"), "Consolas")
            r.font.size = Pt(size - 1)
        else:
            add_runs(p, line, size, RGBColor(255, 255, 255) if white else None, bold_all=bold)


def set_widths(table, widths):
    table.autofit = False
    for row in table.rows:
        for c, w in zip(row.cells, widths):
            c.width = Cm(w)


def repeat_header(row):
    trpr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trpr.append(el)


def table(headers, rows, widths, size=9.5):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for c, h in zip(t.rows[0].cells, headers):
        cell_text(c, h, size, bold=True, white=True)
        shade(c, DARK)
        c.paragraphs[0].paragraph_format.keep_with_next = True  # no orphaned header row
    repeat_header(t.rows[0])
    for row in rows:
        cells = t.add_row().cells
        if isinstance(row, str):          # group row spanning all columns
            m = cells[0].merge(cells[-1])
            cell_text(m, row, size, bold=True)
            shade(m, LIGHT)
            continue
        for c, v in zip(cells, row):
            cell_text(c, str(v), size)
    for row in t.rows:  # rows never split across pages
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    set_widths(t, widths)
    return t


def card(title, fields, label_w=3.6, mono_fields=()):
    p = doc.add_paragraph()
    add_runs(p, f"**{title}**", 11)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(2)
    t = doc.add_table(rows=0, cols=2)
    t.style = "Table Grid"
    for label, value in fields:
        cells = t.add_row().cells
        cell_text(cells[0], label, 9.5, bold=True)
        shade(cells[0], LIGHT)
        cell_text(cells[1], value, 9.5, mono=label in mono_fields)
    set_widths(t, [label_w, CONTENT_W - label_w])
    keep_together(t)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def keep_together(t):
    """Keep a card on one page: rows cannot split and every row stays with the next."""
    for i, row in enumerate(t.rows):
        trpr = row._tr.get_or_add_trPr()
        cs = OxmlElement("w:cantSplit")
        trpr.append(cs)
        if i < len(t.rows) - 1:
            for c in row.cells:
                for p in c.paragraphs:
                    p.paragraph_format.keep_with_next = True


# ----------------------------------------------------------------------------- title block
p = para("**GreenPaddy – Week 4 sections from Nguyễn Xuân Bảo (Role 2)**", 15, after=2)
para("Tasks W4-03, W4-04, W4-13, W4-14, W4-15 · Reviewer: Lê Thiên Đạt · For: Phú (report assembly) · "
     "Draft of 01/12/2026 · Names and revert messages: `docs/interfaces.md` v0.8", 10, italic=True, after=8)

table(["Part", "Goes to report section", "Status on 01/12/2026"], [
    ["A. Tool versions and environment (W4-03)", "1.5 (via Lộc)", "Done; Streamlit pinned; Anvil version recorded in Week 5"],
    ["B. Step card 8: Trading (W4-13)", "1.2", "Updated to v0.8 (cost rounded up, listing getters)"],
    ["C. Table 2: functional tests T3 (W4-13)", "2.3", "22 rows, incl. transferAdmin, zero area, zero address, evidence used"],
    ["D. T4 security cards (W4-14)", "2.3", "13 cards: 9 must be blocked, 4 edge of design"],
    ["E. T5 gas and latency cards (W4-15)", "2.3", "±50% tolerance; expected gas to be replaced by Week 5 measurements"],
    ["F. Rows for Table 3 and the Sepolia budget (W4-14, W4-15)", "2.4", "Budget incl. 3 T6 runs on Sepolia"],
    ["G. Hypotheses H3a–H3d (W4-15)", "2.1, Table 4", "Number, basis, rejected if, if rejected"],
    ["H. Funding wallet (W4-04)", "Notes column of W4-04", f"Created; balance 0 → reduced Sepolia plan confirmed"],
    ["I. Đạt's answers to H1–H7 (v0.6–v0.8)", "not in the report", "All 7 closed; where each changed this file"],
], [5.6, 4.4, 7.0])
doc.add_paragraph().paragraph_format.space_after = Pt(0)

para("**Pilot vs expected.** Only these things in this file were actually run, each marked “pilot” with its date and "
     "setting: the tool versions (A), the Sepolia fee history (F), the funding-wallet balance (H), the risk score of "
     "report R02454 (card T4-08) and the Python signing example (A). Every gas, latency and pass-rate number is an "
     "**expected** result with a basis and a “rejected if” condition. The contracts do not exist yet, so no contract "
     "test has been run.", 10.5)

# ----------------------------------------------------------------------------- A. versions
doc.add_heading("A. Tool versions and environment (Section 1.5, W4-03)", 1)
para("Recorded on 25/11/2026 and again on 01/12/2026 (after adding Streamlit) with `scripts/record_versions.sh`; the "
     "full output (both `pip freeze` lists) is in `versions.txt`, exact pins in `requirements.txt` and "
     "`requirements-chain.txt`.")
table(["Item", "Version / value", "Used for"], [
    "Machine used for gas and timing runs",
    ["OS", "Windows 11 Pro 10.0.26200 (64-bit); WSL 2 Ubuntu 24.04.5 LTS", "All runs"],
    ["CPU / RAM", "Intel Core i5-14400F, 10 cores / 16 threads; 15.8 GB (7 GB visible to WSL)", "Anvil gas runs, Hypothesis"],
    "Environment 1: data and AI (Windows .venv) → requirements.txt",
    ["Python", "3.13.2", "Generator, detectors, report scripts"],
    ["numpy / pandas / scikit-learn", "2.5.5 / 3.1.1 / 1.9.1", "Isolation Forest, evaluation"],
    ["matplotlib / python-docx", "3.11.2 / 1.2.0", "Figures, report files"],
    "Environment 2: contracts and tests (WSL ~/gp-chain) → requirements-chain.txt",
    ["Python", "3.12.3", "Ape, tests, Sepolia scripts"],
    ["Vyper", "0.4.3+commit.bff19ea2", "Compiler for the three contracts"],
    ["eth-ape + plugins", "0.8.55; ape-vyper 0.8.13; ape-foundry 0.8.14", "Test runner, gas report, deployment"],
    ["web3 / eth-account", "7.16.0 / 0.13.7", "DApp calls, verifier signing"],
    ["pytest / hypothesis", "8.4.2 / 6.170.17", "T3, T4 tests; property tests (≥ 200 cases)"],
    ["streamlit / pandas", "1.67.0 / 2.3.3 (environment 2; `pip check` clean with numpy 1.26.4)", "Lộc's DApp (dapp/app.py), next to web3"],
    ["Anvil (Foundry)", "recorded in Week 5 (installed with `foundryup` in WSL, then `record_versions.sh` re-run)", "Local chain for gas runs"],
], [4.2, 7.0, 5.8])
caption("Table A. Tool versions (pilot record, 25/11/2026; Streamlit added 01/12/2026).")
para("**Why two environments.** eth-ape 0.8.55 requires numpy < 2, which has no build for Python 3.13 and conflicts "
     "with the numpy 2.5.5 used by Nhi's scripts, and it needs a C compiler for `safe-pysha3` on Windows. Ape's own "
     "documentation recommends WSL on Windows, so the contract side runs in WSL and the data side stays unchanged. "
     "Check (pilot, 25/11/2026): `docs/week3/onchain_example.py` runs in environment 2 and gives the expected "
     "results (a lowered amount and another chain ID both recover a different signer).", 10.5)

# ----------------------------------------------------------------------------- C. step card 8
doc.add_heading("B. Step card 8 · Trading (Section 1.2, W4-13)", 1)
card("Step 8 · Trading (Marketplace.vy + TestUSD.vy)", [
    ("Purpose", "Let a buyer pay a cooperative for credits and receive them in one atomic transaction. Listed credits sit "
                "in escrow, so a credit cannot be sold twice, retired while listed, or sold after it is retired."),
    ("Input", "list(amount: uint256, price: uint256): credits (18 decimals) and price in TestUSD per credit (18 decimals); "
              "the seller first calls credit.approve(marketplace, amount).\n"
              "buy(listingId: uint256, amount: uint256): the buyer first calls TestUSD.approve(marketplace, cost).\n"
              "cancel(listingId: uint256).\n"
              "Size: 68 bytes of calldata per call; one listing = 3 storage slots (seller, amount, price).\n"
              "Example: cooperative 0xC0…01 lists 10 credits at 6.53 TestUSD (the 2023 voluntary-market average used in RQ1): "
              "list(10×10^18, 6.53×10^18) → listingId 1. Buyer 0xB0…02 approves 26.12 TestUSD and calls buy(1, 4×10^18)."),
    ("Processing", "list(amount, price):\n"
                   "  assert amount > 0, \"zero amount\"\n"
                   "  # credit token reverts: insufficient allowance/balance\n"
                   "  credit.transferFrom(msg.sender, self, amount)\n"
                   "  id = nextListingId; nextListingId += 1  # starts at 1\n"
                   "  listings[id] = Listing(msg.sender, amount, price)\n"
                   "  log Listed(id, msg.sender, amount, price); return id\n"
                   "@nonreentrant\n"
                   "buy(id, amount):\n"
                   "  assert amount > 0, \"zero amount\"\n"
                   "  L = listings[id]   # unknown/cancelled id: L.amount = 0\n"
                   "  assert amount <= L.amount, \"not enough listed\"\n"
                   "  cost = (amount * L.price + 10**18 - 1) // 10**18  # up\n"
                   "  listings[id].amount = L.amount - amount  # effect first\n"
                   "  assert payment.transferFrom(msg.sender, L.seller, cost),\n"
                   "         \"payment failed\"            # pull TestUSD\n"
                   "  credit.transfer(msg.sender, amount)  # out of escrow\n"
                   "  log Sold(id, msg.sender, amount, cost)\n"
                   "@nonreentrant\n"
                   "cancel(id):\n"
                   "  assert msg.sender == listings[id].seller, \"not seller\"\n"
                   "  rest = listings[id].amount; listings[id].amount = 0\n"
                   "  credit.transfer(msg.sender, rest); log Cancelled(id)"),
    ("Parameters", "price: TestUSD base units per whole credit (6.53 TestUSD = 6530000000000000000). cost = "
                   "(amount × price + 10^18 − 1) // 10^18, rounded **up** (interfaces v0.6), so the seller never loses "
                   "a fraction and a non-zero buy never costs 0. Listing IDs start at 1 (0 = no listing); "
                   "`listings(id)` and `nextListingId()` are public getters. "
                   "Token addresses fixed in __init__(credit, payment), so tests can plug in a mock or malicious payment token. "
                   "@nonreentrant: one global lock in Vyper 0.4 (transient storage on Cancun), used by buy and cancel."),
    ("Libraries / tools", "Vyper 0.4.3; eth-ape 0.8.55 with ape-vyper 0.8.13 and ape-foundry 0.8.14; Anvil (Foundry, version "
                          "recorded in Week 5); web3.py 7.16.0 and Streamlit 1.67.0 for the DApp; Python 3.12.3 (WSL)."),
    ("Output", "State: listings[1].amount 10 → 6 credits; buyer +4 credits; cooperative +26.12 TestUSD "
               "(4 × 6.53 = 26.12 exactly, so rounding up adds nothing); credit.balanceOf(marketplace) 10 → 6.\n"
               "Events: Sold(listingId=1, buyer=0xB0…02, amount=4000000000000000000, paid=26120000000000000000), "
               "Transfer on TestUSD (buyer → seller) and on the credit token (marketplace → buyer)."),
    ("Runs", "On-chain: Marketplace.vy (list, buy, cancel), which calls GreenPaddyCredit.vy (transferFrom, transfer) and "
             "TestUSD.vy (transferFrom). Called from Lộc's DApp through MetaMask; tested with Ape on Anvil, then on Sepolia."),
    ("Correctness check", "After every call: (1) credit.balanceOf(marketplace) = sum of listings[i].amount; "
                          "(2) list, buy and cancel never change totalSupply of either token; (3) in a buy, the buyer gains "
                          "amount credits and the seller gains paid TestUSD in the same transaction, or nothing changes; "
                          "(4) a listing's amount never grows. Checked by T3-11 to T3-14 and a Hypothesis stateful test "
                          "(200 random sequences of list / buy / cancel by 3 sellers and 3 buyers) that asserts (1)–(4)."),
    ("Errors & edge cases", "zero amount (list, buy); not enough listed (more than left, unknown or cancelled id); not seller; "
                            "TestUSD reverts first with insufficient balance / insufficient allowance; payment failed only for "
                            "a token returning False (mock); reentrant buy from a malicious payment token reverts (T4-04); "
                            "rounding: a fractional cost is rounded up, so buying 1 wei of credit at 6.53 TestUSD costs "
                            "7 base units, never 0 (T3-22); amount × price overflow reverts (checked arithmetic); "
                            "cancelling twice returns 0 credits and logs Cancelled again; a seller may buy their own "
                            "listing (only gas lost); retiring or transferring listed credits reverts insufficient "
                            "balance (T4-13)."),
    ("Est. run time", "Expected, Anvil: under 0.1 s per call (in-process chain; this is not latency). "
                      "Expected, Sepolia: buy to 1 confirmation median ≈ 12–24 s (basis: 12 s slots; H3d, rejected if "
                      "the median is outside 12–24 s); p95 reported descriptively; measured in card T5-L."),
    ("Improvement", "Not one of I1–I3. Design choices against a plain allowance-based listing: escrow stops double selling and "
                    "selling retired credits; one atomic @nonreentrant swap replaces pay-then-deliver, so neither side carries "
                    "counterparty risk; the injectable payment token makes the reentrancy and payment-failure tests possible."),
], mono_fields=("Processing",))

# ----------------------------------------------------------------------------- D. Table 2
doc.add_heading("C. Table 2: functional tests T3 (Section 2.3, W4-13)", 1)
para("Every external function in interfaces v0.8 has one valid case (expected state change and event) and one "
     "rejected case (exact revert message, and no state change). Each rejected case is built so that its check is the "
     "first one to fail in the order fixed by interfaces v0.8. Set-up for all rows: field 5.25 ha (`registeredArea` 525), "
     "season 20261, report 20 t, evidence e = SHA-256 of the evidence file, price 6.53 TestUSD. Letters in brackets "
     "point to the 37-case attack plan (W3-10). Rows T3-18 to T3-22 are new for v0.6–v0.8.", 10.5)
T3 = [
    ["T3-01", "setVerifier", "Admin adds key V → isVerifier[V] = True; VerifierSet(V, True)", "Non-admin → not admin (E1)"],
    ["T3-02", "registerField", "Admin registers h for coop A, 525 → fieldCooperative[h] = A, registeredArea[h] = 525; FieldRegistered(h, A, 525)",
     "Same h again, for coop B → field exists (B1)"],
    ["T3-03", "submitReport", "Coop A reports 20 t, evidence e → reportedAmount[key] = 20×10^18, reportedEvidence[key] = e; ReportSubmitted(key, A, 20×10^18, e)",
     "Coop B reports on A's field → not cooperative (B5)"],
    ["T3-04", "submitReport (cap)", "Exactly 525 × 6×10^16 = 31.5×10^18 → stored", "31.5×10^18 + 1 wei → over cap (B7)"],
    ["T3-05", "submitReport (resubmit)", "Second report 18 t, evidence e2 before minting → both values overwritten; ReportSubmitted again",
     "New report after the field-season is minted → already credited (B6)"],
    ["T3-06", "approveAndMint", "Signed approval 20 t, e, nonce n → balanceOf[A] +20×10^18, totalSupply +20×10^18, credited[key], usedEvidence[e], usedNonces[n]; Transfer(empty, A, 20×10^18), CreditsMinted(key, A, 20×10^18, e, V, n)",
     "Field-season with no report → no report (A6)"],
    ["T3-07", "approveAndMint (partial)", "Approve 15 t of a 20 t report → A +15×10^18; field-season closed (5 t can never be minted)",
     "Approve 25 t → report mismatch (A7)"],
    ["T3-08", "retire", "Holder retires 10 → balance −10×10^18, totalSupply −10×10^18; Transfer(holder, empty, 10×10^18), CreditRetired(holder, 10×10^18, \"Acme Rice Co.\")",
     "More than the balance → insufficient balance (C2)"],
    ["T3-09", "transfer", "5 credits to C → A −5×10^18, C +5×10^18; Transfer(A, C, 5×10^18)", "More than the balance → insufficient balance"],
    ["T3-10", "approve / transferFrom", "A approves S for 10; S moves 4 to C → balances updated, allowance 10 → 6; Approval, Transfer",
     "S moves 7 (above the 6 left) → insufficient allowance. (approve itself has no revert path in v0.8)"],
    ["T3-11", "list", "Seller approves, lists 10 at 6.53 → escrow +10, seller −10, listing stored; Listed(1, A, 10×10^18, 6.53×10^18)",
     "Without approve → insufficient allowance (D8)"],
    ["T3-12", "cancel", "Seller cancels listing 1 (6 left) → seller +6, listing amount 0; Cancelled(1)", "Another account → not seller (D7)"],
    ["T3-13", "buy (partial)", "Buyer approves 26.12 TestUSD, buys 4 → buyer +4 credits, seller +26.12 TestUSD, listing 10 → 6; Sold(1, B, 4×10^18, 26.12×10^18)",
     "Buy 7 when 6 are left → not enough listed (D5)"],
    ["T3-14", "buy (full fill)", "Buy the remaining 6 → listing 0, escrow 0, seller +39.18 TestUSD", "buy(1, 0) → zero amount (D9)"],
    ["T3-15", "TestUSD.mint", "Admin mints 1,000 TestUSD to B → balance and totalSupply +1,000×10^18; Transfer(empty, B, …)",
     "Non-admin → not admin (E2)"],
    ["T3-16", "TestUSD transfer / approve / transferFrom", "Same cases as T3-09 and T3-10 on TestUSD",
     "Buyer pays with too small an allowance → insufficient allowance (D3)"],
    ["T3-17", "View functions", "admin, isVerifier, fieldCooperative, registeredArea, credited, reportedAmount, reportedEvidence, usedEvidence, usedNonces, balanceOf, totalSupply, allowance, listings(id), nextListingId return the values set in T3-01 to T3-22; nextListingId = 1 before the first listing",
     "Unknown key → 0, False or the empty address; listings(0) = empty listing; views never revert"],
    ["T3-18", "transferAdmin", "Admin hands over to D → admin = D; AdminChanged(old, D); the old admin's next setVerifier → not admin",
     "Non-admin calls transferAdmin(D) → not admin; admin unchanged"],
    ["T3-19", "transferAdmin (zero address)", "D hands the role back to the original admin → AdminChanged(D, original)",
     "transferAdmin(empty address) → zero address; admin unchanged, no event"],
    ["T3-20", "registerField (zero area)", "Area 1 (0.01 ha) → registered; cap 6×10^16 wei",
     "Area 0 → zero area (checked after not admin, before field exists); nothing stored"],
    ["T3-21", "approveAndMint (evidence)", "Second field-season 20262 with new evidence e2 → mints; usedEvidence[e2] = True",
     "Field-season 20262 reported and approved with e, already used by 20261 → evidence used; credited[20262] stays False"],
    ["T3-22", "buy (rounding up)", "buy(1, 1 wei) at 6.53×10^18 → cost (1 × 6.53×10^18 + 10^18 − 1) // 10^18 = 7 base units of TestUSD; Sold(1, B, 1, 7)",
     "Buyer's TestUSD allowance 6 base units (rounded down) → insufficient allowance; listing unchanged"],
]
table(["ID", "Function", "Valid case → expected state and event", "Rejected case → exact revert"], T3, [1.3, 2.6, 7.6, 5.5], 9)
caption("Table 2. Functional tests T3: one valid and one rejected case per external function (interfaces v0.8).")
para(f"**Pass criterion for every row:** the valid case produces exactly the listed state change and event fields; the "
     f"rejected case reverts with exactly the listed message and every balance, allowance, listing and mapping read before "
     f"the call is unchanged after it. **Expected:** {len(T3)}/{len(T3)} rows pass (basis: the checks and messages are "
     f"fixed by interfaces v0.8). **Rejected if** any message differs or any state changes on a revert.", 10.5)
para("**Runs.** Each T3 case runs **once**. The contracts are deterministic: the same call on the same chain state "
     "always gives the same result, message and gas, so a repeat has zero variance (s_d = 0) and the run-count formula "
     "n ≈ (2.8 · s_d / Δ)² gives no reason to repeat. Every case starts from the same Anvil snapshot (`chain.isolate()`), so "
     "the order of the cases cannot change a result. The whole suite is re-run after every contract change.", 10.5)

# ----------------------------------------------------------------------------- E. T4 cards
doc.add_heading("D. T4 security cards (Section 2.3, W4-14)", 1)
para("Nine core cards must be blocked (T4-01 to T4-06, and T4-11 to T4-13 for interfaces v0.6–v0.8); four "
     "edge-of-design cards (T4-07 to T4-10) test attacks the design **cannot** fully stop and record the limit. "
     "Environment for all cards: Ape 0.8.55 + pytest 8.4.2 on Anvil (local chain 31337), then the same suite "
     "against Sepolia in Phase 3 (Hypothesis runs only on Anvil). Property tests use Hypothesis 6.170.17 with "
     "`max_examples=200`, `deadline=None`, a fixed `--hypothesis-seed=20261125`, and `chain.isolate()` per example so each "
     "example starts from the same state.", 10.5)

FIELDS = ["Objective", "Preconditions", "Input", "Steps", "Expected result", "Pass / fail", "Runs & environment"]


def t4(title, *vals):
    card(title, list(zip(FIELDS, vals)), label_w=3.2)


doc.add_heading("Core cards (must be blocked)", 2)
t4("T4-01 · Replay and nonce reuse (attacks A3, A4, A9) + 200 random nonces",
   "Show that one signed approval mints at most once and that a nonce can never be used twice.",
   "Field h registered to coop A; verifier V set; report R1 (20 t, e1) for season 20261.",
   "Approval α1 = (h, 20261, 20 t, e1, n1) signed by V. Hypothesis: n1 = random 32 bytes; second field-season 20262 with report R2 and new evidence e2 (with e1 it would stop at evidence used, check 6).",
   "1) Submit α1 → mint. 2) Submit α1 again. 3) Submit R2, then α2 for 20262 signed with the same n1. "
   "4) Submit α2' for 20262 with a fresh nonce n2 ≠ n1.",
   "Step 1 mints 20×10^18 to A. Step 2 reverts already credited (check 3 runs before the nonce). Step 3 reverts nonce used. "
   "Step 4 mints. After steps 2–3, totalSupply and balanceOf[A] are unchanged.",
   "Pass if all 200 examples give exactly these four outcomes; fail on any other message or any balance change on a revert.",
   "test_replayed_signature_rejected, test_reused_nonce_rejected, test_nonce_property (Hypothesis, 200 examples, ≈ 800 tx, expected ≈ 30–60 s on Anvil).")
t4("T4-02 · Same plot, two cooperatives (B1, B5) + 200 random callers",
   "Show that one cadastral plot can belong to only one cooperative and that only that cooperative can report on it.",
   "Plot ID 99999/12/457 (canonical form, interfaces v0.7), salt from .env; coops A and B.",
   "h = keccak256(\"<salt>:99999/12/457\"); the admin script also receives \" 99999/012/0457 \" for B and must canonicalise "
   "it to the same ID. Hypothesis: 200 random (caller, function) pairs, caller from "
   "{admin, A, B, V, buyer, 5 impersonated random addresses}, function from {registerField, setVerifier, submitReport on A's field, TestUSD.mint}.",
   "1) Register h for A. 2) Register h for B. 3) B calls submitReport(h, …). 4) Run the caller property.",
   "Step 2 reverts field exists; step 3 reverts not cooperative; fieldCooperative[h] stays A. In the property, a call "
   "succeeds exactly when the caller holds the role; otherwise it reverts not admin or not cooperative.",
   "Pass if steps 2–3 give the exact messages and 200/200 property cases match the role table.",
   "test_duplicate_field_rejected, test_report_only_by_field_cooperative, test_access_control_property, "
   "test_canonical_field_id (off-chain: both spellings give the same hash, so the second registration reverts field exists).")
cap_note = "cap = registeredArea × 6×10^16 wei (6 t per ha, area in 0.01 ha)"
t4("T4-03 · Cap boundary: 200 random (area, amount) pairs",
   "Pin the cap to the wei and catch a unit mix-up between 0.01 ha and 18 decimals.",
   "Fresh field per example, registered by the admin to coop A.",
   f"area ∈ [1, 100 000] (0.01–1 000 ha); amount drawn from {{cap, cap − 1, cap + 1, uniform(1, 2·cap)}}; {cap_note}. "
   "Fixed examples: 525 → 31.5×10^18 accepted, 31.5×10^18 + 1 rejected.",
   "1) registerField(h_i, A, area). 2) A calls submitReport(h_i, 20261, amount, e). 3) Compare with the Python rule amount ≤ cap.",
   "Accepted (report stored, ReportSubmitted) exactly when amount ≤ cap; otherwise over cap and reportedAmount stays 0.",
   "Pass if 200/200 examples agree with the Python rule. A contract that applies 6×10^18 per 0.01 ha fails on the first cap + 1 case.",
   "test_report_at_cap_accepted, test_report_over_cap_rejected, test_cap_property (Hypothesis, ≈ 400 tx).")
t4("T4-04 · Reentrancy through the payment token (D1)",
   "Show that buy() cannot be re-entered, and check state rather than the message (the lock's message depends on the Vyper version).",
   "Marketplace(credit, MaliciousToken). MaliciousToken.transferFrom calls marketplace.buy(1, 1×10^18) again. Listing 1: 10 credits.",
   "Variant a: the malicious call bubbles up its revert. Variant b: it uses raw_call(..., revert_on_failure=False) and stores whether the inner call succeeded.",
   "1) Snapshot balances, listing 1 and escrow. 2) Attacker buys 4. 3) Read state again.",
   "a) The outer buy reverts; balances, listings[1].amount = 10 and escrow = 10 are unchanged. "
   "b) The inner call fails (flag False), the outer buy completes once: buyer +4, listing 10 → 6; never two sales.",
   "Pass if both variants hold; fail if any state shows a second sale.",
   "test_reentrancy_blocked[bubble|swallow] on Anvil. Note: in the deployed system the payment token is TestUSD, chosen at deployment, so this is defence in depth.")
t4("T4-05 · Signature bound to chain and contract (A13, A14) + 200 random chain IDs",
   "Show that an approval signed for another chain or another contract address is useless here.",
   "Report present, evidence and nonce unused, so checks 1–7 pass and only the signature check (8) can fail.",
   "Approvals signed by V with chain.id ∈ random [1, 2^32) \\ {31337} (Hypothesis, 200 values) and with a second deployed GreenPaddyCredit address.",
   "1) Sign with the wrong chain ID or contract address. 2) Submit on the real contract.",
   "Every call reverts bad signature; credited[key] stays False and no credits are minted.",
   "Pass if 200/200 random chain IDs and the second-contract case revert bad signature.",
   "test_signature_bound_to_chain (property), test_signature_bound_to_contract; signing with eth-account 0.13.7.")
t4("T4-06 · Front-running a pending approval (A15)",
   "Show that copying a signed approval out of the mempool gains the attacker nothing.",
   "Anvil with automine off (`chain.provider.auto_mine = False`); coop A's approval α in the pending pool.",
   "Attacker copies α and sends it with priority fee 10 gwei; the DApp's transaction pays 1 gwei.",
   "1) Both transactions pending. 2) Mine one block. 3) Read the receipts and balances.",
   "Attacker's transaction is first and succeeds; balanceOf[A] +20×10^18; balanceOf[attacker] = 0. The DApp's transaction "
   f"reverts already credited. The attacker only paid gas (≈ {AM_LATER / 1000:.0f}k gas).",
   "Pass if the credits reach A and the attacker's credit balance is 0.",
   "test_frontrun_approval_cannot_redirect_credits on Anvil (real ordering by fee). Limit: the honest relayer still loses the gas of a reverted call.")

doc.add_heading("Edge-of-design cards (cannot be fully stopped: test and document the limit)", 2)
t4("T4-07 · Leaked verifier key",
   "Measure what an attacker holding V's key can and cannot do, and show that revocation works.",
   "Attacker has V's private key. Public reports: R1 20 t (uncredited) on A's field; no report on field-season 20262.",
   "Approvals signed with V's key for: R1 at 20 t; R1 at 25 t; 20262 at 10 t; then admin calls setVerifier(V, False).",
   "1) Submit each approval. 2) Revoke V. 3) Submit a new approval and an approval V signed before the revocation.",
   "20 t → mint succeeds, credits go to A (attacker balance 0). 25 t → report mismatch. 20262 → no report. After "
   "revocation: VerifierSet(V, False), and both approvals → bad signature.",
   "Pass if no mint ever exceeds the public report (so never the cap) and every approval after revocation fails.",
   "test_leaked_verifier_key_limits. **Limit:** until revocation the attacker can approve every public, uncredited report "
   "up to its claimed amount, including reports the AI flagged; honest approvals signed before revocation must be re-signed.")
t4("T4-08 · Colluding verifier and cooperative",
   "Show that an inflated claim under the cap is minted when the verifier colludes, and record what off-chain evidence remains.",
   "Report R02454 (test split, fraud type inflated_claim): registered 11.97 ha, claim 64.866 t = 5.42 t per registered ha, "
   "under the cap of 71.82 t; claim_vs_formula 2.02.",
   "registerField(h, A, 1197); submitReport(h, 20261, 64.866×10^18, e); V signs 64.866 t.",
   "1) Submit report. 2) Submit approval. 3) Look up the report's flags.",
   "Mint succeeds (64.866 credits to A): no on-chain check can stop it. Off-chain (pilot, 25/11/2026, "
   "scripts/evaluate_detectors.py settings: seed 42, contamination 0.05, Isolation Forest trained on the train split): "
   "risk score 0.624 (99.9th percentile of 5 000 reports) against a flag threshold of 0.544 (94.9th percentile: "
   "256 of 5 000 reports score above it), flag_ai = 1, flag_rule = 1.",
   "Pass if the mint succeeds and the risk score and flags are written into the test log next to the transaction hash.",
   "test_colluding_verifier_under_cap (Anvil). **Limit:** 8 of the 37 under-cap inflated_claim reports and 38 of the 41 "
   "slight_inflation reports are flagged by no detector (same pilot); with a colluding verifier these are minted and "
   "only an audit of the public reports can find them. Future: 2-of-3 verifier signatures.")
t4("T4-09 · Leaked registry salt",
   "Show that a leaked salt costs privacy but not credit safety.",
   "50 fields registered with canonical IDs <5-digit commune>/<sheet>/<parcel>; attacker knows the salt and the format.",
   "Candidate space 10 communes × 50 sheets × 999 parcels ≈ 500 000 IDs; FieldRegistered events from the chain.",
   "1) Hash every candidate with the salt and match against the events. 2) Re-run T4-02.",
   "All 50 IDs recovered (expected < 10 s in Python; basis: ≈ 3 µs per keccak × 500 000); without the salt, 0 recovered. "
   "T4-02 still passes: field exists and not cooperative are unaffected.",
   "Pass if 50/50 are recovered with the salt, 0/50 without, and T4-02 passes.",
   "test_leaked_salt_privacy_only (off-chain brute force + Anvil). **Limit:** the salt cannot be rotated without re-registering "
   "every field, because one shared salt is what makes duplicate plots collide (interfaces v0.4).")
t4("T4-10 · Compromised admin key",
   "Document that a stolen admin key can create credits from nothing, and test that it cannot do so silently.",
   "Attacker holds the admin key and controls address X.",
   "registerField(fake h, X, 100 000) (1 000 ha); setVerifier(K, True) for the attacker's key K; transferAdmin(X).",
   "1) Do the admin calls. 2) X reports 6 000 t (exactly the cap); K approves; mint. 3) Variant: the real admin calls "
   "transferAdmin(new safe key) before the attacker does. 4) Count events.",
   "All steps succeed (6 000 credits minted to X): the design cannot stop this. Every admin call emitted an event "
   "(FieldRegistered, VerifierSet, AdminChanged); an off-chain monitor that compares VerifierSet and AdminChanged with "
   "the published lists flags K and X in the same block. In variant 3 the old key gets not admin afterwards.",
   "Pass if the number of admin events equals the number of admin transactions (100 % auditable), the monitor flags K "
   "and X, and after a rotation the old key reverts not admin.",
   "test_admin_actions_are_auditable, test_admin_rotation. **Limit:** transferAdmin is one step (v0.6), so whoever "
   "uses the stolen key first wins: the attacker can lock the real admin out. Future: two-step handover or multisig admin.")
doc.add_heading("Core cards added for interfaces v0.6–v0.8 (must be blocked)", 2)
t4("T4-11 · Same evidence for two field-seasons (duplicate_evidence, B3)",
   "Show that one evidence file can earn credits only once (check 6 of approveAndMint, interfaces v0.6).",
   "Coop A owns fields F1 and F2, both registered; verifier V set.",
   "submitReport(F1, 20261, 20 t, e) and submitReport(F2, 20261, 18 t, e) with the same evidenceHash e (SHA-256 of one "
   "file); V signs both with fresh nonces. Hypothesis: 200 random pairs of field-seasons sharing one random e.",
   "1) Submit both reports (submitReport does not check evidence, so both are stored). 2) Mint F1. 3) Mint F2.",
   "Step 2 mints 20×10^18 and sets usedEvidence[e]. Step 3 reverts evidence used; credited[F2 key] stays False, "
   "balanceOf[A] and totalSupply unchanged by step 3. The off-chain registry check flags the pair earlier "
   "(Week 3: recall 1.00 for duplicate_evidence), so the verifier should not sign the second one at all.",
   "Pass if the second mint reverts evidence used in 200/200 cases and the first mint is unaffected.",
   "test_duplicate_evidence_rejected, test_evidence_property (Hypothesis, 200 examples). Note: the check sits in "
   "approveAndMint, so a reused evidence hash can still be reported publicly; it just can never be minted twice.")
t4("T4-12 · Resale or reuse of retired credits",
   "Show that a retired tonne can never be transferred, listed, sold or retired again (burn on retirement, I2).",
   "Buyer B holds 25 credits; marketplace deployed.",
   "B retires 25 (beneficiary \"Company X 2026\"); then tries transfer(C, 25), approve + list(25, price), retire(25) again. "
   "Hypothesis: 200 random (balance, retired amount r, follow-up action, amount) with amount > balance − r.",
   "1) Retire. 2) Each follow-up action. 3) Read balances, totalSupply and listings.",
   "Retire: Transfer(B, empty, 25×10^18), CreditRetired, balanceOf[B] = 0, totalSupply −25×10^18. transfer and retire "
   "again → insufficient balance; list (after approve) → insufficient balance from the credit token, no listing "
   "created (without approve: insufficient allowance first). totalSupply never rises again.",
   "Pass if every follow-up reverts with the listed message in 200/200 cases and totalSupply = minted − retired after "
   "every case.",
   "test_retired_credits_cannot_move, test_retire_property (Hypothesis). Proves the forbidden transition Retired → "
   "transfer / list / retire in Section 1.3.")
t4("T4-13 · Seller retires or moves credits that are listed",
   "Show that credits in escrow cannot be retired or transferred by the seller while they are for sale.",
   "Coop A holds 10 credits and lists 6 at 6.53 TestUSD (escrow 6, A keeps 4).",
   "A calls retire(5), transfer(C, 5), then cancel(1) and retire(5) again.",
   "1) List. 2) retire(5). 3) transfer(C, 5). 4) cancel(1). 5) retire(5).",
   "Steps 2 and 3 revert insufficient balance (A holds only 4; the 6 are in the marketplace's balance); listings[1].amount "
   "stays 6 and escrow stays 6. After cancel, A holds 10 and retire(5) succeeds. A buyer can still buy the 6 before the "
   "cancel, so no listed credit is ever retired.",
   "Pass if steps 2–3 give the exact message with no state change and step 5 succeeds.",
   "test_listed_credits_cannot_be_retired. Proves the forbidden transition Listed → retire / transfer by the seller in Section 1.3.")

# ----------------------------------------------------------------------------- F. T5 cards
doc.add_heading("E. T5 gas and latency cards (Section 2.3, W4-15)", 1)
para("Gas runs on Anvil: each function at three or more configurations, 10 calls per configuration with different data "
     "(field hashes, seasons, amounts, nonces, beneficiaries), reading `receipt.gas_used`. The expected values are "
     "calculations from EVM opcode costs (EIP-2929 cold/warm access, EIP-2200 storage writes, EIP-3529 refunds) in "
     "`scripts/gas_budget.py`, to be replaced by the Week 5 Anvil measurements. **Rejected if** a measured mean is more "
     "than ±50 % from the expected value (H3a, the tolerance in Section 1.3; then the derivation or the storage layout is "
     "reviewed before the budget is reused), or if a configuration that should be flat grows by more than 1 % (H3c).", 10.5)


def gas_rows(fn):
    return [(c, gg, d) for f, c, gg, d in EST if f == fn]


def t5(title, fn, extra):
    card(title, [
        ("Configurations", "\n".join(f"{c}: expected ≈ {gg:,} gas" for c, gg, _ in gas_rows(fn))),
        ("Basis", "; ".join(dict.fromkeys(d for _, _, d in gas_rows(fn) if d)) or "calculation"),
        ("Check / rejected if", extra),
    ], label_w=3.2)


t5("T5-01 · approveAndMint", "approveAndMint",
   f"Includes the v0.6 usedEvidence check (+22,100: one cold read and one new slot), so a later mint is ≈ "
   f"{AM_LATER / 1000:.0f}k and a cooperative's first ≈ {AM_FIRST / 1000:.0f}k, inside Section 1.3's ≈ 115k–135k range "
   f"(+≈ 17k for a first mint). H3c: flat in the number of earlier mints because all storage is HashMap; rejected if "
   f"the mean after 100 earlier mints is more than 1 % above the mean after 1.")
t5("T5-02 · submitReport", "submitReport",
   "Resubmission must be cheaper than a first report by ≈ 34k (two slots updated instead of created); rejected if not.")
t5("T5-03 · retire (beneficiary 1, 32 and 64 bytes)", "retire",
   "Grows with the beneficiary length only through calldata and the event (≈ 1k from 1 to 64 bytes); rejected if > 3k. "
   "65 bytes cannot be sent (String[64]): ABI decoding reverts.")
t5("T5-04 · list", "list",
   "First listing of the marketplace is ≈ 34k higher (escrow balance and listing counter created); rejected if later listings grow with the number of listings.")
t5("T5-05 · buy (full vs partial fill)", "buy",
   "A full fill is cheaper than a partial fill by the 4,800 refund for clearing the listing amount; rejected if a full fill costs more.")
t5("T5-06 · registerField (10 new fields)", "registerField",
   "Flat: rejected if the 100th field costs more than 1 % above the first.")
card("T5-07 · Remaining functions (3 configurations each, 10 calls each)", [
    ("Configurations", "\n".join(f"{f} – {c}: ≈ {gg:,}" for f, c, gg, _ in EST
                                 if f in ("setVerifier", "transferAdmin", "cancel", "transfer", "approve",
                                          "transferFrom", "TestUSD.mint"))),
    ("Basis", "Calculation (scripts/gas_budget.py); the refund cases subtract 4,800 for a slot set to zero."),
    ("Check / rejected if", "Same ±50 % rule (H3a). Sepolia receipts in T5-L must match Anvil within 2 % for the same "
                            "call (Anvil started with the same hardfork as Sepolia); rejected if not."),
], label_w=3.2)
card("T5-L · Latency on Sepolia (submitReport, approveAndMint, buy, retire)", [
    ("Objective", "Time from sending a transaction to its receipt with 1 confirmation, as a user of the DApp would see it."),
    ("Plan", "30 transactions per function = 120 in total, split over two time windows: W1 Tue 01/12 or later, 08:00–10:00 ICT; "
             "W2 Sat, 20:00–22:00 ICT (15 per function per window). Sent one at a time from the funding wallet; "
             "priority fee 1.5 gwei (above the 1.0 gwei median tip seen on 25/11). Never Anvil timing."),
    ("Measured", "t_send just before eth_sendRawTransaction, t_receipt when the receipt is first returned (polled every 1 s); "
                 "latency = t_receipt − t_send. Also block number, gasUsed and effectiveGasPrice. "
                 "Reported per function and window: median, p95, max."),
    ("Expected", "H3d: median ≈ 12–24 s per function and window (basis: 12 s slots: the transaction waits for the next "
                 "slot and usually lands in the first or second block, plus ≤ 1 s polling). p95 and max are reported "
                 "descriptively, without a threshold (30 transactions per function are too few for a stable p95)."),
    ("Rejected if", "The median is outside 12–24 s in either window, or more than 1 of 30 transactions is not included "
                    "within 3 minutes (then re-run that window with a higher tip and report both runs)."),
    ("Runs", "scripts/latency_sepolia.py (Phase 3) with web3 7.16.0 against SEPOLIA_RPC_URL = PublicNode "
             "(https://ethereum-sepolia-rpc.publicnode.com, no API key); raw log in a CSV."),
], label_w=3.2)

# ----------------------------------------------------------------------------- G. Table 3 and budget
doc.add_heading("F. Rows for Table 3 and the Sepolia budget (Section 2.4, W4-14/W4-15)", 1)
T3ROWS = [
    ["T3", f"Functional tests ({len(T3)} rows of Table 2), 1 run per case (deterministic)", f"{len(T3)}/{len(T3)} pass", "Mechanism: checks and messages fixed by interfaces v0.8", "Any wrong message or any state change on a revert"],
    ["T4-01", "Replay / nonce, 200 random nonces", "already credited, then nonce used; 200/200", "Check order in v0.8", "Any second mint"],
    ["T4-02", "Same plot, two coops; 200 random callers", "field exists, not cooperative; 200/200", "Shared salt, registry", "Second coop registers or reports"],
    ["T4-03", "Cap boundary, 200 pairs", "Accepted iff amount ≤ area × 6×10^16; 200/200", "Calculation", "Any disagreement with the Python rule"],
    ["T4-04", "Reentrancy via payment token", "Outer call reverts or a single sale; state unchanged", "@nonreentrant + effects first", "Any second sale"],
    ["T4-05", "Wrong chain / contract, 200 chain IDs", "bad signature; 200/200", "chain.id and self are signed", "Any mint"],
    ["T4-06", "Front-running", "Credits to coop; attacker balance 0", "Recipient rule", "Attacker receives credits"],
    ["T4-07", "Leaked verifier key", "Mint ≤ report; bad signature after revocation", "Report-first rule", "Mint above report or after revocation"],
    ["T4-08", "Colluding verifier, R02454", "Mint succeeds; risk 0.624 (> 0.544), flag_ai = flag_rule = 1", "Pilot 25/11/2026 (off-chain)", "Risk score not recorded with the tx"],
    ["T4-09", "Leaked salt", "50/50 IDs recovered, < 10 s; T4-02 still passes", "Calculation (≈ 3 µs per hash)", "T4-02 fails"],
    ["T4-10", "Compromised admin", "100 % of admin actions emit events", "Mechanism", "Any admin action without an event"],
    ["T4-11", "Duplicate evidence, 200 pairs", "Second mint → evidence used; 200/200", "usedEvidence check (v0.6)", "Any second mint with the same evidence"],
    ["T4-12", "Retired credits reused, 200 cases", "insufficient balance (allowance first for list); 200/200", "Burn on retire", "Any retired tonne moves again"],
    ["T4-13", "Seller retires / moves listed credits", "insufficient balance; listing unchanged", "Escrow in the marketplace", "Any listed credit retired or moved"],
    ["T5-01…07", "Gas, 3+ configs × 10 calls", "Section E values ± 50 %; flat configs within 1 %", "Calculation, then Week 5 measurements", "Outside ± 50 % (H3a) or growth > 1 % (H3c)"],
    ["T5 (Sepolia)", "Receipt gas vs Anvil", "Equal within 2 %", "Same EVM rules", "Difference > 2 %"],
    ["T5-L", "Latency, 30 tx × 4 functions, 2 windows", "Median ≈ 12–24 s; p95 and max descriptive", "12 s slots", "Median outside 12–24 s (H3d) or > 1/30 not included in 3 min"],
]
table(["ID", "Test / metric", "Expected", "Basis", "Rejected if"], T3ROWS, [1.7, 4.2, 4.3, 3.6, 3.2], 9)
caption("Table 3 rows for T3, T4 and T5 (all expected except T4-08's risk score, which is a pilot).")

para("**Sepolia gas price (pilot, 25/11/2026 ≈ 09:00 UTC).** `eth_feeHistory` over the last 1,024 blocks "
     "(≈ 3.4 hours, from block 12,207,559) on a public Sepolia RPC: base fee 9–25 wei (practically zero), median priority "
     "tip 1.0 gwei, highest 90th-percentile tip 2.7 gwei. The budget assumes **3 gwei** (above every tip seen) and keeps the "
     "Week 4 plan's 10 gwei as a stress case. RPC: PublicNode (https://ethereum-sepolia-rpc.publicnode.com, no API "
     "key), the same endpoint the latency script and the wallet script use. sepolia.etherscan.io/gastracker blocks "
     "automated access, so it is checked by hand in Week 5 before the first Sepolia run.", 10.5)
brows = [[item, calc, f"{gas / 1e6:.2f}M"] for item, calc, gas in ROWS]
brows.append(["Total", "", f"{TOTAL / 1e6:.2f}M"])
brows.append(["Cost at 3 gwei", f"{TOTAL / 1e6:.2f}M × 3 gwei = {eth(TOTAL, ASSUMED_GWEI):.3f}; × 2 safety", f"{eth(TOTAL, ASSUMED_GWEI, MARGIN):.2f} SepoliaETH (minimum)"])
brows.append(["Stress case at 10 gwei", f"{TOTAL / 1e6:.2f}M × 10 gwei = {eth(TOTAL, STRESS_GWEI):.3f}; × 2 safety", f"{eth(TOTAL, STRESS_GWEI, MARGIN):.2f} SepoliaETH (target)"])
brows.append(["Reduced plan", "20 latency tx per function, 1 deployment attempt, the 3 T6 flows on that one deployment",
              f"{REDUCED / 1e6:.2f}M → {eth(REDUCED, ASSUMED_GWEI, MARGIN):.2f} SepoliaETH at 3 gwei × 2"])
brows.append(["Available (W4-04, pilot)", f"Funding wallet {WALLET[:6]}…{WALLET[-4:]}", WALLET_BALANCE])
table(["Item", "Calculation", "Gas / ETH"], brows, [4.2, 8.3, 4.5])
caption("Sepolia budget (expected; per-call gas from Section E, upper configuration used for every call).")
para(f"**Decision (01/12/2026).** The balance is 0, below 0.17 SepoliaETH, so the **reduced Sepolia plan is confirmed**: "
     f"{REDUCED / 1e6:.2f}M gas, {eth(REDUCED, ASSUMED_GWEI, MARGIN):.2f} SepoliaETH at 3 gwei with the 2× margin. Faucet "
     f"requests (at least 2 faucets a day) continue; if the balance reaches {eth(TOTAL, ASSUMED_GWEI, MARGIN):.2f} before "
     f"the Week 6 Sepolia runs, the full plan is used instead, and the report says which plan ran. The full plan now "
     f"includes 3 end-to-end T6 runs (Lộc's T6-01), each on a fresh deployment as its set-up requires.", 10.5)

# ----------------------------------------------------------------------------- G. hypotheses
doc.add_heading("G. Hypotheses H3a–H3d for Section 2.1 and Table 4 (W4-15)", 1)
para("Each hypothesis has a number, a basis, a rejection condition and what we do if it is rejected. Section 1.3 already "
     "quotes H3a (±50 % gas tolerance). Đạt reviews these rows; H3e–H3g (Đạt) cover the T1 cards.", 10.5)
H3 = [
    ["H3a", "Measured gas of every function and configuration is within ±50 % of the estimate",
     f"T5-01…07 values (e.g. approveAndMint ≈ {AM_LATER / 1000:.0f}k later, ≈ {AM_FIRST / 1000:.0f}k first)",
     "Calculation from the EVM gas schedule (scripts/gas_budget.py; Section 1.3)",
     "Any configuration's mean more than 50 % above or below its estimate",
     "Trace the call (Ape gas report / trace) to find the extra or missing storage write; fix the derivation or the "
     "storage layout, re-run the budget, report both numbers"],
    ["H3b", "Every rejected T3 case and every core T4 attack reverts with the exact message and leaves the state unchanged",
     f"100 %: {len(T3)}/{len(T3)} T3 rejected cases; T4-01…06 and T4-11…13 incl. 200/200 property cases",
     "Mechanism: the check order and messages fixed in interfaces v0.8",
     "Any wrong or missing message, or any state change after a revert",
     "Find the check that ran out of order or is missing; fix the contract before the interface freeze (or record the "
     "change in interfaces.md), re-run the whole suite and report the failure"],
    ["H3c", "approveAndMint gas does not grow with the number of earlier mints",
     f"Difference < 1 % between after 1 and after 100 earlier mints ({AM_LATER:,} both, expected)",
     "Mechanism: HashMap storage, no loops or arrays", "Difference ≥ 1 %",
     "Look for a growing structure (array, loop, counter) in the mint path and replace it; report the growth per mint "
     "and its cost at 1,000 mints"],
    ["H3d", "Sepolia latency to 1 confirmation (submitReport, approveAndMint, buy, retire)",
     "Median ≈ 12–24 s per function and window; p95 reported descriptively only",
     "Mechanism: 12 s slots; first or second block after sending; ≤ 1 s polling",
     "Median outside 12–24 s in either window",
     "Compare the two windows and the tips paid; re-run the slow window with a higher tip and check the RPC polling "
     "delay; report both runs and the cause"],
]
table(["Hyp.", "Statement", "Expected (number)", "Basis", "Rejected if", "If rejected"], H3,
      [1.1, 3.2, 3.0, 2.8, 2.5, 4.4], 8.5)
caption("Table 4 rows H3a–H3d (expected results; nothing has been measured yet).")

# ----------------------------------------------------------------------------- B. wallet
doc.add_heading("H. Funding wallet (W4-04, not for the report)", 1)
bullet(f"Created on 01/12/2026 with `python scripts/funding_wallet.py new` (environment 2): test-only address "
       f"`{WALLET}`; the key is in `.env` as DEPLOYER_PRIVATE_KEY (git ignores `.env`) and was never printed. The "
       "funding wallet is also the deployer.")
bullet(f"Balance (pilot): {WALLET_BALANCE}. For the Notes column of W4-04 and for Phú.")
bullet("RPC confirmed: PublicNode, `SEPOLIA_RPC_URL=https://ethereum-sepolia-rpc.publicnode.com` in `.env` (no API key).")
bullet("Request from at least two faucets every day (for example Google Cloud Web3 faucet and the Sepolia PoW faucet) "
       "until the target is reached; faucets that need a mainnet balance are skipped.")
bullet("`python scripts/funding_wallet.py balance` prints date, address and balance; copy that line into the Notes column of W4-04 and send it to Phú.")

# ----------------------------------------------------------------------------- H. questions
doc.add_heading("I. Đạt's answers to H1–H7 and where they changed this file (not for the report)", 1)
for q in [
    "**H1 Listing getter** → public `listings(id)` and `nextListingId()`, IDs from 1 (v0.6–v0.7): step card 8, T3-17.",
    "**H2 Rounding in buy** → cost rounded up, (amount × price + 10^18 − 1) // 10^18 (v0.6): step card 8, new T3-22.",
    "**H3 ERC-20 events** → Transfer on mint, burn and transfer; Approval on approve (v0.6): T3-06, T3-08, T4-12.",
    "**H4 Admin rotation** → one-step `transferAdmin` with AdminChanged, `zero address` (v0.6): new T3-18, T3-19; T4-10.",
    "**H5 Evidence reuse** → `usedEvidence`, `evidence used` as check 6 of 8 in approveAndMint (v0.6): T3-06, new "
    "T3-21, T4-11 rewritten, mint gas +22.1k (T5-01, budget).",
    "**H6 Zero area** → `zero area` in registerField (v0.6): new T3-20.",
    "**H7 Canonical field ID** → `canonical_field_id()` (v0.7): T4-02, T4-09.",
]:
    bullet(q, 10.5)

doc.save(OUT)
print("wrote", OUT)
