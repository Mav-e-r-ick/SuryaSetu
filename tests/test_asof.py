"""Stage 4D: as-of data layer. Four data-integrity issues (L1-L4) and the leakage tests of the Stage 4D plan.
Real data (CEEW 2020 meters). Copy-home contamination (L3) is tested separately from future-data leakage (L1/L2)."""
import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from suryasetu import asof as A
from suryasetu import feeder as F
from suryasetu import realdt as R
from suryasetu.simulate import flatten

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def rd():
    return R.load_real(verbose=False)


@pytest.fixture(scope="module")
def net(rd):
    return F.Network(F.FeederConfig.load("three_dt_reference"), rd)


def _fresh_net(rd, name="three_dt_reference", asof=False):
    n = F.Network(F.FeederConfig.load(name), rd)
    if asof:
        A.enable(n)
    return n


# ---------------------------------------------------------------- L1/L2: future-data leakage (tests 1, 2, 5)
def test_history_src_is_backward_only_exhaustive(rd):
    """Test 1a (L1): every history-view source index is <= its own day (exhaustive over 366 days x 84 meters), and
    it is a live day or MISSING."""
    hs = A.history_src(rd)
    nd, nm = hs.shape
    k = np.arange(nd)[:, None]
    assert (hs <= k).all()
    src = np.asarray(rd.src)
    # identical to the accepted layer except where it used a later day (those keep the dead reading itself)
    assert np.array_equal(hs[src <= k], src[src <= k]) and (hs[src > k] == np.broadcast_to(k, src.shape)[src > k]).all()
    assert (src != hs).mean() == pytest.approx(0.0299, abs=0.0002)
    # the accepted layer does contain later-day sources (the issue being fixed)
    assert (np.asarray(rd.src) > np.arange(nd)[:, None]).any()


def test_asof_forecast_history_never_reaches_issue_day_exhaustive(rd):
    """Test 1b (L1): for every issue day and every home of the reference feeder, every history index used for the
    planner's forecast inputs is < the issue day (exhaustive: 366 days x 408 homes x 7 history days)."""
    n = _fresh_net(rd, asof=True)
    nd = rd.ac.shape[0]
    for dt in n.dt.values():
        for d in range(nd):
            for m, sh in dt.picks:
                for j in range(1, 8):
                    q = dt._day_idx(d - j, sh, m, hist=True)
                    assert q == A.MISSING or q < d, (d, m, sh, j, q)


def test_perturbing_future_meter_days_cannot_change_an_asof_forecast(rd):
    """Test 2 (L1): perturb every meter reading on the issue day and later; as-of forecast inputs (AC/pump b_fc and
    the as-of persistence forecast) are unchanged. Negative control: the ACCEPTED persistence forecast does change
    on the same perturbation (the forward-fill path), so the test has power."""
    src = np.asarray(rd.src)
    nd = src.shape[0]
    d = next(dd for dd in range(150, nd) if (src[dd - 7:dd] >= dd).any())   # a day the accepted path leaks into
    date = rd.dates[d]
    n0 = _fresh_net(rd, asof=True)
    t = n0.cfg.transformers[0].id
    dt0 = n0.dt[t]
    h0, _ = dt0.day(date)
    p0 = A.persistence_forecast_asof(dt0, date)
    acc0 = R.persistence_forecast(_fresh_net(rd).dt[t], date)

    rd2 = copy.copy(rd)
    rng = np.random.default_rng(3)
    for k in ("ac", "burst", "resid", "total"):
        arr = getattr(rd, k).astype(float).copy()
        arr[d:] = arr[d:] * 3.0 + rng.uniform(0, 2.0, arr[d:].shape)
        setattr(rd2, k, arr)
    daily = rd2.total.sum(axis=1) * R.DT_H
    rd2.live = daily >= R.DEAD_KWH
    rd2.live[:d] = np.asarray(rd.live)[:d]          # a reading cannot change what was already recorded
    rd2.src = np.asarray(rd.src).copy()
    for m in range(rd2.live.shape[1]):              # re-run the ACCEPTED imputation on the perturbed data
        for dd in np.where(~rd2.live[:, m])[0]:
            back = [k for k in range(dd - 1, max(dd - 15, -1), -1) if rd2.live[k, m]]
            fwd = [k for k in range(dd + 1, min(dd + 15, nd)) if rd2.live[k, m]]
            rd2.src[dd, m] = back[0] if back else (fwd[0] if fwd else dd)
    A.reset_cache(rd2)
    n1 = _fresh_net(rd2, asof=True)
    dt1 = n1.dt[t]
    # enrolment is an input held fixed here; its own full-year dependence is issue L4 (tested separately)
    dt1._has_ac, dt1._has_burst = dt0.has_ac, dt0.has_burst
    h1, _ = dt1.day(date)
    for a, b in zip(flatten(h0), flatten(h1)):
        if "b_fc" in a.params:
            assert np.array_equal(a.params["b_fc"], b.params["b_fc"])
    assert np.allclose(A.persistence_forecast_asof(dt1, date), p0, atol=0)
    dta = _fresh_net(rd2).dt[t]
    dta._has_ac, dta._has_burst = dt0.has_ac, dt0.has_burst
    acc1 = R.persistence_forecast(dta, date)
    assert not np.allclose(acc1, acc0), "negative control: the accepted forecast should see the perturbation"


def test_no_start_of_year_later_day_path_in_history(rd):
    """Test 5 (L2): in the first two weeks the accepted copy path may use a LATER day (k = d - shift); the as-of
    history view returns MISSING instead and never an index >= the issue day."""
    n = _fresh_net(rd, asof=True)
    later_seen = False
    for dt in n.dt.values():
        for d in range(0, 14):
            for m, sh in dt.picks:
                for j in range(1, 8):
                    acc = dt._day_idx(max(d - j, 0), sh, m)           # accepted path
                    later_seen |= acc >= d
                    q = dt._day_idx(d - j, sh, m, hist=True)
                    assert q == A.MISSING or q < d
    assert later_seen, "the accepted start-of-year path should exist (it is the issue being blocked)"


def test_forward_fill_exposure_matches_audit(rd):
    e = A.forward_fill_exposure(rd)
    assert e["forward_filled_meter_days_pct"] == pytest.approx(2.99, abs=0.01)
    assert e["history_window_meter_days_from_issue_day_or_later_pct"] == pytest.approx(1.84, abs=0.01)
    assert e["max_forward_gap_days"] == 14


# ---------------------------------------------------------------- default path bit-identical (tests 3, 4)
def test_asof_off_is_default_and_history_view_requires_it(net):
    dt = next(iter(net.dt.values()))
    assert dt.asof is False
    with pytest.raises(ValueError):
        dt.day(pd.Timestamp("2020-07-20"), view="history")


@pytest.mark.parametrize("date", ["2020-02-15", "2020-07-20", "2020-09-23"])
def test_asof_on_changes_only_forecast_fields_never_realised_inputs(rd, date):
    """Test 4: with the flag ON, what households actually draw (base, PV, every device's b, EV sessions, price,
    temperature) is identical to the accepted layer; only forecast fields (b_fc, and AC availability from it) may
    differ."""
    off, on = _fresh_net(rd), _fresh_net(rd, asof=True)
    for t in off.dt:
        h0, a0 = off.dt[t].day(pd.Timestamp(date))
        h1, a1 = on.dt[t].day(pd.Timestamp(date))
        for arr in ("base_kw", "solar_kw", "price", "temp", "irr"):
            assert np.array_equal(getattr(a0, arr), getattr(a1, arr))
        for x, y in zip(flatten(h0), flatten(h1)):
            assert x.kind == y.kind and np.array_equal(x.baseline_kw, y.baseline_kw)
            for k in ("b", "need_kwh", "need_due", "avail", "need_fc", "avail_fc"):
                if k == "avail" and x.kind == "ac":
                    continue                    # AC planner availability = (b_fc > 0): a forecast field by design
                if k in x.params:
                    assert np.array_equal(np.asarray(x.params[k]), np.asarray(y.params[k])), k


def test_default_path_reproduces_accepted_stage4b_unit(rd):
    """Test 3: with the flag OFF (default), the independent-SuryaSetu realised net load of an accepted Stage 4B
    unit is reproduced bit for bit from the git-ignored Stage 4B cache (skipped if the cache is absent)."""
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import feeder_compare as FC
    from suryasetu import feeder_opt as FO
    try:
        fams, jobs = FC.units()
    except FileNotFoundError:
        pytest.skip("Stage 4B cache not present")
    job = next((j for j in jobs if "uc_pv_mix" in j[3] and j[1] == "2020-08-15"), None)
    f = FC.CACHE / f"{job[0]}_{job[1]}.json" if job else None
    if not f or not f.exists():
        pytest.skip("Stage 4B cache not present")
    ref = json.loads(f.read_text(encoding="utf-8"))
    n = F.Network(F.FeederConfig.load("uc_pv_mix"), rd)
    runs, _ = FO.chain_feeder(n, pd.Timestamp(job[1]), "independent")
    for (h, a, r), t in zip(runs, [x.id for x in n.cfg.transformers]):
        # the Stage 4B cache stores net load rounded to 4 decimals (feeder_compare._tx_record)
        assert np.array_equal(np.round(np.asarray(r.net_kw), 4), np.asarray(ref["strategies"]["independent"][t]["net"]))


# ---------------------------------------------------------------- L3: copy-home contamination (test 7)
def test_replay_share_is_measured_and_reported(net):
    rs = A.replay_share(net, "2020-07-20")
    assert rs["feeder"]["copies"] == 324 and rs["feeder"]["homes"] == 408
    assert rs["feeder"]["copy_base_energy_pct"] == pytest.approx(80, abs=1.5)
    assert all(rs[t]["unique_meters"] < rs[t]["homes"] for t in net.dt)


# ---------------------------------------------------------------- L4: enrolment decided on the full year
def test_enrolment_asof_uses_only_days_before_cutoff(rd, net):
    dt = next(iter(net.dt.values()))
    cut = int((pd.Timestamp("2020-06-01") - pd.Timestamp(rd.dates[0])).days)
    args = (R.ENROL_AC_KWH_DAY, R.ENROL_PUMP_KWH_DAY, dt.burst_share)
    a0, b0 = A.enrolment_asof(rd, cut, *args)
    rd2 = copy.copy(rd)
    rd2.ac = rd.ac.astype(float).copy()
    rd2.ac[cut:] = 0.0
    rd2.burst = rd.burst.astype(float).copy()
    rd2.burst[cut:] = 50.0
    a1, b1 = A.enrolment_asof(rd2, cut, *args)
    assert np.array_equal(a0, a1) and np.array_equal(b0, b1)
    # the accepted rule uses the full year: it DOES react to post-cutoff data (the L4 issue; inputs keep it)
    acc_ac = (rd2.ac.sum(axis=(0, 1)) * R.DT_H / rd2.ac.shape[0] >= R.ENROL_AC_KWH_DAY)
    assert not np.array_equal(acc_ac, dt.has_ac), "negative control: the accepted rule depends on future data"
