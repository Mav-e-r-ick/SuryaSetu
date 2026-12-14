"""Stage 11C corrective revision: tests for the closure-review defects (withdrawal comfort, pre-authorisation
limits, consent-aware participation gate, reachable statuses, timeline and pending lifecycle, cache identity,
modelled-AC and unclassified-store paths, EV withdrawal energy)."""
import copy
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from suryasetu import city_opt as CO
from suryasetu import consent as CS
from suryasetu import customers as CU
from suryasetu import feasibility as FE
from suryasetu import options as OP
from suryasetu import realdt as R
from suryasetu.config import BLOCKS, DT_H
from suryasetu.simulate import Override, flatten, physics

DATE = "2020-06-20"
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def run():
    from suryasetu import choice_sim as CH
    return CH.ChoiceRun(R.load_real(verbose=False), log=lambda *a: None)


@pytest.fixture(scope="module")
def cfg():
    return CU.load_config()


@pytest.fixture(scope="module")
def o30(run):
    return run.run_case("T30", 0.3)


def _asset(run, aid):
    return next(a for a in run.assets if a.id == aid)


def _audit_module():
    spec = importlib.util.spec_from_file_location("audit_choice", ROOT / "tools" / "audit_choice.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class _AC:
    """Synthetic metered (svc) AC fixture with the Engine 2 parameter names."""
    kind, home = "ac", 0

    def __init__(self, b=0.3, p_max=0.66, borrow=0.22):
        self.p_max = p_max
        self.params = dict(svc=True, b=np.full(BLOCKS, b), cap=0.66, borrow=borrow, k_per_kwh=1 / 0.22, loss=0.0)
        self.baseline_kw = np.full(BLOCKS, b)


# ------------------------------------------------------------------------------------------------ P0-1 withdrawal
def test_withdrawn_ac_recovers_debt_physically():
    """Own thermostat after withdrawal: debt never increases, is repaid as fast as the rating allows, the repaid
    energy appears as consumption above the household's own use, nothing is erased, no pre-cooling."""
    d = _AC(b=0.3, p_max=0.66, borrow=0.22)
    assert OP.withdrawn_ac_own_control(d)
    s0 = -0.20                                          # 0.91 K inherited from the warm-up days
    s, extra = s0, 0.0
    for b in range(BLOCKS):
        cmd = float(d.baseline_kw[b])                   # Engine 2: non-enrolled svc device follows baseline_kw
        s2, p, um = physics(d, s, cmd, b, 30.0)
        assert s2 >= s - 1e-12                          # debt never increases
        assert s2 <= 1e-12                              # never pre-cools
        assert abs((s2 - s) - (p - 0.3) * DT_H) < 1e-12  # no artificial erasure: change == energy above own use
        assert p <= max(d.p_max, 0.3) + 1e-12
        extra += (p - 0.3) * DT_H
        s = s2
    assert abs(s) < 1e-12 and abs(extra - (-s0)) < 1e-12   # fully recovered; recovery energy == debt
    # the defect being corrected: without own control the inherited debt persists all day
    d2 = _AC(b=0.3)
    s = s0
    for b in range(BLOCKS):
        s, p, um = physics(d2, s, float(d2.baseline_kw[b]), b, 30.0)
    assert abs(s - s0) < 1e-12


def test_withdrawn_ac_recovery_limited_by_rating_is_not_erased():
    d = _AC(b=0.62, p_max=0.66, borrow=0.22)            # only 0.04 kW spare: slow recovery
    OP.withdrawn_ac_own_control(d)
    s = -0.22
    path = []
    for b in range(BLOCKS):
        s, p, um = physics(d, s, float(d.baseline_kw[b]), b, 30.0)
        path.append(s)
    assert path[0] > -0.22 and abs(path[0] - (-0.22 + 0.04 * DT_H)) < 1e-12   # partial, honest repayment
    assert abs(path[-1]) < 1e-12


def test_scenario_withdrawn_households_audited(run, o30):
    r = o30["residential"]
    w = r["withdrawn"]
    assert w["withdrawn_households"] > 0 and w["withdrawn_ac"] > 0
    assert w["withdrawn_ac_debt_increase_blocks"] == 0
    assert w["withdrawn_ac_with_start_debt"] > 0 and w["recovery_kwh"] > 0          # recovery is real consumption
    tr = o30["ledger"]["trace"]
    seen = 0
    for k, t in tr.items():
        if t[2].get("final_state") == "WITHDRAWN":
            assert not t[3]["in_day_ahead_plan"] and not t[3]["standing_setting"]     # no new flexible action
            assert t[3]["consent_at_planning_point"] == "WITHDRAWN"
            if k.endswith(":ac"):
                seen += 1
                out = t[-1]
                assert out["band_limit_k"] is not None and out["max_band_k"] <= out["band_limit_k"] + 1e-9
                assert out["debt_increase_blocks"] == 0
                assert (out["start_debt_k"] > 1e-9) == (out["recovery_kwh"] > 1e-9)
    assert seen == w["withdrawn_ac"]
    # the audit evaluates every household, withdrawn ones included, and finds nothing
    m = _audit_module()
    sc = run.sc
    findings, summ = m.audit_case(o30, {x["customer_id"]: x for x in sc["pre_authorisations"]})
    assert findings == []
    assert summ["ac_devices_audited"] == sum(1 for k in tr if k.endswith(":ac"))
    assert r["non_participant_devices_identical_to_unmanaged"]


def test_audit_detects_withdrawn_comfort_violation(run, o30):
    o = copy.deepcopy(o30)
    k = next(k for k, t in o["ledger"]["trace"].items() if t[2].get("final_state") == "WITHDRAWN" and k.endswith(":ac"))
    o["ledger"]["trace"][k][-1]["debt_increase_blocks"] = 3
    findings, _ = _audit_module().audit_case(o, {x["customer_id"]: x for x in run.sc["pre_authorisations"]})
    assert any("withdrawn AC comfort debt increased" in f for f in findings)
    o = copy.deepcopy(o30)
    k = next(k for k, t in o["ledger"]["trace"].items() if t[2].get("final_state") == "REJECTED" and k.endswith(":ac"))
    o["ledger"]["trace"][k][-1]["k_hours"] = 2.0
    findings, _ = _audit_module().audit_case(o, {x["customer_id"]: x for x in run.sc["pre_authorisations"]})
    assert any("REJECTED household has" in f for f in findings)


def test_late_withdrawal_and_cache_identity(run, o30):
    """A withdrawal after the planning point: household override from that block; consent and decision recorded
    at that time; the different policy is never served from the 30 % cache."""
    led = CS.Ledger("x", DATE)
    _, rows, _ = run.residential_decisions(led, 0.3)
    cid = next(r["customer_id"] for r in rows if r["kind"] == "ac" and r["state"] == "ACCEPTED")
    o = run.run_case("T30L", 0.3, late_withdrawals={cid: 64})
    assert not o["residential_run_reused"]
    assert o["residential_cache_key"][0] != o30["residential_cache_key"][0]
    tr = o["ledger"]["trace"][f"T30L:{cid}:ac"]
    assert tr[2]["final_state"] == "WITHDRAWN_AFTER_PLANNING" and tr[3]["consent_at_planning_point"] == "ACCEPTED"
    assert tr[-1]["late_withdrawal_block"] == 64
    con = [c for c in o["ledger"]["consents"] if c["customer_id"] == cid and c["asset"] == "ac"][0]
    assert con["state"] == "WITHDRAWN" and con["history"][-1]["sim_time"] == "D 16:00"
    dec = [d for d in o["ledger"]["decisions"] if d["offer_id"] == f"T30L:{cid}:ac" and d["decision"] == "WITHDRAWN"]
    assert dec and "household_override_until_day_end" in dec[0]["reason"]


# ------------------------------------------------------------------------------------------------ P0-2 pre-auth
def _pa(**kw):
    base = dict(customer_id="DEP-1", assets=["kind:ev"], scope=["COORDINATED_SCHEDULE"], window_hours=(0, 24),
                max_action={"shifted_energy_kwh": 180.0}, max_impact={"departure_shortfall_kwh": 0.0},
                scenarios=["S1_head"], effective_from="2020-06-01", expiry="2020-12-31")
    base.update(kw)
    return CS.PreAuthorisation(**base)


def _chk(pa, **kw):
    a = dict(customer_id="DEP-1", asset_name="e-bus 01", category="ev", option_kind="COORDINATED_SCHEDULE",
             scenario="S1_head", date=DATE, offer_window=(0, 96), action={"shifted_energy_kwh": 150.0},
             impact={"departure_shortfall_kwh": 0.0})
    a.update(kw)
    return pa.check(**a)


@pytest.mark.parametrize("change, ok, why", [
    (dict(), True, None),
    (dict(asset_name="battery", category="battery"), False, "not in scope"),
    (dict(customer_id="COM-1"), False, "different customer"),
    (dict(scenario="S2_local"), False, "scenario"),
    (dict(option_kind="OTHER"), False, "option OTHER"),
    (dict(action={"shifted_energy_kwh": 180.0}), True, None),                  # exactly at maximum
    (dict(action={"shifted_energy_kwh": 180.01}), False, "exceeds the maximum"),
    (dict(impact={"departure_shortfall_kwh": 0.0}), True, None),
    (dict(impact={"departure_shortfall_kwh": 0.01}), False, "impact departure_shortfall_kwh"),
    (dict(date="2021-01-01"), False, "expired"),
    (dict(date="2020-05-31"), False, "not yet effective"),
    (dict(action={}), False, "proposed action"),
    (dict(impact={"other": 0.0}), False, "proposed impact"),
])
def test_preauthorisation_limits(change, ok, why):
    got, reasons = _chk(_pa(), **change)
    assert got is ok, reasons
    if why:
        assert any(why in r for r in reasons), reasons


@pytest.mark.parametrize("window, offer, ok", [
    ((6, 22), (24, 88), True),       # inside
    ((6, 22), (16, 40), False),      # starts before the permitted window
    ((6, 22), (80, 92), False),      # ends after it
    ((6, 22), (88, 96), False),      # after the window
    ((6, 22), (60, 96), False),      # extends beyond the window
    ((0, 24), (0, 96), True),
])
def test_preauthorisation_window(window, offer, ok):
    got, reasons = _chk(_pa(window_hours=window), offer_window=offer)
    assert got is ok, reasons


@pytest.mark.parametrize("pa_kw, why", [
    (dict(max_action={}), "max action bound"),
    (dict(max_impact={}), "max impact bound"),
    (dict(max_action={"shifted_energy_kwh": None}), "max action bound"),
    (dict(withdrawn=True, withdrawn_at="D-1 23:00"), "withdrawn"),
    (dict(window_hours=None), "window"),
])
def test_preauthorisation_fails_closed(pa_kw, why):
    got, reasons = _chk(_pa(**pa_kw))
    assert not got and any(why in r for r in reasons), reasons
    with pytest.raises(CS.ConsentError):
        _pa().covers("COORDINATED_SCHEDULE", "S1_head", DATE)          # the partial check no longer exists


def test_preauthorisation_through_flow(run):
    """Depot: covered -> controllable; a pre-authorisation whose window excludes the vehicles' plug-in windows ->
    not covered -> participation FAIL -> never controllable."""
    led = CS.Ledger("PA", DATE)
    ctrl, reasons, pa, rows = run.sector_decisions(led, dict(run.sc["facility_decisions"]), [])
    dep = [r for r in rows if r["asset"] == "DEP-1"]
    assert dep and all(r["controllable"] and r["preauthorisation"]["covered"] for r in dep)
    sc = copy.deepcopy(run.sc)
    sc["pre_authorisations"][0]["window_hours"] = [6, 24]
    old = run.sc
    run.sc = sc
    try:
        led = CS.Ledger("PA2", DATE)
        ctrl2, reasons2, _, rows2 = run.sector_decisions(led, dict(sc["facility_decisions"]), [])
    finally:
        run.sc = old
    dep2 = [r for r in rows2 if r["asset"] == "DEP-1"]
    assert all(not r["controllable"] and not r["preauthorisation"]["covered"] for r in dep2)
    assert all(r["feasibility_result"]["gates"]["participation"]["outcome"] == "FAIL" for r in dep2)
    assert not any(a == "DEP-1" for a, _ in ctrl2)


# ------------------------------------------------------------------------------------------------ P0-3 consent gate
@pytest.mark.parametrize("state, dstatus, outcome", [
    ("NOT_ENROLLED", None, "FAIL"), ("ELIGIBLE", None, "CONDITIONAL"), ("OFFERED", None, "CONDITIONAL"),
    ("ACCEPTED", "ACTIONABLE", "PASS"), ("ACCEPTED", "PENDING", "CONDITIONAL"), ("REJECTED", None, "FAIL"),
    ("PRE_AUTHORISED", None, "FAIL"), ("WITHDRAWN", None, "FAIL"), ("EXPIRED", None, "FAIL"),
    ("OVERRIDDEN", "ACTIONABLE", "PASS"), ("INFEASIBLE", None, "FAIL")])
def test_participation_gate_states(run, state, dstatus, outcome):
    p = next(x for x in run.profiles if x.sector == "residential" and "pump" in x.flexible_assets)
    o = OP.Option("o", p.customer_id, "pump", "PUMP_PRESHIFT", {}, "")
    r = FE.assess_residential(o, p, consent_state=state, decision_status=dstatus, ctx=run.ctx)
    assert r.gates["participation"]["outcome"] == outcome
    assert r.executable == (outcome == "PASS")
    assert r.consent_state == state                       # assessed, never changed


def test_consent_states_through_planner(run):
    """Withdrawn, expired, late (pending -> expired), rejected and accepted-but-infeasible site offers never enter
    the optimiser; the utility battery needs no consent."""
    fd = dict(run.sc["facility_decisions"], **{"HOS-1": "WITHDRAW", "COM-1": "EXPIRE", "WTR-1": "LATE"})
    req = run.sc["scenarios"]["C3"]["requirements"]
    led = CS.Ledger("ST", DATE)
    ctrl, reasons, pa, rows = run.sector_decisions(led, fd, req)
    by = {(r["asset"], r["store"]): r for r in rows}
    for a, s, cons in (("HOS-1", "laundry / CSSD batch", "WITHDRAWN"), ("COM-1", "HVAC (building thermal mass)", "EXPIRED"),
                       ("WTR-1", "pumps -> service reservoir", "OFFERED")):
        r = by[(a, s)]
        assert r["consent_at_planning_point"] == cons and not r["controllable"]
        assert (a, s) not in ctrl
    aux = by[("IND-1", "auxiliary (effluent treatment, fans)")]
    assert aux["decision"] == "ACCEPTED" and aux["technical_status"] == "INFEASIBLE" and not aux["controllable"]
    wtr = [d for d in led.decisions if d.offer_id.endswith("WTR-1:pumps -> service reservoir")][0]
    assert wtr.decision == "ACCEPTED" and wtr.decision_status == "EXPIRED" and wtr.closure_reason
    assert ("BESS-1", "battery") in ctrl and by[("BESS-1", "battery")]["basis"] == "UTILITY_RESOURCE"
    A = [pa[a.id] for a in run.assets]
    plans, info = CO.plan(A, "coordinated", run.city.tariff, city=run.city, background={run.cr.rnode: run.res_fc},
                          controllable=ctrl)
    for a in A:
        for s in a.stores:
            if (a.id, s.name) not in ctrl:
                assert np.array_equal(plans[a.id][s.name], CO._ref(s))     # today's schedule, not optimised
    assert "HOS-1:laundry / CSSD batch" in info["own_control"]


# ------------------------------------------------------------------------------------------------ P0-4 statuses
def test_all_four_statuses_reachable_through_real_flow(run, o30, cfg):
    statuses = set()
    for tr in o30["ledger"]["trace"].values():
        statuses.add(tr[3]["status"])
    assert {"FEASIBLE", "FEASIBLE_WITH_CONDITIONS", "INFEASIBLE"} <= statuses
    feas = [tr for tr in o30["ledger"]["trace"].values() if tr[3]["status"] == "FEASIBLE"]
    assert feas and all(tr[3]["executable"] for tr in feas)
    u = CU.unmapped_profile(run.city, cfg)
    com = _asset(run, "COM-1")
    st = next(s for s in com.stores if s.name.startswith("HVAC"))
    o = OP.Option("x", u.customer_id, st.name, "COORDINATED_SCHEDULE", {}, "")
    assert FE.assess_store(o, u, com, st, cfg, consent_state="ACCEPTED", ctx=run.ctx).status == "INSUFFICIENT_DATA"
    # a required network element without a declared limit is missing data, not a pass
    ctx = copy.deepcopy(run.ctx)
    ctx.nodes["DT-01"]["limit_kw"] = None
    p = next(x for x in run.profiles if x.transformer_id == "DT-01" and "pump" in x.flexible_assets)
    r = FE.assess_residential(OP.Option("y", p.customer_id, "pump", "PUMP_PRESHIFT", {}, ""), p,
                              consent_state="ACCEPTED", ctx=ctx)
    assert r.status == "INSUFFICIENT_DATA" and not r.executable


def test_electrical_gate_depth(run, o30, cfg):
    # an uncontrolled EV delay into a more loaded period at a rated element is infeasible
    infeasible_delays = [tr for k, tr in o30["ledger"]["trace"].items()
                         if k.endswith(":ev") and tr[1]["option"].startswith("EV_DELAY") and tr[1]["status"] == "INFEASIBLE"]
    assert infeasible_delays          # not vacuous (deterministic fixture: tests/test_stage11c_final_fixes.py)
    for tr in infeasible_delays:
        assert any("more loaded period" in f for f in tr[1]["failed"])
    # supply unavailable in the active window -> infeasible
    ctx = copy.deepcopy(run.ctx)
    ctx.supply = {"DT-C1": np.r_[np.zeros(48, bool), np.ones(48, bool)]}
    com = _asset(run, "COM-1")
    st = next(s for s in com.stores if s.name.startswith("HVAC"))
    o = next(x for x in OP.sector_options(run.by_id["COM-1"], com, cfg) if x.asset == st.name and not x.is_default)
    r = FE.assess_store(o, run.by_id["COM-1"], com, st, cfg, consent_state="ACCEPTED", ctx=ctx)
    assert r.status == "INFEASIBLE" and any("unsupplied" in f for f in r.failed_conditions)
    # no flexibility credited where no element on the path is expected to be congested
    ind = _asset(run, "IND-1")
    aux = next(s for s in ind.stores if s.name.startswith("auxiliary"))
    o = next(x for x in OP.sector_options(run.by_id["IND-1"], ind, cfg) if x.asset == aux.name and not x.is_default)
    r = FE.assess_store(o, run.by_id["IND-1"], ind, aux, cfg, consent_state="ACCEPTED", ctx=run.ctx)
    ev = r.gates["electrical"]["evidence"]
    if not ev["network_relevant_nodes"]:
        assert any("no network benefit is credited" in n for n in r.notes)
    assert any("not modelled" in n for n in r.notes)


def test_safety_gate_rejects_unsupported_backup(run, cfg):
    b = _asset(run, "BESS-1")
    st = b.stores[0]
    o = OP.Option("x", "UTILITY-BESS-1", st.name, "UTILITY_DISPATCH", dict(requires_islanding=True), "")
    r = FE.assess_store(o, run.by_id["UTILITY-BESS-1"], b, st, cfg, ctx=run.ctx)
    assert r.status == "INFEASIBLE" and "unsupported operating mode" in r.binding_constraints


def test_data_and_economic_gates(run):
    p = copy.deepcopy(next(x for x in run.profiles if x.sector == "residential" and "pump" in x.flexible_assets))
    o = OP.Option("o", p.customer_id, "pump", "PUMP_PRESHIFT", {}, "")
    assert FE.assess_residential(o, p, consent_state="ACCEPTED", ctx=run.ctx).status == "FEASIBLE"
    p.data_provenance["provenance_class"] = "SYNTHETIC_ASSUMED"
    r = FE.assess_residential(o, p, consent_state="ACCEPTED", ctx=run.ctx)
    assert r.status == "FEASIBLE_WITH_CONDITIONS" and r.executable
    p.data_provenance["provenance_class"] = "MISSING"
    assert FE.assess_residential(o, p, consent_state="ACCEPTED", ctx=run.ctx).status == "INSUFFICIENT_DATA"
    p.data_provenance["provenance_class"] = "MODELLED_FROM_REAL_INPUTS"
    p.consent_preferences = dict(max_bill_increase_rs_day=0.10)
    for v, st in ((0.10, "FEASIBLE"), (0.11, "INFEASIBLE"), (None, "INSUFFICIENT_DATA")):
        oo = OP.Option("o", p.customer_id, "pump", "PUMP_PRESHIFT",
                       {} if v is None else dict(indicative_bill_change_rs_day=v), "")
        assert FE.assess_residential(oo, p, consent_state="ACCEPTED", ctx=run.ctx).status == st


# ------------------------------------------------------------------------------------------------ AC paths
def test_svc_ac_planner_and_physics_use_the_same_band(run, o30):
    """Real Engine 2 run (30 % participation): every accepted metered AC's deviation stays within its own band;
    both bands occur and the 0.5 K band is actually reached (the test is not vacuous)."""
    mx = {}
    for k, tr in o30["ledger"]["trace"].items():
        out = tr[-1]
        if k.endswith(":ac") and tr[2]["final_state"] in ("ACCEPTED", "OVERRIDDEN"):
            lim = out["band_limit_k"]
            assert out["max_band_k"] <= lim + 1e-9
            mx[lim] = max(mx.get(lim, 0.0), out["max_band_k"])
    assert set(mx) == {0.5, 1.0} and mx[0.5] > 0.49


def test_modelled_ac_tmax_path_planner_and_physics():
    """Modelled (non-svc) AC fixture: apply_ac_band sets tmax; the optimiser plans with tmax as a SOFT bound and
    the physics does not clamp the room. In mild weather planner + physics keep the room within tmax; with too
    little cooling capacity the soft bound is exceeded and the physics reports it (not enforced)."""
    from suryasetu.config import Config
    from suryasetu.twin import Device
    from suryasetu.optimiser import Forecast, plan
    occ = np.ones(BLOCKS, bool)

    def make(p_max):
        return Device("ac", 0, p_max, dict(ua=0.12, c=0.65, cop=3.0, tset=25.0, tmax=30.0, occ=occ,
                                           allow=np.ones(BLOCKS, bool)), None)

    def roll(dev, temp):
        fc = Forecast(base_kw=np.full(BLOCKS, 1.0), solar_kw=np.zeros(BLOCKS), temp=temp, price=np.full(BLOCKS, 6.0))
        res = plan(Config(), [dev], [25.0], 0, fc)
        s, over = 25.0, []
        for b in range(BLOCKS):
            s, p, um = physics(dev, s, float(res["p"][0][b]), b, temp[b])
            over.append(um)
        return max(over)
    dev = make(1.6)
    OP.apply_ac_band(dev, 0.5)
    assert dev.params["tmax"] == 25.5
    assert roll(dev, np.full(BLOCKS, 33.0)) <= 1e-6                 # within the band when capacity suffices
    weak = make(0.05)
    OP.apply_ac_band(weak, 0.5)
    assert roll(weak, np.full(BLOCKS, 40.0)) > 0.5                  # soft: exceeded and reported, not clamped


def test_modelled_ac_feasibility_is_conditional(run):
    p = next(x for x in run.profiles if x.sector == "residential" and "ac" in x.flexible_assets)
    from suryasetu.twin import Device
    dev = Device("ac", 0, 1.6, dict(ua=0.12, c=0.65, cop=3.0, tset=25.0, tmax=26.0, occ=np.ones(BLOCKS, bool),
                                    allow=np.ones(BLOCKS, bool)), None)
    o = OP.Option("o", p.customer_id, "ac", "AC_BAND_1.0K", dict(band_k=1.0), "")
    r = FE.assess_residential(o, p, dev=dev, consent_state="ACCEPTED", ctx=run.ctx)
    assert r.status == "FEASIBLE_WITH_CONDITIONS" and any("soft planner target" in c["text"] for c in r.conditions)


# ------------------------------------------------------------------------------------------------ unclassified store
def test_unclassified_store_excluded_but_accounted(run, cfg):
    wtr = copy.deepcopy(_asset(run, "WTR-1"))
    wtr.stores[0].name = "pumps (not on the allowlist)"
    cls, _ = CU.classify_store(cfg, "WTR-1", wtr.stores[0])
    assert cls == CU.UNCLASSIFIED
    opts = OP.sector_options(run.by_id["WTR-1"], wtr, cfg)
    assert {o.kind for o in opts} == {"CONTINUE_NORMAL"}
    o = OP.Option("x", "WTR-1", wtr.stores[0].name, "COORDINATED_SCHEDULE", {}, "")
    r = FE.assess_store(o, run.by_id["WTR-1"], wtr, wtr.stores[0], cfg, consent_state="ACCEPTED", ctx=run.ctx)
    assert r.status == "INFEASIBLE" and "allowlist" in r.binding_constraints and not r.executable
    A = [wtr if a.id == "WTR-1" else a for a in run.assets]
    ctrl = {(a.id, s.name) for a in A for s in a.stores if a.id in ("COM-1", "BESS-1") and s.name.startswith(("HVAC", "batt"))}
    plans, info = CO.plan(A, "coordinated", run.city.tariff, city=run.city, background={run.cr.rnode: run.res_fc},
                          controllable=ctrl)
    st = wtr.stores[0]
    assert np.array_equal(plans["WTR-1"][st.name], CO._ref(st))            # not optimised
    assert f"WTR-1:{st.name}" in info["own_control"]
    ex, net = CO.execute(wtr, plans["WTR-1"], own_control={st.name})
    u, nu = CO.unmanaged(wtr)
    assert np.array_equal(net, nu) and np.array_equal(ex[st.name]["p"], u[st.name]["p"])   # demand present, unchanged
    # its expected load is inside the planner's node constraint (independent recomputation of the violation)
    from suryasetu.city_opt import NET_RESERVE
    for n in run.city.limited_nodes():
        under = set(run.city.assets_under(n.id))
        k = np.zeros(BLOCKS)
        for a in A:
            if a.id in under:
                k += (sum(f.kw_fc for f in a.fixed) if a.fixed else 0) - (a.pv_kw_fc if a.pv_kw_fc is not None else 0)
                k += sum(plans[a.id][s.name] for s in a.stores)
        if n.id in run.city.path_to_root(run.cr.rnode):
            k += run.res_fc
        L = n.limit_kw * (1 - NET_RESERVE)
        v = float((np.clip(k - L, 0, None) + np.clip(-k - L, 0, None)).sum() * DT_H)
        assert abs(v - info["planned_node_violation_kwh"][n.id]) < 1e-6


# ------------------------------------------------------------------------------------------------ timeline
def test_decision_timeline_and_pending_lifecycle():
    PP, END = CS.PLANNING_POINT, CS.DAY_END
    assert CS.resolve_pending((-1, 80), END, PP)[0] == "ACTIONABLE"           # accepted before planning
    assert CS.resolve_pending((0, 28), END, PP)[0] == "EXPIRED"               # after planning, offer for D only
    st, why = CS.resolve_pending((0, 28), (2, 0), PP)                          # still valid tomorrow
    assert st == "PENDING" and "carried to D+1 00:00" in why
    assert CS.resolve_pending((0, 28), (2, 0), (1, 0))[0] == "ACTIONABLE"      # pending -> actionable
    assert CS.resolve_pending((0, 28), (1, 0), (1, 0))[0] == "EXPIRED"         # pending -> expired
    assert CS.withdrawal_effect((-1, 92))["mode"] == "excluded_from_plan"
    assert CS.withdrawal_effect((0, 64)) == dict(mode="household_override_until_day_end", from_block=64)
    led = CS.Ledger("T", DATE)
    rec = led.decide("H", "o", "ac", "ACCEPTED", "EXPLICIT_OFFER", (0, 28), "late", valid_until=(2, 0))
    assert rec.decision_status == "PENDING"
    led.close(rec, (2, 0), "EXPIRED", "offer validity ended")
    assert rec.decision_status == "EXPIRED" and "D+2 00:00" in rec.closure_reason
    with pytest.raises(CS.ConsentError):
        led.close(rec, (2, 0), "EXPIRED", "again")
    c = CS.Consent("H", "ac")
    c.to("ELIGIBLE", "D-5 00:00", at=(-5, 0)).to("OFFERED", "D-5 09:00", at=(-5, 36))
    with pytest.raises(CS.ConsentError):
        c.to("ACCEPTED", "D-6 00:00", at=(-6, 0))                              # time cannot go backwards
    c.to("ACCEPTED", "D 07:00", at=(0, 28))
    assert c.state_at((0, 0)) == "OFFERED" and c.state_at((0, 28)) == "ACCEPTED"


def test_preauthorisation_effective_before_warmup():
    pa = _pa(effective_from="2020-06-01")
    for k in range(4, -1, -1):
        day = str((pd.Timestamp(DATE) - pd.Timedelta(days=k)).date())
        assert _chk(pa, date=day)[0]
    late = _pa(effective_from="2020-06-18")
    assert not _chk(late, date="2020-06-17")[0] and _chk(late, date=DATE)[0]


def test_measured_day_offer_not_applied_to_warmup(run):
    """A standing setting effective only at the measured planning point enrols nothing on warm-up days."""
    from suryasetu import choice_sim as CH
    net = run.adapter.network()
    t = "DT-03"
    homes, _ = net.dt[t].day(pd.Timestamp(DATE))
    ac = next(d for d in flatten(homes) if d.kind == "ac")
    pol = CH.HouseholdPolicy(net, DATE, {(t, ac.home, "ac"): ("AC_BAND_0.5K", dict(band_k=0.5), 0)})
    for k in range(4, -1, -1):
        day = pd.Timestamp(DATE) - pd.Timedelta(days=k)
        hs, _ = net.dt[t].day(day)
        out = pol(t, day, hs)
        i = [j for j, d in enumerate(flatten(hs)) if d.home == ac.home and d.kind == "ac"][0]
        assert bool(out["enrolled"][i]) == (k == 0)


# ------------------------------------------------------------------------------------------------ cache identity
def test_policy_signature(run):
    from suryasetu import choice_sim as CH
    net = run.adapter.network()
    base = {("DT-01", 1, "ac"): ("AC_BAND_1.0K", dict(band_k=1.0)), ("DT-01", 2, "ev"): ("EV_DELAY_1", dict(delay_blocks=1))}
    sig = CH.HouseholdPolicy(net, DATE, base).signature()
    assert sig == CH.HouseholdPolicy(net, DATE, dict(base)).signature()          # identical -> same key
    variants = [
        {("DT-01", 1, "ac"): base[("DT-01", 1, "ac")]},                            # enrolment
        {**base, ("DT-01", 1, "ac"): ("AC_BAND_0.5K", dict(band_k=0.5))},           # comfort bound
        {**base, ("DT-01", 2, "ev"): ("EV_DELAY_2", dict(delay_blocks=2))},          # EV mask
    ]
    sigs = {CH.HouseholdPolicy(net, DATE, v).signature() for v in variants}
    assert sig not in sigs and len(sigs) == 3
    assert CH.HouseholdPolicy(net, DATE, base, overrides={"DT-01": [Override(1, "ac", 72, 80)]}).signature() != sig
    assert CH.HouseholdPolicy(net, DATE, base, measured_off={("DT-01", 1, "ac")}).signature() != sig
    assert CH.HouseholdPolicy(net, DATE, base, late_withdrawals={("DT-01", 1, "ac"): 40}).signature() != sig
    assert len(sig) == 64 and sig == CH.HouseholdPolicy(net, DATE, base).signature()   # sha256, stable


# ------------------------------------------------------------------------------------------------ EV withdrawal
def test_ev_withdrawal_day_energy_accounting():
    """RES-DT-02-020: yesterday's delayed session + today's morning tail = the session need. The previous code
    (tail rebuilt without yesterday's delay) loses exactly k blocks at rated power. Values come from the model."""
    from suryasetu import feeder as F
    net = F.Network(F.FeederConfig.load("s4b_head_tight"), R.load_real(verbose=False))
    dt, home, k = net.dt["DT-02"], 20, 1
    D, Dm1 = pd.Timestamp(DATE), pd.Timestamp(DATE) - pd.Timedelta(days=1)
    hm, _ = dt.day(Dm1)
    dm = next(d for d in flatten(hm) if d.kind == "ev" and d.home == home)
    OP.apply_ev_delay(dm, dt, Dm1, k)                                            # D-1: delay in force
    em, _, _ = OP.ev_sessions(dt, home, Dm1)
    eve = dm.baseline_kw.copy()
    eve[:em["arrive"]] = 0.0
    totals = {}
    for label, ky in (("fixed", k), ("broken", 0)):
        h, _ = dt.day(D)
        d = next(x for x in flatten(h) if x.kind == "ev" and x.home == home)
        OP.apply_ev_delay(d, dt, D, 0, k_yesterday=ky)                           # D: withdrawn
        assert d.baseline_kw.max() <= em["p"] + 1e-12
        e, _, _ = OP.ev_sessions(dt, home, D)
        tail = d.baseline_kw[: d.params["depart_block"] + 1].sum() * DT_H
        totals[label] = eve.sum() * DT_H + tail
        assert np.array_equal(d.params["avail"], e["avail"])                      # today's session: normal
    need = em["need"]
    assert abs(totals["fixed"] - need) < 1e-9                                    # residual shortfall 0
    assert abs((need - totals["broken"]) - em["p"] * k * DT_H) < 1e-9            # the old defect: p * k * 0.25 kWh
    assert abs(need - 5.341) < 5e-4 and abs(totals["broken"] - 5.041) < 5e-4


def test_decisions_and_timeline_valid_at_every_share(run):
    """Every participation level builds a time-consistent ledger (late joiners who decline a device included)."""
    for share in (0.0, 0.3, 0.6, 0.9):
        led = CS.Ledger(f"S{share}", DATE)
        _, rows, info = run.residential_decisions(led, share)
        assert info["participants"] == round(share * info["eligible_households"])
        for c in led.consents.values():
            ats = [h["at"] for h in c.history]
            assert ats == sorted(ats)
        assert not any(d.decision_status == "PENDING" for d in led.decisions)
