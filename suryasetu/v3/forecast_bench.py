"""
SuryaSetu V3 forecast benchmark: day-ahead (96 x 15-min) forecasts compared against simple baselines on real data,
with a chronological train / validation / test split and no leakage.

Series (all from data held locally; nothing synthetic is used as ground truth):
  household      84 real CEEW smart meters (Mathura 46, Bareilly 38), 2020, forecast per meter (pooled models)
  transformer    84-meter aggregate (sum of imputed meters) - a transformer-scale aggregate of REAL meters
  city_dt        Mathura and Bareilly aggregates separately (two DT-scale series)
  solar          PV output of 1 kWp modelled from REAL NASA POWER irradiance and temperature (Mathura 2020)
Not evaluated (no real interval data held): commercial, industrial and feeder series; F-2 feeder homes are repeated
copies of the same meters, so a separate feeder score would add no information.

Split by date: train 2020-01-08..2020-06-30, validation 2020-07-01..2020-08-31 (model selection), test
2020-09-01..2020-12-31 (reported). Every feature uses data from days strictly before the target day; imputation
statistics come from the training period only; the weather input is yesterday's observed temperature (no oracle).

Models: persistence (yesterday), seasonal naive (same weekday last week), 7-day moving average, ridge regression,
histogram gradient boosting, random forest. The selected model is the one with the lowest validation WAPE; a more
complex model is selected only if it beats every baseline on validation.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "v3" / "forecast_benchmark.json"
B = 96
TRAIN = ("2020-01-08", "2020-06-30")
VAL = ("2020-07-01", "2020-08-31")
TEST = ("2020-09-01", "2020-12-31")
MODELS = ["persistence", "seasonal_naive", "moving_average_7d", "ridge", "gradient_boosting", "random_forest"]
BASELINES = MODELS[:3]


def metrics(y, f):
    y, f = np.asarray(y, float).ravel(), np.asarray(f, float).ravel()
    m = np.isfinite(y) & np.isfinite(f)
    y, f = y[m], f[m]
    e = f - y
    return dict(mae=float(np.mean(np.abs(e))), rmse=float(np.sqrt(np.mean(e ** 2))),
                wape=float(np.sum(np.abs(e)) / max(np.sum(np.abs(y)), 1e-9)), bias=float(np.mean(e)), n=int(m.sum()))


def peak_error(Y, F):
    """Mean absolute % error of the daily peak (kW), days x 96 arrays."""
    ym, fm = np.nanmax(Y, axis=1), np.nanmax(F, axis=1)
    ok = np.isfinite(ym) & np.isfinite(fm) & (ym > 1e-6)
    return float(np.mean(np.abs(fm[ok] - ym[ok]) / ym[ok]))


def _days(dates, span):
    a, b = pd.Timestamp(span[0]), pd.Timestamp(span[1])
    return np.where((dates >= a) & (dates <= b))[0]


def _features(Y, T, dates, idx):
    """Rows (day d, block b) for day indices idx; only days < d are used."""
    rows = []
    for d in idx:
        lag1, lag7 = Y[d - 1], Y[d - 7]
        ma7 = np.nanmean(Y[d - 7:d], axis=0)
        t1 = T[d - 1]
        dow = dates[d].dayofweek
        X = np.column_stack([lag1, lag7, ma7, t1, np.full(B, np.nanmean(t1)), np.full(B, np.nanmax(Y[d - 1])),
                             np.arange(B), np.full(B, dow), np.full(B, dow >= 5),
                             np.sin(2 * np.pi * np.arange(B) / B), np.cos(2 * np.pi * np.arange(B) / B)])
        rows.append(X)
    return np.vstack(rows)


def _baselines(Y, idx):
    return dict(persistence=Y[idx - 1], seasonal_naive=Y[idx - 7],
                moving_average_7d=np.stack([np.nanmean(Y[d - 7:d], axis=0) for d in idx]))


def _ml(Ytr_list, Ttr_list, dates, tr, ev_sets, max_rows=120_000, seed=0):
    """Fit ridge / GBM / RF on training rows pooled over series; predict for each evaluation day set."""
    from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    Xs, ys = [], []
    for Y, T in zip(Ytr_list, Ttr_list):
        Xs.append(_features(Y, T, dates, tr))
        ys.append(Y[tr].ravel())
    X, y = np.vstack(Xs), np.concatenate(ys)
    ok = np.isfinite(y) & np.all(np.isfinite(X), axis=1)
    X, y = X[ok], y[ok]
    rng = np.random.default_rng(seed)
    if len(y) > max_rows:
        s = rng.choice(len(y), max_rows, replace=False)
        X, y = X[s], y[s]
    models = dict(ridge=make_pipeline(StandardScaler(), Ridge(alpha=10.0)),
                  gradient_boosting=HistGradientBoostingRegressor(max_iter=250, learning_rate=0.06, max_leaf_nodes=31,
                                                                  random_state=seed),
                  random_forest=RandomForestRegressor(n_estimators=80, max_depth=14, min_samples_leaf=20, n_jobs=2,
                                                      random_state=seed))
    for m in models.values():
        m.fit(X, y)
    out = {}
    for name, (Y, T, idx) in ev_sets.items():
        Xe = _features(Y, T, dates, idx)
        Xe = np.where(np.isfinite(Xe), Xe, 0.0)
        out[name] = {k: np.clip(m.predict(Xe), 0, None).reshape(len(idx), B) for k, m in models.items()}
    return out


def _impute(X, tr):
    """Fill missing readings with the meter's training-period mean for that block (training statistics only)."""
    mu = np.nanmean(X[tr], axis=0)                      # (96, meters)
    mu = np.where(np.isfinite(mu), mu, np.nanmean(X[tr]))
    return np.where(np.isfinite(X), X, mu[None, :, :])


def _evaluate(series_name, Y, T, dates, tr, va, te, label, pooled=None):
    """Y: days x 96 (one series) or list of such (pooled per-meter)."""
    single = not isinstance(Y, list)
    Ys = [Y] if single else Y
    Ts = [T] if single else T
    preds = _ml(Ys, Ts, dates, tr, {f"{i}:{s}": (Yi, Ti, idx) for i, (Yi, Ti) in enumerate(zip(Ys, Ts))
                                    for s, idx in (("val", va), ("test", te))})
    res = {}
    for split, idx in (("validation", va), ("test", te)):
        tag = "val" if split == "validation" else "test"
        res[split] = {}
        for m in MODELS:
            ys, fs = [], []
            for i, Yi in enumerate(Ys):
                f = _baselines(Yi, idx)[m] if m in BASELINES else preds[f"{i}:{tag}"][m]
                ys.append(Yi[idx])
                fs.append(f)
            Yc, Fc = np.concatenate(ys), np.concatenate(fs)
            r = metrics(Yc, Fc)
            r["peak_error"] = peak_error(Yc, Fc)
            res[split][m] = r
    best_base = min(BASELINES, key=lambda m: res["validation"][m]["wape"])
    best = min(MODELS, key=lambda m: res["validation"][m]["wape"])
    # prediction interval: validation residual quantiles by hour of day for the selected model, applied to test
    def fc(m, Yi, i, idx, tag):
        return _baselines(Yi, idx)[m] if m in BASELINES else preds[f"{i}:{tag}"][m]
    rv = np.concatenate([Yi[va] - fc(best, Yi, i, va, "val") for i, Yi in enumerate(Ys)])
    lo = np.nanquantile(rv, 0.1, axis=0)
    hi = np.nanquantile(rv, 0.9, axis=0)
    cov = []
    for i, Yi in enumerate(Ys):
        f = fc(best, Yi, i, te, "test")
        y = Yi[te]
        ok = np.isfinite(y)
        cov.append(((y >= f + lo) & (y <= f + hi))[ok].mean())
    example_day = int(te[len(te) // 2])
    Y0 = Ys[0]
    ex = dict(date=str(dates[example_day].date()), actual=np.round(Y0[example_day], 4).tolist(),
              forecast=np.round(fc(best, Y0, 0, np.array([example_day]), "test")[0] if best in BASELINES else
                                preds["0:test"][best][list(te).index(example_day)], 4).tolist(),
              persistence=np.round(Y0[example_day - 1], 4).tolist())
    ex["p10"] = np.round(np.asarray(ex["forecast"]) + lo, 4).tolist()
    ex["p90"] = np.round(np.asarray(ex["forecast"]) + hi, 4).tolist()
    gain = 1 - res["validation"][best]["wape"] / res["validation"][best_base]["wape"]
    return dict(series=series_name, label=label, n_series=len(Ys), metrics=res, selected=best,
                best_baseline=best_base, validation_gain_vs_best_baseline=float(gain),
                test_gain_vs_best_baseline=float(1 - res["test"][best]["wape"] / res["test"][best_base]["wape"]),
                interval=dict(nominal=0.8, test_coverage=float(np.mean(cov)), method="validation residual quantiles "
                              "(10th/90th) by block, selected model"), example=ex)


def run(save=True) -> dict:
    t0 = time.time()
    from ..platform.forecasting import load_meter_matrix
    X, dates, cities, temp, temps = load_meter_matrix(2020)
    tr, va, te = (_days(dates, s) for s in (TRAIN, VAL, TEST))
    Xi = _impute(X, tr)
    out = dict(label="Day-ahead forecast benchmark on real data held locally. Chronological split: train "
                     f"{TRAIN[0]}..{TRAIN[1]}, validation {VAL[0]}..{VAL[1]} (selection), test {TEST[0]}..{TEST[1]} "
                     "(reported). Features use only days before the target day; weather input = yesterday's observed "
                     "temperature (no oracle).", models=MODELS, baselines=BASELINES, split=dict(train=TRAIN, val=VAL,
                     test=TEST), series={})
    # transformer-scale aggregate of all 84 meters
    agg = Xi.sum(axis=2)
    out["series"]["transformer"] = _evaluate("transformer", agg, temp, dates, tr, va, te,
                                             "84 real meters summed (transformer-scale aggregate), kW")
    for c in ("Mathura", "Bareilly"):
        out["series"][f"dt_{c.lower()}"] = _evaluate(f"dt_{c.lower()}", Xi[:, :, cities == c].sum(axis=2), temps[c],
                                                     dates, tr, va, te, f"{c} meters summed ({int((cities == c).sum())} "
                                                     "homes), kW")
    # households: pooled models over meters (raw targets keep NaN so missing readings are never scored)
    meters = [np.where(np.isfinite(X[:, :, m]), X[:, :, m], np.nan) for m in range(X.shape[2])]
    feats = [Xi[:, :, m] for m in range(X.shape[2])]
    out["series"]["household"] = _evaluate_households(meters, feats, [temps[c] for c in cities], dates, tr, va, te)
    # solar: 1 kWp from real irradiance
    from ..platform.solar import pv_ac_kw
    from ..realdata import weather
    w = weather("Mathura", 2020)
    nd = len(dates)
    ghi = w["ghi"].values[:nd * B].reshape(nd, B)
    tt = w["temp_air"].values[:nd * B].reshape(nd, B)
    pv = np.stack([pv_ac_kw(ghi[d], tt[d], dates[d].dayofyear, 1.0, 27.49, 77.67) for d in range(nd)])
    out["series"]["solar"] = _evaluate("solar", pv, tt, dates, tr, va, te,
                                       "1 kWp PV modelled from REAL NASA POWER irradiance, Mathura, kW (no NWP archive: "
                                       "day-ahead without a weather forecast)")
    out["not_evaluated"] = dict(commercial="no real commercial interval data held (I-BLEND identified as candidate, SR03)",
                                industrial="no real industrial interval data held; models use production schedules",
                                feeder="F-2 feeder homes are repeated copies of the same 84 meters: no independent score")
    out["runtime_s"] = round(time.time() - t0, 1)
    if save:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    return out


def _evaluate_households(meters, feats, temps, dates, tr, va, te):
    """Per-meter forecasts with pooled ML models: features from the imputed history, scoring on raw readings."""
    preds = _ml(feats, temps, dates, tr, {f"{i}:{s}": (Fi, Ti, idx) for i, (Fi, Ti) in enumerate(zip(feats, temps))
                                          for s, idx in (("val", va), ("test", te))}, max_rows=150_000)
    res = {}
    for split, idx, tag in (("validation", va, "val"), ("test", te, "test")):
        res[split] = {}
        for m in MODELS:
            ys, fs = [], []
            for i, (Yi, Fi) in enumerate(zip(meters, feats)):
                f = _baselines(Fi, idx)[m] if m in BASELINES else preds[f"{i}:{tag}"][m]
                ys.append(Yi[idx])
                fs.append(f)
            Yc, Fc = np.concatenate(ys), np.concatenate(fs)
            r = metrics(Yc, Fc)
            r["peak_error"] = peak_error(np.where(np.isfinite(Yc), Yc, np.nan), Fc)
            res[split][m] = r
    best_base = min(BASELINES, key=lambda m: res["validation"][m]["wape"])
    best = min(MODELS, key=lambda m: res["validation"][m]["wape"])
    return dict(series="household", label="84 real CEEW meters, each forecast separately (pooled models); missing "
                "readings never scored", n_series=len(meters), metrics=res, selected=best, best_baseline=best_base,
                validation_gain_vs_best_baseline=float(1 - res["validation"][best]["wape"] /
                                                       res["validation"][best_base]["wape"]),
                test_gain_vs_best_baseline=float(1 - res["test"][best]["wape"] / res["test"][best_base]["wape"]))


if __name__ == "__main__":
    r = run()
    for k, v in r["series"].items():
        print(k, v["selected"], "vs", v["best_baseline"], round(v["test_gain_vs_best_baseline"], 3),
              {m: round(v["metrics"]["test"][m]["wape"], 3) for m in MODELS})
