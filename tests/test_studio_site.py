"""Simulation Studio, City & Grid Explorer, Price & Load Explorer, Market & Financial Value, Grid Reliability:
backend correctness against the canonical engine and topology, and an end-to-end judge journey in a browser."""
from __future__ import annotations

import copy
import json
import socket
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from suryasetu.experiments.fullsite import engine as EN
from suryasetu.experiments.fullsite import studio as ST

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def ctx():
    try:
        return EN.Context()
    except Exception as e:                                     # noqa: BLE001
        pytest.skip(f"model data not available: {e}")


@pytest.fixture(scope="module")
def client(ctx):
    from fastapi.testclient import TestClient
    from suryasetu.experiments.fullsite import server
    server._state["ctx"] = ctx
    server._state["public_safe"] = False
    return TestClient(server.app)


@pytest.fixture(scope="module")
def run(client):
    return client.post("/api/run", json=EN.PRESETS["base_mixed"]).json()


# ------------------------------------------------------------------------------------------------- map / topology
def test_map_nodes_are_the_modelled_assets(client, ctx):
    L = client.get("/api/city/layout").json()
    net = ctx.inp.net
    assert {n["id"] for n in L["nodes"]} == set(net.assets)
    for n in L["nodes"]:
        assert n["parent"] == net.assets[n["id"]].parent_asset_id
        assert 0 <= n["x"] <= L["width"] and 0 <= n["y"] <= L["height"]
    assert {t["id"] for t in L["ties"]} == set(net.switching)
    assert L["label"].startswith("SCHEMATIC SYNTHETIC-CITY MAP") and "not an actual DISCOM" in L["label"]
    assert {z["around"] for z in L["zones"] if z["kind"] == "residential"} == {"DT-01", "DT-02", "DT-03"}


def test_asset_detail_follows_topology_and_run(client, run):
    a = client.get(f"/api/asset/DT-01?run={run['run_id']}").json()
    assert a["path"][-3:] == ["FDR-01", "BR-01", "DT-01"] and a["feeder"] == "FDR-01" and a["supplies"]["households"] == 200
    v = run["network"]["assets"]["DT-01"]
    assert a["loading"]["peak_kw"] == pytest.approx(v["peak_kw"]) and a["loading"]["status"] == ST.status(v["loading_pct"])
    h = client.get(f"/api/asset/HOS-1-LV?run={run['run_id']}").json()
    assert h["transformer"] == "DT-H1" and h["feeder"] == "PF-2" and h["loading"] is None
    f = client.get(f"/api/asset/FDR-01?run={run['run_id']}").json()
    assert f["loading"]["status"] == "OVERLOAD" and f["loading"]["overload_kwh"] == pytest.approx(run["network"]["assets"]["FDR-01"]["overload_kwh"])
    assert client.get("/api/asset/NOPE").status_code == 404


# ------------------------------------------------------------------------------------------------- market
def test_market_reconciles_and_hides_15min_curve(client, ctx, run):
    m = client.get(f"/api/market?run={run['run_id']}").json()
    p = np.asarray(ctx.prices["P-DAM"])
    assert len(m["price_hourly"]) == 24 and m["price_hourly"] == pytest.approx(p.reshape(24, 4).mean(1).round(3).tolist(), abs=1e-3)
    assert "96" not in json.dumps({k: len(v) for k, v in m.items() if isinstance(v, list)})
    ec = run["economics"]
    assert m["totals"]["reduction"] == pytest.approx(ec["modelled_procurement_cost_reduction_rs"], abs=0.05)
    assert m["totals"]["removed_value"] == pytest.approx(ec["value_of_removed_energy_rs"], abs=0.05)
    assert m["totals"]["added_cost"] == pytest.approx(ec["cost_of_added_energy_rs"], abs=0.05)
    assert sum(m["cost_hourly"]["unmanaged"]) == pytest.approx(m["totals"]["unmanaged"], abs=0.5)
    assert m["totals"]["net_after_wear"] == pytest.approx(ec["perspectives"]["operating_benefit_net_of_wear_rs"], abs=0.05)
    assert m["spread"] == pytest.approx(m["evening_avg"] - m["daytime_avg"])
    assert "not trading profit" in m["label"] and any(t["category"] == "Actual trading profit" and t["modelled"] is False for t in m["trading"])
    assert m["evidence"] == "REAL_MEASURED" and "NON-CONTEMPORANEOUS" in m["source"].upper()


# ------------------------------------------------------------------------------------------------- network option
def test_network_capacity_setting_reaches_the_lp(client, run):
    assert EN.config_hash(EN.validate(EN.PRESETS["base_mixed"])) == run["run_id"]           # old ids unchanged
    c = copy.deepcopy(EN.PRESETS["base_mixed"]); c["network"] = dict(limit_scale_pct=90, scope="FDR-01")
    o = client.post("/api/run", json=c).json()
    assert o["run_id"] != run["run_id"] and o["config"]["network"] == dict(limit_scale_pct=90.0, scope="FDR-01")
    assert o["network"]["assets"]["FDR-01"]["limit_kw"] == pytest.approx(run["network"]["assets"]["FDR-01"]["limit_kw"] * 0.9)
    assert o["network"]["assets"]["SS-1"]["limit_kw"] == run["network"]["assets"]["SS-1"]["limit_kw"]
    assert o["solve"]["min_violation_kwh"] > run["solve"]["min_violation_kwh"] and o["network"]["total_overload_kwh"] > 0
    for bad in (dict(limit_scale_pct=160), dict(limit_scale_pct=90, scope="NOPE"), dict(foo=1)):
        c2 = copy.deepcopy(EN.PRESETS["base_mixed"]); c2["network"] = bad
        assert client.post("/api/run", json=c2).status_code == 422


# ------------------------------------------------------------------------------------------------- reliability
def test_reliability_matches_topology_checks(client, ctx, run):
    g = client.get(f"/api/reliability?run={run['run_id']}").json()
    flows = {a: np.asarray(v["optimised"]) for a, v in run["series"]["asset_kw"].items()}
    lims = {a: v["limit_kw"] for a, v in run["network"]["assets"].items()}
    direct = ctx.inp.net.tie_transfer("TIE-12", "PF-2", ["DT-H1"], flows, lims)
    assert g["tie_transfer"]["DT-H1 only (hospital first)"]["optimised"]["feasible"] == direct["feasible"]
    assert g["energy_not_served"]["status"].startswith("0 BY CONSTRUCTION")
    for a, v in g["assets"].items():
        assert v["overload_blocks"][1] == run["network"]["assets"][a]["blocks_ge_100"]
    assert set(g["overload_timeline"]) == {a for a, v in g["assets"].items() if any(v["overload_blocks"])}
    assert len(g["recorded_faults"]) == 14 and "NOT re-run" in g["recorded_note"]
    assert "voltage" in g["not_modelled"] and g["outage_scope"]["PF-2"]["facilities"] == ["DEP-1", "HOS-1"]


def test_portfolio_least_cost_rule(client):
    s = client.post("/api/strategies", json=EN.PRESETS["high_mixed"]).json()
    S, lc = s["strategies"], s["least_cost_feasible"]
    feas = [k for k, v in S.items() if v["network_feasible"]]
    if feas:
        assert lc["code"] == max(feas, key=lambda k: S[k]["perspectives"]["society_resource_upper_bound_rs_day_eq"])
    else:
        assert lc["code"] is None and lc["note"]
    assert all(isinstance(v["restoration_tie12_hospital_first"], bool) for v in S.values())


# ------------------------------------------------------------------------------------------------- Meena, report, persistence
def test_explanations_and_report(client, run):
    a = client.get(f"/api/explain?run={run['run_id']}&q=overload").json()
    assert a["run_id"] == run["run_id"] and "does not run simulations" in a["label"] and "FDR-01" in " ".join(a["answer"])
    assert client.get(f"/api/explain?run={run['run_id']}&q=nonsense").status_code == 422
    t = client.get(f"/api/runs/{run['run_id']}/download/scenario_report").text
    assert run["run_id"] in t and "## Limitations" in t and "not realised savings or trading profit" in t and '"price": "P-DAM"' in t


def test_runs_reload_from_disk(client, run):
    from suryasetu.experiments.fullsite import server
    server._state["runs"].pop(run["run_id"])
    assert client.get(f"/api/runs/{run['run_id']}").json()["run_id"] == run["run_id"]
    assert client.get("/api/runs/../../etc").status_code == 404


# ------------------------------------------------------------------------------------------------- judge journey
@pytest.fixture(scope="module")
def live(ctx):
    pw = pytest.importorskip("playwright.sync_api")
    import uvicorn
    from suryasetu.experiments.fullsite import server
    server._state["ctx"] = ctx
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.1)
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        yield f"http://127.0.0.1:{port}", b
        b.close()
    srv.should_exit = True


def test_judge_journey_end_to_end(live, client):
    url, b = live
    pg = b.new_page(viewport={"width": 1360, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto(url + "/"); pg.evaluate("localStorage.setItem('ss:ds','fullsite')"); pg.goto(url + "/#sim/city")
    pg.wait_for_function("window.SS && !SS.state.booting", timeout=60000)
    pg.wait_for_selector("#citySvg .node", timeout=30000)
    L = client.get("/api/city/layout").json()
    drawn = set(pg.eval_on_selector_all("#citySvg .node", "els => els.map(e => e.dataset.id)"))
    assert drawn <= {n["id"] for n in L["nodes"]} and {"SS-1", "FDR-01", "DT-01", "DT-H1", "IND-1-HT"} <= drawn
    pg.click('#citySvg .node[data-id="DT-H1"]'); pg.wait_for_function("document.querySelector('#assetBox h3') && document.querySelector('#assetBox h3').textContent.includes('DT-H1')")
    assert "PF-2" in pg.inner_text("#assetBox")
    pg.click('#modeT button[data-k="sld"]'); pg.wait_for_selector("#citySvg rect", timeout=10000)
    pg.evaluate("location.hash='sim/prices'"); pg.wait_for_selector("#hR", timeout=30000)
    pg.fill("#hR", "22"); pg.dispatch_event("#hR", "input")
    assert "22:00" in pg.inner_text("#hT")
    pg.evaluate("location.hash='sim/studio'"); pg.wait_for_selector("#runSim", timeout=30000)
    pg.fill('input[type=number][data-k="residential"]', "70"); pg.dispatch_event('input[type=number][data-k="residential"]', "input")
    pg.select_option("#nScope", "FDR-01"); pg.fill("#nScaleN", "95"); pg.dispatch_event("#nScaleN", "change")
    pg.click("#runSim"); pg.wait_for_function("document.querySelector('#simStat') && document.querySelector('#simStat').textContent.includes('complete')", timeout=90000)
    rid = pg.evaluate("SS.state.activeRun")
    o = client.get(f"/api/runs/{rid}").json()
    assert o["config"]["segments"]["residential"]["participation_pct"] == 70 and o["config"]["network"] == dict(limit_scale_pct=95.0, scope="FDR-01")
    assert rid in pg.inner_text("#simOut")
    pg.evaluate("location.hash='sim/market'"); pg.wait_for_selector("#pfRun", timeout=30000)
    m = client.get(f"/api/market?run={rid}").json()
    assert f"{m['totals']['unmanaged']:,.0f}".replace(",", "") in pg.inner_text("#sim-market").replace(",", "")
    pg.click("#pfRun"); pg.wait_for_selector("#pfOut table", timeout=120000)
    pg.evaluate("location.hash='sim/reliability'"); pg.wait_for_selector("#rHeat .c", timeout=30000)
    pg.click('#rHeat .rl[data-go="FDR-01"]'); pg.wait_for_function("location.hash === '#sim/city'")
    pg.wait_for_function("document.querySelector('#assetBox h3') && document.querySelector('#assetBox h3').textContent.includes('FDR-01')", timeout=30000)
    r = pg.request.get(url + f"/api/runs/{rid}/download/scenario_report")
    assert r.ok and rid in r.text()
    assert not errs, errs
