"""
Per-transformer day-ahead forecast across 96 blocks, with P10 / P50 / P90 bands.

Two targets are learned from the transformer's own history (15-minute RDSS meter reads):
  * uncontrolled  = household load SuryaSetu does not control, minus rooftop solar (what the optimiser plans around)
  * total         = the DT's total load if nobody shifts anything (used to raise the evening-overload risk flag)

Model: LightGBM quantile regression on block-of-day, weather forecast, weekday and last-day lags.
History is produced by the digital twin (56 summer days) until a DISCOM's MDM data is connected.
"""
from __future__ import annotations

import numpy as np

from .config import BLOCKS, Config
from .simulate import run_day
from .twin import day_inputs

QUANTILES = (0.1, 0.5, 0.9)


def history_weather(n_days, rng):
    """A warming April-May run of days for Jaipur-like weather (ASSUME)."""
    out = []
    for d in range(n_days):
        tmax = 37.5 + 5.0 * d / n_days + rng.normal(0, 1.2)
        tmin = tmax - rng.uniform(11, 13.5)
        cloud = float(np.clip(rng.beta(1.2, 6.0), 0, 0.7))
        out.append((tmax, tmin, cloud, (d % 7) in (5, 6)))
    return out


def generate_history(cfg: Config, homes, n_days=56, seed=2026, real_weather=None, prices=None):
    """real_weather: optional list of (temp[96], irr[96], weekend) for real days, used instead of synthetic weather."""
    rng = np.random.default_rng(seed)
    days = []
    if real_weather is not None:
        spec = [(float(t.max()), float(t.min()), 0.0, wk, t, ir) for t, ir, wk in real_weather]
    else:
        spec = [(a, b, c, d, None, None) for a, b, c, d in history_weather(n_days, rng)]
    for k, (tmax, tmin, cloud, wkend, tt, ii) in enumerate(spec):
        pr = prices[k] if prices is not None else None
        di = day_inputs(cfg, homes, rng, tmax, tmin, cloud, weekend=wkend, temp=tt, irr=ii, price=pr)
        base = run_day(cfg, homes, di, "baseline")
        days.append(dict(tmax=tmax, tmin=tmin, cloud=cloud, weekend=wkend, temp=di.temp, irr=di.irr,
                         price=di.price, uncontrolled=di.base_kw.sum(0) - di.solar_kw.sum(0),
                         total=base.net_kw))
    return days


def _features(temp, irr, tmax, weekend, lag_unc, lag_tot):
    b = np.arange(BLOCKS)
    ang = 2 * np.pi * b / BLOCKS
    return np.column_stack([b, np.sin(ang), np.cos(ang), temp, irr, np.full(BLOCKS, tmax),
                            np.full(BLOCKS, float(weekend)), lag_unc, lag_tot])


class DTForecaster:
    def __init__(self):
        self.models = {}
        self.widen = {}
        self._scores = {}

    def fit(self, days, calib_days=10, target_coverage=0.8):
        """Fit quantile models, then widen the P10-P90 band by split-conformal calibration (CQR)
        on the last `calib_days` so the band really covers ~80% of outcomes."""
        self.widen = {"uncontrolled": 0.0, "total": 0.0}
        if calib_days and len(days) > calib_days + 10:
            self._fit(days[:-calib_days])
            for i in range(len(days) - calib_days, len(days)):
                pr = self.predict(days[i]["temp"], days[i]["irr"], days[i]["tmax"], days[i]["weekend"], days[i - 1])
                for name in ("uncontrolled", "total"):
                    y = days[i][name]
                    e = np.maximum(pr[name]["p10"] - y, y - pr[name]["p90"])
                    self._scores.setdefault(name, []).extend(e.tolist())
            for name in ("uncontrolled", "total"):
                self.widen[name] = conformal_margin(self._scores[name], target_coverage)
        return self._fit(days)

    def _fit(self, days):
        X, Yu, Yt = [], [], []
        for i in range(1, len(days)):
            d, p = days[i], days[i - 1]
            X.append(_features(d["temp"], d["irr"], d["tmax"], d["weekend"], p["uncontrolled"], p["total"]))
            Yu.append(d["uncontrolled"])
            Yt.append(d["total"])
        X = np.vstack(X)
        for name, Y in (("uncontrolled", np.concatenate(Yu)), ("total", np.concatenate(Yt))):
            for q, m in fit_quantile_models(X, Y).items():
                self.models[(name, q)] = m
        return self

    def predict(self, temp_fc, irr_fc, tmax_fc, weekend, yesterday):
        X = _features(temp_fc, irr_fc, tmax_fc, weekend, yesterday["uncontrolled"], yesterday["total"])
        out = {}
        for name in ("uncontrolled", "total"):
            qs = np.array([self.models[(name, q)].predict(X) for q in QUANTILES])
            qs.sort(axis=0)                           # no quantile crossing
            w = getattr(self, "widen", {}).get(name, 0.0)
            qs[0] -= w
            qs[2] += w
            out[name] = {f"p{int(q * 100)}": qs[i] for i, q in enumerate(QUANTILES)}
        return out


def fit_quantile_models(X, Y, quantiles=QUANTILES, **params) -> dict:
    """One LightGBM quantile regressor per quantile (shared by DTForecaster and suryasetu/core/forecasting.py)."""
    import lightgbm as lgb
    kw = dict(n_estimators=400, learning_rate=0.05, num_leaves=31, min_child_samples=20, verbose=-1)
    kw.update(params)
    out = {}
    for q in quantiles:
        m = lgb.LGBMRegressor(objective="quantile", alpha=q, **kw)
        m.fit(X, Y)
        out[q] = m
    return out


def conformal_margin(scores, target_coverage=0.8) -> float:
    """Split-conformal (CQR) widening: the finite-sample quantile of the nonconformity scores
    max(p10 - y, y - p90) on held-out calibration data, so [p10 - m, p90 + m] covers ~target of outcomes."""
    sc = np.asarray(scores, float)
    sc = sc[np.isfinite(sc)]
    n = len(sc)
    if n == 0:
        return 0.0
    return float(max(np.quantile(sc, min(1.0, np.ceil((n + 1) * target_coverage) / n)), 0.0))


def pinball(y, q_pred, q):
    e = y - q_pred
    return float(np.mean(np.maximum(q * e, (q - 1) * e)))
