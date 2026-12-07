"""Buyer screen (marketplace): open listings, buy, sell (list / cancel), retire, my retirements.

Marketplace.vy and GreenPaddyCredit.retire as in docs/interfaces.md v0.8:
- Sell: credit.approve(marketplace, amount), then list(amount, price) moves the credits into escrow.
- Buy: cost = ceil(amount * price / 10**18) TestUSD; TestUSD.approve(marketplace, cost), then buy(listingId, amount).
- Retire: retire(amount, beneficiary), beneficiary at most 64 bytes.
"""
from decimal import Decimal

import pandas as pd
import streamlit as st
from web3.logs import DISCARD

import config
from ui import from_units, get_events, has_fn, placeholder, send_tx, sidebar

st.set_page_config(page_title="GreenPaddy: Buyer", layout="wide")
ctx = sidebar()
account = ctx["account"]
market = ctx["contracts"].get("Marketplace")
credit = ctx["contracts"].get("GreenPaddyCredit")
usd = ctx["contracts"].get("TestUSD")
ONE = 10 ** config.TOKEN_DECIMALS

st.title("Buyer")


def to_units(x: float) -> int:
    """Form value (credits or TestUSD) to 18-decimal base units, without float rounding."""
    return int(Decimal(str(x)) * ONE)


def cost_of(amount: int, price: int) -> int:
    """Same as Marketplace.buy: rounded up, so the seller never loses a fraction."""
    return (amount * price + ONE - 1) // ONE


def show_balances() -> None:
    """Balances re-read after a transaction (the sidebar updates on the next reload)."""
    cols = st.columns(3)
    cols[0].metric("ETH now", f"{ctx['w3'].from_wei(ctx['w3'].eth.get_balance(account), 'ether'):,.4f}")
    for col, (label, c) in zip(cols[1:], (("TestUSD now", usd), ("Credits now", credit))):
        col.metric(label, f"{from_units(c.functions.balanceOf(account).call()):,.4f}" if has_fn(c, "balanceOf") else "n/a")


def ensure_allowance(token, token_name: str, needed: int) -> bool:
    """approve(marketplace, needed) first if the current allowance is too small."""
    if token.functions.allowance(account, market.address).call() >= needed:
        return True
    return send_tx(ctx, token.functions.approve(market.address, needed), f"{token_name}.approve") is not None


market_ready = ctx["connected"] and all(has_fn(market, f) for f in ("nextListingId", "listings", "list", "buy", "cancel"))

# --- Open listings --------------------------------------------------------------------------------
st.subheader("Open listings")
listings = {}
if not market_ready:
    placeholder("Marketplace not deployed yet; listings are read from listings(1..nextListingId-1).")
else:
    for i in range(1, market.functions.nextListingId().call()):  # listing IDs start at 1
        seller, amount, price = market.functions.listings(i).call()
        if amount > 0:
            listings[i] = (seller, amount, price)
    if listings:
        st.dataframe(pd.DataFrame([{
            "Listing": i, "Seller": s + (" (you)" if s == account else ""), "Credits left": from_units(a),
            "Price (TestUSD per credit)": from_units(p), "Cost of all (TestUSD)": from_units(cost_of(a, p)),
        } for i, (s, a, p) in listings.items()]), hide_index=True)
    else:
        st.write("No open listing.")

# --- Buy ------------------------------------------------------------------------------------------
st.subheader("Buy credits")
buyable = {i: l for i, l in listings.items() if l[0] != account}
if not market_ready or not has_fn(usd, "approve"):
    placeholder("buying needs the Marketplace and TestUSD (with ABIs) deployed.")
elif not buyable:
    st.write("No listing from another account to buy.")
else:
    lid = st.selectbox("Listing", list(buyable), format_func=lambda i: f"#{i}: {from_units(buyable[i][1]):,.3f} "
                       f"credits at {from_units(buyable[i][2]):,.4f} TestUSD")
    _, left, price = buyable[lid]
    qty = st.number_input("Credits to buy", min_value=0.0, max_value=from_units(left), value=from_units(left),
                          step=0.001, format="%.3f", key="buy_qty")
    qty_units = left if qty == from_units(left) else to_units(qty)
    cost = cost_of(qty_units, price)
    st.write(f"Cost: **{from_units(cost):,.6f} TestUSD** ({cost} base units, rounded up as the contract does).")
    if st.button("Approve TestUSD and buy", type="primary", disabled=qty_units == 0):
        if ensure_allowance(usd, "TestUSD", cost) and \
                send_tx(ctx, market.functions.buy(lid, qty_units), "buy") is not None:
            show_balances()

# --- Sell -----------------------------------------------------------------------------------------
st.subheader("Sell credits")
if not market_ready or not has_fn(credit, "approve"):
    placeholder("selling needs the Marketplace and GreenPaddyCredit (with ABIs) deployed.")
else:
    col1, col2 = st.columns(2)
    sell_qty = col1.number_input("Credits to list", min_value=0.0, step=0.001, format="%.3f", key="sell_qty")
    sell_price = col2.number_input("Price (TestUSD per credit)", min_value=0.0, step=0.01, format="%.4f")
    sell_units, price_units = to_units(sell_qty), to_units(sell_price)
    st.caption("The credits move into the marketplace's escrow until sold or cancelled.")
    if st.button("Approve credits and list", disabled=sell_units == 0):
        if ensure_allowance(credit, "GreenPaddyCredit", sell_units):
            receipt = send_tx(ctx, market.functions.list(sell_units, price_units), "list")
            if receipt is not None:
                for ev in market.events.Listed().process_receipt(receipt, errors=DISCARD):
                    st.success(f"Listing #{ev.args.listingId} created.")
                show_balances()

    mine = {i: l for i, l in listings.items() if l[0] == account}
    if mine:
        cid = st.selectbox("My open listing", list(mine),
                           format_func=lambda i: f"#{i}: {from_units(mine[i][1]):,.3f} credits left")
        if st.button("Cancel listing"):
            if send_tx(ctx, market.functions.cancel(cid), "cancel") is not None:
                show_balances()

# --- Retire ---------------------------------------------------------------------------------------
st.subheader("Retire credits")
if not has_fn(credit, "retire"):
    placeholder("retiring needs GreenPaddyCredit (with its ABI) deployed.")
else:
    col1, col2 = st.columns([1, 2])
    ret_qty = col1.number_input("Credits to retire", min_value=0.0, step=0.001, format="%.3f", key="ret_qty")
    beneficiary = col2.text_input("Beneficiary (who the offset is for)")
    size = len(beneficiary.encode("utf-8"))
    too_long = size > 64
    if too_long:
        st.error(f"Beneficiary is {size} bytes; the contract allows at most 64 (String[64]).")
    st.caption("Retiring burns the credits: they can never move or be retired again.")
    if st.button("Retire", disabled=to_units(ret_qty) == 0 or too_long or not beneficiary.strip()):
        if send_tx(ctx, credit.functions.retire(to_units(ret_qty), beneficiary.strip()), "retire") is not None:
            show_balances()

# --- My retirements -------------------------------------------------------------------------------
st.subheader("My retirements")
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
        "Tx": e.transactionHash.to_0x_hex(),
    } for e in retired]), hide_index=True)
