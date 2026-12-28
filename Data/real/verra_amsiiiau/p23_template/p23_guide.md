# P-23 Extraction Guide
Status: DRAFT 5, three-table schema mapped to the leader's column list, pending leader approval

## 1. Files
- projects: one row per project
- monitoring_periods: one row per project and monitoring period
- evidence: one row per extracted value (more for a conflict, see Section 5)
- Link: project_id, plus period_id for period values
- PDFs: D:\GreenPaddy\docs\verra_raw\VCS<id>\ (never commit)

## 2. General rules
- Never estimate. If a value is missing, leave it blank and give the reason in notes.
- If sources conflict, leave the cell blank and write both values in notes, starting with "CONFLICT:". Add evidence rows as in Section 5.
- Before writing CONFLICT, check whether the odd value is a copy-paste artifact or a misprint:
  - ARTIFACT: a sentence in the text disagrees with the emission-reduction (ER) calculation tables. The tables win. Enter the value the tables support and write the sentence and page in notes, starting with "ARTIFACT:".
  - MISPRINT: a number or date appears wrongly in one place or in a copy of it. Enter the correct value only if the ER calculations or the rest of the report use it and a second source confirms it (registry, unit conversion or the other report). Write the wrong value and page in notes, starting with "MISPRINT:". Lộc logs each case for Đạt's review.
  - If the calculation tables themselves disagree, or you cannot confirm a value, it is a CONFLICT.
- Do not write "fraud". Use "rejected after review" or "over-issued per Verra".
- Numbers: no thousands separators or units. Dates: YYYY-MM-DD.
- Save as CSV UTF-8. Check that Excel has not changed the dates.

## 3. projects
| Column | What to enter |
|---|---|
| project_id | VCS plus number, no space, e.g. VCS2917 |
| registry | Code in the VROD column Voluntary Registry, e.g. VCS |
| project_name | As shown in the registry |
| country, region | Country; province or region as stated |
| verra_group | rejected_37, under_validation (VCS5469) or comparison (P-25) |
| registry_status | Exact registry wording |
| status_date | Date of that status; if the registry shows none, the date of Verra's letter |
| methodology | Code and version as stated |
| estimated_annual_reductions | Average annual estimate for the crediting period, in tCO2e. Compare the project report, the registry and VROD. If they differ, it is a CONFLICT |
| excess_credits | Excess that Verra requires this project to compensate |
| vcus_cancelled_for_compensation | Total quantity in the statement's cancellation table, including credits from other projects. Enter 0 only if the statement says none was compensated |
| statement_date | Date on Verra's compensation statement. If there is no statement, leave blank and give the reason |
| credits_issued_total | Total credits issued, from VROD or the registry |
| credits_retired_or_cancelled_total | Combined VROD figure only. Do not add up registry figures |
| credits_retired_total | Only if a source gives it separately |
| credits_cancelled_total | This project's own cancelled credits, only if a source gives it separately |
| notes | Blank reasons, conflicts, unclear wording |

## 4. monitoring_periods
| Column | What to enter |
|---|---|
| period_id | M1, M2... in date order; PD for a design-document claim |
| claim_basis | monitored or ex_ante |
| document | File name of the main report for this row (project description, monitoring report or joint report) |
| document_date | Date of Issue on its cover, not the date in the file name |
| period_start, period_end | Dates stated in the document |
| area_original | Claimed area in the original unit. If the report gives both mu and hectares, enter the mu value |
| area_unit | mu or ha |
| area_ha | Claimed area in hectares, as stated. If only mu is given, enter mu / 15 and write "converted from mu" in notes |
| area_basis | physical, cumulative_seasons or unclear |
| farmers | Number of people, not households. Write the household count in notes as "Households: <n>". If only households are given, leave farmers blank and say so |
| seasons_per_year | Rice seasons per calendar year on the same land: 1 for single-cropping, 2 for double-cropping. Use the ER calculation tables |
| seasons | Total rice seasons in the period, as stated and used in the ER calculation tables. Do not infer from dates alone |
| baseline_ef | Baseline CH4 emission factor used in the ER calculation. For a monitored row, enter the measured seasonal values in year order, separated by "; ". Do not average |
| baseline_ef_unit | kg CH4/ha/season or kg CH4/ha/day, as used in the source |
| er_claimed_tco2e | Emission reductions claimed as credits, after any annual limit |
| credits_issued | Credits issued for the period, from VROD or the registry only |
| notes | Blank reasons, conflicts, unclear wording |

- Use a PD row only if the project has no monitoring report.
- For a PD row, enter the claim for one stated year or period. Name it in notes.
- Area check: 1 mu = 1/15 ha, so area_original in mu / 15 must equal area_ha. If it does not, check for a misprint or conflict.
- Season check: seasons = seasons_per_year x number of crop years in the ER calculation tables. A first year that starts mid-year still counts if the tables include its crop.
- Screening (P-26) uses seasons, the total. Do not multiply seasons_per_year by the length of the period.
- For a monitored row, do not use the default or pre-project daily factor as baseline_ef. For a PD row, use the factor in the ex-ante calculation, with its unit.
- If the report also gives a higher calculated reduction before the limit, write it in notes as "Calculated ER: <value>".
- If Verra gives a different area from its own checks, write it in notes. Keep the claimed area in area_ha.
- er_claimed_tco2e and credits_issued are different values. Never copy one into the other. A report that says credits are "issued" is still a request, not proof of issuance.
- If several batches fall fully inside one period, add them and list them in notes. If a batch crosses two periods, leave credits_issued blank and explain.
- If the registry shows only a project total and lists one monitoring report, enter that total for the period and say so in notes.

## 5. evidence
Add one row for every non-blank value except project_id, period_id, verra_group, claim_basis, area_basis, area_unit, baseline_ef_unit, document and notes. The evidence for area_original and baseline_ef also covers their units.

Exceptions:
- CONFLICT: the main cell is blank, but evidence is still required. Add one row for each conflicting value, with the same field name.
- MISPRINT: add a row with field = notes for the wrong value, and one row for each source that confirms the entered value.
- ARTIFACT: no evidence row for the wrong sentence; notes are enough.
- Calculated ER or Verra's own area: add a row with field = notes.
- Any other blank cell needs no evidence row, only a reason in notes.

| Column | What to enter |
|---|---|
| period_id | Blank for project-level values |
| field | Exact column name |
| value | Value in the table format; for a conflict, the value from this source |
| doc_file | Exact original file name, with spaces and commas; for a web page, the name of the saved PDF print |
| page_ref | See below |
| section | Table number or section title; for a web page, the heading and print page, e.g. "Units (print p. 2)" |
| quote | Exact words or cells containing the value, 15 words or fewer, original language |
| drafted_by, verified_by, verified_date | Verification fields stay blank until checked |

page_ref by source:
| Source | page_ref |
|---|---|
| PDF | Page number in the PDF viewer, not the printed number |
| VROD | Sheet and row, e.g. "<sheet> row <n>", with the VROD version in doc_file |
| Web page | "web YYYY-MM-DD", the date of the print |

- Always save a web page as a PDF print in the project folder, because registry pages can change. Name it web_YYYY-MM-DD_Verra_Registry_<id>.pdf.
- If Verra supplies the document itself as a PDF, cite that PDF, not the web page.

## 6. Steps
1. List the PDFs in the project folder.
2. Fill the projects row from the registry, the Verra statement and VROD.
3. List all monitoring periods and create one row for each.
4. Fill each row and add evidence as you go. Check the project report against the verifier's report.
5. Give a reason in notes for every blank.

## 7. Verification
1. Open doc_file at page_ref.
2. Find the quote in the named section.
3. Compare the value, unit and period.
4. If all match, fill verified_by and verified_date. Otherwise, correct the row or leave it unverified.

## 8. Phú's test
- Input: this guide, the three empty templates and one pilot's documents, including the registry print and VROD file. No drafted values.
- Task: fill one projects row, one monitoring_periods row and their evidence rows. Together they cover every column in the leader's list.
- Compare with the rows verified by Lộc.

| Check | Columns | Pass |
|---|---|---|
| Exact match | All numbers, dates, codes, units and file names, except those below | Identical, including cells that must be blank |
| Same meaning | project_name, country, region, methodology | Same content. Wording may differ |
| Evidence match | doc_file, page_ref, section, quote | The quote is on the cited page, in the named section, and supports the value. A different document, page or wording is accepted |
| Notes | notes | Every blank has a reason, and every conflict and misprint is recorded. Wording may differ. A missed ARTIFACT note is not a fail |

- Pass: all four checks pass and Phú asked no questions.
- Fail: fix the guide, then repeat with a different pilot.

## 9. Leader's column list
The flat view has one row per project and monitoring period, in this column order.

| Leader's column | Our table and column |
|---|---|
| registry | projects.registry |
| project_id | projects.project_id |
| status | projects.registry_status |
| document | monitoring_periods.document |
| document_date | monitoring_periods.document_date |
| monitoring_start | monitoring_periods.period_start |
| monitoring_end | monitoring_periods.period_end |
| area_original + unit | monitoring_periods.area_original, area_unit |
| area_ha | monitoring_periods.area_ha |
| seasons_per_year | monitoring_periods.seasons_per_year |
| farmers | monitoring_periods.farmers |
| baseline_ef + unit | monitoring_periods.baseline_ef, baseline_ef_unit |
| estimated_annual_reductions | projects.estimated_annual_reductions |
| claimed_reductions | monitoring_periods.er_claimed_tco2e |
| excess_vcus_required | projects.excess_credits |
| vcus_cancelled_for_compensation | projects.vcus_cancelled_for_compensation |
| statement_date | projects.statement_date |
| page_ref | evidence.page_ref, one entry per column |
| notes | projects.notes + monitoring_periods.notes |

If a project has several periods, project-level values repeat in the flat view. Do not sum them across rows.
