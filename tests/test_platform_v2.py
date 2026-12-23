"""V2 platform tests: Demo Studio, overnight permissions, wrapped ToD windows, AMI/MDMS ingest, API keys,
multi-DT network aggregation, modify-time, no-action, provenance and the pricing calculator.
Data-dependent tests skip only when the public data or stored results are absent (suite rule)."""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pytest

from suryasetu.platform import balance as B
from suryasetu.platform import pricing as PRC
from suryasetu.platform import provenance as PV
from suryasetu.platform.automation import Automation, Gate, in_window, rec_inside_window
from suryasetu.platform.db import DB, new_id
from suryasetu.platform.security import set_consent

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "results" / "platform" / "demo_summary.json"
FEEDER = ROOT / "results" / "platform" / "feeder_fdr2.json"
WEATHER = ROOT / "data" / "external" / "MYTH-09_IEMS_CC" / "data" / "solar" / "Mathura_2020.parquet"
DATA = pytest.mark.skipif(not (WEATHER.exists() and SUMMARY.exists()), reason="public data or demo results not available")


# ============================================================================================ windows
def test_in_window_daytime_and_overnight():
    assert in_window(44, (10, 16)) and not in_window(64, (10, 16))        # 11:00 in, 16:00 out (end exclusive)
    assert in_window(92, (22, 6)) and in_window(4, (22, 6))               # 23:00 and 01:00 overnight
    assert not in_window(40, (22, 6)) and not in_window(24, (22, 6))      # 10:00 and 06:00 outside


def test_rec_inside_window_uses_profile_blocks():
    prof = [0.0] * 96
    for t in (92, 93, 94, 95, 0, 1):
        prof[t] = 3.3
    assert rec_inside_window(dict(profile_kw=prof), (22, 6))
    prof[30] = 1.0                                                        # one block at 07:30 leaks outside
    assert not rec_inside_window(dict(profile_kw=prof), (22, 6))


@pytest.fixture
def adb(tmp_path):
    db = DB(tmp_path / "t.db")
    db.insert("organisations", dict(id="o", name="d", kind="discom"))
    db.insert("customers", dict(id="c1", org_id=None, discom_id="o", segment="residential", display_name="c1",
                                consumer_category="d", tariff_id=None, created_at=time.time(), demo=0))
    db.insert("sites", dict(id="s1", customer_id="c1", name="s1", solar_status="none", smart_meter=1))
    db.insert("assets", dict(id="ev", site_id="s1", kind="ev_charger", name="EV", params={}, critical=0,
                             controllable=1, controller="ocpp"))
    set_consent(db, "c1", "automation", True, "t")
    return db


def test_overnight_standing_permission_covers_overnight_ev_only(adb):
    a = Automation(adb)
    a.create_standing("s1", "ev", "t", (22, 6), 240)
    prof = [0.0] * 96
    for t in range(92, 96):
        prof[t] = 3.3
    rec = dict(id=new_id("rec"), site_id="s1", asset_id="ev", target_date="2020-06-19", created_at=time.time(),
               status="proposed", json=dict(model="ev", start_block=92, end_block=96, power_kw=3.3, profile_kw=prof))
    adb.insert("recommendations", rec)
    assert a.covering_rule(adb.get("recommendations", rec["id"])) is not None
    prof2 = [0.0] * 96
    for t in range(72, 80):                                               # 18:00-20:00: outside 22-06
        prof2[t] = 3.3
    rec2 = dict(rec, id=new_id("rec"), json=dict(model="ev", start_block=72, end_block=80, power_kw=3.3, profile_kw=prof2))
    adb.insert("recommendations", rec2)
    assert a.covering_rule(adb.get("recommendations", rec2["id"])) is None


def test_standing_permission_rejects_empty_window(adb):
    with pytest.raises(Gate):
        Automation(adb).create_standing("s1", "ev", "t", (22, 22), 60)


# ============================================================================================ tariffs
def test_tod_window_wraps_midnight():
    t = B.tariff("UP-CI-TOD-REPORTED")
    m = B.tod_multiplier(t)
    assert m[19 * 4] == pytest.approx(1.15) and m[1 * 4] == pytest.approx(1.15)   # 19:00 and 01:00 peak
    assert m[2 * 4] == pytest.approx(1.0)                                           # 02:00 normal again
    assert m[10 * 4] == pytest.approx(0.85)                                         # 10:00 solar hours
    z = B.tod_zone(t)
    assert z[23 * 4] == "peak" and z[3 * 4] == "normal"


def test_reported_residential_tariff_has_no_tod_and_a_source():
    t = B.tariff("UP-LMV1-REPORTED")
    assert not t.get("tod") and "PVVNL" in t["source"]
    assert np.all(B.tod_multiplier(t) == 1.0)


# ============================================================================================ provenance
def test_provenance_classes_complete_and_classify():
    need = {"REAL_MEASURED", "REAL_PUBLIC_AGGREGATE", "REAL_WEATHER", "WEATHER_FORECAST", "MODELLED_PHYSICAL",
            "MODELLED_STATISTICAL", "SCALED_REAL", "SYNTHETIC", "ASSUMED"}
    assert need <= set(PV.CLASSES)
    for legacy in ("MEASURED", "MODELLED", "ASSUMED", "SIMULATED"):
        assert PV.classify(legacy) in PV.CLASSES


# ============================================================================================ pricing
GOOD = dict(segment="residential", sites=100, price_per_site_month_rs=99, onboarding_fee_rs=0,
            hardware_cost_per_site_rs=1500, cost_to_serve_per_site_month_rs=40, acquisition_cost_per_site_rs=800,
            monthly_churn_pct=2, customer_annual_saving_rs=7600)


def test_pricing_requires_every_input():
    for k in GOOD:
        bad = dict(GOOD)
        bad.pop(k)
        with pytest.raises(PRC.PricingError):
            PRC.calculate(bad)
    with pytest.raises(PRC.PricingError):
        PRC.calculate(dict(GOOD, monthly_churn_pct=0))
    with pytest.raises(PRC.PricingError):
        PRC.calculate(dict(GOOD, price_per_site_month_rs=-1))


def test_pricing_hand_checked():
    r = PRC.calculate(GOOD)["results"]
    assert r["arr_rs"] == pytest.approx(12 * 99 * 100)
    assert r["gross_margin_per_site_month_rs"] == pytest.approx(59)
    assert r["lifetime_value_rs"] == pytest.approx(59 * 50)
    assert r["payback_months"] == pytest.approx(2300 / 59)
    assert r["customer_net_benefit_year_rs"] == pytest.approx(7600 - 1188)


def test_pricing_warns_when_customer_worse_off():
    w = PRC.calculate(dict(GOOD, price_per_site_month_rs=800))["warnings"]
    assert any("worse off" in x for x in w)


# ============================================================================================ API (data needed)
@pytest.fixture
def api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import suryasetu.platform.app as A
    monkeypatch.setattr(A, "_db", None)
    monkeypatch.setattr(A, "DB_PATH", tmp_path / "api.db")
    c = TestClient(A.app)
    tok = lambda u: {"Authorization": "Bearer " + c.post("/api/auth/demo-login", json={"username": u}).json()["token"]}
    return c, tok


@DATA
def test_studio_controls_drive_results(api):
    c, _ = api
    assert c.get("/api/studio/controls").status_code == 200                       # no sign-in in demo mode
    run = lambda **k: c.post("/api/studio/run", json={"segment": "residential", "controls": k}).json()
    base = run()
    assert base["status"] == "ok" and len(base["steps"]) >= 10
    assert base["kpis"]["executed"] >= 1
    manual = run(automation="manual")
    assert manual["kpis"]["executed"] == 0 and manual["kpis"]["saving_measured_rs"] == pytest.approx(0, abs=1e-6)
    cloudy = run(weather="cloudy")
    assert sum(cloudy["series"]["pv_forecast"]) < sum(base["series"]["pv_forecast"])
    assert c.post("/api/studio/run", json={"segment": "residential", "controls": {"solar": "lots"}}).status_code == 422
    assert c.post("/api/studio/run", json={"segment": "spaceship"}).status_code == 422
    assert base["provenance"]                                                     # every run carries provenance


@DATA
def test_studio_outage_blocks_every_command(api):
    c, _ = api
    r = c.post("/api/studio/run", json={"segment": "industrial", "controls": {"comms": "outage"}}).json()
    assert r["kpis"]["executed"] == 0 and r["kpis"]["failed"] >= 1


@DATA
def test_studio_discom_selects_stored_runs(api):
    c, _ = api
    a = c.post("/api/studio/run", json={"segment": "discom", "controls": {"participation": "25"}}).json()
    b = c.post("/api/studio/run", json={"segment": "discom", "controls": {"participation": "100"}}).json()
    assert a["status"] == b["status"] == "ok"
    assert a["steps"] != b["steps"]


@DATA
@pytest.mark.skipif(not FEEDER.exists(), reason="feeder run not stored (python tools/platform_feeder.py)")
def test_network_head_is_coincident_not_sum_of_peaks(api):
    c, tok = api
    d = tok("discom.operator")
    f = c.get("/api/network/feeders/fd_f2", headers=d).json()
    for k, s in f["strategies"].items():
        head = np.asarray(s["head_kw"])
        assert s["head_peak_kw"] == pytest.approx(head.max(), abs=0.01)          # series stored to 3 dp
        assert s["sum_of_dt_peaks_kw"] >= s["head_peak_kw"] - 1e-6
        assert abs(s["head_intervals_above_limit"] - int((head > f["head_limit_kw"] + 1e-6).sum())) <= 1
    assert not f["strategies"]["coordinated"]["all_limits_met"]                       # honest verdict on this day
    assert "reinforcement" in f["verdict"]
    w = c.get("/api/network/feeders/fd_f2?head_kva=1000", headers=d).json()["what_if"]
    assert w["baseline"]["intervals_above"] == 0
    tx = c.get("/api/network/transformers", headers=d).json()["transformers"]
    assert [t["risk_rank"] for t in tx] == list(range(1, len(tx) + 1))
    assert all(tx[i]["risk"]["score"] >= tx[i + 1]["risk"]["score"] for i in range(len(tx) - 1))
    assert c.get("/api/network/tree", headers=tok("meena")).status_code == 403


@DATA
@pytest.mark.skipif(not FEEDER.exists(), reason="feeder run not stored")
def test_network_report_is_hashed_and_audited(api):
    import hashlib
    c, tok = api
    d = tok("discom.operator")
    r = c.post("/api/network/report", headers=d, json={"scope": "test"}).json()
    body, tail = r["markdown"].rsplit("\nContent hash (SHA-256): ", 1)       # hash covers everything above its line
    assert r["sha256"] == hashlib.sha256(body.encode()).hexdigest() and r["sha256"] in tail
    assert "DEMO ENVIRONMENT" in r["markdown"]
    audit = c.get("/api/admin/audit", headers=tok("platform.admin")).json()
    assert any("report" in str(e.get("action", "")) for e in audit.get("events", audit.get("audit", [])))


@DATA
def test_mdms_ingest_mapping_vee_and_synthetic_label(api):
    c, tok = api
    adm = tok("platform.admin")
    csv = c.get("/api/integrations/mdms/sample", headers=adm).json()["csv"]
    r = c.post("/api/integrations/mdms/ingest", headers=adm, json={"csv": csv}).json()
    assert r["mode"] == "B"
    assert r["mapping_errors"] and r["mapping_errors"][0]["reason"].startswith("meter not mapped")
    m = r["meters"][0]
    assert m["stored"] > 0 and m["flags"].get("ESTIMATED", 0) >= 1
    st = c.get("/api/integrations/status", headers=adm).json()["ami"]
    assert st["missing_interval_pct"] is not None and st["last_successful_reading"]
    import suryasetu.platform.app as A
    row = A.get_db().query("SELECT data_class, processing FROM measurements WHERE site_id='sit_meena' "
                           "AND processing IS NOT NULL LIMIT 1")
    assert row and row[0]["data_class"] == "SYNTHETIC" and row[0]["processing"]
    assert c.post("/api/integrations/mdms/ingest", headers=tok("discom.operator"), json={"csv": csv}).status_code == 403


@DATA
def test_api_key_scope_and_revocation(api):
    c, tok = api
    adm = tok("platform.admin")
    k = c.post("/api/admin/api-keys", headers=adm, json={"name": "t", "scope": "mdms:ingest"}).json()
    csv = c.get("/api/integrations/mdms/sample", headers=adm).json()["csv"]
    assert c.post("/api/integrations/mdms/ingest", headers={"X-API-Key": k["key"]}, json={"csv": csv}).status_code == 200
    assert c.post("/api/integrations/mdms/ingest", headers={"X-API-Key": "wrong"}, json={"csv": csv}).status_code == 403
    keys = c.get("/api/admin/api-keys", headers=adm).json()["keys"]
    assert k["key"] not in str(keys)
    c.post(f"/api/admin/api-keys/{k['id']}/revoke", headers=adm)
    assert c.post("/api/integrations/mdms/ingest", headers={"X-API-Key": k["key"]}, json={"csv": csv}).status_code == 403


@DATA
def test_plan_tomorrow_series_modify_bounds_and_no_action(api):
    c, tok = api
    m = tok("meena")
    p = c.post("/api/sites/sit_meena/plan", headers=m).json()
    tm = p["tomorrow"]
    for k in ("pv_p10", "pv_p50", "pv_p90", "demand_baseline", "demand_optimised", "import_optimised", "export_optimised"):
        assert len(tm[k]) == 96
    assert all(a <= b + 1e-9 for a, b in zip(tm["pv_p10"], tm["pv_p90"]))
    movable = [r for r in p["recommendations"] if r.get("json", r).get("model") in ("run", "store", "ev")]
    assert movable
    rid = movable[0]["id"]
    ok = c.post(f"/api/recommendations/{rid}/modify", headers=m, json={"start_h": 12})
    assert ok.status_code == 200 and ok.json()["recommendation"]["json"]["window"].startswith("12:00")
    bad = c.post(f"/api/recommendations/{rid}/modify", headers=m, json={"start_h": 20})
    assert bad.status_code == 422 and "window" in bad.json().get("error", bad.text)
    from suryasetu.platform import recommend as R
    na = R.no_action({"id": "x", "name": "x"}, 100.0, 100.0)
    assert na["status"] == "no_action" and na["expected_saving_rs"] == 0.0 and "No change" in na["asset_name"]


@DATA
def test_pricing_route_validates(api):
    c, tok = api
    d = tok("discom.operator")
    assert c.post("/api/business/pricing", headers=d, json={}).status_code == 422
    r = c.post("/api/business/pricing", headers=d, json=GOOD).json()
    assert "not a SuryaSetu price" in r["label"]
