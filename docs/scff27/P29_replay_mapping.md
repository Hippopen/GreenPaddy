# P-29: Mapping VROD registry rows to GreenPaddy contract calls (SCFF27, Q3)

Owner: Nguyễn Xuân Bảo. Reviewer: Lê Thiên Đạt. Status: G1 deliverable, 21/12/2026; updated 27/12/2026 after Đạt's review of PR #55 (season rule, area at the cap, guard on final results).
Script: [`scripts/replay/replay_vrod.py`](../../scripts/replay/replay_vrod.py). Config: [`configs/SCFF_P29.yaml`](../../configs/SCFF_P29.yaml). Deviation: D32.

## What is replayed

The input is `Data/real/vrod/vrod_rice_transactions.csv`: 154 rows from 29 rice projects in three registries (ACR 10 rows, Gold Standard 4, Verra 140). The contracts are the frozen ones (`m2-freeze`, 499c8e6), deployed fresh on Anvil. No contract check is changed or skipped. Every refused call is logged with its revert message, and those refusals are the raw material for the cap test in P-32.

## Mapping

| Registry event | Contract calls | Values |
|---|---|---|
| Project (first issuance) | `registerField(fieldHash, cooperative, area)` from the admin | `fieldHash = keccak256("GP-REPLAY-NOT-REAL:<project id>")`, one field per project. Each project gets its own new cooperative account. `area` is a placeholder until Lộc's real areas arrive (see below). |
| Issuance (one per registry batch) | `submitReport` from the cooperative, then `approveAndMint` with a demo-verifier signature | `season = vintage year × 10 + n`, with `n = 1` in the main run (decision 2); `amount = credits × 10^18`; `evidenceHash = SHA-256("<registry>:<project>:<first sheet row of the batch>")`; nonce `keccak256("gp-replay nonce <event id>")`. |
| Retirement or cancellation (one per dated row) | `transfer(cooperative → test buyer)`, then `retire(amount, "<type> (replay)")` from the buyer | The type is `retirement`, `cancellation`, or `retirement or cancellation` (see below). |

Events run in date order. On the same day, registrations come first, then issuances, then retirements. The chain state is never reset between events, so gas reflects the real history: for example, after a batch is fully retired, the next mint pays again for writing a non-zero total supply.

### Decisions to review (Đạt)

1. **One mint per batch, not per row.** Verra splits a batch into several VROD rows when it was retired in steps. VCS2917's batch 14625 is 130 retired on 23/03/2023 plus 59,870 cancelled on 16/09/2024. The registry issued the batch once, so the replay mints it once, in full, and retires row by row. The script checks that each batch's rows add up to its `Total Vintage Quantity`. *This differs from the plan's "issuance → submitReport + approveAndMint" per row (D32).*
2. **Seasons per year (k).** VROD gives a vintage year and no crop season, while the contract's cap is 6 t/ha *per season*. The rule below was written into `configs/SCFF_P29.yaml` (`season_rules`) and D32 on 27/12/2026, before Lộc's areas (Sun 10/01), so the choice cannot follow the cap results.

   | Run (`--season-rule`) | k | How to read it |
   |---|---|---|
   | `strict` (main) | 1 for every project: one mint per vintage, `n = 1` | The per-season cap acts as a **per-year cap**. This is the strict reading and leans towards refusals. |
   | `pdd_else_1` (bound) | from the project's own document (PDD); 1 where it does not say | Strict bound |
   | `pdd_else_2` (bound) | from the PDD; 2 where it does not say | Lenient bound |

   **Split rule:** a vintage's credits are divided evenly over the season keys `n = 1..k`, in whole credits, the first keys taking the remainder. Each key gets its own report, evidence hash (`…:s<n>`) and mint. A k from a PDD goes into `pdd_seasons` with its page; the list is empty until the PDDs are read, so today `pdd_else_1` equals `strict`.

   *What it changes:* all 76 Verra batches are exactly 60,000 credits, so the cap accepts them from 10,000 ha at k = 1 and from 5,000 ha at k = 2. 22 of the 76 cover only part of a calendar year; they follow the same rule.
   *What it does not change:* no project has two batches with the same vintage, so the once-per-season rule refuses nothing in any of the three runs. That is a result to report: in these rows the registries never issued the same project and vintage twice.
3. **Area placeholder.** Until Lộc's real areas arrive (P-24, Sun 10/01), the area is `ceil(largest issuance of the project ÷ 6 t)` ha, rounded up to 0.01 ha (`area_source = placeholder_at_cap`). With k = 1 every project's largest batch therefore sits **exactly at the cap**: 60,000 t on 10,000 ha for each Verra project, and at most 0.06 t of margin elsewhere because of the rounding. It is accepted by construction, so a run on placeholders measures gas and says nothing about the cap.
   **Guard:** a run is `final` only if every registered area comes from an `--areas` file that is committed to git (columns `vrod_project_id, area_ha, source`). `run --all` (P-31, P-32) stops while any project still has a placeholder. `--pilot` allows a trial run, which is marked `pilot` and written to `results/logs/pilot/`.
4. **Retirement versus cancellation.** VROD merges both into one date column. Where a Verra Registry export says which one it was (VCS2634, VCS2910 and VCS2917, checked on 21/12; `Data/real/README.md` section 6), the replay uses it. ACR and Gold rows come from retirement sheets. The other 92 dated Verra rows are labelled `retirement or cancellation`. All of them are replayed as `retire()`, so the burn is the same; only the beneficiary string differs, and it is logged separately. The plan CSV keeps VROD's `Retirement Reason` column, which is filled for some of those 92 rows, as a hint for P-31.
5. **What is not on-chain.** Retirement beneficiaries (real organisation names in VROD) are not written on-chain. The beneficiary string is a fixed marker of at most 35 bytes that depends only on the type, so the gas does not depend on who retired. Buffer-pool credits are not minted; ACR's buffer is 0 on these rows, and Verra VCUs are the credits issued to the project.

## Checks (`replay_vrod.py plan`, all 154 rows)

`results/logs/SCFF_P29_plan_check.txt`, all passed:
- every input row is in at least one event (154 of 154), and the plan has 29 projects;
- credits issued per registry match the database: ACR 597, Gold 64,767, Verra 4,560,000;
- credits retired or cancelled add up to 3,354,111, the database's retired total;
- no batch retires more than it issued, and no retirement is dated before its issuance;
- issuances sharing a project and season: 0;
- the season keys of each batch add up to the batch (also checked for `pdd_else_2`, 168 mints).

The plan has 218 events: 29 registrations, 84 issuances and 105 retirements. By type, the retirements are 11 retirement, 2 cancellation and 92 retirement or cancellation. The plan is in `results/processed/SCFF_P29_replay_events.csv`.

## G1 run: 5 real rows on Anvil (Amsterdam)

These 5 rows cover all three registries and every call type: ACR Issuances 2233 and ACR Retirements 8401 (ACR230, 31 credits), Verra VCUS 32438 and 32439 (VCS2917, the batch above, retired and cancelled), and Gold Issuances 134 (GS12383, 18,053 credits).

```
wsl -e bash -lc 'export PATH="$HOME/gp-chain/bin:$HOME/.foundry/bin:$PATH"; cd ~/gp-p29 && python scripts/replay/replay_vrod.py run --hardfork amsterdam --network-label anvil-amsterdam'
```

The run was made on 27/12/2026 from a clean WSL clone at e1d9689, with contracts equal to m2-freeze, on Anvil 1.10.1, hardfork Amsterdam. It is `run_type pilot` because its three areas are placeholders. Raw rows and log: `results/logs/pilot/SCFF_P29_replay_pilot5.csv` and `.log`. It replaces the 21/12 run at 1f4d2aa, which was marked `final` before the guard existed. Every call has the same status and gas in both runs, so the gas figures stand.

| Call | n | Gas (mean) | T5 on Amsterdam, same case |
|---|---|---|---|
| registerField | 3 | 240,601 | 240,595 (first field) |
| submitReport | 3 | 245,604 | 245,585 (first report) |
| approveAndMint | 3 | 586,621 | 586,595 (very first mint) |
| transfer | 3 | 132,741 (128,869 to 140,473) | 140,472 (to a new holder) |
| retire | 3 | 36,008 | 44,773 (1-byte beneficiary) |

All 15 calls succeeded, with no reverts; with the placeholder area, none was expected. The replay agrees with T5. Each mint costs as much as T5's "very first mint" because the supply was back at 0 after the earlier batches were retired. `transfer` and `retire` are cheaper when they empty a balance, because zeroing storage earns a refund.

**Revert path checked.** A separate run used a fake 1 ha area for the same projects (`--areas`, not committed, not a result). `submitReport` was refused with "over cap", the mint was logged as "not sent: report refused", and `transfer` and `retire` were refused with "insufficient balance". Each was logged with its message. To rerun it, pass an areas CSV with `area_ha = 1` and `--label revertcheck`; an uncommitted areas file makes it a pilot run.

## Open for P-31 (full replay)

- **Gas of refused calls is not recorded yet.** Ape raises before it returns a receipt, so a revert row has no `gas_used`. Ape's call trace shows it, for example `[7094 gas]` for an "over cap" report. Read it from the trace or with `eth_estimateGas` before P-32, because the cost of a refusal belongs in the comparison.
- Real areas from Lộc (P-24), committed, then `run --all --areas <csv>` (218 events) and compare the Sepolia measurements of the course (R21/R22).
- Read the seasons per year in the PDDs of the 29 projects and fill `pdd_seasons`, with the page, before the bounds are run.

## Limits to state in P-32

- **The areas are claimed areas.** Verra found overstated areas in projects of this type (P-30, row 4). An overstated area raises the cap with it, so P-32 shows what the cap would refuse given the claimed area, not the true one.
- **Why the batches are 60,000.** That is the ceiling for small-scale CDM Type III projects: "less than or equal to 60 kt CO2 equivalent annually" (Decision 1/CMP.2, para. 28(c), FCCC/KP/CMP/2006/10/Add.1, p. 8; [PDF](https://unfccc.int/resource/docs/2006/cmp2/eng/10a01.pdf), read 27/12/2026). The match is exact, but that the ceiling is the *reason* for the batch size is our inference; no registry document we read says so.
