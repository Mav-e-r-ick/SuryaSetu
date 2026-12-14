"""
Utility battery lifecycle: route A (utility-owned capex) and route B (contracted capacity charge).

Scenario-day operating value comes from the dispatch (energy procurement difference E3 vs E2, which already
includes the battery's losses at the procurement price). The annualised AVAILABILITY cost is computed separately and
never multiplied from the scenario day. The simulated BESS-1 dispatch is not an economically optimised commercial
project; utility-scale benchmarks need the visible distribution-scale premium.
"""
from __future__ import annotations

from . import appraisal as AP

CASES = ("low", "base", "high")


def capex_inr(P, energy_kwh, case="base"):
    q = P.with_overrides(P_BESS_DIST_PREMIUM=case)
    per_kwh = P.get("P_BESS_CAPEX_USD", "CAPEX") * P.get("P_FX", "FX") * q.get("P_BESS_DIST_PREMIUM")
    return per_kwh * energy_kwh, per_kwh


def route_a(P, energy_kwh, payer_rate="P_DISC_DISCOM"):
    """Annualised utility-owned cost (low/base/high move every lifecycle parameter in its cost direction)."""
    out = {}
    for c in CASES:
        hi = c == "high"
        lo = c == "low"
        q = P.with_overrides(P_BESS_DIST_PREMIUM=c, P_BESS_OM=c, P_BESS_LIFE="low" if hi else "high" if lo else "base",
                             P_BESS_AUGMENT=c, P_BESS_RESIDUAL="low" if hi else "high" if lo else "base",
                             **{payer_rate: c})
        cap, per = capex_inr(q, energy_kwh, c)
        r, n = q.get(payer_rate, "DISCOUNT_RATE"), int(q.get("P_BESS_LIFE", "LIFETIME"))
        ann_cap = AP.annualise_capex(cap, r, n, residual_frac=q.get("P_BESS_RESIDUAL"),
                                     mid_life_frac=q.get("P_BESS_AUGMENT"))
        om = cap * q.get("P_BESS_OM")
        out[c] = dict(capex_inr=cap, capex_inr_per_kwh=per, life_y=n, rate=r, annualised_capex_inr=ann_cap,
                      om_inr_per_year=om, annual_cost_inr=ann_cap + om, daily_equivalent_inr=(ann_cap + om) / 365.0)
    return out


def route_b(P, power_kw):
    out = {}
    for c in CASES:
        lakh = P.with_overrides(P_BESS_CONTRACT=c).get("P_BESS_CONTRACT", "OPEX")
        annual = lakh * 1e5 * (power_kw / 1000.0) * 12
        out[c] = dict(capacity_charge_lakh_per_mw_month=lakh, annual_cost_inr=annual, daily_equivalent_inr=annual / 365)
    return out


def throughput(bess, usable_kwh):
    efc = bess["discharge_kwh"] / usable_kwh if usable_kwh > 0 else 0.0
    return dict(equivalent_full_cycles=efc, throughput_kwh=bess["charge_kwh"] + bess["discharge_kwh"])


def wear_cost_day(P, bess, energy_kwh, usable_kwh):
    """Throughput wear of the scenario day: capex x (day EFC / cycle life). An operating-cost VIEW of the same
    capex, shown beside the annualised cost (never added to it)."""
    t = throughput(bess, usable_kwh)
    out = {}
    for c in CASES:
        cyc = P.with_overrides(P_BESS_CYCLES={"low": "high", "base": "base", "high": "low"}[c]).get("P_BESS_CYCLES")
        cap, _ = capex_inr(P, energy_kwh, c)
        out[c] = cap * t["equivalent_full_cycles"] / cyc
    return dict(efc=t["equivalent_full_cycles"], wear_inr=out)
