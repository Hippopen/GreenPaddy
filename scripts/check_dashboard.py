"""Read-only W5-25 acceptance check. Requires the existing chain environment and ABIs.

python scripts/check_dashboard.py --network sepolia --output results/logs/dashboard_check.json
No key, signing or transaction is needed. The RPC URL is read from the existing environment.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'dapp')]

import config
import log_window
from dashboard_data import MAX_CHUNK_SIZE, read_snapshot


def chunk_size(value):
    number = int(value)
    if not 1 <= number <= MAX_CHUNK_SIZE:
        raise argparse.ArgumentTypeError(f'--chunk-size must be between 1 and {MAX_CHUNK_SIZE}')
    return number


def main():
    from web3 import Web3
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--network',choices=['local','sepolia'],default='sepolia')
    parser.add_argument('--output',type=Path,default=ROOT/'results/logs/dashboard_check.json')
    parser.add_argument('--chunk-size',type=chunk_size,default=500)
    args=parser.parse_args()
    config.load_env()
    net=config.network_config(args.network)
    abis,error=config.load_abis()
    if error or not net['rpc']:
        print('Missing compiled ABIs or RPC setting. Run ape compile and configure the selected network.',file=sys.stderr)
        return 2
    try:
        w3=Web3(Web3.HTTPProvider(net['rpc'],request_kwargs={'timeout':15}))
        contracts={name:w3.eth.contract(address=Web3.to_checksum_address(net['addresses'][name]),abi=abis[name])
                   for name in config.CONTRACTS}
        snapshot=read_snapshot(w3,contracts,chain_id=net['chain_id'],start_block=net['start_block'],
                               chunk_size=args.chunk_size,lookback_blocks=log_window.lookback_blocks())
    except Exception:
        print('Dashboard check failed. Check RPC, chain, addresses, ABIs and log-range limits; no snapshot saved.',file=sys.stderr)
        return 2
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(snapshot,indent=2)+'\n',encoding='utf-8')
    if snapshot['history']=='partial':
        print(f"Note: {snapshot['note']} (blocks {snapshot['from_block']}-{snapshot['to_block']}).")
    print(f"Snapshot saved at block {snapshot['to_block']}; "
          f"supply_matches={snapshot['supply_matches']}, escrow_matches={snapshot['escrow_matches']}")
    # supply_matches is None for a partial (pruned) history: not checked, so escrow decides.
    return 0 if snapshot['supply_matches'] is not False and snapshot['escrow_matches'] else 1


if __name__=='__main__':
    raise SystemExit(main())
