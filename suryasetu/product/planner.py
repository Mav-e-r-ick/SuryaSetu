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

This is the one site optimiser. Under an official tariff order (ctx['tariff_version'], driven by
suryasetu/core/site_optimiser.py) the demand-charge proxy is replaced by the bill engine's own terms: kVAh energy with
ToD and wheeling, the month's billing demand B ≥ pct x 30-minute MD on P90 demand − P10 solar (the demand guard) above
what the month already owes, the contract-excess penalty, hard contract / target caps reported as NO FEASIBLE PLAN when
they cannot be met (never relaxed), executed intervals fixed for a rolling re-plan, and diesel in outages. Every plan
carries a plan status (suryasetu/core/plan_status.py).
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

from ..sites import mall as ML
from ..tariff import engine as TE
from . import tariff as TF

N, DT = 96, 0.25
HOURS = np.arange(N) / 4
FIX_TOL_KW = 1e-3          # executed intervals in a re-plan are held to what was executed within this tolerance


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
def block_job(a: dict) -> bool:
    """A process block planned as one fixed-power run in the MILP (the plant's packing block with block_plan set)."""
    return a["type"] == "packing_line" and bool(a["params"].get("block_plan"))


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
    if t in ("water_treatment",) or block_job(a):
        k = int(round(p["run_h"] * 4))
        s = slot(p["usual_start"])
        out[s:s + k] = kw
        return out
    if t == "chiller" and p.get("model") == ML.MODEL:
        return mall_usual(a, ctx)["plant_kw"]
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


def mall_drive(a, ctx):
    """WP4 mall model (suryasetu/sites/mall.py): zone coefficients for the day from the forecast weather."""
    mm = ML.from_params(a["params"])
    drv = ML.drive(mm, ctx["temp_c"], ctx.get("ghi_wm2"), ctx.get("qv_g_kg"))
    t0 = a["params"].get("t0_c")
    early = float(a["params"].get("usual_early_start_h", 0.0))
    return mm, drv, float(ML.periodic_t0(mm, drv, early_start_h=early) if t0 is None else t0)


def mall_usual(a, ctx):
    mm, drv, t0 = mall_drive(a, ctx)
    return ML.usual(mm, drv, t0, float(a["params"].get("usual_early_start_h", 0.0)))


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
    if t == "water_treatment" or block_job(a):
        if int(round(p["run_h"] * 4)) > in_window(p["earliest"], p["latest_end"]).sum():
            return "the run does not fit the approved window"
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
def _official(ctx: dict) -> dict:
    """Prices and demand terms of an official TariffVersion: the same terms the bill engine (suryasetu/tariff) bills."""
    tv = ctx["tariff_version"]
    day = _date(ctx["date"])
    if not tv.valid_on(day):
        raise ValueError(f"{tv.id} is not valid on {day} (valid {tv.valid_from} to {tv.valid_to})")
    pf = ctx.get("pf")
    sp = TE.slot_prices(tv, day, interval_min=15, pf=pf)
    if sp["price_per_kwh"] is None:
        raise ValueError(f"{tv.id} bills {tv.energy.unit}: the site's power factor (ctx['pf']) is needed")
    D, C = tv.demand, tv.contract
    if D is not None and D.unit == "kVA" and not pf:
        raise ValueError(f"{tv.id} bills demand in kVA: the site's power factor (ctx['pf']) is needed")
    div = pf if (D is not None and D.unit == "kVA") else 1.0
    cd = ctx.get("contract")
    st = ctx.get("month_state") or TE.MonthState()
    kb = 1
    if D is not None:
        kb = int(round(D.integration_min / (DT * 60)))
        if kb < 1 or abs(kb * DT * 60 - D.integration_min) > 1e-9:
            raise ValueError(f"15-minute slots do not divide the {D.integration_min}-minute demand period")
        starts = np.arange(0, N - kb + 1, kb) if D.alignment == "clock" else np.arange(0, N - kb + 1)
    else:
        starts = np.arange(0)
    win = TE.in_window(HOURS, *D.window) if (D is not None and D.window) else np.ones(N, bool)
    hist = tuple(st.history_billing_demand)
    mult = C.excess_multiplier if (C is not None and cd) else 0.0
    allh = C is None or C.excess_window == "all"
    e0 = max((st.md_recorded if allh else st.md_window) - cd, 0.0) if mult else 0.0
    ex = tv.export
    return dict(tv=tv, day=day, pf=pf, price=np.asarray(sp["price_per_kwh"], float), D=D, cd=cd, state=st, div=div,
                kb=kb, starts=starts, win=win, hist=hist, rate=(D.rate_inr_month if D is not None else 0.0),
                pct=(D.actual_md_pct / 100.0 if D is not None else 1.0), mult=mult, excess_all=allh,
                bd0=TE.billing_demand(tv, st.md_window, cd, hist) if D is not None else 0.0, e0=e0,
                export_rate=float(ex.rate_inr or 0.0) if ex.scheme in ("net_billing", "net_metering", "gross") else 0.0,
                unit=D.unit if D is not None else None)


def _date(d):
    return d if isinstance(d, dt.date) else dt.date.fromisoformat(str(d)[:10])


def day_intervals(day, net_kw) -> pd.DataFrame:
    """A day of 15-minute grid intervals (IST, interval start) for the bill engine; net = import − export (kW)."""
    net = np.asarray(net_kw, float)
    return pd.DataFrame(dict(ts=pd.date_range(pd.Timestamp(_date(day)), periods=len(net), freq="15min"),
                             import_kwh=np.clip(net, 0, None) * DT, export_kwh=np.clip(-net, 0, None) * DT))


def _cost(off, net_kw):
    """What a day's grid profile adds to the month's bill, by the bill engine (energy + demand + excess increases)."""
    c = TE.day_cost(day_intervals(off["day"], net_kw), off["tv"], off["cd"], off["unit"], off["state"],
                    options=dict(pf=off["pf"], interval_min=15))
    b = c.pop("bill")
    c["lines"] = [dict(code=l.code, label=l.label, amount_inr=round(l.amount_inr, 2), provenance=l.provenance) for l in b.lines]
    c["notes"] = list(b.notes)
    return c


def plan(ctx: dict, assets: list[dict]) -> dict:
    """ctx: base_q10/q50/q90 (kW, all site load), pv_q10/q50/q90 (kW), temp_c, open, and either
         tariff + contract_kw                 customer-entered tariff (product tariff dict; demand-charge proxy), or
         tariff_version + date + pf + contract (official order through suryasetu.tariff, contract in the tariff's
                                              demand unit) with optional month_state (engine.MonthState), md_target
                                              (hard demand level, tariff unit), contract_hard (default True),
                                              objective ('full' | 'energy_only').
       Optional for both: actual = dict(until=k, load_kw, pv_kw, asset_kw={asset_id: kW}[, zone_c={asset_id: deg C}])
       fixes intervals < k to what was executed (rolling re-plan; zone_c: measured zone temperature at k, mall plant); outage (bool per slot) with diesel = dict(cost_inr_kwh, capacity_kw)."""
    off = _official(ctx) if ctx.get("tariff_version") is not None else None
    if off is not None:
        price, exp_rate, tar = off["price"], off["export_rate"], None
    else:
        tar = ctx["tariff"]
        price = TF.price_vector(tar)
        exp_rate = tar["export"]["rate"] if tar["export"]["scheme"] in ("net_billing", "net_metering") else 0.0
        md_day = tar["demand"]["rate_inr_month"] / 30
    base50, base90 = np.asarray(ctx["base_q50"], float), np.asarray(ctx["base_q90"], float)
    pv50, pv10 = np.array(ctx["pv_q50"], float), np.array(ctx["pv_q10"], float)
    pv90 = np.array(ctx["pv_q90"], float)
    act = ctx.get("actual")
    k = int(act["until"]) if act else 0
    if k:
        apv = np.asarray(act["pv_kw"], float)[:k]
        pv50[:k] = pv10[:k] = pv90[:k] = apv
    outage = np.zeros(N, bool) if ctx.get("outage") is None else np.asarray(ctx["outage"], bool)
    diesel = ctx.get("diesel")
    if outage.any() and not diesel:
        raise ValueError("outage intervals need a backup supply: ctx['diesel'] = dict(cost_inr_kwh, capacity_kw)")
    planned, fixed, notes = [], [], []
    for a in assets:
        if a["type"] not in USUAL_TYPES and not block_job(a):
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
    executed = {}
    if k:                                        # intervals already executed: site load and asset power are facts
        akw = act.get("asset_kw") or {}
        for a, u, _ in planned + fixed:
            executed[a["asset_id"]] = np.asarray(akw.get(a["asset_id"], u), float)[:k]
        ex_all = sum(executed.values(), np.zeros(k))
        oth = np.asarray(act["load_kw"], float)[:k] - ex_all
        if oth.min() < -1e-6:
            notes.append(f"measured site load is below the executed equipment power in {int((oth < -1e-6).sum())} past intervals; other load set to 0 there")
        other50[:k] = other90[:k] = np.maximum(oth, 0)
        for a, u, _ in fixed:
            fixed_load[:k] += executed[a["asset_id"]] - u[:k]
    base_peak = float(np.maximum(other50 + usual_ctrl - pv50, 0).max())
    stressed_usual = other90 + usual_ctrl - pv10
    lim = ctx.get("contract_kw") if off is None else None
    limit = np.maximum(lim, stressed_usual) if lim else None
    full = off is not None and ctx.get("objective", "full") == "full"
    caps = {}
    if off is not None and full and off["D"] is not None:
        if off["cd"] and ctx.get("contract_hard", True):
            caps["contract demand"] = (float(off["cd"]), "all")
        if ctx.get("md_target") is not None:
            caps["demand target"] = (float(ctx["md_target"]), "window")

    def build(include, hard=True, diag=False):
        m = P()
        g = m.var(N, 0, np.where(outage, 0.0, np.inf), price * DT)  # import (q50)
        x = m.var(N, 0, np.inf, np.where(outage, 0.0, -exp_rate * DT))   # export (q50); in an outage: solar spilled, no credit
        dg = m.var(N, 0, np.where(outage, diesel["capacity_kw"], 0.0), diesel["cost_inr_kwh"] * DT) if outage.any() else None
        load = [[] for _ in range(N)]                              # (index, coef) of controllable kW at each slot
        const = np.zeros(N)                                        # power of planned assets that is not a variable (AHU, lighting)
        out, fix_rows = {}, []
        for a, u, _ in include:
            n0 = [len(v) for v in load]
            out[a["asset_id"]] = r = _asset(m, a, u, ctx, price, load)
            c = r.get("const")
            if c is not None:
                const += c
            if k:                                                  # executed intervals stay as executed
                pw = executed[a["asset_id"]]
                for t in range(k):
                    ents = load[t][n0[t]:]
                    rhs = float(pw[t] - (0.0 if c is None else c[t]))
                    if ents:                                       # ± reporting precision (plans are rounded to 0.001 kW)
                        m.row([i for i, _ in ents], [cf for _, cf in ents], rhs - FIX_TOL_KW, rhs + FIX_TOL_KW)
                fix_rows.append(a["asset_id"])
        for t in range(N):
            ix = [g[t], x[t]] + ([dg[t]] if dg is not None else []) + [i for i, _ in load[t]]
            cf = [1, -1] + ([1] if dg is not None else []) + [-c for _, c in load[t]]
            rhs = other50[t] + fixed_load[t] + const[t] - pv50[t]
            m.row(ix, cf, rhs, rhs)                                # g − x (+ diesel) − Σ controllable = other + fixed − pv
        terms = {}
        if off is None:                                            # customer tariff: daily peak proxy and site limit
            pk = m.var(1, 0, np.inf, md_day + 0.5)                 # daily peak (demand-charge proxy + small rebound weight)
            over = m.var(1, 0, np.inf, 1e4)                        # peak above the unmanaged peak (penalised)
            for t in range(N):
                m.row([g[t], pk[0]], [1, -1], -np.inf, 0)
                if limit is not None:                              # stressed import stays within the conservative limit
                    ix2 = [i for i, _ in load[t]]
                    cf2 = [c for _, c in load[t]]
                    if ix2:
                        m.row(ix2, cf2, -np.inf, limit[t] - (other90[t] + fixed_load[t] + const[t] - pv10[t]))
            m.row([pk[0], over[0]], [1, -1], -np.inf, base_peak)
            terms.update(pk=pk)
        elif off["D"] is not None:                                 # official tariff: demand guard on q90 demand − q10 solar
            s = m.var(N, 0, np.inf, 1e-6 * DT)                     # stressed grid import (kW), tight at the optimum
            for t in range(N):
                if outage[t]:
                    continue
                ents = load[t]
                m.row([s[t]] + [i for i, _ in ents], [1] + [-c for _, c in ents],
                      other90[t] + fixed_load[t] + const[t] - pv10[t], np.inf)
            for t in np.flatnonzero(outage):                       # backup supply must carry the stressed load
                ents = load[t]
                ix2, cf2 = [i for i, _ in ents], [c for _, c in ents]
                rhs = diesel["capacity_kw"] - (other90[t] + fixed_load[t] + const[t] - pv10[t])
                if ix2:
                    m.row(ix2, cf2, -np.inf, rhs)
                elif rhs < -1e-9:
                    m.row([g[t]], [0.0], 1.0, 1.0)                 # infeasible on purpose: reported, never relaxed
            B = m.var(1, off["bd0"], np.inf, off["rate"] if full else 0.0)
            E = m.var(1, off["e0"], np.inf, off["rate"] * off["mult"] if (full and off["mult"]) else 0.0)
            kb, w = off["kb"], 1.0 / (off["kb"] * off["div"])
            Z = {nm: m.var(1, 0, np.inf, 1e4) for nm in caps} if diag else {}   # diagnostic: lowest achievable demand
            for st0 in off["starts"]:
                sl = list(range(st0, st0 + kb))
                ss = [s[i] for i in sl]
                inwin = bool(off["win"][st0])
                if inwin:
                    m.row([B[0]] + ss, [1.0] + [-off["pct"] * w] * kb, 0.0, np.inf)
                if off["mult"] and (off["excess_all"] or inwin):
                    m.row([E[0]] + ss, [1.0] + [-w] * kb, -off["cd"], np.inf)
                if sl[-1] >= k:
                    for name, (cap, where) in caps.items():
                        if where == "all" or inwin:
                            if hard:
                                m.row(ss, [w] * kb, -np.inf, cap)
                            if diag:
                                m.row([Z[name][0]] + ss, [1.0] + [-w] * kb, 0.0, np.inf)
            terms.update(s=s, B=B, E=E, Z=Z)
        return m, g, x, dg, out, terms

    res, sol, diag = None, None, None
    m = g = x = dg = None
    out, terms = {}, {}
    for attempt in range(2):
        m, g, x, dg, out, terms = build(planned)
        res = m.solve()
        if res.status in (0, 1) and res.x is not None:
            break
        if off is not None and caps:                               # official tariff: report, never relax
            md, gd, xd, dgd, outd, td = build(planned, hard=False, diag=True)
            rd = md.solve()
            if rd.x is not None:                                   # the lowest P90 demand any schedule of these assets reaches
                diag = dict(min_achievable={nm: round(float(rd.x[z][0]), 1) for nm, z in td["Z"].items()},
                            caps={nm: c for nm, (c, _) in caps.items()}, unit=off["unit"],
                            basis="separate solve minimising the P90 30-minute demand in future intervals (caps removed)")
            notes.append("no plan meets the hard demand caps at P90 demand and P10 solar; nothing is dispatched (usual schedule)")
        else:
            notes.append("the combined programme was infeasible; every asset keeps its usual schedule")
        fixed += [(a, u, "infeasible together with the other assets; usual schedule kept") for a, u, _ in planned]
        planned = []
        if off is not None and caps:
            break
    sol = res.x if (res is not None and res.x is not None) else None
    infeasible = bool(off is not None and caps and sol is None)
    rows = []
    plan_ctrl = np.zeros(N)
    profs = []
    for a, u, why in planned:
        prof = out[a["asset_id"]]["power"](sol)
        extra = out[a["asset_id"]].get("extra", lambda s: {})(sol)
        plan_ctrl += prof
        profs.append((a, u, prof, extra, why))
    for a, u, why in fixed:
        plan_ctrl += u if not k else np.r_[executed[a["asset_id"]], u[k:]]
    dg_plan = np.asarray(sol[dg], float) if (dg is not None and sol is not None) else np.zeros(N)
    plan_net50 = other50 + plan_ctrl - pv50
    usual_net50 = other50 + usual_ctrl - pv50
    stress_plan = other90 + plan_ctrl - pv10
    if outage.any():                                               # backup supply covers the site in an outage
        dg_usual = np.where(outage, np.maximum(usual_net50, 0), 0.0)
        if sol is None:
            dg_plan = np.where(outage, np.maximum(plan_net50, 0), 0.0)
        grid = lambda net, d: np.where(outage, 0.0, net)          # noqa: E731
    else:
        dg_usual = np.zeros(N)
        grid = lambda net, d: net                                 # noqa: E731
    if off is None:
        bill_of = lambda net, ld, pv: TF.bill(tar, ld, pv, net_kw=net, days=1)          # noqa: E731
        total_plan = bill_of(plan_net50, other50 + plan_ctrl, pv50)["total"]
        tar_e = dict(tar, demand=dict(tar["demand"], rate_inr_month=0.0))
        energy_plan = TF.bill(tar_e, other50 + plan_ctrl, pv50, net_kw=plan_net50, days=1)["total"]
    else:
        dcost = (diesel or {}).get("cost_inr_kwh", 0.0)

        def cost_of(net, d):
            c = _cost(off, grid(net, d))
            dsl = float(np.asarray(d, float).sum() * DT * dcost)
            return dict(c, diesel_inr=dsl, total_inr=c["total_inr"] + dsl)
        c_plan = cost_of(plan_net50, dg_plan)
    for a, u, prof, extra, why in profs:                      # marginal attribution: plan with only this asset back on its usual schedule
        alt = plan_ctrl - prof + u
        if off is None:
            sav = TF.bill(tar, other50 + alt, pv50, net_kw=other50 + alt - pv50, days=1)["total"] - total_plan
            sav_e = TF.bill(tar_e, other50 + alt, pv50, net_kw=other50 + alt - pv50, days=1)["total"] - energy_plan
        else:
            d_alt = np.where(outage, np.maximum(other50 + alt - pv50, 0), 0.0) if outage.any() else dg_plan
            c_alt = cost_of(other50 + alt - pv50, d_alt)
            sav = c_alt["total_inr"] - c_plan["total_inr"]
            sav_e = c_alt["energy_inr"] + c_alt["diesel_inr"] - c_plan["energy_inr"] - c_plan["diesel_inr"]
        row = _row(a, u, prof, extra, price, ctx, why, saving=sav)
        row["saving_energy_inr"], row["saving_demand_inr"] = round(sav_e, 2), round(sav - sav_e, 2)
        rows.append(row)
    for a, u, why in fixed:
        uu = u if not k else np.r_[executed[a["asset_id"]], u[k:]]
        row = _row(a, uu, uu, {}, price, ctx, ("no feasible plan: " + why) if infeasible else why, fixed=True, saving=0.0)
        row["saving_energy_inr"] = row["saving_demand_inr"] = 0.0
        rows.append(row)
    shifted = float(np.maximum(usual_ctrl - plan_ctrl, 0).sum() * DT)
    avoided = float(sum(r["avoided_kwh"] for r in rows))
    self0 = float(np.minimum(other50 + usual_ctrl, pv50).sum() * DT)
    self1 = float(np.minimum(other50 + plan_ctrl, pv50).sum() * DT)
    info = dict(solved=sol is not None, solver=f"HiGHS status {res.status if res is not None else 'not run'}", fixed_until=k)
    if sol is not None and planned:                               # g − x + diesel must equal the plan's net site load
        info["solver_net"] = sol[g] - sol[x] + (sol[dg] if dg is not None else 0.0)
    if off is not None and not full:
        info["guard_note"] = "not applied: objective 'energy_only' (strategy comparison)"
    if k:
        info["fixed_error_kw"] = max([float(np.abs(np.asarray(r["plan_kw"], float)[:k] - executed[r["asset_id"]]).max()) for r in rows] or [0.0])
    site = dict(usual_kw=_r(usual_net50), plan_kw=_r(plan_net50), base_q10=_r(ctx["base_q10"]), base_q50=_r(base50), base_q90=_r(base90),
                pv_q10=_r(pv10), pv_q50=_r(pv50), pv_q90=_r(pv90), stressed_plan_kw=_r(stress_plan), stressed_usual_kw=_r(stressed_usual),
                limit_kw=None if limit is None else _r(limit), contract_kw=lim, usual_controllable_kw=_r(usual_ctrl), plan_controllable_kw=_r(plan_ctrl), price=_r(price))
    out_d = dict(assets=rows, notes=notes, site=site)
    if off is None:
        b_usual = TF.bill(tar, other50 + usual_ctrl, pv50, net_kw=usual_net50, days=1)
        b_plan = TF.bill(tar, other50 + plan_ctrl, pv50, net_kw=plan_net50, days=1)
        b_plan_low = TF.bill(tar, other90 + plan_ctrl, pv10, net_kw=stress_plan, days=1)
        b_usual_low = TF.bill(tar, other90 + usual_ctrl, pv10, net_kw=other90 + usual_ctrl - pv10, days=1)
        money = dict(usual_bill=b_usual, plan_bill=b_plan, saving_q50=round(b_usual["total"] - b_plan["total"], 2),
                     saving_low_solar_high_demand=round(b_usual_low["total"] - b_plan_low["total"], 2), plan_bill_stressed=b_plan_low)
        if limit is not None:
            info["legacy_limit"] = dict(slots_over_contract=int((stress_plan > lim + 1e-3).sum()))
    else:
        c_usual = cost_of(usual_net50, dg_usual)
        c_plan_low = cost_of(stress_plan, np.where(outage, np.maximum(stress_plan, 0), 0.0) if outage.any() else dg_plan)
        c_usual_low = cost_of(stressed_usual, np.where(outage, np.maximum(stressed_usual, 0), 0.0) if outage.any() else dg_usual)
        guarded = lambda c50, c90: dict(energy_inr=c50["energy_inr"] + c50["diesel_inr"], demand_increase_inr=c90["demand_increase_inr"],  # noqa: E731
                                        excess_increase_inr=c90["excess_increase_inr"],
                                        total_inr=c50["energy_inr"] + c50["diesel_inr"] + c90["demand_increase_inr"] + c90["excess_increase_inr"])
        g_plan, g_usual = guarded(c_plan, c_plan_low), guarded(c_usual, c_usual_low)
        money = dict(basis="day cost = energy-type charges of the day + increase in the month's demand charge and contract-excess "
                           "penalty over the month to date (bill engine, suryasetu/tariff)",
                     usual_cost=c_usual, plan_cost=c_plan, usual_cost_stressed=c_usual_low, plan_cost_stressed=c_plan_low,
                     usual_guarded=g_usual, plan_guarded=g_plan,
                     saving_q50=round(c_usual["total_inr"] - c_plan["total_inr"], 2),
                     saving_guarded=round(g_usual["total_inr"] - g_plan["total_inr"], 2),
                     saving_low_solar_high_demand=round(c_usual_low["total_inr"] - c_plan_low["total_inr"], 2),
                     diesel_kwh=[round(float(dg_usual.sum() * DT), 3), round(float(dg_plan.sum() * DT), 3)])
        if sol is not None and off["D"] is not None:
            T = terms
            milp = float((price * sol[g]).sum() * DT - exp_rate * sol[x].sum() * DT) + (float(sol[dg].sum() * DT * dcost) if dg is not None else 0.0)
            if full:
                milp += off["rate"] * (float(sol[T["B"]][0]) - off["bd0"]) + off["rate"] * off["mult"] * (float(sol[T["E"]][0]) - off["e0"])
            eng = g_plan["total_inr"] if full else g_plan["energy_inr"]
            money["objective_check"] = dict(milp_tariff_inr=round(milp, 4), engine_inr=round(eng, 4), difference_inr=round(milp - eng, 4))
            su = np.clip(grid(stress_plan, 0), 0, None) * DT / off["div"]          # stressed grid kVAh (kWh) per slot
            mdf = lambda mask: TE.max_demand(su, 15, off["D"].integration_min, off["D"].alignment, mask)   # noqa: E731
            if full:                                       # M*: the window demand the plan pays for (B = pct x M*)
                info["guard"] = dict(level=float(sol[T["B"]][0]) / off["pct"], p90_window_md=mdf(off["win"]), unit=off["unit"])
            cap_rep = {}
            for nm, (cap, wh) in caps.items():
                mask = np.ones(N, bool) if wh == "all" else off["win"].copy()
                mask[: max(k - off["kb"] + 1, 0)] = False                   # blocks that end before the re-plan are facts
                cap_rep[nm] = dict(cap=cap, p90_md=mdf(mask), unit=off["unit"])
            info["caps"] = cap_rep or None
        if off["D"] is not None:
            out_d["demand"] = dict(unit=off["unit"], contract_demand=off["cd"], contract_hard=bool(caps.get("contract demand")),
                                   md_target=ctx.get("md_target"), month_to_date=dict(md_window=off["state"].md_window, md_recorded=off["state"].md_recorded,
                                                                                    days=off["state"].days, note=off["state"].note),
                                   billing_demand_floor=round(off["bd0"], 3), integration_min=off["D"].integration_min, window=off["D"].window,
                                   guard_level=None if not info.get("guard") else round(info["guard"]["level"], 3),
                                   p90_window_md=None if not info.get("guard") else round(info["guard"]["p90_window_md"], 3),
                                   p50_window_md=round(c_plan["window_md"], 3), usual_p50_window_md=round(c_usual["window_md"], 3),
                                   objective=ctx.get("objective", "full"))
            site["guard_kw"] = None if not info.get("guard") else round(info["guard"]["level"] * off["div"], 3)
        out_d["tariff"] = dict(id=off["tv"].id, provenance=off["tv"].provenance, order_no=off["tv"].source.order_no if off["tv"].source else None,
                               date=off["day"].isoformat(), pf=off["pf"])
        if diag is not None or infeasible:
            from ..core import plan_status as PS
            out_d["diagnostic"] = PS.diagnostic(**(diag or {}), causes=[w for _, _, w in fixed if w and w.startswith("infeasible:")] +
                                                ([f"the stressed load with every asset on its usual schedule already reaches "
                                                  f"{TE.max_demand(np.clip(stressed_usual, 0, None) * DT / off['div'], 15, off['D'].integration_min, off['D'].alignment):.1f} {off['unit']}"]
                                                 if off["D"] is not None else []))
    out_d["money"] = money
    out_d["energy"] = dict(shifted_kwh=round(shifted, 3), avoided_kwh=round(avoided, 3), rebound_kwh=round(shifted, 3),
                           self_consumption_kwh=[round(self0, 3), round(self1, 3)],
                           import_kwh=[round(float(np.clip(grid(usual_net50, 0), 0, None).sum() * DT), 3), round(float(np.clip(grid(plan_net50, 0), 0, None).sum() * DT), 3)],
                           peak_kw=[round(float(np.maximum(usual_net50, 0).max()), 3), round(float(np.maximum(plan_net50, 0).max()), 3)],
                           stressed_peak_kw=[round(float(stressed_usual.max()), 3), round(float(stress_plan.max()), 3)],
                           new_peak=bool(np.maximum(plan_net50, 0).max() > base_peak + 1e-6))
    if off is None:
        out_d["energy"]["import_kwh"] = [b_usual["import_kwh"], b_plan["import_kwh"]]
    from ..core import plan_status as PS
    out_d["energy_accounting"] = PS.energy_accounting(usual_ctrl, plan_ctrl, DT, avoided)
    status = ("optimal" if res.status == 0 else "best plan found within the time limit") if planned else (
        "no feasible plan" if infeasible else "usual schedule kept" if fixed else "nothing to plan")
    out_d = dict(status=status, solver=f"HiGHS MILP via scipy.optimize.milp ({'status ' + str(res.status) if res is not None else 'not run'})", **out_d)
    ps_checks = PS.site_plan_checks(out_d, assets, info)
    if infeasible:
        ps_checks.insert(0, PS.check("0 hard demand caps can be met at P90 demand and P10 solar", False,
                                     "; ".join(f"{nm}: cap {c:.1f}, lowest achievable {diag['min_achievable'].get(nm, float('nan')):.1f} {off['unit']}"
                                               f" ({'cannot be met' if diag['min_achievable'].get(nm, 0) > c + 1e-3 else 'met alone'})"
                                               for nm, (c, _) in caps.items()) if diag else "no solution even without the caps"))
    out_d["plan_status"] = PS.status_block(ps_checks)
    return out_d


USUAL_TYPES = {"split_ac", "window_ac", "water_pump", "borewell_pump", "geyser", "ev_ac_charger", "ev_smart_charger", "washing_machine", "dishwasher", "dryer",
               "home_battery", "chiller", "ahu", "cold_room", "water_treatment", "domestic_pumps_biz", "lighting_nonessential", "ev_fleet", "commercial_bess"}


def _r(v):
    return [round(float(x), 3) for x in v]


def _mall_plant(m: P, a, ctx, load) -> dict:
    """Chiller plant of a mall (WP4 model): plant cooling qc, plant electric P >= every segment of the convex part-load
    curve, the RC zone exactly as the model integrates it, latent load served while open, optional chilled-water
    storage, comfort band while open (or no worse than usual), and no cooling borrowed from tomorrow (the zone and the
    store end the day no worse than usual)."""
    p = a["params"]
    mm, drv, t0 = mall_drive(a, ctx)
    ub_ = mall_usual(a, ctx)
    Tb = ub_["temp_c"]
    occ = drv["open"]
    pre = in_window((mm.open_h - p.get("precool_h", ML.PRECOOL_H)) % 24, mm.open_h)
    lat = np.where(occ, drv["latent_served"], 0.0)
    qc = m.var(N, lat, np.where(occ | pre, mm.qc_rated_kw, np.maximum(ub_["qc"], 0.0)))
    P_ = m.var(N, 0, mm.plant_rated_kw, 1e-6 * DT)
    for s_, b_ in ML.plant_segments(mm):
        for i in range(N):
            m.row([P_[i], qc[i]], [1, -s_], b_, np.inf)
    tes = mm.tes_kwh_th > 0 and mm.tes_kw_th > 0
    if tes:
        ch, dis = m.var(N, 0, mm.tes_kw_th), m.var(N, 0, mm.tes_kw_th)
        S = m.var(N + 1, 0, mm.tes_kwh_th)
        s0 = float(min(p.get("tes_soc_kwh", 0.0), mm.tes_kwh_th))
        m.row([S[0]], [1], s0, s0)
        for i in range(N):
            m.row([S[i + 1], S[i], ch[i], dis[i]], [1, -(1 - ML.TES_LOSS_PER_H * DT), -DT, DT], 0, 0)
        m.row([S[N]], [1], s0, np.inf)                       # the store ends the day at least as full as it began
    T = m.var(N + 1, -60, 60)
    m.row([T[0]], [1], t0, t0)
    lo_c, hi_c = mm.comfort_c
    lo = np.where(occ, np.minimum(lo_c, Tb[1:] - 1e-6), -60.0)
    hi = np.where(occ, np.maximum(hi_c, Tb[1:] + 1e-6), 60.0)
    k0 = int((ctx.get("actual") or {}).get("until", 0))       # re-plan: temperatures before k0 are facts, not limits
    zm = ((ctx.get("actual") or {}).get("zone_c") or {}).get(a["asset_id"]) if k0 else None
    for i in range(N):
        a_, c_, d_ = float(drv["a"][i]), float(drv["c"][i]), float(drv["d"][i])
        ix, cf = [T[i + 1], T[i], qc[i]], [1.0, -a_, d_]      # T[i+1] = a T[i] + c - d (qc - latent - charge + discharge)
        if tes:
            ix += [ch[i], dis[i]]
            cf += [-d_, d_]
            m.row([qc[i], ch[i], dis[i]], [1, -1, 1], lat[i], np.inf)      # no negative sensible cooling
        if zm is None or i >= k0:                             # with a measured zone temperature the past is a fact
            m.row(ix, cf, c_ + d_ * lat[i], c_ + d_ * lat[i])
        if i + 1 > k0:
            m.row([T[i + 1]], [1], lo[i], hi[i])
        load[i].append((P_[i], 1))
    if zm is not None:
        m.row([T[k0]], [1], float(zm), float(zm))            # re-plan from the measured zone temperature
    m.row([T[N]], [1], -60, float(Tb[N]) + 1e-6)              # no warmer than usual at midnight: nothing borrowed
    policy = p.get("policy", "comfort_neutral")
    if policy == "comfort_neutral":                          # on average no warmer than usual while open: flexibility, not a setpoint change
        ko = [T[i + 1] for i in range(N) if occ[i] and i + 1 > k0]
        if ko:
            m.row(ko, np.ones(len(ko)), -np.inf, float(sum(Tb[i + 1] for i in range(N) if occ[i] and i + 1 > k0)) + 1e-6)
    k_env = ML.envelope_start(mm, drv, ub_)
    env = dict(start=f"{k_env // 4:02d}:{k_env % 4 * 15:02d}",
               as_is=ML.envelope(mm, drv, t0, k_env / 4), precooled=ML.envelope(mm, drv, t0, k_env / 4, precool=True))
    out = dict(power=lambda s: s[P_])
    out["extra"] = lambda s: dict(
        temp_c=_r(s[T]), band=[lo_c, hi_c], occupied=[bool(v) for v in occ], usual_temp_c=_r(Tb), top_c=float(hi_c),
        model=ML.MODEL, cooling_kw_th=_r(s[qc]), usual_cooling_kw_th=_r(ub_["qc"]), latent_kw_th=_r(lat),
        tes_soc_kwh=_r(s[S]) if tes else None, start_c=round(t0, 3), flex_envelope=env, policy=policy,
        mean_open_temp_c=round(float(np.mean(s[T][1:][occ])), 3) if occ.any() else None,
        usual_mean_open_temp_c=round(float(np.mean(Tb[1:][occ])), 3) if occ.any() else None,
        avoided_note=("plant energy not used: better part-load COP and cooler hours" if policy == "comfort_neutral" else
                      "plant energy not used: includes running warmer within the comfort band (a set-point change)"))
    return out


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
        k0 = int((ctx.get("actual") or {}).get("until", 0))   # re-plan: levels before k0 are facts, not limits
        lvl = m.var(N + 1, np.where(np.arange(N + 1) <= k0, 0.0, p["min_level_l"]) if k0 else p["min_level_l"], p["tank_l"])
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
    elif t in ("washing_machine", "dishwasher", "dryer", "water_treatment") or block_job(a):
        if t == "water_treatment" or block_job(a):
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
    elif t == "chiller" and p.get("model") == ML.MODEL:
        res.update(_mall_plant(m, a, ctx, load))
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
        k0 = int((ctx.get("actual") or {}).get("until", 0))   # re-plan: temperatures before k0 are facts, not limits
        for i in range(N):                                  # C (T[i+1] − T[i]) / Δt = UA (Tout − T[i]) − cop q[i]
            m.row([T[i + 1], T[i], q[i]], [C / DT, -(C / DT) + UA, cop], UA * tout[i], UA * tout[i])
            if i + 1 > k0:
                m.row([T[i + 1]], [1], lo[i], hi[i])
            load[i].append((q[i], 1))
        m.row([T[N]], [1], -60, max(float(Tb[N]), t0) + (0.5 if t not in ("cold_room", "chiller") else 0))   # a chiller ends no warmer than usual: nothing borrowed from tomorrow
        res["power"] = lambda s: s[q]
        res["extra"] = lambda s: dict(temp_c=_r(s[T]), band=[p["min_c"], p["max_c"]], occupied=[bool(v) for v in occ],
                                      usual_temp_c=_r(Tb), top_c=float(top))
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
        res["const"] = np.asarray(u, float).copy()          # the usual power is not a variable: it enters the site balance as a constant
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
    if (extra or {}).get("model") == ML.MODEL:              # mall chiller plant: net plant energy not used is avoided
        added = float(np.maximum(prof - u, 0).sum() * DT)
        avoided, moved = max(0.0, moved - added), min(moved, added)
    ev = (prof > 1e-6)
    start = float(np.argmax(ev) / 4) if ev.any() else None
    end = float((N - np.argmax(ev[::-1])) / 4) if ev.any() else None
    pk = (HOURS >= 17) & (HOURS < 22)
    return dict(asset_id=a["asset_id"], name=a["name"], type=a["type"], flex_class=a["flex_class"], planned=not fixed,
                reason=why if fixed else (why or ""), usual_kw=_r(u), plan_kw=_r(prof), start=start, end=end,
                energy_kwh=round(float(prof.sum() * DT), 3), usual_energy_kwh=round(float(u.sum() * DT), 3),
                shifted_kwh=round(moved, 3), avoided_kwh=round(avoided, 3), evening_kw_change=round(float((prof - u)[pk].mean()) if pk.any() else 0, 3),
                peak_kw_change=round(float((prof - u).max()), 3), est_saving_inr=round(float(saving), 2), extra=extra)
