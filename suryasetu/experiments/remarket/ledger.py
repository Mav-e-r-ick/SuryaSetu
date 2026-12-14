"""
Interval ledgers for one full-site engine configuration: renewable absorption (levels B and C), the day-ahead /
real-time procurement position (DAM, G-DAM, RTM) with exact reconciliation, and customer non-delivery scenarios.

Nothing here optimises. `solve_raw` repeats the engine's own steps (same functions, same order) to obtain the
leaf-level schedule that the stored run summarises; tests check it reproduces the stored run's site import exactly.
All further quantities are accounting on that schedule:

  * the network is a lossless radial aggregation (stage11e.network.aggregate), so any re-timed customer schedule can
    be re-checked against every rated asset exactly;
  * a market position never buys or sells the same kWh twice: in every interval
        demand = contracted RE used + contracted conventional dispatched + DAM + G-DAM + RTM buy - RTM sell
    holds to floating-point tolerance (checked in `reconcile`).

Contracted supply is NOT AVAILABLE for any real DISCOM. The contracted portfolio used here is an ASSUMED SCENARIO with
explicit, configurable parameters; its cost is identical in every case compared and is never reported as a saving.
"""
from __future__ import annotations

import copy

import numpy as np

from suryasetu.experiments.fullsite import engine as EN
from suryasetu.experiments.stage11e import accounting as AC
from suryasetu.experiments.stage11e import cityopt as CX
from suryasetu.experiments.stage11e import network as NW

DT_H = 0.25
EVE = (72, 92)          # 18:00-23:00, the engine's evening window
DAY = (36, 68)          # 09:00-17:00, the engine's daytime / solar window
LATE = (92, 96)         # 23:00-24:00, after the evening window: where "runs later in the evening" lands
CEILING_RS_KWH = 10.0   # CERC DAM / RTM price ceiling from 2023-04-04
CUSTOMER_SECTORS = ("residential", "institutional", "industrial", "commercial", "municipal", "transport")
SEG_OF_SECTOR = {v: k for k, v in EN.SECTOR_KEY.items()}

PORTFOLIO_DEFAULT = dict(
    conventional_block_share=0.45,     # flat contracted conventional block, fraction of baseline mean site import
    conventional_min_share=0.55,       # technical minimum of that block (backed down to this before RE is spilled)
    re_contract_energy_share=0.30,     # contracted solar energy, fraction of baseline daily site import
    green_target_share=0.40,           # renewable share the DISCOM plans to meet (contracted RE + G-DAM)
    allow_sale=False,                  # may surplus be sold (DAM day-ahead, RTM in real time)?
    contracted_avoidable_share=0.0,    # share of contracted conventional energy charge that backing down avoids
    planning_factor=1.0,               # expected delivery used for the day-ahead position (1.0 = trust confirmations)
    rtm_price_stress_pct=0.0,          # RTM price uplift for the stress view (capped at the CERC ceiling)
)
PORTFOLIO_LABEL = ("ASSUMED SCENARIO: no DISCOM contract portfolio is available. Conventional block, technical "
                   "minimum, contracted-solar size, green target, sale permission and avoidability are user parameters.")


def portfolio(params=None):
    p = dict(PORTFOLIO_DEFAULT)
    for k, v in (params or {}).items():
        if k not in p:
            raise ValueError(f"unknown portfolio parameter '{k}'")
        p[k] = bool(v) if k == "allow_sale" else float(v)
    for k in ("conventional_block_share", "conventional_min_share", "re_contract_energy_share", "green_target_share",
              "contracted_avoidable_share", "planning_factor"):
        if not 0.0 <= p[k] <= (2.0 if k == "conventional_block_share" else 1.0):
            raise ValueError(f"{k} out of range")
    if not 0.0 <= p["rtm_price_stress_pct"] <= 300.0:
        raise ValueError("rtm_price_stress_pct out of range (0-300)")
    return p


# ===================================================================================================== raw schedule
def solve_raw(ctx, cfg):
    """The engine's own steps for one configuration, returning leaf-level results (not stored by the engine)."""
    cfg = EN.validate(cfg)
    if cfg.get("network"):
        ctx = copy.copy(ctx)
        ctx.lims = EN.scaled_limits(ctx, cfg)
    price = ctx.prices[cfg["price"]]
    inp, players, _funnel, base_inv = EN.scenario_inputs(ctx, cfg)
    base = CX.CityProblem(inp, []).solve("unmanaged")[0]
    if players and cfg.get("mode") == "feasibility_first":
        from suryasetu.experiments.stage13 import feasible as FS
        prob = FS.FeasibleProblem(inp, players, limits=ctx.lims, wear_rs_kwh=ctx.wear,
                                  store_adder=EN._widen_adder(base_inv))
        res = prob.solve_feasible(price, cfg.get("energy_allowance_kwh", 0.0))[0]
    elif players:
        prob = CX.CityProblem(inp, players, limits=ctx.lims, wear_rs_kwh=ctx.wear,
                              store_adder=EN._widen_adder(base_inv))
        ss_pk = float(base["flows"]["SS-1"].max())
        if cfg["objective"] == "cost":
            res = prob.solve("cost", price=price)[0]
        elif cfg["objective"] == "peak":
            res = prob.solve("peak_cost", price=price, peak_asset="SS-1")[0]
        else:
            res = prob.solve("cost_peakcap", price=price, peak_asset="SS-1", peak_cap=ss_pk)[0]
    else:
        res = base
    return dict(cfg=cfg, inp=inp, base=base, res=res, lims=dict(ctx.lims), players=sorted(players),
                config_hash=EN.config_hash(cfg))


def deltas(raw):
    """Per-component change (kW) of the optimised schedule against the unmanaged schedule, with sector."""
    out = []
    for c in raw["res"]["comps"]:
        if c["kind"] == "battery" and c.get("charge") is not None:
            d = np.asarray(c["charge"], float) - np.asarray(c["discharge"], float) - np.asarray(c["base"], float)
        else:
            d = np.asarray(c["p"], float) - np.asarray(c["base"], float)
        out.append(dict(leaf=c["leaf"], sector=c["sector"], kind=c["kind"], delta=d))
    return out


def leaves_with(raw, transform):
    """Unmanaged leaves plus transform(component) for every optimised component (BESS and customers alike)."""
    leaf = {k: np.asarray(v, float).copy() for k, v in raw["base"]["leaf"].items()}
    for d in deltas(raw):
        leaf[d["leaf"]] = leaf.get(d["leaf"], 0) + transform(d)
    return leaf


def flows_of(raw, leaf):
    return NW.aggregate(raw["inp"].net, leaf)


def overload(raw, flows):
    rows, tot, ivs = {}, 0.0, np.zeros(96, bool)
    for a, L in raw["lims"].items():
        ex = np.clip(np.abs(flows[a]) - L, 0, None)
        if ex.max() > 1e-3:                    # same tolerance as stage11e.network.check_limits
            rows[a] = dict(kwh=float(ex.sum() * DT_H), intervals=int((ex > 1e-3).sum()), worst_kw=float(ex.max()))
            tot += float(ex.sum() * DT_H)
            ivs |= ex > 1e-3
    return dict(by_asset=rows, total_kwh=tot, overloaded_intervals=ivs)


def identity_check(raw):
    """res.leaf == base.leaf + sum(component deltas) for every leaf (the decomposition used everywhere here)."""
    rebuilt = leaves_with(raw, lambda d: d["delta"])
    err = max(float(np.max(np.abs(rebuilt[k] - np.asarray(raw["res"]["leaf"][k], float)))) for k in rebuilt)
    return err


# ===================================================================================================== supply stack
def contracted(raw, p):
    """ASSUMED SCENARIO contracted supply for this site, sized on the UNMANAGED import (identical in every case)."""
    base_imp = np.asarray(raw["base"]["flows"]["SS-1"], float)
    pv = np.zeros(96)
    for bus, lf in AC.PV_BUSES.items():
        if lf in raw["base"]["leaf"]:
            pv = pv - np.asarray(raw["base"]["leaf"][lf], float)
    shape = pv / pv.sum() if pv.sum() > 0 else np.zeros(96)
    re_kwh = p["re_contract_energy_share"] * base_imp.sum() * DT_H
    re = shape * re_kwh / DT_H                                            # kW, solar shape of the local weather day
    block = np.full(96, p["conventional_block_share"] * base_imp.mean())
    return dict(re_kw=re, block_kw=block, min_kw=block * p["conventional_min_share"],
                re_shape_source="local PV shape of the same synthetic weather day (NASA POWER irradiance)")


def dispatch(demand, sup):
    """Merit of contracted supply against a demand series: RE first, conventional between its minimum and block,
    surplus RE spilled (or offered for sale by the caller); the rest is a market requirement."""
    re, blk, mn = sup["re_kw"], sup["block_kw"], sup["min_kw"]
    conv = np.clip(demand - re, mn, blk)
    re_used = np.clip(demand - conv, 0, re)
    surplus = re - re_used                                                 # contracted RE not absorbed
    over_min = np.clip(conv - (demand - re_used), 0, None)                 # conventional minimum above residual demand
    need = demand - re_used - conv + over_min                              # market requirement (>= 0)
    return dict(conv=conv, re_used=re_used, re_surplus=surplus, conv_excess=over_min, need=np.clip(need, 0, None))


def plan_day_ahead(forecast, sup, p, prices):
    """Day-ahead position on the forecast: G-DAM for the green gap, DAM for the rest (never both for one kWh)."""
    d = dispatch(forecast, sup)
    need = d["need"]
    green_gap_kwh = max(0.0, p["green_target_share"] * forecast.sum() * DT_H - d["re_used"].sum() * DT_H)
    gw = np.zeros(96)
    gw[DAY[0]:DAY[1]] = need[DAY[0]:DAY[1]]
    cap = gw.sum() * DT_H
    g_kwh = min(green_gap_kwh, cap)
    gdam = gw * (g_kwh / cap) if cap > 0 else np.zeros(96)
    dam = need - gdam
    sale = d["re_surplus"] if p["allow_sale"] else np.zeros(96)
    return dict(dispatch=d, dam=dam, gdam=gdam, dam_sale=sale, green_gap_kwh=green_gap_kwh,
                green_unmet_kwh=green_gap_kwh - g_kwh,
                gdam_category="solar (ASSUMED: G-DAM purchases placed in 09:00-17:00; the exchange data hold no "
                              "solar / non-solar / hydro split)")


def real_time(actual, plan, sup, p):
    """Real-time balance: conventional and day-ahead positions are fixed; RTM covers the deviation. Surplus is sold
    in RTM if allowed, otherwise contracted RE is spilled; anything left is an unresolved over-schedule."""
    d = plan["dispatch"]
    supplied = d["re_used"] + d["conv"] - d["conv_excess"] + plan["dam"] + plan["gdam"]
    dev = actual - supplied                                                # + short, - long
    rtm_buy = np.clip(dev, 0, None)
    long = np.clip(-dev, 0, None)
    if p["allow_sale"]:
        rtm_sell, extra_spill, unresolved = long, np.zeros(96), np.zeros(96)
    else:
        extra_spill = np.minimum(long, d["re_used"])
        rtm_sell, unresolved = np.zeros(96), long - extra_spill
    re_used = d["re_used"] - extra_spill
    return dict(rtm_buy=rtm_buy, rtm_sell=rtm_sell, re_used=re_used, re_spill=sup["re_kw"] - re_used - plan["dam_sale"],
                conv=d["conv"], conv_excess=d["conv_excess"], unresolved=unresolved)


def position(forecast, actual, sup, p, prices):
    plan = plan_day_ahead(forecast, sup, p, prices)
    rt = real_time(actual, plan, sup, p)
    pr = dict(dam=prices["P-DAM"], gdam=prices["P-GDAM"],
              rtm=np.minimum(prices["P-RTM"] * (1 + p["rtm_price_stress_pct"] / 100.0), CEILING_RS_KWH))
    vol = dict(dam=plan["dam"], gdam=plan["gdam"], rtm_buy=rt["rtm_buy"], rtm_sell=rt["rtm_sell"],
               dam_sale=plan["dam_sale"])
    cost = dict(dam=float((vol["dam"] * pr["dam"]).sum() * DT_H), gdam=float((vol["gdam"] * pr["gdam"]).sum() * DT_H),
                rtm_buy=float((vol["rtm_buy"] * pr["rtm"]).sum() * DT_H),
                rtm_sell=-float((vol["rtm_sell"] * pr["rtm"]).sum() * DT_H),
                dam_sale=-float((vol["dam_sale"] * pr["dam"]).sum() * DT_H))
    return dict(plan=plan, rt=rt, vol=vol, price=pr, cost=cost, market_net_rs=sum(cost.values()),
                forecast=forecast, actual=actual)


def reconcile(pos):
    """Per-interval energy balance and single-counting checks."""
    rt, v, a = pos["rt"], pos["vol"], pos["actual"]
    supply = rt["re_used"] + rt["conv"] - rt["conv_excess"] + v["dam"] + v["gdam"] + v["rtm_buy"] - v["rtm_sell"] \
        - rt["unresolved"]
    bal = float(np.max(np.abs(supply - a)))
    both = float(np.max(np.minimum(v["rtm_buy"], v["rtm_sell"])))
    neg = min(float(np.min(x)) for x in v.values())
    return dict(max_balance_error_kw=bal, max_simultaneous_rtm_buy_sell_kw=both, min_volume_kw=neg,
                passed=bal < 1e-6 and both < 1e-9 and neg > -1e-9)


# ===================================================================================================== case ledger
def _customer(d):
    return d["sector"] in CUSTOMER_SECTORS


def site_import(raw, leaf):
    return np.asarray(flows_of(raw, leaf)["SS-1"], float)


def renewable_aligned(raw, sup):
    """Additional customer demand in intervals with renewable energy available (local PV or contracted RE)."""
    pv = np.zeros(96)
    for lf in AC.PV_BUSES.values():
        if lf in raw["base"]["leaf"]:
            pv = pv - np.asarray(raw["base"]["leaf"][lf], float)
    avail = (pv > 1e-6) | (sup["re_kw"] > 1e-6)
    add = sum((np.clip(d["delta"], 0, None) for d in deltas(raw) if _customer(d)), np.zeros(96))
    rem = sum((np.clip(-d["delta"], 0, None) for d in deltas(raw) if _customer(d)), np.zeros(96))
    return dict(added_kwh=float(add.sum() * DT_H), removed_kwh=float(rem.sum() * DT_H),
                renewable_aligned_kwh=float(add[avail].sum() * DT_H),
                added_outside_re_kwh=float(add[~avail].sum() * DT_H),
                net_kwh=float((add - rem).sum() * DT_H), added_kw=add, available=avail, pv_kw=pv)


def local_pv(raw, leaf_case):
    """Level C: local PV generation, local use and export at each PV-bearing bus, per interval."""
    fb = flows_of(raw, raw["base"]["leaf"])
    fs = flows_of(raw, leaf_case)
    gen = np.zeros(96); eb = np.zeros(96); es = np.zeros(96)
    for bus, lf in AC.PV_BUSES.items():
        if lf not in raw["base"]["leaf"]:
            continue
        gen += -np.asarray(raw["base"]["leaf"][lf], float)
        eb += np.clip(-np.asarray(fb[bus], float), 0, None)
        es += np.clip(-np.asarray(fs[bus], float), 0, None)
    return dict(gen=gen, export_base=eb, export_case=es)


def absorption(raw, p=None, prices=None):
    """Interval-by-interval renewable absorption ledger (levels C and B) for full delivery of the optimised schedule."""
    p = portfolio(p)
    sup = contracted(raw, p)
    base_imp = site_import(raw, raw["base"]["leaf"])
    leaf_cust = leaves_with(raw, lambda d: d["delta"] if _customer(d) else 0 * d["delta"])
    leaf_full = leaves_with(raw, lambda d: d["delta"])
    imp_cust, imp_full = site_import(raw, leaf_cust), site_import(raw, leaf_full)
    sb = dispatch(base_imp, sup)["re_surplus"]
    sc = dispatch(imp_cust, sup)["re_surplus"]
    sf = dispatch(imp_full, sup)["re_surplus"]
    ov = overload(raw, flows_of(raw, leaf_full))
    ok = ~ov["overloaded_intervals"]
    by_demand = sb - sc
    by_bess = sc - sf
    lp_ = local_pv(raw, leaf_full)
    lp_c = local_pv(raw, leaf_cust)
    ra = renewable_aligned(raw, sup)
    sale = sf if p["allow_sale"] else np.zeros(96)
    k = lambda x: float(np.asarray(x).sum() * DT_H)
    intervals = []
    for t in range(96):
        intervals.append(dict(
            t=t, hhmm=f"{t // 4:02d}:{(t % 4) * 15:02d}",
            local_pv_kw=lp_["gen"][t], local_pv_export_base_kw=lp_["export_base"][t],
            local_pv_export_case_kw=lp_["export_case"][t],
            contracted_re_kw=sup["re_kw"][t], re_used_by_baseline_kw=sup["re_kw"][t] - sb[t],
            re_surplus_base_kw=sb[t], added_renewable_aligned_kw=float(ra["added_kw"][t] if ra["available"][t] else 0),
            absorbed_by_demand_kw=by_demand[t], stored_in_bess_kw=by_bess[t],
            sold_kw=sale[t], residual_unabsorbed_kw=sf[t] - sale[t], network_feasible=bool(ok[t])))
    level_c = dict(
        evidence="MODELLED FROM REAL INPUTS (NASA irradiance) on a SYNTHETIC network",
        generation_kwh=k(lp_["gen"]), exported_from_buses_base_kwh=k(lp_["export_base"]),
        exported_from_buses_case_kwh=k(lp_["export_case"]),
        absorbed_locally_by_demand_kwh=k(lp_["export_base"] - lp_c["export_case"]),
        absorbed_locally_total_kwh=k(lp_["export_base"] - lp_["export_case"]),
        absorbed_locally_by_bess_kwh=k(lp_c["export_case"] - lp_["export_case"]),
        meaning="Rooftop PV that the unmanaged case pushed upstream from its bus and that the coordinated case uses "
                "locally. The energy was not curtailed in either case; this is local use, not avoided curtailment.")
    level_b = dict(
        evidence="ASSUMED SCENARIO (contracted RE portfolio) applied to a SYNTHETIC load",
        contracted_re_kwh=k(sup["re_kw"]), surplus_base_kwh=k(sb), surplus_case_kwh=k(sf),
        absorbed_by_demand_kwh=k(by_demand), stored_in_bess_kwh=k(by_bess),
        absorbed_network_feasible_kwh=k((by_demand + by_bess)[ok]),
        absorbed_in_overloaded_intervals_kwh=k((by_demand + by_bess)[ov["overloaded_intervals"]]),
        sold_kwh=k(sale), residual_unabsorbed_kwh=k(sf - sale),
        attribution="sequential: customer demand first, then BESS (customer-only schedule re-dispatched, then BESS added)")
    metrics = dict(
        renewable_aligned_demand=dict(
            kwh=ra["renewable_aligned_kwh"], added_total_kwh=ra["added_kwh"],
            added_outside_renewable_intervals_kwh=ra["added_outside_re_kwh"], removed_kwh=ra["removed_kwh"],
            net_kwh=ra["net_kwh"],
            definition="Additional customer demand in intervals where local PV or contracted RE is available. It is "
                       "a timing metric: it does not mean renewable generation increased or that curtailment fell."),
        avoided_renewable_curtailment=dict(
            status="NOT COMPUTED (as evidence)",
            reason="No interval curtailment series, no contracted-RE schedule and no counterfactual dispatch exist for "
                   "any real DISCOM. The level-B surplus absorbed above is conditional on the ASSUMED portfolio.",
            conditional_scenario_kwh=k((by_demand + by_bess)[ok]),
            conditions=dict(flexible_load_available="yes (optimised schedule)",
                            participation_confirmed="assumed full delivery (see non-delivery scenarios)",
                            same_interval="yes (15-min)",
                            network_permits=f"{int(ok.sum())} of 96 intervals without any overload",
                            energy_accessible="only if the ASSUMED contracted RE exists in this area")))
    rec = dict(
        level_b_identity=abs(k(sup["re_kw"]) - (k(sup["re_kw"] - sb) + k(by_demand) + k(by_bess) + k(sf))) < 1e-6,
        level_c_identity=abs(level_c["absorbed_locally_total_kwh"] - level_c["absorbed_locally_by_demand_kwh"]
                             - level_c["absorbed_locally_by_bess_kwh"]) < 1e-6,
        decomposition_error_kw=identity_check(raw))
    return dict(portfolio=p, portfolio_label=PORTFOLIO_LABEL, level_c=level_c, level_b=level_b, metrics=metrics,
                intervals=intervals, network=dict(total_overload_kwh=ov["total_kwh"], by_asset=ov["by_asset"]),
                reconciliation=rec, energy_kinds=ENERGY_KINDS)


ENERGY_KINDS = [
    ("generation", "Energy produced (local PV here; delivered national generation at level A)"),
    ("available potential", "What could have been produced (NOT AVAILABLE: no availability data)"),
    ("scheduled", "Contracted RE scheduled to the DISCOM (ASSUMED SCENARIO at level B)"),
    ("delivered", "Energy actually taken by the system in an interval"),
    ("curtailed", "Generation reduced by instruction; only as published (level A); never inferred here"),
    ("surplus", "Contracted RE not absorbed by the load in an interval (level B, model quantity)"),
    ("absorbed by additional demand", "Surplus taken up because customer demand moved into that interval"),
    ("stored in BESS", "Surplus taken up by the battery charging in that interval"),
    ("exported / sold", "Surplus sold in a market (only if sale is allowed) or pushed upstream from a bus (level C)"),
]


# ===================================================================================================== procurement
def procurement(raw, ctx, p=None):
    """Baseline vs optimised day-ahead / real-time positions, the seven value items and reconciliation."""
    p = portfolio(p)
    sup = contracted(raw, p)
    base_imp = site_import(raw, raw["base"]["leaf"])
    opt_imp = site_import(raw, leaves_with(raw, lambda d: d["delta"]))
    fc = base_imp + p["planning_factor"] * (opt_imp - base_imp)
    pb = position(base_imp, base_imp, sup, p, ctx.prices)
    ps = position(fc, opt_imp, sup, p, ctx.prices)
    return _compare(pb, ps, p, sup, raw, ctx)


def _hourly(x):
    return [round(float(np.mean(x[h * 4:(h + 1) * 4])), 2) for h in range(24)]


def _vols(pos):
    k = lambda x: float(np.asarray(x).sum() * DT_H)
    v, rt = pos["vol"], pos["rt"]
    return dict(dam_kwh=k(v["dam"]), gdam_kwh=k(v["gdam"]), rtm_buy_kwh=k(v["rtm_buy"]), rtm_sell_kwh=k(v["rtm_sell"]),
                dam_sale_kwh=k(v["dam_sale"]), contracted_re_used_kwh=k(rt["re_used"]),
                contracted_re_spilled_kwh=k(rt["re_spill"]), conventional_kwh=k(rt["conv"] - rt["conv_excess"]),
                conventional_scheduled_kwh=k(rt["conv"]), unresolved_over_schedule_kwh=k(rt["unresolved"]),
                drawal_kwh=k(pos["actual"]), forecast_kwh=k(pos["forecast"]))


def _compare(pb, ps, p, sup, raw, ctx):
    items = {}
    red = add = 0.0
    for m, pk in (("dam", "dam"), ("gdam", "gdam"), ("rtm_buy", "rtm")):
        d = (pb["vol"][m] - ps["vol"][m]) * pb["price"][pk] if m != "rtm_buy" else \
            pb["vol"][m] * pb["price"]["rtm"] - ps["vol"][m] * ps["price"]["rtm"]
        red += float(np.clip(d, 0, None).sum() * DT_H)
        add += float(np.clip(-d, 0, None).sum() * DT_H)
    sale_b = -(pb["cost"]["rtm_sell"] + pb["cost"]["dam_sale"])
    sale_s = -(ps["cost"]["rtm_sell"] + ps["cost"]["dam_sale"])
    vb, vs = _vols(pb), _vols(ps)
    conv_change = vs["conventional_kwh"] - vb["conventional_kwh"]
    items["1_reduced_high_price_purchases_rs"] = dict(value=red, label="MODELLED", note="market purchases avoided, "
                                                       "valued at the interval's market price (DAM, G-DAM or RTM)")
    items["2_additional_low_price_purchases_rs"] = dict(value=-add, label="MODELLED",
                                                        note="extra market purchases (a cost, shown negative)")
    items["3_better_use_of_contracted_re"] = dict(
        value=vb["contracted_re_spilled_kwh"] - vs["contracted_re_spilled_kwh"], unit="kWh", label="ASSUMED SCENARIO",
        note="contracted RE no longer spilled; its money value is already inside items 1-2 (fewer purchases) and is "
             "not added again")
    items["4_revenue_from_energy_sold_rs"] = dict(
        value=(sale_s - sale_b) if p["allow_sale"] else None, label="MODELLED" if p["allow_sale"] else "NOT APPLICABLE",
        note="change in sale revenue vs the baseline (sale allowed)" if p["allow_sale"]
        else "sale of surplus disabled in this portfolio scenario")
    items["5_avoided_curtailment_value_rs"] = dict(value=None, label="NOT COMPUTED",
                                                   note="no interval curtailment evidence or compensation terms")
    items["6_avoided_deviation_costs_rs"] = dict(value=None, label="NOT COMPUTED",
                                                 note="DSM / deviation settlement rules and the DISCOM schedule are not "
                                                      "modelled; RTM purchases above are market purchases, not penalties")
    items["7_contractual_compensation_rs"] = dict(value=None, label="NOT COMPUTED", note="no PPA terms available")
    contracted_saving = None
    if p["contracted_avoidable_share"] > 0:
        contracted_saving = dict(kwh=-conv_change, status="NOT COMPUTED in Rs",
                                 note="conventional energy charge not available; kWh shown only")
    benefit = pb["market_net_rs"] - ps["market_net_rs"]
    recon = dict(baseline=reconcile(pb), case=reconcile(ps),
                 items_sum_rs=red - add + ((sale_s - sale_b) if p["allow_sale"] else 0.0), benefit_rs=benefit)
    recon["items_reconcile"] = abs(recon["items_sum_rs"] - benefit) < 1e-6
    return dict(
        portfolio=p, portfolio_label=PORTFOLIO_LABEL,
        markets=dict(baseline=vb, case=vs, cost_baseline=pb["cost"], cost_case=ps["cost"]),
        hourly=dict(demand_forecast_kw=_hourly(ps["forecast"]), demand_actual_kw=_hourly(ps["actual"]),
                    baseline_demand_kw=_hourly(pb["actual"]),
                    contracted_re_kw=_hourly(sup["re_kw"]), conventional_kw=_hourly(ps["rt"]["conv"]),
                    dam_kw=_hourly(ps["vol"]["dam"]), gdam_kw=_hourly(ps["vol"]["gdam"]),
                    rtm_buy_kw=_hourly(ps["vol"]["rtm_buy"]), rtm_sell_kw=_hourly(ps["vol"]["rtm_sell"]),
                    baseline_dam_kw=_hourly(pb["vol"]["dam"]), baseline_gdam_kw=_hourly(pb["vol"]["gdam"]),
                    re_spill_kw=_hourly(ps["rt"]["re_spill"]), baseline_re_spill_kw=_hourly(pb["rt"]["re_spill"]),
                    price_dam=_hourly(pb["price"]["dam"]), price_gdam=_hourly(pb["price"]["gdam"]),
                    price_rtm=_hourly(ps["price"]["rtm"]),
                    note="hourly means of 15-min values; IEX 15-min curves stay internal"),
        green=dict(target_share=p["green_target_share"], gap_kwh=ps["plan"]["green_gap_kwh"],
                   unmet_kwh=ps["plan"]["green_unmet_kwh"], category=ps["plan"]["gdam_category"],
                   green_share_case=(vs["contracted_re_used_kwh"] + vs["gdam_kwh"]) / max(vs["drawal_kwh"], 1e-9),
                   green_share_baseline=(vb["contracted_re_used_kwh"] + vb["gdam_kwh"]) / max(vb["drawal_kwh"], 1e-9),
                   caveat="G-DAM purchases are green procurement accounting. They are not additional generation and "
                          "are not counted as avoided emissions."),
        value_items=items, contracted=dict(
            conventional_change_kwh=conv_change, avoidable_share=p["contracted_avoidable_share"],
            saving=contracted_saving,
            treatment="Contracted conventional energy is take-or-pay: its energy charge is treated as sunk (avoidable "
                      "share 0), so taking more or less of it within the block changes no contracted cost here. "
                      "Contracted solar is must-take. The full price difference on contracted energy is never reported "
                      "as a saving."),
        benefit=dict(rs=benefit, name="Modelled procurement and market-position benefit",
                     conventional_change_kwh=conv_change,
                     conditional=p["contracted_avoidable_share"] > 0,
                     caveat=("Contracted conventional energy taken changes by "
                             f"{conv_change:+.0f} kWh at zero marginal cost (take-or-pay). "
                             + ("With an avoidable share above 0 this energy has a cost that is NOT COMPUTED, so the "
                                "benefit is conditional and not fully reconciled." if p["contracted_avoidable_share"] > 0
                                else "This is consistent only if the energy charge is truly sunk.")),
                     engine_all_energy_at_run_price_rs=None,
                     trading_profit="NOT COMPUTED — no bids, clearing, settlement, exchange fees, transmission "
                                    "charges, deviation treatment or contract costs"),
        reconciliation=recon,
        sequence=SEQUENCE,
        role="SuryaSetu is a market-position planning and decision-support system, not an exchange trading member.")


SEQUENCE = [
    "1 contracted supply and expected generation (ASSUMED portfolio: conventional block, contracted solar)",
    "2 baseline demand forecast (unmanaged site import of the synthetic day)",
    "3 customer flexibility and availability (participation settings of the run)",
    "4 demand after flexibility (optimised schedule x planning factor)",
    "5 renewable forecast (contracted solar shape; RE forecast error NOT MODELLED)",
    "6 residual net requirement after contracted supply",
    "7 DAM position (residual not covered by G-DAM)",
    "8 G-DAM position (green-target gap, daytime solar category, ASSUMED)",
    "9 forecast update (delivered schedule known in real time)",
    "10 residual deviations (actual - day-ahead supply)",
    "11 RTM adjustment (buy shortfall; sell surplus only if allowed, else spill contracted RE)",
    "12 reconciliation (supply = drawal in all 96 intervals; no kWh bought or sold twice)"]


# ===================================================================================================== non-delivery
def _later(d):
    x = d["delta"].copy()
    pos = np.clip(x, 0, None)
    x = x - pos
    x[LATE[0]:LATE[1]] += pos.sum() / (LATE[1] - LATE[0])
    return x


def scenarios(raw):
    """Explicit non-delivery scenarios. confirm(d) = the schedule the planner bought day-ahead for; deliver(d) = what
    happened. BESS-1 is DISCOM-controlled and always delivers. No probabilities are attached to any scenario."""
    cust = lambda f: (lambda d: d["delta"] * f if _customer(d) else d["delta"])
    seg_energy = {}
    for d in deltas(raw):
        if _customer(d) and d["sector"] != "residential":
            seg_energy[d["sector"]] = seg_energy.get(d["sector"], 0.0) + float(np.abs(d["delta"]).sum() * DT_H)
    big = max(seg_energy, key=seg_energy.get) if seg_energy else None
    out = []
    for r in (100, 75, 50, 25, 0):
        out.append(dict(code=f"R{r}", name=f"{r} % response (confirmed day-ahead)", confirm=cust(r / 100),
                        deliver=cust(r / 100), verified=lambda d: _customer(d),
                        note="customers confirm what they will deliver; the day-ahead position follows"))
    out += [
        dict(code="DECLINE", name="Households decline the event (known day-ahead)",
             confirm=lambda d: 0 * d["delta"] if d["sector"] == "residential" else d["delta"],
             deliver=lambda d: 0 * d["delta"] if d["sector"] == "residential" else d["delta"],
             verified=lambda d: _customer(d) and d["sector"] != "residential", note="no penalty for declining"),
        dict(code="ACCEPT_FAIL", name="All customers accept, none deliver",
             confirm=cust(1.0), deliver=cust(0.0), verified=lambda d: False,
             note="day-ahead position bought for full delivery; RTM covers the shortfall"),
        dict(code="LATER", name="Households run the shifted load later in the evening (23:00-24:00)",
             confirm=cust(1.0), deliver=lambda d: _later(d) if d["sector"] == "residential" else d["delta"],
             verified=lambda d: _customer(d) and d["sector"] != "residential",
             note="evening reduction kept, the added daytime energy moves to 23:00-24:00 (after the evening window)"),
        dict(code="TWICE", name="Households operate twice (daytime run added, evening run not removed)",
             confirm=cust(1.0), deliver=lambda d: np.clip(d["delta"], 0, None) if d["sector"] == "residential"
             else d["delta"], verified=lambda d: _customer(d) and d["sector"] != "residential",
             note="rebound: consumption added without the matching reduction"),
        dict(code="UNAVAILABLE", name=f"Equipment unavailable on the day ({SEG_OF_SECTOR.get(big, big)} segment)",
             confirm=cust(1.0), deliver=lambda d: 0 * d["delta"] if d["sector"] == big else d["delta"],
             verified=lambda d: _customer(d) and d["sector"] != big, note="largest non-household flexible segment"),
        dict(code="METER_FAIL", name="Meter / communication failure (households)",
             confirm=cust(1.0), deliver=cust(1.0), verified=lambda d: _customer(d) and d["sector"] != "residential",
             note="load moved physically but delivery cannot be verified; no reward is paid on unverified delivery")]
    return out


def non_delivery(raw, ctx, p=None):
    p = portfolio(p)
    sup = contracted(raw, p)
    base_leaf = raw["base"]["leaf"]
    base_imp = site_import(raw, base_leaf)
    rec_imp = site_import(raw, leaves_with(raw, lambda d: d["delta"]))
    pb = position(base_imp, base_imp, sup, p, ctx.prices)
    ov_b = overload(raw, flows_of(raw, base_leaf))
    eve = lambda x: float(np.asarray(x)[EVE[0]:EVE[1]].sum() * DT_H)
    peak = lambda x: float(np.max(np.asarray(x)[EVE[0]:EVE[1]]))
    cust_red = lambda tf: float(sum(-tf(d)[EVE[0]:EVE[1]].sum() * DT_H for d in deltas(raw) if _customer(d)))
    rows = []
    for sc in scenarios(raw):
        conf_imp = site_import(raw, leaves_with(raw, sc["confirm"]))
        exp_imp = base_imp + p["planning_factor"] * (conf_imp - base_imp)
        act_leaf = leaves_with(raw, sc["deliver"])
        act_imp = site_import(raw, act_leaf)
        pos = position(exp_imp, act_imp, sup, p, ctx.prices)
        ov = overload(raw, flows_of(raw, act_leaf))
        verified_kwh = float(sum(-(sc["deliver"](d))[EVE[0]:EVE[1]].sum() * DT_H
                                 for d in deltas(raw) if sc["verified"](d)))
        rows.append(dict(
            code=sc["code"], name=sc["name"], note=sc["note"],
            evening_reduction_kwh=dict(
                baseline=0.0, recommended=cust_red(lambda d: d["delta"]), confirmed=cust_red(sc["confirm"]),
                expected=p["planning_factor"] * cust_red(sc["confirm"]), delivered=cust_red(sc["deliver"]),
                verified=verified_kwh),
            non_delivery_kwh=p["planning_factor"] * cust_red(sc["confirm"]) - cust_red(sc["deliver"]),
            evening_import_kwh=dict(baseline=eve(base_imp), recommended=eve(rec_imp), expected=eve(exp_imp),
                                    actual=eve(act_imp)),
            additional_evening_demand_kwh=max(0.0, eve(act_imp) - eve(exp_imp)),
            evening_peak_kw=dict(baseline=peak(base_imp), expected=peak(exp_imp), actual=peak(act_imp)),
            procurement=dict(dam_kwh=_vols(pos)["dam_kwh"], gdam_kwh=_vols(pos)["gdam_kwh"],
                             rtm_buy_kwh=_vols(pos)["rtm_buy_kwh"], rtm_sell_kwh=_vols(pos)["rtm_sell_kwh"],
                             spilled_re_kwh=_vols(pos)["contracted_re_spilled_kwh"],
                             unresolved_kwh=_vols(pos)["unresolved_over_schedule_kwh"],
                             rtm_cost_rs=pos["cost"]["rtm_buy"], market_net_rs=pos["market_net_rs"],
                             benefit_vs_baseline_rs=pb["market_net_rs"] - pos["market_net_rs"],
                             reconciled=reconcile(pos)["passed"]),
            backup="RTM purchase at the (stressed) RTM price; volume availability is ASSUMED — the exchange may not "
                   "clear at the historical price, so the stress parameter and the Rs 10/kWh ceiling are shown",
            network=dict(total_overload_kwh=ov["total_kwh"], overloaded_assets=sorted(ov["by_asset"]),
                         baseline_overload_kwh=ov_b["total_kwh"],
                         change_vs_baseline_kwh=ov["total_kwh"] - ov_b["total_kwh"]),
            incentive_basis_kwh=verified_kwh))
    zero = next(r for r in rows if r["code"] == "R0")
    return dict(portfolio=p, scenarios=rows, baseline_market_net_rs=pb["market_net_rs"],
                zero_response=dict(evening_import_kwh=zero["evening_import_kwh"]["actual"],
                                   baseline_evening_import_kwh=eve(base_imp)),
                rule="Scenarios are explicit assumptions, not probabilities. Verified delivery (meter-based) is the "
                     "only basis for rewards. BESS-1 is DISCOM-controlled and delivers in every scenario.")
