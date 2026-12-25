"""WP12: Economics > Transformer -> national. The prototype's own transformer result (DT #4417 year replay), the
10-transformer pilot and the same result at 10 lakh transformers, read from the recorded runs."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from suryasetu.experiments.fullsite import pitch as PI
from suryasetu.s300 import business_ops as BO

ROOT = Path(__file__).resolve().parents[1]
ANN = ROOT / "results" / "p_annual.json"
pytestmark = pytest.mark.skipif(not ANN.exists(), reason="no transformer year replay recorded")


@pytest.fixture(scope="module")
def g():
    return PI.slide9()


@pytest.fixture(scope="module")
def A():
    return json.loads(ANN.read_text(encoding="utf-8"))["annual"]


def test_reads_the_recorded_replay(g, A):
    T = g["transformer"]
    assert g["available"] and g["run_id"].startswith("IMPACT-")
    assert T["peak_cut_kw"] == pytest.approx(A["peak_cut_kw_mean"])
    assert T["discom_saving_rs_yr"] == pytest.approx(A["saving_iex_rs_yr"])
    assert T["rating_kva"] == 250 and T["homes"] == 251
    assert T["peak_after_kw"] < T["peak_before_kw"] and T["overload_h_after"] <= T["overload_h_before"]


def test_national_is_per_transformer_times_ten_lakh(g, A):
    N = g["national"]
    assert N["dts"] == 1_000_000 and N["india_dts"] == 15_100_000
    assert N["share_pct"] == pytest.approx(6.62, abs=0.01)
    assert N["evening_flex_gw"] == pytest.approx(A["scale_1lakh"]["evening_flex_gw"] * 10)
    assert N["solar_twh_yr"] == pytest.approx(A["into_solar_kwh_day_mean"] * 365 * 1e6 / 1e9, rel=0.02)
    assert N["discom_saving_cr_yr"] == pytest.approx(A["saving_iex_rs_yr"] * 1e6 / 1e7, rel=0.02)
    assert N["co2_mt_yr"] == pytest.approx(g["transformer"]["co2_t_yr"] * 1e6 / 1e6)


def test_no_deck_comparison_in_the_view(g):
    text = json.dumps(g, ensure_ascii=False).lower()
    for w in ("slide", "deck", "different", "corrected"):
        assert w not in text, w


def test_spread_on_real_iex_data(g):
    sp = g["spread"]
    if sp is None:
        pytest.skip("IEX data not available")
    assert sp["days"] == 30 and sp["evening_18_23_inr"] > sp["solar_09_16_inr"]


def test_assumptions_registered():
    rows = {r["assumption_id"]: r for r in csv.DictReader(open(ROOT / "data" / "catalogue" / "ASSUMPTIONS_REGISTER.csv", encoding="utf-8"))}
    assert "10,00,000" in rows["A-IMP-01"]["value"] and "1.51 crore" in rows["A-IMP-01"]["basis_or_source"]
    assert "A-IMP-02" in rows
    assert not any(r["id"].startswith("A-IMP") for r in BO._assumptions())   # general view, not a Business account's


def test_general_route_serves_it_and_business_does_not(tmp_path, monkeypatch):
    import os
    monkeypatch.setenv("SURYASETU_PRODUCT_ROOT", os.environ.get("SURYASETU_PRODUCT_ROOT") or str(tmp_path / "product"))
    monkeypatch.setenv("SURYASETU_BUSINESS_DB", os.environ.get("SURYASETU_BUSINESS_DB") or str(tmp_path / "business.db"))
    from fastapi.testclient import TestClient
    from suryasetu.v3.server import app
    C = TestClient(app)
    r = C.get("/api/impact/slide9")                                       # aggregated replay results: no account needed
    assert r.status_code == 200, r.text
    assert r.json()["national"]["dts"] == 1_000_000
    assert C.get("/api/product/business/impact", headers={"X-SuryaSetu-Account": "ACC-BIZ-DEMO"}).status_code == 404


def test_screen_is_in_the_economics_menu():
    web = ROOT / "web" / "v3"
    assert '["slide9", "Transformer → national"]' in (web / "finance.js").read_text(encoding="utf-8")
    js = (web / "impact.js").read_text(encoding="utf-8")
    page = js[js.index('SS.pages["econ-slide9"]'):]
    assert "slide" not in page.lower().replace("econ-slide9", "").replace("/api/impact/slide9", "")
    assert "/impact`" not in (web / "business.js").read_text(encoding="utf-8")
