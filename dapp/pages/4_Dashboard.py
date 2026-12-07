"""Dashboard screen: stub slot. Phú builds the content.

Use ctx from sidebar() for the connection, network and contracts (see dapp/ui.py).
"""
import streamlit as st

from ui import placeholder, sidebar

st.set_page_config(page_title="GreenPaddy: Dashboard", layout="wide")
ctx = sidebar()

st.title("Dashboard")
placeholder("this page is a slot for the dashboard (Phú). "
            "ctx['contracts'], ctx['w3'] and ctx['net'] are ready to use.")
