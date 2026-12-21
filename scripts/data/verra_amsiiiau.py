"""Verra's list of projects rejected for using the inactivated CDM rice methodology AMS-III.AU.

Saves the program notice page into <data-dir>/verra_amsiiiau/raw/, parses its project list into
<data-dir>/verra_amsiiiau/verra_amsiiiau_labels.csv and joins it with <data-dir>/vrod/vrod_rice_projects.csv
by project ID (run vrod_rice.py first). Registry documents are not downloaded.

    python scripts/data/verra_amsiiiau.py --data-dir <folder>
"""
import argparse
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

SOURCE = "verra_amsiiiau"
PAGE = ("https://verra.org/program-notice/"
        "verra-rejects-projects-using-inactivated-unfccc-cdm-rice-cultivation-methodology/")
REGISTRY = "https://registry.verra.org/app/projectDetail/VCS/{}"
RAW_NAME = "program-notice.html"


def fetch(data_dir):
    dest = data_dir / SOURCE / "raw" / RAW_NAME
    C.download(PAGE, dest, source=SOURCE, licence="Verra website; terms of use apply", data_dir=data_dir,
               expect_html=True)
    return dest


class Tables(HTMLParser):
    """Collect every <table> as a list of rows of cell texts (th and td)."""

    def __init__(self):
        super().__init__()
        self.tables, self._row, self._cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.tables[-1].append(self._row)
            self._row = None


def parse(html):
    p = Tables()
    p.feed(html)
    tabs = [t for t in p.tables if t and t[0][:2] == ["Project Number", "Location"]]
    if len(tabs) != 1:
        raise SystemExit(f"expected one 'Project Number / Location' table, found {len(tabs)}")
    rows, unparsed = [], []
    for k, r in enumerate(tabs[0][1:], 2):
        m = re.fullmatch(r"(\d+)\s*(\*?)", r[0])
        if not m or len(r) != 2:
            unparsed.append((k, r))
            continue
        rows.append({"project_number": int(m.group(1)), "location": r[1], "issued": m.group(2) == "*",
                     "source_url": PAGE, "registry_url": REGISTRY.format(m.group(1)),
                     "project_number_cell": r[0], "table_row": k})
    return rows, unparsed


def main():
    import pandas as pd

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.data_dir_arg(ap)
    ap.add_argument("--fetch-only", action="store_true")
    a = ap.parse_args()
    if not a.offline:
        fetch(a.data_dir)
    if a.fetch_only:
        return
    html = (a.data_dir / SOURCE / "raw" / RAW_NAME).read_text(encoding="utf-8")
    for pat in (r'property="article:published_time" content="([^"]+)"',
                r'property="article:modified_time" content="([^"]+)"'):
        m = re.search(pat, html)
        print(pat.split('"')[1], m.group(1) if m else "not found")
    rows, unparsed = parse(html)
    df = pd.DataFrame(rows)
    out = a.data_dir / SOURCE / "verra_amsiiiau_labels.csv"
    df.to_csv(out, index=False, lineterminator="\n")
    print(f"wrote {out.name}: {len(df)} projects, {int(df.issued.sum())} marked issued (*) "
          f"(expected 37 and 25); unparsed rows: {unparsed or 'none'}")
    dup = df[df.project_number.duplicated()].project_number.tolist()
    print("duplicate project numbers:", dup or "none")

    vrod = a.data_dir / "vrod" / "vrod_rice_projects.csv"
    if not vrod.exists():
        print("vrod_rice_projects.csv not found: run vrod_rice.py first; join skipped")
        return
    v = pd.read_csv(vrod, usecols=["Project ID", "Voluntary Status", "Methodology / Protocol"])
    df["vrod_id"] = "VCS" + df.project_number.astype(str)
    j = df.merge(v, left_on="vrod_id", right_on="Project ID", how="left", indicator=True)
    hit = j[j._merge == "both"]
    print(f"\njoin with vrod_rice_projects.csv on Project ID = 'VCS' + number: {len(hit)} of {len(df)} match")
    print("not in VROD rice projects:", j.loc[j._merge == "left_only", "project_number"].tolist() or "none")
    arch = a.data_dir / "vrod" / "vrod_rice_projects_archive.csv"
    if arch.exists():
        ids = set(pd.read_csv(arch, usecols=["Project ID"])["Project ID"])
        print("in the VROD Archive sheet instead:", sorted(ids & set(j.loc[j._merge == "left_only", "vrod_id"])) or "none")
    print("VROD status of the matches:", hit["Voluntary Status"].value_counts().to_dict())


if __name__ == "__main__":
    main()
