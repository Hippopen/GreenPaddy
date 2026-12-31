# Framing source audit, 24 December 2026

Code/data base: `paper/real-data` at `e421e2ec9792a0df79679903a504fd72bc48336d`. Read-only dependencies: Dat PR54 at `fdc8bb5db550abcab104233211f9a00d1c0b0c3f`; Bao PR55 at `81a03929dba511fc1fc605cd5d95f7084d36179a`. Both PRs are still open; their experiment results are not inserted as approved findings.

| Source | Read and use | Limit |
|---|---|---|
| Vo et al. 2020, DOI 10.3390/cli8060074, publisher HTML | Article methods and scope; real measured baseline records | Supplement Tables S4--S6 read for P-36 on 29/12/2026 (73/73 rows, `P36_FIX_LOG.md`); paper-derived factors cannot be used for out-of-sample screening of the same rows |
| Berkeley VROD landing page | Data purpose and CC BY 4.0 | Live page is v2026-10 and includes six registries; our frozen v2026-02 snapshot is unchanged, covers five, and must retain its own citation metadata |
| Verra 28 Aug 2024 program notice | Rejected 37 projects in China, review concerns and excess issuance | Administrative outcome, not individual farmer intent or field-level fraud truth |
| Verra 25 May 2022 notice | Prohibits tokens based on retired credits; explores immobilization | This page does not name Toucan; the compact table is labelled Verra token notice |
| Ethereum Foundation 17 Jun 2016 DAO notice | Recursive calling vulnerability | No drained-ETH total is asserted |
| EIP-155 | Chain-specific signed transaction domain | Analogy for domain separation, not evidence that GreenPaddy implements EIP-155 for application approvals |
| belenkov2025bridges — N. Belenkov et al., "SoK: A Review of Cross-Chain Bridge Hacks in 2023", arXiv:2501.03423, Jan. 2025, Sect. 4.1.3 (preprint, accessed 27 Dec 2026), https://arxiv.org/abs/2501.03423 | PR #55 commit 56a00aa Ronin bridge theft (five of nine validator signatures; one key held through an unrevoked permission) used in Discussion and Limits | Preprint source (Sect. 4.1.3); replaces the previous pending-postmortem note for Ronin |
| Bao P30 incident draft and Dat review, PR55 | Four-row taxonomy per reviewer: DAO, ETH/ETC, Toucan/Verra, AMS-III.AU; Ronin moved to limits | Not merged; reviewer requests about season mapping, exact-cap placeholders and final-result guards still need owner implementation |

Public source URLs are in the working paper bibliography. The source manifest remains the authority for the frozen datasets. No original raw files, supplement PDF, Can Tho values or locally downloaded registry document packs are added to the repository.

## Gaps retained for P-37 / P-39

- Read selected AWD studies and their management assumptions; complete the blockchain-carbon and anomaly-screening research comparison with primary papers.
- Ronin / PR 55 updated to Bao's commit 56a00aa using belenkov2025bridges (N. Belenkov et al., "SoK: A Review of Cross-Chain Bridge Hacks in 2023", arXiv:2501.03423, Jan. 2025, Sect. 4.1.3, preprint, accessed 27 Dec 2026, https://arxiv.org/abs/2501.03423).
- Reconcile final data cards and the archived VROD v2026-02 author order/citation.
- Keep the Q2a injected labels distinct from Q2b project rejections. Review parent-preserving splits before any performance claim.

## Latest Git scan after the team update

- PR55 remains open at `81a03929dba511fc1fc605cd5d95f7084d36179a`. Dat's issue comment (21 December) was read in full. It requests four incident rows, Ronin in limitations, a labelled strict annual cap versus k-season bounds, and final-output guards for placeholder areas. These points are reflected in the framing draft.
- `nhi/p17-q2a-anomalies` was absent from the repository's full remote branch list on 24 December, its ref and `Data/cards/anomalies.md` returned 404, and no Q2a PR appeared in the latest PR list/search. This is an access/availability finding, not a claim that Nhi has not done the work.
- Team update from Nhi is retained as author-reported: P17--P21 field-level injection on 73 Vo records, 200 seeds; one type x level per set; phantom AWD as unchanged negative control; IF claim/Tier2-ratio/days; injected-set false alarms; temporary year_proxy. No performance value has been copied into Results.
- P20 awaits Loc's project-claim table. P36 real years are source-verified (29/12/2026) and may replace the proxy after Dat's review. E1 factor/SF/formula changes require an owner rerun.
- IDs reserved by the team update: Nhi D33 and R87--R93; Phu's package uses proposed D34 and R94--R96. Recheck before merging.
