"""
Next-day solar and demand forecasting, with chronological validation on the real data the repository uses.

Demand (per household meter and summed to the transformer)
  BASELINE-1  persistence: yesterday's 96-interval profile
  BASELINE-2  7-day mean: mean of the previous seven days, interval by interval
  SURYASETU   pooled ridge regression on scaled load (each meter divided by its own training-period mean):
              block-of-day one-hot + yesterday + 7-day mean + same weekday last week + weekend flag + temperature
              FORECAST (yesterday's temperature at the same interval: deployable, no future weather is used)

Solar (per kWp, from irradiance)
  BASELINE-1  persistence: yesterday's irradiance
  BASELINE-2  3-day mean irradiance
  SURYASETU   ridge blend of yesterday, the 3-day mean and a clear-sky profile scaled by yesterday's clearness
  Truth: PV output computed from the ACTUAL NASA POWER irradiance with the same PV model. No measured rooftop PV
  series exists in the repository, so solar validation measures irradiance-forecast error only (labelled).

Splits (chronological, no shuffling, no leakage): train 8 Jan - 31 Jul 2020, validation 1 Aug - 30 Sep, test
1 Oct - 31 Dec. Hyper-parameters are chosen on validation only; test is touched once. Every feature for day d uses
data from day d-1 or earlier. 2020 includes the COVID-19 lockdown (25 Mar - 31 May): left in training (a real
disturbance), stated as a limitation.

Uncertainty: empirical residual quantiles per hour of day from the validation split give P10 / P90 for the test
split; coverage is reported. For the transformer two propagation methods are compared: independent summation of
household bands (understates aggregate uncertainty when errors are correlated) and empirical aggregate residuals.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import solar as S

BLOCKS = 96
DT_H = 0.25
SPLITS = dict(train=("2020-01-08", "2020-07-31"), validation=("2020-08-01", "2020-09-30"),
              test=("2020-10-01", "2020-12-31"))
CITY_LATLON = {"Mathura": (27.49, 77.67), "Bareilly": (28.37, 79.43)}
OUT = Path(__file__).resolve().parents[2] / "results" / "platform"


# ---------------------------------------------------------------------------------------------- metrics
def metrics(y, f) -> dict:
    y, f = np.asarray(y, float), np.asarray(f, float)
    m = np.isfinite(y) & np.isfinite(f)
    y, f = y[m], f[m]
    if not len(y):
        return dict(n=0)
    e = f - y
    out = dict(n=int(len(y)), mae=float(np.abs(e).mean()), rmse=float(np.sqrt((e ** 2).mean())),
               wape_pct=float(100 * np.abs(e).sum() / np.abs(y).sum()) if np.abs(y).sum() > 0 else None,
               bias=float(e.mean()), bias_pct=float(100 * e.sum() / y.sum()) if y.sum() > 0 else None)
    big = np.abs(y) > 0.1 * np.abs(y).mean()            # MAPE only where the actual is not near zero
    out["mape_pct"] = float(100 * np.mean(np.abs(e[big] / y[big]))) if big.sum() > 0.5 * len(y) else None
    return out


def pinball(y, q, tau) -> float:
    y, q = np.asarray(y, float), np.asarray(q, float)
    m = np.isfinite(y) & np.isfinite(q)
    d = y[m] - q[m]
    return float(np.mean(np.maximum(tau * d, (tau - 1) * d)))


# ---------------------------------------------------------------------------------------------- demand
def _features(X: np.ndarray, temp: np.ndarray, dates: pd.DatetimeIndex, d: int):
    """Feature arrays for day d of every meter (X: days x 96 x meters, scaled). Uses days < d only."""
    with np.errstate(all="ignore"):
        m7 = np.nanmean(X[d - 7:d], axis=0)
        md7 = np.nanmedian(X[d - 7:d], axis=0)
    y1, w7 = X[d - 1], X[d - 7]
    tm7 = temp[d - 7:d].mean(0)
    dt1 = np.repeat((temp[d - 1] - tm7)[:, None], X.shape[2], axis=1)
    wk = float(dates[d].dayofweek >= 5)
    blk = np.repeat(np.arange(X.shape[1])[:, None], X.shape[2], axis=1)
    return dict(m7=m7, md7=md7, y1=y1, w7=w7, dt1=dt1, wk=wk, blk=blk)


def _design(f):
    n = f["m7"].size
    b = f["blk"].ravel()                     # no intercepts: they would learn the training season's load trend
    eve = ((b >= 64) & (b < 92)).astype(float)
    aft = ((b >= 48) & (b < 64)).astype(float)
    m7 = f["m7"].ravel()
    cols = [(f["y1"].ravel() - m7)[:, None], (f["w7"].ravel() - m7)[:, None], (f["md7"].ravel() - m7)[:, None],
            np.full((n, 1), f["wk"]), (f["dt1"].ravel() * eve)[:, None] / 5, (f["dt1"].ravel() * aft)[:, None] / 5,
            (f["dt1"].ravel() * m7)[:, None] / 5]
    return np.hstack(cols)


class RidgeDemand:
    """Pooled ridge that CORRECTS the seven-day mean: y = mean7 + f(recent deviations, weekday, temperature change).
    Modelling the deviation (not the level) keeps the model unbiased when the season changes."""

    def __init__(self, alpha: float = 10.0):
        self.alpha = alpha

    def fit(self, X, temp, dates, d0, d1):
        A, b = [], []
        for d in range(max(d0, 7), d1):
            f = _features(X, temp, dates, d)
            D = _design(f)
            y = (X[d] - f["m7"]).ravel()
            ok = np.isfinite(y) & np.isfinite(D).all(axis=1)
            A.append(D[ok])
            b.append(y[ok])
        A, b = np.vstack(A), np.concatenate(b)
        self.w = np.linalg.solve(A.T @ A + self.alpha * np.eye(A.shape[1]), A.T @ b)
        return self

    def predict(self, X, temp, dates, d):
        f = _features(X, temp, dates, d)
        D = np.nan_to_num(_design(f), nan=0.0)
        return np.clip(f["m7"] + (D @ self.w).reshape(f["m7"].shape), 0, None)


def load_meter_matrix(year: int = 2020):
    """(days, 96, meters) kW with NaN for missing readings (raw, not imputed), dates, city per meter, temperature."""
    from ..realdata import ceew_city, weather
    arrs, cities, temps = [], [], {}
    for c in ("Mathura", "Bareilly"):
        p = ceew_city(c, f"{year}-01-01", f"{year + 1}-01-01")
        nd = len(p) // BLOCKS
        arrs.append(p.values[:nd * BLOCKS].reshape(nd, BLOCKS, -1))
        cities += [c] * p.shape[1]
        w = weather(c, year)
        temps[c] = w["temp_air"].values[:nd * BLOCKS].reshape(nd, BLOCKS)
    X = np.concatenate(arrs, axis=2).astype(float)
    dates = pd.date_range(f"{year}-01-01", periods=X.shape[0], freq="D")
    temp = (temps["Mathura"] + temps["Bareilly"]) / 2           # pooled model: mean of the two cities
    return X, dates, np.array(cities), temp, temps


def _idx(dates, a, b):
    return int(np.searchsorted(dates, pd.Timestamp(a))), int(np.searchsorted(dates, pd.Timestamp(b))) + 1


def validate_demand(alphas=(1.0, 10.0, 100.0)) -> dict:
    X, dates, cities, temp, _ = load_meter_matrix()
    tr, va, te = (_idx(dates, *SPLITS[k]) for k in ("train", "validation", "test"))
    scale = np.nanmean(X[tr[0]:tr[1]], axis=(0, 1))
    scale[~np.isfinite(scale) | (scale <= 0)] = np.nan
    Xs = X / scale
    best, rows = None, []
    for a in alphas:
        m = RidgeDemand(a).fit(Xs, temp, dates, *tr)
        P = np.stack([m.predict(Xs, temp, dates, d) for d in range(*va)]) * scale
        r = metrics(X[va[0]:va[1]], P)
        rows.append(dict(alpha=a, validation_mae_kw=r["mae"]))
        if best is None or r["mae"] < best[1]:
            best = (a, r["mae"], m)
    alpha, _, model = best
    model = RidgeDemand(alpha).fit(Xs, temp, dates, tr[0], va[1])       # refit on train + validation
    # residual bands from validation (model fitted on train only, so validation residuals are out-of-sample)
    m_tr = RidgeDemand(alpha).fit(Xs, temp, dates, *tr)
    Pv = np.stack([m_tr.predict(Xs, temp, dates, d) for d in range(*va)]) * scale
    Yv = X[va[0]:va[1]]
    hour = np.arange(BLOCKS) // 4
    rel = (Yv - Pv)
    q10 = np.array([np.nanquantile(rel[:, hour == h, :], 0.1) for h in range(24)])
    q90 = np.array([np.nanquantile(rel[:, hour == h, :], 0.9) for h in range(24)])
    agg_rel = (np.nansum(Yv, axis=2) - np.nansum(Pv, axis=2)) / np.maximum(np.nansum(Pv, axis=2), 1e-6)  # relative
    aq10 = np.array([np.nanquantile(agg_rel[:, hour == h], 0.1) for h in range(24)])
    aq90 = np.array([np.nanquantile(agg_rel[:, hour == h], 0.9) for h in range(24)])
    # test
    Yt = X[te[0]:te[1]]
    days = range(*te)
    with np.errstate(all="ignore"):
        P = {"persistence": np.stack([X[d - 1] for d in days]),
             "mean7": np.stack([np.nanmean(X[d - 7:d], axis=0) for d in days]),
             "median7": np.stack([np.nanmedian(X[d - 7:d], axis=0) for d in days]),
         "suryasetu_ridge": np.stack([model.predict(Xs, temp, dates, d) for d in days]) * scale}
    res = {"household": {}, "transformer_84_meters": {}}
    for k, p in P.items():
        res["household"][k] = metrics(Yt, p)
        mask = np.isfinite(Yt)                        # aggregate over the meters that reported
        res["transformer_84_meters"][k] = metrics(np.where(mask, Yt, 0).sum(2), np.where(mask, p, 0).sum(2))
    p50 = P["suryasetu_ridge"]
    lo, hi = p50 + q10[hour][None, :, None], p50 + q90[hour][None, :, None]
    cov = float(np.nanmean((Yt >= lo) & (Yt <= hi)))
    mask = np.isfinite(Yt)
    Ya, Pa = np.where(mask, Yt, 0).sum(2), np.where(mask, p50, 0).sum(2)
    half_lo = np.sqrt((np.where(mask, (q10[hour][None, :, None]) ** 2, 0)).sum(2))
    half_hi = np.sqrt((np.where(mask, (q90[hour][None, :, None]) ** 2, 0)).sum(2))
    cov_indep = float(np.mean((Ya >= Pa - half_lo) & (Ya <= Pa + half_hi)))
    cov_emp = float(np.mean((Ya >= Pa * (1 + aq10[hour][None, :])) & (Ya <= Pa * (1 + aq90[hour][None, :]))))
    skill = {lvl: 1 - res[lvl]["suryasetu_ridge"]["mae"] / min(res[lvl][k]["mae"] for k in
                                                               ("persistence", "mean7", "median7"))
             for lvl in ("household", "transformer_84_meters")}
    # model selection rule used by the product: per level, the lowest VALIDATION MAE among all candidates
    with np.errstate(all="ignore"):
        Vc = {"persistence": np.stack([X[d - 1] for d in range(*va)]),
              "mean7": np.stack([np.nanmean(X[d - 7:d], axis=0) for d in range(*va)]),
              "median7": np.stack([np.nanmedian(X[d - 7:d], axis=0) for d in range(*va)]), "suryasetu_ridge": Pv}
    mv_ = np.isfinite(Yv)
    sel = {"household": min(Vc, key=lambda k: metrics(Yv, Vc[k])["mae"]),
           "transformer_84_meters": min(Vc, key=lambda k: metrics(np.where(mv_, Yv, 0).sum(2),
                                                                     np.where(mv_, Vc[k], 0).sum(2))["mae"])}
    return dict(target="15-min household demand (kW), CEEW smart meters (MEASURED), 84 meters",
                splits=SPLITS, alpha_search=rows, alpha=alpha,
                test=res, mae_skill_vs_best_baseline=skill, selected_on_validation=sel,
                intervals=dict(household_p10_p90_coverage=cov, nominal=0.8,
                               transformer_independent_sum_coverage=cov_indep,
                               transformer_empirical_aggregate_coverage=cov_emp,
                               aggregate_band_basis="relative residual of the aggregate (validation split)",
                               note="independent summation ignores error correlation between homes"),
                bands=dict(hour_q10=q10.tolist(), hour_q90=q90.tolist(), agg_hour_q10=aq10.tolist(),
                           agg_hour_q90=aq90.tolist()),
                leakage_controls=["features use day d-1 or earlier only", "temperature forecast = yesterday's "
                                  "temperature (no future weather)", "per-meter scale from the training split only",
                                  "alpha chosen on validation; test evaluated once"],
                missing_data="raw meter readings with gaps left as NaN; metrics skip missing actuals"), model, scale


# ---------------------------------------------------------------------------------------------- solar
def clear_sky_ghi(doy, lat, lon, n=BLOCKS):
    cz, *_ = S.solar_geometry(doy, lat, lon, n)
    return np.where(cz > 0, 1098.0 * cz * np.exp(-0.057 / np.maximum(cz, 0.05)), 0.0)   # Haurwitz-type model


def validate_solar(city="Mathura", year=2020) -> dict:
    from ..realdata import weather
    lat, lon = CITY_LATLON[city]
    w = weather(city, year)
    nd = len(w) // BLOCKS
    G = w["ghi"].values[:nd * BLOCKS].reshape(nd, BLOCKS)
    T = w["temp_air"].values[:nd * BLOCKS].reshape(nd, BLOCKS)
    dates = pd.date_range(f"{year}-01-01", periods=nd, freq="D")
    cs = np.stack([clear_sky_ghi(d.dayofyear, lat, lon) for d in dates])
    kt = G.sum(1) / np.maximum(cs.sum(1), 1)
    pv = lambda g, t, d: S.pv_ac_kw(g, t, dates[d].dayofyear, 1.0, lat, lon)
    truth = np.stack([pv(G[d], T[d], d) for d in range(nd)])
    tr, va, te = (_idx(dates, *SPLITS[k]) for k in ("train", "validation", "test"))

    def feats(d):
        return np.stack([G[d - 1], G[d - 3:d].mean(0), cs[d] * kt[d - 1]], axis=1)

    A = np.vstack([feats(d) for d in range(tr[0], tr[1])])
    b = np.concatenate([G[d] for d in range(tr[0], tr[1])])
    w_ = np.linalg.solve(A.T @ A + 1e-3 * np.eye(3), A.T @ b)
    days = range(*te)
    fc = {"persistence": [G[d - 1] for d in days], "mean3": [G[d - 3:d].mean(0) for d in days],
          "suryasetu_blend": [np.clip(feats(d) @ w_, 0, None) for d in days]}
    res = {}
    for k, gl in fc.items():
        p = np.stack([pv(g, T[d - 1], d) for g, d in zip(gl, days)])
        res[k] = metrics(truth[te[0]:te[1]], p)
        res[k]["daily_energy"] = metrics(truth[te[0]:te[1]].sum(1) * DT_H, p.sum(1) * DT_H)
    vdays = range(*va)
    pv_v = np.stack([pv(np.clip(feats(d) @ w_, 0, None), T[d - 1], d) for d in vdays])
    rel = truth[va[0]:va[1]] - pv_v
    hour = np.arange(BLOCKS) // 4
    q10 = np.array([np.quantile(rel[:, hour == h], 0.1) for h in range(24)])
    q90 = np.array([np.quantile(rel[:, hour == h], 0.9) for h in range(24)])
    p50 = np.stack([pv(g, T[d - 1], d) for g, d in zip(fc["suryasetu_blend"], days)])
    yt = truth[te[0]:te[1]]
    lo, hi = np.clip(p50 + q10[hour], 0, None), p50 + q90[hour]
    day_mask = p50 > 0.01
    cov = float(np.mean(((yt >= lo - 1e-9) & (yt <= hi + 1e-9))[day_mask]))
    return dict(target=f"rooftop PV AC output per kWp, {city} (MODELLED from NASA POWER irradiance)",
                truth_label="MODELLED (PV model on actual irradiance; no measured PV series available)",
                weights=dict(zip(["yesterday", "mean3", "clearsky_x_yesterday_kt"], w_.tolist())),
                test=res, interval_coverage_daylight=cov, nominal=0.8,
                bands=dict(hour_q10=q10.tolist(), hour_q90=q90.tolist()), splits=SPLITS)


def run_validation(save=True) -> dict:
    t0 = time.time()
    dem, _, _ = validate_demand()
    sol = validate_solar()
    out = dict(generated=time.strftime("%Y-%m-%d %H:%M"), demand=dem, solar=sol, runtime_s=round(time.time() - t0, 1))
    if save:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "forecast_validation.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


# ---------------------------------------------------------------------------------------------- site next-day
def site_next_day(load_hist_kw: np.ndarray, pv_cfg: dict | None, weather_hist: dict, target: pd.Timestamp,
                  bands: dict | None = None, model_weights: dict | None = None) -> dict:
    """Next-day forecast for ONE site from its own history (days x 96 kW, most recent last).

    load: 0.5 x yesterday + 0.5 x 7-day mean (the two best simple predictors; the pooled ridge needs the fleet).
    PV:   blend of yesterday's / 3-day irradiance and clear sky, through the PV model for this array.
    Bands: hour-of-day residual quantiles from the validation run (scaled to the site's mean load)."""
    H = np.asarray(load_hist_kw, float)
    if H.ndim != 2 or H.shape[1] != BLOCKS or H.shape[0] < 1:
        raise ValueError("history must be days x 96")
    y1 = H[-1]
    m7 = np.nanmean(H[-7:], axis=0)
    load = np.nan_to_num(0.5 * y1 + 0.5 * m7, nan=float(np.nanmean(H)) if np.isfinite(H).any() else 0.0)
    hour = np.arange(BLOCKS) // 4
    scale = float(np.nanmean(H)) / 0.25 if np.isfinite(H).any() else 1.0   # validation residuals were for ~0.25 kW
    if bands:
        lo = np.clip(load + np.asarray(bands["hour_q10"])[hour] * scale, 0, None)
        hi = load + np.asarray(bands["hour_q90"])[hour] * scale
    else:
        lo, hi = load * 0.7, load * 1.3
    pv = dict(p10=np.zeros(BLOCKS), p50=np.zeros(BLOCKS), p90=np.zeros(BLOCKS))
    if pv_cfg and pv_cfg.get("kwp", 0) > 0:
        g = np.asarray(weather_hist["ghi"], float)          # days x 96
        t = np.asarray(weather_hist["temp"], float)
        lat, lon = pv_cfg["lat"], pv_cfg["lon"]
        cs = clear_sky_ghi(target.dayofyear, lat, lon)
        kt = g[-1].sum() / max(clear_sky_ghi((target - pd.Timedelta(days=1)).dayofyear, lat, lon).sum(), 1)
        wts = model_weights or dict(yesterday=0.45, mean3=0.35, clearsky_x_yesterday_kt=0.2)
        gf = np.clip(wts["yesterday"] * g[-1] + wts["mean3"] * g[-3:].mean(0) + wts["clearsky_x_yesterday_kt"] * cs * kt,
                     0, None)
        p50 = S.pv_ac_kw(gf, t[-1], target.dayofyear, pv_cfg["kwp"], lat, lon, pv_cfg.get("tilt", 20),
                         pv_cfg.get("azimuth", 180), shading=pv_cfg.get("shading", 0.0),
                         age_years=pv_cfg.get("age_years", 0.0))
        k = pv_cfg["kwp"]
        sb = (bands or {}).get("solar")
        if sb:
            p10 = np.clip(p50 + np.asarray(sb["hour_q10"])[hour] * k, 0, None)
            p90 = np.clip(p50 + np.asarray(sb["hour_q90"])[hour] * k, 0, k)
        else:
            p10, p90 = p50 * 0.6, np.minimum(p50 * 1.25, k)
        pv = dict(p10=p10, p50=p50, p90=p90)
    net50 = load - pv["p50"]
    surplus = np.clip(-net50, 0, None)
    return dict(target_date=str(target.date()), load=dict(p10=lo, p50=load, p90=hi), pv=pv,
                net_import_p50=np.clip(net50, 0, None), surplus_p50=surplus,
                expected_pv_kwh=float(pv["p50"].sum() * DT_H), expected_load_kwh=float(load.sum() * DT_H),
                expected_surplus_kwh=float(surplus.sum() * DT_H),
                self_consumption_opportunity_kwh=float(np.minimum(pv["p50"], load).sum() * DT_H),
                surplus_windows=windows(surplus > 0.05), evening_peak_block=int(np.argmax(load[64:92]) + 64),
                method="site model: 0.5 yesterday + 0.5 seven-day mean; PV blend through the PV model",
                label="MODELLED")


def windows(mask) -> list[list[int]]:
    out, s = [], None
    for i, m in enumerate(list(mask) + [False]):
        if m and s is None:
            s = i
        if not m and s is not None:
            out.append([s, i])
            s = None
    return out
