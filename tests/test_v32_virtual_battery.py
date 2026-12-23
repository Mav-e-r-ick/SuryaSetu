"""V3.2 acceptance: hierarchy, neighbourhood virtual battery, multi-household aggregation, solar uncertainty, units,
coincident peaks, DISCOM / SLDC from the same run, double counting, fallback without data."""
from __future__ import annotations

import numpy as np
import pytest

from suryasetu.v3 import integrated as IR
from suryasetu.v3 import neighbourhood as N
from suryasetu.v3 import tomorrow as T

DTS = ("DT-01", "DT-02", "DT-03")


@pytest.fixture(scope="module")
def base():
    return IR.compute({})


def A(r, aid):
    return next(a for a in r["network"]["assets"] if a["id"] == aid)


def _net(r, **kw):
    return dict(r["inputs"], network=dict(r["inputs"]["network"], **kw))


def _site(r, site, **kw):
    sites = {s: dict(r["inputs"]["sites"][s]) for s in IR.SITE_IDS}
    sites[site].update(kw)
    return dict(r["inputs"], sites=sites)


# ------------------------------------------------------------------------------ hierarchy
def test_hierarchy_ids_parents_and_connections(base):
    ents = {e["id"]: e for e in base["hierarchy"]["entities"]}
    assert len(ents) == len(base["hierarchy"]["entities"])                       # stable, unique ids
    for e in ents.values():
        assert e["parent"] is None or e["parent"] in ents, e["id"]            # one existing parent
    assert [e["id"] for e in ents.values() if e["parent"] is None] == ["SLDC-UP"]

    def path(i):
        out = []
        while i:
            out.append(i)
            i = ents[i]["parent"]
        return out
    for sid, dt in (("SITE-HREF", "DT-01"), ("SITE-MALL", "MALL-TX"), ("SITE-CEM", "CEM-TX")):
        p = path(sid)
        assert dt in p and "SS-A" in p and "DIV-01" in p and "DISCOM-DEMO" in p, p
    # the facilities are not under a residential transformer
    assert not any(d in path("SITE-MALL") + path("SITE-CEM") for d in DTS)
    assert "FDR-02" in path("SITE-MALL") and "FDR-03" in path("SITE-CEM") and "HT-CEM" in path("SITE-CEM")
    assert ents["MALL-TX"]["ownership"] == "consumer" and ents["DT-01"]["ownership"] == "DISCOM"


def test_every_series_is_96_intervals_and_units_are_consistent(base):
    for a in base["network"]["assets"]:
        for k, v in a["series"].items():
            assert len(v) == 96, (a["id"], k)
        st = a["stats"]["planned"]
        assert st["energy_kwh"] == pytest.approx(sum(a["series"]["planned"]) * 0.25, abs=0.02)   # kWh = kW × 0.25 h (series rounded to 1 W)
        if a["kind"] == "transformer":
            assert a["limit_kw"] == pytest.approx(a["rating_kva"] * a["pf"])                       # kVA × pf
            assert a["threshold_kw"] == pytest.approx(a["limit_kw"] * a["threshold_pct"] / 100)
    for v in base["virtual_battery"].values():
        for k, s in v["series"].items():
            assert s is None or len(s) == 96


# ------------------------------------------------------------------------------ the neighbourhood
def test_neighbourhood_is_coordinated_with_households(base):
    assert base["residential_mode"] == "coordinated"
    nb = base["neighbourhood"]
    assert set(nb["players"]) == set(DTS) and nb["homes_total"] == 408 + 1
    assert A(base, "DT-01")["homes"] == 201                                      # 200 modelled + reference home
    assert sum(A(base, d)["homes"] for d in DTS) == 409


def test_reference_home_is_a_connected_household_on_dt01():
    home = T.plan("home", dict(weather="reference"))
    one = np.ones(96)
    z = np.zeros(96)
    with_ref = N.coordinate(40, dict(ac=True, pump=True, ev=True), [], one, home["grid"]["unmanaged"], home["grid"]["expected"])
    without = N.coordinate(40, dict(ac=True, pump=True, ev=True), [], one, z, z)
    # unmanaged DT-01 = unmanaged cluster + the home's unmanaged import, exactly (coincident, per 15 min)
    assert np.allclose(with_ref["dts"]["DT-01"]["unmanaged"] - without["dts"]["DT-01"]["unmanaged"], home["grid"]["unmanaged"], atol=1e-6)
    assert np.allclose(with_ref["dts"]["DT-02"]["unmanaged"], without["dts"]["DT-02"]["unmanaged"])


def test_household_plan_change_updates_its_transformer(base):
    r = IR.compute(_site(base, "home", ev_need_kwh=16.0, ev_arrival_h=18.0))
    assert not np.allclose(A(r, "DT-01")["series"]["unmanaged"], A(base, "DT-01")["series"]["unmanaged"])
    assert not np.allclose(A(r, "DT-01")["series"]["planned"], A(base, "DT-01")["series"]["planned"])
    assert r["run_id"] != base["run_id"]


def test_multiple_household_changes_aggregate(base):
    homes = base["discom"]["connected_customers"]
    pick = []
    for d in ("DT-01", "DT-02"):
        h = next(h for h in homes[d] if any(x["dispatched"] for x in h["devices"]))
        k = next(x["kind"] for x in h["devices"] if x["dispatched"])
        pick.append(dict(dt=d, home=h["home"], kind=k, decision="decline"))
    r = IR.compute(_net(base, decisions=pick))
    for d in ("DT-01", "DT-02"):
        assert not np.allclose(A(r, d)["series"]["planned"], A(base, d)["series"]["planned"]), d
    s = np.sum([A(r, d)["series"]["planned"] for d in DTS], axis=0)
    assert np.allclose(s, A(r, "FDR-01")["series"]["planned"], atol=0.01)
    dec = {(x["dt"], x["home"], x["kind"]) for x in r["inputs"]["network"]["decisions"]}
    assert dec == {(p["dt"], p["home"], p["kind"]) for p in pick}
    # a declined device is not moved
    for p in pick:
        h = next((h for h in r["discom"]["connected_customers"][p["dt"]] if h["home"] == p["home"]), None)
        if h is not None:
            dv = next(x for x in h["devices"] if x["kind"] == p["kind"])
            assert not dv["enrolled"] and not dv["dispatched"]


def test_decision_for_missing_device_is_rejected(base):
    with pytest.raises(IR.RunError):
        IR.compute(_net(base, decisions=[dict(dt="DT-01", home=99999, kind="ev", decision="accept")]))


def test_zero_participation_leaves_cluster_unmanaged(base):
    r = IR.compute(_net(base, participation_pct=0.0))
    for d in ("DT-02", "DT-03"):
        assert np.allclose(A(r, d)["series"]["planned"], A(r, d)["series"]["unmanaged"], atol=1e-6)
        assert r["virtual_battery"][d]["peak_reduction_kw"] == pytest.approx(0.0, abs=1e-6)


# ------------------------------------------------------------------------------ virtual battery
def test_virtual_battery_panel_values(base):
    for t in DTS + ("MALL-TX", "CEM-TX", "FDR-01"):
        v = base["virtual_battery"][t]
        s = v["series"]
        a = A(base, t)
        # coincident peaks, not sums of interval reductions
        assert v["baseline_peak_kw"] == pytest.approx(max(a["series"]["unmanaged"]), abs=1e-3)   # series rounded to 1 W
        assert v["coordinated_peak_kw"] == pytest.approx(max(a["series"]["planned"]), abs=1e-3)
        assert v["peak_reduction_kw"] == pytest.approx(v["baseline_peak_kw"] - v["coordinated_peak_kw"], abs=1e-6)
        assert v["design_target_pct"] == 25.0                                   # a target, reported next to the result
        # deferred balance and recovery obligation
        assert s["deferred_kwh"][-1] == pytest.approx(v["end_of_day_balance_kwh"], abs=1e-3)
        assert 0 <= v["recovery_obligation_kwh"] <= v["max_deferred_kwh"] + 1e-9
        assert v["rebound_kwh"] >= 0 and v["rebound_risk"] in ("low", "watch", "high")
        assert v["measured_kwh"] is None and v["verified_kwh"] is None and s["measured"] is None
        assert "not stored electricity" in v["note"] and "not a state of charge" in v["note"]
        assert v["delivered_simulated_kwh"] <= v["scheduled_kwh"] + 1e-9
        assert np.all(np.asarray(s["remaining"]) >= -1e-9)
        assert np.allclose(np.asarray(s["headroom_kw"]), v["limit_kw"] - np.asarray(a["series"]["planned"]), atol=2e-3)
    fdr = base["virtual_battery"]["FDR-01"]
    assert fdr["energy_shifted_kwh"] == pytest.approx(sum(base["virtual_battery"][d]["energy_shifted_kwh"] for d in DTS), rel=1e-6)


def test_residential_stress_case_is_not_below_plan(base):
    for d in DTS:
        assert np.all(np.asarray(A(base, d)["series"]["stress"]) >= np.asarray(A(base, d)["series"]["planned"]) - 1e-6)


def test_thermal_and_risk_ranking(base):
    for d in DTS + ("MALL-TX", "CEM-TX"):
        th = A(base, d)["thermal"]
        assert 20 < th["unmanaged"]["max_hotspot_c"] < 200 and len(th["hotspot_planned_c"]) == 96
    rk = base["discom"]["risk_ranking"]
    assert [x["score"] for x in rk] == sorted([x["score"] for x in rk], reverse=True)


def test_participation_updates_virtual_battery(base):
    hi = IR.compute(_net(base, participation_pct=80.0))
    assert hi["virtual_battery"]["FDR-01"]["approved_energy_kwh_evening"] > base["virtual_battery"]["FDR-01"]["approved_energy_kwh_evening"]
    assert sum(hi["discom"]["participation"][i]["enrolled"] for i in range(3)) > sum(base["discom"]["participation"][i]["enrolled"] for i in range(3))


# ------------------------------------------------------------------------------ solar uncertainty
def test_cloud_cover_reaches_every_level(base):
    cl = {s: dict(base["inputs"]["sites"][s], cloud_cover=80) for s in IR.SITE_IDS}
    r = IR.compute(dict(base["inputs"], sites=cl))
    noon = slice(44, 56)
    assert r["sites"]["home"]["solar"]["kwh"]["q50"] < base["sites"]["home"]["solar"]["kwh"]["q50"]
    assert r["sites"]["home"]["grid"]["expected"] != base["sites"]["home"]["grid"]["expected"]          # plan changes
    for d in DTS + ("MALL-TX", "CEM-TX"):
        assert np.mean(A(r, d)["series"]["unmanaged"][noon]) > np.mean(A(base, d)["series"]["unmanaged"][noon]), d
    for f in ("FDR-01", "FDR-02", "FDR-03", "SS-A"):
        assert np.mean(A(r, f)["series"]["planned"][noon]) > np.mean(A(base, f)["series"]["planned"][noon]), f
    assert r["sldc"]["renewables"]["solar_mwh"]["q50"] < base["sldc"]["renewables"]["solar_mwh"]["q50"]
    eb, er = base["economics"]["cases"]["base"], r["economics"]["cases"]["base"]
    assert er["discom"]["annual_net_rs"] != eb["discom"]["annual_net_rs"]
    assert er["mall"]["annual_net_rs"] != eb["mall"]["annual_net_rs"]
    assert r["mv"]["rows"] != base["mv"]["rows"]                                        # M&V of the same run updates


# ------------------------------------------------------------------------------ DISCOM, SLDC, M&V from the same run
def test_discom_sldc_mv_read_the_same_run(base):
    assert base["sldc"]["demand"]["forecast_kw"] == A(base, "SS-A")["series"]["planned"]
    assert base["sldc"]["demand"]["unmanaged_kw"] == A(base, "SS-A")["series"]["unmanaged"]
    f = {s["key"]: s for s in base["flexibility"]["funnel"]}
    assert f["delivered_simulated"]["kwh"] == pytest.approx(sum(f["delivered_simulated"]["by_asset"].values()))
    for t, x in base["discom"]["flexibility_by_transformer"].items():
        assert x["scheduled_kwh"] == base["virtual_battery"][t]["scheduled_kwh"]
    cats = base["sldc"]["flexibility"]["by_category"]
    assert {"Residential AC", "Residential water pumps", "Residential EV charging", "Commercial HVAC",
            "Industrial process (mill, conveyors, air)"} <= set(cats)
    assert all(len(v["series_kw"]) == 96 for v in cats.values())
    assert all(m["measured_kwh"] is None and m["verified_kwh"] is None and m["status"].startswith("NOT VERIFIED")
               for m in base["mv"]["rows"])
    assert "No Grid-India or SLDC integration" in base["sldc"]["status"]
    assert base["sldc"]["renewables"]["wind"] is None


def test_insufficient_flexibility_is_reported(base):
    over = [a["id"] for a in base["network"]["assets"] if a["stats"]["planned"]["blocks_above_limit"] > 0]
    assert sorted(x["asset"] for x in base["discom"]["insufficient"]) == sorted(over)


# ------------------------------------------------------------------------------ double counting
@pytest.mark.parametrize("ov", [{}, dict(mall_export_rs_per_kwh=3.0, loss_factor_pct=5.0, capacity_rs_per_kw_year=2000,
                                        deviation_rate_rs_per_kwh=4.0, hh_subscription_rs_month=250, cem_wear_rs_per_start=0)])
def test_value_flows_reconcile_for_every_case(base, ov):
    r = IR.compute(dict(base["inputs"], econ=dict(case="base", overrides={c: ov for c in IR.CASES} if ov else {})))
    for c, e in r["economics"]["cases"].items():
        L = e["ledger"]
        assert L["balanced"], (c, L["sum_of_nets_rs"], L["resource_value_minus_costs_rs"])
        assert L["transfers_rs"]["bill_savings"] == pytest.approx(e["discom"]["costs"]["lost_retail_revenue_rs"])
        assert L["transfers_rs"]["subscriptions"] == pytest.approx(e["aggregator"]["revenue"]["household_subscriptions_rs"])
        for k in ("household_reference", "mall", "cement", "aggregator", "discom", "sldc"):
            for f in ("npv_rs", "irr", "payback_years", "cash_flows"):
                assert f in e[k], (k, f)


# ------------------------------------------------------------------------------ fallback without downloaded data
def test_fallback_when_network_data_missing(base, monkeypatch):
    def boom(*a, **k):
        raise N.NeighbourhoodUnavailable("meters_15min.parquet")
    monkeypatch.setattr(N, "coordinate", boom)
    r = IR.compute({})
    assert r["residential_mode"] == "fallback_scaled" and "FALLBACK" in r["provenance"]["residential"]
    assert [a["id"] for a in r["network"]["assets"] if a["kind"] == "transformer"] == ["DT-01", "MALL-TX", "CEM-TX"]
    assert all(c["ok"] for c in r["checks"]), [c for c in r["checks"] if not c["ok"]]
    assert all(e["ledger"]["balanced"] for e in r["economics"]["cases"].values())
    assert r["run_id"] != base["run_id"]


def test_api_hierarchy_and_activation_guard():
    from fastapi.testclient import TestClient
    from suryasetu.v3 import server
    c = TestClient(server.app)
    h = c.get("/api/v3/hierarchy").json()
    assert {"SLDC-UP", "DISCOM-DEMO", "CIR-01", "DIV-01", "SS-A", "FDR-01", "DT-01", "MALL-TX", "CEM-TX"} <= {e["id"] for e in h["entities"]}
    r = c.post("/api/v3/run?lite=1&activate=0", json={"label": "not active"}).json()
    act = c.get("/api/v3/run?lite=1").json()
    assert act["version"] == "3.2"
    h2 = c.get("/api/v3/neighbourhood/homes?dt=DT-02").json()
    assert h2["dt"] == "DT-02" and len(h2["eligible_homes"]) > 0 and h2["run_id"] == act["run_id"]
    assert c.get("/api/v3/neighbourhood/homes?dt=X").status_code == 404
    assert c.post("/api/v3/run", json={"network": {"decisions": [{"dt": "DT-01", "home": 1, "kind": "ev", "decision": "other_window"}]}}).status_code == 422
    assert r["run_id"].startswith("R-")
