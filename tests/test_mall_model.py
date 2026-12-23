"""WP4 — mall HVAC and flexibility model (suryasetu/sites/mall.py) and the planner's chiller plant built on it:
comfort band never violated in plans (or no worse than usual), energy and heat balances close, the optimiser's zone is
exactly the model's, nothing borrowed from tomorrow, the flexibility envelope, optional chilled-water storage, the
Surya300 calibration and the Mumbai weather.

Unit tests use a generated mall (no dataset); the Surya300 and weather tests are skipped when the data is absent.
Nothing here is evidence of real-world performance.
"""
from __future__ import annotations

import csv
import os
import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from suryasetu.core import plan_status as PS
from suryasetu.core import site_optimiser as SO
from suryasetu.product import catalogue as CA
from suryasetu.sites import mall as ML
from suryasetu.tariff import model as TM

ROOT = Path(__file__).resolve().parents[1]
H = np.arange(96) / 4
DAY = "2025-07-15"
HT = TM.load("MH_TPC-D_HT-II-Commercial_FY2025-26.json")
OPEN = (H >= 10) & (H < 22)
NONHVAC = np.where(OPEN, 700.0, 250.0)
TOUT = 29 + 4 * np.sin((H - 9) / 24 * 2 * np.pi)
GHI = np.clip(np.sin((H - 6) / 12 * np.pi), 0, None) * 800
QV = np.full(96, 19.0)                                                     # humid monsoon air, g/kg


def mall(**kw):
    m = ML.Mall(site_id="MALL-T", area_m2=20000, occupants=3000, open_h=10, close_h=22, chiller_kw=700, aux_kw=150,
                ua_env_kw_c=150, base_kw=tuple(NONHVAC), pv_kwp=0)
    return replace(m, **kw)


@pytest.fixture(scope="module")
def m():
    return mall()


@pytest.fixture(scope="module")
def drv(m):
    return ML.drive(m, TOUT, GHI, QV)


@pytest.fixture(scope="module")
def t0(m, drv):
    return ML.periodic_t0(m, drv)


# ---------------------------------------------------------------------------------------------- model
def test_plant_curve_convex_and_exact_in_the_optimiser(m):
    q, p = ML.plant_points(m)
    assert q[0] == 0 and p[0] == 0 and q[-1] == pytest.approx(m.qc_rated_kw) and p[-1] == pytest.approx(m.plant_rated_kw)
    s = np.diff(p) / np.diff(q)
    assert (np.diff(s) > 0).all()                                          # convex: COP falls as load rises
    x = np.linspace(0, m.qc_rated_kw, 301)
    lines = np.max([a * x + b for a, b in ML.plant_segments(m)], axis=0)
    assert lines == pytest.approx(ML.plant_kw(m, x), abs=1e-9)             # max of the lines = the curve
    assert ML.cooling_kw(m, ML.plant_kw(m, x)) == pytest.approx(x, abs=1e-6)
    assert m.qc_rated_kw / m.plant_rated_kw * 1.2 == pytest.approx(q[1] / p[1])   # 25 % load: 1.20 x rated plant COP


def test_heat_balance_closes(m, drv, t0):
    u = ML.usual(m, drv, t0)
    sim = ML.simulate(m, drv, t0, u["qc"])
    assert sim["temp_c"] == pytest.approx(u["temp_c"], abs=1e-9)
    hb = sim["heat_balance"]
    assert abs(hb["residual_kwh"]) < 1e-6 * max(abs(hb["gains_kwh"]), 1.0)
    assert hb["sensible_cooling_kwh"] > 0 and hb["gains_kwh"] > 0
    assert sim["plant_kw"].sum() * 0.25 == pytest.approx(u["plant_kw"].sum() * 0.25)


def test_usual_holds_the_setpoint_and_periodic_start(m, drv, t0):
    u = ML.usual(m, drv, t0)
    settled = OPEN & (H >= 12)
    assert np.allclose(u["temp_c"][1:][settled], m.setpoint_c, atol=1e-6)  # enough capacity on this day
    assert (u["qc"][~OPEN] == 0).all() and (u["qc"][OPEN] >= drv["latent_served"][OPEN] - 1e-9).all()
    assert ML.usual(m, drv, t0)["temp_c"][-1] == pytest.approx(t0, abs=0.05)   # the start repeats itself


def test_latent_load_needs_humidity(m):
    dry, wet = ML.drive(m, TOUT, GHI, None), ML.drive(m, TOUT, GHI, QV)
    assert (wet["latent"] >= dry["latent"]).all() and wet["latent"][OPEN].sum() > dry["latent"][OPEN].sum()
    assert dry["latent"][OPEN] == pytest.approx(m.occupants * m.occupancy()[OPEN] * ML.OCC_LATENT_W / 1000)
    assert "not modelled" in dry["humidity"]


def test_flexibility_envelope(m, drv, t0):
    u = ML.usual(m, drv, t0)
    k = ML.envelope_start(m, drv, u)
    assert OPEN[k] and u["temp_c"][k] <= m.setpoint_c + 0.05
    a = ML.envelope(m, drv, t0, k / 4)
    p = ML.envelope(m, drv, t0, k / 4, precool=True)
    mins = [r["minutes"] for r in a]
    assert mins == sorted(mins, reverse=True)                              # deeper cuts bind sooner
    assert all(pp["minutes"] >= aa["minutes"] for pp, aa in zip(p, a))   # pre-cooling buys time
    assert p[0]["minutes"] > 0 and all(r["reduction_kw"] <= u["plant_kw"][k] + 0.051 for r in a)   # kW rounded to 0.1
    with pytest.raises(ValueError):
        ML.envelope(m, drv, t0, 3.0)                                       # closed


# ---------------------------------------------------------------------------------------------- planner
def plant_asset(mm, policy="comfort_neutral", **extra):
    a = CA.make_asset("MALL-T", "chiller", "AS-plant", {})
    a.update(rated_kw=round(mm.plant_rated_kw, 2), params=ML.planner_params(mm, policy, **extra))
    return a


def plan(mm, policy="comfort_neutral", **extra):
    usual = ML.usual(mm, ML.drive(mm, TOUT, GHI, QV), ML.periodic_t0(mm, ML.drive(mm, TOUT, GHI, QV)))["plant_kw"]
    base = NONHVAC + usual
    fc = dict(base_q10=base * 0.95, base_q50=base, base_q90=base * 1.08, pv_q10=np.zeros(96), pv_q50=np.zeros(96),
              pv_q90=np.zeros(96), temp_c=TOUT, ghi_wm2=GHI, qv_g_kg=QV, provenance="SYNTHETIC test forecast")
    site = SO.Site("MALL-T", [plant_asset(mm, policy, **extra)], HT, 4000.0, "kVA", 0.98, (10, 22), contract_hard=False)
    return SO.optimise(site, DAY, fc)


@pytest.fixture(scope="module")
def planned(m):
    return plan(m)


def _plant(r):
    return next(x for x in r["assets"] if x["type"] == "chiller")


def test_plan_feasible_and_comfort_band_never_violated(m, planned):
    assert planned["plan_status"]["status"] == PS.FEASIBLE
    e = _plant(planned)["extra"]
    T, Tb = np.asarray(e["temp_c"][1:]), np.asarray(e["usual_temp_c"][1:])
    lo, hi = m.comfort_c
    ok = (T >= np.minimum(lo, Tb) - 1e-6) & (T <= np.maximum(hi, Tb) + 1e-6)
    assert ok[OPEN].all()
    inband = OPEN & (Tb <= hi) & (Tb >= lo)
    assert ((T[inband] >= lo - 1e-6) & (T[inband] <= hi + 1e-6)).all()     # where usual is in the band, so is the plan
    assert next(c for c in planned["plan_status"]["checks"] if c["check"].startswith("6 "))["passed"]


def test_optimiser_zone_is_the_model(m, planned):
    r = _plant(planned)
    e = r["extra"]
    drv = ML.drive(m, TOUT, GHI, QV)
    sim = ML.simulate(m, drv, e["start_c"], e["cooling_kw_th"])
    assert sim["temp_c"] == pytest.approx(e["temp_c"], abs=0.02)
    assert np.asarray(r["plan_kw"]) == pytest.approx(ML.plant_kw(m, e["cooling_kw_th"]), abs=0.05)   # on the curve
    assert abs(sim["heat_balance"]["residual_kwh"]) < 1e-3


def test_nothing_borrowed_and_comfort_neutral(planned):
    e = _plant(planned)["extra"]
    assert e["temp_c"][-1] <= e["usual_temp_c"][-1] + 1e-3                  # no warmer than usual at midnight
    assert e["policy"] == "comfort_neutral" and e["mean_open_temp_c"] <= e["usual_mean_open_temp_c"] + 1e-3


def test_energy_accounting_separates_shifted_and_avoided(planned):
    r = _plant(planned)
    removed = sum(max(u - p, 0) for u, p in zip(r["usual_kw"], r["plan_kw"])) * 0.25
    added = sum(max(p - u, 0) for u, p in zip(r["usual_kw"], r["plan_kw"])) * 0.25
    assert r["shifted_kwh"] == pytest.approx(min(removed, added), abs=0.01)
    assert r["avoided_kwh"] == pytest.approx(max(0.0, removed - added), abs=0.01)
    acc = planned["energy_accounting"]
    assert acc["avoided_kwh"] == pytest.approx(r["avoided_kwh"], abs=0.01)


def test_comfort_band_policy_is_labelled_as_a_setpoint_change(m, planned):
    r = plan(m, policy="comfort_band")
    e = _plant(r)["extra"]
    assert r["plan_status"]["status"] == PS.FEASIBLE and "set-point change" in e["avoided_note"]
    assert _plant(r)["energy_kwh"] <= _plant(planned)["energy_kwh"] + 1e-6   # more freedom, never more energy


def test_chilled_water_storage(m):
    mm = replace(m, tes_kwh_th=4000.0, tes_kw_th=1500.0)
    r = plan(mm, tes_soc_kwh=1000.0)
    assert r["plan_status"]["status"] == PS.FEASIBLE
    e = _plant(r)["extra"]
    soc = np.asarray(e["tes_soc_kwh"])
    assert soc.min() >= -1e-6 and soc.max() <= 4000 + 1e-6 and soc[0] == pytest.approx(1000) and soc[-1] >= 1000 - 1e-3
    lo, hi = mm.comfort_c
    T, Tb = np.asarray(e["temp_c"][1:]), np.asarray(e["usual_temp_c"][1:])
    assert ((T <= np.maximum(hi, Tb) + 1e-6) & (T >= np.minimum(lo, Tb) - 1e-6))[OPEN].all()


def test_parameters_registered():
    rows = list(csv.reader((ROOT / "data/catalogue/ASSUMPTIONS_REGISTER.csv").read_text(encoding="utf-8").splitlines()))
    ids = {r[0]: r for r in rows}
    for k in range(1, 16):
        a = f"A-MALL-{k:02d}"
        assert a in ids and len(ids[a]) == len(rows[0])
    src = {r[0] for r in csv.reader((ROOT / "data/catalogue/DATA_SOURCE_REGISTER.csv").read_text(encoding="utf-8").splitlines()) if r}
    assert {"WP4-W01", "WP4-W02", "WP4-R01", "WP4-R02", "WP4-R03", "WP4-R04"} <= src
    code = (ROOT / "suryasetu/sites/mall.py").read_text(encoding="utf-8")
    for k in range(1, 16):
        if k not in (13, 15):                                                # calibration and weather live elsewhere
            assert f"A-MALL-{k:02d}" in code


# ---------------------------------------------------------------------------------------------- Surya300 malls
os.environ.setdefault("SURYASETU_PRODUCT_ROOT", tempfile.mkdtemp(prefix="ss_product_"))
from suryasetu.s300 import provider as PR  # noqa: E402

try:
    PR.get()
    _SKIP = None
except PR.DataUnavailable as e:  # pragma: no cover
    _SKIP = str(e)
needs_package = pytest.mark.skipif(_SKIP is not None, reason=f"Surya300 package not available: {_SKIP}")


@needs_package
def test_surya300_calibration():
    from suryasetu.s300 import business_plan as BP
    for sid in BP.MALLS:
        mm = ML.from_surya300(sid)
        f = mm.sources["fit"]
        assert f["model_slope_kw_per_c"] == pytest.approx(f["target_slope_kw_per_c"], abs=0.5)
        assert abs(f["residual_mean_kw"]) < 5 and min(mm.base_kw) >= 0
        assert 3 <= mm.c_kwh_c / mm.ua_env_kw_c <= 12
    with pytest.raises(ValueError):
        ML.from_surya300("SITE-291")


@needs_package
def test_business_plans_use_the_mall_plant_and_keep_comfort():
    from suryasetu.s300 import business_plan as BP
    for sid in ("SITE-281", "SITE-287"):
        for d in ("2026-03-10", "2026-03-20"):
            r = BP.plan_day(sid, d)
            assert r["plan_status"]["status"] == PS.FEASIBLE
            assert not any(a["type"] in ("chw_pump", "cooling_tower") for a in r["assets"])   # folded into the plant
            e = _plant(r)["extra"]
            assert e["model"] == ML.MODEL and e["policy"] == "comfort_neutral"
            mm = ML.from_surya300(sid)
            T, Tb, occ = np.asarray(e["temp_c"][1:]), np.asarray(e["usual_temp_c"][1:]), np.asarray(e["occupied"])
            lo, hi = mm.comfort_c
            assert ((T <= np.maximum(hi, Tb) + 1e-6) & (T >= np.minimum(lo, Tb) - 1e-6))[occ].all()
            assert e["temp_c"][-1] <= e["usual_temp_c"][-1] + 1e-3
            env = e["flex_envelope"]
            assert env["precooled"][0]["minutes"] > 0


# ---------------------------------------------------------------------------------------------- Mumbai weather
def _weather_present():
    from suryasetu import realdata as RD
    return all((RD.NASA_POWER / f).exists() for f in RD.MUMBAI_CELLS.values())


@pytest.mark.skipif(not _weather_present(), reason="NASA POWER Mumbai files not fetched (tools/fetch_nasa_power.py)")
def test_mumbai_weather_mix():
    import pandas as pd
    from suryasetu import realdata as RD
    w = RD.mumbai_weather("2025-04-01", "2026-03-31")
    assert len(w) == 365 * 96 and not w.isna().any().any()
    a = RD.mumbai_weather("2025-07-01", "2025-07-01", inland_share=1.0)
    b = RD.mumbai_weather("2025-07-01", "2025-07-01", inland_share=0.0)
    assert w.loc["2025-07-01"]["temp_air"].to_numpy() == pytest.approx(0.5 * (a["temp_air"] + b["temp_air"]).to_numpy())
    jma = np.array([24.6, 25.3, 27.6, 28.8, 30.2, 29.3, 27.9, 27.8, 27.9, 29.0, 28.0, 25.8])
    mm = w["temp_air"].groupby(w.index.month).mean().reindex(range(1, 13)).to_numpy()
    assert np.sqrt(((mm - jma) ** 2).mean()) < 2.0                         # A-MALL-15 check (1.2 C over the full period)
    with pytest.raises(ValueError):
        RD.mumbai_weather("2023-01-01", "2023-01-02")
    del pd
