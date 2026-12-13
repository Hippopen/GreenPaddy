# Bao, Week 6: contract versus a centralised registry (due Sat 18:00)

`central_registry.tex` = table `tab:central` + a 4-sentence conclusion, for Section 6 (Discussion).
Checked against `contracts/GreenPaddyCredit.vy`, `contracts/Marketplace.vy` (m2-freeze `499c8e6`)
and `docs/interfaces.md` v0.9. No new runs; every number already has a manifest row.

## What the admin can and cannot do (from the code)

| Can | Cannot |
|---|---|
| `registerField` with any hash, any cooperative address and any area (no upper bound) | Mint directly: minting needs a cooperative report and a verifier signature |
| `setVerifier`, including its own key | Change or delete a field, a report flag, `credited`, `usedEvidence`, `usedNonces` |
| `transferAdmin`, one step, no recovery | Move, freeze or burn anyone's credits; un-retire |
| | Pause, upgrade, change the cap; touch the marketplace (it has no admin) |

So the admin alone can mint for phantom fields: register a field to an address it controls with a
large area, add its own verifier key, report, sign, mint. The cap does not bind because the admin
sets the area. Every step emits a permanent event, so the cell is D, not B.

## Changes to the draft, cell by cell

| Row | Draft | Now | Why |
|---|---|---|---|
| Second issuance | B / B | kept | `credited[key]`, check 3 |
| Evidence reuse | B / B | B for a byte-identical file, both | SHA-256 of the file; one changed byte is new evidence |
| Replay | B / B (if signed) | kept, reason added | digest contains nonce, `chain.id`, contract address |
| Operator edits/deletes | B / D if anchored | kept | No setter after `registerField`. Note: the *cooperative* may overwrite its own report until minting (interfaces §2, logged) |
| Retired sold again | B / B, trust | kept | `retire` burns balance and supply |
| Buyer checks retirement | Yes / No | kept, moved to Properties | `beneficiary` is free text, unverified in both |
| Other registry | -- (public ledger aids D) / -- | -- / -- | Hashes are salted with a secret salt; another registry cannot match them, so "aids D" was wrong |
| Colluding verifier | -- / -- | D / D | Both log the mint; T4-08 shows report, score and verifier stay public |
| Leaked salt | same risk | not the same | On-chain hashes are already public and permanent (T4-09: 50 fields in 7.35 s); in the DB the hashes are private and the salt can be rotated |
| Cost | gas (Tab. X) | 194,039 gas in 2 tx (636,339 amsterdam); 70,655 (240,595) per new field; Sect. `sec:e5` | First report 75,745.2 + later mint 118,293.8; `registerField` first field of the registry 70,654.6 (240,594.6) (R22, `Tab_T5_gas.csv`). Not the Sepolia 832,209: that was the very first mint of the contract, the most expensive case |
| Privacy | hashes public | area, amounts, addresses, timing public | `registeredArea`, `amount`, cooperative and verifier are plaintext in storage and events |

## Rows added

- Claim above 6 t/ha (B / B with CHECK) — the draft's caption listed the constraints but not the cap.
- Operator bypasses a constraint (B / D if anchored): the core difference; a DBA can `DROP CONSTRAINT`.
- Operator freezes or seizes credits (B / D if anchored).
- Admin phantom fields and self-approval (D / D if anchored).
- Admin key stolen (D, not recoverable / D, recoverable).
- Same plot under a different field ID (-- / --).
- Front-running, reentrancy (B / not applicable): blockchain-only threats.
- Properties: works if the operator disappears (Yes / No); correct a wrong registration (No / Yes);
  cancel fraudulent credits after audit (No / Yes). The last two are the price of "no edit function".

## Settled with Dat (PR #47)

- Gas: registered default hardfork first, `amsterdam` in brackets, as in the cost paragraph of
  Section 5 (`sec:e5`).
- `L{}` is already defined in Phu's `main.tex`.
- Dat adds the admin phantom-field case to the Security Analysis, pointing to `tab:central`.
