"""Dashboard UI acceptance checks with Streamlit AppTest (no live transaction)."""
import pytest
pytest.importorskip("streamlit")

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
    def run_page(self, connected, failure=False, extra_events=0):
        ctx = {'connected': connected, 'network': 'sepolia', 'w3': None, 'contracts': {},
               'net': {'chain_id': 11155111, 'start_block': 12287401,
                       'addresses': {}, 'rpc': 'https://test.invalid'}}
        snapshot = json.loads((ROOT/'results/logs/dashboard_sepolia_check.json').read_text())
        # Add a synthetic report/resubmission population to the historical four-event fixture.
        snapshot['totals']['reports_submitted'] = 2
        for index in range(extra_events):
            snapshot['events'].append(dict(snapshot['events'][0],
                block=snapshot['to_block']+index+1, log_index=0, event='ReportSubmitted',
                tx_hash=f'0x{index+100:064x}'))
        snapshot['totals']['reports_submitted'] += extra_events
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

    def test_pilot_checkbox_selects_pilot_file_and_restores_final_override(self):
        import config

        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            final, pilot, override = [directory/name for name in
                                      ('final.csv', 'week4.csv', 'override.csv')]
            header = 'report_id,flag,split,run_type,git_commit\n'
            final.write_text(header+'F1,0,test,final,499c8e6\n')
            pilot.write_text(header+'P1,1,test,pilot,week4\nP2,1,test,pilot,week4\n')
            override.write_text(header+''.join(
                f'R{i},{int(i == 0)},test,final,499c8e6\n' for i in range(4)))
            with patch('config.RISK_SCORES_PATH', final), \
                 patch('config.RISK_SCORES_PILOT_PATH', pilot), \
                 patch.dict(os.environ, {'GREENPADDY_DASHBOARD_RISK': str(override)}), \
                 patch('ui.sidebar', return_value={'connected': False}):
                app = AppTest.from_file(str(ROOT/'dapp/pages/4_Dashboard.py')).run(timeout=15)
                self.assertFalse(app.exception)
                self.assertEqual(app.metric[0].value, '25.0%')
                app.checkbox[0].check().run(timeout=15)
                self.assertFalse(app.exception)
                self.assertEqual(app.metric[0].value, '100.0%')
                self.assertTrue(any('Week 4 pilot data' in x.value for x in app.warning))
                self.assertTrue(any('week4.csv' in x.value for x in app.caption))
                app.checkbox[0].uncheck().run(timeout=15)
                self.assertEqual(app.metric[0].value, '25.0%')

    def test_real_snapshot_display(self):
        app = self.run_page(True)
        self.assertFalse(app.exception)
        values = {m.label: m.value for m in app.metric}
        self.assertEqual(values['Minted (t CO2e)'], '25')
        self.assertEqual(values['Cooperative proceeds (TestUSD)'], '163.25')
        self.assertEqual(values['Total supply (t CO2e)'], '0')
        self.assertEqual(values['On-chain reports submitted'], '2')
        recent = next(frame.value for frame in app.dataframe if 'Transaction' in frame.value.columns)
        self.assertTrue(recent['Transaction'].str.startswith('https://sepolia.etherscan.io/tx/0x').all())
        self.assertLessEqual(len(recent), 20)
        self.assertEqual(recent['Block'].tolist(), sorted(recent['Block'], reverse=True))
        self.assertTrue(any('Event totals match' in x.value for x in app.success))

    def test_rpc_failure_shows_no_partial_metrics_or_url(self):
        app = self.run_page(True, True)
        self.assertFalse(app.exception)
        self.assertFalse(app.metric)
        self.assertTrue(app.error)
        self.assertNotIn('secret.invalid', app.error[0].value)

    def test_latest_activity_is_limited_to_twenty_with_sepolia_links(self):
        app=self.run_page(True,extra_events=25)
        self.assertFalse(app.exception)
        recent=next(frame.value for frame in app.dataframe if 'Transaction' in frame.value.columns)
        self.assertEqual(len(recent),20)
        self.assertEqual(recent['Block'].tolist(), sorted(recent['Block'],reverse=True))
        self.assertEqual(recent.iloc[0]['Transaction'],'https://sepolia.etherscan.io/tx/0x'+f'{124:064x}')


if __name__ == '__main__':
    unittest.main()
