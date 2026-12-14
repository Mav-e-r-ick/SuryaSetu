"""
Indian power-exchange market data: DAM, G-DAM and RTM kept as SEPARATE typed series.

Source: IEX market clearing price (MCP) and volume (MCV) per 15-min block, Jan 2023 - Oct 2025, from a third-party
GitHub copy (data/external/iexinsider/IEX_Market_Data.csv; identical to the divyeshBhartiya copy). The repository's
MIT licence covers its code, not IEX's data: IEX information is INTERNAL ONLY (owner decision Q2) - no raw 15-min
curve may appear in a public output.

Conventions verified on load: one row per (market, date, block); `Time_Block` is the block START in IST (00:00:00 =
block 0 = 00:00-00:15); prices in INR/kWh; MCV and bid volumes in GW (average over the block). Missing blocks are
reported; a day with any missing block is excluded from the analysis (never interpolated silently).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
IEX_CSV = ROOT / "data" / "external" / "iexinsider" / "IEX_Market_Data.csv"
MARKETS = ("DAM", "GDAM", "RTM")
LABELS = {"DAM": "IEX Day-Ahead Market (general wholesale benchmark)",
          "GDAM": "GREEN_MARKET_PRICE_REFERENCE - NOT TOTAL_DISCOM_PROCUREMENT_COST",
          "RTM": "IEX Real-Time Market (separate sensitivity; different transaction rules)"}
TZ = "Asia/Kolkata"


class MarketDataError(ValueError):
    pass


@dataclass(frozen=True)
class MarketSeries:
    market: str
    price: pd.DataFrame                 # index: date (IST calendar day), columns 0..95, INR/kWh
    mcv_gw: pd.DataFrame
    buy_bid_gw: pd.DataFrame
    sell_bid_gw: pd.DataFrame
    coverage: dict
    label: str
    internal_only: bool = True
    kind: str = field(default="MARKET_PRICE")

    def day(self, date):
        d = pd.Timestamp(date)
        if d not in self.price.index:
            raise KeyError(f"{self.market}: no complete record for {d.date()}")
        return self.price.loc[d].to_numpy(float)


def block_of_time(s):
    t = pd.to_datetime(s, format="%H:%M:%S")
    return (t.dt.hour * 4 + t.dt.minute // 15).astype(int)


def parse(df, market):
    """One market from the long table -> day x 96 matrices + a coverage report."""
    if market not in MARKETS:
        raise MarketDataError(market)
    g = df[df.TYPE == market].copy()
    if g.empty:
        raise MarketDataError(f"{market}: no rows")
    g["date"] = pd.to_datetime(g["Date"])
    g["block"] = block_of_time(g["Time_Block"])
    dups = int(g.duplicated(["date", "block"]).sum())
    if dups:
        raise MarketDataError(f"{market}: {dups} duplicate (date, block) rows")
    for c in ("MCP (Rs./kWh)", "MCV (GW)", "IEX_Demand (GW)", "IEX_Supply (GW)"):
        g[c] = pd.to_numeric(g[c], errors="coerce")
    piv = lambda c: g.pivot(index="date", columns="block", values=c).reindex(columns=range(96)).sort_index()
    price = piv("MCP (Rs./kWh)")
    complete = price.notna().all(axis=1)
    dates = pd.date_range(price.index.min(), price.index.max())
    cov = dict(market=market, first=str(price.index.min().date()), last=str(price.index.max().date()),
               days_present=int(len(price)), calendar_days=int(len(dates)),
               missing_dates=int(len(set(dates) - set(price.index))),
               days_with_missing_blocks=int((~complete).sum()), duplicate_rows=dups,
               complete_days=int(complete.sum()), price_min=float(np.nanmin(price.values)),
               price_max=float(np.nanmax(price.values)), timestamp_convention="block start, IST",
               resolution="15 min", units="INR/kWh; GW")
    keep = price.index[complete]
    sub = lambda c: piv(c).loc[keep]
    return MarketSeries(market, price.loc[keep], sub("MCV (GW)"), sub("IEX_Demand (GW)"), sub("IEX_Supply (GW)"), cov,
                        LABELS[market])


def load_markets(path=IEX_CSV):
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    df = pd.read_csv(path, low_memory=False, usecols=["TYPE", "Date", "Time_Block", "IEX_Demand (GW)",
                                                      "IEX_Supply (GW)", "MCP (Rs./kWh)", "MCV (GW)"])
    out = {m: parse(df, m) for m in MARKETS}
    return out, hashlib.sha256(path.read_bytes()).hexdigest()


def require_market(series, market):
    """Refuses a series of another market (e.g. G-DAM where DAM is required) - market labels are mandatory."""
    if getattr(series, "market", None) != market:
        raise MarketDataError(f"required {market}, got {getattr(series, 'market', None)!r}")
    return series
