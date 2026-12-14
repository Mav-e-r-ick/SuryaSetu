"""Stage 3.5: heavy-day M&V investigation module (research path only; the accepted method must stay unchanged)."""
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from suryasetu import mv_heavy as H
from suryasetu.config import BLOCKS
from suryasetu.mv_design import _fit_predict

ROOT = Path(__file__).resolve().parents[1]
ACCEPTED_MV_SHA256 = "2bf0e0b6493c25a1823aea9672bca1f92781afa5a710fbea29e2715839bfd4ee"   # tag stage1-mv-accepted


def test_accepted_stage1_method_is_unchanged():
    h = hashlib.sha256((ROOT / "suryasetu" / "mv_design.py").read_bytes()).hexdigest()
    assert h == ACCEPTED_MV_SHA256, "mv_design.py changed: a production M&V change needs its own reviewed stage"


def _world(D=200, seed=1, rho=0.0, sel_noise=6.0):
    """Synthetic year: evening-shaped load driven by temperature plus a day effect u_d (AR(1) with `rho`)
    that weather cannot explain and that shows in the WHOLE day (pre-event hours included)."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2020-01-01", periods=D)
    temp = 25 + 8 * np.sin(np.arange(D) / 30)[:, None] + np.linspace(-4, 4, BLOCKS)[None, :]
    ghi = np.clip(np.sin(np.linspace(0, np.pi, BLOCKS)), 0, None)[None, :].repeat(D, 0)
    w = H.day_weather(temp, ghi, dates)
    shape = 1 + np.exp(-0.5 * ((np.arange(BLOCKS) - 80) / 8) ** 2)
    u = np.zeros(D)
    for d in range(D):
        u[d] = (rho * u[d - 1] if d else 0) + rng.normal(0, sel_noise)
    Y = (40 + 2.0 * w["tmax"])[:, None] * shape[None, :] + u[:, None] * shape[None, :]
    return dates, Y, w, u


def test_stage1_spec_is_the_accepted_regression():
    _, Y, w, _ = _world()
    bl = H.Baseliner(Y, w)
    tr = np.ones(len(Y), bool)
    tr[50] = False
    assert np.array_equal(bl.predict(H.Spec(), 50, tr), _fit_predict(Y, H.X_stage1(w), 50, tr, 28))


def test_outcome_selection_biases_weather_baseline_and_same_day_adjustment_removes_it():
    _, Y, w, u = _world(seed=3)
    bl = H.Baseliner(Y, w)
    days = np.arange(40, 160)
    sel = days[np.argsort(-u[days])[:12]]                    # selected BECAUSE the day came out high (oracle)
    tr = np.ones(len(Y), bool)
    tr[sel] = False
    e0 = [H.estimate(bl.predict(H.Spec(), d, tr), Y[d])[0] for d in sel]
    e1 = [H.estimate(bl.predict(H.Spec(adj="late_16_18"), d, tr), Y[d])[0] for d in sel]
    assert np.mean(e0) < -5                                  # baseline under-predicts -> effect under-credited
    assert abs(np.mean(e1)) < 0.5 * abs(np.mean(e0))
    rnd = np.random.default_rng(0).choice(days, 12, replace=False)
    tr2 = np.ones(len(Y), bool)
    tr2[rnd] = False
    e2 = [H.estimate(bl.predict(H.Spec(), d, tr2), Y[d])[0] for d in rnd]
    assert abs(np.mean(e2)) < abs(np.mean(e0))               # random selection: much smaller bias


def test_adjustment_cap_bounds_the_shift():
    _, Y, w, _ = _world()
    bl = H.Baseliner(Y, w)
    tr = np.ones(len(Y), bool)
    tr[60] = False
    obs = Y[60] + 1000.0
    p0 = bl.predict(H.Spec(), 60, tr)
    p = bl.predict(H.Spec(adj="late_16_18", cap=0.2), 60, tr, observed_d=obs)
    a, b = H.ADJ_WINDOWS["late_16_18"]
    assert np.allclose(p - p0, 0.2 * p0[a:b].mean())


def test_lag_correction_recovers_persistent_day_effect():
    _, Y, w, u = _world(rho=1.0, sel_noise=0.0, seed=4)
    u2 = np.repeat(np.random.default_rng(5).normal(0, 10, 20), 10)       # piecewise-constant day effect
    Y = Y + u2[:, None]
    bl = H.Baseliner(Y, w)
    tr = np.ones(len(Y), bool)
    d = 95                                                   # yesterday (94) is in the same 10-day block
    tr[d] = False
    e_lag = H.estimate(bl.predict(H.Spec(lag_rho=1.0), d, tr, resid_cache={}), Y[d])[0]
    e0 = H.estimate(bl.predict(H.Spec(), d, tr), Y[d])[0]
    assert abs(e_lag) < abs(e0) or abs(e0) < 1e-6


def test_noise_free_weather_load_has_no_placebo_error():
    _, Y, w, _ = _world(sel_noise=0.0)
    bl = H.Baseliner(Y, w)
    tr = np.ones(len(Y), bool)
    for spec in (H.Spec(), H.Spec(base="weather_ext", ridge=1e-6)):
        e = H.placebo_errors(bl, spec, tr, days=np.arange(40, 60))
        assert np.nanmax(np.abs(e)) < 1e-3


def test_conditions_and_split():
    assert list(H.condition_of([0.5, 0.8, 0.85, 0.9, 1.2])) == ["ordinary", "high", "high", "extreme", "extreme"]
    ex = H.ex_ante_condition([5, 1, 9, 3, 7, 2], dict(extreme=1, high=2))
    assert list(ex) == ["high", "ordinary", "extreme", "ordinary", "high", "ordinary"]
    held = H.week_split(pd.date_range("2020-01-01", periods=14))
    assert held[0] and not held[5]                           # 1 Jan 2020 is ISO week 1 (held-out); 6 Jan week 2


def test_interval_pool_excludes_the_day_and_neighbours_and_uses_ex_ante_stratum():
    err = np.arange(40, dtype=float)
    strata = np.array(["ordinary"] * 20 + ["extreme"] * 20)
    p = H.pool_for(err, 30, strata)
    assert 29 not in p and 30 not in p and 31 not in p and set(p) <= set(range(20, 40))
    assert len(H.pool_for(err, 30)) == 37


def test_similar_day_uses_same_day_type():
    dates, Y, w, _ = _world()
    Y = Y + 100 * w["weekend"][:, None]
    bl = H.Baseliner(Y, w)
    tr = np.ones(len(Y), bool)
    d = int(np.where(w["weekend"] == 1)[0][10])
    tr[d] = False
    p = bl.predict(H.Spec(base="similar_day", k=3), d, tr)
    assert p.mean() > Y[~w["weekend"].astype(bool)].mean() + 50


def test_preregistered_criteria_are_fixed():
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import mv_heavy_investigation as I
    assert I.CRITERIA == dict(max_abs_bias_kw=2.0, min_coverage_pct=80.0, max_abs_managed_bias_kw=2.0,
                              min_managed_coverage_pct=80.0, robust_scenarios_needed=2)
    assert I.CAMPAIGN == dict(k=10, reps=100, subset=0.5, seed=35)
