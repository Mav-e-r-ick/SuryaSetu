"""
Stage 11B: run a fault scenario through the city simulation and measure the interruption.

    no-fault run of the method (cached)  ->  GridModel.restoration (masks, events, proposals)  ->  backup dispatch
    ->  sectors executed against their (pre-fault) plans with the supply masks  ->  Engine 2 re-run with the supply
    mask if any FDR-01 transformer is affected (otherwise the no-fault run is reused: identical inputs)
    ->  interruption records + scenario metrics + independent audit  ->  congestion records (separate)

Methods in Stage 11B (the seven-method comparison is Stage 11F):
  unmanaged     sectors: today's controls;  residential: Engine 2 baseline
  multi_sector  sectors: city LP plan (made before the fault, not re-planned: event-driven re-planning is 11E);
                residential: Engine 2 coordinated, which re-plans at restoration
The fault is unannounced: no plan anticipates it.
"""
from __future__ import annotations

import copy
import hashlib
import json
import time

import numpy as np

from . import city_opt as CO
from . import grid_reliability as GR
from . import reliability_metrics as RM
from . import sectors as S
from .city import City
from .city_adapter import ResidentialFeederAdapter
from .city_orch import node_metrics
from .config import BLOCKS, DT_H

METHODS = {"unmanaged": dict(sector="unmanaged", residential="baseline"),
           "multi_sector": dict(sector="coordinated", residential="coordinated")}


def _r(x, k=2):
    return [round(float(v), k) for v in np.asarray(x, float)]


class ReliabilitySim:
    def __init__(self, rd, rel_name="reference_city_reliability", log=print):
        self.rel = GR.load_config(rel_name)
        lc = self.rel["load_conditions"]
        self.city = City.load(self.rel["city"])
        self.city.residential["feeder"] = lc["feeder"]
        for nid, cap in lc.get("node_capacity_kva", {}).items():
            self.city.nodes[nid].capacity_kva = cap
        self.date = lc["date"]
        self.rd, self.log = rd, log
        di = [str(x.date()) for x in rd.dates].index(self.date)
        self.temp, self.irr = np.asarray(rd.temp[di], float), np.asarray(rd.irr[di], float)
        self.assets = [S.build(a, self.temp, self.irr, a["seed"]) for a in self.city.assets]
        self.by_id = {a.id: a for a in self.assets}
        self.adapter = ResidentialFeederAdapter(lc["feeder"], rd)
        self.fid = self.city.residential["node"]
        self._nofault = {}

    # ---------------------------------------------------------------- the method without a fault
    def nofault(self, method):
        if method in self._nofault:
            return self._nofault[method]
        m = METHODS[method]
        t0 = time.time()
        res_fc = self.adapter.forecast_head(self.date)
        plans, info = CO.plan(self.assets, m["sector"], self.city.tariff, city=self.city,
                              background={self.fid: res_fc})
        if m["sector"] == "unmanaged":
            ex = {a.id: CO.unmanaged(a) for a in self.assets}
            expected = {a.id: CO.unmanaged(a, realised=False)[1] for a in self.assets}
        else:
            ex = {a.id: CO.execute(a, plans[a.id]) for a in self.assets}
            expected = {a.id: CO.execute(a, plans[a.id], realised=False)[1] for a in self.assets}
        rr = self.adapter.run(self.date, m["residential"])
        out = dict(plans=plans, plan_info=info, exec=ex, expected=expected, res=rr, res_forecast=res_fc,
                   wall_s=time.time() - t0)
        self._nofault[method] = out
        self.log(f"no-fault {method}: {out['wall_s']:.0f}s")
        return out

    def counts(self):
        rr = self.nofault("unmanaged")["res"]
        return {t: len(h) for t, (h, _, _) in zip(rr.tx_ids, rr.runs)}

    def expected_node_kw(self, nf):
        """Expected (planned) flow through every city node: what an operator can know at switching time."""
        out = {}
        for nid in self.city.nodes:
            s = sum((nf["expected"][a] for a in self.city.assets_under(nid)), np.zeros(BLOCKS))
            if self.city.residential_under(nid):
                s = s + nf["res_forecast"]
            out[nid] = s
        return out

    def flows(self, gm, sector_net, res_tx):
        """Realised active power through every component (for congestion records)."""
        out = {}
        for cid, c in gm.comp.items():
            down = gm.downstream(cid)
            s = sum((sector_net[a.id] for a in self.assets if a.node in down), np.zeros(BLOCKS))
            s = s + sum((res_tx[t] for t in res_tx if f"{self.fid}/{t}" in down), np.zeros(BLOCKS))
            out[cid] = (s, c.limit_kw)
        return out

    # ---------------------------------------------------------------- one fault scenario
    def run(self, scen_id, method):
        t_start = time.time()
        scen = dict(self.rel["scenarios"][scen_id], id=scen_id)
        nf = self.nofault(method)
        counts = self.counts()
        gm = GR.GridModel(self.city, self.adapter.cfg, self.rel, counts)
        R = gm.restoration(scen, self.expected_node_kw(nf))
        sup = R["supply"]
        # sectors under the masks (same pre-fault plans)
        sec_exec, sec_net = {}, {}
        for a in self.assets:
            mask = sup[a.node]
            if mask.all():
                sec_exec[a.id] = nf["exec"][a.id]
            elif METHODS[method]["sector"] == "unmanaged":
                sec_exec[a.id] = CO.unmanaged(a, supply=mask)
            else:
                sec_exec[a.id] = CO.execute(a, nf["plans"][a.id], supply=mask)
            sec_net[a.id] = sec_exec[a.id][1]
        # residential: Engine 2 with the supply mask, only if an FDR-01 transformer is affected
        rmask = {t: sup[f"{self.fid}/{t}"] for t in counts}
        affected_res = any(not m.all() for m in rmask.values())
        if affected_res:
            rr = self.adapter.run(self.date, METHODS[method]["residential"],
                                  supply={t: m for t, m in rmask.items() if not m.all()})
        else:
            rr = nf["res"]
        res_tx = rr.tx_net()
        # backup for critical facilities
        backup_kw, backup_logs, momentary, critical = {}, [], [], {}
        enabled = scen.get("backup_enabled", ())
        for g in gm.groups:
            if g.criticality != "critical":
                continue
            a = self.by_id[g.ref]
            crit = sum(f.kw for f in a.fixed if f.protected)
            off = ~sup[g.node]
            bks = [b for b in gm.backup if b["node"] == g.node and b.get("serves") == "critical"]
            d = GR.dispatch_backup(bks, crit, off, enabled) if off.any() else \
                dict(served_kw=np.zeros(BLOCKS), unserved_kw=np.zeros(BLOCKS), logs=[], momentary=[])
            backup_kw[g.id] = d["served_kw"]
            backup_logs += d["logs"]
            momentary += [dict(m, customer_group=g.id) for m in d["momentary"]]
            critical[g.id] = RM.critical_availability(crit, sup[g.node], d["served_kw"])
        for b in gm.backup:                         # grid-following resources inside the affected area: stated
            if b["type"] == "battery" and b["node"] in R["trace"]["affected_nodes"] and \
                    not (b.get("grid_forming") and b.get("islanding_switch")):
                backup_logs.append(dict(id=b["id"], type="battery", island_capable=False, served_kwh=0.0,
                                        status=GR.INFEASIBLE, reason="grid-following: stops when its connection is "
                                                                     "unsupplied; cannot form an island"))
        # counterfactual consumption (same method, no fault), PV and battery excluded
        gross = {}
        for g in gm.groups:
            if g.sector == "residential":
                t = g.ref.split(":")[1]
                h, a, r = nf["res"].runs[nf["res"].tx_ids.index(t)]
                gross[g.id] = a.base_kw.sum(0) + r.dev_kw.sum(0)
            else:
                a = self.by_id[g.ref]
                ex = nf["exec"][a.id][0]
                gross[g.id] = (sum(f.kw for f in a.fixed) if a.fixed else np.zeros(BLOCKS)) + \
                    sum((ex[s.name]["p"] for s in a.stores if s.kind != "battery"), np.zeros(BLOCKS))
        # restoration method per group
        method_of = {}
        tf = R["transfer"]
        for g in gm.groups:
            if scen["event"] == "upstream_loss":
                method_of[g.id] = "upstream supply restored"
            elif tf and any(g.node in gm.downstream(n) for n in tf["picked"]):
                method_of[g.id] = f"tie transfer {tf['tie']} (switching)"
            else:
                method_of[g.id] = "repair of " + scen["component"]
        recs = RM.interruption_records(scen_id, scen["component"], gm.groups, sup, gross, backup_kw, method_of,
                                       self.rel["definitions"]["momentary_threshold_min"],
                                       assumptions=["switching, repair and backup parameters ASSUMED",
                                                    "15-minute resolution; isolation instantaneous"],
                                       horizon_end_open=R["horizon_truncated"])
        met = RM.metrics(recs, gm.total_customers(), momentary, critical)
        aud = RM.audit(recs, gm.total_customers())
        # congestion on realised loads (separate record type)
        fl = self.flows(gm, sec_net, res_tx)
        congestion = []
        for cid, (s, L) in fl.items():
            if L is None:
                continue
            m = node_metrics(s, L)
            if m["binding"]:
                congestion.append(dict(component=cid, overload_kwh=round(m["overload_kwh"], 3),
                                       overload_hours=m["overload_hours"], residual_max_kw=round(m["residual_max_kw"], 2),
                                       max_loading_pct=round(m["max_loading_pct"], 1)))
        # customer service consequences
        base_unm = self.nofault("unmanaged")["res"]
        o_f = self.adapter.outcomes(rr, base_unm)
        o_n = self.adapter.outcomes(nf["res"], base_unm)
        res_service = dict(ev_ready=o_f["ev_ready"], ev_n=o_f["ev_n"], ev_short_kwh=round(o_f["ev_short_kwh"], 3),
                           ev_short_kwh_nofault=round(o_n["ev_short_kwh"], 3),
                           ac_warm_k_hours=round(o_f["ac_warm_k_hours"], 2),
                           ac_warm_k_hours_nofault=round(o_n["ac_warm_k_hours"], 2),
                           outage={t: {k: (round(v, 3) if isinstance(v, float) else v)
                                       for k, v in getattr(r, "outage", {}).items() if not isinstance(v, list)}
                                   for t, (_, _, r) in zip(rr.tx_ids, rr.runs) if hasattr(r, "outage")},
                           engine2_rerun=affected_res)
        sec_service = {}
        for a in self.assets:
            ex, ex0 = sec_exec[a.id][0], nf["exec"][a.id][0]
            comp = {}
            for st in a.stores:
                o, o0 = ex[st.name], ex0[st.name]
                c = dict(kind=st.kind, bounds_ok=o["bounds_ok"], bounds_ok_nofault=o0["bounds_ok"],
                         min_margin=round(o["min_margin"], 2))
                if st.kind == "ev":
                    c.update(ready=o["ready"], short_kwh=round(o["short_kwh"], 2), ready_nofault=o0["ready"])
                if "requirements" in o:
                    c["requirements_met"] = all(q["met"] for q in o["requirements"])
                if "recovery" in o:
                    c["recovery_met"] = o["recovery"]["met"]
                if st.kind == "thermal":
                    T = st.meta["setpoint_c"] - np.asarray(o["s"]) / st.meta["capacity_kwh_per_k"]
                    c["max_temp_c"] = round(float(T.max()), 2)
                comp[st.name] = c
            evs = [c for c in comp.values() if c["kind"] == "ev"]
            sec_service[a.id] = dict(
                sector=a.sector, supplied_all_day=bool(sup[a.node].all()),
                service_ok=all(c["bounds_ok"] and c.get("requirements_met", True) and c.get("recovery_met", True)
                               and c.get("ready", True) for c in comp.values()),
                fleet=None if not evs else dict(vehicles=len(evs), ready=sum(c["ready"] for c in evs),
                                                ready_nofault=sum(c["ready_nofault"] for c in evs),
                                                short_kwh=round(sum(c["short_kwh"] for c in evs), 2)),
                components={k: v for k, v in comp.items() if v["kind"] != "ev"})
        # backup proposals (feasibility classification)
        for lg in backup_logs:
            if lg["type"] == "diesel_generator":
                st = GR.FEASIBLE
                why = []
                if lg["capacity_short_kw"] > 1e-6:
                    st, why = GR.INFEASIBLE, [f"critical load exceeds rating by {lg['capacity_short_kw']:.1f} kW"]
                elif lg["exhausted_at"]:
                    st, why = GR.CONDITIONAL, [f"fuel exhausted at {lg['exhausted_at']}; refuelling required"]
                R["proposals"].append(dict(kind="backup", resource=lg["id"], status=st, reasons=why,
                                           checks=dict(capacity=lg["capacity_short_kw"] <= 1e-6, topology=True,
                                                       resource=True, critical_service=not why,
                                                       safety="automatic mains-failure changeover ASSUMED")))
            elif lg["type"] == "battery":
                R["proposals"].append(dict(kind="backup", resource=lg["id"],
                                           status=GR.INFEASIBLE if not lg.get("island_capable") else
                                           (GR.CONDITIONAL if lg.get("reserve_reached_at") else GR.FEASIBLE),
                                           reasons=[lg.get("reason") or (f"reserve reached at {lg['reserve_reached_at']}"
                                                                         if lg.get("reserve_reached_at") else "")]))
        out = dict(
            scenario=scen, method=method, date=self.date, feeder=self.adapter.name,
            labels=dict(network="SYNTHETIC", switching_backup_repair="ASSUMED", residential="REAL meters (repeated) / "
                        "MODELLED devices / SYNTHETIC feeder", weather="REAL (NASA POWER)",
                        metrics="scenario-level, one representative day; not annual"),
            trace=R["trace"], events=R["events"], component_history={c.id: c.history for c in gm.comp.values()
                                                                     if c.history},
            proposals=R["proposals"], transfer=None if not tf else {k: v for k, v in tf.items()
                                                                    if k != "transferred_kw_expected"},
            supply_off={n: [[GR.hhmm(s), GR.hhmm(e) if e < BLOCKS else "24:00"] for s, e in RM.intervals(~m)]
                        for n, m in sup.items() if not m.all()},
            backup=backup_logs, momentary=momentary, records=recs, metrics=met, audit=aud,
            audit_match=_match(met, aud), congestion=congestion,
            residential_service=res_service, sector_service=sec_service,
            total_customers=gm.total_customers(), customer_groups=[vars(g) for g in gm.groups],
            backup_series={k: _r(v) for k, v in backup_kw.items()},
            runtime_s=round(time.time() - t_start, 1))
        # closure-audit hook (output-neutral): the objects behind this result, for tools/stage11b_closure_audit.py
        self.last = dict(rr=rr, nofault=nf, supply=sup, gm=gm, sec_exec=sec_exec, restoration=R,
                         backup_kw=backup_kw, gross=gross)
        out["input_signature"] = hashlib.sha256(json.dumps(dict(s=scen, m=method, d=self.date, f=self.adapter.name,
                                                                rel=self.rel), sort_keys=True).encode()).hexdigest()[:16]
        return out


def _match(m, a):
    keys = [("saidi_min_per_customer", "saidi"), ("saifi_per_customer", "saifi"), ("customer_interruptions", "ci"),
            ("customer_hours_interrupted", "chi"), ("ens_kwh", "ens")]
    ok = all(abs(m[k1] - a[k2]) < 1e-9 for k1, k2 in keys)
    ok &= (m["caidi_min"] is None and a["caidi"] is None) or abs(m["caidi_min"] - a["caidi"]) < 1e-9
    return bool(ok)
