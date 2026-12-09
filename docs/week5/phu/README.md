# Phu — Week 5 completion and handoff

Audit: 8 December 2026, Asia/Ho_Chi_Minh. Source main `74f078e` (includes the requested `290c87e` gas/W2 baseline); merged into this branch at `1e3ac27`. Frozen contracts: `m2-freeze` = `499c8e6c1399ccc69fc27c95cd4e20384fa1a176`. No freeze tag is moved by this work.

## Task status

| Task | Work prepared | Gate still needed |
|---|---|---|
| W5-03 | Existing Group 1 Overleaf project, LNCS template and author metadata | Viewer invitations were the user's choice; other members deliver `.tex` for Phu to assemble |
| W5-11 / W5-12 | Accepted earlier by Dat per Phu; literature/Part 0 preserved; Phu ledger uses D14–D21; D22 reserved for Loc | Dat reviews the 8 Dec status updates; main D10/D12/D13/D23/D25/D26 retained |
| W5-17 | Method + Experimental Setup written from frozen code/configs, with Nhi/Dat source material integrated | Dat's substantive review; actual-run updates are in Results and D13/D16/D23 |
| W5-25 | Dashboard implemented, local logic/contract/UI tests, direct Sepolia reconciliation | Dat rechecks the pilot-path fix; final risk export now retained; 8/8 Sepolia scans correct per Dat |
| W5-32 | Part 0/Part 1 tables in Overleaf, per-ID target/retained counts, deviations, per-table/key-number manifest IDs, available Results `.tex` and compact tables | Loc registered repeats/Results remain; Nhi ML, R6 JUnit, T5 gas and W1/W2 latency are retained |
| W5-37 | Evidence-based Abstract, hypothesis-verdict table, Conditional self-rating, Discussion, Threats, Conclusion and contribution draft | Reassess H3d after W1; all authors confirm credits/interests/licensing |
| W5-38 | Reproducible LNCS source and working Overleaf assembly | Complete data, final review, <=15-page PDF, release and submission |

Overleaf: https://www.overleaf.com/project/6b13ba06b0e7561057969190

The working report explicitly identifies registered T6 as the remaining experiment (W1 ran on 09/12, D27). It must not be submitted as a completed final evaluation. No pilot ML values or template example results are used as final results.

## Dashboard: run and acceptance

Use the existing DApp/chain environment. No private key is needed to read the Dashboard.

```bash
ape compile
streamlit run dapp/app.py
```

Select Sepolia, open Dashboard and refresh. Existing `deployments.json` supplies all three addresses and start block. Configure `SEPOLIA_RPC_URL` in the existing ignored environment file. All signing remains in the other pages and shared `greenpaddy/onchain.py`; the new accounting module sends no transaction.

Expected totals for the committed demonstration at snapshot block **12288329**:

| Metric | Value |
|---|---:|
| Minted / cumulative listed / cumulative sold / retired | 25 t each |
| Cooperative proceeds (`Sold.paid`) | 163.25 TestUSD |
| Currently listed | 0 t |
| Total supply / marketplace credit escrow | 0 / 0 |
| Supply and escrow reconciliation | Both true |

Live chain state may grow after this fixed snapshot. The JSON retains the block hash, event transaction hashes and base-unit totals so the original check can be reviewed. Provider: publicnode Sepolia HTTPS RPC, read-only. No credentials are stored in the result.

```bash
python scripts/check_dashboard.py --network sepolia --output results/logs/dashboard_check.json
```

Exit 0 = both reconciliations match; 1 = mismatch; 2 = failed read/configuration. Failed scans never become partial zeroes. If RPC range limits require it, use `--chunk-size 100`. The UI also lets the reader change chunk size and refresh. Direct ERC-20 transfers into marketplace escrow can produce a legitimate mismatch against listing stock and are disclosed.

The final risk input defaults to `config.RISK_SCORES_PATH` (`results/raw/risk_scores.csv`); override with `GREENPADDY_DASHBOARD_RISK`. The Week 4 checkbox always selects `config.RISK_SCORES_PILOT_PATH`, including when the final-path override is set. Nhi can produce it with:

```bash
python scripts/run_ml.py --config configs/T1-01.yaml --risk-out results/raw/risk_scores.csv
```

Run Nhi's official pipeline from the appropriate clean frozen checkout, not this UI branch, so its `run_type` stays truthful. The risk export has unique `report_id` and combined `flag`; it currently does not embed run_type/git_commit. The Dashboard therefore shows "not embedded" plus SHA-256 rather than assuming final provenance. Record its run/config/seed and source commit in the manifest. The Week 4 file is read only after the user selects the explicit pilot checkbox. "All reports" and "Test split only" have different denominators.

Validation commands (independent of Ape's repository conftest):

```bash
python -m unittest discover -s tests -p test_dashboard_data.py -v
python -m unittest discover -s tests -p test_dashboard_integration.py -v
python -m unittest discover -s tests -p test_dashboard_ui.py -v
```

The integration test requires `eth-tester[py-evm]` and Vyper 0.4.3. It compiles the three actual contracts, uses synthetic local keys with the shared signing helper, and verifies mint, partial buy, cancellation and retirement. UI checks use Streamlit AppTest with a captured real Sepolia snapshot and simulated connection failures. These checks validate W5-25; they do not replace registered T3/T4 Anvil tests. All **19 tests passed**. A uint256/Arrow overflow found by the UI check was fixed by displaying audit base units as exact decimal strings.

## Paper build and provenance

```bash
python scripts/build_phu_paper.py
```

This regenerates `results/tables/Tab_W5_chain_paper.tex` directly from Dat's committed summary CSVs, and the Part 0, Part 1, hypothesis and literature-scope tables and creates `docs/week5/phu/main_overleaf.tex`, embedding the same section/table/workflow sources. The compact tables preserve counts/means/ranges and omit wide redundant columns; original tables and CSVs are retained.

- `main.tex`: repository-root input paths; unchanged LNCS class.
- `method_setup.tex`: W5-17.
- `results_discussion.tex`: available Results plus discussion/end matter.
- `references.bib`: existing verified references plus Open-Meteo and Vo et al.
- `main_overleaf.tex`: self-contained source to use as Overleaf `main.tex`, with `references.bib` beside it. It contains no external figure dependencies or template example numbers.
- `results/figures/Fig_method_workflow.tex`: reproducible TikZ source. Included unchanged in the generated Overleaf main.

The source split is for maintainability; edit sections first and regenerate. Copying only `main.tex` without its repo-root inputs will not build outside the repository. Local TeX installation was incomplete; Overleaf compiled the assembled working report to 15 pages with no LaTeX errors. Two inherited class/package warnings concern aliascnt and the amsmath vec accent. After adding Part 0, Part 1 and the hypothesis table, repeated prose was condensed. The final experiments will require a new page check and may require further trimming before the 15-page submission gate. No class options, margins, fonts or line spacing were altered.

The primary detector comparator follows the frozen config: combined vs fixed rule **1.5**. An earlier Phu draft described tuned rule as primary; Dat should reconcile that wording with the actually submitted Week 4 plan before final hypothesis sign-off. Do not silently retune or relabel the comparator after seeing results.

## Remaining actions for Phu and the team

1. Ask Dat to review this PR and W5-17/W5-25; merge only after the team's normal review. Do not retag `m2-freeze` for UI/paper changes.
2. Nhi: commit final T1-01/02, T2-01/02, T7-01/02/03 and RQ1 raw outputs; versions; confidence intervals/per-type errors; risk export; generated assets; Results `.tex`. Include two sourced carbon prices for gross income, not the TestUSD demo price.
3. Bao: commit Anvil `results/raw/T3_T4_tests.xml`, T5-01..07 gas and actual T5-L transactions/timing/failure logs. Preserve T4-06 if skipped; do not replace it with a pilot count. Windows planned: Mon 7 Dec 20:00–22:00 / Tue 8 Dec 08:00–10:00 (Saigon).
4. Loc: commit the registered repeated/fresh T6 results and exact case IDs, plus consistency evidence. The single deployment demo is only partial T6 evidence.
5. Each owner delivers their Results `.tex` by **Tuesday evening 8 Dec** (leader's revised deadline). Refresh `SCENARIO_STATUS.csv` and `RESULTS_MANIFEST.csv` only from retained artifacts; keep failed runs. Phu then updates Abstract/Discussion/Conclusion, confirms all hypothesis criteria, and obtains final author declarations.
6. Final gate: remove pending statements only when resolved, compile <=15 pages including references, verify every numeric claim/label/reference, confirm licenses and release hash, ask Dat for final review, then submit the reviewed PDF/source. Current team targets: PDF 10 Dec 12:00, review 15:00. Submission and final release are not performed by this working PR.

Prepared group update for Phu to send manually after PR publication:

> Phu has prepared Method + Setup, the updated deviations/progress/manifest and available Results, and implemented Dashboard. The Overleaf report now includes Part 0, Part 1 and the hypothesis-verdict table within 15 pages. Sepolia accounting matches 25 t minted/listed/sold/retired and 163.25 TestUSD at the saved snapshot. Please review the PR. Nhi/Bao/Loc: please commit official artifacts and Results .tex by Tuesday evening; the paper marks these items pending until the files are available.

## Separate Dashboard validation environment

- OS: Linux 6.18.64; Python 3.12.16.
- web3: 7.16.0.
- streamlit: 1.68.0.
- vyper: 0.4.3.
- eth-tester: 0.14.0b1.
- py-evm: 0.12.1b1.
- pandas: 3.1.2.
- numpy: 2.5.5.

Current Dashboard review-fix code fingerprints (SHA-256):

- `dapp/dashboard_data.py`: `bc88676ce9bb942a7bb148194866ad85875363564e15518b13846a5b0869d624`
- `dapp/pages/4_Dashboard.py`: `86e81818028bed7dbf9e4019d6d6b29bf501ba28c68dccd59eddbad5d5bdf80a`
- `scripts/check_dashboard.py`: `9c8cc158183466ca1b3bb2c6f21f0d032541cd4bc1b1d40f455cdee2fb000221`
- `tests/test_dashboard_data.py`: `94c33441813da2735100759353de10b7b379e0adb2fde4672f2bb83da6667c58`
- `tests/test_dashboard_integration.py`: `b6efdb3c3314a015d5a17c9292664b99f32642091485772f50be7c98632ff8ea`
- `tests/test_dashboard_ui.py`: `697f071547757c43813d45b819f452bac12142bd95806b17dda2240b56564cd7`

## Recovery and completion check (7 December)

The interrupted connection did not lose PR #23 or the Overleaf source. A fresh GitHub/Drive audit found no new official ML/JUnit/gas/latency/T6 artifacts. The earlier CSV-only progress handoff has now been expanded into the paper's Part 1 table. Part 0 milestone/feedback evidence and a hypothesis-verdict table are included, with a Conditional self-rating.

Every paper table/figure caption now includes its manifest ID (R20, R7, R10, R11, R12, R13, R15, R16); design-limit/deployment/accounting key numbers cite R5, R8, R14 and R17 in the text. Multiple tables may be generated into one TeX file, but each has its own manifest row and caption ID. The manuscript compiles to 15 pages without LaTeX errors or line-overflow warnings; the two inherited class/package warnings remain.

Progress semantics: Complete certifies the stated retained output, not final reviewer approval. Not run means no official retained output at this audit; it does not certify unobserved owner-local execution. The CSV records each ID, planned unit, target source, retained count, raw file and paper result ID. The manuscript groups T3/T4 case ranges as in the scenario overview. Submitted-card counts/criteria and Loc's exact T6 IDs still require owner confirmation; no missing counts or confidence intervals are invented.

## Dat review fix — PR #23 (7 December)

- Shared scanner (Dashboard + CLI) caps every log/state scan at observed head minus 3, including an explicit historical upper bound. Chunk size is 1..2000; the CLI rejects an invalid value before RPC access. On a `block range extends beyond current head` error, wait 5 seconds and retry that range once, then split it into two disjoint halves if the same error persists. Children use the same policy; an unavailable single block fails the whole scan. Other RPC errors fail immediately. No partial totals are presented as complete.
- UI displays contract totalSupply at the same snapshot, counts ReportSubmitted events (including resubmissions, separate from risk CSV rows), and shows the latest 20 business-activity events with Sepolia transaction links. The session cache version was changed so an older five-event snapshot cannot bypass the new scan. Allow three mined blocks after a fresh Anvil flow before checking the snapshot.
- `pytest.importorskip("streamlit")` gates the Dashboard UI test module. The deterministic integration fixture mines three blocks before each assertion and checks two report-submission events.
- D14 is corrected to 2 h 14 min rounded, tag at 14:13:39 Saigon on 7 December. R12/R13/R15/R16 are each explicitly annotated as hand-authored context/status tables, not independent experimental results; their existing rows are updated instead of duplicated.
- Only H3e/H3f/H3g are Supported. All remaining verdicts are Pending for Wednesday 9 December, 12:00 (Saigon), then require actual results/review before changing. Method/Setup source remains byte-for-byte unchanged. The generated milestone/verdict tables reflect the corrections.

Validation: 28 Dashboard checks passed; a separate pytest run with Streamlit imports blocked passed 23 accounting tests and skipped the UI module. Fresh public Sepolia read checks and the captured snapshot are in `results/logs/dashboard_feedback_validation.txt` and `results/logs/dashboard_sepolia_head3_check.json`. These do not replace Bao's formal Anvil or latency results.

## Deviation ID allocation

D12/D13 belong to the latency and final-ML-environment entries now on main and are retained verbatim. Phu's eight entries use D14–D21 (formerly D12–D19); paper/table/manifest references are renumbered consistently. D14 is the corrected freeze delay, D15 is the fixed T7-01 threshold, D18 is the historical latency proposal, and D21 is the Dashboard change. D12 supplies the newer latency windows; D13 closes D08 for the reported W5-20 environment. No additional experiment is certified by this renumbering.

Manifest merge alignment: R6 is retained unchanged from main for the T3/T4 JUnit artifact. Phu's compact attacks table is now R20; its caption, prose, progress CSV and manifest references are aligned. Both entries are preserved with unique IDs.

The aligned manifest now has 20 unique result IDs. Scenario progress retains the original e710b80 audit cut-off until newer official artifacts are incorporated; importing the main JUnit manifest row does not automatically change Pending hypothesis verdicts.

## Review handoff — 8 December

- Main `74f078e` merged into `phu/week5-completion` at `1e3ac27`; it includes `290c87e`, R21–R28 and Nhi's newly merged R29–R50. This import is complete; do not merge later Loc/W1 changes on Phu's behalf. PR #23 stays open for Dat to review and merge.
- Canonical main D10/D12/D13/D23/D25/D26 and all main manifest rows are preserved. Phu owns D14–D21; D22 has no row and is reserved for Loc. D16 now closes the old pending JUnit/gas note, D18 marks the old window proposal superseded.
- H3b is Supported from R6 (44/44, no failures/errors/skips). H3a and H3c are Supported on the registered default-hardfork run (41/41 configurations within 50%; later-mint change +0.002%). H3d is Not supported (final, 09/12): both windows ran (W2 08/12 20:01–20:20, W1 09/12 10:36–10:54 ICT, late, D27), 80/80 success within 3 min, but five of the eight medians are below 12 s (W1 report 11.49, mint 11.29, buy 11.28; W2 mint 11.32, retire 11.33).
- Nhi's merged Results support H1/H1b and H2a–d. T7-01 at 10% fraud remains borderline (D26); Wilson CIs use distinct cases (D25). SCENARIO_STATUS now records completed ML/T3/T4/T5 runs, per-scenario gas counts, and the partial W2-only latency state.
- Dashboard regression includes a final override and a different pilot CSV: checking the pilot box changes both the count and the warning, and unchecking restores the final override. Proof is `results/logs/dashboard_pilot_path_validation.txt`.
- Method/Setup source is unchanged. Actual environment/current-window corrections are explicit in Results. The assembled paper preserves the live Credits and includes the existing ML, income, JUnit, gas and W2 findings; W1/T6 and author sign-off remain open.
