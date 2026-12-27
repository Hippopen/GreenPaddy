# P-30: Sources for the attack-incident table (SCFF27, for Phú)

Owner: Nguyễn Xuân Bảo. Reviewer: Lê Thiên Đạt. For Phú's framing section (Sect. 2 or 3). Status: draft, 21/12/2026; updated 27/12/2026 after Đạt's review of PR #55 (four rows; Ronin moved to the limitations).
BibTeX: [`P30_incidents.bib`](P30_incidents.bib). Sources were accessed on 21/12/2026, the Ronin ones on 27/12/2026.

**How the facts were checked.** "Read" means the fact was read on the cited page on the access date.

**Wording rule (lecturer, 21/12).** Never call the Verra rice projects "fraud". Write "rejected after review" or "over-issued per Verra". Verra's notice does not use the word.

## The table

| # | Incident | Date | What happened (checked facts only) | Class | What GreenPaddy does about it | Our evidence | Sources | Checked |
|---|---|---|---|---|---|---|---|---|
| 1 | The DAO | 17 Jun 2016 (attack); 20 Jul 2016 (hard fork) | An attacker used a "recursive calling vulnerability" in The DAO's `split` function to drain ether into a child DAO. Ethereum then hard-forked at block 1,920,000: an irregular state change moved about 12 million ETH from the attacker's and the whitehat DAO contracts into a WithdrawDAO refund contract. | Reentrancy; immutable code fixed only by a fork | GreenPaddyCredit makes no external calls (`_mint` is internal). `credited`, `usedEvidence` and `usedNonces` are written before the mint. Marketplace `buy` and `cancel` are `@nonreentrant`, and `buy` lowers the listing before it calls the tokens. | T4-04: a malicious payment token tries to re-enter and fails | buterin2016dao; buterin2016hardfork | Read |
| 2 | ETH/ETC replay; EIP-155 | Split on 20 Jul 2016; EIP-155 created 14 Oct 2016; active at Spurious Dragon, block 2,675,000 | After the split, a signed transaction was valid on both chains. EIP-155 puts the chain ID into the signed data, so a transaction "work[s] on Ethereum without working on ETC". | Replay of a signature on another chain | The verifier's approval signs `fieldSeasonKey`, `amount`, `evidenceHash`, a one-time `nonce`, `chain.id` and the contract address. The nonce and the evidence hash can each be used once. | T1-03 attack 1 (replay of a used approval) and attack 6 (approval reused on another chain or contract), each also run with 200 Hypothesis cases | eip155; buterin2016hardfork | Read |
| 3 | Toucan and Verra's ban | 25 May 2022 | Toucan's Carbon Bridge v1 required credits to be retired in the Verra registry before they were tokenised. On 25 May 2022 Verra prohibited, "effective immediately", creating instruments or tokens based on retired credits, and said it would explore immobilising credits instead. The same day Toucan advised users to pause bridging until further notice. Verra's notice does not name Toucan. | Double counting across two ledgers (what "retired" means) | GreenPaddy issues credits on-chain at the source, so there is no registry-to-token bridge. `retire` burns the token, so a retired tonne cannot move or be retired again. Limit: if the same field were also credited in another registry, GreenPaddy would not see it. Only the field registry (one cooperative per field) and an off-chain registry check guard against that. | T1-04: 200 random sequences, no reuse of a retired tonne | verra2022tokens; toucan2022response | Read |
| 4 | Verra rejects AMS-III.AU rice projects | 28 Aug 2024 | Verra rejected 37 projects, all in China, that used the CDM rice methodology AMS-III.AU, which Verra had paused and then inactivated in early 2023. Its review found insufficient additionality, projects wrongly classed as small scale, overstated project areas, and too little baseline or project evidence. Verra is seeking compensation for excess issuance, and four VVBs received non-conformity reports. | Over-issuance at the registry (rejected after review) | The 6 t/ha cap per season and the once-per-season rule limit how much one field-season can mint. Limit: the cap uses the registered area, so an overstated area (one of Verra's findings) raises the cap with it. P-32 tests what the cap would have refused on these projects. | P-29/P-31 replay of the 154 real registry rows; P-32 cap test | verra2024rice | Read |

## Short version for the paper (4 rows, about 8 words each)

| Incident (year) | Attack | GreenPaddy check |
|---|---|---|
| The DAO (2016) | Reentrancy drains funds | No external calls in minting; `@nonreentrant` marketplace |
| ETH/ETC split (2016) | Signature replayed on another chain | Chain ID, contract address and one-time nonce signed |
| Toucan / Verra (2022) | Retired credits tokenised again | Native issuance; retiring burns |
| Verra AMS-III.AU (2024) | Over-issuance, rejected after review | 6 t/ha cap per season; once per season (P-32) |

## Ronin (2022): limitations text, not a table row

Ronin was stolen signing keys, which GreenPaddy limits but does not prevent, so it goes in the limitations (Đạt's review of PR #55).

| Fact | Source | Checked |
|---|---|---|
| Five of nine validator signatures were enough. The attacker held five keys: four of Sky Mavis and one of Axie DAO. Axie DAO's permission had never been revoked. | belenkov2025bridges, Sect. 4.1.3 | Read 27/12/2026 |
| Attack on 23 Mar 2022, found on 29 Mar 2022; 173,600 ETH and 25.5 M USDC taken | belenkov2025bridges, Sect. 4.1.3 | Read 27/12/2026 |
| OFAC added an ETH address to the Lazarus Group entry on 14 Apr 2022; the page does not name Ronin | ofac2022lazarus | Read 21/12/2026 |
| The FBI attributed the theft to the Lazarus Group / APT38 | FBI statement, 14 Apr 2022 (`fbi2022` in Phú's bibliography) | Not opened by Bảo: fbi.gov returned 403 on 27/12. Phú's `SOURCE_AUDIT.md` lists it for the attribution. |

**About the source.** `belenkov2025bridges` is an open arXiv preprint (Quantstamp and Zircuit authors), **not peer-reviewed and not the primary source**. Halborn's analysis of 30/03/2022 gives the same 5 of 9, the same four-plus-one split and the same unrevoked allowlist (https://halborn.com/explained-the-ronin-hack-march-2022/). Do not take the date from arXiv 2312.12573: it appears to give 29 May 2022, against 23 March here.

**Text for the limitations (Phú to adapt):**

> One verifier signature is enough to mint. In the 2022 Ronin bridge theft, five of nine validator signatures sufficed, and the attacker held five keys, one of them through a permission that was never revoked~\cite{belenkov2025bridges}. A stolen GreenPaddy verifier key could likewise approve false reports, but only reports a cooperative has published, up to the reported amount and the cap, once per field-season, and the credits go only to the registered cooperative. The admin can revoke the key; nothing revokes it automatically.

Our evidence: T4-07, leaked verifier key (a design limit). With a stolen key the attacker mints nothing without a report and nothing above it, the credits go to the cooperative, and approvals signed before the revocation are refused after it.

## Still to check before submission

1. **Ronin, primary source (optional).** Sky Mavis's own post-mortem (27 Apr 2022) still cannot be opened: roninchain.com returned 404 in a browser on 27/12/2026. It is no longer cited, and no fact rests on it. If someone finds a copy, prefer it to the preprint.
2. **The DAO, amount.** The Foundation's post gives no total for the ether drained (Wikipedia says about 3.6 M ETH). If the paper needs a number, cite an academic source. Atzei, Bartoletti and Cimoli, POST 2017, is the usual one, but it has not been checked here.
3. **Phú's choice of rows.** Row 3 (Toucan and Verra) is not an attack on a contract. Keep it only if the framing is about the system as a whole: accounting across two ledgers.
