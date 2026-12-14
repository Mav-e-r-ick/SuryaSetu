"""
SuryaSetu rolling-horizon optimiser for one distribution transformer.

Every 15 minutes it solves a 24-hour linear programme over every controllable device behind the DT
and executes only the first block (receding horizon). Objective, in rupees:

    power-purchase cost      sum_b price_b * net_kW_b * dt                      (DISCOM's IEX cost)
  + transformer ageing        convex piecewise cost of kVA loading, from IEC 60076-7 ageing
  + overload guard            penalty above the 80% soft cap, very large above 100%
  + reverse-flow penalty      small, discourages noon back-feed into the DT
  + ramp penalty              small, staggers relays so shifted load does not create a midday spike
  + household ToD bills       each home's own tariff, so no one is shifted into dearer hours
  + comfort slack             very large, so household limits are only broken if infeasible

subject to each household's own rules (tank full by 7 AM, AC <= 27 C, hot water by 19:30,
inverter backup ready by 18:00, EV charged by departure) and to device physics.

Relays act within a 15-minute block by duty-cycling, so device power is continuous in [0, P_max].
Solver: HiGHS (via scipy.optimize.linprog).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

from .config import BLOCKS, DT_H, Config
from .thermal import ageing_cost_segments

BIG = 1e3


class LP:
    """Tiny sparse LP builder."""

    def __init__(self):
        self.lb, self.ub, self.c = [], [], []
        self.n = 0
        self.eq_r, self.eq_c, self.eq_v, self.eq_b = [], [], [], []
        self.ub_r, self.ub_c, self.ub_v, self.ub_b = [], [], [], []
        self.neq = 0
        self.nub = 0

    def var(self, n, lb=0.0, ub=np.inf, cost=0.0):
        idx = np.arange(self.n, self.n + n)
        self.lb.append(np.broadcast_to(np.asarray(lb, float), (n,)).copy())
        self.ub.append(np.broadcast_to(np.asarray(ub, float), (n,)).copy())
        self.c.append(np.broadcast_to(np.asarray(cost, float), (n,)).copy())
        self.n += n
        return idx

    def _rows(self, kind, cols, vals, rhs):
        """cols, vals: lists of equal-length arrays (one array per term); each array index is a row."""
        rhs = np.atleast_1d(np.asarray(rhs, float))
        m = len(rhs)
        base = self.neq if kind == "eq" else self.nub
        rows = np.arange(base, base + m)
        R, C, V = (self.eq_r, self.eq_c, self.eq_v) if kind == "eq" else (self.ub_r, self.ub_c, self.ub_v)
        for cc, vv in zip(cols, vals):
            cc = np.broadcast_to(np.asarray(cc), (m,))
            vv = np.broadcast_to(np.asarray(vv, float), (m,))
            R.append(rows)
            C.append(cc)
            V.append(vv)
        if kind == "eq":
            self.eq_b.append(rhs)
            self.neq += m
        else:
            self.ub_b.append(rhs)
            self.nub += m

    def eq(self, cols, vals, rhs):
        self._rows("eq", cols, vals, rhs)

    def le(self, cols, vals, rhs):
        self._rows("ub", cols, vals, rhs)

    def solve(self):
        c = np.concatenate(self.c)
        bounds = np.column_stack([np.concatenate(self.lb), np.concatenate(self.ub)])
        bounds = [(lo, None if np.isinf(hi) else hi) for lo, hi in bounds]
        A_eq = coo_matrix((np.concatenate(self.eq_v), (np.concatenate(self.eq_r), np.concatenate(self.eq_c))),
                          shape=(self.neq, self.n)).tocsr() if self.neq else None
        A_ub = coo_matrix((np.concatenate(self.ub_v), (np.concatenate(self.ub_r), np.concatenate(self.ub_c))),
                          shape=(self.nub, self.n)).tocsr() if self.nub else None
        res = linprog(c, A_ub=A_ub, b_ub=np.concatenate(self.ub_b) if self.nub else None,
                      A_eq=A_eq, b_eq=np.concatenate(self.eq_b) if self.neq else None,
                      bounds=bounds, method="highs")
        if res.status != 0:
            raise RuntimeError(f"LP failed: {res.message}")
        return res


@dataclass
class Forecast:
    """Inputs the optimiser sees for the next 24 h, indexed by horizon position (0 = now)."""
    base_kw: np.ndarray      # uncontrolled load of all homes (P50), kW
    solar_kw: np.ndarray     # rooftop PV (P50), kW
    temp: np.ndarray         # ambient, deg C
    price: np.ndarray        # Rs/kWh


def build_plan(cfg: Config, devices, states, t0: int, fc: Forecast, fixed: dict | None = None,
               battery_soc: float | None = None, H: int = BLOCKS, lp: "LP | None" = None):
    """Add one transformer's rolling-horizon problem to `lp` (a new LP if None) without solving it.
    Stage 4B: the feeder-wide optimiser places several transformers' problems, each exactly as below, in one LP.
    Returns (lp, handles). plan() = build_plan() + solve + extract, unchanged in arithmetic and ordering."""
    return _build(cfg, devices, states, t0, fc, fixed, battery_soc, H, lp)


def plan(cfg: Config, devices, states, t0: int, fc: Forecast, fixed: dict | None = None,
         battery_soc: float | None = None, H: int = BLOCKS):
    """Solve one rolling-horizon step.

    devices : list of Device
    states  : list of current state per device (tank kWh, heat kWh, SoC kWh, EV kWh, room deg C)
    t0      : current absolute block (0..95)
    fixed   : {device_index: kW} forced for position 0 (user override)
    Returns dict with 'p' (n_dev x H), 'net' (H), 'kva' (H), 'battery' (H) and objective parts.
    """
    lp, h = _build(cfg, devices, states, t0, fc, fixed, battery_soc, H, None)
    res = lp.solve()
    return extract(res.x, res.fun, h, fc)


def extract(x, fun, h, fc):
    """Read one transformer's plan out of a solved LP (x = solution vector)."""
    p_vars, net, bc, bd, pf = h["p_vars"], h["net"], h["bc"], h["bd"], h["pf"]
    P = np.array([x[v] for v in p_vars]) if p_vars else np.zeros((0, h["H"]))
    out = dict(p=P, net=x[net], kva=np.abs(x[net]) / pf, objective=fun,
               energy_cost=float((fc.price * x[net] * DT_H).sum()))
    if bc is not None:
        out["battery"] = x[bc] - x[bd]
    return out


def _build(cfg, devices, states, t0, fc, fixed, battery_soc, H, lp):
    o, tc = cfg.opt, cfg.dt
    fixed = fixed or {}
    lp = LP() if lp is None else lp
    absb = (t0 + np.arange(H)) % BLOCKS
    dt = DT_H
    from .mv import tod_rate
    hh_rate = tod_rate(cfg)[absb]
    p_vars = []
    service = []          # household-service slack columns (comfort / readiness / reserve); for feeder_opt only
    soft = o.w_comfort_rs

    for di, dev in enumerate(devices):
        pr, s0 = dev.params, states[di]
        ub = np.full(H, dev.p_max)
        svc = pr.get("svc", False)
        if svc:
            bfc = pr.get("b_fc", pr["b"])[absb]                     # forecast of the household's own use
            # pre-runs are capped at the rating; the household's own measured use is always allowed (even if a real
            # meter shows it above our nominal rating), exactly as simulate.physics clamps to max(p_max, b)
            ub = np.maximum(ub * pr["avail"][absb], bfc)
        elif dev.kind == "ev":
            ub = ub * pr.get("avail_plan", pr["avail"])[absb]        # usual pattern until the EV plugs in
        elif dev.kind == "ac":
            ub = ub * pr["allow"][absb]
        lbp = np.zeros(H)
        if di in fixed:
            fv = fixed[di]
            if svc:                                                   # keep the override consistent with the store
                s0c = min(max(s0, -pr.get("borrow", 0.0)), pr["cap"])
                keep = (1 - pr["loss"]) * s0c if s0c > 0 else s0c
                lo_f = max(bfc[0] - (keep + pr.get("borrow", 0.0)) / dt, 0.0)
                hi_f = max(min((pr["cap"] - keep) / dt + bfc[0], max(dev.p_max, bfc[0])), lo_f)
                fv = float(np.clip(fv, lo_f, hi_f))
            lbp[0] = ub[0] = fv
        p = lp.var(H, lbp, ub, o.w_household_bill * hh_rate * dt)   # the household's own ToD bill
        p_vars.append(p)
        if svc:
            # A load measured in a real meter (AC-like cooling, pump/geyser spikes). The household's own use b is
            # a service that must be delivered: the device may run EARLIER than the household ran it, never later.
            # Generalised battery: s = service delivered ahead of use, kWh-electric, -borrow <= s <= cap,
            #   s[i+1] = (1 - loss) s[i] + (p[i] - b[i]) dt
            # borrow = 0 for pumps and geysers (never later); for an AC it is the household's comfort band
            # (room at most 1 K above its own setting), and being in that band is priced so it is used only at the peak.
            # s = sp - sn: sp = delivered ahead (decays at `loss`), sn = comfort debt (red-team M5: persists until
            # repaid, priced every block it is held)
            bb = bfc
            bw = pr.get("borrow", 0.0)
            sp = lp.var(H + 1, 0.0, pr["cap"], 0.0)
            sn = lp.var(H + 1, 0.0, bw, np.r_[0.0, np.full(H, o.w_warm_rs_per_kwh_block)])
            lp.eq([sp[:1]], [1.0], [min(max(s0, 0.0), pr["cap"])])
            lp.eq([sn[:1]], [1.0], [min(max(-s0, 0.0), bw)])
            lp.eq([sp[1:], sn[1:], sp[:-1], sn[:-1], p], [1.0, -1.0, -(1 - pr["loss"]), 1.0, -dt], -bb * dt)
            continue
        if dev.kind == "ac":
            s = lp.var(H + 1, -50, 80, 0.0)
            lp.eq([s[:1]], [1.0], [s0])
            a = 1 - dt * pr["ua"] / pr["c"]
            g = dt * pr["cop"] / pr["c"]
            # s[i+1] - a s[i] + g p[i] = (1-a) Tout
            lp.eq([s[1:], s[:-1], p], [1.0, -a, g], (1 - a) * fc.temp)
            occ = pr["occ"][(absb + 1) % BLOCKS]
            u = lp.var(H, 0, np.inf, soft)
            service.append(u)
            hi = np.where(occ, pr["tmax"], 60.0)
            lp.le([s[1:], u], [1.0, -1.0], hi)                     # T <= comfort limit (soft)
            # never pre-cool below the floor; if the room would drift colder on its own (winter), the floor
            # follows that free-floating temperature, since an AC cannot heat
            free = np.empty(H)
            t = s0
            for i in range(H):
                t = a * t + (1 - a) * fc.temp[i]
                free[i] = t
            lp.le([s[1:]], [-1.0], -np.minimum(o.precool_floor_c, free - 1e-3))
            continue
        # storage-type devices
        if dev.kind == "pump":
            cap, lo, eff, loss = pr["cap_kwh"], pr["min_frac"] * pr["cap_kwh"], 1.0, 0.0
            w = pr["draw"][absb]
        elif dev.kind == "geyser":
            cap, lo, eff, loss = pr["cap_kwh"], 0.0, 1.0, pr["loss"]
            w = pr["draw"][absb]
        elif dev.kind == "inverter":
            cap, lo, eff, loss = pr["cap_kwh"], 0.2 * pr["cap_kwh"], pr["eta"], 0.0
            w = pr["drain"][absb]
        elif dev.kind == "ev":
            due = pr.get("need_due", pr["need_kwh"])
            # the one departure inside a 24 h horizon is this morning's (due, known) or tomorrow's (tonight's need)
            need = due if t0 <= pr["depart_block"] else pr.get("need_plan", pr["need_kwh"])
            cap, lo, eff, loss = max(need, pr["need_kwh"], due) * 1.3, 0.0, 1.0, 0.0
            w = np.where(absb == pr["depart_block"], need, 0.0)
        else:
            raise ValueError(dev.kind)
        s = lp.var(H + 1, -np.inf, cap, 0.0)
        lp.eq([s[:1]], [1.0], [min(s0, cap)])
        lp.eq([s[1:], s[:-1], p], [1.0, -(1 - loss), -eff * dt], -w)
        u = lp.var(H, 0, np.inf, soft)
        service.append(u)
        lp.le([s[1:], u], [-1.0, -1.0], -np.full(H, lo))           # s >= lo (soft)
        # readiness rules, applied at the state *entering* that block
        rule_blk = None
        need = None
        if dev.kind == "pump" and "full_by_block" in pr:
            rule_blk, need = pr["full_by_block"], 0.95 * cap
        elif dev.kind == "geyser":
            rule_blk = pr["ready_block"]
            need = min(cap, float(pr["draw"][rule_blk:rule_blk + 8].sum()) * 1.05)
        elif dev.kind == "inverter":
            rule_blk, need = pr["ready_block"], pr["ready_frac"] * cap
        if rule_blk is not None:
            pos = np.where(absb == rule_blk)[0]
            pos = pos[pos > 0]
            if len(pos):
                ur = lp.var(len(pos), 0, np.inf, soft)
                service.append(ur)
                lp.le([s[pos], ur], [-1.0, -1.0], -np.full(len(pos), need))
        # terminal: do not borrow from tomorrow (soft, priced like energy)
        ut = lp.var(1, 0, np.inf, 15.0)
        lp.le([s[H:H + 1], ut], [-1.0, -1.0], [-min(s0, cap) * 0.98])

    # optional shared battery at the DT
    bc = bd = None
    if cfg.battery.enabled:
        b = cfg.battery
        bc = lp.var(H, 0, b.kw, 0.05)
        bd = lp.var(H, 0, b.kw, 0.05)
        bs = lp.var(H + 1, 0.1 * b.kwh, b.kwh, 0.0)
        lp.eq([bs[:1]], [1.0], [battery_soc if battery_soc is not None else b.soc0 * b.kwh])
        lp.eq([bs[1:], bs[:-1], bc, bd], [1.0, -1.0, -b.eta * dt, dt / b.eta], np.zeros(H))
        ut = lp.var(1, 0, np.inf, 12.0)
        lp.le([bs[H:H + 1], ut], [-1.0, -1.0], [-(battery_soc if battery_soc is not None else b.soc0 * b.kwh)])

    # transformer balance
    net = lp.var(H, -np.inf, np.inf, fc.price * dt)
    cols = [net] + p_vars
    vals = [1.0] + [-1.0] * len(p_vars)
    if bc is not None:
        cols += [bc, bd]
        vals += [-1.0, 1.0]
    lp.eq(cols, vals, fc.base_kw - fc.solar_kw)
    # ramp: |net[i] - net[i-1]| priced, so relays are staggered instead of all switching in one block
    rmp = lp.var(H - 1, 0, np.inf, o.w_ramp_rs_per_kw)
    lp.le([net[1:], net[:-1], rmp], [1.0, -1.0, -1.0], np.zeros(H - 1))
    lp.le([net[1:], net[:-1], rmp], [-1.0, 1.0, -1.0], np.zeros(H - 1))
    exp = lp.var(H, 0, np.inf, o.w_reverse_rs_per_kwh * dt)
    lp.le([net, exp], [-1.0, -1.0], np.zeros(H))
    # kVA loading via convex ageing segments (both flow directions)
    widths, slopes = ageing_cost_segments(fc.temp, tc)
    segs = [lp.var(H, 0, w_, slopes[:, j] * dt) for j, w_ in enumerate(widths)]
    tail = lp.var(H, 0, np.inf, slopes[:, -1] * dt * 2)
    pf = tc.power_factor
    lp.le([net] + segs + [tail], [1 / pf] + [-1.0] * (len(segs) + 1), np.zeros(H))
    lp.le([net] + segs + [tail], [-1 / pf] + [-1.0] * (len(segs) + 1), np.zeros(H))
    ov = lp.var(H, 0, np.inf, o.w_overload_rs_per_kwh * pf * dt)
    lp.le([net, ov], [1 / pf, -1.0], np.full(H, o.loading_soft_cap * tc.rating_kva))
    ov2 = lp.var(H, 0, np.inf, BIG * dt)
    lp.le([net, ov2], [1 / pf, -1.0], np.full(H, o.loading_hard_cap * tc.rating_kva))

    return lp, dict(p_vars=p_vars, net=net, bc=bc, bd=bd, pf=pf, H=H, ov=ov, ov2=ov2,
                    service=np.concatenate(service) if service else np.zeros(0, int))
