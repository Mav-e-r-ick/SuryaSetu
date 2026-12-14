"""Stage 4D: household overrides / non-acknowledgement in the feeder path, network-gated service guards (G1, G2)
and the execution-time safety net (G3). Synthetic fleets unless marked."""
from types import SimpleNamespace

import numpy as np
import pytest

from suryasetu import feeder_opt as FO
from suryasetu import service_guard as SG
from suryasetu.config import BLOCKS, DT_H
from suryasetu.simulate import Override, flatten, run_day
from suryasetu.twin import Device
from test_feeder_opt import _inputs, _lim, _tx, three  # noqa: F401  (fixture)


# ---------------------------------------------------------------- G4: overrides and non-acknowledgement
def _household(x, seed=5):
    devs = flatten(x["homes"])
    rng = np.random.default_rng(seed)
    ack = rng.random(len(devs)) > 0.2
    gey = next(d for d in devs if d.kind == "geyser")
    pump = next(d for d in devs if d.kind == "pump")
    return [Override(gey.home, "geyser", 40, 46), Override(pump.home, "pump", 70, 72)], ack


def test_feeder_path_overrides_and_ack_reproduce_simulate(three):
    """The ported override / non-acknowledgement logic reproduces simulate.run_day bit for bit (independent mode)."""
    x = three[0]
    ovs, ack = _household(x)
    fr = FO.run_feeder_day([dict(x, enrolled=None, init=None, overrides=ovs, ack=ack)], "independent", plan_every=12)
    r0 = run_day(x["cfg"], x["homes"], x["act"], "suryasetu", x["forecast"], plan_every=12, overrides=ovs, ack=ack)
    assert np.array_equal(fr.results[0].net_kw, r0.net_kw) and np.array_equal(fr.results[0].dev_kw, r0.dev_kw)
    assert np.array_equal(fr.results[0].forced, r0.forced)


@pytest.mark.parametrize("mode", ["independent", "coordinated"])
def test_all_acknowledged_and_no_overrides_is_identical_to_default(three, mode):
    lim = [_lim("head", (0, 1), 1e6)] if mode == "coordinated" else []
    a = FO.run_feeder_day([dict(x, enrolled=None, init=None) for x in three[:2]], mode, lim, plan_every=24)
    b = FO.run_feeder_day([dict(x, enrolled=None, init=None, overrides=[],
                                ack=np.ones(len(flatten(x["homes"])), bool)) for x in three[:2]], mode, lim,
                          plan_every=24)
    for r, q in zip(a.results, b.results):
        assert np.array_equal(r.net_kw, q.net_kw) and np.array_equal(r.dev_kw, q.dev_kw)


def test_coordinated_override_is_honoured(three):
    x = three[0]
    ovs, _ = _household(x)
    fr = FO.run_feeder_day([dict(x, enrolled=None, init=None, overrides=ovs)], "coordinated",
                           [_lim("head", (0,), 1e6)], plan_every=12)
    gi = next(i for i, d in enumerate(flatten(x["homes"])) if d.kind == "geyser" and d.home == ovs[0].home)
    assert fr.results[0].forced[gi, 40:46].all()


# ---------------------------------------------------------------- G1 / G2: network-gated service guards
@pytest.mark.parametrize("guard", SG.GUARDS)
def test_guard_never_buys_service_with_a_network_violation(three, guard):
    free = FO.feeder_plan(_inputs(three), 0, [])[0]
    L = 0.97 * sum(p["net"] for p in free).max()
    plans, info = SG.guarded_plan(_inputs(three), 0, [_lim("head", (0, 1, 2), L)], guard)
    assert info["status"] == "optimal" and info["min_violation_kwh"] == 0.0
    assert sum(p["net"] for p in plans).max() <= L + 1e-6
    assert info["service_slack_plan"] <= info["service_min_planned"] + 1e-3


@pytest.mark.parametrize("guard", SG.GUARDS)
def test_guard_reports_minimum_violation_first_when_network_infeasible(three, guard):
    _, prod = FO.feeder_plan(_inputs(three), 0, [_lim("head", (0, 1, 2), 1.0)])
    plans, info = SG.guarded_plan(_inputs(three), 0, [_lim("head", (0, 1, 2), 1.0)], guard)
    assert info["status"] == "relaxed"
    # network first: the guarded plan's violation can be no larger than production's (which holds service first)
    assert info["min_violation_kwh"] <= prod["min_violation_kwh"] + 1e-6
    assert info["network_forced_service"] >= 0.0


def test_independent_guard_runs_through_the_feeder_loop(three):
    fr = FO.run_feeder_day([dict(x, enrolled=None, init=None) for x in three[:1]], "independent", plan_every=24,
                           planner_guard="G1")
    assert fr.logs and fr.logs[0]["guard"] == "G1"
    assert fr.results[0].unmet["ev_kwh"] == pytest.approx(0.0, abs=1e-6)


# ---------------------------------------------------------------- G3: execution-time safety net
def _ev_zone(lim_kw, base_kw=10.0, s0=0.0, b=28):
    d = Device("ev", 0, 3.3, dict(avail=np.ones(BLOCKS, bool), need_kwh=10.0, need_due=10.0, depart_block=30),
               np.zeros(BLOCKS))
    z = dict(devs=[d], s=np.array([s0]), cmd_now=np.array([0.0]), temp=np.full(BLOCKS, 30.0), ctrl=[0], ackm=None,
             forced={}, band=np.zeros(1), lim_kw=lim_kw,
             xlog=dict(ev_forced_kwh=0.0, ev_blocked_kwh=0.0, ev_events=0, ev_blocked_events=0, ac_repay_kwh=0.0,
                       ac_blocked_kwh=0.0, ac_cap_events=0, ac_blocked_events=0))
    tx = dict(act=SimpleNamespace(base_kw=np.full((1, BLOCKS), base_kw), solar_kw=np.zeros((1, BLOCKS))))
    return z, tx, b


@pytest.mark.parametrize("room,grant", [(50.0, 3.3), (1.0, 1.0), (-5.0, 0.0)])
def test_ev_departure_guarantee_is_granted_only_within_transformer_headroom(room, grant):
    z, tx, b = _ev_zone(lim_kw=10.0 + room)
    FO._exec_guard([z], [tx], b, (), dict(ev=True, margin_blocks=1))
    assert z["cmd_now"][0] == pytest.approx(grant)
    assert z["xlog"]["ev_blocked_kwh"] == pytest.approx((3.3 - grant) * DT_H)


def test_ev_departure_guarantee_respects_shared_limits():
    z, tx, b = _ev_zone(lim_kw=1e6)
    FO._exec_guard([z], [tx], b, [_lim("head", (0,), 10.5)], dict(ev=True))
    assert z["cmd_now"][0] == pytest.approx(0.5)


def test_ev_guard_idle_when_time_remains():
    z, tx, _ = _ev_zone(lim_kw=1e6)
    FO._exec_guard([z], [tx], 2, (), dict(ev=True))           # 29 blocks x 3.3 kW >> 10 kWh: no forcing
    assert z["cmd_now"][0] == 0.0 and z["xlog"]["ev_events"] == 0


def test_ac_band_cap_repays_comfort_debt_within_headroom():
    k = 1 / 0.22
    d = Device("ac", 0, 1.6, dict(svc=True, b=np.full(BLOCKS, 0.5), b_fc=np.full(BLOCKS, 0.5), cap=0.66,
                                  borrow=0.22, k_per_kwh=k, loss=0.05, only_when_on=True, avail=np.ones(BLOCKS, bool)),
               np.full(BLOCKS, 0.5))
    z, tx, b = _ev_zone(lim_kw=1e6)
    z.update(devs=[d], s=np.array([-0.22]), cmd_now=np.array([0.5]), band=np.array([1.9]))
    FO._exec_guard([z], [tx], 50, (), dict(ev=False, band_cap_kh=2.0))
    assert z["cmd_now"][0] == pytest.approx(0.5 + 0.22 / DT_H)
    z.update(s=np.array([-0.22]), cmd_now=np.array([0.5]), band=np.array([0.5]))
    FO._exec_guard([z], [tx], 50, (), dict(ev=False, band_cap_kh=2.0))
    assert z["cmd_now"][0] == 0.5                              # cap not reached: no action
