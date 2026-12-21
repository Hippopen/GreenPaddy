"""Berkeley Voluntary Registry Offsets Database (VROD) v2026-02: rice projects and their transactions.

Finds the v2026-02 download on the Berkeley Carbon Trading Project page, downloads it into
<data-dir>/vrod/raw/, lists its sheets and columns, and writes
<data-dir>/vrod/vrod_rice_projects.csv (projects whose type is "Rice Emission Reductions", all
columns) and vrod_rice_transactions.csv (the rice rows of the issuance, retirement and cancellation
sheets of the release's separate registry-files workbook, downloaded from the same page).

    python scripts/data/vrod_rice.py --data-dir <folder>
"""
import argparse
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

SOURCE = "vrod"
PAGE = "https://gspp.berkeley.edu/berkeley-carbon-trading-project/offsets-database"
VERSION = "2026-02"
LICENCE = "CC BY 4.0 (stated on the Berkeley page)"
RICE_TYPE = "Rice Emission Reductions"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self._href, self._text = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href, self._text = dict(attrs).get("href"), []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join("".join(self._text).split())))
            self._href = None


def find_links(html):
    p = Links()
    p.feed(html)
    return p.links


def fetch(data_dir):
    raw = data_dir / SOURCE / "raw"
    r = C.get(PAGE, expect_html=True)
    C.save_text(r.content, raw / "offsets-database_page.html", source=SOURCE, url=PAGE,
                licence="web page, kept for provenance", data_dir=data_dir)
    links = [(urljoin(PAGE, h), t) for h, t in find_links(r.text)]
    # the database itself and its raw registry files (issuances and retirements), same release
    for pattern in (rf"Voluntary-Registry-Offsets-Database--v{VERSION}[^/]*\.xlsx$",
                    rf"VROD-registry-files--{VERSION}[^/]*\.xlsx$"):
        hits = sorted({h for h, _t in links if re.search(pattern, h)})
        if len(hits) != 1:
            raise SystemExit(f"expected one link matching {pattern} on {PAGE}, found {hits}")
        C.download(hits[0], raw / hits[0].rsplit("/", 1)[1], source=SOURCE, licence=LICENCE,
                   data_dir=data_dir)


TABLES = {"PROJECTS": 4, "Archive": 2}   # tabular sheets and their header row
YEAR_GROUPS = {   # row-3 group label of the PROJECTS sheet -> prefix for its year columns
    "Credits issued by vintage year": "Issued vintage",
    "Credits retired or cancelled in": "Retired or cancelled in",
    "Credits remaining by vintage": "Remaining vintage",
    "Credits issued by issuance year": "Issued in year",
}
TRANSACTION_WORDS = ("issuance", "retire", "transaction", "cancel")

# Issuance, retirement and cancellation sheets of the registry-files workbook for the registries that
# have rice projects (VCS, Gold Standard, ACR): sheet -> (project ID column, VROD prefix, quantity column).
# The registries' buffer-pool sheets are not transactions and are only counted.
TX_SHEETS = {
    "ACR Issuances": ("Project ID", "ACR", "Total Credits Issued"),
    "ACR Retirements": ("Project ID", "ACR", "Quantity of Credits"),
    "ACR Cancelations": ("Project ID", "ACR", "Quantity of Credits"),
    "Gold Issuances": ("GSID", "GS", "Quantity"),
    "Gold Retirements": ("GSID", "GS", "Quantity"),
    "Verra VCUS": ("ID", "VCS", "Quantity Issued"),   # one row per VCU batch; dated when retired/cancelled
}
BUFFER_SHEETS = {"ACR Buffer": ("Project ID", "ACR"), "Gold Buffer": ("GSID", "GS"), "Verra Buffer": ("ID", "VCS")}


def vrod_id(value, prefix):
    """Registry project ID as VROD writes it: 'VCS' + 2707, 'GS' + 12137, 'ACR1185' unchanged."""
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    s = str(value).strip()
    return prefix + s if s.isdigit() else s


def iso(v):
    if hasattr(v, "hour"):
        return v.date().isoformat() if (v.hour, v.minute, v.second, v.microsecond) == (0, 0, 0, 0) else v.isoformat()
    return v


def rice_transactions(xlsx, rice, archive_ids, out_dir):
    """Rows of the registry files' issuance/retirement/cancellation sheets that belong to a rice project
    (PROJECTS or Archive), with all original columns, the sheet and its row."""
    import openpyxl
    import pandas as pd

    ids = set(rice["Project ID"]) | archive_ids
    names = dict(zip(rice["Project ID"], rice["Project Name"]))
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    print(f"\n{xlsx.name}: {len(wb.sheetnames)} sheets: {', '.join(wb.sheetnames)}")
    rows, columns, summary = [], ["vrod_project_id", "source_sheet", "sheet_row"], []
    for sheet, (id_col, prefix, qty_col) in TX_SHEETS.items():
        ws = wb[sheet]
        it = ws.iter_rows(values_only=True)
        hdr = [clean(h) for h in next(it)]
        width = max(i for i, h in enumerate(hdr) if h) + 1
        hdr = hdr[:width]
        assert id_col in hdr and qty_col in hdr and len(set(hdr)) == len(hdr), (sheet, hdr)
        columns += [h for h in hdr if h not in columns]
        k_id, n, kept, qty, projects, name_mismatch = hdr.index(id_col), 0, 0, 0, set(), set()
        name_col = "Project Name" if "Project Name" in hdr else "Name"
        for i, r in enumerate(it, 2):
            r = r[:width]
            if not any(v is not None for v in r):
                continue
            n += 1
            pid = vrod_id(r[k_id], prefix)
            if pid not in ids:
                continue
            row = {h: iso(v) for h, v in zip(hdr, r)}
            row.update(vrod_project_id=pid, source_sheet=sheet, sheet_row=i)
            rows.append(row)
            kept += 1
            projects.add(pid)
            q = row.get(qty_col)
            qty += q if isinstance(q, (int, float)) else 0
            if pid in names and clean(row.get(name_col)).casefold() != clean(names[pid]).casefold():
                name_mismatch.add(pid)
        summary.append({"sheet": sheet, "rows": n, "rice rows": kept, "rice projects": len(projects),
                        f"sum of quantity column": f"{qty:,.0f} ({qty_col})",
                        "name differs from VROD": len(name_mismatch)})
    for sheet, (id_col, prefix) in BUFFER_SHEETS.items():
        it = wb[sheet].iter_rows(values_only=True)
        hdr = [clean(h) for h in next(it)]
        k = hdr.index(id_col)
        hits = [r for r in it if vrod_id(r[k], prefix) in ids]
        summary.append({"sheet": sheet + " (buffer, not written)", "rice rows": len(hits)})
    df = pd.DataFrame(rows, columns=columns)
    df.to_csv(out_dir / "vrod_rice_transactions.csv", index=False, lineterminator="\n")
    print(f"wrote vrod_rice_transactions.csv: {len(df)} rows x {df.shape[1]} columns, "
          f"{df.vrod_project_id.nunique()} rice projects")
    print(pd.DataFrame(summary, dtype=object).fillna("").to_string(index=False))


def clean(v):
    return " ".join(str(v).split()) if v is not None else None


def column_names(ws, header_row, like=None):
    """Unique names for the columns of a tabular sheet; year columns get their group as prefix.

    PROJECTS labels its year blocks in the row above the header. Archive has the same blocks in the
    same positions without labels; with like=(names of PROJECTS) its year columns take the PROJECTS
    name at the same position, provided the year headers are identical there.
    """
    hdr = list(ws.iter_rows(min_row=header_row, max_row=header_row, max_col=400, values_only=True))[0]
    width = max(i for i, v in enumerate(hdr) if v is not None) + 1
    groups = [None] * width
    if like is not None:
        for i, v in enumerate(hdr[:width]):
            n = clean(v) or ""
            if isinstance(v, (int, float)) or n.isdigit() or n == "Year Unknown":
                prefix = like[i][: -len(n)].strip() if i < len(like) and like[i].endswith(n) else None
                if prefix not in YEAR_GROUPS.values():
                    raise SystemExit(f"{ws.title}: year column {i + 1} ({n}) does not line up with PROJECTS")
                groups[i] = prefix
    elif header_row > 1:
        above = list(ws.iter_rows(min_row=header_row - 1, max_row=header_row - 1, max_col=width,
                                  values_only=True))[0]
        cur = None
        for i, g in enumerate(above):
            if g is not None:
                cur = next((p for k, p in YEAR_GROUPS.items() if str(g).startswith(k)), None)
            groups[i] = cur
    names = []
    for i, v in enumerate(hdr[:width]):
        name = clean(v)
        is_year = isinstance(v, (int, float)) or (name or "").isdigit() or name == "Year Unknown"
        if is_year:
            if not groups[i]:
                raise SystemExit(f"{ws.title}: year column {i + 1} ({name}) has no group label")
            name = f"{groups[i]} {name}"
        names.append(name or f"unnamed_{i + 1}")
    if len(set(names)) != len(names):
        raise SystemExit(f"{ws.title}: duplicate column names")
    return names


def read_table(ws, header_row, names, keep):
    out = []
    for i, r in enumerate(ws.iter_rows(min_row=header_row + 1, max_col=len(names), values_only=True),
                          header_row + 1):
        if r[0] is None:
            continue
        row = dict(zip(names, r))
        if keep(row):
            row = {k: (v.date().isoformat() if hasattr(v, "date") and hasattr(v, "hour") else v)
                   for k, v in row.items()}
            row["sheet_row"] = i
            out.append(row)
    return out


def main():
    import pandas as pd
    import openpyxl

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.data_dir_arg(ap)
    ap.add_argument("--fetch-only", action="store_true")
    a = ap.parse_args()
    if not a.offline:
        fetch(a.data_dir)
    if a.fetch_only:
        return
    xlsx = a.data_dir / SOURCE / "raw" / f"Voluntary-Registry-Offsets-Database--v{VERSION}.xlsx"
    out_dir = a.data_dir / SOURCE
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)

    print(f"{xlsx.name}: {len(wb.sheetnames)} sheets")
    names = column_names(wb["PROJECTS"], TABLES["PROJECTS"])
    anames = column_names(wb["Archive"], TABLES["Archive"], like=names)
    inventory = []
    for ws in wb.worksheets:
        print(f"  {ws.title!r}: {ws.max_row} rows x {ws.max_column} columns (used range)")
        if ws.title in TABLES:
            for j, n in enumerate(names if ws.title == "PROJECTS" else anames, 1):
                inventory.append({"sheet": ws.title, "column": openpyxl.utils.get_column_letter(j), "name": n})
    pd.DataFrame(inventory).to_csv(out_dir / "vrod_columns.csv", index=False, lineterminator="\n")
    for sh in TABLES:
        cols = [r["name"] for r in inventory if r["sheet"] == sh]
        print(f"  {sh} columns ({len(cols)}): {', '.join(cols[:23])}, ... {', '.join(cols[-6:])}")

    def is_rice(row):
        return clean(row.get("Type")) == RICE_TYPE

    rice = pd.DataFrame(read_table(wb["PROJECTS"], TABLES["PROJECTS"], names, is_rice))
    rice.to_csv(out_dir / "vrod_rice_projects.csv", index=False, lineterminator="\n")
    print(f"\nwrote vrod_rice_projects.csv: {len(rice)} projects x {rice.shape[1]} columns")

    arch = pd.DataFrame(read_table(wb["Archive"], TABLES["Archive"], anames, is_rice))
    if len(arch):
        arch.to_csv(out_dir / "vrod_rice_projects_archive.csv", index=False, lineterminator="\n")
        print(f"wrote vrod_rice_projects_archive.csv: {len(arch)} rice projects in the Archive sheet "
              f"(no longer listed by the registries): {', '.join(arch['Project ID'])}")

    tx = [s for s in wb.sheetnames if any(w in s.lower() for w in TRANSACTION_WORDS)]
    if tx:
        raise SystemExit(f"issuance/retirement sheets found in the database workbook but not handled: {tx}")
    rf = a.data_dir / SOURCE / "raw" / f"VROD-registry-files--{VERSION}.xlsx"
    if rf.exists():
        rice_transactions(rf, rice, set(arch["Project ID"]) if len(arch) else set(), out_dir)
    else:
        print(f"{rf.name} not found: vrod_rice_transactions.csv not written")

    issued, retired = "Total Credits Issued", "Total Credits Retired"
    for col in ("Voluntary Registry", "Country", "Voluntary Status", "Methodology / Protocol"):
        print(f"\nrice projects by {col}:")
        print(rice[col].fillna("(blank)").value_counts().to_string())
    bad = {c: rice.loc[pd.to_numeric(rice[c], errors="coerce").isna() & rice[c].notna(), "Project ID"].tolist()
           for c in (issued, retired)}
    print(f"\ntotal credits issued: {pd.to_numeric(rice[issued], errors='coerce').sum():,.0f}; "
          f"retired: {pd.to_numeric(rice[retired], errors='coerce').sum():,.0f}; "
          f"projects with any issuance: {(pd.to_numeric(rice[issued], errors='coerce') > 0).sum()}")
    print("non-numeric totals:", {k: v for k, v in bad.items() if v} or "none")


if __name__ == "__main__":
    main()
