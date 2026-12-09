"""Verifier screen: pending reports joined with AI risk scores, then Approve or Reject.

Approve signs with sign_approval from greenpaddy/onchain.py using VERIFIER_PRIVATE_KEY from .env
(never typed in, never shown), then calls approveAndMint (docs/interfaces.md v0.8).
Reject signs nothing: the report stays public on-chain and simply gets no credits.

Join: ReportSubmitted.evidenceHash -> field_reports.csv evidence_hash -> report_id -> risk_scores.csv.
Risk scores: results/raw/risk_scores.csv (final, W5-20); the Week 4 file docs/week4/risk_scores.csv is
used only when that is missing, and is then labelled "pilot".
"""
import os
from decimal import Decimal
from pathlib import Path

import pandas as pd
import streamlit as st
from eth_account import Account

import config
from ui import from_units, get_events, has_fn, placeholder, send_tx, sidebar

st.set_page_config(page_title="GreenPaddy: Verifier", layout="wide")
ctx = sidebar()
onchain = ctx["onchain"]
credit = ctx["contracts"].get("GreenPaddyCredit")
contract_addr = credit.address if credit is not None else None
rejections = config.load_rejections(ctx["network"], contract_addr)  # results/rejections.csv


def is_rejected(e) -> bool:
    """Rejected = this exact report (key, amount, evidence) was rejected. A resubmission shows again."""
    r = rejections.get("0x" + e.args.fieldSeasonKey.hex())
    return bool(r) and r["amount"] == str(e.args.amount) and r["evidenceHash"] == "0x" + e.args.evidenceHash.hex()


st.title("Verifier")
risk_path, risk_label = config.risk_scores_file()
risk_name = str(risk_path.relative_to(config.REPO_ROOT)).replace("\\", "/")
if risk_label == "pilot":
    st.warning(f"Risk scores: **pilot** (Week 4, `{risk_name}`). The final export "
               "`results/raw/risk_scores.csv` (W5-20) is missing.")
else:
    st.caption(f"Risk scores: final (W5-20), `{risk_name}`.")


@st.cache_data(show_spinner=False)
def risk_by_evidence(path: str) -> pd.DataFrame | None:
    """One row per evidence hash (hex, no 0x): highest risk score among the reports that use it."""
    if not (Path(path).exists() and config.FIELD_REPORTS_PATH.exists()):
        return None
    reports = pd.read_csv(config.FIELD_REPORTS_PATH, usecols=["report_id", "evidence_hash"])
    scores = pd.read_csv(path)
    joined = reports.merge(scores, on="report_id", how="inner").sort_values("risk_score", ascending=False)
    ids = joined.groupby("evidence_hash")["report_id"].agg(", ".join)
    top = joined.drop_duplicates("evidence_hash").set_index("evidence_hash")
    top["report_id"] = ids
    return top


# --- Verifier key ---------------------------------------------------------------------------------
st.subheader("Verifier key")
key = os.environ.get("VERIFIER_PRIVATE_KEY")
verifier = None
if not key:
    st.warning("VERIFIER_PRIVATE_KEY is not set in .env, so approvals cannot be signed.")
else:
    try:
        verifier = Account.from_key(key).address
        st.write(f"Verifier address: `{verifier}`")
    except Exception:
        st.error("VERIFIER_PRIVATE_KEY in .env is not a valid private key.")
trusted = None
if verifier and has_fn(credit, "isVerifier"):
    trusted = credit.functions.isVerifier(verifier).call()
    (st.success if trusted else st.warning)(
        f"isVerifier on {ctx['network']}: {trusted}" + ("" if trusted else " (approvals will revert `bad signature`)"))
else:
    placeholder("isVerifier is checked once GreenPaddyCredit is deployed.")
if onchain is None:
    placeholder("greenpaddy/onchain.py (sign_approval) is not on this branch yet (PR #11).")

# --- Pending reports ------------------------------------------------------------------------------
st.subheader("Reports waiting for approval")
risk = risk_by_evidence(str(risk_path))
if risk is None:
    st.caption(f"{risk_name} or field_reports.csv not found: risk columns stay empty.")
reports = get_events(ctx, "GreenPaddyCredit", "ReportSubmitted")
pending = []
if reports is None:
    placeholder("pending reports come from ReportSubmitted minus CreditsMinted events.")
else:
    minted = {e.args.fieldSeasonKey for e in get_events(ctx, "GreenPaddyCredit", "CreditsMinted") or []}
    latest = {}
    for e in reports:  # a report can be resubmitted until credited; the last one counts
        latest[e.args.fieldSeasonKey] = e
    # credited() as well: with a log window (pruned RPC) a mint can be older than the window.
    pending = [e for k, e in latest.items()
               if k not in minted and not is_rejected(e) and not credit.functions.credited(k).call()]

rows = []
for e in pending:
    ev = e.args.evidenceHash.hex()
    r = risk.loc[ev] if risk is not None and ev in risk.index else None
    rows.append({
        "fieldSeasonKey": "0x" + e.args.fieldSeasonKey.hex(),
        "Cooperative": e.args.cooperative,
        "Amount (t CO2e)": from_units(e.args.amount),
        "evidenceHash": "0x" + ev,
        "Report ID": r["report_id"] if r is not None else "",
        "Risk score": float(r["risk_score"]) if r is not None else None,
        "Flagged": bool(r["flag"]) if r is not None else None,
    })
if reports is not None and not rows:
    st.write("No pending report.")
elif rows:
    table = pd.DataFrame(rows).sort_values("Risk score", ascending=False, na_position="last")
    st.dataframe(table.style.apply(
        lambda row: ["background-color: rgba(255, 75, 75, 0.25)" if row["Flagged"] else ""] * len(row),
        axis=1), hide_index=True)
    st.caption("Red rows are flagged by the AI screening: check them closely before approving.")

# --- Approve or reject ----------------------------------------------------------------------------
st.subheader("Decide")
if not rows:
    placeholder("pick a pending report here once there is one.")
else:
    by_key = {"0x" + e.args.fieldSeasonKey.hex(): e for e in pending}
    choice = st.selectbox("Report (fieldSeasonKey)", list(by_key))
    event = by_key[choice]
    row = next(r for r in rows if r["fieldSeasonKey"] == choice)
    if row["Flagged"]:
        st.warning(f"Flagged by the AI screening (risk score {row['Risk score']:.3f}).")

    # ReportSubmitted carries only fieldSeasonKey; approveAndMint also needs fieldHash and season,
    # so read them back from the submitReport call that emitted the event.
    try:
        tx = ctx["w3"].eth.get_transaction(event.transactionHash)
        _, args = credit.decode_function_input(tx["input"])
        field_hash, season = args["fieldHash"], args["season"]
    except Exception as e:
        field_hash = season = None
        st.error(f"Could not read fieldHash and season from the report transaction: {e}")

    reported = event.args.amount
    approve_amount = st.number_input(
        "Amount to approve (t CO2e, at most the reported amount)",
        min_value=0.0, max_value=from_units(reported), value=from_units(reported), format="%.3f")
    amount_units = (reported if approve_amount == from_units(reported)
                    else int(Decimal(str(approve_amount)) * 10 ** config.TOKEN_DECIMALS))

    can_sign = bool(key and verifier and onchain and field_hash is not None and has_fn(credit, "approveAndMint"))
    col1, col2 = st.columns(2)
    if col1.button("Approve and mint", type="primary", disabled=not can_sign,
                   help=None if can_sign else "Needs the verifier key, onchain.py and the deployed contract."):
        nonce = os.urandom(32)  # bytes32, unique per approval
        v, r, s = onchain.sign_approval(key, field_hash, season, amount_units, event.args.evidenceHash,
                                        nonce, ctx["w3"].eth.chain_id, credit.address)
        st.caption(f"Signed by {verifier}, nonce 0x{nonce.hex()}")
        send_tx(ctx, credit.functions.approveAndMint(field_hash, season, amount_units,
                                                    event.args.evidenceHash, nonce, v, r, s),
                "approveAndMint")
        st.caption("Reload the page to refresh the pending list.")
    reason = st.text_input("Reason for rejecting (optional, saved locally)")
    if col2.button("Reject"):
        config.save_rejection({
            "network": ctx["network"], "chain_id": ctx["net"]["chain_id"], "contract": contract_addr,
            "fieldSeasonKey": choice, "cooperative": event.args.cooperative, "amount": event.args.amount,
            "evidenceHash": "0x" + event.args.evidenceHash.hex(), "verifier": verifier or "", "reason": reason,
        })
        st.info("Rejected: nothing was signed. The report stays public on-chain and gets no credits. "
                f"Saved to {config.REJECTIONS_PATH.relative_to(config.REPO_ROOT)}; reload to refresh the list.")

if rejections:
    with st.expander(f"Rejected reports ({len(rejections)})"):
        st.dataframe(pd.DataFrame(rejections.values()), hide_index=True)

# --- All risk scores ------------------------------------------------------------------------------
with st.expander(f"All AI risk scores ({risk_label}: {risk_name})"):
    if not risk_path.exists():
        placeholder(f"{risk_name} not found.")
    else:
        scores = pd.read_csv(risk_path)
        only_flagged = st.checkbox("Only flagged reports", value=True)
        view = scores[scores["flag"] == 1] if only_flagged else scores
        st.caption(f"{len(view)} of {len(scores)} reports")
        st.dataframe(view.sort_values("risk_score", ascending=False), hide_index=True)
