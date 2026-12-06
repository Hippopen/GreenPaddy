"""Shared Streamlit glue for every DApp page: network switch, web3 connection, account, balances.

Each page calls `ctx = sidebar()` first and reads everything it needs from ctx.
"""
import sys

import streamlit as st
from web3 import Web3

import config

# greenpaddy/onchain.py (shared hashing and signing helpers) lives at the repo root and is not on
# main until PR #11 is merged. Import it when present; pages show a placeholder otherwise.
if str(config.REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(config.REPO_ROOT))
try:
    from greenpaddy import onchain  # noqa: E402
except ImportError:
    onchain = None

config.load_env()

NETWORK_KEY = "gp_network"
ACCOUNT_KEY = "gp_account"
OTHER = "Other address..."


@st.cache_resource(show_spinner=False)
def get_web3(rpc: str) -> Web3:
    return Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 5}))


def is_connected(w3: Web3 | None) -> bool:
    if w3 is None:
        return False
    try:
        return w3.is_connected()
    except Exception:
        return False


def has_fn(contract, name: str) -> bool:
    """True when the contract object exists and its ABI has this function or event."""
    return contract is not None and any(e.get("name") == name for e in contract.abi)


def from_units(value: int) -> float:
    return value / 10 ** config.TOKEN_DECIMALS


def _contracts(w3: Web3, net: dict, connected: bool) -> tuple[dict, dict]:
    """web3 Contract objects (or None) and a status line per contract."""
    abis, _ = config.load_abis()
    objects, status = {}, {}
    for name, (addr, abi, source) in config.contract_sources(net, abis).items():
        objects[name] = None
        if not addr:
            status[name] = "placeholder: no address in deployments.json"
            continue
        if abi is None:
            status[name] = f"{addr}: placeholder, no ABI yet"
            continue
        checksum = Web3.to_checksum_address(addr)
        if connected and not w3.eth.get_code(checksum):
            status[name] = f"{checksum}: no contract code at this address on {net['name']}"
            continue
        objects[name] = w3.eth.contract(address=checksum, abi=abi)
        status[name] = f"{checksum} (ABI: {source})"
    return objects, status


def _pick_account(w3: Web3, connected: bool) -> str | None:
    node_accounts = []
    if connected:
        try:
            node_accounts = list(w3.eth.accounts)  # Anvil's unlocked test accounts; empty on Sepolia
        except Exception:
            node_accounts = []
    saved = st.session_state.get(ACCOUNT_KEY)
    options = node_accounts + [OTHER]
    index = options.index(saved) if saved in options else (0 if node_accounts else len(options) - 1)
    choice = st.sidebar.selectbox("Account", options, index=index)
    if choice == OTHER:
        typed = st.sidebar.text_input("Wallet address", value=(saved or "") if saved not in node_accounts else "")
        choice = typed.strip()
    if choice and not Web3.is_address(choice):
        st.sidebar.error("Not a valid address")
        return None
    account = Web3.to_checksum_address(choice) if choice else None
    st.session_state[ACCOUNT_KEY] = account
    return account


def _balances(w3: Web3, account: str, contracts: dict) -> None:
    st.sidebar.subheader("Balances")
    try:
        eth = w3.from_wei(w3.eth.get_balance(account), "ether")
        st.sidebar.metric("ETH", f"{eth:,.4f}")
    except Exception as e:
        st.sidebar.warning(f"ETH balance failed: {e}")
    for label, name in (("TestUSD", "TestUSD"), ("Credits (t CO2e)", "GreenPaddyCredit")):
        c = contracts.get(name)
        if not has_fn(c, "balanceOf"):
            st.sidebar.metric(label, "n/a", help=f"{name} not deployed or ABI missing (placeholder)")
            continue
        try:
            st.sidebar.metric(label, f"{from_units(c.functions.balanceOf(account).call()):,.4f}")
        except Exception as e:
            st.sidebar.warning(f"{label} balance failed: {e}")


def sidebar() -> dict:
    """Draw the shared sidebar and return the page context."""
    st.sidebar.title("GreenPaddy")
    networks = list(config.DEFAULT_NETWORKS)
    current = st.session_state.get(NETWORK_KEY, "local")
    network = st.sidebar.selectbox("Network", networks, index=networks.index(current))
    st.session_state[NETWORK_KEY] = network

    deployments, dep_error = config.load_deployments()
    net = config.network_config(network, deployments)
    for w in ([dep_error] if dep_error else []) + net["warnings"]:
        st.sidebar.caption(f"⚠ {w}")

    w3 = get_web3(net["rpc"]) if net["rpc"] else None
    connected = is_connected(w3)
    if connected:
        chain_id = w3.eth.chain_id
        st.sidebar.success(f"Connected: {network} (chain {chain_id})")
        if chain_id != net["chain_id"]:
            st.sidebar.warning(f"Expected chain {net['chain_id']} for {network}")
    else:
        st.sidebar.error(f"Not connected to {network}" + (f" ({net['rpc']})" if network == "local" else ""))

    contracts, status = _contracts(w3, net, connected) if w3 else ({c: None for c in config.CONTRACTS}, {})
    account = _pick_account(w3, connected) if connected else None
    if connected and account:
        _balances(w3, account, contracts)

    return {
        "network": network,
        "net": net,
        "w3": w3,
        "connected": connected,
        "account": account,
        "contracts": contracts,
        "contract_status": status,
        "onchain": onchain,
    }


def placeholder(what: str) -> None:
    st.info(f"Placeholder: {what}")


def get_events(ctx: dict, contract_name: str, event: str, filters: dict | None = None) -> list | None:
    """Event logs from start_block, or None when the contract or event is not available."""
    c = ctx["contracts"].get(contract_name)
    if not ctx["connected"] or not has_fn(c, event):
        return None
    return getattr(c.events, event).get_logs(
        from_block=ctx["net"]["start_block"], argument_filters=filters or {})
