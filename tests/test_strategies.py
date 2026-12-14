"""Stage 2: tariff-only and guarded static strategies behave as specified, on identical inputs."""
import copy
from types import SimpleNamespace

import numpy as np
import pytest

from suryasetu.config import BLOCKS, DT_H, Config, block_of
from suryasetu.strategies import (blocks_to_departure, ev_target, readiness_guard, static_guarded_power,
                                  tariff_power)
from suryasetu.simulate import flatten, run_day
from suryasetu.twin import build_fleet, day_inputs


@pytest.fixture(scope="module")
def world():
    cfg = Config()
    homes = build_fleet(cfg)
    act = day_inputs(cfg, homes, np.random.default_rng(3), 43, 30.5, 0.05, noise=0.0)
    return cfg, homes, act


def _ev(need=2.0, due=None, p=0.6, arrive=block_of(19)):
    avail = np.zeros(BLOCKS, bool)
    avail[arrive:] = True
    avail[:block_of(7, 30)] = True
    pr = dict(need_kwh=need, avail=avail, depart_block=block_of(7, 30), alap=True)
    if due is not None:
        pr["need_due"] = due
    return SimpleNamespace(kind="ev", p_max=p, params=pr, home=0)


def test_ev_target_switches_at_departure():
    d = _ev(need=2.0, due=3.0)
    assert ev_target(d.params, block_of(6)) == 3.0          # this morning's trip
    assert ev_target(d.params, block_of(20)) == 2.0         # tonight's refill
    assert blocks_to_departure(d.params, block_of(7, 30)) == 1
    assert blocks_to_departure(d.params, block_of(20)) == BLOCKS - block_of(20) + block_of(7, 30) + 1


def test_readiness_guard_forces_full_power_only_when_needed():
    d = _ev(need=2.0, due=3.0)
    b = block_of(6)                                          # 7 blocks left incl. departure: 6 x 0.15 kWh of slack
    assert readiness_guard(d, s=3.0 - 0.6 * DT_H * 6 - 0.01, b=b, cmd=0.0) == d.p_max
    assert readiness_guard(d, s=3.0 - 0.6 * DT_H * 2, b=b, cmd=0.0) == 0.0


def test_tariff_ev_waits_through_peak_and_starts_when_it_ends():
    t = Config().tariff
    d = _ev(need=2.0)
    assert tariff_power(d, 0.0, block_of(19), 30.0, t, None) == 0.0          # peak window: wait
    assert tariff_power(d, 0.0, block_of(23), 30.0, t, None) == d.p_max      # peak over: charge now
    assert tariff_power(d, 2.0, block_of(23, 30), 30.0, t, None) == 0.0      # done


def test_static_guarded_targets_morning_trip_unlike_original():
    from suryasetu.edge import local_rule_power
    d = _ev(need=1.0, due=3.0)                    # tonight's refill small, this morning's trip large
    s, b = 1.0, block_of(5)
    assert local_rule_power(d, s, b, 30.0) == 0.0             # original rule thinks it is done (the 9.9 kWh/day gap)
    assert static_guarded_power(d, s, b, 30.0) == d.p_max     # corrected rule keeps charging


def test_tariff_strategy_ignores_the_transformer(world):
    cfg, homes, act = world
    small = copy.deepcopy(cfg)
    small.dt.rating_kva = 60.0
    r1 = run_day(cfg, homes, act, "tariff")
    r2 = run_day(small, homes, act, "tariff")
    assert np.array_equal(r1.dev_kw, r2.dev_kw)


def test_simple_strategies_meet_ev_needs_when_feasible(world):
    cfg, homes, act = world
    base = run_day(cfg, homes, act, "baseline")
    for mode in ("tariff", "static_guarded"):
        r = run_day(cfg, homes, act, mode)
        assert r.unmet["ev_kwh"] <= base.unmet["ev_kwh"] + 1e-6


def test_strategies_share_inputs_and_are_reproducible(world):
    cfg, homes, act = world
    runs = {m: run_day(cfg, homes, act, m) for m in ("baseline", "tariff", "static_guarded")}
    devs = flatten(homes)
    non_flex = act.base_kw.sum(0) - act.solar_kw.sum(0)
    for m, r in runs.items():                                 # only device power differs between strategies
        assert np.allclose(r.net_kw - r.dev_kw.sum(0), non_flex)
    again = run_day(cfg, homes, act, "tariff")
    assert np.array_equal(again.net_kw, runs["tariff"].net_kw)
    assert len(devs) == runs["tariff"].dev_kw.shape[0]


def test_tariff_diverse_spreads_ev_starts_after_the_peak():
    t = Config().tariff
    starts = set()
    for home in range(8):
        d = _ev(need=2.0)
        d.home = home
        first = next(b for b in range(block_of(23), BLOCKS) if tariff_power(d, 0.0, b, 30.0, t, None, diverse=True) > 0)
        starts.add(first)
        assert block_of(23) <= first < block_of(24)
    assert len(starts) > 1


def test_tariff_diverse_also_ignores_the_transformer(world):
    cfg, homes, act = world
    small = copy.deepcopy(cfg)
    small.dt.rating_kva = 60.0
    assert np.array_equal(run_day(cfg, homes, act, "tariff_diverse").dev_kw, run_day(small, homes, act, "tariff_diverse").dev_kw)
