"""
Site-level, multi-asset day-ahead planner for SuryaSetu Home and Business.

One mixed-integer programme per site and day (96 × 15-minute slots), solved with HiGHS through scipy.optimize.milp
(the same SciPy optimisation stack as the existing SuryaSetu LP optimiser). It minimises

    retail energy cost − export credit + demand-charge proxy + battery wear + small shift penalties + rebound penalty

subject to each asset's own constraints:
    EV          energy by departure, charger min/max power, plug-in window (never bidirectional)
    EV group    every session's energy by its departure, group distribution limit
    pump+tank   tank level always within [minimum, capacity], finite storage, pumping window, level restored by day end
    appliance   one whole cycle, earliest start, completion deadline, quiet hours
    geyser      heating energy completed by the ready time (earlier only)
    AC/chiller  room/building temperature inside the comfort band while occupied (first-order thermal model);
                chiller minimum load and pre-cool window
    cold room   product temperature band at all times
    curtailable reduction ≤ approved % within approved window and duration; AHU recovery energy (rebound)
    battery     state of charge ≥ max(minimum, backup) reserve, power limits, efficiency, no export unless permitted,
                end-of-day charge ≥ start
    site        stressed import (demand q90 − solar q10) never above max(contract limit, unmanaged stressed import);
                plan peak ≤ unmanaged peak unless that is infeasible (penalised)
Essential (class F) assets are fixed. Assets whose request cannot be met are left on their usual schedule and the
reason is reported; if the whole programme is infeasible the usual schedule is kept for every asset.
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

from . import tariff as TF

N, DT = 96, 0.25
HOURS = np.arange(N) / 4


def slot(h: float) -> int:
    return int(round((h % 24) * 4)) if h != 24 else 96


def in_window(a: float, b: float) -> np.ndarray:
    """Boolean mask of slots between hour a and hour b (wrapping past midnight)."""
    s, e = slot(a), (96 if b == 24 else slot(b))
    m = np.zeros(N, bool)
    if s < e:
        m[s:e] = True
    elif s > e:
        m[s:] = True
        m[:e] = True
    return m


def water_demand(l_day: float, profile: str, open_h=(9, 21)) -> np.ndarray:
    w = np.zeros(N)
    if profile == "home":
        for (a, b, f) in ((6, 9, .40), (12, 14, .20), (18, 22, .40)):
            m = in_window(a, b)
            w[m] += f / m.sum()
    else:
        m = in_window(*open_h)
        w[m] = 1 / m.sum()
    return w * l_day


class P:
    """Small variable/constraint builder over a sparse matrix."""

    def __init__(self):
        self.n, self.lb, self.ub, self.c, self.integ, self.rows = 0, [], [], [], [], []

    def var(self, k, lb=0.0, ub=np.inf, cost=0.0, integer=False):
        i = self.n
        self.n += k
        self.lb += list(np.broadcast_to(lb, k).astype(float))
        self.ub += list(np.broadcast_to(ub, k).astype(float))
        self.c += list(np.broadcast_to(cost, k).astype(float))
        self.integ += [1 if integer else 0] * k
        return np.arange(i, i + k)

    def row(self, idx, coef, lo, hi):
        self.rows.append((np.asarray(idx), np.asarray(coef, float), lo, hi))

    def solve(self, time_limit=10):
        A = lil_matrix((len(self.rows), self.n))
        lo, hi = np.empty(len(self.rows)), np.empty(len(self.rows))
        for r, (ix, cf, a, b) in enumerate(self.rows):
            for i, c in zip(ix, cf):
                A[r, i] += c
            lo[r], hi[r] = a, b
        res = milp(np.array(self.c), constraints=[LinearConstraint(A.tocsr(), lo, hi)] if self.rows else None,
                   bounds=Bounds(np.array(self.lb), np.array(self.ub)), integrality=np.array(self.integ),
                   options=dict(time_limit=time_limit, mip_rel_gap=2e-3, disp=False))
        return res


# ------------------------------------------------------------------ usual (baseline) operation of each planned asset
def usual(a: dict, ctx: dict) -> np.ndarray:
    p, t, kw = a["params"], a["type"], a["rated_kw"]
    out = np.zeros(N)
    if t in ("ev_ac_charger", "ev_smart_charger"):
        need = max(0.0, (p["target_pct"] - p["soc_pct"]) / 100 * p["battery_kwh"] / p["eff"])
        s = slot(p.get("usual_start", p["plug_in"]))
        k = int(np.ceil(need / (p["max_kw"] * DT)))
        for j in range(k):
            out[(s + j) % N] = min(p["max_kw"], (need - j * p["max_kw"] * DT) / DT)
        return out
    if t == "ev_fleet":
        for se in p["sessions"]:
            s, left = slot(se["arrive"]), se["kwh"] / p["eff"]
            j = 0
            while left > 1e-9 and j < N:
                q = min(p["charger_kw"], left / DT)
                out[(s + j) % N] += q
                left -= q * DT
                j += 1
        return out
    if t in ("water_pump", "borewell_pump", "domestic_pumps_biz"):
        dem = water_demand(p["demand_l_day"], p["demand_profile"], ctx.get("open", (9, 21)))
        lvl, per = p["level_l"], p["flow_lpm"] * 15
        on = np.zeros(N)
        for i in range(N):                        # usual: float switch — pump when the tank falls below 60 %
            if lvl < 0.6 * p["tank_l"] and in_window(p["earliest"], p["latest"])[i]:
                on[i] = 1
            lvl = min(p["tank_l"], lvl + per * on[i]) - dem[i]
        return on * kw
    if t in ("washing_machine", "dishwasher", "dryer"):
        k, pw = int(p["cycle_min"] // 15), p["cycle_kwh"] / (p["cycle_min"] / 60)
        s = slot(p["usual_start"])
        out[s:s + k] = pw
        return out
    if t == "geyser":
        e = geyser_kwh(p)
        k = int(np.ceil(e / (kw * DT)))
        s = slot(p["ready_by"]) - k
        for j in range(k):
            out[(s + j) % N] = min(kw, (e - j * kw * DT) / DT)
        return out
    if t in ("water_treatment",):
        k = int(round(p["run_h"] * 4))
        s = slot(p["usual_start"])
        out[s:s + k] = kw
        return out
    if t in ("split_ac", "window_ac", "chiller", "cold_room"):
        return thermal_hold(a, ctx)
    if t == "ahu":
        out[in_window(ctx["open"][0], ctx["open"][1])] = 0.6 * kw
        return out
    if t == "lighting_nonessential":
        out[in_window(p["window_from"], ctx["open"][1] if ctx.get("open") else 24)] = kw
        return out
    return out


def simulate(t0, q, tout, C, UA, cop):
    T = np.empty(N + 1)
    T[0] = t0
    for i in range(N):
        T[i + 1] = T[i] + DT / C * (UA * (tout[i] - T[i]) - cop * q[i])
    return T


def geyser_kwh(p):
    return p["tank_l"] * (p["hot_c"] - p["inlet_c"]) * 1.163e-3


def occupied(a, ctx):
    p = a["params"]
    if a["type"] in ("split_ac", "window_ac"):
        return in_window(p["occupied_from"], p["occupied_to"])
    if a["type"] == "chiller":
        return in_window(p["open_from"], p["open_to"])
    return np.ones(N, bool)


def ambient(a, ctx):
    return np.full(N, a["params"]["ambient_c"]) if a["type"] == "cold_room" else np.asarray(ctx["temp_c"], float)


def thermal_hold(a, ctx):
    """Usual thermostat: while occupied, cool just enough to bring the space back to the setpoint (never below)."""
    p = a["params"]
    occ, tout = occupied(a, ctx), ambient(a, ctx)
    C, UA, cop = p["thermal_kwh_per_c"], p["loss_kw_per_c"], p["cop"]
    T, q = p["setpoint_c"], np.zeros(N)
    for i in range(N):
        if occ[i]:
            need = (C / DT * (T - p["setpoint_c"]) + UA * (tout[i] - T)) / cop
            lo = p["min_load_pct"] / 100 * a["rated_kw"] if a["type"] == "chiller" else 0.0
            q[i] = min(a["rated_kw"], max(lo, need))
        T = T + DT / C * (UA * (tout[i] - T) - cop * q[i])
    return q


def usual_tank_end(a, ctx):
    p = a["params"]
    dem = water_demand(p["demand_l_day"], p["demand_profile"], ctx.get("open", (9, 21)))
    u = usual(a, ctx) / a["rated_kw"]
    lvl = p["level_l"]
    for i in range(N):
        lvl = min(p["tank_l"], lvl + p["flow_lpm"] * 15 * u[i]) - dem[i]
    return lvl


# ------------------------------------------------------------------ feasibility pre-checks (explain before solving)
def precheck(a, ctx):
    p, t = a["params"], a["type"]
    if t in ("ev_ac_charger", "ev_smart_charger"):
        need = max(0.0, (p["target_pct"] - p["soc_pct"]) / 100 * p["battery_kwh"] / p["eff"])
        win = in_window(p["plug_in"], p["departure"]).sum() * DT
        if need > p["max_kw"] * win + 1e-9:
            return f"needs {need:.1f} kWh but at most {p['max_kw'] * win:.1f} kWh fits between plug-in {int(p['plug_in']):02d}:00 and departure {int(p['departure']):02d}:00"
    if t == "ev_fleet":
        for i, se in enumerate(p["sessions"]):
            win = in_window(se["arrive"], se["depart"]).sum() * DT
            if se["kwh"] / p["eff"] > min(p["charger_kw"], p["group_limit_kw"]) * win + 1e-9:
                return f"session {i + 1} needs {se['kwh']} kWh but cannot receive it before departure"
        if len(p["sessions"]) > p["chargers"]:
            return "more sessions than chargers"
    if t in ("water_pump", "borewell_pump", "domestic_pumps_biz"):
        cap = in_window(p["earliest"], p["latest"]).sum() * p["flow_lpm"] * 15
        if p["demand_l_day"] - (p["level_l"] - p["min_level_l"]) > cap or p["demand_l_day"] > cap + 1e-6:
            return f"daily water demand {p['demand_l_day']:.0f} L exceeds what the pump can deliver in its window ({cap:.0f} L)"
    if t in ("washing_machine", "dishwasher", "dryer"):
        if starts(a).sum() == 0:
            return "no start time fits the window, deadline and quiet hours"
    if t == "geyser":
        if geyser_kwh(p) > a["rated_kw"] * 3:
            return "the heater cannot heat the tank within three hours"
    if t == "water_treatment":
        if int(round(p["run_h"] * 4)) > in_window(p["earliest"], p["latest_end"]).sum():
            return "the treatment run does not fit the approved window"
    if t == "home_battery" or t == "commercial_bess":
        if p["soc_pct"] < max(p["min_reserve_pct"], p["backup_reserve_pct"]) - 1e-9:
            return "battery is already below its reserve; it will only charge"
    return None


def starts(a):
    p = a["params"]
    k = int(p["cycle_min"] // 15)
    ok = np.zeros(N, bool)
    for s in range(N - k + 1):
        h0, h1 = s / 4, (s + k) / 4
        if h0 < p["earliest"] or h1 > p["deadline"]:
            continue
        q = in_window(p["quiet_from"], p["quiet_to"]) if p["quiet_from"] != p["quiet_to"] else np.zeros(N, bool)
        if q[s:s + k].any():
            continue
        ok[s] = True
    return ok


# ------------------------------------------------------------------ the programme
def plan(ctx: dict, assets: list[dict]) -> dict:
    """ctx: base_q10/q50/q90 (kW, all site load), pv_q10/q50/q90 (kW), temp_c, tariff, contract_kw, open, wear etc."""
    tar = ctx["tariff"]
    price = TF.price_vector(tar)
    exp_rate = tar["export"]["rate"] if tar["export"]["scheme"] in ("net_billing", "net_metering") else 0.0
    md_day = tar["demand"]["rate_inr_month"] / 30
    base50, base90 = np.asarray(ctx["base_q50"], float), np.asarray(ctx["base_q90"], float)
    pv50, pv10 = np.asarray(ctx["pv_q50"], float), np.asarray(ctx["pv_q10"], float)
    planned, fixed, notes = [], [], []
    for a in assets:
        if a["type"] not in USUAL_TYPES:
            continue
        a_usual = usual(a, ctx)
        if not a["flex_enabled"] or a["essential"]:
            fixed.append((a, a_usual, "flexibility switched off by the customer" if not a["essential"] else "marked essential"))
            continue
        if a["type"] == "window_ac":
            fixed.append((a, a_usual, "fixed-speed compressor: SuryaSetu gives setpoint advice only"))
            continue
        why = precheck(a, ctx)
        if why and a["type"] not in ("home_battery", "commercial_bess"):
            fixed.append((a, a_usual, f"infeasible: {why}; usual schedule kept"))
            continue
        planned.append((a, a_usual, why))
    usual_ctrl = sum((u for _, u, _ in planned), np.zeros(N)) + sum((u for _, u, _ in fixed), np.zeros(N))
    other50 = np.maximum(base50 - usual_ctrl, 0)
    clip = float(np.maximum(usual_ctrl - base50, 0).sum() * DT)
    if clip > 0.25 * max(float(usual_ctrl.sum() * DT), 1e-9):
        notes.append(f"In some hours the configured equipment uses more than the site forecast ({clip:.1f} kWh in total); the plan uses the configured equipment values (equipment split is MODELLED).")
    other90 = np.maximum(base90 - usual_ctrl, 0)
    fixed_load = sum((u for _, u, _ in fixed), np.zeros(N))
    base_peak = float(np.maximum(other50 + usual_ctrl - pv50, 0).max())
    stressed_usual = other90 + usual_ctrl - pv10
    lim = ctx.get("contract_kw")
    limit = np.maximum(lim, stressed_usual) if lim else None

    def build(include):
        m = P()
        g = m.var(N, 0, np.inf, price * DT)                        # import
        x = m.var(N, 0, np.inf, -exp_rate * DT)                    # export
        pk = m.var(1, 0, np.inf, md_day + 0.5)                     # daily peak (demand-charge proxy + small rebound weight)
        over = m.var(1, 0, np.inf, 1e4)                            # peak above the unmanaged peak (penalised)
        load = [[] for _ in range(N)]                              # (index, coef) of controllable kW at each slot
        out = {}
        for a, u, _ in include:
            out[a["asset_id"]] = _asset(m, a, u, ctx, price, load)
        for t in range(N):
            ix = [g[t], x[t]] + [i for i, _ in load[t]]
            cf = [1, -1] + [-c for _, c in load[t]]
            rhs = other50[t] + fixed_load[t] - pv50[t]
            m.row(ix, cf, rhs, rhs)                                # g − x − Σ controllable = other + fixed − pv
            m.row([g[t], pk[0]], [1, -1], -np.inf, 0)
            if limit is not None:                                  # stressed import stays within the conservative limit
                ix2 = [i for i, _ in load[t]]
                cf2 = [c for _, c in load[t]]
                if ix2:
                    m.row(ix2, cf2, -np.inf, limit[t] - (other90[t] + fixed_load[t] - pv10[t]))
        m.row([pk[0], over[0]], [1, -1], -np.inf, base_peak)
        return m, g, x, pk, out

    res = None
    for attempt in range(2):
        m, g, x, pk, out = build(planned)
        res = m.solve()
        if res.status in (0, 1) and res.x is not None:
            break
        notes.append("the combined programme was infeasible; every asset keeps its usual schedule")
        fixed += [(a, u, "infeasible together with the other assets; usual schedule kept") for a, u, _ in planned]
        planned = []
    sol = res.x if (res is not None and res.x is not None) else None
    rows = []
    plan_ctrl = np.zeros(N)
    profs = []
    for a, u, why in planned:
        prof = out[a["asset_id"]]["power"](sol)
        extra = out[a["asset_id"]].get("extra", lambda s: {})(sol)
        plan_ctrl += prof
        profs.append((a, u, prof, extra, why))
    for a, u, why in fixed:
        plan_ctrl += u
    total_plan = TF.bill(tar, other50 + plan_ctrl, pv50, net_kw=other50 + plan_ctrl - pv50, days=1)["total"]
    tar_e = dict(tar, demand=dict(tar["demand"], rate_inr_month=0.0))
    energy_plan = TF.bill(tar_e, other50 + plan_ctrl, pv50, net_kw=other50 + plan_ctrl - pv50, days=1)["total"]
    for a, u, prof, extra, why in profs:                      # marginal attribution: plan with only this asset back on its usual schedule
        alt = plan_ctrl - prof + u
        sav = TF.bill(tar, other50 + alt, pv50, net_kw=other50 + alt - pv50, days=1)["total"] - total_plan
        sav_e = TF.bill(tar_e, other50 + alt, pv50, net_kw=other50 + alt - pv50, days=1)["total"] - energy_plan
        row = _row(a, u, prof, extra, price, ctx, why, saving=sav)
        row["saving_energy_inr"], row["saving_demand_inr"] = round(sav_e, 2), round(sav - sav_e, 2)
        rows.append(row)
    for a, u, why in fixed:
        row = _row(a, u, u, {}, price, ctx, why, fixed=True, saving=0.0)
        row["saving_energy_inr"] = row["saving_demand_inr"] = 0.0
        rows.append(row)
    plan_net50 = other50 + plan_ctrl - pv50
    usual_net50 = other50 + usual_ctrl - pv50
    stress_plan = other90 + plan_ctrl - pv10
    b_usual = TF.bill(tar, other50 + usual_ctrl, pv50, net_kw=usual_net50, days=1)
    b_plan = TF.bill(tar, other50 + plan_ctrl, pv50, net_kw=plan_net50, days=1)
    b_plan_low = TF.bill(tar, other90 + plan_ctrl, pv10, net_kw=stress_plan, days=1)
    b_usual_low = TF.bill(tar, other90 + usual_ctrl, pv10, net_kw=other90 + usual_ctrl - pv10, days=1)
    shifted = float(np.maximum(usual_ctrl - plan_ctrl, 0).sum() * DT)
    avoided = float(sum(r["avoided_kwh"] for r in rows))
    self0 = float(np.minimum(other50 + usual_ctrl, pv50).sum() * DT)
    self1 = float(np.minimum(other50 + plan_ctrl, pv50).sum() * DT)
    return dict(status=("optimal" if res.status == 0 else "best plan found within the time limit") if planned else ("usual schedule kept" if fixed else "nothing to plan"), solver=f"HiGHS MILP via scipy.optimize.milp ({'status ' + str(res.status) if res is not None else 'not run'})",
                assets=rows, notes=notes,
                site=dict(usual_kw=_r(usual_net50), plan_kw=_r(plan_net50), base_q10=_r(ctx["base_q10"]), base_q50=_r(base50), base_q90=_r(base90),
                          pv_q10=_r(pv10), pv_q50=_r(pv50), pv_q90=_r(np.asarray(ctx["pv_q90"])), stressed_plan_kw=_r(stress_plan), stressed_usual_kw=_r(stressed_usual),
                          limit_kw=None if limit is None else _r(limit), contract_kw=lim, usual_controllable_kw=_r(usual_ctrl), plan_controllable_kw=_r(plan_ctrl), price=_r(price)),
                money=dict(usual_bill=b_usual, plan_bill=b_plan, saving_q50=round(b_usual["total"] - b_plan["total"], 2),
                           saving_low_solar_high_demand=round(b_usual_low["total"] - b_plan_low["total"], 2), plan_bill_stressed=b_plan_low),
                energy=dict(shifted_kwh=round(shifted, 3), avoided_kwh=round(avoided, 3), rebound_kwh=round(shifted, 3),
                            self_consumption_kwh=[round(self0, 3), round(self1, 3)], import_kwh=[b_usual["import_kwh"], b_plan["import_kwh"]],
                            peak_kw=[round(float(np.maximum(usual_net50, 0).max()), 3), round(float(np.maximum(plan_net50, 0).max()), 3)],
                            stressed_peak_kw=[round(float(stressed_usual.max()), 3), round(float(stress_plan.max()), 3)],
                            new_peak=bool(np.maximum(plan_net50, 0).max() > base_peak + 1e-6)))


USUAL_TYPES = {"split_ac", "window_ac", "water_pump", "borewell_pump", "geyser", "ev_ac_charger", "ev_smart_charger", "washing_machine", "dishwasher", "dryer",
               "home_battery", "chiller", "ahu", "cold_room", "water_treatment", "domestic_pumps_biz", "lighting_nonessential", "ev_fleet", "commercial_bess"}


def _r(v):
    return [round(float(x), 3) for x in v]


def _asset(m: P, a, u, ctx, price, load):
    p, t, kw = a["params"], a["type"], a["rated_kw"]
    res = {}
    if t in ("ev_ac_charger", "ev_smart_charger"):
        need = max(0.0, (p["target_pct"] - p["soc_pct"]) / 100 * p["battery_kwh"] / p["eff"])
        w = in_window(p["plug_in"], p["departure"])
        e = m.var(N, 0, np.where(w, p["max_kw"], 0))
        on = m.var(N, 0, np.where(w, 1, 0), integer=True)
        for i in range(N):
            m.row([e[i], on[i]], [1, -p["min_kw"]], 0, np.inf)
            m.row([e[i], on[i]], [1, -p["max_kw"]], -np.inf, 0)
            load[i].append((e[i], 1))
        m.row(e, np.full(N, DT), need, need)
        res["power"] = lambda s: s[e]
    elif t == "ev_fleet":
        ss = []
        tot = [[] for _ in range(N)]
        for se in p["sessions"]:
            w = in_window(se["arrive"], se["depart"])
            v = m.var(N, 0, np.where(w, p["charger_kw"], 0))
            m.row(v, np.full(N, DT), se["kwh"] / p["eff"], se["kwh"] / p["eff"])
            for i in range(N):
                load[i].append((v[i], 1))
                tot[i].append(v[i])
            ss.append(v)
        for i in range(N):
            m.row(tot[i], np.ones(len(tot[i])), -np.inf, p["group_limit_kw"])
        res["power"] = lambda s: sum(s[v] for v in ss)
        res["extra"] = lambda s: dict(sessions=[dict(arrive=se["arrive"], depart=se["depart"], kwh=se["kwh"], delivered_kwh=round(float(s[v].sum() * DT * p["eff"]), 3)) for se, v in zip(p["sessions"], ss)])
    elif t in ("water_pump", "borewell_pump", "domestic_pumps_biz"):
        w = in_window(p["earliest"], p["latest"])
        on = m.var(N, 0, np.where(w, 1, 0), integer=True)
        lvl = m.var(N + 1, p["min_level_l"], p["tank_l"])
        dem = water_demand(p["demand_l_day"], p["demand_profile"], ctx.get("open", (9, 21)))
        per = p["flow_lpm"] * 15
        m.row([lvl[0]], [1], p["level_l"], p["level_l"])
        for i in range(N):
            m.row([lvl[i + 1], lvl[i], on[i]], [1, -1, -per], -np.inf, -dem[i])     # level ≤ previous + pumped − used (overflow spills)
            load[i].append((on[i], kw))
        m.row([lvl[N]], [1], min(p["tank_l"], max(p["level_l"], usual_tank_end(a, ctx))) * 0.999, np.inf)   # end the day at least as full as usual
        for i in range(N):
            m.c[on[i]] += 0.01                                                     # avoid needless starts
        res["power"] = lambda s: np.round(s[on]) * kw
        res["extra"] = lambda s: dict(tank_l=_r(s[lvl]), min_level_l=p["min_level_l"], tank_capacity_l=p["tank_l"])
    elif t in ("washing_machine", "dishwasher", "dryer", "water_treatment"):
        if t == "water_treatment":
            k, pw = int(round(p["run_h"] * 4)), kw
            ok = np.zeros(N, bool)
            for s0 in range(N - k + 1):
                ok[s0] = s0 / 4 >= p["earliest"] and (s0 + k) / 4 <= p["latest_end"]
            us = slot(p["usual_start"])
        else:
            k, pw = int(p["cycle_min"] // 15), p["cycle_kwh"] / (p["cycle_min"] / 60)
            ok = starts(a)
            us = slot(p["usual_start"])
        st = m.var(N, 0, np.where(ok, 1, 0), integer=True)
        m.row(st, np.ones(N), 1, 1)
        for s0 in range(N):
            m.c[st[s0]] += 0.05 * abs(s0 - us) / 4 * pw * k * DT / 4          # mild preference for the usual time
            for j in range(k):
                if s0 + j < N:
                    load[s0 + j].append((st[s0], pw))
        res["power"] = lambda s: np.convolve(np.round(s[st]), np.full(k, pw))[:N]
        res["extra"] = lambda s: dict(start=float(np.argmax(np.round(s[st])) / 4))
    elif t == "geyser":
        e_need = geyser_kwh(p)
        w = in_window((p["ready_by"] - 3) % 24, p["ready_by"])
        h = m.var(N, 0, np.where(w, kw, 0))
        m.row(h, np.full(N, DT), e_need, e_need)
        for i in range(N):
            load[i].append((h[i], 1))
        res["power"] = lambda s: s[h]
    elif t in ("split_ac", "chiller", "cold_room"):
        occ, tout = occupied(a, ctx), ambient(a, ctx)
        if t == "chiller":
            pre = in_window((p["open_from"] - p["precool_h"]) % 24, p["open_from"])
            ub = np.where(occ | pre, kw, 0.0)
            lb = np.where(occ, p["min_load_pct"] / 100 * kw, 0.0)
        elif t == "cold_room":
            ub, lb = np.full(N, kw), np.zeros(N)
        else:
            ub, lb = np.where(occ | in_window((p["occupied_from"] - 2) % 24, p["occupied_from"]), kw, 0.0), np.zeros(N)
        q = m.var(N, lb, np.maximum(ub, u))
        C, UA, cop = p["thermal_kwh_per_c"], p["loss_kw_per_c"], p["cop"]
        t0 = p["setpoint_c"]
        Tb = simulate(t0, u, tout, C, UA, cop)              # usual (thermostat) trajectory — always feasible
        lo = np.where(occ, np.minimum(p["min_c"], Tb[1:] - 1e-6), -60.0)   # cooling cannot warm a room that drifts below the band
        top = p["max_c"] if p.get("policy", "comfort_band") == "comfort_band" or t == "cold_room" else p["setpoint_c"] + 0.25   # pre-cool only: never warmer than the setpoint
        hi = np.where(occ, np.maximum(top, Tb[1:] + 1e-6), 60.0 if t != "cold_room" else max(p["max_c"], float(Tb.max()) + 1e-6))
        T = m.var(N + 1, -60, 60)
        m.row([T[0]], [1], t0, t0)
        for i in range(N):                                  # C (T[i+1] − T[i]) / Δt = UA (Tout − T[i]) − cop q[i]
            m.row([T[i + 1], T[i], q[i]], [C / DT, -(C / DT) + UA, cop], UA * tout[i], UA * tout[i])
            m.row([T[i + 1]], [1], lo[i], hi[i])
            load[i].append((q[i], 1))
        m.row([T[N]], [1], -60, max(float(Tb[N]), t0) + (0.5 if t != "cold_room" else 0))
        res["power"] = lambda s: s[q]
        res["extra"] = lambda s: dict(temp_c=_r(s[T]), band=[p["min_c"], p["max_c"]], occupied=[bool(v) for v in occ])
    elif t in ("ahu", "lighting_nonessential"):
        w = in_window(p["window_from"], p["window_to"]) & (u > 0)
        red = m.var(N, 0, np.where(w, p["max_reduction_pct"] / 100 * u, 0))
        on = m.var(N, 0, np.where(w, 1, 0), integer=True)
        for i in range(N):
            m.row([red[i], on[i]], [1, -p["max_reduction_pct"] / 100 * u[i]], -np.inf, 0)
        m.row(on, np.ones(N), 0, p["max_duration_min"] / 15)
        rec = None
        if t == "ahu":                                       # recovery energy after the window (rebound)
            rw = in_window(p["window_to"], (p["window_to"] + p["recovery_min"] / 60) % 24)
            rec = m.var(N, 0, np.where(rw, a["rated_kw"] - u, 0))
            m.row(np.r_[rec, red], np.r_[np.ones(N), -0.3 * np.ones(N)], 0, 0)
        for i in range(N):
            load[i].append((red[i], -1))
            if rec is not None:
                load[i].append((rec[i], 1))
        res["power"] = lambda s: u - s[red] + (s[rec] if rec is not None else 0)
        res["extra"] = lambda s: dict(reduced_kwh=round(float(s[red].sum() * DT), 3), recovered_kwh=round(float(s[rec].sum() * DT), 3) if rec is not None else 0.0)
    elif t in ("home_battery", "commercial_bess"):
        cap = p["capacity_kwh"]
        rs = max(p["min_reserve_pct"], p["backup_reserve_pct"]) / 100 * cap
        s0 = p["soc_pct"] / 100 * cap
        c = m.var(N, 0, p["max_charge_kw"], p["wear_inr_kwh"] * DT / 2)
        d = m.var(N, 0, p["max_discharge_kw"], p["wear_inr_kwh"] * DT / 2)
        soc = m.var(N + 1, min(rs, s0), cap)
        eta = np.sqrt(p["rte"])
        m.row([soc[0]], [1], s0, s0)
        for i in range(N):
            m.row([soc[i + 1], soc[i], c[i], d[i]], [1, -1, -eta * DT, DT / eta], 0, 0)
            load[i].append((c[i], 1))
            load[i].append((d[i], -1))
            if not p["export_allowed"]:                     # discharge only to cover the site's own load
                m.row([d[i]], [1], -np.inf, max(0.0, float(ctx["base_q50"][i] - ctx["pv_q50"][i])))
        m.row([soc[N]], [1], s0, np.inf)
        res["power"] = lambda s: s[c] - s[d]
        res["extra"] = lambda s: dict(soc_kwh=_r(s[soc]), reserve_kwh=round(rs, 3), capacity_kwh=cap)
    return res


def _row(a, u, prof, extra, price, ctx, why, fixed=False, saving=0.0):
    moved = float(np.maximum(u - prof, 0).sum() * DT)
    avoided = 0.0
    if a["type"] == "lighting_nonessential":
        avoided = float(np.maximum(u - prof, 0).sum() * DT)
        moved = 0.0
    if a["type"] == "ahu":
        avoided = float(extra.get("reduced_kwh", 0) - extra.get("recovered_kwh", 0))
    ev = (prof > 1e-6)
    start = float(np.argmax(ev) / 4) if ev.any() else None
    end = float((N - np.argmax(ev[::-1])) / 4) if ev.any() else None
    pk = (HOURS >= 17) & (HOURS < 22)
    return dict(asset_id=a["asset_id"], name=a["name"], type=a["type"], flex_class=a["flex_class"], planned=not fixed,
                reason=why if fixed else (why or ""), usual_kw=_r(u), plan_kw=_r(prof), start=start, end=end,
                energy_kwh=round(float(prof.sum() * DT), 3), usual_energy_kwh=round(float(u.sum() * DT), 3),
                shifted_kwh=round(moved, 3), avoided_kwh=round(avoided, 3), evening_kw_change=round(float((prof - u)[pk].mean()) if pk.any() else 0, 3),
                peak_kw_change=round(float((prof - u).max()), 3), est_saving_inr=round(float(saving), 2), extra=extra)
