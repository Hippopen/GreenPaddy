"""
W5-28: scripts/latency_sepolia.py --dry-run on Anvil, after deploy, register_fields and mint_testusd.

run() is called as the command line calls it, on the test network Ape starts. deployments.json and
both CSVs go to a temporary folder. Demo values only (demo salt, the PUBLIC demo verifier key of
tests/gp_helpers.py); never use that key on a real network.
"""
import csv
import importlib.util
import json
import re
from pathlib import Path

import pytest

from gp_helpers import CREDIT, DEMO_SALT, VERIFIER, args, cost
from greenpaddy.onchain import field_hash, field_season_key, season_code

ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


deploy_script = load_module("gp_deploy_script_t5l", ROOT / "scripts" / "deploy.py")
register_script = load_module("gp_register_script_t5l", ROOT / "scripts" / "register_fields.py")
mint_script = load_module("gp_mint_script_t5l", ROOT / "scripts" / "mint_testusd.py")
lat = load_module("gp_latency_script", ROOT / "scripts" / "latency_sepolia.py")

SPEC_COLUMNS = ["scenario_id", "function", "window", "tx_hash", "latency_s", "included_within_3min", "block",
                "gas_used", "effective_gas_price", "network", "rpc", "contracts_commit", "git_commit", "run_date"]
MEASURED = ["submitReport"] * 10 + ["approveAndMint"] * 10 + ["buy"] * 10 + ["retire"] * 10
KEY_HEX = bytes(VERIFIER.key).hex()


@pytest.fixture
def lat_env(tmp_path, monkeypatch, coop, buyer):
    """Demo .env values, deployments.json and both output folders in tmp_path, a clean git tree."""
    monkeypatch.setenv("GREENPADDY_DEPLOYMENTS", str(tmp_path / "deployments.json"))
    monkeypatch.setenv("VERIFIER_ADDRESS", VERIFIER.address)
    monkeypatch.setenv("GREENPADDY_SALT", DEMO_SALT)
    monkeypatch.setenv("COOPERATIVE_ADDRESS", coop.address)
    monkeypatch.setenv("BUYER_ADDRESS", buyer.address)
    monkeypatch.setenv("VERIFIER_KEY", "0x" + KEY_HEX)
    monkeypatch.setenv("COOP_ALIAS", "sepolia-coop")      # Sepolia wallets: --dry-run must ignore them
    monkeypatch.setenv("BUYER_ALIAS", "sepolia-buyer")
    monkeypatch.delenv("DEPLOYER_ALIAS", raising=False)
    monkeypatch.delenv("GREENPADDY_REDEPLOY", raising=False)
    monkeypatch.setattr(lat, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(lat, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(lat, "git_commit", lambda: "abc1234")
    return tmp_path


def read(path: Path) -> tuple[list[str], list[dict]]:
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames), list(reader)


def test_checks_before_sending(lat_env, monkeypatch):
    monkeypatch.setattr(lat, "git_commit", lambda: "abc1234-dirty")
    with pytest.raises(SystemExit, match="tracked files are modified"):
        lat.run("W1", dry_run=True)
    monkeypatch.setattr(lat, "git_commit", lambda: "abc1234")
    with pytest.raises(SystemExit, match="--window must be one of W1, W2"):
        lat.run("W3", dry_run=True)
    with pytest.raises(SystemExit, match="--dry-run runs on Anvil"):
        lat.run("W1", dry_run=False)             # the test network is Anvil: only --dry-run is allowed
    with pytest.raises(SystemExit, match="run scripts/deploy.py first"):
        lat.run("W1", dry_run=True)

    deploy_script.main()
    with pytest.raises(SystemExit, match="no demo field is registered to the coop"):
        lat.run("W1", dry_run=True)
    register_script.main()
    with pytest.raises(SystemExit, match="run scripts/mint_testusd.py"):
        lat.run("W1", dry_run=True)
    mint_script.main()

    monkeypatch.setenv("VERIFIER_KEY", "0x" + "11" * 32)
    with pytest.raises(SystemExit, match="is not a verifier"):
        lat.run("W1", dry_run=True)
    monkeypatch.setenv("VERIFIER_KEY", "0x" + KEY_HEX)
    monkeypatch.setenv("BUYER_ADDRESS", "0x000000000000000000000000000000000000dEaD")
    with pytest.raises(SystemExit, match="is not one of Anvil's test accounts"):
        lat.run("W1", dry_run=True)
    assert not (lat_env / "logs").exists() and not (lat_env / "raw").exists()     # nothing sent


def test_fields_from_view_calls(lat_env, project, chain, coop, buyer, monkeypatch):
    """The demo fields of configs/demo_fields.yaml, checked with fieldCooperative and registeredArea."""
    deploy_script.main()
    entry = json.loads((lat_env / "deployments.json").read_text(encoding="utf-8"))["local"]
    credit = project.GreenPaddyCredit.at(entry["GreenPaddyCredit"])
    assert lat.registered_fields(credit, coop.address) == []              # not registered yet
    register_script.main()
    demo = register_script.read_fields()
    assert lat.registered_fields(credit, coop.address) == [
        (fid, field_hash(fid, DEMO_SALT), area) for fid, area in demo]
    assert lat.registered_fields(credit, buyer.address) == []             # registered to the coop only
    monkeypatch.setenv("GREENPADDY_SALT", "another-salt")                 # other hashes: none registered
    assert lat.registered_fields(credit, coop.address) == []
    monkeypatch.delenv("GREENPADDY_SALT")
    with pytest.raises(SystemExit, match="GREENPADDY_SALT is not set") as error:
        lat.registered_fields(credit, coop.address)
    assert DEMO_SALT not in str(error.value)


def test_runs_when_rpc_prunes_old_logs(lat_env, project, chain, coop, monkeypatch, capsys):
    """09/12: PublicNode answered eth_getLogs from start_block with "pruned history unavailable" and W1
    stopped before sending. The window must not read any event log: every log read raises here."""
    deploy_script.main()
    register_script.main()
    mint_script.main()
    entry = json.loads((lat_env / "deployments.json").read_text(encoding="utf-8"))["local"]
    credit = project.GreenPaddyCredit.at(entry["GreenPaddyCredit"])
    fh = [field_hash(f[0], DEMO_SALT) for f in register_script.read_fields()]

    class Pruned(Exception):
        pass

    def pruned(*a, **kw):
        raise Pruned("{'code': 4444, 'message': 'pruned history unavailable'}")

    w3 = chain.provider.web3
    with monkeypatch.context() as m:
        m.setattr(w3.eth, "get_logs", pruned)
        m.setattr(w3.eth, "filter", pruned)
        m.setattr(type(chain.provider), "get_contract_logs", pruned)
        with pytest.raises(Pruned):                                       # the patch does reach log reads
            list(credit.FieldRegistered.range(0, chain.blocks.head.number + 1))
        assert lat.run("W1", dry_run=True, count=2, check=True) == []     # read-only plan
        assert "Check only: nothing was signed or sent." in capsys.readouterr().out
        assert not (lat_env / "logs").exists()
        rows = lat.run("W1", dry_run=True, count=2)
    assert [r["status"] for r in rows] == ["success"] * 8
    # Seasons that already hold a report or a credit are skipped: 2027 early on fields 1 and 2 are used.
    assert all(credit.credited(field_season_key(h, 20271)) for h in fh[:2])
    with monkeypatch.context() as m:
        m.setattr(w3.eth, "get_logs", pruned)
        m.setattr(type(chain.provider), "get_contract_logs", pruned)
        lat.run("W1", dry_run=True, count=1, check=True)
    out = capsys.readouterr().out
    assert re.search(r"season  1  \S+ +20271  reported 0  credited False", out)   # field 3, 2027 early
    assert out.count("  field     ") == len(fh)


def test_failed_gas_estimate_is_retried_twice(lat_env, monkeypatch, chain, coop):
    monkeypatch.setattr(lat, "RETRY_DELAY_S", 0)
    s = lat.Sender("local", "W1", "abc1234", "abc1234", lat_env / "a.csv", lat_env / "b.csv")
    s.retries = lat.RETRIES
    s.nonces[coop.address] = 0

    class Flaky:
        calls = 0

        def __init__(self, fails):
            self.fails = fails

        def as_transaction(self, *a, **kw):
            Flaky.calls += 1
            if Flaky.calls <= self.fails:
                raise RuntimeError("estimate failed")
            assert kw["max_priority_fee"] == 1_500_000_000 and kw["nonce"] == 0
            return "prepared"

    assert s._prepare("x", Flaky(2), (), coop) == "prepared" and Flaky.calls == 3
    Flaky.calls = 0
    assert s._prepare("x", Flaky(3), (), coop) is None and Flaky.calls == 3
    with pytest.raises(SystemExit, match="Stopped at x: the gas estimate failed 3 times"):
        Flaky.calls = 0
        s.send("x", Flaky(3), sender=coop, measured=True)
    header, rows = read(lat_env / "a.csv")
    assert rows == [{**{c: "" for c in header}, "scenario_id": "T5-L", "function": "x", "window": "W1",
                     "network": "anvil", "rpc": s.rpc, "contracts_commit": "abc1234", "git_commit": "abc1234",
                     "run_date": rows[0]["run_date"], "status": "not_sent"}]


def test_dry_run_windows_on_anvil(lat_env, capsys, project, chain, coop, buyer):
    deploy_script.main()
    register_script.main()
    mint_script.main()
    entry = json.loads((lat_env / "deployments.json").read_text(encoding="utf-8"))["local"]
    credit = project.GreenPaddyCredit.at(entry["GreenPaddyCredit"])
    usd = project.TestUSD.at(entry["TestUSD"])
    market = project.Marketplace.at(entry["Marketplace"])
    start = chain.blocks.head.number + 1
    usd_before = usd.balanceOf(buyer)

    lat.run("W1", dry_run=True)

    # ---- the latency CSV: 40 rows in the agreed columns and order, one transaction per block pair
    path = lat_env / "logs" / "T5-L_latency_anvil.csv"
    header, rows = read(path)
    assert header == SPEC_COLUMNS + ["status"]
    assert [r["function"] for r in rows] == MEASURED
    assert all(r["scenario_id"] == "T5-L" and r["window"] == "W1" and r["status"] == "success" for r in rows)
    assert all(r["network"] == "anvil" and r["git_commit"] == "abc1234" for r in rows)
    assert all(r["contracts_commit"] == entry["git_commit"] for r in rows)
    assert all(re.fullmatch(r"[\w.-]+(:\d+)?", r["rpc"]) for r in rows)          # host only, no path
    assert all(re.fullmatch(r"0x[0-9a-f]{64}", r["tx_hash"]) for r in rows) and len({r["tx_hash"] for r in rows}) == 40
    assert all(0 <= float(r["latency_s"]) < 180 and r["included_within_3min"] == "true" for r in rows)
    assert all(int(r["effective_gas_price"]) >= 1_500_000_000 for r in rows)    # the 1.5 gwei tip was paid
    assert all(int(r["gas_used"]) > 21_000 for r in rows)
    assert all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", r["run_date"]) for r in rows)
    blocks = [int(r["block"]) for r in rows]
    assert all(b2 >= b1 + 2 for b1, b2 in zip(blocks, blocks[1:]))             # one more block after each
    assert not (lat_env / "raw").exists()                                        # a rehearsal is never a result

    _, setup = read(lat_env / "logs" / "T5-L_setup_anvil.csv")
    assert [r["function"] for r in setup] == ["GreenPaddyCredit.approve", "Marketplace.list", "TestUSD.approve"]
    assert all(r["status"] == "success" for r in setup)

    # ---- on chain: 10 new field-seasons reported and credited (1 t each), sold one by one, retired
    stop = chain.blocks.head.number + 1
    minted = [args(log) for log in credit.CreditsMinted.range(start, stop)]
    assert len(minted) == 10 and all(m["amount"] == CREDIT and m["cooperative"] == coop.address for m in minted)
    assert all(m["verifier"] == VERIFIER.address for m in minted)
    first = field_hash(register_script.read_fields()[0][0], DEMO_SALT)
    assert credit.credited(field_season_key(first, season_code(2027, "early")))
    assert not credit.credited(field_season_key(first, season_code(2026, "early")))   # the demo flow's season
    sold = [args(log) for log in market.Sold.range(start, stop)]
    assert [(s["listingId"], s["amount"], s["paid"]) for s in sold] == [(1, CREDIT, cost(CREDIT))] * 10
    retired = [args(log) for log in credit.CreditRetired.range(start, stop)]
    assert retired == [{"buyer": buyer.address, "amount": CREDIT, "beneficiary": "T5-L"}] * 10
    assert market.listings(1).amount == 0 and credit.balanceOf(buyer) == 0 and credit.totalSupply() == 0
    assert usd.balanceOf(buyer) == usd_before - 10 * cost(CREDIT)

    # ---- W2: a second window takes new season codes and appends to the same file
    lat.run("W2", dry_run=True, count=2)
    header, rows = read(path)
    assert len(rows) == 48 and [r["window"] for r in rows[40:]] == ["W2"] * 8
    assert [r["function"] for r in rows[40:]] == ["submitReport"] * 2 + ["approveAndMint"] * 2 + ["buy"] * 2 + ["retire"] * 2
    assert all(r["status"] == "success" for r in rows)
    assert len(list(credit.CreditsMinted.range(start, chain.blocks.head.number + 1))) == 12

    # ---- the verifier key never reaches the screen or the files
    out = capsys.readouterr()
    for text in (out.out + out.err, path.read_text(encoding="utf-8"),
                 (lat_env / "logs" / "T5-L_setup_anvil.csv").read_text(encoding="utf-8")):
        assert KEY_HEX not in text.lower()


def test_w2_can_run_before_w1(lat_env, project, chain):
    """D12 update 08/12: W2 runs on 08/12 and W1 on 09/12. Nothing carries over from one window to the
    other: each makes its own listing and takes the next unused season codes."""
    deploy_script.main()
    register_script.main()
    mint_script.main()
    entry = json.loads((lat_env / "deployments.json").read_text(encoding="utf-8"))["local"]
    credit = project.GreenPaddyCredit.at(entry["GreenPaddyCredit"])
    market = project.Marketplace.at(entry["Marketplace"])
    start = chain.blocks.head.number + 1

    lat.run("W2", dry_run=True, count=2)
    lat.run("W1", dry_run=True, count=2)

    _, rows = read(lat_env / "logs" / "T5-L_latency_anvil.csv")
    assert [r["window"] for r in rows] == ["W2"] * 8 + ["W1"] * 8
    assert all(r["status"] == "success" for r in rows)
    _, setup = read(lat_env / "logs" / "T5-L_setup_anvil.csv")
    assert [r["window"] for r in setup] == ["W2"] * 3 + ["W1"] * 3
    sold = [args(log) for log in market.Sold.range(start, chain.blocks.head.number + 1)]
    assert [s["listingId"] for s in sold] == [1, 1, 2, 2]                 # one listing per window
    # Fields in turn from 2027 early: W2 takes 2027 early on fields 1 and 2, W1 the next two.
    fh = [field_hash(f[0], DEMO_SALT) for f in register_script.read_fields()]
    used = [(fh[0], 20271), (fh[1], 20271), (fh[2], 20271), (fh[0], 20272)]
    assert all(credit.credited(field_season_key(h, s)) for h, s in used)
    assert not credit.credited(field_season_key(fh[1], 20272))
