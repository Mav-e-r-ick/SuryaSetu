"""
Time-series data-quality checks for meter, inverter and sensor data.

`check(df)` takes a frame with columns ts (timestamp, tz-aware or naive local), value and optionally quantity, unit,
and returns a report plus a cleaned 15-minute series in which every value carries a quality flag:

  GOOD        passed every check
  ESTIMATED   filled by interpolation (gap <= max_fill intervals) - never shown as measured
  MISSING     no reading and not filled
  SUSPECT     kept but flagged (spike, stuck value)
  REJECTED    impossible value removed (negative consumption where invalid, above the physical limit, NaN text);
              when the gap is short the value column carries a linear estimate, but the flag stays REJECTED

Checks: missing intervals, duplicated records, out-of-order timestamps, impossible values, cumulative meter resets
(register readings), negative generation, unit mismatches (W vs kW, Wh vs kWh), abnormal spikes (robust z-score),
clock drift (timestamps off the 15-minute grid), stuck values.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

UNIT_FACTORS = {"kW": 1.0, "W": 1e-3, "MW": 1e3, "kWh": 1.0, "Wh": 1e-3, "MWh": 1e3}


def to_standard_unit(values: pd.Series, unit: str, quantity: str) -> tuple[pd.Series, str]:
    if unit not in UNIT_FACTORS:
        raise ValueError(f"unsupported unit {unit!r}")
    std = "kWh" if unit.endswith("h") else "kW"
    if quantity.endswith("_kwh") != (std == "kWh"):
        raise ValueError(f"unit {unit} does not match quantity {quantity}")
    return values * UNIT_FACTORS[unit], std


def check(df: pd.DataFrame, quantity: str = "import_kw", unit: str = "kW", interval_min: int = 15,
          max_kw: float = 100.0, allow_negative: bool = False, cumulative: bool = False, max_fill: int = 4,
          spike_z: float = 8.0, tz: str = "Asia/Kolkata") -> dict:
    rep: dict = {"quantity": quantity, "unit_in": unit, "interval_min": interval_min, "issues": []}
    d = df.copy()
    d["ts"] = pd.to_datetime(d["ts"], errors="coerce")
    bad_ts = int(d["ts"].isna().sum())
    if bad_ts:
        rep["issues"].append(dict(check="unparseable_timestamp", count=bad_ts))
    d = d.dropna(subset=["ts"])
    if getattr(d["ts"].dt, "tz", None) is None:
        d["ts"] = d["ts"].dt.tz_localize(tz)
    else:
        d["ts"] = d["ts"].dt.tz_convert(tz)
    d["value"] = pd.to_numeric(d["value"], errors="coerce")
    # out-of-order
    ooo = int((d["ts"].diff().dt.total_seconds() < 0).sum())
    if ooo:
        rep["issues"].append(dict(check="out_of_order", count=ooo, action="sorted"))
    d = d.sort_values("ts")
    # clock drift: timestamps off the interval grid
    off = (d["ts"].dt.minute % interval_min != 0) | (d["ts"].dt.second != 0)
    drift = int(off.sum())
    if drift:
        rep["issues"].append(dict(check="clock_drift", count=drift, action=f"snapped to the {interval_min}-min grid",
                                  max_offset_s=float(((d["ts"].dt.minute % interval_min) * 60 + d["ts"].dt.second)
                                                     [off].max())))
        d["ts"] = d["ts"].dt.round(f"{interval_min}min")
    # duplicates
    dup = int(d.duplicated("ts").sum())
    if dup:
        rep["issues"].append(dict(check="duplicate_timestamp", count=dup, action="kept the first record"))
    d = d.drop_duplicates("ts", keep="first")
    # units
    d["value"], std_unit = to_standard_unit(d["value"], unit, quantity if not cumulative else quantity.replace(
        "_kw", "_kwh"))
    rep["unit"] = std_unit
    # cumulative registers -> interval values; resets
    if cumulative:
        diff = d["value"].diff()
        resets = int((diff < 0).sum())
        if resets:
            rep["issues"].append(dict(check="meter_reset", count=resets, action="interval after a reset set MISSING"))
        diff[diff < 0] = np.nan
        d["value"] = diff / (interval_min / 60.0)          # kWh per interval -> average kW
        rep["unit"] = "kW"
    idx = pd.date_range(d["ts"].min().floor("D"), d["ts"].max().floor("D") + pd.Timedelta(days=1),
                        freq=f"{interval_min}min", inclusive="left")
    s = d.set_index("ts")["value"].reindex(idx)
    q = pd.Series("GOOD", index=idx, dtype=object)
    # impossible values
    neg = (s < 0) if not allow_negative else pd.Series(False, index=idx)
    hi = s.abs() > max_kw
    imp = neg | hi
    if int(imp.sum()):
        rep["issues"].append(dict(check="impossible_value", count=int(imp.sum()), negative=int(neg.sum()),
                                  above_limit=int(hi.sum()), limit_kw=max_kw, action="REJECTED"))
        if quantity.startswith(("pv", "solar")) and int(neg.sum()):
            rep["issues"].append(dict(check="negative_generation", count=int(neg.sum())))
    s[imp] = np.nan
    q[imp] = "REJECTED"
    # spikes (robust z on first differences)
    dd = s.diff()
    mad = float(np.nanmedian(np.abs(dd - np.nanmedian(dd)))) if dd.notna().sum() > 10 else 0.0
    if mad > 0:
        z = (dd - np.nanmedian(dd)).abs() / (1.4826 * mad)
        spk = (z > spike_z) & (z.shift(-1) > spike_z)        # up then down: an isolated spike
        if int(spk.sum()):
            rep["issues"].append(dict(check="abnormal_spike", count=int(spk.sum()), action="SUSPECT (kept)"))
            q[spk] = "SUSPECT"
    # stuck values (same non-zero value >= 8 intervals)
    run = (s.diff() == 0) & (s != 0)
    stuck = run.groupby((~run).cumsum()).transform("sum") >= 8
    if int((stuck & run).sum()):
        rep["issues"].append(dict(check="stuck_value", count=int((stuck & run).sum()), action="SUSPECT (kept)"))
        q[stuck & run] = "SUSPECT"
    # missing + fill
    miss = s.isna() & (q != "REJECTED")
    rep["expected_intervals"] = len(idx)
    rep["missing_intervals"] = int(s.isna().sum())
    filled = s.interpolate(limit=max_fill, limit_area="inside")
    est = s.isna() & filled.notna()
    q[est & (q != "REJECTED")] = "ESTIMATED"               # a rejected reading keeps its flag (value = estimate)
    q[filled.isna() & (q != "REJECTED")] = "MISSING"
    if rep["missing_intervals"]:
        rep["issues"].append(dict(check="missing_interval", count=int(miss.sum()),
                                  estimated=int(est.sum()), left_missing=int((q == "MISSING").sum()),
                                  action=f"linear fill for gaps <= {max_fill} intervals, flagged ESTIMATED"))
    rep["completeness_pct"] = float(100 * (q == "GOOD").mean())
    rep["flags"] = {k: int(v) for k, v in q.value_counts().items()}
    rep["usable"] = bool((q.isin(["GOOD", "ESTIMATED", "SUSPECT"])).mean() >= 0.9)
    out = pd.DataFrame({"ts": idx, "value": filled.values, "quality": q.values})
    return {"report": rep, "series": out}
