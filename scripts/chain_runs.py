"""
Shared parts of the chain experiment scripts run_t1_baselines.py (T1-03, T1-04, T1-05) and
run_t4_design_limits.py (T4-08, T4-09): run metadata, the fresh-Anvil and frozen-contract checks,
snapshots, the Results Kit long-format CSV writer and the run log.

Only public demo values live here: the demo verifier key keccak("greenpaddy demo verifier") (the
same as tests/gp_helpers.py) is for Anvil only. Never put a real key or the deployment salt here.
"""
import csv
import ctypes
import os
import platform
import subprocess
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path

import yaml
from eth_abi import encode
from eth_account import Account
from eth_account.messages import encode_defunct
from eth_utils import keccak

ROOT = Path(__file__).resolve().parents[1]
FREEZE_TAG = "m2-freeze"
CONTRACTS_COMMIT = "499c8e6"            # m2-freeze: every chain result uses these contracts
CREDIT = 10**18                          # 1 credit = 1 t CO2e, 18 decimals
DEMO_SALT = "DEMO-SALT-NOT-REAL"
DEMO_VERIFIER = Account.from_key(keccak(text="greenpaddy demo verifier"))   # public demo key, Anvil only

# Results Kit long format (results/README_ResultsKit.md): one row = one observation.
COLUMNS = ["scenario_id", "hypothesis", "method", "config_id", "case", "metric", "value",
           "network", "anvil_version", "hardfork", "contracts_commit", "git_commit", "run_date",
           "machine",
           # added columns
           "run_type", "contract", "function", "input_size", "state", "tx_hash", "detail"]


def git(*args):
    try:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except Exception:
        return ""


def load_config(config_id):
    return yaml.safe_load((ROOT / "configs" / f"{config_id}.yaml").read_text(encoding="utf-8"))


def frozen_contracts():
    """'' if contracts/ and greenpaddy/ are exactly as at m2-freeze (499c8e6), else the reason."""
    tag = git("rev-parse", "--short=7", f"{FREEZE_TAG}^{{commit}}")
    if tag != CONTRACTS_COMMIT:
        return f"tag {FREEZE_TAG} is {tag or 'missing'}, expected {CONTRACTS_COMMIT}"
    changed = git("diff", "--name-only", FREEZE_TAG, "--", "contracts", "greenpaddy")
    untracked = git("ls-files", "--others", "--exclude-standard", "--", "contracts", "greenpaddy")
    if changed or untracked:
        return "differs from m2-freeze: " + " ".join((changed + "\n" + untracked).split())
    return ""


def machine_label():
    """OS, CPU, threads and RAM; no host or user name."""
    ram = ""
    try:
        if os.name == "nt":
            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MS()
            m.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            ram = f"{m.ullTotalPhys / 2**30:.1f}GB"
        else:
            ram = f"{os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 2**30:.1f}GB"
    except Exception:
        pass
    cpu = (platform.processor() or platform.machine()).replace(",", " ")
    system = f"{platform.system()} {platform.release()} {platform.version()}".strip()
    return f"{system} / {cpu} / {os.cpu_count()} threads / {ram}".strip(" /")


def run_meta(provider, network_label):
    """Metadata written on every row. git_commit is this checkout (with -dirty if tracked files
    changed); a run is "final" only from a clean checkout whose contracts equal m2-freeze."""
    commit = git("rev-parse", "--short=7", "HEAD") or "unknown"
    # Dirty: a tracked file changed, or an input (script, config, package, contract) not committed yet.
    dirty = bool(git("status", "--porcelain", "--untracked-files=no")
                 or git("status", "--porcelain", "--untracked-files=all", "--",
                        "scripts", "configs", "greenpaddy", "contracts"))
    node = provider.make_request("anvil_nodeInfo", [])
    return {
        "network": network_label,
        "anvil_version": provider.make_request("web3_clientVersion", []),
        "hardfork": node.get("hardFork", ""),
        "contracts_commit": CONTRACTS_COMMIT,
        "git_commit": commit + ("-dirty" if dirty else ""),
        "run_date": date.today().isoformat(),
        "machine": machine_label(),
        "run_type": "pilot" if dirty or frozen_contracts() else "final",
    }


def require_fresh_anvil(chain, provider):
    if provider.name != "foundry":
        raise SystemExit(f"needs Anvil (ape-foundry), not {provider.name}")
    head = chain.blocks.head.number
    if head != 0:
        raise SystemExit(f"not a fresh Anvil: head block is {head}. Stop the Anvil running on "
                         "port 8545 (or let Ape start a new one) and run again.")


@contextmanager
def isolated(chain):
    """chain.snapshot() before the block, chain.restore() after it, even on an error.
    (Ape's chain.isolate() drops exceptions raised inside it; this does not.)"""
    snap = chain.snapshot()
    try:
        yield
    finally:
        chain.restore(snap)


def attempt(method, *args, sender):
    """Send a transaction. Returns (receipt, None), or (receipt or None, revert message) if the
    contract rejects it: on Anvil Ape sends without a gas estimate, so a rejected transaction is
    usually mined as a revert and has a receipt. Any other error stops the run."""
    from ape.api import ReceiptAPI
    from ape.exceptions import ContractLogicError
    try:
        return method(*args, sender=sender), None
    except ContractLogicError as e:
        rec = e.txn if isinstance(e.txn, ReceiptAPI) else None
        return rec, str(e.revert_message or e)


def tx_hash(receipt):
    """0x-prefixed hex hash of an Ape receipt."""
    h = receipt.txn_hash
    h = h if isinstance(h, str) else bytes(h).hex()
    return h if h.startswith("0x") else "0x" + h


def sign_baseline_mint(key, to, amount):
    """BaselineMint's message: EIP-191 over keccak256(abi_encode(to, amount)) (tests/test_baselines.py)."""
    h = keccak(encode(["address", "uint256"], [to, amount]))
    sig = Account.sign_message(encode_defunct(primitive=h), key)
    return sig.v, sig.r.to_bytes(32, "big"), sig.s.to_bytes(32, "big")


class Rows:
    """Collects long-format rows for one raw file."""

    def __init__(self, meta, scenario_id, hypothesis, config_id):
        self.meta, self.sid, self.hyp, self.cid = meta, scenario_id, hypothesis, config_id
        self.rows = []

    def add(self, method, case, metric, value, **extra):
        row = {c: "" for c in COLUMNS}
        row.update(self.meta)
        row.update(scenario_id=self.sid, hypothesis=self.hyp, method=method, config_id=self.cid,
                   case=case, metric=metric, value=value)
        for k, v in extra.items():
            if k not in row:
                raise KeyError(f"unknown column {k}")
            row[k] = v
        self.rows.append(row)


def write_rows(path, rows, append=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if append and path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            header = next(csv.reader(f))
        if header != COLUMNS:
            raise SystemExit(f"{path}: columns differ from this script's; not appending")
        mode = "a"
    else:
        mode = "w"
    with open(path, mode, newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        if mode == "w":
            w.writeheader()
        w.writerows(rows)
    print(f"{'appended' if mode == 'a' else 'wrote'} {len(rows)} rows to {path}")


class RunLog:
    """Prints and writes the same lines to results/logs/<name>.log."""

    def __init__(self, path, append=False):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(self.path, "a" if append else "w", encoding="utf-8")

    def __call__(self, *parts):
        line = " ".join(str(p) for p in parts)
        print(line, flush=True)
        self.f.write(line + "\n")
        self.f.flush()

    def stamp(self, text):
        self(f"[{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}] {text}")

    def close(self):
        self.f.close()
