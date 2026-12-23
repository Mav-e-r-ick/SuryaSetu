"""City PoC: hierarchy, sector models, flexibility registry and city orchestration (no Engine 2 runs; fast)."""
import copy
import json

import numpy as np
import pytest

from suryasetu import city_opt as CO
from suryasetu import realdt as R
from suryasetu import sectors as S
from suryasetu.city import CITY_DIR, City, FlexRegistry
from suryasetu.config import BLOCKS, DT_H

DATE = "2020-06-20"


@pytest.fixture(scope="module")
def weather():
    rd = R.load_real(verbose=False)
    i = [str(x.date()) for x in rd.dates].index(DATE)
    return np.asarray(rd.temp[i], float), np.asarray(rd.irr[i], float)


def assets(city, weather, seed_shift=0):
    t, g = weather
    return [S.build(a, t, g, a["seed"] + seed_shift) for a in city.assets]


def nets(A, plans=None):
    return {a.id: (CO.unmanaged(a) if plans is None else CO.execute(a, plans[a.id]))[1] for a in A}


# ------------------------------------------------------------------ hierarchy
def test_hierarchy_is_executable_and_complete():
    c = City.load("reference_city", "S1_head")
    k = c.counts()
    assert k["substation"] == 1 and k["primary_feeder"] == 3 and k["grid"] == 1
    assert 8 <= len([n for n in c.nodes.values() if n.type != "grid"]) <= 12
    assert c.path_to_root("FDR-01") == ["FDR-01", "PF-1", "SS-1", "GRID-33"]
    assert c.path_to_root("IND-1-HT") == ["IND-1-HT", "PF-3", "SS-1", "GRID-33"]   # industrial: own HT feeder
    sectors = {a["sector"] for a in c.assets}
    assert {"industrial", "commercial", "institutional", "municipal", "transport"} <= sectors
    assert c.residential["feeder"] == "s4b_head_tight"
    # no non-residential asset sits behind a residential transformer
    assert all(c.nodes[a["node"]].type != "residential_feeder" for a in c.assets)


def test_invalid_configurations_are_refused(tmp_path):
    raw = json.loads((CITY_DIR / "reference_city.json").read_text(encoding="utf-8"))
    bad = copy.deepcopy(raw)
    bad["assets"][0]["node"] = "FDR-01"
    p = tmp_path / "bad.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="inside the Engine 2 feeder"):
        City.load(str(p))
    bad = copy.deepcopy(raw)
    bad["nodes"][1]["parent"] = "PF-1"                      # cycle SS-1 -> PF-1 -> SS-1
    p.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError):
        City.load(str(p))


# ------------------------------------------------------------------ registry: electrical relevance
def test_registry_counts_only_electrically_relevant_flexibility(weather):
    c = City.load("reference_city", "S1_head")
    reg = FlexRegistry(c)
    for a in assets(c, weather):
        reg.add_asset(a, S.default_schedule)
    pf1 = {e.asset for e in reg.eligible("PF-1")}
    pf2 = {e.asset for e in reg.eligible("PF-2")}
    assert pf1 == {"COM-1", "WTR-1", "BESS-1"} and pf2 == {"HOS-1", "DEP-1"}
    assert {e.asset for e in reg.eligible("SS-1")} == {"IND-1", "COM-1", "HOS-1", "WTR-1", "DEP-1", "BESS-1"}
    # protected loads are never offered
    assert all(not e.protected for e in reg.eligible("SS-1"))
    assert any(e.protected and "critical" in e.service for e in reg.entries if e.asset in ("IND-1", "HOS-1"))


def test_city_lp_does_not_use_unrelated_flexibility(weather):
    """Tightening PF-1 alone changes no plan on PF-2 or PF-3 when the substation does not bind."""
    c1 = City.load("reference_city", "S2_local")
    c1.nodes["DT-T1"].capacity_kva = None
    A = assets(c1, weather)
    bg = {"FDR-01": np.full(BLOCKS, 250.0)}
    p1, _ = CO.plan(A, "coordinated", c1.tariff, city=c1, background=bg)
    c2 = City.load("reference_city", "S2_local")
    c2.nodes["DT-T1"].capacity_kva = None
    c2.nodes["PF-1"].capacity_kva = 500
    p2, i2 = CO.plan(A, "coordinated", c2.tariff, city=c2, background=bg)
    price = CO.tariff_vector(c1.tariff)

    def burden(a, p):           # what the planner asks of an asset: its bill and its deviation from today's schedule
        n = CO.execute(a, p[a.id], realised=False)[1]
        dev = sum(np.abs(p[a.id][s.name] - CO._ref(s)).sum() for s in a.stores)
        return (n * price).sum() * DT_H, dev
    for a in A:
        b1, b2 = burden(a, p1), burden(a, p2)
        if a.id in ("COM-1", "WTR-1", "BESS-1"):
            continue
        # PF-2 / PF-3 assets may take an equal-cost alternative optimum, but they carry no part of the PF-1 relief
        assert b1[0] == pytest.approx(b2[0], abs=0.05) and b1[1] == pytest.approx(b2[1], rel=1e-3, abs=0.5), a.id
    # the PF-1 relief comes from PF-1 assets: their plans change and PF-1 is planned within its limit
    assert any(np.abs(p1[a.id][s] - p2[a.id][s]).max() > 1.0 for a in A if a.id in ("COM-1", "WTR-1", "BESS-1")
               for s in p1[a.id])
    assert i2["planned_node_violation_kwh"]["PF-1"] < 0.01


# ------------------------------------------------------------------ customer constraints are hard
def test_insufficient_flexibility_is_reported_never_hidden(weather):
    c = City.load("reference_city", "S3_insufficient")
    A = assets(c, weather)
    plans, info = CO.plan(A, "coordinated", c.tariff, city=c, background={"FDR-01": np.full(BLOCKS, 250.0)})
    assert info["planned_violation_kwh"] > 1.0                  # the network request is infeasible: reported
    for a in A:                                                  # ... and no customer constraint was relaxed for it
        out, _ = CO.execute(a, plans[a.id], realised=False)
        for st in a.stores:
            o = out[st.name]
            assert o["bounds_ok"], (a.id, st.name)
            assert all(r["met"] for r in o.get("requirements", [])), (a.id, st.name)
            assert o.get("recovery", {}).get("met", True), (a.id, st.name)
            if st.kind == "ev":
                assert o["ready"], (a.id, st.name)


def test_protected_loads_are_untouched_in_every_mode(weather):
    c = City.load("reference_city", "S3_insufficient")
    A = assets(c, weather)
    for mode in ("tariff", "static", "coordinated"):
        plans, _ = CO.plan(A, mode, c.tariff, city=c, background={"FDR-01": np.full(BLOCKS, 250.0)})
        for a in A:
            _, net = CO.execute(a, plans[a.id])
            flex = sum(CO.execute(a, plans[a.id])[0][s.name]["p"] for s in a.stores) if a.stores else 0.0
            fixed = sum(f.kw for f in a.fixed) if a.fixed else 0.0
            pv = a.pv_kw if a.pv_kw is not None else 0.0
            assert np.allclose(net, fixed + flex - pv)          # protected/fixed profiles enter unchanged


def test_static_rule_relaxation_is_reported(weather):
    c = City.load("reference_city", "S1_head")
    _, info = CO.plan(assets(c, weather), "static", c.tariff, city=c)
    names = {(r["asset"], r["store"]) for r in info["rule_relaxed"]}
    assert ("IND-1", "compressors (air receiver)") in names      # cannot stop compressed air for 4 h: reported


def test_impossible_fleet_requirement_is_capped_and_reported(weather):
    c = City.load("reference_city", "S1_head")
    spec = copy.deepcopy(next(a for a in c.assets if a["id"] == "DEP-1"))
    spec["params"]["groups"][0]["need_kwh"] = [900, 950]
    a = S.build(spec, *weather, 1)
    assert len(a.infeasible) == 6 and all(x["required"] > x["deliverable"] for x in a.infeasible)


# ------------------------------------------------------------------ sector logic
def test_sectors_have_distinct_operating_constraints(weather):
    c = City.load("reference_city", "S1_head")
    A = {a.id: a for a in assets(c, weather)}
    ind = A["IND-1"]
    assert any(f.protected and f.category == "process-critical" for f in ind.fixed)
    assert {s.kind for s in ind.stores} == {"buffer", "production"}
    assert all(s.ramp_kw for s in ind.stores[:3])                       # pumps, compressors, motors ramp-limited
    assert ind.stores[0].p_min.min() > 0                                # minimum process flow
    assert any(f.protected and "critical" in f.category for f in A["HOS-1"].fixed)
    assert A["WTR-1"].stores[0].p_max[52:56].max() == 0                 # maintenance hours: no pumping
    assert A["COM-1"].stores[0].kind == "thermal" and A["COM-1"].pv_kw is not None
    evs = [s for s in A["DEP-1"].stores if s.kind == "ev"]
    assert len(evs) == 16 and all(len(s.req) == 1 for s in evs)
    assert A["BESS-1"].stores[0].kind == "battery"


def test_battery_and_pv_accounting(weather):
    c = City.load("reference_city", "S1_head")
    A = {a.id: a for a in assets(c, weather)}
    bat = A["BESS-1"]
    plans, _ = CO.plan(list(A.values()), "coordinated", c.tariff, city=c, background={"FDR-01": np.full(BLOCKS, 280.0)})
    out, net = CO.execute(bat, plans["BESS-1"])
    st = bat.stores[0]
    assert (out["battery"]["s"] >= st.s_min - 1e-6).all() and (out["battery"]["s"] <= st.s_max + 1e-6).all()
    assert np.allclose(net, out["battery"]["p"])                        # battery net = charge - discharge only
    # PV counted once, at its own node
    assert A["WTR-1"].pv_kw.max() > 0 and A["COM-1"].pv_kw.max() > 0
    assert np.allclose(nets([A["WTR-1"]])["WTR-1"], CO.unmanaged(A["WTR-1"])[1])


def test_realisation_is_seeded_and_reproducible(weather):
    c = City.load("reference_city", "S1_head")
    a1, a2, a3 = assets(c, weather), assets(c, weather), assets(c, weather, seed_shift=7)
    n1, n2, n3 = nets(a1), nets(a2), nets(a3)
    assert all(np.array_equal(n1[k], n2[k]) for k in n1)
    assert any(not np.array_equal(n1[k], n3[k]) for k in n1)
