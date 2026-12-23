"""WP3 — forecasting service (suryasetu/core/forecasting.py): P10/P50/P90 with split-conformal widening, no future
leakage (as-of the 00:00 issue), the mandatory 7-day same-hour mean baseline, the metrics (MAE, WAPE, P10-P90 coverage
against 80 % +/- 5 pp, daily-peak error), the evaluation record and the Business workspace wiring.

Unit tests use generated data (no dataset); the Business tests use the Surya300 malls and are skipped without the
package. Nothing here is evidence of real-world performance.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from suryasetu.core import forecasting as FC

ROOT = Path(__file__).resolve().parents[1]
H = np.arange(96) / 4
FAST = dict(n_estimators=80)


def synth(n_sites=3, n_days=30, seed=7, start="2025-06-01"):
    """Mall-like load with a weekly pattern, temperature response and noise; solar with day-level cloud."""
    rng = np.random.default_rng(seed)
    rows = []
    for s in range(n_sites):
        scale = 800 + 300 * s
        for d in range(n_days):
            day = pd.Timestamp(start) + dt.timedelta(days=d)
            t_fc = 30 + 4 * np.sin((H - 9) / 24 * 2 * np.pi) + rng.normal(0, 1.0)
            temp = t_fc + rng.normal(0, 0.6, 96)
            shape = 0.3 + 0.7 * ((H >= 10) & (H < 22)) * (1.12 if day.weekday() >= 5 else 1.0)
            load = scale * shape * (1 + 0.02 * (temp - 30)) * (1 + rng.normal(0, 0.04)) + rng.normal(0, 0.03 * scale, 96)
            pv_fc = np.clip(np.sin((H - 6) / 12 * np.pi), 0, None) * 300
            pv = np.clip(pv_fc * rng.uniform(0.6, 1.15) + rng.normal(0, 10, 96) * (pv_fc > 0), 0, 320)
            rows.append(pd.DataFrame(dict(site_id=f"S{s}", ts=pd.date_range(day, periods=96, freq="15min"), load_kw=np.clip(load, 0, None),
                                          pv_kw=pv, temp_c=temp, temp_fc_c=t_fc, pv_fc_kw=pv_fc)))
    return pd.concat(rows, ignore_index=True)


@pytest.fixture(scope="module")
def hist():
    return synth()


@pytest.fixture(scope="module")
def sites(hist):
    return {s: FC.site_days(hist, s, 320.0) for s in ("S0", "S1", "S2")}


DAY = pd.Timestamp("2025-06-25").date()


@pytest.fixture(scope="module")
def model(sites):
    return FC.LoadForecaster(params=FAST).fit(sites, DAY)


# ---------------------------------------------------------------------------------------------- as-of
def test_asof_keeps_only_earlier_observations(hist):
    v = FC.asof(hist, "2025-06-25 00:00")
    assert v["ts"].max() < pd.Timestamp("2025-06-25") and len(v) == 24 * 96 * 3


def test_no_future_leakage(hist, model, sites):
    """Changing anything recorded on or after the issue day changes nothing in the forecast."""
    h2 = hist.copy()
    fut = h2["ts"] >= pd.Timestamp(DAY)
    h2.loc[fut, ["load_kw", "pv_kw", "temp_c"]] *= 3.7
    s2 = {s: FC.site_days(h2, s, 320.0) for s in sites}
    m2 = FC.LoadForecaster(params=FAST).fit(s2, DAY)
    for s in sites:
        a, b = model.predict(sites[s], DAY), m2.predict(s2[s], DAY)
        for q in ("p10", "p50", "p90"):
            assert np.array_equal(a[q], b[q])
    assert FC.baseline_7day(sites["S0"], DAY) == pytest.approx(FC.baseline_7day(s2["S0"], DAY))


def test_too_little_history_is_refused(sites):
    with pytest.raises(FC.InsufficientHistory):                                   # 06-08..06-13: six training days
        FC.LoadForecaster(params=FAST).fit(sites, "2025-06-14")
    assert FC.LoadForecaster(params=FAST, calib_days=0).fit(sites, "2025-06-15").n_train_days == 7


def test_model_cannot_forecast_before_its_issue(model, sites):
    with pytest.raises(ValueError):
        model.predict(sites["S0"], DAY - dt.timedelta(days=1))


def test_training_uses_only_days_before_issue(model):
    assert model.issue == DAY and all(d < str(DAY) for d in model.calibration_days)
    assert model.n_train_days == (DAY - pd.Timestamp("2025-06-08").date()).days   # days 8..24 have 7 lag days


# ---------------------------------------------------------------------------------------------- outputs
def test_quantiles_ordered_nonnegative_and_widened(model, sites):
    f = model.predict(sites["S1"], DAY)
    assert (f["p10"] <= f["p50"] + 1e-9).all() and (f["p50"] <= f["p90"] + 1e-9).all() and (f["p10"] >= 0).all()
    assert model.margin >= 0 and len(model.calibration_days) == 4


def test_baseline_is_the_7day_same_hour_mean(sites):
    S = sites["S2"]
    i = S.idx(DAY)
    assert FC.baseline_7day(S, DAY) == pytest.approx(S.load[i - 7:i].mean(axis=0))
    assert FC.baseline_7day(S, S.dates[6]) is None                                  # needs seven previous days


def test_missing_intervals_are_never_filled(hist):
    h2 = hist.drop(index=hist.index[(hist["site_id"] == "S0") & (hist["ts"] >= pd.Timestamp("2025-06-20 10:00"))
                                    & (hist["ts"] < pd.Timestamp("2025-06-20 11:00"))])
    S = FC.site_days(h2, "S0", 320.0)
    i = S.idx("2025-06-20")
    assert np.isnan(S.load[i, 40:44]).all() and not np.isnan(S.load[i, :40]).any()
    s2 = dict(S0=S)
    m = FC.LoadForecaster(params=FAST, calib_days=0).fit(s2, "2025-06-21")
    assert m.n_train_days == 12                                                      # 06-08..06-20 minus the gap day
    assert not np.isnan(FC.baseline_7day(S, "2025-06-22")).any()                     # nan-mean over the six others


def test_forecast_day_is_planner_ready(sites):
    f = FC.forecast_day(sites, "S0", DAY, FC.LoadForecaster(params=FAST).fit(sites, DAY))
    for k in ("base_q10", "base_q50", "base_q90", "pv_q10", "pv_q50", "pv_q90", "temp_c"):
        assert len(f[k]) == 96
    assert f["issue"] == f"{DAY} 00:00 IST" and "as of" in f["provenance"]
    assert f["pv_q50"] == pytest.approx(sites["S0"].pv_fc[sites["S0"].idx(DAY)])      # P50 = the point forecast
    assert (f["pv_q90"] <= 320 + 1e-9).all() and (f["pv_q10"] >= 0).all()


# ---------------------------------------------------------------------------------------------- metrics
def test_metric_definitions():
    y = np.array([[10.0, 20.0, 30.0, 40.0]])
    p = np.array([[12.0, 18.0, 30.0, 36.0]])
    m = FC.metrics(y, p, p - 3, p + 3)
    assert m["mae_kw"] == pytest.approx(2.0)
    assert m["wape_pct"] == pytest.approx(8 / 100 * 100)
    assert m["coverage_p10_p90_pct"] == pytest.approx(75.0) and m["coverage_verdict"] == "on target"
    assert m["peak_mae_kw"] == pytest.approx(4.0) and m["peak_bias_kw"] == pytest.approx(-4.0)
    assert m["below_p10_pct"] == pytest.approx(0.0) and m["above_p90_pct"] == pytest.approx(25.0)
    assert FC.metrics(y, p, p - 1, p + 1)["coverage_verdict"] == "under-covers"
    assert FC.metrics(y, p, p - 9, p + 9)["coverage_verdict"] == "over-covers"


def test_evaluation_record_and_deterministic_run_id(sites, tmp_path, monkeypatch):
    monkeypatch.setattr(FC, "OUT_DIR", tmp_path)
    monkeypatch.setattr(FC, "ROOT", tmp_path)
    days = [dt.date(2025, 6, 24) + dt.timedelta(days=k) for k in range(4)]
    r = FC.evaluate(sites, days, refit_every=2, label="unit", params=FAST)
    r2 = FC.evaluate(sites, days, refit_every=2, label="unit", params=FAST)
    assert r["run_id"] == r2["run_id"] and r["run_id"].startswith("FC-")
    saved = json.loads((tmp_path / f"{r['run_id']}.json").read_text(encoding="utf-8"))
    for k in ("service", "baseline_7day"):
        for m in ("mae_kw", "wape_pct", "coverage_p10_p90_pct", "peak_mae_kw"):
            assert m in saved["results"][k]
    assert saved["results"]["service"]["n_site_days"] == 12
    assert saved["target_coverage_pct"] == 80 and saved["coverage_tolerance_pp"] == 5
    assert {"service", "baseline_7day"} <= set(saved["solar"])
    assert all(p["fitted_as_of"] <= p["date"] for p in saved["per_site_day"])         # never fitted on the test day
    assert all(p["fitted_as_of"] >= str(min(days)) for p in saved["per_site_day"])
    assert saved["results"]["baseline_7day"]["mae_kw"] > 0 and "below_p10_pct" in saved["results"]["service"]
    assert saved["verdict"]["coverage"] in ("on target", "under-covers", "over-covers")


def test_assumptions_registered():
    rows = list(csv.reader(open(ROOT / "data/catalogue/ASSUMPTIONS_REGISTER.csv", encoding="utf-8")))
    ids = {r[0]: r for r in rows}
    for a in ("A-FC-01", "A-FC-02", "A-FC-03", "A-FC-04"):
        assert a in ids and len(ids[a]) == len(rows[0])
    assert all(len(r) == len(rows[0]) for r in rows if r and r[0].startswith(("A-TAR", "A-OPT", "A-FC")))


def test_one_quantile_and_conformal_implementation():
    src = (ROOT / "suryasetu/forecast.py").read_text(encoding="utf-8")
    assert "conformal_margin(self._scores[name]" in src and "fit_quantile_models(X, Y)" in src
    core = (ROOT / "suryasetu/core/forecasting.py").read_text(encoding="utf-8")
    assert "from ..forecast import conformal_margin, fit_quantile_models" in core and "LGBMRegressor" not in core


# ---------------------------------------------------------------------------------------------- Business wiring
os.environ.setdefault("SURYASETU_PRODUCT_ROOT", tempfile.mkdtemp(prefix="ss_product_"))
from suryasetu.s300 import provider as PR  # noqa: E402

try:
    PR.get()
    _SKIP = None
except PR.DataUnavailable as e:  # pragma: no cover
    _SKIP = str(e)
needs_package = pytest.mark.skipif(_SKIP is not None, reason=f"Surya300 package not available: {_SKIP}")


@needs_package
def test_business_forecast_replaces_fixed_bands():
    from suryasetu.s300 import business_plan as BP
    f = BP.forecast("SITE-281", "2026-03-20")
    assert f["source"] == "service" and "LightGBM" in f["provenance"]
    q50, q90 = np.asarray(f["base_q50"]), np.asarray(f["base_q90"])
    ratio = q90[q50 > 1] / q50[q50 > 1]
    assert not np.allclose(ratio, 1.22, atol=1e-3)                                  # no longer the fixed +22 % band
    assert f["model"]["fitted_as_of"] == "2026-03-20" and f["model"]["train_days"] >= 7
    assert BP.forecast("SITE-281", BP.SERVICE_FROM)["source"] == "service"
    early = BP.forecast("SITE-281", "2026-03-15")                                   # six training days
    assert early["source"] == "package fallback" and "fewer than" in early["provenance"]
    r = BP.plan_day("SITE-281", "2026-03-20")
    assert "LightGBM" in r["provenance"]["forecast"]
    assert r["site"]["base_q90"] == pytest.approx(np.round(q90, 3).tolist(), abs=1e-3)


@needs_package
def test_committed_evaluation_record():
    recs = sorted((ROOT / "results/hackathon/forecast_eval").glob("FC-*.json"))
    assert recs, "run tools/forecast_eval.py"
    r = json.loads(recs[-1].read_text(encoding="utf-8"))
    assert r["data_provenance"] == "SYNTHETIC" and r["sites"][0] == "SITE-281"
    assert {"service", "baseline_7day", "reference"} <= set(r["results"])
    assert r["test_days"][0] >= "2026-03-16" and r["refit_every_days"] == 1
    for m in ("mae_kw", "wape_pct", "coverage_p10_p90_pct", "peak_mae_kw", "below_p10_pct", "above_p90_pct"):
        assert m in r["results"]["service"] and m in r["results"]["baseline_7day"]
