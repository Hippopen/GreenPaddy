"""Prepare 73 blank review rows. This does not perform visual verification.

Refuses to run when the sheet already holds a year, a residue or a review: those were
entered by hand from the supplement and this script cannot rebuild them.

The pending CSV must not be passed to E1 as --extra: that would append and
repeat the original observations. Final annotations must be joined by
(source_table, source_row, season) after an approved supplement is available.
"""
import csv
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]

def main():
    src = ROOT / 'Data/real/vo2020/vo2020_sites.csv'
    with src.open(newline='', encoding='utf-8') as f:
        rows = [r for r in csv.DictReader(f) if r['status'] == 'measured']
    keys = [(r['source_table'], r['source_row'], r['season']) for r in rows]
    assert len(rows) == 73 and len(keys) == len(set(keys))
    columns = ['review_id','region','site','zone','season','source_table','source_row',
               'ch4_kg_ha_day','cultivation_days','year','residue',
               'supplement_table','supplement_page','source_label','review_status','note']
    dst = ROOT / 'Data/real/vo2020/vo2020_p36_review_pending.csv'
    if dst.exists():
        with dst.open(newline='', encoding='utf-8') as f:
            done = sum(1 for r in csv.DictReader(f)
                       if r['year'] or r['residue'] or r['review_status'] != 'pending_source_access')
        if done:
            sys.exit(f'{dst.name}: {done} rows already reviewed; not overwritten.')
    with dst.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=columns,lineterminator="\n");w.writeheader()
        for i,r in enumerate(rows,1):
            out={k:r.get(k,'') for k in columns}
            out.update(review_id=f'P36-{i:03d}', year='', residue='',
                       supplement_table={'North':'S4','Central':'S5','South':'S6'}[r['region']],
                       review_status='pending_source_access',
                       note='Not visually verified; retain blank year/residue.')
            w.writerow(out)
    print(f'Prepared {len(rows)} rows; visually checked 0; year/residue remain blank.')
if __name__=='__main__':main()
