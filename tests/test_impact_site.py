"""Impact & Performance and original-pitch reconciliation: canonical backend views, accounting identities, carbon
methods, the unmodified deck, dataset separation, white theme, and a browser check of the impact pages."""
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
from suryasetu.experiments.fullsite import impact as IM
from suryasetu.experiments.fullsite import pitch as PI

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web" / "suryasetu"
DECK_SHA = "ec5824dc3e1626698c1dd362dc9952aa4242c1088e18dea513281bcdb62dcd69"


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
def run(client):
    return client.post("/api/run", json=EN.PRESETS["base_mixed"]).json()


@pytest.fixture(scope="module")
def fs(client, run):
    return client.get(f"/api/impact?dataset=fullsite&run={run['run_id']}").json()


# ------------------------------------------------------------------------------------------------- energy
def test_fullsite_energy_reconciles(fs, run):
    e, s = fs["energy"], run["series"]
    assert e["import_unmanaged_kwh"] == pytest.approx(sum(s["site_import_unmanaged_kw"]) * 0.25)
    assert e["import_optimised_kwh"] - e["import_unmanaged_kwh"] == pytest.approx(e["net_change_kwh"], abs=1e-2)   # public series rounded
    r = e["reconciliation"]
    assert abs(r["segment_net_sum_minus_site_net"]) < 1e-2 and abs(r["segment_series_sum_minus_site_delta_max_kw"]) < 1e-2
    assert abs(r["segment_evening_net_minus_site"]) < 1e-2
    assert abs(e["site_window_flows"]["identity_residual"]) < 1e-9
    assert e["net_change_kwh"] == pytest.approx(58.1, abs=0.05) and e["classification"] == IM.SHIFT_RULE[1]
    assert e["storage_device_losses_kwh"] == pytest.approx(sum(e["losses_by_segment"].values()))
    for seg in e["by_segment"]:                                 # flow diagram balanced per segment
        out = sum(l["kwh"] for l in e["flow_links"] if l["dst"] == f"seg:{seg}")
        inn = sum(l["kwh"] for l in e["flow_links"] if l["src"] == f"seg:{seg}")
        assert out == pytest.approx(inn, abs=0.2)


def test_dt4417_energy_matches_recorded_mv():
    src = json.loads((ROOT / "results/p_demo.json").read_text(encoding="utf-8"))
    d = IM.dt4417("suryasetu")
    f = d["energy"]["site_window_flows"]
    assert f["evening"]["out_kwh"] == pytest.approx(src["mv"]["evening_kwh_shifted"], abs=0.02)      # 18-23 M&V window
    assert f["daytime"]["in_kwh"] == pytest.approx(src["mv"]["solar_hours_kwh_added"], abs=0.02)
    assert d["energy"]["net_change_kwh"] == pytest.approx(19.32, abs=0.01)
    assert sum(v["net_change_kwh"] for v in d["energy"]["by_segment"].values()) == pytest.approx(f["net_kwh"], abs=0.01)
    assert IM.dt4417("battery")["energy"]["flow_links"] == []          # device split not recorded -> not invented


# ------------------------------------------------------------------------------------------------- network
def test_network_peaks_distinct(fs):
    p = fs["network"]["peaks"]
    assert p["evening"]["change_kw"] < 0 < p["whole_day"]["change_kw"]       # evening falls, whole-day rises
    assert p["whole_day"]["after"] == pytest.approx(1879, abs=1) and fs["network"]["thermal"] == "NOT_MODELLED"
    assert fs["network"]["overload_kwh"] == pytest.approx([93.3, 29.3], abs=0.05)


# ------------------------------------------------------------------------------------------------- economics
def test_waterfalls_reconcile(fs, run):
    ec, q = run["economics"], run["economics"]["perspectives"]
    pw = fs["economics"]["procurement_waterfall"]
    assert pw[-1]["value"] == pytest.approx(ec["procurement_cost_optimised_rs"]) and pw[-2]["end"] == pytest.approx(pw[-1]["value"])
    w = {x["label"]: x for x in fs["economics"]["society_discom_waterfall"]}
    soc = next(x for k, x in w.items() if k.startswith("Society")); dis = next(x for k, x in w.items() if k.startswith("DISCOM"))
    assert soc["value"] == pytest.approx(q["society_resource_upper_bound_rs_day_eq"])
    assert dis["value"] == pytest.approx(q["discom_position_upper_bound_rs_day_eq"])
    steps = fs["economics"]["society_discom_waterfall"]
    i = steps.index(soc)
    assert steps[i - 1]["end"] == pytest.approx(soc["value"])          # deltas walk to the subtotal (wear not deducted)
    assert "wear" not in " ".join(x["label"].lower() for x in steps if x["kind"] == "delta")
    assert w["Facility programme cost"]["kind"] == "not_computed"
    assert fs["economics"]["operating_waterfall"][-1]["value"] == pytest.approx(q["operating_benefit_net_of_wear_rs"])
    assert fs["economics"]["annual"].startswith("NOT_COMPUTED")


def test_household_distribution_consistent(run):
    for t in run["customers"]["household_bills"].values():
        d = t["distribution"]
        assert sum(d["counts"]) == d["n"] == t["homes_with_devices"] == 234
        assert sum(d["counts"][:5]) == t["better_off"] and d["counts"][5] == t["unchanged"] and sum(d["counts"][6:]) == t["worse_off"]


# ------------------------------------------------------------------------------------------------- carbon
def test_carbon_methods(fs, run):
    c = fs["carbon"]
    assert c["average"]["change_kg"] == pytest.approx(run["emissions"]["tco2_change"] * 1000, abs=1e-3)
    assert c["average"]["change_kg"] == pytest.approx(41.3, abs=0.05) and c["average"]["direction"] == "INCREASE"
    assert "+41.3 kg CO₂/day using an average emissions factor. Marginal emissions impact: see the marginal estimate." in c["statement"]
    assert c["curtailment"].startswith("NOT_COMPUTED")
    from suryasetu import carbon_marginal as CM
    b0, x0 = np.asarray(run["series"]["site_import_unmanaged_kw"]), np.asarray(run["series"]["site_import_optimised_kw"])
    m = CM.shift_impact((x0 - b0) * 0.25)
    assert c["marginal"]["method"] == "MARGINAL_ESTIMATE" and "not average" in c["marginal"]["resolution"]
    assert c["marginal"]["change_kg"] == pytest.approx(m["short_run"]["t"] * 1000, abs=1e-6)
    assert c["marginal"]["range_kg"][0] <= c["marginal"]["change_kg"] <= c["marginal"]["range_kg"][1]
    if isinstance(c["time_specific"], dict):
        from suryasetu import gridfeeds as GF
        ef = GF.intensity_for(6, 20); b, x = np.asarray(run["series"]["site_import_unmanaged_kw"]), np.asarray(run["series"]["site_import_optimised_kw"])
        assert c["time_specific"]["change_kg"] == pytest.approx(float(((x - b) * 0.25 * ef).sum()), abs=1e-6)
        assert "not marginal" in c["time_specific"]["resolution"]


def test_dt4417_carbon_time_specific_matches_recording():
    c = IM.dt4417("suryasetu")["carbon"]
    assert c["time_specific"]["change_kg"] == pytest.approx(c["recorded_check_kg"], abs=0.02)
    assert c["time_specific"]["method"] == "TIME_SPECIFIC_GRID_FACTOR"


# ------------------------------------------------------------------------------------------------- pitch
def test_deck_unmodified_and_quotes_verbatim(client, run):
    assert PI.deck_sha256() == DECK_SHA
    p = client.get(f"/api/pitch?run={run['run_id']}").json()
    assert p["deck"]["sha256"] == DECK_SHA and all(q["found"] for q in p["quote_check"]) and len(p["quote_check"]) >= 30
    d = p["derived"]
    assert (d["theoretical_flex_kw"], round(d["energy_kwh_day"], 2), round(d["energy_kwh_year"]), round(d["gross_rs_year"]),
            round(d["net_rs_year"]), round(d["payback_months"], 1), d["peak_cut_pct"]) == (45, 110.25, 33075, 165375, 153375, 9.4, -25)
    n = p["derived_national"]
    assert (n["flex_gw"], round(n["shift_twh"], 2), round(n["value_cr"], 2), round(n["co2_mt"], 2)) == (4.5, 3.31, 1653.75, 3.04)


def test_claims_matrix_rules(client, run):
    p = client.get(f"/api/pitch?run={run['run_id']}").json()
    C = {c["claim"][:12]: c for c in p["claims"]}
    assert len(p["claims"]) == 12 and all(c["status"] in PI.STATUS for c in p["claims"])
    assert not any(c["status"] == "VERIFIED WITHIN MODEL" for c in p["claims"])          # similar numbers never verify
    assert not any("Field validated" in c["evidence_type"] for c in p["claims"])
    assert C["~9-month pay"]["status"] == "NOT COMPUTED" and C["~3 Mt CO₂/yr"]["status"] == "DIFFERENT FROM ORIGINAL"
    L = p["layers"]
    assert L["dt4417"]["homes"] == 251 and L["fullsite"]["homes"] == 408 and L["fullsite"]["run_id"] == run["run_id"]


# ------------------------------------------------------------------------------------------------- separation, theme
def test_impact_datasets_separate(client, fs):
    dt = json.dumps(client.get("/api/impact?dataset=dt4417").json())
    for tok in ('"SS-1"', "HOS-1", "BESS-1", "FDR-01"):
        assert tok not in dt, tok
    js = json.dumps(fs)
    for tok in ("4417", "Meena", "BR24"):
        assert tok not in js, tok
    assert client.get("/api/impact?dataset=both").status_code == 422
    assert client.get("/api/impact?dataset=dt4417&scen=baseline").status_code == 422


def test_white_theme_and_no_hardcoded_results():
    css = (WEB / "app.css").read_text(encoding="utf-8")
    assert "--bg:#FFFFFF" in css and "color-scheme:light" in css and "prefers-color-scheme: dark" not in css
    for tok in ("#176B45", "#E98A2B", "#3279B8", "#BE3E3E"):
        assert tok in css
    js = "".join(p.read_text(encoding="utf-8") for p in WEB.glob("*.js"))
    for tok in ("#121519", "#1b2026", "#4ea1ff", "#f29b38"):              # dark theme remnants
        assert tok not in js and tok not in css
    for n in ("41.3", "5,076", "1,65,375", "153,375", "1,879", "4,368", "7,556", "98.9"):
        assert n not in js, n


# ------------------------------------------------------------------------------------------------- browser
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


def _open(b, url, width, ds, dark=False):
    ctx = b.new_context(viewport={"width": width, "height": 900}, color_scheme="dark" if dark else "light")
    pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto(url + "/"); pg.evaluate(f"localStorage.setItem('ss:ds', '{ds}')"); pg.goto(url + "/#impact/energy")
    pg.wait_for_function("window.SS && !SS.state.booting", timeout=60000)
    return pg, errs


def test_ui_impact_pages_match_backend_and_stay_white(live, client):
    url, b = live
    pg, errs = _open(b, url, 1360, "fullsite", dark=True)               # OS dark mode must not darken the site
    pg.wait_for_selector(".big-claim", timeout=30000)
    assert pg.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(255, 255, 255)"
    rid = pg.evaluate("SS.state.activeRun")
    fs = client.get(f"/api/impact?dataset=fullsite&run={rid}").json()
    vals = [re.sub(r"\s", "", v) for v in pg.locator(".metric .v").all_inner_texts()]
    assert f"{fs['energy']['shifted_kwh']:,.0f}kWh" in vals and f"+{fs['energy']['net_change_kwh']:.1f}kWh" in vals
    for page in ("network", "economic", "customer", "carbon", "pitch"):
        pg.evaluate(f"location.hash='impact/{page}'"); pg.wait_for_function("!document.querySelector('#impact-%s .spinner')" % page, timeout=60000)
        time.sleep(0.3)
    assert "+41.3 kg CO₂/day using an average emissions factor" in client.get(f"/api/impact?dataset=fullsite&run={rid}").json()["carbon"]["statement"]
    pg.evaluate("location.hash='impact/carbon'"); time.sleep(0.6)
    assert f"{fs['carbon']['average']['change_kg']:+.1f} kg CO₂/day" in pg.inner_text("#impact-carbon")
    pg.evaluate("location.hash='impact/pitch'"); time.sleep(1.0)
    t = pg.inner_text("#impact-pitch")
    assert "NOT A VALIDATED COMMERCIAL RESULT" in t and "not demonstrated deployment" in t and "DIFFERENT FROM ORIGINAL" in t
    pg.select_option("#dsSel", "dt4417"); pg.evaluate("location.hash='impact/energy'"); time.sleep(1.0)
    e = pg.inner_text("#impact-energy")
    assert "DT #4417" in e and "SS-1" not in e
    assert not errs, errs


def test_ui_impact_mobile(live):
    url, b = live
    for ds in ("fullsite", "dt4417"):
        pg, errs = _open(b, url, 390, ds)
        for h in ("energy", "network", "economic", "customer", "carbon", "pitch"):
            pg.evaluate(f"location.hash='impact/{h}'"); time.sleep(0.8)
            assert pg.evaluate("document.documentElement.scrollWidth") <= 391, (ds, h)
        assert not errs, errs
