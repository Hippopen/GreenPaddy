import streamlit as st
from web3 import Web3

w3 = Web3(Web3.HTTPProvider("http://127.0.0.1:8545"))  # local chain

st.title("GreenPaddy (skeleton)")
st.write("Connected:", w3.is_connected())

default = w3.eth.accounts[0] if w3.is_connected() else ""
addr = st.text_input("Wallet address", default)

if addr:
    balance = w3.from_wei(w3.eth.get_balance(addr), "ether")
    st.metric("ETH balance", str(balance))