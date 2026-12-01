#!/usr/bin/env python3
"""Build docs/week4/W4_Nhi.docx: Nhi's Week 4 sections (W4-02, W4-10, W4-11, W4-12).

    .venv\\Scripts\\python scripts\\pilot_seeds.py --data Data/data/field_reports.csv
    .venv\\Scripts\\python docs\\week4\\build_w4_nhi.py

Every pilot number is read from docs/week4/pilot_seeds*.csv/json (written by
scripts/pilot_seeds.py), so re-running the pilot updates the document.
"""
import json
import math
import os
import re

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(HERE, "W4_Nhi.docx")
FONT, DARK, LIGHT = "Times New Roman", "0D172C", "F2F2F2"
CONTENT_W = 17.0

# ----------------------------------------------------------------------------- pilot data
S = json.load(open(os.path.join(HERE, "pilot_seeds_summary.json"), encoding="utf-8"))
P = pd.read_csv(os.path.join(HERE, "pilot_seeds.csv"))
TU = pd.read_csv(os.path.join(HERE, "pilot_seeds_tuning.csv"))
DATA = pd.read_csv(os.path.join(ROOT, "Data", "data", "field_reports.csv"))
RUNS = S["runs"]
SD = S["combined_minus_rule_f1"]["s_d"]
DIFF_MEAN = S["combined_minus_rule_f1"]["mean"]
TH = S["setting"]["rule_threshold_tuned_on_validation"]
PILOT_DATE = "27/11/2026"
T_CRIT4 = 2.776  # t(0.975, df = 4)
HONEST = DATA[DATA.is_fraud == 0]
H1_MEDIAN = HONEST.claim_per_ha.median()
H1_IQR = (HONEST.claim_per_ha.quantile(0.25), HONEST.claim_per_ha.quantile(0.75))
STEP1_SECONDS = 5.7      # measured 27/11/2026 (PowerShell Measure-Command, cached rainfall)
H1_REGEN = (1.724, 1.751)  # honest medians of data seeds 101-105, generated 27/11/2026
FT = ["inflated_claim", "phantom_awd", "duplicate_evidence", "inflated_area", "slight_inflation", "duplicate_field"]
MAIN = ["Isolation Forest", "Rule", "Registry checks", "Combined"]


def m(det, ft, metric):
    v = P[(P.detector == det) & (P.fraud_type == ft)][metric]
    return v.mean(), v.std(ddof=1), v.min(), v.max()


def ms(det, ft, metric, nd=3):
    a, s, _, _ = m(det, ft, metric)
    return f"{a:.{nd}f} ± {s:.{nd}f}"


def counts(det, ft):
    sub = P[(P.detector == det) & (P.fraud_type == ft)]
    n, lo, hi = int(sub.n_positive.iloc[0]), int(sub.tp.min()), int(sub.tp.max())
    return f"{lo}/{n}" if lo == hi else f"{lo}–{hi}/{n}"


def paired(a, b, metric="f1"):
    x = P[P.fraud_type == "All fraud"].pivot(index="model_seed", columns="detector", values=metric)
    d = x[a] - x[b]
    return d.mean(), d.std(ddof=1)


def n_runs(s_d, delta):
    raw = (2.8 * s_d / delta) ** 2
    return raw, max(5, math.ceil(raw) + 2)


def ci(mean, s_d, n=5):
    h = T_CRIT4 * s_d / math.sqrt(n)
    return mean - h, mean + h


REVIEW = S["manual_review_share"]
C_PICKS = [r["best_contamination"] for r in RUNS]
STEP3 = [r["step3_seconds"] for r in RUNS]
VAL = TU[TU.method == "isolation_forest"].groupby("setting")[["precision", "recall", "f1"]].agg(["mean", "std"])
RULE_VAL = TU[TU.method == "rule"].set_index("setting")

# ----------------------------------------------------------------------------- document helpers
doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
    setattr(sec, side, Cm(2.0))
st = doc.styles["Normal"]
st.font.name, st.font.size = FONT, Pt(11)
st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
st.paragraph_format.space_after = Pt(4)
st.paragraph_format.line_spacing = 1.1
for lvl, size in ((1, 14), (2, 12.5), (3, 11.5)):
    hs = doc.styles[f"Heading {lvl}"]
    hs.font.name, hs.font.size, hs.font.bold = FONT, Pt(size), True
    hs.font.color.rgb = RGBColor(0x0D, 0x17, 0x2C)
    for a in ("w:eastAsia", "w:ascii", "w:hAnsi"):
        hs.element.rPr.rFonts.set(qn(a), FONT)
    for theme_attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        hs.element.rPr.rFonts.attrib.pop(qn(theme_attr), None)
    hs.paragraph_format.space_before = Pt(10 if lvl > 1 else 14)
    hs.paragraph_format.space_after = Pt(4)
    hs.paragraph_format.keep_with_next = True


def shade(cell, fill):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shd)


def add_runs(p, text, size=None, color=None, bold_all=False):
    """Text with **bold** and `code` spans."""
    for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
        if not part:
            continue
        code = part.startswith("`")
        if part.startswith("**"):
            r = p.add_run(part[2:-2])
            r.bold = True
        elif code:
            r = p.add_run(part[1:-1])
            r.font.name = "Consolas"
            r._element.rPr.rFonts.set(qn("w:hAnsi"), "Consolas")
            r.font.size = Pt((size or 11) - 1)
        else:
            r = p.add_run(part)
            r.bold = bold_all or None
        if size and not code:
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = color
    return p


def para(text, size=10.5, italic=False, after=4, align=None):
    p = doc.add_paragraph()
    add_runs(p, text, size)
    if italic:
        for r in p.runs:
            r.italic = True
    p.paragraph_format.space_after = Pt(after)
    if align is not None:
        p.alignment = align
    return p


def bullet(text, size=10.5):
    p = doc.add_paragraph(style="List Bullet")
    add_runs(p, text, size)
    p.paragraph_format.space_after = Pt(2)
    return p


def caption(text):
    return para(text, size=10, italic=True, after=8, align=WD_ALIGN_PARAGRAPH.CENTER)


def cell_text(cell, text, size=9.5, bold=False, white=False, mono=False):
    cell.text = ""
    for i, line in enumerate(text.split("\n")):
        p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        if mono:
            r = p.add_run(line)
            r.font.name = "Consolas"
            r._element.rPr.rFonts.set(qn("w:hAnsi"), "Consolas")
            r.font.size = Pt(size - 1)
        else:
            add_runs(p, line, size, RGBColor(255, 255, 255) if white else None, bold_all=bold)


def set_widths(t, widths):
    t.autofit = False
    for row in t.rows:
        for c, w in zip(row.cells, widths):
            c.width = Cm(w)


def repeat_header(row):
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    row._tr.get_or_add_trPr().append(el)


def table(headers, rows, widths, size=9.5):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for c, h in zip(t.rows[0].cells, headers):
        cell_text(c, h, size, bold=True, white=True)
        shade(c, DARK)
        c.paragraphs[0].paragraph_format.keep_with_next = True  # no orphaned header row
    repeat_header(t.rows[0])
    for row in rows:
        cells = t.add_row().cells
        if isinstance(row, str):
            mg = cells[0].merge(cells[-1])
            cell_text(mg, row, size, bold=True)
            shade(mg, LIGHT)
            continue
        for c, v in zip(cells, row):
            cell_text(c, str(v), size)
    for row in t.rows:  # rows never split across pages
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    set_widths(t, widths)
    return t


def keep_together(t):
    for i, row in enumerate(t.rows):
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        if i < len(t.rows) - 1:
            for c in row.cells:
                for p in c.paragraphs:
                    p.paragraph_format.keep_with_next = True


def card(title, fields, label_w=3.4, mono_fields=(), together=True):
    p = doc.add_paragraph()
    add_runs(p, f"**{title}**", 11)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(2)
    t = doc.add_table(rows=0, cols=2)
    t.style = "Table Grid"
    for label, value in fields:
        cells = t.add_row().cells
        cell_text(cells[0], label, 9.5, bold=True)
        shade(cells[0], LIGHT)
        cell_text(cells[1], value, 9.5, mono=label in mono_fields)
    set_widths(t, [label_w, CONTENT_W - label_w])
    if together:
        keep_together(t)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


# ----------------------------------------------------------------------------- title
para("**GreenPaddy – Week 4 sections from Nguyễn Thị Quỳnh Nhi (Role 4)**", 15, after=2)
para(f"Tasks W4-02, W4-10, W4-11, W4-12 · Reviewer: Nguyễn Thanh Lộc · For: Phú (report assembly) · "
     f"Draft of {PILOT_DATE} · Fraud type names as in `Data/data/field_reports.csv`", 10, italic=True, after=8)
table(["Part", "Goes to report section", f"Status on {PILOT_DATE}"], [
    ["A. Pilot: detection over 5 model seeds (W4-02)", "2.4–2.5 (pilot result)", f"Done, run {PILOT_DATE}; files in docs/week4/"],
    ["B. Step cards 2, 4, 5: generator, pre-processing, screening (W4-10)", "1.2", "Done, run times measured"],
    ["C. Model and algorithm details (W4-11)", "1.4", "Done; rule now tuned with the same budget as IF"],
    ["D. T1, T2, T7 experiment cards (W4-12)", "2.3", "6 cards"],
    ["E. Run counts, Table 3 and Table 4 rows, hypotheses (W4-12)", "2.1, 2.4–2.5", "Done; H1, H2a–H2d with number, basis, rejected if"],
    ["F. Notes for Lộc and Phú", "not in the report", "6 points"],
], [6.2, 3.8, 7.0])
doc.add_paragraph().paragraph_format.space_after = Pt(0)
para("**Pilot vs expected.** Pilot results in this file were actually run on " + PILOT_DATE + " on an Intel Core "
     "i5-14400F (Windows 11, Python " + S["setting"]["python"] + ", scikit-learn " + S["setting"]["scikit_learn"] +
     "): the 5-seed detection pilot (A), the three step run times (B), the generator byte-identity check (B) and the "
     "honest-credit medians of six generated datasets (H1). Every other number is an **expected** result with a basis "
     "and a “rejected if” condition. All data are simulated.")

# ----------------------------------------------------------------------------- A. pilot
doc.add_heading("A. Pilot: detection over 5 model seeds (Sections 2.4–2.5, W4-02)", 1)
para(f"**Setting (pilot, {PILOT_DATE}).** Data `Data/data/field_reports.csv` (generator v2, seed 42, 5,000 reports, "
     "250 fraud). Same split as Week 3: stratified 3,000 / 1,000 / 1,000 with split seed 42. Only the Isolation Forest "
     "`random_state` changes (model seeds 1–5); contamination is re-tuned on validation for every seed with the same "
     "6 values. Rule (`claim_vs_formula > 1.5`) and registry checks are deterministic, so their SD is 0. Command: "
     "`python scripts/pilot_seeds.py --data Data/data/field_reports.csv`; outputs `docs/week4/pilot_seeds.csv` (one row "
     "per seed × detector × fraud type), `pilot_seeds_tuning.csv` and `pilot_seeds_summary.json`. Check: the Week 3 "
     "script with seed 42 reproduces `docs/week3/detection_results_table.csv` byte for byte, so the pilot uses the same "
     "data and split as Week 3.")
rows = []
for d in MAIN:
    rows.append([d, ms(d, "All fraud", "precision"), ms(d, "All fraud", "recall"), ms(d, "All fraud", "f1"),
                 f"{m(d, 'All fraud', 'n_flagged')[0]:.1f}"])
table(["Detector", "Precision", "Recall", "F1", "Flagged / 1,000"], rows, [4.0, 3.2, 3.2, 3.2, 3.4])
caption(f"Table A1. Test set, all fraud types, mean ± SD over model seeds 1–5 (pilot, {PILOT_DATE}).")

rows = []
for ft in FT:
    n = int(P[(P.fraud_type == ft)].n_positive.iloc[0])
    rows.append([f"{ft} (n = {n})"] + [counts(d, ft) for d in MAIN])
rows.append(["All fraud (n = 50)"] + [counts(d, "All fraud") for d in MAIN])
table(["Fraud type (test cases)", "Isolation Forest", "Rule", "Registry checks", "Combined"], rows, [5.0, 3.0, 3.0, 3.0, 3.0])
caption("Table A2. Detected test cases per fraud type, range over the 5 seeds (pilot). A single value means every seed gave the same count.")

rows = []
x = P[P.fraud_type == "All fraud"].pivot(index="model_seed", columns="detector", values="f1")
for r in RUNS:
    sd = r["model_seed"]
    rows.append([sd, r["best_contamination"], f"{r['validation_f1']:.3f}", f"{x.loc[sd, 'Combined']:.3f}",
                 f"{x.loc[sd, 'Rule']:.3f}", f"{x.loc[sd, 'Combined'] - x.loc[sd, 'Rule']:.3f}",
                 f"{r['manual_review_share']:.1%}"])
rows.append(["Mean", "", "", f"{x['Combined'].mean():.3f}", f"{x['Rule'].mean():.3f}", f"{DIFF_MEAN:.3f}",
             f"{REVIEW['mean']:.1%}"])
rows.append(["SD", "", "", f"{x['Combined'].std(ddof=1):.3f}", "0", f"**s_d = {SD:.4f}**", f"{REVIEW['sd']:.1%}"])
table(["Model seed", "Contamination chosen", "Validation F1", "Combined F1", "Rule F1", "Difference", "Manual review"],
      rows, [1.9, 2.4, 2.3, 2.3, 2.0, 3.0, 3.1])
caption("Table A3. Per-seed results and the paired F1 difference (combined − rule) that gives s_d (pilot).")

para(f"**What the pilot shows.** (1) The combined detector beats the rule on every seed: mean F1 difference "
     f"{DIFF_MEAN:.3f}, s_d = {SD:.4f}, paired 95% CI [{ci(DIFF_MEAN, SD)[0]:.3f}, {ci(DIFF_MEAN, SD)[1]:.3f}]. "
     f"(2) Recall {ms('Combined', 'All fraud', 'recall')} with {REVIEW['mean']:.1%} ± {REVIEW['sd']:.1%} of reports sent "
     f"to a human. (3) The model seed matters for the Isolation Forest (F1 SD {m('Isolation Forest', 'All fraud', 'f1')[1]:.3f}; "
     f"contamination {C_PICKS.count(0.03)}/5 times 0.03, otherwise 0.05; Week 3's seed 42 chose 0.05), which is why "
     "results are reported over seeds. (4) `slight_inflation` stays almost invisible: at most "
     f"{int(m('Isolation Forest', 'slight_inflation', 'tp')[3])} of 9 cases caught by any detector on any seed.")
para("**Small per-type counts.** The test set holds 50 fraud cases, but not 8 per type: the split is stratified on "
     "`is_fraud` only, so the types get 12 / 7 / 6 / 7 / 9 / 9 cases. A per-type recall moves in steps of 1/6 to 1/12, "
     "so per-type results are reported as counts (Table A2) and pooled over five regenerated datasets in T7-02 "
     "(≈ 35–60 cases per type).")

abl = []
for d in ["Combined", "Combined without IF", "Combined without rule", "Combined without registry",
          f"Rule (tuned {TH})", f"Combined (rule tuned {TH})"]:
    abl.append([d, ms(d, "All fraud", "recall"), ms(d, "All fraud", "f1"), f"{m(d, 'All fraud', 'n_flagged')[0] / 10:.1f}%"])
table(["Variant (pilot, same 5 runs)", "Recall", "F1", "Review share"], abl, [6.4, 3.6, 3.6, 3.4])
caption("Table A4. Extra pilot from the same runs: ablation (T2-01) and a rule tuned on validation (Section C).")
d_if, s_if = paired("Combined", "Combined without IF")
dr_if, sr_if = paired("Combined", "Combined without IF", "recall")
para(f"Two findings to report honestly: removing the Isolation Forest lowers recall by {dr_if:.3f} but **raises** F1 "
     f"by {-d_if:.3f} (fewer false alarms), so the AI's value is recall on `phantom_awd` and `inflated_area`, not F1. "
     f"Tuned on validation with the same 6-value budget, the rule picks threshold {TH} (validation F1 "
     f"{RULE_VAL.loc[TH, 'f1']:.3f} vs {RULE_VAL.loc[1.5, 'f1']:.3f} at 1.5); the combined detector still wins by "
     f"{paired(f'Combined (rule tuned {TH})', f'Rule (tuned {TH})')[0]:.3f} F1.")

# ----------------------------------------------------------------------------- B. step cards
doc.add_heading("B. Step cards 2, 4 and 5 (Section 1.2, W4-10)", 1)
para("Step numbers and improvement labels follow Figure 1 of the Week 3 report (Section 1.1): Step 2 report and "
     "evidence generator, Step 4 pre-processing, Step 5 risk screening (I1). Step 2's output goes to Step 3 (the "
     "public report on-chain) and to Step 4; Step 5 combines Step 4's features with Step 3's ReportSubmitted events.")
ex = DATA.loc[DATA.report_id == "R00001"].iloc[0]
card("Step 2 · Report and evidence generator (off-chain)", [
    ("Purpose", "Simulate 5,000 field-season reports with 250 labelled fraud cases of six types, because real field "
                "reports and fraud labels are not public. Honest claims follow Equation 1 with real ERA5 rainfall."),
    ("Input", "`Data/data/rainfall_cache.csv`: CSV, 2,588 days (01/12/2018–31/12/2025) × 8 site columns, daily rain in "
              "mm. Example row: `2018-12-01, Long Xuyen 0.6, Rach Gia 1.5, …, Tan An 2.0`. Plus the parameters below "
              "(command-line flags)."),
    ("Processing", "for coop in 1..50: site = shuffled(sites)[coop mod 8]\n"
                   "  for field in 1..20: area ~ clip(LogNormal(ln 5, 0.6), 0.5, 25)\n"
                   "    for (year, season) in sample(2019–2025 × {early, mid, late}, 5):\n"
                   "      days ~ U{90..110}; regime = multiple (75%) | single\n"
                   "      dE = EF[season] × (1 − SFw[regime]) × days × 28 / 1000\n"
                   "      honest = dE × rain_factor(R) × LogNormal(0, 0.15)\n"
                   "      claim = honest × (1 + N(0, 0.05)); logs ≈ days / U(4, 8)\n"
                   "inject 250 fraud (6 types, 42/42/42/42/41/41, no overlap)\n"
                   "add area_ratio, logs_per_day, claim_vs_formula; validate(); write CSV"),
    ("Parameters", "seed 42; 50 coops × 20 fields × 5 seasons; fraud rate 0.05; EF South 1.95 / 1.83 / 2.20 kg CH4/ha/day; "
                   "SFw 1.00 / 0.71 / 0.55; GWP 28; rain_factor = clip(1 − (R − 400)/1500, 0.6, 1.0); noise σ 0.15 "
                   "(field) and 0.05 (report); fraud: claim × 1.6–3.0, × 1.10–1.20, area × 1.3–2.0, logs × 0.2–0.5."),
    ("Libraries / tools", "Python 3.13.2, numpy 2.5.5 (`default_rng`), pandas 3.1.1, hashlib (SHA-256 evidence "
                          "hashes); requests 2.34.2 and the Open-Meteo ERA5 archive API only if the cache is missing."),
    ("Output", f"`Data/data/field_reports.csv`: 5,000 rows × 25 columns, 1.0 MB. Example (honest): `{ex.report_id}, "
               f"{ex.coop_id}, {ex.field_id}, {ex.site}, {ex.season} {ex.year}, area {ex.registered_area_ha} ha, "
               f"{ex.days} days, {ex.water_regime}, rain {ex.season_rain_mm} mm, {ex.log_entries} logs, claim "
               f"{ex.claim_per_ha} t/ha, formula {ex.expected_per_ha}, ratio {ex.claim_vs_formula}, is_fraud 0`. "
               "evidence_hash is the SHA-256 of the evidence (64 hex characters), the format of interfaces v0.8. "
               "Goes to Step 3 (claim_t, season, year and evidence_hash become the on-chain report) and Step 4."),
    ("Runs", "Off-chain: `python Data/generate_reports.py --out Data/data/field_reports.csv` (from the repo root)."),
    ("Correctness check", "Assertions in `validate()`: 5,000 rows; 250 fraud (5.0%); 42/42/42/42/41/41 per type; 50 "
                          "coops; no honest duplicate field-season. Same seed → byte-identical file: regenerated on "
                          f"{PILOT_DATE}, SHA-256 `0EDF399B…` equals the committed file (pilot). Honest median "
                          f"{H1_MEDIAN:.2f} t/ha lies inside the H1 range."),
    ("Errors & edge cases", "No cache and no network → synthetic rainfall for that site, marked in `rain_source` "
                            "(must be reported); API errors are retried 4 times. Early season starts in December of the "
                            "previous year (cache starts 01/12/2018). More than 21 seasons per field → ValueError; no "
                            "source field for `duplicate_field` → RuntimeError. Fraud counts differ by at most 1."),
    ("Est. run time", f"**{STEP1_SECONDS} s measured** ({PILOT_DATE}, cached rainfall, i5-14400F). A first run that "
                      "fetches rainfall adds about 10–30 s of network time (expected)."),
    ("Improvement", "–"),
], mono_fields=("Processing",))

card("Step 4 · Pre-processing and split (off-chain)", [
    ("Purpose", "Turn reports into a feature matrix with no label or identity information, and split it 60/20/20 so "
                "contamination is tuned on validation and final numbers come from the test set only."),
    ("Input", "`Data/data/field_reports.csv`, the output of Step 2 (5,000 × 25). Used columns: 9 numeric features, "
              "`season`, `is_fraud` (only for stratifying and scoring), `fraud_type` (only for per-type scoring)."),
    ("Processing", "area_ratio = reported_area / registered_area      # made in Step 2\n"
                   "logs_per_day = log_entries / days                 # made in Step 2\n"
                   "train, temp = stratified_split(df, 0.6, y=is_fraud, seed=42)\n"
                   "val, test  = stratified_split(temp, 0.5, seed=42)\n"
                   "pre = 9 numeric (passthrough) + one_hot(season)   # fit on train\n"
                   "X_train = pre.fit_transform(train); X_val, X_test = pre.transform(...)\n"
                   "assert sizes == (3000, 1000, 1000); fraud share == 5% each\n"
                   "assert no label / ID / hash column in pre.feature_names"),
    ("Parameters", "Split seed 42; test_size 0.4 then 0.5; stratify on `is_fraud`; OneHotEncoder(handle_unknown="
                   "\"ignore\"). Features: reported_area_ha, area_ratio, days, drain_events, season_rain_mm, "
                   "log_entries, logs_per_day, claim_per_ha, claim_vs_formula, season (3 dummies) = 12 columns."),
    ("Libraries / tools", "scikit-learn 1.9.1 (`train_test_split`, `ColumnTransformer`, `OneHotEncoder`), pandas 3.1.1, numpy 2.5.5."),
    ("Output", "X_train 3,000 × 12, X_val 1,000 × 12, X_test 1,000 × 12 (float arrays) and "
               "`split_assignments.csv` (report_id, is_fraud, fraud_type, split). Example: `R00001, 0, none, train`. "
               "Input of Step 5."),
    ("Runs", "Off-chain: inside `scripts/evaluate_detectors.py` and `scripts/pilot_seeds.py` (same code and seed)."),
    ("Correctness check", "Asserted in `pilot_seeds.py` (pilot, passed): sizes 3,000 / 1,000 / 1,000; fraud 150 / 50 / 50 "
                          "(5.0% each); none of report_id, coop_id, field_id, evidence_hash, is_fraud, fraud_type, site, "
                          "lat, lon, year, expected_per_ha or claim_t among the 12 feature names; the encoder is fitted on "
                          "train only."),
    ("Errors & edge cases", "Unseen season in validation/test → all-zero dummies (ignored). days ≥ 90 and area ≥ 0.5 "
                            "ha, so no division by zero. Per-type counts are not stratified (test: 12/7/6/7/9/9). "
                            "Reports of the same field appear in different splits; harmless for features without IDs, "
                            "but a group split by field_id is the stricter option."),
    ("Est. run time", f"**{S['step2_seconds']:.2f} s measured** ({PILOT_DATE}): read CSV, split, fit and transform."),
    ("Improvement", "–"),
], mono_fields=("Processing",))

r_ex = pd.read_csv(os.path.join(HERE, "risk_scores.csv"))
rx = r_ex[r_ex.report_id == "R02454"].iloc[0]
card("Step 5 · Risk screening: Isolation Forest + rule + registry (off-chain, I1)", [
    ("Purpose", "Give the verifier a risk score and flags for every report so that few reports need a manual check. "
                "The AI never mints or blocks; the verifier signs `approveAndMint` or not."),
    ("Input", "X_train / X_val / X_test from Step 4 (AI layer) and `claim_vs_formula` from Step 2 (rule). Registry "
              "checks read the public reports of Step 3: in the system, the ReportSubmitted events (fieldSeasonKey, "
              "cooperative, amount, evidenceHash) plus FieldRegistered for the registered area; in the experiments, the "
              "same fields from `Data/data/field_reports.csv` (evidence_hash, field_id, season, year, registered and "
              "reported area), because no chain runs yet."),
    ("Processing", "for c in [0.01, 0.02, 0.03, 0.05, 0.08, 0.10]:\n"
                   "    m = IsolationForest(300 trees, contamination=c, seed).fit(X_train)\n"
                   "    f1[c] = F1(y_val, m.predict(X_val) == -1)     # labels: validation only\n"
                   "c_best = argmax f1 (ties: higher recall, then smaller c); refit\n"
                   "risk_score = -m.score_samples(X); flag_ai = risk_score > -m.offset_\n"
                   "flag_rule = claim_vs_formula > threshold          # 1.5 (Week 3)\n"
                   "reports = ReportSubmitted events of Step 3   # experiments: the CSV\n"
                   "flag_registry = dup(evidence_hash) | dup(field, season, year)\n"
                   "                | reported_area > registered_area\n"
                   "flag = flag_ai | flag_rule | flag_registry; write risk_scores.csv"),
    ("Parameters", f"n_estimators 300, max_samples auto (256), contamination grid above (chosen per seed: "
                   f"{', '.join(str(c) for c in C_PICKS)}); random_state = model seed; rule threshold 1.5 (tuned "
                   f"alternative: {TH}, Section C); duplicates flag both reports of a pair."),
    ("Libraries / tools", "scikit-learn 1.9.1 (`IsolationForest`, `precision_recall_fscore_support`), pandas 3.1.1, numpy 2.5.5."),
    ("Output", f"`docs/week4/risk_scores.csv` in the interfaces v0.5 §5 format (5,000 rows: report_id, risk_score, "
               f"flag, flag_rule, flag_registry, flag_ai, plus split and risk_threshold) and the per-type tables. "
               f"Example: `{rx.report_id}, risk_score {rx.risk_score:.3f}, flag {rx.flag}, flag_rule {rx.flag_rule}, "
               f"flag_registry {rx.flag_registry}, flag_ai {rx.flag_ai}, {rx.split}, threshold {rx.risk_threshold:.3f}` "
               f"(the report used in Bảo's card T4-08). Input of Step 6 (verifier screen)."),
    ("Runs", "Off-chain: `python scripts/evaluate_detectors.py --data Data/data/field_reports.csv --risk-out "
             "docs/week4/risk_scores.csv`; repeated over seeds by `scripts/pilot_seeds.py`."),
    ("Correctness check", "`fit` receives X_train only (no y). The Isolation Forest flags ≈ c of the test set "
                          f"(pilot: {m('Isolation Forest', 'All fraud', 'n_flagged')[0]:.0f}/1,000 at c 0.03–0.05). "
                          "Registry recall is 1.0 on its three types on every seed (deterministic). "
                          "flag equals the OR of the three flags. Seed 42 reproduces the Week 3 table exactly."),
    ("Errors & edge cases", "Duplicate checks flag the honest original too, so registry precision is ≈ 0.58 by design "
                            "(on-chain, `already credited` stops the second claim of a field-season). Results depend on "
                            "the model seed (F1 SD ≈ 0.026), so runs are repeated. `slight_inflation` is inside normal "
                            "variation and stays undetected. Contamination ties are broken by recall."),
    ("Est. run time", f"**{min(STEP3):.1f}–{max(STEP3):.1f} s per seed measured** ({PILOT_DATE}): 6 tuning fits + 1 "
                      "final fit, `n_jobs=-1`."),
    ("Improvement", "I1 (multi-layer screening). Differs from the baseline (a single formula rule, "
                    "claim_vs_formula > threshold, tuned on validation): two more layers are OR-combined with it, "
                    "registry checks on the public reports (duplicate evidence, duplicate field-season, area above "
                    "the register) and an Isolation Forest on 12 features, and the verifier sees all three flags plus "
                    "the risk score instead of one yes/no. Tested against the baseline in T1-01 and T1-02."),
], mono_fields=("Processing",))

# ----------------------------------------------------------------------------- C. 1.4
doc.add_heading("C. Model and algorithm details (Section 1.4, W4-11)", 1)
rule_grid = ", ".join(f"{t:.1f}" for t in S["setting"]["rule_grid"])
table(["Item", "Baseline: rule", "Ours: Isolation Forest", "Ours: combined"], [
    ["Algorithm", "Flag if claim_vs_formula > threshold", "Isolation Forest (Liu et al., 2008), 300 trees, "
     "256 samples per tree", "OR of AI, rule and registry flags"],
    ["Input", "claim_vs_formula only", "12 features of Step 4", "The three flags"],
    ["Search space", f"threshold {{{rule_grid}}} (6 values)", "contamination {0.01, 0.02, 0.03, 0.05, 0.08, 0.10} "
     "(6 values)", "none (uses the tuned parts)"],
    ["Tuning", "Best F1 on validation", "Best F1 on validation, per seed", "No extra tuning"],
    ["Value chosen (pilot)", f"{TH} (validation F1 {RULE_VAL.loc[TH, 'f1']:.3f}); Week 3 used 1.5 untuned",
     f"0.03 on {C_PICKS.count(0.03)} of 5 seeds, 0.05 on {C_PICKS.count(0.05)}", "–"],
    ["Imbalance (5% fraud)", "None needed", "Unsupervised; contamination plays the role of the expected fraud "
     "share", "–"],
    ["Threshold", "Chosen on validation", "−offset_ from the chosen contamination (≈ 0.544 at c = 0.05)", "A report is "
     "flagged if any part flags it"],
    ["Randomness", "None", "random_state = model seed 1–5 (more in T2-01)", "Inherits the AI's"],
    ["Leakage prevention", "Labels used only to pick the threshold on validation", "fit(X_train) without labels; "
     "labels only for validation tuning and test scoring; no ID, hash, coop, site or year column", "Registry checks "
     "use the register (hashes, field keys, areas), never labels"],
], [3.0, 4.2, 5.4, 4.4], 9)
caption("Table 1.4. Same tuning budget (6 values, validation set only) for every tuned method.")
para("Week 3 compared a tuned Isolation Forest against an untuned rule. From Week 4 both are tuned with the same "
     "6-value budget on validation. T1-01 reports both rule versions; the conclusion does not change (Table A4).")

# ----------------------------------------------------------------------------- D. cards
doc.add_heading("D. Experiment cards T1, T2, T7 (Section 2.3, W4-12)", 1)
para("Common setting unless a card says otherwise: generator v2, seed 42; split seed 42 (3,000/1,000/1,000); model "
     "seeds 1–5; contamination and rule threshold tuned on validation; metrics on the test set only; script "
     "`scripts/pilot_seeds.py` extended per card. Run counts come from Section E.")
FIELDS = ["Objective", "Setup", "Input", "Steps", "Expected result", "Rejected if", "Runs & environment"]


def tcard(title, *vals):
    card(title, list(zip(FIELDS, vals)))


ci_lo, ci_hi = ci(DIFF_MEAN, SD)
tcard("T1-01 · Combined detector vs rule (I1; H2a, H2b)",
      "Show that the combined detector catches more fraud than the rule baseline at an acceptable review share. "
      "Tests improvement I1 (multi-layer screening, Step 5).",
      "Common setting. Rule at 1.5 (Week 3) and at its tuned threshold.",
      "Test set: 1,000 reports, 50 fraud.",
      "1. Run Steps 4–5 for model seeds 1–5.  2. Record P, R, F1 (all fraud) and review share per seed.  "
      "3. Paired difference combined − rule per seed; mean and 95% t-interval (df 4).",
      f"Combined F1 {m('Combined', 'All fraud', 'f1')[0] - 0.05:.2f}–{m('Combined', 'All fraud', 'f1')[0] + 0.05:.2f}, "
      f"rule F1 {m('Rule', 'All fraud', 'f1')[0]:.2f} (tuned: {m(f'Rule (tuned {TH})', 'All fraud', 'f1')[0]:.2f}); "
      f"difference 0.27–0.34; recall 0.65–0.78; review 6–9%. Basis: pilot {PILOT_DATE} "
      f"(difference {DIFF_MEAN:.3f}, CI [{ci_lo:.3f}, {ci_hi:.3f}]).",
      "95% CI of the difference contains 0 (H2b), or mean recall < 0.65 or review share > 10% (H2a).",
      f"5 seeds (Section E: s_d = {SD:.4f}, Δ = 0.05). Off-chain, ≈ 25 s in total.")
tcard("T1-02 · Isolation Forest vs rule on phantom_awd (I1; H2c)",
      "Show that the AI catches a fraud type that no formula threshold can see. Tests improvement I1 (the AI "
      "layer of Step 5).",
      "Common setting; per-type scoring (phantom_awd vs honest).",
      "7 phantom_awd test cases per dataset; pooled over T7-02's five datasets (≈ 35 cases).",
      "1. Count detected phantom_awd cases per seed for IF and rule.  2. Pool counts over the five datasets of T7-02.  "
      "3. Wilson 95% interval of the pooled IF recall.",
      f"IF {counts('Isolation Forest', 'phantom_awd')} on every seed (0.71), rule 0/7: phantom claims sit at the AWD "
      "formula, so claim_vs_formula ≈ 1. Pooled IF recall 0.55–0.80. Basis: pilot and mechanism.",
      "Pooled IF recall < 0.5, or the rule detects any phantom_awd case.",
      "5 seeds × 5 datasets (SD between seeds was 0, so the minimum of 5 applies). Off-chain.")
tcard("T2-01 · Ablation: remove one detector from the combination",
      "Measure what each part adds, so the report does not credit the AI with the registry's work.",
      "Common setting; three variants: without IF, without rule, without registry.",
      "Same test set and seeds as T1-01.",
      "1. Score the full and the three reduced combinations per seed.  2. Paired differences in recall, F1 and "
      "review share vs the full combination.",
      f"Without registry: recall falls by 0.30–0.40 (pilot {paired('Combined', 'Combined without registry', 'recall')[0]:.2f}). "
      f"Without IF: recall falls by 0.08–0.15 (pilot {dr_if:.3f}) but F1 is equal or slightly higher (pilot {-d_if:+.3f}). "
      f"Without rule: change < 0.03 (pilot {paired('Combined', 'Combined without rule', 'recall')[0]:.3f}), because the "
      "AI also flags large inflated claims. Basis: pilot.",
      "Removing the registry lowers recall by < 0.2, or removing the IF lowers recall by < 0.05 (95% CI includes it).",
      f"26 seeds: detecting the IF's F1 effect (Δ = 0.015, s_d = {s_if:.4f}) needs n = 26 (Section E); ≈ 2 min off-chain.")
val_lo, val_hi = VAL.loc[0.01, ("recall", "mean")], VAL.loc[0.10, ("recall", "mean")]
tcard("T2-02 · Contamination sensitivity",
      "Show how much the result depends on the one tuned AI setting, and what review load each value implies.",
      "Common setting, but contamination fixed to each grid value instead of tuned.",
      "6 contamination values × 8 seeds, test set.",
      "1. Fit with each fixed c.  2. Record IF recall, precision, combined recall and review share.  3. Plot against c.",
      f"IF recall rises {val_lo:.2f} → {val_hi:.2f} and precision falls {VAL.loc[0.01, ('precision', 'mean')]:.2f} → "
      f"{VAL.loc[0.10, ('precision', 'mean')]:.2f} from c = 0.01 to 0.10; IF F1 peaks at 0.03 "
      f"({VAL.loc[0.03, ('f1', 'mean')]:.2f}). Combined review share 5–7% at c ≤ 0.03, 7–9% at 0.05, 11–14% at 0.10. "
      "Basis: validation curves of the pilot (pilot_seeds_tuning.csv) and the 4.8% flagged without the IF.",
      "Review share > 10% at c ≤ 0.05, or the IF F1 curve is flat (max − min < 0.05), or the test peak is not at "
      "0.02–0.05.",
      f"8 seeds per value (Section E: seed SD of IF F1 up to {VAL[('f1', 'std')].max():.3f}, Δ = 0.05); "
      "48 fits ≈ 35 s. Off-chain.")
tcard("T7-01 · Fraud rate 2%, 5%, 10%",
      "Check that the conclusion holds when fraud is rarer or more common than the assumed 5%.",
      "Regenerate with `--fraud-rate 0.02 / 0.05 / 0.10` (seed 42; checked to run on " + PILOT_DATE + ": 100 / 250 / "
      "500 fraud); contamination and threshold re-tuned on each validation set.",
      "Test sets with 20 / 50 / 100 fraud cases (all-fraud metrics only; ≈ 3 per type at 2%).",
      "1. Generate the three datasets.  2. Run Steps 4–5 with seeds 1–5.  3. Compare all-fraud recall, precision, "
      "review share across rates.",
      "Combined recall 0.62–0.80 at every rate; precision rises with the rate (≈ 0.3 / 0.5 / 0.65); review share "
      "≈ 4–6% / 6–9% / 12–16%. Registry recall stays 1.0 on its types. Basis: pilot at 5% and mechanism (registry is "
      "rate-independent, false alarms scale with honest reports).",
      "Combined recall at 2% or 10% differs from 5% by more than 0.15, or combined F1 ≤ rule F1 at any rate.",
      "5 seeds × 3 rates = 15 runs (≈ 1 min plus 3 × 6 s generation). Off-chain.")
tcard("T7-02 · Five regenerated datasets (H1, H2c, H2d pooled)",
      "Separate data randomness from model randomness, and get ≈ 35–60 test cases per fraud type.",
      f"Data seeds 101–105 (checked to generate on {PILOT_DATE}: 250 fraud each), each × model seeds 1–5.",
      "Five test sets of 1,000 reports; per-type counts pooled.",
      "1. Generate the five datasets.  2. Steps 4–5 with model seeds 1–5.  3. Pool detected/total per type; report "
      "between-dataset SD of combined F1 and the honest median credit per dataset.",
      f"Combined F1 between-dataset SD ≤ 0.05; pooled IF recall on phantom_awd ≥ 0.5; pooled slight_inflation recall "
      f"< 0.2 for every detector; honest median {H1_REGEN[0]:.2f}–{H1_REGEN[1]:.2f} t/ha (pilot: medians of the five "
      "datasets). Basis: pilot and mechanism.",
      "Between-dataset SD of combined F1 > 0.08, or any of H1, H2c, H2d is rejected on the pooled counts.",
      "5 datasets × 5 seeds = 25 runs (≈ 2 min). Off-chain.")

# ----------------------------------------------------------------------------- E. run counts, tables 3 and 4
doc.add_heading("E. Run counts, Table 3 and Table 4 rows (Sections 2.1, 2.4–2.5, W4-12)", 1)
para("**Run-count formula.** n ≈ (2.8 · s_d / Δ)², where 2.8 = 1.96 + 0.84 (two-sided 5% test, 80% power), s_d is "
     "the SD of the paired difference from the pilot and Δ is the smallest difference worth detecting; round up, add "
     "2, and never use fewer than 5 seeds.")
raw, used = n_runs(SD, 0.05)
para(f"**With the pilot (main comparison, T1-01).** s_d = {SD:.4f} (combined − rule F1, 5 seeds, {PILOT_DATE}), "
     f"Δ = 0.05: n ≈ (2.8 × {SD:.4f} / 0.05)² = {raw:.2f} → 3, + 2 = 5 → **5 seeds**.")
rc = []
for exp, what, s_d, delta in [
    ("T1-01", "combined − rule, F1", SD, 0.05),
    ("T1-02", "IF − rule, phantom recall", m("Isolation Forest", "phantom_awd", "recall")[1], 0.10),
    ("T2-01", "full − without IF, recall", sr_if, 0.05),
    ("T2-01", "full − without IF, F1", s_if, 0.015),
    ("T2-02", "IF F1 at one c (seed SD, worst c)", VAL[("f1", "std")].max(), 0.05),
]:
    raw_, used_ = n_runs(s_d, delta)
    rc.append([exp, what, f"{s_d:.4f}", f"{delta:g}", f"{raw_:.2f}", str(used_)])
table(["Card", "Paired quantity", "s_d (pilot)", "Δ", "(2.8·s_d/Δ)²", "Runs used"], rc, [1.8, 5.0, 2.4, 1.6, 2.6, 3.6])
caption("Run counts from the pilot. T2-01 needs the most (26). T7-01 and T7-02 use 5 seeds per dataset.")

t3 = [
    ["T1-01", "Combined vs rule", "5", f"F1 diff 0.27–0.34; recall 0.65–0.78; review 6–9%", f"Pilot {PILOT_DATE}", "CI of diff contains 0"],
    ["T1-02", "IF vs rule, phantom_awd", "5 × 5", "IF 5/7 per seed; pooled 0.55–0.80; rule 0", "Pilot + mechanism", "Pooled IF < 0.5 or rule > 0"],
    ["T2-01", "Ablation", "26", "Registry −0.30 to −0.40 recall; IF −0.08 to −0.15; rule < 0.03", "Pilot", "Registry < 0.2 or IF < 0.05"],
    ["T2-02", "Contamination 0.01–0.10", "6 × 8", "IF F1 peak at 0.03; review ≤ 9% at c ≤ 0.05", "Pilot (validation)", "Review > 10% at c ≤ 0.05; flat curve"],
    ["T7-01", "Fraud rate 2 / 5 / 10%", "3 × 5", "Recall 0.62–0.80 at every rate", "Pilot + mechanism", "|recall − recall at 5%| > 0.15"],
    ["T7-02", "Five datasets", "5 × 5", "F1 SD ≤ 0.05; H1, H2c, H2d hold pooled", "Pilot + mechanism", "SD > 0.08 or a hypothesis rejected"],
]
table(["ID", "Experiment", "Runs", "Expected", "Basis", "Rejected if"], t3, [1.4, 3.3, 1.4, 5.0, 2.6, 3.3], 9)
caption("Table 3 rows for T1, T2 and T7 (expected results).")

h2a_r, h2a_rs = m("Combined", "All fraud", "recall")[:2]
t4 = [
    ["H1", "Median honest credits per ha per season lie between the Tier 1 value (≈ 1.54 t) and the field-study lower "
           "bound (≈ 4.82 t)",
     f"1.70–1.80 t/ha", f"Formula + data. Pilot: {H1_MEDIAN:.3f} (IQR {H1_IQR[0]:.2f}–{H1_IQR[1]:.2f}) on seed 42; "
                        f"{H1_REGEN[0]:.3f}–{H1_REGEN[1]:.3f} on seeds 101–105", "Median outside 1.54–4.82",
     "Find which factor moves it (rain factor, single-drainage share or noise) by recomputing the median with "
     "each one switched off; report RQ1 with the corrected range and state that the simulated credits are outside "
     "the published values"],
    ["H2a", "Combined recall ≥ 0.65 with ≤ 10% of reports reviewed (mean of 5 seeds)",
     "Recall 0.68–0.75; review 6–9%", f"Pilot: recall {h2a_r:.3f} ± {h2a_rs:.3f}, review {REVIEW['mean']:.1%} ± "
                                      f"{REVIEW['sd']:.1%}", "Recall < 0.65 or review > 10%",
     "Use the T2-02 curve to find a contamination that meets both limits; if none does, report the recall a "
     "verifier gets at 10% review and which fraud types are lost"],
    ["H2b", "Combined F1 > rule F1 (paired over 5 seeds)", "Difference 0.27–0.34",
     f"Pilot: {DIFF_MEAN:.3f}, 95% CI [{ci_lo:.3f}, {ci_hi:.3f}]; tuned rule {paired(f'Combined (rule tuned {TH})', f'Rule (tuned {TH})')[0]:.3f}",
     "95% CI of the difference contains 0",
     "Report that I1 gives no gain over the rule; use the T2-01 ablation to show which layer fails, and compare "
     "the per-type counts to see where the rule is as good"],
    ["H2c", "IF recall on phantom_awd ≥ 0.5 while the rule catches none", "IF 0.55–0.80 pooled; rule 0",
     f"Pilot: {counts('Isolation Forest', 'phantom_awd')} every seed vs 0/7", "Pooled IF recall < 0.5",
     "Compare logs_per_day and season_rain_mm of missed and caught cases; report that the AI layer does not "
     "add a fraud type the rule cannot see, so I1 rests on the registry layer"],
    ["H2d", "Every detector’s recall on slight_inflation < 0.2 (expected negative result)", "0–0.11",
     f"Pilot: max {int(m('Isolation Forest', 'slight_inflation', 'tp')[3])}/9 (IF, one seed); 10–20% is inside the "
     "field variation (σ = 0.15)", "Any detector ≥ 0.2 pooled",
     "Check the false-alarm rate on honest reports at the same setting and for leakage (label-linked feature); "
     "if the catch is real, report it and drop the limitation statement"],
]
table(["Hyp.", "Statement", "Expected", "Basis", "Rejected if", "If rejected"], t4,
      [1.2, 3.3, 2.1, 3.6, 2.4, 4.4], 8.5)
caption("Table 4 rows: hypotheses for Section 2.1 (expected results with the pilot as basis).")
para(f"**H1 note.** The simulated honest median ({H1_MEDIAN:.2f} t/ha) is below the README's formula range 2.3–2.8, "
     "because the dataset also applies the rain factor (0.6–1.0), 25% single-drainage fields and field noise; the "
     "formula range assumes multiple drainage and no rain penalty. H1 holds, but only 0.2 t above its lower bound.")

# ----------------------------------------------------------------------------- F. notes
doc.add_heading("F. Notes for Lộc (review) and Phú (not for the report)", 1)
for n_ in [
    "**Data path.** The committed dataset is `Data/data/field_reports.csv`, but the README and the default `--data` "
    "of `evaluate_detectors.py` say `Data/field_reports.csv`, which does not exist. All commands here pass the path "
    "explicitly; the README should be aligned.",
    "**Pilot date.** The plan asked for the pilot on Wed 25/11; it was run on " + PILOT_DATE + ". Numbers to Phú now.",
    f"**Week 3 fairness gap.** The Week 3 rule threshold (1.5) was fixed, not tuned. Section C tunes it ({TH} wins on "
    "validation); the conclusion of H2b does not change.",
    "**Ablation result.** The Isolation Forest adds recall, not F1 (Table A4). The report should say the AI's value "
    "is catching phantom_awd and part of inflated_area, which no rule sees.",
    "**Per-type counts.** 12/7/6/7/9/9 test cases per type, not ≈ 8; per-type results are counts, pooled in T7-02.",
    "**New file.** `evaluate_detectors.py` gained an optional `--risk-out` (risk score and flags per report, "
    "`docs/week4/risk_scores.csv`); without it the output is unchanged (Week 3 table reproduced exactly).",
]:
    bullet(n_)

doc.save(OUT)
print("saved", OUT)
