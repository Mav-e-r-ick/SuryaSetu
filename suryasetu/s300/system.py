"""
SLDC system view helpers: demand uncertainty, net load, an explicitly modelled supply-portfolio scenario and scenario
comparison, all on the Surya Nagar 300 aggregate (GRID-001).

There is no real state or generator data in the Surya300 package. The supply portfolio is a labelled ASSUMED scenario:
  must-run / contracted block (flat MW) + utility-scale solar contract (MWp x the package's simulated yield)
  + balancing thermal requirement = residual net load (never below its assumed technical minimum).
It estimates how coordinated distributed demand could change the residual thermal requirement and the evening ramp.
It is not generator dispatch, not a measurement and not a claim of thermal generation reduction.
"""
from __future__ import annotations

import numpy as np

from . import provider as PR
from . import service as SV

SUPPLY_DEFAULTS = dict(must_run_mw=9.0, utility_solar_mwp=12.0, thermal_min_mw=4.0)
SUPPLY_LABELS = dict(must_run_mw="Must-run / contracted block (MW, flat)",
                     utility_solar_mwp="Utility-scale solar contract (MWp, package yield)",
                     thermal_min_mw="Balancing thermal technical minimum (MW)")
COMPARE = [("Unmanaged baseline", None), ("Reference scenario (stored-equivalent)", {}), ("Plant opted out", {"plant": False}),
           ("All customers override", {"scenario": "override"}), ("Low solar stress", {"scenario": "low_solar"})]


def supply(run, date: str, assumptions: dict | None = None) -> dict:
    P = PR.get()
    a = dict(SUPPLY_DEFAULTS)
    for k, v in (assumptions or {}).items():
        if k not in a:
            raise ValueError(f"unknown supply assumption {k}")
        v = float(v)
        if not 0 <= v <= 200:
            raise ValueError(f"{k} must be between 0 and 200")
        a[k] = v
    sl = SV._di(run, date)
    g = run.node_ids.index("GRID-001")
    base = run.node["baseline_kw"][sl, g] / 1000
    coord = run.node["coordinated_kw"][sl, g] / 1000
    yld = P.weather().yield_kw_kwp.to_numpy()[sl]
    usolar = yld * a["utility_solar_mwp"]

    def thermal(load):
        resid = load - a["must_run_mw"] - usolar
        th = np.maximum(resid, a["thermal_min_mw"])
        surplus = np.maximum(a["thermal_min_mw"] - resid, 0)
        hourly = th.reshape(24, 4).mean(1)
        ev = hourly[15:21]
        return dict(mw=th, surplus=surplus, mwh=float(th.sum() / 4), peak=float(th.max()),
                    evening_ramp_mw_per_h=float(np.max(np.diff(ev))) if len(ev) > 1 else 0.0,
                    ramp_16_20=float(hourly[19] - hourly[15]), surplus_mwh=float(surplus.sum() / 4))
    tb, tc = thermal(base), thermal(coord)
    gross_fc = run.site["gross_forecast"][sl].sum(1) / 1000
    pv_fc = run.site["pv_forecast"][sl].sum(1) / 1000
    return dict(run_id=run.run_id, date=date, ts=[f"{b // 4:02d}:{b % 4 * 15:02d}" for b in range(96)],
                assumptions=[dict(key=k, label=SUPPLY_LABELS[k], value=a[k], default=SUPPLY_DEFAULTS[k], changed=a[k] != SUPPLY_DEFAULTS[k])
                             for k in a],
                demand_unmanaged_mw=SV.r(base, 4), demand_coordinated_mw=SV.r(coord, 4),
                distributed_solar_mw=SV.r(run.node["solar_kw"][sl, g] / 1000, 4),
                demand_forecast_d50_mw=SV.r(gross_fc, 4), demand_forecast_d10_mw=SV.r(gross_fc * .78, 4),
                demand_forecast_d90_mw=SV.r(gross_fc * 1.22, 4), net_load_forecast_mw=SV.r(gross_fc - pv_fc, 4),
                must_run_mw=SV.r(np.full(96, a["must_run_mw"]), 3), utility_solar_mw=SV.r(usolar, 4),
                thermal_unmanaged_mw=SV.r(tb["mw"], 4), thermal_coordinated_mw=SV.r(tc["mw"], 4),
                summary=dict(thermal_mwh_unmanaged=round(tb["mwh"], 3), thermal_mwh_coordinated=round(tc["mwh"], 3),
                             thermal_peak_mw_unmanaged=round(tb["peak"], 3), thermal_peak_mw_coordinated=round(tc["peak"], 3),
                             evening_ramp_16_20_mw_unmanaged=round(tb["ramp_16_20"], 3), evening_ramp_16_20_mw_coordinated=round(tc["ramp_16_20"], 3),
                             max_hourly_ramp_15_21_mw_unmanaged=round(tb["evening_ramp_mw_per_h"], 3),
                             max_hourly_ramp_15_21_mw_coordinated=round(tc["evening_ramp_mw_per_h"], 3),
                             surplus_mwh_unmanaged=round(tb["surplus_mwh"], 3), surplus_mwh_coordinated=round(tc["surplus_mwh"], 3)),
                bands_note="Demand bands are the sum of site d10/d90 (uncalibrated ±22 %); summing site bands overstates the "
                           "aggregate spread. Not a calibrated system forecast interval.",
                evidence="ASSUMED supply portfolio on SIMULATED demand of a HYPOTHETICAL network. Estimated residual requirement "
                         "only: no generator, no dispatch instruction and no measured generation.")


def compare(run, date: str) -> dict:
    """Same date across scenarios: unmanaged, reference, plant out, all-override, low solar and the active run."""
    sl = SV._di(run, date)
    rows = []
    for label, params in COMPARE + [("Active run", "active")]:
        r = run if params == "active" else SV.compute(params) if params is not None else run
        g = r.node_ids.index("GRID-001")
        key = "baseline_kw" if params is None else "coordinated_kw"
        x = r.node[key][sl, g]
        hourly = x.reshape(24, 4).mean(1)
        e = SV.finance(r)
        rows.append(dict(scenario=label, run_id=None if params is None else r.run_id, kind="unmanaged (computed from the active run)" if params is None
                         else "live execution", peak_kw=round(float(x.max()), 1), evening_peak_kw=round(float(x[68:88].max()), 1),
                         evening_mwh=round(float(x[68:88].sum() / 4000), 3), ramp_16_20_kw=round(float(hourly[19] - hourly[15]), 1),
                         moved_kwh_day=round(float(r.node["delivered_kw"][sl, g].sum() / 4), 1) if params is not None else 0.0,
                         discom_net_28d=e["discom_explained"]["net_cash_28_days"] if params is not None else None))
    return dict(date=date, active_run_id=run.run_id, rows=rows,
                note="Each row is executed by the engine on the same inputs (cached). The unmanaged row is the no-coordination "
                     "load of the active run.")


# ------------------------------------------------------------------------------------- DISCOM helpers
def discom_flex(run, date: str | None) -> dict:
    """Flexibility management: stages by bank and feeder, by hour for one day, opt-outs and decisions."""
    M = run.model
    sl = SV._days(run, date)
    N = run.node
    rows = []
    for i, n in enumerate(run.node_ids):
        lvl = run.ratings.level.iloc[i]
        if lvl not in ("bank", "feeder"):
            continue
        rows.append(dict(node_id=n, level=lvl, parent_id=M.parent[n],
                         available_kwh=round(float(N["technical_kw"][sl, i].sum() / 4), 1),
                         recommended_kwh=round(float(N["selected_kw"][sl, i].sum() / 4), 1),
                         approved_kwh=round(float(N["approved_kw"][sl, i].sum() / 4), 1),
                         scheduled_kwh=round(float(N["scheduled_kw"][sl, i].sum() / 4), 1),
                         simulated_shifted_kwh=round(float(N["delivered_kw"][sl, i].sum() / 4), 1),
                         max_loading=round(float(N["loading"][sl, i].max()), 4)))
    hourly = None
    if date:
        banks = [i for i, n in enumerate(run.node_ids) if n.startswith("BANK-")]
        hourly = dict(node_ids=[run.node_ids[i] for i in banks], hours=list(range(24)),
                      scheduled_kw=[SV.r(N["scheduled_kw"][sl, i].reshape(24, 4).mean(1), 2) for i in banks],
                      shifted_kw=[SV.r(N["delivered_kw"][sl, i].reshape(24, 4).mean(1), 2) for i in banks],
                      rebound_kw=[SV.r(N["rebound_kw"][sl, i].reshape(24, 4).mean(1), 2) for i in banks])
    p = run.params
    decs = getattr(run, "decisions", [])
    g = run.node_ids.index("GRID-001")
    tot = {k: round(float(N[c][sl, g].sum() / 4), 1) for k, c in (("available", "technical_kw"), ("recommended", "selected_kw"),
                                                                    ("approved", "approved_kw"), ("scheduled", "scheduled_kw"),
                                                                    ("simulated_shifted", "delivered_kw"), ("rebound", "rebound_kw"))}
    return dict(run_id=run.run_id, date=date or "all", totals=tot, nodes=rows, hourly=hourly,
                opt_outs=p.opt_out, unavailable=p.unavailable, plant_participation=p.plant,
                decisions=[dict(site=x["site"], date=x["date"], action=x["action"], status=x["status"], reason=x["reason"]) for x in decs],
                rejected=[x for x in decs if x["status"] == "Rejected"], infeasible=[x for x in decs if x["status"] == "Infeasible"],
                labels=dict(scheduled="Scheduled in simulation (not a command)", simulated_shifted="Simulated shifted energy (not physically delivered)",
                            verified="Verified physical delivery: unavailable"))


def discom_demand(run, date: str) -> dict:
    """Demand and procurement context for one day: forecast, solar, export, net grid demand, peak exposure."""
    M = run.model
    sl = SV._di(run, date)
    g = run.node_ids.index("GRID-001")
    S = run.site
    gross = S["gross_forecast"][sl].sum(1)
    pvf = S["pv_forecast"][sl].sum(1)
    export = (-S["p1"][sl]).clip(0).sum(1)
    export0 = (-S["p0"][sl]).clip(0).sum(1)
    base, coord = run.node["baseline_kw"][sl, g], run.node["coordinated_kw"][sl, g]
    F = run.fin_assumptions
    hrs = np.arange(96) / 4
    peak = (hrs >= 17) & (hrs < 22)

    def exposure(x):
        e_pk = float(x[peak].clip(0).sum() / 4)
        e_off = float(x[~peak].clip(0).sum() / 4)
        return dict(peak_kwh=round(e_pk, 1), other_kwh=round(e_off, 1),
                    proxy_cost_inr=round(e_pk * F["procurement_peak_inr_kwh"] + e_off * F["procurement_offpeak_inr_kwh"], 0))
    return dict(run_id=run.run_id, date=date, ts=[f"{b // 4:02d}:{b % 4 * 15:02d}" for b in range(96)],
                demand_forecast_d50_kw=SV.r(gross, 1), demand_forecast_d10_kw=SV.r(gross * .78, 1), demand_forecast_d90_kw=SV.r(gross * 1.22, 1),
                demand_actual_kw=SV.r(S["demand"][sl].sum(1), 1), solar_forecast_kw=SV.r(pvf, 1), solar_kw=SV.r(run.node["solar_kw"][sl, g], 1),
                export_kw=SV.r(export, 1), export_unmanaged_kw=SV.r(export0, 1), net_unmanaged_kw=SV.r(base, 1), net_coordinated_kw=SV.r(coord, 1),
                exposure=dict(unmanaged=exposure(base), coordinated=exposure(coord)),
                procurement=dict(peak_inr_kwh=F["procurement_peak_inr_kwh"], offpeak_inr_kwh=F["procurement_offpeak_inr_kwh"],
                                 peak_window="17:00–22:00 (assumed tariff peak)",
                                 note="Procurement values are the package's ASSUMED proxy (8 / 3 ₹/kWh), not exchange prices or PPA costs."),
                evidence="SIMULATED on hypothetical data. DISCOM procurement context only; not SLDC generation dispatch.")
