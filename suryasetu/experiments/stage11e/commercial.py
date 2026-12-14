"""
DISCOM, customer/facility and societal views of one city dispatch (Stage 11D conventions, read-only reuse).

  wholesale   procurement = SS-1 import x MARKET price (never a retail tariff)
  retail      households: Stage 11D household tariffs (ASSUMED ToD base; TPDDL domestic slab) on each home's import
              (distribution only, never per-home records); facilities: the city's ASSUMED C&I ToD tariff on each
              facility's net load at its transformer
  ledgers     bills and incentives are transfers; society counts resources (procurement, battery wear)
  programme   residential: Stage 11D programme.costs (ASSUMED); facilities: NOT_COMPUTED (no cost data);
              BESS-1: Stage 11D route A annualised (ASSUMED); compared as daily equivalents, never annualised from a day
"""
from __future__ import annotations

import numpy as np

from . import BLOCKS, DT_H

FAC_TX = {"IND-1": "IND-1-HT", "COM-1": "DT-C1", "HOS-1": "DT-H1", "WTR-1": "DT-W1", "DEP-1": "DT-T1"}


class PriceTypeError(TypeError):
    pass


def require_retail(t):
    if getattr(t, "kind", None) != "RETAIL_TARIFF":
        raise PriceTypeError("bills need a retail tariff")
    return t


def home_import(inp, res):
    """{dt: (homes, 96)} household import for a dispatch (IN MEMORY ONLY)."""
    out = {t: r.own_by_home.copy() for t, r in inp.res.items()}
    for c in res["comps"]:
        if c["sector"] == "residential" and c.get("home") is not None:
            out[c["player"]][c["home"]] += c["p"] - c["base"]
    return out


def household_bills(inp, res, base_res, tariff):
    require_retail(tariff)
    hs, hb = home_import(inp, res), home_import(inp, base_res)
    d = np.concatenate([((hs[t] - hb[t]) * tariff.rate).sum(1) * DT_H for t in hs])
    flex = np.concatenate([np.isin(np.arange(inp.res[t].n_homes), [x["home"] for x in inp.res[t].devices])
                           for t in hs])
    dd = d[flex]
    q = lambda p: float(np.percentile(dd, p))
    return dict(tariff=tariff.name, homes_with_devices=int(flex.sum()), total_change_rs=float(d.sum()),
                mean=float(dd.mean()), median=q(50), p05=q(5), p95=q(95), max=float(dd.max()), min=float(dd.min()),
                worse_off=int((dd > 0.01).sum()), worse_off_over_rs1=int((dd > 1).sum()), better_off=int((dd < -0.01).sum()))


def facility_bills(res, base_res, ci_rate):
    out = {}
    for f, tx in FAC_TX.items():
        s, b = res["flows"][tx], base_res["flows"][tx]
        out[f] = dict(bill_rs=float((s * ci_rate).sum() * DT_H), base_bill_rs=float((b * ci_rate).sum() * DT_H),
                      change_rs=float(((s - b) * ci_rate).sum() * DT_H))
    return out


def ledgers(proc_benefit, bill_change_total, incentives, wear):
    discom = proc_benefit + bill_change_total - incentives
    customers = -bill_change_total + incentives
    society = proc_benefit - wear
    return dict(discom_day_rs=discom, customers_day_rs=customers, society_operating_day_rs=society,
                transfers=dict(bills=bill_change_total, incentives=incentives),
                reconciliation_residual=(discom + customers) - proc_benefit)


def programme_daily(P, inp, bess=True):
    from suryasetu.econ import bess as BS
    from suryasetu.econ import programme as PG
    dev = {}
    for r in inp.res.values():
        for d in r.devices:
            if d["available"]:
                dev[d["kind"]] = dev.get(d["kind"], 0) + 1
    hh = sum(len({d["home"] for d in r.devices if d["available"]}) for r in inp.res.values())
    counts = dict(devices_by_kind_state={f"{k}|ACCEPTED": v for k, v in dev.items()},
                  households_by_state={"ACCEPTED": hh})
    pg = PG.costs(P, counts, n_dt=3)
    out = dict(residential={c: pg["cases"][c]["daily_equivalent_inr"] for c in ("low", "base", "high")},
               residential_detail=dict(devices=pg["devices_installed"], households=pg["households_enrolled"]),
               facilities="NOT_COMPUTED: no facility control-programme cost data in the Stage 11D registry")
    if bess:
        ra = BS.route_a(P, 600.0)
        out["bess_1"] = {c: ra[c]["daily_equivalent_inr"] for c in ("low", "base", "high")}
        out["bess_1_capex_inr"] = ra["base"]["capex_inr"]
    return out


def perspectives(proc_benefit, wear, bill_change_total, prog_residential, bess_annualised):
    """Three named perspectives (review condition F06/F07; Stage 11D convention).

      operating      procurement benefit net of battery THROUGHPUT WEAR (scenario-day operating view)
      society        procurement benefit - annualised residential programme - annualised BESS availability cost.
                     Throughput wear is an alternative view of the same battery capital, so it is NOT deducted again
                     when the annualised BESS cost is charged. Retail bills are transfers and excluded.
      discom         procurement benefit - retail bill changes (lost revenue) - programme - annualised BESS
    Facility programme costs are NOT_COMPUTED, so society and DISCOM figures are UPPER BOUNDS. None is a profit."""
    society = proc_benefit - prog_residential - bess_annualised
    discom_after_bills = proc_benefit + bill_change_total
    discom = discom_after_bills - prog_residential - bess_annualised
    return dict(
        operating_benefit_net_of_wear_rs=proc_benefit - wear,
        society_resource_upper_bound_rs_day_eq=society,
        discom_after_bill_changes_rs=discom_after_bills,
        discom_position_upper_bound_rs_day_eq=discom,
        inputs=dict(gross_procurement_reduction_rs=proc_benefit, battery_throughput_wear_rs=wear,
                    retail_bill_changes_rs=bill_change_total, residential_programme_annualised_rs_day=prog_residential,
                    bess_annualised_availability_rs_day=bess_annualised),
        facility_programme_cost="NOT_COMPUTED",
        label="UPPER BOUNDS (facility programme costs NOT_COMPUTED); not commercial profit; one reference day vs "
              "annualised daily-equivalent costs",
        wear_rule="throughput wear deducted only in the operating view; never added to the annualised BESS cost")
