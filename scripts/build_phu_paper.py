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
    body = ['\\begin{table}[t]', '\\centering',
            f'\\caption{{{caption}}}\\label{{{label}}}',
            '\\begin{tabular}{@{}'+spec+'@{}}', '\\toprule',
            ' & '.join(headings)+r' \\', '\\midrule']
    body += [' & '.join(map(str, row))+r' \\' for row in data]
    body += ['\\bottomrule', '\\end{tabular}']
    if note:
        body += ['\\par\\smallskip{\\footnotesize '+note+'}']
    return '\n'.join(body+['\\end{table}', ''])


def main():
    attacks = rows('results/tables/Tab_T1-03_attacks.csv')[:8]
    names = ['Replay', 'Second nonce, same field-season', 'Second cooperative, same plot',
             'Amount above public claim', 'Evidence reuse', 'Cross-domain approval reuse',
             'Copied approval: recipient theft', 'Zero amount']
    data = [(i+1, names[i], a['Ours blocked'], a['Baseline blocked']) for i,a in enumerate(attacks)]
    text = table('T1-03: attacks blocked. Copied approval cannot steal the recipient in either method; '
                 'the baseline nevertheless permits repeat issuance.', 'tab:paper-attacks',
                 'rlcc', ['Case','Attack','Ours','Baseline'], data)
    reuse = rows('results/tables/Tab_T1-04_reuse.csv')
    text += table('T1-04: reuse and retirement gas. Each method has 200 sequences and ten gas calls.',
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
    text += table('T1-05: default-Anvil report gas, ten calls per method/size.',
                  'tab:paper-gas', 'rrrr', ['Evidence (B)','Ours (gas)','Baseline (gas)','Saving'], data,
                  'Observed ranges: ours 75,720--75,756; baseline 389,033--389,057 (256 B), '
                  '933,137--933,161 (1,024 B), 3,109,553--3,109,577 (4,096 B).')
    (ROOT/'results/tables/Tab_W5_chain_paper.tex').write_text(text,encoding='utf-8')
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
