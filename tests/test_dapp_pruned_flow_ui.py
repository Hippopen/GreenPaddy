"""A T6-01 flow through the DApp pages on an RPC that prunes old logs (Streamlit AppTest).

Cooperative: submitReport on 99999/12/457, 2026 mid (20262) -> Verifier: the report is pending,
approveAndMint -> Buyer (coop): list -> Buyer (buyer): buy, retire -> Dashboard. The fields are
registered long before the flow, and every eth_getLogs that reaches further back than the last
30 blocks raises PublicNode's error (code 4444), so the pages must use the log window
(DAPP_LOG_LOOKBACK_BLOCKS=20) and show the note.

Chain: an in-process eth-tester chain, or a running Anvil with GP_DAPP_E2E_RPC=http://127.0.0.1:<port>.
Needs streamlit, vyper 0.4.3 and eth-tester; Ape's conftest is not needed:
    python -m pytest tests/test_dapp_pruned_flow_ui.py --noconftest
Demo values only: the demo salt and the PUBLIC demo verifier key (as tests/gp_helpers.py).
"""
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

pytest.importorskip("streamlit")
pytest.importorskip("vyper")
pytest.importorskip("eth_tester")

import yaml  # noqa: E402
from eth_account import Account  # noqa: E402
from eth_utils import keccak  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402
from vyper import compile_code  # noqa: E402
from web3 import Web3  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "dapp")]
from greenpaddy import onchain  # noqa: E402

U = 10**18
DEMO_SALT = "DEMO-SALT-NOT-REAL"
VERIFIER = Account.from_key(keccak(text="greenpaddy demo verifier"))       # public demo key
PRUNED = "{'code': 4444, 'message': 'pruned history unavailable'}"
NOTE = "showing events from the last 20 blocks; older history was pruned by the RPC"
KEPT = 30                                                                   # blocks the fake RPC keeps


def make_w3():
    rpc = os.environ.get("GP_DAPP_E2E_RPC")
    if rpc:
        w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 30}))
        assert w3.eth.chain_id == 31337, "GP_DAPP_E2E_RPC must be a local Anvil"
        return w3
    from eth_tester import EthereumTester, PyEVMBackend
    from web3 import EthereumTesterProvider
    return Web3(EthereumTesterProvider(EthereumTester(backend=PyEVMBackend())))


class Page:
    """Runs one page with AppTest as `account`, the sidebar replaced by a fixed context."""

    def __init__(self, w3, contracts, start_block):
        self.w3, self.contracts, self.start_block = w3, contracts, start_block

    def ctx(self, account):
        return {"network": "local", "w3": self.w3, "connected": True, "account": account,
                "net": {"name": "local", "chain_id": self.w3.eth.chain_id, "start_block": self.start_block,
                        "rpc": "http://test.invalid", "warnings": [],
                        "addresses": {k: c.address for k, c in self.contracts.items()}},
                "contracts": dict(self.contracts), "contract_status": {}, "onchain": onchain}

    def run(self, name, account, app=None, *acts):
        """Each act changes widgets and is followed by a rerun, as a browser does (a button that
        depends on the inputs is enabled only after the rerun that sees them)."""
        with patch("ui.sidebar", side_effect=lambda: self.ctx(account)):
            app = app or AppTest.from_file(str(ROOT / "dapp" / "pages" / name)).run(timeout=60)
            for act in acts:
                act(app)
                app.run(timeout=120)
                assert not app.exception, [e.value for e in app.exception]
        assert not app.exception, [e.value for e in app.exception]
        return app


def widget(items, label):
    found = [w for w in items if w.label == label]
    assert found, f"no widget {label!r}"
    return found[0]


def texts(app):
    return " | ".join(str(x.value) for kind in (app.warning, app.success, app.info, app.error, app.markdown)
                      for x in kind)


@pytest.fixture
def chain(monkeypatch):
    monkeypatch.setenv("GREENPADDY_SALT", DEMO_SALT)
    monkeypatch.setenv("VERIFIER_PRIVATE_KEY", "0x" + bytes(VERIFIER.key).hex())
    monkeypatch.setenv("DAPP_LOG_LOOKBACK_BLOCKS", "20")
    monkeypatch.setenv("GREENPADDY_DASHBOARD_RISK", str(ROOT / "no-such-risk-file.csv"))
    w3 = make_w3()
    admin, coop, buyer = w3.eth.accounts[:3]

    def send(fn, sender):
        receipt = w3.eth.wait_for_transaction_receipt(fn.transact({"from": sender}))
        assert receipt.status == 1
        return receipt

    def deploy(name, *args):
        compiled = compile_code((ROOT / "contracts" / f"{name}.vy").read_text(encoding="utf-8"),
                                output_formats=["abi", "bytecode"])
        receipt = send(w3.eth.contract(**compiled).constructor(*args), admin)
        return w3.eth.contract(address=receipt.contractAddress, abi=compiled["abi"]), receipt

    credit, first = deploy("GreenPaddyCredit")
    usd, _ = deploy("TestUSD")
    market, _ = deploy("Marketplace", credit.address, usd.address)
    send(credit.functions.setVerifier(VERIFIER.address, True), admin)
    fields = yaml.safe_load((ROOT / "configs" / "demo_fields.yaml").read_text(encoding="utf-8"))["fields"]
    for f in fields:
        send(credit.functions.registerField(onchain.field_hash(f["id"], DEMO_SALT), coop, f["area"]), admin)
    send(usd.functions.mint(buyer, 1000 * U), admin)
    for _ in range(KEPT + 10):                    # the registrations sink below what the RPC keeps
        w3.provider.make_request("evm_mine", [])

    pruned_before = w3.eth.block_number - KEPT
    real_get_logs = w3.eth.get_logs
    seen = {"refused": 0}

    def get_logs(params):
        first_block = params.get("fromBlock", 0)
        first_block = int(first_block, 16) if isinstance(first_block, str) and first_block.startswith("0x") \
            else first_block
        if not isinstance(first_block, int) or first_block < pruned_before:
            seen["refused"] += 1
            raise ValueError(PRUNED)
        return real_get_logs(params)

    monkeypatch.setattr(w3.eth, "get_logs", get_logs)
    contracts = {"GreenPaddyCredit": credit, "TestUSD": usd, "Marketplace": market}
    page = Page(w3, contracts, first.blockNumber)
    page.unprune = lambda: monkeypatch.setattr(w3.eth, "get_logs", real_get_logs)
    return page, credit, market, coop, buyer, seen


class FakeUpload:
    def getvalue(self):
        return b"T6-01 evidence: water log 99999/12/457, 2026 mid season (demo)"


def test_t6_01_flow_through_the_pages_on_a_pruned_rpc(chain):
    page, credit, market, coop, buyer, seen = chain
    fh = onchain.field_hash("99999/12/457", DEMO_SALT)
    season = onchain.season_code(2026, "mid")
    assert season == 20262
    key = onchain.field_season_key(fh, season)

    # 1. Cooperative: the demo fields come from the views, the report is sent.
    with patch("streamlit.file_uploader", return_value=FakeUpload()):
        app = page.run("1_Cooperative.py", coop)
        assert NOTE in texts(app) and seen["refused"] > 0
        table = app.dataframe[0].value
        assert len(table) == 3 and set(table["Block"]) == {"before the log window"}

        def report(a):
            widget(a.selectbox, "Field (fieldHash)").select("0x" + fh.hex())
            widget(a.number_input, "Year").set_value(2026)
            widget(a.selectbox, "Season").select("mid")
            widget(a.number_input, "Amount (t CO2e)").set_value(5.0)
        app = page.run("1_Cooperative.py", coop, app, report,
                       lambda a: widget(a.button, "Submit report").click())
    assert "submitReport confirmed" in texts(app)
    assert credit.functions.reportedAmount(key).call() == 5 * U

    # 2. Verifier: pending, then approveAndMint.
    app = page.run("2_Verifier.py", coop)
    assert NOTE in texts(app)
    assert widget(app.selectbox, "Report (fieldSeasonKey)").options == ["0x" + key.hex()]
    app = page.run("2_Verifier.py", coop, app, lambda a: widget(a.button, "Approve and mint").click())
    assert "approveAndMint confirmed" in texts(app)
    assert credit.functions.credited(key).call() and credit.functions.balanceOf(coop).call() == 5 * U
    app = page.run("2_Verifier.py", coop)
    assert "No pending report." in texts(app)
    app = page.run("1_Cooperative.py", coop)
    assert list(app.dataframe[1].value["Status"]) == ["credited"]

    # 3. Buyer page as the coop: list 5 t at 6.53 TestUSD.
    def sell(a):
        widget(a.number_input, "Credits to list").set_value(5.0)
        widget(a.number_input, "Price (TestUSD per credit)").set_value(6.53)
    app = page.run("3_Buyer.py", coop)
    app = page.run("3_Buyer.py", coop, app, sell, lambda a: widget(a.button, "Approve credits and list").click())
    assert "Listing #1 created." in texts(app)

    # 4. Buyer page as the buyer: buy all, then retire.
    app = page.run("3_Buyer.py", buyer)
    app = page.run("3_Buyer.py", buyer, app, lambda a: widget(a.button, "Approve TestUSD and buy").click())
    assert "buy confirmed" in texts(app)
    assert credit.functions.balanceOf(buyer).call() == 5 * U

    def retire(a):
        widget(a.number_input, "Credits to retire").set_value(5.0)
        widget(a.text_input, "Beneficiary (who the offset is for)").input("T6-01")
    app = page.run("3_Buyer.py", buyer, app, retire, lambda a: widget(a.button, "Retire").click())
    assert "retire confirmed" in texts(app)
    assert credit.functions.balanceOf(buyer).call() == 0
    app = page.run("3_Buyer.py", buyer)
    assert NOTE in texts(app)
    assert list(app.dataframe[-1].value["Beneficiary"]) == ["T6-01"]

    # 5. Dashboard: partial history with the note; the flow's sale and retirement are in the window
    # (the Dashboard reads up to head - 3, so three more blocks first).
    for _ in range(3):
        page.w3.provider.make_request("evm_mine", [])
    app = page.run("4_Dashboard.py", coop)
    assert NOTE in texts(app)
    metrics = {m.label: m.value for m in app.metric}
    assert metrics["Sold, cumulative (t CO2e)"] == "5" and metrics["Retired (t CO2e)"] == "5"
    assert metrics["Currently listed (t CO2e)"] == "0"
    assert "supply cannot be reconciled" in texts(app)


def test_full_history_where_the_rpc_serves_it(chain):
    """Anvil keeps every log: the pages read from start_block and show no note."""
    page, credit, market, coop, buyer, seen = chain
    page.unprune()
    app = page.run("1_Cooperative.py", coop)
    assert NOTE not in texts(app) and "pruned" not in texts(app)
    assert all(isinstance(b, int) for b in app.dataframe[0].value["Block"])   # from FieldRegistered events
    for _ in range(3):
        page.w3.provider.make_request("evm_mine", [])
    app = page.run("4_Dashboard.py", coop)
    assert "pruned" not in texts(app)
    assert "Event totals match the credit supply and marketplace escrow" in texts(app)
