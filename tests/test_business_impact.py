"""WP12: the Grid impact screen (slide 9 of the submitted deck told by the prototype).

One transformer (the DT #4417 year replay), the 10-transformer pilot and the deck's national scale, read from the
recorded runs: the screen re-models nothing, labels the scale-up as arithmetic, and never calls shifted energy's CO2
"saved" or "avoided".
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from suryasetu.s300 import business_ops as BO

ROOT = Path(__file__).resolve().parents[1]
ANN = ROOT / "results" / "p_annual.json"
pytestmark = pytest.mark.skipif(not ANN.exists(), reason="no transformer year replay recorded")


@pytest.fixture(scope="module")
def g():
    return BO.grid_impact()


def test_reads_the_recorded_replay(g):
    A = json.loads(ANN.read_text(encoding="utf-8"))["annual"]
    assert g["available"] and g["run_id"].startswith("IMPACT-")
    assert g["per_dt"][0]["value"] == pytest.approx(A["peak_cut_kw_mean"])
    assert g["per_dt"][2]["value"] == pytest.approx(A["saving_iex_rs_yr"])
    assert g["transformer"]["rating_kva"] == 250 and g["transformer"]["homes"] == 251
    assert g["transformer"]["peak_after_kw"] < g["transformer"]["peak_before_kw"]


def test_national_is_per_transformer_times_the_deck_scale(g):
    A = json.loads(ANN.read_text(encoding="utf-8"))["annual"]
    n = g["scale"]["dts"]
    assert n == 100000
    flex, solar, inr = (r["value"] for r in g["national"][:3])
    assert flex == pytest.approx(A["evening_peak_cut_kw_mean"] * n / 1e6, rel=0.02) or flex == pytest.approx(A["peak_cut_kw_mean"] * n / 1e6, rel=0.02)
    assert solar == pytest.approx(A["into_solar_kwh_day_mean"] * 365 * n / 1e9, rel=0.02)
    assert inr == pytest.approx(A["saving_iex_rs_yr"] * n / 1e7, rel=0.02)
    assert "ASSUMED" in g["scale"]["label"] and "A-IMP-01" in g["scale"]["rule"]


def test_deck_figures_are_kept_beside_the_prototype(g):
    D = g["deck"]
    assert D["national"]["evening_flex_gw"] == 4.5 and D["national"]["discom_saving_cr_yr"] == 1650
    assert D["per_dt"]["peak_before_kw"] == 180 and D["per_dt"]["peak_after_kw"] == 135
    assert all(r["deck"] and r["prototype"] for r in g["national"])
    assert {r["status"] for r in g["national"]} <= {"DIFFERENT", "MODELLED", "CORRECTED"}


def test_co2_is_an_hourly_view_never_saved(g):
    c = g["co2"]
    assert c["national_mt_yr"] < c["deck_method_mt_yr"]                 # the deck's method overstates it
    assert c["per_dt_t_yr"] == pytest.approx(c["national_mt_yr"] * 1e6 / 1e5)
    assert "never called CO₂ saved" in c["note"]
    co2_row = g["national"][3]
    assert "not 'avoided'" in co2_row["item"] and co2_row["status"] == "CORRECTED"


def test_spread_check_on_real_iex_data(g):
    sp = g["spread_check"]
    if sp is None:
        pytest.skip("IEX data not available")
    assert sp["days"] == 30
    assert sp["evening_18_23_inr"] > sp["solar_09_16_inr"]
    assert 3 < sp["mean_spread_inr"] < 8


def test_assumptions_registered():
    rows = {r["assumption_id"]: r for r in csv.DictReader(open(ROOT / "data" / "catalogue" / "ASSUMPTIONS_REGISTER.csv", encoding="utf-8"))}
    assert "A-IMP-01" in rows and "A-IMP-02" in rows
    assert any(r["id"] == "A-IMP-01" for r in BO._assumptions())


def test_route_serves_it(tmp_path, monkeypatch):
    import os
    monkeypatch.setenv("SURYASETU_PRODUCT_ROOT", os.environ.get("SURYASETU_PRODUCT_ROOT") or str(tmp_path / "product"))
    monkeypatch.setenv("SURYASETU_BUSINESS_DB", os.environ.get("SURYASETU_BUSINESS_DB") or str(tmp_path / "business.db"))
    from fastapi.testclient import TestClient
    from suryasetu.v3.server import app
    C = TestClient(app)
    url = "/api/product/business/impact"
    assert C.get(url).status_code == 401                                  # guarded like every Business route
    r = C.get(url, headers={"X-SuryaSetu-Account": "ACC-BIZ-DEMO"})
    assert r.status_code == 200, r.text
    assert r.json()["available"] is True and r.json()["run_id"].startswith("IMPACT-")
