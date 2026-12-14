"""
Deterministic sensitivity (no Monte Carlo): one-at-a-time low/high, tornado ranking, optimistic/pessimistic joint
cases, break-even spread / participation / affordable capex. All N-day scalings are CONDITIONAL illustrations.
"""
from __future__ import annotations

import numpy as np

from . import appraisal as AP

ASSUMED = dict(  # low, base, high - ASSUMED unless the deck states the base
    kw_per_home=(0.15, 0.30, 0.45), window_h=(1.5, 2.45, 3.5), days=(200, 300, 365),
    capex_rs=(80000.0, 120000.0, 200000.0), software_rs_yr=(6000.0, 12000.0, 24000.0))


def payback_metric(day_value, days, capex, software):
    annual = AP.conditional_annual(day_value, days, "ASSUMPTION_FLAGGED_ILLUSTRATION")["value"] - software
    return AP.simple_payback_months(capex, annual)["months"]


def tornado(base, ranges):
    """base: dict of inputs to payback_metric; ranges: {name: (low_value, high_value, risk_bearer, evidence)}."""
    b = payback_metric(**base)
    rows = []
    for k, (lo, hi, who, ev) in ranges.items():
        vl = payback_metric(**dict(base, **{k: lo}))
        vh = payback_metric(**dict(base, **{k: hi}))
        sw = (abs((vh or 1e9) - (vl or 1e9)) if (vl is None) != (vh is None) else
              abs(vh - vl) if vl is not None else 0.0)
        rows.append(dict(param=k, low_input=lo, high_input=hi, payback_low=vl, payback_high=vh, swing=sw,
                         risk_bearer=who, evidence=ev))
    rows.sort(key=lambda r: -r["swing"])
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    opt = dict(base)
    pes = dict(base)
    for k, (lo, hi, _, _) in ranges.items():
        good_hi = k in ("day_value", "days")
        opt[k], pes[k] = (hi, lo) if good_hi else (lo, hi)
    return dict(metric="simple payback months (CONDITIONAL N-day illustration)", base=b, tornado=rows,
                optimistic=payback_metric(**opt), pessimistic=payback_metric(**pes), optimistic_inputs=opt,
                pessimistic_inputs=pes)


def breakeven_spread_physical(S, N, p_inc, capex, software, days, target_months):
    """Effective spread at which S kWh shifted (with N kWh extra energy bought at p_inc) pays back in target months."""
    need_day = (capex / (target_months / 12.0) + software) / days
    return (need_day + max(N, 0.0) * p_inc) / S if S > 0 else None


def breakeven_participation(points, need_day):
    """points: [(share, day_value)]; linear interpolation of the share at which day_value reaches need_day."""
    pts = sorted(points)
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if (va - need_day) * (vb - need_day) <= 0 and vb != va:
            return a + (need_day - va) * (b - a) / (vb - va)
    return None
