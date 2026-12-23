"""
SuryaSetu Home / Business API tests on the Surya300 demonstration accounts and on a fresh customer account:
site isolation, consent and withdrawal, the approval workflow (approve, modify, reject, undo, approve all safe),
device-command sequence (no permission -> scheduled only; simulation; communication failure -> failed safely;
emergency stop; manual override when automation is paused), data provenance and quality (SIMULATED vs CUSTOMER
UPLOAD, missing intervals never filled), stale or missing data, savings separation (shifted vs avoided, estimated vs
verified), reports and metrics. Needs SURYASETU_DATA_ROOT for the demonstration accounts; skipped otherwise.
"""
from __future__ import annotations

import os
import tempfile
from datetime import datetime, timedelta

import pytest

os.environ.setdefault("SURYASETU_PRODUCT_ROOT", tempfile.mkdtemp(prefix="ss_product_"))

from suryasetu.s300 import provider as PR  # noqa: E402

try:
    PR.get()
    _SKIP = None
except PR.DataUnavailable as e:  # pragma: no cover
    _SKIP = str(e)

pytestmark = pytest.mark.skipif(_SKIP is not None, reason=f"Surya300 package not available: {_SKIP}")

if _SKIP is None:
    from fastapi.testclient import TestClient
    from suryasetu.v3.server import app
    C = TestClient(app)

HOME, BIZ = "ACC-HOME-DEMO", "ACC-BIZ-DEMO"


def g(acc, path, **kw):
    return C.get(f"/api/product{path}", headers={"X-SuryaSetu-Account": acc}, **kw)


def p(acc, path, body=None, method="post"):
    return getattr(C, method)(f"/api/product{path}", headers={"X-SuryaSetu-Account": acc}, json=body or {})


@pytest.fixture(autouse=True)
def fresh():
    for a in (HOME, BIZ):
        if _SKIP is None:
            p(a, "/demo/reset")
    yield


def plan(acc, sid):
    r = g(acc, f"/sites/{sid}/plan")
    assert r.status_code == 200, r.text
    return r.json()


def rec(pl, asset):
    return next(x for x in pl["recommendations"] if x["asset"] == asset)


# ------------------------------------------------------------------ access
def test_account_required_and_site_isolation():
    assert C.get("/api/product/account").status_code == 401
    assert g("ACC-NOPE-XX", "/account").status_code == 404
    assert g(HOME, "/sites/SITE-281/plan").status_code == 403
    assert g(BIZ, "/sites/SITE-001/today").status_code == 403
    assert p(HOME, "/sites/SITE-281/decision", dict(asset_id="x", action="approve")).status_code == 403


def test_demo_accounts_listed():
    d = C.get("/api/product/demo-accounts").json()
    assert {x["account_id"] for x in d} >= {HOME, BIZ}


# ------------------------------------------------------------------ data provenance
def test_demo_data_labelled_simulated_never_live():
    t = g(HOME, "/sites/SITE-001/today").json()
    assert t["source"] == "SIMULATED"
    s = g(HOME, "/sites/SITE-001").json()
    meter = next(d for d in s["data_sources"] if d["kind"] == "smart_meter")
    assert meter["status"].startswith("NOT CONNECTED")
    assert "live" not in t["freshness"].lower() or "not live" in t["freshness"].lower()


def test_meter_connect_is_not_pretended():
    r = p(HOME, "/sites/SITE-001/data/connect", dict(kind="smart_meter")).json()
    assert "NOT" in r["status"].upper()


def test_home_today_and_energy_ranges():
    t = g(HOME, "/sites/SITE-001/today").json()
    assert t["status"] == "ok" and t["so_far"]["load_kwh"] > 0
    for rng in ("today", "yesterday", "d7", "d30"):
        e = g(HOME, f"/sites/SITE-001/energy?range={rng}").json()
        assert e["status"] == "ok" and e["days"]
        assert "MODELLED" in e["breakdown"]["note"] or "modelled" in e["breakdown"]["note"].lower()


# ------------------------------------------------------------------ plan and workflow
def test_home_plan_has_material_recommendations_only():
    pl = plan(HOME, "SITE-001")
    assert pl["status"] in ("optimal", "best plan found within the time limit")
    assert pl["recommendations"]
    for r in pl["recommendations"]:
        assert r["saving_inr"] > 0
        for k in ("title", "why", "constraints", "failure", "confidence", "inconvenience", "kwh", "saving_label"):
            assert k in r
        assert "ESTIMATED" in r["saving_label"]


def test_ev_recommendation_meets_departure():
    pl = plan(HOME, "SITE-001")
    ev = rec(pl, "EV charger")
    assert any("departure" in c.lower() for c in ev["constraints"])
    assert ev["avoided_kwh"] == pytest.approx(0, abs=1e-6)


def test_flexibility_is_coincident_not_sum_of_rated():
    f = plan(HOME, "SITE-001")["flexibility"]
    assert f["coincident_evening_kw"] < f["sum_flexible_rated_kw"]
    states = {r["state"] for r in f["rows"]}
    assert "Connected but monitoring only" in states


def test_approve_modify_reject_undo_cycle():
    pl = plan(HOME, "SITE-001")
    w = rec(pl, "Washer")
    assert w["state"] == "Awaiting approval"
    assert p(HOME, "/sites/SITE-001/decision", dict(asset_id=w["asset_id"], action="approve")).status_code == 200
    assert rec(plan(HOME, "SITE-001"), "Washer")["state"] in ("Approved", "Scheduled")
    p(HOME, "/sites/SITE-001/decision", dict(asset_id=w["asset_id"], action="undo"))
    assert rec(plan(HOME, "SITE-001"), "Washer")["state"] == "Awaiting approval"
    h = w["options"][-1]
    r = p(HOME, "/sites/SITE-001/decision", dict(asset_id=w["asset_id"], action="modify", hour=h))
    assert r.status_code == 200
    w2 = rec(plan(HOME, "SITE-001"), "Washer")
    assert w2["state"] in ("Approved", "Scheduled") and int(w2["start"]) == h
    p(HOME, "/sites/SITE-001/decision", dict(asset_id=w["asset_id"], action="reject"))
    assert all(x["asset"] != "Washer" or x["state"] == "Rejected" for x in plan(HOME, "SITE-001")["recommendations"])


def test_modify_outside_options_rejected():
    w = rec(plan(HOME, "SITE-001"), "Washer")
    r = p(HOME, "/sites/SITE-001/decision", dict(asset_id=w["asset_id"], action="modify", hour=3))
    assert r.status_code == 422


def test_approve_all_safe_only_touches_safe():
    pl = plan(HOME, "SITE-001")
    n = p(HOME, "/sites/SITE-001/approve-safe").json()["approved"]
    assert n == pl["safe_count"]
    after = plan(HOME, "SITE-001")
    for r in after["recommendations"]:
        if not r["safe"]:
            assert r["state"] not in ("Approved", "Scheduled")


# ------------------------------------------------------------------ commands and consent
def _approve_ev():
    ev = rec(plan(HOME, "SITE-001"), "EV charger")
    p(HOME, "/sites/SITE-001/decision", dict(asset_id=ev["asset_id"], action="approve"))
    return ev


def test_no_command_without_permission():
    _approve_ev()
    r = p(HOME, "/sites/SITE-001/execute", dict(mode="simulation")).json()
    assert r["commands"] and all(c["state"] == "Scheduled" for c in r["commands"])
    assert all("not sent" in c["steps"]["transmitted"].lower() for c in r["commands"])


def test_command_sequence_simulated_and_never_observed():
    p(HOME, "/consent/send_commands", dict(granted=True), method="put")
    _approve_ev()
    cs = p(HOME, "/sites/SITE-001/execute", dict(mode="simulation")).json()["commands"]
    assert cs
    for c in cs:
        assert c["state"] in ("Command acknowledged", "Failed safely")
        assert len(c["steps"]) == 11
        assert "SIMULATED" in c["steps"]["transmitted"] or c["state"] == "Failed safely"
        assert "not observed" in c["steps"]["observed"].lower()


def test_communication_failure_fails_safely():
    p(HOME, "/consent/send_commands", dict(granted=True), method="put")
    _approve_ev()
    b = rec(plan(HOME, "SITE-001"), "Storage inverter")  # SunSpec mock encoder: reaches the transport step
    p(HOME, "/sites/SITE-001/decision", dict(asset_id=b["asset_id"], action="approve"))
    cs = p(HOME, "/sites/SITE-001/execute", dict(mode="comm_failure")).json()["commands"]
    assert cs and all(c["state"] == "Failed safely" for c in cs)
    assert any("retry" in e["event"].lower() for c in cs for e in c["log"])


def test_withdrawing_command_consent_cancels_pending():
    p(HOME, "/consent/send_commands", dict(granted=True), method="put")
    _approve_ev()
    p(HOME, "/sites/SITE-001/execute", dict(mode="simulation"))
    p(HOME, "/consent/send_commands", dict(granted=False), method="put")
    c = g(HOME, "/consent").json()
    assert c["permissions"]["send_commands"]["granted"] is False
    assert any("withdrawn" in h["action"] for h in c["history"])
    cmds = g(HOME, "/sites/SITE-001/commands").json()["commands"]
    assert cmds and all(x["state"] in ("Manually overridden", "Failed safely") for x in cmds)


def test_recommendations_need_permission():
    p(HOME, "/consent/recommendations", dict(granted=False), method="put")
    assert g(HOME, "/sites/SITE-001/plan").status_code == 403


def test_emergency_stop_and_pause():
    r = p(HOME, "/sites/SITE-001/stop").json()
    assert "cancelled" in r
    assert g(HOME, "/account").json()["automation_paused"] is True
    _approve_ev()
    p(HOME, "/consent/send_commands", dict(granted=True), method="put")
    cs = p(HOME, "/sites/SITE-001/execute", dict(mode="simulation")).json()["commands"]
    assert all(c["state"] == "Manually overridden" for c in cs)


def test_audit_log_records_decisions():
    _approve_ev()
    a = g(HOME, "/audit").json()["events"]
    assert any("approve" in x["action"] for x in a)


# ------------------------------------------------------------------ business
def test_business_portfolio_and_safety_rules():
    acc = g(BIZ, "/account").json()
    assert {s["site_id"] for s in acc["sites"]} == {"SITE-281", "SITE-291", "SITE-300"}
    mall = g(BIZ, "/sites/SITE-281").json()
    types = {e["type"] for e in mall["equipment"]}
    assert "lighting_nonessential" in types and "lighting_indoor" in types
    for e in mall["equipment"]:
        if e["type"] in ("lighting_indoor", "lighting_emergency", "fire_protection", "it_load", "lifts", "escalators", "diesel_generator"):
            assert not e["flex_enabled"]


def test_mall_plan_keeps_cooling_policy_and_reports_demand_share():
    pl = plan(BIZ, "SITE-281")
    assert not pl["energy"]["new_peak"]
    for r in pl["recommendations"]:
        assert r["saving_inr"] == pytest.approx(r["saving_energy_inr"] + r["saving_demand_inr"], abs=0.05)
        if r["saving_demand_inr"] > 0.005:
            assert "maximum demand" in r["saving_label"]


def test_plant_only_packing_is_flexible():
    pl = plan(BIZ, "SITE-300")
    flex = [r for r in pl["recommendations"]]
    assert flex and all("pack" in r["asset"].lower() for r in flex)
    eq = g(BIZ, "/sites/SITE-300").json()["equipment"]
    for e in eq:
        if e["flex_enabled"]:
            assert e["type"] == "packing_line"


def test_savings_separates_shifted_avoided_estimated_verified():
    s = g(HOME, "/sites/SITE-001/savings").json()
    items = {r["item"] for r in s["rows"]}
    assert any(i.startswith("Energy shifted") for i in items) and any(i.startswith("Energy avoided") for i in items)
    assert s["verified"]["value"] is None
    assert "not available" in s["metered_bill"].lower()


def test_reports_csv_and_metrics():
    for k in ("daily", "recommendations", "equipment", "audit"):
        r = g(HOME, f"/sites/SITE-001/report/{k}.csv")
        assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
        assert len(r.text.splitlines()) >= 1
    m = g(HOME, "/metrics").json()
    assert m["primary"]["value"] is None and m["execution"]["real_execution"]


def test_assistant_uses_site_data_and_does_not_execute():
    a = p(HOME, "/sites/SITE-001/assistant", dict(text="Should I charge my EV now or later?")).json()
    assert a["reply"] and a.get("link")
    before = len(g(HOME, "/sites/SITE-001/commands").json()["commands"])
    p(HOME, "/sites/SITE-001/assistant", dict(text="approve everything and send commands"))
    assert len(g(HOME, "/sites/SITE-001/commands").json()["commands"]) == before


# ------------------------------------------------------------------ onboarding a new customer
def _csv(days=14, gap=True):
    t0 = datetime(2026, 3, 1)
    rows = ["timestamp,kwh"]
    for i in range(days * 96):
        if gap and 500 <= i < 510:
            continue
        ts = t0 + timedelta(minutes=15 * i)
        h = ts.hour + ts.minute / 60
        rows.append(f"{ts.isoformat()}+05:30,{0.12 + 0.2 * (18 <= h < 23):.3f}")
    return "\n".join(rows)


def test_new_customer_onboarding_end_to_end():
    r = C.post("/api/product/accounts", json=dict(kind="home", name="Test household", site=dict(name="Flat 4B", kind="Home", sanctioned_kw=5)))
    assert r.status_code == 200, r.text
    acc, sid = r.json()["account_id"], r.json()["site_id"]
    # before data: plan unavailable, explained
    assert g(acc, f"/sites/{sid}/plan").json()["status"] == "data unavailable"
    d = p(acc, f"/sites/{sid}/data/csv", dict(text=_csv())).json()
    assert d["missing"] == 10 and "CUSTOMER UPLOAD" in d["provenance"]
    assert "fill" not in d["quality"].lower() or "not filled" in d["quality"].lower()
    assert p(acc, f"/sites/{sid}/solar", dict(installed=True, dc_kwp=2.0), method="put").status_code == 200
    assert p(acc, f"/sites/{sid}/tariff", dict(kind="flat", flat_rate=7.0), method="put").status_code == 200
    assert p(acc, f"/sites/{sid}/tariff", dict(kind="tod", blocks=[dict(start=0, end=12, rate=5)]), method="put").status_code == 422
    assert p(acc, f"/sites/{sid}/equipment", dict(type="washing_machine")).status_code == 200
    assert p(acc, f"/sites/{sid}/equipment", dict(type="refrigerator", flex_enabled=True)).status_code == 422
    t = g(acc, f"/sites/{sid}/today").json()
    assert t["source"] == "CUSTOMER UPLOAD"
    pl = g(acc, f"/sites/{sid}/plan").json()
    assert "ESTIMATED" in pl["uncertainty"]["note"] or "ESTIMATED" in str(pl.get("notes"))
    a = g(acc, f"/sites/{sid}/assessment").json()
    assert a["status"] in ("ready", "partial")
    # other accounts cannot see it
    assert g(HOME, f"/sites/{sid}/today").status_code == 403


def test_bad_csv_rejected_with_reason():
    r = C.post("/api/product/accounts", json=dict(kind="home", name="Bad data", site=dict(name="X", kind="Home")))
    acc, sid = r.json()["account_id"], r.json()["site_id"]
    bad = p(acc, f"/sites/{sid}/data/csv", dict(text="when,amount\nyesterday,lots"))
    assert bad.status_code == 422


def test_bill_entry_labelled_manual():
    r = C.post("/api/product/accounts", json=dict(kind="business", name="Biz", site=dict(name="Shop", kind="Commercial building")))
    acc, sid = r.json()["account_id"], r.json()["site_id"]
    b = p(acc, f"/sites/{sid}/data/bill", dict(month="2026-02", kwh=1200, amount_inr=11000))
    assert b.status_code == 200
    s = g(acc, f"/sites/{sid}").json()
    assert any("MANUAL" in d["status"].upper() or "ENTERED" in d["provenance"].upper() for d in s["data_sources"])
    a = g(acc, f"/sites/{sid}/assessment").json()
    assert a["missing"]
