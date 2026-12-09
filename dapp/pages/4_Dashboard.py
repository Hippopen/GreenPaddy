"""W5-25: read-only event accounting and review-workload Dashboard."""
import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

import config
import log_window
from dashboard_data import read_snapshot, risk_summary, units
from ui import sidebar

st.set_page_config(page_title="GreenPaddy: Dashboard", layout="wide")
try:
    ctx = sidebar()
except Exception:
    st.error("Could not initialise the selected network. Check the RPC and deployment settings.")
    st.stop()

st.title("Dashboard")
st.caption("Credit activity on the selected test network. Payments are in TestUSD.")


def display_amount(value):
    amount = units(value)
    return "<0.000001" if 0 < amount < units(10**12) else f"{amount:,.6f}".rstrip("0").rstrip(".")


st.subheader("Reports flagged for review")
pilot = st.checkbox("Use the Week 4 pilot risk export", value=False)
scope = st.selectbox("Report population", ["All reports", "Test split only"])
risk_path = (config.RISK_SCORES_PILOT_PATH if pilot else
             Path(os.environ.get("GREENPADDY_DASHBOARD_RISK",
                                 config.RISK_SCORES_PATH)))
if not risk_path.exists():
    st.info("The current risk export is not available yet. Nhi's --risk-out export can be read here when ready.")
else:
    try:
        risk = risk_summary(risk_path, "test" if scope == "Test split only" else None)
        if pilot:
            st.warning("Week 4 pilot data; keep this separate from the official experiment results.")
        st.metric("Reports flagged", "n/a" if risk["share"] is None else f"{risk['share']:.1%}",
                  help="The exported flag combines the AI, rule and registry checks.")
        st.caption(f"{risk['flagged']:,} flagged / {risk['reports']:,} reports ({risk['split']}). "
                   f"File: {risk_path.name}. Run type: {risk['run_type']}; commit: {risk['git_commit']}.")
        with st.expander("Risk export fingerprint"):
            st.code(risk["sha256"])
    except (OSError, UnicodeError, ValueError):
        st.error("The risk export could not be counted. Check its columns, flags and unique report IDs.")

st.subheader("On-chain credit activity")
if not ctx["connected"]:
    st.info("Connect to Anvil or Sepolia in the sidebar to load credit activity.")
    st.stop()
st.caption("Each refresh scans from deployment through head − 3, allowing public RPC nodes to catch up.")
chunk = st.select_slider("Blocks per RPC log request", options=[100, 500, 1000, 2000], value=500)
try:
    lookback = log_window.lookback_blocks()
except ValueError as e:
    st.error(f"{e}; using {log_window.DEFAULT_LOOKBACK}.")
    lookback = log_window.DEFAULT_LOOKBACK
if st.button("Refresh activity", type="primary"):
    st.session_state.pop("gp_dashboard_snapshot", None)
key = ("head-minus-3-with-reports-v2", ctx["network"], ctx["net"]["chain_id"], ctx["net"]["start_block"],
       tuple(sorted(ctx["net"]["addresses"].items())), ctx["net"]["rpc"], chunk, lookback)
saved = st.session_state.get("gp_dashboard_snapshot")
if not saved or saved["key"] != key:
    try:
        with st.spinner("Reading credit and marketplace events..."):
            snapshot = read_snapshot(ctx["w3"], ctx["contracts"], chain_id=ctx["net"]["chain_id"],
                                     start_block=ctx["net"]["start_block"], chunk_size=chunk,
                                     lookback_blocks=lookback)
        saved = {"key": key, "data": snapshot}
        st.session_state["gp_dashboard_snapshot"] = saved
    except Exception as exc:
        # Do not expose a provider URL or a key in an RPC exception.
        st.error("Activity could not be loaded completely. Check the selected chain, compiled ABIs, "
                 "contract addresses and RPC log limits; then refresh. No totals are shown for a failed scan.")
        st.stop()
snapshot = saved["data"]
totals = snapshot["totals"]
if snapshot.get("history") == "partial":
    st.warning(snapshot["note"])
cols = st.columns(4)
for col, name, label in zip(cols, ["minted", "listed", "sold", "retired"],
                            ["Minted (t CO2e)", "Listed, cumulative (t CO2e)",
                             "Sold, cumulative (t CO2e)", "Retired (t CO2e)"]):
    col.metric(label, display_amount(totals[name]))
left, middle, right = st.columns(3)
left.metric("Cooperative proceeds (TestUSD)", display_amount(totals["income"]))
middle.metric("Currently listed (t CO2e)", display_amount(totals["active_listed"]))
right.metric("Total supply (t CO2e)", display_amount(snapshot["supply_base_units"]),
             help="Contract totalSupply at the same head − 3 snapshot used for reconciliation.")
st.metric("On-chain reports submitted", f"{totals['reports_submitted']:,}",
          help="Count of ReportSubmitted events, including resubmissions; separate from risk-file rows.")
st.caption("Listed/sold totals measure activity and can include relisting. Currently listed excludes "
           "purchased and cancelled quantities. Proceeds sum the actual paid field in Sold events.")
st.caption(f"{ctx['network']} (chain {snapshot['chain_id']}), blocks "
           f"{snapshot['from_block']:,}–{snapshot['to_block']:,}. Snapshot {snapshot['block_hash']}.")
st.subheader("Latest 20 activity events")
latest = [{"Block": row["block"], "Log index": row["log_index"], "Event": row["event"],
           "Transaction": (f"https://sepolia.etherscan.io/tx/{row['tx_hash']}"
                           if snapshot["chain_id"] == 11155111 else row["tx_hash"])}
          for row in reversed(snapshot["events"][-20:])]
if latest:
    columns = ({"Transaction": st.column_config.LinkColumn("Transaction", display_text="View transaction")}
               if snapshot["chain_id"] == 11155111 else {})
    st.dataframe(pd.DataFrame(latest), hide_index=True, column_config=columns)
else:
    st.info("No activity events in this confirmed block range.")
if snapshot.get("history") == "partial":
    if snapshot["escrow_matches"]:
        st.info("Open listings (listings view) match the marketplace escrow at the snapshot block. The supply "
                "cannot be reconciled with events: the RPC has pruned the older history.")
    else:
        st.warning("Open listings (listings view) differ from the marketplace escrow at the snapshot block. "
                   "Direct token transfers to the marketplace can increase escrow without creating a listing.")
elif snapshot["supply_matches"] and snapshot["escrow_matches"]:
    st.success("Event totals match the credit supply and marketplace escrow at the snapshot block.")
else:
    st.warning("Reconciliation needs review: check supply, escrow and the complete event range. "
               "Direct token transfers to the marketplace can increase escrow without creating a listing.")
if snapshot["income_by_seller"]:
    st.dataframe(pd.DataFrame([{"Cooperative": seller, "Proceeds (TestUSD)": str(units(paid))}
                              for seller, paid in sorted(snapshot["income_by_seller"].items())]),
                 hide_index=True)
with st.expander("Event audit trail"):
    # uint256 amounts exceed Arrow's int64; preserve exact base units as decimal strings.
    audit = pd.DataFrame([{key: str(value) for key, value in row.items()}
                          for row in snapshot["events"]])
    st.dataframe(audit, hide_index=True)
    st.download_button("Download event audit CSV", audit.to_csv(index=False),
                       file_name=f"GreenPaddy_{ctx['network']}_{snapshot['to_block']}_events.csv",
                       mime="text/csv")
    st.download_button("Download snapshot JSON", json.dumps(snapshot, indent=2),
                       file_name=f"GreenPaddy_{ctx['network']}_{snapshot['to_block']}_snapshot.json",
                       mime="application/json")
