"""Tests for the real-meter path: service devices, EV fleet, offline rules, and (if the data is present) the real DT."""
import numpy as np
import pytest

from suryasetu.config import BLOCKS, DT_H, Config
from suryasetu.edge import local_rule_power
from suryasetu.optimiser import Forecast, plan
from suryasetu.realdt import ev_fleet
from suryasetu.simulate import physics
from suryasetu.twin import Device

HRS = np.arange(BLOCKS) * DT_H


def svc(kind="pump", borrow=0.0, cap=1.0, loss=0.01, b=None, b_fc=None):
    b = np.where((HRS >= 21) & (HRS < 23), 1.2, 0.0) if b is None else b
    return Device(kind, 0, 2.0, dict(svc=True, b=b, b_fc=b if b_fc is None else b_fc, cap=cap, loss=loss,
                                     borrow=borrow, k_per_kwh=1 / 0.22 if borrow else 0.0,
                                     avail=np.ones(BLOCKS, bool), pre=(42, 44)), b.copy())


def run_physics(d, cmds):
    s, P, warm = 0.0, [], []
    for k in range(BLOCKS):
        s, p, um = physics(d, s, cmds[k], k, 35.0)
        P.append(p)
        warm.append(um)
    return np.array(P), np.array(warm), s


def test_pump_service_is_never_delayed():
    """Whatever the relay is told, the household's use is served: cumulative energy never falls behind use."""
    d = svc()
    for cmds in (np.zeros(BLOCKS), np.full(BLOCKS, 2.0), np.random.default_rng(1).random(BLOCKS) * 2):
        P, warm, _ = run_physics(d, cmds)
        s = np.zeros(BLOCKS + 1)
        for k in range(BLOCKS):
            s[k + 1] = (1 - 0.01) * s[k] + (P[k] - d.params["b"][k]) * DT_H
        assert (s >= -1e-9).all() and (s <= 1.0 + 1e-9).all()
        assert warm.max() == 0


def test_ac_comfort_band_is_at_most_one_degree():
    d = svc("ac", borrow=0.22, cap=0.66, loss=0.054)
    P, warm, _ = run_physics(d, np.zeros(BLOCKS))         # relay told "off" all day
    assert warm.max() <= 1.0 + 1e-9                        # the room never goes more than 1 K above the setting
    assert P.sum() > 0                                      # beyond the band, the AC runs as the household wants


def test_optimiser_moves_service_earlier_not_later():
    cfg = Config()
    d = svc(loss=0.002)
    price = np.where((HRS >= 18) & (HRS < 23), 9.0, 2.0)
    base = np.where((HRS >= 20) & (HRS < 23.5), 185.0, 90.0)      # DT near its limit at night
    out = plan(cfg, [d], np.array([0.0]), 0, Forecast(base, np.zeros(BLOCKS), np.full(BLOCKS, 32.0), price))
    p = out["p"][0]
    s = np.zeros(BLOCKS + 1)
    for k in range(BLOCKS):
        s[k + 1] = 0.998 * s[k] + (p[k] - d.params["b"][k]) * DT_H
    assert (s >= -1e-6).all()
    assert p[(HRS >= 21) & (HRS < 23)].sum() < d.params["b"].sum() - 1e-3   # some of the 21-23 h use was run ahead


def test_service_power_never_exceeds_device_rating():
    """Red-team H2: a pre-cool or pre-fill can never draw more than the appliance's rating (or the household's own use)."""
    d = svc("ac", borrow=0.22, cap=0.66, loss=0.054)
    P, _, _ = run_physics(d, np.full(BLOCKS, 50.0))         # absurd command
    assert (P <= np.maximum(d.p_max, d.params["b"]) + 1e-9).all()


def test_ev_day_varies_and_is_hidden_from_forecast():
    from suryasetu.realdt import ev_day
    e = ev_fleet(270, 0.15, e3w_share=0.25)
    k, v = next(iter(e.items()))
    days = [ev_day(v, k, d) for d in range(20)]
    needs = {round(x["need"], 3) for x in days}
    assert len(needs) > 5                                                   # energy varies day to day
    assert all(0.6 * v["need"] - 1e-9 <= x["need"] <= 1.4 * v["need"] + 1e-9 for x in days)


def test_offline_rule_runs_pump_in_its_slot_only():
    d = svc()
    on = [k for k in range(BLOCKS) if local_rule_power(d, 0.0, k, 30.0) > 0]
    assert on == [42, 43]


def test_ev_fleet_is_exact_and_nested():
    a, b = ev_fleet(270, 0.15), ev_fleet(270, 0.30)
    assert len(a) == round(0.15 * 270) and len(b) == round(0.30 * 270)
    assert set(a) <= set(b)
    for e in b.values():
        assert abs(e["base"].sum() * DT_H - e["need"]) < 1e-6         # the baseline charges exactly the trip energy


@pytest.fixture(scope="module")
def real():
    try:
        from suryasetu.realdt import load_real
        return load_real(verbose=False)
    except Exception:                                    # noqa: BLE001
        pytest.skip("real data not fetched (bash data/fetch_data.sh)")


def test_real_dt_uses_meter_readings_unscaled(real):
    from suryasetu.realdt import build
    from suryasetu.simulate import flatten
    dt = build(real, Config(), 270)
    homes, inp = dt.day("2020-06-19")
    m, sh = dt.picks[dt.meena]
    d = int((np.datetime64("2020-06-19") - np.datetime64("2020-01-01")).astype(int))
    meter = real.total[d + sh, :, m]
    own = inp.base_kw[dt.meena] + sum(x.params["b"] for x in homes[dt.meena].devices if x.params.get("svc"))
    assert np.allclose(own, meter, atol=1e-4)               # the home's load is exactly its real meter reading
    assert len({mm for mm, _ in dt.picks}) == len(real.meters)   # every real home is used
