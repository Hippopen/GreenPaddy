"""GreenPaddy DApp config: networks, contract addresses and ABIs.

Addresses come from deployments.json at the repo root (written by the deploy script).
ABIs come from Ape's build output (.build/__local__.json after `ape compile`).
Both may be missing while the contracts are not merged or deployed yet: every loader
then returns placeholders (address None, ABI None) and the pages show that instead of crashing.

deployments.json (temporary default shape, until the deploy script fixes it):
{
  "local":   {"chain_id": 31337,    "rpc": "http://127.0.0.1:8545", "start_block": 0,
              "GreenPaddyCredit": "0x...", "TestUSD": "0x...", "Marketplace": "0x..."},
  "sepolia": {"chain_id": 11155111, "start_block": 0,
              "GreenPaddyCredit": "0x...", "TestUSD": "0x...", "Marketplace": "0x..."}
}
The Sepolia RPC URL is never stored there: it is read from SEPOLIA_RPC_URL in .env.

This module only reads files and environment variables (no web3, no Streamlit), so it can be
checked with plain Python.
"""
import csv
import datetime
import json
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEPLOYMENTS_PATH = Path(os.environ.get("GREENPADDY_DEPLOYMENTS", REPO_ROOT / "deployments.json"))
APE_MANIFEST_PATH = REPO_ROOT / ".build" / "__local__.json"
RISK_SCORES_PATH = REPO_ROOT / "results" / "raw" / "risk_scores.csv"  # final (W5-20, run_ml.py T1-01)
RISK_SCORES_PILOT_PATH = REPO_ROOT / "docs" / "week4" / "risk_scores.csv"  # Week 4 pilot: fallback only
FIELD_REPORTS_PATH = REPO_ROOT / "Data" / "data" / "field_reports.csv"  # report_id <-> evidence_hash
REJECTIONS_PATH = REPO_ROOT / "results" / "rejections.csv"  # runtime output, gitignored

CONTRACTS = ("GreenPaddyCredit", "TestUSD", "Marketplace")
TOKEN_DECIMALS = 18  # interfaces v0.8: credits and TestUSD both use 18 decimals

# Defaults used when deployments.json is missing or leaves a field out.
DEFAULT_NETWORKS = {
    "local": {"chain_id": 31337, "rpc": "http://127.0.0.1:8545", "rpc_env": None, "start_block": 0},
    "sepolia": {"chain_id": 11155111, "rpc": None, "rpc_env": "SEPOLIA_RPC_URL", "start_block": 0},
}

# Enough of ERC-20 to read balances when an address is known but the Ape ABI is not built yet.
FALLBACK_ERC20_ABI = [
    {"type": "function", "name": "balanceOf", "stateMutability": "view",
     "inputs": [{"name": "owner", "type": "address"}], "outputs": [{"name": "", "type": "uint256"}]},
    {"type": "function", "name": "totalSupply", "stateMutability": "view",
     "inputs": [], "outputs": [{"name": "", "type": "uint256"}]},
]


def load_env() -> bool:
    """Load .env from the repo root if python-dotenv is installed. Returns True if a file was read."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return False
    return load_dotenv(REPO_ROOT / ".env")


def load_deployments(path: Path = DEPLOYMENTS_PATH) -> tuple[dict, str | None]:
    """Raw deployments.json content and an error message (None when the file was read)."""
    if not path.exists():
        return {}, f"{path.name} not found (placeholders until the contracts are deployed)"
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        return {}, f"could not read {path.name}: {e}"
    if not isinstance(data, dict):
        return {}, f"{path.name} must be a JSON object keyed by network"
    return data, None


def network_config(name: str, deployments: dict | None = None) -> dict:
    """Merged settings for one network: rpc, chain_id, start_block, addresses, warnings."""
    if name not in DEFAULT_NETWORKS:
        raise ValueError(f"unknown network {name!r}; expected one of {list(DEFAULT_NETWORKS)}")
    if deployments is None:
        deployments, _ = load_deployments()
    base = dict(DEFAULT_NETWORKS[name])
    entry = deployments.get(name) or {}
    warnings = []

    rpc = base["rpc"]
    if base["rpc_env"]:
        rpc = os.environ.get(base["rpc_env"]) or None
        if not rpc:
            warnings.append(f"{base['rpc_env']} is not set in .env")
    elif entry.get("rpc"):
        rpc = entry["rpc"]

    addresses = {}
    for c in CONTRACTS:
        addr = entry.get(c)
        addresses[c] = addr if isinstance(addr, str) and addr.startswith("0x") and len(addr) == 42 else None
        if addr and addresses[c] is None:
            warnings.append(f"{c}: {addr!r} is not a 0x address")

    return {
        "name": name,
        "rpc": rpc,
        "chain_id": int(entry.get("chain_id", base["chain_id"])),
        "start_block": int(entry.get("start_block", base["start_block"])),
        "addresses": addresses,
        "warnings": warnings,
    }


def load_abis(path: Path = APE_MANIFEST_PATH) -> tuple[dict, str | None]:
    """ABIs by contract name from the Ape manifest, and an error message (None when read)."""
    if not path.exists():
        return {}, "Ape build output not found (run `ape compile` once the contracts are merged)"
    try:
        with open(path, encoding="utf-8") as f:
            manifest = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        return {}, f"could not read {path.name}: {e}"
    types = manifest.get("contractTypes") or {}
    abis = {name: ct["abi"] for name, ct in types.items() if isinstance(ct, dict) and ct.get("abi")}
    return abis, None


def contract_sources(net: dict, abis: dict) -> dict:
    """For each contract: (address or None, abi or None, where the ABI came from)."""
    out = {}
    for c in CONTRACTS:
        addr = net["addresses"].get(c)
        if c in abis:
            out[c] = (addr, abis[c], "Ape build")
        elif addr and c in ("GreenPaddyCredit", "TestUSD"):
            out[c] = (addr, FALLBACK_ERC20_ABI, "fallback ERC-20 (balances only)")
        else:
            out[c] = (addr, None, "missing")
    return out


REJECTION_FIELDS = ("rejected_at", "network", "chain_id", "contract", "fieldSeasonKey", "cooperative",
                    "amount", "evidenceHash", "verifier", "reason")


def risk_scores_file(final: Path = RISK_SCORES_PATH, pilot: Path = RISK_SCORES_PILOT_PATH) -> tuple[Path, str]:
    """(path, label) of the risk scores the Verifier page shows: the final W5-20 export
    ("final"), or the Week 4 file ("pilot") only when the final one is missing."""
    if final.exists() or not pilot.exists():
        return final, "final"
    return pilot, "pilot"


def load_rejections(network: str, contract: str | None, path: Path = REJECTIONS_PATH) -> dict:
    """fieldSeasonKey (0x hex) -> row, for one network and contract address."""
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {r["fieldSeasonKey"]: r for r in csv.DictReader(f)
                if r.get("network") == network and (contract is None or r.get("contract") == contract)}


def save_rejection(row: dict, path: Path = REJECTIONS_PATH) -> dict:
    """Append one rejection (extra keys ignored, missing ones blank). Returns the row written."""
    row = {k: row.get(k, "") for k in REJECTION_FIELDS}
    row["rejected_at"] = row["rejected_at"] or datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=REJECTION_FIELDS)
        if new_file:
            w.writeheader()
        w.writerow(row)
    return row
