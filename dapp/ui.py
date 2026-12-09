"""Shared Streamlit glue for every DApp page: network switch, web3 connection, account, balances.

Each page calls `ctx = sidebar()` first and reads everything it needs from ctx.
"""
import sys

import streamlit as st
from web3 import Web3

import config
import log_window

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
    env_accounts = {a: label for a, label in env_account_labels().items() if a not in node_accounts}
    saved = st.session_state.get(ACCOUNT_KEY)
    options = node_accounts + list(env_accounts) + [OTHER]
    index = options.index(saved) if saved in options else (0 if len(options) > 1 else len(options) - 1)
    choice = st.sidebar.selectbox("Account", options, index=index,
                                  format_func=lambda a: f"{a} ({env_accounts[a]})" if a in env_accounts else a)
    if choice == OTHER:
        typed = st.sidebar.text_input("Wallet address", value=(saved or "") if saved not in options else "")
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
    """Event logs from start_block, or None when the contract or event is not available.

    If the RPC refuses the old logs (pruned history, code 4444), the page reads only the last
    DAPP_LOG_LOOKBACK_BLOCKS blocks from then on and shows the note once (log_window.py)."""
    c = ctx["contracts"].get(contract_name)
    if not ctx["connected"] or not has_fn(c, event):
        return None
    reader = getattr(c.events, event)
    window = ctx.get("log_window")
    if window is None:
        try:
            return reader.get_logs(from_block=ctx["net"]["start_block"], argument_filters=filters or {})
        except Exception as exc:
            if not log_window.is_pruned(exc):
                raise
        try:
            n = log_window.lookback_blocks()
        except ValueError as e:
            st.error(f"{e}; using {log_window.DEFAULT_LOOKBACK}.")
            n = log_window.DEFAULT_LOOKBACK
        first = log_window.window_start(ctx["w3"].eth.block_number, ctx["net"]["start_block"], n)
        window = ctx["log_window"] = {"blocks": n, "from_block": first}
        st.warning(log_window.note(n))
    return reader.get_logs(from_block=window["from_block"], argument_filters=filters or {})


def demo_fields(ctx: dict, account: str) -> list[dict]:
    """The demo fields of configs/demo_fields.yaml registered to `account`, from view calls
    (fieldCooperative, registeredArea). Used when the FieldRegistered events are older than the
    log window. Needs GREENPADDY_SALT (never shown); [] without it or without the contract."""
    credit = ctx["contracts"].get("GreenPaddyCredit")
    if onchain is None or not account or not has_fn(credit, "fieldCooperative"):
        return []
    try:
        salt = onchain.registry_salt()
        import yaml
        with open(config.REPO_ROOT / "configs" / "demo_fields.yaml", encoding="utf-8") as f:
            rows = (yaml.safe_load(f) or {}).get("fields") or []
    except Exception:
        return []
    out = []
    for row in rows:
        fh = onchain.field_hash(str(row["id"]), salt)
        if credit.functions.fieldCooperative(fh).call() == account:
            area = credit.functions.registeredArea(fh).call()
            if area > 0:
                out.append({"fieldHash": fh, "area": area, "block": None})
    return out


# --- Transactions -------------------------------------------------------------------------------

# Revert messages from docs/interfaces.md v0.8, in plain words for the screen.
REVERT_TEXT = {
    "not admin": "Only the admin can do this.",
    "zero address": "The address is empty.",
    "zero area": "The registered area is 0.",
    "field exists": "This field is already registered.",
    "field not registered": "This field is not registered.",
    "zero amount": "The amount must be more than 0.",
    "not cooperative": "Only the field's own cooperative can submit a report for it.",
    "already credited": "This field-season has already received credits.",
    "no report": "There is no submitted report for this field-season.",
    "report mismatch": "The approval does not match the report: amount above the claim, or different evidence.",
    "evidence used": "This evidence file has already earned credits for another field-season.",
    "nonce used": "This approval was already used (nonce replay).",
    "bad signature": "The signature is not from a trusted verifier, or a signed value was changed.",
    "over cap": "The amount is above the cap of 6 t CO2e per hectare for this field.",
    "insufficient balance": "Not enough balance.",
    "insufficient allowance": "Not enough allowance: approve the tokens first.",
    "not seller": "Only the seller can do this.",
    "not enough listed": "The listing does not have that many credits left.",
    "payment failed": "The TestUSD payment failed.",
}

# Keys in .env that the DApp may use to sign transactions when the node has no unlocked account.
SIGNER_ENV_KEYS = ("COOPERATIVE_PRIVATE_KEY", "BUYER_PRIVATE_KEY", "VERIFIER_PRIVATE_KEY",
                   "DEPLOYER_PRIVATE_KEY")


def revert_reason(exc: Exception) -> str:
    """Plain-language text for a failed call or transaction."""
    raw = str(getattr(exc, "message", None) or exc)
    for msg, text in REVERT_TEXT.items():
        if msg in raw:
            return f"{text} (revert: `{msg}`)"
    return f"Transaction failed: {raw}"


def env_account_labels() -> dict:
    """Address -> role label for each signing key set in .env (keys themselves are never returned)."""
    import os
    from eth_account import Account
    out = {}
    for name in SIGNER_ENV_KEYS:
        key = os.environ.get(name)
        if not key:
            continue
        try:
            out.setdefault(Account.from_key(key).address, name.removesuffix("_PRIVATE_KEY").lower() + " key in .env")
        except Exception:
            continue
    return out


def _env_signer(w3: Web3, sender: str):
    """A local account from .env whose address is `sender`, or None."""
    import os
    for name in SIGNER_ENV_KEYS:
        key = os.environ.get(name)
        if not key:
            continue
        try:
            acct = w3.eth.account.from_key(key)
        except Exception:
            continue
        if acct.address == sender:
            return acct
    return None


def send_tx(ctx: dict, call, label: str):
    """Simulate, send and wait for 1 confirmation, showing the tx hash and any revert in plain words.

    Uses the node's unlocked account (Anvil) or a matching key from .env. Returns the receipt or None.
    """
    w3, sender = ctx["w3"], ctx["account"]
    if not (ctx["connected"] and sender):
        st.error("Connect and pick an account in the sidebar first.")
        return None
    try:
        call.call({"from": sender})  # dry run: surfaces the revert message before paying gas
    except Exception as e:
        st.error(f"{label}: {revert_reason(e)}")
        return None
    try:
        unlocked = sender in w3.eth.accounts
    except Exception:
        unlocked = False
    try:
        if unlocked:
            tx_hash = call.transact({"from": sender})
        else:
            signer = _env_signer(w3, sender)
            if signer is None:
                st.error(f"{label}: no way to sign for {sender}. On local, pick an Anvil account; "
                         f"otherwise the account must match a key in .env.")
                return None
            tx = call.build_transaction({"from": sender, "nonce": w3.eth.get_transaction_count(sender)})
            tx_hash = w3.eth.send_raw_transaction(signer.sign_transaction(tx).raw_transaction)
    except Exception as e:
        st.error(f"{label}: {revert_reason(e)}")
        return None
    st.write(f"{label} sent: tx `{tx_hash.to_0x_hex()}`. Waiting for 1 confirmation...")
    try:
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)
    except Exception as e:
        st.error(f"{label}: no receipt yet ({e}). Check the tx hash above later.")
        return None
    if receipt.status != 1:
        st.error(f"{label} reverted in block {receipt.blockNumber} (tx `{tx_hash.to_0x_hex()}`).")
        return None
    st.success(f"{label} confirmed in block {receipt.blockNumber}, gas used {receipt.gasUsed:,} "
               f"(tx `{tx_hash.to_0x_hex()}`).")
    return receipt
