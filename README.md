# GreenPaddy

**Blockchain-based carbon credits for low-emission rice in the Mekong Delta, with AI-assisted verification.**

IS355 Blockchain Technology, final project. Group A2 (Carbon Credit), Level 3, Track A (with AI/ML).

> Status: Week 6 final submitted 13/12/2026, release `v2.0-final`; contracts `m2-freeze` (`499c8e6`), results `m3-tests` (`042ae6b`), exploratory additions D28-D30.

### Quick start

- **Install:** three environments, from the repo root: [`requirements.txt`](requirements.txt) (data and ML), [`requirements-chain.txt`](requirements-chain.txt) (chain: Ape, Vyper, Streamlit, plus Foundry's `anvil`) and [`requirements-results.txt`](requirements-results.txt) (tables and figures). Details: [Reproduce the results](#reproduce-the-results).
- **Configure:** copy [`.env.example`](.env.example) to `.env` and fill in the addresses and the salt. `.env` is git-ignored; never commit it ([Deploy](#deploy)).
- **Deploy:** `ape run deploy`, `ape run register_fields`, `ape run mint_testusd` on Anvil or Sepolia ([Deploy](#deploy), [`scripts/deploy.py`](scripts/deploy.py)).
- **Run the DApp:** `streamlit run dapp/app.py`, then choose `local` or `sepolia` in the sidebar ([`dapp/app.py`](dapp/app.py), [Section 13](#13-repository-and-how-to-run)).
- **Run the AI:** `python scripts/run_ml.py --config configs/T1-01.yaml` ([`scripts/run_ml.py`](scripts/run_ml.py)).
- **Demo:** [presentation video with the DApp demo on Sepolia](https://drive.google.com/drive/folders/1DDZUTtjgSJPEg7vHOEByE6CePQaulBcs?usp=drive_link); the scripted end-to-end flow (report, mint, list, buy, retire) is [`scripts/sepolia_flow.py`](scripts/sepolia_flow.py).
- **Deployed on Sepolia** (chain ID 11155111, from [`deployments.json`](deployments.json)):
  - GreenPaddyCredit: [`0xfD9F61229843Cc6684477a3B020beeBd239A5d4B`](https://sepolia.etherscan.io/address/0xfD9F61229843Cc6684477a3B020beeBd239A5d4B)
  - Marketplace: [`0xc6d2fEb425cF306E4da814BFf917A0528d5F5327`](https://sepolia.etherscan.io/address/0xc6d2fEb425cF306E4da814BFf917A0528d5F5327)
  - TestUSD: [`0x23CdB46bEd299df4580A6CDd5e4ad60213064cBb`](https://sepolia.etherscan.io/address/0x23CdB46bEd299df4580A6CDd5e4ad60213064cBb)

### Week 5 results

One line per registered hypothesis (details, sources and manifest rows: [RESULTS_SUMMARY.md](docs/week5/RESULTS_SUMMARY.md)). 11 supported, H1 a sanity check (D30), H3d not supported; T6 partial. Registered measurements are unchanged.

- **H1** Sanity check (after 11/12 feedback, D30; not counted as supported): honest median 1.724–1.751 t/ha in all 5 datasets (target 1.54–4.82).
- **H1b** Supported: Tier 2 closer than Tier 1 in 5/5 datasets.
- **H2a** Supported: recall .712, review share .069 at 5% fraud (targets ≥ .65, ≤ 10%).
- **H2b** Supported: paired F1 difference +.335, 95% CI [.303, .368].
- **H2c** Supported: phantom-AWD Isolation Forest recall .80, Wilson [.66, .89]; rule 0.
- **H2d** Supported: slight-inflation recall .08 (IF/combined), 0 (rule/registry), below .20.
- **H3a** Supported: gas estimate within 50% in 41/41 configurations.
- **H3b** Supported: 44/44 registered T3/T4 checks pass.
- **H3c** Supported: later-mint gas change +0.002% (1 vs 100 earlier mints).
- **H3d** Not supported: 5/8 Sepolia latency medians just below 12 s (11.28–11.49 s); none above 24 s; 80/80 included within 180 s.
- **H3e** Supported: 8/8 issuance attacks blocked; 200/200 replay/domain property cases rejected.
- **H3f** Supported: 0/200 sequences reuse retired credits (baseline 141/200).
- **H3g** Supported: 0.005% gas spread across evidence sizes, 91.9% saving at 1 KB, 0 personal fields on-chain.
- **T6** (DApp end-to-end, no hypothesis) Partial: Anvil 3+3 runs, Sepolia 1 (T6-01); Sepolia repeats open.

Paper: [1_GreenPaddy_IS355_Week5_Report.pdf](docs/week5/1_GreenPaddy_IS355_Week5_Report.pdf) · Deviations from the plan: [results/DEVIATIONS.md](results/DEVIATIONS.md) · Every table and figure: [results/RESULTS_MANIFEST.csv](results/RESULTS_MANIFEST.csv)

### Week 6 (after the lecturer's feedback of 11/12)

Exploratory additions, not pre-registered. The registered results above are unchanged, and none of these feeds a verdict (DEVIATIONS D28-D30).

- **Recall split and field bootstrap (D28):** the registry catches all fraud that the design prevents (duplicate evidence, duplicate field, inflated area: combined recall 1.000, n = 22). On fraud that has to be learned, combined recall is .486 (n = 28): phantom AWD .714, inflated claim .700, slight inflation .022. Resampling the 662 test fields widens the combined-recall interval from [.690, .734] (model seeds only) to [.583, .830]. H2a stays met by its registered rule, but the bootstrap lower bound is below .65.
- **Factor mismatch and cost per tonne (D29):** if the true emission factors are the field-study ones and screening uses Tier 2, the 1.5 rule flags 46.4% of honest reports; with Tier 1 as the truth it flags none, but inflated-claim recall falls from .69 to .19. On-chain cost runs from 26,375 gas per tonne (report, mint and retire; default hardfork) to 134,299 (`amsterdam`, with listing and sale).
- **Contract vs central registry:** a database with the same constraints blocks the same attacks by users. The contract adds that the operator cannot edit, delete, freeze or re-issue records, and anyone can check a retirement. The price: 194,039 gas per field-season (636,339 under `amsterdam`), public areas, amounts and addresses, and no way to correct a registration or cancel fraudulent credits.
- **Prices, GWP and H1 (D30):** US$5/t is a forest-programme payment and US$6.53/t the 2023 average over all voluntary credits; neither is a rice-credit price, so Tier 2 gross income is given as 1.72–1.75 US$/ha per US$/t of credit price, before costs. The AR6 methane GWP of 27 instead of 28 would lower every credit by 3.6% (registered results keep 28). H1 is now a sanity check and is not counted as supported.
- **Next (SCFF27 gates):** G1 27/12/2026 (grouped and temporal splits, arrival-order registry, data card); G2 31/01/2027 (generator variants, independent proxy, calibration, net MRV economics); G3 21/02/2027 (contract and formula cap); G4 01/03/2027.

Paper: [Group1_GreenPaddy_IS355_Week6_Report.pdf](docs/week6/Group1_GreenPaddy_IS355_Week6_Report.pdf) · Week 6 sources and contributions: [docs/week6/](docs/week6/)

Presentation video (with the DApp demo on Sepolia): <https://drive.google.com/drive/folders/1DDZUTtjgSJPEg7vHOEByE6CePQaulBcs?usp=drive_link>

---

## Contents

1. [The project in one minute](#1-the-project-in-one-minute)
2. [Key ideas explained](#2-key-ideas-explained)
3. [How the system works](#3-how-the-system-works)
4. [What we build](#4-what-we-build)
5. [The data](#5-the-data)
6. [The AI check](#6-the-ai-check)
7. [The smart contracts](#7-the-smart-contracts)
8. [Research questions](#8-research-questions)
9. [Scope](#9-scope)
10. [Plan and timeline](#10-plan-and-timeline)
11. [Team and roles](#11-team-and-roles)
12. [Lecturer feedback and our response](#12-lecturer-feedback-and-our-response)
13. [Repository and how to run](#13-repository-and-how-to-run)
14. [Limitations](#14-limitations)
15. [Main sources](#15-main-sources)
16. [FAQ](#16-faq)

---

## 1. The project in one minute

**The problem.** Flooded rice fields release methane, a gas that heats the planet much more than CO2. In Vietnam, rice produces about 60% of agricultural greenhouse gas emissions. Farmers can cut methane by about a third by draining their fields a few times per season (called AWD), but they earn nothing extra for the effort, so few do it. Carbon credits could pay them, but credits are easy to count twice or resell after they have been used.

**Our solution.** GreenPaddy turns each tonne of avoided pollution into a digital carbon credit that companies can buy:

1. A rice cooperative reports how much methane its fields avoided.
2. An AI flags reports that look suspicious.
3. A human verifier checks the report and signs an approval.
4. A smart contract creates (mints) the credits, but only once per field per season.
5. A company buys the credits and the farmers get paid.
6. When the company uses the credits, they are destroyed (burned), so nobody can sell them again.

**In one sentence:** GreenPaddy pays Mekong Delta farmers for the methane they don't emit, and every tonne is screened by AI, signed by a verifier, counted once on-chain, and burned when used.

---

## 2. Key ideas explained

| Term | Plain meaning |
|---|---|
| **Methane (CH4)** | A greenhouse gas made by bacteria in flooded rice fields |
| **AWD** | Alternate wetting and drying: draining the field a few times per season to cut methane |
| **Carbon credit** | A certificate proving 1 tonne of CO2-equivalent was avoided. Vietnamese: *tín chỉ carbon* (not *tín dụng*) |
| **Retire** | Using a credit to offset your own pollution. The credit is cancelled forever |
| **MRV** | Measurement, Reporting and Verification: proving the reduction really happened |
| **Blockchain** | A shared record book kept by many computers; past entries cannot be secretly changed |
| **Smart contract** | A program on the blockchain that enforces the rules automatically |
| **Token (ERC-20)** | A standard digital unit. In GreenPaddy, 1 token = 1 tonne CO2e |
| **Mint / burn** | Create tokens / destroy tokens |
| **Digital signature (ECDSA)** | Proof that a message came from a specific private key. How the verifier approves a report |
| **Hash** | A unique fingerprint of data. Change one letter and the fingerprint changes |
| **Testnet (Sepolia)** | A practice copy of Ethereum with free test money |
| **Gas** | The small fee every blockchain transaction costs |
| **Isolation Forest** | An AI method that spots unusual data points |

**An analogy:** think of concert tickets. Each field-season is one seat, so only one ticket can ever be printed for it. The verifier is the box office, checking the seat is real before printing. The AI is the security guard spotting fake-looking requests. Retiring a credit is tearing the ticket at the door.

---

## 3. How the system works

```mermaid
flowchart TD
    F[Cooperative] -->|report + evidence hash| A[AI check<br/>Isolation Forest]
    A -->|risk score| V[Verifier<br/>signs approval]
    V -->|signed approval| C[GreenPaddyCredit.vy<br/>Sepolia]
    C -->|mint tokens, once per field-season| F
    F -->|list credits| K[Marketplace.vy]
    B[Buyer company] -->|pay TestUSD| K
    K -->|credits| B
    B -->|retire = burn| C
    C -->|event logs| D[Streamlit DApp + dashboard]
```

**One season, step by step:**

1. The admin registers a field (as a salted hash, never names or coordinates).
2. The cooperative drains its fields during the season (about 100 days).
3. It uploads evidence (water-level logs, photos) and submits a report with the evidence hash.
4. The AI scores the report. Normal reports pass quietly; odd ones get flagged.
5. The verifier reviews the report and the risk score, then signs an approval.
6. The contract checks the signature and that this field-season was never credited, then mints the tokens.
7. The cooperative lists its credits on the marketplace.
8. A company buys them with TestUSD; money goes to the cooperative, credits to the buyer, in one transaction.
9. The company retires the credits: tokens are burned and a public `CreditRetired` record stays forever.

Only the smart contracts run on-chain. The AI and the evidence files stay off-chain, because running AI or storing photos on a blockchain would be far too expensive.

---

## 4. What we build

The course requires 5 components. Here is how GreenPaddy covers each one:

| Required component | GreenPaddy |
|---|---|
| **Blockchain** | Vyper contracts on the Ethereum Sepolia testnet; ERC-20 credit token; TestUSD test stablecoin |
| **Smart contract** | Signed minting, one issuance per field-season, retirement by burning, fixed-price marketplace |
| **Data and analytics** | Dashboard built from on-chain event logs; RQ1 income range |
| **AI / ML** | Isolation Forest fraud screening compared with a rule and registry checks (RQ2) |
| **DApp** | Streamlit app with screens for cooperatives, verifiers and buyers |

**Tech stack:** Python 3.10+, Vyper 0.4.3, Ape Framework, web3.py, pandas, scikit-learn, pytest, Streamlit, Sepolia, a local test chain (Anvil).

---

## 5. The data

Real field-level reports and fraud cases are not public, so we **simulate** them from official methods and real weather. The report must always say the data is simulated.

**How a credit amount is calculated (Equation 1):**

```
ΔE = EF × (1 − SFw) × t × GWP / 1000
```

| Symbol | Meaning | Value | Source |
|---|---|---|---|
| ΔE | Avoided emissions per hectare per season | tonnes CO2e | result |
| EF | Daily methane under continuous flooding | 1.95 / 1.83 / 2.20 kg CH4/ha/day (early / mid / late season, South) | Nguyen et al. (2026), Vietnam's national Tier 2 factors |
| SFw | Water-regime scaling factor | 1.00 flooded, 0.71 single drainage, 0.55 multiple drainage | IPCC 2019 Refinement, Eq. 5.1 |
| t | Season length | about 100 days | RiceAtlas, Nguyen et al. |
| GWP | Global warming potential of methane | 28 | IPCC AR5 |

Result: about **2.3–2.8 t CO2e per hectare per season**. A Mekong field study measured about 4.8–5.2, so our estimates are **conservative** (we under-credit rather than over-credit).

**Real data used:** daily rainfall (ERA5 reanalysis, via the free Open-Meteo API) for 8 Mekong Delta sites, 2019–2025. Heavy rain makes drainage harder, so honest fields achieve smaller reductions in wet seasons.

**Fraud types (labelled, about 5% of reports):**

| Fraud type | What the cheater does | What reveals it |
|---|---|---|
| `inflated_claim` | Claims 1.6–3× the real reduction | Claim far above the formula |
| `phantom_awd` | Field stayed flooded, but claims full drainage | Few water logs; wet season |
| `duplicate_evidence` | Reuses another report's evidence files | Same evidence hash |
| `inflated_area` *(new)* | Reports a bigger area than registered | Reported area > registered area |
| `slight_inflation` *(new)* | Claims only 10–20% too much | Hard: stays under the rule threshold |
| `duplicate_field` *(new)* | Two cooperatives claim the same field in one season | Same field-season key |

The three *new* types answer the lecturer's comment that fraud must be harder than "numbers above the formula".

**Data structure (generator v2, Week 3):** cooperatives → fields (each with a registered area) → one report per field per season, about 5,000 reports. Every setting is listed in the data settings table.

---

## 6. The AI check

- **Model:** Isolation Forest (unsupervised). It never sees the fraud labels while learning; labels are only used to score it.
- **Split:** 60% train, 20% validation, 20% test. The `contamination` setting is chosen on the validation set; final numbers come from the test set only.
- **Features:** area, season length, drainage events, season rainfall, water-log entries, claim per hectare, claim vs formula, area ratio, logs per day. Never the label, fraud type, report ID or evidence hash.
- **Compared detectors:**
  1. Isolation Forest
  2. Rule: flag any claim above 1.5× the formula
  3. Registry checks: duplicate evidence hash, duplicate field-season, area above registered
  4. All combined
- **Measured per fraud type:** precision, recall and F1, plus the share of reports a verifier must check by hand.
- **The AI never mints anything.** It only points the human verifier at reports worth checking.
- **Optional (Phase 2):** an XGBoost regressor that predicts each field's expected reduction.

Week 3 results per fraud type are in `docs/week3/` (Nhi's Week 3 report). One honest finding: **no detector catches `slight_inflation`** (recall 0 for all four), because a 10–20% overstatement stays within normal field-to-field variation. Catching it would need independent evidence such as satellite or sensor data, so we report it as a limitation.

---

## 7. The smart contracts

**On-chain data:**

| Item | Type | Purpose |
|---|---|---|
| `fieldSeasonKey` | bytes32 | Unique key for one field in one season |
| `amount` | uint256 | Credits minted (1 token = 1 t CO2e, 18 decimals) |
| `evidenceHash` | bytes32 | Fingerprint of the evidence files |
| `verifier` | address | Who approved (recovered with `ecrecover`) |
| `usedNonces` | HashMap[bytes32, bool] | Each approval can be used once (no replay) |
| `credited` | HashMap[bytes32, bool] | Each field-season can be minted once |
| `CreditRetired` | event (buyer, amount, beneficiary) | Permanent public proof of retirement |

**Privacy (salted hash):** `fieldHash = keccak256(salt + ":" + fieldId)` and `fieldSeasonKey = keccak256(abi_encode(fieldHash, season))`. The salt is **one secret for the whole registry**, stored in `.env` and never committed. The field ID must identify the physical plot independently of the cooperative (cadastral map sheet + parcel number). With a per-cooperative salt, or IDs carrying a cooperative prefix, the same plot could be registered twice and slip through.

**What the verifier signs:** fieldSeasonKey, amount, evidenceHash, nonce, chain ID and contract address together. Changing any of them invalidates the signature.

**Attacks our tests must prove are blocked:** double issuance, replayed signature, signature reused on another chain or contract, fake verifier, tampered amount, same field claimed by two cooperatives, resale after retirement, reentrancy in the marketplace, buying without funds.

**Known trust point:** there is a single verifier key, which could collude with a cooperative. Today's mitigations: AI flags, public approval events, key revocation. A 2-of-3 verifier signature scheme is future work.

---

## 8. Research questions

| RQ | Question | How we answer it |
|---|---|---|
| **RQ1** | How many credits and how much income can one hectare earn per season? | Credit range (2.3–2.8 vs 4.8–5.2 t) × at least 2 sourced credit prices |
| **RQ2** | Does the AI catch false claims that a simple rule misses, and how many reports still need a human? | Precision, recall, F1 per fraud type; manual-review share; sensitivity runs |
| **RQ3** | What does each blockchain action cost, and do tests prove cheating is blocked? | Gas per mint, sale and retirement on Sepolia; attack tests |

---

## 9. Scope

| We will build | We will not build |
|---|---|
| Credit token: signed minting, one issuance per field-season, transfer, retirement | Real field measurements or satellite checks |
| Fixed-price marketplace with TestUSD | Certification under Verra, Gold Standard or a national registry |
| Simulated dataset with 6 fraud types and real rainfall | Real money or mainnet deployment |
| Isolation Forest vs rule vs registry checks | 2-of-3 verifier signatures (future work) |
| Streamlit DApp and dashboard | Credit price forecasting |
| pytest suite and Sepolia deployment | A professional audit or a mobile app |

---

## 10. Plan and timeline

Dates up to 16/12/2026 are actual; later dates are the course deadlines.

| Phase | When | Goal | Main deliverables | Targets |
|---|---|---|---|---|
| **0. Proposal** | Weeks 1–2 | Topic and proposal | Proposal, registration, dataset v1 | Done |
| **1. Week 3 sprint** | 16–20/11/2026 | Answer the lecturer's feedback | Week 3 report, generator v2, AI results per fraud type, on-chain table, test plan, mock-ups | T1–T5, done |
| **2. Build** | Week 4 – 07/12/2026 | Every part works on a local chain | Contracts + tests, final model, DApp v1, dashboard v1; tags `m1-impl` and `m2-freeze` (07/12) | T6, T7, done |
| **3. Integrate and test** | 07–09/12/2026 | Full flow on Sepolia; registered tests | Sepolia deployment and flow, T1–T7 results, tag `m3-tests` (09/12) | T8–T11 |
| **4. Report and defense** | Week 5 – Week 7 | Submit, revise and defend | Week 5 report 09/12/2026 (`v1.0-report`); final report 13/12/2026 (`v2.0-final`); presentation by video 16/12/2026 | T12 |

**Targets:**

| ID | Target | Deadline | Status |
|---|---|---|---|
| T1 | Week 3 progress report submitted | 20/11/2026 | Done 20/11/2026 |
| T2 | Harder, realistic dataset (6 fraud types, settings table) | 18/11/2026 | Done 18/11/2026 (generator v2) |
| T3 | Honest AI evaluation (split, per-type results) | 18/11/2026 | Done 18/11/2026 (60/20/20 split, per-type results) |
| T4 | On-chain design fixed | 18/11/2026 | Done 19/11/2026 (interfaces v0.5); contracts frozen at `m2-freeze` 07/12/2026 |
| T5 | Fair, agreed roles | 16/11/2026 | Done by 19/11/2026 (roles in Section 11) |
| T6 | Contracts work on a local chain | 07/12/2026 | Done 07/12/2026 (`m1-impl`; 44/44 registered checks on Anvil) |
| T7 | DApp v1 works locally | 08/12/2026 | Done 08/12/2026 (T6 runs on Anvil, 3+3) |
| T8 | Full flow on Sepolia | 18/12/2026 | |
| T9 | RQ1 answered | 18/12/2026 | |
| T10 | RQ2 answered | 18/12/2026 | |
| T11 | RQ3 answered | 18/12/2026 | |
| T12 | Final deliverables submitted and defended | 18/12/2026; defense Week 7 | |

The full task list (49 tasks with IDs, deadlines, hours and owners) is in `GreenPaddy_Project_Plan.xlsx`.

---

## 11. Team and roles

| Member | Role | Focus |
|---|---|---|
| Lê Thiên Đạt (leader) | Role 1: blockchain lead | Credit contract, coordination, integration, final submission |
| Nguyễn Xuân Bảo | Role 2: marketplace, testing, deployment | Marketplace + TestUSD, all tests, Sepolia, RQ3 |
| Nguyễn Thanh Lộc | Role 3: DApp developer | Streamlit screens, wallet connection, demo video |
| Nguyễn Thị Quỳnh Nhi | Role 4: data and AI | Generator, Isolation Forest, RQ1 and RQ2 |
| Huỳnh Lê Đức Phú | Role 5: research, dashboard, report editor | Related work, dashboard, report assembly, slides |

Each role is about 36–40 hours over the project and includes coding work. Each member has a role brief and a Week 3 work plan (Word files).

**Reviewer pairs this week:** Bảo reviews Đạt, Đạt reviews Bảo and Phú, Phú reviews Lộc, Lộc reviews Nhi.

**Team rules:** update your task status weekly; say so the same day if you're blocked for more than a day; every task needs a reviewer before it counts as done; never commit private keys or `.env`.

---

## 12. Lecturer feedback and our response

The lecturer praised the Vietnamese context, the clear formula and calibration check, the contract design, the baselines and the role split.

| Comment | Priority | Our response | Tasks |
|---|---|---|---|
| Data and fraud are self-made; add harder fraud types; report per type | High | 3 new fraud types; results per fraud type | W3-03, W3-04, W3-07 |
| State data parameters; train/validation/test split | High | Settings table; 60/20/20 split; contamination on validation | W3-05, W3-06 |
| RQ1 as a range with a credit price | Medium | Income table with sourced prices | W3-15, I-07 |
| Single verifier key is a trust point | Medium | Risk paragraph; 2-of-3 as future work | W3-11 |
| Field IDs could identify farmers | Medium | Salted hash with one registry salt | W3-09, B-01 |
| Add a peer-reviewed dMRV or fraud paper | Week 3 | Lovell (2019), ISPRS IJGI | W3-14 |
| AI vs rule per fraud type + manual-review share | Week 3 | Results table | W3-07, I-05 |
| On-chain data table | Week 3 | Table with all 6 items | W3-08 |
| Explain the dataset in more detail | Week 5 | Paper §4.1 Dataset | Nhi's dataset section (R51) |
| Price sources and H1 | Week 6 (11/12) | Forest-payment and all-credit prices named; income per US$/t; H1 a sanity check. Week 6 paper §5.2 and the verdict table | D30 |
| How much recall is structural; how many honest reports are flagged | Week 6 (11/12) | Recall by group and type; honest reports flagged per 1,000. Week 6 paper §5.2 | D28 (R56–R62) |
| Uncertainty beyond the model seeds | Week 6 (11/12) | Field bootstrap beside seed-only intervals. Week 6 paper §5.2; grouped/year splits at SCFF27 G1 | D28 |
| Formula and factor circularity | Week 6 (11/12) | True-versus-screening factor matrix. Week 6 paper §6.2; calibration at G2 | D29 (R66–R70) |
| Fair comparison with a central registry; trusted admin | Week 6 (11/12) | Same-constraint threat comparison, including an admin minting for phantom fields. Week 6 paper §6.3; baseline and cap at G3 | Bao (#47, #50) |
| Gas per tonne, GWP and MRV economics | Week 6 (11/12) | Gas/t at 1, 5 and 20 gwei; GWP 27 vs 28 sensitivity; income per unit price. Week 6 paper §5.2 and §6.2; net MRV at G2 | D29, D30 |
| Arrival order, cleaner generator, independent proxy | Week 6 (11/12) | Kept as limitations; frozen data and contracts unchanged. SCFF27 G1 (E3) and G2 (E4, E6, E7) | Planned |
| Salt privacy; course-only detail | Week 6 (11/12) | HMAC or internal-ID option; DApp and latency one paragraph each. Week 6 paper §6.4, §5.4, §5.5 | D30 |

The full 11/12 response table is in §4.3 of the Week 6 paper (R71).

---

## 13. Repository and how to run

**Planned folders:**

```
greenpaddy/
├── contracts/     Vyper contracts (credit token, marketplace, TestUSD)
├── tests/         pytest suite, including attack tests
├── scripts/       deployment scripts (Ape)
├── Data/          generate_reports.py, field_reports.csv, rainfall_cache.csv
├── dapp/          Streamlit app and dashboard
└── docs/          reports, week 3 material, interfaces.md
```

**Generate the dataset (Anaconda Prompt):**

Run everything from the **repo root**, not from inside `Data/`:

```bash
conda create -n greenpaddy python=3.11 -y
conda activate greenpaddy
conda install pandas numpy requests scikit-learn -y
cd /d "path\to\GreenPaddy"
python Data/generate_reports.py
python scripts/evaluate_detectors.py
```

- The generator writes `Data/field_reports.csv` and reuses the real rainfall in `Data/rainfall_cache.csv`.
- Same seed (42) + same rainfall cache = a byte-identical dataset for everyone.
- `evaluate_detectors.py` reads `Data/field_reports.csv` and produces the detection results per fraud type.
- For all options: `python Data/generate_reports.py --help`.

### Deploy

Contracts, deploy scripts and tests run in environment 2 (`requirements-chain.txt`: Ape 0.8.55 with Vyper 0.4.3 and Foundry's Anvil). Run every command from the repo root with that environment active. Copy `.env.example` to `.env` and fill in the addresses and the salt. `.env` is git-ignored: never commit it, and never paste a key into a command.

The scripts read their settings from the environment, so load `.env` first in each new terminal: `set -a; . ./.env; set +a` in bash, or in PowerShell:

```powershell
foreach ($l in Get-Content .env) { if ($l -match '^\s*([A-Za-z_]\w*)\s*=\s*(.*)$') { Set-Item "env:$($Matches[1])" $Matches[2].Trim().Trim('"') } }
```

| Script | Does | Reads from `.env` |
|---|---|---|
| `scripts/deploy.py` | Deploys TestUSD, GreenPaddyCredit and Marketplace(credit, payment), trusts the verifier, writes `deployments.json` | `VERIFIER_ADDRESS`, `DEPLOYER_ALIAS` (Sepolia) |
| `scripts/register_fields.py` | Registers the fictional plots of `configs/demo_fields.yaml` to the cooperative; prints only hashes | `GREENPADDY_SALT`, `COOPERATIVE_ADDRESS` |
| `scripts/mint_testusd.py` | Mints 1,000 TestUSD to the demo buyer | `BUYER_ADDRESS` |
| `scripts/sepolia_flow.py` | One end-to-end flow in 7 transactions, each logged to `results/logs/<network>_flow.csv` (see below) | `COOP_ALIAS`, `BUYER_ALIAS`, `VERIFIER_KEY`, `GREENPADDY_SALT` |

**Anvil (local):**

```bash
ape compile
anvil                                                    # terminal 1: leave it running

# terminal 2
set -a; . ./.env; set +a
ape run deploy --network ethereum:local:foundry
ape run register_fields --network ethereum:local:foundry
ape run mint_testusd --network ethereum:local:foundry
ape run sepolia_flow --network ethereum:local:foundry    # optional rehearsal of the Sepolia flow
streamlit run dapp/app.py                                # the DApp reads deployments.json
```

On Anvil the deployer is Anvil's first account unless `DEPLOYER_ALIAS` is set. A fresh Anvil always gives the same contract addresses. Without `COOP_ALIAS`/`BUYER_ALIAS`, the flow uses the Anvil accounts at `COOPERATIVE_ADDRESS` and `BUYER_ADDRESS`, so set those to Anvil test accounts for a rehearsal.

**Sepolia:**

```bash
ape accounts import deployer          # once per machine and wallet: paste the wallet's key when asked
ape accounts import coop              # and choose a passphrase; Ape keeps the key encrypted in ~/.ape
ape accounts import buyer
set -a; . ./.env; set +a              # DEPLOYER_ALIAS=deployer, COOP_ALIAS=coop, BUYER_ALIAS=buyer, SEPOLIA_RPC_URL set
export WEB3_PROVIDER_URI="$SEPOLIA_RPC_URL"
ape run deploy --network ethereum:sepolia:node
ape run register_fields --network ethereum:sepolia:node
ape run mint_testusd --network ethereum:sepolia:node
ape run sepolia_flow --network ethereum:sepolia:node
git add deployments.json results/logs/sepolia_flow.csv && git commit -m "Sepolia deployment and flow log"
```

- Ape asks for the passphrase before it signs anything. Apart from `VERIFIER_KEY` (below), the scripts never see a key, and they print none.
- `COOPERATIVE_ADDRESS` and `BUYER_ADDRESS` must be the addresses of the `coop` and `buyer` accounts. Both wallets need a little Sepolia ETH for gas (the flow checks before it sends).
- `deploy.py` refuses Sepolia while tracked files are modified, so `deployments.json` names the exact commit. It also refuses to replace an existing Sepolia entry unless `GREENPADDY_REDEPLOY=1` is set.
- Without `WEB3_PROVIDER_URI`, Ape picks a public Sepolia RPC.

**End-to-end flow (`scripts/sepolia_flow.py`, W5-23):** 25 t on the first demo field, 2026 early season:

1. The coop calls `submitReport`. The evidence hash is the SHA-256 of `docs/week5/demo/water_log_demo.csv`, a fictional water log.
2. The coop calls `approveAndMint` with the verifier's signature from `greenpaddy/onchain.py`, using the chain ID and credit address in `deployments.json`.
3. The coop approves the marketplace and lists the 25 t at 6.53 TestUSD/t.
4. The buyer approves 163.25 TestUSD and buys the 25 t.
5. The buyer retires them for "Company X 2026".

Each transaction waits for its receipt and, on Sepolia, one more block before the next step, so every node behind a load-balanced public RPC sees the new state. If a gas estimate still fails before anything is sent, it is retried twice, 15 s apart. Each transaction appends a row to `results/logs/sepolia_flow.csv` (`local_flow.csv` on Anvil), including failed attempts:

`tx_hash, function, block, gas_used, status, timestamp, contract, network, git_commit`

`timestamp` is the block time in UTC.

- `VERIFIER_KEY` is the verifier wallet's private key, in `.env` only. The script uses it in memory to sign the approval, and never prints or writes it.
- Before sending anything, the script checks that:
  - no tracked file is modified;
  - `deployments.json` matches the chain;
  - the verifier is trusted, and the field is registered to `coop`;
  - the flow has not already completed on this deployment;
  - the buyer has the TestUSD, and both wallets have ETH.
- On Sepolia it shows the plan and asks once. Each account that still has to send then asks for its passphrase once and signs this run's transactions without further prompts (Ape autosign, switched off when the script ends).
- **If a run stops part-way, run the same command again.** The flow runs once per deployment. The script reads from the chain which steps are already done and sends only the rest, appending their rows to the same log. The failed attempt's row stays in the log.

**`deployments.json`** (repo root) has one entry per network, in the shape `dapp/deployments.example.json` describes. It holds public data only:

```json
{
  "sepolia": {
    "chain_id": 11155111,
    "start_block": 0,
    "git_commit": "abc1234",
    "deployer": "0x…",
    "verifier": "0x…",
    "GreenPaddyCredit": "0x…",
    "TestUSD": "0x…",
    "Marketplace": "0x…"
  }
}
```

`start_block` is the block of the first deployment transaction; the DApp reads events from there. The `local` entry also has `"rpc": "http://127.0.0.1:8545"`. The Sepolia RPC URL stays in `.env`.

**DApp on Sepolia (T6-01, W5):**

```bash
streamlit run dapp/app.py    # choose "sepolia" under Network in the sidebar
```

- The DApp loads `.env` itself. It needs `SEPOLIA_RPC_URL` and the signing keys `COOPERATIVE_PRIVATE_KEY`, `BUYER_PRIVATE_KEY` and `VERIFIER_PRIVATE_KEY`. It takes contract addresses from the `sepolia` entry of `deployments.json` and never shows a key.
- Run once on chain 11155111: plot `99999/12/457`, 25 t at 6.53 TestUSD/t, retired for "Company X 2026". A first report for season 20262 was refused at `approveAndMint` with `evidence used` and stays pending on-chain, so the run used season 20263 (2026 late) with a new evidence file.
- 7 confirmed transactions, blocks 12,300,673–12,300,752, 1,778,319 gas in total. `approveAndMint` was sent from the coop wallet with the verifier's signature. T6-02 has not been run on Sepolia.
- Screenshots: `docs/week5/loc/evidences/T6-01_sepolia/`. Full tx hashes: `docs/week5/loc/dapp_hashes_supp.tex`.

**Tests:** `ape test tests/ -s` runs everything on a fresh Anvil, including `tests/test_deploy_flow.py`. That file:
- runs the deploy, register and mint scripts, then report → approval → mint → list → buy → retire;
- runs `sepolia_flow.py` on Anvil, including its refusals, a re-run after a stop, and the retry of a failed gas estimate.

### Reproduce the results

**Setup:** three Python environments, each from the repo root:

| Environment | Install | Used for |
|---|---|---|
| 1. Data and ML | `python -m venv .venv` then `.venv/Scripts/python -m pip install -r requirements.txt` (pinned) | dataset generation and the ML runs (`scripts/run_ml.py`) |
| 2. Chain | `requirements-chain.txt` (Ape, Vyper, web3, Streamlit; see its header) + Foundry's `anvil` | contracts, tests, gas and Sepolia scripts, the DApp |
| Tables and figures | `pip install -r requirements-results.txt` (or environment 1) | `make results` |

**Frozen code:** every final run uses the contracts and shared code of the annotated tag **`m2-freeze`** (commit `499c8e6`, 07/12/2026). `git checkout m2-freeze` gives that state. Scripts added after the freeze change no contract or `greenpaddy/` file (DEVIATIONS D10, D12, D23).

**Rebuild every table and figure** from `results/raw/`:

```bash
make results                     # Windows without GNU make: mingw32-make results
make results PY=.venv/Scripts/python   # pick the Python to use
```

- Tables go to `results/tables/` (`.csv` and `.tex`), figures to `results/figures/` (`.pdf` for the paper, `.png` at 300 dpi). The `Makefile` lists one line per output.
- The raw files come from the run scripts named in the `Makefile` header and in `results/RESULTS_MANIFEST.csv`. `make` does not re-run experiments or send transactions.
- On another machine, the ML `.csv` tables can differ in the last floating-point digit (about 1e-16). The `.tex` tables are identical.

**Where the results are described:**

- `results/RESULTS_MANIFEST.csv`: one row per table, figure or raw file (`R1`, `R2`, ...), with its source data, command, commit and date.
- `results/DEVIATIONS.md`: every change from the registered plan (`D01`, `D02`, ...), with the reason and the effect on the results.
- `docs/week5/RESULTS_SUMMARY.md`: verdict and key numbers for each hypothesis, and each deviation in one line.

**Deployed on Sepolia** (chain ID 11155111; contracts from `499c8e6`; first deployment block 12,287,401; source: the `sepolia` entry of `deployments.json`):

| Contract | Address |
|---|---|
| GreenPaddyCredit | [`0xfD9F61229843Cc6684477a3B020beeBd239A5d4B`](https://sepolia.etherscan.io/address/0xfD9F61229843Cc6684477a3B020beeBd239A5d4B) |
| Marketplace | [`0xc6d2fEb425cF306E4da814BFf917A0528d5F5327`](https://sepolia.etherscan.io/address/0xc6d2fEb425cF306E4da814BFf917A0528d5F5327) |
| TestUSD | [`0x23CdB46bEd299df4580A6CDd5e4ad60213064cBb`](https://sepolia.etherscan.io/address/0x23CdB46bEd299df4580A6CDd5e4ad60213064cBb) |

The trusted verifier is `0xd30157b96BB5C3D5a13574E1a267af5e1B80B78B`. These contracts hold test tokens only.

**Run the DApp** (environment 2):

```bash
streamlit run dapp/app.py        # pages: Cooperative, Verifier, Buyer, Dashboard
```

- Choose `local` or `sepolia` under Network in the sidebar. The DApp reads the contract addresses from `deployments.json` and loads `.env` itself.
- Reading on Sepolia needs only `SEPOLIA_RPC_URL`. Sending from a page needs that role's `*_PRIVATE_KEY` in `.env` (names in `.env.example`); the DApp never shows a key.
- If the RPC has pruned old event logs, the DApp and Dashboard show events from the last `DAPP_LOG_LOOKBACK_BLOCKS` blocks (default 9000) and say so on the page.
- For a local run, start `anvil` and run the deploy, register and mint scripts first (Anvil block above).

**Project documents:**

| File | What it is |
|---|---|
| `GreenPaddy_IS355_Proposal_DRAFT.docx` | The reviewed proposal |
| `GreenPaddy_Project_Plan.xlsx` | Targets, timeline, 49 tasks, owners, workload |
| `GreenPaddy_Role1–5_*.docx` | Role briefs |
| `GreenPaddy_Week3_<name>.docx` | Each member's Week 3 work plan |

---

## 14. Limitations

We state these openly in the report:

- **Simulated data.** It shows the system and method work under realistic conditions; it does not measure real fraud rates or real-farm accuracy.
- **Not certified credits.** Field-level estimates like ours do not meet Verra or Gold Standard requirements. GreenPaddy credits are a demonstration.
- **Testnet only.** Vietnam does not expect rice credit sales before 2027–28.
- **Single verifier key.** A central trust point; 2-of-3 signatures are future work.
- **The AI cannot catch everything.** A careful cheater with realistic numbers can pass: in our tests, slight over-claiming of 10–20% was caught by none of the checks. Independent data such as satellite images would be needed.

---

## 15. Main sources

- C. Nguyen et al., "Quantifying methane emissions from rice cultivation in Vietnam: A site-level evaluation of IPCC Tier 1–3 approaches for inventory design," *Environmental Challenges*, vol. 23, 101524, 2026. doi:10.1016/j.envc.2026.101524
- A. Sipthorpe et al., "Blockchain solutions for carbon markets are nearing maturity," *One Earth*, vol. 5, no. 7, pp. 779–791, 2022. doi:10.1016/j.oneear.2022.06.004
- R. J. Lovell, "Identifying Alternative Wetting and Drying (AWD) Adoption in the Vietnamese Mekong River Delta: A Change Detection Approach," *ISPRS Int. J. Geo-Inf.*, vol. 8, no. 7, 312, 2019. doi:10.3390/ijgi8070312
- N. Atzei, M. Bartoletti and T. Cimoli, "A survey of attacks on Ethereum smart contracts (SoK)," POST 2017, LNCS 10204, pp. 164–186.
- F. T. Liu, K. M. Ting and Z.-H. Zhou, "Isolation forest," IEEE ICDM 2008, pp. 413–422.
- IPCC, *2019 Refinement to the 2006 IPCC Guidelines*, Vol. 4, Ch. 5 (Section 5.5, rice cultivation).
- Verra, "Verra addresses crypto instruments and tokens," 2022 (the Toucan lesson: retired credits must not live on as tokens).

The full IEEE reference list (24 sources) is in the proposal.

---

## 16. FAQ

**Why do we need a blockchain? Couldn't a database do this?**
A database would work, but everyone (farmers, verifiers, buyers, a future exchange) would have to trust whoever runs it. The blockchain makes every credit public and makes double counting and resale after use impossible, without a single trusted operator.

**Is the data real?**
The rainfall is real. The field reports are simulated from Vietnam's official emission factors and the IPCC method, because real reports are not public. Our honest claims fall inside published real-world ranges.

**What exactly does the AI do?**
It gives each report a risk score so the verifier knows which ones to check closely. It never creates or blocks credits on its own.

**Who buys the credits, and what do they get?**
A company that wants to offset its pollution. After retiring the credits it gets no tokens back, but a permanent public record it can show in its sustainability report.

**What happens to the farmer?**
The cooperative receives the payment when its credits are sold. That is the incentive to drain fields and cut methane.

**Can these credits be sold today?**
No. This is a research prototype on a testnet. Vietnam expects rice credit sales from 2027–28 at the earliest.

## Week 6 paper revision (12 December 2026)

The course revision is in [docs/week6/phu](docs/week6/phu/README.md), with the lecturer-feedback response and exploratory D28--D30 additions. The prior Week 5 PDF/release remains historical. The owner PRs (#46, #47, #48, #50) are merged, and the final PDF is released as `v2.0-final` (13/12/2026).
