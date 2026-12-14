"""
Terminal-inventory and energy accounting for one dispatch versus the unmanaged baseline.

Every store starts the day at its baseline state (0 = the household's own schedule). The LP forces each store to
end at or above that state; this module records start, end, baseline end, restoration requirement (0 when met by
the constraint; otherwise the shortfall, priced as extra energy), efficiency and the extra grid energy by class.
Decomposition (Stage 11D convention): D, I, S = min(D, I), N = I - D; N = sum of class energy changes (+ battery
losses); an energy saving needs N < 0 after restoration.
"""
from __future__ import annotations

import numpy as np

from . import DT_H

TOL = 0.5


class InventoryError(ValueError):
    pass


def decompose(scn, base):
    d = np.asarray(scn, float) - np.asarray(base, float)
    D, I = float(np.clip(-d, 0, None).sum() * DT_H), float(np.clip(d, 0, None).sum() * DT_H)
    S, N = min(D, I), I - D
    label = ("TIMING SHIFT WITH LOSSES" if N > TOL else "NET ENERGY REDUCTION" if N < -TOL else
             "TIMING SHIFT (ENERGY NEUTRAL)" if S > TOL else "NO MATERIAL CHANGE")
    return dict(decrease_kwh=D, increase_kwh=I, shifted_kwh=S, net_change_kwh=N, label=label)


def terminal(res, devices):
    """Per class: start / end / baseline end / restoration requirement / extra energy."""
    cls = {}
    for i, r in res["devices"].items():
        k = r["kind"]
        c = cls.setdefault(k, dict(n=0, start_state_kwh=0.0, end_state_kwh=0.0, baseline_end_kwh=0.0,
                                   restoration_required_kwh=0.0, extra_energy_kwh=0.0, efficiency=None))
        c["n"] += 1
        end = r.get("end_state", 0.0)
        c["end_state_kwh"] += end
        c["restoration_required_kwh"] += max(0.0, -end)
        c["extra_energy_kwh"] += float((r["p_kw"] - r["base_kw"]).sum() * DT_H)
        if k == "ev":
            delivered, need = float(r["p_kw"].sum() * DT_H), float(r["base_kw"].sum() * DT_H)
            c.setdefault("ev_energy_shortfall_kwh", 0.0)
            c["ev_energy_shortfall_kwh"] += max(0.0, need - delivered)
    for k, c in cls.items():
        c["efficiency"] = {"ac": "stored cooling decays ~5.4 %/15 min", "pump": "0.1 %/15 min",
                           "geyser": "0.1 %/15 min", "ev": "delivered energy equal by departure"}.get(k)
    if "battery" in res:
        b = res["battery"]
        ch, dis = float(b["ch"].sum() * DT_H), float(b["dis"].sum() * DT_H)
        cls["battery"] = dict(n=1, start_state_kwh=b["s0"], end_state_kwh=float(b["soc"][-1]),
                              baseline_end_kwh=b["s0"], restoration_required_kwh=max(0.0, b["s0"] - b["soc"][-1]),
                              extra_energy_kwh=ch - dis, charge_kwh=ch, discharge_kwh=dis,
                              losses_kwh=ch - dis - (float(b["soc"][-1]) - b["s0"]), efficiency="eta_c x eta_d")
    return cls


def check(res, base, devices, tol=1e-6):
    """Energy balance per block and terminal states; raises on any violation (no silent pass)."""
    d = np.asarray(res["import_kw"], float) - np.asarray(base, float)
    parts = sum((r["p_kw"] - r["base_kw"]) for r in res["devices"].values()) if res["devices"] else 0
    if "battery" in res:
        parts = parts + res["battery"]["ch"] - res["battery"]["dis"]
    err = float(np.abs(d - parts).max())
    if err > 1e-5:
        raise InventoryError(f"block energy balance error {err}")
    t = terminal(res, devices)
    bad = {k: v["restoration_required_kwh"] for k, v in t.items() if v["restoration_required_kwh"] > tol}
    short = {k: v.get("ev_energy_shortfall_kwh", 0) for k, v in t.items() if v.get("ev_energy_shortfall_kwh", 0) > tol}
    if bad or short:
        raise InventoryError(f"terminal inventory not restored: {bad} {short}")
    return dict(block_balance_max_abs_kw=err, terminal=t)


def saved_energy_claim(dec, restoration_kwh=0.0):
    """An energy saving exists only if net import falls after adding any unmet restoration energy."""
    return (dec["net_change_kwh"] + restoration_kwh) < -TOL
