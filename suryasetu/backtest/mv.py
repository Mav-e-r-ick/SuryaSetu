"""
WP5 — measurement and verification of a backtest year (IPMVP Option C style: whole-facility meter, a baseline model
fitted on the year before SuryaSetu, savings = adjusted baseline minus metered), the ledger and CO2.

What a pilot could verify (estimated from the meter only, never from the twin):
  * baseline model: per 15-min block, a regression of the site's metered import on day features
    x_d = [1, Tmax, Tmin, mean specific humidity, daily irradiation, weekend] (the event-day model of
    suryasetu/mv_design.py extended with humidity and irradiation: a mall's cooling and its rooftop solar both move
    the meter), fitted on the baseline year;
  * uncertainty: each replicate refits the model on the baseline year's days resampled with replacement within each
    month (the coefficients' own uncertainty) and adds to its prediction a residual day of that model's fit (the
    day-to-day noise) drawn from the same day type within +/-45 days of the calendar date, then bills the replicate
    month by month with the one bill engine. Out-of-sample residuals would count the model's error twice and inflate
    the simulated monthly peak (and so the demand saving); they are used to judge the model and by the placebo. Savings are bill differences
    by line item, so the demand charge sees a realistic peak (the maximum of a mean profile understates it);
  * placebo test on non-event days: the same estimator applied to the baseline year, where SuryaSetu did nothing
    (each month predicted by a model that never saw it). Its "savings" must be indistinguishable from zero: the
    test passes when the annual placebo P10-P90 range contains zero;
  * placebo calibration: the placebo replicates are the estimator's own error when nothing was done, out of sample.
    The verified saving is each reporting-year replicate minus a placebo replicate of the same calendar month (by bill
    line, maximum demand and kWh). This removes the estimator's bias (the clipped, noisy baseline replicate sets a
    higher monthly peak than the meter, so the uncalibrated demand saving is too high) and widens the range by the
    model's out-of-sample error, which the day-level residual bootstrap alone leaves out. The uncalibrated estimate is
    kept in the result for comparison.
Simulation only (the twin; a pilot never has it): the true saving, shifted / avoided / rebound energy, and whether the
true saving falls inside the verified range.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import mv_design as MD
from ..econ import emissions as EM
from ..econ import flows as FL
from ..econ import params as EP
from ..econ import reconcile as RC
from ..tariff import engine as TE

VERSION = "mv/1 placebo-calibrated"
N, DT = 96, 0.25
WINDOW_DAYS = 45
LINES = ("energy", "tod", "wheeling", "demand", "contract_excess", "power_factor", "load_factor", "bulk_rebate", "variable_adj",
         "export_credit", "fixed", "prompt_payment")
PLACEBO_RULE = "passes when the annual placebo P10-P90 range contains zero"


# ---------------------------------------------------------------------------------------------- baseline model
def day_features(daily: pd.DataFrame) -> np.ndarray:
    return np.column_stack([np.ones(len(daily)), daily["tmax_c"], daily["tmin_c"], daily["qv_mean_g_kg"],
                            daily["ghi_kwh_m2"], (pd.to_datetime(daily["date"]).dt.weekday >= 5).astype(float)])


def weather_days(intervals: pd.DataFrame) -> pd.DataFrame:
    t = intervals["ts"]
    g = intervals.assign(date=t.dt.date)
    d = g.groupby("date").agg(tmax_c=("temp_c", "max"), tmin_c=("temp_c", "min"), qv_mean_g_kg=("qv_g_kg", "mean"),
                              ghi_wm2=("ghi_wm2", "sum")).reset_index()
    d["ghi_kwh_m2"] = d.pop("ghi_wm2") * DT / 1000
    d["date"] = d["date"].astype(str)
    return d


def predict(Y, X, train, targets):
    """Per-block ridge regression (suryasetu/mv_design.py::_fit_predict) fitted on `train` days, for `targets`."""
    out = np.empty((len(targets), N))
    for r, d in enumerate(targets):
        p = MD._fit_predict(Y, X, int(d), train, half_window=len(Y))
        if p is None:
            raise ValueError("too few baseline days for the M&V model")
        out[r] = p
    return out


def _beta(Y, X, idx, ridge=1e-6):
    """The coefficients of suryasetu/mv_design.py::_fit_predict for the training days idx (repeats allowed)."""
    A = X[idx]
    return np.linalg.solve(A.T @ A + ridge * np.eye(A.shape[1]), A.T @ Y[idx])


def resample_days(train_idx, months, rng):
    """Training days drawn with replacement within each calendar month (keeps every season's weight)."""
    return np.concatenate([rng.choice(g, len(g)) for g in (train_idx[months[train_idx] == mo]
                                                            for mo in sorted(set(months[train_idx])))])


def lomo(Y, X, months, pre):
    """Leave-one-month-out predictions of every baseline-year day (each month by a model that never saw it)."""
    P = np.full(Y.shape, np.nan)
    for mo in sorted(set(months[pre])):
        tgt = np.where(pre & (months == mo))[0]
        P[tgt] = predict(Y, X, pre & (months != mo), tgt)
    return P


def _doy_distance(a, b):
    d = np.abs(a - b) % 365.25
    return np.minimum(d, 365.25 - d)


def residual_draws(target_doy, target_weekend, pool_doy, pool_weekend, n_boot, rng, exclude=None):
    """(n_boot, n_targets) indices into the residual pool: same day type, within +/-WINDOW_DAYS of the calendar date."""
    idx = np.empty((n_boot, len(target_doy)), int)
    for t, (dy, we) in enumerate(zip(target_doy, target_weekend)):
        ok = (pool_weekend == we) & (_doy_distance(pool_doy, dy) <= WINDOW_DAYS)
        if exclude is not None:
            ok &= ~exclude[t]
        cand = np.where(ok)[0]
        if len(cand) == 0:
            cand = np.where(pool_weekend == we)[0]
        idx[:, t] = rng.choice(cand, n_boot)
    return idx


def _bills(ts, import_kw, tv, cd, unit, hist, opts):
    return TE.bill_months(pd.DataFrame(dict(ts=ts, import_kwh=np.clip(import_kw, 0, None).ravel() * DT)), tv, cd, unit,
                          hist, opts)


def _lines(b: TE.Bill) -> dict:
    d = {c: b.amount(c) for c in LINES}
    d["total"] = b.total_inr
    return d


def _q(x, axis=0):
    return {f"p{int(k * 100)}": np.quantile(x, k, axis=axis) for k in (0.1, 0.5, 0.9)}


# ---------------------------------------------------------------------------------------------- analysis
def analyse(sim: dict, n_boot: int = 400, seed: int = 7) -> dict:
    cfg, tv, cd, unit = sim["cfg"], sim["tariff"], sim["contract_demand"], sim["contract_unit"]
    iv, daily = sim["intervals"], sim["daily"]
    opts = dict(sim.get("bill_options") or dict(pf=cfg.pf), consumption_provenance="SIMULATED_EXECUTION")
    pre_iv, rep_iv = iv[iv.period == "pre"], iv[iv.period == "report"]
    W = weather_days(iv)
    D = len(W)
    pre = np.r_[np.ones(len(pre_iv) // N, bool), np.zeros(len(rep_iv) // N, bool)]
    dates = pd.to_datetime(W["date"])
    months = (dates.dt.year * 100 + dates.dt.month).to_numpy()
    doy = dates.dt.dayofyear.to_numpy().astype(float)
    weekend = (dates.dt.weekday >= 5).to_numpy()
    X = day_features(W)
    meter = np.r_[pre_iv["baseline_import_kw"].to_numpy(), rep_iv["managed_import_kw"].to_numpy()].reshape(D, N)
    twin = iv["baseline_import_kw"].to_numpy().reshape(D, N)                      # simulation only
    rep_idx = np.where(~pre)[0]
    pre_idx = np.where(pre)[0]
    rng = np.random.default_rng(seed)
    # out-of-sample residuals of the baseline year: judge the model (CV(RMSE), NMBE)
    P_lomo = lomo(meter, X, months, pre)
    resid = meter[pre_idx] - P_lomo[pre_idx]
    # day-to-day noise: residuals of the model's own fit
    fit_res = meter[pre_idx] - X[pre_idx] @ _beta(meter, X, pre_idx)
    # ---- reporting year: adjusted baseline and its bootstrap
    draws = residual_draws(doy[rep_idx], weekend[rep_idx], doy[pre_idx], weekend[pre_idx], n_boot, rng)
    ts_rep = rep_iv["ts"].to_numpy()
    hist = sim["pre_history_billing_demand"]
    bm = _bills(ts_rep, meter[rep_idx], tv, cd, unit, hist, opts)
    bt = sim["bills_baseline"]
    month_keys = [b.period_start[:7] for b in bm]
    sav = np.empty((n_boot, len(bm), len(LINES) + 1))
    md_av = np.empty((n_boot, len(bm)))
    kwh_sav = np.empty((n_boot, len(bm)))
    rep_months = months[rep_idx]
    mk = sorted(set(rep_months))
    for r in range(n_boot):
        Bt = np.clip(X[rep_idx] @ _beta(meter, X, resample_days(pre_idx, months, rng)) + fit_res[draws[r]], 0, None)
        bb = _bills(ts_rep, Bt, tv, cd, unit, hist, opts)
        for k, (b0, b1) in enumerate(zip(bb, bm)):
            l0, l1 = _lines(b0), _lines(b1)
            sav[r, k] = [l0[c] - l1[c] for c in (*LINES, "total")]
            md_av[r, k] = b0.window_md - b1.window_md
            sel = rep_months == mk[k]
            kwh_sav[r, k] = float((Bt[sel] - meter[rep_idx][sel]).sum() * DT)
    # ---- placebo on non-event days: the baseline year, each month predicted without itself
    pre_ts = pre_iv["ts"]
    shift = 0 if tv.valid_on(pd.Timestamp(pre_ts.iloc[0]).date()) else 1
    ts_pre = (pre_ts + pd.DateOffset(years=shift)).to_numpy()
    pre_months = months[pre_idx]
    excl = np.array([pre_months == mo for mo in pre_months])                    # never draw a month's own residuals
    pdraw = residual_draws(doy[pre_idx], weekend[pre_idx], doy[pre_idx], weekend[pre_idx], n_boot, rng, exclude=excl)
    b_pre = _bills(ts_pre, meter[pre_idx], tv, cd, unit, (), opts)
    pk = sorted(set(pre_months))
    fit_res_wo = {}                        # residuals of the model fitted without month mo (that month's rows unused)
    for mo in pk:
        other = pre_idx[pre_months != mo]
        fit_res_wo[mo] = meter[pre_idx] - X[pre_idx] @ _beta(meter, X, other)
    plac = np.empty((n_boot, len(b_pre)))
    plac_kwh = np.empty((n_boot, len(b_pre)))
    plac_lines = np.empty((n_boot, len(b_pre), len(LINES) + 1))
    plac_md = np.empty((n_boot, len(b_pre)))
    for r in range(n_boot):
        Bt = np.empty((len(pre_idx), N))
        for mo in pk:
            sel = pre_months == mo
            Bt[sel] = (X[pre_idx[sel]] @ _beta(meter, X, resample_days(pre_idx[~sel], months, rng))
                       + fit_res_wo[mo][pdraw[r][sel]])
        Bt = np.clip(Bt, 0, None)
        bb = _bills(ts_pre, Bt, tv, cd, unit, (), opts)
        plac[r] = [b0.total_inr - b1.total_inr for b0, b1 in zip(bb, b_pre)]
        for k, (b0, b1) in enumerate(zip(bb, b_pre)):
            l0, l1 = _lines(b0), _lines(b1)
            plac_lines[r, k] = [l0[c] - l1[c] for c in (*LINES, "total")]
            plac_md[r, k] = b0.window_md - b1.window_md
        plac_kwh[r] = [float((Bt[pre_months == mo] - meter[pre_idx][pre_months == mo]).sum() * DT) for mo in pk]
    ann_plac = plac.sum(axis=1)
    pq = _q(ann_plac)
    placebo = dict(
        rule=PLACEBO_RULE, passed=bool(pq["p10"] <= 0.0 <= pq["p90"]),
        annual_inr={k: float(v) for k, v in pq.items()},
        annual_kwh={k: float(v) for k, v in _q(plac_kwh.sum(axis=1)).items()},
        months_with_zero_inside=int(sum(np.quantile(plac[:, k], 0.1) <= 0 <= np.quantile(plac[:, k], 0.9)
                                        for k in range(plac.shape[1]))),
        months=int(plac.shape[1]), days=int(len(pre_idx)),
        note=("Non-event days: the baseline year, when SuryaSetu took no action; each month is predicted by a model "
              "fitted without it and billed exactly as the reporting year is. With P10-P90 (80 %) ranges, about 10 of 12 monthly ranges should "
              "contain zero if the intervals are honest."),
        tariff_dates_shifted_years=shift,
        by_line_p50_inr={c: float(np.median(plac_lines.sum(axis=1)[:, i])) for i, c in enumerate(LINES)
                         if np.abs(plac_lines.sum(axis=1)[:, i]).max() > 0.5},
        md_avoided_p50={str(m): float(np.median(plac_md[:, k])) for k, m in enumerate(pk)})
    # ---- placebo calibration: reporting replicate minus a placebo replicate of the same calendar month
    pm = np.array([m % 100 for m in pk])
    cmap = [int(np.argmin(np.minimum(np.abs(pm - m % 100), 12 - np.abs(pm - m % 100)))) for m in mk]
    raw = dict(sav=sav, md=md_av, kwh=kwh_sav)
    sav = sav - plac_lines[:, cmap]
    md_av = md_av - plac_md[:, cmap]
    kwh_sav = kwh_sav - plac_kwh[:, cmap]
    # ---- simulation-only truth by month (twin bills)
    rows = []
    q_tot = _q(sav[:, :, -1])
    q_md = _q(md_av)
    q_kwh = _q(kwh_sav)
    dd = daily.copy()
    for k, (b0, b1) in enumerate(zip(bt, bm)):
        l0, l1 = _lines(b0), _lines(b1)
        g = dd[dd.month == month_keys[k]]
        true = l0["total"] - l1["total"]
        row = dict(month=month_keys[k], days=int(len(g)),
                   baseline_bill_inr=l0["total"], managed_bill_inr=l1["total"], true_saving_inr=true,
                   **{f"true_saving_{c}_inr": l0[c] - l1[c] for c in LINES},
                   mv_saving_p10_inr=float(q_tot["p10"][k]), mv_saving_p50_inr=float(q_tot["p50"][k]),
                   mv_saving_p90_inr=float(q_tot["p90"][k]),
                   baseline_window_md=b0.window_md, managed_window_md=b1.window_md, md_avoided_true=b0.window_md - b1.window_md,
                   mv_md_avoided_p10=float(q_md["p10"][k]), mv_md_avoided_p50=float(q_md["p50"][k]),
                   mv_md_avoided_p90=float(q_md["p90"][k]),
                   baseline_billing_demand=b0.billing_demand, managed_billing_demand=b1.billing_demand,
                   baseline_import_kwh=b0.kwh, managed_import_kwh=b1.kwh, net_import_avoided_kwh=b0.kwh - b1.kwh,
                   mv_kwh_saving_p10=float(q_kwh["p10"][k]), mv_kwh_saving_p50=float(q_kwh["p50"][k]),
                   mv_kwh_saving_p90=float(q_kwh["p90"][k]),
                   shifted_kwh=float(g.shifted_kwh.sum()), avoided_kwh=float(g.avoided_kwh.sum()),
                   rebound_kwh=float(g.rebound_kwh.sum()),
                   baseline_above_band_ch=float(g.baseline_above_band_ch.sum()),
                   managed_above_band_ch=float(g.managed_above_band_ch.sum()),
                   baseline_mean_open_c=float(g.baseline_mean_open_c.mean()), managed_mean_open_c=float(g.managed_mean_open_c.mean()),
                   plan_days_feasible=int((g.plan_status == "FEASIBLE").sum()), replans_failed=int(g.replans_failed.sum()),
                   true_inside_mv_range=bool(q_tot["p10"][k] <= true <= q_tot["p90"][k]))
        flags = []
        if true < 0:
            flags.append("BAD MONTH: the managed bill is higher than the baseline bill")
        if q_tot["p10"][k] <= 0:
            flags.append("NOT VERIFIED: the M&V range includes zero")
        if b1.window_md > b0.window_md + 0.5:
            flags.append(f"PEAK UP: managed maximum demand {b1.window_md - b0.window_md:.0f} {unit} above the baseline")
        if row["managed_above_band_ch"] > row["baseline_above_band_ch"] + 1e-6:
            flags.append("comfort: more degree-hours above the band than usual operation")
        row["flags"] = "; ".join(flags)
        rows.append(row)
    monthly = pd.DataFrame(rows)
    ann = sav.sum(axis=1)
    verified = dict(total_inr={k: float(v) for k, v in _q(ann[:, -1]).items()},
                    by_line_inr={c: {k: float(v) for k, v in _q(ann[:, i]).items()} for i, c in enumerate(LINES)
                                 if np.abs(ann[:, i]).max() > 0.5},
                    kwh={k: float(v) for k, v in _q(kwh_sav.sum(axis=1)).items()},
                    replicates=n_boot, seed=seed, method="placebo-calibrated",
                    uncalibrated=dict(total_inr={k: float(v) for k, v in _q(raw["sav"].sum(axis=1)[:, -1]).items()},
                                      kwh={k: float(v) for k, v in _q(raw["kwh"].sum(axis=1)).items()},
                                      by_line_inr={c: {k: float(v) for k, v in _q(raw["sav"].sum(axis=1)[:, i]).items()}
                                                   for i, c in enumerate(LINES) if np.abs(raw["sav"].sum(axis=1)[:, i]).max() > 0.5}),
                    placebo_month_for={mk[k]: pk[j] for k, j in enumerate(cmap)})
    true_total = float(monthly.true_saving_inr.sum())
    return dict(monthly=monthly, verified=verified, placebo=placebo, true_total_inr=true_total,
                true_inside=bool(verified["total_inr"]["p10"] <= true_total <= verified["total_inr"]["p90"]),
                baseline_model=dict(features=["1", "Tmax", "Tmin", "mean specific humidity", "daily irradiation", "weekend"],
                                    fitted_on=f"{W.date.iloc[pre_idx[0]]}..{W.date.iloc[pre_idx[-1]]}",
                                    lomo_residual_rmse_kw=float(np.sqrt(np.nanmean(resid ** 2))),
                                    lomo_daily_cvrmse_pct=float(np.sqrt(np.nanmean((resid.sum(1) * DT) ** 2)) /
                                                                 (meter[pre_idx].sum(1).mean() * DT) * 100),
                                    lomo_daily_nmbe_pct=float((resid.sum(1) * DT).mean() / (meter[pre_idx].sum(1).mean() * DT) * 100)),
                annual_placebo_inr=ann_plac, annual_verified_inr=ann[:, -1], option_b=option_b(sim))


# ---------------------------------------------------------------------------------------------- CO2, ledger, DISCOM view
SUBMETER_ACCURACY = 0.01        # A-BT-19: the device's own meter, accuracy class 1 (IEC 62053-21): +-1 %
COVERAGE_MIN = 7                 # monthly placebo ranges that must contain zero (of 12) before the ranges are trusted


def option_b(sim: dict, n_boot: int = 200, seed: int = 11) -> dict | None:
    """IPMVP Option B (retrofit isolation) for a site whose only measure is one shifted device (the home's EV charge,
    the plant's packing run). The device's own meter gives what it drew in the reporting year; its counterfactual is the
    same energy each day at the device's usual start, learned from the baseline year's device log (each replicate draws
    a start from that log and one meter error within SUBMETER_ACCURACY). The adjusted baseline is the site meter with
    the device's actual profile replaced by the counterfactual one; both are billed with the tariff engine.

    Key assumption (stated, not tested here): nothing else at the site changes because the device moved. In the
    simulation it holds by construction (both twins share the rest of the load), so Option B recovers the simulated
    truth up to the start spread and meter error; a pilot must check it."""
    job = sim.get("job")
    if job is None:
        return None
    cfg, tv, cd, unit = sim["cfg"], sim["tariff"], sim["contract_demand"], sim["contract_unit"]
    opts = dict(sim.get("bill_options") or dict(pf=cfg.pf), consumption_provenance="SIMULATED_EXECUTION")
    iv = sim["intervals"]
    pre, rep = iv[iv.period == "pre"], iv[iv.period == "report"]
    Dp, Dr = len(pre) // N, len(rep) // N
    kw = float(job["kw"])
    bj = np.nan_to_num(pre["baseline_job_kw"].to_numpy().reshape(Dp, N))
    on = bj.max(axis=1) > 0.5 * kw
    starts = np.argmax(bj[on] > 0.5 * kw, axis=1) if on.any() else np.array([int(round(float(job["baseline_start_h"]) * 4))])
    mj = np.nan_to_num(rep["managed_job_kw"].to_numpy().reshape(Dr, N))
    gross = rep["managed_kw"].to_numpy().reshape(Dr, N)
    pv = rep["pv_kw"].to_numpy().reshape(Dr, N)
    meter = rep["managed_import_kw"].to_numpy().reshape(Dr, N)
    e_day = mj.sum(axis=1) * DT
    ran = e_day > 0.5 * kw * DT
    ts = rep["ts"].to_numpy()
    hist = sim["pre_history_billing_demand"]
    bm = _bills(ts, meter, tv, cd, unit, hist, opts)
    rng = np.random.default_rng(seed)

    def counterfactual(start_idx):
        cf = np.zeros_like(mj)
        for d in np.where(ran)[0]:
            left, k = e_day[d], int(start_idx[d])
            while left > 1e-9 and k < N:
                take = min(kw * DT, left)
                cf[d, k] = take / DT
                left -= take
                k += 1
        return cf

    sav = np.empty((n_boot, len(bm), len(LINES) + 1))
    for r in range(n_boot):
        eps = rng.uniform(-SUBMETER_ACCURACY, SUBMETER_ACCURACY)
        cf = counterfactual(rng.choice(starts, size=Dr))
        adj = np.clip(gross - mj * (1 + eps) + cf * (1 + eps) - pv, 0, None)
        for k, (b0, b1) in enumerate(zip(_bills(ts, adj, tv, cd, unit, hist, opts), bm)):
            l0, l1 = _lines(b0), _lines(b1)
            sav[r, k] = [l0[c] - l1[c] for c in (*LINES, "total")]
    ann = sav.sum(axis=1)
    q = {k: float(v) for k, v in _q(ann[:, -1]).items()}
    true_total = float(sum(b0.total_inr - b1.total_inr for b0, b1 in zip(sim["bills_baseline"], sim["bills_managed"])))
    sh = np.bincount(starts, minlength=N)
    return dict(
        method="IPMVP Option B (retrofit isolation): the device's own meter, usual start from the baseline-year device log",
        total_inr=q,
        by_line_inr={c: {k: float(v) for k, v in _q(ann[:, i]).items()} for i, c in enumerate(LINES) if np.abs(ann[:, i]).max() > 0.5},
        monthly_p50_inr=[float(x) for x in np.median(sav[:, :, -1], axis=0)],
        device=dict(asset_id=job.get("asset_id"), name=job.get("name"), kw=kw,
                    baseline_days_with_run=int(on.sum()), reporting_days_with_run=int(ran.sum()),
                    usual_start_h={f"{i / 4:.2f}": int(n) for i, n in enumerate(sh) if n},
                    reporting_device_kwh=float(e_day.sum())),
        meter_accuracy=SUBMETER_ACCURACY, replicates=n_boot, seed=seed,
        true_inside=bool(q["p10"] - 0.5 <= true_total <= q["p90"] + 0.5),
        assumption=("nothing else at the site changes because the device moved (no interactive effect); true by "
                    "construction in this simulation, to be checked in a pilot"),
        note=("In the simulation Option B recovers the simulated truth by construction: the two twins share the rest of "
              "the load, so the range shows only the spread of the device's usual start and its meter error. It shows "
              "the verification a pilot would run on the charger's or line's own meter; it is not independent evidence."))


def warnings(a: dict) -> list:
    """Warnings a pilot could raise from its own data: placebo coverage, and a measure smaller than the whole-meter
    model's year-to-year error (judged against the device-meter estimate where there is one)."""
    out, pl = [], a["placebo"]
    if pl["months_with_zero_inside"] < COVERAGE_MIN:
        out.append(f"whole-meter ranges too narrow: only {pl['months_with_zero_inside']} of {pl['months']} monthly placebo "
                   f"ranges contain zero (about 10 expected for honest 80 % ranges); do not read the whole-meter range as "
                   "a guarantee")
    ob = a.get("option_b")
    if ob is not None:
        half = (pl["annual_inr"]["p90"] - pl["annual_inr"]["p10"]) / 2
        if abs(ob["total_inr"]["p50"]) < half:
            out.append(f"measure below whole-meter resolution: the device-meter estimate ({ob['total_inr']['p50']:,.0f} Rs) is "
                       f"smaller than half the annual placebo range ({half:,.0f} Rs); whole-meter M&V cannot verify it here")
    return out


def co2(monthly: pd.DataFrame, P: EP.ParamSet | None = None) -> dict:
    """Grid CO2 on the net import avoided over the year (avoided minus rebound; never on shifted energy); diesel CO2 on
    litres avoided (none: the backtest has no outages)."""
    P = P or EP.ParamSet.load()
    kwh = float(monthly.net_import_avoided_kwh.sum())
    g = {c: EM.GridEmissions(P, c) for c in ("low", "base", "high")}
    out = dict(net_import_avoided_kwh=kwh, grid_tco2={c: g[c].tco2(kwh) for c in g},
               grid_factor_tco2_mwh={c: g[c].ef for c in g}, method={c: g[c].method for c in g},
               diesel_litres_avoided=0.0, diesel_tco2=EM.dg_tco2(P, 0.0),
               diesel_factor_kg_l=P.get("P_EF_DG", "EMISSION_FACTOR"),
               shifted_kwh_not_counted=float(monthly.shifted_kwh.sum()),
               note=("CO2 is counted only on energy not drawn from the grid over the year (avoided minus rebound), at the "
                     "CEA v21 weighted-average factor (BM / OM as low / high). Shifted energy carries no CO2 claim. "
                     "No diesel: the backtest simulates no outages."))
    if kwh < 0:
        out["note"] += " The managed year drew MORE energy than the baseline: this is extra CO2, not a saving."
    return out


def ledger(sim: dict, monthly: pd.DataFrame, run_folder: str) -> dict:
    """Bill changes as TRANSFER flows customer -> DISCOM (suryasetu/econ/flows.py), one per month and line item;
    transfers must reconcile to zero across the parties."""
    book = FL.FlowBook(f"WP5 backtest {sim['cfg'].site_id} {sim['cfg'].start}..{sim['cfg'].end}",
                       "baseline twin (usual control, no SuryaSetu)")
    for _, r in monthly.iterrows():
        for c in LINES:
            v = -float(r[f"true_saving_{c}_inr"])
            if abs(v) < 0.005:
                continue
            book.transfer(f"BILL-{r.month}-{c}", "CUSTOMER_SITES", "DISCOM", "retail_bill", FL.amt(v),
                          dict(quantity=float(r.managed_import_kwh - r.baseline_import_kwh), unit="kWh import change",
                               source=f"{run_folder}/monthly.csv", key=f"{r.month}-{c}"),
                          [sim["tariff"].id], "MODELLED", "REPRESENTATIVE_YEAR",
                          notes=f"bill line '{c}': managed minus baseline (negative = the {sim.get('noun', 'mall')} pays less)")
    checks = [RC.transfer_conservation(book.flows)]
    cust = sum(FL.party_ledger(book.flows, "CUSTOMER_SITES").values())
    disc = sum(FL.party_ledger(book.flows, "DISCOM").values())
    want = -float(monthly.true_saving_inr.sum())
    checks.append(RC.chk("customer ledger = minus the bill saving", cust - want, 1e-6, abs(cust - want) <= 1e-6))
    checks.append(RC.chk("DISCOM ledger = the bill saving (revenue not collected)", disc + want, 1e-6, abs(disc + want) <= 1e-6))
    return dict(flows=book.to_json(), checks=checks, ok=all(c["ok"] for c in checks),
                customer_net_cost_inr=cust, discom_net_cost_inr=disc)


def discom_view(sim: dict) -> dict:
    """DISCOM procurement view (separate, labelled; never added to the mall's saving): the change in the mall's import
    valued at the IEX day-ahead market clearing price of the same 15-min block (REAL_PUBLIC), on days with prices."""
    from .. import realdata as RD
    noun = sim.get("noun", "mall")
    iv = sim["intervals"]
    r = iv[iv.period == "report"]
    try:
        P = RD.iex_dam()
    except (FileNotFoundError, OSError) as e:
        return dict(available=False, note=f"IEX DAM prices not available: {e}")
    days = sorted(set(r.ts.dt.date))
    have = [d for d in days if pd.Timestamp(d) in P.index]
    book = FL.FlowBook("WP5 DISCOM procurement view", "baseline twin import")
    months = {}
    for d in have:
        x = r[r.ts.dt.date == d]
        dk = (x.managed_import_kw.to_numpy() - x.baseline_import_kw.to_numpy()) * DT
        price = P.loc[pd.Timestamp(d)].to_numpy(float)
        k = str(d)[:7]
        a = months.setdefault(k, dict(days=0, import_change_kwh=0.0, value_inr=0.0))
        a["days"] += 1
        a["import_change_kwh"] += float(dk.sum())
        a["value_inr"] += float((dk * price).sum())
    for k, a in sorted(months.items()):
        book.resource(f"PROC-{k}", "DISCOM", "energy_procurement", FL.amt(a["value_inr"]),
                      dict(quantity=a["import_change_kwh"], unit="kWh", source="IEX DAM MCP (data/external/iexinsider)", key=k),
                      ["IEX DAM MCP"], "CONDITIONAL", "REPRESENTATIVE_YEAR",
                      notes=f"change in the {noun}'s import x IEX DAM price; not the DISCOM's portfolio cost")
    return dict(available=bool(have), label=f"DISCOM procurement view (IEX DAM prices, REAL_PUBLIC) - not a saving to the {noun}",
                days_with_prices=len(have), days=len(days), first=str(have[0]) if have else None,
                last=str(have[-1]) if have else None, by_month=months,
                value_inr=float(sum(a["value_inr"] for a in months.values())), flows=book.to_json(),
                note=(f"Values the change in the {noun}'s grid import at the day-ahead market price of the same block, on days "
                      "the IEX dataset covers (it ends in September 2025). A DISCOM buys mostly under long-term contracts, "
                      "so this is an indicator of the timing value, not its procurement saving; losses are not included. "
                      f"Negative = the DISCOM would buy less or cheaper. Never added to the {noun}'s saving."))
