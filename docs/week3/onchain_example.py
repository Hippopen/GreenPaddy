"""
GreenPaddy: worked example of the on-chain design (Week 3, tasks W3-08 and W3-09).

Computes the real values behind the on-chain data table:
  fieldHash, fieldSeasonKey, evidenceHash, the verifier's signature,
and shows that the design blocks the main attacks.

DEMO ONLY: the default salt and the verifier key below are public example values.
The real salt lives in the .env file (GREENPADDY_SALT), which git ignores. Never commit it.

Field IDs must identify the physical plot independently of the cooperative
(for example cadastral map sheet + parcel number). IDs with a cooperative prefix
would let the same plot be registered twice under two different IDs.

    pip install eth-account
    python onchain_example.py
"""
import hashlib
import os
from eth_abi import encode
from eth_account import Account
from eth_account.messages import encode_defunct
from eth_utils import keccak, to_hex

REGISTRY_SALT = os.environ.get("GREENPADDY_SALT", "DEMO-SALT-NOT-REAL")  # one registry secret, from .env
CHAIN_ID = 11155111                            # Sepolia
CONTRACT = "0x00000000000000000000000000000000000C0de1"  # placeholder until deployment
VERIFIER = Account.from_key(keccak(text="greenpaddy demo verifier"))
BUYER = Account.from_key(keccak(text="greenpaddy demo buyer"))
SEASONS = {"early": 1, "mid": 2, "late": 3}


def canonical_field_id(raw):
    """One canonical form for every field ID before hashing (interfaces v0.7, section 1).

    "<commune code>/<map sheet>/<parcel>": spaces trimmed, lowercase, the 5-digit commune
    code kept as written, map sheet and parcel numbers without leading zeros.
    """
    parts = [p.strip() for p in raw.strip().lower().split("/")]
    if len(parts) != 3 or not all(p.isdigit() for p in parts) or len(parts[0]) != 5:
        raise ValueError(f"not a cadastral field ID: {raw!r}")
    commune, sheet, parcel = parts
    return f"{commune}/{int(sheet)}/{int(parcel)}"


def field_hash(field_id, salt=REGISTRY_SALT):
    """Computed off-chain by the admin. Only this hash ever goes on-chain."""
    return keccak(text=f"{salt}:{field_id}")


def season_code(year, season):
    """2026 early season -> 20261."""
    return year * 10 + SEASONS[season]


def field_season_key(fh, code):
    """Same encoding the contract uses: keccak256(abi_encode(fieldHash, season))."""
    return keccak(encode(["bytes32", "uint256"], [fh, code]))


def approval_hash(key, amount, evidence, nonce):
    """What the verifier signs. Must match the contract's abi_encode exactly (same types, same order)."""
    return keccak(encode(["bytes32", "uint256", "bytes32", "bytes32", "uint256", "address"],
                         [key, amount, evidence, nonce, CHAIN_ID, CONTRACT]))


def sign(h):
    return Account.sign_message(encode_defunct(primitive=h), VERIFIER.key)


def signer_of(h, sig):
    return Account.recover_message(encode_defunct(primitive=h), signature=sig.signature)


def short(b):
    """Same short format everywhere: 0x + 8 characters … last 4 (addresses in checksum form)."""
    x = to_hex(b) if isinstance(b, bytes) else str(b)
    return x[:10] + "…" + x[-4:]


if __name__ == "__main__":
    PLOT = canonical_field_id(" 99999/012/0457 ")   # fictional commune code; -> "99999/12/457"
    fh = field_hash(PLOT)
    code = season_code(2026, "early")
    key = field_season_key(fh, code)
    evidence = hashlib.sha256(b"water_log_C07-F12_2026-early.csv (example file contents)").digest()  # SHA-256 (interfaces v0.8)
    amount = 25 * 10**18                     # 25 credits = 25 t CO2e, 18 decimals
    nonce = keccak(text="approval-0001")

    print("0. Canonical field ID")
    print(f"   ' 99999/012/0457 ' -> {PLOT}")
    print(f"   same hash for both spellings: {field_hash(canonical_field_id('99999/12/457')) == fh}")

    print("\n1. Values in the on-chain table")
    print(f"   fieldHash       {short(fh)}")
    print(f"   season code     {code}")
    print(f"   fieldSeasonKey  {short(key)}")
    print(f"   evidenceHash    {short(evidence)}")
    print(f"   amount          {amount}  (25 credits)")
    print(f"   nonce           {short(nonce)}")
    print(f"   verifier        {short(VERIFIER.address)}")
    print(f"   buyer (demo)    {short(BUYER.address)}")

    print("\n2. Same plot registered for a second cooperative (one salt, cadastral ID)")
    print(f"   fieldHash for C07 {short(fh)}")
    print(f"   fieldHash for C09 {short(field_hash(PLOT))}")
    print(f"   same fieldHash -> second registerField reverts 'field exists': {fh == field_hash(PLOT)}")

    print("\n   Counter-example A: one salt per cooperative (must NOT do)")
    a1, a2 = field_hash(PLOT, "salt-C07"), field_hash(PLOT, "salt-C09")
    print(f"   hashes differ -> plot registered twice, fraud passes: {a1 != a2}")

    print("\n   Counter-example B: field IDs with a cooperative prefix (must NOT do)")
    b1, b2 = field_hash("C07-F12"), field_hash("C09-F03")   # same physical plot, two IDs
    print(f"   hashes differ -> plot registered twice, fraud passes: {b1 != b2}")

    print("\n3. Verifier signature")
    h = approval_hash(key, amount, evidence, nonce)
    sig = sign(h)
    print(f"   signature       {short(sig.signature)}")
    print(f"   recovered       {short(signer_of(h, sig))}")
    print(f"   valid           {signer_of(h, sig) == VERIFIER.address}")

    print("\n4. Lowered amount (25 -> 20 credits) with the same signature")
    print("   (an amount ABOVE the report would revert 'report mismatch' on-chain before the signature check)")
    h_bad = approval_hash(key, 20 * 10**18, evidence, nonce)
    print(f"   recovered       {short(signer_of(h_bad, sig))}")
    print(f"   valid           {signer_of(h_bad, sig) == VERIFIER.address}")

    print("\n5. Same approval on another chain")
    h_other = keccak(encode(["bytes32", "uint256", "bytes32", "bytes32", "uint256", "address"],
                            [key, amount, evidence, nonce, 1, CONTRACT]))
    print(f"   recovered       {short(signer_of(h_other, sig))}")
    print(f"   valid           {signer_of(h_other, sig) == VERIFIER.address}")
