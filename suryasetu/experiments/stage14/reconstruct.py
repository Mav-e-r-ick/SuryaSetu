"""
Stage 14 demand reconstruction, rating sensitivity and baseline-model calibration / validation.

No transformer-side measurement exists, so:
  * P_aggregate(t) = sum of metered household active power is labelled AGGREGATE METERED-HOUSEHOLD DEMAND (84 meters in
    two districts), never transformer loading;
  * kVA loading appears only as a sensitivity over an ASSUMED rating and ASSUMED power factor;
  * transformer calibration is NOT AVAILABLE. What CAN be calibrated and validated honestly is the BASELINE DEMAND
    MODEL that SuryaSetu would use to plan a day for a group of metered homes. It is fitted on a calibration period
    only and scored on unseen validation and stress-test periods.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import data as D

BL = 96
EVE = (72, 92)
PANEL_MIN_SHARE = 0.90          # meters with >= 90 % of 2020 intervals present and not dead form the scoring panel
SUPPLY_OFF_SHARE = 0.80         # same feeder-outage proxy as suryasetu.realdata.supply_off
RATINGS_KVA = (63, 100, 160)
PFS = (0.80, 0.90, 0.95)
ASSUMED = dict(rating_kva=100, power_factor=0.8,
               rule="same homes-per-kVA as the accepted DT #4417 (251 homes / 250 kVA), 84 homes -> 84 kVA, rounded up "
                    "to the next standard Indian distribution-transformer size; not tuned to produce or avoid overload")
SPLIT = dict(calibration="2020-01-01 to 2020-06-30 excluding the stress days",
             stress="the 10 hottest days (daily maximum temperature) of April-June 2020, held out",
             validation="2020-07-01 to 2020-12-31 (never used for fitting)")


def matrices(it=None):
    """(days, 96, meters) kW and quality masks from the interval table; meter axis order = sorted pseudonyms."""
    it = D.interval_table() if it is None else it
    it = it.sort_values(["timestamp", "meter"])
    meters = sorted(it.meter.unique())
    nd = len(it.timestamp.unique()) // BL
    kw = it.household_kw.to_numpy().reshape(nd, BL, len(meters))
    q = it.quality.to_numpy().reshape(nd, BL, len(meters))
    temp = it.groupby("timestamp").temp_c.mean().to_numpy().reshape(nd, BL)
    days = pd.date_range(f"{D.YEAR}-01-01", periods=nd, freq="D")
    return dict(kw=kw, q=q, meters=meters, days=days, temp=temp)


def aggregate(M):
    """Aggregate metered-household demand and coverage per interval (all 84 meters, as recorded)."""
    kw = np.nan_to_num(M["kw"], nan=0.0)
    present = M["q"] != "NO_ROW"
    return dict(p_kw=kw.sum(2), reporting_meters=present.sum(2), dead_meters=(M["q"] == "DEAD_DAY").sum(2),
                outage_meters=(M["q"] == "OUTAGE_ZERO").sum(2),
                label="AGGREGATE METERED-HOUSEHOLD DEMAND (84 meters, Mathura + Bareilly) — not transformer loading")


def panel(M):
    good = np.isin(M["q"], ["OK", "OUTAGE_ZERO"]).mean((0, 1))
    idx = np.flatnonzero(good >= PANEL_MIN_SHARE)
    q = M["q"][:, :, idx]
    kw = np.nan_to_num(M["kw"][:, :, idx], nan=0.0)
    usable = np.isin(q, ["OK", "OUTAGE_ZERO"]).all(2)
    zero = (kw <= 0).sum(2) >= SUPPLY_OFF_SHARE * len(idx)
    return dict(idx=idx, y=kw.sum(2), valid=usable & ~zero, supply_off=zero, n=len(idx))


def modelled_baseline():
    """SuryaSetu's modelled household baseline for the 84 unique meters (no repeats, no EV, no PV): the Engine 2 replay
    view in suryasetu.realdt (missing readings -> 0; dead meter-days replaced by the same meter's nearest live day)."""
    from suryasetu import realdt as R
    rd = R.load_real(verbose=False)
    nd, _, nm = rd.total.shape
    out = np.zeros((nd, BL))
    for d in range(nd):
        out[d] = sum(rd.total[rd.src[d, m], :, m] for m in range(nm))
    return out, dict(replaced_meter_days_pct=float(100 * (~rd.live).mean()))


def reconstruction(M, agg):
    mb, info = modelled_baseline()
    act = agg["p_kw"]
    from suryasetu import realdt as R
    rd = R.load_real(verbose=False)
    info["replay_without_imputation_vs_recorded_max_abs_kw"] = float(np.abs(rd.total.sum(2) - act).max())
    diff = mb - act
    de = (mb.sum(1) - act.sum(1)) * D.DT_H
    return dict(
        modelled_vs_recorded=dict(
            mae_kw=float(np.abs(diff).mean()), max_abs_kw=float(np.abs(diff).max()),
            days_identical=int((np.abs(diff).max(1) < 1e-4).sum()), days=int(len(act)),
            daily_energy_diff_kwh=dict(mean=float(de.mean()), p95=float(np.percentile(de, 95)), max=float(de.max())),
            daily_energy_diff_pct_of_recorded=float(100 * de.sum() / (act.sum() * D.DT_H)),
            cause="Only dead meter-days differ: the model replaces a meter-day under 0.2 kWh with the same meter's "
                  "nearest live day (an imputation), so the modelled baseline is higher than the recorded sum on "
                  "those days. Everything else is the recorded reading.", **info),
        series=dict(recorded=act, modelled=mb))


def sensitivity(agg):
    p = agg["p_kw"]
    peak = float(p.max())
    rows = []
    for s in RATINGS_KVA:
        for pf in PFS:
            lim = s * pf
            rows.append(dict(rating_kva=s, power_factor=pf, limit_kw=lim, max_loading_pct=100 * peak / lim,
                             intervals_above_100pct=int((p > lim).sum()),
                             days_with_overload=int((p > lim).any(1).sum())))
    return dict(peak_kw=peak, peak_interval=_ts(np.unravel_index(int(p.argmax()), p.shape)), assumed=ASSUMED,
                grid=rows, note="kVA = kW / power factor, with the power factor ASSUMED (not measured)")


def _ts(dc):
    d, s = dc
    return f"{pd.Timestamp(D.YEAR, 1, 1) + pd.Timedelta(days=int(d)):%Y-%m-%d} {s // 4:02d}:{(s % 4) * 15:02d}"


def split_days(M):
    days, temp = M["days"], M["temp"]
    tmax = temp.max(1)
    amj = np.flatnonzero((days.month >= 4) & (days.month <= 6))
    stress = amj[np.argsort(-tmax[amj])[:10]]
    cal = np.setdiff1d(np.flatnonzero(days.month <= 6), stress)
    val = np.flatnonzero(days.month >= 7)
    return dict(calibration=cal, stress=np.sort(stress), validation=val)


def _features(y, valid, temp, d):
    """Information available before day d: same-slot mean of the last 7 days (valid intervals only) and the
    temperature anomaly against those days. Temperature is the REALISED value (a perfect forecast: stated)."""
    lo = max(0, d - 7)
    Y, V, T = y[lo:d], valid[lo:d], temp[lo:d]
    if len(Y) == 0:
        return None
    w = V.astype(float)
    cnt = w.sum(0)
    prof = np.where(cnt > 0, (Y * w).sum(0) / np.maximum(cnt, 1), np.nan)
    tano = temp[d] - T.mean(0)
    return prof, tano


def fit(M, P, days):
    """Least-squares slope per slot: residual (actual - 7-day profile) ~ beta_s x temperature anomaly."""
    X = [[] for _ in range(BL)]
    R = [[] for _ in range(BL)]
    for d in days:
        f = _features(P["y"], P["valid"], M["temp"], d)
        if f is None:
            continue
        prof, tano = f
        for s in range(BL):
            if P["valid"][d, s] and not np.isnan(prof[s]):
                X[s].append(tano[s])
                R[s].append(P["y"][d, s] - prof[s])
    beta = np.zeros(BL)
    for s in range(BL):
        x, r = np.asarray(X[s]), np.asarray(R[s])
        if len(x) > 10 and (x ** 2).sum() > 0:
            beta[s] = float((x * r).sum() / ((x ** 2).sum() + 1.0))          # ridge 1.0
    return beta


def predict(M, P, d, beta):
    f = _features(P["y"], P["valid"], M["temp"], d)
    if f is None:
        return None
    prof, tano = f
    return prof + beta * tano


def metrics(y, yh, valid, limit_kw):
    """Independent metrics on valid intervals of the given days (arrays days x 96)."""
    m = valid & ~np.isnan(yh)
    e = (yh - y)[m]
    a = y[m]
    mean = float(a.mean())
    mape_mask = a >= 0.1 * mean
    out = dict(n_intervals=int(m.sum()), mean_actual_kw=mean, mae_kw=float(np.abs(e).mean()),
               rmse_kw=float(np.sqrt((e ** 2).mean())), bias_kw=float(e.mean()),
               nmae_pct=float(100 * np.abs(e).mean() / mean), nrmse_pct=float(100 * np.sqrt((e ** 2).mean()) / mean),
               mape_pct=float(100 * np.mean(np.abs(e[mape_mask]) / a[mape_mask])),
               mape_rule="intervals with actual >= 10 % of the period mean only",
               loading_error_pp=dict(mae=float(100 * np.abs(e).mean() / limit_kw),
                                     note=f"orientation only: MAE as percentage points of the ASSUMED {limit_kw:.0f} kW "
                                          "limit of the 84-home representative transformer; measured transformer "
                                          "loading error is NOT AVAILABLE"))
    full = m.all(1)
    if full.any():
        Y, H = y[full], yh[full]
        de = (H.sum(1) - Y.sum(1)) * D.DT_H
        pk = H.max(1) - Y.max(1)
        tim = np.abs(H.argmax(1) - Y.argmax(1))
        tim = np.minimum(tim, BL - tim)                  # circular: a 23:45 vs 00:00 peak is one block apart
        ev = slice(*EVE)
        out.update(complete_days=int(full.sum()),
                   daily_energy_error_kwh=dict(mae=float(np.abs(de).mean()), bias=float(de.mean()),
                                               mape_pct=float(100 * np.mean(np.abs(de) / (Y.sum(1) * D.DT_H)))),
                   max_demand_error_kw=dict(mae=float(np.abs(pk).mean()), bias=float(pk.mean()),
                                            mape_pct=float(100 * np.mean(np.abs(pk) / Y.max(1)))),
                   peak_timing_abs_blocks=dict(median=float(np.median(tim)), p90=float(np.percentile(tim, 90)),
                                           rule="circular difference within the day; 1 block = 15 min"),
                   evening_mae_kw=float(np.abs(H[:, ev] - Y[:, ev]).mean()),
                   evening_peak_error_kw=dict(mae=float(np.abs(H[:, ev].max(1) - Y[:, ev].max(1)).mean())))
    else:
        out["complete_days"] = 0
    return out


def validate(M):
    P = panel(M)
    sp = split_days(M)
    beta = fit(M, P, sp["calibration"])
    lim = ASSUMED["rating_kva"] * ASSUMED["power_factor"]
    res, series = {}, {}
    for name, days in sp.items():
        days = days[days >= 7]
        y = P["y"][days]
        v = P["valid"][days]
        yh = np.stack([predict(M, P, d, beta) for d in days])
        yp = np.stack([predict(M, P, d, np.zeros(BL)) for d in days])
        res[name] = dict(model=metrics(y, yh, v, lim), persistence_7day=metrics(y, yp, v, lim), days=int(len(days)))
        series[name] = dict(days=days, y=y, yh=yh, yp=yp, valid=v)
    hot = np.flatnonzero(M["temp"][sp["validation"]].max(1) >= np.percentile(M["temp"][sp["validation"]].max(1), 90))
    vd = sp["validation"][hot]
    vd = vd[vd >= 7]
    yh = np.stack([predict(M, P, d, beta) for d in vd])
    res["validation_hottest_10pct_days"] = dict(model=metrics(P["y"][vd], yh, P["valid"][vd], lim), days=int(len(vd)))
    return dict(
        target="sum of the scoring-panel meters' recorded kW (meters with >= 90 % of 2020 intervals present and not "
               "dead); intervals scored only when every panel meter reports and the supply is on",
        panel_meters=P["n"], valid_intervals_pct=float(100 * P["valid"].mean()),
        supply_off_intervals=int(P["supply_off"].sum()),
        split=SPLIT, split_days={k: int(len(v)) for k, v in sp.items()},
        stress_dates=[str(M["days"][d].date()) for d in sp["stress"]],
        model="same-slot mean of the previous 7 days + per-slot temperature-anomaly slope (96 slopes, ridge 1.0) "
              "fitted on the calibration period only; realised temperature used as a perfect weather forecast",
        beta_summary=dict(mean_kw_per_c=float(beta.mean()), evening_mean=float(beta[EVE[0]:EVE[1]].mean())),
        results=res, what_this_validates="the BASELINE DEMAND MODEL for a group of metered homes, not a transformer",
        transformer_calibration="NOT AVAILABLE — no transformer-side measurements"), series
