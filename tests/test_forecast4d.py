"""Stage 4D: home-specific AC model on original meters, copy-home contamination guard (test 6), grouped validation,
ACDC provider, weather-sensitivity forecast. Real data (CEEW 2020)."""
import copy

import numpy as np
import pandas as pd
import pytest

from suryasetu import asof as A
from suryasetu import feeder as F
from suryasetu import forecast4c as Q
from suryasetu import forecast4d as Z
from suryasetu import realdt as R


@pytest.fixture(scope="module")
def rd():
    return R.load_real(verbose=False)


@pytest.fixture(scope="module")
def tfc(rd):
    return np.array([Z.weather_forecast(rd, di)[0] for di in range(rd.temp.shape[0])])


@pytest.fixture(scope="module")
def ac_meters(rd):
    n = F.Network(F.FeederConfig.load("three_dt_reference"), rd)
    return np.where(next(iter(n.dt.values())).has_ac)[0]


def test_weather_forecast_default_equals_stage4c_and_sigmas_share_seeds(rd):
    for di in (10, 200):
        t4c, g4c = Q.weather_forecast(rd, di)
        t, g = Z.weather_forecast(rd, di)
        assert np.allclose(t, t4c, atol=1e-12) and np.allclose(g, g4c, atol=1e-12)
        e05 = Z.weather_forecast(rd, di, 0.5)[0] - Z.weather_forecast(rd, di, 0.0)[0]
        e20 = Z.weather_forecast(rd, di, 2.0)[0] - Z.weather_forecast(rd, di, 0.0)[0]
        assert np.allclose(e20, 4 * e05)                     # common random numbers: same draw, scaled


def test_grouped_folds_partition_original_meters(ac_meters):
    folds = Z.grouped_folds(ac_meters)
    allm = np.concatenate(folds)
    assert sorted(allm.tolist()) == sorted(int(m) for m in ac_meters) and len(set(allm.tolist())) == len(allm)


def test_home_model_never_reads_its_own_target_or_later_days(rd, tfc, ac_meters):
    """Test 6 (copy-home contamination): a forecast for meter m on its timeline day t uses only meter m's live days
    < t, and a pooled model whose training cut-off is <= t - so a copy home (t = d + shift) can never read its own
    replayed day through a sibling or through the model. Perturbing meter m on days >= t changes nothing."""
    mac = Z.MeterAC(rd, ac_meters, tfc)
    m = int(ac_meters[0])
    t, d = 230, 233                                            # a copy with shift -3 issued on day 233
    model = mac.model_for(t)
    start = Q.TRAIN_START + Q.MIN_TRAIN_DAYS
    assert start + ((t - start) // 7) * 7 <= t
    p0 = mac.predict(m, t, d, model)
    rd2 = copy.copy(rd)
    rd2.ac = rd.ac.astype(float).copy()
    rd2.ac[t:, :, m] = rd2.ac[t:, :, m] * 5 + 1.0
    mac2 = Z.MeterAC(rd2, ac_meters, tfc)
    p1 = mac2.predict(m, t, d, model)
    assert np.allclose(p0["expected"], p1["expected"]) and np.allclose(p0["q30"], p1["q30"])
    # and the model itself, refitted on perturbed data, is unchanged (its training stops before the cut-off <= t)
    w0, w1 = mac.model_for(t), mac2.model_for(t)
    assert all(np.allclose(a, b) for a, b in zip(w0, w1))


def test_acdc_provider_keeps_device_forecasts_and_corrects_only_the_network_expectation(rd, tfc, ac_meters):
    net = A.enable(F.Network(F.FeederConfig.load("three_dt_reference"), rd))
    mac = Z.MeterAC(rd, ac_meters, tfc)
    D = rd.temp.shape[0]
    dates = np.array([str(pd.Timestamp(x).date()) for x in rd.dates])
    tids = [t.id for t in net.cfg.transformers]
    ds = dict(dates=dates, tids=tids, temp_fc=tfc)
    fc = dict(U=np.zeros((len(tids), D, Q.BLOCKS)))
    prov = Z.ProviderACDC(fc, ds, net, mac)
    t = tids[0]
    day = pd.Timestamp("2020-07-20")
    h0, _ = net.dt[t].day(day)
    h1, a1 = net.dt[t].day(day)
    prov.adjust(t, day, h1)
    for x, y in zip(h0, h1):
        for a, b in zip(x.devices, y.devices):
            if "b_fc" in a.params:
                assert np.array_equal(a.params["b_fc"], b.params["b_fc"])      # flexibility estimate untouched
    base = prov.base(t, day, a1)
    st = prov.stats[(t, dates.tolist().index("2020-07-20"))]
    assert st["ac_devices"] > 0 and np.isclose(base.sum() * Z.DT_H,
                                               st["resid_kwh"])
