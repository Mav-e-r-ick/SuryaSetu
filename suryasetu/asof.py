"""
Stage 4D: as-of (decision-time) data layer.

A forecast issued at 00:00 on day d may use only observations recorded before day d. The accepted data layer
(realdt.load_real) imputes a dead meter-day with the same meter's nearest EARLIER live day within 14 days, or, if
there is none, the nearest LATER live day within 14 days. That later-day fallback lets a history day carry data from
the issue day or later (data-integrity issue L1).

The as-of HISTORY view changes, for forecast inputs only, exactly those meter-days that the accepted layer filled
from a LATER day: they keep the dead reading itself (what the data system had recorded), never later data. Every
other meter-day is identical to the accepted layer (same earlier-day imputation, same dead-day fallback), so the
history view and the realised layer stay consistent. Every value in the history view of day k depends only on data
up to day k, so it is valid for every issue day after k and does not depend on the issue day. (A first version
used unlimited backward-only imputation; it also re-imputed long dead stretches with stale data, inconsistent with
the realised layer, and roughly doubled forecast error. It was replaced before any experiment run; see the Stage 4D
report.)

What households actually draw (realised physics) is NOT changed: RealDT.day() keeps the accepted `src` for the
realised day. The flag RealDT.asof is False by default; with it off, every code path is byte-identical to the
accepted Stage 2-4B behaviour (tests/test_asof.py).

Data-integrity issues covered (docs/STAGE4D_AUDIT_AND_PLAN.md):
  L1 forward fill into history windows             -> history_src (backward only)
  L2 start-of-year copy path that uses a later day -> RealDT._day_idx(hist=True) returns MISSING instead
  L3 copy-home replay (resampling artefact, NOT future data) -> replay_share(); meter-level grouped validation
  L4 enrolment decided on the full year            -> enrolment_asof(); reported, accepted enrolment kept for inputs
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import BLOCKS, DT_H

MISSING = -1


def history_src(rd):
    """(days, meters) day index used for the HISTORY view: the accepted source if it is not later than the day itself,
    otherwise the day itself (the dead reading as recorded). Cached on rd."""
    cached = getattr(rd, "_src_hist", None)
    if cached is not None and cached.shape == np.asarray(rd.src).shape:
        return cached
    src = np.asarray(rd.src)
    k = np.arange(src.shape[0])[:, None]
    out = np.where(src > k, np.broadcast_to(k, src.shape), src).astype(int)
    rd._src_hist = out
    return out


def reset_cache(rd):
    rd._src_hist = None


def forward_fill_exposure(rd, window=7, start=14):
    """L1 diagnostics: share of meter-days imputed from a LATER day, and share of meter-days in `window`-day forecast
    history windows (issue days >= start) whose ACCEPTED source index is >= the issue day."""
    src = np.asarray(rd.src)
    nd = src.shape[0]
    fwd = src > np.arange(nd)[:, None]
    leak, tot = 0, 0
    for d in range(start, nd):
        s = src[d - window:d]
        leak += int((s >= d).sum())
        tot += s.size
    return dict(forward_filled_meter_days_pct=float(100 * fwd.mean()),
                max_forward_gap_days=int((src - np.arange(nd)[:, None]).max()),
                history_window_meter_days_from_issue_day_or_later_pct=float(100 * leak / tot))


def replay_share(net, date):
    """L3: share of homes, and of base-load energy on `date`, that are copies (the same meter on an earlier day).
    A copy's day is already in the feeder's own history: predictability no real feeder has. Not future data."""
    out = {}
    tot_h = cop_h = 0
    tot_e = cop_e = 0.0
    for t, dt in net.dt.items():
        _, a = dt.day(pd.Timestamp(date))
        e = a.base_kw.sum(1) * DT_H
        copies = np.array([sh != 0 for _, sh in dt.picks])
        out[t] = dict(homes=int(dt.n), copies=int(copies.sum()), unique_meters=len({m for m, _ in dt.picks}),
                      copy_base_energy_pct=float(100 * e[copies].sum() / max(e.sum(), 1e-9)))
        tot_h += dt.n
        cop_h += int(copies.sum())
        tot_e += e.sum()
        cop_e += e[copies].sum()
    out["feeder"] = dict(homes=tot_h, copies=cop_h, copy_homes_pct=float(100 * cop_h / tot_h),
                         copy_base_energy_pct=float(100 * cop_e / max(tot_e, 1e-9)))
    return out


def enrolment_asof(rd, cutoff_day, ac_kwh_day, pump_kwh_day, burst_share, flex_ac=True, flex_pump=True):
    """L4: the accepted enrolment rule (annual mean AC >= ac_kwh_day; spikes x burst_share >= pump_kwh_day) applied
    to days BEFORE `cutoff_day` only (live days, no imputation). Returns (has_ac, has_burst) boolean arrays."""
    live = np.asarray(rd.live, bool)[:cutoff_day]
    n_live = np.maximum(live.sum(0), 1)
    ac = (rd.ac[:cutoff_day].sum(1) * DT_H * live).sum(0) / n_live
    bu = (rd.burst[:cutoff_day].sum(1) * DT_H * live).sum(0) / n_live
    return (ac >= ac_kwh_day) & bool(flex_ac), (bu * burst_share >= pump_kwh_day) & bool(flex_pump)


def enable(net):
    """Switch every transformer of a feeder.Network to the as-of history view (Stage 4D experiments only)."""
    for dt in net.dt.values():
        dt.asof = True
    return net


def persistence_forecast_asof(dt, day):
    """The accepted persistence forecast (mean uncontrolled net load of the previous 7 days) computed from the
    as-of HISTORY view. Requires dt.asof."""
    if not dt.asof:
        raise ValueError("persistence_forecast_asof needs RealDT.asof = True")
    d = pd.Timestamp(day)
    acc = np.zeros(BLOCKS)
    for j in range(1, 8):
        _, a = dt.day(d - pd.Timedelta(days=j), view="history")
        acc += a.base_kw.sum(0) - a.solar_kw.sum(0)
    return acc / 7.0
