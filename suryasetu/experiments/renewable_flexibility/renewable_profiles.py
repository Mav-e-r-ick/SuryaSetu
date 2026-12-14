"""
Renewable and system context from Grid-India daily PSP 15-min all-India generation by source (third-party copy,
13 Oct 2025 - 12 Oct 2026; no licence file -> internal analysis, aggregates only).

This period does NOT overlap the IEX price data (Jan 2023 - Oct 2025) nor the 2020 load. It is used for
(1) data-defined solar windows by calendar month (solar geometry and fleet shape), and (2) month x hour climatology
comparisons with prices, explicitly labelled NON-CONTEMPORANEOUS. 15-min values are as published (no interpolation).
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
GRID = ROOT / "data" / "external" / "krish-exe_Indian-Energy-Generation-Observatory" / "dashboard" / "data" / \
    "downloads" / "grid_15min.parquet"
SOLAR_THRESHOLD = 0.5          # a block is "solar-rich" when all-India solar >= 50 % of that month's mean daily peak


def load(path=GRID):
    g = pd.read_parquet(path)
    g["date"] = pd.to_datetime(g["date"])
    t = pd.to_datetime(g["time"], format="%H:%M")
    g["block"] = t.dt.hour * 4 + t.dt.minute // 15
    dups = int(g.duplicated(["date", "block"]).sum())
    per = g.groupby("date").size()
    g = g[g.frequency_hz > 0]                       # zero-frequency rows are placeholders in the source
    cov = dict(first=str(g.date.min().date()), last=str(g.date.max().date()), days=int(g.date.nunique()),
               duplicate_rows=dups, days_with_missing_blocks=int((per != 96).sum()), resolution="15 min",
               timestamp_convention="block start, IST", source="Grid-India PSP via krish-exe copy",
               classification="REAL - OFFICIAL STATISTICS (third-party copy; no licence file)")
    return g, cov, hashlib.sha256(Path(path).read_bytes()).hexdigest()


def month_hour(g):
    g = g.copy()
    g["month"] = g.date.dt.month
    g["hour"] = g.block // 4
    cols = ["demand_met_mw", "solar_mw", "wind_mw", "thermal_mw", "hydro_mw", "gas_mw", "nuclear_mw"]
    return g.groupby(["month", "hour"])[cols].mean()


def solar_window(g, month):
    """Data-defined solar-rich blocks for a calendar month (mean all-India solar >= threshold x monthly mean peak)."""
    m = g[g.date.dt.month == month]
    prof = m.groupby("block").solar_mw.mean().reindex(range(96)).fillna(0).to_numpy()
    mask = prof >= SOLAR_THRESHOLD * prof.max()
    return mask, prof


def shares(g):
    tot = g[["solar_mw", "wind_mw", "thermal_mw", "hydro_mw", "gas_mw", "nuclear_mw", "others_mw"]].sum(axis=1)
    return pd.DataFrame(dict(solar=g.solar_mw / tot, re=(g.solar_mw + g.wind_mw) / tot, thermal=g.thermal_mw / tot,
                             block=g.block, month=g.date.dt.month, date=g.date))
