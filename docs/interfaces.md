# GreenPaddy interfaces (draft v0.9, 04/12/2026)

Owner: Lê Thiên Đạt. Reviewers: Nguyễn Xuân Bảo (tests), Nguyễn Thanh Lộc (DApp).

This file fixes the names everyone uses, so the test plan, the mock-ups and the code match.
It can still change until the **interface freeze at the end of Week 4 (Fri 04/12)**. After that, announce every change in the group.

---

## 1. Conventions

| Thing | Rule | Example |
|---|---|---|
| Amounts | 18 decimals, 1 token = 1 t CO2e | 25 credits = `25 * 10**18` |
| Season code | `year * 10 + s`, s = 1 early (Winter–Spring), 2 mid (Summer–Autumn), 3 late (Autumn–Winter) | 2026 early = `20261` |
| Field ID (off-chain) | Identifies the physical plot independently of the cooperative: cadastral map sheet + parcel number. Never a cooperative prefix such as C07-F12 | `99999/12/457` (fictional commune code) |
| Canonical field ID | Before hashing, every field ID goes through `canonical_field_id()` (in `docs/week3/onchain_example.py`, later moved to the admin script): trim spaces, lowercase, format `<commune code>/<map sheet>/<parcel>`; the 5-digit commune code is kept as written, map sheet and parcel lose leading zeros. Used by every script that hashes a field | `" 99999/012/0457 "` → `99999/12/457` |
| Field ID on-chain | Only `fieldHash = keccak256("<salt>:<fieldId>")`, computed off-chain by the admin with ONE registry salt | `0x691e8cc2…ce21` (demo salt) |
| Registry salt | One secret for the whole registry, read from `.env` (`GREENPADDY_SALT`), which git ignores. Never committed | — |
| Field-season key | `keccak256(abi_encode(fieldHash, season))`, computed inside the contract | `0xe01164b1…38e3` (2026 early season) |
| Registered area | Hundredths of a hectare (`uint256`) | 5.25 ha = `525` |
| Evidence hash | SHA-256 of the evidence file (32 bytes), passed as `bytes32` (`bytes.fromhex(sha256_hex)`). The contract only stores and compares it, never recomputes it | `0xa3ba172e…898d` |
| Nonce | `bytes32`, unique per approval | `keccak256("approval-0001")` |

---

## 2. GreenPaddyCredit.vy (ERC-20 credit token)

### Functions

| Function | Who calls it | What it does |
|---|---|---|
| `setVerifier(verifier: address, allowed: bool)` | admin | Adds or revokes a trusted verifier key |
| `transferAdmin(newAdmin: address)` | admin | Hands the admin role to a new address (one step); reverts `not admin`, `zero address` |
| `registerField(fieldHash: bytes32, cooperative: address, registeredArea: uint256)` | admin | Registers a field once, linked to its cooperative. Checks in order: `not admin` → `zero area` → `field exists` |
| `submitReport(fieldHash: bytes32, season: uint256, amount: uint256, evidenceHash: bytes32)` | the field's cooperative only | Records the claim publicly; no credits yet. Can be resubmitted (overwritten) until the field-season is credited |
| `approveAndMint(fieldHash: bytes32, season: uint256, amount: uint256, evidenceHash: bytes32, nonce: bytes32, v: uint8, r: bytes32, s: bytes32)` | anyone (usually the DApp) | Checks the verifier's signature and that it matches the submitted report, then mints to `fieldCooperative[fieldHash]`, never to `msg.sender` |
| `retire(amount: uint256, beneficiary: String[64])` | credit holder | Burns credits and records the retirement |
| `transfer`, `approve`, `transferFrom`, `balanceOf`, `totalSupply` | anyone | Standard ERC-20 |

### Checks in `submitReport`, in order

1. The field is registered → `field not registered`
2. `amount > 0` → `zero amount`
3. `msg.sender == fieldCooperative[fieldHash]` → `not cooperative`
4. The field-season is not credited yet → `already credited`
5. `amount <= registeredArea * MAX_PER_HA` (cap: 6 t CO2e per ha per season, above the highest field-study value of about 5.2) → `over cap`

Then: store `reportedAmount[key]` and `reportedEvidence[key]`, emit `ReportSubmitted`.

### Checks in `approveAndMint`, in order

1. The field is registered → `field not registered`
2. `amount > 0` → `zero amount`
3. `credited[fieldSeasonKey]` is False (one issuance per field-season) → `already credited`
4. A report exists for this field-season → `no report`
5. `amount <= reportedAmount[key]` and `evidenceHash == reportedEvidence[key]` → `report mismatch`
6. `usedEvidence[evidenceHash]` is False (the same evidence cannot earn credits twice) → `evidence used`
7. `usedNonces[nonce]` is False (no replay) → `nonce used`
8. The recovered signer is a trusted verifier → `bad signature`

Then: set `credited[key]`, `usedEvidence[evidenceHash]` and `usedNonces[nonce]` to True, mint, emit `Transfer` (from the empty address) and `CreditsMinted`. The cap does not need to be checked again: the minted amount can never exceed the report, and the report was capped.

The checks run in exactly this order, and the first one that fails decides the revert message. Consequences for testing:

- Replaying an approval that was already used fails at check 3 (`already credited`), before the nonce check.
- To test check 7 (`nonce used`) on its own, submit a report for a different, not-yet-credited field-season with new evidence, then sign an approval for it that reuses an old nonce.
- To test check 6 (`evidence used`), mint one field-season, then report and approve another field-season with the same evidence hash.

**Why a report must come first.** Every claim becomes public before anyone can approve it, rejected claims stay visible, and the verifier can never mint more than the cooperative publicly claimed or with different evidence. This turns `submitReport` into a real check against a verifier colluding with a cooperative, which the lecturer flagged as a risk.

**Recipient rule (front-running).** Credits always go to the cooperative stored by `registerField`. Who submits the transaction does not matter, so copying a signed approval and submitting it first only pays the gas; the credits still reach the right cooperative. The recipient is bound through the signed `fieldSeasonKey` → `fieldHash` → registered cooperative.

### Signed message (must match the Python side exactly)

```
msg_hash = keccak256(abi_encode(fieldSeasonKey, amount, evidenceHash, nonce, chain.id, self))
#          types:        bytes32,       uint256, bytes32,      bytes32, uint256,  address
prefixed = keccak256(concat(b"\x19Ethereum Signed Message:\n32", msg_hash))
signer   = ecrecover(prefixed, v, r, s)
```

The Python reference is `approval_hash()` in `docs/week3/onchain_example.py`. Proving that Python and Vyper produce the same hash is the **first task of Phase 2**.

### Storage

| Name | Type | Purpose |
|---|---|---|
| `admin` | `address` | Registers fields and verifiers |
| `isVerifier` | `HashMap[address, bool]` | Trusted verifier keys (revocable) |
| `fieldCooperative` | `HashMap[bytes32, address]` | fieldHash → cooperative (zero = not registered) |
| `registeredArea` | `HashMap[bytes32, uint256]` | fieldHash → area in 0.01 ha |
| `credited` | `HashMap[bytes32, bool]` | fieldSeasonKey → already minted |
| `reportedAmount` | `HashMap[bytes32, uint256]` | fieldSeasonKey → claimed amount (0 = no report) |
| `reportedEvidence` | `HashMap[bytes32, bytes32]` | fieldSeasonKey → claimed evidence hash |
| `usedEvidence` | `HashMap[bytes32, bool]` | evidenceHash → already earned credits |
| `usedNonces` | `HashMap[bytes32, bool]` | nonce → already used |
| `balanceOf`, `totalSupply`, `allowance` | standard | ERC-20 |

### Events

| Event | Fields |
|---|---|
| `FieldRegistered` | fieldHash (indexed), cooperative (indexed), registeredArea |
| `ReportSubmitted` | fieldSeasonKey (indexed), cooperative (indexed), amount, evidenceHash |
| `CreditsMinted` | fieldSeasonKey (indexed), cooperative (indexed), amount, evidenceHash, verifier, nonce |
| `CreditRetired` | buyer (indexed), amount, beneficiary |
| `VerifierSet` | verifier (indexed), allowed |
| `AdminChanged` | previousAdmin (indexed), newAdmin (indexed) |
| `Transfer` | from (indexed), to (indexed), value. Emitted on every transfer, on minting (from the empty address) and on burning (to the empty address), so wallets and explorers see correct balances |
| `Approval` | owner (indexed), spender (indexed), value |

### Revert messages (Bảo's tests check these)

| Message | When |
|---|---|
| `not admin` | Non-admin calls `setVerifier`, `registerField` or `transferAdmin` |
| `zero address` | `transferAdmin` to the empty address; `registerField` with an empty cooperative; `transfer`/`transferFrom` to the empty address |
| `zero area` | `registerField` with area 0 |
| `field exists` | Registering a fieldHash that is already registered (also blocks the same field for a second cooperative) |
| `field not registered` | Submitting or minting for an unknown field |
| `zero amount` | Amount 0 in `submitReport`, `approveAndMint`, `retire`, `list` or `buy` |
| `not cooperative` | `submitReport` called by anyone other than the field's cooperative |
| `already credited` | Second mint, or a new report, for a field-season that is already credited |
| `no report` | Minting a field-season that has no submitted report |
| `report mismatch` | Approved amount above the reported amount, or a different evidence hash |
| `evidence used` | Evidence that already earned credits for another field-season |
| `nonce used` | Replaying an approval |
| `bad signature` | Signer is not a trusted verifier, or any signed value was changed |
| `over cap` | Reported amount above the area cap |
| `insufficient balance` | Retiring or transferring more than you hold |
| `insufficient allowance` | `transferFrom` above the approved amount, including `list()` without `approve` first |

---

## 3. Marketplace.vy

**Constructor:** `__init__(credit: address, payment: address)`. Both token addresses are passed in at deployment, so tests can plug in a mock or malicious payment token (for the reentrancy test).

**Escrow:** `list()` pulls the credits from the seller with `transferFrom` (the seller must call `approve` on the credit token first) and the marketplace holds them until they are sold or the listing is cancelled. While listed, the seller cannot transfer or retire those credits.

| Function | Who calls it | What it does |
|---|---|---|
| `list(amount: uint256, price: uint256) -> uint256` | credit holder | Moves credits into escrow; returns `listingId`. `price` is TestUSD per credit (18 decimals) |
| `cancel(listingId: uint256)` | seller | Returns unsold credits |
| `buy(listingId: uint256, amount: uint256)` | buyer | One atomic step: TestUSD to seller, credits to buyer. `@nonreentrant` |
| `listings(listingId) -> (seller, amount, price)` | anyone (view) | Public getter; `amount` is what is still for sale |
| `nextListingId() -> uint256` | anyone (view) | Public getter. Listing IDs **start at 1** (0 means “no listing”); the DApp loops from 1 to nextListingId − 1 |

**Price and rounding.** `price` is TestUSD base units per whole credit (10¹⁸ credit units). The buyer pays `cost = (amount * price + 10**18 - 1) // 10**18`, rounded **up**, so the seller never loses a fraction.

Events: `Listed(listingId, seller, amount, price)`, `Sold(listingId, buyer, amount, paid)`, `Cancelled(listingId)`.

Reverts: `not seller`, `not enough listed`, `zero amount`, `payment failed`.

**Which message a test should expect:**

- Buying without enough TestUSD, or without approving TestUSD: the token itself reverts first, so tests expect TestUSD's `insufficient balance` or `insufficient allowance`, not `payment failed`.
- `payment failed` only appears with a non-standard token that returns False instead of reverting. Test it with a mock token.
- `list()` without approving the credits first: the credit token reverts with `insufficient allowance`.
- Reentrancy: the message from `@nonreentrant` depends on the Vyper version, so the reentrancy test only checks that the call reverts and that balances and the listing are unchanged, not the exact message.

## 4. TestUSD.vy

Standard ERC-20 with 18 decimals, plus `mint(to: address, amount: uint256)` (admin only) to hand out test money. Uses the same messages as the credit token: `insufficient balance`, `insufficient allowance`, and `not admin` when anyone other than the admin calls `mint`.

---

## 5. Off-chain files

### risk_scores.csv (from Nhi, read by the verifier screen)

| Column | Type | Meaning |
|---|---|---|
| `report_id` | text | Same ID as in field_reports.csv |
| `risk_score` | float | Higher = more unusual |
| `flag` | 0/1 | 1 = verifier should check closely |
| `flag_rule`, `flag_registry`, `flag_ai` | 0/1 | Which check raised the flag (optional) |

---

## 6. Decisions

### Closed 28/11 (Bảo's Week 4 questions H1–H7)

- **H1 Listing getter:** `listings` and `nextListingId` are public; `Listed` events give the history.
- **H2 Rounding in `buy`:** cost rounded up (formula in section 3).
- **H3 ERC-20 events:** standard `Transfer` on mint, burn and transfer; `Approval` on approve. `CreditsMinted` and `CreditRetired` are extra.
- **H4 Admin rotation:** one-step `transferAdmin` with `AdminChanged`. A two-step handover or multisig is future work.
- **H5 Evidence reuse:** blocked on-chain with `usedEvidence` (`evidence used`). The contract itself now stops three fraud types: duplicate field, duplicate evidence and claims above the cap.
- **H6 Zero area:** `registerField` reverts `zero area`.
- **H7 Canonical field ID:** one `canonical_field_id()` function, used by every script that hashes a field (section 1).

### Closed 19/11

- **DApp screens (Lộc):** every function and event name used in the mock-ups is still valid in this version. No new contract function is needed for Week 3: the list of a cooperative's fields is read off-chain from `FieldRegistered` events.
- **Revert messages (Bảo):** every message in the attack test plan exists here. Row E2 (TestUSD `mint` by a non-admin) now expects `not admin`.
- **Cap (everyone):** keep `MAX_PER_HA` = 6 t CO2e per ha per season. In the v2 dataset the highest honest claim is 4.20 t CO2e per ha, so the cap never blocks an honest report.

If either decision is wrong, reply in the group; the interface stays open until the end of Week 4.

---

## Changelog

- **v0.9 (04/12):** first implementation (`contracts/GreenPaddyCredit.vy`). Small additions: `registerField` also rejects an empty cooperative (`zero address`, after `field exists`); `transfer`/`transferFrom` to the empty address revert `zero address` (burning goes through `retire`); a signature that recovers the empty address always fails `bad signature`; `name()`, `symbol()`, `decimals()` added (GreenPaddy Credit, GPC, 18). Shared Python helpers in `greenpaddy/onchain.py`.
- **v0.8 (01/12):** evidence hash fixed as SHA-256 of the evidence file, passed as bytes32 (matches the generator in Step 2).
- **v0.7 (28/11):** example field ID changed to the canonical form `99999/12/457` and example hashes recomputed; `canonical_field_id()` added to `onchain_example.py`; listing IDs start at 1.
- **v0.6 (28/11):** answers to Bảo's questions H1–H7: listing getters, rounding up in `buy`, standard `Transfer`/`Approval` events, `transferAdmin`, on-chain evidence reuse check (`evidence used`, now check 6 of 8), `zero area`, canonical field ID.
- **v0.5 (19/11):** TestUSD `mint` by a non-admin reverts `not admin` (test E2); open questions closed (section 6).
- **v0.4 (18/11):** field IDs must be cooperative-independent (cadastral plot IDs), otherwise one shared salt does not stop the same plot being registered twice; the real salt lives in `.env`; example values updated.
- **v0.3 (17/11):** second review by Bảo. Added `insufficient allowance`; amount 0 is rejected everywhere (`zero amount`); only the field's cooperative can submit a report (`not cooperative`); minting now requires a matching report (`no report`, `report mismatch`), and the cap moved to `submitReport`; clarified which message tests expect for payment errors and reentrancy.
- **v0.2 (17/11):** answers to Bảo's questions. Credits always go to the registered cooperative, never `msg.sender` (front-running). Check order and its effect on the replay and nonce tests. Marketplace constructor takes both token addresses; listing moves credits into escrow.
- **v0.1 (17/11):** first draft.
