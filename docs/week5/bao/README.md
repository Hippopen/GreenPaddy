# Bao: Results sections for Lab 5 (T3/T4, gas, latency)

Paste into Overleaf, Section 5 (Results), in this order:

| File | Subsection | Label | Words |
|---|---|---|---|
| `results_gas_latency.tex` (first part) | Gas Cost (T5) | `sec:res-gas` | ~540 |
| `results_gas_latency.tex` (second part) | Latency on Sepolia (T5-L) | `sec:res-latency` | ~200, placeholders |
| `results_tests.tex` | Functional and Security Tests (T3, T4) | `sec:res-sec` | ~615 |

Dat's `docs/week5/dat/results_chain.tex` (`sec:res-chain`, `sec:res-limits`) should come before these:
the gas text refers to `sec:res-chain` for Glamsterdam, and the T3/T4 text to `sec:res-limits` for T4-08/T4-09.

## Files Overleaf needs

- `tables/Tab_T5_gas_main.tex` (R25). It already has its own `table` environment: `\input` it as it is, without wrapping it.
- `figures/Fig_T5_gas.pdf` (R23), full width.
- After W1: `tables/Tab_T5-L_latency.tex`. Uncomment its `\input` line in `results_gas_latency.tex`.

## Every number and its source

| Claim | Value | Source |
|---|---|---|
| T3/T4 | 44/44 passed, 0 skipped; 200 examples in each of 6 property tests | `results/raw/T3_T4_tests.xml` (R6) |
| T3 rejected calls | 29: 28 with a full state snapshot, plus `payment failed` | `tests/test_T3_functional.py` |
| T4-06 | attacker 152,513 gas; honest transaction 28,985 gas, reverted | `results/logs/T3_T4_tests_final_499c8e6.log` |
| H3a | 41/41 within ±50 %, from −14.0 % (first listing) to +4.2 % (full fill, repeat buyer) | `results/raw/T5_gas.csv`, network `anvil` |
| H3c | 118,291.4 / 118,295.0 / 118,293.8 gas after 1 / 10 / 100 mints (+0.002 %) | same |
| Card sub-checks | resubmission −34,201; retire +1,137 from 1 to 64 B; full fill −4,789 vs partial; registerField after 100 fields +0.003 % | same |
| Missed sub-check | first listing +17,100 vs later (card: about 34,200); later listings all 113,201 | same |
| Spread | at most 48 gas between calls of one configuration | same |
| Amsterdam (D23) | 19/41 within ±50 %; 2.7–3.9× for calls that write an empty slot, at most 1.5× for the rest; H3c +0.001 % | same, network `anvil-amsterdam` |
| Sepolia vs amsterdam | 586,613 vs 586,595 (first mint), 245,596 vs 245,585 (first report), < 0.004 % | `Tab_T5_gas_main`, `results/logs/sepolia_flow_receipts.csv` (R24) |
| Flow cost | 7 transactions, 1,876,239 gas, 1.8×10⁻⁶ SepoliaETH; median price 0.001014 gwei | `sepolia_flow_receipts.csv` |

The first listing is cheaper than estimated because `Marketplace.__init__` sets `nextListingId = 1`. The first
`list` therefore updates the counter (2,900 gas) instead of creating it (20,000 gas): 20,000 − 2,900 = 17,100.

## Rows for the hypothesis table (Discussion, `tab:verdict`)

| | Expected (Week 4) | Observed | Verdict |
|---|---|---|---|
| H3a | each configuration within ±50 % of `gas_budget.py` | 41/41, −14.0 % to +4.2 % (n = 10 each, Anvil default hardfork) | Supported |
| H3b | 100 % exact message and no state change | 100 %: 29 T3 rejected calls, 9 core T4 cards, 6×200 property cases | Supported |
| H3c | < 1 % between 1 and 100 earlier mints | +0.002 % (118,291.4 vs 118,293.8) | Supported |
| H3d | median 12–24 s per function and window | pending: W2 08/12 evening, W1 09/12 morning | pending |

## Still open

1. **Latency (H3d):** fill in the `\ph{...}` placeholders once W2 (08/12, 20:00–22:00) and W1 (09/12, 08:00–10:00) are in.
   `aggregate.py latency` counts every row in `n`, including reverted and timed-out ones. Check the `status`
   column before using the table.
2. **Appendix:** the template says "no appendix in the PDF". The caption of `Tab_T5_gas_main` refers to
   `tab:T5_gas`, the full table, which is a `longtable` and needs `\usepackage{longtable}`. Either include
   it in an appendix after checking the rule with the lecturer, or change that caption reference to the
   repository (`results/tables/Tab_T5_gas.csv`).
3. **Template labels:** the template's own "On-chain Cost and Latency (T5)" subsection uses
   `\label{sec:res-chain}`, the same label as Dat's subsection. Delete the template's subsection and keep these.
4. Dat's note in `security_analysis.tex` ("CHECK ... T4-06 and T4-07 against Bao's registered run")
   is answered: both passed in the final run, and the text matches it.
