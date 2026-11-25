#!/usr/bin/env python3
"""W4-04: test-only Sepolia funding wallet.

    python scripts/funding_wallet.py new       # create a key, store it in .env, print the address
    python scripts/funding_wallet.py balance   # print the Sepolia balance of that address

The key goes into .env as DEPLOYER_PRIVATE_KEY (git ignores .env). The funding wallet
is also the deployer, so faucet ETH does not need to be moved before deployment.
Never import a personal wallet here, and never paste the key anywhere else.
Run in the chain environment (requirements-chain.txt): needs eth-account.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

from eth_account import Account

ENV = os.path.join(os.path.dirname(__file__), "..", ".env")
KEY = "DEPLOYER_PRIVATE_KEY"
DEFAULT_RPC = "https://ethereum-sepolia-rpc.publicnode.com"


def read_env():
    values = {}
    if os.path.exists(ENV):
        for line in open(ENV, encoding="utf8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.rstrip("\n").split("=", 1)
                values[k.strip()] = v.strip()
    return values


def new():
    env = read_env()
    if env.get(KEY):
        print(f"{KEY} is already set in .env; not overwriting it.")
        print("address:", Account.from_key(env[KEY]).address)
        return
    acct = Account.create()
    lines = open(ENV, encoding="utf8").read().splitlines() if os.path.exists(ENV) else []
    lines = [l for l in lines if not l.startswith(KEY + "=")] + [f"{KEY}={acct.key.hex()}"]
    with open(ENV, "w", encoding="utf8") as f:
        f.write("\n".join(lines) + "\n")
    print("Created a test-only wallet; key saved to .env (not printed).")
    print("address:", acct.address)


def balance():
    env = read_env()
    if not env.get(KEY):
        sys.exit(f"{KEY} not set in .env; run: python scripts/funding_wallet.py new")
    addr = Account.from_key(env[KEY]).address
    rpc = env.get("SEPOLIA_RPC_URL") or DEFAULT_RPC
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance",
                       "params": [addr, "latest"]}).encode()
    req = urllib.request.Request(rpc, body, {"Content-Type": "application/json",
                                             "User-Agent": "funding-wallet-script"})
    wei = int(json.load(urllib.request.urlopen(req, timeout=20))["result"], 16)
    now = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")
    print(f"{now}  {addr}  {wei / 1e18:.4f} SepoliaETH")


if __name__ == "__main__":
    {"new": new, "balance": balance}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
