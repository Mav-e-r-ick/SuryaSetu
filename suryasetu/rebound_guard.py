"""Per-bank rebound cap: a plan may never set a new peak on the bank it serves.

SuryaSetu moves load out of the evening; the moved energy comes back somewhere else (rebound). The guard is the last step
before dispatch, per bank and per day:

    cap = min(usual day peak, cap_pct of firm kVA x pf)                    (A-RG-01: cap_pct 100 %, pf 0.9)
    any block where the plan exceeds the cap is clipped to it, and the clipped kWh are re-landed, in order, in the
    earliest LATER blocks with headroom under the cap (devices that were asked to wait keep waiting, they never run early)
    energy that finds no headroom before the end of the day is reported as `unserved_kwh` (the planner must then
    release that device's request; the guard never invents capacity)

Energy is conserved except for `unserved_kwh`; the evening reduction is untouched unless a block in the evening itself
exceeds the cap. Pure function, numpy only, so the same guard runs in the edge gateway and in every replay.
"""
from __future__ import annotations

import numpy as np

CAP_PCT = 100.0     # A-RG-01
PF = 0.9


def guard(usual_kw, plan_kw, firm_kva: float | None = None, cap_pct: float = CAP_PCT, pf: float = PF, dt_h: float = 0.25) -> dict:
    u = np.asarray(usual_kw, float)
    p = np.asarray(plan_kw, float).copy()
    cap = float(u.max())
    if firm_kva:
        cap = min(cap, firm_kva * pf * cap_pct / 100.0)
    before = int((p > cap + 1e-9).sum())
    carry = 0.0                                                         # kW·block waiting to be re-landed
    for i in range(len(p)):
        if p[i] > cap:
            carry += p[i] - cap
            p[i] = cap
        elif carry > 0:
            room = cap - p[i]
            take = min(room, carry)
            p[i] += take
            carry -= take
    return dict(kw=p, cap_kw=cap, blocks_over_before=before, blocks_over_after=int((p > cap + 1e-6).sum()),
                moved_later_kwh=float((np.asarray(plan_kw, float) - p).clip(min=0).sum() * dt_h),
                unserved_kwh=float(carry * dt_h), new_peak_before=bool(before > 0),
                peak_before_kw=float(np.max(plan_kw)), peak_after_kw=float(p.max()))
