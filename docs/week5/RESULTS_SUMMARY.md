# Results summary (M3, 9 December 2026)

One row per registered hypothesis, as in the verdict table `results/tables/Tab_W5_verdicts.tex` (manifest R15).
All final runs use contracts `499c8e6` (tag `m2-freeze`). "Rows" are `result_id`s in `results/RESULTS_MANIFEST.csv`.

## Hypotheses

| ID | Verdict | Key numbers | Source file | Manifest row |
|---|---|---|---|---|
| H1 | Sanity check (D30; not counted as supported) | Honest median 1.724–1.751 t/ha in all 5 datasets (target 1.54–4.82) | `results/tables/Tab_T7-02_datasets.csv` | R43 |
| H1b | Supported | Tier 2 closer than Tier 1 in 5/5 datasets | `results/tables/Tab_T7-03_factors.csv` | R45 |
| H2a | Supported | Recall .712, review share .069 at 5% fraud, n = 5 (targets ≥ .65, ≤ 10%) | `results/tables/Tab_T1-01_summary.csv` | R37 |
| H2b | Supported | Paired F1 difference +.335, 95% CI [.303, .368] | `results/tables/Tab_T1-01_paired.csv` | R38 |
| H2c | Supported | Phantom-AWD IF recall .80, Wilson [.66, .89], 46 distinct cases (D25); rule 0 | `results/tables/Tab_T1-02_phantom.csv` | R39 |
| H2d | Supported | Slight-inflation recall .08 IF/combined, 0 rule/registry (target < .20) | `results/tables/Tab_T7-02_per_type.csv` | R44 |
| H3a | Supported | Gas estimate error ≤ 50% in 41/41 configurations, 10 calls each | `results/raw/T5_gas.csv`, `results/tables/Tab_T5_gas.csv` | R21–R22 |
| H3b | Supported | 44/44 registered T3/T4 checks pass, 0 failures/errors/skips | `results/raw/T3_T4_tests.xml` | R6 |
| H3c | Supported | Later-mint gas change +0.002% (1 vs 100 prior mints), n = 10 per state | `results/tables/Tab_T5_gas.csv` | R22 |
| H3d | **Not supported** | 5/8 window medians below 12 s (11.28–11.49 s); none above 24 s; 80/80 included within 180 s; both windows (W2 08/12, W1 09/12 late, D27) | `results/raw/T5-L_latency.csv`, `results/tables/Tab_T5-L_latency.csv`, `results/figures/Fig_T5-L_latency_ecdf.pdf` | R26–R28 |
| H3e | Supported | 8/8 attacks blocked; 200/200 replay/domain property cases rejected | `results/tables/Tab_T1-03_attacks.csv`, `results/tables/Tab_W5_chain_paper.tex` | R1, R20 |
| H3f | Supported | 0/200 sequences with reuse (ours) vs 141/200 (baseline) | `results/tables/Tab_W5_chain_paper.tex` (from `Tab_T1-04_reuse.csv`, R2) | R10 |
| H3g | Supported | 0.005% gas spread, 91.9% saving at 1 KB, 0 personal fields, n = 10 per size/design | `results/tables/Tab_W5_chain_paper.tex` | R11 |

Notes: T7-01 at 10% fraud is borderline (+0.142, CI [0.111, 0.173], D26), not a clean robustness pass.

## T6: DApp end-to-end (no hypothesis)

Status **Partial**: Anvil 3+3 runs, Sepolia 1 (T6-01) of 12 registered runs (D22). One row per check; `pass` is true, false or not_checked.

| Scenario | Network, run | Pass | Fail | Not checked | Source file | Manifest row |
|---|---|---|---|---|---|---|
| T6-01 | Anvil, runs 1–3 (08/12) | 8 each | 0 | 3 each (g, j, k: Dashboard not ready) | `results/raw/T6-01_runs.csv` | R54 |
| T6-01 | Sepolia, run 1 (09/12) | 13 | 2 | 0 | `results/raw/T6-01_runs.csv` | R54 |
| T6-02 | Anvil, runs 1–3 (08/12) | 5 each | 0 | 1 each (f) | `results/raw/T6-02_runs.csv` | R55 |
| T6-02 | Sepolia | not run | | | | |

The two Sepolia fails: (1) the first attempt, season 20262 (report at block 12300581), was refused at `approveAndMint` with "evidence used" in the DApp's dry run, so no failed transaction reached the chain. This is the contract's one-issuance-per-evidence rule working. (2) Row h, the buyer's TestUSD balance, is 542.90 instead of the expected 836.75, because the buyer started at 706.15 after the latency runs, not at 1,000. The decrease was exactly 163.25 as expected; the row is kept as observed. The repeat for season 20263 ran the full flow: 7 transactions in blocks 12300673–12300752, 1,778,319 gas in total. Read-only check on 09/12: every hash, block and gas value matches the chain, and no transaction failed.

## Deviations (one line each, `results/DEVIATIONS.md`)

- **D01** Milestone dates moved (M1 06/12, M2 07/12, M3 09/12, M4 10/12) with tags `m1-impl`, `m2-freeze`, `m3-tests`, `v1.0-report`.
- **D02** All pre-`m2-freeze` runs are pilots, kept separate from final runs; failed final runs are kept with a failure status.
- **D03** Proposed second T5-L window (Mon 07/12); superseded by D12.
- **D04** Sepolia budget for T5-L/T6: any faucet-driven reduction must record registered vs attempted/successful/failed counts; no guessed n.
- **D05** Additional analyses (W5-42) listed separately from registered comparisons; not claimed as run.
- **D06** T7-03 field-study factor set: EF 2.96, SFw 0.40 (multiple drainage, Vo et al. 2024) and IPCC 0.71 for single drainage.
- **D07** Combined PR-AUC ranking rule (any-layer flag first, then mean of scaled scores); descriptive, not a calibrated probability.
- **D08** Pilot ML environment differed from the pinned one; closed by D13.
- **D09** Contract interface v0.9 (zero-address checks) and shared signing helpers in `greenpaddy/onchain.py`; history of the proposal.
- **D10** T1-03/04/05 and T4-08/09 configs and run scripts added after the freeze; contracts and `greenpaddy/` unchanged.
- **D11** Addition: T1-05 also run on Anvil `--hardfork amsterdam` (label `anvil-glamsterdam`).
- **D12** T5-L script written after the freeze; both Sepolia windows ran (W2 08/12 20:01–20:20, W1 09/12 10:36–10:54 ICT, late), 40 measured tx each.
- **D13** Final ML runs used the pinned `.venv` (scikit-learn 1.9.1, numpy 2.5.5, pandas 3.1.1, scipy 1.18.1) on Python 3.13.7; closes D08.
- **D14** M2 freeze was 2 h 14 min late (tag 07/12 14:13:39 ICT at `499c8e6`); tag not moved.
- **D15** T7-01 keeps the 1.5 threshold at every fraud rate; IF contamination re-tuned per dataset.
- **D16** EthTester pilots stay pilot-only; final Anvil JUnit (R6) and T5 gas (R21–R25) retained.
- **D17** T4-02 property callers are the ten Ape test accounts (admin, two coops, buyer, six without roles).
- **D18** Historical T5-L window/budget proposal (4 functions x 10 tx x 2 windows); superseded by D12. Its status line still reads "W1 pending"; D12/D27 are current.
- **D19** Actual machine and Anvil environment recorded (Windows 11, Anvil 1.10.1 Bpo1); `chain.isolate()` issue in Ape 0.8.5 noted.
- **D20** Results `.tex` delivery moved one day earlier to 08/12 evening.
- **D21** W5-25 dashboard added after the freeze (read-only); UI checks are not registered evidence.
- **D22** T6 runs: Anvil 3+3 (fresh chain each run); Sepolia T6-01 once, moved from season 20262 (evidence already used, refused) to 20263; buyer started at 706.15 TestUSD (decrease 163.25 correct); T6-02 judged on the final risk export; Sepolia repeats open.
- **D23** T5 gas runner added after the freeze; extra `amsterdam` hardfork run; 820 final rows.
- **D24** Registered T3/T4 suite ran on Anvil only, not on Sepolia; T4-06 needs Anvil.
- **D25** Wilson intervals of pooled per-type recall use distinct test cases, not seed x case counts.
- **D26** T7-01 at 10% fraud reported as borderline (CI crosses 0.15).
- **D27** T5-L W1 ran 09/12 10:36–10:54 ICT, 36 min after its window, before the `m3-tests` tag.

## Open

- **T6 Sepolia repeats**: T6-01 runs 2–3 and T6-02 runs 1–3 on Sepolia (D22).

## Week 6 interpretation (12 December; D30)

Registered measurements and criteria are unchanged. H1 is now a sanity check, so 11 hypotheses are supported and H3d is not supported; T6 is Partial. See `docs/week6/phu/` for the 15-page revision and the feedback/SCFF27 mapping. D28 and D29 additions remain exploratory, after feedback of 11 December.
