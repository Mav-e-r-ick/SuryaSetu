"""
City inputs for one reference day, built from the EXISTING models (read-only):

  residential  Engine 2 feeder Network (FDR-01, 408 homes): each DT's homes, own load (base - PV), PV and controllable
               devices (AC, pump, EV) with their Engine 2 parameters and baselines. Baseline reconciliation against
               Network.day() is recorded (must be ~0).
  facilities   sectors.build() of every configured asset with the day's REAL NASA POWER weather (same series as
               Engine 2); planner expectation (draw_fc / kw_fc / pv_kw_fc) is used throughout.
  unmanaged    sectors.default_schedule(expected) for every store; Engine 2 device baselines for homes.

Per-home arrays stay in memory (CEEW licence). Only aggregates leave this module.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import BLOCKS, DT_H
from . import network as NW

REF_DATE = "2020-06-20"


@dataclass
class ResDT:
    dt: str
    n_homes: int
    base_kw: np.ndarray          # sum of household non-device load (kW, 96)
    pv_kw: np.ndarray            # sum of rooftop PV generation (kW >= 0, 96)
    devices: list                # dicts: kind, home(int), p_max, base_kw, params, available
    n_pv: int
    own_by_home: np.ndarray      # (homes, 96) IN MEMORY ONLY


@dataclass
class CityInputs:
    date: str
    res: dict                    # dt -> ResDT
    assets: list                 # sectors.Asset
    temp: np.ndarray
    irr: np.ndarray
    net: object                  # CityNetwork
    reconciliation: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)

    def asset(self, aid):
        return next(a for a in self.assets if a.id == aid)


def build(date=REF_DATE, scenario=None, rd=None, ind_tx_case="base"):
    from suryasetu import realdt as R
    from suryasetu import sectors as S
    from suryasetu.city import City
    from suryasetu.feeder import FeederConfig, Network
    from suryasetu.simulate import flatten

    rd = rd or R.load_real(verbose=False)
    city = City.load("reference_city", scenario)
    fnet = Network(FeederConfig.load(city.residential["feeder"]), rd)
    d = pd.Timestamp(date)
    fday = fnet.day(d)
    res, recon = {}, {}
    for t in fnet.cfg.transformers:
        homes, act = fnet.dt[t.id].day(d)
        devs = []
        avail_ids = {dv.household: dv for dv in fnet.devices.values() if dv.transformer == t.id}
        hids = fnet.by_tx[t.id]
        for dv in flatten(homes):
            hid = hids[int(dv.home)]
            rec = fnet.devices.get(f"{hid}/{dv.kind.upper()}")
            devs.append(dict(kind=dv.kind, home=int(dv.home), p_max=float(dv.p_max),
                             base_kw=np.asarray(dv.baseline_kw, float).copy(), params=dict(dv.params),
                             available=bool(rec.available) if rec is not None else False))
        base = np.asarray(act.base_kw, float)
        pv = np.asarray(act.solar_kw, float)
        tot = (base - pv).sum(0) + sum(x["base_kw"] for x in devs)
        recon[t.id] = float(np.abs(tot - fday.transformer[t.id]).max())
        res[t.id] = ResDT(t.id, len(homes), base.sum(0), pv.sum(0), devs, int((pv.max(1) > 0).sum()), base - pv)
    di = [str(x.date()) for x in rd.dates].index(str(d.date()))
    temp, irr = np.asarray(rd.temp[di], float), np.asarray(rd.irr[di], float)
    assets = [S.build(a, temp, irr, a["seed"]) for a in city.assets]
    counts = {k: v.n_homes for k, v in res.items()}
    net = NW.build(scenario=scenario, ind_tx_case=ind_tx_case, residential_counts=counts)
    head_recon = float(np.abs(sum(fday.transformer.values()) - fday.head).max())
    return CityInputs(str(d.date()), res, assets, temp, irr, net,
                      dict(dt_baseline_vs_engine2_max_abs_kw=recon, head_vs_dt_sum_max_abs_kw=head_recon,
                           engine2_balance_residual_kw=fday.balance_residual_kw()),
                      dict(feeder=city.residential["feeder"], scenario=scenario, weather="NASA POWER (REAL)",
                           households="84 CEEW UP meters (REAL, repeated)", devices="MODELLED (Engine 2)"))


def component_leaf(asset, comp_name, kind=None):
    """Leaf (load entity / PV / BESS connection) of one facility component."""
    if asset.id == "BESS-1":
        return "BESS-1"
    for eid, bus, comps, _ in NW.FACILITY_LOADS[asset.id]:
        if comp_name in comps or (kind == "ev" and "@ev" in comps):
            return eid
    raise KeyError(f"{asset.id}:{comp_name} has no load entity")


def unmanaged_leaves(inp):
    """Unmanaged (today's control, expected conditions) net load of every leaf, kW (96)."""
    from suryasetu import sectors as S
    leaf = {}
    add = lambda k, v: leaf.__setitem__(k, leaf.get(k, np.zeros(BLOCKS)) + np.asarray(v, float))
    for t, r in inp.res.items():
        add(f"{t}-HOMES", r.base_kw + sum(x["base_kw"] for x in r.devices))
        add(f"{t}-PV", -r.pv_kw)
    for a in inp.assets:
        for f in a.fixed:
            add(component_leaf(a, f.name), f.kw_fc)
        for s in a.stores:
            p = S.default_schedule(s, realised=False)[0]
            add(component_leaf(a, s.name, s.kind), p)
        if a.pv_kw_fc is not None:
            add(f"{a.id}-PV", -a.pv_kw_fc)
    return leaf
