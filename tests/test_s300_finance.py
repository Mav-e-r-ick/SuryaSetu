"""
Financial engine tests (Surya Nagar 300): zero-incentive default, scenarios A–D, contracted settlement, custom tariff,
stakeholder separation, transfer cancellation, procurement counted once, unsupported benefits at zero, negative cash flows
without IRR/payback, NPV and annualisation, break-even and sensitivity re-evaluation, package-method reproduction,
API/UI consistency and role scoping. Needs SURYASETU_DATA_ROOT; skipped with the reason otherwise.
"""
from __future__ import annotations

import numpy as np
import pytest

from suryasetu.s300 import provider as PR

try:
    _P = PR.get()
    _SKIP = None
except PR.DataUnavailable as e:  # pragma: no cover
    _P, _SKIP = None, str(e)

pytestmark = pytest.mark.skipif(_P is None, reason=f"Surya300 package not available: {_SKIP}")

if _P is not None:
    from fastapi.testclient import TestClient
    from suryasetu.s300 import finance as FI, service as SV
    from suryasetu.v3.server import app

    C = TestClient(app)
    RUN = SV.compute({})


def ev(**d):
    return FI.evaluate(RUN, d)


def item(res, party, key):
    return next(i["value"] for i in FI.account(res, party)["items"] if i["key"] == key)


def test_zero_incentive_is_the_default():
    assert FI.defaults()["incentive_inr_kwh"] == 0
    r = ev()
    assert r["scenario"] == "A" and item(r, "DISCOM", "incentive") == 0 and item(r, "Consumers", "incentive") == 0
    assert C.get("/api/s300/finance/assumptions").json()["assumptions"][0] == dict(
        key="incentive_inr_kwh", value=0.0, unit="₹/kWh moved", label=FI.REG["incentive_inr_kwh"][2], source=FI.REG["incentive_inr_kwh"][3], cls="ASSUMED", group="Programme")


def test_package_method_reproduced_exactly_for_every_case_and_party():
    for case in ("low", "base", "high"):
        r = ev(scenario="P", case=case)
        e = RUN.econ[RUN.econ.scenario == case]
        assert abs(FI.account(r, "Consumers")["net_28d"] - e[e.party.str.startswith("SITE")].net.sum()) < 0.01
        for p in ("Aggregator", "DISCOM", "SLDC"):
            assert abs(FI.account(r, p)["net_28d"] - float(e[e.party == p].net.iloc[0])) < 0.01, (case, p)


def test_base_ledger_items_verified_from_engine():
    r = ev(scenario="P")
    e = RUN.econ[(RUN.econ.scenario == "base") & (RUN.econ.party == "DISCOM")].iloc[0]
    assert round(item(r, "DISCOM", "avoided_energy")) == round(float(e.avoided_value)) == 211151
    assert round(item(r, "DISCOM", "lost_energy_revenue")) == -174274
    assert round(item(r, "DISCOM", "lost_demand_revenue")) == -54373
    assert round(item(r, "DISCOM", "incentive")) == -22056
    assert round(item(r, "DISCOM", "opex")) == -6160
    assert round(FI.account(r, "DISCOM")["net_28d"]) == -45711


def test_scenario_A_arithmetic():
    d = FI.account(ev(scenario="A"), "DISCOM")
    parts = {i["key"]: i["value"] for i in d["items"]}
    assert abs(d["net_28d"] - (parts["avoided_energy"] + parts["lost_energy_revenue"] + parts["lost_demand_revenue"] + parts["opex"])) < 0.05   # items shown to 2 dp
    assert round(d["net_28d"]) == -23656                                      # 2,11,151 − 1,74,274 − 54,373 − 6,160


def test_scenario_B_arithmetic_and_residual_energy_effect():
    a, b = ev(scenario="A"), ev(scenario="B")
    d = FI.account(b, "DISCOM")
    # demand-charge impact and operating cost retained, avoided procurement unchanged
    assert item(b, "DISCOM", "lost_demand_revenue") == item(a, "DISCOM", "lost_demand_revenue")
    assert item(b, "DISCOM", "avoided_energy") == item(a, "DISCOM", "avoided_energy")
    brief = item(a, "DISCOM", "avoided_energy") + item(a, "DISCOM", "lost_demand_revenue") + item(a, "DISCOM", "opex")
    assert round(brief) == 150618                                               # the brief's zero-energy-effect arithmetic
    # under a revenue-neutral flat tariff the residual energy-revenue effect is the flat price × net import change
    resid = item(b, "DISCOM", "lost_energy_revenue")
    assert -10000 < resid < 0 and abs(d["net_28d"] - (brief + resid)) < 0.01
    assert d["net_28d"] > 0


def test_flat_tariff_is_revenue_neutral_at_baseline():
    b = ev(scenario="B")
    for c in b["consumers_by_category"]:
        assert c["bill_before_28d"] > 0
    # with no shift the flat tariff bill equals the ToD bill per site
    z = FI.evaluate(RUN, dict(scenario="B", delivery_scale=0))
    assert abs(item(z, "Consumers", "energy_bill")) < 1e-6


def test_custom_tariff_bills_and_revenue_computed_independently():
    r = ev(scenario="D")
    cons, disc = FI.account(r, "Consumers"), FI.account(r, "DISCOM")
    assert abs(item(r, "Consumers", "energy_bill") + item(r, "DISCOM", "lost_energy_revenue")) < 1e-6
    hour = (np.arange(RUN.model.T) % 96) // 4
    pp = FI._blocks(FI.CUSTOM_DEFAULT["purchase"], "p")[hour][:, None]
    assert abs(item(r, "DISCOM", "avoided_energy") - float(((RUN.site["p0"] - RUN.site["p1"]) * pp).sum() / 4)) < 0.006   # rounded to 2 dp
    # fixed charge is in both bills and cancels in the saving
    cat = r["consumers_by_category"][0]
    assert cat["bill_before_28d"] - cat["bill_after_28d"] == pytest.approx(cat["energy_saving_28d"] + cat["demand_saving_28d"], abs=2)
    # a flat custom tariff gives no energy-timing saving
    flat = {c: [dict(start=0, end=24, inr_kwh=7.0)] for c in FI.CATS}
    f = FI.evaluate(RUN, dict(scenario="D", custom=dict(blocks=flat)))
    assert abs(item(f, "Consumers", "energy_bill")) < abs(item(r, "Consumers", "energy_bill"))
    with pytest.raises(ValueError):
        FI.Spec.parse(dict(scenario="D", custom=dict(purchase=[dict(start=0, end=12, inr_kwh=3)])))   # gap 12–24


def test_contracted_flexibility_settlement():
    r = ev(scenario="C")
    c = r["contract"]
    assert c["shortfall_kwh"] == 0 and c["payment"] == pytest.approx(c["paid_kwh"] * 2.5, abs=0.13)   # paid_kwh shown to 0.1 kWh
    assert item(r, "DISCOM", "contract") == -c["payment"] and item(r, "Aggregator", "contract") == c["payment"]
    big = FI.evaluate(RUN, dict(scenario="C", contract=dict(contracted_kw=400, availability_inr_kw_month=100, penalty_inr_kwh=2.5)))
    b = big["contract"]
    assert b["shortfall_kwh"] > 0
    assert b["payment"] == pytest.approx(b["availability_payment"] + b["delivered_payment"] - b["penalty"], abs=0.01)
    assert b["availability_payment"] == pytest.approx(400 * 100 * 28 / 30, abs=0.01)
    sh = FI.evaluate(RUN, dict(scenario="C", contract=dict(customer_share=0.4)))
    assert item(sh, "Consumers", "compensation") == pytest.approx(0.4 * sh["contract"]["payment"], abs=0.01)
    with pytest.raises(ValueError):
        FI.Spec.parse(dict(scenario="C", contract=dict(customer_share=2)))


def test_lost_retail_revenue_equals_consumer_energy_saving():
    for sc in "ABCD":
        r = ev(scenario=sc)
        assert item(r, "DISCOM", "lost_energy_revenue") == pytest.approx(-item(r, "Consumers", "energy_bill"), abs=1e-6)


def test_demand_charge_treatment():
    r, n = ev(scenario="A"), ev(scenario="A", demand_charge="none")
    assert item(r, "DISCOM", "lost_demand_revenue") == pytest.approx(-item(r, "Consumers", "demand_bill"))
    assert item(n, "Consumers", "demand_bill") == 0 and item(n, "DISCOM", "lost_demand_revenue") == 0
    homes = next(c for c in r["consumers_by_category"] if c["category"] == "Homes")
    assert homes["demand_saving_28d"] == 0


def test_separate_stakeholder_ledgers():
    r = ev()
    assert [a["party"] for a in r["accounts"]] == ["Consumers", "Aggregator", "DISCOM", "SLDC"]
    for a in r["accounts"]:
        assert a["net_28d"] == pytest.approx(sum(i["value"] for i in a["items"]), abs=0.05)
        assert a["net_28d"] == pytest.approx(a["transfers_28d"] + a["real_28d"], abs=0.05)


@pytest.mark.parametrize("sc", list("ABCDP"))
def test_transfers_cancel_and_system_is_real_only(sc):
    r = ev(scenario=sc, contract=dict(customer_share=0.3), assumptions=dict(discom_licence_inr_year=200000))
    assert r["checks"]["transfers_cancel"] and abs(r["system"]["transfers_28d"]) < 1e-6
    assert r["system"]["real_net_28d"] == pytest.approx(sum(a["real_28d"] for a in r["accounts"]), abs=0.05)
    assert r["system"]["real_net_28d"] == pytest.approx(r["system"]["sum_of_parties_28d"], abs=0.05)


def test_system_identical_across_transfer_only_scenarios():
    a, b, c = ev(scenario="A"), ev(scenario="B"), ev(scenario="C")
    assert a["system"]["real_net_28d"] == b["system"]["real_net_28d"] == c["system"]["real_net_28d"]


def test_procurement_saving_counted_once():
    r = ev()
    keys = [i["key"] for a in r["accounts"] for i in a["items"] if i["value"] != 0 and i["kind"] == "real" and i["value"] > 0]
    assert keys == ["avoided_energy"]
    assert r["checks"]["procurement_counted_once"]
    real_benefit = sum(i["value"] for a in r["accounts"] for i in a["items"] if i["kind"] == "real" and i["value"] > 0)
    assert real_benefit == pytest.approx(item(r, "DISCOM", "avoided_energy"))


def test_unsupported_benefits_remain_zero():
    r = ev()
    unsupported = [i for a in r["accounts"] for i in a["items"] if i["cls"] == "NOT SUPPORTED"]
    assert len(unsupported) >= 5 and all(i["value"] == 0 for i in unsupported)
    assert item(r, "SLDC", "balancing") == 0
    assert all(u["value"] == 0 for u in r["unsupported"])


def test_negative_cash_flows_have_no_irr_or_payback():
    d = FI.account(ev(scenario="A"), "DISCOM")
    assert d["annual_conditional"] < 0 and d["irr"] is None and d["payback_years"] is None and d["irr_note"]
    s = FI.account(ev(scenario="A"), "SLDC")
    assert s["irr"] is None and s["payback_years"] is None
    assert FI.irr(100, 10, 5) is None                                  # never recovers the outlay
    assert FI.irr(0, 10, 5) is None and FI.payback(0, 10) is None


def test_npv_irr_annualisation_and_capital_recovery():
    r = ev(scenario="B")
    d = FI.account(r, "DISCOM")
    rate, n = r["assumptions"]["discount"], r["assumptions"]["years"]
    assert d["annual_conditional"] == round(d["net_28d"] * 365 / 28)
    assert d["npv"] == pytest.approx(-d["capital"] + sum(d["net_28d"] * 365 / 28 / (1 + rate) ** t for t in range(1, n + 1)), abs=1)
    i = d["irr"]
    assert abs(-d["capital"] + sum(d["net_28d"] * 365 / 28 / (1 + i) ** t for t in range(1, n + 1))) < 5
    assert d["capital_recovery_year"] == pytest.approx(d["capital"] * rate / (1 - (1 + rate) ** -n), abs=1)
    assert "CONDITIONAL" in r["annualisation"]


def test_breakeven_values_are_engine_re_evaluations():
    be = FI.breakeven(RUN, dict(scenario="A"))
    assert be["max_affordable_licence_inr_year"] == 0
    z = FI.evaluate(RUN, FI._with({}, scenario="A", procurement_peak_inr_kwh=be["min_peak_cost_inr_kwh"]))
    assert abs(FI.account(z, "DISCOM")["net_28d"]) < 5        # spread reported to 0.0001 ₹/kWh
    k = FI.evaluate(RUN, dict(scenario="A", delivery_scale=be["min_delivery_scale"]))
    assert abs(FI.account(k, "DISCOM")["net_28d"]) < 50
    b = FI.breakeven(RUN, dict(scenario="B"))
    lic = FI.evaluate(RUN, FI._with({}, scenario="B", discom_licence_inr_year=b["max_affordable_licence_inr_year"]))
    assert abs(FI.account(lic, "DISCOM")["net_28d"]) < 1


def test_sensitivity_rows_match_direct_evaluation():
    sw = FI.sweep(RUN, {}, "procurement_peak_inr_kwh")
    for row in sw["rows"]:
        d = FI.evaluate(RUN, FI._with({}, procurement_peak_inr_kwh=row["value"]))
        assert row["discom_28d"] == FI.account(d, "DISCOM")["net_28d"]
    vals = [r["discom_28d"] for r in sw["rows"]]
    assert vals == sorted(vals) and vals[0] < 0                               # negative cases stay visible
    t = FI.sweep(RUN, {}, "tariff")
    assert [r["value"] for r in t["rows"]] == ["A", "B", "D"]
    with pytest.raises(ValueError):
        FI.sweep(RUN, {}, "nonsense")


def test_gtm_models():
    g = FI.gtm(RUN)
    malls = next(x for x in g["c_and_i"]["rows"] if x["segment"] == "Malls")
    assert malls["net_year"] == pytest.approx(malls["bill_saving_year"] - malls["subscription_year"] - malls["wear_year"], abs=2)
    assert malls["payback_years"] and malls["payback_years"] < 2
    rows = {x["scenario"]: x for x in g["discom_platform"]["rows"]}
    assert rows["A"]["net_28d"] < 0 and rows["A"]["max_affordable_licence_inr_year"] == 0
    assert all(j["label"] == "Avoided energy procurement" for x in rows.values() for j in x["justified_by"])
    assert g["aggregator"]["account"]["items"][3]["value"] == 0             # customer payments default to zero


def test_input_validation():
    for bad in (dict(scenario="Z"), dict(case="mid"), dict(assumptions=dict(nope=1)), dict(assumptions=dict(discount=-1)),
                dict(assumptions=dict(peak_coincidence=2)), dict(demand_charge="x"), dict(delivery_scale=9)):
        with pytest.raises(ValueError):
            FI.Spec.parse(bad)


def test_api_matches_engine_and_roles():
    r = C.post("/api/s300/finance/evaluate", json=dict(scenario="C")).json()
    assert r["accounts"][2]["net_28d"] == FI.account(ev(scenario="C"), "DISCOM")["net_28d"]
    assert C.get("/api/s300/finance/evaluate?scenario=B").json()["accounts"][2]["net_28d"] == FI.account(ev(scenario="B"), "DISCOM")["net_28d"]
    assert C.post("/api/s300/finance/evaluate", json=dict(scenario="Q")).status_code == 422
    assert C.post("/api/s300/finance/evaluate?role=consumer", json={}).status_code == 403
    assert C.post("/api/s300/finance/evaluate?role=discom", json={}).status_code == 200
    cmp = C.post("/api/s300/finance/compare", json={}).json()
    assert [x["scenario"] for x in cmp["rows"]] == list("PABCD") and cmp["rows"][0]["status"] == "SUPERSEDED"
    sw = C.post("/api/s300/finance/sweep", json=dict(key="delivery_scale")).json()
    assert sw["rows"][0]["value"] == 0 and sw["rows"][0]["discom_28d"] == -6160


def test_participation_grid_runs_engine():
    s = C.post("/api/s300/finance/participation", json={}).json()
    full = next(c for c in s["cells"] if c["participation"] == 1 and c["availability"] == 1)
    assert full["run_id"] == "S300R-reference" and round(full["discom_A_28d"]) == -23656
    assert len({c["run_id"] for c in s["cells"]}) >= 9
    low = min(s["cells"], key=lambda c: c["moved_kwh"])
    assert low["system_real_28d"] < full["system_real_28d"]
