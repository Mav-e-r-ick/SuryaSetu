"""Platform layer tests: energy calculations, forecasting, optimisation, automation, triggers, aggregation, security,
financial validation and the end-to-end demonstration outputs. Data-dependent tests skip only when the public data
has not been fetched (same rule as the rest of the suite)."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from suryasetu.platform import aggregation as AG
from suryasetu.platform import assets as AS
from suryasetu.platform import balance as B
from suryasetu.platform import economics as EC
from suryasetu.platform import forecasting as FC
from suryasetu.platform import quality as Q
from suryasetu.platform import scheduler as SC
from suryasetu.platform import triggers as TR
from suryasetu.platform.automation import MAX_RETRIES, Automation, Gate, SimulatedDevice
from suryasetu.platform.db import DB, new_id
from suryasetu.platform.security import (AccessDenied, ValidationError, create_user, has_consent, hash_password,
                                         login, set_consent, site_access, user_for_token)

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "results" / "platform" / "demo_summary.json"
VALID = ROOT / "results" / "platform" / "forecast_validation.json"
WEATHER = ROOT / "data" / "external" / "MYTH-09_IEMS_CC" / "data" / "solar" / "Mathura_2020.parquet"
T = np.full(96, 32.0)


def dev(kind, **f):
    return AS.device_model(kind, AS.field_values(kind, f)[0], kind, kind)


# ============================================================================================ energy calculations
def test_balance_without_storage_identities():
    load = np.full(96, 1.0)
    pv = np.zeros(96)
    pv[40:56] = 3.0
    r = B.balance(load, pv)
    t = r["totals"]
    assert r["balanced"]
    assert abs(t["pv_kwh"] - (t["solar_to_load_kwh"] + t["export_kwh"])) < 1e-9          # PV = self + export
    assert abs(t["load_kwh"] - (t["solar_to_load_kwh"] + t["import_kwh"])) < 1e-9        # load = self + import
    assert abs(t["self_consumption_ratio"] - 4.0 / 12.0) < 1e-9


def test_battery_losses_and_no_double_counting():
    load = np.full(96, 0.5)
    pv = np.zeros(96)
    pv[40:56] = 2.0
    c = np.zeros(96)
    c[40:48] = 1.0
    d = np.zeros(96)
    d[76:84] = 0.9
    r = B.balance(load, pv, c, d, 0.95, 0.95, 1.0)
    t = r["totals"]
    expected_loss = (2.0 - 1.8) - (2.0 * 0.95 - 1.8 / 0.95)
    assert abs(t["battery_losses_kwh"] - expected_loss) < 1e-9
    assert r["checks"]["no_double_count"] < 1e-9 and r["checks"]["solar_split"] < 1e-9
    assert not (np.minimum(r["series"]["import_kw"], r["series"]["export_kw"]) > 0).any()
    with pytest.raises(ValueError):
        B.balance(load, -pv)


def test_settlement_modes_hand_checked():
    t = json.loads(json.dumps(B.tariff("UP-IL-RES")))
    t["tod"] = {}
    t["energy_slabs"] = [[None, 6.0]]
    t["fixed_rs_per_kw_month"] = 0.0
    imp, exp_ = np.zeros(96), np.zeros(96)
    imp[0:4] = 2.0            # 2 kWh imported
    exp_[40:44] = 4.0         # 4 kWh exported
    t["settlement"] = dict(mode="net_metering", export_rate_rs_kwh=2.5)
    nm = B.settle_day(imp, exp_, t, 200, 3)
    assert abs(nm["energy_rs"] - (-(4 - 2) * 2.5)) < 1e-9         # netted, surplus 2 kWh at 2.5
    t["settlement"]["mode"] = "net_billing"
    nb = B.settle_day(imp, exp_, t, 200, 3)
    assert abs(nb["energy_rs"] - (2 * 6.0 - 4 * 2.5)) < 1e-9
    t["settlement"]["mode"] = "gross_metering"
    load, pv = np.zeros(96), np.zeros(96)
    load[0:4], pv[40:44] = 2.0, 4.0
    gm = B.settle_day(imp, exp_, t, 200, 3, pv_kw=pv, load_kw=load)
    assert abs(gm["energy_rs"] - (2 * 6.0 - 4 * 2.5)) < 1e-9


def test_monthly_bill_slabs_and_export_credit():
    t = B.tariff("UP-IL-RES")
    m = B.monthly_bill(t, 260.0, 40.0, connected_kw=3.0)        # net 220 kWh
    assert abs(m["energy_rs"] - (100 * 5.5 + 50 * 5.5 + 70 * 6.0)) < 1e-9
    assert m["fixed_rs"] == 330.0 and m["export_credit_rs"] == 0.0
    m2 = B.monthly_bill(t, 50.0, 80.0)                           # surplus 30 kWh credited
    assert m2["billed_kwh"] == 0 and abs(m2["export_credit_rs"] - 30 * 2.5) < 1e-9


def test_tariff_selection_and_tod():
    # V2 adds the REPORTED UP domestic tariff alongside the illustrative one
    assert {x["id"] for x in B.tariffs_for("UP", "residential")} == {"UP-IL-RES", "UP-LMV1-REPORTED"}
    assert B.tariff("UP-LMV1-REPORTED")["tod"] == {} and "PVVNL" in B.tariff("UP-LMV1-REPORTED")["source"]
    assert B.tariffs_for("RJ")[0]["settlement"]["mode"] == "net_billing"
    m = B.tod_multiplier(B.tariff("UP-IL-COM"))
    assert m[40] == 0.8 and m[76] == 1.2 and m[4] == 1.0
    with pytest.raises(KeyError):
        B.tariff("XX")


# ============================================================================================ data quality
def test_quality_checks_detect_injected_faults():
    ts = list(pd.date_range("2020-06-01", periods=2 * 96, freq="15min"))
    v = [0.5] * len(ts)
    v[10] = -3.0                       # impossible
    v[50] = 40.0                       # spike / above limit
    ts[20] = ts[20] + pd.Timedelta(minutes=3)   # clock drift
    df = pd.DataFrame(dict(ts=ts, value=v))
    df = pd.concat([df, df.iloc[[30]]])          # duplicate
    df = df.drop(index=list(range(60, 70)))      # gap
    df = df.iloc[::-1]                           # out of order
    r = Q.check(df, max_kw=20.0)["report"]
    found = {i["check"] for i in r["issues"]}
    assert {"impossible_value", "duplicate_timestamp", "out_of_order", "clock_drift", "missing_interval"} <= found
    assert r["flags"].get("REJECTED", 0) >= 2 and r["flags"].get("ESTIMATED", 0) > 0


def test_quality_register_reset_and_units():
    ts = pd.date_range("2020-06-01", periods=96, freq="15min")
    reg = np.cumsum(np.full(96, 125.0))          # Wh register
    reg[50:] -= reg[49] + 10                     # reset
    r = Q.check(pd.DataFrame(dict(ts=ts, value=reg)), quantity="consumption_kw", unit="Wh", cumulative=True)
    assert any(i["check"] == "meter_reset" for i in r["report"]["issues"])
    s = r["series"]["value"].dropna()
    assert abs(float(s.median()) - 0.5) < 1e-6                 # 125 Wh per 15 min = 0.5 kW
    with pytest.raises(ValueError):
        Q.to_standard_unit(pd.Series([1.0]), "kWh", "consumption_kw")


# ============================================================================================ forecasting
def test_metrics_and_pinball():
    m = FC.metrics([1, 2, 3, np.nan], [2, 2, 2, 5])
    assert m["n"] == 3 and abs(m["mae"] - 2 / 3) < 1e-12 and abs(m["bias"]) < 1e-12
    assert abs(FC.pinball([1.0], [0.0], 0.9) - 0.9) < 1e-12


def test_features_use_only_past_days():
    rng = np.random.default_rng(0)
    X = rng.random((30, 96, 5))
    temp = rng.random((30, 96)) * 10 + 25
    dates = pd.date_range("2020-06-01", periods=30)
    m = FC.RidgeDemand(10.0).fit(X, temp, dates, 7, 20)
    p1 = m.predict(X, temp, dates, 22)
    X2, t2 = X.copy(), temp.copy()
    X2[22:] = 99.0                     # change the target day and the future
    t2[22:] = 99.0
    assert np.allclose(p1, m.predict(X2, t2, dates, 22))


def test_chronological_splits():
    s = [pd.Timestamp(x) for k in ("train", "validation", "test") for x in FC.SPLITS[k]]
    assert s == sorted(s) and s[1] < s[2] and s[3] < s[4]


@pytest.mark.skipif(not VALID.exists(), reason="forecast validation not run (python -c 'from suryasetu.platform "
                                                "import forecasting as F; F.run_validation()')")
def test_validation_compares_with_baselines_and_reports_honestly():
    v = json.loads(VALID.read_text(encoding="utf-8"))
    d = v["demand"]
    for lvl in ("household", "transformer_84_meters"):
        assert {"persistence", "mean7", "median7", "suryasetu_ridge"} <= set(d["test"][lvl])
        assert d["selected_on_validation"][lvl] in d["test"][lvl]
    i = d["intervals"]
    assert 0 <= i["transformer_independent_sum_coverage"] <= i["transformer_empirical_aggregate_coverage"] <= 1
    assert "MODELLED" in v["solar"]["truth_label"]


def test_site_forecast_with_missing_history():
    H = np.full((10, 96), 0.4)
    H[3, 10:40] = np.nan
    f = FC.site_next_day(H, None, {}, pd.Timestamp("2020-06-19"))
    assert np.isfinite(f["load"]["p50"]).all() and f["expected_pv_kwh"] == 0.0
    assert (np.asarray(f["load"]["p10"]) <= np.asarray(f["load"]["p50"]) + 1e-9).all()


# ============================================================================================ optimisation
def _plan(devs, base=None, pv=None, tariff="UP-IL-RES", **kw):
    base = np.full(96, 0.3) if base is None else base
    pv = np.zeros(96) if pv is None else pv
    return SC.optimise(devs, base, pv, T, B.tariff(tariff), 200, "E", **kw)


def test_non_interruptible_run_inside_window():
    d = dev("washing_machine", cycle_minutes=60, window_from_h=8, window_to_h=12)
    kw = _plan([d])["device_kw"][0]
    on = np.where(kw > 0)[0]
    assert len(on) == 4 and on.max() - on.min() == 3 and on.min() >= 32 and on.max() < 48


def test_pump_runtime_limit_and_target():
    d = dev("water_pump", power_kw=0.75, pumping_minutes=45, window_from_h=10, window_to_h=16, max_runtime_minutes=60)
    kw = _plan([d])["device_kw"][0]
    on = np.where(kw > 0)[0]
    assert 3 <= len(on) <= 4 and on.min() >= 40 and on.max() < 64


def test_ev_energy_delivered_before_departure():
    d = dev("ev_charger", power_kw=3.3, need_kwh=8.0, plug_in_h=19, depart_h=7.5)
    kw = _plan([d])["device_kw"][0]
    assert abs(kw.sum() * 0.25 * 0.92 - 8.0) < 1e-6
    assert (kw[30:76] < 1e-9).all() and kw.max() <= 3.3 + 1e-9


def test_battery_soc_limits_and_end_state():
    d = dev("battery", capacity_kwh=5, power_kw=2.5, soc0=0.5, soc_min=0.1, soc_max=0.95, grid_charging=1)
    o = _plan([d], pv=np.r_[np.zeros(40), np.full(16, 3.0), np.zeros(40)])
    soc = np.asarray(o["states"]["battery"]["soc_kwh"])
    assert soc.min() >= 0.5 - 1e-6 and soc.max() <= 4.75 + 1e-6 and soc[-1] >= 2.5 - 1e-6


def test_thermal_comfort_band_respected_when_feasible():
    d = dev("ac", power_kw=2.0, comfort_max_c=27, comfort_min_c=23)
    o = _plan([d])
    assert o["states"]["ac"]["comfort_slack_k"] < 1e-6
    assert SC.comfort_violation_kh(d, o["device_kw"][0], T) < 1e-6


def test_contract_demand_is_hard_and_infeasibility_is_explained():
    base = np.full(96, 50.0)
    d = dev("batch_process", power_kw=75, cycle_minutes=120)
    kw = SC.optimise([d], base, np.zeros(96), T, B.tariff("UP-IL-IND"), 1e5, "E", contract_kw=130.0)["device_kw"][0]
    assert (base + kw).max() <= 130.0 + 1e-6
    with pytest.raises(SC.Infeasible) as e:
        SC.optimise([d], base, np.zeros(96), T, B.tariff("UP-IL-IND"), 1e5, "E", contract_kw=40.0)
    assert any("contract demand" in r for r in e.value.reasons)
    bad = dev("water_pump", pumping_minutes=300, window_from_h=10, window_to_h=12, max_runtime_minutes=300)
    assert any("window" in r for r in SC.diagnose([bad], np.zeros(96), np.zeros(96), None))


def test_suryasetu_strategy_no_new_peak_and_not_worse_than_habit():
    devs = [dev("refrigerator"), dev("water_pump"), dev("washing_machine"), dev("ev_charger"), dev("geyser")]
    pv = np.zeros(96)
    pv[36:68] = 2.5
    r = SC.compare(devs, np.full(96, 0.3), pv, T, B.tariff("UP-IL-RES"), 200)
    s = r["strategies"]
    assert s["E"]["bill_rs"] <= s["A"]["bill_rs"] + 1e-6
    assert s["E"]["peak_import_kw"] <= s["A"]["peak_import_kw"] + 0.25 + 1e-6      # rebound guard
    assert all(v["balanced"] for v in s.values())


# ============================================================================================ automation and safety
@pytest.fixture
def adb(tmp_path):
    db = DB(tmp_path / "t.db")
    db.insert("organisations", dict(id="o", name="d", kind="discom"))
    db.insert("customers", dict(id="c1", org_id=None, discom_id="o", segment="residential", display_name="c1",
                                consumer_category="d", tariff_id=None, created_at=time.time(), demo=0))
    db.insert("customers", dict(id="c2", org_id=None, discom_id="o", segment="residential", display_name="c2",
                                consumer_category="d", tariff_id=None, created_at=time.time(), demo=0))
    for sid, cid in (("s1", "c1"), ("s2", "c2")):
        db.insert("sites", dict(id=sid, customer_id=cid, name=sid, solar_status="none", smart_meter=1))
    db.insert("assets", dict(id="pump", site_id="s1", kind="water_pump", name="Pump", params={}, critical=0,
                             controllable=1, controller="relay"))
    db.insert("assets", dict(id="lift", site_id="s1", kind="lifts_emergency", name="Lift", params={}, critical=1,
                             controllable=0, controller="relay"))
    set_consent(db, "c1", "automation", True, "t")
    return db


def _rec(db, asset="pump", s=44, e=48, site="s1"):
    r = dict(id=new_id("rec"), site_id=site, asset_id=asset, target_date="2020-06-19", created_at=time.time(),
             status="proposed", json=dict(model="store", start_block=s, end_block=e, power_kw=0.75,
                                          conditions_met={"the tank requires filling": True}))
    db.insert("recommendations", r)
    return db.get("recommendations", r["id"])


def test_execution_requires_approval_or_permission(adb):
    out = Automation(adb).execute(_rec(adb))
    assert out["status"] == "blocked_approval"


def test_standing_permission_boundaries_and_expiry(adb):
    a = Automation(adb)
    a.create_standing("s1", "pump", "c1", (10, 16), 60, ["the tank requires filling"], days_valid=30)
    assert a.execute(_rec(adb, s=44, e=48))["status"] == "executed"
    assert a.execute(_rec(adb, s=68, e=72))["status"] == "blocked_approval"        # outside the window
    assert a.execute(_rec(adb, s=40, e=48))["status"] == "blocked_approval"        # 120 min > 60 min limit
    assert a.expire_rules(now=time.time() + 31 * 86400)
    assert a.execute(_rec(adb))["status"] == "blocked_approval"


def test_critical_equipment_never_automated(adb):
    with pytest.raises(Gate):
        Automation(adb).create_standing("s1", "lift", "c1", (0, 24), 60)
    r = _rec(adb, asset="lift")
    adb.insert("approvals", dict(id="a1", recommendation_id=r["id"], user_id="u", decision="approve", mode="one_time",
                                 at=time.time()))
    assert Automation(adb).execute(r)["status"] == "blocked_permission"


def test_retry_limit_failure_and_override(adb):
    a = Automation(adb, SimulatedDevice({"pump": "no_ack"}))
    a.create_standing("s1", "pump", "c1", (10, 16), 60, ["the tank requires filling"])
    out = a.execute(_rec(adb))
    assert out["status"] == "blocked_execute" and a.device.calls["pump"] == MAX_RETRIES + 1
    b = Automation(adb, SimulatedDevice({"pump": "no_response"}))
    assert b.execute(_rec(adb))["status"] == "failed"
    c = Automation(adb, SimulatedDevice({"pump": "late_ack"}))
    ok = c.execute(_rec(adb))
    assert ok["status"] == "executed" and ok["attempts"] == 2
    assert c.override(ok["id"], "c1")["status"] == "overridden"
    assert adb.get("control_commands", ok["id"])["status"] == "overridden"


def test_emergency_stop_and_consent_withdrawal(adb):
    a = Automation(adb)
    a.create_standing("s1", "pump", "c1", (10, 16), 60, ["the tank requires filling"])
    a.emergency_stop("c1", "s1")
    assert a.execute(_rec(adb))["status"] == "blocked_permission"
    a.clear_emergency("c1", "s1")
    assert a.execute(_rec(adb))["status"] == "executed"
    set_consent(adb, "c1", "automation", False, "c1")
    assert not has_consent(adb, "c1", "automation")
    assert adb.one("SELECT status FROM automation_rules")["status"] == "revoked"
    assert a.execute(_rec(adb))["status"] == "blocked_approval"


def test_trigger_hysteresis_cooldown_and_permission():
    x = np.zeros(96)
    x[10:14] = 90
    x[14] = 78          # inside hysteresis band (clear at 75): stays active
    x[15:20] = 90
    x[30:40] = 90       # second event after the cooldown
    t = TR.Trigger("X", "x", "grid", "s", ">", 80, 75, 2, 16, (0, 96), 2, "coordinate_flexibility", "standing")
    f = TR.run({"s": x}, [t])
    assert [e["block"] for e in f] == [11, 31]
    assert all(e["outcome"] == "permission_missing" and e["fallback_used"] for e in f)
    f2 = TR.run({"s": x}, [t], permissions=dict(standing=True))
    assert all(e["outcome"] == "action_executed" for e in f2)


# ============================================================================================ aggregation
def test_rebound_and_transformer_view():
    u = np.full(96, 50.0)
    u[76:84] = 90.0
    m = u.copy()
    m[76:84] = 70.0
    m[40:48] = 95.0           # moved load creates a new daytime peak
    r = AG.rebound(u, m)
    assert r["new_peak_created"] and r["rebound_intervals"] == 8
    tv = AG.transformer_view(dict(unmanaged=u, managed=m), 160, 0.8, 80, ambient_c=np.full(96, 35.0))
    assert tv["profiles"]["unmanaged"]["intervals_above_threshold"] == 0
    assert tv["thermal"]["managed"]["max_hotspot_c"] > 0 and "IEC 60076-7" in tv["thermal_method"]


def test_forecast_band_propagation_and_missing():
    P = np.full((10, 96), 1.0)
    q10, q90 = np.full(24, -0.2), np.full(24, 0.3)
    b = AG.forecast_band(P, q10, q90, np.full(24, -0.15), np.full(24, 0.2), missing_mask=np.r_[True, [False] * 9])
    assert abs(b["p50"][0] - 10) < 1e-9 and b["homes_without_data"] == 1
    assert abs((b["p50"][0] - b["independent"]["p10"][0]) - np.sqrt(10) * 0.2) < 1e-9
    assert b["empirical"]["p10"][0] < b["independent"]["p10"][0]          # correlation widens the band


# ============================================================================================ security
def test_passwords_sessions_and_isolation(adb):
    h, s = hash_password("correct horse")
    assert hash_password("correct horse", s)[0] == h and hash_password("wrong", s)[0] != h
    create_user(adb, "alice", "correct horse", "residential", customer_id="c1")
    with pytest.raises(AccessDenied):
        login(adb, "alice", "nope")
    u = user_for_token(adb, login(adb, "alice", "correct horse"))
    assert site_access(adb, u, "s1")["id"] == "s1"
    with pytest.raises(AccessDenied):
        site_access(adb, u, "s2")                      # another customer's site
    with pytest.raises(ValidationError):
        create_user(adb, "Bad Name!", "x" * 10, "residential", customer_id="c1")
    with pytest.raises(AccessDenied):
        user_for_token(adb, "forged-token")
    assert adb.one("SELECT COUNT(*) AS n FROM audit_log WHERE outcome = 'denied'")["n"] >= 2


@pytest.mark.skipif(not (WEATHER.exists() and SUMMARY.exists()), reason="public data or demo results not available")
def test_api_roles_isolation_and_validation(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import suryasetu.platform.app as A
    monkeypatch.setattr(A, "_db", None)
    monkeypatch.setattr(A, "DB_PATH", tmp_path / "api.db")
    c = TestClient(A.app)
    tok = lambda u: {"Authorization": "Bearer " + c.post("/api/auth/demo-login", json={"username": u}).json()["token"]}
    m, d, s = tok("meena"), tok("discom.operator"), tok("sldc.analyst")
    assert c.get("/api/sites/sit_ganga_unit1", headers=m).status_code == 403
    assert c.get("/api/sites/sit_meena", headers=d).status_code == 403
    assert c.get("/api/discom/overview", headers=m).status_code == 403
    assert c.get("/api/discom/overview", headers=s).status_code == 403
    assert c.get("/api/sldc/report", headers=s).status_code == 200
    assert c.get("/api/admin/audit", headers=d).status_code == 403
    assert c.get("/api/me").status_code == 403                                     # no token
    r = c.post("/api/sites/sit_meena/import", headers=m, json={"csv": "a,b\n1,2"})
    assert r.status_code == 422
    p = c.post("/api/sites/sit_meena/plan", headers=m).json()
    rid = p["recommendations"][0]["id"]
    g = tok("ganga.energy")
    assert c.post(f"/api/recommendations/{rid}/execute", headers=g).status_code == 403      # unauthorised command
    assert c.post(f"/api/recommendations/{rid}/decision", headers=m, json={"decision": "maybe"}).status_code == 422


# ============================================================================================ financial
def test_npv_irr_payback_known_values():
    fl = [-100.0, 60.0, 60.0]
    assert abs(EC.npv(0.1, fl) - (-100 + 60 / 1.1 + 60 / 1.21)) < 1e-9
    assert abs(EC.irr(fl) - 0.130662) < 1e-5
    assert abs(EC.payback(fl) - (1 + 40 / 60)) < 1e-9
    assert EC.irr([100, 50]) is None


def test_pm_surya_ghar_cfa():
    assert [EC.pm_surya_ghar_cfa(k) for k in (1, 2, 3, 5)] == [30_000, 60_000, 78_000, 78_000]


def test_investment_rule_and_affordability():
    a = EC.appraise(100_000, 5_000, 10, 0.10)
    assert a["npv_rs"] < 0 and not a["recommended"] and a["verdict"] == "NOT FINANCIALLY JUSTIFIED"
    b = EC.appraise(50_000, 15_000, 10, 0.10, budget=20_000)
    assert b["npv_rs"] > 0 and b["affordable"] is False and b["verdict"] == "NOT AFFORDABLE"
    s = EC.sensitivity(dict(capex=50_000, annual_saving=15_000, life_years=10), dict(capex=(35_000, 65_000)))
    assert s[0]["npv_low"] > s[0]["npv_high"]


def test_discom_case_keeps_value_lines_separate():
    d = dict(procurement_change_rs=-50.0, verified_kwh=20.0, bill_change_rs=-15.0)
    base = EC.discom_case(d, 60, "base")
    assert isinstance(base["capacity"], str) and "NOT_COMPUTED" in base["capacity"]
    assert abs(base["energy_value_rs_y"] - 50.0 * base["assumptions"]["qualifying_days"]) < 1e-9
    dfr = EC.discom_case(d, 60, "base", deferral=dict(augmentation_cost_rs=500_000, years_deferred=2))
    assert dfr["energy_value_rs_y"] == base["energy_value_rs_y"]                   # capacity never inflates energy
    assert dfr["npv_rs"] > base["npv_rs"]


# ============================================================================================ demonstration outputs
@pytest.mark.skipif(not SUMMARY.exists(), reason="demonstration not run (python -m suryasetu.platform.demo)")
def test_demo_summary_integrity():
    s = json.loads(SUMMARY.read_text(encoding="utf-8"))
    sc = s["scenario"]
    assert sc["households"] == 150 and sc["real_meters"] == 84 and sc["meters_reused"] == 150 - 84
    assert s["integrity"]["energy_identity_kwh"] < 1e-6 and s["integrity"]["behaviour_is_script"]
    st = s["strategies"]
    assert {"A", "B", "C", "D", "E_ideal", "E_actual", "E_intraday_update"} <= set(st)
    assert st["E_ideal"]["peak_kw"] <= st["A"]["peak_kw"] + 1e-6
    assert st["E_ideal"]["intervals_above_threshold"] <= st["A"]["intervals_above_threshold"]
    assert st["E_ideal"]["unmet_service"]["ev_kwh"] <= 1e-6
    f = s["flexibility"]
    assert f["devices_theoretical"] >= f["devices_controllable"] >= f["devices_approved"] >= f["devices_executed"]
    assert {t["trigger"] for t in s["triggers"]} >= {"GRD-1", "GRD-4", "SOL-3", "BEH-2", "BEH-5"}
    assert "INFORMATIONAL" in s["sldc"]["status"]
    assert str(s["discom"]["cases"]["base"]["capacity"]).startswith("NOT_COMPUTED")      # no deferral plan, no value
    p = s["series"]["price_hourly_rs_kwh"]
    assert all(len(set(p[h * 4:(h + 1) * 4])) == 1 for h in range(24))              # only hourly prices published
    assert s["mv"]["unverifiable_homes"] == [7]


def test_cooler_not_blamed_for_winter_cold():
    d = dev("ac", power_kw=1.5, comfort_max_c=27, comfort_min_c=23)
    cold = np.full(96, 12.0)
    assert SC.comfort_violation_kh(d, np.zeros(96), cold) == 0.0
    o = SC.optimise([d], np.full(96, 0.3), np.zeros(96), cold, B.tariff("UP-IL-RES"), 200, "E")
    assert o["device_kw"][0].sum() < 1e-6                       # never runs a cooler in winter


def test_recommendation_windows_join_midnight():
    from suryasetu.platform.recommend import _fmt_runs, _runs
    m = np.zeros(96, bool)
    m[:20] = True
    m[92:] = True
    assert _fmt_runs(_runs(m)) == "23:00-05:00"
    m2 = np.zeros(96, bool)
    m2[40:44] = m2[45:48] = True                                 # 15-min gap shown as one period
    assert _fmt_runs(_runs(m2)) == "10:00-12:00"


def test_infeasibility_names_the_conflicting_devices():
    a = dev("batch_process", power_kw=60, cycle_minutes=15, window_from_h=10, window_to_h=10.25)
    b = dev("batch_process", power_kw=60, cycle_minutes=15, window_from_h=10, window_to_h=10.25)
    a["name"], b["name"] = "Mixer", "Grinder"
    for d in (a, b):                                    # each alone fits under 100 kVA
        SC.optimise([d], np.zeros(96), np.zeros(96), T, B.tariff("UP-IL-IND"), 1e5, "E", contract_kw=100.0)
    with pytest.raises(SC.Infeasible) as e:
        SC.optimise([a, b], np.zeros(96), np.zeros(96), T, B.tariff("UP-IL-IND"), 1e5, "E", contract_kw=100.0)
    assert any("Mixer" in r for r in e.value.reasons) and any("Grinder" in r for r in e.value.reasons)


def _ctx():
    from suryasetu.platform import solar as SO
    g = np.clip(np.sin((np.arange(96) / 4 - 6) / 12 * np.pi), 0, None) * 900.0
    pv = SO.pv_ac_kw(g, T, 170, 3.0, 27.49, 77.67, 20, 180)
    return dict(devices=[dev("refrigerator"), dev("water_pump"), dev("washing_machine"), dev("ev_charger")],
                base=np.full(96, 0.3), pv=pv, temp=T, tariff=B.tariff("UP-IL-RES"), monthly_kwh=200, connected_kw=3.0,
                contract_kw=None, segment="residential", site=dict(solar_status="existing", json=dict(pv=dict(
                    kwp=3.0, tilt=20, azimuth=180, lat=27.49, lon=77.67))),
                rep_days=[(pd.Timestamp("2020-06-15"), g, T, 30)])


def test_outage_scenario_is_like_for_like():
    from suryasetu.platform import scenarios as SN
    r = SN.run_one("GRD-O", _ctx())
    assert r["status"] == "ok" and "loses" in r["conclusion"]
    assert "no islanding" in r["conclusion"]


def test_hardware_value_is_measured_on_the_same_plan():
    from suryasetu.platform import scenarios as SN
    for sid in ("ECO-B", "ECO-S"):
        r = SN.run_one(sid, _ctx())
        assert r["status"] == "ok"
        assert r["financial_impact"]["annual_saving_rs"] >= -1e-6       # hardware never makes the same plan dearer
        assert r["outputs"]["low"]["npv_rs"] > r["outputs"]["high"]["npv_rs"]
    assert SN.run_one("ECO-B", dict(_ctx(), rep_days=None))["status"] == "NOT_COMPUTED"
