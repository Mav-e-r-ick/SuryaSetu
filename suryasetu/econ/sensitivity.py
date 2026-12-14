"""
Deterministic sensitivity: one-at-a-time low/high, tornado ranking, three joint cases and break-even thresholds.
No Monte Carlo, no probability distributions.

`headline` recomputes the scenario-day and availability-cost headline metrics directly from the export with every
parameter read at the ParamSet's CURRENT case, so a single override moves exactly one parameter. A consistency
test checks that at the base case it equals the full flow evaluation.
"""
from __future__ import annotations

import numpy as np

from . import appraisal as AP
from . import bess as BE
from . import physical as PH
from . import programme as PG
from . import tariffs as T

DT_H = 0.25
OAT_PARAMS = ("P_PROC_FLAT", "P_PROC_TOD_SPREAD", "P_RES_NORMAL", "P_RES_PEAK_PREM", "P_RES_SOLAR_DISC", "P_CI_BASE",
              "P_CI_PEAK_PREM", "P_CI_SOLAR_DISC", "P_INCENTIVE_EVENT", "P_DEV_EV", "P_DEV_AC", "P_DEV_PUMP",
              "P_INSTALL", "P_ENROL", "P_GATEWAY", "P_PLATFORM_FIXED", "P_MV_SETTLE", "P_COMMS", "P_DEV_LIFE",
              "P_DISC_DISCOM", "P_BESS_DIST_PREMIUM", "P_BESS_OM", "P_BESS_LIFE", "P_BESS_AUGMENT", "P_BESS_RESIDUAL",
              "P_BESS_CYCLES", "P_BESS_CONTRACT", "P_EF_GRID")


def _proc(P, basis, imp, iex=None):
    pr = T.p_flat(P) if basis == "P-FLAT" else T.p_tod(P) if basis == "P-TOD" else iex
    T.require_procurement(pr)
    return float((np.asarray(imp, float) * pr.price).sum() * DT_H)


def _site_bills(P, E):
    tf = T.tod_tariff("ci", P.get("P_CI_BASE", "RETAIL_TARIFF"), P.get("P_CI_SOLAR_DISC"), P.get("P_CI_PEAK_PREM"),
                      peak=(18, 22))
    return sum(tf.bill(np.clip(np.asarray(s["net_kw"], float), 0, None)) for k, s in E["sites"].items()
               if k != "BESS-1")


def _hh_rev(P, E, unm):
    """Household revenue moves with the household tariff group; OAT on one household parameter uses the
    pre-computed ASSUMED low/high case of the whole group (per-home data are not kept)."""
    case = "base"
    for pid in ("P_RES_NORMAL", "P_RES_PEAK_PREM", "P_RES_SOLAR_DISC"):
        if P.case_of(pid) != "base":
            case = P.case_of(pid)
    hb = E.get("household_bills")
    return (hb[f"ASSUMED_{case}"]["revenue_all_homes_rs"]["scenario"] if hb else unm[f"ASSUMED_{case}"])


def bess_annual(P, kwh, route="A", kw=250.0):
    if route == "B":
        return P.get("P_BESS_CONTRACT", "OPEX") * 1e5 * (kw / 1000.0) * 12
    cap, _ = BE.capex_inr(P, kwh, P.case_of("P_BESS_DIST_PREMIUM") if isinstance(P.case_of("P_BESS_DIST_PREMIUM"), str)
                          else "base")
    r, n = P.get("P_DISC_DISCOM", "DISCOUNT_RATE"), int(P.get("P_BESS_LIFE", "LIFETIME"))
    return AP.annualise_capex(cap, r, n, P.get("P_BESS_RESIDUAL"), P.get("P_BESS_AUGMENT")) + cap * P.get("P_BESS_OM")


def programme_annual(P, counts, n_dt=3):
    dev = PG.installed_devices(counts)
    n_hh, n_dev = PG.enrolled_households(counts), sum(dev.values())
    f = AP.crf(P.get("P_DISC_DISCOM", "DISCOUNT_RATE"), int(P.get("P_DEV_LIFE", "LIFETIME")))
    capex = (sum(n * P.get(PG.DEVICE_PARAM.get(k, "P_DEV_PUMP"), "CAPEX") for k, n in dev.items())
             + n_dev * P.get("P_INSTALL", "CAPEX") + n_hh * P.get("P_ENROL", "CAPEX") + n_dt * P.get("P_GATEWAY", "CAPEX"))
    return capex * f + P.get("P_PLATFORM_FIXED", "OPEX") + n_hh * P.get("P_MV_SETTLE", "OPEX") + \
        n_dev * P.get("P_COMMS", "OPEX"), n_dev


def headline(spec, I, P, basis, iex=None, bess_route="A"):
    S, C = I.export(spec["scenario"]), I.export(spec["counterfactual"])
    unm = spec["unmanaged_household_revenue"]
    imp_s, imp_c = S["nodes"]["GRID-33"]["kw"], C["nodes"]["GRID-33"]["kw"]
    dproc = _proc(P, basis, imp_s, iex) - _proc(P, basis, imp_c, iex)
    dhh = _hh_rev(P, S, unm) - _hh_rev(P, C, unm)
    dsite = _site_bills(P, S) - _site_bills(P, C)
    from .ledgers import participating_households
    n_ev = participating_households(S.get("counts")) - participating_households(C.get("counts"))
    inc = n_ev * P.get("P_INCENTIVE_EVENT", "INCENTIVE") if spec.get("programme") else 0.0
    dec = PH.decompose(imp_s, imp_c, PH.inventory_delta(S, C, spec["bess_s0_kwh"])["total_kwh"])
    prog, ndev = programme_annual(P, S["counts"]) if spec.get("programme") else (0.0, 0)
    bes = bess_annual(P, spec["bess_kwh"], bess_route, spec["bess_kw"]) if spec.get("bess") else 0.0
    out = dict(discom_day_benefit=-(dproc - dhh - dsite + inc), society_day_benefit=-dproc,
               households_day_bill_change=dhh, sites_day_bill_change=dsite, incentives=inc, procurement_delta=dproc,
               availability_cost_annual=prog + bes, programme_annual=prog, bess_annual=bes, devices=ndev,
               grid_tco2=dec["net_change_kwh"] / 1000 * P.get("P_EF_GRID", "EMISSION_FACTOR"),
               net_change_kwh=dec["net_change_kwh"])
    if spec.get("bess"):
        bS = PH.components(S, C, spec["bess_s0_kwh"])["bess_scenario"]
        cyc = P.get("P_BESS_CYCLES")
        cap, _ = BE.capex_inr(P, spec["bess_kwh"], P.case_of("P_BESS_DIST_PREMIUM") if isinstance(
            P.case_of("P_BESS_DIST_PREMIUM"), str) else "base")
        out["bess_wear_day"] = cap * (bS["discharge_kwh"] / spec["bess_usable_kwh"]) / cyc
    return out


def oat(spec, I, P, basis, metric, iex=None, params=OAT_PARAMS, bess_route="A"):
    b = headline(spec, I, P, basis, iex, bess_route)[metric]
    rows = []
    for pid in params:
        lo = headline(spec, I, P.with_overrides(**{pid: "low"}), basis, iex, bess_route)[metric]
        hi = headline(spec, I, P.with_overrides(**{pid: "high"}), basis, iex, bess_route)[metric]
        if abs(lo - b) < 1e-9 and abs(hi - b) < 1e-9:
            continue
        p = P.param(pid)
        rows.append(dict(param=pid, name=p.name, low=lo, high=hi, swing=abs(hi - lo), risk_bearer=p.risk_bearer,
                         confidence=p.confidence, classification=p.classification))
    rows.sort(key=lambda r: -r["swing"])
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return dict(metric=metric, base=b, tornado=rows)


def joint(spec, I, P, basis, metric, tornado, better="higher", iex=None, bess_route="A"):
    """Optimistic / pessimistic: every parameter of the tornado at the side that helps / hurts the metric."""
    opt, pes = {}, {}
    for r in tornado["tornado"]:
        good_high = (r["high"] > r["low"]) == (better == "higher")
        opt[r["param"]] = "high" if good_high else "low"
        pes[r["param"]] = "low" if good_high else "high"
    return dict(base=tornado["base"],
                optimistic=headline(spec, I, P.with_overrides(**opt), basis, iex, bess_route)[metric],
                pessimistic=headline(spec, I, P.with_overrides(**pes), basis, iex, bess_route)[metric],
                optimistic_case=opt, pessimistic_case=pes,
                note="directions chosen per parameter from its own effect on the metric (internally consistent); "
                     "not probabilities")


def spread_required(spec, I, P, target="discom_day_benefit"):
    """P-TOD spread at which the scenario-day metric reaches zero (linear in the spread)."""
    f0 = headline(spec, I, P.with_overrides(P_PROC_TOD_SPREAD=0.0), "P-TOD")[target]
    f1 = headline(spec, I, P.with_overrides(P_PROC_TOD_SPREAD=1.0), "P-TOD")[target]
    s = AP.linear_root(f0, f1)
    return dict(target=target, spread_for_zero=s, at_zero_spread=f0, slope_per_unit_spread=f1 - f0,
                note="ASSUMED P-TOD shape; a threshold, not an observed spread")
