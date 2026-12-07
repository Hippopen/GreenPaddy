"""Dashboard UI acceptance checks with Streamlit AppTest (no live transaction)."""
import json
import os
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'dapp'))


class DashboardUITests(unittest.TestCase):
    def run_page(self, connected, failure=False):
        ctx = {'connected': connected, 'network': 'sepolia', 'w3': None, 'contracts': {},
               'net': {'chain_id': 11155111, 'start_block': 12287401,
                       'addresses': {}, 'rpc': 'https://test.invalid'}}
        snapshot = json.loads((ROOT/'results/logs/dashboard_sepolia_check.json').read_text())
        with tempfile.TemporaryDirectory() as directory, \
             patch.dict(os.environ, {'GREENPADDY_DASHBOARD_RISK': str(Path(directory)/'pending.csv')}), \
             patch('ui.sidebar', return_value=ctx), \
             patch('dashboard_data.read_snapshot', side_effect=RuntimeError('https://secret.invalid')
                   if failure else None, return_value=snapshot):
            return AppTest.from_file(str(ROOT/'dapp/pages/4_Dashboard.py')).run(timeout=15)

    def test_offline_reports_pending_without_crash(self):
        app = self.run_page(False)
        self.assertFalse(app.exception)
        self.assertTrue(any('Connect to Anvil' in x.value for x in app.info))

    def test_real_snapshot_display(self):
        app = self.run_page(True)
        self.assertFalse(app.exception)
        values = {m.label: m.value for m in app.metric}
        self.assertEqual(values['Minted (t CO2e)'], '25')
        self.assertEqual(values['Cooperative proceeds (TestUSD)'], '163.25')
        self.assertTrue(any('Event totals match' in x.value for x in app.success))

    def test_rpc_failure_shows_no_partial_metrics_or_url(self):
        app = self.run_page(True, True)
        self.assertFalse(app.exception)
        self.assertFalse(app.metric)
        self.assertTrue(app.error)
        self.assertNotIn('secret.invalid', app.error[0].value)


if __name__ == '__main__':
    unittest.main()
