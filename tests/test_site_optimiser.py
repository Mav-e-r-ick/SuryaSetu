"""WP2 — the one site optimiser (suryasetu/core/site_optimiser.py driving suryasetu/product/planner.py) under an
official tariff (MERC TPC-D HT II Commercial FY2025-26): the P90 demand guard, the month's demand charge (a new peak
costs its full increase), the contract-excess penalty, infeasibility reported and never relaxed, deterministic run ids,
rolling re-plan, diesel in outages, strategy comparison, and the bill from the optimiser equal to the bill engine.

The unit tests use a small SYNTHETIC mall (no dataset). The wiring tests use the Surya300 mall sites and are skipped
when the package is not available. Nothing here is evidence of real-world performance.
"""
from __future__ import annotations

import csv
import os
import tempfile
from pathlib import Path

import numpy as np
import pytest

from suryasetu.core import plan_status as PS
from suryasetu.core import site_optimiser as SO
from suryasetu.product import catalogue as CA
from suryasetu.product import planner as PL
from suryasetu.tariff import engine as TE
from suryasetu.tariff import model as TM

ROOT = Path(__file__).resolve().parents[1]
H = np.arange(96) / 4
DAY = "2025-07-15"                      # FY2025-26, April-September ToD column
HT = TM.load("MH_TPC-D_HT-II-Commercial_FY2025-26.json")
BASE = 300 + 900 * ((H >= 10) & (H < 22)) + 250 * np.exp(-((H - 19) ** 2) / 3)
PV = np.clip(np.sin((H - 6) / 12 * np.pi), 0, None) * 300
FC = dict(base_q10=BASE * 0.9, base_q50=BASE, base_q90=BASE * 1.15, pv_q10=PV * 0.6, pv_q50=PV, pv_q90=PV * 1.1,
          temp_c=30 + 4 * np.sin((H - 9) / 24 * 2 * np.pi), provenance="SYNTHETIC test forecast")
TYPES = ("chiller", "ahu", "ev_fleet", "lighting_nonessential")


def assets(bess=False):
    a = [CA.make_asset("SITE-T", t, "AS-" + t, {}) for t in TYPES]
    if bess:
        a.append(CA.make_asset("SITE-T", "commercial_bess", "AS-bess", {}))
    return a


def site(cd=2000.0, bess=False, **kw):
    return SO.Site("SITE-T", assets(bess), HT, cd, "kVA", 0.98, (10, 22), **kw)


def stressed_md(res, mask=None):
    s = np.clip(np.asarray(res["site"]["stressed_plan_kw"], float), 0, None) * 0.25 / 0.98
    return TE.max_demand(s, 15, 30, "clock", mask)


WIN = TE.in_window(H, 6, 22)


@pytest.fixture(scope="module")
def full():
    return SO.optimise(site(), DAY, FC)


@pytest.fixture(scope="module")
def energy_only():
    return SO.optimise(site(), DAY, FC, objective="energy_only")


# ---------------------------------------------------------------------------------------------- demand guard
def test_md_guard_respected(full):
    ps = full["plan_status"]
    assert ps["status"] == PS.FEASIBLE and ps["approved_operating_schedule"]
    g = next(c for c in ps["checks"] if c["check"].startswith("8 demand guard"))
    assert g["passed"]
    d = full["demand"]
    # recomputed here from the returned P90 schedule, independent of the solver
    assert stressed_md(full, WIN) <= d["guard_level"] + 1e-3
    assert d["guard_level"] >= d["billing_demand_floor"] - 1e-9                    # M* never below what is owed already
    assert d["p50_window_md"] <= d["guard_level"] + 1e-3                            # the expected case sits under the guard
    assert d["billing_demand_floor"] == pytest.approx(0.75 * 2000)                  # p.333-334: 75 % of contract demand


def test_guard_beats_tod_only_on_demand(full, energy_only):
    """Blind ToD shifting creates a P90 peak the month then pays for; the guarded plan does not."""
    f, e = full["money"]["plan_guarded"], energy_only["money"]["plan_guarded"]
    assert f["demand_increase_inr"] < e["demand_increase_inr"]
    assert f["total_inr"] <= e["total_inr"] * (1 + 3e-3)                           # within the MIP gap
    assert full["money"]["usual_guarded"]["total_inr"] >= f["total_inr"]


def test_new_peak_costs_its_full_increase_not_a_daily_share():
    st = TE.MonthState(md_window=1200.0, md_recorded=1200.0)
    r = SO.optimise(site(1400.0, contract_hard=False), DAY, FC, st)
    assert r["plan_status"]["status"] == PS.FEASIBLE
    g = r["money"]["plan_guarded"]
    md_w, md_all = stressed_md(r, WIN), stressed_md(r)
    assert md_w > 1200
    # demand charge on the increase of billing demand, whole month (p.319: Rs 300/kVA/month; not divided by days)
    assert g["demand_increase_inr"] == pytest.approx(300 * (md_w - 1200), abs=1.0)
    # contract excess: extra 150 % of the demand charge on the excess (p.332), MD at any hour (A-TAR-03)
    assert g["excess_increase_inr"] == pytest.approx(300 * 1.5 * (md_all - 1400), abs=1.0)
    assert r["money"]["objective_check"]["difference_inr"] == pytest.approx(0, abs=1e-2)


def test_hard_contract_cap_holds_at_p90():
    r = SO.optimise(site(1550.0, bess=True), DAY, FC)
    assert r["plan_status"]["status"] == PS.FEASIBLE
    assert stressed_md(r) <= 1550 + 1e-3
    usual = np.clip(np.asarray(r["site"]["stressed_usual_kw"], float), 0, None) * 0.25 / 0.98
    assert TE.max_demand(usual, 15, 30, "clock") > 1550                            # the usual schedule would break it


# ---------------------------------------------------------------------------------------------- infeasibility
def test_infeasible_cap_reported_never_relaxed():
    r = SO.optimise(site(md_target=1300.0), DAY, FC)
    ps = r["plan_status"]
    assert ps["status"] == PS.INFEASIBLE and not ps["approved_operating_schedule"]
    assert r["status"] == "no feasible plan"
    assert ps["checks"][0]["check"].startswith("0 hard demand caps") and not ps["checks"][0]["passed"]
    d = r["diagnostic"]
    assert d["label"] == PS.DIAGNOSTIC_LABEL
    assert d["min_achievable"]["demand target"] > 1300                             # the lowest any schedule reaches
    assert d["caps"]["demand target"] == 1300                                      # the cap is reported unchanged
    for a in r["assets"]:                                                          # nothing dispatched
        assert a["planned"] is False and a["plan_kw"] == a["usual_kw"] and a["reason"].startswith("no feasible plan")
    assert any("nothing is dispatched" in n for n in r["notes"])


def test_infeasible_backup_supply_reported():
    out = np.zeros(96, bool)
    out[72:80] = True
    s = site(diesel=dict(cost_inr_kwh=25.0, capacity_kw=100.0))
    r = SO.optimise(s, DAY, FC, outage=out)
    assert r["plan_status"]["status"] == PS.INFEASIBLE
    assert "1 solver returned a solution for the whole programme" in r["plan_status"]["failed"]


# ---------------------------------------------------------------------------------------------- identity
def test_deterministic_run_ids(full):
    again = SO.optimise(site(), DAY, FC)
    assert again["run_id"] == full["run_id"] and again["run_id"].startswith("PLAN-")
    assert again["site"]["plan_kw"] == full["site"]["plan_kw"]
    f2 = dict(FC, base_q50=BASE + 0.001)
    assert SO.run_id(site(), DAY, f2, TE.MonthState()) != full["run_id"]
    assert SO.run_id(site(), DAY, FC, TE.MonthState(md_window=1.0)) != full["run_id"]
    assert SO.run_id(site(), "2025-07-16", FC, TE.MonthState()) != full["run_id"]
    assert SO.run_id(site(1999.0), DAY, FC, TE.MonthState()) != full["run_id"]


def test_bill_from_optimiser_equals_tariff_engine(full):
    m = full["money"]
    assert m["objective_check"]["difference_inr"] == pytest.approx(0, abs=1e-2)
    for key, arr in (("plan_cost", "plan_kw"), ("usual_cost", "usual_kw")):
        eng = TE.day_cost(PL.day_intervals(DAY, full["site"][arr]), HT, 2000.0, "kVA", TE.MonthState(), dict(pf=0.98))
        assert m[key]["total_inr"] == pytest.approx(eng["total_inr"], abs=1.0)
        assert m[key]["energy_inr"] == pytest.approx(eng["energy_inr"], abs=1.0)
    # the engine's day bill lines carry the official order's provenance
    assert {l["code"] for l in m["plan_cost"]["lines"]} >= {"energy", "tod", "wheeling", "demand"}
    prov = {l["code"]: l["provenance"] for l in m["plan_cost"]["lines"]}
    assert prov["energy"] == prov["demand"] == "REAL_PUBLIC" and prov["tax:ED"] == "NOT_IN_ORDER"
    assert prov["variable_adj"] == "ASSUMED"                                       # FAC / ZPPCA not supplied (A-TAR-07)
    assert full["tariff"]["id"] == HT.id and full["tariff"]["provenance"] == "REAL_PUBLIC"


def test_prices_are_the_engine_prices(full):
    sp = TE.slot_prices(HT, TE.dt.date(2025, 7, 15), pf=0.98)["price_per_kwh"]
    assert full["site"]["price"] == pytest.approx(list(np.round(sp, 3)), abs=1e-3)


# ---------------------------------------------------------------------------------------------- re-plan
def test_replan_fixes_executed_intervals_and_sees_actual_peak(full):
    load = BASE.copy()
    load[44:46] += 500.0                                                           # 11:00-11:30 ran hotter than forecast
    r = SO.replan(site(), f"{DAY}T12:00", dict(load_kw=load, pv_kw=PV), forecast=FC, previous=full)
    assert r["replan"] == dict(from_ts=f"{DAY}T12:00", fixed_intervals=48, previous_run_id=full["run_id"])
    assert r["run_id"] != full["run_id"]
    ps = r["plan_status"]
    assert ps["status"] == PS.FEASIBLE
    assert next(c for c in ps["checks"] if c["check"].startswith("10"))["passed"]
    prev = {a["asset_id"]: a["plan_kw"] for a in full["assets"]}
    for a in r["assets"]:
        assert a["plan_kw"][:48] == pytest.approx(prev[a["asset_id"]][:48], abs=PL.FIX_TOL_KW + 1e-3)   # hold band + rounding
    spike = (load[44:46] - PV[44:46]).mean() / 0.98                               # executed 30-min block (kVA)
    assert r["demand"]["guard_level"] >= spike - 1e-3                              # the month already owes that peak


def test_replan_rejects_bad_times():
    for ts in (f"{DAY}T12:07", f"{DAY}T00:00"):
        with pytest.raises(ValueError):
            SO.replan(site(), ts, dict(load_kw=BASE, pv_kw=PV), forecast=FC)


# ---------------------------------------------------------------------------------------------- diesel, inputs
def test_diesel_term_and_battery_cover_an_outage():
    out = np.zeros(96, bool)
    out[72:80] = True                                                              # 18:00-20:00 grid outage
    s = site(bess=True, diesel=dict(cost_inr_kwh=25.0, capacity_kw=2500.0, provenance="ASSUMED test value"))
    r = SO.optimise(s, DAY, FC, outage=out)
    assert r["plan_status"]["status"] == PS.FEASIBLE
    usual_dg, plan_dg = r["money"]["diesel_kwh"]
    assert plan_dg < usual_dg                                                      # battery and curtailment avoid diesel
    assert r["money"]["plan_cost"]["diesel_inr"] == pytest.approx(plan_dg * 25.0, rel=1e-6)
    net = np.asarray(r["site"]["plan_kw"], float)                                  # grid billed only outside the outage
    assert r["money"]["plan_cost"]["kwh"] == pytest.approx(np.clip(net[~out], 0, None).sum() * 0.25, abs=0.05)
    with pytest.raises(ValueError):
        SO.optimise(site(), DAY, FC, outage=out)                                   # an outage needs a backup supply


def test_inputs_are_checked():
    with pytest.raises(ValueError):
        SO.optimise(site(), "2026-04-01", FC)                                      # outside the order's validity
    with pytest.raises(ValueError):
        SO.optimise(SO.Site("SITE-T", assets(), HT, 2000.0, "kVA", None), DAY, FC)  # kVAh billing needs a PF


def test_strategy_comparison_one_engine():
    c = SO.compare(site(), DAY, FC)
    S = c["strategies"]
    assert set(S) == {"A", "B", "C"}
    assert S["C"]["day_cost_guarded_inr"] <= S["B"]["day_cost_guarded_inr"] * (1 + 3e-3)
    assert S["C"]["day_cost_guarded_inr"] <= S["A"]["day_cost_guarded_inr"]
    assert S["A"]["shifted_kwh"] == 0 and S["A"]["saving_vs_A_guarded_inr"] == 0
    assert "not saved energy" in c["note"]


def test_shifted_energy_is_not_called_saved(full):
    acc = full["energy_accounting"]
    assert acc["shifted_kwh"] == pytest.approx(min(acc["added_kwh"], acc["removed_kwh"]))
    assert "not a saving" in acc["definitions"]["shifted"]
    avoided = sum(a["avoided_kwh"] for a in full["assets"])
    assert acc["avoided_kwh"] == pytest.approx(avoided)


def test_customer_tariff_plans_carry_a_status_too():
    t = dict(kind="flat", name="t", flat_rate=8.0, demand=dict(basis="kW", rate_inr_month=0.0, contract_kw=None),
             export=dict(scheme="none", rate=0.0))
    from suryasetu.product import tariff as TF
    ctx = dict(FC, tariff=TF.validate(t), contract_kw=None, open=(10, 22))
    r = PL.plan(ctx, assets())
    assert r["plan_status"]["status"] == PS.FEASIBLE
    assert "tariff_version" not in ctx and "demand" not in r                       # the customer path is unchanged


def test_opt_assumptions_registered():
    reg = {r["assumption_id"] for r in csv.DictReader(open(ROOT / "data/catalogue/ASSUMPTIONS_REGISTER.csv", encoding="utf-8"))}
    assert {"A-OPT-01", "A-OPT-02", "A-OPT-03"} <= reg
    src = (ROOT / "suryasetu/s300/business_plan.py").read_text(encoding="utf-8")
    assert all(a in src for a in ("A-OPT-01", "A-OPT-02", "A-OPT-03"))


def test_one_optimiser_implementation():
    """The core module drives the product planner; it carries no programme of its own."""
    src = (ROOT / "suryasetu/core/site_optimiser.py").read_text(encoding="utf-8")
    assert "PL.plan(" in src and "milp(" not in src and "LinearConstraint" not in src
    assert "PS.check(" in (ROOT / "suryasetu/experiments/stage13/plan.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------------------------- Business wiring
os.environ.setdefault("SURYASETU_PRODUCT_ROOT", tempfile.mkdtemp(prefix="ss_product_"))
from suryasetu.s300 import provider as PR  # noqa: E402

try:
    PR.get()
    _SKIP = None
except PR.DataUnavailable as e:  # pragma: no cover
    _SKIP = str(e)
needs_package = pytest.mark.skipif(_SKIP is not None, reason=f"Surya300 package not available: {_SKIP}")


@needs_package
def test_mall_workspace_plans_through_the_one_optimiser():
    from suryasetu.s300 import business_plan as BP
    r = BP.plan_day("SITE-281", "2026-03-20")
    assert r["optimiser"] == SO.VERSION and r["run_id"].startswith("PLAN-")
    assert r["plan_status"]["status"] == PS.FEASIBLE
    assert r["banner"] == "SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION"
    assert r["provenance"]["site"] == "SYNTHETIC" and r["provenance"]["tariff"] == "REAL_PUBLIC"
    assert r["provenance"]["execution"].startswith("NOT EXECUTED")
    assert r["tariff"]["id"] == BP.TARIFF_ID
    assert r["money"]["objective_check"]["difference_inr"] == pytest.approx(0, abs=1e-2)
    assert "A-OPT-02" in r["labels"]["contract_note"] and "A-OPT-03" in r["demand"]["month_to_date"]["note"]
    assert r["demand"]["month_to_date"]["days"] == 18                              # 2-19 March in the package
    assert BP.plan_day("SITE-281", "2026-03-20")["run_id"] == r["run_id"]


@needs_package
def test_every_mall_site_is_wired():
    from suryasetu.s300 import business_plan as BP
    for sid in BP.MALLS:
        s = BP.mall_site(sid)
        assert s.contract_unit == "kVA" and s.contract_demand % 50 == 0 and s.pf == BP.PF
        assert {a["type"] for a in s.assets} >= {"chiller", "ahu"}
    with pytest.raises(ValueError):
        BP.mall_site("SITE-291")                                                   # an office, not a mall


@needs_package
def test_business_api_routes():
    from fastapi.testclient import TestClient
    from suryasetu.v3.server import app
    C = TestClient(app)
    r = C.get("/api/product/business/plan", params=dict(site_id="SITE-282", date="2026-03-10"),
              headers={"X-SuryaSetu-Account": "ACC-BIZ-DEMO"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["plan_status"]["status"] in (PS.FEASIBLE, PS.INFEASIBLE) and j["site_id"] == "SITE-282"
    assert C.get("/api/product/business/plan", headers={"X-SuryaSetu-Account": "ACC-HOME-DEMO"}).status_code == 403
    assert C.get("/api/product/business/malls", headers={"X-SuryaSetu-Account": "ACC-BIZ-DEMO"}).json()["sites"][0] == "SITE-281"
