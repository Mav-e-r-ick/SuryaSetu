"""
Separate, independently testable dispatch LP (scipy HiGHS). It does not call or change Engine 2's planner.

Per enrolled device (parameters from the existing Engine 2 model):
  AC (svc)   p_t in [0, p_max*avail_t]; stored cooling u_t in [0, cap] decays by `loss` per block; comfort debt w_t in
             [0, borrow] does not decay:  u_t - w_t = (1-loss) u_{t-1} - w_{t-1} + (p_t - b_t) dt;  u_95 - w_95 >= 0
  pump       s_t = (1-loss) s_{t-1} + (p_t - b_t) dt;  0 <= s_t <= cap  (can only run ahead);  s_95 >= 0
  EV         p_t in [0, p_max*avail_t];  sum p_t dt = baseline delivered energy (daily-periodic session; all
             energy inside the availability window, i.e. before the 07:30 departure)
Battery (optional)  soc_t = soc_{t-1} + eta_c ch_t dt - dis_t dt / eta_d;  soc in [lo, hi];  soc_95 >= soc_0
Network      import_t = fixed_t + sum p_t + ch_t - dis_t <= rating_kw
TERMINAL INVENTORY: every store ends the day at or above its start (= baseline) state, so no scenario can look
cheaper by leaving EVs, tanks or rooms "emptier"; any extra energy for restoration and losses is inside import.

Objectives: "cost" (procurement), "evening_peak", "day_peak" (price-blind), "cost_with_peak_cap", "min_evening_energy".
The price passed to "cost" must be a market price (wholesale), never a retail tariff.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import sparse
from scipy.optimize import linprog

from . import BLOCKS, DT_H

EPS = 1e-4


class OptimiserError(RuntimeError):
    pass


@dataclass
class Battery:
    energy_kwh: float
    power_kw: float
    eta_c: float = 0.95
    eta_d: float = 0.95
    soc_lo: float = 0.10
    soc_hi: float = 0.90
    soc0: float = 0.50
    wear_rs_per_kwh: float = 0.0        # throughput wear cost per kWh discharged (real resource)


class LP:
    def __init__(self):
        self.n = 0
        self.lb, self.ub = [], []
        self.eq, self.beq, self.ineq, self.bineq = [], [], [], []
        self.c = None

    def var(self, k, lb=0.0, ub=np.inf):
        idx = np.arange(self.n, self.n + k)
        self.n += k
        self.lb += list(np.broadcast_to(lb, k).astype(float))
        self.ub += list(np.broadcast_to(ub, k).astype(float))
        return idx

    def add_eq(self, cols, vals, rhs):
        self.eq.append((cols, vals))
        self.beq.append(rhs)

    def add_le(self, cols, vals, rhs):
        self.ineq.append((cols, vals))
        self.bineq.append(rhs)

    @staticmethod
    def _mat(rows, n):
        r, c, v = [], [], []
        for i, (cols, vals) in enumerate(rows):
            r += [i] * len(cols)
            c += list(cols)
            v += list(vals)
        return sparse.csr_matrix((v, (r, c)), shape=(len(rows), n))

    def solve(self, c):
        res = linprog(np.asarray(c, float), A_ub=self._mat(self.ineq, self.n) if self.ineq else None,
                      b_ub=np.asarray(self.bineq) if self.ineq else None,
                      A_eq=self._mat(self.eq, self.n) if self.eq else None,
                      b_eq=np.asarray(self.beq) if self.eq else None,
                      bounds=list(zip(self.lb, self.ub)), method="highs")
        if res.status != 0:
            raise OptimiserError(res.message)
        return res.x


def build(fixed_kw, devices, rating_kw, battery: Battery | None = None, enrolled=None):
    """Assemble the LP; returns (lp, handles). `enrolled`: set of device indices that may be re-scheduled (others
    stay at their baseline and are folded into the fixed load)."""
    lp = LP()
    T = BLOCKS
    fixed = np.asarray(fixed_kw, float).copy()
    enrolled = set(range(len(devices))) if enrolled is None else set(enrolled)
    imp_terms = [[] for _ in range(T)]          # (col, coef) per block
    H = dict(dev=[], fixed=fixed)
    for i, d in enumerate(devices):
        b = np.asarray(d["base_kw"], float)
        if i not in enrolled:
            fixed += b
            continue
        pr = d["params"]
        av = np.asarray(pr.get("avail", np.ones(T)), float)
        if d["kind"] == "ac":
            av = np.maximum(av, (b > 0).astype(float))
            p = lp.var(T, 0.0, d["p_max"] * av)
            u = lp.var(T, 0.0, pr["cap"])
            w = lp.var(T, 0.0, pr.get("borrow", 0.0))
            keep = 1 - pr["loss"]
            for t in range(T):
                cols, vals = [u[t], w[t], p[t]], [1.0, -1.0, -DT_H]
                if t > 0:
                    cols += [u[t - 1], w[t - 1]]
                    vals += [-keep, 1.0]
                lp.add_eq(cols, vals, -b[t] * DT_H)
            lp.add_le([u[-1], w[-1]], [-1.0, 1.0], 0.0)             # terminal: u - w >= 0
            H["dev"].append(dict(i=i, kind="ac", p=p, s=(u, w), base=b, keep=keep))
        elif d["kind"] in ("pump", "geyser"):
            p = lp.var(T, 0.0, d["p_max"] * np.maximum(av, (b > 0).astype(float)))
            s = lp.var(T, 0.0, pr.get("cap", 0.0))
            keep = 1 - pr.get("loss", 0.0)
            for t in range(T):
                cols, vals = [s[t], p[t]], [1.0, -DT_H]
                if t > 0:
                    cols += [s[t - 1]]
                    vals += [-keep]
                lp.add_eq(cols, vals, -b[t] * DT_H)
            H["dev"].append(dict(i=i, kind=d["kind"], p=p, s=s, base=b, keep=keep))
        elif d["kind"] == "ev":
            av = np.maximum(av, (b > 0).astype(float))
            p = lp.var(T, 0.0, d["p_max"] * av)
            lp.add_eq(list(p), [DT_H] * T, float(b.sum() * DT_H))
            H["dev"].append(dict(i=i, kind="ev", p=p, base=b))
        else:
            fixed += b
            continue
        for t in range(T):
            imp_terms[t].append((p[t], 1.0))
    if battery is not None:
        ch = lp.var(T, 0.0, battery.power_kw)
        dis = lp.var(T, 0.0, battery.power_kw)
        soc = lp.var(T, battery.soc_lo * battery.energy_kwh, battery.soc_hi * battery.energy_kwh)
        s0 = battery.soc0 * battery.energy_kwh
        for t in range(T):
            cols, vals = [soc[t], ch[t], dis[t]], [1.0, -battery.eta_c * DT_H, DT_H / battery.eta_d]
            rhs = s0 if t == 0 else 0.0
            if t > 0:
                cols.append(soc[t - 1])
                vals.append(-1.0)
            lp.add_eq(cols, vals, rhs)
            imp_terms[t] += [(ch[t], 1.0), (dis[t], -1.0)]
        lp.add_le([soc[-1]], [-1.0], -s0)
        H["bat"] = dict(ch=ch, dis=dis, soc=soc, cfg=battery)
    imp = lp.var(T, -np.inf, rating_kw)
    for t in range(T):
        cols = [imp[t]] + [c for c, _ in imp_terms[t]]
        vals = [1.0] + [-v for _, v in imp_terms[t]]
        lp.add_eq(cols, vals, float(fixed[t]))
    H["imp"] = imp
    H["fixed"] = fixed
    return lp, H


def solve(fixed_kw, devices, rating_kw, objective, price=None, window=None, peak_cap=None, battery=None,
          enrolled=None):
    lp, H = build(fixed_kw, devices, rating_kw, battery, enrolled)
    T = BLOCKS
    imp = H["imp"]
    if objective in ("evening_peak", "day_peak", "cost_with_peak_cap") or peak_cap is not None:
        z = lp.var(1, -np.inf, np.inf)[0]
        win = np.ones(T, bool) if objective == "day_peak" else np.asarray(window, bool)
        for t in np.where(win)[0]:
            lp.add_le([imp[t], z], [1.0, -1.0], 0.0)
        if peak_cap is not None:
            lp.add_le([z], [1.0], float(peak_cap))
    c = np.zeros(lp.n)
    if objective in ("cost", "cost_with_peak_cap"):
        if price is None or getattr(price, "kind", "MARKET_PRICE") == "RETAIL_TARIFF":
            raise OptimiserError("the procurement objective needs a wholesale market price, not a retail tariff")
        pv = np.asarray(getattr(price, "price", price), float)
        c[imp] = pv * DT_H
        if "bat" in H:
            c[H["bat"]["dis"]] += H["bat"]["cfg"].wear_rs_per_kwh * DT_H
    elif objective in ("evening_peak", "day_peak"):
        c[z] = 1.0
        c[imp] = EPS * DT_H                         # tie-break: least energy (no gratuitous losses)
    elif objective == "min_evening_energy":
        win = np.asarray(window, bool)
        c[imp[win]] = DT_H
        c[imp] += EPS * DT_H
    else:
        raise OptimiserError(objective)
    x = lp.solve(c)
    return extract(x, H)


def extract(x, H):
    imp = x[H["imp"]]
    out = dict(import_kw=imp, devices={})
    for d in H["dev"]:
        p = x[d["p"]]
        r = dict(kind=d["kind"], p_kw=p, base_kw=d["base"])
        if d["kind"] == "ac":
            u, w = x[d["s"][0]], x[d["s"][1]]
            r.update(end_state=float(u[-1] - w[-1]), max_debt=float(w.max()), max_store=float(u.max()))
        elif d["kind"] in ("pump", "geyser"):
            r.update(end_state=float(x[d["s"]][-1]))
        out["devices"][d["i"]] = r
    if "bat" in H:
        b = H["bat"]
        out["battery"] = dict(ch=x[b["ch"]], dis=x[b["dis"]], soc=x[b["soc"]],
                              s0=b["cfg"].soc0 * b["cfg"].energy_kwh)
    return out


def baseline(fixed_kw, devices):
    return np.asarray(fixed_kw, float) + sum(np.asarray(d["base_kw"], float) for d in devices)
