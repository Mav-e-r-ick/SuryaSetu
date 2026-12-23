"""Full-site demonstrator: asset counts, participation framework, integrated optimisation, accounting, economics,
network checks, website backend and reproducibility."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pytest

from suryasetu.experiments.fullsite import engine as EN
from suryasetu.experiments.stage11e import DT_H
from suryasetu.experiments.stage11e import cityopt as CX

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def ctx():
    try:
        return EN.Context()
    except Exception as e:                                     # noqa: BLE001
        pytest.skip(f"model data not available: {e}")


def cfg(**seg):
    c = copy.deepcopy(EN.PRESETS["unmanaged"])
    c["name"] = "test"
    for k, v in seg.items():
        c["segments"][k].update(v)
    return c


def solve(ctx, c):
    """Internal run returning the raw dispatch (for physical checks)."""
    c = EN.validate(c)
    inp, players, funnel, binv = EN.scenario_inputs(ctx, c)
    if not players:
        return inp, players, CX.CityProblem(inp, []).solve("unmanaged")[0]
    r = CX.CityProblem(inp, players, limits=ctx.lims, wear_rs_kwh=ctx.wear,
                       store_adder=EN._widen_adder(binv)).solve("cost", price=ctx.prices["P-DAM"])[0]
    return inp, players, r


# 1
def test_01_counts_agree_with_source(ctx):
    reg = ctx.registry["segments"]
    assert reg["residential"]["homes_total"] == 408
    assert reg["residential"]["homes_by_dt"] == {"DT-01": 200, "DT-02": 128, "DT-03": 80}
    assert reg["residential"]["eligible_homes"] == 234
    devs = reg["residential"]["devices"]
    assert (devs["ac"]["count"], devs["pump"]["count"], devs["ev"]["count"], reg["residential"]["pv_systems"]) == \
        (173, 185, 61, 61)
    assert sum(d["count"] for d in devs.values()) + reg["residential"]["pv_systems"] == 480   # 480 = devices, not homes
    cfgj = json.loads((ROOT / "cities/reference_city.json").read_text(encoding="utf-8"))
    assert sorted(EN.ASSET_OF.values()) == sorted(a["id"] for a in cfgj["assets"])
    assert reg["ev_depot"]["vehicles"] == 16 and reg["ev_depot"]["present_09_17"] == 0


# 2
def test_02_zero_flexibility_reproduces_unmanaged(ctx):
    o = EN.run(ctx, EN.PRESETS["unmanaged"])
    base = CX.CityProblem(ctx.inp, []).solve("unmanaged")[0]
    assert np.array_equal(o["series"]["site_import_optimised_kw"], base["flows"]["SS-1"])
    assert o["economics"]["modelled_procurement_cost_reduction_rs"] == 0 and o["energy"]["shifted_kwh"] == 0
    z = cfg(hospital=dict(capacity_share_pct=0), bess=dict(availability_pct=0))
    assert EN.run(ctx, z)["players"] == []


# 3, 4
def test_03_04_non_participants_unmanaged_and_segment_isolation(ctx):
    inp, players, r = solve(ctx, cfg(water=dict(capacity_share_pct=60)))
    assert players == ["WTR-1"] and {c["player"] for c in r["comps"]} == {"WTR-1"}
    base = CX.CityProblem(ctx.inp, []).solve("unmanaged")[0]
    for leaf in r["leaf"]:
        if not leaf.startswith("WTR-1"):
            assert np.allclose(r["leaf"][leaf], base["leaf"][leaf]), leaf
    inp, players, r = solve(ctx, cfg(residential=dict(participation_pct=30), ev_depot=dict(vehicle_participation_pct=25)))
    n = int(round(0.3 * 234))
    homes = {(c["player"], c["home"]) for c in r["comps"] if c["sector"] == "residential"}
    assert len(homes) == n and homes <= set(ctx.home_order[:n])
    assert len([c for c in r["comps"] if c["player"] == "DEP-1"]) == 4


# 5
def test_05_hospital_critical_never_flexible(ctx):
    inp, players, r = solve(ctx, cfg(hospital=dict(capacity_share_pct=100)))
    names = {c["name"] for c in r["comps"] if c["player"] == "HOS-1"}
    assert not any("critical" in n for n in names)
    crit = sum(f.kw_fc for f in ctx.inp.asset("HOS-1").fixed if f.name.startswith("critical:"))
    assert np.allclose(r["leaf"]["HOS-1-L-CRIT"], crit)


# 6-10
def test_06_to_10_service_constraints(ctx):
    o = EN.run(ctx, EN.PRESETS["maximum_feasible"])           # run() raises if any hard check fails
    assert o["verification"]["all_passed"]
    inp, players, r = solve(ctx, EN.PRESETS["maximum_feasible"])
    mot = next(c for c in r["comps"] if c["name"].startswith("motors"))
    assert mot["p"].sum() * DT_H == pytest.approx(2400, rel=1e-3)                              # 6 production
    for v in o["customers"]["building_comfort"].values():                                        # 7 comfort
        assert v["max_band_excess_k"] <= 1e-6 and v["min_band_excess_k"] <= 1e-6
    inv = o["customers"]["inventories"]
    assert all(v["end"] >= v["unmanaged_end"] - 1e-3 for v in inv.values())                     # 8 inventories
    for c in r["comps"]:
        if c["player"] == "DEP-1":                                                               # 9 EV sessions
            off = np.setdiff1d(np.arange(96), c["store"].order)
            assert np.abs(c["p"][off]).max(initial=0) <= 1e-6
            assert c["inventory"][-1] >= c["store"].req[0][1] - 1e-4
    b = o["pv_bess"]["bess"]
    assert b["end_soc_kwh"] >= b["start_soc_kwh"] - 1e-4 and b["losses_kwh"] >= -1e-6               # 10 BESS


# 11
def test_11_segments_optimised_together(ctx, monkeypatch):
    calls = []
    orig = CX.CityProblem.__init__

    def spy(self, inp, players, *a, **k):
        calls.append(sorted(players))
        orig(self, inp, players, *a, **k)
    monkeypatch.setattr(CX.CityProblem, "__init__", spy)
    EN.run(ctx, EN.PRESETS["base_mixed"])
    joint = [c for c in calls if c]
    assert len(joint) == 1 and {"DT-01", "IND-1", "COM-1", "HOS-1", "WTR-1", "DEP-1", "BESS-1"} <= set(joint[0])


# 12, 13, 14
def test_12_13_14_accounting_and_economics(ctx):
    o = EN.run(ctx, EN.PRESETS["high_mixed"])
    e, ec, s = o["energy"], o["economics"], o["series"]
    b, x = s["site_import_unmanaged_kw"], s["site_import_optimised_kw"]
    assert abs(e["reconciliation_residual_kwh"]) < 1e-9
    assert e["net_daily_change_kwh"] == pytest.approx((x - b).sum() * DT_H, abs=1e-6)
    assert sum(v["net_change_kwh"] for v in o["segments"].values()) == pytest.approx(e["net_daily_change_kwh"], abs=1e-3)
    p = ctx.prices["P-DAM"]
    assert ec["procurement_cost_unmanaged_rs"] == pytest.approx((b * p).sum() * DT_H)
    assert ec["modelled_procurement_cost_reduction_rs"] == pytest.approx(((b - x) * p).sum() * DT_H, abs=1e-6)
    assert ec["modelled_procurement_cost_reduction_rs"] == pytest.approx(
        ec["value_of_removed_energy_rs"] - ec["cost_of_added_energy_rs"], abs=1e-6)
    q = ec["perspectives"]
    assert q["society_resource_upper_bound_rs_day_eq"] == pytest.approx(
        ec["modelled_procurement_cost_reduction_rs"] - ec["residential_programme_rs_day_eq"] - ec["bess_annualised_rs_day_eq"])
    assert q["operating_benefit_net_of_wear_rs"] == pytest.approx(
        ec["modelled_procurement_cost_reduction_rs"] - ec["bess_throughput_wear_rs"])
    assert q["discom_position_upper_bound_rs_day_eq"] == pytest.approx(
        q["society_resource_upper_bound_rs_day_eq"] + ec["bill_changes_total_rs"])          # bills only in DISCOM view
    assert ec["facility_programme_cost"] == "NOT_COMPUTED"


# 15
def test_15_network_checked_every_scenario(ctx):
    for k in ("residential_only", "facilities_only"):
        o = EN.run(ctx, EN.PRESETS[k])
        n = o["network"]
        assert n["recomputed"] and set(n["assets"]) == set(ctx.lims)
        ss = np.abs(o["series"]["site_import_optimised_kw"])
        assert n["assets"]["SS-1"]["peak_kw"] == pytest.approx(ss.max())
        assert n["assets"]["SS-1"]["blocks_ge_95"] == int((ss / ctx.lims["SS-1"] >= 0.95).sum())
    o = EN.run(ctx, EN.PRESETS["residential_only"])
    assert "FDR-01" in o["network"]["overloaded"] or o["network"]["assets"]["FDR-01"]["overload_kwh"] == 0


# 16, 17 website backend
@pytest.fixture(scope="module")
def client(ctx):
    from fastapi.testclient import TestClient
    from suryasetu.experiments.fullsite import server
    server._state["ctx"] = ctx
    return TestClient(server.app)


def test_16_controls_change_backend_configuration(client):
    a = client.post("/api/run", json=cfg(residential=dict(participation_pct=30))).json()
    b = client.post("/api/run", json=cfg(residential=dict(participation_pct=60))).json()
    assert a["run_id"] != b["run_id"]
    assert a["segments"]["residential"]["participation"]["enrolled_homes"] == 70
    assert b["segments"]["residential"]["participation"]["enrolled_homes"] == 140
    assert a["config"]["segments"]["residential"]["participation_pct"] == 30
    assert client.post("/api/run", json=cfg(water=dict(capacity_share_pct=120))).status_code == 422


def test_17_results_come_from_backend(ctx, client):
    c = cfg(industrial=dict(capacity_share_pct=40), bess=dict(availability_pct=50))
    web = client.post("/api/run", json=c).json()
    direct = EN.public(EN.run(ctx, c))
    for k in ("modelled_procurement_cost_reduction_rs", "procurement_cost_optimised_rs"):
        assert web["economics"][k] == pytest.approx(direct["economics"][k])
    assert web["energy"]["shifted_kwh"] == pytest.approx(direct["energy"]["shifted_kwh"])
    assert client.get(f"/api/runs/{web['run_id']}/download/csv").status_code == 200
    html = (ROOT / "web/fullsite/index.html").read_text(encoding="utf-8")
    assert "/api/run" in html and "7,273" not in html and "8,536" not in html          # no hard-coded results


# 18
def test_18_reproducible(ctx):
    a = EN.public(EN.run(ctx, EN.PRESETS["low_mixed"]))
    b = EN.public(EN.run(ctx, EN.PRESETS["low_mixed"]))
    for k in ("runtime_s", "stages"):                         # wall-clock timings only
        a.pop(k), b.pop(k)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


# 19
def test_19_historical_results_unchanged():
    from suryasetu import provenance as PV          # git history if present, else the recorded blob hashes
    ok, bad = PV.unchanged_since("998d83f", ["results/stage11e", "results/stage11e_corrected",
                                             "results/stage11d", "results/stage11", "results/stage11c", "results/stage11c_corrected",
                                             "results/city", "results/renewable_flexibility_experiment"])
    assert ok, bad


def test_20_stage11e_default_behaviour_unchanged(ctx):
    """The optional store_adder hook leaves the reviewed Stage 11E optimiser unchanged by default."""
    st = json.loads((ROOT / "results/stage11e/strategy_comparison/strategies_P-DAM.json").read_text(encoding="utf-8"))["strategies"]
    r = CX.CityProblem(ctx.inp, CX.PLAYERS, wear_rs_kwh=ctx.wear).solve("cost", price=ctx.prices["P-DAM"])[0]
    assert float(r["flows"]["SS-1"].max()) == pytest.approx(st["S6"]["metrics"]["network"]["SS-1"]["peak_kw"], abs=1e-3)
