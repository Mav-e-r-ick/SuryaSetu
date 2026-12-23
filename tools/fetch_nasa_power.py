"""Fetch NASA POWER hourly weather for one point into data/external/nasa_power/ (not committed).

Source: NASA POWER (Prediction Of Worldwide Energy Resources), https://power.larc.nasa.gov — hourly API, community RE.
Terms: no restrictions on use, access or download; cite the NASA POWER Project (power.larc.nasa.gov/docs/referencing).
Data: MERRA-2 meteorology and CERES / FLASHFlux irradiance on a ~0.5 deg grid: a grid cell, not a site measurement.

Times are requested in UTC and converted to IST (UTC+05:30); each row is the hour that starts at `timestamp`.
Output columns follow the existing weather files (temp_air, ghi, dni, dhi, wind_speed, timestamp) plus rh_pct and
qv_g_kg (specific humidity). A sidecar JSON records the request URLs, the retrieval time and the file checksum.

Usage:  python tools/fetch_nasa_power.py [--city Mumbai --lat 19.076 --lon 72.878 --start 2024-01-01 --end 2026-03-31]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get("SURYASETU_DATA", ROOT / "data" / "external")) / "nasa_power"
API = "https://power.larc.nasa.gov/api/temporal/hourly/point"
PARAMS = {"T2M": "temp_air", "ALLSKY_SFC_SW_DWN": "ghi", "ALLSKY_SFC_SW_DNI": "dni", "ALLSKY_SFC_SW_DIFF": "dhi",
          "WS10M": "wind_speed", "RH2M": "rh_pct", "QV2M": "qv_g_kg"}
FILL = -999.0
LICENCE = ("NASA POWER: no restrictions on use, access or download; cite the NASA POWER Project "
           "(https://power.larc.nasa.gov/docs/referencing/)")


def path_for(city: str, start: str, end: str) -> Path:
    return OUT / f"{city}_{start}_{end}.parquet"


def _year_chunks(start: dt.date, end: dt.date):
    a = start
    while a <= end:
        b = min(dt.date(a.year, 12, 31), end)
        yield a, b
        a = b + dt.timedelta(days=1)


def fetch(city: str, lat: float, lon: float, start: str, end: str) -> Path:
    s, e = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    s_utc, e_utc = s - dt.timedelta(days=1), e                   # IST day d starts at 18:30 UTC on d-1
    frames, urls = [], []
    for a, b in _year_chunks(s_utc, e_utc):
        url = (f"{API}?parameters={','.join(PARAMS)}&community=RE&longitude={lon}&latitude={lat}"
               f"&start={a:%Y%m%d}&end={b:%Y%m%d}&format=JSON&time-standard=UTC")
        with urllib.request.urlopen(url, timeout=120) as r:      # noqa: S310 (fixed https host)
            doc = json.loads(r.read().decode("utf-8"))
        par = doc["properties"]["parameter"]
        keys = sorted(par["T2M"])
        f = pd.DataFrame({PARAMS[p]: [par[p].get(k, FILL) for k in keys] for p in PARAMS})
        f["utc"] = pd.to_datetime(keys, format="%Y%m%d%H")
        frames.append(f)
        urls.append(url)
    d = pd.concat(frames, ignore_index=True).drop_duplicates("utc").sort_values("utc")
    d = d.replace(FILL, np.nan)
    d["timestamp"] = d.pop("utc") + pd.Timedelta(hours=5, minutes=30)
    d = d[(d["timestamp"] >= pd.Timestamp(s)) & (d["timestamp"] < pd.Timestamp(e + dt.timedelta(days=1)))]
    d = d[["timestamp", "temp_air", "ghi", "dni", "dhi", "wind_speed", "rh_pct", "qv_g_kg"]].reset_index(drop=True)
    OUT.mkdir(parents=True, exist_ok=True)
    p = path_for(city, start, end)
    d.to_parquet(p, index=False)
    meta = dict(city=city, lat=lat, lon=lon, start=start, end=end, rows=len(d), missing=int(d.isna().sum().sum()),
                time="IST (UTC+05:30); each row is the hour starting at timestamp", source="NASA POWER hourly API, community RE",
                licence=LICENCE, urls=urls, retrieved_utc=dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                sha256=hashlib.sha256(p.read_bytes()).hexdigest(), classification="REAL_PUBLIC (reanalysis / satellite grid cell)")
    p.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return p


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", default="Mumbai")
    ap.add_argument("--lat", type=float, default=19.076)
    ap.add_argument("--lon", type=float, default=72.878)
    ap.add_argument("--start", default="2024-01-01")
    ap.add_argument("--end", default="2026-03-31")
    a = ap.parse_args(argv)
    p = fetch(a.city, a.lat, a.lon, a.start, a.end)
    m = json.loads(p.with_suffix(".json").read_text(encoding="utf-8"))
    print(f"{p}: {m['rows']} hours, {m['missing']} missing values, sha256 {m['sha256'][:12]}")


if __name__ == "__main__":
    sys.exit(main())
