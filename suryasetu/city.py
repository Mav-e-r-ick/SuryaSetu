"""
City PoC (Workstream B): executable city network hierarchy and the common flexibility registry.

    grid supply (33 kV) -> substation (33/11 kV) -> primary feeders (11 kV) -> branches / distribution transformers /
    dedicated HT connections -> customer assets

The configuration (cities/<name>.json) is SYNTHETIC. One primary feeder carries the accepted residential feeder
(Engine 2, e.g. FDR-01) through suryasetu.city_adapter; its internal head, branch and transformer limits stay in
Engine 2. Every other node limit is an ACTIVE-POWER accounting limit (capacity kVA x assumed power factor), checked
in both flow directions, like Engine 2's shared limits. No voltage, losses, reactive power or protection.

A node constraint may be relieved ONLY by flexibility connected below that node (FlexRegistry.eligible).
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .config import BLOCKS

ROOT = Path(__file__).resolve().parents[1]
CITY_DIR = ROOT / "cities"
NODE_TYPES = ("grid", "substation", "primary_feeder", "branch", "dt", "ht_connection", "resource_connection",
              "residential_feeder")


@dataclass
class Node:
    id: str
    type: str
    parent: str | None
    capacity_kva: float | None = None
    power_factor: float = 0.9
    voltage: str = ""
    description: str = ""

    @property
    def limit_kw(self):
        return None if self.capacity_kva is None else float(self.capacity_kva) * float(self.power_factor)


@dataclass
class City:
    name: str
    description: str
    nodes: dict                      # id -> Node
    residential: dict                # {"node": "FDR-01", "parent": "PF-1", "feeder": "<Engine 2 config>"}
    assets: list                     # asset specs (see sectors.build)
    scenario: dict = field(default_factory=dict)
    tariff: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)

    # ---------------------------------------------------------------- loading and validation
    @classmethod
    def load(cls, name="reference_city", scenario=None):
        p = Path(name) if str(name).endswith(".json") else CITY_DIR / f"{name}.json"
        raw = json.loads(p.read_text(encoding="utf-8"))
        d = copy.deepcopy(raw)
        sc = {}
        if scenario is not None:
            sc = copy.deepcopy(raw["scenarios"][scenario])
            for nid, cap in sc.get("node_capacity_kva", {}).items():
                n = next(x for x in d["nodes"] if x["id"] == nid)
                n["capacity_kva"] = cap
            if "feeder" in sc:
                d["residential"]["feeder"] = sc["feeder"]
            sc["id"] = scenario
        nodes = {n["id"]: Node(**n) for n in d["nodes"]}
        r = d["residential"]
        nodes[r["node"]] = Node(r["node"], "residential_feeder", r["parent"], None, 0.8, "11 kV",
                                f"Engine 2 feeder '{r['feeder']}' (limits inside Engine 2)")
        c = cls(d["name"], d.get("description", ""), nodes, r, d["assets"], sc, d.get("tariff", {}), raw)
        c.validate()
        return c

    def validate(self):
        errs = []
        roots = [n for n in self.nodes.values() if n.parent is None]
        if len(roots) != 1 or roots[0].type != "grid":
            errs.append("exactly one root node of type 'grid' is required")
        for n in self.nodes.values():
            if n.type not in NODE_TYPES:
                errs.append(f"{n.id}: unknown type {n.type}")
            if n.parent is not None and n.parent not in self.nodes:
                errs.append(f"{n.id}: parent {n.parent} not found")
        for a in self.assets:
            if a["node"] not in self.nodes:
                errs.append(f"asset {a['id']}: node {a['node']} not found")
            if self.nodes.get(a["node"]) and self.nodes[a["node"]].type == "residential_feeder":
                errs.append(f"asset {a['id']}: assets may not be placed inside the Engine 2 feeder")
        for n in self.nodes.values():                       # no cycles
            seen, x = set(), n.id
            while x is not None:
                if x in seen:
                    errs.append(f"cycle at {n.id}")
                    break
                seen.add(x)
                x = self.nodes[x].parent if x in self.nodes else None
        if errs:
            raise ValueError("; ".join(errs))

    # ---------------------------------------------------------------- topology
    def path_to_root(self, nid):
        out = []
        while nid is not None:
            out.append(nid)
            nid = self.nodes[nid].parent
        return out

    def ancestors(self, nid):
        return self.path_to_root(nid)[1:]

    def children(self, nid):
        return [n.id for n in self.nodes.values() if n.parent == nid]

    def assets_under(self, nid):
        return [a["id"] for a in self.assets if nid in self.path_to_root(a["node"])]

    def residential_under(self, nid):
        return nid in self.path_to_root(self.residential["node"])

    def limited_nodes(self):
        """City-level limited nodes (the Engine 2 feeder's internal limits are handled by Engine 2)."""
        return [n for n in self.nodes.values() if n.limit_kw is not None]

    def counts(self):
        t = {}
        for n in self.nodes.values():
            t[n.type] = t.get(n.type, 0) + 1
        return t

    def to_json(self):
        return dict(name=self.name, description=self.description, scenario=self.scenario,
                    nodes=[dict(id=n.id, type=n.type, parent=n.parent, capacity_kva=n.capacity_kva,
                                power_factor=n.power_factor, limit_kw=n.limit_kw, voltage=n.voltage,
                                description=n.description) for n in self.nodes.values()],
                    residential=self.residential,
                    assets=[dict(id=a["id"], sector=a["sector"], model=a["model"], node=a["node"],
                                 description=a["params"].get("description", "")) for a in self.assets])


# -------------------------------------------------------------------------------------------- flexibility registry
@dataclass
class FlexEntry:
    id: str
    asset: str
    sector: str
    node: str
    path: list                   # node ids from the connection point to the grid
    kind: str
    p_min: np.ndarray
    p_max: np.ndarray
    p_ref: np.ndarray            # unmanaged schedule (expected conditions)
    protected: bool
    service: str
    source: str = "SYNTHETIC / ASSUMED"
    excluded: str = ""           # Stage 11C: why a non-protected component is not available (consent, feasibility)

    def down_kw(self, t):
        """Indicative downward flexibility now: reduction below the unmanaged schedule within operating limits
        (ignores inventory: the optimiser applies inventory, ramp and service limits)."""
        return 0.0 if (self.protected or self.excluded) else max(self.p_ref[t] - self.p_min[t], 0.0)

    def up_kw(self, t):
        return 0.0 if (self.protected or self.excluded) else max(self.p_max[t] - self.p_ref[t], 0.0)


class FlexRegistry:
    """Common registry of every flexible (and every protected) component, with its electrical location."""

    def __init__(self, city: City):
        self.city = city
        self.entries: list[FlexEntry] = []

    def add_asset(self, asset, default_schedule, controllable=None, reasons=None):
        """controllable: Stage 11C, optional set of (asset id, store name) available to the planner (consented,
        allowlisted, feasible); other stores are listed with the reason in `reasons` and are not eligible.
        None = the City PoC behaviour."""
        path = self.city.path_to_root(asset.node)
        for f in asset.fixed:
            self.entries.append(FlexEntry(f"{asset.id}:{f.name}", asset.id, asset.sector, asset.node, path, "fixed",
                                          f.kw_fc, f.kw_fc, f.kw_fc, True,          # fixed: never dispatchable
                                          f"protected: {f.category}" if f.protected else "not dispatchable"))
        for s in asset.stores:
            if s.kind == "battery":
                pmin, pmax = -s.p_dis_max, s.p_max
            else:
                pmin, pmax = s.p_min, s.p_max
            p_ref = default_schedule(s, realised=False)[0]
            ex = ""
            if controllable is not None and (asset.id, s.name) not in controllable:
                ex = (reasons or {}).get((asset.id, s.name), "not available: no consent or not feasible")
            self.entries.append(FlexEntry(f"{asset.id}:{s.name}", asset.id, asset.sector, asset.node, path, s.kind,
                                          pmin, pmax, p_ref, not s.flexible, s.service, excluded=ex))

    def add_residential(self, node, enrolled_kw_ref, service):
        """Residential flexibility is offered by Engine 2 as one aggregate (its own optimiser dispatches homes)."""
        path = self.city.path_to_root(node)
        z = np.zeros(BLOCKS)
        self.entries.append(FlexEntry("residential:FDR", "residential", "residential", node, path, "residential",
                                      z, enrolled_kw_ref * 1.0, enrolled_kw_ref, False, service, "Engine 2"))

    def eligible(self, nid):
        return [e for e in self.entries if nid in e.path and not e.protected and not e.excluded]

    def ineligible(self, nid):
        return [e for e in self.entries if nid not in e.path and not e.protected and not e.excluded]

    def excluded(self):
        """Stage 11C: components that exist and are not protected but are not available (consent / feasibility)."""
        return [e for e in self.entries if e.excluded]

    def summary_at(self, nid, t):
        """kW of downward flexibility at block t that may / may not count against node nid, by sector."""
        el, inel = {}, {}
        for e in self.eligible(nid):
            el[e.sector] = el.get(e.sector, 0.0) + e.down_kw(t)
        for e in self.ineligible(nid):
            inel[e.sector] = inel.get(e.sector, 0.0) + e.down_kw(t)
        return dict(eligible_down_kw=el, not_electrically_relevant_down_kw=inel)

    def to_json(self):
        return [dict(id=e.id, asset=e.asset, sector=e.sector, node=e.node, path=e.path, kind=e.kind,
                     protected=bool(e.protected), service=e.service, source=e.source,
                     **({"excluded": e.excluded} if e.excluded else {}),
                     p_min_kw=float(np.min(e.p_min)), p_max_kw=float(np.max(e.p_max)),
                     ref_kwh=float(np.sum(e.p_ref) * 0.25)) for e in self.entries]
