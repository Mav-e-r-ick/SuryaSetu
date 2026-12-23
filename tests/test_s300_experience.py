"""
End-to-end product experience tests (Surya Nagar 300): recommendation and approval lifecycle, the deterministic Energy
Assistant, the System Impact view, SLDC supply/compare, DISCOM flexibility/demand, the Integration Centre, role scoping,
preferences and the demonstration reset.

Every decision must change the engine inputs and produce a NEW run ID; nothing may be read from a precomputed result and
described as new. Needs the Surya300 package (SURYASETU_DATA_ROOT); otherwise skipped with the reason.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pytest

from suryasetu.s300 import provider as PR

try:
    _P = PR.get()
    _SKIP = None
except PR.DataUnavailable as e:  # pragma: no cover
    _P, _SKIP = None, str(e)

pytestmark = pytest.mark.skipif(_P is None, reason=f"Surya300 package not available: {_SKIP}")

if _P is not None:
    from fastapi.testclient import TestClient
    from suryasetu.s300 import engine as EN, integrations as IC, recommend as RC, service as SV, system as SY
    from suryasetu.v3.server import app

    C = TestClient(app)

D = "2026-03-26"


@pytest.fixture(autouse=True)
def _reset():
    C.post("/api/s300/demo/reset")
    yield
    C.post("/api/s300/demo/reset")


def dec(site, action, hour=None, date=D):
    r = C.post("/api/s300/decision", json=dict(site=site, date=date, action=action, hour=hour))
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ engine decisions
def test_reference_run_still_reproduces_stored_data():
    run = SV.compute({})
    assert run.run_id == "S300R-reference"
    assert np.abs(_P.stored("flexibility", "delivered_kw") - run.site["delivered"]).max() == 0
    assert np.abs(_P.stored("meter_intervals", "grid_kw") - run.site["p1"]).max() == 0


def test_params_parse_validates_decisions_and_uncertainty():
    with pytest.raises(ValueError):
        EN.Params.parse(dict(decisions=[dict(site="SITE-001", date=D, action="explode")]), _P)
    with pytest.raises(ValueError):
        EN.Params.parse(dict(decisions=[dict(site="SITE-001", date=D, action="modify")]), _P)       # modify needs an hour
    with pytest.raises(ValueError):
        EN.Params.parse(dict(decisions=[dict(site="SITE-999", date=D, action="approve")]), _P)
    with pytest.raises(ValueError):
        EN.Params.parse(dict(uncertainty=dict(demand_pct=80)), _P)
    # empty decision/uncertainty lists keep earlier run IDs stable
    assert EN.Params.parse({}, _P).as_dict() == EN.Params.parse(dict(decisions=[], uncertainty={}), _P).as_dict()


def test_approve_changes_inputs_and_creates_new_run_id():
    before = C.get(f"/api/s300/recommendation/SITE-001?date={D}").json()
    assert before["status"] == "Awaiting approval"
    j = dec("SITE-001", "approve")
    assert j["previous_run_id"] == "S300R-reference"
    rid = j["run"]["run_id"]
    assert rid != "S300R-reference" and rid.startswith("S300R-")
    assert j["recommendation"]["status"] == "Approved in demonstration"
    run = SV.active()
    assert run.run_id == rid and run.params.decisions == [dict(site="SITE-001", date=D, action="approve", hour=None)]
    assert run.decisions[0]["status"] == "Scheduled in simulation"
    # the site now moves energy on that day where the reference run did not
    M = run.model
    k, j_ = M.dates.index(D), M.pos["SITE-001"]
    moved = run.site["delivered"][k * 96:(k + 1) * 96, j_].sum() / 4
    ref = SV.compute({})
    assert moved > 0 and ref.site["delivered"][k * 96:(k + 1) * 96, j_].sum() == 0


def test_every_portal_reports_the_same_new_run():
    rid = dec("SITE-001", "approve")["run"]["run_id"]
    for u in ("run", "finance", "network", f"sldc?date={D}", f"discom/flex?date={D}", f"system/supply?date={D}", f"impact/SITE-001?date={D}"):
        assert C.get(f"/api/s300/{u}").json()["run_id"] == rid, u


def test_approval_changes_bank_and_discom_results():
    ref = C.get(f"/api/s300/impact/SITE-001?date={D}").json()
    dec("SITE-001", "approve")
    imp = C.get(f"/api/s300/impact/SITE-001?date={D}").json()
    bank = imp["path"][0]
    assert bank["node_id"] == "BANK-001"
    assert bank["day_moved_kwh"] > bank["day_moved_reference_kwh"]
    assert imp["discom_net_28d"] != ref["discom_net_28d"]
    assert imp["discom_net_28d"] < 0                                   # base case stays negative; not suppressed


def test_modify_to_feasible_hour_and_reject():
    j = dec("SITE-001", "modify", 2)
    assert j["recommendation"]["status"] == "Modified"
    assert j["recommendation"]["proposed_hour"] == 2
    r = dec("SITE-001", "reject")
    assert r["recommendation"]["status"] == "Rejected"
    run = SV.active()
    k, jj = run.model.dates.index(D), run.model.pos["SITE-001"]
    assert run.site["delivered"][k * 96:(k + 1) * 96, jj].sum() == 0
    assert r["run"]["run_id"] != j["run"]["run_id"]


def test_infeasible_modification_is_reported_not_executed():
    j = dec("SITE-300", "modify", 23)                                   # 2 h packing cannot finish within the day
    assert j["recommendation"]["status"] == "Infeasible"
    run = SV.active()
    assert run.decisions[0]["status"] == "Infeasible" and run.decisions[0]["scheduled"] is False and run.decisions[0]["reason"]


def test_undo_restores_reference_inputs():
    dec("SITE-001", "approve")
    j = dec("SITE-001", "undo")
    assert j["run"]["run_id"] == "S300R-reference"


def test_invalid_decision_is_rejected_with_422():
    assert C.post("/api/s300/decision", json=dict(site="SITE-001", date=D, action="modify", hour=30)).status_code == 422
    assert C.post("/api/s300/decision", json=dict(site="SITE-001", date="2025-01-01", action="approve")).status_code == 422


def test_forecast_uncertainty_run():
    r = C.post("/api/s300/run", json=dict(uncertainty=dict(pv_pct=-40))).json()
    assert r["run_id"] != "S300R-reference" and "forecast pv -40" in r["label"].lower()
    run = SV.active()
    assert run.uncertainty["pv_factor"] < 1


# ------------------------------------------------------------------ recommendation content
def test_recommendation_is_data_backed():
    r = C.get(f"/api/s300/recommendation/SITE-001?date={D}").json()
    assert r["proposed_hour"] == 12 and r["job"]["name"] == "EV charger"
    assert len(r["options"]) == 23 and r["options"][-1]["hour"] == 22 and any(o["candidate"] for o in r["options"])
    opt = next(o for o in r["options"] if o["hour"] == 12)
    assert abs(opt["gain_inr"] - r["expected"]["gain_inr"]) < 1e-6
    assert r["delivery"] == "Physical delivery not connected"
    assert r["verification"] == "Verified physical delivery unavailable"
    assert r["why"] and r["constraints"] and r["risks"]


def test_office_and_mall_recommendations_exist():
    o = C.get(f"/api/s300/recommendation/SITE-291?date={D}").json()
    assert o["job"]["name"] == "Water treatment"
    m = C.get(f"/api/s300/recommendation/SITE-281?date={D}").json()
    assert m["status"] and m["delivery"] == "Physical delivery not connected"


def test_preference_deadline_limits_options():
    assert C.post("/api/s300/prefs/SITE-001", json=dict(latest_finish_hour=13)).status_code == 200
    r = C.get(f"/api/s300/recommendation/SITE-001?date={D}").json()
    assert not next(o for o in r["options"] if o["hour"] == 12)["meets_deadline"]
    assert C.post("/api/s300/prefs/SITE-001", json=dict(latest_finish_hour=30)).status_code == 422


# ------------------------------------------------------------------ assistant
NUM = re.compile(r"(?<![A-Z0-9-])\d+(?:[.,]\d+)?")


@pytest.mark.parametrize("intent", ["recommend", "why", "forecast", "constraints", "compare", "savings", "network", "risk", "status"])
def test_assistant_numbers_come_from_the_plan(intent):
    a = C.post("/api/s300/assistant", json=dict(site="SITE-001", date=D, intent=intent)).json()
    assert a["intent"] == intent and a["reply"] and a["engine"]
    rec = C.get(f"/api/s300/recommendation/SITE-001?date={D}").json()
    imp = C.get(f"/api/s300/impact/SITE-001?date={D}").json()
    pool = json.dumps([rec, imp])
    for n in NUM.findall(a["reply"] + " ".join(a.get("facts", []))):
        v = n.replace(",", "")
        base = v.rstrip("0").rstrip(".") if "." in v else v
        assert base in pool or v in pool or float(v) in (17, 22, 10, 16, 3, 1, 2026, 3, 26, 0) or float(v) < 25, (intent, n)


def test_assistant_free_text_routing_and_unknown():
    a = C.post("/api/s300/assistant", json=dict(site="SITE-001", date=D, text="how much will I save?")).json()
    assert a["intent"] == "savings"
    u = C.post("/api/s300/assistant", json=dict(site="SITE-001", date=D, text="tell me a joke")).json()
    assert u["intent"] == "help" and u["questions"]


# ------------------------------------------------------------------ DISCOM / SLDC / integration
def test_discom_flex_stages_ordered_and_labelled():
    f = C.get("/api/s300/discom/flex").json()
    t = f["totals"]
    assert t["available"] >= t["recommended"] >= t["approved"] >= t["scheduled"] >= t["simulated_shifted"] > 0
    assert len(f["nodes"]) >= 24 and "unavailable" in json.dumps(f).lower()


def test_discom_demand_exposure():
    d = C.get(f"/api/s300/discom/demand?date={D}").json()
    assert len(d["net_coordinated_kw"]) == 96
    assert d["exposure"]["coordinated"]["peak_kwh"] <= d["exposure"]["unmanaged"]["peak_kwh"]


def test_supply_mix_is_assumed_and_responds_to_inputs():
    a = C.get(f"/api/s300/system/supply?date={D}").json()
    assert "ASSUMED" in a["evidence"]
    b = C.get(f"/api/s300/system/supply?date={D}&utility_solar_mwp=30").json()
    assert b["summary"]["thermal_mwh_coordinated"] < a["summary"]["thermal_mwh_coordinated"]
    assert C.get(f"/api/s300/system/supply?date={D}&must_run_mw=-5").status_code == 422


def test_scenario_comparison_runs_engine():
    c = C.get(f"/api/s300/system/compare?date={D}").json()
    names = [r["scenario"] for r in c["rows"]]
    assert {"Unmanaged baseline", "Reference scenario (stored-equivalent)", "Plant opted out", "All customers override", "Low solar stress", "Active run"} <= set(names)
    po = next(r for r in c["rows"] if r["scenario"] == "Plant opted out")
    assert round(po["discom_net_28d"], 2) == -53311.42


def test_integration_centre_statuses_are_honest():
    c = C.get("/api/s300/integrations").json()
    st = {i["system"]: i["status"] for i in c["interfaces"]}
    allowed = {"CONNECTED · LOCAL DATASET", "SANDBOX ROUND TRIP", "MOCK", "DESIGN ONLY", "EXTERNAL FEED · REACHABLE", "EXTERNAL FEED · UNREACHABLE", "ERROR"}
    assert set(st.values()) <= allowed
    assert not any("LIVE" in s for s in st.values())
    assert all(i["control"] for i in c["interfaces"])
    assert any(i["status"] == "SANDBOX ROUND TRIP" for i in c["interfaces"])
    assert len(c["interfaces"]) >= 12


# ------------------------------------------------------------------ roles
def test_role_scoping():
    q = lambda u, **h: C.get(u, headers={k.replace("_", "-"): v for k, v in h.items()}).status_code
    R = "X_SuryaSetu_Role"
    assert C.get("/api/s300/site/SITE-002?role=consumer&as_site=SITE-001").status_code == 403
    assert C.get("/api/s300/site/SITE-001?role=consumer&as_site=SITE-001").status_code == 200
    assert C.get("/api/s300/portfolio?role=sldc").status_code == 403
    assert C.get("/api/s300/site/SITE-001?role=sldc").status_code == 403
    assert C.get(f"/api/s300/recommendation/SITE-001?date={D}&role=discom").status_code == 403
    s = C.get("/api/s300/site/SITE-001?role=discom").json()
    assert "equipment" not in s or not s["equipment"]
    n = C.get("/api/s300/network?role=sldc").json()
    assert not any(x["level"] in ("bank", "site") for x in n["nodes"])
    assert q("/api/s300/portfolio", **{R: "sldc"}) == 403
    assert C.get("/api/s300/plant?role=consumer&as_site=SITE-001").status_code == 403
    assert C.get("/api/s300/plant?role=consumer&as_site=SITE-300").status_code == 200


def test_consumer_cannot_decide_for_another_site():
    r = C.post("/api/s300/decision?role=consumer&as_site=SITE-002", json=dict(site="SITE-001", date=D, action="approve"))
    assert r.status_code == 403


def test_history_endpoint():
    h = C.get("/api/s300/site/SITE-291/history").json()
    assert len(h["dates"]) == 28 and len(h["weekday_profile_kw"]) == 96
    assert sum(h["bill_inr"]) > 0


def test_demo_reset_restores_reference_and_clears_prefs():
    dec("SITE-001", "approve")
    C.post("/api/s300/prefs/SITE-001", json=dict(latest_finish_hour=20))
    r = C.post("/api/s300/demo/reset").json()
    assert r["run"]["run_id"] == "S300R-reference"
    assert C.get("/api/s300/prefs/SITE-001").json()["preferences"].get("latest_finish_hour") is None


def test_package_checksum_unchanged():
    m = json.loads((Path(_P.root) / "manifest.json").read_text(encoding="utf-8"))
    db = _P.dir / "suryasetu.duckdb"
    h = hashlib.sha256(db.read_bytes()).hexdigest()
    s = json.dumps(m)
    assert h in s
