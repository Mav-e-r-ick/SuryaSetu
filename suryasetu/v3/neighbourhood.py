"""
SuryaSetu V3.2: the residential neighbourhood as a virtual battery, coordinated at transformer level.

No new optimiser. This module reuses the Final full-site coordination LP (suryasetu.experiments.stage11e.cityopt via
experiments.fullsite.engine.scenario_inputs) for its residential part only: 11 kV feeder FDR-01 with distribution
transformers DT-01 (250 kVA, 200 homes), DT-02 (160 kVA, 128 homes) and DT-03 (100 kVA, 80 homes). Households are
MODELLED: their base load profiles are assigned from 84 real CEEW 2020 smart meters (no physical connection of those
meters to these transformers is implied), and their AC, water pump and EV are modelled devices. The facilities of the
full-site network (hospital, fertiliser plant, ...) are not part of this neighbourhood.

What changes per run:
  * participation (share of eligible homes enrolled, seeded order) and device categories;
  * customer decisions for named homes (accept / decline / no response) via the engine's decision model;
  * the rooftop PV of every cluster home follows the solar forecast of Tomorrow's reference home (the ratio of the
    scenario's P50 to the reference day's P50, per 15-minute block): a cloud scenario reaches every PV home;
  * the reference home of Tomorrow's Energy Plan is a connected household on DT-01: its planned import is a fixed
    load the coordinator must work around (and its unmanaged import is in the baseline).

Coordination objective: minimise the coincident FDR-01 peak, then procurement cost (IEX DAM day used by the Final
engine, kept internal), after the lexicographic first stage that minimises any DT / feeder overload. All DT and
feeder limits are hard constraints. Everything is SIMULATED; per-home whole-house load stays internal (privacy): only
modelled-device quantities and aggregates leave this module.
"""
from __future__ import annotations

import copy
import hashlib
import json
import threading
import time
from dataclasses import replace

import numpy as np

DT_H = 0.25
EVENING = (72, 92)
SOLAR_HOURS = (36, 68)                     # 09:00-17:00, the Final engine's daytime window
RES_DTS = ("DT-01", "DT-02", "DT-03")
REF_DT = "DT-01"
_CACHE: dict = {}
_LOCK = threading.Lock()


class NeighbourhoodUnavailable(RuntimeError):
    """The public data (CEEW meters, IEX) needed by the coordination engine is not downloaded."""


def _ctx():
    try:
        from ..experiments.fullsite import server as FS
        return FS.ctx()
    except FileNotFoundError as e:                   # data/external not downloaded
        raise NeighbourhoodUnavailable(str(e))


def _hourly(x):
    x = np.asarray(x, float)
    return np.repeat(x.reshape(24, 4).mean(1), 4)


def coordinate(participation_pct: float, devices: dict, decisions: list, pv_ratio, ref_unmanaged, ref_planned,
               objective: str = "peak_cost") -> dict:
    """Run the neighbourhood coordination; returns per-DT series and per-home modelled-device results."""
    from ..experiments.fullsite import engine as E
    from ..experiments.stage11e import cityopt as CX
    from ..v3 import cases as C
    from ..platform import balance as BAL
    key = hashlib.sha256(json.dumps(dict(p=participation_pct, d=devices, dec=decisions, r=np.round(pv_ratio, 4).tolist(),
                                         u=np.round(ref_unmanaged, 4).tolist(), pl=np.round(ref_planned, 4).tolist(),
                                         o=objective), sort_keys=True).encode()).hexdigest()
    if key in _CACHE:
        return _CACHE[key]
    ctx = _ctx()
    t0 = time.time()
    cfg = E.validate(dict(segments=dict(residential=dict(participation_pct=participation_pct, devices=devices)),
                          price="P-DAM", customer_decisions=decisions or None))
    if not decisions:
        cfg.pop("customer_decisions", None)
    inp, players, funnel, base_inv = E.scenario_inputs(ctx, cfg)
    inp.assets = []                                            # residential neighbourhood only
    players = [p for p in players if p in RES_DTS]
    ratio = np.asarray(pv_ratio, float)
    res_in = {t: replace(r, pv_kw=np.asarray(r.pv_kw, float) * ratio) for t, r in inp.res.items()}
    inp_base, inp_coord = copy.copy(inp), copy.copy(inp)
    inp_base.res = dict(res_in, **{REF_DT: replace(res_in[REF_DT], base_kw=res_in[REF_DT].base_kw + np.asarray(ref_unmanaged))})
    inp_coord.res = dict(res_in, **{REF_DT: replace(res_in[REF_DT], base_kw=res_in[REF_DT].base_kw + np.asarray(ref_planned))})
    base = CX.CityProblem(inp_base, []).solve("unmanaged")[0]
    price = ctx.prices["P-DAM"]
    if players:
        prob = CX.CityProblem(inp_coord, players, limits=ctx.lims, wear_rs_kwh=ctx.wear,
                              store_adder=E._widen_adder(base_inv))
        res, info = prob.solve(objective, price=price, peak_asset="FDR-01")
    else:
        res, info = CX.CityProblem(inp_coord, []).solve("unmanaged")[0], dict(min_violation_kwh=None, n_vars=0)
    rate = BAL.import_price(C.tariff_res(), 300.0)             # same residential ToD tariff as the reference home
    nets = ctx.inp.net.assets if isinstance(ctx.inp.net.assets, dict) else {a.asset_id: a for a in ctx.inp.net.assets}
    out = dict(players=players, funnel=funnel["residential"], solve=dict(min_violation_kwh=info.get("min_violation_kwh"),
               n_vars=info.get("n_vars"), objective=objective, solve_s=round(time.time() - t0, 2)),
               price_hourly=_hourly(price), price_basis=ctx.price_meta["P-DAM"].replace("curve internal", "hourly means shown"),
               lims={k: ctx.lims[k] for k in RES_DTS + ("FDR-01",)},
               ratings={k: dict(kva=nets[k].rated_capacity_kva, pf=nets[k].power_factor, evidence=nets[k].evidence_class)
                        for k in RES_DTS + ("FDR-01",)},
               dts={}, homes={})
    for t in RES_DTS:
        r0, r1 = ctx.inp.res[t], res_in[t]
        all_dev = r1.devices
        flex_all = sum((np.asarray(d["base_kw"], float) for d in all_dev), np.zeros(96))
        tech = sum((np.asarray(d["base_kw"], float) for d, d0 in zip(all_dev, r0.devices) if d0["available"]), np.zeros(96))
        appr = sum((np.asarray(d["base_kw"], float) for d in all_dev if d["available"]), np.zeros(96))
        comps = [c for c in res["comps"] if c["player"] == t and c.get("home") is not None]
        red = sum((np.clip(c["base"] - c["p"], 0, None) for c in comps), np.zeros(96))
        inc = sum((np.clip(c["p"] - c["base"], 0, None) for c in comps), np.zeros(96))
        dev_delta = sum((c["p"] - c["base"] for c in comps), np.zeros(96))
        unmanaged = np.asarray(base["flows"][t], float)
        coord = np.asarray(res["flows"][t], float)
        pv = np.asarray(r1.pv_kw, float)
        gross = unmanaged + pv
        ref = np.asarray(ref_unmanaged if t == REF_DT else np.zeros(96))
        out["dts"][t] = dict(
            homes=int(r0.n_homes) + (1 if t == REF_DT else 0), cluster_homes=int(r0.n_homes), pv_homes=int(r0.n_pv),
            reference_home=t == REF_DT, unmanaged=unmanaged, coordinated=coord, pv=pv, gross=gross,
            essential=gross - flex_all - ref, flexible=flex_all, technical=tech, approved=appr, scheduled=red,
            absorbed=inc, device_delta=dev_delta,
            scheduled_by_kind={k: sum((np.clip(c["base"] - c["p"], 0, None) for c in comps if c["kind"] == k), np.zeros(96))
                               for k in ("ac", "pump", "ev")},
            reference_home_import=dict(unmanaged=np.asarray(ref_unmanaged), planned=np.asarray(ref_planned)) if t == REF_DT else None,
            enrolled_homes=len({d["home"] for d in all_dev if d["available"]}),
            enrolled_devices=sum(1 for d in all_dev if d["available"]),
            eligible_homes=len({d["home"] for d, d0 in zip(all_dev, r0.devices) if d0["available"]}),
            devices_by_kind={k: dict(eligible=sum(1 for d0 in r0.devices if d0["kind"] == k and d0["available"]),
                                     enrolled=sum(1 for d in all_dev if d["kind"] == k and d["available"]),
                                     dispatched=sum(1 for c in comps if c["kind"] == k and np.abs(c["p"] - c["base"]).sum() > 1e-3))
                             for k in ("ac", "pump", "ev")},
            comfort_warm_k_hours=float(sum(c.get("warm_k_hours", 0) or 0 for c in comps if c["kind"] == "ac")))
        homes = {}
        for d, d0 in zip(all_dev, r0.devices):
            h = homes.setdefault(d["home"], dict(home=int(d["home"]), devices=[], enrolled=False))
            c = next((x for x in comps if x["home"] == d["home"] and x["kind"] == d["kind"]), None)
            p = np.asarray(c["p"], float) if c is not None else np.asarray(d["base_kw"], float)
            b = np.asarray(d["base_kw"], float)
            h["enrolled"] = h["enrolled"] or bool(d["available"])
            h["devices"].append(dict(kind=d["kind"], eligible=bool(d0["available"]), enrolled=bool(d["available"]),
                                     dispatched=c is not None and bool(np.abs(p - b).sum() > 1e-3),
                                     evening_kwh_moved=float((b - p)[EVENING[0]:EVENING[1]].sum() * DT_H),
                                     solar_hours_kwh_added=float((p - b)[SOLAR_HOURS[0]:SOLAR_HOURS[1]].clip(0).sum() * DT_H),
                                     energy_change_kwh=float((p - b).sum() * DT_H),
                                     bill_change_rs=float(((p - b) * rate).sum() * DT_H),
                                     run_windows=_windows(p > 1e-3), habitual_windows=_windows(b > 1e-3)))
        for h in homes.values():
            h["bill_change_rs"] = float(sum(x["bill_change_rs"] for x in h["devices"]))
            h["evening_kwh_moved"] = float(sum(x["evening_kwh_moved"] for x in h["devices"]))
            h["pv"] = None                                       # per-home PV and whole-house load stay internal
        out["homes"][t] = [homes[k] for k in sorted(homes)]
    head_u = np.asarray(base["flows"]["FDR-01"], float)
    head_c = np.asarray(res["flows"]["FDR-01"], float)
    out["feeder"] = dict(unmanaged=head_u, coordinated=head_c)
    out["tariff_rate"] = rate
    out["runtime_s"] = round(time.time() - t0, 2)
    with _LOCK:
        if len(_CACHE) > 24:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = out
    return out


def _windows(mask):
    out, i, m = [], 0, list(map(bool, mask))
    while i < 96:
        if m[i]:
            j = i
            while j < 96 and m[j]:
                j += 1
            out.append(f"{i // 4:02d}:{i % 4 * 15:02d}–{('24:00' if j == 96 else f'{j // 4:02d}:{j % 4 * 15:02d}')}")
            i = j
        else:
            i += 1
    return out


def eligible_homes():
    """[(dt, home)] households with at least one controllable device (for the decision editor)."""
    return [dict(dt=t, home=int(h)) for t, h in _ctx().eligible_homes]
