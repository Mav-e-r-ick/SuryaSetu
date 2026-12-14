"""
Loaders for the real data used in the proof of concept. Raw files are NOT redistributed in this repo;
run `bash data/fetch_data.sh` to place them under data/external/ (see data/DATA_SOURCES.md).

  * CEEW smart-meter data, Mathura (38 homes) and Bareilly (46 homes), 2019-2021, resampled to 15 min
  * NASA POWER hourly weather for Mathura / Bareilly (temperature, irradiance)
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
