#!/usr/bin/env python3
"""Build docs/week4/W4_Bao.docx: Bao's Week 4 sections (W4-03, W4-04, W4-13, W4-14, W4-15).

    .venv\\Scripts\\python docs\\week4\\build_w4_bao.py

Gas and budget numbers are imported from scripts/gas_budget.py, so a pilot update there
flows into the document. Names and revert messages follow docs/interfaces.md v0.5.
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


# reduced plan if the faucets fall short: 20 latency calls per function, one deploy attempt
def reduced_total(n=20):
    sr, am, by, rt = g("submitReport", "first"), g("approveAndMint", "cooperative's first"), \
        g("buy", "partial fill, new buyer"), g("retire", "beneficiary of 64")
    setup = g("setVerifier", "add") + n * (g("registerField", "10 new") + g("list", "first") + g("approve", "new")) \
        + 3 * (g("TestUSD.mint", "very first") + g("approve", "new"))
    return n * (sr + am + by + rt) + setup + 3_100_000 + ROWS[3][2]


REDUCED = reduced_total()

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
     "Draft of 25/11/2026 · Names and revert messages: `docs/interfaces.md` v0.5", 10, italic=True, after=8)

table(["Part", "Goes to report section", "Status on 25/11/2026"], [
    ["A. Tool versions and environment (W4-03)", "1.5 (via Lộc)", "Done except Anvil, which still has to be installed (Section A)"],
    ["B. Step card 8: Trading (W4-13)", "1.2", "Draft; align with Đạt's Section 1.3 on Sat 28/11"],
    ["C. Table 2: functional tests T3 (W4-13)", "2.3", "Draft, 17 rows"],
    ["D. T4 security cards (W4-14)", "2.3", "11 cards: 6 core, 5 edge of design"],
    ["E. T5 gas and latency cards (W4-15)", "2.3", "Draft; expected gas to be replaced by Đạt's pilot"],
    ["F. Rows for Table 3 and the Sepolia budget (W4-14, W4-15)", "2.4", "Draft"],
    ["G. Funding wallet (W4-04)", "Notes column of W4-04", "Script ready; wallet not created yet (balance 0)"],
    ["H. Questions for Đạt before the interface freeze", "not in the report", "7 questions"],
], [5.6, 4.4, 7.0])
doc.add_paragraph().paragraph_format.space_after = Pt(0)

para("**Pilot vs expected.** Only four things in this file were actually run, each marked “pilot” with its date and "
     "setting: the tool versions (A), the Sepolia fee history (F), the risk score of report R02454 (card T4-08) "
     "and the Python signing example (A). Every gas, latency and pass-rate number is an **expected** result with a "
     "basis and a “rejected if” condition. The contracts do not exist yet, so no contract test has been run.", 10.5)

# ----------------------------------------------------------------------------- A. versions
doc.add_heading("A. Tool versions and environment (Section 1.5, W4-03)", 1)
para("Recorded on 25/11/2026 with `scripts/record_versions.sh`; the full output (both `pip freeze` lists) is in "
     "`versions.txt`, exact pins in `requirements.txt` and `requirements-chain.txt`.")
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
    ["Anvil (Foundry)", "not installed yet: run `foundryup` in WSL, then re-run the script", "Local chain for gas runs"],
], [4.2, 7.0, 5.8])
caption("Table A. Tool versions (pilot record, 25/11/2026).")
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
              "buy(listingId: uint256, amount: uint256): the buyer first calls TestUSD.approve(marketplace, paid).\n"
              "cancel(listingId: uint256).\n"
              "Size: 68 bytes of calldata per call; one listing = 3 storage slots (seller, amount, price).\n"
              "Example: cooperative 0xC0…01 lists 10 credits at 6.53 TestUSD (the 2023 voluntary-market average used in RQ1): "
              "list(10×10^18, 6.53×10^18) → listingId 1. Buyer 0xB0…02 approves 26.12 TestUSD and calls buy(1, 4×10^18)."),
    ("Processing", "list(amount, price):\n"
                   "  assert amount > 0, \"zero amount\"\n"
                   "  # credit token reverts: insufficient allowance/balance\n"
                   "  credit.transferFrom(msg.sender, self, amount)\n"
                   "  id = nextListingId; nextListingId += 1\n"
                   "  listings[id] = Listing(msg.sender, amount, price)\n"
                   "  log Listed(id, msg.sender, amount, price); return id\n"
                   "@nonreentrant\n"
                   "buy(id, amount):\n"
                   "  assert amount > 0, \"zero amount\"\n"
                   "  L = listings[id]   # unknown/cancelled id: L.amount = 0\n"
                   "  assert amount <= L.amount, \"not enough listed\"\n"
                   "  paid = amount * L.price // 10**18\n"
                   "  listings[id].amount = L.amount - amount  # effect first\n"
                   "  assert payment.transferFrom(msg.sender, L.seller, paid),\n"
                   "         \"payment failed\"            # pull TestUSD\n"
                   "  credit.transfer(msg.sender, amount)  # out of escrow\n"
                   "  log Sold(id, msg.sender, amount, paid)\n"
                   "@nonreentrant\n"
                   "cancel(id):\n"
                   "  assert msg.sender == listings[id].seller, \"not seller\"\n"
                   "  rest = listings[id].amount; listings[id].amount = 0\n"
                   "  credit.transfer(msg.sender, rest); log Cancelled(id)"),
    ("Parameters", "price: TestUSD per credit × 10^18 (6.53 TestUSD = 6530000000000000000). Scale 10^18 in paid. "
                   "Token addresses fixed in __init__(credit, payment), so tests can plug in a mock or malicious payment token. "
                   "@nonreentrant: one global lock in Vyper 0.4 (transient storage on Cancun), used by buy and cancel."),
    ("Libraries / tools", "Vyper 0.4.3; eth-ape 0.8.55 with ape-vyper 0.8.13 and ape-foundry 0.8.14; Anvil (Foundry, version in "
                          "versions.txt once installed); web3.py 7.16.0 for the DApp; Python 3.12.3 (WSL)."),
    ("Output", "State: listings[1].amount 10 → 6 credits; buyer +4 credits; cooperative +26.12 TestUSD; "
               "credit.balanceOf(marketplace) 10 → 6.\n"
               "Event: Sold(listingId=1, buyer=0xB0…02, amount=4000000000000000000, paid=26120000000000000000)."),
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
                            "paid rounds down: below 1 TestUSD per credit, a buy of fewer than 10^18 / price wei gets paid = 0 "
                            "(question H2); amount × price overflow reverts (checked arithmetic); cancelling twice returns 0 "
                            "credits and logs Cancelled again; a seller may buy their own listing (only gas lost); "
                            "retiring listed credits reverts insufficient balance (attack C3)."),
    ("Est. run time", "Expected, Anvil: under 0.1 s per call (in-process chain; this is not latency). "
                      "Expected, Sepolia: buy to 1 confirmation median 6–18 s, p95 ≤ 30 s (basis: 12 s slot time; "
                      "rejected if median > 30 s); measured in card T5-L."),
    ("Improvement", "Not one of I1–I3. Design choices against a plain allowance-based listing: escrow stops double selling and "
                    "selling retired credits; one atomic @nonreentrant swap replaces pay-then-deliver, so neither side carries "
                    "counterparty risk; the injectable payment token makes the reentrancy and payment-failure tests possible."),
], mono_fields=("Processing",))

# ----------------------------------------------------------------------------- D. Table 2
doc.add_heading("C. Table 2: functional tests T3 (Section 2.3, W4-13)", 1)
para("Every external function in interfaces v0.5 has one valid case (expected state change and event) and one "
     "rejected case (exact revert message, and no state change). Each rejected case is built so that its check is the "
     "first one to fail in the order fixed by interfaces v0.5. Set-up for all rows: field 5.25 ha (`registeredArea` 525), "
     "season 20261, report 20 t, price 6.53 TestUSD. Letters in brackets point to the 37-case attack plan (W3-10).", 10.5)
T3 = [
    ["T3-01", "setVerifier", "Admin adds key V → isVerifier[V] = True; VerifierSet(V, True)", "Non-admin → not admin (E1)"],
    ["T3-02", "registerField", "Admin registers h for coop A, 525 → fieldCooperative[h] = A, registeredArea[h] = 525; FieldRegistered(h, A, 525)",
     "Same h again, for coop B → field exists (B1)"],
    ["T3-03", "submitReport", "Coop A reports 20 t, evidence e → reportedAmount[key] = 20×10^18, reportedEvidence[key] = e; ReportSubmitted(key, A, 20×10^18, e)",
     "Coop B reports on A's field → not cooperative (B5)"],
    ["T3-04", "submitReport (cap)", "Exactly 525 × 6×10^16 = 31.5×10^18 → stored", "31.5×10^18 + 1 wei → over cap (B7)"],
    ["T3-05", "submitReport (resubmit)", "Second report 18 t, evidence e2 before minting → both values overwritten; ReportSubmitted again",
     "New report after the field-season is minted → already credited (B6)"],
    ["T3-06", "approveAndMint", "Signed approval 20 t, e, nonce n → balanceOf[A] +20×10^18, totalSupply +20×10^18, credited[key], usedNonces[n]; CreditsMinted(key, A, 20×10^18, e, V, n)",
     "Field-season with no report → no report (A6)"],
    ["T3-07", "approveAndMint (partial)", "Approve 15 t of a 20 t report → A +15×10^18; field-season closed (5 t can never be minted)",
     "Approve 25 t → report mismatch (A7)"],
    ["T3-08", "retire", "Holder retires 10 → balance −10×10^18, totalSupply −10×10^18; CreditRetired(holder, 10×10^18, \"Acme Rice Co.\")",
     "More than the balance → insufficient balance (C2)"],
    ["T3-09", "transfer", "5 credits to C → A −5×10^18, C +5×10^18; Transfer(A, C, 5×10^18)", "More than the balance → insufficient balance"],
    ["T3-10", "approve / transferFrom", "A approves S for 10; S moves 4 to C → balances updated, allowance 10 → 6; Approval, Transfer",
     "S moves 7 (above the 6 left) → insufficient allowance. (approve itself has no revert path in v0.5)"],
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
    ["T3-17", "View functions", "admin, isVerifier, fieldCooperative, registeredArea, credited, reportedAmount, reportedEvidence, usedNonces, balanceOf, totalSupply, allowance return the values set in T3-01 to T3-16",
     "Unknown key → 0, False or the empty address; views never revert"],
]
table(["ID", "Function", "Valid case → expected state and event", "Rejected case → exact revert"], T3, [1.3, 2.6, 7.6, 5.5], 9)
caption("Table 2. Functional tests T3: one valid and one rejected case per external function (interfaces v0.5).")
para("**Pass criterion for every row:** the valid case produces exactly the listed state change and event fields; the "
     "rejected case reverts with exactly the listed message and every balance, allowance, listing and mapping read before "
     "the call is unchanged after it. **Expected:** 17/17 rows pass (basis: the checks and messages are fixed by "
     "interfaces v0.5). **Rejected if** any message differs or any state changes on a revert.", 10.5)

# ----------------------------------------------------------------------------- E. T4 cards
doc.add_heading("D. T4 security cards (Section 2.3, W4-14)", 1)
para("Six core cards must be blocked; five edge-of-design cards test attacks the design **cannot** fully stop and record "
     "the limit. Environment for all cards: Ape 0.8.55 + pytest 8.4.2 on Anvil (local chain 31337), then the same suite "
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
   "Approval α1 = (h, 20261, 20 t, e1, n1) signed by V. Hypothesis: n1 = random 32 bytes; second field-season 20262 with report R2.",
   "1) Submit α1 → mint. 2) Submit α1 again. 3) Submit R2, then α2 for 20262 signed with the same n1. "
   "4) Submit α2' for 20262 with a fresh nonce n2 ≠ n1.",
   "Step 1 mints 20×10^18 to A. Step 2 reverts already credited (check 3 runs before the nonce). Step 3 reverts nonce used. "
   "Step 4 mints. After steps 2–3, totalSupply and balanceOf[A] are unchanged.",
   "Pass if all 200 examples give exactly these four outcomes; fail on any other message or any balance change on a revert.",
   "test_replayed_signature_rejected, test_reused_nonce_rejected, test_nonce_property (Hypothesis, 200 examples, ≈ 800 tx, expected ≈ 30–60 s on Anvil).")
t4("T4-02 · Same plot, two cooperatives (B1, B5) + 200 random callers",
   "Show that one cadastral plot can belong to only one cooperative and that only that cooperative can report on it.",
   "Plot ID commune01/sheet12/parcel457, salt from .env; coops A and B.",
   "h = keccak256(\"<salt>:commune01/sheet12/parcel457\"). Hypothesis: 200 random (caller, function) pairs, caller from "
   "{admin, A, B, V, buyer, 5 impersonated random addresses}, function from {registerField, setVerifier, submitReport on A's field, TestUSD.mint}.",
   "1) Register h for A. 2) Register h for B. 3) B calls submitReport(h, …). 4) Run the caller property.",
   "Step 2 reverts field exists; step 3 reverts not cooperative; fieldCooperative[h] stays A. In the property, a call "
   "succeeds exactly when the caller holds the role; otherwise it reverts not admin or not cooperative.",
   "Pass if steps 2–3 give the exact messages and 200/200 property cases match the role table.",
   "test_duplicate_field_rejected, test_report_only_by_field_cooperative, test_access_control_property. "
   "Limit noted: Commune01/Sheet12/Parcel457 (other case) hashes differently, so the off-chain registry must normalise IDs before hashing (question H7).")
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
   "Report present, nonce unused, so checks 1–6 pass and only the signature check can fail.",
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
   "reverts already credited. The attacker only paid gas (≈ 115k gas).",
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
   "50 fields registered with IDs from communeNN/sheetSS/parcelPPP; attacker knows the salt and the ID format.",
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
   "registerField(fake h, X, 100 000) (1 000 ha); setVerifier(K, True) for the attacker's key K.",
   "1) Do both admin calls. 2) X reports 6 000 t (exactly the cap); K approves; mint. 3) Count events.",
   "All steps succeed (6 000 credits minted to X): the design cannot stop this. Every admin call emitted an event "
   "(FieldRegistered, VerifierSet); an off-chain monitor that compares VerifierSet with the published verifier list flags K in the same block.",
   "Pass if the number of admin events equals the number of admin transactions (100 % auditable) and the monitor flags K.",
   "test_admin_actions_are_auditable. **Limit:** v0.5 has no way to change the admin, so a stolen key can only be answered "
   "by redeploying (question H4). Future: multisig admin.")
t4("T4-11 · Same evidence for two fields (duplicate_evidence)",
   "Check whether the contracts stop one evidence file being used for two field-seasons.",
   "Coop A owns fields F1 and F2, both registered.",
   "submitReport(F1, 20261, 20 t, e) and submitReport(F2, 20261, 18 t, e) with the same evidenceHash e; both approved by V.",
   "1) Submit both reports. 2) Mint both.",
   "Both reports and both mints succeed: v0.5 has no on-chain check of evidence reuse. The off-chain registry check "
   "catches it (Week 3: recall 1.00, precision 0.27 for duplicate_evidence).",
   "Pass if both mints succeed (documents the gap); if Đạt adds a usedEvidence check (H5), the second report must revert instead.",
   "test_duplicate_evidence_not_checked_on_chain. **Limit:** only the off-chain check protects against this today.")

# ----------------------------------------------------------------------------- F. T5 cards
doc.add_heading("E. T5 gas and latency cards (Section 2.3, W4-15)", 1)
para("Gas runs on Anvil: each function at three or more configurations, 10 calls per configuration with different data "
     "(field hashes, seasons, amounts, nonces, beneficiaries), reading `receipt.gas_used`. The expected values are "
     "calculations from EVM opcode costs (EIP-2929 cold/warm access, EIP-2200 storage writes, EIP-3529 refunds) in "
     "`scripts/gas_budget.py`, to be replaced by Đạt's Anvil pilot (W4-05). **Rejected if** a measured mean is more than "
     "25 % from the expected value (then the derivation is wrong and is corrected before the budget is reused), or if a "
     "configuration that should be flat grows by more than 1 %.", 10.5)


def gas_rows(fn):
    return [(c, gg, d) for f, c, gg, d in EST if f == fn]


def t5(title, fn, extra):
    card(title, [
        ("Configurations", "\n".join(f"{c}: expected ≈ {gg:,} gas" for c, gg, _ in gas_rows(fn))),
        ("Basis", "; ".join(dict.fromkeys(d for _, _, d in gas_rows(fn) if d)) or "calculation"),
        ("Check / rejected if", extra),
    ], label_w=3.2)


t5("T5-01 · approveAndMint", "approveAndMint",
   "Flat in the number of earlier mints because all storage is HashMap: rejected if the mean after 100 earlier mints is "
   "more than 1 % above the mean after 1. First vs later mint differ by ≈ 17k (one new balance slot).")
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
                                 if f in ("setVerifier", "cancel", "transfer", "approve", "transferFrom", "TestUSD.mint"))),
    ("Basis", "Calculation (scripts/gas_budget.py); the refund cases subtract 4,800 for a slot set to zero."),
    ("Check / rejected if", "Same ±25 % rule. Sepolia receipts in T5-L must match Anvil within 2 % for the same call "
                            "(Anvil started with the same hardfork as Sepolia); rejected if not."),
], label_w=3.2)
card("T5-L · Latency on Sepolia (submitReport, approveAndMint, buy, retire)", [
    ("Objective", "Time from sending a transaction to its receipt with 1 confirmation, as a user of the DApp would see it."),
    ("Plan", "30 transactions per function = 120 in total, split over two time windows: W1 Tue 01/12 or later, 08:00–10:00 ICT; "
             "W2 Sat, 20:00–22:00 ICT (15 per function per window). Sent one at a time from the funding wallet; "
             "priority fee 1.5 gwei (above the 1.0 gwei median tip seen on 25/11). Never Anvil timing."),
    ("Measured", "t_send just before eth_sendRawTransaction, t_receipt when the receipt is first returned (polled every 1 s); "
                 "latency = t_receipt − t_send. Also block number, gasUsed and effectiveGasPrice. "
                 "Reported per function and window: median, p95, max."),
    ("Expected", "Median 6–18 s, p95 ≤ 30 s, max ≤ 60 s (basis: mechanism: 12 s slots, so an average wait of half a slot "
                 "plus up to one slot, plus ≤ 1 s polling)."),
    ("Rejected if", "Median > 30 s, or more than 1 of 30 transactions not included within 3 minutes (then re-run that window "
                    "with a higher tip and report both runs)."),
    ("Runs", "scripts/latency_sepolia.py (Phase 3) with ape-foundry/web3 7.16.0 against SEPOLIA_RPC_URL; raw log in a CSV."),
], label_w=3.2)

# ----------------------------------------------------------------------------- G. Table 3 and budget
doc.add_heading("F. Rows for Table 3 and the Sepolia budget (Section 2.4, W4-14/W4-15)", 1)
T3ROWS = [
    ["T3", "Functional tests (17 rows of Table 2)", "17/17 pass", "Mechanism: checks and messages fixed by interfaces v0.5", "Any wrong message or any state change on a revert"],
    ["T4-01", "Replay / nonce, 200 random nonces", "already credited, then nonce used; 200/200", "Check order in v0.5", "Any second mint"],
    ["T4-02", "Same plot, two coops; 200 random callers", "field exists, not cooperative; 200/200", "Shared salt, registry", "Second coop registers or reports"],
    ["T4-03", "Cap boundary, 200 pairs", "Accepted iff amount ≤ area × 6×10^16; 200/200", "Calculation", "Any disagreement with the Python rule"],
    ["T4-04", "Reentrancy via payment token", "Outer call reverts or a single sale; state unchanged", "@nonreentrant + effects first", "Any second sale"],
    ["T4-05", "Wrong chain / contract, 200 chain IDs", "bad signature; 200/200", "chain.id and self are signed", "Any mint"],
    ["T4-06", "Front-running", "Credits to coop; attacker balance 0", "Recipient rule", "Attacker receives credits"],
    ["T4-07", "Leaked verifier key", "Mint ≤ report; bad signature after revocation", "Report-first rule", "Mint above report or after revocation"],
    ["T4-08", "Colluding verifier, R02454", "Mint succeeds; risk 0.624 (> 0.544), flag_ai = flag_rule = 1", "Pilot 25/11/2026 (off-chain)", "Risk score not recorded with the tx"],
    ["T4-09", "Leaked salt", "50/50 IDs recovered, < 10 s; T4-02 still passes", "Calculation (≈ 3 µs per hash)", "T4-02 fails"],
    ["T4-10", "Compromised admin", "100 % of admin actions emit events", "Mechanism", "Any admin action without an event"],
    ["T4-11", "Duplicate evidence", "Both mints succeed (gap documented)", "v0.5 has no evidence check", "—  (changes if H5 is accepted)"],
    ["T5-01…07", "Gas, 3+ configs × 10 calls", "Section E values ± 25 %; flat configs within 1 %", "Calculation, then Đạt's pilot", "Outside ± 25 % or growth > 1 %"],
    ["T5 (Sepolia)", "Receipt gas vs Anvil", "Equal within 2 %", "Same EVM rules", "Difference > 2 %"],
    ["T5-L", "Latency, 30 tx × 4 functions, 2 windows", "Median 6–18 s, p95 ≤ 30 s, max ≤ 60 s", "12 s slots", "Median > 30 s or > 1/30 not included in 3 min"],
]
table(["ID", "Test / metric", "Expected", "Basis", "Rejected if"], T3ROWS, [1.7, 4.2, 4.3, 3.6, 3.2], 9)
caption("Table 3 rows for T3, T4 and T5 (all expected except T4-08's risk score, which is a pilot).")

para("**Sepolia gas price (pilot, 25/11/2026 ≈ 09:00 UTC).** `eth_feeHistory` over the last 1,024 blocks "
     "(≈ 3.4 hours, from block 12,207,559) on a public Sepolia RPC: base fee 9–25 wei (practically zero), median priority "
     "tip 1.0 gwei, highest 90th-percentile tip 2.7 gwei. The budget assumes **3 gwei** (above every tip seen) and keeps the "
     "Week 4 plan's 10 gwei as a stress case. sepolia.etherscan.io/gastracker blocked automated access, so Bảo checks it by "
     "hand and updates this paragraph when submitting.", 10.5)
brows = [[item, calc, f"{gas / 1e6:.2f}M"] for item, calc, gas in ROWS]
brows.append(["Total", "", f"{TOTAL / 1e6:.2f}M"])
brows.append(["Cost at 3 gwei", f"{TOTAL / 1e6:.2f}M × 3 gwei = {eth(TOTAL, ASSUMED_GWEI):.3f}; × 2 safety", f"{eth(TOTAL, ASSUMED_GWEI, MARGIN):.2f} SepoliaETH (minimum)"])
brows.append(["Stress case at 10 gwei", f"{TOTAL / 1e6:.2f}M × 10 gwei = {eth(TOTAL, STRESS_GWEI):.3f}; × 2 safety", f"{eth(TOTAL, STRESS_GWEI, MARGIN):.2f} SepoliaETH (target)"])
brows.append(["If faucets fall short", "20 latency tx per function, 1 deployment attempt", f"{REDUCED / 1e6:.2f}M → {eth(REDUCED, ASSUMED_GWEI, MARGIN):.2f} SepoliaETH at 3 gwei × 2"])
brows.append(["Available (W4-04)", "Funding wallet balance on 25/11/2026", "0 (wallet not created yet; faucet requests start once it is)"])
table(["Item", "Calculation", "Gas / ETH"], brows, [4.2, 8.3, 4.5])
caption("Sepolia budget (expected; per-call gas from Section E, upper configuration used for every call).")
para(f"**Decision rule.** Phase 3 starts with at least {eth(TOTAL, ASSUMED_GWEI, MARGIN):.2f} SepoliaETH; faucet requests "
     f"continue daily until {eth(TOTAL, STRESS_GWEI, MARGIN):.2f}. If the balance is still below "
     f"{eth(TOTAL, ASSUMED_GWEI, MARGIN):.2f} on Mon 30/11, the reduced plan is used and the report says so.", 10.5)

# ----------------------------------------------------------------------------- B. wallet
doc.add_heading("G. Funding wallet procedure (W4-04, not for the report)", 1)
bullet("`python scripts/funding_wallet.py new` (environment 2) creates a test-only key and stores it in `.env` as "
       "DEPLOYER_PRIVATE_KEY (git ignores `.env`); it prints only the address. The funding wallet is also the deployer.")
bullet("Request from at least two faucets every day (for example Google Cloud Web3 faucet and the Sepolia PoW faucet) "
       "until the target is reached; faucets that need a mainnet balance are skipped.")
bullet("`python scripts/funding_wallet.py balance` prints date, address and balance; copy that line into the Notes column of W4-04 and send it to Phú.")

# ----------------------------------------------------------------------------- H. questions
doc.add_heading("H. Questions for Đạt before the interface freeze (not for the report)", 1)
for q in [
    "**H1 Listing getter.** v0.5 names no public getter for listings, but T3-11 to T3-14 and T4-04 must read a listing. "
    "Proposal: `listings(listingId) -> (seller, amount, price)` as a public HashMap and `nextListingId`.",
    "**H2 Rounding in buy.** paid = amount × price // 10^18 rounds down. Below 1 TestUSD per credit, a buy of fewer than "
    "10^18 / price wei pays 0. Proposal: revert `zero amount` when paid = 0 (no new message).",
    "**H3 ERC-20 events.** Do approveAndMint and TestUSD.mint emit Transfer(empty, to, amount) and retire emit "
    "Transfer(holder, empty, amount)? Explorers and wallets need them; T3-06, T3-08 and T3-15 assume yes.",
    "**H4 Admin rotation.** v0.5 cannot change the admin, so a stolen admin key means redeploying (T4-10). Keep it as a "
    "stated limit, or add `setAdmin` with an event?",
    "**H5 Evidence reuse.** Nothing on-chain stops one evidenceHash being used for two field-seasons (T4-11). Option: "
    "`usedEvidence` HashMap checked in submitReport, new message `evidence used`, ≈ +22k gas per first report.",
    "**H6 Zero area.** registerField accepts registeredArea = 0, which makes every report on that field over cap. Reject "
    "it with `zero amount`?",
    "**H7 Field-ID format.** The hash is case- and space-sensitive; the off-chain registry needs one canonical form "
    "(for example lower case, no spaces) before hashing, or the same plot can be registered twice (T4-02).",
]:
    bullet(q, 10.5)

doc.save(OUT)
print("wrote", OUT)
