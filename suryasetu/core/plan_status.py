"""
Plan status for every SuryaSetu plan: FEASIBLE or NO FEASIBLE PLAN, a hard-constraint checklist with evidence, and
energy accounting that keeps shifted, removed, added and avoided energy apart.

Generalised from the Stage 13 neighbourhood plan (suryasetu/experiments/stage13/plan.py, which now uses the constants
and the check builder here). A plan is FEASIBLE only if every hard check passes. Otherwise the schedule is a
DIAGNOSTIC: it is reported with its causes and is never published as an approved operating schedule. Infeasibility is
reported, never silently relaxed: no constraint is loosened to make a plan pass.
"""
from __future__ import annotations

import numpy as np

FEASIBLE = "FEASIBLE"
INFEASIBLE = "NO FEASIBLE PLAN"
DIAGNOSTIC_LABEL = "DIAGNOSTIC — NOT AN APPROVED OPERATING SCHEDULE"
TOL_KW = 1e-3          # numerical tolerance on power checks (kW)
TOL_KWH = 1e-3         # on energy checks (kWh)
TOL_C = 1e-3           # on temperature checks (deg C)


def check(name: str, passed: bool, evidence: str, hard: bool = True) -> dict:
    """One checklist row. Soft rows (hard=False) are reported as warnings and do not decide feasibility."""
    row = dict(check=name, passed=bool(passed), evidence=evidence)
    if not hard:
        row["hard"] = False
    return row


def status_block(checks: list[dict], **fields) -> dict:
    hard = [c for c in checks if c.get("hard", True)]
    ok = all(c["passed"] for c in hard)
    return dict(status=FEASIBLE if ok else INFEASIBLE, approved_operating_schedule=ok, checks=checks,
                failed=[c["check"] for c in hard if not c["passed"]],
                warnings=[c["check"] for c in checks if not c.get("hard", True) and not c["passed"]], **fields)


def diagnostic(**fields) -> dict:
    return dict(label=DIAGNOSTIC_LABEL, **fields)


def _e(x, dt):
    return float(np.asarray(x, float).sum() * dt)


def energy_accounting(usual_kw, plan_kw, dt: float = 0.25, avoided_kwh: float = 0.0) -> dict:
    """Energy moved in time is shifted, never saved. Avoided energy (curtailment net of its recovery) is reported on
    its own; only avoided energy may carry a saving claim in kWh or CO2."""
    u, p = np.asarray(usual_kw, float), np.asarray(plan_kw, float)
    d = p - u
    added, removed = _e(np.clip(d, 0, None), dt), _e(np.clip(-d, 0, None), dt)
    net = _e(d, dt)
    return dict(shifted_kwh=min(added, removed), removed_kwh=removed, added_kwh=added, net_change_kwh=net,
                avoided_kwh=float(avoided_kwh),
                label=("ENERGY-NEUTRAL SHIFT (within 1 kWh)" if abs(net) <= 1.0 else
                       "SHIFT WITH ADDED ENERGY" if net > 0 else "SHIFT WITH REDUCED ENERGY"),
                definitions=dict(shifted="energy moved in time: min(total decrease, total increase) over the day; not a saving",
                                 removed="energy taken out of some intervals", added="energy put into other intervals",
                                 net="plan minus usual energy over the day",
                                 avoided="energy not consumed at all (curtailment net of recovery); the only kWh a saving claim may use"))


# ------------------------------------------------------------------ site plans (suryasetu/product/planner.py)
def site_plan_checks(res: dict, assets: list[dict], info: dict) -> list[dict]:
    """Hard-constraint checklist of a site plan, verified on the returned schedule (not taken from the solver).
    info: solved (bool), solver_net (kW per slot, import - export (+ diesel) from the solver), guard (dict or None),
    caps (dict or None), fixed_until (int), fixed_error_kw (float), legacy_limit (dict or None)."""
    by_id = {a["asset_id"]: a for a in assets}
    k = int(info.get("fixed_until", 0) or 0)             # re-plan: states before k are facts, checked from k on
    rows = [r for r in res["assets"] if r["planned"]]
    C = []
    C.append(check("1 solver returned a solution for the whole programme", info.get("solved", False),
                   info.get("solver", "")))
    plan_net = np.asarray(res["site"]["plan_kw"], float)
    sn = info.get("solver_net")
    err = float(np.abs(np.asarray(sn, float) - plan_net).max()) if sn is not None and len(rows) else 0.0
    C.append(check("2 site power balance holds in every interval (solver import − export = plan net load)",
                   err <= 1e-2, f"largest difference {err:.2e} kW over 96 intervals"))
    over = []
    for r in rows:
        a, p = by_id[r["asset_id"]], np.asarray(r["plan_kw"], float)
        pr = a["params"]
        if a["type"] in ("home_battery", "commercial_bess"):
            lo, hi = -pr["max_discharge_kw"], pr["max_charge_kw"]
        elif a["type"] == "ev_fleet":
            lo, hi = 0.0, min(pr["group_limit_kw"], pr["charger_kw"] * pr["chargers"])
        elif a["type"] in ("ev_ac_charger", "ev_smart_charger"):
            lo, hi = 0.0, pr["max_kw"]
        else:
            lo, hi = 0.0, max(a["rated_kw"], float(np.max(r["usual_kw"])))
        if p.min() < lo - TOL_KW or p.max() > hi + TOL_KW:
            over.append(f"{r['name']} ({p.min():.2f}..{p.max():.2f} kW, limit {lo:.2f}..{hi:.2f})")
    C.append(check("3 every planned asset within its power rating in every interval", not over,
                   f"{len(rows)} planned assets checked" + (f"; outside: {', '.join(over)}" if over else "")))
    ev_bad, n_ev = [], 0
    for r in rows:
        a = by_id[r["asset_id"]]
        pr = a["params"]
        if a["type"] in ("ev_ac_charger", "ev_smart_charger"):
            n_ev += 1
            need = max(0.0, (pr["target_pct"] - pr["soc_pct"]) / 100 * pr["battery_kwh"] / pr["eff"])
            if r["energy_kwh"] < need - TOL_KWH:
                ev_bad.append(f"{r['name']} {r['energy_kwh']:.2f} < {need:.2f} kWh")
        if a["type"] == "ev_fleet":
            for i, se in enumerate(r["extra"].get("sessions", [])):
                n_ev += 1
                if se["delivered_kwh"] < se["kwh"] - 1e-2:
                    ev_bad.append(f"{r['name']} session {i + 1} {se['delivered_kwh']:.2f} < {se['kwh']:.2f} kWh")
    C.append(check("4 EV and fleet energy delivered by departure", not ev_bad,
                   f"{n_ev} EV sessions checked" + (f"; short: {'; '.join(ev_bad)}" if ev_bad else "")))
    tank_bad, n_t = [], 0
    for r in rows:
        x = r["extra"]
        if "tank_l" in x:
            n_t += 1
            t = np.asarray(x["tank_l"], float)[k + 1 if k else 0:]
            if t.min() < x["min_level_l"] - 1e-2 or t.max() > x["tank_capacity_l"] + 1e-2:
                tank_bad.append(r["name"])
    C.append(check("5 water tanks stay between their minimum level and capacity", not tank_bad,
                   f"{n_t} tanks checked" + (f"; outside: {', '.join(tank_bad)}" if tank_bad else "")))
    th_bad, n_th = [], 0
    for r in rows:
        x = r["extra"]
        if "temp_c" in x and "occupied" in x:
            n_th += 1
            T = np.asarray(x["temp_c"], float)[1:][k:]
            occ = np.asarray(x["occupied"], bool)[k:]
            Tu = np.asarray(x.get("usual_temp_c", x["temp_c"]), float)[1:][k:]
            lo = np.minimum(x["band"][0], Tu) - TOL_C
            hi = np.maximum(x.get("top_c", x["band"][1]), Tu) + TOL_C
            if (occ & ((T < lo) | (T > hi))).any():
                th_bad.append(r["name"])
    C.append(check("6 temperatures inside the comfort or product band while occupied (or no worse than usual)",
                   not th_bad, f"{n_th} thermal assets checked" + (f"; outside: {', '.join(th_bad)}" if th_bad else "")))
    b_bad, n_b = [], 0
    for r in rows:
        x = r["extra"]
        if "soc_kwh" in x:
            n_b += 1
            s = np.asarray(x["soc_kwh"], float)
            lo = min(x["reserve_kwh"], s[0])
            if s.min() < lo - 1e-2 or s.max() > x["capacity_kwh"] + 1e-2 or s[-1] < s[0] - 1e-2:
                b_bad.append(r["name"])
    C.append(check("7 battery state of charge within reserve and capacity, ending no lower than it starts", not b_bad,
                   f"{n_b} batteries checked" + (f"; outside: {', '.join(b_bad)}" if b_bad else "")))
    g = info.get("guard")
    if g:
        C.append(check("8 demand guard: P90 demand − P10 solar at or below the planned demand level in the billing window",
                       g["p90_window_md"] <= g["level"] + 1e-3,
                       f"P90 window demand {g['p90_window_md']:.1f} {g['unit']} vs planned level {g['level']:.1f} {g['unit']}"))
    else:
        C.append(check("8 demand guard", True, "not applicable: customer-entered tariff (peak proxy only)", hard=False))
    caps = info.get("caps")
    if caps:
        bad = [f"{k} {v['p90_md']:.1f} > {v['cap']:.1f} {v['unit']}" for k, v in caps.items() if v["p90_md"] > v["cap"] + 1e-3]
        C.append(check("9 contract demand and demand target respected at P90 in future intervals", not bad,
                       "; ".join(f"{k}: P90 {v['p90_md']:.1f} / cap {v['cap']:.1f} {v['unit']}" for k, v in caps.items()) or "no caps"))
    elif info.get("legacy_limit"):
        L = info["legacy_limit"]
        C.append(check("9 stressed import within the site limit", L["slots_over_contract"] == 0,
                       f"stressed plan import above the contract limit in {L['slots_over_contract']} intervals"
                       f"{' (the unmanaged stressed import is already above it there)' if L['slots_over_contract'] else ''}"))
    else:
        C.append(check("9 contract demand cap", True, "no contract demand cap on this plan", hard=False))
    if k:
        fe = info.get("fixed_error_kw", 0.0)
        C.append(check("10 intervals already executed are unchanged (re-plan)", fe <= 1e-2,
                       f"{k} past intervals; largest change {fe:.2e} kW"))
    acct = res.get("energy_accounting") or {}
    if acct:
        ok = abs(acct["added_kwh"] - acct["removed_kwh"] - acct["net_change_kwh"]) <= 1e-6
        C.append(check("11 energy accounting reconciles (added − removed = net change; shifted is not saved)", ok,
                       f"added {acct['added_kwh']:.2f}, removed {acct['removed_kwh']:.2f}, net {acct['net_change_kwh']:.2f}, "
                       f"avoided {acct['avoided_kwh']:.2f} kWh"))
    return C
