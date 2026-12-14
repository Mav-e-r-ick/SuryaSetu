"""Stage 12: renewable energy & market opportunity layer (suryasetu.experiments.remarket) - acceptance checks."""
import copy
import json

import numpy as np
import pytest

from suryasetu.experiments.fullsite import engine as EN
from suryasetu.experiments.remarket import adoption as RA
from suryasetu.experiments.remarket import flexbess as RF
from suryasetu.experiments.remarket import ledger as L
from suryasetu.experiments.remarket import sources as S

DT = 0.25


@pytest.fixture(scope="module")
def ctx():
    return EN.Context()


@pytest.fixture(scope="module")
def base(ctx):
    cfg = EN.PRESETS["base_mixed"]
    return dict(cfg=cfg, out=EN.run(ctx, cfg), raw=L.solve_raw(ctx, cfg))


@pytest.fixture(scope="module")
def flex_only(ctx):
    cfg = EN.strategy_configs(EN.PRESETS["base_mixed"])["A"]
    return L.solve_raw(ctx, cfg)


# ---------------------------------------------------------------- level A
def test_national_figures_labelled_and_reconciled():
    n = S.national_context()
    assert n["display_text"] == ("Approximately 23.6 MU/day of solar curtailment on average during July–August 2026, "
                                 "based on the reported two-month total.")
    assert n["daily_average_mu"]["solar"] == round(1462 / 62, 2)
    assert n["reconciliation"]["reconciles"] and n["period_totals_mu"]["combined"] == 1835
    assert n["used_in_city_simulation"] is False
    assert "NOT AVAILABLE" in n["interval_profile"]
    for lab in ("India-wide", "not specific to the synthetic network", "not an hourly curtailment series"):
        assert lab in n["labels"]


def test_national_curtailment_never_enters_local_results(base, ctx):
    blob = json.dumps(EN.public(L.absorption(base["raw"]))) + json.dumps(EN.public(L.procurement(base["raw"], ctx)))
    for token in ("CREA", "MU/day", "1,462 MU", "1462 MU", "Jul-Aug 2026", "July–August 2026"):
        assert token not in blob


def test_source_register_fields_and_readiness():
    reg = S.register()
    for r in reg:
        for f in S.FIELDS:
            assert f in r
    assert any(r["status"] == "NOT AVAILABLE" for r in reg)
    st = {x["item"]: x["status"] for x in S.readiness()}
    assert st["Interval curtailment profile (national, state, plant)"] == "NOT AVAILABLE"
    assert st["DISCOM's own bids, clearing, settlement, fees, deviation charges"] == "NOT AVAILABLE"


# ---------------------------------------------------------------- raw schedule
def test_raw_reproduces_engine_run(base):
    raw, out = base["raw"], base["out"]
    imp = L.site_import(raw, L.leaves_with(raw, lambda d: d["delta"]))
    assert np.max(np.abs(imp - np.asarray(out["series"]["site_import_optimised_kw"]))) < 1e-3
    assert L.identity_check(raw) < 1e-6


# ---------------------------------------------------------------- absorption
def test_absorption_reconciles_and_separates_levels(base):
    a = L.absorption(base["raw"])
    assert a["reconciliation"]["level_b_identity"] and a["reconciliation"]["level_c_identity"]
    iv = a["intervals"]
    assert abs(sum(x["absorbed_by_demand_kw"] for x in iv) * DT - a["level_b"]["absorbed_by_demand_kwh"]) < 1e-6
    assert abs(sum(x["re_surplus_base_kw"] for x in iv) * DT - a["level_b"]["surplus_base_kwh"]) < 1e-6
    assert a["level_c"]["generation_kwh"] == pytest.approx(base["out"]["pv_bess"]["pv"]["generation_kwh"], rel=1e-9)
    assert a["metrics"]["avoided_renewable_curtailment"]["status"].startswith("NOT COMPUTED")
    ra = a["metrics"]["renewable_aligned_demand"]
    assert ra["kwh"] + ra["added_outside_renewable_intervals_kwh"] == pytest.approx(ra["added_total_kwh"])
    assert a["level_b"]["absorbed_network_feasible_kwh"] + a["level_b"]["absorbed_in_overloaded_intervals_kwh"] == \
        pytest.approx(a["level_b"]["absorbed_by_demand_kwh"] + a["level_b"]["stored_in_bess_kwh"])


# ---------------------------------------------------------------- procurement
@pytest.mark.parametrize("pf", [{}, {"allow_sale": True}, {"planning_factor": 0.5}, {"rtm_price_stress_pct": 80}])
def test_positions_reconcile_and_no_double_counting(base, ctx, pf):
    p = L.procurement(base["raw"], ctx, pf)
    r = p["reconciliation"]
    assert r["baseline"]["passed"] and r["case"]["passed"] and r["items_reconcile"]
    assert p["value_items"]["5_avoided_curtailment_value_rs"]["value"] is None
    assert p["value_items"]["6_avoided_deviation_costs_rs"]["value"] is None
    assert p["value_items"]["7_contractual_compensation_rs"]["value"] is None
    assert p["benefit"]["trading_profit"].startswith("NOT COMPUTED")
    assert "not counted as avoided emissions" in p["green"]["caveat"]


def test_dam_gdam_split_the_residual_once(base, ctx):
    p = L.portfolio()
    sup = L.contracted(base["raw"], p)
    imp = L.site_import(base["raw"], L.leaves_with(base["raw"], lambda d: d["delta"]))
    plan = L.plan_day_ahead(imp, sup, p, ctx.prices)
    assert np.allclose(plan["dam"] + plan["gdam"], plan["dispatch"]["need"])
    assert plan["dam"].min() >= -1e-9 and plan["gdam"].min() >= -1e-9


def test_contracted_supply_identical_in_every_case(base, ctx):
    p = L.portfolio()
    a = L.contracted(base["raw"], p)
    b = L.contracted(base["raw"], p)
    assert np.array_equal(a["block_kw"], b["block_kw"]) and np.array_equal(a["re_kw"], b["re_kw"])
    pr = L.procurement(base["raw"], ctx)
    assert pr["contracted"]["saving"] is None                    # avoidable share 0 -> nothing claimed
    pr2 = L.procurement(base["raw"], ctx, {"contracted_avoidable_share": 0.5})
    assert pr2["contracted"]["saving"]["status"] == "NOT COMPUTED in Rs"


def test_rtm_price_stress_respects_ceiling(base, ctx):
    p = L.portfolio({"rtm_price_stress_pct": 300})
    sup = L.contracted(base["raw"], p)
    imp = L.site_import(base["raw"], base["raw"]["base"]["leaf"])
    pos = L.position(imp, imp, sup, p, ctx.prices)
    assert pos["price"]["rtm"].max() <= L.CEILING_RS_KWH + 1e-12


def test_portfolio_rejects_bad_parameters():
    with pytest.raises(ValueError):
        L.portfolio({"re_contract_energy_share": 3})
    with pytest.raises(ValueError):
        L.portfolio({"bogus": 1})


# ---------------------------------------------------------------- non-delivery
def test_zero_response_reproduces_baseline(flex_only, ctx):
    nd = L.non_delivery(flex_only, ctx)
    r0 = next(r for r in nd["scenarios"] if r["code"] == "R0")
    assert r0["evening_import_kwh"]["actual"] == pytest.approx(r0["evening_import_kwh"]["baseline"], abs=1e-6)
    assert r0["procurement"]["benefit_vs_baseline_rs"] == pytest.approx(0.0, abs=1e-6)
    assert r0["network"]["change_vs_baseline_kwh"] == pytest.approx(0.0, abs=1e-6)


def test_non_delivery_scenarios(base, ctx):
    nd = L.non_delivery(base["raw"], ctx)
    S_ = {r["code"]: r for r in nd["scenarios"]}
    assert set(S_) == {"R100", "R75", "R50", "R25", "R0", "DECLINE", "ACCEPT_FAIL", "LATER", "TWICE", "UNAVAILABLE",
                       "METER_FAIL"}
    for r in S_.values():
        assert r["procurement"]["reconciled"]
    full = S_["R100"]["evening_reduction_kwh"]
    assert full["delivered"] == pytest.approx(full["recommended"]) and S_["R100"]["non_delivery_kwh"] == pytest.approx(0)
    af = S_["ACCEPT_FAIL"]
    assert af["non_delivery_kwh"] > 0 and af["procurement"]["rtm_buy_kwh"] > 0
    assert af["evening_reduction_kwh"]["verified"] == 0
    mf = S_["METER_FAIL"]["evening_reduction_kwh"]
    assert mf["verified"] < mf["delivered"]
    assert S_["R50"]["evening_reduction_kwh"]["delivered"] == pytest.approx(0.5 * full["delivered"])


# ---------------------------------------------------------------- incentives
def test_rewards_follow_verified_delivery_and_budget_rule(base, ctx):
    nd = L.non_delivery(base["raw"], ctx)
    bess_only = next(r for r in nd["scenarios"] if r["code"] == "R0")["procurement"]["benefit_vs_baseline_rs"]
    prog = base["out"]["economics"]["residential_programme_rs_day_eq"]
    for r in nd["scenarios"]:
        b = RA.budget(r, prog, 0.0, {"delivery_reward_rs_per_verified_kwh": 50.0}, bess_only_rs=bess_only)
        assert b["payments"]["paid_rs"] <= b["budget_cap_rs"] + 1e-9
        assert b["budget_cap_rs"] <= max(0.0, b["net_system_value_rs"]) + 1e-9
        assert b["costs"]["programme_operating_rs"] == prog                    # incentive cost included
        if r["evening_reduction_kwh"]["verified"] <= 0:
            assert b["payments"]["paid_rs"] == 0
    assert "not CCC, REC, Green Credits or offsets" in RA.budget(nd["scenarios"][0], 0, 0)["points"]
    with pytest.raises(ValueError):
        RA.incentive_params({"max_customer_share_of_net_value": 2})


def test_adoption_content_has_no_personal_data():
    c = RA.content()
    blob = json.dumps(c).lower()
    assert "carbon credit" not in blob.replace("'earn carbon credits'", "")
    f = RA.FUNNEL
    assert f[0] == "Eligible" and f[-1] == "Repeat participation" and len(f) == 11
    assert c["ab_status"].startswith("NOT AVAILABLE")


# ---------------------------------------------------------------- flexibility vs BESS
def test_flex_vs_bess_equivalent_basis(ctx):
    cfg = EN.PRESETS["base_mixed"]
    cfgs = EN.strategy_configs(cfg)
    runs = {k: EN.run(ctx, c) for k, c in cfgs.items()}
    d = RF.compare(ctx, cfg, runs)
    S_ = d["strategies"]
    for k in ("REF", "A", "B", "C"):
        c = cfgs[k]
        assert (c["price"], c["objective"], c["segments"]["pv"]) == (cfg["price"], cfg["objective"], cfg["segments"]["pv"])
        assert S_[k]["market"]["reconciled"]
    assert S_["REF"]["market"]["benefit_vs_unmanaged_rs"] == pytest.approx(0.0, abs=1e-6)
    assert S_["B"]["bess"]["dispatched"] and S_["B"]["bess"]["losses_kwh"] > 0
    assert not S_["A"]["bess"]["dispatched"]
    assert d["remaining_storage_requirement"].startswith("NOT COMPUTED")
    assert d["bess_costs"]["npv_irr_payback"].startswith("NOT COMPUTED")
    lc = d["least_cost_feasible"]
    if lc["code"]:
        assert S_[lc["code"]]["network"]["feasible"]


# ---------------------------------------------------------------- API
def test_api_endpoints():
    from fastapi.testclient import TestClient
    from suryasetu.experiments.fullsite import server as SV
    c = TestClient(SV.app)
    assert c.get("/api/re/national").status_code == 200
    a = c.get("/api/re/absorption").json()
    p = c.get("/api/re/procurement").json()
    assert p["role"].startswith("SuryaSetu is a market-position planning")
    assert p["run_id"] == a["run_id"]
    assert c.get("/api/re/risk").status_code == 200
    d = c.get("/api/re/adoption?scen=ACCEPT_FAIL").json()
    assert d["budget"]["payments"]["paid_rs"] == 0
    assert c.get("/api/re/adoption?scen=NOPE").status_code == 422
    assert c.get("/api/re/procurement?green_target_share=7").status_code == 422


def test_flexbess_keeps_network_setting_and_budget_flags_network_harm(base, ctx):
    cfg = dict(EN.PRESETS["base_mixed"], network=dict(limit_scale_pct=120, scope="all"))
    for c in RF.configs(cfg).values():
        assert c["network"]["limit_scale_pct"] == 120
    nd = L.non_delivery(base["raw"], ctx)
    later = next(r for r in nd["scenarios"] if r["code"] == "LATER")
    b = RA.budget(later, 0.0, 0.0, network_change_kwh=later["network"]["change_vs_baseline_kwh"])
    assert (b["network_flag"] is not None) == (later["network"]["change_vs_baseline_kwh"] > 0.05)
    p = L.procurement(base["raw"], ctx, {"contracted_avoidable_share": 0.5})
    assert p["benefit"]["conditional"] is True and "NOT COMPUTED" in p["benefit"]["caveat"]
