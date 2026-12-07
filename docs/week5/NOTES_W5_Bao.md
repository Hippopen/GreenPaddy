# Week 5 notes (Bảo, Role 2) — branch `bao/week5` (on top of PR #11, `w5/credit-contract`)

Status on Sat 05/12/2026. All runs below are **pilots** (before `m2-freeze`, and on Ape's EthTester
provider because Anvil is not installed in WSL yet). None of these numbers goes into the paper.

| Task | Status | Where |
|---|---|---|
| W5-07 Ape setup | `ape-config.yaml` came with PR #11 (Đạt); `requirements-chain.txt` unchanged. Anvil version still to record (`bash scripts/record_versions.sh` after `foundryup`) | — |
| W5-07 Marketplace + TestUSD | Done: both compile; list → buy works (T3-11 to T3-14, T3-22) | `contracts/Marketplace.vy`, `contracts/TestUSD.vy` |
| W5-13 T3 (M1) | 22/22 pass on EthTester (pilot). Registered run on Anvil after `m2-freeze` | `tests/test_T3_functional.py`, `tests/conftest.py` |
| W5-22 T4 | Core T4-01…05, 11…13 and T4-07, T4-10 pass; 5 property tests ran 200/200 examples (+ T4-05 chain IDs). T4-06 skipped: needs Anvil | `tests/test_T4_security.py`, `contracts/mocks/` |
| W5-27 T5 gas | Script ready (so it is in the frozen commit); pilot on EthTester ran all 7 scenarios | `scripts/measure_gas.py` |
| W5-28 T5-L | Not started (needs Sepolia deployment + funded wallet) | — |

## How to run (environment 2, WSL `~/gp-chain`, repo root)

```
bash scripts/run_chain_tests.sh                 # T3 + T4 on Anvil -> results/raw/T3_T4_tests.xml
python scripts/measure_gas.py                   # T5-01..07 on Anvil -> results/raw/T5-0x_gas.csv
```

Both write `git_commit`, `run_type` (final only from a clean `m2-freeze` checkout on Anvil),
`run_date` and the network into their output. Add `ethereum:local:test` / `--network
ethereum:local:test` for an EthTester pilot.

## Things found on the way

- **Ape's `chain.isolate()` swallows exceptions** (eth-ape 0.8.55: `except Exception: pass` around
  the block). An assertion or revert inside it never fails a test. The property tests and the gas
  script use `tests/gp_helpers.isolated()` (snapshot/restore) instead. Anyone writing Hypothesis
  tests (T1-03/T1-04) must not use `chain.isolate()`.
- `receipt.return_value` is empty on EthTester (no tracing); T3-11 checks the listing ID with a
  simulated call (`market.list.call`) and the `Listed` event.

## For DEVIATIONS.md once the kit is in

- 05/12, T3/T4/T5 pilots: registered on Anvil; pilots ran on Ape's EthTester provider (chain 1337)
  because Anvil was not installed. Registered runs stay on Anvil. No effect on conclusions.
- T4-02 property: registered "5 impersonated random addresses"; the callers are the 10 Ape test
  accounts (admin, coop A, coop B, buyer and 6 accounts with no role), because impersonation is not
  available on every provider. The role table checked is the same.
- T4-06 runs only on Anvil (pending-pool ordering by tip); skipped on EthTester.
- T5-L: windows moved to Mon 07/12 20:00–22:00 and Tue 08/12 08:00–10:00 (Week 4: Saturday evening
  and Tuesday morning); reduced plan 4 functions × 10 tx × 2 windows.

## Interface notes for Lộc (DApp)

- Marketplace events index `listingId` and `seller`/`buyer` (interfaces does not say; filtering by
  listing or account is cheaper). `credit()` and `payment()` are public getters.
- TestUSD: name "GreenPaddy Test USD", symbol "TUSD", 18 decimals.
- ABIs: `.build/` after `ape compile` (git-ignored), or `project.Marketplace.contract_type.abi`.

## Review of PR #11 (Đạt) — approve

Contract matches interfaces v0.8 (check order and messages of `submitReport`, `approveAndMint`,
`registerField`), the v0.9 additions are in the changelog, and 14/14 tests pass here on EthTester.
Non-blocking notes:

1. v0.9 changes the interface after the freeze (Fri 04/12): post the changelog line in the group.
2. `submitReport` accepts `evidenceHash = 0x00…00`; harmless (it would be blocked as "evidence
   used" after one mint) but could be rejected. Not in v0.8, so optional.
3. `test_mint_gas_pilot` / `test_report_gas_pilot` are pilots with assertions; they are not part of
   the registered T3/T4 JUnit file (`scripts/run_chain_tests.sh` only runs the T3/T4 files).
4. For T1-03/T1-04 with Hypothesis: do not use `chain.isolate()` (see above).
