"""Cooperative screen: my registered fields, my reports, and preparing a new report.

Reads only. Sending submitReport is wired in a later task once the contracts are deployed.
"""
import datetime

import pandas as pd
import streamlit as st

from ui import from_units, get_events, placeholder, sidebar

st.set_page_config(page_title="GreenPaddy: Cooperative", layout="wide")
ctx = sidebar()
onchain = ctx["onchain"]
account = ctx["account"]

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
        "Block": e.blockNumber,
    } for e in fields]), hide_index=True)

st.subheader("My reports")
reports = get_events(ctx, "GreenPaddyCredit", "ReportSubmitted", {"cooperative": account}) if account else None
if reports is None:
    placeholder("reports are read from ReportSubmitted events once the contract is deployed.")
elif not reports:
    st.write("No report submitted from this account.")
else:
    st.dataframe(pd.DataFrame([{
        "fieldSeasonKey": "0x" + e.args.fieldSeasonKey.hex(),
        "Amount (t CO2e)": from_units(e.args.amount),
        "evidenceHash": "0x" + e.args.evidenceHash.hex(),
        "Block": e.blockNumber,
    } for e in reports]), hide_index=True)

st.subheader("Prepare a report")
if onchain is None:
    placeholder("greenpaddy/onchain.py is not on this branch yet (PR #11), so the season code and "
                "evidence hash cannot be computed here.")
else:
    field_options = ["0x" + e.args.fieldHash.hex() for e in fields] if fields else []
    if field_options:
        field_hash = st.selectbox("Field (fieldHash)", field_options)
    else:
        field_hash = st.text_input("Field (fieldHash, 0x + 64 hex)", "")
    col1, col2, col3 = st.columns(3)
    year = col1.number_input("Year", min_value=2020, max_value=2100, value=datetime.date.today().year)
    season = col2.selectbox("Season", list(onchain.SEASONS))
    amount = col3.number_input("Amount (t CO2e)", min_value=0.0, step=0.1, format="%.3f")
    evidence = st.file_uploader("Evidence file")

    code = onchain.season_code(int(year), season)
    amount_units = int(round(amount * 10 ** 3)) * 10 ** 15  # 3 decimals in the form, 18 on-chain
    values = {"fieldHash": field_hash or "(missing)", "season": code, "amount (base units)": amount_units}
    if evidence is not None:
        values["evidenceHash"] = "0x" + onchain.evidence_hash(evidence.getvalue()).hex()
    st.write("Values for `submitReport(fieldHash, season, amount, evidenceHash)`:")
    st.json(values)
    st.button("Submit report", disabled=True, help="Sending transactions is a later task.")
