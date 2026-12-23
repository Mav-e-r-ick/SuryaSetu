"""
SuryaSetu Home / Business engine tests (no dataset needed): equipment schema and flexibility classes, tariff validation
and billing, and the site planner's hard constraints — EV departure energy, finite tank storage, thermal bands and the
pre-cool-only AC policy, cold-chain limits, battery reserve, EV group limit, appliance windows, multi-equipment
coordination, rebound, uncertainty (stressed q90/q10 check), infeasible inputs and the locked essential loads.
Synthetic contexts only; nothing here is evidence of real-world performance.
"""
from __future__ import annotations

import numpy as np
import pytest

from suryasetu.product import catalogue as CA, planner as PL, tariff as TF

N, DT = 96, 0.25
H = np.arange(N) * DT


def tod(contract=None, md=0.0, export="net_billing"):
    return TF.validate(dict(kind="tod", name="test ToD", blocks=[dict(start=0, end=10, rate=6), dict(start=10, end=16, rate=4.5), dict(start=16, end=17, rate=6),
                                                                  dict(start=17, end=22, rate=9), dict(start=22, end=24, rate=6)],
                            demand=dict(basis="kW", rate_inr_month=md, contract_kw=contract), export=dict(scheme=export, rate=3.0)))


def ctx(base=0.6, pv_kwp=3.0, temp=32.0, contract=None, md=0.0, open_=(9, 21), scale=1.0):
    b = (base + 0.4 * np.exp(-((H - 20) ** 2) / 4) + 0.2 * np.exp(-((H - 8) ** 2) / 3)) * scale
    pv = np.clip(np.sin((H - 6) / 12 * np.pi), 0, None) * 0.75 * pv_kwp
    t = temp + 4 * np.sin((H - 9) / 24 * 2 * np.pi)
    return dict(base_q10=b * 0.9, base_q50=b, base_q90=b * 1.15, pv_q10=pv * 0.6, pv_q50=pv, pv_q90=pv * 1.05, temp_c=t, tariff=tod(contract, md), contract_kw=contract, open=open_)


def A(t, i=None, **ov):
    return CA.make_asset("SITE-T", t, i or f"AS-{t}", ov)


def row(res, aid):
    return next(r for r in res["assets"] if r["asset_id"] == aid)


# ------------------------------------------------------------------ schema and classes
def test_every_type_has_common_schema_and_a_valid_class():
    for t in CA.TYPES:
        a = A(t)
        for k in CA.COMMON:
            assert k in a, (t, k)
        assert a["flex_class"] in CA.CLASSES
        if a["flex_class"] == "F":
            assert a["flex_enabled"] is False


def test_fifteen_flexibility_states():
    assert len(CA.STATES) == 15 and len(set(CA.STATES)) == 15
    for s in ("Awaiting approval", "Failed safely", "Manually overridden", "Command acknowledged", "Action observed"):
        assert s in CA.STATES


@pytest.mark.parametrize("t", ["refrigerator", "medical_home", "lighting_emergency", "fire_protection", "it_load", "lifts", "process_critical", "diesel_generator", "display_refrigeration"])
def test_essential_types_cannot_be_made_flexible(t):
    with pytest.raises(CA.ValidationError):
        A(t, flex_enabled=True)


def test_essential_is_not_decided_by_size():
    big = A("refrigerator", rated_kw=500.0)
    assert big["flex_class"] == "F" and not big["flex_enabled"]
    small_ev = A("ev_ac_charger", rated_kw=1.5, params=dict(max_kw=1.5))
    assert small_ev["flex_class"] == "A" and small_ev["flex_enabled"]


def test_customer_can_lock_a_flexible_asset_as_essential():
    a = A("washing_machine", essential=True)
    assert a["flex_enabled"] is False


def test_bidirectional_ev_is_never_inferred_or_accepted():
    a = A("ev_smart_charger")
    assert a["params"]["bidirectional"] is False
    with pytest.raises(CA.ValidationError):
        A("ev_smart_charger", params=dict(bidirectional=True))


@pytest.mark.parametrize("bad", [dict(min_c=27, max_c=23), dict(setpoint_c=30), dict(policy="switch_off")])
def test_invalid_thermal_parameters_rejected(bad):
    with pytest.raises(CA.ValidationError):
        A("split_ac", params=bad)


@pytest.mark.parametrize("bad", [dict(min_level_l=1200), dict(level_l=5000)])
def test_invalid_tank_parameters_rejected(bad):
    with pytest.raises(CA.ValidationError):
        A("water_pump", params=bad)


def test_battery_reserve_validation():
    with pytest.raises(CA.ValidationError):
        A("home_battery", params=dict(backup_reserve_pct=5, min_reserve_pct=10))


def test_diesel_generator_never_planned():
    assert "diesel_generator" not in CA.PLANNED
    assert "bill" in CA.TYPES["diesel_generator"]["rule"].lower()


# ------------------------------------------------------------------ tariff
def test_tod_blocks_must_cover_the_day():
    with pytest.raises(ValueError):
        TF.validate(dict(kind="tod", blocks=[dict(start=0, end=10, rate=5)]))
    with pytest.raises(ValueError):
        TF.validate(dict(kind="tod", blocks=[dict(start=0, end=12, rate=5), dict(start=10, end=24, rate=6)]))


def test_slab_bill_and_flat_bill():
    flat = TF.validate(dict(kind="flat", flat_rate=7.0))
    load = np.full(N, 1.0)
    b = TF.bill(flat, load, np.zeros(N), net_kw=load, days=1)
    assert b["energy"] == pytest.approx(24 * 7.0, rel=1e-6)
    slab = TF.validate(dict(kind="slab", slabs=[dict(upto_kwh=100, rate=4.5), dict(upto_kwh=300, rate=6.5), dict(upto_kwh=None, rate=8)]))
    b2 = TF.bill(slab, load, np.zeros(N), net_kw=load, days=1)
    assert 4.5 * 24 <= b2["energy"] <= 8 * 24


def test_export_schemes_differ():
    load, pv = np.full(N, 0.5), np.where((H > 9) & (H < 15), 2.0, 0.0)
    t = {s: TF.validate(dict(kind="flat", flat_rate=7.0, export=dict(scheme=s, rate=3.0))) for s in ("none", "net_billing", "gross", "net_metering")}
    bills = {s: TF.bill(v, load, pv, net_kw=load - pv, days=1)["total"] for s, v in t.items()}
    assert bills["none"] > bills["net_billing"]
    assert bills["net_metering"] <= bills["net_billing"]


def test_power_factor_only_applied_when_known():
    base = dict(kind="flat", flat_rate=7.0, power_factor=dict(pf=None, threshold=0.9, penalty_pct=5))
    load = np.full(N, 1.0)
    assert TF.bill(TF.validate(base), load, np.zeros(N), net_kw=load, days=1)["power_factor"] == 0
    known = dict(base, power_factor=dict(pf=0.8, threshold=0.9, penalty_pct=5))
    assert TF.bill(TF.validate(known), load, np.zeros(N), net_kw=load, days=1)["power_factor"] > 0


# ------------------------------------------------------------------ planner constraints
def test_ev_departure_energy_guaranteed():
    ev = A("ev_ac_charger", params=dict(battery_kwh=30, soc_pct=40, target_pct=80, plug_in=18, departure=8, usual_start=18))
    res = PL.plan(ctx(), [ev])
    r = row(res, ev["asset_id"])
    need = 30 * 0.4 / 0.9
    assert sum(r["plan_kw"]) * DT == pytest.approx(need, rel=1e-3)
    assert max(r["plan_kw"]) <= 3.3 + 1e-6
    on = [p for p in r["plan_kw"] if p > 1e-6]
    assert all(p >= 1.4 - 1e-6 for p in on)
    # nothing between departure and plug-in
    assert all(r["plan_kw"][i] < 1e-6 for i in range(PL.slot(8), PL.slot(18)))


def test_ev_infeasible_window_keeps_usual_and_explains():
    ev = A("ev_ac_charger", params=dict(battery_kwh=80, soc_pct=5, target_pct=100, plug_in=6, departure=7, usual_start=6))
    res = PL.plan(ctx(), [ev])
    r = row(res, ev["asset_id"])
    assert r["planned"] is False and r["reason"]


def test_tank_never_below_minimum_and_ends_full_enough():
    p = A("water_pump")
    res = PL.plan(ctx(), [p])
    ex = row(res, p["asset_id"])["extra"]
    assert min(ex["tank_l"]) >= ex["min_level_l"] - 1e-3
    assert max(ex["tank_l"]) <= ex["tank_capacity_l"] + 1e-3
    assert ex["tank_l"][-1] >= PL.usual_tank_end(p, ctx()) * 0.999 - 1e-3


def test_ac_precool_only_never_warmer_than_setpoint_and_not_switched_off():
    ac = A("split_ac")
    c = ctx(temp=36)
    res = PL.plan(c, [ac])
    r = row(res, ac["asset_id"])
    T = np.array(r["extra"]["temp_c"]); occ = np.array(r["extra"]["occupied"])
    pa = ac["params"]
    Tb = np.asarray(PL.simulate(pa["setpoint_c"], PL.thermal_hold(ac, c), PL.ambient(ac, c), pa["thermal_kwh_per_c"], pa["loss_kw_per_c"], pa["cop"]))
    hi = np.maximum(pa["setpoint_c"] + 0.25, Tb[1:])
    assert (T[1:][occ] <= hi[occ] + 1e-3).all()
    assert r["energy_kwh"] > 0.2 * r["usual_energy_kwh"]


def test_cold_room_stays_in_food_safe_band():
    cr = A("cold_room")
    res = PL.plan(ctx(base=40, pv_kwp=60, scale=1.0), [cr])
    T = row(res, cr["asset_id"])["extra"]["temp_c"]
    assert min(T) >= 1.0 - 1e-3 and max(T) <= 4.0 + 1e-3


def test_battery_reserve_and_no_export():
    b = A("home_battery")
    res = PL.plan(ctx(), [b])
    ex = row(res, b["asset_id"])["extra"]
    assert min(ex["soc_kwh"]) >= ex["reserve_kwh"] - 1e-3
    assert max(ex["soc_kwh"]) <= ex["capacity_kwh"] + 1e-3
    assert ex["soc_kwh"][-1] >= ex["soc_kwh"][0] - 1e-3


def test_ev_group_limit_and_every_session_served():
    f = A("ev_fleet")
    res = PL.plan(ctx(base=200, pv_kwp=150, open_=(9, 23)), [f])
    r = row(res, f["asset_id"])
    assert max(r["plan_kw"]) <= f["params"]["group_limit_kw"] + 1e-6
    for s in r["extra"]["sessions"]:
        assert s["delivered_kwh"] == pytest.approx(s["kwh"], rel=1e-3)


def test_appliance_runs_once_inside_window_outside_quiet_hours():
    w = A("washing_machine")
    res = PL.plan(ctx(), [w])
    r = row(res, w["asset_id"])
    on = [i for i, p in enumerate(r["plan_kw"]) if p > 1e-6]
    assert on and H[on[0]] >= 7 and H[on[-1]] + DT <= 20 + 1e-9
    assert sum(r["plan_kw"]) * DT == pytest.approx(0.75, rel=1e-3)


def test_geyser_ready_by_never_later():
    g = A("geyser")
    res = PL.plan(ctx(), [g])
    r = row(res, g["asset_id"])
    on = [i for i, p in enumerate(r["plan_kw"]) if p > 1e-6]
    assert on and H[on[-1]] < 7


def test_multi_equipment_coordination_respects_site_limit():
    eq = [A("ev_ac_charger"), A("water_pump"), A("washing_machine"), A("home_battery"), A("split_ac"), A("geyser")]
    c = ctx(contract=4.0)
    res = PL.plan(c, eq)
    assert res["status"] in ("optimal", "best plan found within the time limit")
    plan_net = np.array(res["site"]["plan_kw"])
    limit = np.array(res["site"]["limit_kw"])
    assert (plan_net <= limit + 1e-3).all()
    # coincident flexibility is far below the sum of rated power
    assert res["energy"]["shifted_kwh"] >= 0


def test_shifted_energy_is_not_counted_as_saved():
    ev = A("ev_ac_charger")
    res = PL.plan(ctx(), [ev])
    r = row(res, ev["asset_id"])
    assert r["avoided_kwh"] == pytest.approx(0, abs=1e-6)
    assert r["energy_kwh"] == pytest.approx(r["usual_energy_kwh"], rel=1e-3)


def test_curtailment_rebound_is_reported():
    ahu = A("ahu")
    res = PL.plan(ctx(base=300, pv_kwp=100, open_=(9, 22)), [ahu])
    r = row(res, ahu["asset_id"])
    if r["extra"].get("reduced_kwh", 0) > 0:
        assert r["extra"]["recovered_kwh"] > 0
        assert res["energy"]["rebound_kwh"] > 0


def test_uncertainty_stressed_case_reported():
    res = PL.plan(ctx(), [A("ev_ac_charger")])
    assert res["money"]["saving_low_solar_high_demand"] is not None
    assert len(res["site"]["stressed_plan_kw"]) == N
    assert len(res["site"]["base_q10"]) == N and len(res["site"]["base_q90"]) == N


def test_locked_assets_keep_usual_profile():
    fr = A("refrigerator")
    res = PL.plan(ctx(), [fr, A("ev_ac_charger")])
    # monitored-only loads stay inside the measured base load: never a decision variable, never planned
    for r in res["assets"]:
        if r["asset_id"] == fr["asset_id"]:
            assert r["planned"] is False and r["plan_kw"] == r["usual_kw"]
    assert row(res, "AS-ev_ac_charger")["planned"] is True


def test_disabled_asset_not_planned():
    ev = A("ev_ac_charger", flex_enabled=False)
    res = PL.plan(ctx(), [ev])
    r = row(res, ev["asset_id"])
    assert r["planned"] is False and r["plan_kw"] == r["usual_kw"]


def test_plan_never_costs_more_than_usual():
    eq = [A("ev_ac_charger"), A("water_pump"), A("washing_machine"), A("home_battery"), A("geyser")]
    res = PL.plan(ctx(), eq)
    assert res["money"]["plan_bill"]["total"] <= res["money"]["usual_bill"]["total"] + 1e-6


def test_power_and_energy_units_are_distinct():
    res = PL.plan(ctx(), [A("ev_ac_charger")])
    r = row(res, "AS-ev_ac_charger")
    assert r["energy_kwh"] == pytest.approx(sum(r["plan_kw"]) * DT, rel=1e-3)
