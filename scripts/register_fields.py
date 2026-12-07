"""
W5-14: register the demo fields of configs/demo_fields.yaml on GreenPaddyCredit.

Ape script, run from the repo root after scripts/deploy.py on the same network:

    ape run register_fields --network ethereum:local:foundry
    ape run register_fields --network ethereum:sepolia:node

Environment (from .env):
    GREENPADDY_SALT      required: the registry salt; fieldHash = keccak256("<salt>:<canonical ID>")
    COOPERATIVE_ADDRESS  required: the cooperative that owns the demo fields
    DEPLOYER_ALIAS       the admin's Ape account (as in scripts/deploy.py)

Only hashes are printed (fieldHash and transaction hash), never the salt or a field ID.
A field that is already registered is skipped, so the script can be run again safely.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))                     # for the greenpaddy package

import yaml  # noqa: E402
from ape import project  # noqa: E402

from greenpaddy.deployments import entry, network_key, required_address, sender_account  # noqa: E402
from greenpaddy.onchain import canonical_field_id, field_hash, registry_salt  # noqa: E402

FIELDS_PATH = ROOT / "configs" / "demo_fields.yaml"
ZERO = "0x0000000000000000000000000000000000000000"


def read_fields(path: Path = FIELDS_PATH) -> list[tuple[str, int]]:
    """(canonical ID, area in 0.01 ha) per demo field; stops on anything that is not a demo plot."""
    with open(path, encoding="utf-8") as f:
        rows = (yaml.safe_load(f) or {}).get("fields") or []
    out = []
    for row in rows:
        fid, area = str(row["id"]), row["area"]
        try:
            canonical = canonical_field_id(fid)
        except ValueError:
            canonical = None
        if canonical != fid:
            raise SystemExit(f"{path.name}: field {len(out) + 1} is not in canonical form")
        if not fid.startswith("99999/"):
            raise SystemExit(f"{path.name}: field {len(out) + 1} is not in the fictional commune 99999")
        if not isinstance(area, int) or area <= 0:
            raise SystemExit(f"{path.name}: field {len(out) + 1} needs a positive whole area in 0.01 ha")
        out.append((fid, area))
    if not out:
        raise SystemExit(f"{path.name} lists no fields")
    return out


def register(credit, sender, cooperative: str, fields, salt: str | None = None) -> list[bytes]:
    """registerField for each field not yet registered; returns every field's hash."""
    hashes = []
    for fid, area in fields:
        fh = field_hash(fid, salt)                # salt None -> GREENPADDY_SALT
        hashes.append(fh)
        owner = credit.fieldCooperative(fh)
        if owner != ZERO:
            note = "" if owner == cooperative else " (to a different cooperative)"
            print(f"fieldHash 0x{fh.hex()}  already registered{note}")
            continue
        receipt = credit.registerField(fh, cooperative, area, sender=sender)
        print(f"fieldHash 0x{fh.hex()}  tx {receipt.txn_hash}")
    return hashes


def main():
    net = network_key()
    try:
        salt = registry_salt()
    except RuntimeError as e:                     # GREENPADDY_SALT missing; the message has no salt
        raise SystemExit(str(e))
    cooperative = required_address("COOPERATIVE_ADDRESS")
    fields = read_fields()
    credit = project.GreenPaddyCredit.at(entry(net)["GreenPaddyCredit"])
    sender = sender_account()
    if credit.admin() != sender.address:
        raise SystemExit("the sender is not the admin of GreenPaddyCredit")
    print(f"Registering {len(fields)} demo fields on {net}")
    register(credit, sender, cooperative, fields, salt)
