"""Stage 3: explicit scenario inputs, validation, calculated loading, and reproducibility of the original DT."""
from dataclasses import replace

import numpy as np
import pytest

from suryasetu.config import BLOCKS, Config
from suryasetu.scenario import SCENARIO_DIR, Scenario, loading, loading_summary
from suryasetu.simulate import flatten, run_day
from suryasetu.twin import build_fleet, day_inputs


# ---------------------------------------------------------------------- schema and validation (no data needed)
def test_default_scenario_is_the_accepted_dt4417():
    s = Scenario().validate()
    assert (s.rating_kva, s.power_factor, s.homes, s.assignment) == (250.0, 0.8, 251, "cycle")
    assert (s.ev_share, s.pv_share, s.enrolment, s.scale_bound, s.jitter_blocks) == (0.15, 0.15, 1.0, 0.0, 0)
    stored = Scenario.load("original_dt4417")
    assert stored.to_dict() == s.to_dict()


def test_homes_from_density():
    s = replace(Scenario(), n_homes=None, homes_per_kva=1.3).validate()
    assert s.homes == 325 and s.density == pytest.approx(1.3)
    assert replace(s, rating_kva=100.0).homes == 130


@pytest.mark.parametrize("bad", [
    dict(rating_kva=0), dict(power_factor=1.2), dict(n_homes=None), dict(homes_per_kva=1.0),
    dict(n_homes=12.5), dict(ev_share=1.5), dict(pv_share=-0.1), dict(enrolment=2),
    dict(assignment="random"), dict(scale_bound=0.9), dict(jitter_blocks=9), dict(shift_max_days=0),
    dict(ev_need_e2w_kwh=(3.0, 1.0)), dict(ev_arrive_h=(8.0, 9.0)), dict(ev_depart_h=14), dict(pv_kwp=-1),
    dict(price_year=2019),
])
def test_invalid_inputs_are_rejected(bad):
    with pytest.raises(ValueError):
        replace(Scenario(), **bad).validate()


def test_json_round_trip_and_unknown_fields(tmp_path):
    s = replace(Scenario(), name="t", n_homes=None, homes_per_kva=0.7, ev_need_e3w_kwh=(4.0, 6.0))
    p = s.save(tmp_path / "t.json")
    assert Scenario.load(p).to_dict() == s.to_dict()
    with pytest.raises(ValueError):
        Scenario.from_dict(dict(s.to_dict(), target_loading=0.98))


def test_catalogue_files_validate_and_change_one_factor():
    base = Scenario.load("original_dt4417").to_dict()
    for p in sorted(SCENARIO_DIR.glob("*.json")):
        s = Scenario.load(p)
        diff = {k for k, v in s.to_dict().items() if base.get(k) != v} - {"name", "description"}
        assert len(diff) <= 3, (p.name, diff)                      # density uses n_homes+homes_per_kva; diversity 3
        assert "target" not in " ".join(s.to_dict())               # no field chooses a loading


# ---------------------------------------------------------------------- loading is calculated
def test_loading_is_net_over_pf_and_rating():
    net = np.full((2, BLOCKS), 100.0)
    net[1, 80] = 220.0
    assert loading(net, 250, 0.8)[0, 0] == pytest.approx(0.5)
    s = loading_summary(net, 250, 0.8)
    assert s["max_pct"] == pytest.approx(110.0) and s["hours_above_100"] == pytest.approx(0.25)
    assert s["hours_above_80"] == pytest.approx(0.25)
    assert s["mean_pct"] == pytest.approx((0.5 * 191 + 1.1) / 192 * 100)
    assert loading_summary(net, 500, 0.8)["max_pct"] == pytest.approx(55.0)   # double rating halves loading


# ---------------------------------------------------------------------- enrolment applies to every strategy
@pytest.fixture(scope="module")
def world():
    cfg = Config()
    homes = build_fleet(cfg)
    act = day_inputs(cfg, homes, np.random.default_rng(3), 43, 30.5, 0.05, noise=0.0)
    return cfg, homes, act


@pytest.mark.parametrize("mode", ["tariff_diverse", "static_guarded", "offline"])
def test_non_participants_keep_todays_behaviour(world, mode):
    cfg, homes, act = world
    devs = flatten(homes)
    enrolled = np.array([d.home % 2 == 0 for d in devs])
    base = run_day(cfg, homes, act, "baseline")
    r = run_day(cfg, homes, act, mode, enrolled=enrolled)
    assert np.allclose(r.dev_kw[~enrolled], base.dev_kw[~enrolled])
    full = run_day(cfg, homes, act, mode)
    assert np.array_equal(run_day(cfg, homes, act, mode, enrolled=np.ones(len(devs), bool)).net_kw, full.net_kw)


# ---------------------------------------------------------------------- real data (skipped if not fetched)
@pytest.fixture(scope="module")
def rd():
    from suryasetu import realdt as R
    try:
        return R.load_real(verbose=False)
    except FileNotFoundError:
        pytest.skip("real data not fetched (bash data/fetch_data.sh)")


def test_original_scenario_reproduces_the_original_build(rd):
    from suryasetu import realdt as R
    cfg = Config()
    old = R.build(rd, cfg, 251)
    dt, _ = Scenario().build(rd)
    assert dt.picks == old.picks and dt.pv == old.pv and sorted(dt.ev) == sorted(old.ev)
    for d in rd.dates[[10, 170, 300]]:
        assert np.array_equal(R.baseline_net(dt, d), R.baseline_net(old, d))


def test_homes_per_kva_changes_loading_with_everything_else_fixed(rd):
    days = rd.dates[[170, 171, 200]]
    peaks = []
    for hpk in (0.6, 1.0, 1.3):
        dt, cfg = replace(Scenario(), n_homes=None, homes_per_kva=hpk).build(rd)
        from suryasetu import realdt as R
        peaks.append(max(loading(R.baseline_net(dt, d), cfg.dt.rating_kva, cfg.dt.power_factor).max() for d in days))
    assert peaks[0] < peaks[1] < peaks[2]


def test_rating_changes_loading_not_homes(rd):
    from suryasetu import realdt as R
    d = rd.dates[170]
    dt1, c1 = Scenario().build(rd)
    dt2, c2 = replace(Scenario(), rating_kva=400.0).build(rd)
    n1, n2 = R.baseline_net(dt1, d), R.baseline_net(dt2, d)
    assert np.array_equal(n1, n2)
    assert loading(n2, 400, 0.8).max() == pytest.approx(loading(n1, 250, 0.8).max() * 250 / 400)


def test_diversity_is_bounded_and_documented(rd):
    dt, _ = replace(Scenario(), assignment="resample", scale_bound=0.15, jitter_blocks=2).build(rd)
    assert np.all(np.abs(dt.home_scale - 1) <= 0.15) and np.all(np.abs(dt.home_roll) <= 2)
    prov = dt.provenance()
    assert prov["homes"] == 251 and prov["repeats"] == 251 - len({m for m, _ in dt.picks})


def test_enrolment_share_is_respected(rd):
    s = replace(Scenario(), enrolment=0.5)
    dt, _ = s.build(rd)
    mask = s.enrolled_homes(dt)
    homes, _ = dt.day(rd.dates[0])
    eligible = sum(bool(h.devices) for h in homes)
    assert mask.sum() == round(0.5 * eligible)
    assert all(homes[i].devices for i in np.where(mask)[0])
