"""
Stage 14 counterfactual experiments on the representative transformer (84 unique CEEW meters, no repeats).

The household devices are the Engine 2 models used everywhere else (AC-like load and a pump / geyser "burst"
component split from each whole-home reading by the existing heuristic); EVs and PV are absent from the 2020 meters and
are added only in the EV experiment (MODELLED). The optimiser is the Stage 13 FeasibleProblem (network first, then
minimum energy, then cost) on the same CityProblem formulation; no second optimiser is built. The only rated asset is
the representative transformer at its ASSUMED rating (100 kVA x 0.8 = 80 kW).

Every alternative schedule is a COUNTERFACTUAL SIMULATION: nothing here happened on any real transformer.
"""
from __future__ import annotations

import copy

import numpy as np
import pandas as pd

from suryasetu.experiments.stage11e import cityopt as CX
from suryasetu.experiments.stage11e import inputs as IN
from suryasetu.experiments.stage11e import network as NW
from suryasetu.experiments.stage13 import feasible as FS

from . import data as D
from . import reconstruct as RC

DT = "DT-01"            # slot name required by the CityProblem player list; NOT a physical transformer
DAYS = ("2020-06-19", "2020-07-17")   # heatwave demo day (stress set) and the day of the 2020 aggregate peak
LIMIT_KW = RC.ASSUMED["rating_kva"] * RC.ASSUMED["power_factor"]
EVE, DAYW = (72, 92), (36, 68)
EF_AVG = 0.710

SCENARIOS = [
    ("A", "Historical baseline", dict(enrolment=0.0)),
    ("B", "Household pump / geyser shifting", dict(flex_ac=False, flex_pump=True)),
    ("C", "Geyser shifting (separately)", None),
    ("D", "Eligible AC scheduling", dict(flex_ac=True, flex_pump=False)),
    ("E", "EV charging schedule (EVs ADDED, modelled)", dict(ev_share=0.15, flex_ac=False, flex_pump=False)),
    ("F", "Combined residential flexibility", dict(flex_ac=True, flex_pump=True)),
    ("G", "Partial participation (40 % of homes)", dict(flex_ac=True, flex_pump=True, enrolment=0.4)),
    ("H", "Zero customer response", "R0"),
    ("I", "Late equipment operation (F accepted, run 23:00-24:00)", "LATER"),
    ("J", "Flexibility with BESS", None),
]
NOT_MODELLED = {
    "C": "The meters give no appliance-level data. The existing heuristic splits short high spikes into ONE "
         "'pump / geyser' component (50 % of spikes assumed shiftable), so geyser shifting cannot be separated "
         "from pump shifting: see B.",
    "J": "No storage exists at this representative transformer in any dataset. Adding one would be a further "
         "assumption on top of an assumed transformer; Stage 13 already shows BESS-1 cannot relieve a residential "
         "feeder it does not sit under. NOT MODELLED here.",
}


def feeder_cfg(**scen):
    s = dict(n_homes=84, assignment="cycle", ev_share=0.0, pv_share=0.0, enrolment=1.0, flex_ac=True,
             flex_pump=True, rating_kva=RC.ASSUMED["rating_kva"], power_factor=RC.ASSUMED["power_factor"])
    s.update(scen)
    return dict(name="stage14_representative", description="Stage 14 representative transformer (assumed)",
                feeder=dict(id="FDR-REP", head_capacity_kva=1000.0),
                branches=[dict(id="BR-REP", parent="FDR-REP")],
                transformers=[dict(id=DT, branch="BR-REP", rating_kva=s.pop("rating_kva"),
                                   power_factor=s.pop("power_factor"), scenario=s,
                                   description="REP-84: 84 unique CEEW meters, assumed 100 kVA")],
                meter_policy="shared", meter_seed=4400,
                data_label="REPRESENTATIVE: real household meters (each once), assumed transformer")


def inputs(rd, date, **scen):
    """CityInputs holding only the representative transformer (no facilities)."""
    from suryasetu.feeder import FeederConfig, Network
    fnet = Network(FeederConfig.from_dict(feeder_cfg(**scen)), rd)
    d = pd.Timestamp(date)
    homes, act = fnet.dt[DT].day(d)
    from suryasetu.simulate import flatten
    hids = fnet.by_tx[DT]
    devs = []
    for dv in flatten(homes):
        rec = fnet.devices.get(f"{hids[int(dv.home)]}/{dv.kind.upper()}")
        devs.append(dict(kind=dv.kind, home=int(dv.home), p_max=float(dv.p_max),
                         base_kw=np.asarray(dv.baseline_kw, float).copy(), params=dict(dv.params),
                         available=bool(rec.available) if rec is not None else False))
    base = np.asarray(act.base_kw, float)
    pv = np.asarray(act.solar_kw, float)
    res = {DT: IN.ResDT(DT, len(homes), base.sum(0), pv.sum(0), devs, int((pv.max(1) > 0).sum()), base - pv)}
    fday = fnet.day(d)
    tot = (base - pv).sum(0) + sum(x["base_kw"] for x in devs)
    di = [str(x.date()) for x in rd.dates].index(str(d.date()))
    net = NW.build()
    inp = IN.CityInputs(str(d.date()), res, [], np.asarray(rd.temp[di], float), np.asarray(rd.irr[di], float), net,
                        dict(dt_vs_engine2_max_abs_kw=float(np.abs(tot - fday.transformer[DT]).max())),
                        dict(households="84 CEEW meters, each once (REAL)", devices="MODELLED (Engine 2)"))
    return inp, fnet


def solve(inp, price):
    lims = {DT: LIMIT_KW}
    players = [DT] if any(d["available"] for d in inp.res[DT].devices) else []
    base = CX.CityProblem(inp, [], limits=lims).solve("unmanaged")[0]
    if not players:
        return base, base, dict(min_violation_kwh=None)
    pr = FS.FeasibleProblem(inp, players, limits=lims)
    res, info = pr.solve_feasible(price, energy_allowance_kwh=1.0)
    return base, res, info


def _late(res, base):
    """Late operation: the added (positive) change of every household device is moved to 23:00-24:00."""
    leaf = np.asarray(base["leaf"][f"{DT}-HOMES"], float).copy()
    for c in res["comps"]:
        d = np.asarray(c["p"], float) - np.asarray(c["base"], float)
        pos = np.clip(d, 0, None)
        x = d - pos
        x[92:96] += pos.sum() / 4
        leaf += x
    return leaf


def summary(x, base_x, price, intensity, recorded=None):
    k = lambda v: float(np.asarray(v).sum() * D.DT_H)
    dx = x - base_x
    out = dict(evening_peak_kw=float(x[EVE[0]:EVE[1]].max()), whole_day_peak_kw=float(x.max()),
               daytime_peak_kw=float(x[DAYW[0]:DAYW[1]].max()),
               energy_kwh=k(x), shifted_kwh=min(k(np.clip(dx, 0, None)), k(np.clip(-dx, 0, None))),
               evening_removed_kwh=-k(np.clip(dx[EVE[0]:EVE[1]], None, 0)),
               additional_energy_kwh=k(dx),
               max_loading_pct=float(100 * np.abs(x).max() / LIMIT_KW),
               overload_kwh=k(np.clip(np.abs(x) - LIMIT_KW, 0, None)),
               intervals_over_limit=int((np.abs(x) > LIMIT_KW + 1e-3).sum()),
               procurement_cost_rs=float((x * price).sum() * D.DT_H),
               procurement_change_rs=float((dx * price).sum() * D.DT_H),
               co2_change_kg_average=float(k(dx) * EF_AVG),
               co2_change_kg_time_specific=float((dx * intensity).sum() * D.DT_H) if intensity is not None else None,
               hourly_kw=[round(float(np.mean(x[h * 4:(h + 1) * 4])), 2) for h in range(24)])
    if recorded is not None:
        out["recorded_vs_modelled_baseline_kwh"] = k(base_x) - k(recorded)
    return out


def run(rd=None):
    from suryasetu import gridfeeds as GF
    from suryasetu import realdt as R
    rd = rd or R.load_real(verbose=False)
    M = RC.matrices()
    agg = RC.aggregate(M)
    out = {}
    for date in DAYS:
        d = pd.Timestamp(date)
        price = np.asarray(rd.prices_latest[d.date()], float)
        try:
            intensity = np.asarray(GF.intensity_for(d.month, d.day), float)
        except Exception:                                   # noqa: BLE001
            intensity = None
        di = int((d - pd.Timestamp(D.YEAR, 1, 1)).days)
        recorded = agg["p_kw"][di]
        rows, cache = {}, {}
        for code, name, sc in SCENARIOS:
            if sc is None:
                rows[code] = dict(code=code, name=name, status="NOT MODELLED", reason=NOT_MODELLED[code])
                continue
            if isinstance(sc, str):
                base, res, info = cache["F"]
                bx = np.asarray(base["flows"][DT], float)
                if sc == "R0":
                    x = bx.copy()
                else:
                    x = _late(res, base)
                    x = NW.aggregate(cache["F_inp"].net, dict(base["leaf"], **{f"{DT}-HOMES": x}))[DT]
                rows[code] = dict(code=code, name=name, label="COUNTERFACTUAL SIMULATION (non-delivery of F)",
                                  baseline=summary(bx, bx, price, intensity, recorded),
                                  scenario=summary(np.asarray(x, float), bx, price, intensity))
                continue
            inp, fnet = inputs(rd, date, **sc)
            base, res, info = solve(inp, price)
            if code == "F":
                cache["F"], cache["F_inp"] = (base, res, info), inp
            bx, x = np.asarray(base["flows"][DT], float), np.asarray(res["flows"][DT], float)
            n_dev = {k: sum(1 for v in inp.res[DT].devices if v["kind"] == k and v["available"]) for k in
                     ("ac", "pump", "ev")}
            rows[code] = dict(code=code, name=name,
                              label="HISTORICAL BASELINE (modelled from recorded meters)" if code == "A"
                              else "COUNTERFACTUAL SIMULATION",
                              enrolled_devices=n_dev, min_violation_kwh=info.get("min_violation_kwh"),
                              engine2_reconciliation_kw=inp.reconciliation["dt_vs_engine2_max_abs_kw"],
                              baseline=summary(bx, bx, price, intensity, recorded),
                              scenario=summary(x, bx, price, intensity),
                              plan_status=("FEASIBLE" if (info.get("min_violation_kwh") or 0) <= 1e-3 and
                                           float(np.abs(x).max()) <= LIMIT_KW + 1e-3 else "NO FEASIBLE PLAN"))
        out[date] = dict(recorded_aggregate_kw_hourly=[round(float(np.mean(recorded[h * 4:(h + 1) * 4])), 2)
                                                       for h in range(24)],
                         recorded_energy_kwh=float(recorded.sum() * D.DT_H),
                         recorded_peak_kw=float(recorded.max()),
                         price_basis="IEX DAM, same calendar date in 2025 (non-contemporaneous)",
                         carbon_basis="average factor CEA 0.710 t/MWh and Grid-India 15-min mix for the same calendar "
                                      "date (2025-26; average generation-mix, NOT marginal)",
                         scenarios=rows)
    return dict(transformer=dict(id="REP-84 (representative; slot DT-01 in the optimiser)",
                                 households="84 unique CEEW meters, each once (no repeats)",
                                 rating=RC.ASSUMED, limit_kw=LIMIT_KW),
                days=out, label="COUNTERFACTUAL SIMULATIONS — no intervention took place")
