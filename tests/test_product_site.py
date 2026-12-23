"""Product website: dataset separation, the DT #4417 replay adapter, backend extensions (asset series, stages,
reconciliation, field rules, strategies), static app safety, and an end-to-end browser check that the values shown
equal the backend's responses."""
from __future__ import annotations

import json
import re
import socket
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from suryasetu.experiments.fullsite import engine as EN
from suryasetu.experiments.fullsite import replay4417 as R4

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web" / "suryasetu"


@pytest.fixture(scope="module")
def ctx():
    try:
        return EN.Context()
    except Exception as e:                                     # noqa: BLE001
        pytest.skip(f"model data not available: {e}")


@pytest.fixture(scope="module")
def client(ctx):
    from fastapi.testclient import TestClient
    from suryasetu.experiments.fullsite import server
    server._state["ctx"] = ctx
    server._state["public_safe"] = False
    return TestClient(server.app)


@pytest.fixture(scope="module")
def base_run(client):
    return client.post("/api/run", json=EN.PRESETS["base_mixed"]).json()


# --------------------------------------------------------------------------------------------- dataset separation
def test_two_separate_datasets(client):
    d = client.get("/api/datasets").json()
    by = {x["id"]: x for x in d["datasets"]}
    assert set(by) == {"dt4417", "fullsite"}
    assert (by["dt4417"]["homes"], by["fullsite"]["homes"]) == (251, 408)
    assert by["dt4417"]["reference_date"] != by["fullsite"]["reference_date"]
    assert by["dt4417"]["interactive"] is False and by["fullsite"]["interactive"] is True


def test_payloads_do_not_mix(client, base_run):
    dt = json.dumps(client.get("/api/dt4417").json())
    for tok in ('"DT-01"', '"SS-1"', "HOS-1", "IND-1", "BESS-1", "408 homes", '"homes": 408'):
        assert tok not in dt, tok
    run = json.dumps(base_run)
    for tok in ("4417", "Meena", "BR24", "Bareilly"):
        assert tok not in run, tok


# --------------------------------------------------------------------------------------------- DT #4417 replay
def test_replay_matches_source_and_hides_raw_prices():
    src = json.loads((ROOT / "results/p_demo.json").read_text(encoding="utf-8"))
    v = R4.load()
    assert v["meta"]["homes"] == 251 and v["meta"]["real_meters"] == 84 and v["meta"]["limit_kw"] == 200.0
    assert v["scenarios"]["baseline"]["evening_peak_kw"] == src["mv"]["baseline"]["evening_peak_kw"]
    assert v["scenarios"]["suryasetu"]["evening_peak_kw"] == src["mv"]["suryasetu"]["evening_peak_kw"]
    assert v["scenarios"]["battery"]["peak_kw"] == src["mv_battery"]["suryasetu"]["peak_kw"]
    assert np.allclose(v["scenarios"]["offline"]["net_kw"], src["net"]["offline"], atol=1e-3)
    p = np.asarray(v["series"]["price_rs_kwh_hourly"])
    assert np.allclose(p, np.repeat(np.asarray(src["price"]).reshape(24, 4).mean(1), 4), atol=2e-3)   # hourly means
    assert "price" not in v["series"]
    assert sum(1 for f in v["fleet"] if f["evidence"] == "SYNTHETIC_ASSUMED") == 39
    assert all(w["label"].startswith("Demonstration work order") for w in v["lineman"])
    assert {w["evidence"] for w in v["lineman"] if "SIMULATED" in w["source"].upper()} == {"SYNTHETIC_ASSUMED"}


def test_meena_rules_hold_and_public_safe_withholds():
    v = R4.load()
    assert v["meena"]["meter"] == "BR24" and all(c["passed"] for c in v["meena"]["checks"])
    assert v["meena"]["bill_change_rs"] == pytest.approx(0.728, abs=1e-3)       # slightly worse off before credit
    s = R4.load(public_safe=True)["meena"]
    assert s["withheld"] and "recorded_kw" not in s and "bill_baseline_rs" not in s and "devices" not in s


# --------------------------------------------------------------------------------------------- backend extensions
def test_asset_series_match_network_block(base_run):
    for a, v in base_run["network"]["assets"].items():
        s = base_run["series"]["asset_kw"][a]
        assert max(s["optimised"]) == pytest.approx(v["peak_kw"], abs=1e-3)
        assert max(s["unmanaged"]) == pytest.approx(v["base_peak_kw"], abs=1e-3)
        assert s["limit_kw"] == v["limit_kw"]
    assert base_run["series"]["asset_kw"]["SS-1"]["optimised"] == pytest.approx(base_run["series"]["site_import_optimised_kw"], abs=1e-3)


def test_stages_reconciliation_and_field_rules(base_run):
    st = base_run["stages"]
    assert len(st) == 7 and all(st[i]["ended_s"] <= st[i + 1]["ended_s"] for i in range(len(st) - 1))
    assert "joint LP" in st[2]["stage"] and st[-1]["stage"].startswith("result saved")
    assert base_run["reconciliation"]["all_passed"] and len(base_run["reconciliation"]["identities"]) == 9
    net = base_run["network"]
    r1 = {a["asset"] for a in base_run["field_alerts"] if a["rule"] == "R1"}
    assert r1 == set(net["overloaded"])
    for a in base_run["field_alerts"]:
        assert a["label"].startswith("Suggested inspection") and a["run_ref"] == base_run["run_id"]
    hb = base_run["customers"]["household_bills"]["ASSUMED_base"]
    assert hb["unchanged"] + hb["worse_off"] + hb["better_off"] == hb["homes_with_devices"] == 234
    assert hb["homes_without_flexible_devices"] == 408 - 234


def test_unmanaged_raises_no_alert_for_zero_flexibility(client):
    u = client.post("/api/run", json=EN.PRESETS["unmanaged"]).json()
    assert u["players"] == [] and u["reconciliation"]["all_passed"]
    assert {a["asset"] for a in u["field_alerts"] if a["rule"] == "R1"} == set(u["network"]["overloaded"])


def test_strategies_are_separate_joint_runs(client):
    s = client.post("/api/strategies", json=EN.PRESETS["base_mixed"]).json()
    S = s["strategies"]
    assert S["REF"]["players"] == [] and S["B"]["players"] == ["BESS-1"]
    assert "BESS-1" not in S["A"]["players"] and set(S["C"]["players"]) == set(S["A"]["players"]) | {"BESS-1"}
    assert len({v["run_id"] for v in S.values()}) == 4
    red = {k: v["summary"]["modelled_procurement_cost_reduction_rs"] for k, v in S.items()}
    assert s["interaction"]["value_rs"] == pytest.approx(red["C"] - red["A"] - red["B"] + red["REF"])
    assert s["reinforcement"]["status"] == "NOT_COMPUTED" and s["lifecycle"].startswith("NOT_COMPUTED")
    assert client.post("/api/strategies", json={"segments": {"water": {"capacity_share_pct": 150}}}).status_code == 422


# --------------------------------------------------------------------------------------------- static app
def test_static_app_served_and_safe(client):
    html = client.get("/").text
    for f in ("core.js", "adapters.js", "ops.js", "planner.js", "evidence.js", "app.css"):
        assert f"/app/{f}" in html and client.get(f"/app/{f}").status_code == 200
    assert client.get("/app/..%2Fserver.py").status_code == 404 and client.get("/app/index.py").status_code == 404
    assert client.get("/legacy").status_code == 200
    assert {p["status"] for p in client.get("/api/protocols").json()} >= {"SIMULATED METER", "MESSAGES GENERATED"}


def test_no_hardcoded_results_in_frontend():
    text = "".join(p.read_text(encoding="utf-8") for p in WEB.glob("*.js"))
    for n in ("1,776", "1,627", "5,076", "8,536", "184.8", "169.48", "195.36", "196.09", "93.3", "29.3", "1,879"):
        assert n not in text, n
    assert "/api/run" in text and "/api/dt4417" in text


# --------------------------------------------------------------------------------------------- browser end-to-end
@pytest.fixture(scope="module")
def live(ctx):
    pw = pytest.importorskip("playwright.sync_api")
    import uvicorn
    from suryasetu.experiments.fullsite import server
    server._state["ctx"] = ctx
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="error"))
    th = threading.Thread(target=srv.run, daemon=True); th.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.1)
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        yield f"http://127.0.0.1:{port}", b
        b.close()
    srv.should_exit = True


def _open(b, url, width=1360, ds="fullsite"):
    pg = b.new_page(viewport={"width": width, "height": 900})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto(url + "/")
    pg.evaluate(f"localStorage.setItem('ss:ds', '{ds}')")
    pg.goto(url + "/#ops/overview")
    pg.wait_for_function("window.SS && !SS.state.booting", timeout=60000)
    return pg, errs


def _f0(x):
    return f"{x:,.0f}"


def test_ui_values_equal_backend_and_contexts_separate(live, client):
    url, b = live
    pg, errs = _open(b, url)
    run = client.get(f"/api/runs/{pg.evaluate('SS.state.activeRun')}").json()
    e = run["energy"]
    tiles = pg.locator("#ovMetrics .metric .v").all_inner_texts()
    assert re.sub(r"\s", "", tiles[0]) == f"{_f0(e['evening_peak_unmanaged_kw'])}→{_f0(e['evening_peak_optimised_kw'])}kW"
    assert re.sub(r"\s", "", tiles[1]) == f"{_f0(e['day_peak_unmanaged_kw'])}→{_f0(e['day_peak_optimised_kw'])}kW"
    assert re.sub(r"\s", "", tiles[3]) == f"{_f0(e['evening_energy_removed_kwh'])}kWh"
    body = pg.inner_text("main")
    assert "Full-site" in pg.inner_text("header") and "Meena" not in body
    pg.evaluate("location.hash='ops/customer'"); time.sleep(0.5)
    assert "Meena" not in pg.inner_text("main") and "No persona here" in pg.inner_text("main")
    # switch to the original replay
    pg.select_option("#dsSel", "dt4417"); time.sleep(0.5)
    assert "Meena" in pg.inner_text("main") and "408" not in pg.inner_text("#ops-customer .phone")
    pg.evaluate("location.hash='ops/overview'"); time.sleep(0.5)
    v = client.get("/api/dt4417").json()
    tiles = pg.locator("#ovMetrics .metric .v").all_inner_texts()
    assert re.sub(r"\s", "", tiles[0]) == f"{_f0(v['scenarios']['baseline']['evening_peak_kw'])}→{_f0(v['scenarios']['suryasetu']['evening_peak_kw'])}kW"
    facts = pg.inner_text(".facts")
    assert "251" in facts and "408" not in facts and "RECORDED RUN" in pg.inner_text("#dsChip")
    assert not errs, errs


def test_ui_custom_configuration_reaches_backend(live, client):
    url, b = live
    pg, errs = _open(b, url)
    pg.evaluate("location.hash='plan/config'"); time.sleep(0.5)
    num = pg.locator("#segCards input[type=number]").first
    num.fill("30"); num.dispatch_event("change")
    pg.evaluate("location.hash='plan/run'"); time.sleep(0.3)
    pg.click("#runBtn")
    pg.wait_for_function("location.hash === '#plan/results'", timeout=60000); time.sleep(0.5)
    rid = pg.evaluate("SS.state.activeRun")
    out = client.get(f"/api/runs/{rid}").json()
    assert out["config"]["segments"]["residential"]["participation_pct"] == 30
    assert out["segments"]["residential"]["participation"]["enrolled_homes"] == round(0.3 * 234)
    assert rid in pg.inner_text("#plan-results")
    pg.evaluate("location.hash='plan/compare'"); time.sleep(0.5)
    assert len(pg.locator("#runList input").all()) >= 3                         # new run can be compared
    assert not errs, errs


def test_ui_mobile_no_horizontal_scroll(live):
    url, b = live
    for ds in ("fullsite", "dt4417"):
        pg, errs = _open(b, url, width=390, ds=ds)
        for h in ("ops/overview", "ops/transformer", "ops/customer", "ops/discom", "ops/field", "plan/config",
                  "plan/run", "plan/results", "ev/data", "ev/verification"):
            pg.evaluate(f"location.hash='{h}'"); time.sleep(0.4)
            assert pg.evaluate("document.documentElement.scrollWidth") <= 391, (ds, h)
        assert not errs, errs
