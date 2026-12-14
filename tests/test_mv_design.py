"""Stage 1 M&V: the corrected estimators recover KNOWN counterfactual effects, and the original method does not.

All synthetic and fast (no external data): each test builds a world where the true effect is set by construction.
"""
from types import SimpleNamespace

import numpy as np
import pytest

from suryasetu import mv_design as M
from suryasetu.config import BLOCKS, Config, block_of
from suryasetu.simulate import flatten, run_day
from suryasetu.twin import build_fleet, day_inputs

T = np.arange(BLOCKS)


def _profile(peak_block=90, height=60.0, width=6.0):
    return 60 + 25 * np.exp(-((T - 34) / 8) ** 2) + height * np.exp(-((T - peak_block) / width) ** 2)


def _effect(k_kw=10.0, rebound_kw=4.0):
    """Known intervention: -k kW from 19:00 to 23:00, +rebound kW from 00:00 to 06:00."""
    d = np.zeros(BLOCKS)
    d[block_of(19):block_of(23)] = k_kw
    d[:block_of(6)] = -rebound_kw
    return d


# ----------------------------------------------------------------------------------------- definitions
def test_aligned_metrics_are_exact_on_a_known_effect():
    b = _profile(peak_block=86)                                             # peak hour 21:00-22:30, inside the effect
    s = b - _effect(10.0, 4.0)
    m = M.true_effect(b, s)
    assert m["window_avg_kw"] == pytest.approx(10.0 * 16 / 24)          # 4 h of 10 kW inside a 6 h window
    assert m["window_energy_kwh"] == pytest.approx(40.0)
    assert m["rebound_kwh"] == pytest.approx(24.0)                       # 6 h x 4 kW
    assert m["net_energy_kwh"] == pytest.approx(16.0)
    assert m["solar_added_kwh"] == pytest.approx(0.0)
    assert m["peak_interval_kw"] == pytest.approx(10.0)                  # baseline peak hour lies inside the effect


def test_peak_blocks_are_shared_by_estimate_and_truth():
    b = _profile(peak_block=88)
    pk = M.peak_blocks(b)
    assert len(pk) == M.PEAK_K and all(M.W_START <= p < M.W_END for p in pk)
    assert 88 in pk


def test_legacy_max_to_max_is_biased_on_peaky_days_and_new_definition_is_not():
    """A smooth average forecast loses most of a real day's peak (the 0.98-of-15.35 kW failure)."""
    rng = np.random.default_rng(0)
    days = [_profile(peak_block=int(rng.integers(80, 95)), height=60 + rng.normal(0, 8)) + rng.normal(0, 3, BLOCKS)
            for _ in range(60)]
    F = np.mean(days, axis=0)                                              # what a P50 forecast looks like
    eff = np.zeros(BLOCKS)
    eff[block_of(18):] = 12.0                                              # flat 12 kW cut over the whole window
    legacy_err, new_err = [], []
    for b in days:
        s = b - eff
        true_peak = M.true_effect(b, s)["peak_demand_change_kw"]
        legacy_err.append(M.legacy_deployable_peak(F, s) - true_peak)
        new_err.append(M.metrics_from_delta(b - s, M.peak_blocks(b))["peak_interval_kw"] - 12.0)
    assert np.mean(legacy_err) < -5.0                                      # systematically too low
    assert np.allclose(new_err, 0.0)


# ----------------------------------------------------------------------------------------- event-day design
def _synthetic_year(seed, effect, n_events=20, effect_scale=None):
    rng = np.random.default_rng(seed)
    D = 366
    doy = np.arange(D)
    tmax = 30 + 9 * np.sin(2 * np.pi * (doy - 100) / 366) + rng.normal(0, 2, D)
    tmin = tmax - 11 + rng.normal(0, 1.5, D)
    wk = (doy % 7) >= 5
    level = np.zeros(D)
    for d in range(1, D):                                                  # autocorrelated day-to-day drift
        level[d] = 0.6 * level[d - 1] + rng.normal(0, 3)
    base = np.array([_profile(height=40 + 1.5 * (tmax[d] - 25)) * (1 + 0.05 * wk[d]) + level[d] +
                     rng.normal(0, 4, BLOCKS) for d in range(D)])
    ev = np.sort(rng.choice(np.arange(20, D - 20), n_events, replace=False))
    obs = base.copy()
    scale = np.ones(n_events) if effect_scale is None else effect_scale(rng, n_events)
    for j, d in enumerate(ev):
        obs[d] = base[d] - scale[j] * effect
    mask = np.zeros(D, bool)
    mask[ev] = True
    return base, obs, M.day_features(tmax, tmin, wk), mask, ev


@pytest.mark.parametrize("k_kw", [3.0, 15.0])
def test_event_day_estimator_recovers_known_effect_with_calibrated_intervals(k_kw):
    eff = _effect(k_kw, 0.25 * k_kw)
    cover_day, cover_camp, widths, errs = [], [], [], []
    for rep in range(40):
        base, obs, X, mask, ev = _synthetic_year(rep, eff, effect_scale=lambda r, n: r.uniform(0.5, 1.5, n))
        res = M.event_day_verify(obs, X, mask, n_boot=400, seed=rep)
        truths = []
        for j, d in enumerate(res.event_days):
            t = M.true_effect(base[d], obs[d], pk=res.peak_blocks[j])["window_avg_kw"]
            truths.append(t)
            cover_day.append(res.pi_lo["window_avg_kw"][j] <= t <= res.pi_hi["window_avg_kw"][j])
            errs.append(res.estimates["window_avg_kw"][j] - t)
        c = res.campaign["window_avg_kw"]
        cover_camp.append(c["lo"] <= np.mean(truths) <= c["hi"])
        widths.append(c["hi"] - c["lo"])
    assert abs(np.mean(errs)) < 0.15 * k_kw + 0.5                          # unbiased within noise
    assert np.mean(cover_day) >= 0.85                                      # nominal 90%
    assert np.mean(cover_camp) >= 0.80
    assert np.mean(widths) < 2.0 * k_kw + 4.0                              # not trivially wide


def test_event_day_placebo_errors_are_centred():
    base, obs, X, mask, _ = _synthetic_year(1, _effect(10.0, 2.0))
    res = M.event_day_verify(obs, X, mask, n_boot=200)
    assert abs(res.placebo["window_avg_kw"]["bias"]) < 1.0
    assert res.placebo["window_avg_kw"]["n"] > 300


# ----------------------------------------------------------------------------------------- holdout design
def _synthetic_homes(seed, per_home_kw, n_clusters=60, copies=3):
    rng = np.random.default_rng(seed)
    cluster = np.repeat(np.arange(n_clusters), copies)
    H = len(cluster)
    shape = _profile() / 100.0
    scale = rng.lognormal(0, 0.35, n_clusters)[cluster] * rng.lognormal(0, 0.15, H)
    pre = np.array([scale[:, None] * shape * rng.lognormal(0, 0.1, (H, 1)) + rng.normal(0, 0.05, (H, BLOCKS))
                    for _ in range(14)])
    base = scale[:, None] * shape * rng.lognormal(0, 0.1, (H, 1)) + rng.normal(0, 0.05, (H, BLOCKS))
    eligible = rng.random(H) < 0.6
    treated = np.zeros(H, bool)
    idx = np.where(eligible)[0]
    treated[rng.choice(idx, len(idx) // 2, replace=False)] = True
    effect = np.zeros(BLOCKS)
    effect[block_of(19):block_of(23)] = per_home_kw
    effect[:block_of(5)] = -0.3 * per_home_kw
    event = base - treated[:, None] * effect
    true_delta = (base - event).sum(0)
    return event, base, pre, treated, eligible, cluster, true_delta


@pytest.mark.parametrize("did", [True, False])
def test_holdout_estimator_covers_known_effect(did):
    cover, errs, widths = [], [], []
    for rep in range(40):
        event, base, pre, tr, el, cl, true_delta = _synthetic_homes(rep, 0.25)
        res = M.holdout_verify(event, tr, el, cl, pre_home_kw=pre if did else None, n_boot=300, seed=rep)
        t = M.metrics_from_delta(true_delta, res.peak_blocks)["window_avg_kw"]
        cover.append(res.lo["window_avg_kw"] <= t <= res.hi["window_avg_kw"])
        errs.append(res.estimate["window_avg_kw"] - t)
        widths.append(res.hi["window_avg_kw"] - res.lo["window_avg_kw"])
    assert np.mean(cover) >= 0.80
    assert abs(np.mean(errs)) < 2.0
    assert np.isfinite(np.mean(widths))


# ----------------------------------------------------------------------------------------- dispatch ledger
def test_ledger_separates_commanded_acknowledged_delivered():
    ref = np.full((3, BLOCKS), 2.0)
    cmd = np.zeros((3, BLOCKS))                                             # all three told to switch off
    got = cmd.copy()
    got[2] = 2.0                                                            # device 2 did not acknowledge
    got[0, block_of(20):block_of(21)] = 2.0                                  # household overrode device 0 for an hour
    forced = np.zeros((3, BLOCKS), bool)
    forced[0, block_of(20):block_of(21)] = True
    run = SimpleNamespace(cmd_kw=cmd, dev_kw=got, ack=np.array([True, True, False]), forced=forced)
    led = M.dispatch_ledger(SimpleNamespace(dev_kw=ref), run)
    w = led["window"]
    assert w["commanded_avg_kw"] == pytest.approx(6.0)
    assert w["acknowledged_avg_kw"] == pytest.approx(4.0)
    assert w["delivered_avg_kw"] == pytest.approx(4.0 - 2.0 * 4 / 24)
    assert led["acknowledged"] == 2 and led["override_device_blocks"] == 4


# ----------------------------------------------------------------------------------------- simulator unchanged
@pytest.fixture(scope="module")
def world():
    cfg = Config()
    homes = build_fleet(cfg)
    act = day_inputs(cfg, homes, np.random.default_rng(3), 43, 30.5, 0.05, noise=0.0)
    return cfg, homes, act


def test_ack_none_equals_all_acknowledged_and_records_commands(world):
    cfg, homes, act = world
    fc = dict(base=act.base_kw.sum(0), solar=act.solar_kw.sum(0), temp=act.temp, price=act.price)
    n = len(flatten(homes))
    r0 = run_day(cfg, homes, act, "offline")
    r1 = run_day(cfg, homes, act, "offline", ack=np.ones(n, bool))
    assert np.array_equal(r0.net_kw, r1.net_kw) and np.array_equal(r0.dev_kw, r1.dev_kw)
    assert r0.cmd_kw.shape == (n, BLOCKS) and r0.forced.shape == (n, BLOCKS)
    rb = run_day(cfg, homes, act, "baseline")
    r2 = run_day(cfg, homes, act, "offline", ack=np.zeros(n, bool))           # nobody acknowledges
    assert np.allclose(r2.net_kw, rb.net_kw)                                  # = no intervention
    assert not np.allclose(r2.cmd_kw, rb.cmd_kw)                              # but commands were still issued
    _ = fc
