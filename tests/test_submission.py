"""Submission release: at-limit vs overload labelling, judge demonstration reproducibility and the evidence pack."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from suryasetu.experiments.fullsite import engine as EN
from suryasetu.experiments.fullsite import studio as ST

ROOT = Path(__file__).resolve().parents[1]


def test_status_distinguishes_binding_limit_from_overload():
    assert ST.status(100.0000015) == "AT LIMIT"            # binding constraint within the plan tolerance
    assert ST.status(100.0) == "AT LIMIT"
    assert ST.status(100.01) == "OVERLOAD"
    assert ST.status(118.9) == "OVERLOAD"
    assert ST.status(95.0) == "HIGH" and ST.status(50.0) == "NORMAL"


@pytest.fixture(scope="module")
def client():
    try:
        ctx = EN.Context()
    except Exception as e:                                   # noqa: BLE001
        pytest.skip(f"model data not available: {e}")
    from fastapi.testclient import TestClient
    from suryasetu.experiments.fullsite import server
    server._state["ctx"] = ctx
    server._state["public_safe"] = True
    return TestClient(server.app)


@pytest.fixture(scope="module")
def judge(client):
    cfg = client.get("/api/stage13/demo").json()["config"]
    cfg = dict(cfg, customer_decisions=[dict(dt="DT-02", home=48, kind="pump", decision="accept")],
               name=(cfg["name"] + " + Meena's decisions")[:80])
    return client.post("/api/run", json=cfg).json()


def test_judge_run_is_reproducible_and_matches_the_demo_pack(judge):
    sc = json.loads((ROOT / "docs/judge/DEMO_SCENARIO.json").read_text(encoding="utf-8"))
    assert judge["run_id"] == sc["step_b_customer_decision"]["expected_run_id"]
    assert judge["plan"]["status"] == "FEASIBLE"
    res = ROOT / "results/submission/demo_results.json"
    if res.exists():
        d = json.loads(res.read_text(encoding="utf-8"))
        assert d["judge_run"]["run_id"] == judge["run_id"]
        assert d["judge_run"]["energy"]["shifted_kwh"] == pytest.approx(judge["energy"]["shifted_kwh"], abs=1e-6)
        assert d["judge_run"]["economics"]["modelled_procurement_cost_reduction_rs"] == pytest.approx(
            judge["economics"]["modelled_procurement_cost_reduction_rs"], abs=1e-6)


def test_feasible_plan_shows_no_overloaded_intervals_or_overload_status(client, judge):
    g = client.get("/api/reliability", params=dict(run=judge["run_id"])).json()
    assert sum(v["exceed_blocks"][1] for v in g["assets"].values()) == 0
    fd = g["assets"]["FDR-01"]
    assert fd["exceed_blocks"][0] > 0                       # the unmanaged case does overload
    assert fd["overload_blocks"][1] == judge["network"]["assets"]["FDR-01"]["blocks_ge_100"]   # at-limit count kept
    a = client.get("/api/asset/FDR-01", params=dict(run=judge["run_id"])).json()
    assert a["loading"]["status"] != "OVERLOAD"


def test_every_customer_and_discom_view_reads_the_same_run(client, judge):
    rid = judge["run_id"]
    assert client.get("/api/household", params=dict(run=rid)).json()["run_id"] == rid
    assert client.get("/api/discom", params=dict(run=rid)).json()["run_id"] == rid
    assert client.get("/api/re/procurement", params=dict(run=rid)).json()["run_id"] == rid
    assert client.get("/api/impact", params=dict(run=rid)).json()["run_id"] == rid
