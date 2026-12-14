"""Stage 11E Phase F stop gate: topology, aggregation, capacity enforcement, outage scope and tie transfer tests,
with planted-fault (mutation) checks."""
from __future__ import annotations

import copy
from pathlib import Path

import numpy as np
import pytest

from suryasetu.experiments.stage11e import BLOCKS
from suryasetu.experiments.stage11e import accounting as AC
from suryasetu.experiments.stage11e import cityopt as CX
from suryasetu.experiments.stage11e import network as NW

ROOT = Path(__file__).resolve().parents[1]
FACS = ("IND-1", "COM-1", "HOS-1", "WTR-1", "DEP-1")


@pytest.fixture(scope="module")
def net():
    return NW.build()


@pytest.fixture(scope="module")
def inp():
    from suryasetu.experiments.stage11e import inputs as IN
    try:
        return IN.build()
    except Exception as e:                                    # noqa: BLE001
        pytest.skip(f"Engine 2 data not available: {e}")


@pytest.fixture(scope="module")
def base(inp):
    return CX.CityProblem(inp, []).solve("unmanaged")[0]


def mutated(net, fn):
    a = [copy.deepcopy(net.assets[x]) for x in net.order]
    a = fn(a)
    n2 = NW.CityNetwork(a, copy.deepcopy(net.switching), dict(net.residential_counts))
    return n2


def failed(checks):
    return [c["check"] for c in checks if not c["ok"]]


# ------------------------------------------------------------------ 1-3 residential
def test_01_all_408_homes_assigned_to_exactly_one_dt(inp):
    from suryasetu.feeder import FeederConfig, Network
    from suryasetu import realdt as R
    fn = Network(FeederConfig.load("s4b_head_tight"), R.load_real(verbose=False))
    assert fn.check() == []
    hs = [h for t in fn.by_tx.values() for h in t]
    assert len(hs) == len(set(hs)) == 408


def test_02_dt_populations(inp, net):
    assert {k: v.n_homes for k, v in inp.res.items()} == {"DT-01": 200, "DT-02": 128, "DT-03": 80}
    assert net.residential_counts == {"DT-01": 200, "DT-02": 128, "DT-03": 80}


def test_03_each_residential_dt_one_path(net):
    for d in ("DT-01", "DT-02", "DT-03"):
        p = net.path_to_root(d)
        assert p[-1] == "GRID-33" and "FDR-01" in p and "PF-1" in p and "SS-1" in p
        assert sum(net.assets[x].asset_type == "primary_feeder" for x in p) == 1


# ------------------------------------------------------------------ 4-9 facilities and transformers
def test_04_every_facility_has_a_transformer(net):
    for f in FACS:
        loads = [x for x in net.order if net.assets[x].facility == f and net.assets[x].asset_type == "load_entity"]
        assert loads
        assert all(net.transformer_of(l_) is not None for l_ in loads)


def test_05_every_transformer_has_valid_parent(net):
    for t in net.of_type(*NW.TRANSFORMER_TYPES):
        p = net.assets[t].parent_asset_id
        assert p in net.assets and net.assets[p].asset_type not in ("load_entity", "bus")


def test_06_07_facility_paths_and_no_disconnection(net):
    assert failed(net.validate(408)) == []
    for f in FACS:
        loads = [x for x in net.order if net.assets[x].facility == f and net.assets[x].asset_type == "load_entity"]
        for l_ in loads:
            assert net.path_to_root(l_)[-1] == "GRID-33" and "SS-1" in net.path_to_root(l_)


def test_08_duplicate_transformer_id_rejected(net):
    with pytest.raises(NW.TopologyError):
        mutated(net, lambda a: a + [copy.deepcopy(next(x for x in a if x.asset_id == "DT-H1"))])


def test_09_no_duplicate_relationships(net):
    edges = [(a, net.assets[a].parent_asset_id) for a in net.order]
    assert len(edges) == len(set(edges))
    assert len({(s["from"], s["to"]) for s in net.switching.values()}) == len(net.switching)


# ------------------------------------------------------------------ 10-14 aggregation and capacity proxy
def test_10_11_12_aggregation(net):
    one = np.ones(BLOCKS)
    f = NW.aggregate(net, {"HOS-1-L-CRIT": one, "IND-1-L-MOTOR": 2 * one, "DT-03-HOMES": 3 * one})
    assert f["DT-H1"][0] == 1 and f["DT-T1"][0] == 0 and f["PF-2"][0] == 1
    assert f["IND-1-TX1"][0] == 2 and f["PF-3"][0] == 2
    assert f["DT-03"][0] == 3 and f["BR-02"][0] == 3 and f["FDR-01"][0] == 3 and f["PF-1"][0] == 3
    assert f["SS-1"][0] == 6 and f["GRID-33"][0] == 6


def test_10b_no_double_counting(net):
    with pytest.raises(NW.TopologyError):
        NW.aggregate(net, {"HOS-1-LV": np.ones(BLOCKS)})             # a bus is not a leaf


def test_13_loading_checked(net):
    lims = NW.limits_kw(net)
    f = NW.aggregate(net, {"DEP-1-L-CHG": np.full(BLOCKS, 600.0)})
    c = NW.check_limits(net, f, lims)
    assert c["DT-T1"]["status"] == "OVERLOAD" and c["DT-T1"]["max_excess_kw"] == pytest.approx(33.0)
    assert c["SS-1-BUS"]["status"] == "NOT_ASSESSABLE"               # unrated: never reported as passing


def test_14_power_factor_explicit(net):
    lims = NW.limits_kw(net)
    assert lims["DT-H1"] == pytest.approx(500 * 0.9) and lims["DT-01"] == pytest.approx(250 * 0.8)
    # MUTATION: incorrect pf (kW / kVA without pf) changes the limit and is detected
    wrong = NW.limits_kw(net, pf_override=1.0)
    assert wrong["DT-H1"] != lims["DT-H1"]
    n2 = mutated(net, lambda a: [setattr(x, "power_factor", None) or x if x.asset_id == "DT-H1" else x for x in a])
    assert "DT-H1" not in NW.limits_kw(n2)                            # unknown pf -> not assessable, never kW = kVA


# ------------------------------------------------------------------ 15-17, 22 enforcement
def _limits_with(inp, **over):
    lims = NW.limits_kw(inp.net)
    lims.update(over)
    return lims


def test_15_local_schedule_cannot_bypass_transformer_limit(inp):
    lims = _limits_with(inp, **{"DT-T1": 300.0})
    res, info = CX.CityProblem(inp, ["DEP-1"], limits=lims).solve("cost", price=np.linspace(2, 9, BLOCKS))
    c = NW.check_limits(inp.net, res["flows"], lims)
    assert c["DT-T1"]["status"] == "WITHIN_LIMIT"                     # feasible with depot flexibility
    assert res["flows"]["DT-T1"].max() <= 300.0 + 1e-3
    assert info["min_violation_kwh"] == pytest.approx(c["FDR-01"]["overload_kwh"], abs=1e-3)   # only the
    # pre-existing residential head overload remains (DEP-1 cannot relieve FDR-01: not below it)


def test_16_coordinated_cannot_bypass_feeder_limit(inp):
    lims = _limits_with(inp, **{"PF-2": 560.0})
    res, info = CX.CityProblem(inp, ["DEP-1", "HOS-1"], limits=lims).solve("cost", price=np.linspace(9, 2, BLOCKS))
    over = max(res["flows"]["PF-2"].max() - 560.0, 0)
    assert over * 0.25 <= info["min_violation_kwh"] + 1e-3


def test_17_coordinated_cannot_bypass_substation_limit(inp):
    lims = _limits_with(inp, **{"SS-1": 1600.0})
    res, info = CX.CityProblem(inp, ["DEP-1", "IND-1", "BESS-1", "WTR-1"], limits=lims).solve(
        "cost", price=np.linspace(2, 9, BLOCKS))
    c = NW.check_limits(inp.net, res["flows"], lims)
    assert c["SS-1"]["overload_kwh"] <= info["min_violation_kwh"] + 1e-3


def test_22_no_silent_overload(inp):
    """Every overload in the dispatched flows equals the minimised residual the optimiser reports."""
    lims = _limits_with(inp, **{"SS-1": 1200.0})                      # unreachable: residual must be reported
    res, info = CX.CityProblem(inp, list(CX.PLAYERS), limits=lims).solve("cost", price=np.full(BLOCKS, 4.0))
    c = NW.check_limits(inp.net, res["flows"], lims)
    rep = sum(v["overload_kwh"] for v in c.values() if v["status"] == "OVERLOAD")
    assert info["min_violation_kwh"] > 1.0
    assert rep == pytest.approx(info["min_violation_kwh"], rel=1e-3, abs=1e-2)


# ------------------------------------------------------------------ 18-20 outages and tie
def test_18_19_outage_scope(net):
    off = net.de_energised_by("IND-1-TX1")
    assert "DT-01" not in off and "HOS-1-L-CRIT" not in off and "IND-1-L-CRIT" in off
    off = net.de_energised_by("DT-H1")
    assert "HOS-1-L-CRIT" in off and "DEP-1-L-CHG" not in off
    off = net.de_energised_by("PF-2")
    assert {"DT-H1", "DT-T1"} <= off and "DT-01" not in off and "IND-1-TX1" not in off
    off = net.de_energised_by("SS-1")
    assert {"PF-1", "PF-2", "PF-3", "DT-01"} <= off


def outage_scope_ok(net, failed_asset, affected):
    return set(affected) <= net.de_energised_by(failed_asset)


def test_18b_mutation_outage_affecting_unrelated_asset(net):
    good = net.de_energised_by("DT-T1")
    assert outage_scope_ok(net, "DT-T1", good)
    assert not outage_scope_ok(net, "DT-T1", good | {"DT-01"})       # planted fault detected


def test_19b_agrees_with_stage11b_grid_model(net):
    """Outage scope agrees, both ways, with the existing Stage 11B GridModel for every city / FDR-01 node."""
    from suryasetu import grid_reliability as GR
    from suryasetu.city import City
    gm = GR.GridModel(City.load("reference_city"), net.feeder_cfg, GR.load_config(), dict(net.residential_counts))
    keep = ("primary_feeder", "residential_feeder", "branch_node", "residential_dt", "facility_transformer",
            "resource_transformer", "ht_connection", "primary_substation_transformer")
    norm = lambda x: x.split("/")[-1]
    known = {norm(x) for x in gm.comp}              # Stage 11E synthetic assets (IND-1-TX1 ...) are new
    for cid in gm.comp:
        if gm.comp[cid].type == "grid":
            continue
        theirs = {norm(x) for x in gm.downstream(cid)}
        mine = {x for x in net.de_energised_by(norm(cid)) if net.assets[x].asset_type in keep and x in known}
        assert {x for x in theirs if x in net.assets and net.assets[x].asset_type in keep} == mine, cid


def test_20_tie_transfer(net):
    lims = NW.limits_kw(net)
    flows = {k: np.zeros(BLOCKS) for k in net.order}
    flows["DT-H1"] = np.full(BLOCKS, 300.0)
    flows["DT-T1"] = np.full(BLOCKS, 200.0)
    flows["PF-1"] = np.full(BLOCKS, 600.0)
    flows["SS-1"] = np.full(BLOCKS, 1700.0)
    ok = net.tie_transfer("TIE-12", "PF-2", ["DT-H1"], flows, lims)
    assert ok["feasible"], ok
    over = net.tie_transfer("TIE-12", "PF-2", ["DT-H1", "DT-T1"], flows, lims)     # 500 kW > 360 kW tie
    assert not over["feasible"]
    # MUTATIONS: illegal transfers
    assert not net.tie_transfer("TIE-99", "PF-2", ["DT-H1"], flows, lims)["feasible"]
    assert not net.tie_transfer("TIE-12", "PF-2", ["DT-C1"], flows, lims)["feasible"]  # outside the section
    assert not net.tie_transfer("TIE-12", "PF-1", ["DT-H1"], flows, lims)["feasible"]  # onto the faulted feeder


# ------------------------------------------------------------------ 21 rebound
def test_21_rebound_detected_at_all_levels(inp, base):
    lims = NW.limits_kw(inp.net)
    leaf = {k: v.copy() for k, v in base["leaf"].items()}
    leaf["DEP-1-L-CHG"] = leaf["DEP-1-L-CHG"].copy()
    leaf["DEP-1-L-CHG"][44:52] += 300.0                               # MUTATION: a new daytime peak
    res = dict(leaf=leaf, flows=NW.aggregate(inp.net, leaf), comps=[])
    m = AC.metrics(res, base, inp, np.full(BLOCKS, 4.0), lims)
    for a in ("DT-T1", "PF-2", "SS-1"):
        assert m["network"][a]["new_daytime_peak"] and m["network"][a]["rebound_outside_evening_kw"] >= 299
    assert not m["network"]["PF-3"]["new_daytime_peak"]


# ------------------------------------------------------------------ topology mutations
@pytest.mark.parametrize("name,fn,expect", [
    ("missing transformer", lambda a: [x for x in a if x.asset_id != "DT-H1"], "parent exists"),
    ("disconnected facility", lambda a: [setattr(x, "parent_asset_id", "NOWHERE") or x if x.asset_id == "DT-W1"
                                         else x for x in a], "parent exists"),
    ("missing feeder relationship", lambda a: [setattr(x, "parent_asset_id", None) or x if x.asset_id == "PF-3"
                                               else x for x in a], "root"),
    ("facility load directly on SS-1 busbar", lambda a: [setattr(x, "parent_asset_id", "SS-1-BUS") or x
                                                         if x.asset_id == "HOS-1-L-CRIT" else x for x in a],
     "bypassing"),
    ("missing residential DT", lambda a: [x for x in a if x.asset_id not in ("DT-03", "DT-03-LV", "DT-03-HOMES",
                                                                             "DT-03-PV")], "three residential"),
])
def test_topology_mutations_detected(net, name, fn, expect):
    try:
        n2 = mutated(net, fn)
        bad = failed(n2.validate(408))
    except NW.TopologyError as e:
        bad = [str(e)]
    assert bad, name
    assert any(expect in b for b in bad), (name, bad)


@pytest.mark.parametrize("asset,limit", [("DT-H1", 200.0), ("PF-2", 500.0), ("SS-1", 1500.0)])
def test_overload_mutations_detected(inp, base, asset, limit):
    lims = _limits_with(inp, **{asset: limit})
    c = NW.check_limits(inp.net, base["flows"], lims)
    assert c[asset]["status"] == "OVERLOAD"


def test_23_historical_outputs_unchanged():
    from suryasetu import provenance as PV          # git history if present, else the recorded blob hashes
    ok, bad = PV.unchanged_since("829e96b", ["results/stage11c", "results/stage11c_corrected", "results/stage11",
                                             "results/stage11d", "results/renewable_flexibility_experiment", "results/city"])
    assert ok, bad
