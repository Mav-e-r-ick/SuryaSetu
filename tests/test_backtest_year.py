"""WP5 — 12-month backtest with M&V (suryasetu/backtest/): the old feeder backtest still importable, reproducible run
ids, no leakage from later days, the twins' energy accounting, bills from the one engine, comfort, the M&V estimator
(placebo passes where nothing was done, a known effect is recovered), CO2 only on net avoided energy, transfers that
reconcile to zero, the DISCOM procurement view kept apart, and the committed full-year result.

The estimator tests use generated data (no dataset). The simulation tests need the Surya300 package and the NASA
POWER Mumbai files and are skipped without them. Nothing here is evidence of real-world performance.
"""
from __future__ import annotations

import csv
import json
import os
import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

os.environ.setdefault("SURYASETU_PRODUCT_ROOT", tempfile.mkdtemp(prefix="ss_product_"))

from suryasetu import realdata as RD  # noqa: E402
from suryasetu.backtest import mv as MV  # noqa: E402
from suryasetu.backtest import runner as BR  # noqa: E402
from suryasetu.econ import params as EP  # noqa: E402
from suryasetu.sites import mall as ML  # noqa: E402
from suryasetu.tariff import engine as TE  # noqa: E402
from suryasetu.tariff import model as TM  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TV = TM.load("MH_TPC-D_HT-II-Commercial_FY2025-26.json")


def test_feeder_backtest_still_importable():
    from suryasetu.backtest import backtest, feeder_forecast
    assert backtest is feeder_forecast.backtest
    assert "from suryasetu.backtest import backtest" in (ROOT / "run_prototype.py").read_text(encoding="utf-8")


def test_early_start_usual_cools_before_opening():
    m = ML.Mall(site_id="T", area_m2=20000, occupants=3000, open_h=10, close_h=22, chiller_kw=700, aux_kw=150,
                ua_env_kw_c=150, base_kw=tuple(np.full(96, 400.0)), pv_kwp=0)
    H = np.arange(96) / 4
    drv = ML.drive(m, 29 + 4 * np.sin((H - 9) / 24 * 2 * np.pi))
    t0 = ML.periodic_t0(m, drv)
    u0, u1 = ML.usual(m, drv, t0), ML.usual(m, drv, t0, early_start_h=1.0)
    pre = (H >= 9) & (H < 10)
    assert u0["plant_kw"][pre].sum() == 0 and u1["plant_kw"][pre].sum() > 0
    assert u1["temp_c"][40] < u0["temp_c"][40]                     # cooler at opening
    assert (u1["plant_kw"][H < 9] == 0).all()


# ---------------------------------------------------------------------------------------------- M&V estimator
def fake_sim(effect_kw=0.0, seed=1):
    """Two years of generated meter data: a load that responds to weather, plus noise. The managed reporting year is
    the baseline minus `effect_kw` from 18:00 to 22:00 (0 = SuryaSetu did nothing)."""
    rng = np.random.default_rng(seed)
    days = pd.date_range("2024-04-01", "2026-03-31", freq="D")
    D = len(days)
    doy = days.dayofyear.to_numpy()
    tmax = 31 + 3 * np.sin((doy - 80) / 365 * 2 * np.pi) + rng.normal(0, 1, D)
    tmin = tmax - 6 + rng.normal(0, 0.5, D)
    qv = 15 + 4 * np.sin((doy - 150) / 365 * 2 * np.pi) + rng.normal(0, 0.5, D)
    H = np.arange(96) / 4
    shape = 500 + 900 * ((H >= 10) & (H < 22))
    weekend = days.weekday >= 5
    base = (shape[None, :] + 40 * (tmax[:, None] - 31) * ((H >= 10) & (H < 22))[None, :] + 15 * (qv[:, None] - 15)
            + 80 * weekend[:, None] + rng.normal(0, 40, (D, 96)))
    pre = days < "2025-04-01"
    managed = base.copy()
    managed[~pre] -= effect_kw * ((H >= 18) & (H < 22))[None, :]
    ts = pd.date_range("2024-04-01", periods=D * 96, freq="15min")
    temp = np.repeat(tmin, 96).reshape(D, 96) + (np.repeat(tmax - tmin, 96).reshape(D, 96)) * np.sin(np.pi * H / 24)[None, :]
    iv = pd.DataFrame(dict(ts=ts, period=np.repeat(np.where(pre, "pre", "report"), 96), temp_c=temp.ravel(),
                           qv_g_kg=np.repeat(qv, 96), ghi_wm2=np.tile(np.clip(np.sin((H - 6) / 12 * np.pi), 0, None) * 800, D),
                           baseline_import_kw=base.ravel(), managed_import_kw=np.where(np.repeat(pre, 96), np.nan, managed.ravel())))
    rep = days[~pre]
    daily = pd.DataFrame(dict(date=rep.strftime("%Y-%m-%d"), month=rep.strftime("%Y-%m"), shifted_kwh=0.0, avoided_kwh=0.0,
                              rebound_kwh=0.0, baseline_above_band_ch=0.0, managed_above_band_ch=0.0,
                              baseline_mean_open_c=24.0, managed_mean_open_c=24.0, plan_status="FEASIBLE", replans_failed=0))
    cfg = BR.Config()
    fr = pd.DataFrame(dict(ts=ts[~np.repeat(pre, 96)], import_kwh=base[~pre].ravel() * 0.25))
    cd = 2500.0
    return dict(cfg=cfg, tariff=TV, contract_demand=cd, contract_unit="kVA", intervals=iv, daily=daily,
                pre_history_billing_demand=[], bills_baseline=TE.bill_months(fr, TV, cd, "kVA", (), dict(pf=0.98)),
                bills_managed=None)


def test_bootstrap_fit_is_the_house_regression():
    from suryasetu import mv_design as MD
    rng = np.random.default_rng(3)
    X = np.column_stack([np.ones(60), rng.normal(size=(60, 3))])
    Y = X @ rng.normal(size=(4, 96)) + rng.normal(0, 0.1, (60, 96))
    train = np.arange(60) < 50
    assert X[55] @ MV._beta(Y, X, np.where(train)[0]) == pytest.approx(MD._fit_predict(Y, X, 55, train, 10 ** 6))
    assert MV.predict(Y, X, train, [55])[0] == pytest.approx(MD._fit_predict(Y, X, 55, train, 10 ** 6))


@pytest.fixture(scope="module")
def null_effect():
    return MV.analyse(fake_sim(0.0), n_boot=60)


def test_placebo_passes_and_null_effect_not_claimed(null_effect):
    a = null_effect
    assert a["placebo"]["passed"]
    v = a["verified"]["total_inr"]
    bill = a["monthly"].baseline_bill_inr.sum()
    assert v["p10"] <= 0 <= v["p90"]                                 # nothing was done: no verified saving
    assert abs(v["p50"]) < 0.001 * bill
    assert a["verified"]["method"] == "placebo-calibrated"
    assert a["true_total_inr"] == pytest.approx(0.0, abs=1e-6)
    assert a["baseline_model"]["lomo_daily_cvrmse_pct"] < 10


def test_known_effect_is_recovered():
    a = MV.analyse(fake_sim(200.0), n_boot=60)
    v, true = a["verified"], a["true_total_inr"]
    assert true > 0 and v["total_inr"]["p10"] > 0                      # a 200 kW evening cut is verifiable
    assert v["total_inr"]["p50"] == pytest.approx(true, rel=0.03)
    kwh_true = 200 * 4 * 365
    assert v["kwh"]["p50"] == pytest.approx(kwh_true, rel=0.03)
    assert (a["monthly"]["flags"] == "").all()


def test_co2_only_on_net_avoided_energy():
    mon = pd.DataFrame(dict(net_import_avoided_kwh=[0.0, 0.0], shifted_kwh=[5000.0, 7000.0]))
    c = MV.co2(mon)
    assert c["grid_tco2"]["base"] == 0 and c["shifted_kwh_not_counted"] == 12000
    mon = pd.DataFrame(dict(net_import_avoided_kwh=[1000.0, -400.0], shifted_kwh=[5000.0, 7000.0]))
    c = MV.co2(mon)
    P = EP.ParamSet.load()
    assert c["grid_factor_tco2_mwh"]["base"] == P.get("P_EF_GRID") == 0.710
    assert c["grid_tco2"]["base"] == pytest.approx(600 / 1000 * 0.710)
    assert c["diesel_tco2"] == 0 and c["diesel_factor_kg_l"] == P.get("P_EF_DG")
    c = MV.co2(pd.DataFrame(dict(net_import_avoided_kwh=[-10.0], shifted_kwh=[0.0])))
    assert c["grid_tco2"]["base"] < 0 and "MORE energy" in c["note"]


def test_ledger_transfers_reconcile(null_effect):
    sim = fake_sim(0.0)
    mon = null_effect["monthly"].copy()
    mon["true_saving_energy_inr"] = 1000.0                           # pretend a saving to post
    mon["true_saving_inr"] = mon[[f"true_saving_{c}_inr" for c in MV.LINES]].sum(axis=1)
    L = MV.ledger(sim, mon, "results/x")
    assert L["ok"] and len(L["flows"]) == len(mon)
    assert all(f["kind"] == "TRANSFER" and f["payer"] == "CUSTOMER_SITES" and f["payee"] == "DISCOM" for f in L["flows"])
    assert L["customer_net_cost_inr"] == pytest.approx(-1000.0 * len(mon))
    assert L["discom_net_cost_inr"] == pytest.approx(1000.0 * len(mon))


# ---------------------------------------------------------------------------------------------- simulation
def _have_data():
    try:
        from suryasetu.s300 import provider as PR
        PR.get()
    except Exception:
        return False
    return all((RD.NASA_POWER / f).exists() for f in RD.MUMBAI_CELLS.values())


needs_data = pytest.mark.skipif(not _have_data(), reason="Surya300 package or NASA POWER Mumbai files not available")
SHORT = BR.Config(start="2025-06-01", end="2025-06-06", pre_start="2025-04-01")


@pytest.fixture(scope="module")
def short():
    return BR.simulate(SHORT)


@needs_data
def test_run_reproducible_and_no_leakage(short):
    a = BR.simulate(replace(SHORT, end="2025-06-03"))
    assert a["run_id"] != short["run_id"] and a["run_id"].startswith("BT-")
    cols = [c for c in short["daily"].columns]
    pd.testing.assert_frame_equal(a["daily"][cols], short["daily"][cols].iloc[:3].reset_index(drop=True))  # later days change nothing
    b = BR.simulate(replace(SHORT, end="2025-06-03"))
    assert b["run_id"] == a["run_id"]
    pd.testing.assert_frame_equal(a["daily"], b["daily"])
    assert BR.simulate(replace(SHORT, end="2025-06-02", seed=1))["run_id"] != BR.simulate(replace(SHORT, end="2025-06-02"))["run_id"]


@needs_data
def test_twins_energy_accounting(short):
    d, iv = short["daily"], short["intervals"]
    assert (d.plan_status == "FEASIBLE").all() and d.replans_failed.sum() == 0
    r = iv[iv.period == "report"]
    assert r.managed_kw.notna().all() and iv[iv.period == "pre"].managed_kw.isna().all()
    assert d.added_kwh.sub(d.removed_kwh).to_numpy() == pytest.approx((d.managed_kwh - d.baseline_kwh).to_numpy(), abs=1e-6)
    assert (d.shifted_kwh + d.avoided_kwh).to_numpy() == pytest.approx(d.removed_kwh.to_numpy())
    assert (d.shifted_kwh + d.rebound_kwh).to_numpy() == pytest.approx(d.added_kwh.to_numpy())
    gm = r.managed_kw.to_numpy() - r.pv_kw.to_numpy()
    assert np.clip(gm, 0, None) == pytest.approx(r.managed_import_kw.to_numpy(), abs=1e-6)
    assert (d.forecast_coverage > 0.3).all()


@needs_data
def test_bills_from_the_one_engine(short):
    iv = short["intervals"]
    r = iv[iv.period == "report"]
    fr = pd.DataFrame(dict(ts=r.ts, import_kwh=r.managed_import_kw.to_numpy() * 0.25))
    again = TE.bill_months(fr, short["tariff"], short["contract_demand"], short["contract_unit"],
                           short["pre_history_billing_demand"], dict(pf=0.98))
    assert [b.total_inr for b in again] == pytest.approx([b.total_inr for b in short["bills_managed"]])
    d = short["daily"]
    b = short["bills_managed"][0]
    energy = sum(b.amount(c) for c in ("energy", "tod", "wheeling", "export_credit", "variable_adj", "power_factor"))
    assert d.managed_energy_inr.sum() == pytest.approx(energy, rel=1e-9)
    assert sum(l.amount_inr for l in b.lines) == pytest.approx(b.total_inr)


@needs_data
def test_managed_comfort_no_worse(short):
    d = short["daily"]
    assert d.managed_above_band_ch.sum() <= d.baseline_above_band_ch.sum() + 1.0
    assert d.managed_below_band_ch.sum() < 1.0


@needs_data
def test_replan_from_measured_zone_temperature():
    from suryasetu.core import plan_status as PS
    from suryasetu.core import site_optimiser as SO
    from suryasetu.s300 import business_plan as BP
    site = BP.mall_site("SITE-281")
    pid = next(a["asset_id"] for a in site.assets if a["params"].get("model") == ML.MODEL)
    res = BP.plan_day("SITE-281", "2026-03-20")
    a = BP.actual("SITE-281", "2026-03-20")
    r = SO.replan(site, "2026-03-20 14:00", dict(load_kw=a["load_kw"], pv_kw=a["pv_kw"], zone_c={pid: 25.0}),
                  forecast=BP.forecast("SITE-281", "2026-03-20"), previous=res, state=BP.month_state(site, "2026-03-20"))
    assert r["plan_status"]["status"] == PS.FEASIBLE
    e = next(x for x in r["assets"] if x["asset_id"] == pid)["extra"]
    assert e["temp_c"][56] == pytest.approx(25.0, abs=1e-6)


# ---------------------------------------------------------------------------------------------- committed result
def _latest():
    root = BR.OUT_DIR
    runs = sorted(p for p in root.glob("BT-*") if (p / "savings_statement.json").exists()) if root.exists() else []
    out = []
    for p in runs:
        st = json.loads((p / "savings_statement.json").read_text(encoding="utf-8"))
        if st["config"]["start"] == "2025-04-01" and st["config"]["end"] == "2026-03-31":
            out.append((p, st))
    return out


@pytest.mark.skipif(not _latest(), reason="no committed full-year backtest under results/hackathon/backtest")
def test_full_year_result():
    for p, st in _latest():
        assert p.name == st["run_id"]
        for f in ("daily.parquet", "intervals.parquet", "monthly.csv", "mv_report.md", "ledger.json", "plans.json"):
            assert (p / f).exists(), f
        assert len(list((p / "charts").glob("*.png"))) >= 5
        v = st["headline"]["verified_saving_inr"]
        assert v["p10"] <= v["p50"] <= v["p90"]
        assert st["placebo"]["passed"], "placebo test must pass"
        assert st["ledger"]["ok"]
        assert st["banner"] == "SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION"
        mon = pd.read_csv(p / "monthly.csv")
        assert len(mon) == 12 and mon.true_saving_inr.sum() == pytest.approx(st["headline"]["simulated_true_saving_inr"], rel=1e-6)
        bad = set(mon.loc[mon.true_saving_inr < 0, "month"])
        assert bad <= {b["month"] for b in st["bad_months"]}
        c = st["co2"]
        assert c["grid_tco2"]["base"] == pytest.approx(c["net_import_avoided_kwh"] / 1000 * 0.710, rel=1e-4)  # JSON keeps 4 decimals
        noun = {"Mall": "mall", "Home": "home", "Fertiliser": "plant"}[st["site"].get("kind", "Mall")]
        assert f"not a saving to the {noun}" in st["discom_procurement_view"]["label"]
        md = (p / "mv_report.md").read_text(encoding="utf-8")
        assert "Shifted" in md and "not a saving" in md


def test_assumptions_registered():
    rows = list(csv.reader((ROOT / "data/catalogue/ASSUMPTIONS_REGISTER.csv").read_text(encoding="utf-8").splitlines()))
    ids = {r[0] for r in rows if r}
    assert {f"A-BT-{k:02d}" for k in range(1, 15)} <= ids
    code = (ROOT / "suryasetu/backtest/runner.py").read_text(encoding="utf-8")
    for k in (2, 3, 4, 5):
        assert f"A-BT-0{k}" in code
