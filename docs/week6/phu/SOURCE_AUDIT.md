# Source audit — Week 6 revision

## Lecturer material read

- `GreenPaddy_SCFF27_gop_y.pdf`, 10 pages, specialist feedback dated 11/12/2026, supersedes the morning feedback.
- `GreenPaddy_tom_tat_de_tai.pdf`, 3 pages, specialist summary dated 11/12/2026.
- `GreenPaddy_khao_sat_du_lieu.pdf`, 7 pages, specialist literature/data survey dated 11/12/2026.

The response table includes the immediate revisions and marks unfinished analyses SCFF27 G1–G3. It never treats a bootstrap of existing test fields as GroupKFold or a temporal hold-out.

## Primary-source checks

- World Bank, 22/10/2020: https://www.worldbank.org/en/news/press-release/2020/10/22/vietnam-signs-landmark-deal-with-world-bank-to-cut-carbon-emissions-and-reduce-deforestation . 10.3 Mt / up to US$51.5m for forests in six North Central provinces; the US$5 quotient is not a rice-credit price. Bibliography records the teacher's requested access date 11/12/2026; page independently checked 12/12.
- Forest Trends publisher statement, 30/05/2024: https://www.forest-trends.org/pressroom/report-the-voluntary-carbon-market-contracted-in-2023-driven-by-drop-off-in-transactions-for-redd-and-renewable-energy/ . Explicitly reports US$6.53/t average across 2023 voluntary credits. The report landing URL is in `ecosystem2024`; this publisher launch statement is the exact price locator.
- IPCC AR6 WGI Chapter 7 / official citation metadata: https://www.ipcc.ch/report/ar6/wg1/chapter/chapter-7/ and https://www.ipcc.ch/report/ar6/wg1/about/how-to-cite-this-report/ . Forster et al. 2021, pp. 923–1054, DOI 10.1017/9781009157896.009. Official AR6 WGIII Annex II Table 9 reproduces 2021 non-fossil CH4 GWP100 27.0. The paper is an arithmetic sensitivity to the specified 2021 value, not a certification-methodology choice; registered GWP 28 stays unchanged. VM0051's applicable crediting GWP remains an E7 methodology check.
- Official announcement: https://blog.ethereum.org/2026/09/17/glamsterdam-testnet-announcement . URL exactly matches the teacher's survey; activation table confirms Sepolia 06/10/2026. The live page heading and archive date say 28/09, despite the 17/09 URL. The bib records year, exact URL and activation date, and does not fabricate a conflicting publication day.

## Numeric integrity

- Main registered results and thresholds unchanged. H1's broad interval/observed range retained, classification changed to sanity check only.
- Nhi PR #48 log confirms all 220 old metrics and tuning values match. Field bootstrap: 662 test fields, 2,000 resamples, seed 20261212, seed-averaged metric. Its [.583,.830] recall interval does not support claiming the .65 target is robust to field sampling.
- New T1-01 per-type values are not pooled with five-dataset T7 values: phantom .714 vs .80 and slight inflation .022 vs .08 have distinct populations stated in the paper.
- IF precision .536 is the mean of seed precisions; mean TP/mean flagged = 17.4/33.8 is a different ratio. Do not recompute a pooled precision and call it the seed mean.
- E5 all-5,000-report mismatch values are not mixed with test-split performance. Cost table re-expresses R69 ETH/t in units of 1e-4 and preserves its excluded allowances/field scale/transaction cases.
- Bao: report + later-mint 636,339 Amsterdam / 194,039 default; one-off registration 240,597 / 70,655 gas. Do not substitute the first-ever mint receipt or treat the DB column as measured.
- GWP sensitivity: 100 * (27/28 - 1) = -3.5714%, rounded to -3.6%. Price slope 1.72–1.75 t/ha per US$/t applies per hectare and season, gross before costs.

## Compilation

Overleaf pdfLaTeX: 15 pages including references; 0 errors, 0 typesetting warnings. Two inherited warnings only: obsolete aliascnt and amsmath vec. Saved Overleaf source was read back and matches the delivered main_overleaf.tex exactly. Full PDF pages rendered for layout review. No font, margin, line-spacing or class changes.
