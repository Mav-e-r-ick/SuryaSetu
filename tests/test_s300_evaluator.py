"""
Evaluator layer tests (Surya Nagar 300): constraint scan, live bank board, multi-site decisions with one new run ID,
energy-flow ledger balance, substation hero, economics (party ledgers, five-year NPV/IRR, DISCOM bridge, original-case
reconciliation read from the PPT-BCE-01 results), participation × delivery sensitivity, red team and role scoping.
Needs SURYASETU_DATA_ROOT; skipped with the reason otherwise.
"""
from __future__ import annotations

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
    from suryasetu.s300 import evaluator as EV, service as SV
    from suryasetu.v3.server import app

    C = TestClient(app)

D = "2026-03-26"


@pytest.fixture(autouse=True)
def _reset():
    C.post("/api/s300/demo/reset")
    yield
    C.post("/api/s300/demo/reset")


def test_constraint_scan_is_honest_about_headroom():
    c = C.get(f"/api/s300/live/constraints?date={D}").json()
    banks = c["banks"]
    assert len(banks) == 24 and banks == sorted(banks, key=lambda b: -b["loading_unmanaged"])
    assert all(b["loading_unmanaged"] <= 1 for b in banks)                 # no overload is invented
    assert "No overload is invented" in c["finding"]
    assert c["tightest_multi_site"] == "BANK-003"
    b3 = next(b for b in banks if b["node_id"] == "BANK-003")
    assert b3["loading_run"] < b3["loading_unmanaged"]


def test_bank_board_lists_connected_sites_with_recommendations():
    b = C.get(f"/api/s300/live/bank/BANK-003?date={D}").json()
    assert b["path"] == ["BANK-003", "FDR-001", "SS-001", "GRID-001"]
    assert len(b["sites"]) == 28 and b["awaiting"] > 0
    s = b["sites"][0]
    for k in ("why", "constraints", "risks", "confidence", "status", "job", "can"):
        assert k in s
    assert C.get(f"/api/s300/live/bank/FDR-001?date={D}").status_code == 422


def test_live_decide_applies_many_decisions_as_one_run():
    b = C.get(f"/api/s300/live/bank/BANK-003?date={D}").json()
    aw = [s["site_id"] for s in b["sites"] if s["status"] == "Awaiting approval"]
    j = C.post("/api/s300/live/decide", json=dict(decisions=[dict(site=s, date=D, action="approve") for s in aw] +
                                                    [dict(site="SITE-001", date=D, action="reject")])).json()
    rid = j["run"]["run_id"]
    assert j["previous_run_id"] == "S300R-reference" and rid != "S300R-reference"
    assert {x["status"] for x in j["results"] if x["site"] in aw} <= {"Scheduled in simulation", "Infeasible"}
    assert next(x for x in j["results"] if x["site"] == "SITE-001")["status"] == "Rejected"
    for u in ("run", "finance", f"live/bank/BANK-003?date={D}", f"flow?date={D}", f"hero?date={D}", "economics"):
        assert C.get(f"/api/s300/{u}").json()["run_id"] == rid, u
    ref = C.get(f"/api/s300/node/BANK-003/day?date={D}&run=S300R-reference").json()
    new = C.get(f"/api/s300/node/BANK-003/day?date={D}").json()
    assert sum(new["delivered_kw"]) > sum(ref["delivered_kw"])


def test_live_decide_rejects_bad_input_and_non_planner_roles():
    assert C.post("/api/s300/live/decide", json=dict(decisions=[])).status_code == 422
    assert C.post("/api/s300/live/decide", json=dict(decisions=[dict(site="SITE-001", date=D, action="boom")])).status_code == 422
    assert C.post("/api/s300/live/decide?role=discom", json=dict(decisions=[dict(site="SITE-001", date=D, action="approve")])).status_code == 403


@pytest.mark.parametrize("node", ["GRID-001", "BANK-003", "FDR-001"])
def test_energy_flow_balances(node):
    f = C.get(f"/api/s300/flow?date={D}&node={node}").json()
    assert abs(f["removed_kwh"] - f["added_kwh"]) < 0.05                    # moved, not saved
    assert abs(sum(f["taken_out"].values()) - f["removed_kwh"]) < 0.05
    assert abs(sum(f["put_back"].values()) - f["added_kwh"]) < 0.05
    assert all(l["kwh"] > 0 for l in f["links"])


def test_energy_flow_whole_period_matches_run_summary():
    f = C.get("/api/s300/flow").json()
    run = SV.active()
    assert abs(f["removed_kwh"] - run.summary["delivered_kwh"]) < 0.5


def test_hero_profile():
    h = C.get(f"/api/s300/hero?date={D}").json()
    assert len(h["baseline_kw"]) == 96 and h["evening_peak"][1] <= h["evening_peak"][0]
    assert h["removed_evening_kwh"] > 0 and h["added_daytime_kwh"] > 0


def test_economics_ledgers_npv_and_bridge():
    e = C.get("/api/s300/economics").json()
    b = e["portfolio"]["base"]
    disc = next(p for p in b["parties"] if p["party"] == "DISCOM")
    assert disc["net_28d"] == -45711 and disc["irr"] is None and disc["payback_years"] is None
    assert abs(sum(x["inr"] for x in e["discom_bridge"]) - e["discom_net_28d"]) <= 2
    assert b["system"]["annual_net"] == sum(p["annual_net"] for p in b["parties"])
    # five-year NPV recomputed independently
    cap, ann, rate = b["system"]["capital"], b["system"]["annual_net"], e["discount_rate"]
    assert abs(b["system"]["npv"] - (-cap + sum(ann / (1 + rate) ** t for t in range(1, 6)))) < 2
    assert e["portfolio"]["low"]["system"]["annual_net"] < b["system"]["annual_net"] < e["portfolio"]["high"]["system"]["annual_net"]
    assert e["deferral"]["status"] == "NOT SUPPORTED" and e["deferral"]["value_inr"] == 0


def test_original_case_read_from_repository_results():
    o = C.get("/api/s300/economics").json()["original"]
    assert o["available"]
    assert o["deck"]["flexible_kw"] == 45.0 and round(o["deck"]["payback_months"], 1) == 9.4
    assert [v["status"] for v in o["views"]][-1] == "NOT COMPUTED"
    assert o["breakeven"]["participation_9_4_months"] is None
    rc = C.get("/api/s300/economics").json()["reconciliation"]
    assert len(rc) == 5 and "NEGATIVE" in rc[3]["result"]


def test_sensitivity_grid_is_engine_runs():
    s = C.get("/api/s300/economics/sensitivity").json()
    assert len(s["cells"]) == len(s["participation"]) * len(s["delivery"])
    full = next(c for c in s["cells"] if c["participation"] == 1 and c["delivery"] == 1)
    assert full["run_id"] == "S300R-reference" and full["discom_net_28d"] == -45711
    sysv = sorted((c["participation"] * c["delivery"], c["system_net_28d"]) for c in s["cells"])
    assert sysv[0][1] < sysv[-1][1]
    assert len({c["run_id"] for c in s["cells"]}) >= 9


def test_redteam_matrix_and_capabilities():
    t = C.get(f"/api/s300/redteam?date={D}").json()
    rows = {r["scenario"].split(":")[0]: r for r in t["rows"]}
    assert rows["Communication loss / all customers override"]["moved_kwh"] == 0
    assert all(r["bank_intervals_over_100"] == 0 for r in t["rows"])
    assert t["infeasible_probe"]["status"] == "Infeasible"
    v = {c["risk"]: c["verdict"] for c in t["capabilities"]}
    assert v["Physical delivery / M&V"] == "NOT HANDLED" and v["Voltage, phase imbalance, protection"] == "NOT MODELLED"
    assert all(r["observation"] for r in t["rows"])


def test_evaluator_role_scoping():
    assert C.get("/api/s300/economics?role=consumer").status_code == 403
    assert C.get("/api/s300/live/constraints?role=sldc").status_code == 403
    assert C.get("/api/s300/live/constraints?role=discom").status_code == 200
    assert C.get("/api/s300/flow?role=sldc").status_code == 200
    assert C.get("/api/s300/flow?node=BANK-003&role=sldc").status_code == 403
    assert C.get("/api/s300/hero?node=BANK-003&role=sldc").status_code == 403
    assert C.get("/api/s300/hero?role=sldc").status_code == 200
