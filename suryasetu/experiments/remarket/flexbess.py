"""
Direct demand flexibility versus battery storage: four strategies on an identical basis.

  REF  existing supply and demand, no additional flexibility, BESS idle
  A    demand flexibility only
  B    additional BESS only (BESS-1, fixed 600 kWh / 250 kW)
  C    demand flexibility + BESS

Every strategy is its own joint LP (engine.strategy_configs) on the same topology, day, demand, prices, contracted
portfolio (ASSUMED SCENARIO), network limits and objective. BESS sizing is NOT optimised, so a remaining storage
requirement, capacity deferral, NPV, IRR and payback are NOT COMPUTED. The decision rule is the least-cost feasible
portfolio: among strategies without network overload, the lowest daily cost of market position + BESS annualised
cost + residential programme cost (facility programme costs NOT COMPUTED and listed as such).
"""
from __future__ import annotations

import numpy as np

from suryasetu.econ import bess as BS
from suryasetu.experiments.fullsite import engine as EN

from . import ledger as L

DT_H = 0.25
ORDER = ("REF", "A", "B", "C")
NAMES = dict(REF="Existing supply and demand (no additional flexibility)", A="Demand flexibility only",
             B="Additional BESS only", C="Flexibility + BESS")


def bess_metrics(ctx, raw):
    bl = [c for c in raw["res"]["comps"] if c["kind"] == "battery" and c.get("charge") is not None]
    store = ctx.inp.asset("BESS-1").stores[0]
    spec = dict(power_kw=float(np.max(store.p_max)), energy_kwh=float(store.meta.get("energy_kwh", 600.0)),
                usable_kwh=float(np.max(store.s_max) - np.min(store.s_min)), eta_charge=store.eff,
                eta_discharge=store.eff_dis, soc_min_kwh=float(np.min(store.s_min)), soc_max_kwh=float(np.max(store.s_max)),
                start_soc_kwh=store.s0, terminal_rule="end-of-day SoC >= start",
                evidence="SYNTHETIC / ASSUMED size; REAL — INDUSTRY BENCHMARK efficiency and cost parameters")
    if not bl:
        return dict(spec=spec, dispatched=False)
    c = bl[0]
    ch, dis = np.asarray(c["charge"], float), np.asarray(c["discharge"], float)
    soc = store.s0 + np.cumsum(store.eff * ch * DT_H - dis * DT_H / store.eff_dis)
    b = dict(charge_kwh=float(ch.sum() * DT_H), discharge_kwh=float(dis.sum() * DT_H))
    wear = BS.wear_cost_day(ctx.P, b, spec["energy_kwh"], spec["usable_kwh"])
    return dict(spec=spec, dispatched=True, charge_kwh=b["charge_kwh"], discharge_kwh=b["discharge_kwh"],
                losses_kwh=float(b["charge_kwh"] - b["discharge_kwh"] - (soc[-1] - store.s0)),
                equivalent_full_cycles=wear["efc"], throughput_cost_rs=wear["wear_inr"],
                soc_kwh_hourly=[round(float(soc[h * 4 + 3]), 1) for h in range(24)],
                net_charge_kw_hourly=[round(float((ch - dis)[h * 4:(h + 1) * 4].mean()), 1) for h in range(24)],
                soc_min_reached_kwh=float(soc.min()), soc_max_reached_kwh=float(soc.max()), end_soc_kwh=float(soc[-1]))


def bess_costs(ctx):
    a = BS.route_a(ctx.P, 600.0)
    b = BS.route_b(ctx.P, 250.0)
    return dict(route_a_owned={k: dict(capex_rs=v["capex_inr"], capex_rs_per_kwh=v["capex_inr_per_kwh"],
                                       om_rs_year=v["om_inr_per_year"], life_y=v["life_y"],
                                       annual_cost_rs=v["annual_cost_inr"], daily_equivalent_rs=v["daily_equivalent_inr"])
                               for k, v in a.items()},
                route_b_contracted={k: dict(daily_equivalent_rs=v["daily_equivalent_inr"],
                                            lakh_per_mw_month=v["capacity_charge_lakh_per_mw_month"]) for k, v in b.items()},
                replacement="mid-life augmentation 0 / 10 / 20 % of capex inside route A (ASSUMED)",
                revenue="NOT COMPUTED — BESS-1 serves the DISCOM's own position; no market sale or ancillary revenue "
                        "is modelled",
                npv_irr_payback="NOT COMPUTED — no investment-grade annual operating profile; one synthetic day only")


def configs(cfg):
    """engine.strategy_configs plus the active configuration's network-limit setting (the engine helper drops it)."""
    out = EN.strategy_configs(cfg)
    net = EN.validate(cfg).get("network")
    if net:
        for c in out.values():
            c["network"] = dict(net)
    return out


def compare(ctx, cfg, engine_runs, p=None):
    """engine_runs: {code: engine output (public form)} for the four strategy configurations (cached by the server)."""
    p = L.portfolio(p)
    cfgs = configs(cfg)
    rows = {}
    for code in ORDER:
        raw = L.solve_raw(ctx, cfgs[code])
        o = engine_runs[code]
        proc = L.procurement(raw, ctx, p)
        ab = L.absorption(raw, p)
        ra = ab["metrics"]["renewable_aligned_demand"]
        ec = o["economics"]
        bess_ann = ec["bess_annualised_rs_day_eq"]
        prog = ec["residential_programme_rs_day_eq"]
        rows[code] = dict(
            code=code, name=NAMES[code], run_id=o.get("run_id"), players=o["players"],
            flexibility=dict(added_kwh=ra["added_total_kwh"], removed_kwh=ra["removed_kwh"],
                             renewable_aligned_kwh=ra["kwh"], net_kwh=ra["net_kwh"],
                             participation={k: v for k, v in o["config"]["segments"].items() if k not in ("pv", "bess")},
                             rebound_outside_evening_kw=o["energy"].get("rebound_outside_evening_kw"),
                             programme_cost_rs_day_eq=prog,
                             facility_programme_cost="NOT COMPUTED",
                             evening_import_kwh=o["energy"]["evening_import_optimised_kwh"],
                             evening_peak_kw=o["energy"]["evening_peak_optimised_kw"],
                             day_peak_kw=o["energy"]["day_peak_optimised_kw"]),
            bess=bess_metrics(ctx, raw) if "BESS-1" in o["players"] else dict(dispatched=False),
            market=dict(net_cost_rs=proc["markets"]["cost_case"], benefit_vs_unmanaged_rs=proc["benefit"]["rs"],
                        contracted_re_spilled_kwh=proc["markets"]["case"]["contracted_re_spilled_kwh"],
                        reconciled=proc["reconciliation"]["case"]["passed"]),
            absorption=dict(level_b_absorbed_kwh=ab["level_b"]["absorbed_by_demand_kwh"] + ab["level_b"]["stored_in_bess_kwh"],
                            level_b_by_demand_kwh=ab["level_b"]["absorbed_by_demand_kwh"],
                            level_b_by_bess_kwh=ab["level_b"]["stored_in_bess_kwh"],
                            level_c_local_pv_absorbed_kwh=ab["level_c"]["absorbed_locally_total_kwh"]),
            network=dict(total_overload_kwh=o["network"]["total_overload_kwh"], overloaded=o["network"]["overloaded"],
                         feasible=o["network"]["total_overload_kwh"] <= 1e-3),
            costs=dict(bess_annualised_rs_day_eq=bess_ann, bess_throughput_wear_rs=ec["bess_throughput_wear_rs"],
                       residential_programme_rs_day_eq=prog),
            engine_modelled_reduction_rs=ec["modelled_procurement_cost_reduction_rs"])
        rows[code]["daily_cost_rs"] = dict(
            market_position_rs=sum(proc["markets"]["cost_case"].values()), bess_annualised_rs=bess_ann,
            residential_programme_rs=prog, facility_programme="NOT COMPUTED",
            total_rs=sum(proc["markets"]["cost_case"].values()) + bess_ann + prog,
            note="contracted supply cost is identical in all four strategies and excluded; BESS wear is part of the "
                 "annualised cost and is not added again")
    feas = [c for c in ORDER if rows[c]["network"]["feasible"]]
    best = min(feas, key=lambda c: rows[c]["daily_cost_rs"]["total_rs"]) if feas else None
    b, c = rows["B"]["bess"], rows["C"]["bess"]
    combined = None
    if b.get("dispatched") and c.get("dispatched"):
        combined = dict(efc_bess_only=b["equivalent_full_cycles"], efc_with_flexibility=c["equivalent_full_cycles"],
                        discharge_bess_only_kwh=b["discharge_kwh"], discharge_with_flexibility_kwh=c["discharge_kwh"],
                        reduces_stored_energy=c["discharge_kwh"] < b["discharge_kwh"] - 1e-6,
                        note="Operational comparison at FIXED BESS size. Whether flexibility lets a smaller battery "
                             "do the job needs sizing optimisation, which is NOT COMPUTED.")
    red = {k: rows[k]["market"]["benefit_vs_unmanaged_rs"] for k in ORDER}
    return dict(
        basis="Same synthetic network, load day (2020-06-20), IEX 2025-06-20 market prices (non-contemporaneous), "
              "ASSUMED contracted portfolio, network limits and objective for all four strategies.",
        portfolio=p, strategies=rows, bess_costs=bess_costs(ctx), combined=combined,
        interaction=dict(value_rs=red["C"] - red["A"] - red["B"] + red["REF"],
                         note="C - (A + B) of the modelled market-position benefit; positive = complementary"),
        remaining_storage_requirement="NOT COMPUTED — BESS sizing is not optimised in this model",
        capacity_deferral="NOT COMPUTED — no reinforcement costs or sizing",
        least_cost_feasible=dict(code=best, rule="lowest daily cost (market position + BESS annualised + residential "
                                                  "programme) among strategies without any network overload",
                                 note=None if best else "No strategy meets every network limit in this configuration; "
                                                       "no least-cost feasible portfolio exists here.",
                                 closest_if_none=None if best else min(
                                     ORDER, key=lambda c: (round(rows[c]["network"]["total_overload_kwh"], 3),
                                                           rows[c]["daily_cost_rs"]["total_rs"])),
                                 closest_rule="lowest total overload, then lowest daily cost (NOT a feasible choice)"))
