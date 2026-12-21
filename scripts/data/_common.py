"""Shared helpers for scripts/data/*.py: polite downloads, block detection and the download manifest.

Each source script imports this file from its own folder. Data layout under --data-dir:

    <data-dir>/MANIFEST.csv          one row per downloaded file (source, URL, date, licence, SHA-256, size)
    <data-dir>/<source>/raw/...      downloaded originals, unchanged
    <data-dir>/<source>/*.csv        cleaned tables written by the scripts

Rules: at most one request per second; a generic User-Agent; a login page, click-through, captcha or
bot challenge stops the source (Blocked) instead of being worked around.
"""
import csv
import datetime as dt
import hashlib
import os
import sys
import time
from pathlib import Path

import requests

sys.stdout.reconfigure(encoding="utf-8")   # tables print ± and ↔

REPO = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = Path(os.environ.get("SCFF27_DATA_DIR", REPO / "Data" / "real"))
USER_AGENT = "Mozilla/5.0 (compatible; research-data-fetch/1.0)"
MIN_INTERVAL_S = 1.1
MANIFEST_FIELDS = ["source", "url", "date_retrieved", "licence", "file_name", "sha256", "size_bytes"]
_BLOCK_MARKERS = (
    b"cf-chl", b"challenge-platform", b"Just a moment...", b"Attention Required! | Cloudflare",
    b"awswaf", b"captcha", b"Access Denied", b"Request unsuccessful", b"_Incapsula_Resource",
)

_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT
_last_request = 0.0


class Blocked(RuntimeError):
    """The site refused a scripted request (status, login page or bot challenge)."""


def get(url, *, expect_html=False, **kw):
    """GET with at least MIN_INTERVAL_S between requests; raise Blocked on a refusal or challenge."""
    global _last_request
    wait = MIN_INTERVAL_S - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    try:
        r = _session.get(url, timeout=120, **kw)
    finally:
        _last_request = time.monotonic()
    head = r.content[:20000]
    if r.status_code in (401, 403, 407, 429, 503) or any(m in head for m in _BLOCK_MARKERS):
        raise Blocked(f"{url}: HTTP {r.status_code}, {r.headers.get('Content-Type', '?')}")
    r.raise_for_status()
    if not expect_html and "text/html" in r.headers.get("Content-Type", "") and not url.endswith((".htm", ".html")):
        # a file download that comes back as a web page is usually a login or click-through page
        raise Blocked(f"{url}: expected a file, got an HTML page")
    return r


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def now_utc():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def download(url, dest, *, source, licence, data_dir, expect_html=False):
    """Download url to dest (unless it is already there) and record it in the manifest."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    rel = dest.resolve().relative_to(Path(data_dir).resolve()).as_posix()
    if dest.exists() and _in_manifest(data_dir, rel):
        print(f"  have {rel}")
        return dest
    r = get(url, expect_html=expect_html)
    dest.write_bytes(r.content)
    record(data_dir, source=source, url=url, licence=licence, path=dest)
    print(f"  got  {rel} ({len(r.content):,} bytes)")
    return dest


def save_text(text, dest, *, source, url, licence, data_dir):
    """Store an already-fetched response body (e.g. an API listing) and record it."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    record(data_dir, source=source, url=url, licence=licence, path=dest)
    return dest


def _manifest_path(data_dir):
    return Path(data_dir) / "MANIFEST.csv"


def _read_manifest(data_dir):
    p = _manifest_path(data_dir)
    if not p.exists():
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _in_manifest(data_dir, rel):
    return any(r["file_name"] == rel for r in _read_manifest(data_dir))


def record(data_dir, *, source, url, licence, path, retrieved=None):
    """Insert or replace the manifest row for this file (keyed by its path under data_dir)."""
    path = Path(path)
    rel = path.resolve().relative_to(Path(data_dir).resolve()).as_posix()
    rows = [r for r in _read_manifest(data_dir) if r["file_name"] != rel]
    rows.append({"source": source, "url": url, "date_retrieved": retrieved or now_utc(), "licence": licence,
                 "file_name": rel, "sha256": sha256(path), "size_bytes": path.stat().st_size})
    rows.sort(key=lambda r: (r["source"], r["file_name"]))
    with open(_manifest_path(data_dir), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def data_dir_arg(parser):
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR,
                        help="root of the real-data folder (default: $SCFF27_DATA_DIR or Data/real)")
    parser.add_argument("--offline", action="store_true", help="do not download; use the files in raw/")
