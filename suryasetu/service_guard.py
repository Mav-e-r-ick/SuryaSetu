"""
Stage 4D: household-service protection.  EXPERIMENTAL - production planning (feeder_opt.feeder_plan,
optimiser.plan) is untouched; these paths run only when a Stage 4D arm asks for them.

Network limits are FEASIBILITY GATES (approval condition 7): a guard never buys household service with a network
violation. When the network cannot be met even with every household requirement relaxed, the minimum network
violation V* is computed first; service is then maximised within V*; then the original objective runs within both.
Service that the network gate prevents is reported as `network_forced_service` (never hidden).

  G1  planner hard constraints - each service slack column (EV energy by departure / readiness, appliance store
      lower bounds, AC comfort in the planner's thermal model) is BOUNDED at its network-gated minimum (per
      household). A constraint change: the objective coefficients are unchanged.
  G2  service-first objective  - lexicographic: network violation >> TOTAL household service >> original objective
      (one aggregate service row; households may trade service among themselves). An objective/procedure change.
  G3  execution-time safety net - lives in feeder_opt.run_feeder_day (exec_guard): EV departure guarantee and
      per-zone AC comfort-band caps, granted only within live network headroom.
"""
from __future__ import annotations

import time

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

from .config import DT_H
from .optimiser import LP, build_plan, extract

GUARDS = ("G1", "G2")
COL_TOL = 1e-6
AGG_TOLS = (1e-4, 1e-3, 1e-2)


def _solve(lp, c=None, ub_over=None):
    c = np.concatenate(lp.c) if c is None else c
    lb = np.concatenate(lp.lb)
    ub = np.concatenate(lp.ub).copy()
    if ub_over:
        for cols, val in ub_over:
            ub[cols] = val
    bounds = [(lo, None if np.isinf(hi) else hi) for lo, hi in zip(lb, ub)]
    A_eq = coo_matrix((np.concatenate(lp.eq_v), (np.concatenate(lp.eq_r), np.concatenate(lp.eq_c))),
                      shape=(lp.neq, lp.n)).tocsr() if lp.neq else None
    A_ub = coo_matrix((np.concatenate(lp.ub_v), (np.concatenate(lp.ub_r), np.concatenate(lp.ub_c))),
                      shape=(lp.nub, lp.n)).tocsr() if lp.nub else None
    return linprog(c, A_ub=A_ub, b_ub=np.concatenate(lp.ub_b) if lp.nub else None,
                   A_eq=A_eq, b_eq=np.concatenate(lp.eq_b) if lp.neq else None, bounds=bounds, method="highs")


def guarded_plan(tx_inputs, t0, limits, guard, H=None):
    """One rolling-horizon step with a household-service guard. tx_inputs: list of (cfg, devices, states, Forecast)
    or (cfg, devices, states, Forecast, fixed). limits: shared limits (empty for independent planning).
    Returns (plans, info) like feeder_plan."""
    from .config import BLOCKS
    H = H or BLOCKS
    if guard not in GUARDS:
        raise ValueError(guard)
    t_start = time.time()
    lp = LP()
    handles = []
    for inp in tx_inputs:
        cfg, devs, st, fc = inp[:4]
        fixed = inp[4] if len(inp) > 4 else None
        lp, h = build_plan(cfg, devs, st, t0, fc, fixed=fixed, H=H, lp=lp)
        handles.append(h)
    slacks = []
    for L in limits:
        nets = [handles[i]["net"] for i in L.tx]
        sp = lp.var(H, 0.0, np.inf, 0.0)
        sn = lp.var(H, 0.0, np.inf, 0.0)
        lp.le(nets + [sp], [1.0] * len(nets) + [-1.0], np.full(H, L.limit_kw))
        lp.le(nets + [sn], [-1.0] * len(nets) + [-1.0], np.full(H, L.limit_kw))
        slacks.append((L, sp, sn))
    svc = np.concatenate([h["service"] for h in handles]) if handles else np.zeros(0, int)
    ov2 = np.concatenate([h["ov2"] for h in handles])
    shared = np.concatenate([np.r_[sp, sn] for _, sp, sn in slacks]) if slacks else np.zeros(0, int)
    viol = np.r_[shared, ov2]
    w = np.r_[np.full(len(shared), DT_H), np.concatenate([np.full(H, h["pf"] * DT_H) for h in handles])]
    gate_zero = [(viol, 0.0)]                              # network met exactly
    c_svc = np.zeros(lp.n)
    c_svc[svc] = 1.0
    solves = 0
    # ---- network gate, then the most household service the gate allows
    rA = _solve(lp, c_svc, gate_zero)
    solves += 1
    if rA.status == 0:
        vstar, status, net_lock = 0.0, "optimal", gate_zero
    else:
        c_v = np.zeros(lp.n)
        c_v[viol] = w
        rV = _solve(lp, c_v)
        solves += 1
        if rV.status != 0:
            raise RuntimeError(f"guarded LP violation pass failed: {rV.message}")
        vstar = float(rV.fun)
        lp.le([np.array([j]) for j in viol], list(w), [vstar * (1 + 1e-7) + 1e-6])
        vrow = len(lp.ub_b) - 1
        rA = _solve(lp, c_svc)
        solves += 1
        if rA.status == 2:
            lp.ub_b[vrow][0] = vstar * (1 + 1e-5) + 1e-4
            rA = _solve(lp, c_svc)
            solves += 1
        if rA.status != 0:
            raise RuntimeError(f"guarded LP service pass failed: {rA.message}")
        status, net_lock = "relaxed", None
    u_star = rA.x[svc]
    svc_min = float(u_star.sum())
    # ---- lock household service, then the original objective
    tol_used = None
    if guard == "G1":
        for tol in (COL_TOL, 1e-4, 1e-3):
            ub_over = (net_lock or []) + [(svc, u_star + tol)]
            res = _solve(lp, None, ub_over)
            solves += 1
            tol_used = tol
            if res.status != 2:
                break
    else:
        lp.le([np.array([j]) for j in svc], [1.0] * len(svc), [svc_min + AGG_TOLS[0]])
        srow = len(lp.ub_b) - 1
        for tol in AGG_TOLS:
            lp.ub_b[srow][0] = svc_min + tol
            res = _solve(lp, None, net_lock)
            solves += 1
            tol_used = tol
            if res.status != 2:
                break
    if res.status != 0:
        raise RuntimeError(f"guarded LP final pass failed ({res.status}): {res.message}")
    # ---- explain any planned service shortfall: physical (device limits) or forced by the network gate
    network_forced = 0.0
    if svc_min > 1e-4:
        phys = _physical_min(tx_inputs, t0, H)
        solves += 1
        network_forced = max(0.0, svc_min - phys)
    x = res.x
    plans = [extract(x, res.fun, h, inp[3]) for h, inp in zip(handles, tx_inputs)]
    per_limit = {}
    for L, sp, sn in slacks:
        s = sum(x[handles[i]["net"]] for i in L.tx)
        per_limit[L.name] = dict(planned_max_kw=float(s.max()), planned_min_kw=float(s.min()), limit_kw=L.limit_kw,
                                 binding_now=bool(abs(abs(s[0]) - L.limit_kw) < 1e-6 or x[sp][0] > 1e-6 or x[sn][0] > 1e-6),
                                 binding_blocks=int((np.abs(np.abs(s) - L.limit_kw) < 1e-6).sum()),
                                 planned_violation_kw_max=float(max(x[sp].max(), x[sn].max())),
                                 planned_violation_blocks=int(((x[sp] > 1e-6) | (x[sn] > 1e-6)).sum()))
    info = dict(t0=int(t0), status=status, guard=guard, solve_s=time.time() - t_start, solves=solves,
                min_violation_kwh=vstar, limits=per_limit, service_min_planned=svc_min,
                service_slack_plan=float(x[svc].sum()), service_cols_short=int((u_star > 1e-6).sum()),
                network_forced_service=network_forced, service_tol=tol_used,
                local_hardcap_planned_kw=[float(x[h["ov2"]].max()) for h in handles])
    return plans, info


def _physical_min(tx_inputs, t0, H):
    """Physical minimum of household service slack: the same households and forecasts with NO network limit (local
    transformer hard-cap slack free of cost, no shared limits). Returns kWh / K-block units."""
    lp2 = LP()
    hs = []
    for inp in tx_inputs:
        cfg, devs, st, fc = inp[:4]
        fixed = inp[4] if len(inp) > 4 else None
        lp2, h = build_plan(cfg, devs, st, t0, fc, fixed=fixed, H=H, lp=lp2)
        hs.append(h)
    svc = np.concatenate([h["service"] for h in hs])
    c = np.zeros(lp2.n)
    c[svc] = 1.0
    r = _solve(lp2, c)
    return float(r.fun) if r.status == 0 else float("nan")
