"""
W5-14: the deploy, register and TestUSD scripts on a fresh Anvil, then one full flow.

Each script's main() runs exactly as `ape run <script>` would, with the environment set here
(demo values only): deploy -> register_fields -> mint_testusd. Then, on the contracts from
deployments.json: submitReport -> approveAndMint (signed with greenpaddy/onchain.py) ->
approve + list -> buy -> retire. deployments.json goes to a temporary folder, never the repo root.

W5-23 prep: scripts/sepolia_flow.py runs the same flow on Anvil (after deploy, register and mint),
with its transaction log in a temporary folder too.

The verifier key is the PUBLIC demo key from tests/gp_helpers.py; never use it on a real network.
"""
import csv
import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest
from eth_utils import keccak

from gp_helpers import CREDIT, DEMO_SALT, PRICE, USD, VERIFIER, args, cost
from greenpaddy.onchain import evidence_hash, field_hash, field_season_key, season_code, sign_approval

ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


deploy_script = load_module("gp_deploy_script", ROOT / "scripts" / "deploy.py")
register_script = load_module("gp_register_script", ROOT / "scripts" / "register_fields.py")
mint_script = load_module("gp_mint_script", ROOT / "scripts" / "mint_testusd.py")
dapp_config = load_module("gp_dapp_config", ROOT / "dapp" / "config.py")
flow_script = load_module("gp_flow_script", ROOT / "scripts" / "sepolia_flow.py")

FLOW_STEPS = [
    ("GreenPaddyCredit", "submitReport"), ("GreenPaddyCredit", "approveAndMint"),
    ("GreenPaddyCredit", "approve"), ("Marketplace", "list"), ("TestUSD", "approve"),
    ("Marketplace", "buy"), ("GreenPaddyCredit", "retire"),
]


@pytest.fixture
def demo_env(tmp_path, monkeypatch, coop, buyer):
    """The .env values the scripts read, with demo values, and deployments.json in tmp_path."""
    out = tmp_path / "deployments.json"
    monkeypatch.setenv("GREENPADDY_DEPLOYMENTS", str(out))
    monkeypatch.setenv("VERIFIER_ADDRESS", VERIFIER.address)
    monkeypatch.setenv("GREENPADDY_SALT", DEMO_SALT)
    monkeypatch.setenv("COOPERATIVE_ADDRESS", coop.address)
    monkeypatch.setenv("BUYER_ADDRESS", buyer.address)
    monkeypatch.delenv("DEPLOYER_ALIAS", raising=False)      # Anvil: first test account
    monkeypatch.delenv("GREENPADDY_REDEPLOY", raising=False)
    return out


def test_demo_fields_file():
    fields = register_script.read_fields()
    assert 2 <= len(fields) <= 3
    assert all(fid.startswith("99999/") and area > 0 for fid, area in fields)
    assert len({fid for fid, _ in fields}) == len(fields)


def test_scripts_stop_without_required_settings(demo_env, monkeypatch):
    monkeypatch.delenv("VERIFIER_ADDRESS")
    with pytest.raises(SystemExit, match="VERIFIER_ADDRESS"):
        deploy_script.main()
    monkeypatch.setenv("VERIFIER_ADDRESS", "0x1234")
    with pytest.raises(SystemExit, match="not a valid address"):
        deploy_script.main()
    with pytest.raises(SystemExit, match="run scripts/deploy.py first"):
        mint_script.main()                       # nothing deployed yet in this deployments.json
    monkeypatch.delenv("GREENPADDY_SALT")
    with pytest.raises(SystemExit, match="GREENPADDY_SALT is not set"):
        register_script.main()
    assert not demo_env.exists()                 # nothing was written


def test_deploy_register_mint_and_full_flow(demo_env, project, chain, admin, coop, buyer):
    # ---- 1. deploy: three contracts, verifier trusted, deployments.json in the DApp's format
    deploy_script.main()
    text = demo_env.read_text(encoding="utf-8")
    data = json.loads(text)
    assert list(data) == ["local"]
    entry = data["local"]
    assert list(entry) == ["chain_id", "rpc", "start_block", "git_commit", "deployer", "verifier",
                           "GreenPaddyCredit", "TestUSD", "Marketplace"]
    assert entry["chain_id"] == chain.chain_id
    assert entry["rpc"] == "http://127.0.0.1:8545"
    assert 0 < entry["start_block"] <= chain.blocks.head.number
    assert entry["deployer"] == admin.address and entry["verifier"] == VERIFIER.address
    assert DEMO_SALT not in text and "99999" not in text           # only public data

    net = dapp_config.network_config("local", data)                # what the DApp will read
    assert net["warnings"] == [] and net["chain_id"] == chain.chain_id
    assert net["addresses"] == {c: entry[c] for c in ("GreenPaddyCredit", "TestUSD", "Marketplace")}

    credit = project.GreenPaddyCredit.at(entry["GreenPaddyCredit"])
    usd = project.TestUSD.at(entry["TestUSD"])
    market = project.Marketplace.at(entry["Marketplace"])
    assert credit.admin() == admin.address and usd.admin() == admin.address
    assert credit.isVerifier(VERIFIER.address)

    # ---- 2. register the demo fields (and again: already registered fields are skipped)
    fields = register_script.read_fields()
    register_script.main()
    register_script.main()
    for fid, area in fields:
        fh = field_hash(fid, DEMO_SALT)
        assert credit.fieldCooperative(fh) == coop.address
        assert credit.registeredArea(fh) == area

    # ---- 3. 1,000 TestUSD to the buyer
    mint_script.main()
    assert usd.balanceOf(buyer) == 1_000 * USD

    # ---- 4. full flow on the first demo field
    fh = field_hash(fields[0][0], DEMO_SALT)
    season = season_code(2026, "early")
    amount = 12 * CREDIT
    evidence = evidence_hash(b"demo water log, field 1, 2026 early season")
    credit.submitReport(fh, season, amount, evidence, sender=coop)

    nonce = keccak(text="deploy-flow-approval-0001")
    v, r, s = sign_approval(VERIFIER.key, fh, season, amount, evidence, nonce, chain.chain_id, credit.address)
    receipt = credit.approveAndMint(fh, season, amount, evidence, nonce, v, r, s, sender=coop)
    assert args(receipt.decode_logs(credit.CreditsMinted)[0])["verifier"] == VERIFIER.address
    assert credit.balanceOf(coop) == amount

    listed = 10 * CREDIT
    credit.approve(market.address, listed, sender=coop)
    market.list(listed, PRICE, sender=coop)
    assert market.nextListingId() == 2                              # first listing has ID 1
    assert credit.balanceOf(market) == listed                       # escrow

    bought = 6 * CREDIT
    pay = cost(bought)
    usd.approve(market.address, pay, sender=buyer)
    receipt = market.buy(1, bought, sender=buyer)
    assert args(receipt.decode_logs(market.Sold)[0])["paid"] == pay
    assert credit.balanceOf(buyer) == bought
    assert usd.balanceOf(coop) == pay and usd.balanceOf(buyer) == 1_000 * USD - pay
    assert market.listings(1).amount == listed - bought

    retired = 4 * CREDIT
    receipt = credit.retire(retired, "GreenPaddy demo buyer", sender=buyer)
    event = args(receipt.decode_logs(credit.CreditRetired)[0])
    assert event["amount"] == retired and event["beneficiary"] == "GreenPaddy demo buyer"
    assert credit.balanceOf(buyer) == bought - retired
    assert credit.totalSupply() == amount - retired                 # burned, not just logged


# ---------------------------------------------------------------- W5-23 prep: scripts/sepolia_flow.py

@pytest.fixture
def flow_env(demo_env, tmp_path, monkeypatch):
    """demo_env plus the flow's settings: the demo verifier key, no aliases (Anvil test accounts),
    a clean git tree and the log in tmp_path. Returns the log path."""
    monkeypatch.setenv("VERIFIER_KEY", "0x" + bytes(VERIFIER.key).hex())
    monkeypatch.delenv("COOP_ALIAS", raising=False)
    monkeypatch.delenv("BUYER_ALIAS", raising=False)
    monkeypatch.setattr(flow_script, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(flow_script, "git_commit", lambda: "abc1234")
    return tmp_path / "logs" / "local_flow.csv"


def test_flow_evidence_file_is_stable():
    data = flow_script.EVIDENCE_FILE.read_bytes()
    assert b"\r" not in data                       # LF only (.gitattributes keeps it so on Windows)
    assert data.startswith(b"date,field_id,")


def test_flow_checks_before_sending(flow_env, monkeypatch):
    monkeypatch.setattr(flow_script, "git_commit", lambda: "abc1234-dirty")
    with pytest.raises(SystemExit, match="tracked files are modified"):
        flow_script.main()
    monkeypatch.setattr(flow_script, "git_commit", lambda: "abc1234")

    deploy_script.main()
    with pytest.raises(SystemExit, match="not registered: run scripts/register_fields.py"):
        flow_script.main()
    register_script.main()
    with pytest.raises(SystemExit, match="run scripts/mint_testusd.py"):
        flow_script.main()
    mint_script.main()

    monkeypatch.setenv("VERIFIER_KEY", "0x" + keccak(text="not a verifier").hex())
    with pytest.raises(SystemExit, match="is not a verifier"):
        flow_script.main()
    monkeypatch.setenv("VERIFIER_KEY", "0x1234")
    with pytest.raises(SystemExit, match="VERIFIER_KEY is not a valid private key"):
        flow_script.main()
    monkeypatch.delenv("VERIFIER_KEY")
    with pytest.raises(SystemExit, match="VERIFIER_KEY is not set"):
        flow_script.main()
    assert not flow_env.exists()                  # nothing was sent, so nothing was logged


def test_flow_stops_when_rpc_prunes_old_logs(flow_env, monkeypatch, chain):
    """09/12: PublicNode no longer serves eth_getLogs from start_block. The flow's sale and retirement
    are only in events, so the script stops before sending, without the RPC's own message."""
    deploy_script.main()
    register_script.main()
    mint_script.main()

    def pruned(*a, **kw):
        raise RuntimeError("{'code': 4444, 'message': 'pruned history unavailable'} https://rpc.example/KEY")

    monkeypatch.setattr(type(chain.provider), "get_contract_logs", pruned)
    with pytest.raises(SystemExit, match=r"Nothing sent: .*event logs from block \d+ \(it has pruned") as error:
        flow_script.main()
    assert "KEY" not in str(error.value)
    assert not flow_env.exists()                  # nothing was sent, so nothing was logged


def test_sepolia_flow_on_anvil(demo_env, flow_env, capsys, project, chain, coop, buyer):
    deploy_script.main()
    register_script.main()
    mint_script.main()
    entry = json.loads(demo_env.read_text(encoding="utf-8"))["local"]
    credit = project.GreenPaddyCredit.at(entry["GreenPaddyCredit"])
    usd = project.TestUSD.at(entry["TestUSD"])
    market = project.Marketplace.at(entry["Marketplace"])
    start = chain.blocks.head.number

    flow_script.main()

    # ---- the log: 7 rows in order, all mined, in the agreed columns
    with open(flow_env, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        assert tuple(reader.fieldnames) == flow_script.LOG_COLUMNS
        assert reader.fieldnames[:6] == ["tx_hash", "function", "block", "gas_used", "status", "timestamp"]
        rows = list(reader)
    assert [(r["contract"], r["function"]) for r in rows] == FLOW_STEPS
    assert all(r["status"] == "success" and r["network"] == "local" and r["git_commit"] == "abc1234" for r in rows)
    assert all(re.fullmatch(r"0x[0-9a-f]{64}", r["tx_hash"]) for r in rows)
    assert len({r["tx_hash"] for r in rows}) == 7
    blocks = [int(r["block"]) for r in rows]
    assert blocks == sorted(blocks) and blocks[0] > start and blocks[-1] <= chain.blocks.head.number
    assert all(int(r["gas_used"]) > 21_000 for r in rows)
    assert all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", r["timestamp"]) for r in rows)

    # ---- on-chain result: reported with the file's SHA-256, minted, sold in full, retired, burned
    fid = register_script.read_fields()[0][0]
    key = field_season_key(field_hash(fid, DEMO_SALT), season_code(2026, "early"))
    sha = hashlib.sha256(flow_script.EVIDENCE_FILE.read_bytes()).digest()
    assert credit.reportedEvidence(key) == sha and credit.credited(key) and credit.usedEvidence(sha)
    assert credit.reportedAmount(key) == 25 * CREDIT
    pay = cost(25 * CREDIT)
    assert pay == 163_250_000_000_000_000_000     # 25 t x 6.53 TestUSD
    assert usd.balanceOf(coop) == pay and usd.balanceOf(buyer) == 1_000 * USD - pay
    assert market.listings(1).amount == 0 and market.nextListingId() == 2
    assert credit.balanceOf(coop) == 0 and credit.balanceOf(buyer) == 0
    assert credit.totalSupply() == 0              # the 25 t minted are retired (burned)
    retired = [args(log) for log in credit.CreditRetired.range(start, chain.blocks.head.number + 1)]
    assert retired == [{"buyer": buyer.address, "amount": 25 * CREDIT, "beneficiary": "Company X 2026"}]

    # ---- the verifier key is never printed or logged
    out = capsys.readouterr()
    key_hex = bytes(VERIFIER.key).hex()
    assert key_hex not in (out.out + out.err).lower() and key_hex not in flow_env.read_text().lower()
    assert "fieldHash 0x" in out.out and fid not in out.out

    # ---- a second run on the same deployment stops before sending anything
    with pytest.raises(SystemExit, match="already completed on this deployment"):
        flow_script.main()
    assert len(flow_env.read_text(encoding="utf-8").splitlines()) == 1 + 7


def send_steps_by_hand(k: int, credit, market, usd, coop, buyer, chain):
    """Steps 1..k of the flow, sent directly: the chain as an earlier run left it when it stopped after step k."""
    fh = field_hash(register_script.read_fields()[0][0], DEMO_SALT)
    season, amount, price = flow_script.SEASON, flow_script.AMOUNT, flow_script.PRICE
    evidence = hashlib.sha256(flow_script.EVIDENCE_FILE.read_bytes()).digest()
    nonce = keccak(text="earlier run")
    steps = [
        lambda: credit.submitReport(fh, season, amount, evidence, sender=coop),
        lambda: credit.approveAndMint(fh, season, amount, evidence, nonce, *sign_approval(
            VERIFIER.key, fh, season, amount, evidence, nonce, chain.chain_id, credit.address), sender=coop),
        lambda: credit.approve(market.address, amount, sender=coop),
        lambda: market.list(amount, price, sender=coop),
        lambda: usd.approve(market.address, cost(amount), sender=buyer),
        lambda: market.buy(1, amount, sender=buyer),
    ]
    for step in steps[:k]:
        step()


@pytest.mark.parametrize("stopped_after", [3, 6])
def test_sepolia_flow_resumes_after_a_stop(demo_env, flow_env, monkeypatch, stopped_after, project, chain,
                                           coop, buyer):
    """On Sepolia the first run stopped after step 3 (approve): a re-run sends only the rest."""
    deploy_script.main()
    register_script.main()
    mint_script.main()
    entry = json.loads(demo_env.read_text(encoding="utf-8"))["local"]
    credit = project.GreenPaddyCredit.at(entry["GreenPaddyCredit"])
    usd = project.TestUSD.at(entry["TestUSD"])
    market = project.Marketplace.at(entry["Marketplace"])
    send_steps_by_hand(stopped_after, credit, market, usd, coop, buyer, chain)
    monkeypatch.delenv("VERIFIER_KEY")            # not needed once step 2 (approveAndMint) is on chain

    flow_script.main()

    with open(flow_env, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [(r["contract"], r["function"]) for r in rows] == FLOW_STEPS[stopped_after:]
    assert all(r["status"] == "success" for r in rows)
    pay = cost(25 * CREDIT)
    assert usd.balanceOf(coop) == pay and usd.balanceOf(buyer) == 1_000 * USD - pay
    assert market.listings(1).amount == 0 and market.nextListingId() == 2     # the same listing was used
    assert credit.balanceOf(buyer) == 0 and credit.totalSupply() == 0
    with pytest.raises(SystemExit, match="already completed on this deployment"):
        flow_script.main()


def test_flow_retries_only_a_failed_gas_estimate(tmp_path, monkeypatch, project, admin, buyer):
    """A gas estimate that fails before sending (an RPC node one block behind) is retried;
    after the last attempt it is logged once as not_sent."""
    from ape.exceptions import ContractLogicError
    monkeypatch.setattr(flow_script, "RETRY_DELAY_S", 0)
    usd = project.TestUSD.deploy(sender=admin)
    path = tmp_path / "flow.csv"
    log = flow_script.FlowLog(path, "local", "abc1234", {}, retries=2)
    calls = []

    def lagging(*args, **kwargs):
        calls.append(1)
        if len(calls) < 3:
            raise ContractLogicError("insufficient allowance")
        return usd.approve(*args, **kwargs)

    receipt = log.send(5, "TestUSD", "approve", lagging, admin.address, 1, sender=buyer)
    assert len(calls) == 3 and int(receipt.status) == 1

    def always(*args, **kwargs):
        calls.append(1)
        raise ContractLogicError("insufficient allowance")

    calls.clear()
    with pytest.raises(ContractLogicError):
        log.send(4, "Marketplace", "list", always, sender=buyer)
    assert len(calls) == 3
    with open(path, newline="", encoding="utf-8") as f:
        assert [r["status"] for r in csv.DictReader(f)] == ["success", "not_sent"]
