"""Integrated run (V3.1, ported to the V3.2 hierarchy: DT-01..03 on FDR-01, MALL-TX on FDR-02, CEM-TX on FDR-03): one calculation chain from the sites to the transformers, feeders, substation, DISCOM,
SLDC and stakeholder economics, with one run ID; propagation of site changes; honest labelling (simulated is never
verified); negative economics reported; API; batch scenarios feeding the same model."""
from __future__ import annotations

import json
import time

import numpy as np
import pytest

from suryasetu.v3 import integrated as IR

BASE = {}


@pytest.fixture(scope="module")
def base():
    return IR.compute(BASE)


def _asset(r, aid):
    return next(a for a in r["network"]["assets"] if a["id"] == aid)


def _with(r, site, **kw):
    sites = {s: dict(r["inputs"]["sites"][s]) for s in IR.SITE_IDS}
    sites[site].update(kw)
    return dict(sites=sites, network=r["inputs"]["network"], econ=r["inputs"]["econ"])


def _econ(r, case=None):
    return r["economics"]["cases"][case or r["economics"]["active_case"]]


# ------------------------------------------------------------------------------ structure and invariants
def test_run_is_deterministic_and_identified(base):
    again = IR.compute(BASE)
    assert base["run_id"] == again["run_id"] and base["run_id"].startswith("R-") and len(base["run_id"]) == 14
    assert np.allclose(_asset(base, "SS-A")["series"]["planned"], _asset(again, "SS-A")["series"]["planned"])


def test_all_checks_pass_and_aggregation_is_consistent(base):
    assert all(c["ok"] for c in base["checks"]), [c for c in base["checks"] if not c["ok"]]
    A = {a["id"]: a for a in base["network"]["assets"]}
    for k in ("unmanaged", "planned", "realised", "stress"):
        assert np.allclose(np.sum([A[d]["series"][k] for d in ("DT-01", "DT-02", "DT-03")], axis=0), A["FDR-01"]["series"][k], atol=0.01)
        assert np.allclose(A["MALL-TX"]["series"][k], A["FDR-02"]["series"][k], atol=0.01)
        assert np.allclose(A["CEM-TX"]["series"][k], A["FDR-03"]["series"][k], atol=0.01)
        assert np.allclose(np.sum([A[f]["series"][k] for f in ("FDR-01", "FDR-02", "FDR-03")], axis=0), A["SS-A"]["series"][k], atol=0.01)
    # the mall / cement DT load is exactly the site plan's import
    assert np.allclose(A["MALL-TX"]["series"]["planned"], base["sites"]["mall"]["grid"]["expected"], atol=1e-3)
    assert np.allclose(A["CEM-TX"]["series"]["unmanaged"], base["sites"]["cement"]["grid"]["unmanaged"], atol=1e-3)


def test_network_is_labelled_modelled_not_real(base):
    assert "MODELLED" in base["network"]["label"] and "not a DISCOM asset register" in base["network"]["label"]
    assert "schematic" in base["network"]["connector_note"] and "not cable" in base["network"]["connector_note"]
    assert "SIMULATION" in base["provenance"]["mode"]


def test_simulated_is_never_verified(base):
    f = {s["key"]: s for s in base["flexibility"]["funnel"]}
    assert f["measured"]["kwh"] is None and f["verified"]["kwh"] is None
    assert all(v is None for v in f["verified"]["by_asset"].values())
    assert f["delivered_simulated"]["kwh"] > 0 and "SIMULATED" in f["delivered_simulated"]["note"]
    assert base["sldc"]["demand"]["actual_kw"] is None
    assert "not" in base["sldc"]["status"].lower() and "dispatch" in base["sldc"]["status"].lower()
    order = ["theoretical", "technical", "approved", "scheduled", "delivered_simulated"]
    vals = [f[k]["kwh"] for k in order]
    assert all(a >= b - 1e-6 for a, b in zip(vals, vals[1:])), vals


def test_economics_negative_results_reported_and_transfers_balance(base):
    for c in IR.CASES:
        e = _econ(base, c)
        assert all(np.isfinite(e[k]["annual_net_rs"]) for k in ("household_reference", "household_neighbourhood", "mall", "cement",
                                                                "discom", "sldc"))
        # the bill saving the mall gets is revenue the DISCOM loses: counted once on each side
        assert abs(e["discom"]["costs"]["lost_by_party"]["mall"] -
                   (e["mall"]["benefits"]["energy_rs"] + e["mall"]["benefits"]["demand_charge_rs"] + e["mall"]["benefits"]["export_rs"])) < 1
        # no SLDC revenue is invented
        assert "revenue" not in json.dumps(e["sldc"]["benefits"]).lower()
    # at least one stakeholder is negative in the base case and it is shown as negative (no clipping)
    b = _econ(base, "base")
    assert min(b[k]["annual_net_rs"] for k in ("household_neighbourhood", "cement", "discom", "sldc")) < 0
    # losses and deferral are not computed without inputs
    assert str(b["discom"]["benefits"]["losses_rs"]).startswith("NOT COMPUTED")
    assert str(b["discom"]["benefits"]["deferral_pv_rs"]).startswith("NOT COMPUTED")


def test_cases_are_ordered_for_the_household_and_mall(base):
    for k in ("household_reference", "mall"):
        n = [_econ(base, c)[k]["annual_net_rs"] for c in IR.CASES]
        assert n[0] <= n[1] <= n[2], (k, n)


def test_cement_shifting_is_not_free_and_production_is_met(base):
    c = _econ(base, "base")["cement"]
    assert c["production"]["compliant"] is True
    for k in ("rescheduling_rs_year", "inventory_dispatch_rs_year"):
        assert c["costs"][k] > 0
    assert c["operating_cost_rs_year"] > c["costs"]["platform_fee_rs_year"]


# ------------------------------------------------------------------------------ propagation
def test_household_solar_propagates_to_transformer_and_sldc(base):
    low = IR.compute(_with(base, "home", solar_scale=0.3))
    assert low["run_id"] != base["run_id"]
    b, l = _asset(base, "DT-01"), _asset(low, "DT-01")
    noon = slice(44, 56)
    # 22 PV homes produce less, so the DT carries more at midday; the SLDC sees less solar
    assert np.mean(l["series"]["unmanaged"][noon]) > np.mean(b["series"]["unmanaged"][noon]) + 5
    assert low["sldc"]["renewables"]["solar_mwh"]["q50"] < base["sldc"]["renewables"]["solar_mwh"]["q50"]
    assert np.mean(_asset(low, "FDR-01")["series"]["planned"][noon]) > np.mean(_asset(base, "FDR-01")["series"]["planned"][noon])


def test_mall_solar_reduction_propagates_to_feeder_discom_sldc_and_finance(base):
    low = IR.compute(_with(base, "mall", solar_scale=0.4))
    noon = slice(44, 56)
    assert np.mean(low["sites"]["mall"]["grid"]["expected"][noon]) > np.mean(base["sites"]["mall"]["grid"]["expected"][noon])
    for aid in ("MALL-TX", "FDR-02", "SS-A"):
        assert np.mean(_asset(low, aid)["series"]["planned"][noon]) > np.mean(_asset(base, aid)["series"]["planned"][noon]) + 50
    assert np.allclose(_asset(low, "FDR-03")["series"]["planned"], _asset(base, "FDR-03")["series"]["planned"])
    assert np.allclose(_asset(low, "FDR-01")["series"]["planned"], _asset(base, "FDR-01")["series"]["planned"])
    assert low["sldc"]["demand"]["energy_mwh"] > base["sldc"]["demand"]["energy_mwh"]
    assert low["sites"]["mall"]["financial"]["optimised_rs"] > base["sites"]["mall"]["financial"]["optimised_rs"]
    assert _econ(low)["mall"]["annual_net_rs"] != _econ(base)["mall"]["annual_net_rs"]
    assert _econ(low)["discom"]["annual_net_rs"] != _econ(base)["discom"]["annual_net_rs"]


def test_cement_schedule_propagates_to_industrial_feeder(base):
    late = IR.compute(_with(base, "cement", mill_maintenance=[12, 16], dispatch_to_h=20.0))
    a, b = _asset(late, "FDR-03")["series"]["planned"], _asset(base, "FDR-03")["series"]["planned"]
    assert not np.allclose(a, b)
    assert np.mean(a[48:64]) < np.mean(b[48:64])                       # mill off 12-16 in maintenance
    assert np.allclose(_asset(late, "MALL-TX")["series"]["planned"], _asset(base, "MALL-TX")["series"]["planned"])
    assert late["sites"]["cement"]["production"]["compliant"] is True
    assert _econ(late)["cement"]["annual_net_rs"] != _econ(base)["cement"]["annual_net_rs"]


def test_participation_changes_residential_dt_and_discom(base):
    hi = IR.compute(dict(base["inputs"], network=dict(participation_pct=90.0)))
    ev = slice(72, 92)
    red_b = sum(np.sum(base["flexibility"]["series"][d]["scheduled_kw"][ev]) for d in ("DT-01", "DT-02", "DT-03"))
    red_h = sum(np.sum(hi["flexibility"]["series"][d]["scheduled_kw"][ev]) for d in ("DT-01", "DT-02", "DT-03"))
    assert red_h > red_b * 1.5
    assert _econ(hi)["discom"]["annual_net_rs"] != _econ(base)["discom"]["annual_net_rs"]


def test_economic_override_changes_only_economics(base):
    ov = IR.compute(dict(base["inputs"], econ=dict(case="base", overrides=dict(base=dict(hh_subscription_rs_month=500)))))
    assert ov["run_id"] != base["run_id"]
    assert np.allclose(_asset(ov, "SS-A")["series"]["planned"], _asset(base, "SS-A")["series"]["planned"])
    assert _econ(ov)["household_reference"]["annual_net_rs"] < _econ(base)["household_reference"]["annual_net_rs"]
    assert _econ(ov)["aggregator"]["revenue_rs_year"] > _econ(base)["aggregator"]["revenue_rs_year"]


def test_delivery_factor_moves_realisation_not_plan(base):
    lo = IR.compute(dict(base["inputs"], econ=dict(case="conservative", overrides={})))
    assert np.allclose(_asset(lo, "SS-A")["series"]["planned"], _asset(base, "SS-A")["series"]["planned"])
    assert lo["flexibility"]["delivery_factor"] < base["flexibility"]["delivery_factor"]
    assert lo["sldc"]["demand"]["forecast_error"]["mae_kw"] > base["sldc"]["demand"]["forecast_error"]["mae_kw"]


@pytest.mark.parametrize("bad", [dict(network=dict(participation_pct=-1)), dict(sites=dict(shop={})),
                                 dict(econ=dict(case="wild")), dict(econ=dict(overrides=dict(base=dict(nope=1)))),
                                 dict(econ=dict(overrides=dict(base=dict(delivery_factor=2)))), dict(extra=1)])
def test_invalid_inputs_rejected(bad):
    with pytest.raises(IR.RunError):
        IR.normalise(bad)


# ------------------------------------------------------------------------------ API, persistence, batch
@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    from suryasetu.v3 import server
    return TestClient(server.app)


def test_api_same_run_id_across_views(client):
    r = client.post("/api/v3/run?lite=1", json={}).json()
    g = client.get("/api/v3/run?lite=1").json()
    assert r["run_id"] == g["run_id"]
    full = client.get(f"/api/v3/run/{r['run_id']}").json()
    assert full["run_id"] == r["run_id"] and "grid" in full["sites"]["mall"]
    assert {x["run_id"] for x in client.get("/api/v3/runs").json()["runs"]} >= {r["run_id"]}
    assert client.get("/api/v3/run/R-000000000000").status_code == 404
    assert client.get("/api/v3/run/bad").status_code == 422
    assert client.post("/api/v3/run", json={"network": {"participation_pct": 200}}).status_code == 422
    o = client.get("/api/v3/run/options").json()
    assert set(o["cases"]) == set(IR.CASES) and any(p["key"] == "delivery_factor" for p in o["params"])


def test_tomorrow_plan_and_run_share_one_calculation(client):
    p = client.post("/api/v3/tomorrow/mall", json={"weather": "reference"}).json()
    r = client.post("/api/v3/run", json={"sites": {"mall": {"weather": "reference"}}}).json()
    assert p["financial"]["optimised_rs"] == pytest.approx(r["sites"]["mall"]["financial"]["optimised_rs"])
    assert p["grid"]["expected"] == pytest.approx(next(a for a in r["network"]["assets"] if a["id"] == "MALL-TX")["series"]["planned"], abs=1e-3)


def test_batch_scenarios_update_the_same_models(tmp_path, monkeypatch):
    from suryasetu.v3 import batch as BT
    monkeypatch.setattr(BT, "DIR", tmp_path)
    job = BT.submit(dict(sites=["mall"], scenarios=["low_solar"], modes=["balanced"], weather="reference", network=True))
    for _ in range(300):
        j = BT.get(job["id"])
        if j["status"] not in ("QUEUED", "RUNNING"):
            break
        time.sleep(1)
    it = j["items"][0]
    assert it["status"] == "COMPLETED", it.get("error")
    res = it["result"]
    assert res["run_id"].startswith("R-") and res["dt"] == "MALL-TX" and res["feeder"] == "FDR-02"
    stored = IR.load(res["run_id"])
    assert stored["inputs"]["sites"]["mall"]["solar_scale"] != 1.0 or stored["inputs"]["sites"]["mall"] != {"weather": "reference"}
    assert next(a for a in stored["network"]["assets"] if a["id"] == "MALL-TX")["stats"]["planned"]["peak_kw"] == \
        pytest.approx(res["dt_peak_kw"])
