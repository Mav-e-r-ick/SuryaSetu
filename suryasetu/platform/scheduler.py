"""
Cost-aware day-ahead scheduler for ONE site (home, commercial building or industrial facility): mixed-integer LP
solved with HiGHS (scipy.optimize.milp).

Device models (params in assets.py templates)
  run      fixed-power device that must run n intervals inside a window (pump, geyser, washing machine, process
           batch, compressor batch). interruptible=False -> one contiguous run (start binaries). min_run enforced.
  store    a device that fills a store that is drawn down by a demand profile (water tank, hot-water cylinder,
           chilled-water / compressed-air / cold-store buffer): level bounds, on/off or continuous power.
  ev       continuous charging power while plugged in; energy needed by departure.
  thermal  room / building / cold room temperature, first-order RC model; comfort band per interval (soft, penalised).
  battery  charge / discharge, efficiency, SoC bounds, end SoC >= start, degradation cost per kWh discharged.
  fixed    non-flexible or safety-critical load (refrigerator, lifts, emergency lighting, critical hospital load,
           process load on the production schedule). Never scheduled.

Objective (strategy E, SuryaSetu): import cost at the ToD tariff - export value under the settlement mode
  + demand charge on the day's peak import + battery degradation + comfort-violation penalty
  + preference penalty (outside the preferred window) + REBOUND penalty (import above the baseline import + allowance
  in any interval, so no new peak is created) + optional transformer congestion signal (Rs/kWh adder or kW cap).

Hard constraints: physical limits, windows, energy needs, store bounds, contract demand, battery limits.
Soft (penalised): comfort band, preferences, rebound. If the hard constraints cannot all hold, `diagnose` explains
which device or limit makes the day infeasible.

Strategies compared on the same physics and the same bill:
  A  no optimisation (habitual schedule)              B  tariff-only (sees the ToD tariff, not the PV)
  C  solar-surplus-only (maximise own-solar use)       D  static rule schedule (fixed timers)
  E  SuryaSetu (full objective above)
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from . import balance as BAL

BLOCKS = 96
DT_H = 0.25


class Infeasible(Exception):
    def __init__(self, reasons):
        super().__init__("; ".join(reasons))
        self.reasons = reasons


class _M:
    def __init__(self):
        self.lb, self.ub, self.c, self.integ = [], [], [], []
        self.n = 0
        self.rows, self.cols, self.vals, self.rlo, self.rhi = [], [], [], [], []
        self.m = 0

    def var(self, n, lb=0.0, ub=np.inf, cost=0.0, integer=False):
        i = np.arange(self.n, self.n + n)
        self.lb.append(np.broadcast_to(np.asarray(lb, float), (n,)).copy())
        self.ub.append(np.broadcast_to(np.asarray(ub, float), (n,)).copy())
        self.c.append(np.broadcast_to(np.asarray(cost, float), (n,)).copy())
        self.integ.append(np.full(n, 1 if integer else 0))
        self.n += n
        return i

    def row(self, terms, lo, hi):
        """terms: list of (var_index_array_or_int, coef_array_or_scalar) for ONE row."""
        for idx, cf in terms:
            idx = np.atleast_1d(idx)
            cf = np.broadcast_to(np.asarray(cf, float), idx.shape)
            self.rows += [self.m] * len(idx)
            self.cols += list(idx)
            self.vals += list(cf)
        self.rlo.append(lo)
        self.rhi.append(hi)
        self.m += 1

    def solve(self, time_limit=20.0):
        c = np.concatenate(self.c)
        A = coo_matrix((self.vals, (self.rows, self.cols)), shape=(self.m, self.n)).tocsr()
        cons = [LinearConstraint(A, np.array(self.rlo, float), np.array(self.rhi, float))] if self.m else []
        r = milp(c, constraints=cons, integrality=np.concatenate(self.integ),
                 bounds=Bounds(np.concatenate(self.lb), np.concatenate(self.ub)),
                 options=dict(time_limit=time_limit, mip_rel_gap=1e-4, disp=False))
        return r


def _mask(win, n=BLOCKS):
    m = np.zeros(n, bool)
    if win is None:
        m[:] = True
        return m
    a, b = int(win[0]) % n, int(win[1]) % n
    if a < b:
        m[a:b] = True
    elif a > b:                                   # wraps midnight
        m[a:] = True
        m[:b] = True
    else:
        m[:] = True
    return m


# ---------------------------------------------------------------------------------------------- baseline (strategy A)
def habitual(dev: dict, temp=None) -> np.ndarray:
    """Today's behaviour of one device (kW per interval)."""
    k, p = dev["kind"], dev["params"]
    out = np.zeros(BLOCKS)
    if k == "fixed":
        return np.asarray(p["profile_kw"], float)
    if k == "run":
        s, n = int(p["baseline_start"]), int(p["n_blocks"])
        out[(s + np.arange(n)) % BLOCKS] = p["power_kw"]
        return out
    if k == "store" and not p.get("on_off", True):       # continuous buffer: follows its demand today
        return np.asarray(p["draw_kw"], float) / p.get("eff", 1.0) + p.get("loss_kwh_per_block", 0.0) / DT_H
    if k == "store":
        # habitual: refill at the baseline start time until full
        s = int(p["baseline_start"])
        need = max(p["level_target_kwh"] - p["level0_kwh"] + np.sum(p["draw_kw"]) * DT_H, 0.0)
        blocks = int(np.ceil(need / (p["power_kw"] * p.get("eff", 1.0) * DT_H) - 1e-9))
        out[(s + np.arange(blocks)) % BLOCKS] = p["power_kw"]
        return out
    if k == "ev":
        need, P, eta = p["need_kwh"], p["power_kw"], p.get("eff", 0.92)
        av = _mask(p["plugged"])
        order = np.r_[np.arange(int(p["plugged"][0]), BLOCKS), np.arange(0, int(p["plugged"][0]))]
        left = need
        for t in order:
            if av[t] and left > 1e-9:
                q = min(P, left / (eta * DT_H))
                out[t] = q
                left -= q * eta * DT_H
        return out
    if k == "thermal":
        return thermostat(dev, temp)
    if k == "battery":
        return np.zeros(BLOCKS)                    # handled by the self-consumption rule in evaluate()
    raise ValueError(k)


def _amb(p, temp):
    """Ambient seen by a thermal device: outdoor temperature, or a fixed indoor ambient (cold rooms, fridges)."""
    return np.full(BLOCKS, float(p["ambient_c"])) if p.get("ambient_c") is not None else np.asarray(temp, float)


def thermostat(dev, temp):
    p = dev["params"]
    temp = _amb(p, temp)
    T = p["t0_c"]
    a = DT_H / p["c_kwh_per_k"]
    out = np.zeros(BLOCKS)
    occ = _mask(p.get("occupied"))
    for t in range(BLOCKS):
        sp = p["setpoint_c"] if occ[t] else p["unoccupied_max_c"]
        drift = T + a * p["ua_kw_per_k"] * (temp[t] - T)
        need = max((drift - sp) / (a * p["cop"]), 0.0) if p.get("mode", "cool") == "cool" else 0.0
        q = min(need, p["power_kw"]) if (p.get("baseline_on") is None or _mask(p["baseline_on"])[t]) else 0.0
        out[t] = q
        T = drift - a * p["cop"] * q
    return out


# ---------------------------------------------------------------------------------------------- optimisation
def optimise(devices: list[dict], base_kw, pv_kw, temp_c, tariff: dict, monthly_kwh: float = 200.0,
             strategy: str = "E", congestion=None, contract_kw: float | None = None,
             rebound_allowance_kw: float = 0.25, weights: dict | None = None, time_limit=20.0,
             _explain: bool = True) -> dict:
    """Schedule the flexible devices. Returns per-device kW, import/export, objective parts and status."""
    W = dict(comfort=50.0, preference=0.5, rebound=4.0, demand_scale=1.0)
    W.update(weights or {})
    base = np.asarray(base_kw, float) + sum((habitual(d) for d in devices if d["kind"] == "fixed"), np.zeros(BLOCKS))
    pv = np.asarray(pv_kw, float)
    temp = np.asarray(temp_c, float)
    price = BAL.import_price(tariff, monthly_kwh)
    s = tariff["settlement"]
    if s["mode"] == "net_metering":
        xval = np.minimum(price, price)            # netted within the ToD zone at the retail rate (approximation)
    else:
        xval = np.full(BLOCKS, float(s["export_rate_rs_kwh"]))
    if s["mode"] == "gross_metering":
        xval = np.zeros(BLOCKS)                    # all PV is sold anyway; self-use saves nothing extra
    pv_seen = pv.copy()
    if strategy == "B":                            # tariff-only: blind to PV
        pv_seen = np.zeros(BLOCKS)
        xval = np.zeros(BLOCKS)
    if strategy == "C":                            # solar-surplus-only: flat import value, no export value
        price = np.full(BLOCKS, float(price.mean()))
        xval = np.zeros(BLOCKS)
    demand_rate = tariff.get("demand_charge_rs_per_kva_month", 0.0) / 0.9 / 30.0 * W["demand_scale"]
    cong = np.zeros(BLOCKS) if congestion is None or strategy != "E" else np.asarray(congestion.get("adder_rs_kwh",
                                                                                                     np.zeros(BLOCKS)))
    cap = None if congestion is None or strategy != "E" else congestion.get("cap_kw")

    M = _M()
    netm = s["mode"] == "net_metering" and strategy in ("D", "E")
    imp = M.var(BLOCKS, 0, np.inf if contract_kw is None else contract_kw,
                (cong if netm else price + cong) * DT_H)
    exp_ = M.var(BLOCKS, 0, np.inf, 0.0 if netm else -xval * DT_H)
    if netm:
        # exact net-metering settlement per ToD zone: (imports - exports) in the zone = pos - sur;
        # pos is billed at the zone's retail rate, a surplus (sur) is credited only at the export rate
        zone = BAL.tod_zone(tariff)
        for z in ("solar", "normal", "peak"):
            m = np.where(zone == z)[0]
            if not len(m):
                continue
            rate = float(price[m].mean())
            pos = M.var(1, 0, np.inf, rate)
            sur = M.var(1, 0, np.inf, -float(s["export_rate_rs_kwh"]))
            M.row([(imp[m], DT_H), (exp_[m], -DT_H), (pos, -1.0), (sur, 1.0)], 0, 0)
    peak = M.var(1, 0, np.inf, demand_rate + (0.05 if strategy == "E" else 0.0))   # small tie-breaker on peaks
    flows = []          # (var indices, coefficient) contributing to site load per interval
    info = []
    for di, d in enumerate(devices):
        k, p = d["kind"], d["params"]
        if k == "fixed":
            info.append(None)
            continue
        if k == "run":
            n, P, win = int(p["n_blocks"]), float(p["power_kw"]), _mask(p.get("window"))
            pref = _mask(p.get("preferred", p.get("window")))
            on = M.var(BLOCKS, 0, win.astype(float), W["preference"] * (~pref) * (strategy == "E"), integer=True)
            M.row([(on, 1.0)], n, n)
            if not p.get("interruptible", True):
                st = M.var(BLOCKS, 0, 1, 0, integer=True)
                M.row([(st, 1.0)], 1, 1)
                for t in range(BLOCKS):              # on[t] = sum of starts in the last n intervals (no wrap)
                    ks = [q for q in range(max(0, t - n + 1), t + 1)]
                    M.row([(on[t], 1.0), (st[np.array(ks)], -1.0)], 0, 0)
                for t in range(BLOCKS - n + 1, BLOCKS):
                    M.row([(st[t], 1.0)], 0, 0)       # must finish inside the day
            elif p.get("min_run", 1) > 1:
                L = int(p["min_run"])
                for t in range(1, BLOCKS):           # if switched on at t, stay on L intervals
                    for j in range(1, L):
                        if t + j < BLOCKS:
                            M.row([(on[t], 1.0), (on[t - 1], -1.0), (on[t + j], -1.0)], -np.inf, 0)
            flows.append((on, P))
            info.append(dict(on=on, P=P))
        elif k == "store":
            P, eff = float(p["power_kw"]), float(p.get("eff", 1.0))
            win = _mask(p.get("window"))
            integer = p.get("on_off", True)
            x = M.var(BLOCKS, 0, win.astype(float) * (1.0 if integer else P), 0, integer=integer)
            coef = P if integer else 1.0
            lvl = M.var(BLOCKS + 1, p["level_min_kwh"], p["level_max_kwh"])
            M.row([(lvl[0], 1.0)], p["level0_kwh"], p["level0_kwh"])
            draw = np.asarray(p["draw_kw"], float)
            loss = float(p.get("loss_kwh_per_block", 0.0))
            for t in range(BLOCKS):
                M.row([(lvl[t + 1], 1.0), (lvl[t], -1.0), (x[t], -coef * eff * DT_H)], -draw[t] * DT_H - loss,
                      -draw[t] * DT_H - loss)
            M.row([(lvl[BLOCKS], 1.0)], p["level_target_kwh"], np.inf)
            if p.get("max_runtime_blocks") is not None and integer:
                M.row([(x, 1.0)], 0, p["max_runtime_blocks"])
            flows.append((x, coef))
            info.append(dict(x=x, coef=coef, lvl=lvl))
        elif k == "ev":
            P, eta = float(p["power_kw"]), float(p.get("eff", 0.92))
            av = _mask(p["plugged"])
            x = M.var(BLOCKS, 0, av * P, 0)
            M.row([(x, eta * DT_H)], p["need_kwh"], np.inf)
            flows.append((x, 1.0))
            info.append(dict(x=x))
        elif k == "thermal":
            P, cop, C, UA = p["power_kw"], p["cop"], p["c_kwh_per_k"], p["ua_kw_per_k"]
            a = DT_H / C
            tamb = _amb(p, temp)
            x = M.var(BLOCKS, 0, P, 0)
            T = M.var(BLOCKS + 1, -50, 80)
            # comfort slack (K), soft; a food-safety band (cold rooms) costs 100x more, so the optimiser only leaves it
            # when the equipment physically cannot hold it - never to save money
            sl = M.var(BLOCKS, 0, np.inf, W["comfort"] * (100.0 if p.get("safety_band") else 1.0))
            M.row([(T[0], 1.0)], p["t0_c"], p["t0_c"])
            occ = _mask(p.get("occupied"))
            for t in range(BLOCKS):
                # T[t+1] = T[t] + a*UA*(Tout - T[t]) - a*cop*x
                M.row([(T[t + 1], 1.0), (T[t], -(1 - a * UA)), (x[t], a * cop)], a * UA * tamb[t], a * UA * tamb[t])
                hi = p["comfort_max_c"] if occ[t] else p["unoccupied_max_c"]
                M.row([(T[t + 1], 1.0), (sl[t], -1.0)], -np.inf, hi)
                if tamb[t] >= p["comfort_min_c"]:   # a cooler is only answerable for over-cooling, not for winter
                    M.row([(T[t + 1], 1.0), (sl[t], 1.0)], p["comfort_min_c"], np.inf)
            flows.append((x, 1.0))
            info.append(dict(x=x, T=T, sl=sl))
        elif k == "battery":
            P, E = p["power_kw"], p["capacity_kwh"]
            ec, ed = p.get("eff_c", 0.95), p.get("eff_d", 0.95)
            c = M.var(BLOCKS, 0, P, 0.01)            # tiny cost: no simultaneous charge/discharge cycling
            dsc = M.var(BLOCKS, 0, P, p.get("degradation_rs_kwh", 1.5) * DT_H)
            soc = M.var(BLOCKS + 1, p["soc_min"] * E, p["soc_max"] * E)
            M.row([(soc[0], 1.0)], p["soc0"] * E, p["soc0"] * E)
            for t in range(BLOCKS):
                M.row([(soc[t + 1], 1.0), (soc[t], -1.0), (c[t], -ec * DT_H), (dsc[t], DT_H / ed)], 0, 0)
            M.row([(soc[BLOCKS], 1.0)], p["soc0"] * E, np.inf)
            if not p.get("grid_charging", False):    # charge only from own PV surplus (common for subsidy schemes)
                for t in range(BLOCKS):
                    M.row([(c[t], 1.0)], -np.inf, max(pv[t] - base[t], 0.0))
            flows.append((c, 1.0))
            flows.append((dsc, -1.0))
            info.append(dict(c=c, d=dsc, soc=soc))
        else:
            raise ValueError(f"unknown device kind {k}")
    # site balance: imp - exp = base + sum(flows) - pv_seen ; export <= pv
    for t in range(BLOCKS):
        terms = [(imp[t], 1.0), (exp_[t], -1.0)]
        for idx, cf in flows:
            terms.append((idx[t], -cf))
        M.row(terms, base[t] - pv_seen[t], base[t] - pv_seen[t])
        M.row([(exp_[t], 1.0)], -np.inf, max(pv_seen[t], 0.0))
        M.row([(peak[0], 1.0), (imp[t], -1.0)], 0, np.inf)
        if cap is not None:
            M.row([(imp[t], 1.0)], -np.inf, float(np.asarray(cap)[t]))
    reb = None
    if strategy == "E":
        a_imp = np.clip(base + sum((habitual(d, temp) for d in devices if d["kind"] not in ("fixed", "battery")),
                                   np.zeros(BLOCKS)) - pv, 0, None)
        # rebound guard: no interval may exceed TODAY's peak import (+ allowance); penalised per kW above it
        R = float(a_imp.max()) + rebound_allowance_kw
        reb = M.var(BLOCKS, 0, np.inf, W["rebound"] * DT_H)
        for t in range(BLOCKS):
            M.row([(reb[t], 1.0), (imp[t], -1.0)], -R, np.inf)
    r = M.solve(time_limit)
    if r.x is None:
        why = diagnose(devices, base, pv, contract_kw)
        if not why and _explain and len(devices) > 1:
            # deletion filter: which device, removed on its own, makes the day feasible?
            for i, d in enumerate(devices):
                try:
                    optimise(devices[:i] + devices[i + 1:], base_kw, pv_kw, temp_c, tariff, monthly_kwh, strategy,
                             congestion, contract_kw, rebound_allowance_kw, weights, time_limit, _explain=False)
                    why.append(f"{d.get('name', d['kind'])}: its window, targets or limits cannot be met together "
                               f"with the rest of the day (the day is feasible without it)")
                except Infeasible:
                    continue
        raise Infeasible(why or [f"solver status {r.status}: {r.message}"])
    x = r.x
    out_dev = []
    for d, inf in zip(devices, info):
        if inf is None:
            out_dev.append(habitual(d))
            continue
        if d["kind"] == "run":
            out_dev.append(np.round(x[inf["on"]]) * inf["P"])
        elif d["kind"] == "store":
            out_dev.append(np.clip(x[inf["x"]], 0, None) * inf["coef"])
        elif d["kind"] in ("ev", "thermal"):
            out_dev.append(np.clip(x[inf["x"]], 0, None))
        elif d["kind"] == "battery":
            out_dev.append(np.clip(x[inf["c"]], 0, None) - np.clip(x[inf["d"]], 0, None))
    extra = {}
    for d, inf in zip(devices, info):
        if inf and d["kind"] == "thermal":
            extra[d.get("id", d["name"])] = dict(temp_c=x[inf["T"]].tolist(), comfort_slack_k=float(x[inf["sl"]].sum()))
        if inf and d["kind"] == "battery":
            extra[d.get("id", d["name"])] = dict(soc_kwh=x[inf["soc"]].tolist())
        if inf and d["kind"] == "store":
            extra[d.get("id", d["name"])] = dict(level_kwh=x[inf["lvl"]].tolist())
    return dict(status="optimal" if r.status == 0 else f"status {r.status}", strategy=strategy, device_kw=out_dev,
                objective=float(r.fun), mip_gap=float(getattr(r, "mip_gap", 0.0) or 0.0), states=extra)


def diagnose(devices, base, pv, contract_kw):
    """Why the hard constraints cannot all hold (checked device by device)."""
    why = []
    for d in devices:
        k, p = d["kind"], d["params"]
        nm = d.get("name", k)
        if k == "run":
            w = _mask(p.get("window")).sum()
            if p["n_blocks"] > w:
                why.append(f"{nm}: needs {p['n_blocks']} intervals but the window has only {w}")
        if k == "ev":
            cap = _mask(p["plugged"]).sum() * p["power_kw"] * p.get("eff", 0.92) * DT_H
            if p["need_kwh"] > cap + 1e-9:
                why.append(f"{nm}: needs {p['need_kwh']:.1f} kWh but can take at most {cap:.1f} kWh while plugged in")
        if k == "store":
            w = _mask(p.get("window")).sum()
            need = p["level_target_kwh"] - p["level0_kwh"] + np.sum(p["draw_kw"]) * DT_H
            cap = w * p["power_kw"] * p.get("eff", 1.0) * DT_H
            mx = p.get("max_runtime_blocks")
            if mx is not None:
                cap = min(cap, mx * p["power_kw"] * p.get("eff", 1.0) * DT_H)
            if need > cap + 1e-9:
                why.append(f"{nm}: must deliver {need:.1f} kWh but the window / runtime limit allows {cap:.1f} kWh")
        if k == "battery" and not (p["soc_min"] <= p["soc0"] <= p["soc_max"]):
            why.append(f"{nm}: start SoC outside its limits")
    if contract_kw is not None:
        over = float((np.asarray(base) - np.asarray(pv)).max() - contract_kw)
        if over > 0:
            why.append(f"non-flexible load alone exceeds the contract demand by {over:.1f} kW")
    return why


# ---------------------------------------------------------------------------------------------- evaluation
def battery_rule(dev, base, pv, others):
    """Strategy A for a battery: self-consumption rule (charge from surplus, discharge to cover import)."""
    p = dev["params"]
    E, P = p["capacity_kwh"], p["power_kw"]
    soc, out = p["soc0"] * E, np.zeros(BLOCKS)
    for t in range(BLOCKS):
        net = base[t] + others[t] - pv[t]
        if net < 0:
            q = min(-net, P, (p["soc_max"] * E - soc) / (p.get("eff_c", 0.95) * DT_H))
            out[t] = q
            soc += q * p.get("eff_c", 0.95) * DT_H
        else:
            q = min(net, P, (soc - p["soc_min"] * E) * p.get("eff_d", 0.95) / DT_H)
            out[t] = -q
            soc -= q / p.get("eff_d", 0.95) * DT_H
    return out


def evaluate(devices, device_kw, base_kw, pv_kw, tariff, monthly_kwh=200.0, connected_kw=3.0) -> dict:
    base = np.asarray(base_kw, float)
    pv = np.asarray(pv_kw, float)
    load = base.copy()
    ch, dis = np.zeros(BLOCKS), np.zeros(BLOCKS)
    for d, kw in zip(devices, device_kw):
        kw = np.asarray(kw, float)
        if d["kind"] == "battery":
            ch += np.clip(kw, 0, None)
            dis += np.clip(-kw, 0, None)
        else:
            load += kw
    b = BAL.balance(load, pv, ch, dis)
    bill = BAL.settle_day(b["series"]["import_kw"], b["series"]["export_kw"], tariff, monthly_kwh, connected_kw,
                          pv_kw=pv, load_kw=load)
    # a battery that ends the day emptier than it started has borrowed energy: charge it at the mean import price
    d_soc = float((ch * 0.95 - dis / 0.95).sum() * DT_H)
    adj = max(-d_soc, 0.0) * float(BAL.import_price(tariff, monthly_kwh).mean()) / 0.95
    bill = dict(bill, battery_terminal_adjustment_rs=adj, total_rs=bill["total_rs"] + adj)
    return dict(load_kw=load, import_kw=b["series"]["import_kw"], export_kw=b["series"]["export_kw"],
                totals=b["totals"], bill=bill, balanced=b["balanced"])


def comfort_violation_kh(dev, kw, temp) -> float:
    """K-hours outside the comfort band (occupied hours) for a thermal device run with power kw. A cooling device is
    answerable for rooms that are too warm and for over-cooling, not for a room that is cold because it is winter."""
    p = dev["params"]
    temp = _amb(p, temp)
    a = DT_H / p["c_kwh_per_k"]
    T, v = p["t0_c"], 0.0
    occ = _mask(p.get("occupied"))
    for t in range(BLOCKS):
        T = T + a * p["ua_kw_per_k"] * (temp[t] - T) - a * p["cop"] * float(kw[t])
        if occ[t]:                                 # only occupied hours count (nobody is uncomfortable at work)
            over = max(p["comfort_min_c"] - T, 0.0) if temp[t] >= p["comfort_min_c"] else 0.0   # over-cooling only
            v += (max(T - p["comfort_max_c"], 0.0) + over) * DT_H
    return v


STRATEGY_NAMES = {"A": "No optimisation (habitual)", "B": "Tariff-only scheduling", "C": "Solar-surplus-only",
                  "D": "Static timer schedule", "E": "SuryaSetu intelligent scheduling"}


def static_schedule(dev, temp):
    """Strategy D timers: pumps/geysers/washing at 11:00, EV from 23:00, AC as today, battery self-consumption."""
    k, p = dev["kind"], dev["params"]
    if k in ("run", "store"):
        q = dict(dev, params=dict(p, baseline_start=44 if _mask(p.get("window"))[44] else p["baseline_start"]))
        return habitual(q)
    if k == "ev":
        q = dict(dev, params=dict(p, plugged=[92, p["plugged"][1]] if _mask(p["plugged"])[92] else p["plugged"]))
        return habitual(q)
    return habitual(dev, temp)


def compare(devices, base_kw, pv_kw, temp_c, tariff, monthly_kwh=200.0, connected_kw=3.0, congestion=None,
            contract_kw=None, weights=None) -> dict:
    """Run strategies A-E on the same day and evaluate every schedule with the same physics and bill."""
    base = np.asarray(base_kw, float) + sum((habitual(d) for d in devices if d["kind"] == "fixed"), np.zeros(BLOCKS))
    pv = np.asarray(pv_kw, float)
    flex = [d for d in devices if d["kind"] != "fixed"]
    out = {}
    hab = [habitual(d, temp_c) for d in flex]
    others = sum((h for d, h in zip(flex, hab) if d["kind"] != "battery"), np.zeros(BLOCKS))
    hab = [battery_rule(d, base, pv, others) if d["kind"] == "battery" else h for d, h in zip(flex, hab)]
    st = [static_schedule(d, temp_c) for d in flex]
    others_d = sum((h for d, h in zip(flex, st) if d["kind"] != "battery"), np.zeros(BLOCKS))
    st = [battery_rule(d, base, pv, others_d) if d["kind"] == "battery" else h for d, h in zip(flex, st)]
    scheds = {"A": hab, "D": st}
    errors = {}
    for s_ in ("B", "C", "E"):
        try:
            scheds[s_] = optimise(flex, base, pv, temp_c, tariff, monthly_kwh, s_, congestion, contract_kw,
                                   weights=weights)["device_kw"]
        except Infeasible as e:
            errors[s_] = e.reasons
    for s_, kw in scheds.items():
        ev = evaluate(flex, kw, base, pv, tariff, monthly_kwh, connected_kw)
        evening = float(ev["import_kw"][72:92].sum() * DT_H)
        cv = sum(comfort_violation_kh(d, k, temp_c) for d, k in zip(flex, kw) if d["kind"] == "thermal")
        out[s_] = dict(name=STRATEGY_NAMES[s_], bill_rs=ev["bill"]["total_rs"], energy_rs=ev["bill"]["energy_rs"],
                       comfort_violation_kh=float(cv),
                       demand_rs=ev["bill"]["demand_rs"], import_kwh=ev["totals"]["import_kwh"],
                       export_kwh=ev["totals"]["export_kwh"], peak_import_kw=ev["totals"]["peak_import_kw"],
                       evening_import_kwh=evening, self_consumption_ratio=ev["totals"]["self_consumption_ratio"],
                       import_kw=ev["import_kw"].tolist(), export_kw=np.asarray(ev["export_kw"]).tolist(),
                       load_kw=np.asarray(ev["load_kw"]).tolist(),
                       battery_kw=sum((np.asarray(k, float) for d, k in zip(flex, kw) if d["kind"] == "battery"),
                                      np.zeros(BLOCKS)).tolist(),
                       device_kw=[np.asarray(k).tolist() for k in kw],
                       balanced=ev["balanced"])
    if "A" in out:
        for s_ in out:
            out[s_]["saving_vs_A_rs"] = out["A"]["bill_rs"] - out[s_]["bill_rs"]
            out[s_]["new_peak_vs_A_kw"] = max(0.0, out[s_]["peak_import_kw"] - out["A"]["peak_import_kw"])
    return dict(strategies=out, infeasible=errors, devices=[d.get("name") for d in flex])
