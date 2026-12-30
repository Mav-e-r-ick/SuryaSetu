"""WP11: the real-proof home (SITE-035, LT I (B) Residential) and plant (SITE-300, HT I Industry) on the Business
screens: their own tariff and reference bill, tomorrow's plan of the package's eligible job, approvals (the EV charger
over OCPP, the packing line as an operator instruction), the committed 12-month backtests, and the roles: a household
opens only for its own householder, the admin reads the plant but never the home."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("SURYASETU_PRODUCT_ROOT", tempfile.mkdtemp(prefix="ss_product_"))
os.environ.setdefault("SURYASETU_BUSINESS_DB", str(Path(tempfile.mkdtemp(prefix="ss_biz_")) / "business.db"))

from suryasetu.s300 import provider as PR  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
API = "/api/product/business"
HOME, PLANT = "SITE-035", "SITE-300"
DAY = "2026-03-20"
try:
    PR.get()
    _SKIP = None
except PR.DataUnavailable as e:  # pragma: no cover
    _SKIP = str(e)
pytestmark = pytest.mark.skipif(_SKIP is not None, reason=f"Surya300 package not available: {_SKIP}")


@pytest.fixture(scope="module")
def C():
    from fastapi.testclient import TestClient
    from suryasetu.v3.server import app
    return TestClient(app)


def tok(C, user):
    r = C.post(f"{API}/login", json={"username": user})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def p(site, **kw):
    return dict(site_id=site, date=DAY, **kw)


# ------------------------------------------------------------------------------------------------ tariff and bill check
@pytest.mark.parametrize("site,tariff,total", [
    (HOME, "MH_TPC-D_LT-I-B-Residential_FY2025-26", 5938.90),
    (PLANT, "MH_TPC-D_HT-I-Industry_FY2025-26", 54041199.40),
])
def test_bill_check_uses_the_sites_own_tariff_and_reference_bill(C, site, tariff, total):
    user = "home035" if site == HOME else "plant300"
    b = C.get(f"{API}/bill-check", params=dict(site_id=site), headers=tok(C, user)).json()
    assert b["tariff"]["id"] == tariff and b["tariff"]["order_no"]
    r = b["reference"]
    assert r["matches_hand_computation"] and r["total_inr"] == pytest.approx(total, abs=0.005)
    assert r["test"].startswith("tests/test_tariff_home_industry.py::")
    m = b["mall"]
    assert m["available"], m.get("note")
    assert m["months"] and m["baseline"]["total_inr"] > 0
    if site == HOME:                                    # no demand charge, no contract, no kVAh
        assert m["contract_demand"] is None and not any(ln["code"] == "demand" and ln["amount_inr"] for ln in m["lines"])
        assert any(ln["code"] == "fixed" and ln["amount_inr"] > 0 for ln in m["lines"])
    else:
        assert m["baseline"]["demand_unit"] == "kVA" and m["baseline"]["kvah"] > 0
        assert any(ln["code"] == "bulk_rebate" for ln in m["lines"])


# ------------------------------------------------------------------------------------------------ tomorrow's plan
def test_home_plan_moves_only_the_ev_charge_into_the_solar_hours_rebate(C):
    t = C.get(f"{API}/tomorrow", params=p(HOME), headers=tok(C, "home035")).json()
    assert t["kind"] == "Home" and t["status"]["status"] == "FEASIBLE"
    assert {a["asset_id"] for a in t["schedule"]["assets"]} == {"SITE-035-EQ07"}
    up = [a for a in t["actions"] if a["action"] == "increase"]
    down = [a for a in t["actions"] if a["action"] == "reduce"]
    assert up and down
    assert all("09:00" <= a["start"] and a["end"] <= "17:00" for a in up)            # the ToD rebate window
    assert all(a["start"] >= "17:00" for a in down)
    assert max(a["price_inr_kwh"] for a in up) < min(a["price_inr_kwh"] for a in down)
    assert t["demand_guard"]["guard_kw"] is None and "no demand charge" in t["demand_guard"]["note"]
    assert t["expected_saving_inr"]["p50"] > 0
    assert "locked" in t["site_note"]


def test_plant_plan_moves_the_packing_block_inside_its_window(C):
    t = C.get(f"{API}/tomorrow", params=p(PLANT), headers=tok(C, "plant300")).json()
    assert t["kind"] == "Fertiliser" and t["status"]["status"] == "FEASIBLE"
    assert {a["asset_id"] for a in t["schedule"]["assets"]} == {"SITE-300-EQ23"}
    up = [a for a in t["actions"] if a["action"] == "increase"]
    assert len(up) == 1 and "10:00" <= up[0]["start"] and up[0]["end"] <= "16:00"
    assert up[0]["energy_kwh"] == pytest.approx(800, rel=0.01)                       # 400 kW x 2 h, moved whole
    assert "388-676 t" in up[0]["reason"]
    assert t["demand_guard"]["unit"] == "kVA" and t["expected_saving_inr"]["p50"] > 0


# ------------------------------------------------------------------------------------------------ approvals and dispatch
def test_home_ev_charge_goes_over_ocpp(C):
    from suryasetu.s300 import business_actions as BA
    h = tok(C, "home035")
    a = C.get(f"{API}/approvals", params=p(HOME), headers=h).json()
    rec = next(r for r in a["recommendations"] if r["status"] == "proposed")
    assert rec["controller"] == "ocpp_charger" and a["can_decide"]
    assert C.post(f"{API}/approvals/{rec['id']}/decision", params=p(HOME), json={"decision": "approve"}, headers=h).status_code == 200
    d = C.post(f"{API}/dispatch", params=p(HOME), headers=h).json()
    c = next(x for x in d["commands"] if x["recommendation_id"] == rec["id"])
    assert c["status"] == "executed" and c["device"]["protocol"] == "OCPP 1.6J"
    assert d["provenance"]["execution"].startswith("SIMULATED_EXECUTION")
    assert BA.commands(HOME)


def test_plant_packing_becomes_an_operator_instruction_not_a_command(C):
    from suryasetu.s300 import business_actions as BA
    h = tok(C, "plant300")
    a = C.get(f"{API}/approvals", params=p(PLANT), headers=h).json()
    rec = next(r for r in a["recommendations"] if r["status"] == "proposed")
    assert rec["controller"] == "operator"
    C.post(f"{API}/approvals/{rec['id']}/decision", params=p(PLANT), json={"decision": "approve"}, headers=h)
    d = C.post(f"{API}/dispatch", params=p(PLANT), headers=h).json()
    c = next(x for x in d["commands"] if x["recommendation_id"] == rec["id"])
    assert c["status"] == "operator_instruction" and c["device"] is None and c["attempts"] == 0
    steps = dict(c["steps"])
    assert "Start the packing run at" in steps["instruction"] and "no PLC protocol" in steps["execute"]
    assert not [x for x in BA.commands(PLANT) if x["asset_id"] == rec["asset_id"]]     # nothing was sent to a device
    again = C.post(f"{API}/dispatch", params=p(PLANT), headers=h).json()
    assert not [x for x in again["commands"] if x["recommendation_id"] == rec["id"]]    # issued once
    assert BA.db().one("SELECT * FROM audit_log WHERE action = 'operator_instruction' AND object = ?", (rec["id"],))


# ------------------------------------------------------------------------------------------------ savings (committed backtests)
@pytest.mark.parametrize("site,kind", [(HOME, "Home"), (PLANT, "Fertiliser")])
def test_savings_is_the_committed_backtest_of_the_site(C, site, kind):
    s = C.get(f"{API}/savings", params=dict(site_id=site), headers=tok(C, "home035" if site == HOME else "plant300")).json()
    assert s["available"] and s["kind"] == kind and s["run_id"].startswith("BT-")
    folder = ROOT / "results" / "hackathon" / "backtest" / s["run_id"]
    st = json.loads((folder / "savings_statement.json").read_text(encoding="utf-8"))
    assert st["site"]["site_id"] == site and st["headline"] == s["headline"]
    assert s["comfort"] is None and s["job"]["days_with_job"] > 0
    ob = s["option_b"]                                   # device-meter verification (IPMVP Option B, A-BT-19)
    assert ob["method"].startswith("IPMVP Option B") and ob["true_inside"]
    assert ob["total_inr"]["p10"] <= ob["total_inr"]["p50"] <= ob["total_inr"]["p90"] and ob["total_inr"]["p10"] > 0
    assert "not independent evidence" in ob["note"]
    if site == HOME:                                     # 1 % of the bill: below whole-meter resolution, and said so
        assert any("below whole-meter resolution" in w for w in s["mv_warnings"])
    assert s["energy"]["shifted_kwh"] > 0
    assert s["co2"]["net_import_avoided_kwh"] == pytest.approx(st["co2"]["net_import_avoided_kwh"])
    assert len(s["monthly"]) == 12
    assert any(("The home is SYNTHETIC" if site == HOME else "The plant is SYNTHETIC") in x for x in s["limits"])


# ------------------------------------------------------------------------------------------------ roles
def test_a_household_opens_only_for_its_own_householder(C):
    for h in (tok(C, "admin"), tok(C, "plant300"), tok(C, "mall281"), {"X-SuryaSetu-Account": "ACC-BIZ-DEMO"}):
        for path in ("bill-check", "tomorrow", "savings", "approvals", "provenance"):
            r = C.get(f"{API}/{path}", params=p(HOME), headers=h)
            assert r.status_code == 403, (h, path, r.status_code)
    s = C.get(f"{API}/session", headers=tok(C, "home035")).json()
    assert s["user"]["role"] == "residential" and s["sites"] == [HOME]
    assert HOME not in C.get(f"{API}/session", headers=tok(C, "admin")).json()["sites"]


def test_admin_reads_the_plant_and_decides_nothing(C):
    h = tok(C, "admin")
    assert C.get(f"{API}/bill-check", params=dict(site_id=PLANT), headers=h).status_code == 200
    a = C.get(f"{API}/approvals", params=p(PLANT), headers=h).json()
    assert a["can_decide"] is False
    assert C.post(f"{API}/dispatch", params=p(PLANT), headers=h).status_code == 403
    s = C.get(f"{API}/session", headers=tok(C, "plant300")).json()
    assert s["user"]["role"] == "industrial" and s["sites"] == [PLANT]
    assert C.get(f"{API}/bill-check", params=dict(site_id="SITE-281"), headers=tok(C, "plant300")).status_code == 403


def test_every_input_of_the_home_and_plant_has_a_label(C):
    for site, user in ((HOME, "home035"), (PLANT, "plant300")):
        r = C.get(f"{API}/provenance", params=dict(site_id=site), headers=tok(C, user)).json()
        assert {x["label"] for x in r["inputs"]} <= {"REAL_PUBLIC", "SYNTHETIC", "SIMULATED_EXECUTION", "ASSUMED"}
        assert not any("Mall" in x["item"] for x in r["inputs"])
        assert any(x["id"] == "A-BT-17" for x in r["assumptions"])


def test_ui_offers_the_plant_and_keeps_households_in_suryasetu_home():
    """One place per customer: malls and the plant in SuryaSetu Business (the Consumer Portal shows the same
    12-month figures), the household in SuryaSetu Home, and SuryaSetu Grid for the DISCOM and its field crew."""
    web = ROOT / "web" / "v3"
    js = (web / "business.js").read_text(encoding="utf-8")
    for s in (PLANT, "plant300", "bizSite", "operator instruction"):
        assert s in js, s
    assert "const SITES = [...MALLS, PLANT];" in js and '["home035"' not in js
    assert '["meena", "Meena\'s home"]' in (web / "product.js").read_text(encoding="utf-8")
    grid = (web / "deck_grid.js").read_text(encoding="utf-8")
    assert '["household", "Household (Meena)"]' not in grid and "SS.meenaHome" in grid
    portal = (web / "portal.js").read_text(encoding="utf-8")
    assert 'customer:[["commercial","Commercial"],["industry","Industry"],["office","Office"]]' in portal
    assert "/api/product/business/savings" in portal and "not dispatched by the model" not in portal
