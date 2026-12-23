"""Stage 4B: feeder-wide coordination. Synthetic fleets (no real data needed) unless marked."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.sparse import coo_matrix

from suryasetu import feeder as F
from suryasetu import feeder_opt as FO
from suryasetu.config import BLOCKS, DT_H, Config
from suryasetu.optimiser import Forecast, build_plan, extract, plan
from suryasetu.simulate import flatten, initial_states, run_day
from suryasetu.twin import build_fleet, day_inputs

ROOT = Path(__file__).resolve().parents[1]


def _tx(seed, rating=12.0, homes=10):
    cfg = Config()
    cfg.fleet.homes, cfg.fleet.seed, cfg.dt.rating_kva = homes, seed, rating
    hs = build_fleet(cfg)
    act = day_inputs(cfg, hs, np.random.default_rng(seed), 38, 27, 0.1, noise=0.0)
    fc = dict(base=act.base_kw.sum(0), solar=act.solar_kw.sum(0), temp=act.temp, price=act.price)
    return dict(cfg=cfg, homes=hs, act=act, forecast=fc)


@pytest.fixture(scope="module")
def three():
    return [_tx(11, 25.0), _tx(22, 20.0), _tx(33, 16.0)]        # sized so no transformer breaches 100 % on its own


def _inputs(txs, t0=0, devices=True):
    out = []
    for x in txs:
        devs = flatten(x["homes"]) if devices else []
        st = initial_states(flatten(x["homes"]), x["act"].temp)[: len(devs)] if devices else np.zeros(0)
        f = x["forecast"]
        roll = (t0 + np.arange(BLOCKS)) % BLOCKS
        out.append((x["cfg"], devs, st, Forecast(f["base"][roll], f["solar"][roll], f["temp"][roll], f["price"][roll])))
    return out


def _lim(name, tx, kw):
    return FO.SharedLimit(name, tuple(tx), float(kw), float(kw) / 0.8, 0.8)


# ------------------------------------------------------------------ optimiser refactor is exact
def test_build_plan_plus_extract_equals_plan(three):
    cfg, devs, st, fc = _inputs(three)[0]
    a = plan(cfg, devs, st, 0, fc)
    lp, h = build_plan(cfg, devs, st, 0, fc)
    res = lp.solve()
    b = extract(res.x, res.fun, h, fc)
    assert np.array_equal(a["p"], b["p"]) and np.array_equal(a["net"], b["net"]) and a["objective"] == b["objective"]


# ------------------------------------------------------------------ coordination = independent when nothing binds
def test_unconstrained_feeder_lp_separates_into_independent_lps(three):
    inp = _inputs(three)
    plans, info = FO.feeder_plan(inp, 0, [])
    indep = [plan(c, d, s, 0, f) for c, d, s, f in inp]
    assert info["status"] == "optimal"
    assert plans[0]["objective"] == pytest.approx(sum(p["objective"] for p in indep), rel=1e-7)
    plans2, info2 = FO.feeder_plan(inp, 0, [_lim("head", (0, 1, 2), 1e6)])
    assert info2["status"] == "optimal" and plans2[0]["objective"] == pytest.approx(plans[0]["objective"], rel=1e-7)
    assert not info2["limits"]["head"]["binding_now"]


# ------------------------------------------------------------------ shared limits are enforced (checked on the plan's own nets)
def test_head_limit_enforced(three):
    inp = _inputs(three)
    free = FO.feeder_plan(inp, 0, [])[0]
    peak = sum(p["net"] for p in free).max()
    L = 0.97 * peak
    plans, info = FO.feeder_plan(inp, 0, [_lim("head", (0, 1, 2), L)])
    head = sum(p["net"] for p in plans)
    assert info["status"] == "optimal"
    assert head.max() <= L + 1e-6 and head.min() >= -L - 1e-6
    assert info["limits"]["head"]["binding_blocks"] > 0
    assert plans[0]["objective"] >= free[0]["objective"] - 1e-6          # a binding constraint can only cost more
    # accounting: each transformer's planned net = its own forecast base - PV + its own devices only
    for (cfg, devs, st, fc), p in zip(inp, plans):
        assert np.allclose(p["net"], fc.base_kw - fc.solar_kw + p["p"].sum(0), atol=1e-6)
        assert p["p"].shape[0] == len(devs)


def test_branch_limit_enforced_only_on_its_transformers(three):
    inp = _inputs(three)
    free = FO.feeder_plan(inp, 0, [])[0]
    for frac in (0.999, 0.97, 0.5):
        L = frac * (free[1]["net"] + free[2]["net"]).max()
        plans, info = FO.feeder_plan(inp, 0, [_lim("branch:BR-02", (1, 2), L)])
        v = info["limits"]["branch:BR-02"]["planned_violation_kw_max"]
        flow = plans[1]["net"] + plans[2]["net"]
        assert flow.max() <= L + v + 1e-6                                  # met, or the exceedance is reported
        assert (info["status"] == "optimal") == (v <= 1e-9)
    assert info["status"] == "relaxed"                                     # 50 % of the peak cannot be met


def test_infeasible_limit_is_reported_not_hidden(three):
    inp = _inputs(three)
    plans, info = FO.feeder_plan(inp, 0, [_lim("head", (0, 1, 2), 1.0)])
    assert info["status"] == "relaxed" and info["min_violation_kwh"] > 0
    assert info["limits"]["head"]["planned_violation_kw_max"] > 0
    head = sum(p["net"] for p in plans)
    assert (head.max() - 1.0) == pytest.approx(info["limits"]["head"]["planned_violation_kw_max"], abs=1e-6)


def test_zero_participation_violation_equals_uncontrollable_excess(three):
    inp = _inputs(three, devices=False)
    fixed = sum(f.base_kw - f.solar_kw for _, _, _, f in inp)
    L = 0.8 * fixed.max()
    plans, info = FO.feeder_plan(inp, 0, [_lim("head", (0, 1, 2), L)])
    expect = float((np.clip(fixed - L, 0, None) + np.clip(-fixed - L, 0, None)).sum() * DT_H)
    for cfg, _, _, f in inp:                                              # plus any unavoidable local nameplate excess
        n = f.base_kw - f.solar_kw
        expect += float((np.clip(n / cfg.dt.power_factor - cfg.dt.rating_kva, 0, None) * cfg.dt.power_factor).sum() * DT_H)
    assert info["status"] == "relaxed" and info["min_violation_kwh"] == pytest.approx(expect, rel=1e-6, abs=1e-6)
    assert np.allclose(sum(p["net"] for p in plans), fixed, atol=1e-6)    # nothing can move
    plans2, info2 = FO.feeder_plan(inp, 0, [_lim("head", (0, 1, 2), 2 * fixed.max())])
    assert info2["status"] == "optimal"


def test_devices_only_enter_their_own_transformer_balance(three):
    from suryasetu.optimiser import LP
    lp = LP()
    hs = []
    for cfg, devs, st, fc in _inputs(three):
        lp, h = build_plan(cfg, devs, st, 0, fc, lp=lp)
        hs.append(h)
    A = coo_matrix((np.concatenate(lp.eq_v), (np.concatenate(lp.eq_r), np.concatenate(lp.eq_c))),
                   shape=(lp.neq, lp.n)).tocsr()
    for h in hs:
        own = set(np.concatenate(h["p_vars"]).tolist()) | set(h["net"].tolist())
        others = set().union(*[set(np.concatenate(g["p_vars"]).tolist()) for g in hs if g is not h])
        for k in h["net"]:
            rows = A[:, k].nonzero()[0]
            for r in rows:
                cols = set(A[r].nonzero()[1].tolist())
                if cols & set(np.concatenate(h["p_vars"]).tolist()):       # the balance row of this transformer
                    assert cols <= own and not (cols & others)


# ------------------------------------------------------------------ simulation loop
def test_independent_loop_reproduces_run_day(three):
    txs = [dict(x, enrolled=None, init=None) for x in three[:2]]
    fr = FO.run_feeder_day(txs, "independent", plan_every=12)
    for x, r in zip(txs, fr.results):
        r0 = run_day(x["cfg"], x["homes"], x["act"], "suryasetu", x["forecast"], plan_every=12)
        assert np.array_equal(r.net_kw, r0.net_kw) and np.array_equal(r.dev_kw, r0.dev_kw)


def test_coordinated_run_keeps_head_under_limit_and_evs_ready(three):
    txs = [dict(x, enrolled=None, init=None) for x in three]
    ind = FO.run_feeder_day(txs, "independent", plan_every=8)
    hi = sum(r.net_kw for r in ind.results)
    L = 0.97 * hi.max()
    co = FO.run_feeder_day([dict(x, enrolled=None, init=None) for x in three], "coordinated",
                           [_lim("head", (0, 1, 2), L)], plan_every=8)
    hc = sum(r.net_kw for r in co.results)                                # realised (physics), not planned
    assert hc.max() <= L + 0.05 * L and hc.max() < hi.max()
    assert all(l["status"] in ("optimal", "relaxed") for l in co.logs)
    assert sum(r.unmet["ev_kwh"] for r in co.results) == pytest.approx(0.0, abs=1e-6)


def test_zero_enrolment_runs_and_matches_baseline(three):
    x = three[0]
    n = len(flatten(x["homes"]))
    fr = FO.run_feeder_day([dict(x, enrolled=np.zeros(n, bool), init=None)], "coordinated",
                           [_lim("head", (0,), 1.0)], plan_every=24)
    base = run_day(x["cfg"], x["homes"], x["act"], "baseline")
    assert np.allclose(fr.results[0].net_kw, base.net_kw, atol=1e-9)
    assert any(l["status"] == "relaxed" for l in fr.logs)


# ------------------------------------------------------------------ configuration and limits
def test_shared_limits_from_configuration():
    c = F.FeederConfig.load("s4b_branch_limit")
    L = {x.name: x for x in FO.shared_limits(c)}
    assert L["head:FDR-01"].limit_kw == pytest.approx(510 * 0.8) and L["head:FDR-01"].tx == (0, 1, 2)
    assert L["branch:BR-02"].limit_kw == pytest.approx(208 * 0.8) and L["branch:BR-02"].tx == (1, 2)
    assert len(FO.shared_limits(F.FeederConfig.load("three_dt_reference"))) == 1          # head only
    assert F.FeederConfig.load("uc_head_constraint").head_limit_kw() == pytest.approx(382.5 * 0.8)


def test_branch_capacity_schema():
    sys.path.insert(0, str(ROOT / "tools"))
    import feeder_catalogue as FC
    c = FC.reference()
    c["branches"][0]["capacity_kva"] = -5
    with pytest.raises(F.FeederConfigError):
        F.FeederConfig.from_dict(c)
    ref = F.FeederConfig.load("three_dt_reference").to_dict()
    assert all("capacity_kva" not in b for b in ref["branches"])
    p = F.FEEDER_DIR / "s4b_branch_limit.json"
    assert json.loads(p.read_text(encoding="utf-8")) == F.FeederConfig.load(p).to_dict()


def test_stress_scenarios_change_only_limits_or_enrolment():
    sys.path.insert(0, str(ROOT / "tools"))
    import feeder_compare as C
    ref = C.family_key(F.FeederConfig.load("three_dt_reference"))
    for s in ("uc_head_constraint", "s4b_head_tight", "s4b_head_insufficient", "s4b_branch_limit"):
        assert C.family_key(F.FeederConfig.load(s)) == ref
    assert C.family_key(F.FeederConfig.load("s4b_low_enrolment")) != ref
    assert C.family_key(F.FeederConfig.load("s4b_local_binding")) == C.family_key(F.FeederConfig.load("uc_density_mix"))


# ------------------------------------------------------------------ real reference feeder, one planning step (real meters)
def test_real_feeder_single_step_coordination():
    from suryasetu import realdt as R
    try:
        rd = R.load_real(verbose=False)
    except FileNotFoundError:
        pytest.skip("real data not fetched")
    import pandas as pd
    net = F.Network(F.FeederConfig.load("three_dt_reference"), rd)
    d = pd.Timestamp("2020-09-22")
    inp = []
    for t in net.cfg.transformers:
        h, a = net.dt[t.id].day(d)
        devs = flatten(h)
        mask = net.scen[t.id].enrol_fn(net.dt[t.id])
        ctrl = [i for i, m in enumerate(mask(h) if mask else np.ones(len(devs), bool)) if m]
        st = initial_states(devs, a.temp)
        fc = Forecast(R.persistence_forecast(net.dt[t.id], d), np.zeros(BLOCKS), a.temp, a.price)
        inp.append((net.txcfg[t.id], [devs[i] for i in ctrl], st[ctrl], fc))
    free, info0 = FO.feeder_plan(inp, 0, [])
    indep = [plan(c, dv, s, 0, f) for c, dv, s, f in inp]
    assert free[0]["objective"] == pytest.approx(sum(p["objective"] for p in indep), rel=1e-6)
    peak = sum(p["net"] for p in free).max()
    L = 0.95 * peak
    plans, info = FO.feeder_plan(inp, 0, [FO.SharedLimit("head:FDR-01", (0, 1, 2), L, L / 0.8, 0.8)])
    v = info["limits"]["head:FDR-01"]["planned_violation_kw_max"]
    assert sum(p["net"] for p in plans).max() <= L + v + 1e-6
    assert info["n_vars"] > info0["n_vars"]


def test_local_nameplate_breach_triggers_minimum_violation_and_is_not_traded_for_the_head(three):
    """Handbook Step 4B: the head may not be met by pushing a transformer past 100 %. With one transformer too small
    for its own load, the coordinated plan's local violation must not exceed the independent plan's."""
    small = [_tx(11, 3.0), _tx(22, 20.0), _tx(33, 16.0)]
    inp = _inputs(small)
    ind = plan(*inp[0][:3], 0, inp[0][3])
    from suryasetu.optimiser import build_plan as bp
    lp, h = bp(*inp[0][:3], 0, inp[0][3])
    res = lp.solve()
    ind_local = float((res.x[h["ov2"]] * h["pf"] * DT_H).sum())
    assert ind_local > 0                                                  # the local breach is unavoidable
    free = FO.feeder_plan(inp, 0, [])[0]
    L = 0.98 * sum(p["net"] for p in free).max()
    plans, info = FO.feeder_plan(inp, 0, [_lim("head", (0, 1, 2), L)])
    assert info["status"] == "relaxed"
    co_local = info["local_hardcap_planned_kw"][0]
    assert co_local <= max(res.x[h["ov2"]]) + 1e-6                        # no larger local breach than independent
    head = sum(p["net"] for p in plans)
    assert head.max() <= L + info["limits"]["head"]["planned_violation_kw_max"] + 1e-6


def test_oracle_devices_changes_only_forecast_fields():
    """DIAGNOSTIC perfect-foresight helper: forecast fields := actual; what physics must serve is untouched."""
    from suryasetu import realdt as R
    rd = R.load_real(verbose=False)
    net = F.Network(F.FeederConfig.load("three_dt_reference"), rd)
    t = net.cfg.transformers[0].id
    h0, _ = net.dt[t].day("2020-07-20")
    h1, _ = net.dt[t].day("2020-07-20")
    FO.oracle_devices(h1)
    seen = set()
    for a, b in zip(h0, h1):
        for d0, d1 in zip(a.devices, b.devices):
            p0, p1 = d0.params, d1.params
            for k in ("b", "need_kwh", "avail" if d0.kind == "ev" else "need_kwh"):
                if k in p0:
                    assert np.array_equal(np.asarray(p0[k]), np.asarray(p1[k]))
            if p1.get("svc"):
                assert np.array_equal(p1["b_fc"], p1["b"]); seen.add(d1.kind)
            if d1.kind == "ev":
                assert np.array_equal(p1["avail_fc"], p1["avail"]) and p1["need_fc"] == p1["need_kwh"]; seen.add("ev")
    assert {"ac", "ev"} <= seen



def test_household_service_is_never_traded_for_network_relief(three):
    """Handbook Step 2: no strategy may obtain a better peak by leaving EVs short. Under a head limit that cannot
    be met, the coordinated plan uses no more household-service slack (EV energy, readiness, reserve, comfort)
    than the plan without shared limits (the independent optimum), and still reports the violation it cannot remove."""
    inp = _inputs(three)
    _, free = FO.feeder_plan(inp, 0, [])
    plans, info = FO.feeder_plan(inp, 0, [_lim("head", (0, 1, 2), 1.0)])
    assert info["status"] == "relaxed" and info["min_violation_kwh"] > 0
    assert info["service_slack_ref"] == pytest.approx(free["service_slack_plan"], abs=1e-4)
    assert info["service_slack_plan"] <= info["service_slack_ref"] + info["service_tol"] + 1e-9
    head = sum(p["net"] for p in plans)
    assert head.max() > 1.0                                    # the unmet limit is visible, not hidden
