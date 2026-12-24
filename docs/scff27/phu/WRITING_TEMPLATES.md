# P-35: shared writing templates

Working templates, 24 December 2026. Use plain English and numbered IEEE-style citations. The final publisher template remains subject to confirmation. Do not reduce fonts or margins to meet the 10-page target.

## Method paragraph

We use **[source, version and unit]** to answer **[question]**. We retain **[eligibility rule]** and exclude **[reason]**. We define **[metric/flag]** as **[formula and units]**. Parameters are fixed using **[training/calibration subset]** before **[evaluation subset]** is read. Repeated records from **[site/project]** remain in one split or are handled with **[dependence-aware method]**. We report **[estimate and uncertainty]** and repeat the analysis under **[sensitivity]**. Inputs, config and generation command are **[manifest IDs and pinned paths]**.

Fill every bracket from executed evidence. If the method uses injected anomalies, name the operation, magnitude, seed, parent record and synthetic label.

## Results subsection

Start with the answer to the question. Give the denominator, effect size, units and uncertainty, then refer to the table or figure and exact manifest IDs. Explain one material exception. State the boundary of the claim.

A safe descriptive example using the current real input inventory: "The parsed Vo 2020 inventory contains 73 measured site-season records: 20 North, 29 Central and 24 South. These are repeated observations at 36 sites, rather than 73 independent farms. Figure SCFF-P35 is a style and inventory check, not a screening-performance result."

## Figure caption

**[Message established by the figure].** **[Dataset/version and observation unit; n records and n sites/projects]**. **[Axes and units]**. **[Meaning of points, lines and intervals; dependence/resampling unit]**. **[Any filtering and whether anomalies are synthetic]**. Source: **[manifest IDs; script; pinned commit]**.

Demo caption: "Measured site-season records in the Vo 2020 input inventory. Bars show 20 North, 29 Central and 24 South records; hatches distinguish regions in greyscale. These are counts, with no uncertainty interval. Source: Data/real/vo2020/vo2020_sites.csv; scripts/paper/scff_p35_style_demo.py. Style QA only."

## Sample data-card row (not Loc's unavailable final template)

| Dataset | Unit | Size | Licence | Use | Limit |
|---|---|---|---|---|---|
| Vo et al. 2020 | Measured site-season | 73 measured records at 36 sites | CC BY 4.0 | Baseline variation and controlled anomaly parents | No paired AWD reductions or field-level fraud labels; year/residue review pending |
