"""
Loaders for the real data used in the proof of concept. Raw files are NOT redistributed in this repo;
run `bash data/fetch_data.sh` to place them under data/external/ (see data/DATA_SOURCES.md).

  * CEEW smart-meter data, Mathura (38 homes) and Bareilly (46 homes), 2019-2021, resampled to 15 min
  * NASA POWER hourly weather for Mathura / Bareilly (temperature, irradiance)
  * NASA POWER hourly weather for Mumbai, 2024-01 .. 2026-03 (tools/fetch_nasa_power.py; temperature, irradiance,
    humidity): the equal mix of the two grid cells the city straddles (A-MALL-15)
  * IEX day-ahead market (DAM) clearing prices, 15-min blocks, Jan 2023 - Sep 2025
  * IEX DAM market snapshot for 24 May 2026
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EXT = Path(os.environ.get("SURYASETU_DATA", ROOT / "data" / "external"))
CEEW = EXT / "MYTH-09_IEMS_CC" / "data" / "processed" / "meters_15min.parquet"
WEATHER = EXT / "MYTH-09_IEMS_CC" / "data" / "solar"
NASA_POWER = EXT / "nasa_power"
MUMBAI_CELLS = dict(inland="Mumbai_2024-01-01_2026-03-31.parquet",          # cell centre 19.0 N 73.125 E (elevation 97 m)
                    coastal="Mumbai-coastal_2024-01-01_2026-03-31.parquet")  # cell centre 19.0 N 72.5 E (elevation 0 m)
MUMBAI_INLAND_SHARE = 0.5          # A-MALL-15: Mumbai (Santacruz 72.85 E) lies on the cell boundary at 72.81 E
IEX_CSV = EXT / "iexinsider" / "IEX_Market_Data.csv"
IEX_SNAPSHOT = EXT / "rohaniyer27_iex-dam-market-analysis" / "DATA" / "DAM_Market Snapshot.xlsx"


def ceew_city(city: str, start: str, end: str) -> pd.DataFrame:
    """15-min power (kW), one column per meter, for one city and period. Missing rows stay NaN."""
    m = pd.read_parquet(CEEW, columns=["meter_id", "timestamp", "power_kw", "city"])
    m = m[(m.city == city) & (m.timestamp >= start) & (m.timestamp < end)]
    p = m.pivot_table(index="timestamp", columns="meter_id", values="power_kw", dropna=False, observed=True)
    idx = pd.date_range(start, end, freq="15min", inclusive="left")
    return p.reindex(idx)


def supply_off(p: pd.DataFrame, share=0.8) -> pd.Series:
    """Feeder-level supply interruption proxy: at least `share` of reporting meters read exactly zero."""
    rep = p.notna().sum(axis=1)
    zero = (p == 0).sum(axis=1)
    return (zero >= share * rep) & (rep >= 5)


def weather(city: str, year: int) -> pd.DataFrame:
    """NASA POWER hourly (IST) -> 15-min by interpolation: temp_air (C), ghi (W/m2)."""
    w = pd.read_parquet(WEATHER / f"{city}_{year}.parquet")
    w = w.set_index(pd.to_datetime(w["timestamp"]))[["temp_air", "ghi"]]
    idx = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="15min", inclusive="left")
    return w.reindex(w.index.union(idx)).interpolate(limit_direction="both").reindex(idx)


def mumbai_weather(start: str, end: str, inland_share: float = MUMBAI_INLAND_SHARE) -> pd.DataFrame:
    """NASA POWER hourly for Mumbai (REAL_PUBLIC; grid cells, not a station), mixed inland_share : 1 - inland_share
    from the inland and coastal cells, interpolated to 15 min (IST) for start <= day <= end.
    Columns: temp_air (C), ghi (W/m2), qv_g_kg (specific humidity), rh_pct, wind_speed (m/s)."""
    cols = ["temp_air", "ghi", "qv_g_kg", "rh_pct", "wind_speed"]
    a, b = (pd.read_parquet(NASA_POWER / MUMBAI_CELLS[k]).set_index("timestamp")[cols] for k in ("inland", "coastal"))
    w = inland_share * a + (1 - inland_share) * b
    lo, hi = pd.Timestamp(start), pd.Timestamp(end).normalize() + pd.DateOffset(days=1)
    first, last = pd.Timestamp(w.index.min()), pd.Timestamp(w.index.max())
    if lo < first - pd.DateOffset(hours=1) or hi > last + pd.DateOffset(hours=1):
        raise ValueError(f"Mumbai weather covers {w.index.min()}..{w.index.max()}, not {start}..{end}: run tools/fetch_nasa_power.py")
    idx = pd.date_range(start, pd.Timestamp(end).normalize() + pd.DateOffset(days=1), freq="15min", inclusive="left")
    out = w.reindex(w.index.union(idx)).interpolate(method="time", limit_direction="both").reindex(idx)
    if out.isna().any().any():
        raise ValueError(f"Mumbai weather does not cover {start}..{end}: run tools/fetch_nasa_power.py")
    return out


def iex_dam() -> pd.DataFrame:
    """IEX DAM MCP (Rs/kWh), one row per day, 96 columns (block 0 = 00:00-00:15)."""
    d = pd.read_csv(IEX_CSV, low_memory=False, usecols=["TYPE", "Date", "Time_Block", "MCP (Rs./kWh)"])
    d = d[d.TYPE == "DAM"].copy()
    d["Date"] = pd.to_datetime(d["Date"])
    t = pd.to_datetime(d["Time_Block"], format="%H:%M:%S")
    d["block"] = t.dt.hour * 4 + t.dt.minute // 15
    piv = d.pivot_table(index="Date", columns="block", values="MCP (Rs./kWh)", aggfunc="mean")
    return piv.dropna(thresh=90).interpolate(axis=1, limit_direction="both")


def iex_snapshot() -> tuple[str, np.ndarray]:
    x = pd.read_excel(IEX_SNAPSHOT, header=None)
    date = str(x.iloc[2, 0]).replace("Date:", "").strip()
    rows = x.iloc[5:101]
    mcp = pd.to_numeric(rows[7], errors="coerce").to_numpy() / 1000.0   # Rs/MWh -> Rs/kWh
    return date, mcp
