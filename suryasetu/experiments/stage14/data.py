"""
Stage 14 data layer: the historical household meter data, an interval-level data model, quality checks and
pseudonymisation.

Source files are only READ (data/external is never modified). The interval table is built in memory and, if cached,
written only to results/stage14_cache/ (git-ignored, never published): it contains per-household series from CEEW
meters whose licence is unverified. Everything that leaves this package is an aggregate or a pseudonymised summary.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
CEEW = ROOT / "data/external/MYTH-09_IEMS_CC/data/processed/meters_15min.parquet"
DAILY = ROOT / "data/external/MYTH-09_IEMS_CC/data/processed/daily_summary.parquet"
WEATHER = ROOT / "data/external/MYTH-09_IEMS_CC/data/solar"
CACHE = ROOT / "results/stage14_cache"
YEAR = 2020
DT_H = 0.25
DEAD_KWH = 0.2                       # same dead meter-day threshold as suryasetu.realdt
V_CLIP = (50.0, 350.0)               # bounds at which the third-party processing appears to clip voltage
P_IMPLAUSIBLE_KW = 10.0              # single-phase household 15-min mean above this is treated as implausible
TRANSFORMER_ID = "REP-84"            # representative grouping; NOT a physical transformer identity


@lru_cache(maxsize=1)
def raw():
    """All rows of the processed CEEW file, unchanged (read-only)."""
    return pd.read_parquet(CEEW)


def year_rows(year=YEAR):
    m = raw()
    return m[(m.data_year == year) & (m.timestamp >= f"{year}-01-01") & (m.timestamp < f"{year + 1}-01-01")].copy()


@lru_cache(maxsize=1)
def pseudonyms():
    """Stable pseudonymous codes; the real meter ids never leave this module in outputs."""
    ids = sorted(year_rows().meter_id.unique())
    out, k = {}, {"Mathura": 0, "Bareilly": 0}
    city = year_rows().groupby("meter_id").city.first().astype(str).to_dict()
    for i in ids:
        c = city[i]
        k[c] += 1
        out[i] = f"{'MTH' if c == 'Mathura' else 'BLY'}-{k[c]:02d}"
    return out


def weather(city, year=YEAR):
    w = pd.read_parquet(WEATHER / f"{city}_{year}.parquet")
    w = w.set_index(pd.to_datetime(w["timestamp"]))[["temp_air", "ghi"]]
    idx = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="15min", inclusive="left")
    return w.reindex(w.index.union(idx)).interpolate(limit_direction="both").reindex(idx)


def interval_table(year=YEAR):
    """Interval-level data model on a complete 15-min grid (every meter x every interval of the year).

    Columns: timestamp, transformer_id, meter (pseudonym), city, household_kw, household_kwh, transformer_kw
    (NaN: NOT AVAILABLE), voltage_v, current_a, power_factor (NaN: NOT AVAILABLE), temp_c, ghi_wm2, quality.
    quality: OK | NO_ROW (interval absent from the file) | OUTAGE_ZERO (flagged outage; energy recorded as 0 by the
    third-party processing, so a genuine zero and no supply / no reading cannot be told apart) | DEAD_DAY (meter-day
    under 0.2 kWh) | IMPLAUSIBLE. Nothing is imputed here."""
    m = year_rows(year)
    ps = pseudonyms()
    idx = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="15min", inclusive="left")
    meters = sorted(m.meter_id.unique())
    full = pd.MultiIndex.from_product([idx, meters], names=["timestamp", "meter_id"])
    t = m.set_index(["timestamp", "meter_id"])[["energy_kwh", "power_kw", "voltage_v", "current_a", "is_outage",
                                                 "city"]].reindex(full)
    t = t.reset_index()
    t["city"] = t.meter_id.map(m.groupby("meter_id").city.first().astype(str).to_dict())
    t["meter"] = t.meter_id.map(ps)
    q = np.full(len(t), "OK", dtype=object)
    q[t.energy_kwh.isna().to_numpy()] = "NO_ROW"
    q[(t.is_outage == True).to_numpy()] = "OUTAGE_ZERO"                         # noqa: E712
    day = t.timestamp.dt.date
    dk = t.groupby([t.meter_id, day]).energy_kwh.transform("sum")
    q[((dk < DEAD_KWH) & (q == "OK")).to_numpy()] = "DEAD_DAY"
    q[(t.power_kw > P_IMPLAUSIBLE_KW).to_numpy()] = "IMPLAUSIBLE"
    t["quality"] = q
    w = {c: weather(c, year) for c in ("Mathura", "Bareilly")}
    tm = pd.concat({c: w[c].temp_air for c in w}, axis=1)
    gh = pd.concat({c: w[c].ghi for c in w}, axis=1)
    t["temp_c"] = [tm.at[ts, c] for ts, c in zip(t.timestamp, t.city)] if len(t) < 50_000 else \
        _lookup(tm, t.timestamp, t.city)
    t["ghi_wm2"] = _lookup(gh, t.timestamp, t.city)
    t["transformer_id"] = TRANSFORMER_ID
    t["transformer_kw"] = np.nan
    t["power_factor"] = np.nan
    t = t.rename(columns=dict(power_kw="household_kw", energy_kwh="household_kwh"))
    return t[["timestamp", "transformer_id", "meter", "city", "household_kw", "household_kwh", "transformer_kw",
              "voltage_v", "current_a", "power_factor", "temp_c", "ghi_wm2", "quality"]]


def _lookup(frame, ts, city):
    out = np.empty(len(ts))
    for c in frame.columns:
        sel = (city == c).to_numpy()
        out[sel] = frame[c].reindex(ts[sel]).to_numpy()
    return out


def quality(year=YEAR):
    """Aggregate data-quality checks (no per-household values)."""
    m = raw()
    y = year_rows(year)
    idx = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="15min", inclusive="left")
    present = pd.DatetimeIndex(y.timestamp.unique())
    missing_all = idx.difference(present)
    per = y.groupby("meter_id").agg(n=("timestamp", "size"), first=("timestamp", "min"), last=("timestamp", "max"),
                                    outage=("is_outage", "mean"))
    dk = y.groupby(["meter_id", y.timestamp.dt.date]).energy_kwh.sum()
    v = y.voltage_v
    return dict(
        files=[dict(city=str(c), data_year=int(yr), meters=int(g.meter_id.nunique()),
                    start=str(g.timestamp.min()), end=str(g.timestamp.max()), rows=int(len(g)))
               for (c, yr), g in m.groupby(["city", "data_year"], observed=True)],
        year=year, meters=int(y.meter_id.nunique()),
        meters_by_city={str(k): int(v_) for k, v_ in y.groupby("city", observed=True).meter_id.nunique().items()},
        expected_intervals_per_meter=len(idx),
        rows=int(len(y)), expected_rows=int(len(idx) * y.meter_id.nunique()),
        coverage_pct=float(100 * len(y) / (len(idx) * y.meter_id.nunique())),
        meter_rows_distribution=dict(min=int(per.n.min()), p25=int(per.n.quantile(.25)), median=int(per.n.median()),
                                     max=int(per.n.max())),
        meters_under_half_year=int((per.n < len(idx) / 2).sum()),
        intervals_missing_for_all_meters=int(len(missing_all)),
        dates_missing_for_all_meters=sorted({str(d) for d in missing_all.date}),
        duplicate_meter_timestamp_rows=int(m.duplicated(["meter_id", "timestamp"]).sum()),
        off_grid_timestamps=int((~m.timestamp.dt.minute.isin([0, 15, 30, 45]) | (m.timestamp.dt.second != 0)).sum()),
        timezone="naive timestamps, documented as IST by the upstream processing; India has no daylight saving",
        negative_energy_rows=int((m.energy_kwh < 0).sum()),
        power_equals_energy_x4_max_abs_diff=float((m.power_kw - m.energy_kwh * 4).abs().max()),
        implausible_power_rows=int((y.power_kw > P_IMPLAUSIBLE_KW).sum()),
        max_household_kw=float(y.power_kw.max()),
        outage_flag_share_pct=float(100 * y.is_outage.mean()),
        outage_rows_energy_all_zero=bool((y.loc[y.is_outage, "energy_kwh"] == 0).all()),
        dead_meter_days_pct=float(100 * (dk < DEAD_KWH).mean()),
        voltage_missing_pct=float(100 * v.isna().mean()),
        voltage_at_clip_bounds_pct=float(100 * v.isin(list(V_CLIP)).mean()),
        cumulative_register="NOT PRESENT: interval energy only, so meter resets cannot occur or be checked",
        cross_file_overlap=dict(
            note="the Mathura 2019 file runs to 2020-02-07 and the Bareilly 2020 file to 2021-01-11; no duplicate "
                 "(meter, timestamp) pairs exist; Stage 14 uses data_year == 2020 rows inside calendar 2020 only"))
