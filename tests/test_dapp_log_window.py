"""DApp log window for RPCs that prune old logs (09/12/2026: PublicNode Sepolia, code 4444).

Plain unittest, no Ape fixtures and no Streamlit: dapp/log_window.py and the Dashboard reader
(dapp/dashboard_data.read_snapshot). The pages themselves: tests/test_dapp_pruned_flow_ui.py.
"""
import unittest
from types import SimpleNamespace

from dapp import log_window
from dapp.dashboard_data import EVENTS, PrunedHistoryError, read_snapshot

U = 10**18
PRUNED = "{'code': 4444, 'message': 'pruned history unavailable'}"


class SettingTests(unittest.TestCase):
    def test_lookback_default_override_and_invalid(self):
        self.assertEqual(log_window.lookback_blocks({}), 9000)
        self.assertEqual(log_window.lookback_blocks({"DAPP_LOG_LOOKBACK_BLOCKS": " 5000 "}), 5000)
        for bad in ("0", "-3", "abc", "1.5"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                log_window.lookback_blocks({"DAPP_LOG_LOOKBACK_BLOCKS": bad})

    def test_pruned_error_detection_and_note(self):
        self.assertTrue(log_window.is_pruned(ValueError(PRUNED)))
        self.assertTrue(log_window.is_pruned(RuntimeError("pruned history unavailable")))
        self.assertFalse(log_window.is_pruned(ValueError("block range extends beyond current head")))
        self.assertFalse(log_window.is_pruned(ValueError("query returned more than 10000 results")))
        self.assertEqual(log_window.note(9000),
                         "showing events from the last 9000 blocks; older history was pruned by the RPC")
        self.assertEqual(log_window.window_start(100, 0, 9000), 0)          # never before deployment
        self.assertEqual(log_window.window_start(20000, 5, 9000), 11001)    # last 9000 blocks incl. head


def log(name, n, **args):
    return {"event": name, "blockNumber": n, "transactionIndex": 0, "logIndex": 0,
            "transactionHash": f"0x{n:064x}", "args": args}


def fake_chain(prune_before=None, head=23):
    """Deployment at block 1; listing 1 (10 t by 0xCoop) made at block 2, before the window;
    5 t of it sold and 5 t retired inside the window. Logs before prune_before raise code 4444."""
    events = {name: [] for name in EVENTS}
    events["ReportSubmitted"] = [log("ReportSubmitted", 2, amount=10*U)]
    events["CreditsMinted"] = [log("CreditsMinted", 2, amount=10*U)]
    events["CreditsMinted"][0]["logIndex"] = 1                       # same tx as the report
    events["Listed"] = [log("Listed", 3, listingId=1, seller="0xCoop", amount=10*U, price=2*U)]
    events["Sold"] = [log("Sold", 15, listingId=1, amount=5*U, paid=10*U)]
    events["CreditRetired"] = [log("CreditRetired", 16, amount=5*U)]
    requests = []

    class Call:
        def __init__(self, value): self.value = value
        def call(self, **kwargs): return self.value

    class Functions:
        def decimals(self): return Call(18)
        def credit(self): return Call("credit")
        def payment(self): return Call("payment")
        def totalSupply(self): return Call(5*U)
        def balanceOf(self, who): return Call(5*U if who == "market" else 0)
        def nextListingId(self): return Call(2)
        def listings(self, i): return Call(("0xCoop", 5*U, 2*U))

    class Event:
        def __init__(self, name): self.name = name
        def get_logs(self, **kw):
            requests.append((self.name, kw))
            if prune_before is not None and kw["from_block"] < prune_before:
                raise ValueError(PRUNED + " https://secret-rpc.example/KEY")
            return [e for e in events[self.name] if kw["from_block"] <= e["blockNumber"] <= kw["to_block"]]

    class Eth:
        block_number = head
        chain_id = 11155111
        def get_block(self, n): return dict(hash=b"h", timestamp=1)

    contracts = {k: SimpleNamespace(address={"GreenPaddyCredit": "credit", "Marketplace": "market",
                                             "TestUSD": "payment"}[k],
                                    abi=[{"type": "event", "name": n} for n in EVENTS], functions=Functions(),
                                    events=SimpleNamespace(**{n: (lambda name=n: Event(name)) for n in EVENTS}))
                 for k in set(EVENTS.values()) | {"TestUSD"}}
    return SimpleNamespace(eth=Eth()), contracts, requests


class ReaderTests(unittest.TestCase):
    def test_full_history_where_the_rpc_serves_it(self):
        w3, c, requests = fake_chain()
        s = read_snapshot(w3, c, chain_id=11155111, start_block=1, chunk_size=2000, lookback_blocks=10)
        self.assertEqual((s["history"], s["note"], s["from_block"]), ("full", "", 1))
        self.assertTrue(s["supply_matches"] and s["escrow_matches"])
        self.assertTrue(all(kw["from_block"] == 1 for _, kw in requests))

    def test_pruned_rpc_reads_the_last_n_blocks_with_the_note(self):
        w3, c, requests = fake_chain(prune_before=10)
        s = read_snapshot(w3, c, chain_id=11155111, start_block=1, chunk_size=2000, lookback_blocks=10)
        self.assertEqual(s["history"], "partial")
        self.assertEqual(s["note"], "showing events from the last 10 blocks; older history was pruned by the RPC")
        self.assertEqual((s["from_block"], s["to_block"]), (14, 20))      # head 23 - 10 + 1; head - 3
        t = s["totals"]
        self.assertEqual((t["minted"], t["listed"], t["sold"], t["retired"], t["income"]),
                         (0, 0, 5*U, 5*U, 10*U))                          # window totals only
        self.assertEqual(t["active_listed"], 5*U)                         # from the listings() view
        self.assertEqual(s["listings"][1]["seller"], "0xCoop")            # listing made before the window
        self.assertIsNone(s["supply_matches"])                            # not checkable from a window
        self.assertTrue(s["escrow_matches"])
        self.assertNotIn("KEY", repr(s))

    def test_pruned_rpc_without_lookback_still_fails_and_hides_the_url(self):
        w3, c, _ = fake_chain(prune_before=10)
        with self.assertRaises(PrunedHistoryError) as error:
            read_snapshot(w3, c, chain_id=11155111, start_block=1, chunk_size=2000)
        self.assertNotIn("secret-rpc", str(error.exception))


if __name__ == "__main__":
    unittest.main()
