# P-29: Mapping VROD registry rows to GreenPaddy contract calls (SCFF27, Q3)

Owner: Nguyễn Xuân Bảo. Reviewer: Lê Thiên Đạt. Status: G1 deliverable, 21/12/2026.
Script: [`scripts/replay/replay_vrod.py`](../../scripts/replay/replay_vrod.py). Config: [`configs/SCFF_P29.yaml`](../../configs/SCFF_P29.yaml). Deviation: D32.

## What is replayed

The input is `Data/real/vrod/vrod_rice_transactions.csv`: 154 rows from 29 rice projects in three registries (ACR 10 rows, Gold Standard 4, Verra 140). The contracts are the frozen ones (`m2-freeze`, 499c8e6), deployed fresh on Anvil. No contract check is changed or skipped. Every refused call is logged with its revert message, and those refusals are the raw material for the cap test in P-32.

## Mapping

| Registry event | Contract calls | Values |
|---|---|---|
| Project (first issuance) | `registerField(fieldHash, cooperative, area)` from the admin | `fieldHash = keccak256("GP-REPLAY-NOT-REAL:<project id>")`, one field per project. Each project gets its own new cooperative account. `area` is a placeholder until Lộc's real areas arrive (see below). |
| Issuance (one per registry batch) | `submitReport` from the cooperative, then `approveAndMint` with a demo-verifier signature | `season = vintage year × 10 + 1`; `amount = credits × 10^18`; `evidenceHash = SHA-256("<registry>:<project>:<first sheet row of the batch>")`; nonce `keccak256("gp-replay nonce <event id>")`. |
| Retirement or cancellation (one per dated row) | `transfer(cooperative → test buyer)`, then `retire(amount, "<type> (replay)")` from the buyer | The type is `retirement`, `cancellation`, or `retirement or cancellation` (see below). |

Events run in date order. On the same day, registrations come first, then issuances, then retirements. The chain state is never reset between events, so gas reflects the real history: for example, after a batch is fully retired, the next mint pays again for writing a non-zero total supply.

### Decisions to review (Đạt)

1. **One mint per batch, not per row.** Verra splits a batch into several VROD rows when it was retired in steps. VCS2917's batch 14625 is 130 retired on 23/03/2023 plus 59,870 cancelled on 16/09/2024. The registry issued the batch once, so the replay mints it once, in full, and retires row by row. The script checks that each batch's rows add up to its `Total Vintage Quantity`. *This differs from the plan's "issuance → submitReport + approveAndMint" per row (D32).*
2. **Season code.** VROD has no crop season, so `n = 1` for every issuance: one key per project and vintage year. A second issuance of the same project and vintage year would be refused with "already credited" (the once-per-season rule). **The 154 rows contain none**: every project's batches have distinct vintage years (the plan check counts this). The once-per-season rule will therefore refuse nothing in P-32 unless we pick a finer mapping. Verra vintages are calendar years of about 60,000 credits each, and a year can hold two or three rice seasons. Splitting a vintage across seasons would change what the cap test measures, so it is left as an open question for P-32.
3. **Area placeholder.** Until Lộc's real areas arrive (P-24, Sun 10/01), the area is `ceil(largest issuance of the project ÷ 6 t)` ha (`area_source = placeholder_nonbinding`), so the 6 t/ha cap never binds. The run therefore measures the gas of the full flow; cap refusals come only with real areas. P-32 passes them as `--areas <csv>` with the columns `vrod_project_id, area_ha, source`.
4. **Retirement versus cancellation.** VROD merges both into one date column. Where a Verra Registry export says which one it was (VCS2634, VCS2910 and VCS2917, checked on 21/12; `Data/real/README.md` section 6), the replay uses it. ACR and Gold rows come from retirement sheets. The other 92 dated Verra rows are labelled `retirement or cancellation`. All of them are replayed as `retire()`, so the burn is the same; only the beneficiary string differs, and it is logged separately. The plan CSV keeps VROD's `Retirement Reason` column, which is filled for some of those 92 rows, as a hint for P-31.
5. **What is not on-chain.** Retirement beneficiaries (real organisation names in VROD) are not written on-chain. The beneficiary string is a fixed marker of at most 35 bytes that depends only on the type, so the gas does not depend on who retired. Buffer-pool credits are not minted; ACR's buffer is 0 on these rows, and Verra VCUs are the credits issued to the project.

## Checks (`replay_vrod.py plan`, all 154 rows)

`results/logs/SCFF_P29_plan_check.txt`, all passed:
- every input row is in at least one event (154 of 154), and the plan has 29 projects;
- credits issued per registry match the database: ACR 597, Gold 64,767, Verra 4,560,000;
- credits retired or cancelled add up to 3,354,111, the database's retired total;
- no batch retires more than it issued, and no retirement is dated before its issuance;
- issuances sharing a project and season: 0.

The plan has 218 events: 29 registrations, 84 issuances and 105 retirements. By type, the retirements are 11 retirement, 2 cancellation and 92 retirement or cancellation. The plan is in `results/processed/SCFF_P29_replay_events.csv`.

## G1 run: 5 real rows on Anvil (Amsterdam)

These 5 rows cover all three registries and every call type: ACR Issuances 2233 and ACR Retirements 8401 (ACR230, 31 credits), Verra VCUS 32438 and 32439 (VCS2917, the batch above, retired and cancelled), and Gold Issuances 134 (GS12383, 18,053 credits).

```
wsl -e bash -lc 'export PATH="$HOME/gp-chain/bin:$HOME/.foundry/bin:$PATH"; cd ~/gp-p29 && python scripts/replay/replay_vrod.py run --hardfork amsterdam --network-label anvil-amsterdam'
```

The run was made from a clean WSL clone at 1f4d2aa. It is `run_type final` because the contracts equal m2-freeze. Anvil 1.10.1, hardfork Amsterdam. Raw rows are in `results/raw/SCFF_P29_replay_pilot5.csv` and the log in `results/logs/SCFF_P29_replay_pilot5.log`.

| Call | n | Gas (mean) | T5 on Amsterdam, same case |
|---|---|---|---|
| registerField | 3 | 240,601 | 240,595 (first field) |
| submitReport | 3 | 245,604 | 245,585 (first report) |
| approveAndMint | 3 | 586,621 | 586,595 (very first mint) |
| transfer | 3 | 132,741 (128,869 to 140,473) | 140,472 (to a new holder) |
| retire | 3 | 36,008 | 44,773 (1-byte beneficiary) |

All 15 calls succeeded, with no reverts; with the placeholder area, none was expected. The replay agrees with T5. Each mint costs as much as T5's "very first mint" because the supply was back at 0 after the earlier batches were retired. `transfer` and `retire` are cheaper when they empty a balance, because zeroing storage earns a refund.

**Revert path checked.** A separate run used a fake 1 ha area for the same projects (`--areas`, not committed, not a result). `submitReport` was refused with "over cap", the mint was logged as "not sent: report refused", and `transfer` and `retire` were refused with "insufficient balance". Each was logged with its message. To rerun it, pass an areas CSV with `area_ha = 1` and `--label revertcheck`.

## Open for P-31 (full replay)

- **Gas of refused calls is not recorded yet.** Ape raises before it returns a receipt, so a revert row has no `gas_used`. Ape's call trace shows it, for example `[7094 gas]` for an "over cap" report. Read it from the trace or with `eth_estimateGas` before P-32, because the cost of a refusal belongs in the comparison.
- Run `--all` (218 events) and compare the Sepolia measurements of the course (R21/R22).
- Decide the season mapping (decision 2) with Đạt before P-32.
