"""Verifier screen: verifier key status, AI risk scores, and reports waiting for approval.

The verifier key is read from VERIFIER_PRIVATE_KEY in .env (never typed in, never shown).
Reads only. Signing with sign_approval and sending approveAndMint are wired in a later task.
"""
import os

import pandas as pd
import streamlit as st
from eth_account import Account

import config
from ui import from_units, get_events, has_fn, placeholder, sidebar

st.set_page_config(page_title="GreenPaddy: Verifier", layout="wide")
ctx = sidebar()
onchain = ctx["onchain"]
credit = ctx["contracts"].get("GreenPaddyCredit")

st.title("Verifier")

st.subheader("Verifier key")
key = os.environ.get("VERIFIER_PRIVATE_KEY")
verifier = None
if not key:
    st.warning("VERIFIER_PRIVATE_KEY is not set in .env.")
else:
    try:
        verifier = Account.from_key(key).address
        st.write(f"Verifier address: `{verifier}`")
    except Exception:
        st.error("VERIFIER_PRIVATE_KEY in .env is not a valid private key.")
if verifier and has_fn(credit, "isVerifier"):
    trusted = credit.functions.isVerifier(verifier).call()
    (st.success if trusted else st.warning)(f"isVerifier on {ctx['network']}: {trusted}")
else:
    placeholder("isVerifier is checked once GreenPaddyCredit is deployed.")
if onchain is None:
    placeholder("greenpaddy/onchain.py (sign_approval) is not on this branch yet (PR #11).")
else:
    st.caption("sign_approval loaded from greenpaddy/onchain.py.")

st.subheader("Reports waiting for approval")
reports = get_events(ctx, "GreenPaddyCredit", "ReportSubmitted")
if reports is None:
    placeholder("pending reports come from ReportSubmitted minus CreditsMinted events.")
else:
    minted = {e.args.fieldSeasonKey for e in get_events(ctx, "GreenPaddyCredit", "CreditsMinted") or []}
    latest = {}
    for e in reports:  # a report can be resubmitted; the last one counts
        latest[e.args.fieldSeasonKey] = e
    pending = [e for k, e in latest.items() if k not in minted]
    if not pending:
        st.write("No pending report.")
    else:
        st.dataframe(pd.DataFrame([{
            "fieldSeasonKey": "0x" + e.args.fieldSeasonKey.hex(),
            "Cooperative": e.args.cooperative,
            "Amount (t CO2e)": from_units(e.args.amount),
            "evidenceHash": "0x" + e.args.evidenceHash.hex(),
        } for e in pending]), hide_index=True)

st.subheader("AI risk scores")
if not config.RISK_SCORES_PATH.exists():
    placeholder(f"{config.RISK_SCORES_PATH.relative_to(config.REPO_ROOT)} not found.")
else:
    scores = pd.read_csv(config.RISK_SCORES_PATH)
    only_flagged = st.checkbox("Only flagged reports", value=True)
    view = scores[scores["flag"] == 1] if only_flagged else scores
    st.caption(f"{len(view)} of {len(scores)} reports, from {config.RISK_SCORES_PATH.name}")
    st.dataframe(view.sort_values("risk_score", ascending=False), hide_index=True)
