"""Stage 11B: optional supply-availability input to Engine 2 (run_feeder_day / chain_feeder / simulate.run_day /
run_prototype.chain / city_adapter) and to the sector execution. Default None must be bit-identical."""
import numpy as np
import pandas as pd
import pytest

from suryasetu import city_opt as CO
from suryasetu import feeder as F
from suryasetu import feeder_opt as FO
from suryasetu import realdt as R
from suryasetu import sectors as S
from suryasetu.city import City
from suryasetu.city_adapter import ResidentialFeederAdapter
from suryasetu.simulate import flatten, physics_unsupplied

DATE = "2020-06-20"
OUT = np.ones(96, bool)
OUT[80:92] = False                                   # 20:00-23:00 interruption


@pytest.fixture(scope="module")
def rd():
    return R.load_real(verbose=False)


@pytest.fixture(scope="module")
def ad(rd):
    return ResidentialFeederAdapter("s4b_head_tight", rd)


# ------------------------------------------------------------------ backward compatibility
@pytest.mark.parametrize("mode", ["baseline", "static_guarded"])
def test_supply_omitted_none_and_all_true_are_identical(ad, mode):
    a = ad.run(DATE, mode)
    b = ad.run(DATE, mode, supply=None)
    c = ad.run(DATE, mode, supply={t: np.ones(96, bool) for t in a.tx_ids})
    for (_, _, ra), (_, _, rb), (_, _, rc) in zip(a.runs, b.runs, c.runs):
        assert np.array_equal(ra.net_kw, rb.net_kw) and np.array_equal(ra.dev_kw, rb.dev_kw)
        assert np.array_equal(ra.net_kw, rc.net_kw) and np.array_equal(ra.dev_state, rc.dev_state)
        assert not hasattr(ra, "outage") and rc.outage["blocks"] == 0


def test_coordinated_supply_none_and_all_true_identical(rd):
    d = pd.Timestamp("2020-02-15")
    runs = []
    for sup in (None, "none_dict", "all_true"):
        n = F.Network(F.FeederConfig.load("s4b_head_tight"), rd)
        kw = {} if sup is None else dict(supply=None if sup == "none_dict" else
                                         {t.id: np.ones(96, bool) for t in n.cfg.transformers})
        runs.append(FO.chain_feeder(n, d, "coordinated", FO.shared_limits(n.cfg), every=12, warm_days=0, **kw)[0])
    for x, y, z in zip(*runs):
        assert np.array_equal(x[2].net_kw, y[2].net_kw) and np.array_equal(x[2].net_kw, z[2].net_kw)


# ------------------------------------------------------------------ the outage actually affects supply and service
def test_outage_removes_supply_only_on_the_affected_transformer(ad):
    a = ad.run(DATE, "baseline")
    b = ad.run(DATE, "baseline", supply={"DT-03": OUT})
    assert np.array_equal(a.runs[0][2].net_kw, b.runs[0][2].net_kw)          # DT-01, DT-02 untouched (independent)
    assert np.array_equal(a.runs[1][2].net_kw, b.runs[1][2].net_kw)
    r, h, act = b.runs[2][2], b.runs[2][0], b.runs[2][1]
    assert (r.net_kw[~OUT] == 0).all() and (r.dev_kw[:, ~OUT] == 0).all()
    assert r.outage["base_unserved_kwh"] == pytest.approx(act.base_kw[:, ~OUT].sum() * 0.25)
    assert r.outage["svc_unserved_kwh"] >= 0
    # service deficit is carried in device states: comfort worsens
    assert r.unmet["ac_kelvin_blocks"] >= a.runs[2][2].unmet["ac_kelvin_blocks"]
    for i, d in enumerate(flatten(h)):
        if d.kind == "ev":                                                     # an EV cannot charge while unsupplied
            assert np.allclose(np.diff(r.dev_state[i, 80:93]), 0) or not d.params["avail"][80:92].any()


def test_coordinated_replans_at_restoration_and_serves_no_power_in_outage(rd):
    n = F.Network(F.FeederConfig.load("s4b_head_tight"), rd)
    runs, fr = FO.chain_feeder(n, pd.Timestamp("2020-02-15"), "coordinated", FO.shared_limits(n.cfg), every=12,
                               warm_days=0, supply={"DT-03": OUT})
    assert 92 in [l["t0"] for l in fr.logs]                                   # re-plan when supply returns (92 % 12 != 0)
    r = runs[2][2]
    assert (r.net_kw[~OUT] == 0).all() and r.outage["blocks"] == 12


def test_physics_unsupplied_draws_nothing_for_every_device_kind(ad):
    h, a, _ = ad.run(DATE, "baseline").runs[2]
    for d in flatten(h):
        s0 = 0.0 if d.kind != "ac" else 26.0
        s2, p, um, lost = physics_unsupplied(d, s0, 84, a.temp[84])
        assert p == 0.0 and lost >= 0


def test_supply_shape_is_validated(rd):
    from suryasetu.simulate import run_day
    ad = ResidentialFeederAdapter("s4b_head_tight", rd)
    h, a, _ = ad.run(DATE, "baseline").runs[0]
    with pytest.raises(ValueError):
        run_day(ad.network().txcfg["DT-01"], h, a, "baseline", supply=np.ones(10, bool))


# ------------------------------------------------------------------ sector execution
def test_sector_supply_mask_default_identical_and_outage_draws_nothing(rd):
    c = City.load("reference_city", "S1_head")
    i = [str(x.date()) for x in rd.dates].index(DATE)
    A = [S.build(a, rd.temp[i], rd.irr[i], a["seed"]) for a in c.assets]
    plans, _ = CO.plan(A, "coordinated", c.tariff, city=c, background={"FDR-01": np.full(96, 250.0)})
    for a in A:
        u0, u1 = CO.unmanaged(a)[1], CO.unmanaged(a, supply=None)[1]
        e0, e1 = CO.execute(a, plans[a.id])[1], CO.execute(a, plans[a.id], supply=np.ones(96, bool))[1]
        assert np.array_equal(u0, u1) and np.array_equal(e0, e1)
        uo, eo = CO.unmanaged(a, supply=OUT), CO.execute(a, plans[a.id], supply=OUT)
        assert (uo[1][~OUT] == 0).all() and (eo[1][~OUT] == 0).all()
        assert all((v["p"][~OUT] == 0).all() for v in eo[0].values())
