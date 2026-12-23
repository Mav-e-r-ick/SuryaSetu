"""Download the official tariff orders listed in data/tariffs/orders/SOURCES.csv and verify their sha256.

The PDFs are public documents but are not committed (size, and they belong to the issuing bodies); the tariff JSON
files cite them by URL, order number, page and checksum. Usage:  python tools/fetch_tariff_orders.py [--force]
"""
from __future__ import annotations

import csv
import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "data" / "tariffs" / "orders"


def main(force: bool = False) -> int:
    bad = 0
    for row in csv.DictReader(open(DIR / "SOURCES.csv", encoding="utf-8")):
        dest = DIR / row["file"]
        if dest.exists() and not force:
            status = "present"
        else:
            req = urllib.request.Request(row["url"], headers={"User-Agent": "SuryaSetu tariff fetch (research)"})
            with urllib.request.urlopen(req, timeout=60) as r:
                dest.write_bytes(r.read())
            status = "downloaded"
        h = hashlib.sha256(dest.read_bytes()).hexdigest()
        ok = h == row["sha256"]
        bad += not ok
        print(f"{'OK ' if ok else 'BAD'} {status:10s} {row['file']}  sha256 {h[:16]}…" + ("" if ok else f" (expected {row['sha256'][:16]}…)"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main("--force" in sys.argv))
