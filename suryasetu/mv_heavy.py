"""
Stage 3.5: heavy-day M&V investigation (research module, NOT the production reporting path).

The accepted Stage 1 method lives in `mv_design.py` and is not changed. This module adds candidate baselines and the
tools to test them by loading condition, so a correction can be reviewed before anything reaches reporting.

Why heavy days are hard
-----------------------
The Stage 1 event-day baseline predicts a day's 96 blocks from that day's weather and calendar only
(per-block ridge on [1, Tmax, Tmin, weekend], non-event days within +/-28 days). Write a day's evening load as
    Y_d = f(x_d) + u_d,   u_d = the part weather and calendar do not explain (household behaviour, EV arrivals...).
If event days are chosen on information that is independent of u_d (random days, or a forecast built only from x_d),
the baseline is unbiased on them. If they are chosen BECAUSE the load turned out high (the Stage 3 "heavy" days, or an
intraday trigger on the load already seen at 17:00), then E[u_d | selected] > 0 and any baseline that does not see
same-day load under-predicts: the effect is under-credited. This is selection on the outcome (regression to the
mean); no weather model can remove it. Only information that carries u_d can: the same day's pre-event load
(contaminated by pre-event control actions), recent days' residuals (u is autocorrelated), or a same-day control
group (household holdout).

Candidate baselines (each returns a (96,) prediction of the uncontrolled load of day d from training days):
  stage1        mv_design._fit_predict on [1, Tmax, Tmin, weekend]           (identical to the accepted method)
  weather_ext   ridge on standardised [Tmax, Tmin, T_evening, Tmax_prev, GHI_day, weekend], unpenalised intercept
  similar_day   mean of the k most similar training days (standardised Tmax, Tmin, T_evening; same day type)
  + lag         add rho^lag x the residual profile of the most recent non-event day within `max_lag` days
  + adj         same-day additive adjustment: mean(Y_d - P_d) over a pre-event window, optionally capped at
                +/- cap x mean(P_d) over that window
Intervals: Stage 1 placebo quantiles (all placebo days), or CONDITIONAL quantiles from placebo days in the same
EX-ANTE predicted-load stratum (never the realised stratum, which would need the outcome).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .config import BLOCKS, block_of
from .mv_design import _fit_predict, metrics_from_delta, peak_blocks

EVE = slice(block_of(18), BLOCKS)
CONDITIONS = ("ordinary", "high", "extreme")
LOAD_EDGES = (0.80, 0.90)                    # daily peak loading: < 0.80 ordinary, 0.80-0.90 high, >= 0.90 extreme
ADJ_WINDOWS = {                              # same-day adjustment windows (all end before the 18:00 event window)
    "morning_07_10": (block_of(7), block_of(10)),
    "afternoon_14_18": (block_of(14), block_of(18)),
    "late_16_18": (block_of(16), block_of(18)),
}


# --------------------------------------------------------------------------------------------- features
def day_weather(temp, ghi, dates):
    """temp, ghi: (D, 96) real weather. Returns dict of (D,) daily features."""
    temp = np.asarray(temp, float)
    tmax = temp.max(1)
    prev = np.r_[tmax[0], tmax[:-1]]
    return dict(tmax=tmax, tmin=temp.min(1), tev=temp[:, EVE].mean(1), tmax_prev=prev,
                ghi=np.asarray(ghi, float).mean(1), weekend=np.array([d.dayofweek >= 5 for d in dates], float))


def X_stage1(w):
    return np.column_stack([np.ones(len(w["tmax"])), w["tmax"], w["tmin"], w["weekend"]])


def X_ext(w):
    return np.column_stack([w["tmax"], w["tmin"], w["tev"], w["tmax_prev"], w["ghi"], w["weekend"]])


def condition_of(peak_loading, edges=LOAD_EDGES):
    p = np.asarray(peak_loading, float)
    return np.where(p >= edges[1], "extreme", np.where(p >= edges[0], "high", "ordinary"))


def ex_ante_condition(pred_peak, counts):
    """Ex-ante strata with the same sizes as the realised strata: the `counts['extreme']` days with the highest
    PREDICTED peak are 'extreme', the next `counts['high']` are 'high'. pred_peak must not use the day's load."""
    order = np.argsort(-np.asarray(pred_peak))
    out = np.full(len(order), "ordinary", dtype=object)
    out[order[:counts["extreme"]]] = "extreme"
    out[order[counts["extreme"]:counts["extreme"] + counts["high"]]] = "high"
    return out.astype(str)


def week_split(dates):
    """Development = even ISO week, held-out = odd ISO week (blocks of 7 days limit lag-1 leakage)."""
    return np.array([d.isocalendar()[1] % 2 == 1 for d in dates])          # True = held-out


# --------------------------------------------------------------------------------------------- baselines
@dataclass
class Spec:
    base: str = "stage1"                     # stage1 | weather_ext | similar_day
    ridge: float = 1.0                       # weather_ext
    k: int = 5                               # similar_day
    lag_rho: float = 0.0                     # 0 = no lag correction
    max_lag: int = 3
    adj: str | None = None                   # key of ADJ_WINDOWS
    cap: float | None = None                 # e.g. 0.2 = +/-20 % of the window baseline
    half_window: int = 28
    name: str = field(default="")

    def label(self):
        if self.name:
            return self.name
        s = self.base
        if self.lag_rho:
            s += f"+lag{self.lag_rho:g}"
        if self.adj:
            s += f"+adj[{self.adj}{'' if self.cap is None else f',cap{self.cap:g}'}]"
        return s


def _ridge_ext(Y, Z, d, train, half_window, lam):
    D = len(Y)
    days = np.arange(D)
    idx = np.where(train & (np.abs(days - d) <= half_window) & (days != d))[0]
    if len(idx) < Z.shape[1] + 5:
        return None
    mu, sd = Z[idx].mean(0), Z[idx].std(0)
    sd[sd < 1e-9] = 1.0
    A = (Z[idx] - mu) / sd
    ym = Y[idx].mean(0)
    beta = np.linalg.solve(A.T @ A + lam * np.eye(A.shape[1]), A.T @ (Y[idx] - ym))
    return ym + ((Z[d] - mu) / sd) @ beta


def _similar(Y, w, d, train, half_window, k):
    D = len(Y)
    days = np.arange(D)
    idx = np.where(train & (np.abs(days - d) <= half_window) & (days != d) & (w["weekend"] == w["weekend"][d]))[0]
    if len(idx) < k:
        return None
    F = np.column_stack([w["tmax"], w["tmin"], w["tev"]])
    sd = F[idx].std(0)
    sd[sd < 1e-9] = 1.0
    dist = (((F[idx] - F[d]) / sd) ** 2).sum(1)
    return Y[idx[np.argsort(dist, kind="stable")[:k]]].mean(0)


class Baseliner:
    """Predicts uncontrolled load for any day from the training days (non-event, uncontrolled)."""

    def __init__(self, Y, w):
        self.Y = np.asarray(Y, float)
        self.w = w
        self.X1 = X_stage1(w)
        self.Xe = X_ext(w)

    def raw(self, spec: Spec, d, train):
        if spec.base == "stage1":
            return _fit_predict(self.Y, self.X1, d, train, spec.half_window)
        if spec.base == "weather_ext":
            return _ridge_ext(self.Y, self.Xe, d, train, spec.half_window, spec.ridge)
        if spec.base == "similar_day":
            return _similar(self.Y, self.w, d, train, spec.half_window, spec.k)
        raise ValueError(spec.base)

    def predict(self, spec: Spec, d, train, observed_d=None, resid_cache=None):
        """observed_d: the metered load of day d (needed for the same-day adjustment; on an event day this is the
        CONTROLLED load, so pre-event control actions leak into the adjustment - that is measured, not assumed away)."""
        p = self.raw(spec, d, train)
        if p is None:
            return None
        p = p.copy()
        if spec.lag_rho:
            for lag in range(1, spec.max_lag + 1):
                j = d - lag
                if j < 0:
                    break
                if train[j]:
                    r = resid_cache.get(j) if resid_cache is not None else None
                    if r is None:
                        pj = self.raw(spec, j, train)
                        r = None if pj is None else self.Y[j] - pj
                        if resid_cache is not None:
                            resid_cache[j] = r
                    if r is not None:
                        p += spec.lag_rho ** lag * r
                    break
        if spec.adj:
            a, b = ADJ_WINDOWS[spec.adj]
            y = self.Y[d] if observed_d is None else np.asarray(observed_d, float)
            adj = float((y[a:b] - p[a:b]).mean())
            if spec.cap is not None:
                lim = spec.cap * abs(float(p[a:b].mean()))
                adj = float(np.clip(adj, -lim, lim))
            p += adj
        return p


def estimate(pred, observed, metric="window_avg_kw"):
    """Estimated effect (baseline - metered) with ex-ante peak blocks from the baseline."""
    pk = peak_blocks(pred)
    return metrics_from_delta(pred - np.asarray(observed, float), pk)[metric], pk


# --------------------------------------------------------------------------------------------- evaluation
def placebo_errors(bl: Baseliner, spec: Spec, train, metric="window_avg_kw", days=None):
    """Leave-one-out estimation error on uncontrolled days (true effect = 0, so the estimate IS the error)."""
    days = np.where(train)[0] if days is None else days
    err = np.full(len(bl.Y), np.nan)
    cache = {}
    for d in days:
        tr = train.copy()
        tr[d] = False
        p = bl.predict(spec, d, tr, resid_cache=None if spec.lag_rho == 0 else cache)
        if p is not None:
            err[d] = estimate(p, bl.Y[d], metric)[0]
    return err


def interval(err_pool, est, alpha=0.10):
    e = np.asarray(err_pool, float)
    e = e[~np.isnan(e)]
    if len(e) < 5:
        return np.nan, np.nan
    return est - np.quantile(e, 1 - alpha / 2), est - np.quantile(e, alpha / 2)


def pool_for(err, d, strata=None, exclude=1):
    """Placebo errors usable for day d: all other placebo days (Stage 1), or only those in d's EX-ANTE stratum.
    Days within `exclude` of d are left out so a day never calibrates its own interval."""
    D = len(err)
    keep = np.abs(np.arange(D) - d) > exclude
    if strata is not None:
        same = keep & (strata == strata[d])
        if np.sum(~np.isnan(err[same])) >= 15:
            keep = same
        else:                                           # too few: merge high and extreme
            keep = keep & ((strata != "ordinary") if strata[d] != "ordinary" else (strata == "ordinary"))
    return err[keep]


def summarise(errors, lo=None, hi=None, truth=None):
    e = np.asarray(errors, float)
    ok = ~np.isnan(e)
    out = dict(n=int(ok.sum()))
    if not ok.any():
        return out
    e = e[ok]
    rng = np.random.default_rng(0)
    bs = [rng.choice(e, len(e)).mean() for _ in range(2000)]
    out.update(bias_kw=float(e.mean()), bias_ci95=[float(np.quantile(bs, .025)), float(np.quantile(bs, .975))],
               mae_kw=float(np.abs(e).mean()), rmse_kw=float(np.sqrt((e ** 2).mean())))
    if lo is not None:
        lo_, hi_ = np.asarray(lo, float)[ok], np.asarray(hi, float)[ok]
        t = np.zeros(len(e)) if truth is None else np.asarray(truth, float)[ok]
        out.update(coverage_pct=float(np.mean((lo_ <= t) & (t <= hi_)) * 100), width_kw=float(np.mean(hi_ - lo_)))
    if truth is not None:
        out["mean_true_kw"] = float(np.asarray(truth, float)[ok].mean())
    return out
