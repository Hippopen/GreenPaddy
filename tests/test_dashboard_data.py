"""Dashboard accounting tests; independent of Ape and chain state.

Run without the project's Ape fixtures: python -m unittest discover -s tests -p test_dashboard_data.py
"""
import tempfile
import unittest
from unittest.mock import patch
from decimal import localcontext
from pathlib import Path
from types import SimpleNamespace

from dapp.dashboard_data import EVENTS, _read_log_range, aggregate_events, read_snapshot, risk_summary, units

U = 10**18


def log(name, n, **args):
    return {"event": name, "blockNumber": n, "transactionIndex": 0, "logIndex": 0,
            "transactionHash": f"0x{n:064x}", "args": args}


def flow():
    events = {name: [] for name in EVENTS}
    events["ReportSubmitted"] = [log("ReportSubmitted", 1, amount=25*U)]
    events["CreditsMinted"] = [log("CreditsMinted", 1, amount=25*U)]
    events["CreditsMinted"][0]["logIndex"] = 1
    events["Listed"] = [log("Listed", 2, listingId=1, seller="0xCoop", amount=25*U, price=653*U//100)]
    events["Sold"] = [log("Sold", 3, listingId=1, amount=25*U, paid=16325*U//100)]
    events["CreditRetired"] = [log("CreditRetired", 4, amount=25*U)]
    return events


class AccountingTests(unittest.TestCase):
    def test_committed_demo_amounts_and_exact_income(self):
        t = aggregate_events(flow())["totals"]
        self.assertEqual(t, dict(minted=25*U, listed=25*U, sold=25*U, retired=25*U,
                                 income=16325*U//100, active_listed=0, reports_submitted=1))
        self.assertEqual(str(units(t["income"])), "163.25")

    def test_partial_sale_cancel_and_relisting(self):
        e = flow()
        e["Sold"] = [log("Sold", 3, listingId=1, amount=10*U, paid=65*U+3)]
        e["CreditRetired"] = []
        e["Cancelled"] = [log("Cancelled", 4, listingId=1)]
        e["Listed"].append(log("Listed", 5, listingId=2, seller="0xCoop", amount=15*U, price=7*U))
        s = aggregate_events(e)
        self.assertEqual(s["totals"]["listed"], 40*U)
        self.assertEqual(s["totals"]["active_listed"], 15*U)
        self.assertEqual(s["income_by_seller"]["0xcoop"], 65*U+3)

    def test_duplicate_rpc_logs_count_once(self):
        e = flow(); e["Sold"] *= 2
        self.assertEqual(aggregate_events(e)["totals"]["sold"], 25*U)

    def test_conflicting_duplicate_logs_fail(self):
        e = flow(); other = dict(e["Sold"][0]); other["args"] = {"amount": 1}
        e["Sold"].append(other)
        with self.assertRaises(ValueError): aggregate_events(e)

    def test_missing_history_fails(self):
        e = flow(); e["Listed"] = []
        with self.assertRaises(ValueError): aggregate_events(e)

    def test_removed_log_fails(self):
        e = flow(); e["Sold"][0]["removed"] = True
        with self.assertRaises(ValueError): aggregate_events(e)

    def test_empty_successful_scan_has_real_zeroes(self):
        self.assertTrue(all(v == 0 for v in aggregate_events({n: [] for n in EVENTS})["totals"].values()))

    def test_missing_event_group_and_oversell_fail(self):
        with self.assertRaises(ValueError): aggregate_events({})
        e = flow(); e["Sold"][0]["args"]["amount"] = 26*U
        with self.assertRaises(ValueError): aggregate_events(e)

    def test_large_uint_keeps_precision(self):
        amount = 2**200+17
        e = {n: [] for n in EVENTS}; e["CreditsMinted"] = [log("CreditsMinted", 1, amount=amount)]
        self.assertEqual(aggregate_events(e)["totals"]["minted"], amount)
        with localcontext() as context:
            context.prec = 100
            self.assertEqual(int(units(amount) * U), amount)

    def test_resubmissions_count_as_events_and_rpc_duplicates_do_not(self):
        e = flow()
        second = log('ReportSubmitted', 2, amount=24*U)
        second['logIndex'] = 1
        e['ReportSubmitted'] += [second, second]
        self.assertEqual(aggregate_events(e)['totals']['reports_submitted'], 2)


class RiskTests(unittest.TestCase):
    def risk(self, text, split=None):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"risk.csv"; path.write_text(text)
            return risk_summary(path, split)

    def test_uses_exported_flag_and_selected_population(self):
        text="report_id,flag,split,risk_score\nR1,0,train,0.99\nR2,1,test,0.1\nR3,0,test,0.9\n"
        self.assertEqual(self.risk(text)["share"], 1/3)
        self.assertEqual(self.risk(text, "test")["share"], 0.5)
        self.assertEqual(self.risk(text)["run_type"], "not embedded")

    def test_no_rows_is_unavailable_not_zero(self):
        self.assertIsNone(self.risk("report_id,flag,split\n", "test")["share"])

    def test_invalid_and_duplicate_reports_fail(self):
        for text in ["report_id,flag\nR1,maybe\n", "report_id,flag\nR1,1\nR1,0\n",
                     "risk_score\n0.5\n", "report_id,flag\n,0\n"]:
            with self.subTest(text=text), self.assertRaises(ValueError): self.risk(text)


class SnapshotTests(unittest.TestCase):
    def setup_snapshot(self, *, failing=False, changed=False, chain_id=11155111):
        events=flow(); requests=[]
        class Call:
            def __init__(self,value): self.value=value
            def call(self, **kwargs): return self.value
        class Functions:
            def decimals(self): return Call(18)
            def credit(self): return Call("credit")
            def payment(self): return Call("payment")
            def totalSupply(self): return Call(0)
            def balanceOf(self,_): return Call(0)
        class Event:
            def __init__(self,name): self.name=name
            def get_logs(self,**kwargs):
                requests.append((self.name,kwargs))
                if failing: raise RuntimeError("https://secret-rpc.example/key")
                return [e for e in events[self.name]
                        if kwargs['from_block'] <= e['blockNumber'] <= kwargs['to_block']]
        class Eth:
            block_number=7  # safe scan end is 4
            def __init__(self): self.chain_id=chain_id; self.calls=0
            def get_block(self,n):
                self.calls+=1
                return dict(hash=b'new' if changed and self.calls>1 else b'old',timestamp=123)
        contracts={k:SimpleNamespace(address={"GreenPaddyCredit":"credit","Marketplace":"market","TestUSD":"payment"}[k],
                    abi=[{"type":"event","name":n} for n in EVENTS], functions=Functions(),
                    events=SimpleNamespace(**{n:(lambda name=n: Event(name)) for n in EVENTS}))
                   for k in set(EVENTS.values()) | {"TestUSD"}}
        return SimpleNamespace(eth=Eth()),contracts,requests

    def test_chunk_boundaries_and_snapshot_reconciliation(self):
        w,c,requests=self.setup_snapshot()
        result=read_snapshot(w,c,chain_id=11155111,start_block=1,chunk_size=2)
        self.assertTrue(result["supply_matches"] and result["escrow_matches"])
        self.assertEqual(result['to_block'], w.eth.block_number-3)
        self.assertEqual(result['head_lag_blocks'], 3)
        self.assertEqual(result['totals']['reports_submitted'], 1)
        self.assertEqual(len(requests),12)
        self.assertEqual(requests[0][1],dict(from_block=1,to_block=2))
        self.assertEqual(requests[1][1],dict(from_block=3,to_block=4))

    def test_rpc_error_never_returns_partial_zeroes_or_url(self):
        w,c,_=self.setup_snapshot(failing=True)
        with self.assertRaises(RuntimeError) as error:
            read_snapshot(w,c,chain_id=11155111,start_block=1)
        self.assertNotIn("secret-rpc",str(error.exception))

    def test_wrong_chain_and_reorganisation_fail(self):
        for kwargs in [dict(chain_id=1),dict(changed=True)]:
            w,c,_=self.setup_snapshot(**kwargs)
            with self.assertRaises(ValueError): read_snapshot(w,c,chain_id=11155111,start_block=1)

    def test_explicit_block_cannot_bypass_three_block_lag(self):
        w,c,requests=self.setup_snapshot()
        result=read_snapshot(w,c,chain_id=11155111,start_block=1,to_block=999,chunk_size=2000)
        self.assertEqual(result['to_block'],4)
        self.assertTrue(all(args['to_block'] <= 4 for _,args in requests))

    def test_rejects_oversized_chunks_and_unconfirmed_deployment(self):
        for size in [0,2001,True]:
            w,c,requests=self.setup_snapshot()
            with self.assertRaises(ValueError):
                read_snapshot(w,c,chain_id=11155111,start_block=1,chunk_size=size)
            self.assertFalse(requests)
        w,c,requests=self.setup_snapshot()
        with self.assertRaises(ValueError):
            read_snapshot(w,c,chain_id=11155111,start_block=5)
        self.assertFalse(requests)


class LaggingRPCTests(unittest.TestCase):
    def test_retry_waits_five_seconds_then_recovers(self):
        calls=[]
        class Event:
            def get_logs(self,**bounds):
                calls.append(bounds)
                if len(calls)==1:
                    raise ValueError({'message':'block range extends beyond current head'})
                return [log('ReportSubmitted',2,amount=U)]
        with patch('dapp.dashboard_data.time.sleep') as sleep:
            result=_read_log_range(Event(),'ReportSubmitted',1,4)
        sleep.assert_called_once_with(5)
        self.assertEqual(calls,[dict(from_block=1,to_block=4)]*2)
        self.assertEqual(len(result),1)

    def test_second_head_error_bisects_without_holes_or_overlap(self):
        calls=[]
        class Event:
            def get_logs(self,**b):
                first,last=b['from_block'],b['to_block'];calls.append((first,last))
                if (first,last)==(1,4):
                    raise RuntimeError('block range extends beyond current head')
                return [log('ReportSubmitted',n,amount=U) for n in range(first,last+1)]
        with patch('dapp.dashboard_data.time.sleep') as sleep:
            result=_read_log_range(Event(),'ReportSubmitted',1,4)
        sleep.assert_called_once_with(5)
        self.assertEqual(calls,[(1,4),(1,4),(1,2),(3,4)])
        self.assertEqual([r['blockNumber'] for r in result],[1,2,3,4])

    def test_unavailable_single_block_stops_and_redacts_provider_url(self):
        class Event:
            def get_logs(self,**bounds):
                raise RuntimeError('block range extends beyond current head https://secret.example/key')
        with patch('dapp.dashboard_data.time.sleep') as sleep, self.assertRaises(RuntimeError) as error:
            _read_log_range(Event(),'ReportSubmitted',4,4)
        sleep.assert_called_once_with(5)
        self.assertNotIn('secret.example',str(error.exception))

    def test_other_rpc_errors_fail_without_retry(self):
        class Event:
            def get_logs(self,**bounds): raise RuntimeError('https://secret.example/key: timeout')
        with patch('dapp.dashboard_data.time.sleep') as sleep, self.assertRaises(RuntimeError) as error:
            _read_log_range(Event(),'Sold',1,4)
        sleep.assert_not_called()
        self.assertNotIn('secret.example',str(error.exception))


class CLITests(unittest.TestCase):
    def test_chunk_size_cli_limit(self):
        import argparse
        from scripts.check_dashboard import chunk_size
        self.assertEqual(chunk_size('2000'),2000)
        for value in ['0','2001']:
            with self.assertRaises(argparse.ArgumentTypeError): chunk_size(value)


if __name__ == "__main__":
    unittest.main()
