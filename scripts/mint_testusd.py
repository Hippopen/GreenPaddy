"""
W5-14: the admin mints 1,000 TestUSD to the demo buyer, so the buyer can pay on the marketplace.

Ape script, run from the repo root after scripts/deploy.py on the same network:

    ape run mint_testusd --network ethereum:local:foundry
    ape run mint_testusd --network ethereum:sepolia:node

Environment (from .env):
    BUYER_ADDRESS    required: the address that receives the TestUSD
    DEPLOYER_ALIAS   the admin's Ape account (as in scripts/deploy.py)

TestUSD is a test token with no value (contracts/TestUSD.vy); only its admin can mint.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))                     # for the greenpaddy package

from ape import project  # noqa: E402

from greenpaddy.deployments import entry, network_key, required_address, sender_account  # noqa: E402

AMOUNT = 1_000 * 10**18                           # 1,000 TestUSD (18 decimals)


def mint(usd, sender, buyer: str, amount: int = AMOUNT):
    receipt = usd.mint(buyer, amount, sender=sender)
    print(f"Minted {amount / 10**18:,.0f} TestUSD to {buyer}  tx {receipt.txn_hash}")
    return receipt


def main():
    net = network_key()
    buyer = required_address("BUYER_ADDRESS")
    usd = project.TestUSD.at(entry(net)["TestUSD"])
    sender = sender_account()
    if usd.admin() != sender.address:
        raise SystemExit("the sender is not the admin of TestUSD")
    mint(usd, sender, buyer)
    print(f"Buyer balance: {usd.balanceOf(buyer) / 10**18:,.2f} TestUSD")
