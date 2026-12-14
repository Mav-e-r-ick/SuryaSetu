"""
Day-ahead forecast backtest on a REAL feeder: the 38 Mathura homes summed (a "virtual DT meter"),
NASA POWER weather, rolling-origin by month. Same model family as suryasetu/forecast.py.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

Q = (0.1, 0.5, 0.9)


def _feat(day_load_prev, day_load_prev7, temp, ghi, dow, week_mean=None, temp_prev=None):
    b = np.arange(96)
    ang = 2 * np.pi * b / 96
    wm = week_mean if week_mean is not None else day_load_prev
    tp = temp_prev if temp_prev is not None else temp
    return np.column_stack([b, np.sin(ang), np.cos(ang), temp, ghi, np.full(96, temp.max()), np.full(96, temp.mean()),
                            np.full(96, dow), day_load_prev, day_load_prev7, wm, np.full(96, wm.mean()),
                            np.full(96, day_load_prev.mean()), temp - tp, np.full(96, temp.max() - tp.max())])


def backtest(load: pd.Series, w: pd.DataFrame, first_test_month=6, weather_error=True, seed=5):
    """Red-team H4: the target day's weather is a FORECAST, not the measured value: temperature + N(0, 1 K) and
    irradiance x N(1, 0.1), the typical error of a day-ahead weather forecast."""
    import lightgbm as lgb
    days = sorted(set(load.index.date))
    L = load.to_numpy().reshape(-1, 96)
    T = w.temp_air.to_numpy().reshape(-1, 96)
    G = w.ghi.to_numpy().reshape(-1, 96)
    if weather_error:
        rng = np.random.default_rng(seed)
        Tf = T + rng.normal(0, 1.0, (T.shape[0], 1))
        Gf = G * np.clip(rng.normal(1.0, 0.1, (G.shape[0], 1)), 0.5, 1.5)
    else:
        Tf, Gf = T, G
    X, Y, D = [], [], []
    for i in range(7, len(days)):
        X.append(_feat(L[i - 1], L[i - 7], Tf[i], Gf[i], pd.Timestamp(days[i]).dayofweek,
                       L[i - 7:i].mean(axis=0), T[i - 1]))
        Y.append(L[i])
        D.append(pd.Timestamp(days[i]))
    X, Y = np.array(X), np.array(Y)
    out = []
    months = sorted(set((d.year, d.month) for d in D))
    for (yy, mm) in months:
        if mm < first_test_month:
            continue
        test = [k for k, d in enumerate(D) if (d.year, d.month) == (yy, mm)]
        train = [k for k, d in enumerate(D) if d < pd.Timestamp(yy, mm, 1)]
        if len(train) < 60:
            continue
        cal = train[-14:]
        fit = train[:-14]
        models = {}
        for q in Q:
            m = lgb.LGBMRegressor(objective="quantile", alpha=q, n_estimators=300, learning_rate=0.05,
                                  num_leaves=31, min_child_samples=20, verbose=-1)
            m.fit(X[fit].reshape(-1, X.shape[2]), Y[fit].reshape(-1))
            models[q] = m
        # split-conformal widening on the last 14 training days
        pc = {q: models[q].predict(X[cal].reshape(-1, X.shape[2])) for q in Q}
        yc = Y[cal].reshape(-1)
        e = np.maximum(pc[0.1] - yc, yc - pc[0.9])
        widen = max(float(np.quantile(e, 0.8)), 0.0)
        for k in test:
            p = {q: models[q].predict(X[k]) for q in Q}
            lo, mid, hi = np.minimum(p[0.1], p[0.5]) - widen, p[0.5], np.maximum(p[0.9], p[0.5]) + widen
            y = Y[k]
            if (y <= 0).mean() > 0.2 or y.mean() < 0.3 * np.median(Y[train].mean(axis=1)):
                continue                      # day with missing meter data
            out.append(dict(date=str(D[k].date()), peak_true=float(y.max()), peak_p50=float(mid.max()),
                            abs_err=float(np.abs(y - mid).sum()), load=float(y.sum()),
                            mape=float(np.mean(np.abs(y - mid)) / max(y.mean(), 1e-6) * 100),
                            cover=float(((y >= lo) & (y <= hi)).mean()),
                            peak_block_true=int(y.argmax()), peak_block_p50=int(mid.argmax())))
    r = pd.DataFrame(out)
    return dict(
        test_days=int(len(r)),
        wape_pct=float(r.abs_err.sum() / r.load.sum() * 100),
        daily_peak_mape_pct=float((np.abs(r.peak_true - r.peak_p50) / r.peak_true).mean() * 100),
        p10_p90_coverage_pct=float(r.cover.mean() * 100),
        peak_time_within_1h_pct=float((np.abs(r.peak_block_true - r.peak_block_p50) <= 4).mean() * 100),
        by_month=r.assign(m=pd.to_datetime(r.date).dt.month).groupby("m").agg(
            abs_err=("abs_err", "sum"), load=("load", "sum"), cover=("cover", "mean")).assign(
            wape=lambda x: x.abs_err / x.load).drop(columns=["abs_err", "load"]).round(3).to_dict(orient="index"),
    )
