# Deviations from the registered Week 4 plan

Updated: **5 December 2026 (Asia/Ho_Chi_Minh)**. Owner: Huynh Le Duc Phu; reviewer: Le Thien Dat.

Record changes when they are proposed or adopted, including changes before M2. After M2, record each change on the day it happens. A proposed schedule, an open PR or a pilot is not a completed experiment. This ledger records the evidence available at the cut-off; it does not certify execution.

## Baseline and evidence

- Week 4: `GreenPaddy_Week4_Phu.docx`, the team work plan's registered cards and `docs/week4/` on main.
- Updated team plan: [Google Sheet](https://docs.google.com/spreadsheets/d/1dDM7yjakT9PgEdl4VWmJ94TPCoRlHUB-0QLGFNaKkjo/edit), version 04/12/2026; `GreenPaddy_Week5_Phu.docx`.
- Repository inspected on 05/12: main `f89c2b96e40c910d48e042d4a46837054f01e062`; zero tags were shown.
- [PR #10](https://github.com/Hippopen/GreenPaddy/pull/10), `Nhi-week5`, commit `c2d92d7436b6c31fc5e93f816c62beb0575f6f0d`: ML configuration/runner/dataset draft and `docs/week5/NOTES_W5_Nhi.md`.
- [PR #11](https://github.com/Hippopen/GreenPaddy/pull/11), `w5/credit-contract`: contract, signature helpers, baselines and pilot checks; interface draft v0.9.
- [PR #12](https://github.com/Hippopen/GreenPaddy/pull/12), `w5/course-files`, short commit `eeac961`: course ZIPs copied unchanged, not unpacked.
- PRs #10, #11 and #12 were open at inspection. Implementation claims below attributed to those PRs are owner-reported and await integration/review; they are not final-run results.

## Change ledger

| # | Date recorded | Scenario / item | Registered in Week 4 | Change / current decision | Why | Effect on conclusions | Status / owner / next evidence |
|---|---|---|---|---|---|---|---|
| D01 | 05/12/2026 | All: M1--M4 | 18/12/2026, 21/12/2026, 01/01/2027, 08/01/2027 | Revised targets: M1 06/12; M2 07/12 12:00; M3 09/12 12:00; M4 10/12. Tags: `m1-impl`, `m2-freeze`, `m3-tests`, `v1.0-report`. | The team plan records the lecturer's 04/12 update: Week 5 is the last lab, Lab 5 due 10/12. | Less implementation/test time. Reduced or missing scenarios must remain visible; no criterion changes are implied by moving dates. | Adopted schedule; milestones pending. Dat supplies actual dates and tag/commit hashes after each gate. |
| D02 | 05/12/2026 | All ML and contract pilots | Week 4 pilot configuration/results informed the plan. | Keep all pre-`m2-freeze` runs separate from final runs. Nhi's dry runs and Dat's PR #11 gas checks are pilots. Retain failed final runs with a failure status. | The revised plan defines frozen-run provenance. | Pilot values cannot establish final hypothesis verdicts and are never pooled with final aggregates. | Adopted provenance rule; Nhi/Bao/Dat record exact commits/configs for final runs. |
| D03 | 05/12/2026 | T5-L: second window | Saturday 20:00--22:00 window. | Proposed replacement: Monday 07/12, 20:00--22:00. No executed window or transaction count is claimed here. | Lab 5 is due before the following Saturday. | Changes the time-of-week context and limits generalisation across network conditions. Report each window separately. | Planned, awaiting Bao's confirmation and timestamped transaction log. |
| D04 | 05/12/2026 | T5-L, T6: Sepolia budget | Registered transaction counts and E2E plan. The team plan reports zero wallet balance on 01/12. | Actual final counts remain pending. Any faucet-driven reduction must record registered versus attempted/successful/failed counts by function, window and scenario. Do not insert a guessed reduced n. | Faucet limits are a recorded risk, not evidence that a reduction already occurred. | Smaller samples make tails, especially p95, less stable. Anvil timings cannot replace Sepolia latency. | Conditional; Bao and Loc supply final counts, funding record and failure log. |
| D05 | 05/12/2026 | Additional analyses | Over-reporting 5--30% and no-ERA5 ablation were not part of the registered Week 4 plan. | Added to the Week 5/revision task list (W5-42); not claimed as run. Keep separate from registered comparisons and record exact configs/seeds if executed. | GreenPaddy-specific suggestions in the Week 5 requirements. | Exploratory extension; cannot retrospectively replace a failed registered comparison or establish a new pre-registered verdict. | Planned addition; Nhi owns execution/status, including Not run if unfinished. |
| D06 | 05/12/2026 | T7-03: field-study factor set | The registered factor comparison did not specify a single-drainage fallback. | PR #10 reports that Vo et al. provide no single-drainage factor and keeps the IPCC factor 0.71 for those reports (reported as 25% of honest reports). | An explicit value is needed to execute that comparison. | The field-study arm is a mixed factor set. Its income/credit range cannot be described as entirely field-study-derived. | Adopted for m2-freeze. Field-study set = EF 2.96, SFw 0.40 for multiple drainage (Vo et al. 2024) and 0.71 for single drainage (IPCC 2019, ~25% of honest reports). Verified by Lộc and Nhi on 07/12/2026. |
| D07 | 05/12/2026 | T1/T2/T7: combined PR-AUC | Layer OR decisions and threshold-based metrics were specified; PR ranking needed an explicit definition. | PR #10 ranks reports flagged by any layer first, then orders by the mean of scaled IF risk and claim-versus-formula. Registry PR-AUC uses its binary flag. | PR-AUC needs a ranking score, not only a hard OR decision. | Results depend on this ranking construction; distinguish ranking metrics from the unchanged hard decisions. Do not present it as a calibrated fraud probability. | Proposed in open PR #10; Nhi/Loc review scaling and lock the definition before M2; record command/config with results. |
| D08 | 05/12/2026 | ML environment | Pinned scikit-learn 1.9.1 and numpy 2.5.5, as reported in Nhi's note. | PR #10 reports local pilots on scikit-learn 1.6.1 / numpy 2.2.5. Final runs are planned in the pinned environment; no final environment is certified yet. | Local environment differs from the project pins. | Matching pilot outputs is insufficient to assume general equivalence. A final environment change requires a dated entry and consistent reruns. | Open environment check; Nhi captures installed versions/lockfile and machine metadata before final execution. |
| D09 | 05/12/2026 | Contract interface and signing | Week 4 interface v0.8 and its checks/revert expectations. | PR #11 proposes draft v0.9, extending zero-address handling. Shared hashing/signing helpers are in `greenpaddy/onchain.py`. The draft is not yet main. | Implementation clarification and Python/contract consistency. | Reconcile registered edge cases and expected reverts; a signature pilot alone does not establish T3/T4 coverage. | Proposed in open PR #11; Dat/Bao review and record the accepted interface version at M2. |

## Clarifications that do not replace the registered comparison

- PR #10 reports `rule_tuned` and `combined_rule_tuned` with a threshold selected on validation. The registered T1-01 comparison remains combined versus the fixed rule threshold **1.5**. Report the tuned arm separately; do not substitute it after observing test results.
- The implemented ML split described in PR #10 is report-level 60/20/20. Fields can recur across splits. Omitting identifiers does not guarantee independence of related field reports; report this limitation rather than calling the split leakage-proof.
- Do not mark an unexecuted scenario Complete. Add scenario-specific rows for every Partial, Not run or Dropped item when actual counts become available.

## Milestone evidence pending

| Milestone | Week 4 target | Revised target | Tag | Actual date / hash at 05/12 |
|---|---|---|---|---|
| M1 implementation | 18/12/2026 | 06/12/2026 | `m1-impl` | Pending |
| M2 frozen configuration | 21/12/2026 | 07/12/2026 12:00 | `m2-freeze` | Pending |
| M3 tests completed | 01/01/2027 | 09/12/2026 12:00 | `m3-tests` | Pending |
| M4 report and release | 08/01/2027 | 10/12/2026 | `v1.0-report` | Pending |

## Feedback and coordination

- The team plan records **no Week 4 feedback received by 04/12/2026**. No newer feedback document was found in the inspected sources. Preserve this cut-off; append each newly received comment and response rather than claiming that feedback never existed.
- Overleaf compiles with `main.tex` and pdfLaTeX. The user has authorised Viewer invitations for Nhi and Bao; Loc also has a Viewer invitation, while Dat has an Editor invitation. Viewer access does not satisfy W5-03's original "everyone can edit" condition. This collaboration constraint is open and is not an experimental result.
- This file is Phu's W5-12 ledger. Nhi owns unpacking the Results Kit (W5-02). Because the kit includes a sample `results/DEVIATIONS.md`, preserve this populated ledger when integrating the kit; remove only the kit's illustrative row, not real entries.
