"""Recovery and consolidation tests: Windows launch causes (missing data, text encoding), Tomorrow's Energy Plan for
the three sites (solar, demand, uncertainty, reserves, constraints, fallback) and the Run batch engine."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest

from suryasetu.v3 import batch as BT
from suryasetu.v3 import tomorrow as T

ROOT = Path(__file__).resolve().parents[1]
REF = dict(weather="reference")


# ============================================================================================ launch repairs
def test_launchers_fetch_data_and_force_utf8():
    for f in ("run_v3.bat", "run_v2.bat", "run_platform.bat"):
        s = (ROOT / f).read_text(encoding="utf-8")
        assert "set PYTHONUTF8=1" in s and "fetch_data.ps1" in s and "py -3" in s, f
        assert b"\r\n" in (ROOT / f).read_bytes()               # Windows line endings
    ps = (ROOT / "data" / "fetch_data.ps1").read_text(encoding="utf-8")
    sh = (ROOT / "data" / "fetch_data.sh").read_text(encoding="utf-8")
    for commit in ("a78a0ecdc9009db9602107aa9cbe89b60ba20a77", "d1ffd7373f9044d53d475d41d8cdbe7c2ee3abc2",
                   "0e0ef9f7026efdcc89ce5abfc2451c6ea8bb1960", "04173582d3e9d49af4df79cd7b7839390416aaaf"):
        assert commit in ps and commit in sh                    # same pinned data on Windows and Linux


def test_no_text_io_without_explicit_encoding():
    bad = []
    for p in list((ROOT / "suryasetu").rglob("*.py")) + list((ROOT / "tools").rglob("*.py")):
        s = p.read_text(encoding="utf-8")
        if ".read_text()" in s:
            bad.append(str(p))
    assert not bad, bad


def test_server_routes_work_with_a_non_utf8_locale(tmp_path):
    """Windows defaults to a legacy code page; the C locale (ASCII) is a stricter stand-in."""
    code = ("import os;from fastapi.testclient import TestClient;from suryasetu.v3.server import app;"
            "c=TestClient(app,raise_server_exceptions=False);"
            "print(max(c.get(u).status_code for u in ['/','/api/v3/sources','/api/v3/library','/api/v3/cases',"
            "'/platform','/demo-studio','/api/v3/batch/options','/api/v3/tomorrow/sites']))")
    env = dict(os.environ, PYTHONCOERCECLOCALE="0", LC_ALL="C", PYTHONUTF8="0",
               SURYASETU_PLATFORM_DB=str(tmp_path / "p.db"))
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
    assert r.stdout.strip().splitlines()[-1] == "200", r.stderr[-2000:]


def test_missing_public_data_gives_a_clear_503():
    from fastapi.testclient import TestClient
    from suryasetu.v3.server import app

    @app.get("/__test_missing")
    def _m():
        raise FileNotFoundError(2, "No such file", "data/external/x.parquet")
    r = TestClient(app, raise_server_exceptions=False).get("/__test_missing")
    assert r.status_code == 503 and "fetch_data" in r.json()["detail"]


# ============================================================================================ solar model
def test_pv_model_energy_clipping_and_units():
    site = T.SITES["home"]
    W = T._reference_weather()
    pv = T.pv_power(site, W["ghi"], W["temp"], W["date"])
    ac = pv["ac_kw"]
    assert len(ac) == 96 and np.all(ac >= 0) and ac.max() <= site["pv"]["ac_kw"] + 1e-9
    assert ac[:16].sum() == 0 and ac[-12:].sum() == 0                     # night (before 04:00, after 21:00)
    kwh = ac.sum() * 0.25                                                 # kW x 0.25 h per 15-min block
    assert 2.5 <= kwh / site["pv"]["dc_kwp"] <= 6.5                        # plausible summer kWh/kWp/day
    small = dict(site, pv=dict(site["pv"], ac_kw=0.8))                    # undersized inverter clips
    c = T.pv_power(small, W["ghi"], W["temp"], W["date"])
    assert c["ac_kw"].max() <= 0.8 + 1e-9 and c["clipped_kwh"] > 0.1
    cloudy = T.pv_power(site, W["ghi"], W["temp"], W["date"], cloud_scale=0.5)
    assert cloudy["ac_kw"].sum() < ac.sum()


def test_open_meteo_parser_on_a_fixture():
    hours = [f"2026-12-18T{h:02d}:00" for h in range(24)] + [f"2026-12-19T{h:02d}:00" for h in range(24)]
    ghi = [max(0, 800 * np.sin(np.pi * (h - 6) / 12)) if 6 <= h <= 18 else 0 for h in range(24)] * 2
    j = dict(hourly=dict(time=hours, shortwave_radiation=ghi, temperature_2m=[20.0] * 48, cloud_cover=[10] * 48),
             _retrieved="2026-12-17T18:00+05:30")
    w = T.parse_open_meteo(j, __import__("datetime").date(2026, 12, 18))
    assert len(w["ghi"]) == 96 and w["source"] == "forecast" and "Open-Meteo" in w["provider"]
    assert w["ghi"].max() > 600 and w["ghi"][:20].max() == 0


# ============================================================================================ tomorrow's plan
@pytest.fixture(scope="module")
def plans():
    return {k: T.plan(k, REF) for k in ("home", "mall", "cement")}


def test_three_sites_plan_and_bands_are_ordered(plans):
    for k, P in plans.items():
        assert P["status"] == "OK", k
        s, d = P["solar"], P["demand"]
        assert np.all(np.array(s["q10"]) <= np.array(s["q50"]) + 1e-9) and np.all(np.array(s["q50"]) <= np.array(s["q90"]) + 1e-9)
        assert np.all(np.array(d["q10"]) <= np.array(d["q50"]) + 1e-9) and np.all(np.array(d["q50"]) <= np.array(d["q90"]) + 1e-9)
        assert s["kwh"]["q50"] == pytest.approx(sum(s["q50"]) * 0.25, rel=1e-3)
        assert np.allclose(np.array(d["essential"]) + np.array(d["flexible"]), d["q50"], atol=1e-2)
        assert P["weather"]["source"] == "reference" and "not a forecast" in P["weather"]["label"]


def test_reserves_are_separate_and_constraints_hold(plans):
    for k, P in plans.items():
        R = P["reserves"]
        assert set(R) == {"solar_uncertainty", "demand_uncertainty", "uncommitted_flexible", "battery", "grid_headroom"}
        assert R["grid_headroom"]["kw"] >= 0
        c = P["checks"]
        assert c["energy_balanced"] and c["contract_respected"] and c["critical_untouched"], k
        assert c["comfort_kh_central"] <= c["comfort_kh_unmanaged"] + 0.05      # comfort protected (home, mall)
        assert max(P["grid"]["conservative"]) <= P["grid"]["limit_kw"] + 1e-6


def test_cement_production_and_silo_limits(plans):
    pr = plans["cement"]["production"]
    assert pr["compliant"] and pr["ground_t"] >= pr["dispatched_t"] - 1e-6
    assert 0 <= pr["silo_min_t"] and pr["silo_max_t"] <= pr["silo_capacity_t"]
    assert pr["mill_hours"] <= 22.0 + 1e-9


def test_cement_infeasible_target_is_reported_not_hidden():
    r = T.plan("cement", dict(REF, cement_target_t=2600))
    assert r["status"] == "INFEASIBLE" and "Cement finish mill" in r["reasons"][0]


def test_cement_maintenance_window_is_respected():
    r = T.plan("cement", dict(REF, mill_maintenance=[8, 12]))
    mill = next(d for d in r["plan_devices"] if d["name"].startswith("Cement finish mill"))
    assert max(mill["plan_kw"][32:48]) == 0                                    # 08:00-12:00
    assert r["production"]["compliant"]


def test_lower_solar_fallback_and_conservative_mode(plans):
    low = T.plan("home", dict(REF, solar_scale=0.5))
    assert low["solar"]["kwh"]["q50"] < plans["home"]["solar"]["kwh"]["q50"]
    f = low["financial"]
    assert f["fallback_rs"] <= f["stress_unmanaged_rs"] + 1e-6                 # re-optimising never costs more
    cons = T.plan("home", dict(REF, mode="conservative"))
    assert max(cons["grid"]["conservative"]) <= cons["grid"]["limit_kw"]


def test_higher_demand_is_handled_safely():
    r = T.plan("mall", dict(REF, demand_scale=1.3, occupancy=1.2))
    assert r["status"] == "OK" and r["checks"]["contract_respected"] and r["checks"]["critical_untouched"]


def test_unavailable_equipment_is_not_scheduled():
    r = T.plan("home", dict(REF, unavailable=["EV (3.3 kW charger)"]))
    assert all(d["name"] != "EV (3.3 kW charger)" for d in r["plan_devices"])


def test_ev_departure_respected():
    r = T.plan("home", dict(REF, ev_arrival_h=20, ev_departure_h=6, ev_need_kwh=10))
    ev = next(d for d in r["plan_devices"] if d["name"].startswith("EV"))
    kw = np.array(ev["plan_kw"])
    assert kw[24:80].sum() == 0                                               # nothing between 06:00 and 20:00
    assert kw.sum() * 0.25 * 0.92 == pytest.approx(10, rel=1e-3)               # energy delivered by departure


def test_invalid_inputs_rejected():
    for bad in (dict(solar_scale=5), dict(mode="greedy"), dict(unavailable=["Teleporter"]), dict(mill_maintenance=[14, 10])):
        with pytest.raises(T.ScenarioError):
            T.plan("cement", dict(REF, **bad))


def test_plan_is_reproducible():
    a, b = T.plan("mall", REF), T.plan("mall", REF)
    assert a["financial"] == b["financial"] and a["grid"]["expected"] == b["grid"]["expected"]


# ============================================================================================ batch engine
@pytest.fixture
def batchdir(tmp_path, monkeypatch):
    monkeypatch.setattr(BT, "DIR", tmp_path)
    BT._jobs.clear()
    return tmp_path


def _wait(bid, t=600):
    end = time.time() + t
    while time.time() < end:
        j = BT.get(bid)
        if j["status"] in BT.TERMINAL:
            return j
        time.sleep(0.3)
    raise AssertionError("batch did not finish")


def test_batch_three_sites_partial_failure_retry_report_and_persistence(batchdir):
    req = dict(sites=["home", "mall", "cement"], scenarios=["normal", "low_solar", "high_target"], modes=["balanced"],
               weather="reference")
    job = BT.submit(req)
    assert job["status"] == "QUEUED" and len(job["items"]) == 7                # high_target applies to cement only
    dup = BT.submit(dict(req, sites=["cement", "mall", "home"]))               # same request, other order
    assert dup["id"] == job["id"]
    j = _wait(job["id"])
    assert j["status"] == "PARTIALLY_COMPLETED"
    ok = [i for i in j["items"] if i["status"] == "COMPLETED"]
    bad = [i for i in j["items"] if i["status"] == "FAILED"]
    assert len(ok) == 6 and [i["id"] for i in bad] == ["cement:high_target:balanced"]
    assert "no feasible plan" in bad[0]["error"]
    for i in ok:
        r = i["result"]
        assert r["optimised_rs"] <= r["baseline_rs"] + 1e-6 and r["headroom_kw"] >= 0
    # persisted: reload from disk in a fresh registry
    BT._jobs.clear()
    again = BT.get(job["id"])
    assert again["status"] == "PARTIALLY_COMPLETED" and len([i for i in again["items"] if i["result"]]) == 6
    md = BT.report(job["id"])
    assert "PARTIALLY_COMPLETED" in md and "cement:high_target:balanced" in md and "home:normal:balanced" in md
    # retry keeps the successful results and re-runs only the failure
    before = {i["id"]: i["result"] for i in again["items"] if i["status"] == "COMPLETED"}
    BT.retry(job["id"])
    j2 = _wait(job["id"])
    assert {i["id"]: i["result"] for i in j2["items"] if i["status"] == "COMPLETED"} == before
    assert next(i for i in j2["items"] if i["status"] == "FAILED")["attempts"] == 2


def test_batch_complete_and_scenarios_change_results(batchdir):
    job = BT.submit(dict(sites=["home"], scenarios=["normal", "low_solar", "high_demand", "equipment_unavailable"],
                         modes=["balanced", "conservative"], weather="reference"))
    j = _wait(job["id"])
    assert j["status"] == "COMPLETED" and len(j["items"]) == 8
    r = {i["id"]: i["result"] for i in j["items"]}
    assert r["home:low_solar:balanced"]["solar_kwh"] < r["home:normal:balanced"]["solar_kwh"]
    assert r["home:high_demand:balanced"]["demand_kwh"] > r["home:normal:balanced"]["demand_kwh"]


def test_batch_validation_cancel_and_mall_cement(batchdir):
    for bad in (dict(sites=[], scenarios=["normal"]), dict(sites=["home"], scenarios=["nope"]),
                dict(sites=["home"], scenarios=["high_target"]), dict(sites=["home"], scenarios=["normal"], modes=["x"])):
        with pytest.raises(BT.BatchError):
            BT.submit(bad)
    job = BT.submit(dict(sites=["mall", "cement"], scenarios=["normal", "cloudy", "hot_day"], modes=["balanced"],
                         weather="reference"))
    BT.cancel(job["id"])
    j = _wait(job["id"])
    assert j["status"] in ("CANCELLED", "COMPLETED")
    if j["status"] == "CANCELLED":
        assert any(i["status"] == "CANCELLED" for i in j["items"])
        assert all(i["result"] is not None for i in j["items"] if i["status"] == "COMPLETED")
    with pytest.raises(BT.BatchError):
        BT.cancel(job["id"])


def test_batch_api(batchdir):
    from fastapi.testclient import TestClient
    from suryasetu.v3.server import app
    c = TestClient(app)
    assert c.post("/api/v3/batch", json={"sites": ["home"]}).status_code == 422
    v = c.post("/api/v3/batch", json={"sites": ["home"], "scenarios": ["normal"], "weather": "reference"}).json()
    _wait(v["id"])
    g = c.get(f"/api/v3/batch/{v['id']}").json()
    assert g["status"] == "COMPLETED" and g["items"][0]["result"]["expected_saving_rs"] > 0
    assert c.get(f"/api/v3/batch/{v['id']}/report").status_code == 200
    assert c.post(f"/api/v3/batch/{v['id']}/retry").status_code == 409        # nothing to retry
    assert c.get("/api/v3/batch/Bnope").status_code == 404
    assert c.post("/api/v3/tomorrow/home", json={"solar_scale": 9}).status_code == 422
