"""City PoC, mandatory acceptance: the FDR-01 adapter reproduces the standalone Engine 2 (Stage 4B) runs bit for bit,
and the optional time-varying shared limit leaves the accepted engine unchanged when it is not used."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from suryasetu import feeder as F
from suryasetu import feeder_opt as FO
from suryasetu import realdt as R
from suryasetu.city_adapter import ResidentialFeederAdapter, _prototype

ROOT = Path(__file__).resolve().parents[1]
DATE = "2020-06-20"                       # a stress day on which the FDR-01 head limit binds (unmanaged 315 kW > 265)
CACHE = ROOT / "results" / "feeder_opt_cache" / f"453688f74a21_{DATE}.json"


@pytest.fixture(scope="module")
def rd():
    return R.load_real(verbose=False)


@pytest.fixture(scope="module")
def cache():
    if not CACHE.exists():
        pytest.skip("Stage 4B cache not present (git-ignored)")
    return json.loads(CACHE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("mode", ["baseline", "tariff_diverse", "static_guarded"])
def test_adapter_reproduces_stage4b_per_transformer_strategies(rd, cache, mode):
    ad = ResidentialFeederAdapter("s4b_head_tight", rd)
    rr = ad.run(DATE, mode)
    for t in rr.tx_ids:
        assert np.array_equal(np.round(rr.tx_net()[t], 4), np.asarray(cache["strategies"][mode][t]["net"]))
    # and at full precision against a direct call of the same engine function
    P = _prototype()
    net = F.Network(F.FeederConfig.load("s4b_head_tight"), rd)
    for t, (_, _, r) in zip(rr.tx_ids, rr.runs):
        _, _, r2 = P.chain(pd.Timestamp(DATE), mode, dtx=net.dt[t], cfg=net.txcfg[t],
                           enrol=None if mode == "baseline" else net.scen[t].enrol_fn(net.dt[t]))
        assert np.array_equal(r.net_kw, r2.net_kw) and np.array_equal(r.dev_kw, r2.dev_kw)


def test_adapter_reproduces_stage4b_coordinated_on_binding_day(rd, cache):
    """The coordinated (feeder-LP) run through the adapter equals the Stage 4B record on a day where the head binds.
    (Full-precision equality with a direct chain_feeder call: tools/city_adapter_check.py, results/city/.)"""
    ad = ResidentialFeederAdapter("s4b_head_tight", rd)
    rr = ad.run(DATE, "coordinated")
    ref = cache["coordinated"]["s4b_head_tight"]["tx"]
    for t in rr.tx_ids:
        assert np.array_equal(np.round(rr.tx_net()[t], 4), np.asarray(ref[t]["net"]))
    assert rr.head_net().max() > ad.cfg.head_limit_kw()       # the head limit is genuinely binding (residual)


def test_parent_limit_not_tighter_than_head_is_not_added(rd, monkeypatch):
    """coordinated_parent with a parent capacity at or above the FDR-01 head limit makes exactly the accepted call."""
    seen = {}

    def fake(net, d, mode, limits=(), **kw):
        seen["limits"] = list(limits)
        return [], FO.FeederRun(mode, [])
    monkeypatch.setattr(FO, "chain_feeder", fake)
    ad = ResidentialFeederAdapter("s4b_head_tight", rd)
    ad.run(DATE, "coordinated_parent", parent_limit_kw=np.full(96, ad.cfg.head_limit_kw()))
    assert seen["limits"] == FO.shared_limits(ad.cfg)
    pl = np.full(96, ad.cfg.head_limit_kw())
    pl[80:88] = 200.0
    ad.run(DATE, "coordinated_parent", parent_limit_kw=pl)
    extra = [L for L in seen["limits"] if L.name.startswith("parent:")]
    assert len(extra) == 1 and extra[0].limit_kw_t[84] == 200.0 and extra[0].tx == (0, 1, 2)


def test_time_varying_limit_equal_to_scalar_reproduces_scalar_run(rd):
    """A limit_kw_t that repeats the scalar limit gives the scalar run bit for bit (shortened chain for speed)."""
    d = pd.Timestamp("2020-02-15")
    n1 = F.Network(F.FeederConfig.load("s4b_head_tight"), rd)
    lim = FO.shared_limits(n1.cfg)
    r1, _ = FO.chain_feeder(n1, d, "coordinated", lim, every=12, warm_days=0)
    n2 = F.Network(F.FeederConfig.load("s4b_head_tight"), rd)
    lim2 = [FO.SharedLimit(L.name, L.tx, L.limit_kw, L.limit_kva, L.power_factor, limit_kw_t=(L.limit_kw,) * 96)
            for L in lim]
    r2, _ = FO.chain_feeder(n2, d, "coordinated", lim2, every=12, warm_days=0)
    for (_, _, a), (_, _, b) in zip(r1, r2):
        assert np.array_equal(a.net_kw, b.net_kw)


def test_time_varying_limits_refuse_experimental_paths():
    L = FO.SharedLimit("parent:x", (0,), 10.0, 12.5, 0.8, limit_kw_t=(10.0,) * 96)
    with pytest.raises(NotImplementedError):
        FO.run_feeder_day([], "coordinated", [L], fallback="minimax")
    with pytest.raises(NotImplementedError):
        FO.run_feeder_day([], "coordinated", [L], planner_guard="G1")


def test_limit_vec_wraps_by_time_of_day():
    L = FO.SharedLimit("p", (0,), 5.0, 6.25, 0.8, limit_kw_t=tuple(range(96)))
    assert FO.limit_vec(L, 90, 10).tolist() == [90, 91, 92, 93, 94, 95, 0, 1, 2, 3]
    assert FO.limit_at(L, 97) == 1.0
    assert FO.limit_vec(FO.SharedLimit("q", (0,), 5.0, 6.25, 0.8), 3, 4).tolist() == [5.0] * 4
