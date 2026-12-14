"""
National and state data feeds named on the architecture slide (slide 7, "Sources").

  * Grid-India: all-India 15-minute generation by source (Power Supply Position / SCADA), 13 Oct 2025 - 12 Oct 2026,
    and state peak demand / shortage, via the Indian Energy Generation Observatory (github.com/krish-exe), which is
    built only from Grid-India and CEA reports. REAL.
      -> the grid's own evening stress (net load = demand - solar - wind) that triggers SLDC/OpenADR events,
      -> the CO2 intensity of each 15-minute block, from the real generation mix (CO2 baseline).
  * PM Surya Ghar rooftop registry: state-wise installations and capacity (MNRE figures as reported, 20 Jul 2026). SOURCED.
  * RDSS smart meters by state (deck slide 9), domestic tariffs. SOURCED.
  * Global Energy Monitor trackers: not reachable from the build environment. Their role on the slide (CO2 baseline,
    site priority) is filled by the real Grid-India / CEA generation mix and the state table below.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from .realdata import EXT

OBS = EXT / "krish-exe_Indian-Energy-Generation-Observatory" / "dashboard" / "data" / "downloads"

# tCO2 per MWh generated, by source [ASSUME, CEA CO2 baseline database order of magnitude]
EF = dict(thermal_mw=0.95, gas_mw=0.45, others_mw=0.0, nuclear_mw=0.0, hydro_mw=0.0, solar_mw=0.0, wind_mw=0.0)

# PM Surya Ghar, as of 20 Jul 2026 (Energetica India, 24 Jul 2026); UP to Sep 2026 (Construction World, 9 Oct 2026)
SURYA_GHAR = dict(
    national=dict(installations=39_38_000, mw=14_070, households=47_64_657, as_of="2026-07-20"),
    states={
        "Gujarat": dict(installations=7_55_882, mw=2_831.86),
        "Uttar Pradesh": dict(installations=6_84_592, mw=2_307.77, mw_sep_2026=2_942.02, added_sep_2026=74_784),
        "Maharashtra": dict(installations=6_79_303, mw=2_494.04, mw_sep_2026=3_044.43),
        "Kerala": dict(installations=2_99_065, mw=1_158.89),
        "Rajasthan": dict(installations=2_65_022, mw=1_022.10),
        "Andhra Pradesh": dict(installations=2_36_286, mw=740.68),
    })
RDSS_SMART_METERS_LAKH = {"Maharashtra": 83.7, "Uttar Pradesh": 62.5, "Assam": 47.3}     # deck slide 9
TARIFF_RS_KWH = {"Uttar Pradesh": 6.5, "Maharashtra": 8.8, "Gujarat": 5.5, "Rajasthan": 7.5, "Kerala": 7.0,
                 "Andhra Pradesh": 7.0, "Assam": 7.0}                                        # approx. domestic mid-slab


def available() -> bool:
    return (OBS / "grid_15min.parquet").exists()


@lru_cache(maxsize=1)
def grid_15min() -> pd.DataFrame:
    g = pd.read_parquet(OBS / "grid_15min.parquet")
    g["ts"] = pd.to_datetime(g["date"] + " " + g["time"])
    g = g.set_index("ts").sort_index()
    for c in ("demand_met_mw", "solar_mw", "wind_mw", "thermal_mw", "gas_mw", "nuclear_mw", "hydro_mw", "others_mw"):
        g[c] = pd.to_numeric(g[c], errors="coerce")
    g["net_load_mw"] = g.demand_met_mw - g.solar_mw.fillna(0) - g.wind_mw.fillna(0)
    gen = sum(g[c].fillna(0) for c in EF)
    g["co2_t_per_mwh"] = sum(g[c].fillna(0) * f for c, f in EF.items()) / gen.replace(0, np.nan)
    g["block"] = g.index.hour * 4 + g.index.minute // 15
    return g


def day_matrix(col: str) -> pd.DataFrame:
    """One row per date, 96 columns."""
    g = grid_15min()
    m = g.pivot_table(index=g.index.date, columns="block", values=col, aggfunc="mean")
    return m.dropna(thresh=90).interpolate(axis=1, limit_direction="both")


def intensity_for(month: int, day: int) -> np.ndarray:
    """CO2 intensity (t/MWh) of each 15-min block on the same calendar date in the Grid-India year."""
    m = day_matrix("co2_t_per_mwh")
    keys = [d for d in m.index if d.month == month and d.day == min(day, 28 if month == 2 else day)]
    row = m.loc[keys[0]] if keys else m[[d.month == month for d in m.index]].mean()
    return row.to_numpy(dtype=float)


def stress_days(top_share=0.15) -> pd.DataFrame:
    """Days the national grid is most stressed after sunset: the evening (18-24 h) peak of net load, as a share of
    the day's own midday net load (the ramp that thermal and storage must cover). Top `top_share` are SLDC event days."""
    nl = day_matrix("net_load_mw")
    ev, mid = nl.loc[:, 72:95].max(axis=1), nl.loc[:, 40:63].mean(axis=1)
    ramp = ev - mid
    thr = ramp.quantile(1 - top_share)
    out = pd.DataFrame(dict(evening_net_peak_mw=ev, midday_net_mw=mid, ramp_mw=ramp, event=ramp >= thr))
    out.index = pd.to_datetime(out.index)
    return out


def is_stress_date(month: int, day: int, sd: pd.DataFrame | None = None) -> bool:
    sd = stress_days() if sd is None else sd
    hit = sd[(sd.index.month == month) & (sd.index.day == day)]
    return bool(hit.event.iloc[0]) if len(hit) else False


def national_summary() -> dict:
    g = grid_15min()
    dm, nl, ci, so = (day_matrix(c) for c in ("demand_met_mw", "net_load_mw", "co2_t_per_mwh", "solar_mw"))
    month = pd.Series([d.month for d in nl.index], index=nl.index)
    summer = month.isin([4, 5, 6])
    sd = stress_days()
    st = pd.read_parquet(OBS / "state_supply_daily.parquet")
    up = st[st.state_code == "UP"]
    allind = st.groupby("date").agg(max_demand=("max_demand_met_mw", "sum"), shortage=("shortage_at_max_demand_mw", "sum"))
    return dict(
        period=f"{g.index.min().date()} to {g.index.max().date()}", days=int(len(nl)),
        peak_demand_mw=float(g.demand_met_mw.max()), peak_demand_at=str(g.demand_met_mw.idxmax()),
        peak_solar_mw=float(g.solar_mw.max()),
        summer_profile=dict(demand=dm[summer].mean().round(0).tolist(), net_load=nl[summer].mean().round(0).tolist(),
                            solar=so[summer].mean().round(0).tolist(), co2=ci[summer].mean().round(4).tolist()),
        year_profile=dict(net_load=nl.mean().round(0).tolist(), co2=ci.mean().round(4).tolist()),
        co2_evening_vs_midday=dict(evening=float(ci.loc[:, 76:91].mean().mean()), midday=float(ci.loc[:, 44:59].mean().mean()),
                                   night=float(pd.concat([ci.loc[:, 92:95], ci.loc[:, 0:23]], axis=1).mean().mean())),
        evening_ramp_mw_mean=float(sd.ramp_mw.mean()), stress_days=int(sd.event.sum()),
        stress_threshold_ramp_mw=float(sd.ramp_mw[sd.event].min()),
        stress_dates=[str(d.date()) for d in sd.index[sd.event]],
        up=dict(peak_demand_mw=float(up.max_demand_met_mw.max()), peak_on=str(up.loc[up.max_demand_met_mw.idxmax(), "date"]),
                shortage_days=int((up.shortage_at_max_demand_mw > 0).sum()),
                energy_shortage_mu=float(up.energy_shortage_mu.sum())),
        all_india_shortage_days=int((allind.shortage > 0).sum()),
        source="Grid-India PSP/SCADA via github.com/krish-exe/Indian-Energy-Generation-Observatory (official reports only)",
    )


def site_priority() -> list[dict]:
    """Where to pilot first (deck: 'start where meters exist'): smart meters, rooftop solar, tariff, Grid-India stress."""
    rows = []
    for s in sorted(set(RDSS_SMART_METERS_LAKH) | set(SURYA_GHAR["states"])):
        sg = SURYA_GHAR["states"].get(s, {})
        rows.append(dict(state=s, rdss_meters_lakh=RDSS_SMART_METERS_LAKH.get(s), rooftop_installations=sg.get("installations"),
                         rooftop_mw=sg.get("mw"), tariff_rs_kwh=TARIFF_RS_KWH.get(s)))
    for r in rows:
        r["score"] = round((r["rdss_meters_lakh"] or 0) / 83.7 * 0.5 + (r["rooftop_installations"] or 0) / 7_55_882 * 0.5, 3)
    return sorted(rows, key=lambda r: -r["score"])


def co2_avoided_t(base_kw: np.ndarray, ss_kw: np.ndarray, month: int, day: int) -> float:
    """CO2 avoided (t) by re-timing load on one day, using the real Grid-India intensity of each block (average-mix
    method; a marginal-emissions method would be higher in the evening, so this is conservative)."""
    ci = intensity_for(month, day)
    return float(((np.asarray(base_kw) - np.asarray(ss_kw)) * 0.25 / 1000 * ci).sum())
