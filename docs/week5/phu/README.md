# Phu — Week 5 completion and handoff

Audit: 7 December 2026, Asia/Ho_Chi_Minh. Source main `e710b80`. Frozen contracts: `m2-freeze` = `499c8e6c1399ccc69fc27c95cd4e20384fa1a176`. No freeze tag is moved by this work.

## Task status

| Task | Work prepared | Gate still needed |
|---|---|---|
| W5-03 | Existing Group 1 Overleaf project, LNCS template and author metadata | Viewer invitations were the user's choice; other members deliver `.tex` for Phu to assemble |
| W5-11 / W5-12 | Accepted earlier by Dat per Phu; literature/Part 0 preserved; ledger updated with D12–D19 | Dat reviews the new 7 Dec additions |
| W5-17 | Method + Experimental Setup written from frozen code/configs, with Nhi/Dat source material integrated | Dat's substantive review; verify actual final owner environments |
| W5-25 | Dashboard implemented, local logic/contract/UI tests, direct Sepolia reconciliation | Team-machine UI smoke test and Dat review; Nhi's final risk export for the official review-share number |
| W5-32 | Part 0/Part 1 tables in Overleaf, per-ID target/retained counts, deviations, per-table/key-number manifest IDs, available Results `.tex` and compact tables | Nhi/Bao/Loc commit their missing official outputs and `.tex`; refresh the status audit |
| W5-37 | Evidence-based Abstract, hypothesis-verdict table, Conditional self-rating, Discussion, Threats, Conclusion and contribution draft | Fill final findings after official outputs; all authors confirm credits/interests/licensing |
| W5-38 | Reproducible LNCS source and working Overleaf assembly | Complete data, final review, <=15-page PDF, release and submission |

Overleaf: https://www.overleaf.com/project/6b13ba06b0e7561057969190

The working report explicitly identifies missing experiments. It must not be submitted as a completed final evaluation. No pilot ML values or template example results are used as final results.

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

The final risk input defaults to `results/raw/risk_scores.csv`; override with `GREENPADDY_DASHBOARD_RISK`. Nhi can produce it with:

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

Code fingerprints for the acceptance checks (SHA-256):

- `dapp/dashboard_data.py`: `e946d89ac7d147fa7d08ff209843dd1f5e503b7e99a737fb9af877d6b4e84b4d`
- `dapp/pages/4_Dashboard.py`: `6512681e4101c48b7f6c0cbd7c9aa2833c0ba026bc9a584e557221b2fc1326c2`
- `scripts/check_dashboard.py`: `2c758130ca1f533febcd1d2ae24f2fe7cd0c4411d749fe5cea504f000bbb8921`
- `tests/test_dashboard_data.py`: `691827bcba346da9ef7c35877a92ea8b9f8c6b11f7dfb1ade4d54f9c8ce6c93f`
- `tests/test_dashboard_integration.py`: `eee43957216212d6832de757402caba304a8d28c92bc1d774c653bf7b7acafb5`
- `tests/test_dashboard_ui.py`: `0709171a3250cd72faf7d6c66aa73264a8b49ecc501f578479ccff121e0592a0`

## Recovery and completion check (7 December)

The interrupted connection did not lose PR #23 or the Overleaf source. A fresh GitHub/Drive audit found no new official ML/JUnit/gas/latency/T6 artifacts. The earlier CSV-only progress handoff has now been expanded into the paper's Part 1 table. Part 0 milestone/feedback evidence and a hypothesis-verdict table are included, with a Conditional self-rating.

Every paper table/figure caption now includes its manifest ID (R6, R7, R10, R11, R12, R13, R15, R16); design-limit/deployment/accounting key numbers cite R5, R8, R14 and R17 in the text. Multiple tables may be generated into one TeX file, but each has its own manifest row and caption ID. The manuscript compiles to 15 pages without LaTeX errors or line-overflow warnings; the two inherited class/package warnings remain.

Progress semantics: Complete certifies the stated retained output, not final reviewer approval. Not run means no official retained output at this audit; it does not certify unobserved owner-local execution. The CSV records each ID, planned unit, target source, retained count, raw file and paper result ID. The manuscript groups T3/T4 case ranges as in the scenario overview. Submitted-card counts/criteria and Loc's exact T6 IDs still require owner confirmation; no missing counts or confidence intervals are invented.
