"""Stage 4C: forecasting with decision-time information boundaries. Synthetic data unless marked."""
import numpy as np
import pytest

from suryasetu import feeder as F
from suryasetu import forecast4c as Q
from suryasetu.config import BLOCKS


def _synthetic_ds(D=110, seed=0):
    rng = np.random.default_rng(seed)
    cfg = F.FeederConfig.load("three_dt_reference")
    tids = [t.id for t in cfg.transformers]
    n = len(tids)
    b = np.arange(BLOCKS)
    temp = 30 + 6 * np.sin(2 * np.pi * (b - 36) / 96)[None] + rng.normal(0, 2, (D, 1)) + np.linspace(0, 5, D)[:, None]
    ghi = np.clip(np.sin(np.pi * (b - 24) / 48), 0, None)[None] * rng.uniform(0.6, 1.0, (D, 1))
    base = 40 + 10 * np.cos(2 * np.pi * (b - 80) / 96)[None, None] + 0.8 * (temp - 30)[None] + rng.normal(0, 2, (n, D, BLOCKS))
    pvk = np.array([5.0, 3.0, 2.0])
    pv = pvk[:, None, None] * ghi[None]
    ac = np.clip(0.9 * (temp - 31)[None] + rng.normal(0, 1, (n, D, BLOCKS)), 0, None)
    dev = ac + rng.uniform(0, 3, (n, D, BLOCKS))
    U = base - pv
    tf = temp + rng.normal(0, 1, (D, 1))
    gf = np.clip(ghi * rng.uniform(0.85, 1.15, (D, 1)), 0, 1)
    dates = np.array([str(d.date()) for d in __import__("pandas").date_range("2020-01-01", periods=D)])
    return cfg, dict(U=U, BASE=base, PV=pv, AC=ac, ACF=0.6 * ac, TX=U + dev, tids=tids, dates=dates, temp=temp, ghi=ghi,
                     temp_fc=tf, ghi_fc=gf, pv_kw_per_ghi=pvk, weekend=np.arange(D) % 7 >= 5,
                     doy=np.arange(1, D + 1))


@pytest.mark.parametrize("model", ["persistence", "regression", "feeder_aware"])
def test_no_future_information_leaks_into_a_forecast(model):
    """Perturbing every realised quantity on the issue day and later (load, PV, AC, unmanaged load, realised
    weather) must not change the forecast issued for that day."""
    cfg, ds = _synthetic_ds()
    d = 80
    a = Q.forecast_year(ds, cfg, model, alpha=3.0, days=[d])
    ds2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in ds.items()}
    rng = np.random.default_rng(9)
    for k in ("U", "BASE", "PV", "AC", "TX"):          # ACF[d] is itself a forecast built from days before d
        ds2[k][:, d:] += rng.normal(0, 50, ds2[k][:, d:].shape)
    ds2["ACF"][:, d + 1:] += 5.0
    ds2["temp"][d:] += 10.0
    ds2["ghi"][d:] = 0.0
    b = Q.forecast_year(ds2, cfg, model, alpha=3.0, days=[d])
    for k in ("U", "TX", "AC", "ACR"):
        assert np.allclose(a[k][:, d], b[k][:, d], equal_nan=True), k


def test_forecast_uses_the_weather_forecast_not_the_realised_weather():
    cfg, ds = _synthetic_ds()
    d = 80
    a = Q.forecast_year(ds, cfg, "regression", alpha=3.0, days=[d])
    ds2 = dict(ds, temp_fc=ds["temp_fc"].copy())
    ds2["temp_fc"][d] += 8.0
    b = Q.forecast_year(ds2, cfg, "regression", alpha=3.0, days=[d])
    assert not np.allclose(a["TX"][:, d], b["TX"][:, d])               # a hotter forecast changes the load forecast


def test_regression_beats_persistence_on_a_weather_driven_synthetic_load():
    cfg, ds = _synthetic_ds()
    days = list(range(70, 110))
    p = Q.forecast_year(ds, cfg, "persistence", days=days)
    r = Q.forecast_year(ds, cfg, "regression", alpha=3.0, days=days)
    mae = lambda f: np.mean(np.abs(f["TX"][:, days] - ds["TX"][:, days]))
    assert mae(r) < mae(p)


def test_weather_forecast_is_seeded_and_differs_from_realised():
    from types import SimpleNamespace
    rng = np.random.default_rng(1)
    rd = SimpleNamespace(temp=rng.normal(30, 3, (5, BLOCKS)), irr=rng.uniform(0, 1, (5, BLOCKS)))
    t1, g1 = Q.weather_forecast(rd, 3)
    t2, g2 = Q.weather_forecast(rd, 3)
    assert np.array_equal(t1, t2) and np.array_equal(g1, g2)
    assert not np.allclose(t1, rd.temp[3]) and g1.min() >= 0 and g1.max() <= 1


def test_hierarchy_has_head_branches_and_transformers_without_duplicates():
    cfg = F.FeederConfig.load("three_dt_reference")
    nodes, S = Q.hierarchy(cfg)
    names = [n for n, _ in nodes]
    assert names[0].startswith("head:") and S[0].tolist() == [1.0, 1.0, 1.0]
    assert len({tuple(r) for r in S.tolist()}) == len(nodes)           # BR-01 = DT-01 and BR-03 = DT-03 deduplicated
    assert np.linalg.matrix_rank(S) == S.shape[1]


def test_provider_changes_only_ac_forecast_fields():
    from types import SimpleNamespace
    cfg, ds = _synthetic_ds()
    fc = dict(U=ds["U"].copy(), ACR=np.full((3, len(ds["dates"])), 1.7))
    prov = Q.Provider(fc, ds)
    b = np.r_[np.zeros(40), np.ones(56)]
    ac = SimpleNamespace(kind="ac", params=dict(svc=True, b=b.copy(), b_fc=b * 0.5, avail=b * 0.5 > 0))
    ev = SimpleNamespace(kind="ev", params=dict(need_kwh=4.0, need_fc=3.0))
    home = SimpleNamespace(devices=[ac, ev])
    prov.adjust(ds["tids"][0], ds["dates"][50], [home])
    assert np.allclose(ac.params["b_fc"], b * 0.85) and np.array_equal(ac.params["b"], b)
    assert np.array_equal(ac.params["avail"], b > 0) and ev.params["need_fc"] == 3.0
    assert np.array_equal(prov.base(ds["tids"][1], ds["dates"][50], None), ds["U"][1, 50])
    assert np.array_equal(prov.temp(ds["tids"][1], ds["dates"][50], None), ds["temp_fc"][50])


def test_persistence_model_equals_the_accepted_persistence_forecast():
    """Real data: the Stage 4C persistence model is exactly realdt.persistence_forecast (the Stage 2-4B forecast)."""
    from suryasetu import realdt as R
    rd = R.load_real(verbose=False)
    net = F.Network(F.FeederConfig.load("three_dt_reference"), rd)
    t = net.cfg.transformers[0].id
    import pandas as pd
    dates = pd.DatetimeIndex(rd.dates)
    d = 200
    U = np.zeros((1, d + 1, BLOCKS))
    for j in range(d - 7, d):
        _, a = net.dt[t].day(dates[j])
        U[0, j] = a.base_kw.sum(0) - a.solar_kw.sum(0)
    assert np.allclose(Q._mean7(U[0], d), R.persistence_forecast(net.dt[t], str(dates[d].date())), atol=1e-9)
