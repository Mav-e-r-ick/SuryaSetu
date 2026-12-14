"""
City PoC (Workstreams D/E): city-wide orchestration pipeline, five-way comparison and measurement.

    city network and sector inputs -> demand and generation profiles -> forecast / scenario inputs
    -> network constraint identification -> eligible flexibility identification -> sector / customer constraint
    checking -> coordination -> simulated execution -> measurement -> results and residual-constraint reporting

Methods, on identical inputs and seeds (the residential part is Engine 2, unchanged, through city_adapter):
  1 unmanaged              sectors: today's controls          residential: baseline
  2 tariff                 sectors: own-bill ToD optimisation residential: tariff_diverse (Stage 2)
  3 static                 sectors: fixed peak-window rule    residential: static_guarded (Stage 2)
  4 residential_coord      sectors: today's controls          residential: coordinated (FDR-01 limits only)
  5 multi_sector           sectors: city LP over every node   residential: coordinated + the capacity the parent
                                                                            nodes leave after the planned sector loads
Every limit is checked on REALISED loads (simulated physics), never on planner output. Labels: residential REAL
meters (repeated) / MODELLED devices / SYNTHETIC feeder; everything else SYNTHETIC / ASSUMED; weather REAL (NASA
POWER, same series as Engine 2). Active power only.
"""
from __future__ import annotations

import hashlib
import json
import time

import numpy as np
import pandas as pd

from . import city_opt as CO
from . import sectors as S
from .city import City, FlexRegistry
from .city_adapter import ResidentialFeederAdapter
from .config import BLOCKS, DT_H

METHODS = ("unmanaged", "tariff", "static", "residential_coord", "multi_sector")
RES_MODE = dict(unmanaged="baseline", tariff="tariff_diverse", static="static_guarded",
                residential_coord="coordinated", multi_sector="coordinated_parent")
SEC_MODE = dict(unmanaged="unmanaged", tariff="tariff", static="static", residential_coord="unmanaged",
                multi_sector="coordinated")


def hhmm(b):
    return f"{int(b) // 4:02d}:{int(b) % 4 * 15:02d}"


def node_metrics(series, limit_kw):
    s = np.asarray(series, float)
    a = np.abs(s)
    m = dict(peak_kw=float(s.max()), min_kw=float(s.min()), peak_time=hhmm(int(s.argmax())),
             energy_kwh=float(s.sum() * DT_H))
    if limit_kw is not None:
        over = np.clip(a - limit_kw, 0, None)
        m.update(limit_kw=float(limit_kw), max_loading_pct=float(a.max() / limit_kw * 100),
                 overload_kwh=float(over.sum() * DT_H), overload_hours=float((over > 1e-6).sum() * DT_H),
                 residual_max_kw=float(over.max()), binding=bool((over > 1e-6).any()))
    return m


def _r(x, k=3):
    return [round(float(v), k) for v in np.asarray(x, float)]


class CityRun:
    """One scenario of the reference city on one date."""

    def __init__(self, city_name, scenario, rd, log=print):
        self.city = City.load(city_name, scenario)
        self.sc = self.city.scenario
        self.date = self.sc["date"]
        self.rd = rd
        self.log = log
        di = [str(x.date()) for x in rd.dates].index(self.date)
        self.temp, self.irr = np.asarray(rd.temp[di], float), np.asarray(rd.irr[di], float)
        self.assets = [S.build(a, self.temp, self.irr, a["seed"]) for a in self.city.assets]
        self.adapter = ResidentialFeederAdapter(self.city.residential["feeder"], rd)
        self.rnode = self.city.residential["node"]

    # ------------------------------------------------------------------ internal limits of the Engine 2 feeder
    def feeder_limits(self):
        cfg = self.adapter.cfg
        out = {f"{cfg.feeder.id}:head": (cfg.head_limit_kw(), [t.id for t in cfg.transformers])}
        for b in cfg.branches:
            if b.limit_kw() is not None:
                out[f"{cfg.feeder.id}:{b.id}"] = (b.limit_kw(), list(cfg.transformers_under(b.id)))
        for t in cfg.transformers:
            out[f"{cfg.feeder.id}:{t.id}"] = (t.rating_kva * t.power_factor * t.capacity_limit_pu, [t.id])
        return out

    def node_series(self, sector_nets, res_tx, feeder_internal=True):
        """Realised (or expected) active power through every city node and every FDR-01 limit."""
        c = self.city
        res_head = sum(res_tx.values())
        out = {}
        for n in c.nodes.values():
            if n.type in ("grid", "residential_feeder"):
                continue
            s = sum((sector_nets[a] for a in c.assets_under(n.id)), np.zeros(BLOCKS))
            if c.residential_under(n.id):
                s = s + res_head
            out[n.id] = (s, n.limit_kw, n.type)
        for name, (lim, tids) in (self.feeder_limits().items() if feeder_internal else ()):
            out[name] = (sum(res_tx[t] for t in tids), lim, "engine2_feeder")
        tot = sum(sector_nets.values()) + res_head
        out["GRID-33"] = (tot, None, "grid")
        return out

    # ------------------------------------------------------------------ the pipeline
    def run(self, methods=METHODS):
        c, A = self.city, self.assets
        t_all = time.time()
        tariff = c.tariff
        # 1-3: profiles and forecasts (expected conditions; data before the day for the residential forecast)
        res_fc = self.adapter.forecast_head(self.date)
        exp_un = {a.id: CO.unmanaged(a, realised=False)[1] for a in A}
        fc_nodes = self.node_series(exp_un, {"_fc": res_fc}, feeder_internal=False)
        fl = self.feeder_limits()
        # 4: network constraint identification (forecast)
        constraints = []
        for nid, (s, lim, typ) in fc_nodes.items():
            if lim is None or typ == "engine2_feeder":
                continue
            m = node_metrics(s, lim)
            if m["binding"]:
                constraints.append(dict(node=nid, type=typ, forecast_peak_kw=m["peak_kw"], limit_kw=lim,
                                        forecast_peak_time=m["peak_time"], forecast_overload_kwh=m["overload_kwh"]))
        fh = node_metrics(res_fc, fl[f"{self.adapter.cfg.feeder.id}:head"][0])
        if fh["binding"]:
            constraints.append(dict(node=f"{self.adapter.cfg.feeder.id}:head", type="engine2_feeder",
                                    forecast_peak_kw=fh["peak_kw"], limit_kw=fh["limit_kw"],
                                    forecast_peak_time=fh["peak_time"], forecast_overload_kwh=fh["overload_kwh"],
                                    note="residential persistence forecast (Engine 2); transformer-level limits "
                                         "are identified inside Engine 2"))
        # 5: eligible flexibility (registry)
        reg = FlexRegistry(c)
        for a in A:
            reg.add_asset(a, S.default_schedule)
        self.log(f"[{self.sc['id']}] residential baseline (Engine 2) ...")
        base = self.adapter.run(self.date, "baseline")
        enrolled_ref = np.zeros(BLOCKS)
        for (h, a_, r) in base.runs:
            enrolled_ref += r.dev_kw.sum(0)
        reg.add_residential(self.rnode, enrolled_ref, "Engine 2 household service (EV departure, AC comfort band, "
                                                      "pump/geyser readiness, overrides, consent)")
        eligibility = []
        for k in constraints:
            nid = k["node"] if k["node"] in c.nodes else self.rnode
            t = int(np.argmax(np.abs(fc_nodes[k["node"]][0]))) if k["node"] in fc_nodes else 0
            eligibility.append(dict(node=k["node"], at=hhmm(t), **reg.summary_at(nid, t)))
        # 6-9 per method
        results = {}
        res_runs = {"baseline": base}
        for m in methods:
            t0 = time.time()
            smode = SEC_MODE[m]
            bg = {self.rnode: res_fc}
            plans, pinfo = CO.plan(A, smode, tariff, city=c, background=bg)
            if smode == "unmanaged":
                ex = {a.id: CO.unmanaged(a) for a in A}
            else:
                ex = {a.id: CO.execute(a, plans[a.id]) for a in A}
            sec_net = {aid: v[1] for aid, v in ex.items()}
            parent = None
            if m == "multi_sector":
                planned = {a.id: CO.execute(a, plans[a.id], realised=False)[1] for a in A}
                parent = np.full(BLOCKS, np.inf)
                for nid in c.ancestors(self.rnode):
                    L = c.nodes[nid].limit_kw
                    if L is None:
                        continue
                    other = sum((planned[a] for a in c.assets_under(nid)), np.zeros(BLOCKS))
                    parent = np.minimum(parent, L - other)
                parent = np.clip(parent, 0.0, None)
            rmode = RES_MODE[m]
            self.log(f"[{self.sc['id']}] {m}: sectors {smode} planned in {pinfo['solve_s']:.1f}s; residential {rmode} ...")
            tighter = parent is not None and (parent < self.adapter.cfg.head_limit_kw() - 1e-9).any()
            if rmode == "coordinated_parent" and not tighter and "coordinated" in res_runs:
                rr = res_runs["coordinated"]               # no parent limit binds: identical call (Engine 2)
            elif rmode in res_runs:
                rr = res_runs[rmode]
            else:
                rr = self.adapter.run(self.date, rmode, parent_limit_kw=parent)
                res_runs[rmode] = rr
            res_tx = rr.tx_net()
            series = self.node_series(sec_net, res_tx)
            results[m] = dict(sector_mode=smode, residential_mode=rmode, plan_info=_clean(pinfo),
                              residential_parent_limit_kw=None if rr.parent_limit is None else _r(rr.parent_limit, 2),
                              nodes={k: dict(node_metrics(s, lim), type=typ, series=_r(s, 2))
                                     for k, (s, lim, typ) in series.items()},
                              sectors=self._sector_outcomes(ex, sec_net, tariff),
                              residential=dict(self.adapter.outcomes(rr, base), wall_s=round(rr.wall_s, 1),
                                               solve_s=round(rr.feeder_run.solve_s, 1) if rr.feeder_run else None,
                                               head_series=_r(rr.head_net(), 2),
                                               device_kwh_moved=float(0.5 * sum(np.abs(r.dev_kw - rb.dev_kw).sum()
                                                                                for (_, _, r), (_, _, rb) in
                                                                                zip(rr.runs, base.runs)) * DT_H)),
                              runtime_s=round(time.time() - t0, 1))
        # flexibility moved vs unmanaged, per sector
        if "unmanaged" in results:
            u = results["unmanaged"]["sectors"]
            for m, r in results.items():
                for aid, o in r["sectors"]["assets"].items():
                    o["energy_moved_kwh"] = round(0.5 * sum(abs(a - b) for a, b in zip(o["_p_flex"],
                                                                                        u["assets"][aid]["_p_flex"]))
                                                  * DT_H, 2)
            for r in results.values():
                for o in r["sectors"]["assets"].values():
                    o["_p_flex"] = _r(o["_p_flex"], 2)
        out = dict(
            city=c.to_json(), scenario=self.sc, date=self.date,
            weather=dict(source="REAL: NASA POWER (as in Engine 2)", tmax_c=float(self.temp.max()),
                         temp=_r(self.temp, 2), irr_kw_m2=_r(self.irr, 4)),
            tariff=dict(tariff, vector=_r(CO.tariff_vector(tariff), 2)),
            residential=dict(feeder=self.adapter.name, labels="households REAL (CEEW 2020 meters, repeated; ~80 % of "
                                                              "energy from copies), EV/PV/devices MODELLED, feeder SYNTHETIC",
                             forecast_head_kw=_r(res_fc, 2), limits={k: v[0] for k, v in fl.items()}),
            forecast_constraints=constraints, flexibility_eligibility=eligibility, registry=reg.to_json(),
            forecast_nodes={k: dict(series=_r(v[0], 2), limit_kw=v[1], type=v[2]) for k, v in fc_nodes.items()},
            pv_kw={a.id: _r(a.pv_kw, 2) for a in A if a.pv_kw is not None},
            infeasible_requirements=[x for a in A for x in a.infeasible],
            methods=results, wall_s=round(time.time() - t_all, 1),
            labels=dict(sectors="SYNTHETIC / ASSUMED", weather="REAL (NASA POWER)", physics="active power only",
                        tariff="ASSUMED"))
        out["residual_constraints"] = [dict(method=m, node=k, overload_kwh=round(v["overload_kwh"], 2),
                                            overload_hours=v["overload_hours"], residual_max_kw=round(v["residual_max_kw"], 1))
                                       for m, r in results.items() for k, v in r["nodes"].items()
                                       if v.get("binding")]
        out["input_signature"] = hashlib.sha256(json.dumps(dict(city=out["city"], scenario=self.sc,
                                                                temp=out["weather"]["temp"]), sort_keys=True,
                                                           default=str).encode()).hexdigest()[:16]
        return out

    # ------------------------------------------------------------------ sector outcomes
    def _sector_outcomes(self, ex, sec_net, tariff):
        price = CO.tariff_vector(tariff)
        assets, by_sector = {}, {}
        for a in self.assets:
            st_out, net = ex[a.id]
            comps = {}
            pflex = np.zeros(BLOCKS)
            for st in a.stores:
                o = st_out[st.name]
                pflex += o["p"]
                d = dict(kind=st.kind, service=st.service, bounds_ok=o["bounds_ok"], min_margin=round(o["min_margin"], 3),
                         protect_up_kwh=round(o["protect_up_kwh"], 3), protect_down_kwh=round(o["protect_down_kwh"], 3),
                         energy_kwh=round(float(o["p"].sum() * DT_H), 2))
                if st.kind == "thermal":
                    C, sp = st.meta["capacity_kwh_per_k"], st.meta["setpoint_c"]
                    T = sp - np.asarray(o["s"]) / C
                    d.update(max_temp_c=round(float(T.max()), 2), min_temp_c=round(float(T.min()), 2),
                             warm_k_hours=round(float(np.clip(T - sp, 0, None).sum() * DT_H), 2))
                if st.kind == "ev":
                    d.update(ready=o["ready"], need_kwh=round(o["need_kwh"], 2), held_kwh=round(o["held_kwh"], 2),
                             short_kwh=round(o["short_kwh"], 3), group=st.meta["group"])
                if "requirements" in o:
                    d["requirements"] = o["requirements"]
                if "recovery" in o:
                    d["recovery"] = o["recovery"]
                if st.kind in ("tank", "buffer", "battery"):
                    d.update(start=round(st.s0, 2), end=round(o["end"], 2), unit=st.unit)
                d["p_kw"] = _r(o["p"], 1)
                if st.kind in ("battery", "tank", "thermal"):
                    d["inventory"] = _r(o["s"], 1)
                    d["inventory_order"] = None if st.order is None else [int(x) for x in st.order]
                comps[st.name] = d
            protected = [dict(name=f.name, category=f.category, energy_kwh=round(float(f.kw.sum() * DT_H), 2),
                              served_pct=100.0) for f in a.fixed if f.protected]
            evs = [v for v in comps.values() if v["kind"] == "ev"]
            o = dict(sector=a.sector, node=a.node, description=a.description, label=a.label,
                     net_kw=_r(net, 2), peak_kw=float(net.max()), energy_kwh=float(net.sum() * DT_H),
                     bill_rs=float((np.clip(net, 0, None) * price).sum() * DT_H),
                     protected_loads=protected, components=comps,
                     all_service_constraints_met=all(v["bounds_ok"] and all(r_["met"] for r_ in v.get("requirements", []))
                                                     and v.get("recovery", {}).get("met", True)
                                                     and v.get("ready", True) for v in comps.values()),
                     service_protection_kwh=round(sum(v["protect_up_kwh"] + v["protect_down_kwh"]
                                                      for v in comps.values()), 3),
                     _p_flex=pflex)
            if evs:
                o["fleet"] = dict(vehicles=len(evs), ready=sum(v["ready"] for v in evs),
                                  short_kwh=round(sum(v["short_kwh"] for v in evs), 3))
            assets[a.id] = o
            sct = by_sector.setdefault(a.sector, np.zeros(BLOCKS))
            by_sector[a.sector] = sct + net
        return dict(assets=assets, by_sector={k: _r(v, 2) for k, v in by_sector.items()})


def _clean(d):
    return {k: (v if not isinstance(v, (np.floating, np.integer)) else float(v)) for k, v in d.items()}
