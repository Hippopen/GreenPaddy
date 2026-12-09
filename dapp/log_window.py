"""Event-log window for RPCs that prune old logs.

PublicNode Sepolia answers eth_getLogs over old ranges with {'code': 4444, 'message': 'pruned history
unavailable'} (it keeps about the last 10,000 blocks). The DApp pages and the Dashboard reader first ask
for the full history from the deployment's start_block (Anvil and archive RPCs serve it); only when the
RPC refuses do they read the last N blocks and show NOTE on the page.

N comes from DAPP_LOG_LOOKBACK_BLOCKS (default 9000, below the ~10,000 blocks PublicNode keeps).
No web3 or Streamlit imports here, so the module is testable with plain Python.
"""
import os

ENV = "DAPP_LOG_LOOKBACK_BLOCKS"
DEFAULT_LOOKBACK = 9000


def lookback_blocks(environ=None) -> int:
    """N from DAPP_LOG_LOOKBACK_BLOCKS, or 9000 when unset; a positive whole number."""
    raw = str((os.environ if environ is None else environ).get(ENV, "")).strip()
    if not raw:
        return DEFAULT_LOOKBACK
    try:
        n = int(raw)
    except ValueError:
        n = 0
    if n <= 0:
        raise ValueError(f"{ENV} must be a positive whole number of blocks (got {raw!r})")
    return n


def is_pruned(exc: BaseException) -> bool:
    """True for the RPC's refusal of old logs (code 4444, "pruned history unavailable")."""
    text = str(exc).lower()
    return "pruned history" in text or "'code': 4444" in text or '"code": 4444' in text


def window_start(head: int, start_block: int, n: int) -> int:
    """First block of the last n blocks up to head, never before the deployment."""
    return max(int(start_block), int(head) - int(n) + 1)


def note(n: int) -> str:
    return f"showing events from the last {n} blocks; older history was pruned by the RPC"
