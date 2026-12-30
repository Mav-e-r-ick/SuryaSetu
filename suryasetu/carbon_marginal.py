"""
Hourly MARGINAL CO2 and water factors for the all-India grid, estimated from Grid-India's real 15-minute generation
by source (13 Oct 2025 - 12 Oct 2026, via suryasetu.gridfeeds).

Method (empirical, Siler-Evans, Azevedo & Morgan 2012; the approach WattTime and Imperial College's public-data
framework build on): regress the 15-minute change in grid CO2 output on the change in demand, hour by hour,
holding the change in solar and wind fixed, so the coefficient is "tonnes of CO2 per extra MWh of load at that hour".
Ranges are 5th-95th percentiles of a bootstrap over days.

Labels
  * Generation by source: REAL_PUBLIC (Grid-India).
  * Emission rates per MWh generated (coal 0.95, gas 0.45 tCO2/MWh): ASSUMED, CEA CO2 baseline order of magnitude.
  * Water: 3.5 m3 per MWh of coal generation, the MoEF&CC (Dec 2015) limit for cooling-tower plants: ASSUMED upper
    bound of consumption, not a measurement.
  * Results: ESTIMATED. A short-run marginal factor says what responds to a load change now; it is not a forecast.

Two variants are always reported, because the evening margin on India's grid is partly hydro, and hydro is
energy-limited: water not used at 19:00 is used later, displacing whatever is marginal then.
  * short_run:      hydro response counts as zero-carbon (the WattTime-style convention).
  * hydro_adjusted: hydro response is treated as displacing coal later (an upper bound of the evening benefit).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

EF_GEN = dict(thermal_mw=0.95, gas_mw=0.45)          # tCO2 / MWh generated [ASSUMED]
WATER_M3_PER_MWH_COAL = 3.5                           # MoEF&CC 2015 limit, cooling-tower plants [ASSUMED]
GEN_COLS = ["solar_mw", "wind_mw", "thermal_mw", "gas_mw", "hydro_mw", "nuclear_mw", "others_mw"]
CACHE = Path(__file__).resolve().parents[1] / "results" / "marginal_emission_factors.json"
VARIANTS = ("short_run", "hydro_adjusted")


def _frame(g: pd.DataFrame) -> pd.DataFrame:
    gen = g[GEN_COLS].fillna(0).sum(axis=1)
    g = g[(gen / g.demand_met_mw).between(0.95, 1.08)].copy()          # drop blocks whose generation does not balance
    g["co2_short_run"] = sum(g[c].fillna(0) * f for c, f in EF_GEN.items())
    g["co2_hydro_adjusted"] = g.co2_short_run + g.hydro_mw.clip(lower=0).fillna(0) * EF_GEN["thermal_mw"]
    cols = ["co2_short_run", "co2_hydro_adjusted", "thermal_mw", "hydro_mw", "demand_met_mw", "solar_mw", "wind_mw"]
    d = g[cols].diff()
    step = g.index.to_series().diff().dt.total_seconds()
    d = d[step == 900].dropna()
    d["hour"] = d.index.hour
    d["day"] = d.index.normalize()
    return d


def _coef(x: pd.DataFrame, y: str) -> float:
    X = np.c_[x.demand_met_mw, x.solar_mw, x.wind_mw, np.ones(len(x))]
    return float(np.linalg.lstsq(X, x[y].to_numpy(), rcond=None)[0][0])


def estimate(g: pd.DataFrame, n_boot: int = 200, seed: int = 0) -> dict:
    """Hourly marginal factors with bootstrap ranges. g: gridfeeds.grid_15min()."""
    d = _frame(g)
    rng = np.random.default_rng(seed)
    out = {v: dict(mef=[], p5=[], p95=[]) for v in VARIANTS}
    thermal, hydro, avg = [], [], []
    for h in range(24):
        x = d[d.hour == h]
        days = [v for _, v in x.groupby("day")]
        draws = {v: [] for v in VARIANTS}
        for _ in range(n_boot):
            s = pd.concat([days[i] for i in rng.integers(0, len(days), len(days))])
            for v in VARIANTS:
                draws[v].append(_coef(s, f"co2_{v}"))
        for v in VARIANTS:
            out[v]["mef"].append(round(_coef(x, f"co2_{v}"), 4))
            out[v]["p5"].append(round(float(np.percentile(draws[v], 5)), 4))
            out[v]["p95"].append(round(float(np.percentile(draws[v], 95)), 4))
        thermal.append(round(_coef(x, "thermal_mw"), 4))
        hydro.append(round(_coef(x, "hydro_mw"), 4))
    gi = g.groupby(g.index.hour)["co2_t_per_mwh"].mean()
    avg = [round(float(gi.get(h, np.nan)), 4) for h in range(24)]
    return dict(
        source="Grid-India all-India 15-minute generation by source (REAL_PUBLIC), via suryasetu.gridfeeds",
        period=[str(g.index.min()), str(g.index.max())], blocks=int(len(d)),
        method="hourly OLS of d(CO2) on d(demand), controlling for d(solar), d(wind); bootstrap over days",
        ef_generation_t_per_mwh=EF_GEN, water_m3_per_mwh_coal=WATER_M3_PER_MWH_COAL, n_boot=n_boot,
        label="ESTIMATED from REAL_PUBLIC data with ASSUMED emission and water rates",
        variants=out, thermal_response_share=thermal, hydro_response_share=hydro, average_factor=avg)


@lru_cache(maxsize=1)
def factors(rebuild: bool = False) -> dict:
    """Cached factors (results/marginal_emission_factors.json); rebuilt from Grid-India when asked or missing."""
    if CACHE.exists() and not rebuild:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    from . import gridfeeds
    f = estimate(gridfeeds.grid_15min())
    CACHE.write_text(json.dumps(f, indent=1), encoding="utf-8")
    return f


def _hourly(delta_kwh_96) -> np.ndarray:
    a = np.asarray(delta_kwh_96, dtype=float)
    if a.shape[-1] != 96:
        raise ValueError("expect 96 fifteen-minute blocks")
    a = a.reshape(-1, 96).sum(axis=0)
    return a.reshape(24, 4).sum(axis=1)


def shift_impact(delta_kwh_96, f: dict | None = None) -> dict:
    """CO2 and water effect of a load change. delta_kwh_96: kWh added (+) or removed (-) per 15-minute block of the day,
    summed over any period. Positive results mean MORE emissions or water with SuryaSetu."""
    f = f or factors()
    dh = _hourly(delta_kwh_96) / 1000.0                                     # MWh per hour of day
    res = dict(net_mwh=round(float(dh.sum()), 4))
    for v in VARIANTS:
        V = f["variants"][v]
        res[v] = dict(t=round(float(dh @ np.array(V["mef"])), 4),
                      low_t=round(float(dh @ np.where(dh > 0, V["p5"], V["p95"])), 4),
                      high_t=round(float(dh @ np.where(dh > 0, V["p95"], V["p5"])), 4))
    res["average_factor_t"] = round(float(dh @ np.array(f["average_factor"])), 4)
    res["water_m3"] = round(float(dh @ np.array(f["thermal_response_share"])) * f["water_m3_per_mwh_coal"], 1)
    moved = float(-dh[dh < 0].sum())
    res["moved_mwh"] = round(moved, 4)
    res["short_run_t_per_mwh_moved"] = round(res["short_run"]["t"] / moved, 4) if moved else None
    return res


def window_means(f: dict | None = None) -> dict:
    """Mean factor by window, for the headline sentence."""
    f = f or factors()
    w = dict(night_00_06=range(0, 6), morning_06_10=range(6, 10), solar_10_16=range(10, 16), evening_17_22=range(17, 22))
    return {v: {k: round(float(np.mean([f["variants"][v]["mef"][h] for h in r])), 3) for k, r in w.items()} for v in VARIANTS} | \
        dict(average={k: round(float(np.mean([f["average_factor"][h] for h in r])), 3) for k, r in w.items()})
