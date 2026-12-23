"""Calibrate the day-ahead uncertainty factors used by Tomorrow's Energy Plan (results/v3/uncertainty.json).

Solar: ratio of each day's PV energy (1 kWp, NASA POWER Mathura 2020) to the previous day's, March-June
(pre-monsoon season of the demonstration day). This is the error of a persistence day-ahead forecast; numerical weather
forecasts are usually tighter, so these bands are conservative for an NWP-based forecast.
Household demand: ratio of each home's daily energy to its own previous-7-day mean, March-June 2020, 84 CEEW meters,
and the same for the 84-meter aggregate.
    python tools/v3_uncertainty.py
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    from suryasetu.platform.forecasting import load_meter_matrix
    from suryasetu.platform.solar import pv_ac_kw
    from suryasetu.realdata import weather
    X, dates, cities, temp, temps = load_meter_matrix(2020)
    season = np.where((dates.month >= 3) & (dates.month <= 6))[0]
    w = weather("Mathura", 2020)
    nd = len(dates)
    ghi = w["ghi"].values[:nd * 96].reshape(nd, 96)
    tt = w["temp_air"].values[:nd * 96].reshape(nd, 96)
    pv = np.array([pv_ac_kw(ghi[d], tt[d], dates[d].dayofyear, 1.0, 27.49, 77.67).sum() / 4 for d in range(nd)])
    r_pv = np.array([pv[d] / pv[d - 1] for d in season if d > 0 and pv[d - 1] > 0])
    E = np.nansum(X, axis=1) / 4                                    # days x meters, kWh (NaN-safe sums)
    ok = np.isfinite(X).sum(axis=1) >= 90                           # near-complete days only
    rh = []
    for m in range(X.shape[2]):
        for d in season:
            if d >= 7 and ok[d, m] and ok[d - 7:d, m].all() and E[d, m] > 0.2:   # supply-outage days excluded
                mu = E[d - 7:d, m].mean()
                if mu > 0.5:
                    rh.append(E[d, m] / mu)
    agg = np.nansum(np.where(np.isfinite(X), X, 0), axis=(1, 2)) / 4
    ra = np.array([agg[d] / agg[d - 7:d].mean() for d in season if d >= 7])
    q = lambda a: dict(q10=float(np.quantile(a, 0.1)), q50=float(np.quantile(a, 0.5)), q90=float(np.quantile(a, 0.9)),
                       n=int(len(a)))
    out = dict(label="Day-ahead uncertainty factors calibrated on 2020 Mathura/Bareilly data, March-June. Solar: "
                     "persistence error of daily PV energy. Demand: daily energy vs previous-7-day mean.",
               solar_daily_ratio=q(r_pv), household_daily_ratio=q(np.array(rh)), aggregate_daily_ratio=q(ra),
               assumed=dict(mall=dict(q10=0.92, q90=1.08, basis="ASSUMED ±8 %: no Indian mall interval data held"),
                            cement=dict(q10=0.97, q90=1.03, basis="ASSUMED ±3 % on auxiliaries: production plan is set")))
    p = ROOT / "results" / "v3" / "uncertainty.json"
    p.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
