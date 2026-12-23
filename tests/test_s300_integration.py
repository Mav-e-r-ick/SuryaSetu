"""
Surya300 integration tests (data provider, network, solar and demand, industrial, flexibility, financial, application).

They need the Surya300 package: set SURYASETU_DATA_ROOT to the folder that contains manifest.json and
S300-28-balanced/. Without it every test here is skipped with the reason (the rest of the suite is unaffected).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import time
from pathlib import Path

import numpy as np
import pytest

from suryasetu.s300 import provider as PR

try:
    _P = PR.get()
    _SKIP = None
except PR.DataUnavailable as e:  # pragma: no cover - depends on the machine
    _P, _SKIP = None, str(e)

pytestmark = pytest.mark.skipif(_P is None, reason=f"Surya300 package not available: {_SKIP}")

if _P is not None:
    from fastapi.testclient import TestClient
    from suryasetu.s300 import batch as BT, dayahead as DA, engine as EN, service as SV
    from suryasetu.v3.server import app

    CLIENT = TestClient(app)


@pytest.fixture(scope="module")
def ref():
    return SV.compute({})


# ------------------------------------------------------------------------------------------------ data provider
def test_database_path_and_read_only():
    assert (Path(_P.root) / "S300-28-balanced" / "suryasetu.duckdb") == _P.dir / "suryasetu.duckdb"
    with pytest.raises(Exception):
        _P.cur().execute("create table x(a int)")              # read-only connection refuses writes


def test_data_version_manifest_and_validation():
    st = PR.status()
    assert st["available"] and st["run_id"] == "S300-28-balanced" and st["package_version"] == "1.0"
    assert st["validation"]["rows"] == 806400 and st["validation"]["tests"] == "passed"
    assert st["checks"]["assertions"]["sites"] == 300
    _P.start_verification()
    for _ in range(300):
        if _P._verify["state"] not in ("running", "not started"):
            break
        time.sleep(.2)
    assert _P._verify["state"] == "verified", _P._verify


def test_all_300_sites_and_categories():
    s = _P.sites()
    assert len(s) == 300 and s.site_id.is_unique and s.meter_id.is_unique
    assert s.category.value_counts().to_dict() == {"Home": 280, "Mall": 10, "Office": 9, "Fertiliser": 1}
    assert list(s.site_id[:2]) == ["SITE-001", "SITE-002"] and s.site_id.iloc[-1] == "SITE-300"


def test_112_solar_installations():
    s = _P.sites()
    assert int((s.dc_kwp > 0).sum()) == 112
    assert abs(s.dc_kwp.sum() - 18059.5) < 1e-6


def test_28_day_interval_count_and_period():
    assert _P.rows("select count(*) from meter_intervals")[0][0] == 806400
    d = _P.dates()
    assert len(d) == 28 and d[0] == "2026-03-02" and d[-1] == "2026-03-29"


def test_duckdb_and_parquet_retrieval_agree():
    import duckdb
    q = f"select count(*), sum(load_kw) from read_parquet('{(_P.dir / 'meter_intervals.parquet').as_posix()}') where site_id='SITE-001'"
    pq = duckdb.connect().execute(q).fetchone()
    db = _P.rows("select count(*), sum(load_kw) from meter_intervals where site_id='SITE-001'")[0]
    assert pq[0] == db[0] == 2688 and abs(pq[1] - db[1]) < 1e-6


def test_site_day_query_is_filtered_96_rows():
    d = _P.site_day("SITE-281", "2026-03-26")
    assert len(d) == 96 and str(d.ts.iloc[0])[:16] == "2026-03-26 00:00" and d.verified_kw.isna().all()
    with pytest.raises(ValueError):
        _P.site_day("SITE-281", "2026-04-01")


def test_stable_ids_and_provenance():
    assert set(_P.df("select distinct provenance from site_master").provenance) == {"SYNTHETIC"}
    assert set(_P.df("select distinct provenance from meter_intervals").provenance) == {"SIMULATED"}
    assert set(_P.network().node_id) >= {"GRID-001", "SS-001", "SS-002", "SS-003", "FDR-011", "BANK-024"}
    assert "No measured" in SV.PROV["measured"]


def test_missing_package_reports_clearly(tmp_path, monkeypatch):
    monkeypatch.setenv("SURYASETU_DATA_ROOT", str(tmp_path))
    with pytest.raises(PR.DataUnavailable) as e:
        PR.resolve_root()
    assert "not found" in str(e.value) and str(tmp_path) in str(e.value)
    (tmp_path / "manifest.json").write_text("[]", encoding="utf-8")
    (tmp_path / "S300-28-balanced").mkdir()
    with pytest.raises(PR.DataUnavailable) as e:
        PR.Surya300Provider(tmp_path)
    assert "incomplete" in str(e.value) and "suryasetu.duckdb" in str(e.value)


def test_relative_data_root(monkeypatch):
    rel = os.path.relpath(_P.root, PR.REPO)
    monkeypatch.setenv("SURYASETU_DATA_ROOT", rel)
    monkeypatch.chdir(PR.REPO)
    assert PR.resolve_root() == Path(_P.root).resolve()


# ------------------------------------------------------------------------------------------------ engine = stored run
def test_engine_reproduces_stored_run_exactly(ref):
    assert np.abs(_P.stored("meter_intervals", "grid_kw") - ref.site["p1"]).max() == 0
    assert np.abs(_P.stored("meter_intervals", "coordinated_kw") - ref.site["coord"]).max() == 0
    assert np.abs(_P.stored("flexibility", "delivered_kw") - ref.site["delivered"]).max() == 0
    st = _P.table("economics")
    m = ref.econ.merge(st, on=["scenario", "party"], suffixes=("", "_s"))
    assert len(m) == 909 and (m.net - m.net_s).abs().max() < 1e-9 and (m.npv - m.npv_s).abs().max() < 1e-6


def test_engine_reproduces_all_36_stored_batch_rows():
    M = SV.model()
    for which, plant in (("all", True), ("SITE-300", False)):
        sb = _P.stored_batch(which)
        for row in sb["comparison"].to_dict("records"):
            run = EN.execute(M, EN.Params.parse(dict(mode=row["mode"], scenario=row["scenario"], plant=plant), _P))
            for k in ("scheduled_kwh", "delivered_kwh", "recovery_kwh", "base_kw", "plan_kw", "peak_change_kw"):
                assert abs(run.summary[k] - row[k]) < 1e-6, (row["run_id"], k)
            assert run.summary["alerts"] == row["alerts"] and run.summary["status"] == row["status"]


# ------------------------------------------------------------------------------------------------ network
def test_site_to_bank_to_feeder_to_station_mapping(ref):
    s, net = _P.sites(), _P.network().set_index("node_id")
    for r in s.itertuples():
        assert net.parent_id[r.bank_id] == r.feeder_id and net.parent_id[r.feeder_id] == r.substation_id
        assert net.parent_id[r.substation_id] == "GRID-001"
    assert (s.groupby("bank_id").size().loc[[f"BANK-{i:03}" for i in range(1, 11)]] == 28).all()
    assert s[s.category == "Fertiliser"].bank_id.item() == "BANK-024"


def test_interval_aggregation_reconciles_with_losses(ref):
    nd = _P.df("select node_id, coordinated_kw, baseline_kw, loss_kw from node_intervals order by ts, node_id")
    ids = sorted(ref.node_ids)
    for c in ("coordinated_kw", "baseline_kw", "loss_kw"):
        a = ref.node[c][:, [ref.node_ids.index(i) for i in ids]]
        assert np.abs(a - nd[c].to_numpy().reshape(-1, 39)).max() < 1e-9
    g = ref.node_ids.index("GRID-001")
    assert np.allclose(ref.node["coordinated_kw"][:, g], ref.site["p1"].sum(1) + ref.node["loss_kw"].sum(1))


def test_capacity_checks_and_coincident_peak(ref):
    rt = ref.ratings.set_index("node_id")
    assert not rt.violation.any() and (rt.max_loading <= 1).all()
    net = _P.network().set_index("node_id")
    assert np.allclose(rt.peak_reduction_kw, net.peak_reduction_kw.reindex(rt.index), atol=1e-9)
    assert abs(rt.loc["GRID-001", "peak_reduction_kw"] - 674.9009893669427) < 1e-9
    # coincident: the grid peak is not the sum of bank peaks
    assert rt.loc["GRID-001", "baseline_peak_kw"] < rt.filter(like="BANK", axis=0).baseline_peak_kw.sum()


def test_loss_assumptions_are_package_values():
    assert _P.config["loss"] == [0.015, 0.01, 0.005]
    M = SV.model()
    assert [round(l[3], 4) for l in M.levels] == [0.015, 0.01, 0.005, 0.003]


def test_thermal_proxy_matches_stored_screen(ref):
    ts = _P.df("select coordinated_proxy_c from thermal_screen where node_id='BANK-008' order by ts").coordinated_proxy_c.to_numpy()
    i = ref.node_ids.index("BANK-008")
    t = EN.thermal_proxy(ref.node["loading"][:, [i]], _P.weather().temp_c.to_numpy())[:, 0]
    assert np.abs(t - ts).max() < 1e-9


# ------------------------------------------------------------------------------------------------ solar and demand
def test_installed_capacity_and_inverter_clipping(ref):
    M = ref.model
    assert (ref.site["gen"] <= M.inv + 1e-9).all()
    j = M.pos["SITE-281"]
    assert M.S.dc_kwp.iloc[j] == 900 and M.inv[j] == 750


def test_import_export_balance(ref):
    S, M = ref.site, ref.model
    lhs = S["p1"] + S["gen"] - S["cur"] + S["dis"]
    assert np.allclose(lhs, S["coord"] + S["ch"])
    assert (S["p1"] >= -M.export_limit - 1e-9).all()


def test_timezone_and_interval_start():
    d = SV.site_day(SV.compute({}), "SITE-001", "2026-03-28")
    assert d["ts"][0] == "00:00" and d["ts"][-1] == "23:45" and "IST" in d["forecast_issue"]


def test_historical_replay_is_labelled_as_replay():
    d = CLIENT.post("/api/s300/dayahead", json={"site_id": "SITE-001", "date": "2026-03-26"}).json()
    assert d["mode"] == "historical replay" and "Not a forecast for tomorrow" in d["label"]


def test_future_day_ahead_is_labelled_scenario():
    tomorrow = str(dt.date.today() + dt.timedelta(days=2))
    d = CLIENT.post("/api/s300/dayahead", json={"site_id": "SITE-001", "date": tomorrow, "weather": "none"}).json()
    assert d["mode"] == "day-ahead scenario" and "Not field-validated" in d["label"]
    assert d["weather"]["kind"] == "scenario" and "not a weather forecast" in d["weather"]["label"]
    assert max(d["pv50"]) <= d["site"]["inverter_kw"] + 1e-9
    assert {x["case"].split(" (")[0] for x in d["stress"]} >= {"Battery unavailable", "Equipment unavailable", "Customer override"}
    assert d["recommendation"]["needs_customer_approval"] is True


def test_past_date_outside_period_is_rejected():
    r = CLIENT.post("/api/s300/dayahead", json={"site_id": "SITE-001", "date": "2026-05-01"})
    assert r.status_code == 422 and "replay period" in r.json()["detail"]


# ------------------------------------------------------------------------------------------------ industrial
def test_plant_outputs_and_material_balance(ref):
    p = SV.plant(ref, "2026-03-28")
    assert p["production"]["nh3_t_day"] == 1224 and p["production"]["urea_t_day"] == 2160
    b = p["balance"]
    assert abs(b["nh3_produced_t"] - b["nh3_consumed_t"]) < 1e-6
    assert abs(b["co2_feed_t"] - (b["co2_recovered_t"] + b["co2_makeup_t"])) < 1e-6
    assert abs(b["reaction_water_t"] - 2160 * 18 / 60) < 1e-6


def test_energy_and_steam_balance(ref):
    pb = ref.process
    assert np.allclose(pb.gas_feed_gj + pb.gas_fuel_gj, pb.nh3_t * 32)
    assert np.allclose(pb.recovered_gj - pb.steam_use_gj, pb.other_heat_gj)
    assert np.allclose(pb.steam_t, pb.urea_t * 0.785)


def test_critical_process_protected_only_packing_moves(ref):
    M = ref.model
    eq = _P.equipment("SITE-300")
    assert eq[eq.eligible].equipment.tolist() == ["Packing"] and eq[eq.eligible].rated_kw.item() == 400
    assert (ref.process.nh3_kw == 4233).all() and (ref.process.urea_kw == 6300).all() and (ref.process.utilities_kw == 800).all()
    j = M.pos["SITE-300"]
    moved = ref.site["delivered"][:, j]
    assert set(np.unique(moved)) <= {0.0, 400.0}


def test_packing_schedule_inventory_and_dispatch(ref):
    c = ref.process_check
    assert c["buffers_within_0_1000"] and c["day_end_bulk_500"] and c["dispatch_met"]
    assert np.allclose(ref.process.dispatch_t, 22.5)
    stored = _P.df("select bulk_t, finished_t from process_balance order by ts")
    assert np.allclose(ref.process.bulk_t, stored.bulk_t) and np.allclose(ref.process.finished_t, stored.finished_t)


# ------------------------------------------------------------------------------------------------ flexibility
def test_funnel_stages_and_never_summed(ref):
    s = ref.summary
    assert s["theoretical_kwh"] >= s["approved_kwh"] >= s["selected_kwh"] >= s["scheduled_kwh"] >= s["delivered_kwh"]
    assert abs(s["delivered_kwh"] - 44111.1) < 1e-6 and abs(s["scheduled_kwh"] - 44694.9) < 1e-6
    d = CLIENT.get("/api/s300/discom").json()
    assert d["funnel"][-1]["stage"] == "Verified" and d["funnel"][-1]["kwh"] is None


def test_recovered_energy_equals_deferred_per_day(ref):
    M = ref.model
    a = ref.site["delivered"].reshape(M.days, 96, M.N).sum(1)
    b = ref.site["rebound"].reshape(M.days, 96, M.N).sum(1)
    assert np.allclose(a, b)


def test_virtual_battery_metrics_match_stored_view(ref):
    vb = _P.table("virtual_battery").set_index("node_id")
    for n in ("BANK-008", "FDR-002", "SS-002", "GRID-001"):
        m = SV.vb_metrics(ref, n)
        assert abs(m["deferred_kwh"] - vb.shifted_kwh[n]) < .01 and abs(m["recovered_kwh"] - vb.recovered_kwh[n]) < .01
        assert abs(m["peak_change_kw"] - vb.peak_change_kw[n]) < .01


def test_site_opt_out_propagates_to_transformer_feeder_station_grid(ref):
    run = SV.compute({"opt_out": ["SITE-281"]})
    assert run.run_id != ref.run_id
    j = run.model.pos["SITE-281"]
    assert run.site["delivered"][:, j].sum() == 0 and ref.site["delivered"][:, j].sum() > 0
    a, b = run.ratings.set_index("node_id"), ref.ratings.set_index("node_id")
    for n in ("BANK-011", "FDR-003", "SS-002", "GRID-001"):
        assert a.shifted_kwh[n] < b.shifted_kwh[n]
    assert a.shifted_kwh["BANK-001"] == b.shifted_kwh["BANK-001"]      # unrelated bank unchanged


def test_plant_participation_matters_disproportionately():
    off = SV.compute({"plant": False})
    assert abs(off.summary["delivered_kwh"] - 28911.1) < 1e-6
    assert abs(off.summary["peak_change_kw"] - 261.55) < .01


# ------------------------------------------------------------------------------------------------ financial
def test_discom_net_loss_reproduced_not_hardcoded(ref):
    f = SV.finance(ref)
    assert abs(f["discom_explained"]["net_cash_28_days"] - (-45711.42)) < .01
    x = f["discom_explained"]
    assert abs(x["avoided_procurement"] + x["lost_energy_revenue"] + x["lost_demand_revenue"] + x["incentives_paid"]
               + x["programme_expenses"] - x["net_cash_28_days"]) < .02
    assert abs(x["break_even_additional_annual_inr"] - 660979.21) < .01
    # a different assumption changes the computed number (proof it is not a constant)
    g = SV.finance(SV.compute({"finance": {"incentive_inr_kwh": 0.0}}))
    assert g["discom_explained"]["net_cash_28_days"] > f["discom_explained"]["net_cash_28_days"]
    assert g["changed"]["incentive_inr_kwh"]["value"] == 0.0


def test_incentive_and_fee_transfers_and_no_double_counting(ref):
    L = SV.finance(ref)["ledger"]
    assert abs(L["incentives_paid_by_discom"] - L["incentives_received_by_participants"]) < 1e-6
    assert abs(L["fees_paid_by_participants"] - L["fees_received_by_aggregator"]) < 1e-6
    assert abs(L["transfer_residual"]) < 1e-6


def test_aggregator_revenue_and_consumer_savings(ref):
    a = SV.finance(ref)["accounts"]
    assert abs(a["SuryaSetu aggregator"]["fees"] - 34132) < 1e-6 and abs(a["SuryaSetu aggregator"]["net"] - 15932) < 1e-6
    assert a["Residential customers"]["energy_saving"] > 0 and a["Malls"]["net"] > 0


def test_avoided_procurement_value(ref):
    assert abs(SV.finance(ref)["ledger"]["economic_value"]["avoided_procurement"] - 211151.32) < .01


def test_negative_npv_and_undefined_irr(ref):
    d = SV.finance(ref)["accounts"]["DISCOM"]
    assert d["npv"] < 0 and d["irr"] is None and d["payback_years"] is None
    st = _P.table("economics")
    assert st[(st.party == "DISCOM") & (st.scenario == "base")].irr.isna().all()


# ------------------------------------------------------------------------------------------------ batch
def test_stored_batch_is_labelled_stored():
    s = CLIENT.get("/api/s300/batch/stored/all").json()
    assert "STORED" in s["kind"] and len(s["comparison"]) == 18


def test_live_batch_runs_and_reports():
    j = CLIENT.post("/api/s300/batch", json={"policies": ["balanced"], "scenarios": ["standard", "override"], "plant": [True]}).json()
    for _ in range(120):
        j = CLIENT.get(f"/api/s300/batch/{j['batch_id']}").json()
        if j["status"].startswith("completed"):
            break
        time.sleep(.5)
    assert j["status"] == "completed" and j["done"] == 2 and "LIVE" in j["kind"]
    std = [r for r in j["results"] if r["scenario"] == "standard"][0]
    ovr = [r for r in j["results"] if r["scenario"] == "override"][0]
    assert std["diff_vs_stored_kw"] < 1e-6 and ovr["delivered_kwh"] == 0
    csv = CLIENT.get(f"/api/s300/batch/{j['batch_id']}/report.csv").text
    assert csv.startswith("# SuryaSetu Run Batch") and "LIVE execution" in csv


def test_batch_rejects_bad_specs():
    assert CLIENT.post("/api/s300/batch", json={"policies": ["greedy"]}).status_code == 422
    assert CLIENT.post("/api/s300/batch", json={"dates": ["2025-01-01"]}).status_code == 422


def test_annual_dataset_is_a_separate_volume_test():
    if not (Path(_P.root) / PR.ANNUAL).is_dir():
        pytest.skip("annual volume set not present on this machine")
    a = _P.annual_scan()
    assert a["parts"] == 27 and a["rows"] == 10_512_000 and "not a continuous annual" in a["note"].lower()


# ------------------------------------------------------------------------------------------------ application
def test_all_views_share_one_run_identity():
    r = CLIENT.post("/api/s300/run", json={"mode": "conservative"}).json()
    rid = r["run_id"]
    for u in ("portfolio", "network", "discom", "sldc?date=2026-03-28", "finance", "plant?date=2026-03-28",
              "site/SITE-001", "site/SITE-001/day?date=2026-03-28", "node/BANK-001/day?date=2026-03-28"):
        assert CLIENT.get(f"/api/s300/{u}").json()["run_id"] == rid, u
    CLIENT.post("/api/s300/run", json={})


def test_sldc_view_has_no_site_detail():
    d = CLIENT.get("/api/s300/sldc?date=2026-03-28").json()
    assert "SITE-" not in json.dumps({k: v for k, v in d.items() if k != "note"})
    assert "No SLDC or GRID-INDIA connection" in d["note"]


def test_portfolio_lists_all_300_with_network_and_provenance():
    p = CLIENT.get("/api/s300/portfolio").json()
    assert len(p["sites"]) == 300 and p["counts"]["total"] == 300 and p["pv"]["installations"] == 112
    assert all(s["bank_id"] and s["feeder_id"] and s["substation_id"] and s["provenance"] for s in p["sites"])


def test_unknown_ids_and_bad_inputs():
    assert CLIENT.get("/api/s300/site/SITE-999").status_code == 404
    assert CLIENT.post("/api/s300/run", json={"mode": "magic"}).status_code == 422
    assert CLIENT.post("/api/s300/run", json={"opt_out": ["NOPE"]}).status_code == 422
    assert CLIENT.get("/api/s300/node/BANK-001/day?date=2026-04-02").status_code == 422


def test_legacy_routes_still_served_alongside():
    assert CLIENT.get("/api/v3/library").status_code == 200
    assert CLIENT.get("/api/v3/run/options").status_code == 200
    html = CLIENT.get("/").text
    assert "/app/s300.js" in html and "/app/v32.js" in html


def test_status_never_falls_back_to_legacy(monkeypatch, tmp_path):
    monkeypatch.setenv("SURYASETU_DATA_ROOT", str(tmp_path))
    PR.reset()
    try:
        s = CLIENT.get("/api/s300/status").json()
        assert s["available"] is False and "not found" in s["error"]
        assert CLIENT.get("/api/s300/portfolio").status_code == 503
    finally:
        monkeypatch.undo()
        PR.reset()
        SV._MODEL = None
        SV._CACHE.clear()
        assert PR.get().run_id == "S300-28-balanced"
