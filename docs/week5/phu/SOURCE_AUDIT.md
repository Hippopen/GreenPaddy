# W5-11 / W5-12 source audit

Prepared by Huynh Le Duc Phu, 5 December 2026. Text is a draft for Dat's review. No final experimental result or performance gain is asserted in Sections 1--2 or the status update.

## Literature and specification checks

| BibTeX key | Verified primary source | Use / scope |
|---|---|---|
| carrijo2017 | [Author-hosted paper](https://linquist.ucdavis.edu/sites/g/files/dgvnsk6581/files/inline-files/2017-Carrijo-et-al-AWD-meta-analysis-FCR.pdf), DOI 10.1016/j.fcr.2016.12.002 | AWD water/yield effects depend on drying severity; no unsupported universal methane-reduction percentage. |
| ipcc2019 | [IPCC, Volume 4 Chapter 5, Section 5.5](https://www.ipcc-tfi.iges.or.jp/public/2019rf/pdf/4_Volume4/19R_V4_Ch05_Cropland.pdf) | Emission-factor, duration and area accounting with management-specific adjustments. |
| nguyen2026 | [KIT record](https://publikationen.bibliothek.kit.edu/1000193303) and its publisher pre-proof; DOI 10.1016/j.envc.2026.101524 | Vietnamese Tier 1--3 site comparison; data availability and limits of factor-based estimates. |
| lovell2019 | [Publisher full text](https://www.mdpi.com/2220-9964/8/7/312), DOI 10.3390/ijgi8070312 | Sentinel-1 and in-situ moisture for AWD-adoption assessment. No comparison of its accuracy to synthetic fraud metrics. |
| sipthorpe2022 | [Imperial published paper](https://spiral.imperial.ac.uk/entities/publication/bf3f1dd2-dccc-4bc5-9be7-b8b48b8dfee8), DOI 10.1016/j.oneear.2022.06.004 | Survey of 39 organisations; tracking/trading potential with adoption limits. |
| liu2008 | [Author-hosted original paper](https://cs.nju.edu.cn/zhouzh/zhouzh.files/publication/icdm08b.pdf), [Monash metadata](https://research.monash.edu/en/publications/isolation-forest/), DOI 10.1109/ICDM.2008.17 | Isolation by random partition/path length; anomalies do not establish fraud. |
| hersbach2020 | [Publisher full text](https://rmets.onlinelibrary.wiley.com/doi/full/10.1002/qj.3803), DOI 10.1002/qj.3803 | ERA5 weather reanalysis; no claim that reanalysis proves field-level water management. |
| verraVM0051 | [Verra methodology v1.1 PDF](https://verra.org/wp-content/uploads/2026/07/VM0051-Improved-Management-in-Rice-Production-Systems-v1.1.pdf), 14 July 2026, especially Sections 6--9 | Baseline, additionality and monitoring context. GreenPaddy is not asserted to satisfy certification requirements. v1.0 remains available; the reviewed related-work source is explicitly v1.1. |
| verra2022tokens | [Verra program notice](https://verra.org/verra-addresses-crypto-instruments-and-tokens/), 25 May 2022 | Historical prohibition on instruments based on already retired credits; a lifecycle-design lesson, not a claim of Verra approval. |
| erc20 | [Official ERC-20](https://eips.ethereum.org/EIPS/eip-20) | Authors Fabian Vogelsteller and Vitalik Buterin; November 2015. Token interface, not carbon-integrity rules. |
| erc191 | [Official ERC-191](https://eips.ethereum.org/EIPS/eip-191) | Authors Martin Holst Swende and Nick Johnson; January 2016. Signed-data framing does not by itself supply replay protection. |
| vyper043 | [Official versioned documentation](https://docs.vyperlang.org/en/v0.4.3/) | Version-specific implementation language; no correctness claim from language choice. |
| repo | [GreenPaddy repository](https://github.com/Hippopen/GreenPaddy) | Main f89c2b9 inspected; v1.0-report remains a future release, not an existing release. |

Metadata checked: author/institution, title, year, journal/venue or document issuer, volume/pages where applicable, DOI or URL. The ERA5 bibliography uses the conventional first authors plus `others`. DOI/title/author strings are written in BibTeX, not invented citation placeholders.

## Project evidence

- [Team plan](https://docs.google.com/spreadsheets/d/1dDM7yjakT9PgEdl4VWmJ94TPCoRlHUB-0QLGFNaKkjo/edit), version 04/12/2026, and the uploaded Week 4/5 Phu briefs: original/revised milestones, responsibilities and feedback cut-off.
- [Proposal](https://docs.google.com/document/d/1t_xoiKpbPOpZzgtRZSBNgmf8s5dech8nfl_gKrJqYzY/edit): research questions, scope and names. User-confirmed group number 1 overrides the old Group123@ placeholder.
- [Main baseline f89c2b9](https://github.com/Hippopen/GreenPaddy/commit/f89c2b96e40c910d48e042d4a46837054f01e062): development snapshot only.
- [PR #10](https://github.com/Hippopen/GreenPaddy/pull/10): draft configuration/runner/dataset; `NOTES_W5_Nhi.md` provides the source for D06--D08. Library-version and missing-factor statements are explicitly attributed to that draft and require owner review.
- [PR #11](https://github.com/Hippopen/GreenPaddy/pull/11): implementation, signature helpers and pilot tests; no final gas result is reused here.
- [PR #12](https://github.com/Hippopen/GreenPaddy/pull/12): instructor ZIPs copied unchanged. Kit extraction remains Nhi's task.

## Handoff checks

- Keep the existing section labels `sec:intro`, `sec:related`, `tab:related`.
- Dataset keys `nguyen2026`, `ipcc2019`, `hersbach2020` remain compatible with Nhi's draft. Her `openmeteo` and `vo2024` entries can be merged after their exact uses are reviewed; do not invent an `eq:credits` target until the Method equation exists.
- The status subsection belongs in Experimental Setup. It must be updated as feedback, merges, tags and final raw files arrive.
- Preserve the populated deviation ledger when unpacking the Results Kit.
- W5-11 text/BibTeX can be reviewed now. W5-12's actual milestone hashes and unresolved execution decisions remain pending; these cannot be filled with guessed values.
