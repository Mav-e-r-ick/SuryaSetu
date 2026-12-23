"""
Stage 11C: customer and facility profiles, network mapping and participation cohorts.

Everything here describes customers that ALREADY EXIST in the model; nothing is invented:
  residential  one profile per Engine 2 home on FDR-01 (408 = DT-01 200 + DT-02 128 + DT-03 80). The homes are a
               synthetic population built from 84 real CEEW meters (copies), so a profile is a modelled connection
               entity, not a real household. Personas and participation are a SYNTHETIC COHORT ASSUMPTION.
  facilities   the five reference-city sites (IND-1, COM-1, HOS-1, WTR-1, DEP-1), each a single representative site
               with population_weight 1, plus BESS-1 as a utility resource (not a customer).
A connection whose network node cannot be resolved is mapped INSUFFICIENT_DATA; it is never guessed.
Archetypes with no model (batch manufacturing, steel, separate office, school, public charging, data centre,
household battery) are listed as NOT_MODELLED.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .config import BLOCKS, DT_H
from .simulate import flatten

ROOT = Path(__file__).resolve().parents[1]
SYNTH = "SYNTHETIC COHORT ASSUMPTION"
PROTECTED, ELIGIBLE, UNCLASSIFIED, UTILITY = "PROTECTED", "ELIGIBLE", "UNCLASSIFIED", "UTILITY_RESOURCE"
PROVENANCE_CLASSES = ("MEASURED", "OFFICIAL_STATISTICS", "INDUSTRY_BENCHMARK", "MODELLED_FROM_REAL_INPUTS",
                      "SYNTHETIC_ASSUMED", "MISSING")
MAPPED, INSUFFICIENT = "MAPPED", "INSUFFICIENT_DATA"


def load_config(name="reference_city_customers"):
    return json.loads((ROOT / "cities" / f"{name}.json").read_text(encoding="utf-8"))


@dataclass
class CustomerProfile:
    customer_id: str
    facility_id: str | None
    sector: str
    archetype: str
    representation_level: str
    population_weight: float
    connection_id: str | None
    network_node_id: str | None
    feeder_id: str | None
    branch_id: str | None
    transformer_id: str | None
    connection_type: str
    baseline_demand: dict                    # kWh/day and peak kW on the study date (expected conditions)
    demand_profile_id: str
    operating_schedule: str
    criticality: str
    protected_loads: list
    available_assets: list
    flexible_assets: list                    # allowlisted, existing assets only
    operating_constraints: list
    participation_status: str                # NOT_ENROLLED | ELIGIBLE | UTILITY_RESOURCE | INSUFFICIENT_DATA
    consent_preferences: dict
    comfort_or_service_bounds: dict
    data_provenance: dict
    model_fidelity: str
    mapping_status: str = MAPPED
    network_path: list = field(default_factory=list)
    persona: str | None = None

    def to_json(self):
        return asdict(self)


# ------------------------------------------------------------------------------------------------ classification
def classify_store(cfg, asset_id, store):
    """Allowlist class of one existing store: PROTECTED / ELIGIBLE / UTILITY_RESOURCE, or UNCLASSIFIED (not eligible)."""
    for e in cfg["allowlist"]:
        if e["asset"] != asset_id:
            continue
        if ("name" in e and e["name"] == store.name) or ("kind" in e and e["kind"] == store.kind):
            return e["class"], e["reason"]
    return UNCLASSIFIED, "not on the flexibility allowlist: not eligible"


def has_envelope(store):
    """A store is planable only with explicit inventory bounds and a stated service requirement."""
    return store.s_min is not None and store.s_max is not None and bool(store.service)


# ------------------------------------------------------------------------------------------------ network mapping
def resolve_mapping(city, node_id):
    """(status, path to root). An unknown or missing node is INSUFFICIENT_DATA."""
    if not node_id or node_id not in city.nodes:
        return INSUFFICIENT, []
    return MAPPED, city.path_to_root(node_id)


def _branch_of(fcfg):
    """Deepest branch above each transformer of an Engine 2 feeder configuration."""
    out = {}
    for t in fcfg.transformers:
        cands = [b for b in fcfg.branches if t.id in fcfg.transformers_under(b.id)]
        out[t.id] = min(cands, key=lambda b: len(list(fcfg.transformers_under(b.id)))).id if cands else None
    return out


# ------------------------------------------------------------------------------------------------ cohorts
def nested_participants(eligible_ids, share, seed):
    """Seeded nested ranking: the participants at a lower share are always a subset of those at a higher share."""
    ids = sorted(eligible_ids)
    order = np.random.default_rng(int(seed)).permutation(len(ids))
    n = int(round(share * len(ids)))
    return [ids[i] for i in order[:n]]


def assign_personas(ids, personas, seed):
    """Seeded persona per household id, in proportion to the configured shares (largest remainder)."""
    ids = sorted(ids)
    names = list(personas)
    shares = np.array([personas[p]["share"] for p in names], float)
    raw = shares / shares.sum() * len(ids)
    cnt = np.floor(raw).astype(int)
    for i in np.argsort(-(raw - cnt))[: len(ids) - cnt.sum()]:
        cnt[i] += 1
    labels = np.repeat(names, cnt)
    perm = np.random.default_rng(int(seed)).permutation(len(ids))
    return {ids[k]: str(labels[j]) for j, k in enumerate(perm)}


# ------------------------------------------------------------------------------------------------ builders
def residential_profiles(city, net, date, cfg):
    """One profile per Engine 2 home (network objects only; no simulation is run)."""
    rc = cfg["residential"]
    d = pd.Timestamp(date)
    branch = _branch_of(net.cfg)
    st, path = resolve_mapping(city, city.residential["node"])
    out = []
    for t in net.cfg.transformers:
        homes, act = net.dt[t.id].day(d)
        for h in homes:
            devs = list(h.devices)
            kinds = [x.kind for x in devs]
            dev_kwh = sum(float(np.sum(x.baseline_kw)) for x in devs) * DT_H
            base = act.base_kw[h.idx]
            flex = [k for k in kinds if k in rc["eligible_device_kinds"]]
            cid = f"RES-{t.id}-{h.idx:03d}"
            out.append(CustomerProfile(
                customer_id=cid, facility_id=None, sector="residential",
                archetype="household with flexible devices" if flex else "household without flexible devices",
                representation_level=rc["representation_level"], population_weight=float(rc["population_weight"]),
                connection_id=f"CONN-{t.id}-{h.idx:03d}", network_node_id=t.id, feeder_id=rc["feeder_id"],
                branch_id=branch[t.id], transformer_id=t.id, connection_type="LT single-phase (modelled)",
                baseline_demand=dict(date=str(d.date()), base_kwh=float(base.sum() * DT_H), device_baseline_kwh=dev_kwh,
                                     rooftop_pv_kwp=float(h.rooftop_kwp)),
                demand_profile_id=h.rules.get("uid", cid), operating_schedule="household (real meter pattern)",
                criticality="residential", protected_loads=["base load (never dispatched)"],
                available_assets=kinds, flexible_assets=flex,
                operating_constraints=[f"{x.kind}: Engine 2 service model (departure energy / comfort band / "
                                       f"water readiness)" for x in devs],
                participation_status="ELIGIBLE" if flex else "NOT_ENROLLED",
                consent_preferences=dict(basis=SYNTH),
                comfort_or_service_bounds=dict(ac_max_band_k=rc["comfort"]["max_band_k"]) if "ac" in kinds else {},
                data_provenance=dict(provenance_class="MODELLED_FROM_REAL_INPUTS",
                                     load="REAL meter (CEEW 2020), repeated across homes; licence unverified",
                                     devices="MODELLED (Engine 2)", meter_uid=h.rules.get("uid"), persona=SYNTH),
                model_fidelity="Engine 2 household model (15-min, active power)", mapping_status=st,
                network_path=[t.id, branch[t.id]] + path))
    return out


def facility_profiles(city, assets, cfg):
    out = []
    for a in assets:
        fc = cfg["facilities"].get(a.id, {})
        st, path = resolve_mapping(city, a.node)
        flex, prot, cons, avail = [], [], [], []
        for f in a.fixed:
            avail.append(f.name)
            if f.protected:
                prot.append(dict(name=f.name, category=f.category, source="protected fixed load"))
        for s in a.stores:
            avail.append(s.name)
            cl, why = classify_store(cfg, a.id, s)
            if cl in (ELIGIBLE, UTILITY) and has_envelope(s):
                flex.append(s.name)
            elif cl == PROTECTED:
                prot.append(dict(name=s.name, category="protected store", source=why))
            cons.append(dict(store=s.name, service=s.service, allowlist=cl))
        exp = sum(f.kw_fc for f in a.fixed) if a.fixed else np.zeros(BLOCKS)
        utility = bool(fc.get("utility_owned"))
        out.append(CustomerProfile(
            customer_id=a.id if not utility else f"UTILITY-{a.id}", facility_id=fc.get("facility_id"), sector=a.sector,
            archetype=fc.get("archetype", a.description), representation_level="single representative site",
            population_weight=1.0, connection_id=f"CONN-{a.id}", network_node_id=a.node,
            feeder_id=path[1] if len(path) > 1 else None, branch_id=None, transformer_id=a.node,
            connection_type=fc.get("connection_type", "unknown"),
            baseline_demand=dict(fixed_expected_kwh=float(np.sum(exp) * DT_H), contract_kw=a.meta.get("contract_kw")),
            demand_profile_id=f"sectors.{a.sector}:{a.id}", operating_schedule=fc.get("operating_schedule", "unknown"),
            criticality=fc.get("criticality", "unknown"), protected_loads=prot, available_assets=avail,
            flexible_assets=flex, operating_constraints=cons,
            participation_status=UTILITY if utility else ("ELIGIBLE" if flex else "NOT_ENROLLED"),
            consent_preferences=dict(basis="utility resource: no consent" if utility else SYNTH),
            comfort_or_service_bounds={s.name: s.service for s in a.stores},
            data_provenance=dict(provenance_class="SYNTHETIC_ASSUMED",
                                 model="SYNTHETIC / ASSUMED sector model (city PoC)", weather="REAL (NASA POWER)"),
            model_fidelity="aggregated operating model (15-min, active power); not a process twin",
            mapping_status=st, network_path=path))
    return out


def unmapped_profile(city, cfg):
    """Test fixture: a connection without a network node -> INSUFFICIENT_DATA (never guessed)."""
    u = cfg["unmapped_example"]
    st, path = resolve_mapping(city, u.get("network_node_id"))
    return CustomerProfile(
        customer_id=u["customer_id"], facility_id=None, sector=u["sector"], archetype=u["archetype"],
        representation_level="fixture", population_weight=1.0, connection_id=None, network_node_id=None,
        feeder_id=None, branch_id=None, transformer_id=None, connection_type="unknown", baseline_demand={},
        demand_profile_id="none", operating_schedule="unknown", criticality="unknown", protected_loads=[],
        available_assets=[], flexible_assets=[], operating_constraints=[], participation_status=INSUFFICIENT,
        consent_preferences={}, comfort_or_service_bounds={},
        data_provenance=dict(provenance_class="MISSING", note=u["note"]),
        model_fidelity="none", mapping_status=st, network_path=path)


def build_all(city, assets, net, date, cfg=None):
    cfg = cfg or load_config()
    res = residential_profiles(city, net, date, cfg)
    pers = assign_personas([p.customer_id for p in res if p.flexible_assets], cfg["residential"]["personas"],
                           cfg["residential"]["persona_seed"])
    for p in res:
        p.persona = pers.get(p.customer_id)
    return res + facility_profiles(city, assets, cfg)


def summary(profiles, cfg=None):
    cfg = cfg or load_config()
    res = [p for p in profiles if p.sector == "residential"]
    by_t = {}
    for p in res:
        by_t[p.transformer_id] = by_t.get(p.transformer_id, 0) + 1
    return dict(residential=len(res), residential_by_transformer=by_t,
                residential_with_flexible_assets=sum(bool(p.flexible_assets) for p in res),
                personas={k: sum(p.persona == k for p in res) for k in cfg["residential"]["personas"]},
                facilities=[p.customer_id for p in profiles if p.sector != "residential"],
                not_modelled=cfg["not_modelled"], label=SYNTH)
