"""Cooperative screen: my registered fields, submitting a report, and my reports.

submitReport(fieldHash, season, amount, evidenceHash) as in docs/interfaces.md v0.8.
season_code and evidence_hash come from greenpaddy/onchain.py (no hashing code of our own here).
"""
import datetime
from decimal import Decimal

import pandas as pd
import streamlit as st

import config
from ui import from_units, get_events, has_fn, placeholder, send_tx, sidebar

st.set_page_config(page_title="GreenPaddy: Cooperative", layout="wide")
ctx = sidebar()
onchain = ctx["onchain"]
account = ctx["account"]
credit = ctx["contracts"].get("GreenPaddyCredit")

st.title("Cooperative")

st.subheader("My fields")
fields = get_events(ctx, "GreenPaddyCredit", "FieldRegistered", {"cooperative": account}) if account else None
if fields is None:
    placeholder("GreenPaddyCredit not deployed yet; fields are read from FieldRegistered events.")
elif not fields:
    st.write("No field registered to this account.")
else:
    st.dataframe(pd.DataFrame([{
        "fieldHash": "0x" + e.args.fieldHash.hex(),
        "Area (ha)": e.args.registeredArea / 100,
        "Cap (t CO2e)": e.args.registeredArea * 6 / 100,
        "Block": e.blockNumber,
    } for e in fields]), hide_index=True)

st.subheader("Submit a report")
if onchain is None:
    placeholder("greenpaddy/onchain.py is not on this branch yet (PR #11), so the season code and "
                "evidence hash cannot be computed here.")
else:
    field_options = ["0x" + e.args.fieldHash.hex() for e in fields] if fields else []
    if field_options:
        field_hex = st.selectbox("Field (fieldHash)", field_options)
    else:
        field_hex = st.text_input("Field (fieldHash, 0x + 64 hex)", "").strip()
    col1, col2, col3 = st.columns(3)
    year = col1.number_input("Year", min_value=2020, max_value=2100, value=datetime.date.today().year)
    season = col2.selectbox("Season", list(onchain.SEASONS))
    amount = col3.number_input("Amount (t CO2e)", min_value=0.0, step=0.001, format="%.3f")
    evidence = st.file_uploader("Evidence file")

    code = onchain.season_code(int(year), season)
    amount_units = int(Decimal(str(amount)) * 10 ** config.TOKEN_DECIMALS)  # 18 decimals on-chain
    evidence_bytes = onchain.evidence_hash(evidence.getvalue()) if evidence is not None else None

    field_bytes = None
    try:
        if field_hex:
            field_bytes = bytes.fromhex(field_hex.removeprefix("0x"))
    except ValueError:
        pass
    if field_hex and (field_bytes is None or len(field_bytes) != 32):
        st.error("fieldHash must be 0x followed by 64 hex characters.")
        field_bytes = None

    st.json({
        "fieldHash": field_hex or "(missing)",
        "season": code,
        "amount (base units)": str(amount_units),
        "evidenceHash (SHA-256)": "0x" + evidence_bytes.hex() if evidence_bytes else "(upload a file)",
    })

    ready = field_bytes is not None and evidence_bytes is not None and amount_units > 0
    if not has_fn(credit, "submitReport"):
        placeholder("GreenPaddyCredit (with its ABI) is not deployed yet, so the report cannot be sent.")
    elif st.button("Submit report", type="primary", disabled=not ready,
                   help=None if ready else "Pick a field, enter an amount above 0 and upload the evidence."):
        send_tx(ctx, credit.functions.submitReport(field_bytes, code, amount_units, evidence_bytes),
                "submitReport")

st.subheader("My reports")
reports = get_events(ctx, "GreenPaddyCredit", "ReportSubmitted", {"cooperative": account}) if account else None
if reports is None:
    placeholder("reports are read from ReportSubmitted events once the contract is deployed.")
elif not reports:
    st.write("No report submitted from this account.")
else:
    minted = {e.args.fieldSeasonKey for e in get_events(ctx, "GreenPaddyCredit", "CreditsMinted",
                                                         {"cooperative": account}) or []}
    st.dataframe(pd.DataFrame([{
        "fieldSeasonKey": "0x" + e.args.fieldSeasonKey.hex(),
        "Amount (t CO2e)": from_units(e.args.amount),
        "evidenceHash": "0x" + e.args.evidenceHash.hex(),
        "Status": "credited" if e.args.fieldSeasonKey in minted else "waiting for verifier",
        "Block": e.blockNumber,
        "Tx": e.transactionHash.to_0x_hex(),
    } for e in reports]), hide_index=True)
