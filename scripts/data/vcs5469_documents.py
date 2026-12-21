"""VCS 5469 (Alternate Wetting and Drying in Rice Cultivation in An Giang Province, Viet Nam; Green
Carbon Inc; VM0051): list the project's document pack.

The Verra registry page (https://registry.verra.org/app/projectDetail/VCS/5469) is a JavaScript app
that this script does not query. Download the documents zip from that page by hand and put it in
<data-dir>/vcs5469/raw/. This script records the zip in the manifest (with the file's own time as the
retrieval time) and lists its files in <data-dir>/vcs5469/vcs5469_documents.csv. Nothing is extracted.

    python scripts/data/vcs5469_documents.py --data-dir <folder>
"""
import argparse
import datetime as dt
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

SOURCE = "vcs5469"
PAGE = "https://registry.verra.org/app/projectDetail/VCS/5469"
LICENCE = "Verra registry documents; terms of use apply"


def main():
    import pandas as pd

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.data_dir_arg(ap)
    a = ap.parse_args()
    raw = a.data_dir / SOURCE / "raw"
    zips = sorted(raw.glob("*.zip"))
    if not zips:
        raise SystemExit(f"no document zip in {raw}: download it by hand from {PAGE}")
    rows = []
    for z in zips:
        mtime = dt.datetime.fromtimestamp(z.stat().st_mtime, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        C.record(a.data_dir, source=SOURCE, url=f"{PAGE} (manual download)", licence=LICENCE, path=z,
                 retrieved=mtime)
        with zipfile.ZipFile(z) as f:
            for i in f.infolist():
                if i.is_dir():
                    continue
                rows.append({"name": i.filename, "date": None, "url": None, "size_bytes": i.file_size,
                             "zip": z.name, "registry_page": PAGE})
    df = pd.DataFrame(rows)
    out = a.data_dir / SOURCE / "vcs5469_documents.csv"
    df.to_csv(out, index=False, lineterminator="\n")
    print(f"wrote {out.name}: {len(df)} documents from {len(zips)} zip(s)")
    print(df[["name", "size_bytes"]].to_string(index=False))
    print("date and url are empty: the zip carries neither the registry upload dates nor the document links")


if __name__ == "__main__":
    main()
