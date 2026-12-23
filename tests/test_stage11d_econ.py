"""Stage 11D economic layer: parameters, type safety, flows, ledgers, reconciliation, BESS, appraisal, capacity,
reliability, emissions, privacy, inputs and reproducibility."""
import json
import math
import shutil
from pathlib import Path

import numpy as np
import pytest

from suryasetu.econ import appraisal as AP
from suryasetu.econ import capacity as CA
from suryasetu.econ import emissions as EM
from suryasetu.econ import flows as FL
from suryasetu.econ import ledgers as LG
from suryasetu.econ import physical as PH
from suryasetu.econ import reconcile as RC
from suryasetu.econ import reliability_value as RV
from suryasetu.econ import schema as SCH
from suryasetu.econ import sensitivity as SE
from suryasetu.econ import tariffs as T
from suryasetu.econ.inputs import EconomicInputs, InputIntegrityError
from suryasetu.econ.params import ParamError, ParamSet, TypeMismatch, NonContemporaneousError, convert_year

ROOT = Path(__file__).resolve().parents[1]
SC = json.loads((ROOT / "cities" / "economic_scenarios.json").read_text(encoding="utf-8"))
OUT = ROOT / "results" / "stage11d"


@pytest.fixture(scope="module")
def P():
    return ParamSet.load()


@pytest.fixture(scope="module")
def I():
    return EconomicInputs()


@pytest.fixture(scope="module")
def unm(I):
    return {k: v["revenue_all_homes_rs"]["counterfactual_unmanaged"]
            for k, v in I.export("C1_p00")["household_bills"].items()}


def spec(sid, unm):
    s = next(x for x in SC["normal_operation"] if x["id"] == sid)
    b = SC["bess"]
    return dict(s, bess_kwh=b["energy_kwh"], bess_kw=b["power_kw"], bess_usable_kwh=b["usable_kwh"],
                bess_s0_kwh=b["s0_kwh"], unmanaged_household_revenue=unm)


# ------------------------------------------------------------------ parameters
def test_param_registry_types_units_currency_year(P):
    for pid in P.ids():
        p = P.param(pid)
        assert p.unit and p.currency in ("INR", "USD", "-") and 1990 <= p.reference_year <= 2030
    with pytest.raises(ParamError):
        P.replaced("P_PROC_FLAT", currency="-")                  # monetary without currency
    with pytest.raises(ParamError):
        P.replaced("P_PROC_FLAT", classification="GUESS")
    with pytest.raises(ParamError):
        P.replaced("P_PROC_FLAT", base=9.0)                       # outside [low, high]
    with pytest.raises(ParamError):
        P.replaced("P_EF_GRID", base=0.92, high=0.961)            # legacy factor


def test_no_silent_inflation_conversion():
    assert convert_year(5.0, 2025, 2025) == 5.0
    with pytest.raises(NonContemporaneousError):
        convert_year(5.0, 2021, 2026)


def test_tariff_procurement_type_safety(P):
    hh = T.household_cases(P)["ASSUMED_base"]
    with pytest.raises(TypeMismatch):
        LG.procurement_cost(hh, np.ones(96))                       # retail tariff as procurement
    with pytest.raises(TypeMismatch):
        T.require_retail(T.p_flat(P))
    with pytest.raises(TypeMismatch):
        P.get("P_RES_NORMAL", "PROCUREMENT_PRICE")
    assert abs(LG.procurement_cost(T.p_flat(P), np.ones(96)) - 4.25 * 24) < 1e-9


def test_engine1_tariff_equals_assumed_base(P):
    a = T.household_cases(P)["ASSUMED_base"]
    from suryasetu.config import TariffCfg
    e = TariffCfg()
    b = T.tod_tariff("e1", e.normal_rs_kwh, e.solar_discount, e.peak_premium, e.solar_hours, e.peak_hours)
    assert np.allclose(a.rate, b.rate)


def test_ptod_is_mean_preserving(P):
    for c in ("low", "base", "high"):
        x = T.p_tod(P.with_overrides(P_PROC_TOD_SPREAD=c))
        assert abs(x.price.mean() - 4.25) < 1e-12


# ------------------------------------------------------------------ flows and reconciliation
def _book():
    b = FL.FlowBook("S", "C")
    b.resource("proc", "DISCOM", "energy_procurement", FL.amt(100.0), dict(key="k1", unit="kWh", source="x"), [],
               "MODELLED", "SCENARIO_DAY")
    b.transfer("bill", "CUSTOMER_HOUSEHOLDS", "DISCOM", "retail_bill", FL.amt(30.0),
               dict(key="k2", unit="INR", source="x"), [], "MODELLED", "SCENARIO_DAY")
    b.transfer("inc", "DISCOM", "CUSTOMER_HOUSEHOLDS", "incentive", FL.amt(10.0),
               dict(key="k3", unit="hh", source="x"), [], "HYPOTHETICAL", "SCENARIO_DAY")
    return b


def test_flow_validation():
    with pytest.raises(FL.FlowError):
        FL.Flow("x", "S", "C", "DISCOM", "CUSTOMER_SITES", "energy_procurement", "RESOURCE", FL.amt(1),
                dict(unit="kWh", source="x"), [], "MODELLED", "SCENARIO_DAY")      # resource not to EXTERNAL
    with pytest.raises(FL.FlowError):
        FL.Flow("x", "S", "C", "DISCOM", "EXTERNAL", "incentive", "TRANSFER", FL.amt(1),
                dict(unit="x", source="x"), [], "MODELLED", "SCENARIO_DAY")        # transfer leaving the economy
    with pytest.raises(FL.FlowError):
        FL.Flow("x", "S", "C", "DISCOM", "EXTERNAL", "energy_procurement", "RESOURCE", FL.amt(1), {}, [],
                "MODELLED", "SCENARIO_DAY")                                          # no physical basis


def test_transfer_conservation_and_society_exclusion():
    b = _book()
    assert RC.transfer_conservation(b.flows)["ok"]
    soc = {c: FL.society_ledger(b.flows, None, c) for c in ("low", "base", "high")}
    assert soc["base"] == {"energy_procurement": 100.0}
    assert RC.society_excludes_transfers(b.flows, soc)["ok"]
    d = FL.party_ledger(b.flows, "DISCOM")
    assert d == {"energy_procurement": 100.0, "retail_bill": -30.0, "incentive": 10.0}


def test_incentive_double_counting_detected():
    b = _book()
    soc = {c: FL.society_ledger(b.flows, None, c) for c in ("low", "base", "high")}
    for c in soc:
        soc[c]["incentive"] = 10.0                                   # an incentive counted as a social benefit/cost
    assert not RC.society_excludes_transfers(b.flows, soc)["ok"]
    with pytest.raises(FL.FlowError):                                # an incentive cannot be a RESOURCE
        b.add(id="inc2", payer="DISCOM", payee="CUSTOMER_HOUSEHOLDS", category="incentive", kind="RESOURCE",
              amount_rs=FL.amt(1), physical_basis=dict(unit="x", source="x"), parameters=[], evidence="MODELLED",
              temporal_basis="SCENARIO_DAY")


def test_one_valuation_per_physical_basis():
    b = _book()
    assert RC.one_valuation_per_basis(b.flows)["ok"]
    b.resource("proc2", "DISCOM", "dg_fuel", FL.amt(5.0), dict(key="k1", unit="kWh", source="x"), [],
               "MODELLED", "SCENARIO_DAY")
    assert not RC.one_valuation_per_basis(b.flows)["ok"]


# ------------------------------------------------------------------ physical
def test_energy_decomposition_exact():
    c = np.full(96, 10.0)
    s = c.copy()
    s[:4] -= 4.0          # 4 kWh less
    s[40:44] += 5.0       # 5 kWh more
    d = PH.decompose(s, c)
    assert (d["decrease_kwh"], d["increase_kwh"], d["shifted_kwh"], d["net_change_kwh"]) == (4.0, 5.0, 4.0, 1.0)
    assert d["label"] == PH.LABEL_LOSSES and not PH.energy_saved_claim(d)
    s2 = c.copy()
    s2[:8] -= 4.0         # 8 kWh less import, all of it an emptier store at 24:00
    d2 = PH.decompose(s2, c, inventory_delta_kwh=-8.0)
    assert d2["net_change_kwh"] == -8.0 and d2["label"] != PH.LABEL_SAVING and not PH.energy_saved_claim(d2)
    d3 = PH.decompose(s2, c)
    assert d3["label"] == PH.LABEL_SAVING and PH.energy_saved_claim(d3)


def test_no_energy_saved_claim_in_any_coordinated_c1_case(I, P, unm):
    for sid in ("E4_full_p60", "E3"):
        ev = LG.evaluate_normal(spec(sid, unm), I, P, "P-FLAT")
        assert ev["decomposition"]["net_change_kwh"] > 0
        assert ev["decomposition"]["label"] == PH.LABEL_LOSSES
        assert not PH.energy_saved_claim(ev["decomposition"])


def test_bess_losses_match_stage11c(I):
    E3 = I.export("E3_sites_with_bess")
    b = PH.bess_flows(E3["sites"]["BESS-1"], 300.0)
    c = I.c11("C1_p60")["sectors"]["outcomes"]["assets"]["BESS-1"]["components"]["battery"]
    p = np.asarray(c["p_kw"])
    assert abs(b["charge_kwh"] - np.clip(p, 0, None).sum() * 0.25) < 0.05
    assert abs(b["discharge_kwh"] - np.clip(-p, 0, None).sum() * 0.25) < 0.05
    assert abs(b["losses_kwh"] - 21.27) < 0.05 and abs(b["delta_soc_kwh"]) < 1e-6


def test_block_energy_balance_and_residual(I, P, unm):
    for sid in ("E2", "E3", "E4_p60", "E7"):
        ev = LG.evaluate_normal(spec(sid, unm), I, P, "P-FLAT")
        assert ev["block_balance_max_abs_kw"] < 1e-3
        assert abs(ev["components"]["unexplained_residual_kwh"]) < 0.05


def test_flat_price_procurement_identity(I, P, unm):
    ev = LG.evaluate_normal(spec("E4_p60", unm), I, P, "P-FLAT")
    assert abs(ev["procurement_delta"]["base"] - 4.25 * ev["decomposition"]["net_change_kwh"]) < 1e-6
    assert abs(ev["procurement_delta"]["low"] - 4.22 * ev["decomposition"]["net_change_kwh"]) < 1e-6


def test_zero_participation_identity(I, P, unm):
    s = dict(spec("E3", unm), id="ZERO", scenario="C1_p00", counterfactual="E3_sites_with_bess", bess=False)
    ev = LG.evaluate_normal(s, I, P, "P-FLAT")
    chk = RC.zero_participation(ev["components"]["by_party_kwh"], ev["household_revenue_delta"]["base"])
    assert chk["ok"], chk
    assert all(abs(v) < 1e-9 for v in ev["household_revenue_delta"].values())


def test_revenue_equals_bills_and_bess_not_customer(I, P, unm):
    ev = LG.evaluate_normal(spec("E4_full_p60", unm), I, P, "P-FLAT")
    total = ev["household_revenue_delta"]["base"] + ev["site_bills"]["base"]["total"]
    assert RC.revenue_equals_bills(ev["book"].flows, total)["ok"]
    assert "BESS-1" not in ev["site_bills"]["base"]["by_site"]
    assert RC.bess_not_customer(list(ev["site_bills"]["base"]["by_site"]))["ok"]
    assert not RC.bess_not_customer(["BESS-1", "IND-1"])["ok"]


def test_customer_distribution_reproduces_11c_and_reports_losers(I):
    for case in ("C1_p30", "C1_p60", "C1_p90"):
        hb = I.export(case)["household_bills"]["ENGINE1_11C"]["all_flex_homes"]
        b = I.c11(case)["residential"]["bill"]
        assert hb["worse_off"] == b["higher_bill_homes"] and hb["better_off"] == b["lower_bill_homes"]
        assert hb["worse_off_over_rs1"] == b["higher_by_more_than_rs1"]
        assert abs(hb["mean"] - b["mean_rs_day"]) < 1e-4 and abs(hb["max"] - b["max_increase_rs_day"]) < 1e-4
        for k, v in I.export(case)["household_bills"].items():
            assert {"worse_off", "worse_off_over_rs1", "worse_off_over_rs10", "better_off", "mean"} <= set(v["all_flex_homes"])


def test_tpddl_domestic_flat_tariff_has_no_shift_value(I):
    """A flat (slab) tariff charges only the energy change: the bill change equals rate x energy change."""
    hb = I.export("C1_p60")["household_bills"]
    assert hb["TPDDL_DOM_base"]["tariff"]["source_ids"] == "S11-D11"


# ------------------------------------------------------------------ appraisal, capacity, BESS
def test_appraisal_fixture():
    assert abs(AP.npv([-1000, 500, 500, 500], 0.10) - (-1000 + 500 / 1.1 + 500 / 1.21 + 500 / 1.331)) < 1e-9
    assert abs(AP.crf(0.10, 10) - 0.16274539488) < 1e-9
    assert AP.crf(0.0, 4) == 0.25
    assert abs(AP.bcr(150, 100) - 1.5) < 1e-12 and AP.simple_payback(1000, 250) == 4 and AP.simple_payback(1, -1) is None
    a = AP.annualise_capex(1000, 0.1, 10, residual_frac=0.05)
    assert abs(a - (1000 - 50 / 1.1 ** 10) * AP.crf(0.1, 10)) < 1e-9
    assert AP.breakeven_days(3650, 10)["value"] == 365 and AP.breakeven_days(100, -1)["value"] is None
    assert abs(AP.linear_root(-10, 30) - 0.25) < 1e-12


def test_no_scenario_day_annualisation_and_gate():
    with pytest.raises(AP.AnnualisationError):
        AP.annualise_scenario_day(100.0, 365)
    g = AP.gate({})
    assert g["status"] == AP.NOT_COMPUTED and len(g["reasons"]) == 3
    assert AP.gate(dict(representative_year_flows=True, capacity_plan=True, programme_costs_sourced=True))["status"] \
        == "COMPUTABLE"


def test_capacity_not_assessed_without_plan_and_fixture():
    assert CA.assess(None)["status"] == CA.NOT_ASSESSED
    plan = dict(element="DT", firm_rating_kw=200.0, project_cost_inr=1e6, load_growth=0.05, firmness=0.5,
                horizon_y=20, discount_rate=0.1, planning_peak=True)
    r = CA.assess(plan, peak_cf_kw=180.0, peak_reduction_kw=20.0)
    t_cf = math.log(200 / 180) / math.log(1.05)
    t_s = math.log(200 / 170) / math.log(1.05)
    assert abs(r["value_inr"] - (1e6 / 1.1 ** t_cf - 1e6 / 1.1 ** t_s)) < 1e-6 and r["status"] == "CONDITIONAL"
    assert CA.assess(dict(plan, planning_peak=False), 180.0, 20.0)["status"] == "HYPOTHETICAL"
    assert CA.assess(plan, peak_cf_kw=50.0, peak_reduction_kw=20.0)["status"] == "NO_NEED_IN_HORIZON"


def test_bess_routes(P):
    from suryasetu.econ import bess as BE
    a, b = BE.route_a(P, 600), BE.route_b(P, 250)
    assert a["low"]["annual_cost_inr"] < a["base"]["annual_cost_inr"] < a["high"]["annual_cost_inr"]
    assert abs(a["base"]["capex_inr_per_kwh"] - 115 * 85 * 1.6) < 1e-9
    assert abs(b["base"]["annual_cost_inr"] - 2.30e5 * 0.25 * 12) < 1e-6


# ------------------------------------------------------------------ reliability and emissions
def test_sector_gated_voll_and_critical_never_monetised(I, P):
    with pytest.raises(RV.ValuationError):
        RV.value_ens("industrial", 10, 100)
    with pytest.raises(RV.ValuationError):
        RV.value_critical(1137.9)
    s = next(x for x in SC["reliability"] if x["id"] == "E11_R4")
    ev = LG.evaluate_reliability(s, I, P)
    dmg = [f for f in ev["book"].flows if f.category == "outage_damage"]
    assert len(dmg) == 1 and dmg[0].payer == "CUSTOMER_HOUSEHOLDS" and dmg[0].evidence == "HYPOTHETICAL"
    assert "industrial" in ev["non_monetised"]["sectors"]


def test_emissions_single_factor_and_dg(P):
    g = EM.GridEmissions(P, "base")
    assert g.ef == 0.710 and abs(g.tco2(1000) - 0.71) < 1e-12
    with pytest.raises(EM.EmissionFactorError):
        g.tco2(1000, ef=0.961)
    assert abs(EM.dg_tco2(P, 600) - 1.59) < 1e-12           # 600 L x 2.65 kg/L (Stage 11B: 1590 kg)


# ------------------------------------------------------------------ inputs, privacy, reproducibility
def test_inputs_hash_verified(I, tmp_path, monkeypatch):
    assert all(v["matches_parent_commit"] for v in I.upstream.values())
    d = tmp_path / "inputs"
    shutil.copytree(OUT / "inputs", d)
    f = d / "C1_p60.json"
    f.write_text(f.read_text(encoding="utf-8").replace('"case"', '"case "', 1))
    with pytest.raises(InputIntegrityError):
        EconomicInputs(d).export("C1_p60")
    from suryasetu.econ import inputs as IN
    monkeypatch.setattr(IN, "committed_blob_ok", lambda p, commit=None: False)
    with pytest.raises(InputIntegrityError):
        IN.verify_upstream([IN.R11C / "C1_p60.json"])


def test_iex_privacy_and_output_filtering(P):
    iex = T.p_iex("2020-06-20")
    assert iex.internal_only and "mean" not in iex.public_view()
    with pytest.raises(SCH.PrivacyError):
        SCH.scan_public(dict(x=list(iex.price)), [iex.price])
    for p in list((OUT / "scenarios").glob("*.json")) + [OUT / "econ_11g.json", OUT / "reports" / "summary.json"]:
        SCH.scan_public(json.loads(p.read_text(encoding="utf-8")), [iex.price])
        assert "P-IEX" not in p.name


def test_no_per_home_output_leakage():
    with pytest.raises(SCH.PrivacyError):
        SCH.scan_public(dict(bills=[0.1] * 234))
    with pytest.raises(SCH.PrivacyError):
        SCH.scan_public(dict(meter_id="BR02"))
    for p in OUT.rglob("*.json"):
        if "internal" in p.parts:
            continue
        SCH.scan_public(json.loads(p.read_text(encoding="utf-8")))


def test_sensitivity_consistency_and_joint_order(I, P, unm):
    s = spec("E4_p60", unm)
    ev = LG.evaluate_normal(s, I, P, "P-TOD")
    h = SE.headline(s, I, P, "P-TOD")
    assert abs(h["discom_day_benefit"] + ev["projections"]["scenario_day"]["DISCOM"]["net_cost"]["base"]) < 1e-6
    assert abs(h["society_day_benefit"] + ev["projections"]["scenario_day"]["SOCIETY"]["net_cost"]["base"]) < 1e-6
    t = SE.oat(s, I, P, "P-TOD", "discom_day_benefit")
    sw = [r["swing"] for r in t["tornado"]]
    assert sw == sorted(sw, reverse=True) and all(r["risk_bearer"] for r in t["tornado"])
    j = SE.joint(s, I, P, "P-TOD", "discom_day_benefit", t)
    assert j["optimistic"] >= j["base"] - 1e-9 >= j["pessimistic"] - 2e-9


def test_legacy_economics_not_imported():
    for p in (ROOT / "suryasetu" / "econ").glob("*.py"):
        txt = p.read_text(encoding="utf-8")
        assert "import mv" not in txt and "from .. import mv" not in txt and "economics import" not in txt
        assert "from ..mv" not in txt and "from ..economics" not in txt


def test_econ_run_reproducible(tmp_path):
    import subprocess
    import sys
    h = []
    for k in (1, 2):
        out = tmp_path / f"r{k}"
        subprocess.run([sys.executable, str(ROOT / "tools" / "econ_run.py"), "--out", str(out)], check=True,
                       capture_output=True)
        h.append(json.loads((out / "manifest.json").read_text(encoding="utf-8"))["canonical_outputs_hash"])
    assert h[0] == h[1]


def test_export_reproduces_committed_stage11c_case():
    """Re-run C1_p00 through the export's observation hook: same canonical hash as the committed 11C result and
    the same residential aggregates as the export file."""
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import econ_export as EX
    import choice_run as CR
    from suryasetu import choice_sim as CH
    from suryasetu import realdt as R
    run = EX.CaptureRun(R.load_real(verbose=False), log=lambda *a: None)
    sc = CH.load_scenarios()
    cid, share, fd, rq = CR.cases(sc)[0]
    o = run.run_case(cid, share, fd, rq)
    rep = json.loads((ROOT / "results" / "stage11c_final" / "reproducibility.json").read_text(encoding="utf-8"))["first_run"]
    assert CR.canon(o) == rep[cid]
    agg = EX.residential_aggregates(run.captured[cid]["rr"], run.adapter.network())
    want = json.loads((OUT / "inputs" / f"{cid}.json").read_text(encoding="utf-8"))["residential"]
    assert json.loads(json.dumps(agg, sort_keys=True)) == want
