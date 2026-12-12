"""Build compact paper tables and a self-contained Overleaf main.tex.

Run at repository root: python scripts/build_phu_paper.py
Compile source with the unchanged LNCS class:
pdflatex -output-directory=docs/week5/phu docs/week5/phu/main.tex
bibtex docs/week5/phu/main
pdflatex -output-directory=docs/week5/phu docs/week5/phu/main.tex  # twice

Source paper uses repo-root paths; generated main_overleaf.tex embeds those same assets.
No scenario is executed and no unavailable result is estimated by this script.
"""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT/'docs/week5/phu'


def rows(path):
    with (ROOT/path).open(newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def table(caption, label, spec, headings, data, note=''):
    body = ['\\begin{table}[htbp]', '\\centering',
            f'\\caption{{{caption}}}\\label{{{label}}}',
            '\\begin{tabular}{@{}'+spec.replace('p{', 'L{')+'@{}}', '\\toprule',
            ' & '.join(headings)+r' \\', '\\midrule']
    body += [' & '.join(map(str, row))+r' \\' for row in data]
    body += ['\\bottomrule', '\\end{tabular}']
    if note:
        body += ['\\par\\smallskip{\\footnotesize '+note+'}']
    return '\n'.join(body+['\\end{table}', ''])


def status_tables():
    """Current evidence, not an assertion about unobserved runs on owner machines."""
    status = {r['scenario_id']: r for r in rows('results/SCENARIO_STATUS.csv')}
    data = []
    groups = ['T1-01', 'T1-02', 'T1-03', 'T1-04', 'T1-05', 'T2-01', 'T2-02',
              'T3-01--22', 'T4-01--06', 'T4-07--11', 'T4-12--13',
              'T5-01--07',
              'T5-L', 'T6', 'T7-01', 'T7-02', 'T7-03']
    grouped = {}
    for name, prefix, first, last, raw in [
        ('T3-01--22', 'T3', 1, 22, 'J'),
        ('T4-01--06', 'T4', 1, 6, 'J'),
        ('T4-07--11', 'T4', 7, 11, 'D, J'),
        ('T4-12--13', 'T4', 12, 13, 'J'),
    ]:
        members = [status[f'{prefix}-{n:02}'] for n in range(first, last+1)]
        complete = [row for row in members if row['status'] == 'Complete']
        state = 'C' if len(complete) == len(members) else ('P' if complete else 'N')
        result = ', '.join(dict.fromkeys(row['paper_result_ids'] for row in complete
                                       if row['paper_result_ids'])) or '--'
        grouped[name] = (f'{len(members)} cards / {len(complete)}', state, raw, result)
    gas_cards = [status[f'T5-{n:02}'] for n in range(1, 8)]
    gas_complete = all(row['status'] == 'Complete' for row in gas_cards)
    gas_calls = sum(int(row['retained_runs'].split()[0]) for row in gas_cards)
    grouped['T5-01--07'] = (f'410 calls / {gas_calls}',
                              'C' if gas_complete else 'P', 'G', 'R21--25')
    for identifier in groups:
        if identifier in grouped:
            plan, state, raw, result = grouped[identifier]
        else:
            row = status[identifier]
            plan, state, raw, result = (row[k] for k in
                                       ('paper_count', 'paper_state', 'raw_key', 'paper_result_ids'))
        data.append((identifier, plan, state, raw, result or '--'))
    text = table('Part 1 (R13): plan and retained official evidence on 9 December (main \\texttt{492f808}). '
                 'Functional/security cases and T5 gas cards are grouped; '
                 'the CSV retains one row per individual ID.', 'tab:progress',
                 'p{0.15\\linewidth}p{0.30\\linewidth}cp{0.07\\linewidth}p{0.17\\linewidth}',
                 ['Scenario', 'Plan / retained', 'State', 'Raw', 'Result'], data,
                 'C = Complete for the stated output; P = Partial; N = Not run (no retained '
                 'official output). N does not establish that an owner has never executed a local run. '
                 'R6 retains 44/44 passing JUnit cases. T5 counts show the registered default-hardfork '
                 'calls; the amsterdam addition is separate (D23). T6 is Partial: Anvil 3+3 runs and one '
                 'Sepolia T6-01 run are retained (R54--55); the Sepolia repeats remain open (D22). '
                 'T5-L has 80 transactions: W2 on 8 December and W1 on 9 December, late (D12/D27).')
    text = text.replace('\\centering\n', '\\centering\\small\n', 1)
    text += r'''\noindent\textbf{Raw-file key.} All paths are relative to \texttt{results/}.
M: \path{raw/<scenario>_runs.csv}; A: \path{raw/T1-03_attacks.csv};
B: \path{raw/T1-04_sequences.csv}; C: \path{raw/T1-05_gas.csv};
D: \path{raw/T4-08_09_design_limits.csv}; J: \path{raw/T3_T4_tests.xml};
G: \path{raw/T5_gas.csv}; L: \path{raw/T5-L_latency.csv}; F: \path{logs/sepolia_flow.csv}.
M/J/G and W1/W2 latency are retained outputs.
The full per-ID ledger records target units, source, retained counts and missing evidence.
'''
    (ROOT/'results/tables/Tab_W5_progress.tex').write_text(text, encoding='utf-8')
    milestone = [
        ('Lecturer feedback', '4 Dec: explain the dataset in more detail', 'Expanded Dataset, Sect. 4.1'),
        ('Leader feedback, 7 Dec', 'Freeze +2 h 14 min; Results Tue 8 Dec', 'D14, D15, D20; threshold 1.5 retained'),
        ('M1 implementation', r'\texttt{m1-impl}: \texttt{4467e99}', 'Tag observed; no tag-time inference'),
        ('M2 configuration', r'\texttt{m2-freeze}: \texttt{499c8e6}', 'Contracts frozen; runner additions D10'),
        ('M3 tests', r'\texttt{m3-tests}, 9 Dec (after the 12:00 target)', 'T6 Partial (D22); others final'),
        ('M4 paper/release', '10 Dec target', 'v1.0-report released 9 Dec'),
    ]
    text = table('Part 0 (R16): feedback responses and milestone evidence. Targets are not '
                 'completed gates; full hashes and changes are in DEVIATIONS.', 'tab:status',
                 'p{0.23\\linewidth}p{0.31\\linewidth}p{0.36\\linewidth}',
                 ['Item', 'Evidence / target', 'Response / status'], milestone)
    text = text.replace('\\centering\n', '\\centering\\small\n', 1)
    (ROOT/'results/tables/Tab_W5_status.tex').write_text(text, encoding='utf-8')


def verdict_table(attacks, reuse, gas):
    ours = next(r for r in reuse if r['Method'] == 'ours')
    base = next(r for r in reuse if r['Method'] == 'baseline')
    kb = next(r for r in gas if r['Network'] == 'anvil' and r['Method'] == 'ours'
              and r['Evidence size (B)'] == '1024')
    # ML verdicts: Nhi's merged results_ml.tex (R37--46, D25/D26).
    # Chain verdicts: R6 and registered default-hardfork R21/R22; H3d from both windows (R26--28).
    data = [
        ('H1', r'Honest median 1.54--4.82 t/ha', '1.724--1.751; 5 datasets (R43)', 'Sanity check'),
        ('H1b', 'Tier 2 closer than Tier 1 in all five datasets', '5/5 datasets (R45)', 'Supported'),
        ('H2a', r'Recall $\geq .65$; review $\leq 10\%$ at 5\% fraud', '.712 recall; .069 review; $n=5$ (R37)', 'Supported'),
        ('H2b', r'Paired F1 difference: lower 95\% bound $>0$', '+.335; 95\\% CI [.303, .368] (R38)', 'Supported'),
        ('H2c', r'Phantom-AWD IF recall $\geq .50$; rule 0', '.80; Wilson [.66, .89]; 46 distinct cases (R39)', 'Supported'),
        ('H2d', r'Slight-inflation recall $<.20$ per detector', '.08 IF/combined; 0 rule/registry (R44)', 'Supported'),
        ('H3a', r'Mean gas estimate error $\leq50\%$ per configuration', '41/41; 10 calls/configuration (R21--22)', 'Supported'),
        ('H3b', 'All specified state/event/revert checks pass', '44/44; 0 failures/errors/skips (R6)', 'Supported'),
        ('H3c', r'Later-mint gas change $<1\%$ (1 vs 100 prior)', r'+.002\%; $n=10$/state (R22)', 'Supported'),
        ('H3d', r'Registered latency limits in both windows$^{*}$', '5/8 medians below 12 s (11.28--11.49); 80/80 within 180 s (R26--28)', 'Not supported'),
        ('H3e', '8/8 blocked; all replay/domain property cases rejected',
         '8/8; 200/200 each (R1, R20)', 'Supported'),
        ('H3f', 'Ours 0 reuse; baseline at least one',
         f"{ours['With a reuse']}/200 vs {base['With a reuse']}/200 sequences (R10)", 'Supported'),
        ('H3g', r'Spread $\leq1\%$; saving $\geq80\%$ at 1 KB; 0 personal fields',
         f"{float(kb['Spread across sizes (pct)']):.3f}\\% spread; "
         f"{float(kb['Saving vs baseline (pct)']):.1f}\\% saving; "
         r'0 fields; $n=10$/size/design (R11)', 'Supported'),
    ]
    text = table('R15: hypothesis audit on 9 December. ML verdicts follow Nhi\'s merged Results; '
                 'H1 is a sanity check after feedback of 11 December (D30), excluded from the supported count. H3a/H3c use the registered default hardfork; H3d includes both windows.',
                 'tab:verdict', 'lp{0.31\\linewidth}p{0.31\\linewidth}l',
                 ['ID', 'Expected / acceptance criterion', 'Observed ($n$, uncertainty)', 'Verdict'], data,
                 r'$^{*}$ H3d is rejected if any median in either window is outside 12--24 s: W1 report '
                 '11.49, mint 11.29, buy 11.28 and W2 mint 11.32, retire 11.33 s are below 12 s; none is above '
                 '24 s. T7-01 at 10\\% fraud is borderline (D26), not a clean '
                 'robustness pass. T6 (DApp end-to-end; no hypothesis) is Partial: Anvil 3+3 runs, '
                 'Sepolia 1 (T6-01) (R54--55, D22). Wilson intervals use distinct cases (D25). '
                 'No CI is inferred for deterministic attack/sequence counts; gas ranges appear '
                 r'in Table~\ref{tab:paper-gas}.')
    text = text.replace('\\centering\n', '\\centering\\small\n', 1)
    (ROOT/'results/tables/Tab_W5_verdicts.tex').write_text(text, encoding='utf-8')


def main():
    attacks = rows('results/tables/Tab_T1-03_attacks.csv')[:8]
    names = ['Replay', 'Second nonce, same field-season', 'Second cooperative, same plot',
             'Amount above public claim', 'Evidence reuse', 'Cross-domain approval reuse',
             'Copied approval: recipient theft', 'Zero amount']
    data = [(i+1, names[i], a['Ours blocked'], a['Baseline blocked']) for i,a in enumerate(attacks)]
    text = table('T1-03 (R20): attacks blocked. Copied approval cannot steal the recipient in either method; '
                 'the baseline nevertheless permits repeat issuance.', 'tab:paper-attacks',
                 'rlcc', ['Case','Attack','Ours','Baseline'], data)
    reuse = rows('results/tables/Tab_T1-04_reuse.csv')
    text += table('T1-04 (R10): reuse and retirement gas. Each method has 200 sequences and ten gas calls.',
                  'tab:paper-reuse', 'lrrrr', ['Method','Reuse seq.','Actions','Forced seq.','Retire gas'],
                  [(r['Method'],r['With a reuse'],r['Reuses'],r['With a forced reuse'],
                    f"{int(r['Retire gas mean']):,}") for r in reuse])
    gas = rows('results/tables/Tab_T1-05_gas.csv')
    data = []
    for size in [256,1024,4096]:
        selected = {r['Method']:r for r in gas if r['Network']=='anvil' and
                    r['Function']=='submitReport' and r['Evidence size (B)']==str(size)}
        ours, base = selected['ours'], selected['baseline']
        data.append((f'{size:,}', f"{int(ours['Gas mean']):,}",
                     f"{int(base['Gas mean']):,}",
                     f"{float(ours['Saving vs baseline (pct)']):.1f}\\%"))
    text += table('T1-05 (R11): default-Anvil report gas, ten calls per method/size.',
                  'tab:paper-gas', 'rrrr', ['Evidence (B)','Ours (gas)','Baseline (gas)','Saving'], data,
                  'Observed ranges: ours 75,720--75,756; baseline 389,033--389,057 (256 B), '
                  '933,137--933,161 (1,024 B), 3,109,553--3,109,577 (4,096 B).')
    (ROOT/'results/tables/Tab_W5_chain_paper.tex').write_text(text,encoding='utf-8')
    status_tables()
    verdict_table(attacks, reuse, gas)
    related = table('R12: Selected approaches and the boundary of their reuse in GreenPaddy. '
                    'This is a scope comparison, not measured performance.', 'tab:related',
                    'p{0.27\\linewidth}p{0.31\\linewidth}p{0.34\\linewidth}',
                    ['Approach', 'Role in this study', 'Boundary'], [
                        (r'Rice accounting~\cite{ipcc2019,nguyen2026}', 'Generate factor-based estimates',
                         'No certification from simulated reports'),
                        (r'Field dMRV~\cite{lovell2019}', 'Motivate independent corroboration',
                         'No satellite validation in our tests'),
                        (r'Carbon ledgers~\cite{sipthorpe2022}', 'Motivate lifecycle controls',
                         'Off-chain truth remains external'),
                        (r'Isolation Forest~\cite{liu2008}', 'Rank unusual reports',
                         'Anomaly does not establish fraud'),
                    ])
    (ROOT/'results/tables/Tab_related_scope.tex').write_text(related, encoding='utf-8')
    source = (PAPER/'main.tex').read_text()
    def expand(match):
        return (ROOT/match.group(1)).read_text()
    previous = None
    while source != previous:
        previous = source
        source = re.sub(r'\\input\{([^}]+)\}', expand, source)
    source = source.replace(r'\bibliography{docs/week5/phu/references}', r'\bibliography{references}')
    (PAPER/'main_overleaf.tex').write_text(source,encoding='utf-8')
    print('Wrote compact tables and self-contained Overleaf source; no experiment run.')


if __name__ == '__main__':
    main()
