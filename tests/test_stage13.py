"""Stage 13: feasibility-first mode, customer decisions, energy accounting, household rewards and the judge journey."""
import copy
import json
import socket
import subprocess
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from suryasetu.experiments.fullsite import engine as EN
from suryasetu.experiments.remarket import ledger as L
from suryasetu.experiments.stage13 import diagnose as DG
from suryasetu.experiments.stage13 import household as HH

ROOT = Path(__file__).resolve().parents[1]
HHD = HH.HOUSEHOLD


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


def _cfg(**kw):
    c = copy.deepcopy(HH.DEMO)
    c.update(kw)
    return c


@pytest.fixture(scope="module")
def feasible(ctx):
    return EN.run(ctx, HH.DEMO)


@pytest.fixture(scope="module")
def accepted(ctx):
    c = HH.with_decisions(HH.DEMO, {"pump": dict(decision="accept"), "ac": dict(decision="accept")})
    return c, EN.run(ctx, c), L.solve_raw(ctx, c)


@pytest.fixture(scope="module")
def declined(ctx):
    c = HH.with_decisions(HH.DEMO, {"pump": dict(decision="decline"), "ac": dict(decision="decline")})
    return c, EN.run(ctx, c), L.solve_raw(ctx, c)


def _hh(raw):
    return {c["kind"]: c for c in raw["res"]["comps"] if c["player"] == HHD["dt"] and c.get("home") == HHD["home"]}


# ---------------------------------------------------------------- backward compatibility
def test_earlier_run_ids_and_default_mode_unchanged(ctx):
    assert EN.config_hash(EN.validate(EN.PRESETS["base_mixed"])) == "482bb8275807a2ff"
    assert "mode" not in EN.validate(EN.PRESETS["base_mixed"])
    o = EN.run(ctx, EN.PRESETS["base_mixed"])
    assert "plan" not in o and abs(o["network"]["total_overload_kwh"] - 29.3478) < 1e-3


def test_historical_results_untouched():
    out = subprocess.run(["git", "status", "--porcelain", "results/", "docs/original_pitch"], cwd=ROOT,
                         capture_output=True, text=True).stdout.splitlines()
    changed = [l for l in out if not l.startswith("??")]          # tracked historical outputs: none modified/deleted
    assert changed == []
    diff = subprocess.run(["git", "diff", "--stat", "HEAD", "--", "suryasetu/experiments/stage11e",
                           "suryasetu/city_opt.py", "suryasetu/feeder_opt.py"], cwd=ROOT, capture_output=True,
                          text=True).stdout
    assert diff.strip() == ""


# ---------------------------------------------------------------- feasibility
def test_feasible_plan_has_zero_overload_and_all_checks(feasible, ctx):
    p = feasible["plan"]
    assert p["status"] == "FEASIBLE" and p["approved_operating_schedule"]
    assert all(c["passed"] for c in p["checks"]) and len(p["checks"]) == 10
    assert p["network"]["assets_checked"] == len(ctx.lims) and p["network"]["intervals_checked"] == 96
    assert p["network"]["max_excess_kw"] <= 1e-3 and p["network"]["total_overload_kwh"] == 0


def test_infeasible_reported_honestly(ctx):
    c = _cfg()
    c["segments"]["residential"]["participation_pct"] = 40
    p = EN.run(ctx, c)["plan"]
    assert p["status"] == "NO FEASIBLE PLAN" and not p["approved_operating_schedule"]
    assert p["diagnostic"]["label"].startswith("DIAGNOSTIC")
    a = p["diagnostic"]["assets"][0]
    assert a["asset"] == "FDR-01" and a["overload_kwh"] > 1 and not a["bess_downstream"]
    assert next(x for x in p["checks"] if x["check"].startswith("8"))["passed"] is False


def test_participation_threshold_is_88(ctx):
    base = EN.validate(HH.DEMO)
    assert DG.min_violation(ctx, DG._with(base, 88)) <= 1e-3
    assert DG.min_violation(ctx, DG._with(base, 87)) > 0.1
    d = json.loads((ROOT / "results/stage13/feasibility_diagnostic.json").read_text(encoding="utf-8"))
    assert d["residential_participation_threshold_pct"] == 88 and d["classification"]["code"] == "B"


def test_no_demand_shed_and_energy_accounting(feasible):
    p = feasible["plan"]
    ea = p["energy_accounting"]
    assert next(x for x in p["checks"] if x["check"].startswith("1"))["passed"]          # non-scheduled loads unchanged
    assert next(x for x in p["checks"] if x["check"].startswith("3"))["passed"]          # pumps / EVs not short
    assert next(x for x in p["checks"] if x["check"].startswith("9"))["passed"]          # no duplicate operation
    assert ea["net_daily_change_kwh"] >= -1e-6
    assert ea["net_daily_change_kwh"] <= 0.75 + feasible["config"]["energy_allowance_kwh"] + 1e-3
    bess_net = ea["by_kind"].get("battery", {}).get("net_kwh", 0.0)
    assert abs(ea["device_net_change_kwh"] + bess_net - ea["net_daily_change_kwh"]) < 1e-6
    assert bess_net >= ea["device_and_store_losses_kwh"]["bess_round_trip_kwh"] - 1e-6 >= -1e-6
    assert feasible["reconciliation"]["all_passed"]


def test_zero_participation_reproduces_unmanaged(ctx):
    c = _cfg()
    for k, v in c["segments"].items():
        for kk in v:
            if kk != "devices":
                v[kk] = 0 if k != "pv" else 100
    o = EN.run(ctx, c)
    s = o["series"]
    assert np.allclose(s["site_import_unmanaged_kw"], s["site_import_optimised_kw"])
    assert o["players"] == [] and o["plan"]["energy_accounting"]["net_daily_change_kwh"] == 0


# ---------------------------------------------------------------- customer decisions
def test_accept_changes_the_backend_scenario(accepted, declined, feasible):
    ca, oa, ra = accepted
    cd, od, rd = declined
    assert EN.config_hash(EN.validate(ca)) != EN.config_hash(EN.validate(HH.DEMO))
    hha, hhd = _hh(ra), _hh(rd)
    assert set(hha) == {"ac", "pump"} and hhd == {}
    pump = hha["pump"]
    assert float((pump["base"] - pump["p"])[72:92].sum() * 0.25) > 0.3                  # evening pump energy moved
    assert oa["plan"]["status"] == "FEASIBLE"
    dec = oa["segments"]["residential"]["participation"]["customer_decisions"]
    assert {d["kind"]: d["scheduled_by_optimiser"] for d in dec} == {"ac": True, "pump": True}


def test_decline_keeps_normal_schedule(ctx, declined):
    _c, o, raw = declined
    assert _hh(raw) == {}
    devs = HH.devices_of(ctx)
    leaf = np.asarray(raw["res"]["leaf"][f"{HHD['dt']}-HOMES"])
    base = np.asarray(raw["base"]["leaf"][f"{HHD['dt']}-HOMES"])
    assert o["plan"]["status"] == "FEASIBLE" and len(devs) == 2
    # her devices are part of the fixed (unscheduled) load: same in the unmanaged and the optimised leaf
    comps = [c for c in raw["res"]["comps"] if c["leaf"] == f"{HHD['dt']}-HOMES"]
    fixed_res = leaf - sum(c["p"] for c in comps)
    fixed_base = base - sum(c["base"] for c in comps)
    assert np.allclose(fixed_res, fixed_base)          # her declined devices sit in the unchanged (fixed) load


def test_no_response_is_not_counted(ctx):
    c = HH.with_decisions(HH.DEMO, {"pump": dict(decision="no_response")})
    raw = L.solve_raw(ctx, c)
    assert "pump" not in _hh(raw)


@pytest.mark.parametrize("win", [[48, 60], [0, 16], [64, 80]])
def test_other_window_restricts_shifted_operation(ctx, win):
    c = HH.with_decisions(HH.DEMO, {"pump": dict(decision="other_window", window=win)})
    raw = L.solve_raw(ctx, c)
    p = _hh(raw)["pump"]
    extra = np.clip(p["p"] - p["base"], 0, None)
    outside = np.r_[0:win[0], win[1]:96]
    assert float(extra[outside].max()) <= 1e-6
    assert float(p["p"].sum()) >= float(p["base"].sum()) - 1e-6          # water still pumped


def test_other_window_requires_feasibility_mode():
    c = HH.with_decisions(HH.DEMO, {"pump": dict(decision="other_window", window=[48, 60])})
    c.pop("mode")
    with pytest.raises(EN.ConfigError):
        EN.validate(c)


@pytest.mark.parametrize("scale,expect", [(105, "NO FEASIBLE PLAN"), (107, "FEASIBLE"), (95, "NO FEASIBLE PLAN")])
def test_network_scaling_with_feasibility_mode(ctx, scale, expect):
    c = copy.deepcopy(EN.PRESETS["base_mixed"])
    c.update(mode="feasibility_first", network=dict(limit_scale_pct=scale, scope="FDR-01"))
    o = EN.run(ctx, c)
    p = o["plan"]
    assert p["status"] == expect
    assert abs(p["network"]["total_overload_kwh"] - o["network"]["total_overload_kwh"]) < 1e-2
    assert abs(p["network"]["total_overload_kwh"] - (p["min_violation_kwh"] or 0)) < 1e-2
    assert p["network_limits"].startswith("ASSUMED UPGRADE")


def test_decision_validation():
    bad = [dict(dt="DT-09", home=1, kind="pump", decision="accept"),
           dict(dt="DT-02", home=48, kind="ac", decision="other_window", window=[40, 50]),
           dict(dt="DT-02", home=48, kind="pump", decision="maybe")]
    for b in bad:
        with pytest.raises(EN.ConfigError):
            EN.validate(_cfg(customer_decisions=[b]))
    with pytest.raises(EN.ConfigError):
        EN.validate(_cfg(mode="free_lunch"))


# ---------------------------------------------------------------- non-delivery
def test_non_delivery_late_and_double_operation(ctx, accepted):
    _c, _o, raw = accepted
    sc = {s["code"]: s for s in L.scenarios(raw)}
    rec = L.site_import(raw, L.leaves_with(raw, lambda d: d["delta"]))
    fail = L.site_import(raw, L.leaves_with(raw, sc["ACCEPT_FAIL"]["deliver"]))
    r0 = L.site_import(raw, L.leaves_with(raw, sc["R0"]["deliver"]))
    assert np.allclose(fail, r0)                                                        # non-delivery restores demand
    late = L.site_import(raw, L.leaves_with(raw, sc["LATER"]["deliver"]))
    res_add = sum(np.clip(d["delta"], 0, None).sum() for d in L.deltas(raw) if d["sector"] == "residential") * 0.25
    pos_late = sum(np.clip(d["delta"], 0, None)[92:96].sum() for d in L.deltas(raw) if d["sector"] == "residential") * 0.25
    assert float((late - rec)[92:96].sum() * 0.25) == pytest.approx(res_add - pos_late, rel=1e-6)  # lands 23:00-24:00
    assert float((late - rec)[:92].sum() * 0.25) == pytest.approx(-(res_add - pos_late), rel=1e-6)  # not earlier
    twice = L.site_import(raw, L.leaves_with(raw, sc["TWICE"]["deliver"]))
    res_rem = sum(np.clip(-d["delta"], 0, None).sum() for d in L.deltas(raw) if d["sector"] == "residential") * 0.25
    assert float((twice - rec).sum() * 0.25) == pytest.approx(res_rem, rel=1e-6)       # extra energy = not removed


# ---------------------------------------------------------------- API: one run drives everything
def test_one_run_id_drives_household_market_carbon_discom(client):
    d = client.get("/api/stage13/demo").json()
    cfg = HH.with_decisions(d["config"], {"pump": dict(decision="accept")})
    o = client.post("/api/run", json=cfg).json()
    rid = o["run_id"]
    h = client.get(f"/api/household?run={rid}").json()
    pr = client.get(f"/api/re/procurement?run={rid}").json()
    im = client.get(f"/api/impact?dataset=fullsite&run={rid}").json()
    dc = client.get(f"/api/discom?run={rid}&scen=R25").json()
    assert h["run_id"] == pr["run_id"] == dc["run_id"] == rid
    assert pr["reconciliation"]["case"]["passed"] and pr["reconciliation"]["items_reconcile"]
    assert pr["benefit"]["trading_profit"].startswith("NOT COMPUTED")
    car = im["carbon"]
    assert car["average"]["method"] == "AVERAGE_FACTOR" and "not marginal" in json.dumps(car["time_specific"])
    pump = next(x for x in h["devices"] if x["kind"] == "pump")
    assert pump["decision"] == "accept" and pump["scheduled_in_run"]
    assert h["other_household_load"]["status"] == "WITHHELD"
    o2 = client.post("/api/run", json=d["config"]).json()
    pr2 = client.get(f"/api/re/procurement?run={o2['run_id']}").json()
    assert pr2["run_id"] != rid and pr2["markets"]["case"]["dam_kwh"] != pr["markets"]["case"]["dam_kwh"]


def test_household_reward_follows_verified_delivery(client):
    d = client.get("/api/stage13/demo").json()
    acc = client.post("/api/run", json=HH.with_decisions(d["config"], {"pump": dict(decision="accept")})).json()
    dec = client.post("/api/run", json=HH.with_decisions(d["config"], {"pump": dict(decision="decline")})).json()
    ra = client.get(f"/api/household?run={acc['run_id']}&scen=R100").json()["reward"]
    rf = client.get(f"/api/household?run={acc['run_id']}&scen=ACCEPT_FAIL").json()["reward"]
    rm = client.get(f"/api/household?run={acc['run_id']}&scen=METER_FAIL").json()["reward"]
    rd = client.get(f"/api/household?run={dec['run_id']}&scen=R100").json()["reward"]
    assert ra["verified_evening_kwh"] > 0 and ra["reward_rs"] > 0
    assert rf["reward_rs"] == 0 and rm["reward_rs"] == 0 and rd["reward_rs"] == 0
    assert "not carbon credits" in ra["points"]


# ---------------------------------------------------------------- browser journey (desktop + mobile)
@pytest.fixture(scope="module")
def live(ctx):
    pw = pytest.importorskip("playwright.sync_api")
    import uvicorn
    from suryasetu.experiments.fullsite import server
    server._state["ctx"] = ctx
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.1)
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        yield f"http://127.0.0.1:{port}", b
        b.close()
    srv.should_exit = True


@pytest.mark.parametrize("width", [1360, 390])
def test_customer_journey_browser(live, width):
    url, b = live
    pg = b.new_page(viewport={"width": width, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(url + "/#customer/app")
    pg.wait_for_function("window.SS && !SS.state.booting", timeout=120000)
    pg.wait_for_selector("#startDemo, [data-tab]", timeout=180000)
    if pg.query_selector("#startDemo"):
        pg.click("#startDemo")
    pg.wait_for_function("SS.activeRun() && SS.activeRun().config.mode==='feasibility_first'", timeout=180000)
    pg.wait_for_selector("[data-tab=rec]", timeout=180000)
    pg.click("[data-tab=rec]")
    pg.wait_for_selector("[data-dec=accept][data-k=pump]", timeout=180000)
    pg.click("[data-dec=accept][data-k=pump]")
    pg.wait_for_function("(SS.activeRun().config.customer_decisions||[]).some(d=>d.kind==='pump'&&d.decision==='accept')",
                         timeout=180000)
    rid = pg.evaluate("SS.activeRun().run_id")
    pg.evaluate("location.hash='customer/plan'")
    pg.wait_for_function("document.body.innerText.includes('FEASIBLE')", timeout=120000)
    assert pg.evaluate("document.documentElement.scrollWidth") <= width + 1
    assert pg.evaluate("SS.activeRun().run_id") == rid
    assert not errs, errs
