"""P-35 style smoke check on real Vo 2020 record counts; no model result."""
from pathlib import Path
import csv
import json
import sys
from collections import Counter
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.scff27_style import setup, save, COLORS
ROOT = Path(__file__).resolve().parents[2]

def main():
    src = ROOT / 'Data/real/vo2020/vo2020_sites.csv'
    with src.open(newline='', encoding='utf-8') as f:
        rows = [r for r in csv.DictReader(f) if r['status'] == 'measured']
    counts = Counter(r['region'] for r in rows)
    assert counts == {'North': 20, 'Central': 29, 'South': 24}
    fig, ax = setup()
    bars = ax.bar(['North', 'Central', 'South'], [counts[k] for k in ['North','Central','South']],
                  color=COLORS[:3], edgecolor='black', linewidth=.5)
    for b, hatch in zip(bars, ['', '//', '..']):
        b.set_hatch(hatch)
        ax.text(b.get_x()+b.get_width()/2, b.get_height()+.4, str(int(b.get_height())),
                ha='center', va='bottom', fontsize=8)
    ax.set_ylabel('Measured site-season records')
    ax.set_ylim(0, 34)
    ax.grid(axis='x', visible=False)
    paths = save(fig, 'Fig_SCFF_P35_style_demo')
    report = {'purpose': 'style QA on real input counts, not experimental performance',
              'input': str(src.relative_to(ROOT)), 'measured_rows': len(rows),
              'counts': dict(counts), 'width_in': 4.8, 'min_text_pt': 8,
              'outputs': [str(p.relative_to(ROOT)) for p in paths]}
    log = ROOT / 'results/logs/SCFF_P35_style_check.json'
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))
if __name__ == '__main__':
    main()
