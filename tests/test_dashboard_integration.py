"""Optional real-contract Dashboard check, separate from registered T3/T4.

Requires web3, vyper 0.4.3 and eth-tester[py-evm].
python -m unittest discover -s tests -p test_dashboard_integration.py -v
Uses only deterministic local test accounts, never a live wallet.
"""
import unittest
from pathlib import Path

from eth_tester import EthereumTester, PyEVMBackend
from web3 import Web3, EthereumTesterProvider
from vyper import compile_code

from dapp.dashboard_data import read_snapshot
from greenpaddy.onchain import evidence_hash, field_hash, season_code, sign_approval

ROOT = Path(__file__).resolve().parents[1]
U = 10**18


class RealContractTests(unittest.TestCase):
    def test_shared_helper_mint_partial_buy_cancel_and_retire(self):
        backend = PyEVMBackend()
        w3 = Web3(EthereumTesterProvider(EthereumTester(backend=backend)))
        admin, coop, buyer, verifier = w3.eth.accounts[:4]

        def send(fn, sender):
            receipt = w3.eth.wait_for_transaction_receipt(fn.transact({'from': sender}))
            self.assertEqual(receipt.status, 1)
            return receipt

        def deploy(name, *args):
            compiled = compile_code((ROOT/'contracts'/f'{name}.vy').read_text(),
                                    output_formats=['abi', 'bytecode'])
            factory = w3.eth.contract(**compiled)
            receipt = send(factory.constructor(*args), admin)
            return w3.eth.contract(address=receipt.contractAddress, abi=compiled['abi'])

        credit, payment = deploy('GreenPaddyCredit'), deploy('TestUSD')
        market = deploy('Marketplace', credit.address, payment.address)
        fh = field_hash('99999/1/1', salt='dashboard-public-test-only')
        ev, nonce, season = evidence_hash(b'dashboard local fixture'), bytes([9])*32, season_code(2026, 'early')
        send(credit.functions.setVerifier(verifier, True), admin)
        send(credit.functions.registerField(fh, coop, 1000), admin)  # 10 ha, cap 60 t
        send(credit.functions.submitReport(fh, season, 25*U, ev), coop)
        send(credit.functions.submitReport(fh, season, 25*U, ev), coop)  # a resubmission
        signature = sign_approval(backend.account_keys[3].to_bytes(), fh, season, 25*U, ev,
                                  nonce, w3.eth.chain_id, credit.address)
        send(credit.functions.approveAndMint(fh, season, 25*U, ev, nonce, *signature), buyer)
        send(credit.functions.approve(market.address, 25*U), coop)
        send(market.functions.list(25*U, 653*U//100), coop)
        send(payment.functions.mint(buyer, 200*U), admin)
        send(payment.functions.approve(market.address, 200*U), buyer)
        send(market.functions.buy(1, 10*U), buyer)
        w3.provider.ethereum_tester.mine_blocks(3)
        contracts = {'GreenPaddyCredit': credit, 'Marketplace': market, 'TestUSD': payment}
        first = read_snapshot(w3, contracts, chain_id=w3.eth.chain_id, start_block=0, chunk_size=5)
        self.assertEqual(first['totals']['active_listed'], 15*U)
        self.assertEqual(first['totals']['income'], 653*U//10)
        self.assertEqual(first['totals']['reports_submitted'], 2)
        self.assertEqual(first['to_block'],w3.eth.block_number-3)
        self.assertTrue(first['supply_matches'] and first['escrow_matches'])
        send(market.functions.cancel(1), coop)
        send(credit.functions.retire(10*U, 'Dashboard integration'), buyer)
        w3.provider.ethereum_tester.mine_blocks(3)
        final = read_snapshot(w3, contracts, chain_id=w3.eth.chain_id, start_block=0, chunk_size=5)
        self.assertEqual(final['totals']['active_listed'], 0)
        self.assertEqual(final['totals']['retired'], 10*U)
        self.assertEqual(final['supply_base_units'], 15*U)
        self.assertTrue(final['supply_matches'] and final['escrow_matches'])


if __name__ == '__main__':
    unittest.main()
