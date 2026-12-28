# Anomaly card: controlled synthetic anomalies on real records (SCFF27 Q2a)

Card for the SCFF27 paper, task P-17. Owner: Nguyễn Thị Quỳnh Nhi; reviewer: Nguyễn Thanh Lộc. Status: approved by Lộc 28/12/2026 (his rerun of P-17 matched); rerun on paper/e1 986b494 (N8 an uncertain total).

| | |
|---|---|
| Question | Q2a: how strong must an anomaly be before our checks catch it? |
| Base data | `Data/real/vo2020/vo2020_sites.csv` → E1 standard table: the 73 measured Vo et al. 2020 site-seasons (36 sites), unchanged |
| Config | `configs/SCFF_Q2a.yaml` |
| Built by | `scripts/paper/scff_q2a_anomalies.py` (imports Đạt's `scripts/paper/scff_e1_false_alarms.py`) |
| Labelled sets | `Data/derived/anomalies_field/` (base records, injection log, SHA-256 per set) |
| Change log | `results/DEVIATIONS.md` D33 |

**What "controlled" means here.** The base records are real field measurements and are never edited. Every anomaly is synthetic: it is injected by a script into a copy of the real records, with a fixed type, a fixed strength, a fixed share of rows and a fixed seed. Every injected row carries its type and strength as a label, and every untouched real record is a negative. The same seed always rebuilds the same set, byte for byte (checked by SHA-256). We call these rows **injected anomalies**, never "fraud". The 37 Verra AMS-III.AU projects are **rejected after review** (or "over-issued per Verra"); they are Lộc's Q2b and are not used here.

## 1. Why we inject anomalies

No real field record in our data is labelled as a false claim, and labels on real carbon claims would be contested. The lecturer asked (21/12) for controlled synthetic anomalies on real records so that every positive has a known, clear label. This measures detection power on real honest variation, which the course could not do with simulated base data: the false alarms come from real fields, and an anomaly has to stand out against real field-to-field variation in baseline emissions.

## 2. Base records and how each one becomes a claim

- **Records:** the 73 measured site-seasons of Vo et al. 2020 (North 20, Central 29, South 24), read through the E1 standard table, so Q2a and E1 (Q1) use the same rows.
- **Claim per hectare,** with the system formula, as in E1: `claim_per_ha = rate × days × (1 − SF) × 28 / 1000`, with the record's own daily CH4 rate and cultivation days, SF = 0.55 (multiple drainage, IPCC 2019 Vol. 4 Ch. 5 Table 5.12) and GWP 28.
- **Expected value** under a factor set: `factor × days × (1 − SF) × 28 / 1000`. The rule's ratio `claim / expected` therefore equals `rate / factor` on an untouched record, and `k × rate / factor` after an inflation by `k`.
- **Factor sets** (Đạt's `configs/SCFF_E1.yaml`, D31): Tier 2 national (MONRE 2626/QĐ-BTNMT 2020, main), Tier 1 (1.22) and field study (2.96).
- **Added identifiers** (needed by the registry checks, not in the real data):
  - `evidence_id`: a synthetic stand-in for the IPFS hash of a record's evidence, unique per record (first 16 hex digits of SHA-256 of source row, site, season and year).
  - `year_proxy`: the year is not in Vo et al.'s Tables 1–3 (it waits for P-36). Repeated (site, season) rows are different years (Vo card, known issue 2), so the occurrence number within (site, season) stands in for the year in the field-season key. **It is replaced by the real year once P-36 is in.**
  - `submit_order`: the record's row order. An injected duplicate is submitted right after its source.
- **Assumption carried over from E1:** an honest field achieves the SF it claims, and Vo's rate is its own baseline. False alarms therefore come from baseline variation between fields only.

## 3. Anomaly types and strengths

Reused from the course fraud code (`Data/generate_reports.py`, `inject_fraud`), now injected into real records. One labelled set holds one type at one strength.

| Type | What changes in the injected row | Strengths | Why these values |
|---|---|---|---|
| `inflated_claim` | `claim_per_ha × k` | k = 1.1, 1.2, 1.5, 2, 3 | 1.1–1.2 is the course "slight inflation" (made to stay under the rule); 1.5 is the rule's own threshold; 2–3 covers the course "inflated claim" range (1.6–3.0). |
| `phantom_awd` | the claimed regime stays multiple drainage, the true regime becomes flooded; **no number changes** | none (1.0) | An AWD cut claimed for a field that stayed flooded. In the course the signal was sparse water-level logs; the real records have no logs, drain counts or rainfall, so nothing the system sees changes. It is kept as a **negative control and as the field-level limit**: a detector that flags it more often than its false-alarm rate is reacting to noise. |
| `duplicate_evidence` | `evidence_id` copied from another (untouched) real record; submitted after it | none | The same evidence reused for a second claim. |
| `duplicate_field_season` | site, region, zone and year key copied from another untouched real record (same region and season when one exists, else same season); the row keeps its own numbers; submitted after it | none | A second claim for a field-season already claimed. |
| `inflated_area` | reported area × 1.3 to 2 | project level only (P-20) | Vo et al. report per hectare, so there is no area at field level. Injected into real project claims after Lộc's extraction (P-24). |

## 4. Shares, seeds and labels

- **Injection share:** 5 % and 10 % of the 73 records, that is round(3.65) = 4 and round(7.3) = 7 rows per set.
- **Seeds:** 1–200. 73 records is small, so every result is the mean over 200 seeds with its SD and 2.5–97.5th percentiles.
- **Same rows for every type and strength.** The rows are drawn from `numpy.random.default_rng([seed, rate × 1000])`, so for a given seed and share every type and strength hits the same rows (common random numbers): the recall curve over strength changes only because of the strength. Sources for duplicates come from the other rows, drawn with `default_rng([seed, rate × 1000, type code])`.
- **One type and one strength per set** (deviation from the plan's snippet, which mixed five strengths in one set): with 7 injected rows, a mixed set has about 1.4 rows per strength, too few for a per-seed recall at each strength. D33.
- **Sets:** 200 seeds × 2 shares × 8 (type, strength) pairs = 3,200 labelled sets, plus the 200 unmodified sets used for false alarms.
- **Labels on every row:** `label` (`none` or the type), `strength` (k, or 1.0), `source_row_id` (for duplicates). The injection log keeps the claim before and after for every inflated row.

## 5. Detectors

| Detector | What it checks | Rows scored |
|---|---|---|
| Rule | `claim / expected > 1.5` (strict), the contract and E1 rule, under each factor set | all 73 |
| Registry | duplicate `evidence_id` (the later use is flagged, as the contract rejects it) or duplicate field-season key (site, season, year) | all 73 |
| Isolation Forest | unsupervised, on `claim_per_ha`, `claim_vs_formula` (Tier 2) and `days`; 300 trees, `max_samples` auto | test half |
| Combined | flagged by the rule (Tier 2), the registry or Isolation Forest (sent to review) | test half |

**Isolation Forest never sees labels.** In each seed the 36 sites are split in half, grouped by site (`GroupShuffleSplit`), so a site's seasons never sit on both sides. The forest is fitted on the validation half with no labels. The contamination is then chosen on the validation half by F1 from {0.01, 0.02, 0.03, 0.05, 0.08, 0.10, 0.15, 0.20} (ties: higher recall, then smaller contamination, as in the course T1-01). All Isolation Forest results come from the test half only. Choosing the contamination per set with the validation labels favours Isolation Forest, so its recall is an upper bound for this feature set. A sensitivity run adds one-hot season and region.

**Features.** Only what the system sees for these records: the claim, its ratio to the Tier 2 formula and the season length. The course features area, drain events, water-level logs and season rainfall do not exist in the real records. That is the field-level limit (Section 7).

## 6. Metrics

- **Recall:** injected rows flagged ÷ injected rows, per type, strength, share and detector.
- **Recall on rows not flagged before** (rule only): the rule already flags 22 of the 73 untouched records under Tier 2 (E1). Raw recall counts those rows as caught whatever the strength, so we also report recall on injected rows the rule did not flag before injection.
- **False-alarm rate** on the unmodified real records (no injection), per detector. For the rule this equals E1 (Tier 2 22/73, Tier 1 46/73, field study 12/73), as the script checks.
- **Population value** for the rule: the exact share of the 73 records flagged after × k (no sampling), the value the seeds estimate.
- Summary: mean, SD and 2.5–97.5th percentiles over seeds, and the pooled rate (Σ caught ÷ Σ injected).

## 7. Limits (state these in the paper)

1. **Field-level limit.** The real records carry a daily CH4 rate, a season length and a region-season, nothing else the system checks. A phantom AWD claim, or any anomaly that does not change the claimed number, cannot be seen at field level by the rule or by Isolation Forest on these records; only evidence (water-level logs, remote sensing) could show it. The results say how strong a *numeric* anomaly must be, not whether the system can see a cut that never happened.
2. **Synthetic anomalies.** The positives are made by us. Their types follow the course design and the plan, not observed behaviour, and the strengths are fixed values, not estimates of real practice.
3. **Small base.** 73 records from 36 research sites (IAE and IRRI), repeated across seasons and years. The 200 seeds show the spread due to which rows are injected; they do not add information about other fields.
4. **Registry checks are exact by construction.** With a unique key, a duplicate is caught every time and nothing else is flagged. The useful result is what happens when the key is incomplete: keyed on (site, season) without the year, the field-season check flags 9 untouched records (the later rows of C12 M, C13 M, C14 E ×2, C14 M ×2, S7 L, S8 M, S10 E).
5. **Same assumption as E1:** honest fields achieve the SF they claim; Vo's rates are baseline (continuously flooded) and some sites had organic inputs (Vo card, known issue 5).
6. **Year pending.** `year_proxy` stands in for the year until P-36.

## 8. Interface for P-20 (project level, after Lộc's P-24)

P-20 reads Lộc's P-23/P-24 extraction (`Data/real/verra_amsiiiau/p23_template/`), one row per monitoring period in `p23_monitoring_periods`: `project_id`, `period_id`, `period_start`, `period_end`, `area_ha`, `area_basis`, `seasons`, `seasons_per_year`, `er_claimed_tco2e`, with `country` and `region` from `p23_projects`.

- **Claim per season = `er_claimed_tco2e` / `seasons`** (Lộc, 28/12). The claimed emission reductions are the claim; `credits_issued` and `credits_issued_total` are what the registry issued, a different value, and are **not** used as the claim.
- Claim per hectare per season (for the cap) = `er_claimed_tco2e` / `seasons` / `area_ha`.
- `seasons` is the total in the period as stated in the ER tables (guide P-23), not `seasons_per_year` × period length.
- Open point for Lộc: rows with `area_basis` = `cumulative_seasons` (area already summed over seasons) or `unclear`; dividing by `seasons` again would count the seasons twice. Until agreed, these rows are reported separately.

Planned injections: `inflated_area` (× 1.3, 1.5, 2) and `inflated_claim` (× 1.1 to 3) on `area_ha` and `er_claimed_tco2e`. Planned detectors: the 6 t CO2e/ha/season cap from the contract (`MAX_PER_HA`), the same registry checks and Isolation Forest with the settings above. Same output format as P-19.

## Maintenance

- Any change to a type, strength, share, seed or detector setting goes in `configs/SCFF_Q2a.yaml` and in `results/DEVIATIONS.md`.
- Every number reported from these runs is in `results/RESULTS_MANIFEST.csv` with this script.
- Once P-36 fills the year, `year_proxy` is replaced and the runs are repeated.
