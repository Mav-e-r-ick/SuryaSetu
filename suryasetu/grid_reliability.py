"""
Stage 11B: grid reliability and resilience for the SYNTHETIC reference city.

Supply interruption is modelled separately from congestion. Congestion (a limit exceeded while the network is
energised) stays in city_orch.node_metrics; this module decides WHO HAS SUPPLY in each 15-minute block after a
component fails, and why.

  ComponentState   AVAILABLE -> FAILED -> ISOLATED -> RESTORATION_PENDING -> RESTORED -> AVAILABLE
                   AVAILABLE -> UNAVAILABLE -> AVAILABLE   (de-energised from upstream / out of service)
  GridModel        city nodes + the Engine 2 feeder's branches and transformers, customer groups, declared
                   sectionalisers, normally-open ties and backup resources (cities/<city>_reliability.json)
  trace()          affected section, customers, critical loads, alternate paths, usable backup
  restoration()    auditable sequence: detection -> isolation -> declared restoration paths -> transfer-capacity
                   check -> switching -> repair -> restore; returns per-node supply masks, events and proposals
  dispatch_backup  hospital generator (rating, start delay, fuel curve, tank) and battery backup ONLY when a
                   grid-forming inverter and islanding switch are declared

Rules (the brief's): no automatic rerouting without a declared tie; no islanding without a declared capable
inverter, switch and resource; a feeder fault does not touch customers on another feeder; a transformer fault is
not a city-wide outage. Every parameter is ASSUMED unless the source register says otherwise. Active power only:
no protection coordination, fault current, voltage or switching-transient validation is claimed.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .config import BLOCKS, DT_H

ROOT = Path(__file__).resolve().parents[1]
STATES = ("AVAILABLE", "FAILED", "ISOLATED", "RESTORATION_PENDING", "RESTORED", "UNAVAILABLE")
ALLOWED = {"AVAILABLE": {"FAILED", "UNAVAILABLE"}, "FAILED": {"ISOLATED"}, "ISOLATED": {"RESTORATION_PENDING"},
           "RESTORATION_PENDING": {"RESTORED"}, "RESTORED": {"AVAILABLE", "FAILED"}, "UNAVAILABLE": {"AVAILABLE"}}
FEASIBLE, CONDITIONAL, INFEASIBLE, NO_DATA = "FEASIBLE", "FEASIBLE WITH CONDITIONS", "INFEASIBLE", "INSUFFICIENT DATA"
PRIORITY = {"critical": 0, "essential": 1, "process": 1, "fleet": 2, "normal": 3}
MARGIN = 0.90          # a transfer using more than 90 % of a limit in any block is only "feasible with conditions"


class TransitionError(ValueError):
    pass


def hhmm(b):
    return f"{int(b) // 4 % 24:02d}:{int(b) % 4 * 15:02d}"


def block_of(hhmm_s):
    h, m = hhmm_s.split(":")
    return (int(h) * 60 + int(m)) // 15


@dataclass
class Component:
    id: str
    type: str
    parent: str | None
    capacity_kva: float | None = None
    power_factor: float = 0.9
    voltage: str = ""
    isolating_device: str = ""
    repair_hours: float | None = None
    state: str = "AVAILABLE"
    history: list = field(default_factory=list)

    @property
    def limit_kw(self):
        return None if self.capacity_kva is None else float(self.capacity_kva) * float(self.power_factor)

    def set(self, new, block, reason):
        if new not in STATES:
            raise TransitionError(f"{self.id}: unknown state {new}")
        if new not in ALLOWED[self.state]:
            raise TransitionError(f"{self.id}: {self.state} -> {new} is not a valid transition")
        self.history.append(dict(block=int(block), time=hhmm(block), before=self.state, after=new, reason=reason))
        self.state = new

    @property
    def in_service(self):
        return self.state in ("AVAILABLE", "RESTORED")


@dataclass
class CustomerGroup:
    id: str
    node: str
    count: int
    sector: str
    criticality: str
    ref: str                  # asset id, or "RES:<transformer id>"


def load_config(name="reference_city_reliability"):
    p = Path(name) if str(name).endswith(".json") else ROOT / "cities" / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8"))


class GridModel:
    """The city network with component states, customer groups and declared switching / backup."""

    def __init__(self, city, feeder_cfg, rel, residential_counts):
        self.city, self.rel = city, rel
        self.comp: dict[str, Component] = {}
        for n in city.nodes.values():
            if n.type == "residential_feeder":
                cap, pf = feeder_cfg.feeder.head_capacity_kva, feeder_cfg.feeder.head_power_factor
            else:
                cap, pf = n.capacity_kva, n.power_factor
            dev = {"grid": "upstream", "substation": "33 kV incomer", "primary_feeder": "11 kV feeder breaker at SS-1",
                   "dt": "DT protection (fuse / RMU)", "ht_connection": "HT consumer breaker",
                   "resource_connection": "connection breaker", "residential_feeder": "feeder head device"}[n.type]
            self.comp[n.id] = Component(n.id, n.type, n.parent, cap, pf, n.voltage, dev)
        fid = city.residential["node"]
        for b in feeder_cfg.branches:
            par = fid if b.parent == feeder_cfg.feeder.id else f"{fid}/{b.parent}"
            self.comp[f"{fid}/{b.id}"] = Component(f"{fid}/{b.id}", "branch", par, b.capacity_kva, b.power_factor,
                                                   "11 kV", "branch sectionaliser")
        for t in feeder_cfg.transformers:
            self.comp[f"{fid}/{t.id}"] = Component(f"{fid}/{t.id}", "dt", f"{fid}/{t.branch}", t.rating_kva,
                                                   t.power_factor, "11/0.433 kV", "DT protection (fuse / RMU)")
        crit = rel.get("criticality", {})
        self.groups: list[CustomerGroup] = []
        for t, n in residential_counts.items():
            self.groups.append(CustomerGroup(f"RES:{t}", f"{fid}/{t}", int(n), "residential", "normal", f"RES:{t}"))
        for a in city.assets:
            if a["sector"] == "resource":
                continue
            c = crit.get(a["id"], "")
            level = "critical" if "critical loads" in c else "process" if "process" in c else \
                "essential" if "essential" in c else "fleet" if "fleet" in c else "normal"
            self.groups.append(CustomerGroup(a["id"], a["node"], 1, a["sector"], level, a["id"]))
        self.ties = [dict(t) for t in rel.get("ties", [])]
        self.secs = {s["id"]: s for s in rel.get("sectionalisers", [])}
        self.backup = [dict(b) for b in rel.get("backup", [])]

    # ---------------------------------------------------------------- topology
    def children(self, nid):
        return [c.id for c in self.comp.values() if c.parent == nid]

    def downstream(self, nid):
        out, stack = set(), [nid]
        while stack:
            x = stack.pop()
            out.add(x)
            stack += self.children(x)
        return out

    def path_to_root(self, nid):
        out = []
        while nid is not None:
            out.append(nid)
            nid = self.comp[nid].parent
        return out

    def total_customers(self):
        return sum(g.count for g in self.groups)

    # ---------------------------------------------------------------- tracing
    def trace(self, cid, ties_allowed=True, enabled_backup=()):
        """What a failure of component `cid` interrupts, and which declared means could restore it."""
        if cid not in self.comp:
            raise KeyError(cid)
        affected = self.downstream(cid)
        groups = [g for g in self.groups if g.node in affected]
        paths = []
        for t in self.ties:
            sec = self.secs.get(t["to_section"])
            if sec is None:
                continue
            cand = [n for n in sec["downstream_nodes"] if n in affected]
            ok_fault = cid == sec["feeder"]                       # only a fault on that feeder's trunk section
            src_alive = t["from_node"] not in affected
            reason = []
            if not ties_allowed or not t.get("available", True):
                reason.append("tie not available in this scenario")
            if cand and not ok_fault:
                if cid in self.path_to_root(sec["feeder"]):
                    reason.append(f"the failed component {cid} is upstream of the tie: both of its ends are "
                                  "de-energised")
                else:
                    reason.append(f"the failed component {cid} lies inside the transferable section (a failed "
                                  "component cannot be back-fed)")
            if not src_alive:
                reason.append(f"the alternate source {t['from_node']} is itself de-energised")
            paths.append(dict(tie=t["id"], from_node=t["from_node"], section=sec["id"], candidates=cand,
                              usable=bool(cand) and ok_fault and src_alive and not reason, reasons=reason))
        res = []
        for b in self.backup:
            if b["node"] in affected and (b.get("enabled_in") is None or b["id"] in enabled_backup):
                cap = b["type"] == "diesel_generator" or (b.get("grid_forming") and b.get("islanding_switch"))
                res.append(dict(id=b["id"], type=b["type"], node=b["node"], island_capable=bool(cap),
                                serves=b.get("serves"),
                                reason=None if cap else "grid-following inverter / no islanding switch declared"))
        return dict(component=cid, isolating_device=self.comp[cid].isolating_device,
                    affected_nodes=sorted(affected), customer_groups=[g.id for g in groups],
                    customers=sum(g.count for g in groups),
                    critical_groups=[g.id for g in groups if g.criticality == "critical"],
                    alternate_paths=paths, backup=res)

    # ---------------------------------------------------------------- restoration
    def restoration(self, scen, expected_kw):
        """Run the auditable restoration sequence for one fault scenario.
        expected_kw: {node id: expected (planned) net kW, 96} used for the transfer-capacity check (what an operator
        can know at switching time; realised loads are checked afterwards as congestion).
        Returns dict(supply={node: bool[96]}, events=[...], proposals=[...], trace=..., transfer=...)."""
        cid = scen["component"]
        t0 = block_of(scen["start"])
        t_end = t0 + int(math.ceil(scen["repair_hours"] * 4))
        horizon_truncated = t_end > BLOCKS
        t_end_c = min(t_end, BLOCKS)
        tr = self.trace(cid, scen.get("ties_allowed", True), scen.get("backup_enabled", ()))
        ev = []

        def log(b, comp, typ, before, after, action, result, trigger="", rs=0.0):
            ev.append(dict(block=int(b), time=hhmm(b), component=comp, type=typ, trigger=trigger, state_before=before,
                           state_after=after, action=action, result=result))

        c = self.comp[cid]
        if scen["event"] == "upstream_loss":
            c.set("UNAVAILABLE", t0, "loss of upstream supply")
            log(t0, cid, "supply_loss", "AVAILABLE", "UNAVAILABLE", "none (upstream)",
                f"{tr['customers']} customers de-energised", trigger="upstream interruption")
        else:
            c.set("FAILED", t0, "fault")
            log(t0, cid, "fault", "AVAILABLE", "FAILED", "fault detected", f"{tr['customers']} customers lose supply",
                trigger="equipment failure")
            c.set("ISOLATED", t0, f"cleared by {c.isolating_device}")
            log(t0, cid, "isolation", "FAILED", "ISOLATED", f"{c.isolating_device} opens",
                f"faulted section and {len(tr['affected_nodes']) - 1} downstream node(s) de-energised")
            c.set("RESTORATION_PENDING", t0, "repair crew dispatched")
            log(t0, cid, "repair_start", "ISOLATED", "RESTORATION_PENDING", "repair / replacement started",
                f"repair time {scen['repair_hours']} h (ASSUMED)")
        supply = {n: np.ones(BLOCKS, bool) for n in self.comp}
        for n in tr["affected_nodes"]:
            supply[n][t0:t_end_c] = False
        proposals, transfer = [], None
        for p in tr["alternate_paths"]:
            tie = next(t for t in self.ties if t["id"] == p["tie"])
            if not p["candidates"]:
                continue
            if not p["usable"]:
                proposals.append(dict(kind="tie_transfer", tie=p["tie"], nodes=p["candidates"], status=INFEASIBLE,
                                      reasons=p["reasons"], checks=dict(topology=False)))
                log(t0, p["tie"], "transfer_rejected", "OPEN", "OPEN", "no switching", "; ".join(p["reasons"]))
                continue
            transfer = self._transfer(tie, p, t0, t_end_c, expected_kw, proposals, log, cid)
            for n in transfer["picked"]:
                for m in self.downstream(n):
                    supply[m][transfer["t_switch"]:t_end_c] = True
        if scen["event"] == "upstream_loss":
            if t_end <= BLOCKS:
                c.set("AVAILABLE", t_end_c, "upstream supply restored")
                log(t_end_c, cid, "supply_restored", "UNAVAILABLE", "AVAILABLE", "upstream restored",
                    "all de-energised customers resupplied")
        elif t_end <= BLOCKS:
            c.set("RESTORED", t_end_c, "repair complete")
            log(t_end_c, cid, "repair_complete", "RESTORATION_PENDING", "RESTORED", "re-energise section",
                "remaining customers restored" + ("; tie reopened, normal configuration" if transfer and
                                                  transfer["picked"] else ""))
            c.set("AVAILABLE", t_end_c, "returned to service")
        else:
            log(BLOCKS - 1, cid, "horizon_end", c.state, c.state, "none",
                f"repair not complete within the simulated day (ends {scen['repair_hours']} h after start)")
        return dict(supply=supply, events=ev, proposals=proposals, trace=tr, transfer=transfer, t0=t0,
                    t_end=t_end_c, horizon_truncated=horizon_truncated)

    def _transfer(self, tie, path, t0, t_end, expected_kw, proposals, log, cid):
        """Capacity-limited transfer of whole transformer nodes through a declared normally-open tie."""
        t_sw = min(t0 + int(math.ceil(tie["switching_minutes"] / 15)), t_end)
        win = slice(t_sw, t_end)
        lim_tie = tie["capacity_kva"] * tie["power_factor"]
        src = tie["from_node"]
        ups = [n for n in self.path_to_root(src) if self.comp[n].limit_kw is not None]
        cand = sorted(path["candidates"],
                      key=lambda n: min([PRIORITY[g.criticality] for g in self.groups if g.node in self.downstream(n)]
                                        or [9]))
        sec = self.secs[path["section"]]
        log(t0, sec["id"], "sectionalise", "CLOSED", "OPEN", "open sectionaliser to separate the faulted trunk",
            "healthy downstream section isolated from the fault")
        picked, total = [], np.zeros(BLOCKS)
        for n in cand:
            load = expected_kw.get(n)
            if load is None:
                proposals.append(dict(kind="tie_transfer", tie=tie["id"], nodes=[n], status=NO_DATA,
                                      reasons=["no expected load for the node"]))
                continue
            trial = total + np.asarray(load, float)
            util, why = [], []
            u = np.abs(trial[win]).max() / lim_tie if t_end > t_sw else 0.0
            util.append(u)
            if u > 1 + 1e-9:
                why.append(f"tie {tie['id']} rating {lim_tie:.0f} kW exceeded (max {np.abs(trial[win]).max():.0f} kW)")
            for nid in ups:
                # post-fault flow: the de-energised section no longer loads its ancestors, the transfer adds back
                lost = np.asarray(expected_kw[cid], float) if nid in self.path_to_root(cid) else 0.0
                flow = (np.asarray(expected_kw[nid], float) - lost)[win] + trial[win]
                L = self.comp[nid].limit_kw
                uu = np.abs(flow).max() / L if flow.size else 0.0
                util.append(uu)
                if uu > 1 + 1e-9:
                    b = int(np.argmax(np.abs(flow))) + t_sw
                    why.append(f"{nid} limit {L:.0f} kW exceeded at {hhmm(b)} ({np.abs(flow).max():.0f} kW)")
            umax = max(util) if util else 0.0
            status = INFEASIBLE if why else (FEASIBLE if umax <= MARGIN else CONDITIONAL)
            checks = dict(capacity=not why, topology=True, resource=True, critical_service=True,
                          safety="faulted section isolated first; receiving section de-energised (no parallel)")
            proposals.append(dict(kind="tie_transfer", tie=tie["id"], nodes=[n], status=status, reasons=why,
                                  max_utilisation=round(umax, 3), window=[hhmm(t_sw), hhmm(t_end)], checks=checks,
                                  conditions=[] if status != CONDITIONAL else [f"uses {100 * umax:.0f} % of a limit; "
                                                                              "monitor loading"]))
            if not why:
                picked.append(n)
                total = trial
        if picked and t_end > t_sw:
            log(t_sw, tie["id"], "tie_close", "OPEN", "CLOSED", f"close {tie['id']} (manual, "
                f"{tie['switching_minutes']} min after the fault)", f"{', '.join(picked)} supplied from {src}")
        else:
            log(t_sw, tie["id"], "transfer_rejected", "OPEN", "OPEN", "no switching",
                "no node can be transferred within the declared capacities")
        return dict(tie=tie["id"], picked=picked, t_switch=t_sw, transferred_kw_expected=total.tolist(),
                    not_transferred=[n for n in cand if n not in picked])


# -------------------------------------------------------------------------------------------- backup resources
def dispatch_backup(backups, critical_kw, unsupplied, enabled=()):
    """Serve a facility's declared critical load while its grid connection is unsupplied.
    critical_kw: realised critical demand (kW, 96); unsupplied: bool (96).
    Generator: online from the first unsupplied block if its start delay is shorter than one block (the sub-block
    gap is a momentary interruption of the critical load); output <= rating; fuel from the tank by the declared fuel
    curve; when fuel runs out the remaining critical load is unserved. Battery: only if grid-forming AND an islanding
    switch are declared; discharges within inverter power and above its reserve.
    Returns dict(served_kw, unserved_kw, per-resource logs, momentary events)."""
    crit = np.asarray(critical_kw, float)
    served = np.zeros(BLOCKS)
    logs, momentary = [], []
    rem = np.where(unsupplied, crit, 0.0)
    for b in backups:
        if b.get("enabled_in") is not None and b["id"] not in enabled:
            continue
        if b["type"] == "diesel_generator":
            rated = b["rated_kva"] * b["power_factor"]
            fuel = b["fuel_tank_l"] * b.get("fuel_start_fraction", 1.0)
            a, s = b["fuel_curve"]["intercept_l_per_h_per_kw_rated"], b["fuel_curve"]["slope_l_per_h_per_kw"]
            delay_b = int(b["start_delay_s"] // (15 * 60))
            out = np.zeros(BLOCKS)
            used, exhausted, running_blocks = 0.0, None, 0
            first = int(np.argmax(unsupplied)) if unsupplied.any() else None
            for t in range(BLOCKS):
                if not unsupplied[t] or rem[t] <= 0:
                    continue
                if first is not None and t < first + delay_b:
                    continue
                want = min(rem[t], rated)
                need_l = (a * rated + s * want) * DT_H
                if need_l > fuel + 1e-12:
                    want = max((fuel / DT_H - a * rated) / s, 0.0)
                    need_l = fuel if want > 0 else 0.0
                    if exhausted is None:
                        exhausted = t
                fuel -= need_l
                used += need_l
                out[t] = want
                running_blocks += want > 0
                if fuel <= 1e-9 and exhausted is None:
                    exhausted = t + 1
            if first is not None and b["start_delay_s"] > 0:
                momentary.append(dict(resource=b["id"], block=first, time=hhmm(first),
                                      duration_s=float(b["start_delay_s"]),
                                      type="momentary" if b["start_delay_s"] <= 300 else "sustained",
                                      note="critical load unsupplied while the generator starts and transfers"))
            rem -= out
            served += out
            energy = float(out.sum() * DT_H)
            logs.append(dict(id=b["id"], type="diesel_generator", rated_kw=rated, served_kwh=energy,
                             fuel_used_l=round(used, 2), fuel_left_l=round(fuel, 2),
                             exhausted_at=None if exhausted is None else hhmm(exhausted),
                             running_hours=running_blocks * DT_H,
                             capacity_short_kw=float(np.clip(np.where(unsupplied, crit, 0) - rated, 0, None).max()),
                             fuel_cost_rs=round(used * b.get("fuel_cost_rs_per_l", 0.0), 2),
                             co2_kg=round(used * b.get("co2_kg_per_l", 0.0), 2), label=b.get("label", "")))
        elif b["type"] == "battery":
            if not (b.get("grid_forming") and b.get("islanding_switch")):
                logs.append(dict(id=b["id"], type="battery", served_kwh=0.0, island_capable=False,
                                 status=INFEASIBLE, reason="no grid-forming inverter / islanding switch declared"))
                continue
            E = b["energy_kwh"]
            soc = E * b["soc_start"]
            floor = E * b["reserve_soc"]
            out = np.zeros(BLOCKS)
            empty = None
            for t in range(BLOCKS):
                if not unsupplied[t] or rem[t] <= 0:
                    continue
                p = min(rem[t], b["inverter_kw"], max((soc - floor) * b["eff_discharge"] / DT_H, 0.0))
                soc -= p * DT_H / b["eff_discharge"]
                out[t] = p
                if p < rem[t] - 1e-9 and empty is None and soc <= floor + 1e-9:
                    empty = t
            rem -= out
            served += out
            logs.append(dict(id=b["id"], type="battery", island_capable=True, served_kwh=float(out.sum() * DT_H),
                             soc_end_kwh=round(soc, 2), reserve_kwh=floor,
                             reserve_reached_at=None if empty is None else hhmm(empty),
                             inverter_limited_kw=float(np.clip(rem, 0, None).max()), label=b.get("label", "")))
    return dict(served_kw=served, unserved_kw=np.clip(rem, 0, None), logs=logs, momentary=momentary)
