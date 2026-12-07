"""
GreenPaddy: deployments.json, the record of where each network's contracts live (W5-14).

Written by scripts/deploy.py; read by scripts/register_fields.py, scripts/mint_testusd.py and the
DApp (dapp/config.py). One entry per network key, in the shape of dapp/deployments.example.json:

    {
      "local":   {"chain_id": 31337, "rpc": "http://127.0.0.1:8545", "start_block": 0,
                  "git_commit": "4467e99", "deployer": "0x...", "verifier": "0x...",
                  "GreenPaddyCredit": "0x...", "TestUSD": "0x...", "Marketplace": "0x..."},
      "sepolia": {"chain_id": 11155111, "start_block": 9876543, ...same keys, no rpc...}
    }

start_block is the block of the first deployment transaction (the DApp reads events from there).
The Sepolia RPC URL is not stored: the DApp reads SEPOLIA_RPC_URL from .env.
Only public data goes in this file: never a private key, the salt or a field ID.
"""
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = ("GreenPaddyCredit", "TestUSD", "Marketplace")
# Network keys the DApp knows (dapp/config.py); anything else is refused, so a script can never
# deploy to or act on mainnet by mistake.
NETWORK_DEFAULTS = {
    "local": {"rpc": "http://127.0.0.1:8545"},
    "sepolia": {},
}
ENTRY_KEYS = ("chain_id", "rpc", "start_block", "git_commit", "deployer", "verifier") + CONTRACTS


def deployments_path() -> Path:
    """deployments.json at the repo root, or GREENPADDY_DEPLOYMENTS (same variable as the DApp)."""
    return Path(os.environ.get("GREENPADDY_DEPLOYMENTS", ROOT / "deployments.json"))


def load(path: Path | None = None) -> dict:
    path = path or deployments_path()
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{path} must be a JSON object keyed by network")
    return data


def save_entry(network: str, entry: dict, path: Path | None = None) -> Path:
    """Replace one network's entry and keep the others."""
    path = path or deployments_path()
    data = load(path)
    data[network] = {k: entry[k] for k in ENTRY_KEYS if k in entry}
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    return path


def entry(network: str, path: Path | None = None) -> dict:
    """The entry for one network; stops with a clear message when it has not been deployed."""
    path = path or deployments_path()
    e = load(path).get(network)
    if not e or not all(e.get(c) for c in CONTRACTS):
        raise SystemExit(f"{path.name} has no complete '{network}' entry: run scripts/deploy.py first")
    return e


def git_commit() -> str:
    """Short commit of the code being deployed, with -dirty if tracked files are modified."""
    def git(*args):
        try:
            return subprocess.check_output(["git", *args], cwd=ROOT, text=True,
                                           stderr=subprocess.DEVNULL).strip()
        except Exception:
            return ""
    commit = git("rev-parse", "--short=7", "HEAD") or "unknown"
    return commit + ("-dirty" if git("status", "--porcelain", "--untracked-files=no") else "")


# ---------------------------------------------------------------- Ape side (imported lazily)

def network_key() -> str:
    """'local' (Anvil) or 'sepolia' for the network Ape is connected to; anything else stops."""
    from ape import networks
    name = networks.provider.network.name
    if name not in NETWORK_DEFAULTS:
        raise SystemExit(f"network {name!r} is not allowed: use ethereum:local:foundry (Anvil) "
                         f"or ethereum:sepolia:node")
    return name


def sender_account():
    """The account that deploys and administers the contracts.

    DEPLOYER_ALIAS set: that Ape account (created once with `ape accounts import <alias>`; Ape keeps
    the key encrypted in ~/.ape and asks for its passphrase). Not set: on Anvil only, the first
    test account (the one Anvil funds by default). The scripts never see a private key.
    """
    from ape import accounts
    alias = os.environ.get("DEPLOYER_ALIAS")
    if alias:
        return accounts.load(alias)
    if network_key() == "local":
        return accounts.test_accounts[0]
    raise SystemExit("set DEPLOYER_ALIAS to an Ape account (ape accounts import <alias>) "
                     "to send transactions on Sepolia")


def required_address(var: str) -> str:
    """A checksummed address from an environment variable; stops if missing or malformed."""
    from eth_utils import is_address, to_checksum_address
    value = os.environ.get(var, "").strip()
    if not value:
        raise SystemExit(f"{var} is not set (put it in .env)")
    if not is_address(value):
        raise SystemExit(f"{var} is not a valid address")
    return to_checksum_address(value)
