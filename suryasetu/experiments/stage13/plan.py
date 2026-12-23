"""
Stage 13 plan status (built with suryasetu/core/plan_status.py): FEASIBLE or NO FEASIBLE PLAN, a ten-item hard-constraint checklist and energy accounting
that keeps shifted, removed, added, additional and lost energy apart.

A plan is FEASIBLE only if every check passes. Otherwise the schedule is a DIAGNOSTIC: it is reported with the
assets causing infeasibility and the remaining overload, and is never published as an approved operating schedule.
Normal-operation feasibility is separate from emergency restoration feasibility (Grid Reliability page).
"""
from __future__ import annotations

import numpy as np

from suryasetu.experiments.stage11e import DT_H
from suryasetu.experiments.stage11e import accounting as AC
from suryasetu.experiments.stage11e import network as NW
from suryasetu.core import plan_status as PS

from .feasible import TOL_KW

EVE = (72, 92)
DAY = (36, 68)
HOUSEHOLD = ("ac", "pump", "ev")


def _e(x):
    return float(np.asarray(x, float).sum() * DT_H)


def network_check(net, flows, lims):
    rows, worst = {}, 0.0
    for a, L in lims.items():
        ex = np.abs(np.asarray(flows[a], float)) - L
        w = float(ex.max())
        worst = max(worst, w)
        bad = np.flatnonzero(ex > TOL_KW)
        if bad.size:
            rows[a] = dict(limit_kw=float(L), worst_excess_kw=w, overload_kwh=float(np.clip(ex, 0, None).sum() * DT_H),
                           intervals=[f"{t // 4:02d}:{(t % 4) * 15:02d}" for t in bad], n_intervals=int(bad.size))
    return dict(assets_checked=len(lims), intervals_checked=96, overloaded=rows,
                total_overload_kwh=float(sum(r["overload_kwh"] for r in rows.values())),
                max_excess_kw=worst, passed=not rows)


def _device_bound(c):
    """Most a household device may exceed its unmanaged daily energy without running twice: a full store plus
    the store's own standing losses over the day (AC thermal store, pump water store). EV: exactly zero."""
    if c["kind"] == "ev":
        return 1e-3
    pr = c.get("params") or {}
    cap = pr.get("cap", 1.0 if c["kind"] == "pump" else 0.66)
    loss = pr.get("loss", 0.06)
    return cap * (1 + loss * 96) + 1e-3


def plan_block(ctx, inp, res, base, info, out, cfg):
    # ctx is the run's context: engine.run has already applied any network-limit scaling to ctx.lims
    checks = AC.verify(res, inp, ctx.lims)
    by = lambda s: [c for c in checks if s in c["check"]]
    allok = lambda rows: all(c["ok"] for c in rows)
    params = {(t, d["home"], d["kind"]): d["params"] for t, r in inp.res.items() for d in r.devices}
    comps = res["comps"]
    hh = [c for c in comps if c["kind"] in HOUSEHOLD]
    # 1 essential / non-scheduled load unchanged in every load entity
    fixed_res = {k: np.asarray(v, float) - sum((c["p"] for c in comps if c["leaf"] == k), 0)
                 for k, v in res["leaf"].items()}
    fixed_base = {k: np.asarray(v, float) - sum((c["base"] for c in comps if c["leaf"] == k), 0)
                  for k, v in base["leaf"].items()}
    fixed_err = max(float(np.abs(fixed_res[k] - fixed_base[k]).max()) for k in fixed_res)
    # 3 / 9 household device energy and duplicate operation
    dev_rows, dup = [], []
    for c in hh:
        pr = params.get((c["player"], c.get("home"), c["kind"]), {})
        de = _e(c["p"]) - _e(c["base"])
        bound = _device_bound(dict(c, params=pr))
        dev_rows.append(de)
        if de > bound:
            dup.append(dict(device=f"{c['player']}:{c['name']}", extra_kwh=de, bound_kwh=bound))
    short = [c for c in hh if c["kind"] in ("pump", "ev") and _e(c["p"]) < _e(c["base"]) - 1e-3]
    comfort = [c.get("comfort_debt_kwh_max", 0.0) for c in hh if c["kind"] == "ac"]
    net = network_check(inp.net, res["flows"], ctx.lims)
    rec = out["reconciliation"]
    site_b, site_x = np.asarray(base["flows"]["SS-1"]), np.asarray(res["flows"]["SS-1"])
    leaf_sum_err = float(np.abs(site_x - NW.aggregate(inp.net, res["leaf"])["SS-1"]).max())
    C = [
        ("1 essential and non-scheduled loads served unchanged",
         fixed_err <= 1e-6 and allok(by("protected load served")) and allok(by("no protected")),
         f"max change in any non-scheduled load {fixed_err:.1e} kW; protected-load checks {len(by('protected load served'))} passed"),
        ("2 household and facility services preserved (stores end no lower than they start / unmanaged)",
         allok(by("terminal")) and allok(by("inventory and service bounds")),
         f"{len(by('terminal')) + len(by('inventory and service bounds'))} store and service checks"),
        ("3 operating-duration / energy requirements met (pumps, EVs)", not short,
         f"{len(short)} household pumps or EVs below their unmanaged daily energy"),
        ("4 customer comfort constraints respected (AC within its 1 K borrow band)",
         all(x <= 0.22 + 1e-6 for x in comfort),
         f"max AC comfort debt {max(comfort or [0]):.3f} kWh-thermal (band 0.22)"),
        ("5 industrial production, inventory and process constraints", allok(by("inventory")) and allok(by("power within limits")),
         f"{len(by('inventory'))} inventory checks"),
        ("6 EV departure energy met", allok(by("EV energy")) and allok(by("plugged-in session")),
         f"{len(by('EV energy'))} household EVs, {len(by('plugged-in session'))} depot sessions"),
        ("7 BESS power and state-of-charge limits", allok(by("SoC")) and allok(by("within rating")),
         f"{len(by('SoC'))} BESS SoC checks"),
        ("8 every rated asset within its limit in every interval", net["passed"],
         f"{net['assets_checked']} assets x 96 intervals; max excess {net['max_excess_kw']:.4f} kW (tolerance {TOL_KW} kW)"),
        ("9 no duplicate equipment operation", not dup,
         f"{len(dup)} household devices above their store-loss bound; largest device increase "
         f"{max(dev_rows or [0]):.2f} kWh"),
        ("10 energy accounting reconciles", rec["all_passed"] and leaf_sum_err < 1e-6,
         f"{len(rec['identities'])} identities; network aggregation error {leaf_sum_err:.1e} kW")]
    checks_out = [PS.check(k, ok, ev) for k, ok, ev in C]
    mv = info.get("min_violation_kwh")
    feasible = all(c["passed"] for c in checks_out) and (mv is None or mv <= 1e-3)
    acct = accounting(res, base, out)
    block = dict(
        mode=cfg.get("mode", "standard"), status=PS.FEASIBLE if feasible else PS.INFEASIBLE,
        approved_operating_schedule=feasible,
        checks=checks_out, network=net, energy_accounting=acct,
        min_violation_kwh=info.get("min_violation_kwh"), min_energy_stage_kwh=info.get("min_energy_kwh"),
        energy_allowance_kwh=info.get("energy_allowance_kwh"),
        network_limits=("ASSUMED UPGRADE SCENARIO: " + str(cfg["network"])) if cfg.get("network") else "rated limits",
        duplicate_operation=dup[:10], customer_decisions=out["segments"].get("residential", {}).get(
            "participation", {}).get("customer_decisions"),
        restoration_note="Normal-operation feasibility only. Emergency restoration (TIE-12 hospital transfer) is "
                         "assessed separately on Grid Reliability & Operations.")
    if not feasible:
        block["diagnostic"] = diagnostic(inp, net, comps)
    return block


def diagnostic(inp, net, comps):
    netw = inp.net
    rows = []
    for a, r in net["overloaded"].items():
        desc = set(netw.descendants(a)) | {a}
        down = [c for c in comps if c["leaf"] in desc]
        kinds = {}
        for c in down:
            kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
        bess_below = any(c["kind"] == "battery" for c in down)
        rows.append(dict(asset=a, **r, scheduled_resources_downstream=kinds,
                         bess_downstream=bess_below,
                         bess_note=None if bess_below else
                         "BESS-1 is not downstream of this asset (it connects at PF-1 through BESS-1-TX), so it cannot "
                         "reduce this asset's loading"))
    return PS.diagnostic(assets=rows,
                remaining_overload_kwh=net["total_overload_kwh"],
                options=["more confirmed flexible resources downstream of the overloaded asset (see the feasibility "
                         "diagnostic for the participation needed)",
                         "an assumed network upgrade scenario on the overloaded asset (labelled as an upgrade, not as "
                         "the existing network)",
                         "storage connected downstream of the overloaded asset (not in the model)"])


def accounting(res, base, out):
    comps = res["comps"]
    add = rem = 0.0
    per_kind = {}
    for c in comps:
        d = np.asarray(c["p"], float) - np.asarray(c["base"], float)
        if c["kind"] == "battery" and c.get("charge") is not None:
            d = np.asarray(c["charge"]) - np.asarray(c["discharge"]) - np.asarray(c["base"], float)
        k = per_kind.setdefault(c["kind"], dict(added_kwh=0.0, removed_kwh=0.0, net_kwh=0.0, n=0))
        k["added_kwh"] += _e(np.clip(d, 0, None))
        k["removed_kwh"] += _e(np.clip(-d, 0, None))
        k["net_kwh"] += _e(d)
        k["n"] += 1
    bat = [c for c in comps if c["kind"] == "battery" and c.get("charge") is not None]
    bess_loss = 0.0
    for c in bat:
        st = c["store"]
        soc = st.s0 + np.cumsum(st.eff * c["charge"] * DT_H - c["discharge"] * DT_H / st.eff_dis)
        bess_loss += _e(c["charge"]) - _e(c["discharge"]) - float(soc[-1] - st.s0)
    dev_net = sum(v["net_kwh"] for k, v in per_kind.items() if k != "battery")
    additional = sum(max(0.0, v["net_kwh"]) for k, v in per_kind.items() if k != "battery")
    e = out["energy"]
    return dict(
        shifted_kwh=e["shifted_kwh"], evening_removed_kwh=e["evening_energy_removed_kwh"],
        daytime_added_kwh=e["afternoon_energy_added_kwh"],
        additional_consumption_kwh=additional,
        device_and_store_losses_kwh=dict(
            bess_round_trip_kwh=bess_loss,
            note="Household and facility store losses are inside the device net changes (AC thermal decay, pump "
                 "tank standing loss); network I2R losses are NOT MODELLED (no AC power flow)"),
        net_daily_change_kwh=e["net_daily_change_kwh"], device_net_change_kwh=dev_net,
        by_kind=per_kind,
        label=("ENERGY-NEUTRAL SHIFT (within 1 kWh)" if abs(e["net_daily_change_kwh"]) <= 1.0
               else "SHIFT WITH ADDED ENERGY" if e["net_daily_change_kwh"] > 0 else "SHIFT WITH REDUCED ENERGY"),
        definitions=dict(
            shifted="energy moved in time: min(total decrease, total increase) over all 96 intervals",
            removed="evening (18:00-23:00) energy taken out", added="daytime (09:00-17:00) energy put in",
            additional="sum of positive net daily changes by device kind (not shifted, genuinely extra)",
            net="optimised minus unmanaged site energy"))
