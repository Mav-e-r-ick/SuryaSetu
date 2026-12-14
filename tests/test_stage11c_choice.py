"""Stage 11C: customer profiles, consent, options, feasibility, choice-aware planning, warm-up policy."""
import copy

import numpy as np
import pandas as pd
import pytest

from suryasetu import city_opt as CO
from suryasetu import consent as CS
from suryasetu import customers as CU
from suryasetu import feasibility as FE
from suryasetu import options as OP
from suryasetu import realdt as R
from suryasetu import sectors as S
from suryasetu.city import FlexRegistry
from suryasetu.config import BLOCKS, DT_H
from suryasetu.simulate import flatten, physics

DATE = "2020-06-20"
REQUIRED = ("customer_id", "facility_id", "sector", "archetype", "representation_level", "population_weight",
            "connection_id", "network_node_id", "feeder_id", "branch_id", "transformer_id", "connection_type",
            "baseline_demand", "demand_profile_id", "operating_schedule", "criticality", "protected_loads",
            "available_assets", "flexible_assets", "operating_constraints", "participation_status",
            "consent_preferences", "comfort_or_service_bounds", "data_provenance", "model_fidelity")


@pytest.fixture(scope="module")
def run():
    from suryasetu import choice_sim as CH
    return CH.ChoiceRun(R.load_real(verbose=False), log=lambda *a: None)


@pytest.fixture(scope="module")
def cfg():
    return CU.load_config()


def _asset(run, aid):
    return next(a for a in run.assets if a.id == aid)


def _store(a, name):
    return next(s for s in a.stores if s.name == name)


# ------------------------------------------------------------------------------------------------ profiles
def test_profiles_counts_and_fields(run):
    P = run.profiles
    res = [p for p in P if p.sector == "residential"]
    assert len(res) == 408
    by = {t: sum(p.transformer_id == t for p in res) for t in ("DT-01", "DT-02", "DT-03")}
    assert by == {"DT-01": 200, "DT-02": 128, "DT-03": 80}
    assert sum(bool(p.flexible_assets) for p in res) == 234
    for p in P:
        d = p.to_json()
        for f in REQUIRED:
            assert f in d
        assert p.mapping_status == CU.MAPPED
    fac = [p for p in P if p.sector != "residential"]
    assert {p.customer_id for p in fac} == {"IND-1", "COM-1", "HOS-1", "WTR-1", "DEP-1", "UTILITY-BESS-1"}
    assert all(p.population_weight == 1.0 and p.representation_level == "single representative site" for p in fac)
    assert all(set(p.flexible_assets) <= {"ac", "pump", "ev"} for p in res)          # no household battery


def test_unmapped_connection_insufficient_data(run, cfg):
    u = CU.unmapped_profile(run.city, cfg)
    assert u.mapping_status == CU.INSUFFICIENT and u.participation_status == CU.INSUFFICIENT
    o = OP.Option("x", u.customer_id, "HVAC", "COORDINATED_SCHEDULE", {}, "")
    st = _store(_asset(run, "COM-1"), "HVAC (building thermal mass)")
    r = FE.assess_store(o, u, _asset(run, "COM-1"), st, cfg, consent_state="ACCEPTED", ctx=run.ctx)
    assert r.status == "INSUFFICIENT_DATA" and not r.executable                    # never guessed
    assert any("not mapped" in c for c in r.unknown_conditions)


def test_not_modelled_archetypes_listed(cfg):
    names = " ".join(x["archetype"] for x in cfg["not_modelled"])
    for a in ("batch manufacturing", "steel", "office", "school", "public EV charging", "data centre",
              "household battery"):
        assert a in names


def test_nested_participation_and_personas(run, cfg):
    ids = [p.customer_id for p in run.profiles if p.sector == "residential" and p.flexible_assets]
    seed = cfg["residential"]["participation_seed"]
    s30, s60, s90 = (set(CU.nested_participants(ids, x, seed)) for x in (0.3, 0.6, 0.9))
    assert s30 <= s60 <= s90 and len(s60) == round(0.6 * len(ids))
    assert CU.nested_participants(ids, 0.0, seed) == []
    a = CU.assign_personas(ids, cfg["residential"]["personas"], 1)
    assert a == CU.assign_personas(ids, cfg["residential"]["personas"], 1)


# ------------------------------------------------------------------------------------------------ consent
def test_consent_valid_and_invalid_transitions():
    c = CS.Consent("H", "ac")
    c.to("ELIGIBLE", "t").to("OFFERED", "t").to("ACCEPTED", "t").to("OVERRIDDEN", "t").to("ACCEPTED", "t")
    c.to("WITHDRAWN", "t")
    assert [h["to"] for h in c.history][-1] == "WITHDRAWN"
    for frm, bad in (("NOT_ENROLLED", "ACCEPTED"), ("REJECTED", "ACCEPTED"), ("OFFERED", "OVERRIDDEN"),
                     ("WITHDRAWN", "ACCEPTED")):
        x = CS.Consent("H", "a", frm)
        with pytest.raises(CS.ConsentError):
            x.to(bad, "t")
        assert x.state == frm and not x.history


def test_trace_order_and_decision_records():
    led = CS.Ledger("T", DATE)
    led.step("o1", "Offer")
    with pytest.raises(CS.ConsentError):
        led.step("o1", "Decision")
    led.step("o1", "Feasibility")
    with pytest.raises(CS.ConsentError):
        led.step("o1", "Feasibility")
    r1 = led.decide("H", "o1", "ac", "ACCEPTED", "EXPLICIT_OFFER", (-1, 80), "x")
    r2 = led.decide("H", "o2", "ac", "ACCEPTED", "EXPLICIT_OFFER", (0, 28), "x")
    assert (r1.decision, r1.decision_status, r1.effective_from) == ("ACCEPTED", "ACTIONABLE", "D 00:00")
    assert (r2.decision, r2.decision_status) == ("ACCEPTED", "EXPIRED")      # offer for day D only
    assert "not in the day-ahead plan" in r2.resulting_availability and r2.closure_reason
    for f in ("decision_id", "customer_id", "offer_id", "asset", "scenario", "planning_window", "decision",
              "consent_basis", "sim_time", "reason", "restrictions", "resulting_availability", "decision_status",
              "effective_from", "effective_until", "closure_reason"):
        assert f in r1.to_json()


# ------------------------------------------------------------------------------------------------ options
def test_options_existing_assets_only(run, cfg):
    p = next(x for x in run.profiles if x.sector == "residential" and x.flexible_assets)
    for k in p.flexible_assets:
        opts = OP.options_for(p, k)
        assert opts[0].kind == "CONTINUE_NORMAL" and opts[0].is_default
    with pytest.raises(OP.NoSuchAsset):
        OP.options_for(p, "battery")
    ind = _asset(run, "IND-1")
    prof = run.by_id["IND-1"]
    for o in OP.sector_options(prof, ind, cfg):
        if o.asset != "auxiliary (effluent treatment, fans)":
            assert o.kind == "CONTINUE_NORMAL"          # protected process loads: no flexibility offer
    com = OP.sector_options(run.by_id["COM-1"], _asset(run, "COM-1"), cfg)
    assert {o.kind for o in com if o.asset == "refrigeration (cold rooms)"} == {"CONTINUE_NORMAL"}
    with pytest.raises(OP.NoSuchAsset):
        OP.options_for(prof, "furnace", asset=ind, cfg=cfg)


def test_comfort_band_limits():
    class D:
        kind, home, p_max = "ac", 0, 0.66
        params = dict(svc=True, b=np.full(BLOCKS, 1.0), cap=0.66, borrow=0.22, k_per_kwh=1 / 0.22, loss=0.0)
    d = D()
    with pytest.raises(ValueError):
        OP.apply_ac_band(d, 1.5)
    OP.apply_ac_band(d, 0.5)
    assert abs(d.params["borrow"] - 0.11) < 1e-12
    s = 0.0
    for b in range(8):                                  # the controller commands nothing: physics holds the limit
        s, p, um = physics(d, s, 0.0, b, 30.0)
        assert -s <= 0.11 + 1e-12 and um <= 0.5 + 1e-9


def test_ev_delay_mechanism():
    """Every EV on DT-03 and every offered delay: k = 0 rebuilds the device exactly; a k-block delay masks exactly
    the first k plugged-in blocks, starts charging k blocks later, keeps the rated power and the session energy."""
    from suryasetu import feeder as F
    net = F.Network(F.FeederConfig.load("s4b_head_tight"), R.load_real(verbose=False))
    dt = net.dt["DT-03"]
    homes, _ = dt.day(pd.Timestamp(DATE))
    evs = [d for d in flatten(homes) if d.kind == "ev"]
    assert len(evs) >= 3
    for d in evs:
        b0, a0, f0 = d.baseline_kw.copy(), d.params["avail"].copy(), d.params["avail_fc"].copy()
        OP.apply_ev_delay(d, dt, DATE, 0)
        assert np.array_equal(b0, d.baseline_kw) and np.array_equal(a0, d.params["avail"])
        assert np.array_equal(f0, d.params["avail_fc"])
        e, _, _ = OP.ev_sessions(dt, d.home, DATE)
        a = int(e["arrive"])
        for k in OP.EV_DELAYS:
            ed = OP._delayed(e, k)
            assert ed["arrive"] == a + k
            assert not ed["avail"][a:a + k].any() and ed["avail"][a + k:].all() == e["avail"][a + k:].all()
            assert np.flatnonzero(ed["base"] > 0)[0] != a and ed["base"][a + k] > 0 and not ed["base"][a:a + k].any()
            assert abs(ed["base"].sum() - e["base"].sum()) < 1e-12           # energy preserved
            assert ed["base"].max() <= e["p"] + 1e-12                          # rated power respected
            assert OP.ev_delay_shortfall(dt, d.home, DATE, k) == 0.0


# ------------------------------------------------------------------------------------------------ feasibility
def _st_res(run, cfg, aid, name, req=None, state="ACCEPTED"):
    from suryasetu.choice_sim import _requirement_copy
    a = _asset(run, aid)
    prof = run.by_id.get(aid) or run.by_id[f"UTILITY-{aid}"]
    o = [x for x in OP.sector_options(prof, a, cfg) if x.asset == name]
    o = [x for x in o if not x.is_default] or o
    st = _store(a, name)
    return FE.assess_store(o[0], prof, a, st, cfg, consent_state=state,
                           planning_store=_requirement_copy(st, req) if req else None,
                           scenario_note=req["note"] if req else None, ctx=run.ctx)


def test_feasibility_statuses_by_sector(run, cfg):
    r = _st_res(run, cfg, "IND-1", "process pumps (intermediate tank)")
    assert r.status == "INFEASIBLE" and "protected load" in r.binding_constraints
    aux = _st_res(run, cfg, "IND-1", "auxiliary (effluent treatment, fans)")
    assert aux.status == "FEASIBLE_WITH_CONDITIONS" and aux.executable          # synthetic envelope: operating cond.
    assert not aux.outstanding_conditions
    c3 = run.sc["scenarios"]["C3"]["requirements"][0]
    r3 = _st_res(run, cfg, "IND-1", c3["store"], c3)
    assert r3.status == "INFEASIBLE" and any("SYNTHETIC continuous" in b for b in r3.binding_constraints)
    assert _st_res(run, cfg, "COM-1", "refrigeration (cold rooms)").status == "INFEASIBLE"
    assert _st_res(run, cfg, "COM-1", "HVAC (building thermal mass)").executable
    h = _st_res(run, cfg, "HOS-1", "discretionary HVAC (wards, admin)")
    assert h.status == "FEASIBLE_WITH_CONDITIONS" and any("clinical" in c["text"] for c in h.conditions)
    c4 = run.sc["scenarios"]["C4"]["requirements"][0]
    w0, w4 = _st_res(run, cfg, "WTR-1", c4["store"]), _st_res(run, cfg, "WTR-1", c4["store"], c4)
    p0 = w0.gates["operational"]["evidence"]["reduction_potential_kwh"]
    p4 = w4.gates["operational"]["evidence"]["reduction_potential_kwh"]
    assert p4 < p0 and w4.binding_constraints and w4.executable
    assert _st_res(run, cfg, "DEP-1", "e-bus 01").executable
    b = _st_res(run, cfg, "BESS-1", "battery", state=None)
    assert b.executable and b.gates["participation"]["outcome"] == "PASS"
    for x in (r, r3, h, b, aux):
        assert x.status in FE.STATUSES and x.engineering_validation_required
        assert set(x.gates) == set(FE.GATES)


def test_hospital_critical_never_offered(run, cfg):
    hos = _asset(run, "HOS-1")
    names = {o.asset for o in OP.sector_options(run.by_id["HOS-1"], hos, cfg)}
    assert not any(f.name in names for f in hos.fixed)
    assert all(f.protected for f in hos.fixed)


def test_residential_feasibility(run):
    p = next(x for x in run.profiles if x.sector == "residential" and "ac" in x.flexible_assets)
    ok = OP.Option("a", p.customer_id, "ac", "AC_BAND_1.0K", dict(band_k=1.0), "")
    bad = OP.Option("b", p.customer_id, "ac", "AC_BAND_1.5K", dict(band_k=1.5), "")
    r = FE.assess_residential(ok, p, consent_state="ACCEPTED", ctx=run.ctx)
    assert r.status == "FEASIBLE" and r.executable                     # reachable, no outstanding condition
    r = FE.assess_residential(bad, p, consent_state="ACCEPTED", ctx=run.ctx)
    assert r.status == "INFEASIBLE" and "AC individual band <= 1 K" in r.binding_constraints
    pay = OP.Option("c", p.customer_id, "ac", "AC_BAND_1.0K", dict(band_k=1.0, incentive_rs=5), "")
    assert FE.assess_residential(pay, p, consent_state="ACCEPTED", ctx=run.ctx).status == "INFEASIBLE"


# ------------------------------------------------------------------------------------------------ optimiser
def test_plan_controllable_defaults_and_demand_preservation(run):
    A, c = run.assets, run.city
    bg = {run.cr.rnode: run.res_fc}
    p0, _ = CO.plan(A, "coordinated", c.tariff, city=c, background=bg)
    allc = {(a.id, s.name) for a in A for s in a.stores}
    p1, _ = CO.plan(A, "coordinated", c.tariff, city=c, background=bg, controllable=allc)
    assert all(np.array_equal(p0[a][k], p1[a][k]) for a in p0 for k in p0[a])
    p2, info = CO.plan(A, "coordinated", c.tariff, city=c, background=bg, controllable=set())
    for a in A:
        n1 = CO.execute(a, p2[a.id], own_control={s.name for s in a.stores})[1]
        assert np.array_equal(n1, CO.unmanaged(a)[1])                    # no missing, no double-counted energy
        assert np.array_equal(CO.execute(a, p0[a.id])[1], CO.execute(a, p0[a.id], own_control=None)[1])
    # partial: excluded stores keep today's schedule, controllable ones are planned; node energy accounted once
    ctrl = {("COM-1", "HVAC (building thermal mass)"), ("BESS-1", "battery")}
    p3, i3 = CO.plan(A, "coordinated", c.tariff, city=c, background=bg, controllable=ctrl)
    for a in A:
        for s in a.stores:
            if (a.id, s.name) not in ctrl:
                assert np.array_equal(p3[a.id][s.name], CO._ref(s))
    assert "COM-1:refrigeration (cold rooms)" in i3["own_control"]


def test_bounded_copy_and_registry(run, cfg):
    """The registry's eligible set is checked against an independently computed expectation: a store is eligible
    under a node iff the node is on its path, it is not protected (Store.flexible) and it is in the controllable
    set; excluded stores carry the reason given."""
    a = _asset(run, "WTR-1")
    st = a.stores[0]
    before = np.asarray(st.s_min, float).copy()
    b = OP.bounded_copy(a, {st.name: dict(s_min=np.asarray(st.s_min) + 10)})
    assert np.array_equal(np.asarray(st.s_min), before) and b.stores[0] is not st
    from suryasetu import consent as _cs
    led = _cs.Ledger("REG", DATE)
    fd = dict(run.sc["facility_decisions"], **{"COM-1": "REJECT", "HOS-1": "WITHDRAW", "WTR-1": "EXPIRE"})
    ctrl, reasons, pa, rows = run.sector_decisions(led, fd, [])
    reg = FlexRegistry(run.city)
    for x in run.assets:
        reg.add_asset(x, S.default_schedule, controllable=ctrl, reasons=reasons)
    for nid in ("PF-1", "PF-2", "SS-1"):
        expect = {f"{x.id}:{s.name}" for x in run.assets for s in x.stores
                  if nid in run.city.path_to_root(x.node) and s.flexible and (x.id, s.name) in ctrl}
        assert {e.id for e in reg.eligible(nid)} == expect
    exc = {e.id: e.excluded for e in reg.excluded()}
    for x in ("COM-1:HVAC (building thermal mass)", f"WTR-1:{st.name}", "HOS-1:laundry / CSSD batch"):
        assert x in exc and exc[x]
    assert "REJECTED" in exc["COM-1:HVAC (building thermal mass)"]
    assert "WITHDRAWN" in exc["HOS-1:laundry / CSSD batch"] and "NO_ANSWER" in exc[f"WTR-1:{st.name}"]
    assert "BESS-1:battery" in {e.id for e in reg.eligible("SS-1")}                   # utility resource
    assert not any(k.startswith("COM-1:refrigeration") for k in {e.id for e in reg.eligible("SS-1")})
    reg0 = FlexRegistry(run.city)
    for x in run.assets:
        reg0.add_asset(x, S.default_schedule)
    assert not reg0.excluded()
    assert {e.id for e in reg0.eligible("SS-1")} == {f"{x.id}:{s.name}" for x in run.assets for s in x.stores
                                                      if s.flexible}


# ------------------------------------------------------------------------------------------------ warm-up and 0 %
def test_zero_participation_bit_identical_and_warmup_policy(run):
    o = run.run_case("T_p00", 0.0)
    r = o["residential"]
    assert r["bit_identical_to_unmanaged"] == {"DT-01": True, "DT-02": True, "DT-03": True}
    assert r["warmup_calls"] == 12 and r["enrolled_on_measured_day"] == 0        # 4 warm-up days x 3 DTs
    assert r["non_participant_devices_identical_to_unmanaged"]
    assert r["comfort"]["max_home_k_hours"] == 0.0 and r["withdrawn"]["withdrawn_households"] == 0
    assert o["canonical_assets_unchanged"]
    tr = o["ledger"]["trace"]
    assert all([s["stage"] for s in v] == list(CS.TRACE_STAGES) for v in tr.values())


def test_policy_applied_on_warmup_and_measured_days(run):
    """Exact policy application on each of the 4 warm-up days and the measured day, per device: enrolment,
    comfort parameter, withdrawal effect, consent timestamps."""
    from suryasetu import choice_sim as CH
    led = CS.Ledger("T", DATE)
    pol, rows, info = run.residential_decisions(led, 0.3)
    assert info["participants"] == round(0.3 * info["eligible_households"])
    net = run.adapter.network()
    p2 = CH.HouseholdPolicy(net, DATE, pol.standing, pol.measured_off, pol.overrides)
    byk = {(r["t"], r["home"], r["kind"]): r for r in rows}
    for dd in range(-4, 1):
        day = pd.Timestamp(DATE) + pd.Timedelta(days=dd)
        for t in net.dt:
            homes, _ = net.dt[t].day(day)
            out = p2(t, day, homes)
            assert ("overrides" in out) == (dd == 0 and bool(pol.overrides.get(t)))
            for i, d in enumerate(flatten(homes)):
                key = (t, d.home, d.kind)
                r = byk.get(key)
                sett = pol.standing.get(key)
                withdrawn_today = dd == 0 and key in pol.measured_off
                expect_en = bool(sett and sett[0] in OP.ENROLLING and not withdrawn_today)
                assert bool(out["enrolled"][i]) == expect_en, (key, dd)
                if r is None or r["state"] in ("REJECTED", "PENDING_EXPIRED", "INFEASIBLE"):
                    assert not out["enrolled"][i] and sett is None
                if sett and sett[0].startswith("AC_BAND_"):
                    assert abs(d.params["borrow"] - sett[1]["band_k"] * OP.AC_KWH_PER_K) < 1e-12
                    assert (d.params["cap"] == 0.0) == withdrawn_today          # own thermostat, no pre-cooling
    for r in rows:
        dec = [x for x in led.decisions if x.offer_id == r["offer_id"]]
        if r["state"] in ("ACCEPTED", "OVERRIDDEN", "WITHDRAWN"):
            acc = [x for x in dec if x.decision == "ACCEPTED"][0]
            assert (acc.sim_time, acc.effective_from) == ("D-5 12:00", "D-4 00:00")     # before the first warm-up
        if r["state"] == "WITHDRAWN":
            w = [x for x in dec if x.decision == "WITHDRAWN"][0]
            assert w.sim_time == "D-1 23:00" and w.effective_from == "D 00:00"
    led2 = CS.Ledger("T", DATE)
    pol2, rows2, _ = run.residential_decisions(led2, 0.3)
    assert rows == rows2 and pol.signature() == pol2.signature()                 # deterministic
