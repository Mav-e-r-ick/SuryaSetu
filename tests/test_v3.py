"""SuryaSetu V3 tests: equipment library, facility cases (energy balance, constraints, units, funnel, approvals,
failures, network signal), forecast benchmark (leakage, metrics), source register and the combined server."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from suryasetu.v3 import cases as C
from suryasetu.v3 import forecast_bench as FB
from suryasetu.v3 import library as LIB

ROOT = Path(__file__).resolve().parents[1]
WEATHER = ROOT / "results" / "platform" / "showcase_inputs.json"
DATA = pytest.mark.skipif(not WEATHER.exists(), reason="demo weather inputs not available")
FIELDS = ("id", "segment", "sector", "name", "flex_class", "rated_kw", "operating_window", "flexible_window",
          "minimum_service", "limits", "shiftable_energy", "curtailable_power", "response_time", "recovery", "control",
          "basis", "confidence", "explanation", "critical")


# ============================================================================================ library
def test_library_entries_complete_and_classified():
    assert len(LIB.LIBRARY) >= 50
    ids = [e["id"] for e in LIB.LIBRARY]
    assert len(ids) == len(set(ids))
    for e in LIB.LIBRARY:
        for f in FIELDS:
            assert f in e and e[f] not in (None, ""), (e["id"], f)
        assert e["flex_class"] in LIB.CLASSES
        assert e["confidence"] in ("high", "medium", "low")
        lo, hi = e["rated_kw"]
        assert 0 < lo <= hi
        if e["critical"]:
            assert e["flex_class"] == "NON_FLEXIBLE" and e["model"] == "fixed", e["id"]


def test_library_covers_required_sectors():
    sectors = {e["sector"] for e in LIB.LIBRARY}
    for s in ("steel", "cement", "fertiliser", "textile", "paper", "dairy", "cold storage", "chlor-alkali"):
        assert s in sectors
    assert {"residential", "commercial", "industrial"} <= {e["segment"] for e in LIB.LIBRARY}
    # process-critical cores are never flexible
    for i in ("ind_kiln", "ind_ammonia_loop", "com_hospital_critical", "com_lifts", "ind_paper_machine"):
        assert LIB.BY_ID[i]["critical"]


def test_case_devices_reference_library_and_critical_is_fixed():
    for cid, c in C.CASES.items():
        for d in c["devices"]:
            e = LIB.BY_ID[d["lib"]]
            if e["critical"]:
                assert d["kind"] == "fixed" and d["critical"], (cid, d["name"])
    assert {c["segment"] for c in C.CASES.values()} == {"residential", "commercial", "industrial"}
    assert sum(c["segment"] == "industrial" for c in C.CASES.values()) >= 5


# ============================================================================================ facility cases
@DATA
@pytest.mark.parametrize("cid", ["home", "office", "coldstore", "cement"])
def test_case_physics_and_constraints(cid):
    r = C.run_case(cid)
    S = r["strategies"]
    assert not r["infeasible"]
    ch = r["checks"]
    assert ch["energy_balanced"] and ch["contract_respected"] and ch["critical_untouched"]
    assert max(S["E"]["import_kw"]) <= r["case"]["contract_kw"] + 1e-6
    # E is optimal for the bill among the strategies it can reach (B, C, D are restricted)
    assert S["E"]["bill_rs"] <= S["A"]["bill_rs"] + 1e-6
    # comfort / product band not worse than the unmanaged thermostat
    assert (ch["comfort_violation_kh_E"] or 0) <= (ch["comfort_violation_kh_A"] or 0) + 0.05
    # evening import energy equals the integral of the import series (units: kW x 0.25 h)
    assert S["A"]["evening_import_kwh"] == pytest.approx(sum(S["A"]["import_kw"][72:92]) * 0.25, rel=1e-3)  # series rounded to 3 dp


@DATA
def test_funnel_tiers_monotone_and_units_separate():
    r = C.run_case("office")
    f = {x["stage"]: x for x in r["funnel"]}
    order = ["Theoretical", "Technically available", "Customer approved", "Economically selected"]
    for a, b in zip(order, order[1:]):
        assert f[a]["kwh"] >= f[b]["kwh"] - 1e-9 and f[a]["kw"] >= f[b]["kw"] - 1e-9
    assert f["Verified"]["kwh"] is None and f["Verified"]["kw"] is None       # never field-verified
    for x in r["funnel"]:
        assert set(x) >= {"kwh", "kw"}                                          # power and energy kept apart


@DATA
def test_unapproved_device_is_held_on_habit_and_failure_reduces_delivery():
    base = C.run_case("home")
    flex = [d["name"] for d in base["devices"] if d["kind"] != "fixed"]
    ev = next(n for n in flex if "EV" in n)
    r = C.run_case("home", approvals={ev: False})
    held = [d for d in r["devices"] if d.get("held")]
    assert [d["name"] for d in held] == [ev]
    hab = next(d for d in base["devices"] if d["name"] == ev)["habitual_kw"]
    assert np.allclose(held[0]["habitual_kw"], hab)
    assert ev not in next(x for x in r["funnel"] if x["stage"] == "Customer approved")["devices"]
    f = C.run_case("home", failures=[ev])
    assert f["delivered"]["saving_rs"] <= f["day_saving_rs"] + 1e-6
    sel = next(x for x in f["funnel"] if x["stage"] == "Economically selected")["devices"]
    if ev in sel:
        dl = next(x for x in f["funnel"] if x["stage"] == "Delivered (simulated)")
        sc = next(x for x in f["funnel"] if x["stage"] == "Scheduled")
        assert dl["kwh"] < sc["kwh"]


@DATA
def test_network_signal_reduces_evening_import_at_a_cost():
    a = C.run_case("cement")
    b = C.run_case("cement", network_signal=3.0)
    assert b["strategies"]["E"]["evening_import_kwh"] < a["strategies"]["E"]["evening_import_kwh"]
    assert b["day_saving_rs"] <= a["day_saving_rs"] + 1e-6                     # following the DISCOM costs the site


@DATA
def test_cloud_cover_reduces_pv():
    a, b = C.run_case("home"), C.run_case("home", pv_scale=0.5)
    assert sum(b["pv_kw"]) == pytest.approx(0.5 * sum(a["pv_kw"]), rel=1e-3)   # series rounded to 3 dp


def test_stored_cases_match_catalogue():
    p = ROOT / "results" / "v3" / "cases.json"
    if not p.exists():
        pytest.skip("cases not computed")
    d = json.loads(p.read_text(encoding="utf-8"))
    assert set(d["cases"]) == set(C.CASES)
    for cid, v in d["cases"].items():
        assert v["site"]["checks"]["critical_untouched"] and v["site"]["checks"]["energy_balanced"], cid
        assert v["site"]["labels"]["delivery"] == "SIMULATED"


# ============================================================================================ forecasting
def test_metrics_hand_checked():
    m = FB.metrics([1, 2, 3, 4], [2, 2, 2, 6])
    assert m["mae"] == pytest.approx(1.0) and m["bias"] == pytest.approx(0.5)
    assert m["wape"] == pytest.approx(4 / 10) and m["rmse"] == pytest.approx(np.sqrt(6 / 4))


def test_features_use_only_past_days():
    rng = np.random.default_rng(0)
    Y, T = rng.random((30, 96)), rng.random((30, 96))
    import pandas as pd
    dates = pd.date_range("2020-01-01", periods=30)
    X1 = FB._features(Y, T, dates, [20])
    Y2, T2 = Y.copy(), T.copy()
    Y2[20:] += 100.0                                   # change the target day and the future
    T2[20:] += 100.0
    X2 = FB._features(Y2, T2, dates, [20])
    assert np.allclose(X1, X2)


def test_imputation_uses_training_period_only():
    X = np.full((20, 96, 2), np.nan)
    X[:10] = 1.0
    X[10:] = 50.0
    X[15, 3, 0] = np.nan
    Xi = FB._impute(X, np.arange(0, 10))
    assert Xi[15, 3, 0] == pytest.approx(1.0)


def test_stored_benchmark_selection_rule():
    p = ROOT / "results" / "v3" / "forecast_benchmark.json"
    if not p.exists():
        pytest.skip("benchmark not computed")
    d = json.loads(p.read_text(encoding="utf-8"))
    for k, s in d["series"].items():
        val = s["metrics"]["validation"]
        assert s["selected"] == min(val, key=lambda m: val[m]["wape"]), k
        assert s["best_baseline"] in FB.BASELINES
    assert set(d["not_evaluated"]) == {"commercial", "industrial", "feeder"}


# ============================================================================================ sources and server
def test_source_register_fields():
    d = json.loads((ROOT / "suryasetu" / "v3" / "sources.json").read_text(encoding="utf-8"))
    assert len(d["sources"]) >= 20
    for s in d["sources"]:
        for f in ("org", "title", "url", "coverage", "units", "resolution", "raw", "licence", "nature", "suitability",
                  "status"):
            assert s[f], (s["id"], f)
        assert s["url"].startswith("http")
        assert s["status"].split(" ")[0] in ("IN", "CANDIDATE", "REFERENCE")


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    from suryasetu.v3.server import app
    return TestClient(app, raise_server_exceptions=False)


def test_server_serves_all_layers(client):
    for u in ("/", "/app/core.js", "/app/v3.js", "/api/v3/library", "/api/v3/sources", "/api/v3/cases",
              "/api/v3/integrations", "/api/datasets", "/api/health", "/api/studio/controls", "/platform"):
        assert client.get(u).status_code == 200, u
    reg = client.get("/api/v3/integrations").json()["registry"]
    assert not any(r["status"] == "connected" for r in reg)            # nothing claims a live connection


def test_case_run_validation(client):
    assert client.post("/api/v3/case/nope/run", json={}).status_code == 404
    assert client.post("/api/v3/case/home/run", json={"pv_scale": 9}).status_code == 422
    assert client.post("/api/v3/case/home/run", json={"network_signal": "x"}).status_code == 422


def test_ui_has_no_developer_artefacts():
    web = ROOT / "web" / "v3"
    html = (web / "index.html").read_text(encoding="utf-8")
    for bad in ("LIVE BACKEND", "git ", "commit", "pytest", "Judge journey"):
        assert bad not in html
    core = (web / "core.js").read_text(encoding="utf-8")
    assert "LIVE BACKEND" not in core
    assert "Judge journey" not in (web / "ops.js").read_text(encoding="utf-8")
