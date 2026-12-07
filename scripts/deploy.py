"""
W5-14: deploy TestUSD, GreenPaddyCredit and Marketplace, trust the verifier, write deployments.json.

Ape script, run from the repo root in environment 2 (gp-chain):

    ape run deploy --network ethereum:local:foundry     # Anvil (start `anvil` first)
    ape run deploy --network ethereum:sepolia:node      # Sepolia (see README, section 13 "Deploy")

Environment (from .env; nothing secret is printed or written):
    VERIFIER_ADDRESS   required: address of the verifier key that signs approvals (the DApp's
                       VERIFIER_PRIVATE_KEY); the script only needs the address
    DEPLOYER_ALIAS     Ape account that deploys and becomes admin (`ape accounts import <alias>`);
                       required on Sepolia, optional on Anvil (default: Anvil's first account)
    GREENPADDY_REDEPLOY=1   allow replacing an existing Sepolia entry in deployments.json

Constructors as in contracts/: TestUSD(), GreenPaddyCredit(), Marketplace(credit, payment).
The deployer becomes admin of TestUSD and GreenPaddyCredit (msg.sender in __init__).
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))                     # for the greenpaddy package

from ape import chain, project  # noqa: E402

from greenpaddy.deployments import (  # noqa: E402
    NETWORK_DEFAULTS, deployments_path, git_commit, load, network_key, required_address,
    save_entry, sender_account,
)


def deploy(sender, verifier: str) -> dict:
    """Deploy the three contracts from `sender`, trust `verifier`; return the deployments entry."""
    net = network_key()
    head = chain.blocks.head.number
    usd = project.TestUSD.deploy(sender=sender)
    credit = project.GreenPaddyCredit.deploy(sender=sender)
    market = project.Marketplace.deploy(credit.address, usd.address, sender=sender)
    credit.setVerifier(verifier, True, sender=sender)

    try:
        start_block = usd.receipt.block_number    # block of the first deployment transaction
    except Exception:
        start_block = head + 1

    # Check the wiring before anything is recorded.
    assert credit.admin() == sender.address and usd.admin() == sender.address, "admin is not the deployer"
    assert market.credit() == credit.address and market.payment() == usd.address, "marketplace wiring"
    assert credit.isVerifier(verifier), "verifier not set"
    assert market.nextListingId() == 1, "listing IDs must start at 1"

    return {
        "chain_id": chain.chain_id,
        **NETWORK_DEFAULTS[net],                  # rpc for local only; Sepolia's comes from .env
        "start_block": start_block,
        "git_commit": git_commit(),
        "deployer": sender.address,
        "verifier": verifier,
        "GreenPaddyCredit": credit.address,
        "TestUSD": usd.address,
        "Marketplace": market.address,
    }


def main():
    net = network_key()
    verifier = required_address("VERIFIER_ADDRESS")
    path = deployments_path()
    commit = git_commit()
    if net == "sepolia":
        if commit.endswith("-dirty"):
            raise SystemExit("tracked files are modified: commit or stash them before deploying to Sepolia, "
                             "so deployments.json names the exact code")
        if load(path).get("sepolia") and os.environ.get("GREENPADDY_REDEPLOY") != "1":
            raise SystemExit(f"{path.name} already has a Sepolia deployment; "
                             "set GREENPADDY_REDEPLOY=1 to replace it")
    sender = sender_account()
    print(f"Deploying GreenPaddy to {net} (chain {chain.chain_id}) from {sender.address}, commit {commit}")
    entry = deploy(sender, verifier)
    save_entry(net, entry, path)
    for name in ("TestUSD", "GreenPaddyCredit", "Marketplace"):
        print(f"  {name:<17} {entry[name]}")
    print(f"  verifier          {verifier}")
    print(f"  start block       {entry['start_block']}")
    print(f"Wrote the '{net}' entry of {path}")
