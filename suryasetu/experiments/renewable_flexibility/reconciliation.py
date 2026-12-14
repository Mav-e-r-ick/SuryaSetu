"""
Experiment accounting checks. Each returns value, tolerance and ok; nothing is adjusted to pass.
"""
from __future__ import annotations


def chk(name, value, tol, ok, detail=""):
    return dict(check=name, value=value, tolerance=tol, ok=bool(ok), detail=detail)


def run(case):
    out = []
    if "procurement" not in case:
        return out
    p, e = case["procurement"], case["energy"]
    out.append(chk("procurement identity: delta = -S x spread + extra-energy term", p["identity_residual"], 1e-6,
                   abs(p["identity_residual"]) <= 1e-6))
    out.append(chk("energy balance per 15-min block", case["block_balance_max_abs_kw"], 1e-5,
                   case["block_balance_max_abs_kw"] <= 1e-5))
    rest = sum(v["restoration_required_kwh"] for v in case["terminal"].values())
    out.append(chk("terminal inventories restored (no store left emptier)", rest, 1e-6, rest <= 1e-6))
    evs = case["terminal"].get("ev", {}).get("ev_energy_shortfall_kwh", 0.0)
    out.append(chk("EV departure energy delivered", evs, 1e-6, evs <= 1e-6))
    saved = case["energy_saved"]
    out.append(chk("no energy saving claimed unless net import falls", e["label"], None,
                   (not saved) or e["net_change_kwh"] < -0.5))
    return out


def ledger_check(ledg):
    return chk("DISCOM + customers = - procurement change (transfers cancel)", ledg["reconciliation_residual"], 1e-6,
               abs(ledg["reconciliation_residual"]) <= 1e-6)
