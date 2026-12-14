"""
Stage 4B: feeder-wide coordination of flexible demand across several transformers.

Two coordination architectures, run on identical inputs:

  independent   each transformer runs the EXISTING SuryaSetu optimiser (optimiser.plan) on its own devices, its own
                forecast and its own local limits. It knows nothing about the feeder head, branches or other DTs.
  coordinated   ONE linear programme holds every transformer's problem, each built by the SAME code
                (optimiser.build_plan) with the same objective terms, plus SHARED constraints:
                  feeder head    -L_head <= sum_t net_t[k] <= L_head            (kW, every horizon block k)
                  branch b       -L_b    <= sum_{t below b} net_t[k] <= L_b     (kW, for branches with a capacity)
                L = configured kVA x power factor (an active-power limit; see feeder.FeederConfig.head_limit_kw).

Objective: unchanged. The coordinated objective is the SUM of the per-transformer objectives (purchase cost,
ageing, 70 % soft cap, 100 % hard-cap penalty, reverse flow, ramp, household bills, comfort slack). No feeder term
is added. Consequence: when no shared constraint binds, the coordinated LP separates into the independent LPs and
gives the same optimum (equal objective; schedules may differ only where the LP has ties).

Shared constraints are HARD. If they cannot all be met, or if meeting them would leave any transformer above its
100 % nameplate cap (handbook Step 4B: the feeder total may not be met by violating a local limit), the solve is
lexicographic, so the objective is still never altered:
  1. minimise the total violation of every hard limit, in kWh with equal weight:
       V* = dt x [ sum(shared slack, kW) + sum_t pf_t x (transformer kVA above 100 %) ]
     subject to every device constraint;
  2. re-solve the ORIGINAL objective with that total <= V* (plus a tiny tolerance).
The plan is then flagged "relaxed", with the violation by constraint and block, and nothing is reported as a
successful intervention while a limit is violated.

Devices stay on their own transformer: each device's power appears only in its own transformer's balance row, so
spare capacity at another transformer is never available to it. Coordination can only RE-TIME flexible load.

Electrical boundary: active-power accounting only (no voltage, current, losses, reactive power or unbalance).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

from .config import BLOCKS, DT_H
from .optimiser import LP, Forecast, build_plan, extract, plan
from .simulate import (RunResult, _baseline_cmd, end_states, flatten, initial_states, physics,
                       physics_unsupplied, thermostat_kw)

RELAX_TOL_KWH = 1e-6
SERVICE_TOLS = (1e-4, 1e-3, 1e-2)  # aggregate household-service slack tolerance ladder (kWh / K-block units)
# EXPERIMENTAL fallback objectives (objective study after Stage 4B review; NOT production — production is "l1"):
#   "l1"       production: minimise total violation energy (kWh), then the original objective
#   "minimax"  minimise the maximum NORMALISED violation (fraction of each constraint's own configured limit),
#              then the original objective
#   "lex"      minimise the maximum normalised violation; among plans within ZTOL of it, minimise total violation
#              energy (kWh); then the original objective
FALLBACKS = ("l1", "minimax", "lex")
ZTOL_REL, ZTOL_ABS = 1e-4, 1e-5    # "same or nearly the same" maximum normalised violation


@dataclass(frozen=True)
class SharedLimit:
    name: str                 # "head:FDR-01" or "branch:BR-02"
    tx: tuple                 # indices of the transformers whose net loads it sums
    limit_kw: float           # active-power limit, both flow directions
    limit_kva: float          # configured apparent-power capacity
    power_factor: float       # used to convert kVA to kW
    # City PoC (parent-level constraint): optional time-of-day limit, 96 values (kW), e.g. the capacity a parent node
    # (primary feeder, substation) leaves for this feeder after its other loads. None (default) = the scalar limit_kw
    # in every block, which is exactly the accepted Stage 4B-4D behaviour. limit_kw stays the reference value.
    limit_kw_t: tuple | None = None


def limit_vec(L, t0, H=BLOCKS):
    """The limit of SharedLimit L over the planning horizon starting at block t0 (kW). A time-varying limit is
    indexed by time of day and wraps past midnight (the next day is assumed to repeat it)."""
    if L.limit_kw_t is None:
        return np.full(H, L.limit_kw)
    a = np.asarray(L.limit_kw_t, float)
    return a[(int(t0) + np.arange(H)) % a.size]


def limit_at(L, b):
    """The limit of SharedLimit L at block b of the day (kW)."""
    return L.limit_kw if L.limit_kw_t is None else float(L.limit_kw_t[int(b) % len(L.limit_kw_t)])


def shared_limits(fcfg, include_head=True, include_branches=True):
    """Shared constraints of a FeederConfig, in kW (head always configured; branches only if capacity_kva set)."""
    order = [t.id for t in fcfg.transformers]
    out = []
    if include_head:
        out.append(SharedLimit(f"head:{fcfg.feeder.id}", tuple(range(len(order))), fcfg.head_limit_kw(),
                               float(fcfg.feeder.head_capacity_kva), float(fcfg.feeder.head_power_factor)))
    if include_branches:
        for b in fcfg.branches:
            if b.limit_kw() is not None:
                out.append(SharedLimit(f"branch:{b.id}", tuple(order.index(t) for t in fcfg.transformers_under(b.id)),
                                       b.limit_kw(), float(b.capacity_kva), float(b.power_factor)))
    return out


def _solve(lp: LP, c=None):
    """LP.solve without raising, with an optional objective override (used for the violation-minimising pass)."""
    c = np.concatenate(lp.c) if c is None else c
    bounds = np.column_stack([np.concatenate(lp.lb), np.concatenate(lp.ub)])
    bounds = [(lo, None if np.isinf(hi) else hi) for lo, hi in bounds]
    A_eq = coo_matrix((np.concatenate(lp.eq_v), (np.concatenate(lp.eq_r), np.concatenate(lp.eq_c))),
                      shape=(lp.neq, lp.n)).tocsr() if lp.neq else None
    A_ub = coo_matrix((np.concatenate(lp.ub_v), (np.concatenate(lp.ub_r), np.concatenate(lp.ub_c))),
                      shape=(lp.nub, lp.n)).tocsr() if lp.nub else None
    return linprog(c, A_ub=A_ub, b_ub=np.concatenate(lp.ub_b) if lp.nub else None,
                   A_eq=A_eq, b_eq=np.concatenate(lp.eq_b) if lp.neq else None, bounds=bounds, method="highs")


def feeder_plan(tx_inputs, t0, limits, H=BLOCKS, fallback="l1"):
    """One coordinated rolling-horizon step. `fallback` selects the infeasibility objective (see FALLBACKS);
    "l1" is production and is the default; the others are an EXPERIMENTAL comparison only.
    tx_inputs: list of (cfg, devices, states, Forecast), one per transformer (devices = its enrolled devices).
    Returns (plans, info). plans[i] has the same keys as optimiser.plan's output."""
    if fallback not in FALLBACKS:
        raise ValueError(fallback)
    t_start = time.time()
    lp = LP()
    handles = []
    for inp in tx_inputs:
        cfg, devs, st, fc = inp[:4]
        if len(inp) > 4 and inp[4]:                       # Stage 4D: household override (fixed first block)
            lp, h = build_plan(cfg, devs, st, t0, fc, fixed=inp[4], H=H, lp=lp)
        else:
            lp, h = build_plan(cfg, devs, st, t0, fc, H=H, lp=lp)
        handles.append(h)
    slacks = []
    for L in limits:
        nets = [handles[i]["net"] for i in L.tx]
        pos = len(lp.ub)
        sp = lp.var(H, 0.0, 0.0, 0.0)                    # import-side violation (kW); fixed at 0 unless relaxed
        sn = lp.var(H, 0.0, 0.0, 0.0)                    # export-side violation (kW)
        lp.le(nets + [sp], [1.0] * len(nets) + [-1.0], limit_vec(L, t0, H))
        lp.le(nets + [sn], [-1.0] * len(nets) + [-1.0], limit_vec(L, t0, H))
        slacks.append((L, pos, sp, sn))
    # Level 0 — household service first (handbook Step 2: "no strategy obtains a better peak by leaving EVs short";
    # Step 3: an EV is only flexible if its required energy can still be delivered). Solve once with the shared
    # limits switched off (this is the separable, independent optimum) and cap every household-service slack
    # (EV energy at departure, pump/geyser/inverter readiness and reserve, AC comfort) at that level. Network relief
    # can then come only from genuine flexibility, never from a household requirement.
    svc = np.concatenate([h["service"] for h in handles]) if handles else np.zeros(0, int)
    service_ref_kwh = 0.0
    if slacks:
        for _, pos, _, _ in slacks:
            lp.ub[pos][:] = np.inf
            lp.ub[pos + 1][:] = np.inf
        r0 = _solve(lp)
        if r0.status != 0:
            raise RuntimeError(f"feeder LP service-reference pass failed: {r0.message}")
        x0 = r0.x[svc]
        service_ref_kwh = float(x0.sum())
        # one aggregate row (numerically robust): sum of service slack <= reference + tolerance. When the reference
        # is zero (the normal case) this forces every service slack to zero.
        svc_row = len(lp.ub_b)
        lp.le([np.array([j]) for j in svc], [1.0] * len(svc), [service_ref_kwh + SERVICE_TOLS[0]])
        for _, pos, _, _ in slacks:
            lp.ub[pos][:] = 0.0
            lp.ub[pos + 1][:] = 0.0
    svc_tol = [SERVICE_TOLS[0] if slacks else None]

    def solve_cap(c=None, need_feasible=False):
        """Solve; if the service row makes a must-be-feasible pass infeasible (numerical), loosen it stepwise."""
        r = _solve(lp, c)
        if slacks and need_feasible and r.status == 2:
            for tol in SERVICE_TOLS[1:]:
                lp.ub_b[svc_row][0] = service_ref_kwh + tol
                svc_tol[0] = tol
                r = _solve(lp, c)
                if r.status != 2:
                    break
            if r.status == 2:                               # never expected; recorded and reported, not hidden
                lp.ub_b[svc_row][0] = 1e9
                svc_tol[0] = float("inf")
                r = _solve(lp, c)
        return r

    res = solve_cap()
    status, vstar = "optimal", 0.0
    exp_info = {}
    # Level 1 — handbook Step 4B: a schedule may not meet the shared limits by pushing a transformer past its
    # nameplate (the 100 % hard cap is a penalised soft constraint inside each transformer block). So the violation
    # pass runs when the shared limits are infeasible OR when the plan breaches any transformer's 100 % cap.
    local_breach = res.status == 0 and any(res.x[h["ov2"]].max() > 1e-6 for h in handles)
    if slacks and (res.status == 2 or local_breach):
        for _, pos, _, _ in slacks:
            lp.ub[pos][:] = np.inf
            lp.ub[pos + 1][:] = np.inf
        cols = [np.r_[sp, sn] for _, _, sp, sn in slacks] + [h["ov2"] for h in handles]
        wts = [np.full(2 * H, DT_H) for _ in slacks] + [np.full(H, h["pf"] * DT_H) for h in handles]   # all in kWh
        allv, w = np.concatenate(cols), np.concatenate(wts)
        c1 = np.zeros(lp.n)
        c1[allv] = w
        if fallback == "l1":                                # PRODUCTION path (unchanged)
            r1 = solve_cap(c1, need_feasible=True)
            if r1.status != 0:
                raise RuntimeError(f"feeder LP violation pass failed: {r1.message}")
            vstar = float(r1.fun)
            # Level 2 — the original objective, unchanged, within the minimum violation
            lp.le([np.array([j]) for j in allv], list(w), [vstar * (1 + 1e-7) + RELAX_TOL_KWH])
            res = _solve(lp)
            if res.status == 2:                             # numerical: loosen the violation cap slightly
                lp.ub_b[-1][0] = vstar * (1 + 1e-5) + 1e-4
                res = _solve(lp)
        else:                                               # EXPERIMENTAL minimax / lexicographic
            zstar, vstar, res = _minimax_fallback(lp, slacks, handles, tx_inputs, H, allv, w, solve_cap,
                                                  lexicographic=(fallback == "lex"))
            exp_info["max_normalised_violation_planned"] = zstar
        status = "relaxed"
    if res.status != 0:
        raise RuntimeError(f"feeder LP failed ({res.status}): {res.message}")
    x = res.x
    plans = [extract(x, res.fun, h, inp[3]) for h, inp in zip(handles, tx_inputs)]
    per_limit = {}
    for L, _, sp, sn in slacks:
        s = sum(x[handles[i]["net"]] for i in L.tx)
        lv = L.limit_kw if L.limit_kw_t is None else limit_vec(L, t0, H)
        per_limit[L.name] = dict(planned_max_kw=float(s.max()), planned_min_kw=float(s.min()), limit_kw=L.limit_kw,
                                 binding_now=bool(abs(abs(s[0]) - limit_at(L, t0)) < 1e-6 or x[sp][0] > 1e-6 or x[sn][0] > 1e-6),
                                 binding_blocks=int((np.abs(np.abs(s) - lv) < 1e-6).sum()),
                                 planned_violation_kw_max=float(max(x[sp].max(), x[sn].max())),
                                 planned_violation_blocks=int(((x[sp] > 1e-6) | (x[sn] > 1e-6)).sum()))
    info = dict(t0=int(t0), status=status, solve_s=time.time() - t_start, n_vars=int(lp.n),
                n_rows=int(lp.neq + lp.nub), min_violation_kwh=vstar, limits=per_limit,
                service_slack_ref=service_ref_kwh, service_slack_plan=float(x[svc].sum()), service_cols=int(len(svc)), service_tol=svc_tol[0],
                local_hardcap_planned_kw=[float(x[h["ov2"]].max()) for h in handles], fallback=fallback, **exp_info)
    return plans, info


def _minimax_fallback(lp, slacks, handles, tx_inputs, H, allv, w, solve_cap, lexicographic):
    """EXPERIMENTAL (not production). Level 1: minimise z, the largest violation of any hard limit expressed as a
    fraction of THAT limit (shared limits: kW slack / kW limit; transformers: kVA above the 100 % hard cap / the
    hard-cap kVA). Level 2 (lexicographic only): with z <= z*(1+ZTOL_REL)+ZTOL_ABS, minimise total violation energy
    (kWh, the production measure). Level 3: the ORIGINAL objective within both caps. Household service is already
    capped (level 0) by the caller. Returns (z*, total violation kWh of the chosen plan, final result)."""
    z = lp.var(1, 0.0, np.inf, 0.0)
    for L, _, sp, sn in slacks:
        for v in (sp, sn):
            lp.le([v, z], [1.0 / L.limit_kw, -1.0], np.zeros(H))
    for h, (cfg, _, _, _) in zip(handles, tx_inputs):
        lim_kva = cfg.opt.loading_hard_cap * cfg.dt.rating_kva
        lp.le([h["ov2"], z], [1.0 / lim_kva, -1.0], np.zeros(H))
    cz = np.zeros(lp.n)
    cz[z] = 1.0
    r1 = solve_cap(cz, need_feasible=True)
    if r1.status != 0:
        raise RuntimeError(f"feeder LP minimax pass failed: {r1.message}")
    zstar = float(r1.fun)
    lp.le([z], [1.0], [zstar * (1 + ZTOL_REL) + ZTOL_ABS])
    zrow = len(lp.ub_b) - 1
    wl = np.zeros(lp.n)
    wl[allv] = w
    if lexicographic:
        r2 = solve_cap(wl, need_feasible=True)
        if r2.status == 2:                                  # numerical: loosen the z cap
            lp.ub_b[zrow][0] = zstar * (1 + 1e-3) + 1e-4
            r2 = solve_cap(wl, need_feasible=True)
        if r2.status != 0:
            raise RuntimeError(f"feeder LP lexicographic L1 pass failed: {r2.message}")
        vstar = float(r2.fun)
        lp.le([np.array([j]) for j in allv], list(w), [vstar * (1 + 1e-7) + RELAX_TOL_KWH])
    res = _solve(lp)
    if res.status == 2:
        lp.ub_b[zrow][0] = zstar * (1 + 1e-3) + 1e-4
        if lexicographic:
            lp.ub_b[-1][0] = vstar * (1 + 1e-5) + 1e-4
        res = _solve(lp)
    if not lexicographic and res.status == 0:
        # slack columns carry no cost at level 3 and may float up to z; measure the plan's actual violation instead
        x = res.x
        vstar = 0.0
        for L, _, _, _ in slacks:
            f = sum(x[handles[i]["net"]] for i in L.tx)
            vstar += float(np.clip(np.abs(f) - L.limit_kw, 0, None).sum() * DT_H)
        for h, (cfg, _, _, _) in zip(handles, tx_inputs):
            lim_kva = cfg.opt.loading_hard_cap * cfg.dt.rating_kva
            vstar += float((np.clip(x[h["net"]] / h["pf"] - lim_kva, 0, None) * h["pf"]).sum() * DT_H)
    return zstar, (vstar if res.status == 0 else float("nan")), res


# ============================================================================================ simulation
@dataclass
class FeederRun:
    mode: str
    results: list                         # RunResult per transformer
    logs: list = field(default_factory=list)   # one dict per (re)plan
    solve_s: float = 0.0
    wall_s: float = 0.0
    warm_relaxed: int = 0                 # relaxed re-plans during chain_feeder's warm-up days (not in `logs`)
    exec_log: list = field(default_factory=list)   # Stage 4D: execution-guard record per transformer (if enabled)


def run_feeder_day(txs, mode, limits=(), plan_every=4, fallback="l1", planner_guard=None, exec_guard=None):
    """Simulate one day of several transformers in lockstep, re-planning every `plan_every` blocks.

    txs: list of dicts with keys cfg, homes, act (DayInputs), forecast (dict base/solar/temp/price),
         enrolled (device mask or None), init (end-state dict or None).
    mode: "independent" (optimiser.plan per transformer; reproduces simulate.run_day "suryasetu" exactly)
          or "coordinated" (feeder_plan over all transformers with `limits`).
    The block logic below mirrors simulate.run_day's "suryasetu" branch line for line (no battery), so the two modes
    differ ONLY in the planner.

    Stage 4D (all OFF by default; with them off the code path is the accepted one):
      txs[i]["overrides"] - household one-tap overrides (simulate.Override), as in simulate.run_day
      txs[i]["ack"]       - device acknowledgement mask; a device that did not acknowledge runs as the household does
      planner_guard       - "G1" / "G2": service_guard.guarded_plan (network-gated household-service guard)
      exec_guard          - dict(ev=bool, margin_blocks=int, band_cap_kh=float|None): execution-time safety net,
                            granted only within live network headroom (never forces a network violation)
    Stage 11B (OFF by default; absent or None leaves every code path as accepted):
      txs[i]["supply"]    - boolean (96,) supply availability of that transformer's homes. In a block without supply
                            no home draws power: base load, PV (inverter anti-islanding) and every device are off, and
                            device stores evolve with zero input (simulate.physics_unsupplied), so EV charge, comfort,
                            tanks and metered service carry the deficit forward. The planner is not told about the
                            outage in advance (an unplanned fault); it re-plans at the first supplied block after an
                            interruption from the actual device states. Each result gains .supply and .outage
                            (unserved base energy, unserved metered-device service energy)."""
    if mode not in ("independent", "coordinated"):
        raise ValueError(mode)
    if any(getattr(L, "limit_kw_t", None) is not None for L in limits) and (fallback != "l1" or planner_guard):
        raise NotImplementedError("time-varying shared limits (City PoC) are supported only with fallback='l1' "
                                  "and no planner_guard")
    t_wall = time.time()
    S_ = []
    for x in txs:
        devs = flatten(x["homes"])
        n = len(devs)
        enrolled = np.ones(n, bool) if x.get("enrolled") is None else np.asarray(x["enrolled"], bool)
        ctrl = [i for i in range(n) if enrolled[i]]
        fcd = x["forecast"]
        if not enrolled.all():
            from .twin import ac_baseline, ac_warm_start
            extra = np.zeros(BLOCKS)
            for i in range(n):
                if not enrolled[i]:
                    d = devs[i]
                    extra += ac_baseline(d, fcd["temp"], ac_warm_start(d, fcd["temp"]))[0] \
                        if (d.kind == "ac" and not d.params.get("svc")) else d.params.get("b_fc", d.baseline_kw)
            fcd = dict(fcd, base=fcd["base"] + extra)
        temp = x["act"].temp
        s = initial_states(devs, temp)
        if x.get("init"):
            for i, d in enumerate(devs):
                if (d.home, d.kind) in x["init"]:
                    s[i] = x["init"][(d.home, d.kind)]
        S = np.zeros((n, BLOCKS + 1))
        S[:, 0] = s
        ov_map = {}
        for o in (x.get("overrides") or ()):
            for di, d in enumerate(devs):
                if d.home == o.home and d.kind == o.kind:
                    for bb in range(o.start, o.end):
                        ov_map.setdefault(bb, set()).add(di)
        ackm = None if x.get("ack") is None else np.asarray(x["ack"], bool)
        sup = None if x.get("supply") is None else np.asarray(x["supply"], bool)
        if sup is not None and sup.shape != (BLOCKS,):
            raise ValueError("supply must be a boolean array of 96 blocks")
        cfg_t = x["cfg"]
        S_.append(dict(devs=devs, n=n, enrolled=enrolled, ctrl=ctrl, fc=fcd, temp=temp, s=s, S=S,
                       P=np.zeros((n, BLOCKS)), C=np.zeros((n, BLOCKS)), current=None,
                       unmet={"water_kwh": 0.0, "hot_water_kwh": 0.0, "inverter_kwh": 0.0, "ev_kwh": 0.0,
                              "ac_kelvin_blocks": 0.0}, solve_s=0.0,
                       ov_map=ov_map, ackm=ackm, FM=np.zeros((n, BLOCKS), bool), forced={}, band=np.zeros(n),
                       sup=sup, svc_unserved=np.zeros(n),
                       lim_kw=cfg_t.opt.loading_hard_cap * cfg_t.dt.rating_kva * cfg_t.dt.power_factor,
                       xlog=dict(ev_forced_kwh=0.0, ev_blocked_kwh=0.0, ev_events=0, ev_blocked_events=0,
                                 ac_repay_kwh=0.0, ac_blocked_kwh=0.0, ac_cap_events=0, ac_blocked_events=0)))
    key = {"pump": "water_kwh", "geyser": "hot_water_kwh", "inverter": "inverter_kwh", "ev": "ev_kwh",
           "ac": "ac_kelvin_blocks"}
    logs = []
    t_solve = 0.0
    for b in range(BLOCKS):
        any_forced = False
        for z in S_:                                     # Stage 4D: household overrides (as simulate.run_day)
            z["forced"] = {}
            for di in z["ov_map"].get(b, ()):
                d = z["devs"][di]
                fv = thermostat_kw(d, z["s"][di], z["temp"][b], d.params["tset"]) \
                    if (d.kind == "ac" and not d.params.get("svc")) else d.p_max
                z["forced"][di] = physics(d, z["s"][di], fv, b, z["temp"][b])[1]
            any_forced |= bool(z["forced"])
        restored = any(z["sup"] is not None and b > 0 and z["sup"][b] and not z["sup"][b - 1] for z in S_)
        if S_[0]["current"] is None or b % plan_every == 0 or any_forced or restored:
            fcs = []
            for z in S_:
                roll = (b + np.arange(BLOCKS)) % BLOCKS
                fc = Forecast(base_kw=z["fc"]["base"][roll], solar_kw=z["fc"]["solar"][roll],
                              temp=z["fc"]["temp"][roll], price=z["fc"]["price"][roll])
                for i in z["ctrl"]:
                    pr = z["devs"][i].params
                    if z["devs"][i].kind == "ev" and "avail_fc" in pr:
                        plugged = bool(pr["avail"][b])
                        av = pr["avail_fc"].copy()
                        if plugged:
                            av[b:] = pr["avail"][b:]
                        av[:b] = pr["avail"][:b]
                        pr["avail_plan"] = av
                        pr["need_plan"] = pr["need_kwh"] if (plugged and b > pr["depart_block"]) else pr["need_fc"]
                fcs.append(fc)
            t1 = time.time()
            fxs = [{z["ctrl"].index(i): v for i, v in z["forced"].items() if i in z["ctrl"]} for z in S_]
            if planner_guard is not None:                # Stage 4D experimental household-service guard
                from .service_guard import guarded_plan
                if mode == "independent":
                    subs, infos = [], []
                    for z, fc, x, fx in zip(S_, fcs, txs, fxs):
                        t2 = time.time()
                        sp, inf = guarded_plan([(x["cfg"], [z["devs"][i] for i in z["ctrl"]], z["s"][z["ctrl"]], fc,
                                                 fx)], b, (), planner_guard)
                        subs.append(sp[0])
                        infos.append(inf)
                        z["solve_s"] += time.time() - t2
                    logs.append(dict(t0=b, status="relaxed" if any(i["status"] == "relaxed" for i in infos)
                                     else "optimal", solve_s=time.time() - t1, guard=planner_guard, per_tx=infos,
                                     service_min_planned=sum(i["service_min_planned"] for i in infos),
                                     network_forced_service=sum(i["network_forced_service"] for i in infos)))
                else:
                    subs, info = guarded_plan([(x["cfg"], [z["devs"][i] for i in z["ctrl"]], z["s"][z["ctrl"]], fc,
                                                fx) for z, fc, x, fx in zip(S_, fcs, txs, fxs)], b, limits,
                                              planner_guard)
                    logs.append(info)
            elif mode == "independent":
                subs = []
                for z, fc, x, fx in zip(S_, fcs, txs, fxs):
                    t2 = time.time()
                    subs.append(plan(x["cfg"], [z["devs"][i] for i in z["ctrl"]], z["s"][z["ctrl"]], b, fc, fixed=fx,
                                     battery_soc=None))
                    z["solve_s"] += time.time() - t2
                logs.append(dict(t0=b, status="optimal", solve_s=time.time() - t1))
            else:
                subs, info = feeder_plan([(x["cfg"], [z["devs"][i] for i in z["ctrl"]], z["s"][z["ctrl"]], fc)
                                          + ((fx,) if fx else ()) for z, fc, x, fx in zip(S_, fcs, txs, fxs)],
                                         b, limits, fallback=fallback)
                logs.append(info)
            t_solve += time.time() - t1
            for z, sub in zip(S_, subs):
                cur = dict(sub)
                cur["p"] = np.zeros((z["n"], BLOCKS))
                cur["p"][z["ctrl"]] = sub["p"]
                cur["t0"] = b
                z["current"] = cur
        for z in S_:
            devs, s, cur = z["devs"], z["s"], z["current"]
            k = b - cur["t0"]
            cmd = cur["p"][:, k].copy()
            for i in z["ctrl"]:
                pr = devs[i].params
                if pr.get("svc") and "b_fc" in pr:
                    cmd[i] = pr["b"][b] + cmd[i] - pr["b_fc"][b]
                    if pr.get("only_when_on") and pr["b"][b] <= 0:
                        cmd[i] = 0.0
            for i in range(z["n"]):
                if not z["enrolled"][i]:
                    cmd[i] = _baseline_cmd(devs[i], s[i], b, z["temp"][b])
            z["C"][:, b] = cmd
            if z["ackm"] is not None:                    # no acknowledgement: the device runs as the household runs it
                for i in np.where(~z["ackm"])[0]:
                    cmd[i] = _baseline_cmd(devs[i], s[i], b, z["temp"][b])
            for di, val in z["forced"].items():
                cmd[di] = val
                z["FM"][di, b] = True
            z["cmd_now"] = cmd
        if exec_guard:
            _exec_guard(S_, txs, b, limits if mode == "coordinated" else (), exec_guard)
        for z in S_:
            devs, s, cmd = z["devs"], z["s"], z["cmd_now"]
            off = z["sup"] is not None and not z["sup"][b]
            for i, d in enumerate(devs):
                if off:                                  # Stage 11B: no supply in this block
                    s2, pa, um, lost = physics_unsupplied(d, s[i], b, z["temp"][b])
                    z["svc_unserved"][i] += lost
                else:
                    s2, pa, um = physics(d, s[i], float(cmd[i]), b, z["temp"][b])
                s[i] = s2
                z["P"][i, b] = pa
                z["unmet"][key[d.kind]] += um
                if d.kind == "ac" and d.params.get("svc"):
                    z["band"][i] += max(-s2, 0.0) * d.params.get("k_per_kwh", 0.0) * DT_H
            z["S"][:, b + 1] = s
    results = []
    for z, x in zip(S_, txs):
        net = x["act"].base_kw.sum(0) - x["act"].solar_kw.sum(0) + z["P"].sum(0)
        if z["sup"] is not None:                         # Stage 11B: unsupplied blocks draw and export nothing
            net = np.where(z["sup"], net, 0.0)
        results.append(RunResult("suryasetu" if mode == "independent" else "feeder", z["P"], z["S"], net, z["unmet"],
                                 None, [], z["solve_s"] if mode == "independent" else t_solve, cmd_kw=z["C"],
                                 ack=z["ackm"], forced=z["FM"] if z["ov_map"] else None))
        if z["sup"] is not None:
            off = ~z["sup"]
            results[-1].supply = z["sup"].copy()
            results[-1].outage = dict(
                blocks=int(off.sum()), base_unserved_kwh=float(x["act"].base_kw[:, off].sum() * DT_H),
                base_unserved_kwh_per_home=(x["act"].base_kw[:, off].sum(1) * DT_H).tolist(),
                pv_not_generated_kwh=float(x["act"].solar_kw[:, off].sum() * DT_H),
                svc_unserved_kwh=float(z["svc_unserved"].sum()),
                svc_unserved_kwh_per_device=z["svc_unserved"].tolist())
    fr = FeederRun(mode, results, logs, t_solve, time.time() - t_wall)
    if exec_guard:
        fr.exec_log = [dict(z["xlog"]) for z in S_]
    return fr


def _exec_guard(S_, txs, b, limits, eg):
    """Stage 4D execution-time safety net (EXPERIMENTAL). For acknowledged, non-overridden, enrolled devices:
      EV departure guarantee: charge at the maximum when the energy still due can no longer be delivered in the
      plug-in time left (minus `margin_blocks`);
      AC comfort-band cap per controlled zone: once a zone's band use today (K.h above the household's own setting)
      would exceed `band_cap_kh`, repay its comfort debt now.
    Extra power is granted ONLY within live network headroom - the transformer's hard cap and, in coordinated mode,
    every shared limit - so the guard never forces a network violation; what it could not grant is logged."""
    margin = int(eg.get("margin_blocks", 1))
    cap = eg.get("band_cap_kh")
    tent, net = [], []
    for z, x in zip(S_, txs):
        pa = np.array([physics(d, z["s"][i], float(z["cmd_now"][i]), b, z["temp"][b])[1]
                       for i, d in enumerate(z["devs"])])
        tent.append(pa)
        net.append(float(x["act"].base_kw[:, b].sum() - x["act"].solar_kw[:, b].sum() + pa.sum()))
    head_local = [z["lim_kw"] - nt for z, nt in zip(S_, net)]
    head_shared = {L.name: limit_at(L, b) - sum(net[i] for i in L.tx) for L in limits}
    for zi, z in enumerate(S_):
        devs, s, cmd, pa = z["devs"], z["s"], z["cmd_now"], tent[zi]
        reqs = []
        for i in z["ctrl"]:
            if (z["ackm"] is not None and not z["ackm"][i]) or i in z["forced"]:
                continue
            d, pr = devs[i], devs[i].params
            if d.kind == "ev" and eg.get("ev", True) and pr["avail"][b]:
                due = pr.get("need_due", pr["need_kwh"])
                dep = pr["depart_block"]
                if b <= dep:
                    rem, left = max(due - s[i], 0.0), int(np.sum(pr["avail"][b:dep + 1]))
                else:
                    rem, left = max(pr["need_kwh"] - s[i], 0.0), int(np.sum(pr["avail"][b:])) + dep + 1
                if rem > 1e-9 and rem >= (left - margin) * d.p_max * DT_H - 1e-9:
                    want = min(d.p_max, max(max(pr["need_kwh"], due) * 1.3 - s[i], 0) / DT_H)
                    if want > pa[i] + 1e-9:
                        reqs.append((0, i, want - pa[i], "ev"))
            elif d.kind == "ac" and pr.get("svc") and cap is not None:
                debt_k = max(-s[i], 0.0) * pr.get("k_per_kwh", 0.0)
                if debt_k > 0 and z["band"][i] + debt_k * DT_H > cap:
                    bnow = pr["b"][b]
                    want = min(max(d.p_max, bnow), bnow + max(-s[i], 0.0) / DT_H)
                    if want > pa[i] + 1e-9:
                        reqs.append((1, i, want - pa[i], "ac"))
        for _, i, need, kind in sorted(reqs):
            room = head_local[zi]
            for L in limits:
                if zi in L.tx:
                    room = min(room, head_shared[L.name])
            grant = min(need, max(room, 0.0))
            cmd[i] = pa[i] + grant
            head_local[zi] -= grant
            for L in limits:
                if zi in L.tx:
                    head_shared[L.name] -= grant
            lg = z["xlog"]
            if kind == "ev":
                lg["ev_events"] += 1
                lg["ev_forced_kwh"] += grant * DT_H
                if need - grant > 1e-9:
                    lg["ev_blocked_events"] += 1
                    lg["ev_blocked_kwh"] += (need - grant) * DT_H
            else:
                lg["ac_cap_events"] += 1
                lg["ac_repay_kwh"] += grant * DT_H
                if need - grant > 1e-9:
                    lg["ac_blocked_events"] += 1
                    lg["ac_blocked_kwh"] += (need - grant) * DT_H


def oracle_devices(homes):
    """DIAGNOSTIC ONLY (not deployable). Give the planner perfect foresight of each device's uncontrolled behaviour
    for the day: metered AC / pump use (`b_fc` := actual `b`; the AC's on-window from actual use) and EV sessions
    (`avail_fc`, `need_fc` := actual). Only the forecast fields change; what physics must serve (`b`, `avail`,
    `need_kwh`) is untouched. Devices are rebuilt by `day()` on every call, so nothing leaks between runs."""
    for h in homes:
        for d in h.devices:
            pr = d.params
            if pr.get("svc") and "b_fc" in pr:
                pr["b_fc"] = np.asarray(pr["b"], float).copy()
                if d.kind == "ac":
                    pr["avail"] = pr["b_fc"] > 0
            if d.kind == "ev" and "avail_fc" in pr:
                pr["avail_fc"] = np.asarray(pr["avail"]).copy()
                pr["need_fc"] = pr["need_kwh"]
    return homes


def chain_feeder(net, date, mode, limits=(), every=4, warm_every=12, warm_days=4, enrol=True, forecast="persistence",
                 fallback="l1", planner_guard=None, exec_guard=None, household_fn=None, supply=None):
    """Like run_prototype.chain, for all transformers of a feeder.Network at once: `warm_days` chained days in the
    same mode (re-plan every `warm_every`), then the measured day (re-plan every `every`).
    forecast: "persistence" (default; the deployable forecast used in Stages 2-3: mean of the previous 7 days) or
    "oracle" (DIAGNOSTIC ONLY, not deployable: the planner sees each day's actual uncontrolled load and PV; used to
    separate the value of coordination from the quality of the forecast).
    Stage 4C: `forecast` may also be a provider object with methods base(tid, day, act) -> uncontrolled-load
    forecast (kW, 96), temp(tid, day, act) -> the planner's temperature forecast, adjust(tid, day, homes) -> sets
    device forecast fields only. The provider must use only information available at decision time.
    Returns (per-transformer list of (homes, inputs, RunResult), FeederRun of the measured day)."""
    from . import realdt as R
    provider = forecast if not isinstance(forecast, str) else None
    if provider is None and forecast not in ("persistence", "oracle"):
        raise ValueError(forecast)

    def fbase(t, day, act):
        if provider is not None:
            return provider.base(t, day, act)
        if forecast == "oracle":
            return act.base_kw.sum(0) - act.solar_kw.sum(0)
        return R.persistence_forecast(net.dt[t], day)

    def ftemp(t, day, act):
        return act.temp if provider is None else provider.temp(t, day, act)

    def day(t, p):
        hp, ap = net.dt[t].day(p)
        if provider is not None:
            provider.adjust(t, p, hp)
        elif forecast == "oracle":
            oracle_devices(hp)
        return hp, ap
    tids = [t.id for t in net.cfg.transformers]
    enr = {t: (net.scen[t].enrol_fn(net.dt[t]) if enrol else None) for t in tids}
    d = pd.Timestamp(date)
    init = {t: None for t in tids}
    warm_relaxed = 0
    for k in range(warm_days, 0, -1):
        p = d - pd.Timedelta(days=k)
        txs, hs = [], {}
        for t in tids:
            hp, ap = day(t, p)
            hs[t] = hp
            txs.append(dict(cfg=net.txcfg[t], homes=hp, act=ap, init=init[t],
                            forecast=dict(base=fbase(t, p, ap), solar=np.zeros(BLOCKS),
                                          temp=ftemp(t, p, ap), price=ap.price),
                            enrolled=enr[t](hp) if enr[t] else None))
        if household_fn is not None:
            for t, x in zip(tids, txs):
                x.update(household_fn(t, p, x["homes"]))
        fr = run_feeder_day(txs, mode, limits, plan_every=warm_every, fallback=fallback, planner_guard=planner_guard,
                            exec_guard=exec_guard)
        warm_relaxed += sum(l.get("status") == "relaxed" for l in fr.logs)
        init = {t: end_states(hs[t], r) for t, r in zip(tids, fr.results)}
    txs, out = [], []
    for t in tids:
        h, a = day(t, d)
        txs.append(dict(cfg=net.txcfg[t], homes=h, act=a, init=init[t],
                        forecast=dict(base=fbase(t, d, a), solar=np.zeros(BLOCKS),
                                      temp=ftemp(t, d, a), price=a.price),
                        enrolled=enr[t](h) if enr[t] else None))
        out.append((h, a))
    if household_fn is not None:                         # Stage 4D: overrides / non-acknowledgement per day
        for t, x in zip(tids, txs):
            x.update(household_fn(t, d, x["homes"]))
    if supply is not None:                               # Stage 11B: measured-day supply availability per transformer
        for t, x in zip(tids, txs):
            if supply.get(t) is not None:
                x["supply"] = supply[t]
    fr = run_feeder_day(txs, mode, limits, plan_every=every, fallback=fallback, planner_guard=planner_guard,
                        exec_guard=exec_guard)
    fr.warm_relaxed = warm_relaxed
    return [(h, a, r) for (h, a), r in zip(out, fr.results)], fr
