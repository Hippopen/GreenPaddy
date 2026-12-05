"""
GreenPaddy: shared off-chain helpers (field hashes, field-season keys, verifier approvals).

One copy for the tests, the deploy and register scripts and the DApp, so every part hashes and
signs exactly like the contract (docs/interfaces.md v0.8; reference: docs/week3/onchain_example.py).

The registry salt is read from the environment (GREENPADDY_SALT, set in .env, which git ignores).
Never commit it, and never put a private key in code: pass keys in from the environment.
"""
import hashlib
import os

from eth_abi import encode
from eth_account import Account
from eth_account.messages import encode_defunct
from eth_utils import keccak

SEASONS = {"early": 1, "mid": 2, "late": 3}


def canonical_field_id(raw: str) -> str:
    """One canonical form per plot: '<5-digit commune>/<map sheet>/<parcel>', no leading zeros.

    ' 99999/012/0457 ' -> '99999/12/457'. Raises ValueError for anything else.
    """
    parts = [p.strip() for p in raw.strip().lower().split("/")]
    if len(parts) != 3 or not all(p.isdigit() for p in parts) or len(parts[0]) != 5:
        raise ValueError(f"not a cadastral field ID: {raw!r}")
    commune, sheet, parcel = parts
    return f"{commune}/{int(sheet)}/{int(parcel)}"


def registry_salt() -> str:
    salt = os.environ.get("GREENPADDY_SALT")
    if not salt:
        raise RuntimeError("GREENPADDY_SALT is not set (put it in .env; never commit it)")
    return salt


def field_hash(field_id: str, salt: str | None = None) -> bytes:
    """keccak256('<salt>:<canonical field ID>'). Only this hash goes on-chain."""
    salt = registry_salt() if salt is None else salt
    return keccak(text=f"{salt}:{canonical_field_id(field_id)}")


def season_code(year: int, season: str) -> int:
    """2026 early season -> 20261."""
    return year * 10 + SEASONS[season]


def field_season_key(fh: bytes, season: int) -> bytes:
    """Same as the contract: keccak256(abi_encode(fieldHash, season))."""
    return keccak(encode(["bytes32", "uint256"], [fh, season]))


def evidence_hash(data: bytes) -> bytes:
    """SHA-256 of the evidence file's bytes (32 bytes), passed to the contract as bytes32."""
    return hashlib.sha256(data).digest()


def approval_hash(key: bytes, amount: int, evidence: bytes, nonce: bytes, chain_id: int, contract: str) -> bytes:
    """What the verifier signs. Same types and order as the contract's abi_encode."""
    return keccak(encode(
        ["bytes32", "uint256", "bytes32", "bytes32", "uint256", "address"],
        [key, amount, evidence, nonce, chain_id, contract],
    ))


def sign_approval(private_key, fh: bytes, season: int, amount: int, evidence: bytes, nonce: bytes,
                  chain_id: int, contract: str) -> tuple[int, bytes, bytes]:
    """EIP-191 signature over approval_hash(); returns (v, r, s) ready for approveAndMint."""
    h = approval_hash(field_season_key(fh, season), amount, evidence, nonce, chain_id, contract)
    sig = Account.sign_message(encode_defunct(primitive=h), private_key)
    return sig.v, sig.r.to_bytes(32, "big"), sig.s.to_bytes(32, "big")
