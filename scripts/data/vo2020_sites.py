"""Vo et al. 2020, Climate 8(6):74 (CC BY 4.0): site-season CH4 emission rates, Tables 1-3.

Downloads the article HTML, its supplementary file and the correction (Climate 8(10):113) into
<data-dir>/vo2020/raw/, and parses Tables 1-3 (North, Central, South) into
<data-dir>/vo2020/vo2020_sites.csv.

    python scripts/data/vo2020_sites.py --data-dir <folder>
"""
import argparse
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

SOURCE = "vo2020"
ARTICLE = "https://www.mdpi.com/2225-1154/8/6/74/htm"
SUPPLEMENT = "https://www.mdpi.com/2225-1154/8/6/74/s1"
CORRECTION = "https://www.mdpi.com/2225-1154/8/10/113/htm"
LICENCE = "CC BY 4.0 (article copyright statement)"


def fetch(data_dir):
    raw = data_dir / SOURCE / "raw"
    C.download(ARTICLE, raw / "article_8-6-74.html", source=SOURCE, licence=LICENCE,
               data_dir=data_dir, expect_html=True)
    C.download(SUPPLEMENT, raw / "climate-08-00074-s001.pdf", source=SOURCE, licence=LICENCE,
               data_dir=data_dir)
    C.download(CORRECTION, raw / "correction_8-10-113.html", source=SOURCE, licence=LICENCE,
               data_dir=data_dir, expect_html=True)


TABLES = {1: "North", 2: "Central", 3: "South"}
TABLE_ID = "table_body_display_climate-08-00074-t00{}"
SEASONS = {"Early": "E", "Mid": "M", "Late": "L"}   # early-, mid- and late-year season
RATE = re.compile(r"(\d+(?:\.\d+)?)\s*±\s*(\d+(?:\.\d+)?|nd)")
DASH = {"–", "-", "—"}


class Grid(HTMLParser):
    """One <table> as a grid of cell texts, with rowspan/colspan cells repeated."""

    def __init__(self):
        super().__init__()
        self.rows, self._row, self._cell = [], None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = {"t": [], "rs": int(a.get("rowspan") or 1), "cs": int(a.get("colspan") or 1)}
        elif tag == "br" and self._cell is not None:
            self._cell["t"].append(" ")

    def handle_data(self, data):
        if self._cell is not None:
            self._cell["t"].append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            self._cell["text"] = " ".join("".join(self._cell["t"]).split())
            self._row.append(self._cell)
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def grid(self):
        g = {}
        for r, row in enumerate(self.rows):
            c = 0
            for cell in row:
                while (r, c) in g:
                    c += 1
                for dr in range(cell["rs"]):
                    for dc in range(cell["cs"]):
                        g[(r + dr, c + dc)] = cell["text"]
                c += cell["cs"]
        nr, nc = max(k[0] for k in g) + 1, max(k[1] for k in g) + 1
        return [[g.get((r, c), "") for c in range(nc)] for r in range(nr)]


def table_grid(html, n):
    """Table n: the first <table> inside the article's container for it. (The page holds a second,
    JSON-escaped copy of each table further down; it is not used.)"""
    start = html.index(f'id="{TABLE_ID.format(n)}"')
    m = re.compile(r"(?is)<table.*?</table>").search(html, start)
    cap = re.findall(r"(?is)<b>\s*(Table \d+)\.\s*</b>", html[start:m.start()])
    assert cap == [f"Table {n}"], (n, cap)
    p = Grid()
    p.feed(m.group(0))
    return p.grid()


def num(text):
    t = text.strip()
    if t in DASH or t in ("nd", "↔", ""):
        return None, t != "" and t not in DASH and t != "nd" and t != "↔"
    try:
        return float(t), False
    except ValueError:
        return None, True


def parse_table(n, grid):
    region = TABLES[n]
    head0, head1 = grid[0], grid[1]
    has_zone = head0[1] == "Zone"
    first = 2 if has_zone else 1
    blocks = []   # (season code, rate col, cult col, yield col)
    for c in range(first, len(head0), 3):
        season = next((code for word, code in SEASONS.items() if head0[c].startswith(word)), None)
        assert season and head1[c].startswith("CH") and head1[c + 1].startswith("Cult") \
            and head1[c + 2].startswith("Yield"), (n, c, head0[c], head1[c:c + 3])
        blocks.append((season, head0[c], c))
    rows, unparsed = [], []
    for k, row in enumerate(grid[2:], 1):
        site_cell = row[0]
        m = re.fullmatch(r"([NCS]\d+)\s*(\*?)", site_cell)
        if not m:
            unparsed.append((f"Table {n}", k, "Site", site_cell))
            continue
        zone = row[1] if has_zone else ""
        for season, season_head, c in blocks:
            rate_t, cult_t, yld_t = row[c], row[c + 1], row[c + 2]
            rm = RATE.fullmatch(rate_t.replace("±nd", "± nd"))
            if rm:
                status, rate = "measured", float(rm.group(1))
                se = None if rm.group(2) == "nd" else float(rm.group(2))
            elif rate_t == "nd":
                status, rate, se = "not determined (nd)", None, None
            elif rate_t == "↔":
                status, rate, se = "no rice crop grown (↔)", None, None
            else:
                status, rate, se = "unparsed", None, None
                unparsed.append((f"Table {n}", k, season_head, rate_t))
            cult, bad_c = num(cult_t)
            yld, bad_y = num(yld_t)
            if bad_c:
                unparsed.append((f"Table {n}", k, f"{season_head} Cult. per.", cult_t))
            if bad_y:
                unparsed.append((f"Table {n}", k, f"{season_head} Yield", yld_t))
            rows.append({
                "region": region, "site": m.group(1), "site_mark": m.group(2), "zone": zone,
                "season": season, "status": status,
                "ch4_kg_ha_day": rate, "se_kg_ha_day": se,
                "cultivation_days": None if cult is None else int(cult), "yield_t_ha": yld,
                "source_table": f"Table {n}", "source_row": k,
                "cell_text": f"site={site_cell}" + (f"; zone={zone}" if has_zone else "")
                             + f"; CH4={rate_t}; cult={cult_t}; yield={yld_t}",
            })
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
    html = (a.data_dir / SOURCE / "raw" / "article_8-6-74.html").read_text(encoding="utf-8")
    rows, unparsed = [], []
    for n in TABLES:
        r, u = parse_table(n, table_grid(html, n))
        rows += r
        unparsed += u
    df = pd.DataFrame(rows)
    df["cultivation_days"] = df["cultivation_days"].astype("Int64")
    out = a.data_dir / SOURCE / "vo2020_sites.csv"
    df.to_csv(out, index=False, lineterminator="\n")
    print(f"wrote {out.name}: {len(df)} site-season cells")
    print(pd.crosstab(df.region, df.status).reindex(TABLES.values()).to_string())
    meas = df[df.status == "measured"].groupby("region").size().reindex(TABLES.values())
    print("measured site-seasons:", meas.to_dict(), "(expected about 20 / 29 / 23)")
    print("measured with SE 'nd':", int(((df.status == "measured") & df.se_kg_ha_day.isna()).sum()),
          "| measured with yield 'nd' or blank:", int(((df.status == "measured") & df.yield_t_ha.isna()).sum()))
    print("unparsed cells:", unparsed or "none")

    corr = a.data_dir / SOURCE / "raw" / "correction_8-10-113.html"
    if corr.exists():
        text = re.sub(r"<[^>]+>", " ", corr.read_text(encoding="utf-8"))
        print("correction mentions a table:", bool(re.search(r"\bTable\s*[123]\b", text)))


if __name__ == "__main__":
    main()
