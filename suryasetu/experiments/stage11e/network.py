"""
Complete electrical supply hierarchy of the reference city as an explicit, validated graph.

    GRID-33 -> SS-1 (33/11 kV substation transformer) -> SS-1-BUS (11 kV busbar) -> PF-1/2/3 (11 kV feeders)
    -> branches / switching -> transformers -> customer and facility buses -> loads and DER connection points

Built from (read-only): cities/reference_city.json (City), feeders/<FDR-01 config>.json (Engine 2 FeederConfig),
cities/reference_city_reliability.json (switching, tie, backup). Existing identifiers are kept. Assets that the
repository does not contain but the hierarchy needs are added here, each labelled SYNTHETIC_ASSUMED with the reason
(engineering assumptions register: assumptions.py). Unknown values are None, never invented.

Capacity: active-power proxy only - rated active-power equivalent = rated kVA x assumed power factor. No reactive power,
voltage, losses, impedance, phase balance or protection is modelled or claimed.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import BLOCKS, DT_H, LABEL

ROOT = Path(__file__).resolve().parents[3]

EVIDENCE = ("EXISTING_CONFIGURED", "EXISTING_CODE_DERIVED", "SYNTHETIC_ASSUMED", "SECONDARY_REFERENCE", "UNVERIFIED",
            "NOT_APPLICABLE")
TYPES = ("external_grid", "primary_substation_transformer", "primary_busbar", "primary_feeder", "residential_feeder",
         "branch_node", "switching_device", "consumer_substation", "ht_connection", "residential_dt",
         "facility_transformer", "resource_transformer", "bus", "pv_connection", "bess_connection",
         "generator_connection", "load_entity")
TRANSFORMER_TYPES = ("primary_substation_transformer", "residential_dt", "facility_transformer", "resource_transformer")
# types that carry power flow in the tree (switching devices sit on edges and are recorded, not in the flow tree)
FLOW_TYPES = tuple(t for t in TYPES if t != "switching_device")


class TopologyError(ValueError):
    pass


@dataclass
class NetAsset:
    asset_id: str
    asset_type: str
    parent_asset_id: str | None
    feeder_id: str | None = None
    node_id: str | None = None
    rated_voltage_kv: str | None = None
    rated_capacity_kva: float | None = None
    power_factor: float | None = None
    ownership: str | None = None
    connection_type: str | None = None
    evidence_class: str = "UNVERIFIED"
    source_file: str | None = None
    source_field: str | None = None
    assumption_reference: str | None = None
    operational_status: str = "in_service"
    sector: str | None = None
    facility: str | None = None
    meta: dict = field(default_factory=dict)

    @property
    def rated_kw_equivalent(self):
        if self.rated_capacity_kva is None or self.power_factor is None:
            return None
        return float(self.rated_capacity_kva) * float(self.power_factor)


class CityNetwork:
    """Explicit tree of supply assets + switching devices recorded on edges."""

    def __init__(self, assets, switching=None, residential_counts=None, scenario=None, label=LABEL):
        self.assets = {}
        self.order = []
        for a in assets:
            if a.asset_id in self.assets:
                raise TopologyError(f"duplicate asset id {a.asset_id}")
            self.assets[a.asset_id] = a
            self.order.append(a.asset_id)
        self.switching = switching or {}
        self.residential_counts = residential_counts or {}
        self.scenario = scenario
        self.label = label

    # ---------------------------------------------------------------- graph
    def children(self, aid):
        return [x for x in self.order if self.assets[x].parent_asset_id == aid]

    def path_to_root(self, aid):
        out, seen = [], set()
        while aid is not None:
            if aid in seen:
                raise TopologyError(f"cycle at {aid}")
            if aid not in self.assets:
                raise TopologyError(f"unknown asset {aid}")
            seen.add(aid)
            out.append(aid)
            aid = self.assets[aid].parent_asset_id
        return out

    def descendants(self, aid):
        out, stack = [], list(self.children(aid))
        while stack:
            x = stack.pop()
            out.append(x)
            stack += self.children(x)
        return out

    def upstream(self, aid, types=None):
        p = self.path_to_root(aid)[1:]
        return [x for x in p if types is None or self.assets[x].asset_type in types]

    def of_type(self, *types):
        return [x for x in self.order if self.assets[x].asset_type in types]

    def transformer_of(self, aid):
        """Nearest transformer at or upstream of an asset (its downstream transformer)."""
        for x in self.path_to_root(aid):
            if self.assets[x].asset_type in ("residential_dt", "facility_transformer", "resource_transformer"):
                return x
        return None

    def feeder_of(self, aid):
        for x in self.path_to_root(aid):
            if self.assets[x].asset_type == "primary_feeder":
                return x
        return None

    def counts(self):
        c = {t: 0 for t in TYPES}
        ex, sy = dict(c), dict(c)
        for a in self.assets.values():
            c[a.asset_type] += 1
            (sy if a.evidence_class == "SYNTHETIC_ASSUMED" else ex)[a.asset_type] += 1
        return dict(total=c, existing=ex, synthetic=sy)

    # ---------------------------------------------------------------- validation (stop gate)
    def validate(self, n_homes_expected=None, facilities=("IND-1", "COM-1", "HOS-1", "WTR-1", "DEP-1")):
        """Returns list of check dicts; raise_on_fail() raises if any fails."""
        chk = []
        add = lambda name, ok, detail="": chk.append(dict(check=name, ok=bool(ok), detail=detail))
        roots = [a for a in self.assets.values() if a.parent_asset_id is None]
        add("exactly one external grid root", len(roots) == 1 and roots[0].asset_type == "external_grid",
            str([a.asset_id for a in roots]))
        bad_parent = [a.asset_id for a in self.assets.values()
                      if a.parent_asset_id is not None and a.parent_asset_id not in self.assets]
        add("every parent exists", not bad_parent, str(bad_parent))
        bad_type = [a.asset_id for a in self.assets.values() if a.asset_type not in TYPES]
        add("every asset type known", not bad_type, str(bad_type))
        bad_ev = [a.asset_id for a in self.assets.values() if a.evidence_class not in EVIDENCE]
        add("every evidence class known", not bad_ev, str(bad_ev))
        try:
            for a in self.order:
                self.path_to_root(a)
            add("no cycles", True)
        except TopologyError as e:
            add("no cycles", False, str(e))
        try:
            ss = self.of_type("primary_substation_transformer")
            add("one primary substation transformer", len(ss) == 1, str(ss))
            for t in self.of_type(*TRANSFORMER_TYPES):
                p = self.assets[t].parent_asset_id
                ok = p in self.assets and self.assets[p].asset_type not in ("load_entity", "bus", "pv_connection",
                                                                             "bess_connection", "generator_connection")
                add(f"{t}: valid parent node or substation", ok, str(p))
            for t in self.of_type("residential_dt", "facility_transformer", "resource_transformer"):
                path = self.path_to_root(t)
                add(f"{t}: path to SS-1 through a primary feeder", (ss[0] in path if ss else False)
                    and self.feeder_of(t) is not None, " -> ".join(path))
            for f in self.of_type("primary_feeder"):
                add(f"{f}: parent is the primary busbar", self.assets[self.assets[f].parent_asset_id].asset_type
                    == "primary_busbar")
            # facility supply paths
            for fac in facilities:
                loads = [x for x in self.order if self.assets[x].facility == fac and
                         self.assets[x].asset_type == "load_entity"]
                add(f"{fac}: has load entities", bool(loads), str(len(loads)))
                for l_ in loads:
                    tx = self.transformer_of(l_)
                    path = self.path_to_root(l_)
                    add(f"{fac}/{l_}: downstream transformer and feeder path", tx is not None and
                        self.feeder_of(l_) is not None and (ss[0] in path), f"tx={tx}")
                direct = [l_ for l_ in loads if self.assets[l_].parent_asset_id in
                          (self.of_type("primary_busbar") + ss + self.of_type("primary_feeder"))]
                add(f"{fac}: no load connected directly to SS-1/busbar/feeder (bypassing a transformer)", not direct,
                    str(direct))
            # residential
            dts = self.of_type("residential_dt")
            add("three residential DTs", len(dts) == 3, str(dts))
            tot = sum(self.residential_counts.get(d, 0) for d in dts)
            if n_homes_expected is not None:
                add(f"residential households reconcile to {n_homes_expected}", tot == n_homes_expected,
                    f"{ {d: self.residential_counts.get(d) for d in dts} }")
            # duplicate relationships: same (child, parent) declared twice is impossible in dict; check switching edges
            edges = [(s["from"], s["to"]) for s in self.switching.values()]
            add("no duplicate switching relationships", len(edges) == len(set(edges)), str(edges))
            for sid, s in self.switching.items():
                add(f"{sid}: switching endpoints exist", s["from"] in self.assets and s["to"] in self.assets,
                    f"{s['from']} -> {s['to']}")
            # every flow asset reaches the root
            disc = [a for a in self.order if self.assets[a].asset_type in FLOW_TYPES and
                    self.path_to_root(a)[-1] != roots[0].asset_id] if len(roots) == 1 else ["no root"]
            add("no disconnected asset", not disc, str(disc))
        except (TopologyError, KeyError) as e:
            add("graph traversable (all structural checks evaluated)", False, f"{type(e).__name__}: {e}")
        return chk

    def raise_on_fail(self, checks):
        bad = [c for c in checks if not c["ok"]]
        if bad:
            raise TopologyError("; ".join(f"{c['check']} ({c['detail']})" for c in bad))

    # ---------------------------------------------------------------- outage propagation and tie transfer
    def de_energised_by(self, failed):
        """Assets electrically downstream of a failed asset (including itself). Switching edges do not re-energise
        anything here; tie transfer is checked separately with tie_transfer()."""
        return {failed, *self.descendants(failed)}

    def tie_transfer(self, tie_id, faulted_feeder, transfer_nodes, flows_kw, limits_kw):
        """Check a normally-open tie transfer: declared tie, faulted section isolated, receiving section de-energised,
        whole transformer nodes, transferred load within the tie rating and the remaining capacity of the healthy
        feeder and SS-1 in every block. flows_kw: {asset: (96,)}, limits_kw: {asset: kW}. Returns dict."""
        if tie_id not in self.switching:
            return dict(feasible=False, reason=f"no declared tie {tie_id}")
        t = self.switching[tie_id]
        if not t.get("normally_open", False):
            return dict(feasible=False, reason="tie is not normally open")
        if not t.get("available", True):
            return dict(feasible=False, reason="tie not available")
        healthy = t["from"]
        if healthy == faulted_feeder:
            return dict(feasible=False, reason="cannot transfer onto the faulted feeder")
        sect = set(t.get("section_nodes", []))
        bad = [n for n in transfer_nodes if n not in sect]
        if bad:
            return dict(feasible=False, reason=f"nodes outside the tie's section: {bad}")
        for n in transfer_nodes:
            if self.assets[n].asset_type not in ("residential_dt", "facility_transformer", "resource_transformer",
                                                 "consumer_substation", "ht_connection"):
                return dict(feasible=False, reason=f"{n}: only whole transformer nodes may be transferred")
        load = sum((np.asarray(flows_kw[n], float) for n in transfer_nodes), np.zeros(BLOCKS))
        tie_kw = float(t["capacity_kva"]) * float(t.get("power_factor", 0.9))
        hf = np.asarray(flows_kw[healthy], float) + load
        ss = self.of_type("primary_substation_transformer")[0]
        ssf = np.asarray(flows_kw[ss], float)          # SS-1 total unchanged: the faulted feeder's load moved
        over = dict(tie=float(np.clip(load - tie_kw, 0, None).max()),
                    healthy_feeder=float(np.clip(hf - limits_kw[healthy], 0, None).max()),
                    substation=float(np.clip(ssf - limits_kw[ss], 0, None).max()))
        ok = all(v <= 1e-6 for v in over.values())
        return dict(feasible=ok, reason="within limits" if ok else "limit exceeded", max_excess_kw=over,
                    transferred_peak_kw=float(load.max()), tie_limit_kw=tie_kw)

    # ---------------------------------------------------------------- export
    def inventory_rows(self):
        out = []
        for aid in self.order:
            a = self.assets[aid]
            out.append(dict(asset_id=a.asset_id, asset_type=a.asset_type, parent_asset_id=a.parent_asset_id,
                            upstream_asset_id=a.parent_asset_id, downstream_asset_ids=self.children(aid),
                            feeder_id=self.feeder_of(aid) if a.asset_type != "external_grid" else None,
                            node_id=a.node_id, rated_voltage_kv=a.rated_voltage_kv,
                            rated_capacity_kva=a.rated_capacity_kva, rated_kw_equivalent=a.rated_kw_equivalent,
                            connected_load_kw=a.meta.get("connected_load_kw"), power_factor=a.power_factor,
                            ownership=a.ownership, connection_type=a.connection_type, evidence_class=a.evidence_class,
                            source_file=a.source_file, source_field=a.source_field,
                            assumption_reference=a.assumption_reference, operational_status=a.operational_status,
                            sector=a.sector, facility=a.facility))
        return out


# ============================================================================================ builder
CITY_FILE = "cities/reference_city.json"
REL_FILE = "cities/reference_city_reliability.json"

# facility load entities: (facility, entity id, bus suffix, component names it aggregates from sectors.py)
FACILITY_LOADS = {
    "IND-1": [("IND-1-L-CRIT", "LV", ["process-critical baseload"], "process-critical (protected)"),
              ("IND-1-L-PUMP", "LV", ["process pumps (intermediate tank)"], "process pumps"),
              ("IND-1-L-COMP", "LV", ["compressors (air receiver)"], "compressors"),
              ("IND-1-L-MOTOR", "LV", ["motors (granulation line)"], "granulation motors"),
              ("IND-1-L-AUX", "LV", ["auxiliary (effluent treatment, fans)"], "auxiliary / cooling fans")],
    "COM-1": [("COM-1-L-BASE", "LV", ["lighting, plug loads, lifts"], "lighting, plug loads, lifts"),
              ("COM-1-L-HVAC", "LV", ["HVAC (building thermal mass)"], "HVAC"),
              ("COM-1-L-REFR", "LV", ["refrigeration (cold rooms)"], "refrigeration")],
    "HOS-1": [("HOS-1-L-CRIT", "ESS", ["critical: ICU, OT, imaging, lifts, life safety"], "clinically critical"),
              ("HOS-1-L-CHVAC", "ESS", ["critical-zone HVAC (ICU, OT)"], "critical-zone HVAC"),
              ("HOS-1-L-HVAC", "NES", ["discretionary HVAC (wards, admin)"], "discretionary HVAC"),
              ("HOS-1-L-LAUN", "NES", ["laundry / CSSD batch"], "laundry / CSSD"),
              ("HOS-1-L-HW", "NES", ["water heating (insulated tank)"], "water heating")],
    "WTR-1": [("WTR-1-L-PUMP", "LV", ["pumps -> service reservoir"], "pumps"),
              ("WTR-1-L-AUX", "LV", ["station auxiliaries"], "station auxiliaries")],
    "DEP-1": [("DEP-1-L-CHG", "LV", ["@ev"], "16 depot chargers (e-bus, e-van sessions)"),
              ("DEP-1-L-AUX", "LV", ["depot auxiliaries"], "depot auxiliaries")],
}
SECTOR = {"IND-1": "industrial", "COM-1": "commercial", "HOS-1": "institutional", "WTR-1": "municipal",
          "DEP-1": "transport", "BESS-1": "resource"}


def build(scenario=None, feeder_name=None, ind_tx_case="base", rd=None, residential_counts=None):
    """Build the complete hierarchy. scenario: a reference_city scenario id (node capacity overrides) or None.
    residential_counts: {DT id: homes}; computed from the feeder scenario (homes_per_kva x rating) when None, or from
    the built Engine 2 Network when rd is given."""
    from suryasetu.city import City
    from suryasetu.feeder import FeederConfig
    from . import assumptions as AS

    city = City.load("reference_city", scenario)
    fname = feeder_name or city.residential["feeder"]
    fcfg = FeederConfig.load(fname)
    rel = json.loads((ROOT / REL_FILE).read_text(encoding="utf-8"))
    A = []
    n = city.nodes
    cf = CITY_FILE
    A.append(NetAsset("GRID-33", "external_grid", None, rated_voltage_kv="33", evidence_class="EXISTING_CONFIGURED",
                      source_file=cf, source_field="nodes[GRID-33]", connection_type="grid supply point",
                      ownership=None, meta=dict(note="upstream not modelled")))
    s = n["SS-1"]
    A.append(NetAsset("SS-1", "primary_substation_transformer", "GRID-33", rated_voltage_kv="33/11",
                      rated_capacity_kva=s.capacity_kva, power_factor=s.power_factor,
                      evidence_class="EXISTING_CONFIGURED", source_file=cf, source_field="nodes[SS-1].capacity_kva",
                      assumption_reference="config label SYNTHETIC / ASSUMED", connection_type="33/11 kV substation"))
    A.append(NetAsset("SS-1-BUS", "primary_busbar", "SS-1", rated_voltage_kv="11", evidence_class="SYNTHETIC_ASSUMED",
                      assumption_reference="A11E-01", connection_type="11 kV busbar (zero-impedance node, no own rating)"))
    for pf in ("PF-1", "PF-2", "PF-3"):
        x = n[pf]
        A.append(NetAsset(pf, "primary_feeder", "SS-1-BUS", feeder_id=pf, rated_voltage_kv="11",
                          rated_capacity_kva=x.capacity_kva, power_factor=x.power_factor,
                          evidence_class="EXISTING_CONFIGURED", source_file=cf, source_field=f"nodes[{pf}].capacity_kva",
                          assumption_reference="config label SYNTHETIC / ASSUMED", connection_type="11 kV feeder"))
    # ---- residential FDR-01 (Engine 2)
    ff = f"feeders/{fname}.json"
    fd = fcfg.feeder
    A.append(NetAsset(fd.id, "residential_feeder", city.residential["parent"], rated_voltage_kv=str(fd.voltage_kv),
                      rated_capacity_kva=fd.head_capacity_kva, power_factor=fd.head_power_factor,
                      evidence_class="EXISTING_CONFIGURED", source_file=ff, source_field="feeder.head_capacity_kva",
                      connection_type="11 kV residential feeder head (Engine 2)", sector="residential",
                      meta=dict(city_source=f"{cf}:residential")))
    for b in fcfg.branches:
        A.append(NetAsset(b.id, "branch_node", b.parent, rated_capacity_kva=b.capacity_kva,
                          power_factor=fd.head_power_factor if b.capacity_kva else None,
                          evidence_class="EXISTING_CONFIGURED", source_file=ff, source_field=f"branches[{b.id}]",
                          connection_type="feeder section (network node, not a substation)", sector="residential"))
    if residential_counts is None:
        residential_counts = {t.id: fcfg.scenario_for(t).homes for t in fcfg.transformers}
    for t in fcfg.transformers:
        A.append(NetAsset(t.id, "residential_dt", t.branch, rated_voltage_kv="11/0.433", rated_capacity_kva=t.rating_kva,
                          power_factor=t.power_factor, evidence_class="EXISTING_CONFIGURED", source_file=ff,
                          source_field=f"transformers[{t.id}].rating_kva", sector="residential",
                          connection_type="distribution transformer", assumption_reference="config: illustrative",
                          meta=dict(capacity_limit_pu=t.capacity_limit_pu, households=residential_counts.get(t.id))))
        A.append(NetAsset(f"{t.id}-LV", "bus", t.id, rated_voltage_kv="0.433", evidence_class="SYNTHETIC_ASSUMED",
                          assumption_reference="A11E-02", connection_type="LV customer bus (aggregate of household "
                          "service connections)", sector="residential"))
        A.append(NetAsset(f"{t.id}-HOMES", "load_entity", f"{t.id}-LV", evidence_class="EXISTING_CODE_DERIVED",
                          source_file=ff, source_field="scenario (Engine 2 households)", sector="residential",
                          connection_type=f"{residential_counts.get(t.id)} households (aggregate; per-home data "
                          "internal)", meta=dict(households=residential_counts.get(t.id))))
        A.append(NetAsset(f"{t.id}-PV", "pv_connection", f"{t.id}-LV", evidence_class="EXISTING_CODE_DERIVED",
                          source_file=ff, source_field="scenario.pv_share", sector="residential",
                          connection_type="behind-the-meter rooftop PV (aggregate of household systems)"))
    # ---- facilities
    ind_kva = AS.value("IND1_TX_KVA", ind_tx_case)
    fac_tx = {"COM-1": "DT-C1", "HOS-1": "DT-H1", "WTR-1": "DT-W1", "DEP-1": "DT-T1"}
    for fac, tx in fac_tx.items():
        x = n[tx]
        A.append(NetAsset(tx, "facility_transformer", x.parent, feeder_id=x.parent, rated_voltage_kv="11/0.433",
                          rated_capacity_kva=x.capacity_kva, power_factor=x.power_factor,
                          evidence_class="EXISTING_CONFIGURED", source_file=cf, source_field=f"nodes[{tx}].capacity_kva",
                          assumption_reference="config label SYNTHETIC / ASSUMED", sector=SECTOR[fac], facility=fac,
                          connection_type=x.description, ownership=None))
    # IND-1: existing HT connection -> SYNTHETIC consumer substation + transformer + LV process bus
    x = n["IND-1-HT"]
    A.append(NetAsset("IND-1-HT", "ht_connection", x.parent, rated_voltage_kv="11", rated_capacity_kva=x.capacity_kva,
                      power_factor=x.power_factor, evidence_class="EXISTING_CONFIGURED", source_file=cf,
                      source_field="nodes[IND-1-HT].capacity_kva", connection_type="HT consumer connection (contract "
                      "demand; metering point)", sector="industrial", facility="IND-1"))
    A.append(NetAsset("IND-1-SS", "consumer_substation", "IND-1-HT", rated_voltage_kv="11", sector="industrial",
                      facility="IND-1", evidence_class="SYNTHETIC_ASSUMED", assumption_reference="A11E-03",
                      ownership="consumer (ASSUMED)", connection_type="consumer 11 kV switchgear and transformer room"))
    A.append(NetAsset("IND-1-TX1", "facility_transformer", "IND-1-SS", rated_voltage_kv="11/0.433",
                      rated_capacity_kva=ind_kva, power_factor=AS.value("FACILITY_PF", "base"), sector="industrial",
                      facility="IND-1", evidence_class="SYNTHETIC_ASSUMED", assumption_reference="A11E-04",
                      ownership="consumer (ASSUMED)", connection_type="consumer step-down transformer"))
    A.append(NetAsset("BESS-1-TX", "resource_transformer", n["BESS-1-TX"].parent, rated_voltage_kv="11/0.433",
                      rated_capacity_kva=n["BESS-1-TX"].capacity_kva, power_factor=n["BESS-1-TX"].power_factor,
                      evidence_class="EXISTING_CONFIGURED", source_file=cf, source_field="nodes[BESS-1-TX]",
                      sector="resource", facility="BESS-1", connection_type="battery connection transformer"))
    buses = {"IND-1": ("IND-1-TX1", ["LV"]), "COM-1": ("DT-C1", ["LV"]), "HOS-1": ("DT-H1", ["LV", "ESS", "NES"]),
             "WTR-1": ("DT-W1", ["LV"]), "DEP-1": ("DT-T1", ["LV"]), "BESS-1": ("BESS-1-TX", ["LV"])}
    for fac, (tx, names) in buses.items():
        for b in names:
            parent = tx if b == "LV" else f"{fac}-LV"
            ref = "A11E-05" if fac != "HOS-1" or b == "LV" else "A11E-06"
            A.append(NetAsset(f"{fac}-{b}", "bus", parent, rated_voltage_kv="0.433", sector=SECTOR[fac], facility=fac,
                              evidence_class="SYNTHETIC_ASSUMED", assumption_reference=ref,
                              connection_type={"LV": "facility main LV bus", "ESS": "essential (critical) bus",
                                               "NES": "non-essential bus"}[b]))
    for fac, rows in FACILITY_LOADS.items():
        for eid, bus, comps, desc in rows:
            A.append(NetAsset(eid, "load_entity", f"{fac}-{bus}", sector=SECTOR[fac], facility=fac,
                              evidence_class="EXISTING_CONFIGURED", source_file=cf, source_field=f"assets[{fac}].params",
                              connection_type=desc, meta=dict(components=comps)))
    A.append(NetAsset("COM-1-PV", "pv_connection", "COM-1-LV", sector="commercial", facility="COM-1",
                      evidence_class="EXISTING_CONFIGURED", source_file=cf, source_field="assets[COM-1].params.pv_kwp",
                      meta=dict(kwp=150)))
    A.append(NetAsset("WTR-1-PV", "pv_connection", "WTR-1-LV", sector="municipal", facility="WTR-1",
                      evidence_class="EXISTING_CONFIGURED", source_file=cf, source_field="assets[WTR-1].params.pv_kwp",
                      meta=dict(kwp=200)))
    A.append(NetAsset("BESS-1", "bess_connection", "BESS-1-LV", sector="resource", facility="BESS-1",
                      evidence_class="EXISTING_CONFIGURED", source_file=cf, source_field="assets[BESS-1].params",
                      meta=dict(energy_kwh=600, power_kw=250)))
    for b in rel["backup"]:
        if b["id"] == "DG-H1":
            A.append(NetAsset("DG-H1", "generator_connection", "HOS-1-ESS", rated_capacity_kva=b["rated_kva"],
                              power_factor=b["power_factor"], sector="institutional", facility="HOS-1",
                              evidence_class="EXISTING_CONFIGURED", source_file=REL_FILE, source_field="backup[DG-H1]",
                              operational_status="standby (backup only; not a grid supply)",
                              connection_type="diesel generator on the essential bus"))
        if b["id"] == "BESS-H1":
            A.append(NetAsset("BESS-H1", "bess_connection", "HOS-1-ESS", sector="institutional", facility="HOS-1",
                              evidence_class="EXISTING_CONFIGURED", source_file=REL_FILE, source_field="backup[BESS-H1]",
                              operational_status="HYPOTHETICAL (reliability scenario R6b only; not in normal operation)",
                              meta=dict(energy_kwh=b["energy_kwh"], inverter_kw=b["inverter_kw"])))
    switching = {}
    for s_ in rel.get("sectionalisers", []):
        switching[s_["id"]] = dict(type="sectionaliser", **{"from": s_["feeder"], "to": s_["downstream_nodes"][0]},
                                   normally_open=not s_["normally_closed"], section_nodes=s_["downstream_nodes"],
                                   evidence_class="EXISTING_CONFIGURED", source_file=REL_FILE)
    for t in rel.get("ties", []):
        sect = next(s_["downstream_nodes"] for s_ in rel["sectionalisers"] if s_["id"] == t["to_section"])
        switching[t["id"]] = dict(type="tie", **{"from": t["from_node"], "to": sect[0]}, normally_open=t["normally_open"],
                                  available=t["available"], capacity_kva=t["capacity_kva"],
                                  power_factor=t["power_factor"], switching_minutes=t["switching_minutes"],
                                  section_nodes=sect, conditions=t["conditions"], evidence_class="EXISTING_CONFIGURED",
                                  source_file=REL_FILE)
    net = CityNetwork(A, switching, residential_counts, scenario)
    net.city, net.feeder_cfg = city, fcfg
    return net


def limits_kw(net, pf_override=None):
    """Active-power proxy limit of every rated flow asset: kVA x pf (pf_override replaces every pf if given).
    Residential DTs also apply their capacity_limit_pu. Assets without a rating have no limit (not assessable)."""
    out = {}
    for aid, a in net.assets.items():
        if a.asset_type in ("switching_device", "load_entity", "pv_connection", "bess_connection",
                            "generator_connection") or a.rated_capacity_kva is None:
            continue
        pf = pf_override if pf_override is not None else a.power_factor
        if pf is None:
            continue
        lim = float(a.rated_capacity_kva) * float(pf) * float(a.meta.get("capacity_limit_pu", 1.0))
        out[aid] = lim
    return out


def aggregate(net, leaf_kw):
    """Active-power flow through every asset: sum of the net load of every leaf at or below it.
    leaf_kw: {leaf asset id (load_entity / pv_connection / bess_connection): (96,) kW, + import, - export}.
    A leaf may appear once only, so a facility load cannot be counted twice."""
    flows = {aid: np.zeros(BLOCKS) for aid in net.order}
    for leaf, s in leaf_kw.items():
        if leaf not in net.assets:
            raise TopologyError(f"unknown leaf {leaf}")
        if net.children(leaf):
            raise TopologyError(f"{leaf} is not a leaf (would double count)")
        v = np.asarray(s, float)
        for x in net.path_to_root(leaf):
            flows[x] = flows[x] + v
    return flows


def check_limits(net, flows, lims, tol=1e-3):
    """Loading proxy and overload of every limited asset. Unrated assets are 'NOT_ASSESSABLE'."""
    out = {}
    for aid in net.order:
        a = net.assets[aid]
        if a.asset_type in ("load_entity", "pv_connection", "bess_connection", "generator_connection", "bus",
                            "external_grid"):
            continue
        f = np.asarray(flows[aid], float)
        if aid not in lims:
            out[aid] = dict(status="NOT_ASSESSABLE", reason="no rating configured or assumed", peak_kw=float(f.max()),
                            min_kw=float(f.min()))
            continue
        L = lims[aid]
        over = np.clip(np.abs(f) - L, 0, None)
        out[aid] = dict(status="OVERLOAD" if over.max() > tol else "WITHIN_LIMIT", limit_kw=L,
                        peak_kw=float(f.max()), min_kw=float(f.min()), peak_block=int(np.abs(f).argmax()),
                        loading_proxy_pct=float(np.abs(f).max() / L * 100), overload_kwh=float(over.sum() * DT_H),
                        overload_blocks=int((over > tol).sum()), max_excess_kw=float(over.max()))
    return out
