# Real data for the SCFF27 paper

Downloaded 18/12/2026. Every downloaded file is listed in `MANIFEST.csv` (source, URL, date retrieved, licence, file name, SHA-256, size). Originals sit unchanged in each source's `raw/` folder; the cleaned tables sit next to it. In the repo copy (`Data/real/`) the `raw/` folders are not committed; the scripts download them again.

```
MANIFEST.csv
cantho/          raw/figshare_9757934/, raw/figshare_9746006/   -> cantho_seasons.csv
vrod/            raw/ (v2026-02 database, registry files, page) -> vrod_rice_projects.csv, vrod_rice_projects_archive.csv,
                                                                   vrod_rice_transactions.csv, vrod_columns.csv
verra_amsiiiau/  raw/program-notice.html                        -> verra_amsiiiau_labels.csv
vo2020/          raw/ (article, supplement PDF, correction)     -> vo2020_sites.csv
vcs5469/         raw/ (document zip, downloaded by hand)        -> vcs5469_documents.csv
```

**Rebuild.** One script per source in the GreenPaddy repo, `scripts/data/`, branch `paper/real-data`. Run them from the repo root in the chain environment (pandas, requests, openpyxl) as `python scripts/data/<script>.py --data-dir <this folder>`. The scripts are `cantho_seasons.py`, `vrod_rice.py`, `verra_amsiiiau.py` (run it after `vrod_rice.py`), `vo2020_sites.py` and `vcs5469_documents.py` (reads the zip you downloaded; no network). Files already in `raw/` and in the manifest are not downloaded again. `--offline` only rebuilds the tables. The scripts wait at least one second between requests and stop when a site refuses a script.

## 1. Can Tho methane flux (`cantho/`)

Five years (Nov 2011 – Nov 2016) of CH4 flux from a triple-cropped rice field in Can Tho, Viet Nam, in mg C m⁻² h⁻¹. The data is in `CH4Pttern.xlsx` (sheet *CH4 flux*, 748 rows, 724 with a flux value, plus a *Cropping date* sheet). The second record, `Emission.png`, is the paper's supplementary figure, not data.

`cantho_seasons.csv` has one row per crop season and fallow period: 15 crops and 5 fallow periods. Its columns are:
- the calendar year of the first row and the crop (1st/2nd/3rd/FL);
- the first and last measured dates and the number of measured rows;
- the number of straight-line filled rows;
- the time-weighted mean flux (trapezoid over dates), in mg C m⁻² h⁻¹ and in kg CH4 ha⁻¹ d⁻¹ (× 24 × 16/12 × 0.01);
- the number of rows without flux and the source sheet rows.

**Licence:** neither Figshare record states a licence. The data record also says it is "a partial data set of the project… refer [to it] only for the purpose of examining the related paper". F1000Research publishes the article under CC BY 4.0; confirm reuse of the data with the authors before publishing derived values.

**Cite:**
- Oda M., Nguyen H.C. (2019). Methane emissions in triple rice cropping: patterns and a method for reduction. *F1000Research* 8:1675.
- Data: Oda, M. (2019). Methane emission from triple cropping rice field. figshare. https://doi.org/10.6084/m9.figshare.9757934.v1.

**Known issues:**
- **Filled rows:** 276 of the 724 measured rows lie exactly on the straight line between their neighbours on the previous and next day, so they are gap-filled, not measured. "Exactly" means within 1e-9 relative; the count is the same from 1e-12 to 1e-6, and strict float equality gives 203. Filled rows occur only in crop seasons; no fallow row is filled.
- **Wrong day count:** the *Days after seeding* formulas for the 2016 2nd crop subtract the 1st crop's seeding date, so that crop starts at day 107. The table uses dates instead.
- **Out-of-order row:** sheet row 655 (dated 2016-02-29) comes after the 1st-crop harvest row (2016-02-21) and before the 2nd-crop seeding row (2016-02-27). It is kept in the 1st crop, as labelled, so that period ends on 2016-02-29.
- **Rows without flux:** seeding-day and some harvest-day rows (24 in total) have no flux and are not used.

## 2. Berkeley Voluntary Registry Offsets Database v2026-02 (`vrod/`)

The database lists all projects of ACR, CAR, ART, Gold Standard and Verra, with issuances and retirements through 28/02/2026. It is a workbook with 10 sheets. Two are tables: PROJECTS (11,110 projects × 170 columns, header in row 4) and Archive (119 projects no longer on the registries). `vrod_columns.csv` lists both sheets' columns. Year columns are named after their block: "Issued vintage", "Retired or cancelled in", "Remaining vintage" and "Issued in year".

`vrod_rice_projects.csv` has the 382 projects of type "Rice Emission Reductions", with all columns and their sheet row. By registry: VCS 300, Gold Standard 80, ACR 2. Together they have 4,625,364 credits issued and 3,354,111 retired, and 29 of them have issued credits. `vrod_rice_projects_archive.csv` has the two rice projects in the Archive sheet (ACR231, VCS3912).

`vrod_rice_transactions.csv` has the rice rows of the release's separate registry-files workbook (`VROD-registry-files--2026-02.xlsx`, same page and licence). They come from the issuance, retirement and cancellation sheets of the three registries with rice projects: ACR Issuances, ACR Retirements, ACR Cancelations, Gold Issuances, Gold Retirements and Verra VCUS. The table has 154 rows from 29 projects, which are exactly the projects with issued credits. Each row keeps every original column of its sheet (71 columns in all, blank where a sheet lacks a column) and adds `vrod_project_id`, `source_sheet` and `sheet_row`. Project IDs are matched as VROD writes them: Gold Standard `GSID` 12137 becomes `GS12137`, Verra `ID` 2707 becomes `VCS2707`, and ACR IDs are unchanged.

Rows per sheet:
- ACR Issuances 5, ACR Retirements 5, ACR Cancelations 0;
- Gold Issuances 3, Gold Retirements 1;
- Verra VCUS 140, one row per VCU batch, with a retirement/cancellation date once the batch is retired or cancelled.

The issued quantities (597 ACR + 64,767 Gold + 4,560,000 Verra) add up to 4,625,364, the same as the projects' total in the database. Every project name in these rows matches the database's name for that project. The registries' buffer-pool sheets have no rice rows. Newer releases exist; the latest on the page is v2026-10.

**Licence:** CC BY 4.0.

**Cite (as the workbook asks):** Haya B.K., Quartson P., Bernard T., Abayo A., Rong X., So I.S., Elias M. (2026). Voluntary Registry Offsets Database v2026-02, Berkeley Carbon Trading Project, University of California, Berkeley. Retrieved from https://gspp.berkeley.edu/berkeley-carbon-trading-project/offsets-database.

**Known issues:**
- 66 of the 382 rice projects have no methodology.
- The registry names Gold Standard "GOLD".
- The last PROJECTS column ("1st issuance yr") is a helper formula; the unnamed column FO after it is not read.

## 3. Verra AMS-III.AU rejection list (`verra_amsiiiau/`)

This is Verra's program notice "Verra Rejects Projects Using Inactivated UNFCCC CDM Rice Cultivation Methodology", published 28/08/2024 and last modified 30/08/2024. Its single table lists the VCS projects that used AMS-III.AU, with an asterisk on those that issued VCUs.

`verra_amsiiiau_labels.csv` has:
- project number, location and issued (true if marked *);
- the notice URL and the project's registry page URL (built from the number, not fetched);
- the original cell and the table row.

The table has 37 projects, 25 of them issued. All 37 match `vrod_rice_projects.csv` (Project ID = "VCS" + number), and VROD lists all 37 as "Rejected by Administrator".

**Licence:** Verra website, terms of use apply.

**Cite:** Verra (2024). Verra Rejects Projects Using Inactivated UNFCCC CDM Rice Cultivation Methodology. Program notice, 28 August 2024. https://verra.org/program-notice/verra-rejects-projects-using-inactivated-unfccc-cdm-rice-cultivation-methodology/

**Known issues:**
- The location column gives only a city, county or district, with no province.
- Registry documents have not been downloaded.

## 4. Vo et al. 2020 (`vo2020/`)

This paper pools field measurements of daily CH4 emission rates from 36 sites in Viet Nam. `vo2020_p36_review_pending.csv` holds the year and residue of the 73 measured rows, read by hand from supplement Tables S4–S6 (P-36). `vo2020_sites.csv` holds its Tables 1–3 (North, Central, South) with one row per site row and season, 101 rows in all. The columns are:
- region, site, site mark (*) and zone (South only);
- season (E/M/L = early-, mid- and late-year) and a status: measured, "not determined (nd)" or "no rice crop grown (↔)";
- CH4 rate and its SE (kg ha⁻¹ d⁻¹), cultivation days and yield (t ha⁻¹);
- the source table and row, and the original cell text.

Measured site-seasons: North 20, Central 29, South 24. No cell failed to parse. Where the table gives "nd", the value is left empty: 9 measured rates have no SE, and 13 have no yield.

The supplement (`climate-08-00074-s001.pdf`) is stored but not parsed. The correction (Climate 8(10):113, 07/10/2020) changes:
- the unit of the previous MONRE emission factors (per season, not per year), and the conclusion sentence that depends on it;
- the GC model name;
- a typo in Equation 2.

It changes no value in Tables 1–3.

**One row is one season of one year.** All 73 measured rows are single seasons (the paper's Methods: "73 individual growing seasons"); none is an average over seasons or years. The SE is the standard error among three replicates within that season. The year is not in Tables 1–3; it is in supplement Tables S4–S6, so the unique key of a measured row is site + season + year. The same site and season can repeat in different years (sites marked * in Table 3, and C12–C14). The supplement gives no per-replicate values and no sampling dates.

**Uncertain totals:** for 6 seasons the supplement's seasonal total does not equal the daily rate × cultivation days (the other 67 agree within 1 kg ha⁻¹): N6 early, N7 early, N8 early, N8 late, S9 early and S9 mid. For N8 the two totals are swapped: rate × days gives 595 early and 311 late, Table S4 gives 311 and 595. They are treated as uncertain.

**Season label:** S6's second season is mid-year in the article (Table 3) but late-year in the supplement (L_'12, September to December); its total agrees. The CSV keeps the article's label.

**Licence:** CC BY 4.0, as the article page states.

**Cite:**
- Vo T.B.T., Wassmann R., Mai V.T., Vu D.Q., Bui T.P.L., Vu T.H., Dinh Q.H., Yen B.T., Asch F., Sander B.O. (2020). Methane Emission Factors from Vietnamese Rice Production: Pooling Data of 36 Field Sites for Meta-Analysis. *Climate* 8(6):74. https://doi.org/10.3390/cli8060074
- Correction: *Climate* 8(10):113. https://doi.org/10.3390/cli8100113

**Known issues:**
- An asterisk on S7 and S8 means "identical season in two different years". Some sites have several rows: C12, C13, S7, S8 and S10 have two each, and C14 has three. S10 appears once in zone A and once in zone F.
- The table lists sites up to S12, although the text mentions S13.

## 5. VCS 5469 (`vcs5469/`)

VCS 5469 is "Alternate Wetting and Drying in Rice Cultivation in An Giang Province, Viet nam" (Green Carbon Inc, VM0051). VROD lists it as "Under validation". The Verra registry page, https://registry.verra.org/app/projectDetail/VCS/5469, is a JavaScript app, and its former public JSON endpoint now returns the app page, so the document pack was downloaded by hand from that page on 18/12/2026. It is stored unopened in `raw/`.

`vcs5469_documents.csv` lists the zip's three files:
- the listing representation (`Listing-Representation-Single-PP-v4.2_0401.pdf`);
- the project area (`An Giang.kml`);
- the draft project description (`VCS-PD-DRAFT-5649-01-Apr-2025.pdf`).

The date and URL columns are empty, because the zip carries neither the registry's upload dates nor the document links.

**Licence:** Verra registry documents, terms of use apply.

**Known issues:**
- The draft project description's file name says **5649**; the project is 5469 (VROD and the zip name agree), so the file name looks like a typo by the developer.
- The registry may hold more documents than the zip has.

## 6. Registry check of VROD transactions (`verra_registry_check/`)

The VROD rows for VCS2634, VCS2771, VCS2910 and VCS2917 were checked against exports from the Verra Registry (registry.verra.org), downloaded by hand: for each project the project record, the issuances, and the retirements and cancellations lists, 12 CSV files in all (`raw/VCS<id>/`, listed in `MANIFEST.csv`; the date is the file's own modification time). Each project's document zip sits next to them in `raw/` but is not in the manifest or in git. `raw/` stays out of git. All 14 VROD rows match the registry on date, quantity, vintage and serial range. Each VROD retirement or cancellation date is a single event: a batch retired in steps is split into one row per step. VCS2917 shows this: one batch of 60,000 appears as 130 credits retired on 23 March 2023 and 59,870 cancelled on 16 September 2024.

An empty registry list means there are no such events:
- VCS2771: no retirements and no cancellations.
- VCS2634: no cancellations (4 batches of 60,000, all retired on 15 November 2024).
- VCS2910: no retirements (1 batch of 60,000, cancelled on 25 September 2024).

**Licence:** Verra registry data, terms of use apply.

**Known issues:**
- VROD merges retirements and cancellations into one date column (`Retirement/Cancellation Date`), so VROD alone cannot tell them apart. The registry exports can.
- The retirement and cancellation reason and beneficiary fields are empty in the registry exports as well as in VROD.
- VCS2634's four batches were retired on 15 November 2024 (registry: "Retirement"), although the 9 January 2025 compensation statement says none of the excess issuance had been compensated. Unresolved.
- The VCU compensation statement for VCS2917 (9 January 2025, in the project's zip) names credits of project 1044 as cancelled to compensate, while the registry shows 2917's own 59,870 credits cancelled on 16 September 2024. This is unresolved.
