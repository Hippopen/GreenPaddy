"""Buyer screen: open marketplace listings and my retirements.

Reads only. buy, list, cancel and retire are wired in a later task.
"""
import pandas as pd
import streamlit as st

from ui import from_units, get_events, has_fn, placeholder, sidebar

st.set_page_config(page_title="GreenPaddy: Buyer", layout="wide")
ctx = sidebar()
market = ctx["contracts"].get("Marketplace")

st.title("Buyer")

st.subheader("Open listings")
if not (ctx["connected"] and has_fn(market, "nextListingId") and has_fn(market, "listings")):
    placeholder("Marketplace not deployed yet; listings are read from listings(1..nextListingId-1).")
else:
    rows = []
    for i in range(1, market.functions.nextListingId().call()):  # listing IDs start at 1
        seller, amount, price = market.functions.listings(i).call()
        if amount > 0:
            rows.append({"Listing": i, "Seller": seller, "Credits": from_units(amount),
                         "Price (TestUSD per credit)": from_units(price)})
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True)
    else:
        st.write("No open listing.")

st.subheader("My retirements")
account = ctx["account"]
retired = get_events(ctx, "GreenPaddyCredit", "CreditRetired", {"buyer": account}) if account else None
if retired is None:
    placeholder("retirements are read from CreditRetired events once the contract is deployed.")
elif not retired:
    st.write("No retirement from this account.")
else:
    st.dataframe(pd.DataFrame([{
        "Credits": from_units(e.args.amount),
        "Beneficiary": e.args.beneficiary,
        "Block": e.blockNumber,
    } for e in retired]), hide_index=True)
