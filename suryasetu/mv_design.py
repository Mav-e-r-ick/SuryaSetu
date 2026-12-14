"""
Measurement & verification, corrected (Stage 1).

Why this module exists
----------------------
`mv.verify(..., deployable_baseline=F)` estimated the peak cut as  max_t F_t - max_t S_t  over 17:00-24:00,
where F is a day-ahead P50 forecast and S the controlled load. A P50 forecast approximates E[B_t], and
max_t E[B_t] <= E[max_t B_t] (Jensen), so the forecast's peak is systematically lower than the real
counterfactual peak, and its timing differs. On the demo day this lost 14.4 of 15.35 kW. `mv.verify` is kept
unchanged (it also computes the simulation-only true counterfactual); this module adds methods that a DISCOM
could run, plus the definitions both sides must share.

Principles
----------
1. Effects are computed on ALIGNED 15-minute intervals:  delta_t = B_t - S_t  (baseline minus controlled, kW).
   Never as the difference of two maxima taken from different series.
2. Separate quantities, each with its own definition (window W = 18:00-24:00 by default):
     window_avg_kw       mean_{t in W} delta_t                     average demand reduction during the event window
     window_energy_kwh   sum_{t in W} delta_t * 0.25               signed energy reduction in the window
     peak_interval_kw    mean_{t in P} delta_t                     reduction over the peak hour P, chosen EX ANTE as the
                                                                   4 blocks of W with the highest (estimated) baseline
     rebound_kwh         sum_{t not in W} (S_t - B_t) * 0.25        signed extra energy drawn outside the window
     solar_added_kwh     sum_{09:00-17:00} (S_t - B_t) * 0.25       signed load moved into solar hours
     net_energy_kwh      sum_t delta_t * 0.25                       positive = less energy over the day
   All estimable metrics are LINEAR in delta, so an unbiased baseline gives an unbiased estimate. (A first version
   used positive parts, sum max(S-B, 0): noise in any estimated baseline inflates such sums, and validation showed
   54-61% interval coverage. Positive-part versions are kept as simulation-only diagnostics.)
   Simulation-only (needs the true counterfactual; never estimated from a forecast):
     peak_demand_change_kw   max_W B - max_W S   (both are real profiles of the SAME day)
     rebound_peak_kw         max_{not W} S - max_{not W} B   (> 0 means a new peak was created outside W)
     rebound_pos_kwh, solar_pos_kwh   positive-part energies (gross extra energy outside W / into solar hours)
3. Two deployable designs, each with an uncertainty interval that is CHECKED in simulation:
   a. Event-day design (transformer level). SuryaSetu dispatches only on randomly chosen eligible days; on the
      other days the transformer runs uncontrolled. A per-block regression baseline is fitted on non-event days
      near each event day:  B_hat_{d,t} = x_d' beta_t,  x_d = [1, Tmax_d, Tmin_d, weekend_d].
      Uncertainty comes from PLACEBO days: the same model predicts held-out non-event days, where the true effect
      is zero, so each placebo estimate is pure estimation error e_j. A day's prediction interval is
      [est_d - q_{1-a/2}(e), est_d - q_{a/2}(e)]. The campaign mean's interval resamples placebo errors with the
      SAME calendar spacing as the real event days (random start, same gaps, nearest placebo day), so the
      day-to-day error correlation of the actual design is kept (errors correlate 0.73 at lag 1, 0.13 at lag 7).
   b. Holdout design (household level). Participating homes are randomly split into treated and holdout groups
      for each event. Reduction per treated home = mean_holdout(load) - mean_treated(load), optionally minus the
      same difference on pre-enrolment days (difference-in-differences), scaled by the number of treated homes.
      Interval: cluster bootstrap over real meters (copies of one meter move together).
4. Dispatch ledger: commanded, acknowledged and delivered flexibility are kept separate (`dispatch_ledger`).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .config import BLOCKS, DT_H, block_of

W_START, W_END = block_of(18), BLOCKS                   # event window 18:00-24:00
SOLAR_START, SOLAR_END = block_of(9), block_of(17)
PEAK_K = 4                                              # one hour of 15-min blocks
METRICS = ("window_avg_kw", "window_energy_kwh", "peak_interval_kw", "rebound_kwh", "solar_added_kwh", "net_energy_kwh")


def window_mask(start=W_START, end=W_END):
    m = np.zeros(BLOCKS, bool)
    m[start:end] = True
    return m


def peak_blocks(ref, k=PEAK_K, start=W_START, end=W_END):
    """The k blocks of the window where `ref` (a baseline, true or estimated) is highest. Chosen before the effect
    is measured, and used for BOTH the estimate and the truth, so they are compared on the same intervals."""
    idx = np.arange(start, end)
    return np.sort(idx[np.argsort(np.asarray(ref)[idx])[-k:]])


def metrics_from_delta(delta, pk, start=W_START, end=W_END) -> dict:
    """delta = baseline - controlled, aligned per 15-min block (kW)."""
    d = np.asarray(delta, float)
    w = window_mask(start, end)
    return dict(
        window_avg_kw=float(d[w].mean()),
        window_energy_kwh=float(d[w].sum() * DT_H),
        peak_interval_kw=float(d[np.asarray(pk)].mean()),
        rebound_kwh=float(-d[~w].sum() * DT_H),
        solar_added_kwh=float(-d[SOLAR_START:SOLAR_END].sum() * DT_H),
        net_energy_kwh=float(d.sum() * DT_H),
    )


def true_effect(base_kw, ctrl_kw, pk=None, start=W_START, end=W_END) -> dict:
    """Simulation truth: the no-intervention counterfactual B is known. `pk` defaults to the true baseline's peak
    hour; pass the estimator's ex-ante peak blocks to compare like with like."""
    b, s = np.asarray(base_kw, float), np.asarray(ctrl_kw, float)
    w = window_mask(start, end)
    pk = peak_blocks(b, start=start, end=end) if pk is None else pk
    m = metrics_from_delta(b - s, pk, start, end)
    m["peak_demand_change_kw"] = float(b[w].max() - s[w].max())
    m["rebound_peak_kw"] = float(s[~w].max() - b[~w].max())
    m["rebound_pos_kwh"] = float(np.clip(s[~w] - b[~w], 0, None).sum() * DT_H)
    m["solar_pos_kwh"] = float(np.clip(s[SOLAR_START:SOLAR_END] - b[SOLAR_START:SOLAR_END], 0, None).sum() * DT_H)
    return m


def legacy_deployable_peak(forecast_kw, ctrl_kw):
    """The ORIGINAL method (mv.verify): max of a forecast minus max of the controlled day over 17:00-24:00.
    Kept only to report old and new side by side; do not use for claims."""
    e = slice(block_of(17), BLOCKS)
    return float(np.max(np.asarray(forecast_kw)[e]) - np.max(np.asarray(ctrl_kw)[e]))


# ------------------------------------------------------------------------------------------- event-day design
def day_features(tmax, tmin, weekend):
    return np.column_stack([np.ones(len(tmax)), np.asarray(tmax, float), np.asarray(tmin, float),
                            np.asarray(weekend, float)])


def _fit_predict(Y, X, target, train_mask, half_window, ridge=1e-6):
    d = np.arange(len(Y))
    idx = np.where(train_mask & (np.abs(d - target) <= half_window) & (d != target))[0]
    if len(idx) < X.shape[1] + 3:
        return None
    A = X[idx]
    beta = np.linalg.solve(A.T @ A + ridge * np.eye(A.shape[1]), A.T @ Y[idx])
    return X[target] @ beta


def _spaced_bootstrap_means(err_by_day, event_days, n_boot, rng):
    """Mean placebo error of a pseudo-campaign with the same calendar gaps as the real event days.
    err_by_day: (D,) placebo error per day (nan where the day is not a placebo day)."""
    D = len(err_by_day)
    avail = np.where(~np.isnan(err_by_day))[0]
    if len(avail) == 0:
        return np.zeros(n_boot)
    offs = np.asarray(event_days) - np.min(event_days)
    out = np.empty(n_boot)
    for r in range(n_boot):
        tgt = (rng.integers(0, D) + offs) % D
        near = avail[np.abs(avail[None, :] - tgt[:, None]).argmin(axis=1)]
        out[r] = err_by_day[near].mean()
    return out


def _block_bootstrap_means(err, k, n_boot, block_len, rng):
    """Mean of k placebo errors drawn as moving blocks of consecutive placebo days (keeps autocorrelation)."""
    n = len(err)
    if n == 0:
        return np.zeros(n_boot)
    L = max(1, min(block_len, n))
    out = np.empty(n_boot)
    for r in range(n_boot):
        draw = []
        while len(draw) < k:
            s = rng.integers(0, n - L + 1)
            draw.extend(err[s:s + L])
        out[r] = np.mean(draw[:k])
    return out


@dataclass
class EventDayResult:
    event_days: np.ndarray
    estimates: dict                     # metric -> (k,) per event day
    pi_lo: dict                         # metric -> (k,) per-day prediction interval
    pi_hi: dict
    peak_blocks: list                   # ex-ante peak blocks per event day
    baseline_hat: np.ndarray            # (k, 96)
    campaign: dict                      # metric -> dict(est, lo, hi)
    placebo: dict                       # metric -> dict(bias, sd, n)
    alpha: float = 0.10
    notes: list = field(default_factory=list)


def event_day_verify(observed, X, event_mask, half_window=28, alpha=0.10, n_boot=2000, block_len=None,
                     seed=0) -> EventDayResult:
    """observed: (D, 96) transformer net load as metered (controlled on event days, uncontrolled otherwise).
    X: (D, p) day features. event_mask: (D,) True on dispatch days. Days must be in calendar order.
    block_len=None: spacing-matched placebo bootstrap (default); an integer uses a moving-block bootstrap of
    consecutive placebo days instead (first version; over-wide for spread-out event days)."""
    Y = np.asarray(observed, float)
    ev = np.asarray(event_mask, bool)
    rng = np.random.default_rng(seed)
    train = ~ev
    ev_idx = np.where(ev)[0]
    est = {m: [] for m in METRICS}
    bhat, pks, kept = [], [], []
    for d in ev_idx:
        p = _fit_predict(Y, X, d, train, half_window)
        if p is None:
            continue
        pk = peak_blocks(p)
        m = metrics_from_delta(p - Y[d], pk)
        for k_ in METRICS:
            est[k_].append(m[k_])
        bhat.append(p)
        pks.append(pk)
        kept.append(d)
    # placebo days: predict each non-event day from the OTHER non-event days; the true effect there is zero
    err = {m: [] for m in METRICS}
    err_day = {m: np.full(len(Y), np.nan) for m in METRICS}
    for j in np.where(train)[0]:
        p = _fit_predict(Y, X, j, train, half_window)
        if p is None:
            continue
        m = metrics_from_delta(p - Y[j], peak_blocks(p))
        for k_ in METRICS:
            err[k_].append(m[k_])
            err_day[k_][j] = m[k_]
    lo_q, hi_q = alpha / 2, 1 - alpha / 2
    pi_lo, pi_hi, camp, plac = {}, {}, {}, {}
    k = len(kept)
    for m in METRICS:
        e = np.asarray(err[m])
        x = np.asarray(est[m])
        qlo, qhi = (np.quantile(e, lo_q), np.quantile(e, hi_q)) if len(e) else (0.0, 0.0)
        pi_lo[m], pi_hi[m] = x - qhi, x - qlo
        means = (_spaced_bootstrap_means(err_day[m], kept, n_boot, rng) if block_len is None
                 else _block_bootstrap_means(e, max(k, 1), n_boot, block_len, rng))
        camp[m] = dict(est=float(x.mean()) if k else float("nan"),
                       lo=float(x.mean() - np.quantile(means, hi_q)) if k else float("nan"),
                       hi=float(x.mean() - np.quantile(means, lo_q)) if k else float("nan"))
        plac[m] = dict(bias=float(e.mean()) if len(e) else 0.0, sd=float(e.std(ddof=1)) if len(e) > 1 else 0.0,
                       n=int(len(e)))
    return EventDayResult(np.asarray(kept), {m: np.asarray(v) for m, v in est.items()}, pi_lo, pi_hi, pks,
                          np.asarray(bhat), camp, plac, alpha)


# ------------------------------------------------------------------------------------------- holdout design
def home_net_kw(actual, homes, devs, run):
    """Per-home net load (H, 96) as each home's smart meter would record it."""
    net = np.asarray(actual.base_kw, float) - np.asarray(actual.solar_kw, float)
    net = net.copy()
    for i, d in enumerate(devs):
        net[d.home] += run.dev_kw[i]
    return net


@dataclass
class HoldoutResult:
    delta_hat: np.ndarray               # (96,) estimated reduction across all treated homes
    peak_blocks: np.ndarray
    estimate: dict
    lo: dict
    hi: dict
    n_treated: int
    n_holdout: int
    did: bool
    alpha: float = 0.10


def _holdout_delta(event, pre, T, H, n_treated):
    d = event[H].mean(0) - event[T].mean(0)
    if pre is not None:
        d = d - (pre[:, H].mean((0, 1)) - pre[:, T].mean((0, 1)))
    return d * n_treated


def holdout_verify(event_home_kw, treated, eligible, cluster, pre_home_kw=None, alpha=0.10, n_boot=1000,
                   seed=0) -> HoldoutResult:
    """event_home_kw: (H, 96) metered home loads on the event day. treated / eligible: (H,) bool; holdout =
    eligible & ~treated. cluster: (H,) id of the real meter behind each home. pre_home_kw: optional (P, H, 96)
    loads on pre-enrolment days (difference-in-differences)."""
    E = np.asarray(event_home_kw, float)
    tr, el = np.asarray(treated, bool), np.asarray(eligible, bool)
    T, H = np.where(tr & el)[0], np.where(~tr & el)[0]
    n_t = len(T)
    pre = None if pre_home_kw is None else np.asarray(pre_home_kw, float)
    dh = _holdout_delta(E, pre, T, H, n_t)
    base_hat = E.sum(0) + dh                       # estimated no-control total of the homes
    pk = peak_blocks(base_hat)
    point = metrics_from_delta(dh, pk)
    rng = np.random.default_rng(seed)
    cl = np.asarray(cluster)
    ids = np.unique(cl[el])
    members = {c: np.where((cl == c) & el)[0] for c in ids}
    boots = {m: [] for m in METRICS}
    for _ in range(n_boot):
        pick = rng.choice(ids, len(ids), replace=True)
        rows = np.concatenate([members[c] for c in pick])
        Tb, Hb = rows[tr[rows]], rows[~tr[rows]]
        if len(Tb) < 2 or len(Hb) < 2:
            continue
        m = metrics_from_delta(_holdout_delta(E, pre, Tb, Hb, n_t), pk)
        for k_ in METRICS:
            boots[k_].append(m[k_])
    lo = {m: float(np.quantile(boots[m], alpha / 2)) for m in METRICS}
    hi = {m: float(np.quantile(boots[m], 1 - alpha / 2)) for m in METRICS}
    return HoldoutResult(dh, pk, point, lo, hi, n_t, len(H), pre is not None, alpha)


# ------------------------------------------------------------------------------------------- dispatch ledger
def dispatch_ledger(base_run, run, start=W_START, end=W_END) -> dict:
    """Commanded vs acknowledged vs delivered flexibility, per 15-min block, against each device's own
    no-control run (simulation reference). Positive = less power than the device would have drawn.
      commanded    sum over devices of (ref - command issued)
      acknowledged the same, only devices that acknowledged
      delivered    sum over devices of (ref - power actually drawn)   (after household overrides and physics)
    """
    ref = np.asarray(base_run.dev_kw, float)
    cmd = np.asarray(run.cmd_kw, float)
    got = np.asarray(run.dev_kw, float)
    ack = np.ones(len(ref), bool) if run.ack is None else np.asarray(run.ack, bool)
    w = window_mask(start, end)
    c_t = (ref - cmd).sum(0)
    a_t = (ref[ack] - cmd[ack]).sum(0)
    d_t = (ref - got).sum(0)
    f = np.asarray(run.forced, bool) if run.forced is not None else np.zeros_like(ref, bool)
    return dict(
        commanded_kw=c_t, acknowledged_kw=a_t, delivered_kw=d_t,
        window=dict(commanded_avg_kw=float(c_t[w].mean()), acknowledged_avg_kw=float(a_t[w].mean()),
                    delivered_avg_kw=float(d_t[w].mean()),
                    delivery_ratio=float(d_t[w].sum() / c_t[w].sum()) if abs(c_t[w].sum()) > 1e-9 else float("nan")),
        devices=int(len(ref)), acknowledged=int(ack.sum()), override_device_blocks=int(f.sum()),
    )
