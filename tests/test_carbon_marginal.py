"""Hourly marginal CO2 factors (suryasetu.carbon_marginal), the pilot's detectable effect (suryasetu.pilot_power)
and the generated evidence page."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

from suryasetu import carbon_marginal as CM, pilot_power as PP

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def f():
    if not CM.CACHE.exists():
        pytest.skip("results/marginal_emission_factors.json not built")
    return CM.factors()


def test_factor_file_shape_and_labels(f):
    assert f["blocks"] > 30000 and "REAL_PUBLIC" in f["source"] and "ASSUMED" in f["label"]
    for v in CM.VARIANTS:
        V = f["variants"][v]
        assert len(V["mef"]) == len(V["p5"]) == len(V["p95"]) == 24
        assert all(lo <= m <= hi for lo, m, hi in zip(V["p5"], V["mef"], V["p95"]))
        assert all(0 < m < 1.2 for m in V["mef"])          # below the coal rate plus margin, above zero


def test_midday_margin_is_coal_and_evening_is_cleaner(f):
    """The finding the page reports: short-run margin is dirtier at noon than in the evening; hydro adjustment reverses it."""
    w = CM.window_means(f)
    assert w["short_run"]["solar_10_16"] > w["short_run"]["evening_17_22"]
    assert w["hydro_adjusted"]["evening_17_22"] > w["hydro_adjusted"]["solar_10_16"]
    assert w["average"]["solar_10_16"] < w["average"]["evening_17_22"]   # the average mix is cleanest at noon


def test_shift_impact_arithmetic(f):
    d = np.zeros(96)
    d[19 * 4:19 * 4 + 4] = -250.0          # 1 MWh out of 19:00
    d[12 * 4:12 * 4 + 4] = 250.0           # 1 MWh into 12:00
    r = CM.shift_impact(d, f)
    sr = f["variants"]["short_run"]["mef"]
    assert r["net_mwh"] == pytest.approx(0.0) and r["moved_mwh"] == pytest.approx(1.0)
    assert r["short_run"]["t"] == pytest.approx(sr[12] - sr[19], abs=1e-4)
    assert r["short_run"]["low_t"] <= r["short_run"]["t"] <= r["short_run"]["high_t"]
    with pytest.raises(ValueError):
        CM.shift_impact(np.zeros(24), f)


def test_pilot_mde_falls_with_more_pairs_and_days():
    rng = np.random.default_rng(1)
    kw = 60 + 10 * rng.standard_normal((366, 96))
    a, b, c = PP.mde(kw, 5, 90, 0.5), PP.mde(kw, 5, 180, 0.5), PP.mde(kw, 10, 180, 0.5)
    assert a["mde_kw"] > b["mde_kw"] > c["mde_kw"] > 0
    assert PP.mde(kw, 5, 180, 0.8)["mde_kw"] < b["mde_kw"]


def test_evidence_page_is_current():
    if not (ROOT / "outputs" / "deck").exists():
        pytest.skip("run outputs are local only")
    spec = importlib.util.spec_from_file_location("ise", ROOT / "tools" / "impact_sustainability_evidence.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.main(["--check"]) == 0
