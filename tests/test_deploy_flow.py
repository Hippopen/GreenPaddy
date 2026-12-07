"""
W5-14: the deploy, register and TestUSD scripts on a fresh Anvil, then one full flow.

Each script's main() runs exactly as `ape run <script>` would, with the environment set here
(demo values only): deploy -> register_fields -> mint_testusd. Then, on the contracts from
deployments.json: submitReport -> approveAndMint (signed with greenpaddy/onchain.py) ->
approve + list -> buy -> retire. deployments.json goes to a temporary folder, never the repo root.

The verifier key is the PUBLIC demo key from tests/gp_helpers.py; never use it on a real network.
"""
import importlib.util
import json
from pathlib import Path

import pytest
from eth_utils import keccak

from gp_helpers import CREDIT, DEMO_SALT, PRICE, USD, VERIFIER, args, cost
from greenpaddy.onchain import evidence_hash, field_hash, season_code, sign_approval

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
