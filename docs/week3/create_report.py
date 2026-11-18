from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
import pandas as pd, json, os

DOCS=os.path.dirname(os.path.abspath(__file__))
settings=pd.read_csv(DOCS+'/data_settings.csv')
results=pd.read_csv(DOCS+'/detection_results_table.csv')
rq1=pd.read_csv(DOCS+'/rq1_income_table.csv')
with open(DOCS+'/evaluation_summary.json',encoding='utf-8') as f: meta=json.load(f)

def set_cell_shading(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:fill'), fill)
    tcPr.append(shd)

def set_repeat_table_header(row):
    trPr = row._tr.get_or_add_trPr()
    tblHeader = OxmlElement('w:tblHeader')
    tblHeader.set(qn('w:val'), 'true')
    trPr.append(tblHeader)

def set_cell_text(cell, text, bold=False, size=8.5):
    cell.text=''
    p=cell.paragraphs[0]
    p.paragraph_format.space_after=Pt(0)
    r=p.add_run(str(text))
    r.bold=bold
    r.font.size=Pt(size)
    cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER

def add_table(doc, df, widths=None, font_size=8.5):
    table=doc.add_table(rows=1, cols=len(df.columns))
    table.style='Table Grid'
    table.alignment=WD_TABLE_ALIGNMENT.CENTER
    hdr=table.rows[0]
    set_repeat_table_header(hdr)
    for j,c in enumerate(df.columns):
        set_cell_text(hdr.cells[j], c, bold=True, size=font_size)
        set_cell_shading(hdr.cells[j], 'D9EAF7')
        if widths:
            hdr.cells[j].width=Inches(widths[j])
    for _, row in df.iterrows():
        cells=table.add_row().cells
        for j,c in enumerate(df.columns):
            set_cell_text(cells[j], row[c], size=font_size)
            if widths:
                cells[j].width=Inches(widths[j])
    return table

doc=Document()
sec=doc.sections[0]
sec.top_margin=Inches(0.6); sec.bottom_margin=Inches(0.6); sec.left_margin=Inches(0.65); sec.right_margin=Inches(0.65)
styles=doc.styles
styles['Normal'].font.name='Arial'; styles['Normal'].font.size=Pt(10)
styles['Title'].font.name='Arial'; styles['Title'].font.size=Pt(18)
styles['Heading 1'].font.name='Arial'; styles['Heading 1'].font.size=Pt(14)
styles['Heading 2'].font.name='Arial'; styles['Heading 2'].font.size=Pt(12)

p=doc.add_paragraph(style='Title')
p.alignment=WD_ALIGN_PARAGRAPH.CENTER
p.add_run('GreenPaddy – Week 3 Data & AI Deliverables').bold=True
p=doc.add_paragraph()
p.alignment=WD_ALIGN_PARAGRAPH.CENTER
p.add_run('Nguyễn Thị Quỳnh Nhi – Role 4: Data and AI (RQ1, RQ2)').bold=True
p.add_run('\nSprint: 16–20 November 2026 | Seed: 42')

p=doc.add_paragraph()
p.add_run('Scope. ').bold=True
p.add_run('This document contains Nhi’s Week 3 hand-off sections: generator-v2 settings, the held-out detector evaluation, and the preliminary RQ1 income range. The generator and evaluation code are delivered separately in the same package.')

# Data settings
doc.add_heading('1. Data generation settings', level=1)
p=doc.add_paragraph()
p.add_run('Generator v2 structure. ').bold=True
p.add_run('The data now has persistent cooperatives and registered fields across seasons. Fraud is injected only after the unique base field-season records are generated. The final dataset contains 5,000 reports with 5% labelled fraud, split approximately evenly across six fraud types.')
add_table(doc, settings, widths=[1.55,2.35,3.55], font_size=8.0)

p=doc.add_paragraph()
p.add_run('Generator checks passed: ').bold=True
p.add_run('50 cooperatives, 1,000 registered field IDs, 5,000 reports, 250 fraud reports (5.0%), all six fraud types present with 41–42 cases each, and no duplicate field-season record among honest reports. The current run uses cached ERA5 rainfall for all eight sites.')

# Evaluation
doc.add_heading('2. Improvement: detection results per fraud type', level=1)
p=doc.add_paragraph()
p.add_run('Evaluation protocol. ').bold=True
p.add_run('The data is split 60/20/20 using stratified sampling on is_fraud with random_state=42. Isolation Forest is fitted on training features only, without labels or identifiers. Contamination is selected from {0.01, 0.02, 0.03, 0.05, 0.08, 0.10} using validation F1; all numbers below are computed on the held-out test set only. For a fraud-type row, P/R/F1 is measured on the subset containing honest reports plus that fraud type; the “All fraud” row uses the complete test set.')

p=doc.add_paragraph()
p.add_run(f"Selected contamination: {meta['best_contamination']:.2f}; best validation F1: {meta['validation_best_f1']:.3f}. ").bold=True
p.add_run(f"The final test set contains {meta['split']['test']} reports and the combined detector flags {meta['manual_review_share']*100:.1f}% for manual review.")

res_display=results.rename(columns={
    'Isolation Forest':'Isolation Forest\n(P / R / F1)',
    'Rule':'Rule >1.5× formula\n(P / R / F1)',
    'Registry checks':'Registry checks\n(P / R / F1)',
    'Combined':'Combined\n(P / R / F1)',
})
add_table(doc, res_display, widths=[1.25,1.55,1.55,1.55,1.55], font_size=7.6)

p=doc.add_paragraph()
p.add_run(f"Manual-review share = {meta['manual_review_share']*100:.1f}% of test reports.").bold=True

p=doc.add_paragraph()
p.add_run('Interpretation. ').bold=True
p.add_run('On the held-out test set, the combined detector reaches P=0.44, R=0.72 and F1=0.55 while sending 8.2% of reports to manual review. Registry checks catch duplicate evidence, inflated area and duplicate field-season conflicts with recall 1.00, while the simple formula rule mainly catches large inflated claims. Isolation Forest is most useful for the contextual phantom-AWD fraud (recall 0.71), but it does not detect slight inflation in this run, showing that a 10–20% overclaim can remain difficult for an unsupervised anomaly model. This limitation is reported rather than tuned away; XGBoost remains an optional later-phase extension rather than part of the Week 3 result.')

# RQ1
doc.add_heading('3. RQ1 preliminary income range', level=1)
p=doc.add_paragraph()
p.add_run('Credit estimate. ').bold=True
p.add_run('For a representative 100-day season, the project equation gives about 2.31–2.77 tCO₂e/ha/season using Vietnam South Tier-2 emission factors (1.83–2.20 kg CH₄/ha/day) and the IPCC multiple-drainage scaling factor 0.55. Using the Mekong Delta field-study flooded EFs (2.92–3.00) and AWD scaling factors (0.41–0.38) gives about 4.82–5.21 tCO₂e/ha/season. These are preliminary gross credit quantities, not verified project issuance.')

rq1_show=rq1[['Credit basis','Credits tCO2e/ha/season','Price source','Price USD/tCO2e','Income USD/ha/season']]
add_table(doc, rq1_show, widths=[2.2,1.25,2.15,1.0,1.3], font_size=7.8)

p=doc.add_paragraph()
p.paragraph_format.keep_together = True
p.add_run('Interpretation. ').bold=True
p.add_run('At the World Bank ERPA reference price of US$5/tCO₂e, the preliminary gross value is about US$11.53–13.86/ha/season under the national-factor case and US$24.12–26.04/ha/season under the field-study case. At the Ecosystem Marketplace 2023 VCM average of US$6.53/tCO₂e, the corresponding ranges are about US$15.06–18.10 and US$31.50–34.01/ha/season. These figures are not farmer net income: MRV, verification, registry, buffer, transaction and benefit-sharing costs are not deducted, and a rice credit would not necessarily trade at the market-wide average price.')

# Sources
doc.add_heading('4. Sources (IEEE-style hand-off)', level=1)
refs=[
'[1] C. Nguyen, D. Kraus, T. Nguyen, R. Wassmann, K. Butterbach-Bahl, T. B. T. Vo, V. T. Mai, T. P. L. Bui, and R. Kiese, “Quantifying methane emissions from rice cultivation in Vietnam: A site-level evaluation of IPCC Tier 1–3 approaches for inventory design,” Environmental Challenges, vol. 23, 101524, 2026, doi: 10.1016/j.envc.2026.101524.',
'[2] IPCC, 2019 Refinement to the 2006 IPCC Guidelines for National Greenhouse Gas Inventories, Vol. 4, Ch. 5, Table 5.12, 2019 (corrected edition available from IPCC-TFI).',
'[3] T. B. T. Vo, K. Johnson, R. Wassmann, B. O. Sander, and F. Asch, “Varietal effects on Greenhouse Gas emissions from rice production systems under different water management in the Vietnamese Mekong Delta,” Journal of Agronomy and Crop Science, 2023, doi: 10.1111/jac.12669.',
'[4] World Bank, “Vietnam Signs Landmark Deal with World Bank to Cut Carbon Emissions and Reduce Deforestation,” Oct. 22, 2020. The ERPA covers US$51.5 million for 10.3 million tCO₂e, i.e. US$5/tCO₂e. https://www.worldbank.org/en/news/press-release/2020/10/22/vietnam-signs-landmark-deal-with-world-bank-to-cut-carbon-emissions-and-reduce-deforestation',
'[5] Ecosystem Marketplace, 2024 State of the Voluntary Carbon Market, 2024. The report states an average 2023 voluntary carbon credit price of US$6.53/tCO₂e. https://www.ecosystemmarketplace.com/publications/2024-state-of-the-voluntary-carbon-markets-sovcm/',
'[6] Open-Meteo, Historical Weather API (ERA5 reanalysis), used for daily precipitation in the simulation; cached locally for the eight project sites. https://open-meteo.com/en/docs/historical-weather-api'
]
for ref in refs:
    p=doc.add_paragraph(style='Normal')
    p.paragraph_format.left_indent=Inches(0.15)
    p.paragraph_format.first_line_indent=Inches(-0.15)
    p.add_run(ref)

# Reproducibility appendix
doc.add_heading('Appendix A. Reproducibility notes', level=1)
notes=[
    'Generator: Data/generate_reports.py',
    'Generated data: Data/field_reports.csv',
    'Evaluation: analysis/evaluate_detectors.py',
    'Split assignments: docs/week3/split_assignments.csv',
    'Contamination tuning: docs/week3/contamination_tuning.csv',
    'Long-form detector metrics: docs/week3/detection_results_long.csv',
    'AI training excludes labels and identifiers: is_fraud, fraud_type, report_id, coop_id, field_id and evidence_hash are not model features.',
]
for x in notes:
    doc.add_paragraph(x, style='List Bullet')

out=DOCS+'/Nhi_Week3_Data_AI_Report.docx'
doc.save(out)
print(out)
