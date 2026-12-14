"""
City PoC (Workstream D): planning and simulated execution of the non-residential assets.

Planning modes (identical assets, identical expected inputs):
  unmanaged    today's local controls (sectors.default_schedule); no optimisation
  tariff       each asset alone minimises its own bill under the (ASSUMED) C&I time-of-day tariff; network-blind
  static       fixed operating rule: discretionary consumption is held at its minimum in the rule window
               (default 18:00-22:00), the battery charges 10:00-16:00 and discharges in the window; an asset whose
               rule cannot be met without breaking its own service constraints keeps its service and drops the rule
               (reported as a rule relaxation)
  coordinated  one city LP over every asset, with every city node limit (both flow directions) and the residential
               feeder's expected load as a fixed background on its parent nodes. Lexicographic, like Engine 2's L1:
               (1) minimise the total network violation energy, (2) within it, minimise the deviation from today's
               schedule (minimum intervention), with the tariff bill as a small tie-break: sites are not pushed to a
               network limit to chase a lower bill.

Customer, process and clinical constraints are HARD in every mode: inventory bounds, operating limits, ramps,
production quotas, recovery requirements, EV departure energy, protected loads. There is no slack on them, so the
controller cannot relax them; a network limit is the only thing that may be violated, and the violation is
reported. A requirement that is impossible even in principle is capped and reported BEFORE planning
(Asset.infeasible), never hidden.

Execution: each store follows its plan against REALISED draws, arrivals and energy needs. When following the plan
would breach a service constraint (now, or later given the equipment's maximum power), execution protects the
service and records the deviation ('service protection'), even if that adds network load.
"""
from __future__ import annotations

import time

import numpy as np

from .config import BLOCKS, DT_H
from .feeder_opt import _solve
from .optimiser import LP
from .sectors import HOURS, default_schedule, window

RESERVE = 0.05        # planning reserve: inventory kept 5 % of its range inside the hard bounds (thermal, tank, buffer)
NET_RESERVE = 0.03    # planning headroom: network and contract limits are planned at 97 % (checked at 100 % on realised loads)
W_DEV = 0.02          # Rs per kW-block of deviation from today's schedule (tie-break; keeps plans near practice)
W_DEV_COORD = 1.0     # coordinated mode: Rs per kW-block of deviation (minimum intervention beyond network relief)
TARIFF_W_COORD = 0.05 # coordinated mode: weight on the tariff bill (tie-break only; bills are not chased to the limit)
LOOKAHEAD_MARGIN = 0.05  # execution look-ahead assumes future draws up to 5 % above expected
BAT_THROUGHPUT = 0.10  # Rs per kWh of battery throughput (tie-break against simultaneous charge and discharge)


def tariff_vector(t):
    """ASSUMED C&I time-of-day energy tariff (Rs/kWh, 96 blocks) from the city configuration."""
    r = np.full(BLOCKS, float(t["base_rs_kwh"]))
    r[window(*t["solar_hours"])] *= 1 - float(t["solar_discount"])
    r[window(*t["peak_hours"])] *= 1 + float(t["peak_premium"])
    return r


# ------------------------------------------------------------------------------------------------ LP pieces
def _lower_bounds(st, draw):
    """Inventory lower bounds per session step, including service requirements and end-of-day recovery."""
    lb = np.asarray(st.s_min, float).copy()
    for k, v in st.req:
        lb[k] = max(lb[k], v)
    if st.s_end_min is not None:
        lb[-1] = max(lb[-1], st.s_end_min)
    return lb


def _add_store(lp, st, price, w_dev, rule=None, p_ref=None, cost_on=True):
    """Add one store to the LP. Returns dict with 'terms' = [(idx96, coef)] of its net electrical load."""
    order = st.steps()
    K = len(order)
    draw = st.draw_fc
    h = {}
    c = price * DT_H if cost_on else np.zeros(BLOCKS)
    if st.kind == "battery":
        cu = np.asarray(st.p_max, float).copy()
        du = np.asarray(st.p_dis_max, float).copy()
        if rule is not None:
            cu[~rule["charge"]] = 0.0
            du[~rule["discharge"]] = 0.0
        pc = lp.var(BLOCKS, 0.0, cu, c + BAT_THROUGHPUT * DT_H)
        pd = lp.var(BLOCKS, 0.0, du, -c + BAT_THROUGHPUT * DT_H + (rule["reward"] if rule is not None else 0.0))
        terms = [(pc, 1.0), (pd, -1.0)]
        flow = [(pc[order], -st.eff * DT_H), (pd[order], DT_H / st.eff_dis)]
        h.update(pc=pc, pd=pd)
    else:
        lb = np.asarray(st.p_min, float).copy()
        ub = np.asarray(st.p_max, float).copy()
        if rule is not None:
            ub = np.where(rule, np.maximum(lb, 0.0), ub)
        p = lp.var(BLOCKS, lb, ub, c)
        terms = [(p, 1.0)]
        flow = [(p[order], -st.eff * DT_H)]
        h["p"] = p
        if st.ramp_kw is not None:            # ramp limit while the equipment is in service (not at shift start/end)
            on = np.flatnonzero((st.p_max[1:] > 0) & (st.p_max[:-1] > 0)) + 1
            lp.le([p[on], p[on - 1]], [1.0, -1.0], np.full(on.size, st.ramp_kw))
            lp.le([p[on], p[on - 1]], [-1.0, 1.0], np.full(on.size, st.ramp_kw))
    lb_s, ub_s = _lower_bounds(st, draw), np.asarray(st.s_max, float).copy()
    if st.kind in ("thermal", "tank", "buffer"):          # reserve for realised deviations (hard bounds unchanged)
        m = RESERVE * (np.asarray(st.s_max, float) - np.asarray(st.s_min, float))
        lb_s, ub_s = np.maximum(lb_s, np.asarray(st.s_min) + m), ub_s - m
        lb_s = np.minimum(lb_s, ub_s)
    s = lp.var(K, lb_s, ub_s)
    # s[k] - s[k-1] - eff dt p[order[k]] = -draw ; s[-1] := s0
    lp.eq([s[:1]] + [f[0][:1] for f in flow], [1.0] + [f[1] for f in flow], [st.s0 - draw[order[0]]])
    if K > 1:
        lp.eq([s[1:], s[:-1]] + [f[0][1:] for f in flow], [1.0, -1.0] + [f[1] for f in flow], -draw[order[1:]])
    h["s"] = s
    if w_dev > 0 and p_ref is not None:
        dp = lp.var(BLOCKS, 0.0, np.inf, w_dev)
        dm = lp.var(BLOCKS, 0.0, np.inf, w_dev)
        lp.eq([t for t, _ in terms] + [dp, dm], [k for _, k in terms] + [-1.0, 1.0], p_ref)
    h["terms"] = terms
    return h


def _value(x, h):
    return sum(k * x[i] for i, k in h["terms"])


def _ref(st):
    return default_schedule(st, realised=False)[0]


# ------------------------------------------------------------------------------------------------ planning
def plan(assets, mode, tariff, city=None, background=None, rule_hours=(18, 22), controllable=None):
    """Plan every store of `assets`. Returns (plans {asset: {store: p96}}, info).
    background: {node_id: kW 96} of fixed expected load (the residential feeder's forecast) for 'coordinated'.
    controllable: Stage 11C, optional set of (asset id, store name) the planner may re-plan (consented, allowlisted,
    feasible). Every other store keeps today's control: its expected unmanaged schedule is its plan and, in
    'coordinated' mode, a fixed expected load at its nodes (its demand stays represented, never dropped or counted
    twice). None = every store, exactly the City PoC behaviour."""
    if controllable is not None:
        return _plan_controllable(assets, mode, tariff, city, background, rule_hours, set(controllable))
    t0 = time.time()
    price = tariff_vector(tariff)
    plans, info = {}, dict(mode=mode, rule_relaxed=[], status="ok", solves=0)
    if mode == "unmanaged":
        for a in assets:
            plans[a.id] = {s.name: _ref(s) for s in a.stores}
        info["solve_s"] = time.time() - t0
        return plans, info
    if mode in ("tariff", "static"):
        for a in assets:
            rules = {s.name: (mode == "static" and s.flexible) for s in a.stores}

            def solve(active, stores=a.stores, contract=True):
                lp = LP()
                hs = []
                for s in stores:
                    rule = None
                    if active.get(s.name):
                        if s.kind == "battery":
                            ch, dis = window(10, 16), window(*rule_hours)
                            rule = dict(charge=ch, discharge=dis, reward=np.where(dis, -1.0, 0.0) * DT_H)
                        else:
                            rule = window(*rule_hours)
                    hs.append(_add_store(lp, s, price, W_DEV, rule=rule, p_ref=_ref(s), cost_on=(mode == "tariff")))
                ck = a.meta.get("contract_kw") if contract else None
                if ck is not None:                  # the customer's own contract demand (known to the customer)
                    k = sum(f.kw_fc for f in a.fixed) - (a.pv_kw_fc if a.pv_kw_fc is not None else 0.0)
                    terms = [t for h in hs for t in h["terms"]]
                    lp.le([i for i, _ in terms], [c for _, c in terms], np.full(BLOCKS, ck * (1 - NET_RESERVE)) - k)
                r = _solve(lp)
                info["solves"] += 1
                return r, hs

            r, hs = solve(rules)
            if r.status != 0 and any(rules.values()):
                for s in a.stores:                  # drop the rule only where it breaks that store's own service
                    if rules[s.name] and solve({s.name: True}, [s], contract=False)[0].status != 0:
                        rules[s.name] = False
                        info["rule_relaxed"].append(dict(asset=a.id, store=s.name,
                                                         reason="rule window incompatible with this load's own "
                                                                "service constraints"))
                r, hs = solve(rules)
                if r.status != 0:
                    info["rule_relaxed"] += [dict(asset=a.id, store=n, reason="rule dropped: joint infeasibility "
                                                                              "with the contract demand")
                                             for n, v in rules.items() if v]
                    r, hs = solve({})
            if r.status != 0:
                raise RuntimeError(f"{mode}: no feasible schedule for {a.id}: {r.message}")
            plans[a.id] = {s.name: _value(r.x, h) for s, h in zip(a.stores, hs)}
        info["solve_s"] = time.time() - t0
        return plans, info
    if mode != "coordinated":
        raise ValueError(mode)
    # ---- coordinated city LP
    lp = LP()
    H = {}
    for a in assets:
        for s in a.stores:
            # storage is used before customer loads are disturbed: the battery keeps the small tie-break weight
            w = W_DEV if s.kind == "battery" else W_DEV_COORD
            H[(a.id, s.name)] = _add_store(lp, s, price * TARIFF_W_COORD, w, p_ref=_ref(s))
    nodes = city.limited_nodes()
    slack = {}
    const = {}
    by_id = {a.id: a for a in assets}
    for n in nodes:
        under = set(city.assets_under(n.id))
        k = np.zeros(BLOCKS)
        for a in assets:
            if a.id in under:
                k += sum(f.kw_fc for f in a.fixed) if a.fixed else 0.0
                if a.pv_kw_fc is not None:
                    k -= a.pv_kw_fc
        for nid, bg in (background or {}).items():
            if n.id in city.path_to_root(nid):
                k += bg
        const[n.id] = k
        terms = [(i, c) for (aid, _), h in H.items() if aid in under for i, c in h["terms"]]
        vp = lp.var(BLOCKS, 0.0, np.inf, 0.0)
        vn = lp.var(BLOCKS, 0.0, np.inf, 0.0)
        L = np.full(BLOCKS, n.limit_kw * (1 - NET_RESERVE))
        lp.le([i for i, _ in terms] + [vp], [c for _, c in terms] + [-1.0], L - k)
        lp.le([i for i, _ in terms] + [vn], [-c for _, c in terms] + [-1.0], L + k)
        slack[n.id] = (vp, vn)
    cA = np.zeros(lp.n)
    allv = np.concatenate([np.r_[vp, vn] for vp, vn in slack.values()]) if slack else np.zeros(0, int)
    cA[allv] = DT_H
    rA = _solve(lp, cA)
    info["solves"] += 1
    if rA.status != 0:
        raise RuntimeError(f"city LP (violation pass) failed: {rA.message}")
    vstar = float(rA.fun)
    if allv.size:                                   # one row: total violation energy <= the minimum found
        lp.ub_r.append(np.full(allv.size, lp.nub))
        lp.ub_c.append(allv)
        lp.ub_v.append(np.full(allv.size, DT_H))
        lp.ub_b.append(np.array([vstar * (1 + 1e-6) + 1e-6]))
        lp.nub += 1
    rB = _solve(lp)
    info["solves"] += 1
    if rB.status != 0:
        raise RuntimeError(f"city LP (cost pass) failed: {rB.message}")
    x = rB.x
    for a in assets:
        plans[a.id] = {s.name: _value(x, H[(a.id, s.name)]) for s in a.stores}
    info.update(planned_violation_kwh=vstar, solve_s=time.time() - t0, n_vars=int(lp.n),
                n_rows=int(lp.neq + lp.nub),
                planned_node_violation_kwh={nid: float((x[vp].sum() + x[vn].sum()) * DT_H)
                                            for nid, (vp, vn) in slack.items()})
    return plans, info


def _plan_controllable(assets, mode, tariff, city, background, rule_hours, ctrl):
    """Stage 11C: plan only the controllable stores. Each asset is split into a planning view holding its
    controllable stores (shallow: the Store objects are shared, never modified) and the rest, whose expected
    unmanaged schedule is added to the background at the asset's node."""
    from dataclasses import replace
    t0 = time.time()
    views, fixed_bg, plans = [], {}, {}
    for a in assets:
        own = [s for s in a.stores if (a.id, s.name) not in ctrl]
        plans[a.id] = {s.name: _ref(s) for s in own}
        if own:
            fixed_bg[a.node] = fixed_bg.get(a.node, np.zeros(BLOCKS)) + sum(_ref(s) for s in own)
        views.append(replace(a, stores=[s for s in a.stores if (a.id, s.name) in ctrl]))
    if mode == "coordinated":
        bg = {k: np.asarray(v, float).copy() for k, v in (background or {}).items()}
        for nid, v in fixed_bg.items():
            bg[nid] = bg.get(nid, np.zeros(BLOCKS)) + v
        p2, info = plan(views, mode, tariff, city=city, background=bg, rule_hours=rule_hours)
    else:
        p2, info = plan([v for v in views if v.stores], mode, tariff, city=city, background=background,
                        rule_hours=rule_hours)
    for aid, d in p2.items():
        plans[aid].update(d)
    info.update(controllable=sorted(f"{a}:{s}" for a, s in ctrl), own_control=sorted(
        f"{a.id}:{s.name}" for a in assets for s in a.stores if (a.id, s.name) not in ctrl),
        solve_s=time.time() - t0)
    return plans, info


# ------------------------------------------------------------------------------------------------ execution
def execute(asset, plan_a, realised=True, supply=None, own_control=None):
    """Simulated execution of one asset's plan against realised conditions. Returns dict per store with p (kW),
    inventory, and service-protection records, plus the asset's realised net load (kW, 96)."""
    out = {}
    net = sum((f.kw if realised else f.kw_fc) for f in asset.fixed) if asset.fixed else np.zeros(BLOCKS)
    net = np.asarray(net, float).copy()
    if asset.pv_kw is not None:
        net -= asset.pv_kw if realised else asset.pv_kw_fc
    if supply is not None:                       # Stage 11B: no draw and no PV export while the connection is unsupplied
        net = np.where(supply, net, 0.0)
    for st in asset.stores:
        if own_control is not None and st.name in own_control:   # Stage 11C: today's control, reacting to realised
            p, s_, br = default_schedule(st, realised=realised, supply=supply)
            out[st.name] = _own_record(st, p, s_, br, realised)
            net += p
            continue
        p_plan = np.asarray(plan_a[st.name], float)
        order = st.steps()
        K = len(order)
        draw = st.draw if realised else st.draw_fc
        lb_req = _lower_bounds(st, st.draw_fc)
        late = st.meta.get("late_blocks", 0) if (realised and st.kind == "ev") else 0
        if st.kind == "ev" and realised:
            need_r = st.meta.get("realised_need_kwh", st.req[0][1])
            cap_e = st.p_max[order].sum() * DT_H * st.eff
            lb_req = np.asarray(st.s_min, float).copy()
            lb_req[-1] = min(need_r, cap_e)
        # backward feasibility envelope: the least inventory at each step from which the later requirements can
        # still be met at full power (expected draws for the future)
        env = lb_req.copy()
        for k in range(K - 2, -1, -1):
            t1 = order[k + 1]
            env[k] = max(env[k], env[k + 1] - st.eff * st.p_max[t1] * DT_H + st.draw_fc[t1] * (1 + LOOKAHEAD_MARGIN))
        p = np.zeros(BLOCKS)
        s = np.zeros(K)
        cur = st.s0
        prot_up = prot_dn = 0.0
        prot_blocks = []
        for k, t in enumerate(order):
            x = float(p_plan[t])
            if supply is not None and not supply[t]:     # Stage 11B: unsupplied, the equipment cannot run
                x = 0.0
            elif st.kind == "ev" and k < late:
                x = 0.0
            elif st.kind == "battery":
                if x >= 0:
                    x = min(x, max((st.s_max[k] - cur) / (st.eff * DT_H), 0.0))
                else:
                    x = -min(-x, max((cur - st.s_min[k]) * st.eff_dis / DT_H, 0.0))
            else:
                need = (env[k] - cur + draw[t]) / (st.eff * DT_H)          # power needed to stay feasible
                room = (st.s_max[k] - cur + draw[t]) / (st.eff * DT_H)
                if x < need - 1e-9:
                    y = min(st.p_max[t], need)
                    if y > x + 1e-9:
                        prot_up += (y - x) * DT_H
                        prot_blocks.append(int(t))
                    x = y
                if x > room + 1e-9:
                    y = max(st.p_min[t], room)
                    prot_dn += (x - y) * DT_H
                    x = y
            p[t] = x
            if st.kind == "battery":
                cur = cur + (st.eff * x * DT_H if x >= 0 else x * DT_H / st.eff_dis)
            else:
                cur = cur + st.eff * x * DT_H - draw[t]
            s[k] = cur
        lo_ok = all(s[k] >= np.asarray(st.s_min)[k] - 1e-6 for k in range(K))
        hi_ok = all(s[k] <= np.asarray(st.s_max)[k] + 1e-6 for k in range(K))
        rec = dict(p=p, s=s, protect_up_kwh=prot_up, protect_down_kwh=prot_dn, protect_blocks=prot_blocks,
                   bounds_ok=bool(lo_ok and hi_ok), min_margin=float(np.min(s - np.asarray(st.s_min))),
                   end=float(s[-1]))
        if st.kind == "ev":
            need = st.meta.get("realised_need_kwh", st.req[0][1]) if realised else st.req[0][1]
            rec.update(need_kwh=float(need), held_kwh=float(s[-1]), short_kwh=float(max(need - s[-1], 0.0)),
                       ready=bool(s[-1] >= need - 0.01))
        for k_, v in st.req:
            if st.kind != "ev":
                rec.setdefault("requirements", []).append(dict(step=int(k_), required=float(v), achieved=float(s[k_]),
                                                               met=bool(s[k_] >= v - 1e-6)))
        if st.s_end_min is not None and st.kind != "ev":
            rec["recovery"] = dict(required=float(st.s_end_min), achieved=float(s[-1]),
                                   met=bool(s[-1] >= st.s_end_min - 1e-6))
        out[st.name] = rec
        net += p
    return out, net


def _own_record(st, p, s, br, realised):
    rec = dict(p=p, s=s, protect_up_kwh=0.0, protect_down_kwh=0.0, protect_blocks=[], bounds_ok=not br,
               breach_blocks=br, min_margin=float(np.min(s - np.asarray(st.s_min))), end=float(s[-1]), own_control=True)
    if st.kind == "ev":
        need = st.meta.get("realised_need_kwh", st.req[0][1]) if realised else st.req[0][1]
        rec.update(need_kwh=float(need), held_kwh=float(s[-1]), short_kwh=float(max(need - s[-1], 0.0)),
                   ready=bool(s[-1] >= need - 0.01))
    for k_, v in st.req:
        if st.kind != "ev":
            rec.setdefault("requirements", []).append(dict(step=int(k_), required=float(v), achieved=float(s[k_]),
                                                           met=bool(s[k_] >= v - 1e-6)))
    if st.s_end_min is not None and st.kind != "ev":
        rec["recovery"] = dict(required=float(st.s_end_min), achieved=float(s[-1]), met=bool(s[-1] >= st.s_end_min - 1e-6))
    return rec


def unmanaged(asset, realised=True, supply=None):
    """Today's local controls under realised conditions (no plan; the policy reacts to what actually happens)."""
    out = {}
    net = sum((f.kw if realised else f.kw_fc) for f in asset.fixed) if asset.fixed else np.zeros(BLOCKS)
    net = np.asarray(net, float).copy()
    if asset.pv_kw is not None:
        net -= asset.pv_kw if realised else asset.pv_kw_fc
    if supply is not None:                       # Stage 11B: no draw and no PV export while the connection is unsupplied
        net = np.where(supply, net, 0.0)
    for st in asset.stores:
        p, s, br = default_schedule(st, realised=realised, supply=supply)
        rec = dict(p=p, s=s, protect_up_kwh=0.0, protect_down_kwh=0.0, protect_blocks=[], bounds_ok=not br,
                   breach_blocks=br, min_margin=float(np.min(s - np.asarray(st.s_min))), end=float(s[-1]))
        if st.kind == "ev":
            need = st.meta.get("realised_need_kwh", st.req[0][1]) if realised else st.req[0][1]
            rec.update(need_kwh=float(need), held_kwh=float(s[-1]), short_kwh=float(max(need - s[-1], 0.0)),
                       ready=bool(s[-1] >= need - 0.01))
        for k_, v in st.req:
            if st.kind != "ev":
                rec.setdefault("requirements", []).append(dict(step=int(k_), required=float(v), achieved=float(s[k_]),
                                                               met=bool(s[k_] >= v - 1e-6)))
        if st.s_end_min is not None and st.kind != "ev":
            rec["recovery"] = dict(required=float(st.s_end_min), achieved=float(s[-1]),
                                   met=bool(s[-1] >= st.s_end_min - 1e-6))
        out[st.name] = rec
        net += p
    return out, net
