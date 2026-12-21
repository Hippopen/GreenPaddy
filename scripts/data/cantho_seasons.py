"""Can Tho rice-paddy methane flux (Oda & Nguyen 2019, F1000Research 8:1675; CC BY 4.0).

Downloads every file of Figshare articles 9757934 and 9746006 (with the API listing) into
<data-dir>/cantho/raw/, then writes <data-dir>/cantho/cantho_seasons.csv.

    python scripts/data/cantho_seasons.py --data-dir <folder>
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

SOURCE = "cantho"
ARTICLES = (9757934, 9746006)
API = "https://api.figshare.com/v2/articles/{}"


def fetch(data_dir):
    raw = data_dir / SOURCE / "raw"
    files = []
    for art in ARTICLES:
        url = API.format(art)
        r = C.get(url)
        meta = r.json()
        licence = (meta.get("license") or {}).get("name") or "not stated on the Figshare record"
        adir = raw / f"figshare_{art}"
        C.save_text(r.content, adir / f"article_{art}.json", source=SOURCE, url=url, licence=licence,
                    data_dir=data_dir)
        print(f"figshare {art}: {meta.get('title')!r}, licence {licence}, {len(meta.get('files', []))} files")
        for f in meta.get("files", []):
            dest = adir / f["name"]
            C.download(f["download_url"], dest, source=SOURCE, licence=licence, data_dir=data_dir)
            md5 = hashlib.md5(dest.read_bytes()).hexdigest()
            if f.get("computed_md5") and md5 != f["computed_md5"]:
                raise SystemExit(f"MD5 mismatch for {dest.name}: {md5} vs {f['computed_md5']}")
            files.append(dest)
    return files


MG_C_M2_H_TO_KG_CH4_HA_DAY = 24 * 16 / 12 * 0.01   # h/day x CH4/C x (mg/m2 -> kg/ha)
FILL_TOL = 1e-9   # "exactly on the line": |flux - midpoint of neighbours| <= FILL_TOL x max(1, |flux|)


def read_flux(xlsx):
    """Rows of sheet 'CH4 flux' that have a flux value, labelled with their crop block.

    The Year and Crop columns are filled only where they change: Year at each new calendar year,
    Crop (1st/2nd/3rd/FL) at the first row of each crop or fallow period. A period is the run of rows
    from one Crop label to the next. Seeding-day and some harvest-day rows have no flux; they are
    counted but not used. The 'Days after seeding' column is ignored (its formulas point at the wrong
    seeding row for the 2016 2nd crop, which starts at 107); dates are used instead.
    """
    import openpyxl

    ws = openpyxl.load_workbook(xlsx, data_only=True)["CH4 flux"]
    header = [c.value for c in ws[1]][:5]
    assert header == ["Year", "Crop", "Date", "Days after seeding", "Flux (mgC m-2 h-1)"], header
    rows, period, unparsed = [], -1, []
    for i, (year, crop, date, _das, flux) in enumerate(ws.iter_rows(min_row=2, max_col=5, values_only=True), 2):
        if crop is not None:
            period += 1
            label = str(crop).strip()
        if date is None:
            unparsed.append((i, "Date", date))
            continue
        if flux is not None and not isinstance(flux, (int, float)):
            unparsed.append((i, "Flux", flux))
            flux = None
        rows.append({"row": i, "period": period, "crop": label, "date": date.date(), "flux": flux})
    return rows, unparsed


def mark_filled(rows):
    """A measured row is 'filled' if its neighbours (previous and next measured rows) are on the
    previous and next day and its flux is the midpoint of theirs (a straight-line fill)."""
    m = [r for r in rows if r["flux"] is not None]
    for r in m:
        r["filled"] = False
    for a, b, c in zip(m, m[1:], m[2:]):
        if (b["date"] - a["date"]).days == 1 and (c["date"] - b["date"]).days == 1:
            mid = (a["flux"] + c["flux"]) / 2
            b["filled"] = abs(b["flux"] - mid) <= FILL_TOL * max(1.0, abs(b["flux"]))
    return m


def seasons(rows):
    import pandas as pd

    m = mark_filled(rows)
    out = []
    for p in sorted({r["period"] for r in rows}):
        allp = [r for r in rows if r["period"] == p]
        mp = [r for r in m if r["period"] == p]
        days = [(r["date"] - mp[0]["date"]).days for r in mp]
        span = days[-1] - days[0]
        area = sum((d1 - d0) * (r0["flux"] + r1["flux"]) / 2
                   for d0, d1, r0, r1 in zip(days, days[1:], mp, mp[1:]))
        mean = area / span if span > 0 else None
        out.append({
            "year": allp[0]["date"].year,
            "crop": allp[0]["crop"],
            "first_date": mp[0]["date"].isoformat(),
            "last_date": mp[-1]["date"].isoformat(),
            "n_rows": len(mp),
            "n_filled": sum(r["filled"] for r in mp),
            "mean_flux_mgC_m2_h": mean,
            "mean_flux_kgCH4_ha_day": None if mean is None else mean * MG_C_M2_H_TO_KG_CH4_HA_DAY,
            "n_rows_without_flux": len(allp) - len(mp),
            "sheet_rows": f"{allp[0]['row']}-{allp[-1]['row']}",
        })
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.data_dir_arg(ap)
    ap.add_argument("--fetch-only", action="store_true")
    a = ap.parse_args()
    if not a.offline:
        fetch(a.data_dir)
    if a.fetch_only:
        return
    xlsx = a.data_dir / SOURCE / "raw" / "figshare_9757934" / "CH4Pttern.xlsx"
    rows, unparsed = read_flux(xlsx)
    df = seasons(rows)
    out = a.data_dir / SOURCE / "cantho_seasons.csv"
    df.to_csv(out, index=False, lineterminator="\n", float_format="%.6f")
    print(f"wrote {out} ({len(df)} rows)")
    print(df.to_string(index=False))

    # checks against the expected inventory
    crops, fallow = df[df.crop != "FL"], df[df.crop == "FL"]
    n_meas, n_fill = int(df.n_rows.sum()), int(df.n_filled.sum())
    print(f"\ncheck: {len(crops)} crops + {len(fallow)} fallow periods (expected 15 + 5)")
    print(f"check: {n_fill} of {n_meas} measured rows filled (expected 276 of 724)")
    med = crops.groupby("crop").mean_flux_kgCH4_ha_day.median()
    print("crop medians over the five years, kg CH4/ha/day:", {k: round(v, 2) for k, v in med.items()})
    print("unparsed cells:", unparsed or "none")
    dates = [r["date"] for r in rows]
    for r0, r1 in zip(rows, rows[1:]):
        if r1["date"] <= r0["date"]:
            print(f"note: date order breaks at sheet rows {r0['row']} ({r0['date']}) -> {r1['row']} ({r1['date']})")
    assert len(dates) == len(rows)


if __name__ == "__main__":
    main()
