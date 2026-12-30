"""WP6: the Business real-proof screens and their API.

Bill check (official order, line by line), tomorrow's plan (forecast bands, demand guard, reasons, P10/P50/P90 ₹),
approvals (approve / modify / reject / standing permission through the one approval service), savings (the
committed 12-month backtest), real vs simulated (a label on every input) and devices. Every response carries
run_id and provenance; Home, DISCOM and SLDC stay in the UI ("Operations & SLDC" toggle)."""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("SURYASETU_PRODUCT_ROOT", tempfile.mkdtemp(prefix="ss_product_"))
os.environ.setdefault("SURYASETU_BUSINESS_DB", str(Path(tempfile.mkdtemp(prefix="ss_biz_")) / "business.db"))

from suryasetu.s300 import provider as PR  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web" / "v3"
BANNER = "SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION"
LABELS = {"REAL_PUBLIC", "SYNTHETIC", "SIMULATED_EXECUTION", "ASSUMED"}
try:
    PR.get()
    _SKIP = None
except PR.DataUnavailable as e:  # pragma: no cover
    _SKIP = str(e)
needs_package = pytest.mark.skipif(_SKIP is not None, reason=f"Surya300 package not available: {_SKIP}")
ACC = {"X-SuryaSetu-Account": "ACC-BIZ-DEMO"}


@pytest.fixture(scope="module")
def C():
    from fastapi.testclient import TestClient
    from suryasetu.v3.server import app
    return TestClient(app)


def _login(C, user):
    r = C.post("/api/product/business/login", json={"username": user})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _envelope(j):
    assert "run_id" in j and "provenance" in j, sorted(j)


# ------------------------------------------------------------------------------------------------ bill check
def test_reference_bill_matches_the_hand_computation():
    from suryasetu.s300 import business_ops as BO
    r = BO.reference_bill()
    assert r["matches_hand_computation"] and r["total_inr"] == pytest.approx(r["expected_total_inr"], abs=0.005)
    assert {ln["provenance"] for ln in r["lines"]} <= {"REAL_PUBLIC", "NOT_IN_ORDER", "ASSUMED"}
    assert all(ln["ref"] for ln in r["lines"] if ln["provenance"] == "REAL_PUBLIC")


@needs_package
def test_bill_check_route_recomputes_the_mall_month(C):
    r = C.get("/api/product/business/bill-check", params=dict(site_id="SITE-281", month="2025-07"), headers=ACC)
    assert r.status_code == 200, r.text
    j = r.json(); _envelope(j)
    t = j["tariff"]
    assert t["order_no"] and t["url"].startswith("http") and t["page_ref"] and len(t["sha256"]) == 64
    m = j["mall"]
    if m["available"]:                                    # needs the committed backtest
        assert m["month"] == "2025-07"
        tot = sum(ln["saving_inr"] for ln in m["lines"])
        assert tot == pytest.approx(m["saving_inr"], abs=0.05)
        assert m["baseline"]["total_inr"] - m["managed"]["total_inr"] == pytest.approx(m["saving_inr"], abs=0.05)


# ------------------------------------------------------------------------------------------------ tomorrow
@needs_package
def test_tomorrow_has_bands_guard_reasons_and_a_rupee_range(C):
    r = C.get("/api/product/business/tomorrow", params=dict(site_id="SITE-281", date="2026-03-20"), headers=ACC)
    assert r.status_code == 200, r.text
    j = r.json(); _envelope(j)
    assert j["run_id"].startswith("PLAN-")
    f = j["forecast"]
    assert all(len(f[k]) == 96 for k in ("load_q10", "load_q50", "load_q90", "pv_q50"))
    assert all(a <= b <= c for a, b, c in zip(f["load_q10"], f["load_q50"], f["load_q90"]))
    e = j["expected_saving_inr"]
    assert e["p10"] <= e["p50"] <= e["p90"]
    g = j["demand_guard"]
    assert g["guard_level"] >= g["billing_demand_floor"] - 1e-6 or g["p90_window_md"] <= g["guard_level"] + 1e-6
    assert j["actions"] and all(a["reason"] and a["action"] in ("increase", "reduce") for a in j["actions"])
    shifted = [a for a in j["actions"] if "saved" in a["reason"].lower() and "not" not in a["reason"].lower()]
    assert not shifted                                   # shifted energy is never called saved


# ------------------------------------------------------------------------------------------------ approvals
@needs_package
def test_approve_modify_reject_and_standing_permission(C):
    h = _login(C, "mall281")
    p = dict(site_id="SITE-281", date="2026-03-20")
    a = C.get("/api/product/business/approvals", params=p, headers=h).json(); _envelope(a)
    recs = [r for r in a["recommendations"] if r["status"] == "proposed"]
    assert len(recs) >= 3 and a["can_decide"]
    r0, r1, r2 = recs[:3]
    ok = C.post(f"/api/product/business/approvals/{r0['id']}/decision", params=p, json={"decision": "approve"}, headers=h)
    assert ok.status_code == 200 and ok.json()["status"] == "approved"
    no = C.post(f"/api/product/business/approvals/{r1['id']}/decision", params=p, json={"decision": "reject"}, headers=h)
    assert no.status_code == 200 and no.json()["status"] == "rejected"
    mid = (r2["start_block"] + r2["end_block"]) / 8
    mo = C.post(f"/api/product/business/approvals/{r2['id']}/modify", params=p,
                json={"start_h": r2["start_block"] / 4, "end_h": mid}, headers=h)
    assert mo.status_code == 200, mo.text
    new = mo.json()
    assert new["status"] == "approved" and new["replaces"] == r2["id"] and "kept" in new["note"]
    after = {r["id"]: r for r in C.get("/api/product/business/approvals", params=p, headers=h).json()["recommendations"]}
    assert after[new["id"]]["status"] == "approved" and after[r2["id"]]["status"] == "expired"
    assert after[new["id"]]["est_saving_inr"] <= r2["est_saving_inr"] + 1e-6
    sp = C.post("/api/product/business/permissions", params=p, headers=h,
                json={"asset_id": r1["asset_id"], "start_h": 0, "end_h": 24, "max_runtime_min": 1440, "days_valid": 7})
    assert sp.status_code == 200, sp.text
    rule = sp.json()["rule"]
    rv = C.delete(f"/api/product/business/permissions/{rule['id']}", params=p, headers=h)
    assert rv.status_code == 200 and rv.json()["status"] == "revoked"
    d = C.post("/api/product/business/dispatch", params=p, headers=h)
    assert d.status_code == 200, d.text
    dj = d.json(); _envelope(dj)
    assert dj["commands"] and all(c["steps"] for c in dj["commands"])
    assert dj["provenance"]["execution"].startswith("SIMULATED_EXECUTION")
    au = C.get("/api/product/business/audit", params=p, headers=h).json()
    acts = {e["action"] for e in au["entries"]}
    assert {"recommendation_approve", "recommendation_reject", "recommendation_modified"} & acts, acts


def test_one_approval_service():
    src = (ROOT / "suryasetu/s300/business_actions.py").read_text(encoding="utf-8")
    assert "platform import automation" in src and "Automation" in src
    assert "def execute" not in src                                 # execution stays in platform/automation.py


# ------------------------------------------------------------------------------------------------ savings
@needs_package
def test_savings_is_the_committed_backtest(C):
    r = C.get("/api/product/business/savings", params=dict(site_id="SITE-281"), headers=ACC)
    assert r.status_code == 200
    j = r.json(); _envelope(j)
    if not j["available"]:
        pytest.skip(j["note"])
    assert j["run_id"].startswith("BT-") and len(j["monthly"]) == 12
    v = j["headline"]["verified_saving_inr"]
    assert v["p10"] <= v["p50"] <= v["p90"]
    assert j["placebo"]["passed"]
    assert j["energy"]["shifted_kwh"] > 0
    assert j["co2"]["grid_tco2"]["base"] == pytest.approx(j["energy"]["net_import_avoided_kwh"] / 1000 * 0.710, rel=1e-3)
    for url in j["charts"]:
        g = C.get(url)
        assert g.status_code == 200 and g.headers["content-type"] == "image/png"
    assert C.get(f"/api/product/business/backtest/{j['run_id']}/charts/..%2F..%2Fsecret").status_code in (400, 403, 404)
    bare = j["charts"][0].split("?", 1)[0]
    assert C.get(bare).status_code == 403                               # unsigned chart links are refused


# ------------------------------------------------------------------------------------------------ provenance
@needs_package
def test_every_input_has_a_label(C):
    j = C.get("/api/product/business/provenance", params=dict(site_id="SITE-281"), headers=ACC).json()
    _envelope(j)
    assert j["inputs"] and all(r["label"] in LABELS for r in j["inputs"])
    assert {r["label"] for r in j["inputs"]} >= {"REAL_PUBLIC", "SYNTHETIC", "ASSUMED"}
    assert any(r["label"] == "REAL_PUBLIC" and "Tariff" in r["item"] for r in j["inputs"])
    assert j["assumptions"] and all(re.match(r"^A-", r["id"]) for r in j["assumptions"])


@needs_package
def test_devices_route(C):
    j = C.get("/api/product/business/devices", params=dict(site_id="SITE-281"), headers=ACC).json()
    _envelope(j)
    assert "devices" in j and "log" in j and "commands" in j


@needs_package
def test_business_routes_refuse_a_site_outside_the_account(C):
    for path in ("bill-check", "tomorrow", "approvals", "savings", "provenance", "devices"):
        assert C.get(f"/api/product/business/{path}", params=dict(site_id="SITE-001"), headers=ACC).status_code == 404
        assert C.get(f"/api/product/business/{path}", params=dict(site_id="SITE-282"), headers=ACC).status_code == 403, path
    assert C.get("/api/product/business/plan", params=dict(site_id="SITE-282"), headers=ACC).status_code == 200


# ------------------------------------------------------------------------------------------------ UI
def test_ui_has_the_screens_banner_and_future_modules():
    idx = (WEB / "index.html").read_text(encoding="utf-8")
    assert idx.index("/app/product.js") < idx.index("/app/business.js") < idx.index("SS.boot()")
    js = (WEB / "business.js").read_text(encoding="utf-8")
    for tab in ("billcheck", "tomorrow", "approvals", "backtest", "provenance", "devices"):
        assert f'P.reg("biz", "{tab}"' in js
    assert BANNER in js and BANNER in (WEB / "product.js").read_text(encoding="utf-8")
    assert "Operations &amp; SLDC" in js and 'const FUT = ["ops", "sldc"];' in js   # control-room views behind one toggle
    assert 'const TOOLS = ["customer", "sim", "plan", "batch", "re"];' in js and "Analysis tools" in js
    assert 'SS.go("home", "meena")' in js                            # SuryaSetu Home is a main product, opening on Meena's home
    for label in LABELS:
        assert label in js
    prod = (WEB / "product.js").read_text(encoding="utf-8")
    assert 'reg("home"' in prod                                      # Home kept, not deleted
    portal = (WEB / "portal.js").read_text(encoding="utf-8")
    assert 'sldc:[["system"' in portal and 'ops:[["overview"' in portal
    assert "fetch(" not in js                                        # all calls go through the product api helper
