"""
Financial engine: consumer investment appraisal and DISCOM programme economics.

Consumer (per site)
  annual saving is MODELLED from representative days (one real day per month: the household's own 15-minute profile,
  real weather), never from a single day scaled up. Cash flows: year 0 capex (net of any subsidy the customer
  confirms), yearly saving escalated by the tariff escalation and reduced by PV degradation, O&M, replacements.
  Outputs: NPV, IRR, simple and discounted payback, sensitivity (one-at-a-time low/high), affordability check.
  An investment is only recommended when NPV > 0, payback < life and it fits the customer's stated budget.

DISCOM (per transformer programme)
  benefit lines are kept separate and never summed across bases:
    energy      procurement-cost change = sum over intervals of (change in DT import) x marginal purchase price
                (IEX DAM as the marginal-cost proxy) - NOT "shifted kWh x price spread"
    capacity    deferred transformer augmentation: only if an augmentation need, cost and date are supplied
                (otherwise NOT_COMPUTED)
    losses      not credited (no network model of I2R losses here)
  cost lines: incentives (verified delivery only), hardware, platform fee, integration, O&M, M&V, retail revenue
  change (bill reductions are a DISCOM revenue loss).
  Annualisation uses an explicit count of qualifying days (ASSUMED, low / base / high); a 5-year cash-flow model
  gives NPV and payback for the programme.
"""
from __future__ import annotations

import numpy as np


def npv(rate: float, flows) -> float:
    return float(sum(f / (1 + rate) ** t for t, f in enumerate(flows)))


def irr(flows, lo=-0.99, hi=10.0, tol=1e-7):
    """Internal rate of return by bisection; None when the flows never change sign or no root exists."""
    f = list(flows)
    if not (min(f) < 0 < max(f)):
        return None
    g = lambda r: npv(r, f)
    a, b = lo, hi
    ga, gb = g(a), g(b)
    if ga * gb > 0:
        return None
    for _ in range(300):
        m = (a + b) / 2
        gm = g(m)
        if abs(gm) < tol:
            return m
        if ga * gm < 0:
            b, gb = m, gm
        else:
            a, ga = m, gm
    return (a + b) / 2


def payback(flows, rate=None):
    cum, prev = 0.0, 0.0
    for t, f in enumerate(flows):
        v = f / (1 + rate) ** t if rate else f
        prev, cum = cum, cum + v
        if t > 0 and cum >= 0 > prev:
            return t - 1 + (-prev / v if v else 0.0)
    return None


def project_flows(capex, annual_saving, life_years, om_per_year=0.0, escalation=0.03, degradation=0.0,
                  replacements: dict | None = None, residual=0.0, subsidy=0.0):
    flows = [-(capex - subsidy)]
    for y in range(1, life_years + 1):
        s = annual_saving * (1 + escalation) ** (y - 1) * (1 - degradation) ** (y - 1)
        f = s - om_per_year * (1 + escalation) ** (y - 1)
        if replacements and y in replacements:
            f -= replacements[y]
        if y == life_years:
            f += residual
        flows.append(f)
    return flows


def appraise(capex, annual_saving, life_years, rate=0.10, budget=None, **kw) -> dict:
    fl = project_flows(capex, annual_saving, life_years, **kw)
    out = dict(capex_rs=capex, net_capex_rs=-fl[0], annual_saving_y1_rs=annual_saving, life_years=life_years,
               discount_rate=rate, npv_rs=npv(rate, fl), irr=irr(fl), simple_payback_years=payback(fl),
               discounted_payback_years=payback(fl, rate), flows=fl)
    out["affordable"] = None if budget is None else bool(-fl[0] <= budget)
    pb = out["simple_payback_years"]
    out["recommended"] = bool(out["npv_rs"] > 0 and pb is not None and pb < life_years and out["affordable"] is not False)
    out["verdict"] = ("RECOMMENDED" if out["recommended"] else
                      "NOT AFFORDABLE" if out["affordable"] is False and out["npv_rs"] > 0 else "NOT FINANCIALLY JUSTIFIED")
    return out


def sensitivity(base: dict, ranges: dict, rate=0.10) -> list[dict]:
    """One-at-a-time: ranges = {param: (low, high)} over capex, annual_saving, escalation, rate, life_years."""
    rows = []
    for p, (lo, hi) in ranges.items():
        vals = {}
        for tag, v in (("low", lo), ("high", hi)):
            args = dict(base)
            r = rate
            if p == "rate":
                r = v
            else:
                args[p] = v
            cap = args.pop("capex")
            sav = args.pop("annual_saving")
            life = int(args.pop("life_years"))
            vals[tag] = appraise(cap, sav, life, r, **args)["npv_rs"]
        rows.append(dict(parameter=p, low_value=lo, high_value=hi, npv_low=vals["low"], npv_high=vals["high"],
                         swing=abs(vals["high"] - vals["low"])))
    return sorted(rows, key=lambda r: -r["swing"])


# ---------------------------------------------------------------------------------------------- assumption registry
CONSUMER = dict(   # ASSUMED, editable; sources / notes in docs/platform/ECONOMIC_MODEL.md
    solar_capex_rs_per_kwp=55_000.0, solar_life_y=25, solar_om_rs_per_kwp_y=500.0, solar_degradation=0.005,
    pm_surya_ghar_cfa_rs=dict(first_2_kw=30_000.0, third_kw=18_000.0, cap=78_000.0),
    battery_capex_rs_per_kwh=22_000.0, battery_life_y=10, battery_om_rs_y=500.0,
    automation_rs_per_device=2_000.0, automation_life_y=7,
    discount_rate=0.10, tariff_escalation=0.03)

DISCOM = dict(     # ASSUMED low / base / high
    qualifying_days=dict(low=60, base=120, high=180),
    incentive_rs_per_verified_kwh=dict(low=1.0, base=2.0, high=3.0),
    hardware_rs_per_home=dict(low=1_500.0, base=2_500.0, high=4_000.0),
    platform_fee_rs_per_dt_month=dict(low=500.0, base=1_000.0, high=2_000.0),
    integration_rs_per_dt=dict(low=20_000.0, base=40_000.0, high=80_000.0),
    om_rs_per_home_year=dict(low=100.0, base=200.0, high=400.0),
    mv_rs_per_dt_year=dict(low=2_000.0, base=5_000.0, high=10_000.0),
    discount_rate=dict(low=0.11, base=0.11, high=0.11), years=5)


def pm_surya_ghar_cfa(kwp: float, p=CONSUMER["pm_surya_ghar_cfa_rs"]) -> float:
    """Central financial assistance as published for PM Surya Ghar (residential): Rs 30,000/kW for the first 2 kW,
    Rs 18,000 for the third kW, capped at Rs 78,000. Applied only if the customer confirms eligibility."""
    return float(min(min(kwp, 2.0) * p["first_2_kw"] + max(min(kwp, 3.0) - 2.0, 0.0) * p["third_kw"], p["cap"]))


def discom_case(daily: dict, homes_enrolled: int, case: str = "base", deferral: dict | None = None) -> dict:
    """daily: from the demonstration day - procurement_change_rs (negative = saving), verified_kwh, bill_change_rs
    (sum of customer bill changes, negative = customers pay less), plus the DT count (1)."""
    a = {k: (v[case] if isinstance(v, dict) and case in v else v) for k, v in DISCOM.items()}
    days = a["qualifying_days"]
    energy = -daily["procurement_change_rs"] * days
    incentives = daily["verified_kwh"] * a["incentive_rs_per_verified_kwh"] * days
    revenue = daily["bill_change_rs"] * days                       # negative: lost retail revenue
    hardware = a["hardware_rs_per_home"] * homes_enrolled
    annual_cost = (a["platform_fee_rs_per_dt_month"] * 12 + a["om_rs_per_home_year"] * homes_enrolled
                   + a["mv_rs_per_dt_year"])
    capacity = "NOT_COMPUTED: no augmentation need, cost and date supplied"
    cap_value = 0.0
    if deferral:
        # value of deferring a known augmentation by N years: cost x (1 - 1/(1+r)^N)
        r = a["discount_rate"]
        cap_value = deferral["augmentation_cost_rs"] * (1 - 1 / (1 + r) ** deferral["years_deferred"])
        capacity = dict(value_rs=cap_value, basis="present value of deferring a stated augmentation", **deferral)
    yearly = energy - incentives + revenue - annual_cost
    flows = [-(hardware + a["integration_rs_per_dt"]) + cap_value] + [yearly] * a["years"]
    return dict(case=case, assumptions=a, energy_value_rs_y=energy, incentives_rs_y=incentives,
                retail_revenue_change_rs_y=revenue, annual_operating_cost_rs=annual_cost,
                capex_rs=hardware + a["integration_rs_per_dt"], capacity=capacity, net_rs_y=yearly,
                npv_rs=npv(a["discount_rate"], flows), payback_years=payback(flows), flows=flows,
                double_counting_rule="energy, capacity and network-loss values are separate lines; capacity is "
                                     "credited only with an explicit deferral input; shifted kWh are never priced at "
                                     "a spread")
