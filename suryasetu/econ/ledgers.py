"""
Scenario evaluation: physical ledger -> typed flows -> customer / DISCOM / society projections.

Sign convention inside flows: amount = extra cost to the payer versus the counterfactual (negative = saving).
Summaries also report "benefit" = -(net cost) so that a positive number is good for that party.
Scenario-day values (SCENARIO_DAY) and annualised availability costs (ANNUALISED_COST) are kept apart and are never
summed without an explicit break-even statement.
"""
from __future__ import annotations

import numpy as np

from . import bess as BE
from . import emissions as EM
from . import flows as FL
from . import physical as PH
from . import programme as PG
from . import reliability_value as RV
from . import tariffs as T

DT_H = 0.25
CASES = ("low", "base", "high")
SITE_TPDDL = {"IND-1": "IND"}          # every other site -> non-domestic (A11-57)
BESS_ID = "BESS-1"


def amt3(f):
    return FL.amt(f["base"], f["low"], f["high"])


def procurement_prices(P, basis, date):
    if basis == "P-FLAT":
        return {c: T.p_flat(P.with_overrides(P_PROC_FLAT=c)) for c in CASES}
    if basis == "P-TOD":
        return {c: T.p_tod(P.with_overrides(P_PROC_TOD_SPREAD=c)) for c in CASES}
    if basis == "P-IEX":
        x = T.p_iex(date)
        return {c: x for c in CASES}
    raise ValueError(basis)


def procurement_cost(price, import_kw):
    T.require_procurement(price)
    return float((np.asarray(import_kw, float) * price.price).sum() * DT_H)


def site_tariffs(P, kind, case, month):
    ci = T.ci_cases(P, month)
    if kind == "ASSUMED":
        return lambda aid: ci[f"ASSUMED_{case}"]
    return lambda aid: ci[f"TPDDL_{SITE_TPDDL.get(aid, 'NONDOM')}_{case}"]


def site_bills(E, tariff_of):
    """Energy-charge bills of the sites. The utility battery is NOT a customer and is excluded."""
    out = {}
    for aid, s in sorted(E["sites"].items()):
        if aid == BESS_ID:
            continue
        tf = T.require_retail(tariff_of(aid))
        out[aid] = tf.bill(np.clip(np.asarray(s["net_kw"], float), 0, None))
    return out


def household_revenue(E, case, unmanaged_rev):
    hb = E.get("household_bills")
    if hb is None:                    # residential unmanaged in this case (E1, E2, E3)
        return unmanaged_rev[case]
    return hb[case]["revenue_all_homes_rs"]["scenario"]


def participating_households(counts):
    if not counts:
        return 0
    return counts.get("households_in_event", counts["households_by_state"].get("ACCEPTED", 0))


# ---------------------------------------------------------------------------------------------- normal operation
def evaluate_normal(spec, I, P, basis, hh_kind="ASSUMED", ci_kind="ASSUMED", ownership="DISCOM",
                    bess_route="A", ctx=None):
    S, C = I.export(spec["scenario"]), I.export(spec["counterfactual"])
    date, month = "2020-06-20", 6
    s0 = spec["bess_s0_kwh"]
    unm = spec["unmanaged_household_revenue"]
    book = FL.FlowBook(spec["id"], spec["counterfactual"])
    src_s, src_c = I.source(spec["scenario"]), I.source(spec["counterfactual"])
    inv = PH.inventory_delta(S, C, s0)
    dec = PH.decompose(S["nodes"]["GRID-33"]["kw"], C["nodes"]["GRID-33"]["kw"], inv["total_kwh"])
    dec["inventory_detail"] = inv
    comp = PH.components(S, C, s0)
    # 1 procurement (RESOURCE, DISCOM -> generators/exchange)
    prices = procurement_prices(P, basis, date)
    dproc = {c: procurement_cost(prices[c], S["nodes"]["GRID-33"]["kw"]) -
             procurement_cost(prices[c], C["nodes"]["GRID-33"]["kw"]) for c in CASES}
    book.resource("procurement", "DISCOM", "energy_procurement", amt3(dproc),
                  dict(key="city_import_kwh", quantity=round(dec["net_change_kwh"], 6), unit="kWh net change",
                       shifted_kwh=round(dec["shifted_kwh"], 6), source=f"{src_s}#nodes.GRID-33 vs {src_c}"),
                  ["P_PROC_FLAT"] + (["P_PROC_TOD_SPREAD"] if basis == "P-TOD" else []), "MODELLED", "SCENARIO_DAY",
                  notes=f"{basis}; exchange price as resource-cost proxy (includes producer surplus); no network "
                        "losses modelled")
    # 2 household bills (TRANSFER households -> DISCOM)
    hh = {c: household_revenue(S, f"{hh_kind}_{c}" if hh_kind != "ENGINE1" else "ENGINE1_11C", unm) -
          household_revenue(C, f"{hh_kind}_{c}" if hh_kind != "ENGINE1" else "ENGINE1_11C", unm) for c in CASES}
    book.transfer("household_bills", "CUSTOMER_HOUSEHOLDS", "DISCOM", "retail_bill", amt3(hh),
                  dict(key="household_energy_charges", quantity=None, unit="INR (408 homes, aggregate)",
                       source=f"{src_s}#household_bills"),
                  ["P_RES_NORMAL", "P_RES_SOLAR_DISC", "P_RES_PEAK_PREM"] if hh_kind == "ASSUMED" else
                  ["P_TPDDL_DOM_RATE", "P_TPDDL_SURCHARGES"], "MODELLED", "SCENARIO_DAY",
                  notes=f"{hh_kind} household tariff; fixed charges unchanged by shifting")
    # 3 site bills (TRANSFER sites -> DISCOM); BESS-1 excluded
    sb = {}
    for c in CASES:
        tof = site_tariffs(P, ci_kind, c, month)
        bs, bc = site_bills(S, tof), site_bills(C, tof)
        sb[c] = dict(total=sum(bs.values()) - sum(bc.values()), by_site={k: bs[k] - bc[k] for k in bs})
    book.transfer("site_bills", "CUSTOMER_SITES", "DISCOM", "retail_bill",
                  FL.amt(sb["base"]["total"], sb["low"]["total"], sb["high"]["total"]),
                  dict(key="site_energy_charges", quantity=None, unit="INR (5 sites; BESS-1 excluded)",
                       source=f"{src_s}#sites"),
                  ["P_CI_BASE", "P_CI_SOLAR_DISC", "P_CI_PEAK_PREM"] if ci_kind == "ASSUMED" else
                  ["P_TPDDL_NONDOM_RATE", "P_TPDDL_IND_RATE", "P_TPDDL_TOD", "P_KVAH_PF", "P_TPDDL_SURCHARGES"],
                  "MODELLED", "SCENARIO_DAY", notes=f"{ci_kind} C&I energy charges; demand/fixed charges not "
                                                     "computed from one day")
    # 4 incentive (TRANSFER DISCOM -> households), one event per scenario day
    n_ev = participating_households(S.get("counts")) - participating_households(C.get("counts"))
    inc = {c: n_ev * P.with_overrides(P_INCENTIVE_EVENT=c).get("P_INCENTIVE_EVENT", "INCENTIVE") for c in CASES}
    if spec.get("programme"):
        book.transfer("incentive", "DISCOM", "CUSTOMER_HOUSEHOLDS", "incentive", amt3(inc),
                      dict(key="participating_households_event", quantity=n_ev, unit="household-events",
                           source=f"{src_s}#counts"), ["P_INCENTIVE_EVENT"], "HYPOTHETICAL", "SCENARIO_DAY",
                      notes="base 0 (Stage 11C existing tariffs only); TPDDL BDR anchor Rs 50/100 per event")
    # 5 programme (ANNUALISED, RESOURCE)
    prog = None
    if spec.get("programme"):
        prog = PG.costs(P, S["counts"], n_dt=3)
        for comp_name in ("device_capex", "installation", "enrolment", "gateways", "platform", "mv_settlement",
                          "communications"):
            payer = "CUSTOMER_HOUSEHOLDS" if (ownership == "CUSTOMER" and comp_name in ("device_capex",
                                                                                     "installation")) else "DISCOM"
            cat = {"gateways": "device_capex", "platform": "platform", "enrolment": "enrolment",
                   "installation": "installation", "device_capex": "device_capex",
                   "mv_settlement": "mv_settlement", "communications": "communications"}[comp_name]
            a = {c: prog["cases"][c]["annualised_inr"][comp_name] for c in CASES}
            book.resource(f"programme_{comp_name}", payer, cat, amt3(a),
                          dict(key=f"programme_{comp_name}", quantity=prog["devices_total"],
                               unit="devices (annualised cost)", source=f"{src_s}#counts"),
                          ["P_DEV_*", "P_INSTALL", "P_ENROL", "P_GATEWAY", "P_PLATFORM_FIXED", "P_MV_SETTLE",
                           "P_COMMS", "P_DEV_LIFE", "P_DISC_DISCOM"], "HYPOTHETICAL", "ANNUALISED_COST",
                          notes=f"ASSUMED; payer {payer} ({ownership}-funded devices)")
    # 6 BESS availability (ANNUALISED) when the scenario adds the battery
    bess = None
    if spec.get("bess"):
        bS = comp["bess_scenario"]
        bess = dict(route_a=BE.route_a(P, spec["bess_kwh"]), route_b=BE.route_b(P, spec["bess_kw"]),
                    throughput=BE.wear_cost_day(P, bS, spec["bess_kwh"], spec["bess_usable_kwh"]), dispatch=bS)
        ra = bess["route_a"]
        capex_a = {c: ra[c]["annualised_capex_inr"] for c in CASES}
        om_a = {c: ra[c]["om_inr_per_year"] for c in CASES}
        owner = "DISCOM" if bess_route == "A" else "BESS_OWNER"
        basis = dict(key="bess_availability", quantity=spec["bess_kwh"], unit="kWh installed",
                     source="cities/reference_city.json#BESS-1")
        book.resource("bess_capex", owner, "bess_capex", amt3(capex_a), basis,
                      ["P_BESS_CAPEX_USD", "P_FX", "P_BESS_DIST_PREMIUM", "P_BESS_LIFE", "P_BESS_AUGMENT",
                       "P_BESS_RESIDUAL", "P_DISC_DISCOM"], "MODELLED", "ANNUALISED_COST",
                      notes="utility-scale benchmark x ASSUMED distribution premium")
        book.resource("bess_om", owner, "bess_om", amt3(om_a), dict(basis, key="bess_om"), ["P_BESS_OM"],
                      "MODELLED", "ANNUALISED_COST")
        if bess_route == "B":
            rb = bess["route_b"]
            book.transfer("bess_capacity_payment", "DISCOM", "BESS_OWNER", "bess_capacity_payment",
                          amt3({c: rb[c]["annual_cost_inr"] for c in CASES}), dict(basis, key="bess_contract"),
                          ["P_BESS_CONTRACT"], "MODELLED", "ANNUALISED_COST",
                          notes="contract route: DISCOM pays a capacity charge; owner bears capex/O&M")
    # emissions (physical)
    em = {c: EM.GridEmissions(P, c) for c in CASES}
    emissions = dict(grid_tco2={c: em[c].tco2(dec["net_change_kwh"]) for c in CASES},
                     method={c: em[c].method for c in CASES}, net_change_kwh=dec["net_change_kwh"],
                     note="a flat annual factor values timing shifts at zero; only the net change moves CO2")
    out = dict(spec=spec, basis=basis, hh_kind=hh_kind, ci_kind=ci_kind, ownership=ownership, bess_route=bess_route,
               book=book, decomposition=dec, components=comp, network=PH.network(S, C), emissions=emissions,
               site_bills=sb, household_revenue_delta=hh, procurement_delta=dproc, incentives=inc, programme=prog,
               bess=bess, block_balance_max_abs_kw=max(PH.block_balance(S), PH.block_balance(C)),
               price_view=prices["base"].public_view(), internal=prices["base"].internal_only)
    out["projections"] = project(book)
    return out


def project(book):
    fl = book.flows
    res = {}
    for name, temporal in (("scenario_day", ("SCENARIO_DAY",)), ("annualised", ("ANNUALISED_COST",))):
        r = {}
        for party in ("CUSTOMER_HOUSEHOLDS", "CUSTOMER_SITES", "DISCOM", "BESS_OWNER", "GOVERNMENT"):
            led = {c: FL.party_ledger(fl, party, temporal, c) for c in CASES}
            r[party] = dict(net_cost={c: sum(led[c].values()) for c in CASES}, by_category=led["base"])
        soc = {c: FL.society_ledger(fl, temporal, c) for c in CASES}
        r["SOCIETY"] = dict(net_cost={c: sum(soc[c].values()) for c in CASES}, by_category=soc["base"])
        res[name] = r
    return res


# ---------------------------------------------------------------------------------------------- reliability
def evaluate_reliability(spec, I, P):
    """Outage-resilience economics: scenario method vs counterfactual method of the same (or paired) 11B case."""
    Rs = I.r11b(spec["scenario_case"], spec["scenario_method"])
    Rc = I.r11b(spec["counterfactual_case"], spec["counterfactual_method"])
    ps, pc = RV.physical(Rs), RV.physical(Rc)
    book = FL.FlowBook(spec["id"], f"{spec['counterfactual_case']}__{spec['counterfactual_method']}")
    lit = lambda p: sum((b["fuel_used_l"] or 0.0) for b in p["backup"] if b["type"] == "diesel_generator" or
                        b["id"].startswith("DG"))
    dl = lit(ps) - lit(pc)
    retail = P.get("P_DIESEL_RETAIL", "FUEL_PRICE")
    tax = {c: P.with_overrides(P_DIESEL_TAX=c).get("P_DIESEL_TAX") for c in CASES}
    src = f"results/stage11/reliability/{spec['scenario_case']}__{spec['scenario_method']}.json#backup"
    book.resource("dg_fuel", "CUSTOMER_SITES", "dg_fuel",
                  FL.amt(dl * retail * (1 - tax["base"]), dl * retail * (1 - tax["high"]), dl * retail * (1 - tax["low"])),
                  dict(key="dg_litres", quantity=round(dl, 4), unit="litres", source=src),
                  ["P_DIESEL_RETAIL", "P_DIESEL_TAX"], "MODELLED", "SCENARIO_DAY", notes="fuel ex-tax (resource)")
    book.transfer("dg_fuel_tax", "CUSTOMER_SITES", "GOVERNMENT", "fuel_tax",
                  FL.amt(dl * retail * tax["base"], dl * retail * tax["low"], dl * retail * tax["high"]),
                  dict(key="dg_litres_tax", quantity=round(dl, 4), unit="litres", source=src),
                  ["P_DIESEL_RETAIL", "P_DIESEL_TAX"], "MODELLED", "SCENARIO_DAY", notes="tax share of fuel (transfer)")
    d_res = ps["ens_by_sector_kwh"].get("residential", 0.0) - pc["ens_by_sector_kwh"].get("residential", 0.0)
    voll = {c: P.with_overrides(P_VOLL_HH=c).get("P_VOLL_HH", "VOLL") for c in CASES}
    book.resource("household_outage_damage", "CUSTOMER_HOUSEHOLDS", "outage_damage",
                  FL.amt(RV.value_ens("residential", d_res, voll["base"]), RV.value_ens("residential", d_res, voll["low"]),
                         RV.value_ens("residential", d_res, voll["high"])),
                  dict(key="residential_ens", quantity=round(d_res, 4), unit="kWh ENS",
                       source=f"results/stage11/reliability/{spec['scenario_case']}__{spec['scenario_method']}.json"
                              "#metrics.by_sector"),
                  ["P_VOLL_HH"], "HYPOTHETICAL", "SCENARIO_DAY",
                  notes="WTP-based household VoLL, other city/years; HYPOTHETICAL sensitivity")
    hyp = None
    if spec.get("hypothetical_bess_kwh"):
        ra = BE.route_a(P, spec["hypothetical_bess_kwh"], payer_rate="P_DISC_SOCIETY")
        hyp = dict(route_a=ra, note="BESS-H1 does not exist in the base city; HYPOTHETICAL cost of availability")
        book.resource("bess_h1_capex", "CUSTOMER_SITES", "bess_capex",
                      amt3({c: ra[c]["annual_cost_inr"] for c in CASES}),
                      dict(key="bess_h1", quantity=spec["hypothetical_bess_kwh"], unit="kWh installed",
                           source="cities/reference_city_reliability.json#BESS-H1"),
                      ["P_BESS_*", "P_DISC_SOCIETY"], "HYPOTHETICAL", "ANNUALISED_COST")
    delta = dict(ens_kwh=ps["ens_kwh"] - pc["ens_kwh"], customer_hours=ps["customer_hours"] - pc["customer_hours"],
                 ens_by_sector_kwh={s: round(ps["ens_by_sector_kwh"].get(s, 0) - pc["ens_by_sector_kwh"].get(s, 0), 3)
                                    for s in sorted(set(ps["ens_by_sector_kwh"]) | set(pc["ens_by_sector_kwh"]))},
                 critical_unserved_kwh={k: round(ps["critical"].get(k, {}).get("unserved_critical_kwh", 0)
                                                 - pc["critical"].get(k, {}).get("unserved_critical_kwh", 0), 3)
                                        for k in sorted(set(ps["critical"]) | set(pc["critical"]))},
                 dg_litres=dl, dg_tco2=EM.dg_tco2(P, dl))
    return dict(spec=spec, book=book, physical=dict(scenario=ps, counterfactual=pc, delta=delta),
                hypothetical_bess=hyp, projections=project(book),
                non_monetised=dict(sectors=[s for s in delta["ens_by_sector_kwh"] if s not in RV.MONETISABLE_SECTORS],
                                   critical="hospital critical unserved energy: physical only, never monetised"))
