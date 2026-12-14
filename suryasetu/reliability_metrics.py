"""
Stage 11B: interruption records and scenario reliability metrics. Reads ONLY interruption records, never overload
(congestion) records.

Definitions (docs/STAGE11_RELIABILITY_MODEL.md):
  sustained interruption   duration > T_mom (default 5 min, configurable); momentary otherwise. Momentary events are
                           kept in their own list and excluded from SAIDI / SAIFI / CAIDI (no MAIFI is reported).
  N_T                      connection entities served: modelled households (Engine 2 homes, a synthetic population
                           built from 84 real meters) + one entity per facility site. The indices are therefore
                           MODELLED CONNECTION-ENTITY-WEIGHTED scenario indices, not population-weighted city indices.
  SAIDI_scen [min/cust]    sum_i N_i * D_i / N_T    over sustained records i of the scenario (one simulated day)
  SAIFI_scen [int/cust]    sum_i N_i / N_T
  CAIDI_scen [min/int]     SAIDI_scen / SAIFI_scen (undefined if SAIFI_scen = 0)
  CI                       customer interruptions = sum_i N_i ;  CN = distinct customers interrupted
  CHI [customer-hours]     sum_i N_i * D_i / 60
  ENS [kWh]                sum of unserved energy over records (counterfactual consumption of the same method
                           without the fault, during the unsupplied blocks, minus energy served by backup)
  critical availability    served critical energy / critical demand over the day, and over the unsupplied window
  EENS                     NOT computed: it needs an event-probability model, which Stage 11B does not have.
These are SCENARIO metrics for one deterministic event on one representative day. They are not annual indices and
must not be compared with utility annual SAIDI / SAIFI.
"""
from __future__ import annotations

import numpy as np

from .config import BLOCKS, DT_H


def hhmm(b):
    return f"{int(b) // 4 % 24:02d}:{int(b) % 4 * 15:02d}"


def intervals(mask_off):
    """Contiguous [start, end) block intervals where mask_off is True."""
    m = np.asarray(mask_off, bool)
    out, b = [], 0
    while b < len(m):
        if m[b]:
            e = b
            while e < len(m) and m[e]:
                e += 1
            out.append((b, e))
            b = e
        else:
            b += 1
    return out


def interruption_records(event_id, cause_component, groups, supply_by_node, gross_kw, backup_kw=None,
                         restoration=None, momentary_threshold_min=5.0, assumptions=(), horizon_end_open=False):
    """One record per customer group and contiguous unsupplied interval.
    gross_kw: {group id: counterfactual consumption kW (96)}; backup_kw: {group id: kW served by backup (96)};
    restoration: {group id: method string} (default 'repair')."""
    recs = []
    for g in groups:
        off = ~np.asarray(supply_by_node[g.node], bool)
        for k, (s, e) in enumerate(intervals(off)):
            dur = (e - s) * 15.0
            unserved = np.asarray(gross_kw[g.id], float)[s:e]
            if backup_kw and g.id in backup_kw:
                unserved = np.clip(unserved - np.asarray(backup_kw[g.id], float)[s:e], 0, None)
            method = (restoration or {}).get(g.id, "repair")
            if e >= BLOCKS and horizon_end_open:
                method = "not restored within the simulated day"
            recs.append(dict(event_id=event_id, record_id=f"{event_id}:{g.id}:{k}", component_id=cause_component,
                             customer_group=g.id, sector=g.sector, customers=int(g.count), node=g.node,
                             start_block=int(s), end_block=int(e), start=hhmm(s), end=hhmm(e) if e < BLOCKS else "24:00",
                             duration_min=dur, type="sustained" if dur > momentary_threshold_min else "momentary",
                             cause=f"failure of {cause_component}", unserved_kwh=float(unserved.sum() * DT_H),
                             criticality=g.criticality, restoration_method=method, assumptions=list(assumptions)))
    return recs


def metrics(records, total_customers, momentary=(), critical=None):
    """Scenario metrics from interruption records (see module docstring)."""
    sus = [r for r in records if r["type"] == "sustained"]
    mom = [r for r in records if r["type"] == "momentary"] + list(momentary)
    ci = sum(r["customers"] for r in sus)
    cmin = sum(r["customers"] * r["duration_min"] for r in sus)
    distinct = {}
    for r in sus:
        distinct[r["customer_group"]] = r["customers"]
    saidi = cmin / total_customers if total_customers else 0.0
    saifi = ci / total_customers if total_customers else 0.0
    out = dict(total_customers=int(total_customers), sustained_records=len(sus), momentary_events=len(mom),
               customer_interruptions=int(ci), distinct_customers_interrupted=int(sum(distinct.values())),
               customer_hours_interrupted=cmin / 60.0, saidi_min_per_customer=saidi,
               saifi_per_customer=saifi, caidi_min=(saidi / saifi) if saifi > 0 else None,
               ens_kwh=float(sum(r["unserved_kwh"] for r in records)),
               eens_kwh=None, eens_note="not computed: no event-probability model (scenario metrics only)",
               max_restoration_min=max([r["duration_min"] for r in sus], default=0.0),
               by_sector={}, scope="scenario-level, one representative day; not annual indices")
    for r in sus:
        s = out["by_sector"].setdefault(r["sector"], dict(customers=0, customer_hours=0.0, ens_kwh=0.0))
        s["customers"] += r["customers"]
        s["customer_hours"] += r["customers"] * r["duration_min"] / 60
        s["ens_kwh"] += r["unserved_kwh"]
    if critical is not None:
        out["critical"] = critical
    return out


def critical_availability(critical_kw, supplied_mask, backup_served_kw):
    """Served share of critical demand: grid-supplied blocks are served; unsupplied blocks are served by backup."""
    c = np.asarray(critical_kw, float)
    sup = np.asarray(supplied_mask, bool)
    served = np.where(sup, c, np.minimum(c, np.asarray(backup_served_kw, float)))
    win = ~sup
    return dict(demand_kwh=float(c.sum() * DT_H), served_kwh=float(served.sum() * DT_H),
                availability_day=float(served.sum() / c.sum()) if c.sum() > 0 else 1.0,
                window_demand_kwh=float(c[win].sum() * DT_H), window_served_kwh=float(served[win].sum() * DT_H),
                availability_window=float(served[win].sum() / c[win].sum()) if c[win].sum() > 0 else None,
                unserved_critical_kwh=float((c - served).sum() * DT_H),
                blocks_with_unserved_critical=int(((c - served) > 1e-6).sum()))


def audit(records, total_customers):
    """Independent recalculation (plain Python, no shared code with metrics()) used by tools/audit_reliability.py
    and the tests: returns SAIDI, SAIFI, CAIDI, CI, CHI, ENS recomputed from the raw record fields."""
    num = den = chi = ens = 0.0
    for r in records:
        d = (r["end_block"] - r["start_block"]) * 15
        assert abs(d - r["duration_min"]) < 1e-9, r["record_id"]
        ens += r["unserved_kwh"]
        if d > 5:
            num += r["customers"] * d
            den += r["customers"]
            chi += r["customers"] * d / 60
    saidi = num / total_customers
    saifi = den / total_customers
    return dict(saidi=saidi, saifi=saifi, caidi=(saidi / saifi) if saifi else None, ci=den, chi=chi, ens=ens)
