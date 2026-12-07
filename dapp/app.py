"""GreenPaddy DApp home page. Run from the repo root:  streamlit run dapp/app.py

The four screens are in dapp/pages/: Cooperative, Verifier, Buyer and Dashboard.
"""
import pandas as pd
import streamlit as st

import config
from ui import sidebar

st.set_page_config(page_title="GreenPaddy", layout="wide")
ctx = sidebar()

st.title("GreenPaddy DApp")
st.write("Pick a screen in the sidebar: **Cooperative**, **Verifier**, **Buyer** or **Dashboard**.")

st.subheader("Setup status")
rows = [{"Item": "Network", "Status": f"{ctx['network']} ({ctx['net']['rpc'] or 'no RPC URL'})"},
        {"Item": "RPC connection", "Status": "connected" if ctx["connected"] else "not connected"},
        {"Item": "Account", "Status": ctx["account"] or "none selected"}]
for name in config.CONTRACTS:
    rows.append({"Item": name, "Status": ctx["contract_status"].get(name, "placeholder: not connected")})
rows.append({"Item": "greenpaddy/onchain.py",
             "Status": "imported" if ctx["onchain"] else "placeholder: not on this branch yet (PR #11)"})
_, abi_error = config.load_abis()
rows.append({"Item": "ABIs (.build/__local__.json)", "Status": abi_error or "loaded"})
st.dataframe(pd.DataFrame(rows), hide_index=True)
