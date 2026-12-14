"""
Feasibility-first operating mode (Stage 13).

A NEW optimisation mode, implemented as a subclass of the reviewed Stage 11E joint LP (stage11e.cityopt.CityProblem).
The canonical class and its solve() are not modified; historical runs and Stage 11B-11E results are unaffected.

Lexicographic order (each stage is locked before the next):
  1  network:     minimise total overload above every rated asset limit (kWh). If the minimum is above tolerance
                  the result is NO FEASIBLE PLAN and the schedule is a DIAGNOSTIC only.
  2  service:     hard constraints of the device / store models (essential and protected loads fixed, AC comfort
                  store, pump water store, EV same-energy-in-window, facility inventories, BESS power and SoC).
  3  energy:      minimise total site energy (unnecessary consumption and storage / device losses), then allow at
                  most `energy_allowance_kwh` above that minimum.
  4  cost:       minimise procurement cost at the selected price (plus BESS wear), energy tie-break.
"""
from __future__ import annotations

import time

import numpy as np

from suryasetu.experiments.stage11e import cityopt as CX
from suryasetu.feeder_opt import _solve

TOL_KW = 1e-3          # same tolerance as stage11e.network.check_limits
TOL_KWH = 1e-3


class FeasibleProblem(CX.CityProblem):
    """CityProblem with the Stage 13 feasibility-first, energy-before-cost objective.

    A household device with a customer-chosen window (params["user_window"], set by engine.apply_decisions) may run
    above its normal schedule only inside that window: p[t] <= base[t] outside it (extra rows; the device model is
    otherwise the reviewed Stage 11E one)."""

    def __init__(self, inp, players, **kw):
        super().__init__(inp, players, **kw)
        win = {(t, d["home"], d["kind"]): d["params"]["user_window"] for t, r in inp.res.items() for d in r.devices
               if d.get("available") and d["params"].get("user_window")}
        self.window_rows = 0
        for cp in self.comps:
            w = win.get((cp["player"], cp.get("home"), cp["kind"]))
            if w is None:
                continue
            out = np.r_[0:w[0], w[1]:CX.BLOCKS]
            if out.size:
                self.lp.le([cp["h"]["p"][out]], [1.0], np.asarray(cp["base"], float)[out])
                self.window_rows += out.size

    def solve_feasible(self, price, energy_allowance_kwh=0.0):
        t0 = time.time()
        lp = self.lp
        pv = CX._market(price)
        info = dict(objective="feasibility_first", players=sorted(self.players), solves=0)
        vi = self._viol_idx()
        if vi.size:
            c1 = np.zeros(lp.n)
            c1[vi] = CX.DT_H
            r = _solve(lp, c1)
            info["solves"] += 1
            if r.status != 0:
                raise CX.OptError(f"network stage failed: {r.message}")
            vstar = float(r.fun)
            self._fix(c1, vstar)
        else:
            vstar = 0.0
        info["min_violation_kwh"] = vstar
        en = self._energy_vec()
        c2 = np.r_[en, np.zeros(lp.n - en.size)]
        r = _solve(lp, c2)
        info["solves"] += 1
        if r.status != 0:
            raise CX.OptError(f"energy stage failed: {r.message}")
        emin = float(r.fun)
        info["min_energy_kwh"] = emin
        info["energy_allowance_kwh"] = float(energy_allowance_kwh)
        self._fix(c2, emin + float(energy_allowance_kwh), rel=1e-9, ab=1e-6)
        c3 = self._cost_vec(pv) + CX.EPS * en
        r = _solve(lp, np.r_[c3, np.zeros(lp.n - c3.size)])
        info["solves"] += 1
        if r.status != 0:
            raise CX.OptError(f"cost stage failed: {r.message}")
        info["solve_s"] = time.time() - t0
        info["n_vars"], info["n_rows"] = int(lp.n), int(lp.neq + lp.nub)
        return self.extract(r.x), info
