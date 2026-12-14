import xml.dom.minidom as minidom
import datetime as dt

import numpy as np
import pytest

from suryasetu.config import BLOCKS, Config, block_of
from suryasetu.openadr import distribute_event, register_flex, update_report
from suryasetu.optimiser import Forecast, plan
from suryasetu.simulate import flatten, initial_states, run_day
from suryasetu.thermal import day_cycle, relative_ageing, steady_hotspot
from suryasetu.twin import build_fleet, day_inputs


@pytest.fixture(scope="module")
def world():
    cfg = Config()
    homes = build_fleet(cfg)
    act = day_inputs(cfg, homes, np.random.default_rng(3), 43, 30.5, 0.05, noise=0.0)
    return cfg, homes, act


def test_iec_rated_hotspot_is_98C_and_unit_ageing():
    c = Config().dt
    assert steady_hotspot(1.0, 20.0, c) == pytest.approx(98.0)
    assert relative_ageing(98.0) == pytest.approx(1.0)
    assert relative_ageing(104.0) == pytest.approx(2.0)


def test_thermal_dynamics_converge_to_steady_state():
    c = Config().dt
    r = day_cycle(np.full(BLOCKS, 0.9), np.full(BLOCKS, 35.0), c)
    assert r["hotspot"][-1] == pytest.approx(steady_hotspot(0.9, 35.0, c), abs=0.5)


def test_fleet_matches_deck(world):
    cfg, homes, _ = world
    assert len(homes) == 150 and homes[0].name == "Meena"
    assert cfg.dt.rating_kva == 250


def test_plan_respects_household_rules(world):
    cfg, homes, act = world
    devs = flatten(homes)
    s = initial_states(devs, act.temp)
    fc = Forecast(act.base_kw.sum(0), act.solar_kw.sum(0), act.temp, act.price)
    r = plan(cfg, devs, s, 0, fc)
    for i, d in enumerate(devs):
        p = r["p"][i]
        assert (p >= -1e-6).all() and (p <= d.p_max + 1e-6).all()
        if d.kind == "ev":
            assert (p[~d.params["avail"]] <= 1e-6).all()            # never charge an absent EV
    assert (r["kva"] <= cfg.dt.rating_kva + 1e-3).all()            # never plan above nameplate


def test_suryasetu_cuts_evening_peak_without_breaking_comfort(world):
    cfg, homes, act = world
    fc = dict(base=act.base_kw.sum(0) - act.solar_kw.sum(0), solar=np.zeros(BLOCKS), temp=act.temp, price=act.price)
    base = run_day(cfg, homes, act, "baseline")
    ss = run_day(cfg, homes, act, "suryasetu", fc, plan_every=8)
    ev = slice(block_of(17), BLOCKS)
    assert ss.net_kw[ev].max() < 0.85 * base.net_kw[ev].max()      # at least 15% evening peak cut
    for k in ("water_kwh", "hot_water_kwh", "inverter_kwh", "ev_kwh"):
        assert ss.unmet[k] < 1e-3                                  # every tank, geyser, battery and EV served
    assert ss.unmet["ac_kelvin_blocks"] <= base.unmet["ac_kelvin_blocks"] + 1e-6


def test_offline_rules_still_shift_load(world):
    cfg, homes, act = world
    base = run_day(cfg, homes, act, "baseline")
    off = run_day(cfg, homes, act, "offline")
    ev = slice(block_of(17), BLOCKS)
    assert off.net_kw[ev].max() < base.net_kw[ev].max()
    assert off.unmet["water_kwh"] < 1e-3 and off.unmet["ev_kwh"] < 1e-3


def test_openadr_payloads_are_well_formed_xml():
    t = dt.datetime(2026, 5, 21, 18, 30)
    for x in (distribute_event("VEN", "DT4417", t, [-45.0] * 10),
              update_report("VEN", "DT4417", t, [44.0] * 10),
              register_flex("VEN", [("DT4417", 45.0)], t)):
        minidom.parseString(x.encode())
