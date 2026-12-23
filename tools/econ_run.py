"""
Stage 11D economic run (D2-D8): every economic scenario x price basis, named variants (TPDDL tariffs, customer-
funded devices, contracted BESS), reconciliation, appraisal gate, break-even, deterministic sensitivity, the Delhi
context pack, the manifest and the public 11G interface.

Public outputs: results/stage11d/{scenarios,context,reports,audits}/, manifest.json, econ_11g.json
Internal only (gitignored): results/stage11d/internal/  (P-IEX)

    python tools/econ_run.py [--out DIR]
"""
from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from suryasetu.econ import SCHEMA_VERSION                      # noqa: E402
from suryasetu.econ import appraisal as AP                     # noqa: E402
from suryasetu.econ import capacity as CA                      # noqa: E402
from suryasetu.econ import city_context as CC                  # noqa: E402
from suryasetu.econ import emissions as EM                     # noqa: E402
from suryasetu.econ import ledgers as LG                       # noqa: E402
from suryasetu.econ import physical as PH                      # noqa: E402
from suryasetu.econ import reconcile as RC                     # noqa: E402
from suryasetu.econ import schema as SC                        # noqa: E402
from suryasetu.econ import sensitivity as SE                   # noqa: E402
from suryasetu.econ import tariffs as T                        # noqa: E402
from suryasetu.econ.inputs import UPSTREAM_STATUS, EconomicInputs   # noqa: E402
from suryasetu.econ.params import ParamSet                     # noqa: E402

CASES = ("low", "base", "high")
LIMITS_COMMON = [
    "Delhi-contextualised synthetic city simulation; not a validated model of TPDDL's network",
    "scenario-day economics for 2020-06-20 only; nothing is annualised from the day",
    "active power only; no network losses, voltage or reactive power",
    "household behaviour is SYNTHETIC (personas), built on 84 Uttar Pradesh meters (2020)",
    "retail tariffs ASSUMED (base) or TPDDL FY2020-21 schedule (currency in 2025-26 not verified)",
    "programme costs are ASSUMED ranges; no Indian DR programme cost source",
    "procurement: P-FLAT values timing at zero; P-TOD is an ASSUMED shape; P-IEX internal only",
    "Stage 11B/11C are not formally accepted: inputs are provisional, reviewed scenario-level results"]


def git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True).stdout.strip()


def canon(o):
    return hashlib.sha256(json.dumps(o, sort_keys=True, default=str).encode()).hexdigest()


def rnd(o, k=4):
    if isinstance(o, float):
        return round(o, k)
    if isinstance(o, dict):
        return {kk: rnd(v, k) for kk, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [rnd(v, k) for v in o]
    if isinstance(o, np.generic):
        return rnd(o.item(), k)
    return o


def spec_full(s, sc, unm):
    b = sc["bess"]
    return dict(s, bess_kwh=b["energy_kwh"], bess_kw=b["power_kw"], bess_usable_kwh=b["usable_kwh"],
                bess_s0_kwh=b["s0_kwh"], unmanaged_household_revenue=unm)


def customer_section(ev, I, spec):
    S = I.export(spec["scenario"])
    hb = S.get("household_bills")
    hh = None
    if hb is not None:
        hh = {k: dict(tariff=v["tariff"]["name"], source=v["tariff"]["source_ids"], all_flex_homes=v["all_flex_homes"],
                      cohorts=v["cohorts"]) for k, v in hb.items() if not k.startswith("ENGINE1")}
    same = spec["counterfactual"].startswith("C1_p60") and hb is not None
    inc = ev["incentives"]
    n_hh = LG.participating_households(S.get("counts"))
    return dict(
        households=dict(
            distribution_basis="bill change per home with flexible devices vs the unmanaged residential run "
                               "(= C1_p00, bit-identical); every mean is shown with the count of homes that lose",
            residential_identical_to_counterfactual=bool(same),
            distributions=hh,
            day_total_bill_change_rs=ev["household_revenue_delta"],
            incentive_total_rs=inc, participating_households=n_hh,
            incentive_per_participating_household_rs={c: (inc[c] / n_hh if n_hh else 0.0) for c in CASES},
            customer_funded_devices=None if not ev.get("programme") else dict(
                annual_device_and_install_cost_per_enrolled_household_rs={
                    c: (ev["programme"]["cases"][c]["annualised_inr"]["device_capex"]
                        + ev["programme"]["cases"][c]["annualised_inr"]["installation"])
                       / max(ev["programme"]["households_enrolled"], 1) for c in CASES})),
        sites=dict(day_bill_change_by_site_rs=ev["site_bills"]["base"]["by_site"],
                   day_total_rs={c: ev["site_bills"][c]["total"] for c in CASES},
                   bess_excluded="BESS-1 is a utility asset, not a customer: its Stage 11C retail 'bill_rs' is "
                                 "excluded from every customer account"),
        statement="Customer economic benefit is reported as a distribution; a positive mean never hides the "
                  "homes that lose.")


def discom_section(ev, prj):
    d, a = prj["scenario_day"]["DISCOM"], prj["annualised"]["DISCOM"]
    return dict(scenario_day=dict(net_cost=d["net_cost"], net_benefit={c: -v for c, v in d["net_cost"].items()},
                                  by_category=d["by_category"], procurement_delta=ev["procurement_delta"],
                                  household_revenue_delta=ev["household_revenue_delta"],
                                  site_revenue_delta={c: ev["site_bills"][c]["total"] for c in CASES},
                                  incentives=ev["incentives"]),
                annualised_availability=dict(net_cost=a["net_cost"], by_category=a["by_category"],
                                             daily_equivalent={c: v / 365 for c, v in a["net_cost"].items()},
                                             note="annual costs of availability, never summed with the scenario "
                                                  "day without a break-even statement"),
                network_physical=ev["network"],
                capacity_deferral=CA.assess(None))


def society_section(ev, prj):
    s, a = prj["scenario_day"]["SOCIETY"], prj["annualised"]["SOCIETY"]
    return dict(scenario_day_resource_cost=s, annualised_resource_cost=a, emissions_tco2=ev["emissions"],
                excluded_transfers=["retail bills", "incentives", "capacity payments", "subsidies (VGF)",
                                    "fuel tax", "programme fees"],
                carbon_price="none (owner decision Q6): physical tCO2 only")


def breakeven(ev, prj, spec):
    out = {}
    day_d = -prj["scenario_day"]["DISCOM"]["net_cost"]["base"]
    day_s = -prj["scenario_day"]["SOCIETY"]["net_cost"]["base"]
    ann_d = prj["annualised"]["DISCOM"]["net_cost"]["base"] + prj["annualised"]["BESS_OWNER"]["net_cost"]["base"]
    ann_s = prj["annualised"]["SOCIETY"]["net_cost"]["base"]
    if ann_d > 0 or ann_s > 0:
        out["discom_days_per_year_to_recover_availability_cost"] = AP.breakeven_days(ann_d, day_d)
        out["society_days_per_year_to_recover_resource_cost"] = AP.breakeven_days(ann_s, day_s)
    if ev.get("programme"):
        n = ev["programme"]["devices_total"]
        out["max_affordable_annual_cost_per_device_if_d_days"] = AP.max_affordable_per_unit(
            day_d, n, (30, 60, 120, 365))
    if ev.get("bess"):
        out["bess_wear_cost_of_day_rs"] = ev["bess"]["throughput"]["wear_inr"]
        out["bess_equivalent_full_cycles_day"] = ev["bess"]["throughput"]["efc"]
    out["note"] = "thresholds under stated assumptions, not forecasts of how often such days occur"
    return out


def run_checks(ev, doc, P, internal_arrays, zero_case=False):
    fl = ev["book"].flows
    soc = {c: __import__("suryasetu.econ.flows", fromlist=["x"]).society_ledger(fl, None, c) for c in CASES}
    bills_indep = ev["household_revenue_delta"]["base"] + ev["site_bills"]["base"]["total"]
    checks = [RC.transfer_conservation(fl), RC.society_excludes_transfers(fl, soc),
              RC.revenue_equals_bills(fl, bills_indep), RC.procurement_typed(dict(kind="PROCUREMENT_PRICE")),
              RC.one_valuation_per_basis(fl),
              RC.single_emission_factor([EM.GridEmissions(P, "base").ef])]
    checks += RC.block_energy(ev["block_balance_max_abs_kw"], ev["components"]["unexplained_residual_kwh"])
    if zero_case:
        checks.append(RC.zero_participation(ev["components"]["by_party_kwh"], ev["household_revenue_delta"]["base"]))
    checks.append(RC.bess_not_customer(list(ev["site_bills"]["base"]["by_site"])))
    checks += RC.no_annualisation(fl, AP.gate({})["status"])
    checks += RC.params_valid(P)
    checks.append(RC.energy_label(ev["decomposition"]))
    checks.append(RC.privacy(doc, internal_arrays))
    return checks


def normal_doc(ev, I, P, sc, run_meta, pack_ref, sens=None, variants=None, internal_arrays=()):
    spec = ev["spec"]
    prj = ev["projections"]
    comp = ev["components"]
    c11 = {}
    if spec["scenario"].startswith("C"):
        j = I.c11(spec["scenario"])
        c11 = dict(comfort=j["residential"]["comfort"], ev_ready=f'{j["residential"]["ev_ready"]}/'
                   f'{j["residential"]["ev_total"]}', withdrawn=j["residential"]["withdrawn"],
                   pump_service=j["residential"]["pump_service"],
                   site_services_met={k: v["all_service_constraints_met"]
                                      for k, v in j["sectors"]["outcomes"]["assets"].items()},
                   source=f"results/stage11c_final/{spec['scenario']}.json")
    doc = dict(
        metadata=dict(schema_version=SCHEMA_VERSION, run=run_meta, price_basis=ev["basis"],
                      price=ev["price_view"], internal_only=ev["internal"], parameter_case="base (low/high columns)",
                      temporal_basis="SCENARIO_DAY (2020-06-20) + ANNUALISED_COST (availability)",
                      confidence="LOW-MEDIUM: modelled physics on synthetic city; assumed tariffs and costs"),
        scenario=dict(id=spec["id"], title=spec["title"], source=spec["scenario"]),
        counterfactual=dict(id=spec["counterfactual"]),
        physical=dict(decomposition=ev["decomposition"], components=comp, network=ev["network"], service=c11,
                      emissions=ev["emissions"], energy_balance_max_abs_kw=ev["block_balance_max_abs_kw"]),
        flows=ev["book"].to_json(),
        customer_ledger=customer_section(ev, I, spec),
        discom_ledger=discom_section(ev, prj),
        society_ledger=society_section(ev, prj),
        reconciliation=None,
        appraisal=dict(gate=AP.gate({}), breakeven=breakeven(ev, prj, spec), capacity_deferral=CA.assess(None)),
        sensitivity=sens, variants=variants,
        city_context=pack_ref,
        data_provenance=dict(inputs=[I.source(spec["scenario"]), I.source(spec["counterfactual"])],
                             upstream_status=UPSTREAM_STATUS, parameters="data/catalogue/ECONOMIC_PARAMETERS.csv"),
        limitations=LIMITS_COMMON,
        labels=dict(evidence="MODELLED (physics) / HYPOTHETICAL (programme, incentives)",
                    city=CC.PHRASE, upstream="PROVISIONAL reviewed scenario-level inputs"))
    doc = rnd(doc)
    doc["reconciliation"] = rnd(run_checks(ev, doc, P, internal_arrays, zero_case=spec["id"] == "ZERO"))
    SC.validate(doc)
    return doc


def variant_summary(ev):
    p = ev["projections"]
    return dict(discom_day_net_benefit={c: -v for c, v in p["scenario_day"]["DISCOM"]["net_cost"].items()},
                households_day_net_cost=p["scenario_day"]["CUSTOMER_HOUSEHOLDS"]["net_cost"],
                sites_day_net_cost=p["scenario_day"]["CUSTOMER_SITES"]["net_cost"],
                discom_annualised_cost=p["annualised"]["DISCOM"]["net_cost"],
                households_annualised_cost=p["annualised"]["CUSTOMER_HOUSEHOLDS"]["net_cost"],
                bess_owner_annualised_net_cost=p["annualised"]["BESS_OWNER"]["net_cost"],
                society_annualised_cost=p["annualised"]["SOCIETY"]["net_cost"])


def reliability_doc(ev, run_meta, pack_ref, P):
    fl = ev["book"].flows
    from suryasetu.econ import flows as FL
    soc = {c: FL.society_ledger(fl, None, c) for c in CASES}
    d = ev["physical"]["delta"]
    checks = [RC.transfer_conservation(fl), RC.society_excludes_transfers(fl, soc), RC.one_valuation_per_basis(fl),
              RC.dg_emissions(d["dg_litres"], d["dg_tco2"], P.get("P_EF_DG"))]
    checks += RC.no_annualisation(fl, AP.gate({})["status"])
    prj = ev["projections"]
    doc = dict(
        metadata=dict(schema_version=SCHEMA_VERSION, run=run_meta, price_basis="n/a (outage resilience)",
                      internal_only=False, parameter_case="base (low/high columns)",
                      temporal_basis="SCENARIO_DAY (one outage day); no annual EENS",
                      confidence="LOW: scenario-level outages; Stage 11B not formally accepted"),
        scenario=dict(id=ev["spec"]["id"], title=ev["spec"]["title"],
                      source=f'{ev["spec"]["scenario_case"]}__{ev["spec"]["scenario_method"]}'),
        counterfactual=dict(id=f'{ev["spec"]["counterfactual_case"]}__{ev["spec"]["counterfactual_method"]}'),
        physical=ev["physical"], flows=ev["book"].to_json(),
        customer_ledger=dict(households=prj["scenario_day"]["CUSTOMER_HOUSEHOLDS"],
                             sites=prj["scenario_day"]["CUSTOMER_SITES"],
                             note="household outage damage is a HYPOTHETICAL WTP-based sensitivity"),
        discom_ledger=dict(note="utility repair and crew costs not computed (no data)",
                           scenario_day=prj["scenario_day"]["DISCOM"]),
        society_ledger=dict(scenario_day=prj["scenario_day"]["SOCIETY"], annualised=prj["annualised"]["SOCIETY"],
                            dg_tco2=d["dg_tco2"], non_monetised=ev["non_monetised"]),
        reconciliation=checks, appraisal=dict(gate=AP.gate({}), hypothetical_bess=ev["hypothetical_bess"]),
        sensitivity=dict(household_voll=dict(low=P.param("P_VOLL_HH").low, base=P.param("P_VOLL_HH").base,
                                             high=P.param("P_VOLL_HH").high),
                         diesel_tax=dict(low=P.param("P_DIESEL_TAX").low, base=P.param("P_DIESEL_TAX").base,
                                         high=P.param("P_DIESEL_TAX").high)),
        city_context=pack_ref, data_provenance=dict(upstream_status=UPSTREAM_STATUS),
        limitations=LIMITS_COMMON + ["PROVISIONAL - SCENARIO LEVEL (Stage 11B not formally accepted)",
                                     "non-household ENS and hospital critical unserved energy are not monetised"],
        labels=dict(reliability="PROVISIONAL - SCENARIO LEVEL", city=CC.PHRASE))
    doc = rnd(doc)
    SC.validate(doc)
    return doc


def main(out=ROOT / "results" / "stage11d"):
    t0 = time.time()
    out = Path(out)
    P = ParamSet.load()
    I = EconomicInputs()
    sc = json.loads((ROOT / "cities" / "economic_scenarios.json").read_text(encoding="utf-8"))
    city = json.loads((ROOT / "cities" / "reference_city.json").read_text(encoding="utf-8"))
    c0 = I.export("C1_p00")["household_bills"]
    unm = {k: v["revenue_all_homes_rs"]["counterfactual_unmanaged"] for k, v in c0.items()}
    commit = git("rev-parse", "HEAD")
    run_meta = dict(commit=commit, branch=git("branch", "--show-current"), schema=SCHEMA_VERSION,
                    parameters_sha256=P.sha256, dirty=bool(git("status", "--porcelain", "--", "suryasetu", "tools",
                                                                 "cities", "data/catalogue")))
    iex = T.p_iex(sc["date"])
    internal_arrays = [iex.price]
    # ---- Delhi context pack
    pack, reg = CC.build_pack(I.export("E1_unmanaged"), city)
    pack_ref = dict(phrase=CC.PHRASE, disclaimer=CC.DISCLAIMER, pack="results/stage11d/context/delhi_context.json")
    ctxdir = out / "context"
    ctxdir.mkdir(parents=True, exist_ok=True)
    w = {}

    def wj(path, obj, public=True):
        path.parent.mkdir(parents=True, exist_ok=True)
        if public:
            SC.scan_public(obj, internal_arrays)
        txt = json.dumps(obj, indent=1, sort_keys=True, default=str)
        path.write_text(txt, encoding="utf-8")
        w[str(path.relative_to(out))] = hashlib.sha256(txt.encode()).hexdigest()

    wj(ctxdir / "delhi_context.json", rnd(pack))
    wj(ctxdir / "delhi_data_alignment.json", dict(phrase=CC.PHRASE, rows=pack["data_alignment"]))
    wj(ctxdir / "delhi_source_coverage.json", dict(phrase=CC.PHRASE, smart_meter=pack["smart_meter"],
                                                   sources=pack["source_coverage"]))
    # ---- normal operation
    summary = dict(normal={}, reliability={}, sensitivity={}, breakeven={})
    for s in sc["normal_operation"]:
        spec = spec_full(s, sc, unm)
        for basis in sc["price_bases"]:
            internal = basis in sc["internal_bases"]
            ev = LG.evaluate_normal(spec, I, P, basis)
            variants = None
            if not internal:
                variants = dict(
                    tpddl_tariffs=variant_summary(LG.evaluate_normal(spec, I, P, basis, hh_kind="TPDDL_DOM",
                                                                     ci_kind="TPDDL")),
                    customer_funded_devices=variant_summary(LG.evaluate_normal(spec, I, P, basis, ownership="CUSTOMER"))
                    if spec.get("programme") else None,
                    bess_contracted=variant_summary(LG.evaluate_normal(spec, I, P, basis, bess_route="B"))
                    if spec.get("bess") else None)
            sens = None
            if spec["id"] in ("E4_p60", "E3b", "E4_full_p60") and basis in ("P-TOD", "P-IEX"):
                ix = iex if basis == "P-IEX" else None
                sens = {}
                for metric, better in (("discom_day_benefit", "higher"), ("society_day_benefit", "higher"),
                                       ("availability_cost_annual", "lower")):
                    t_ = SE.oat(spec, I, P, basis, metric, iex=ix)
                    sens[metric] = dict(oat=t_, joint=SE.joint(spec, I, P, basis, metric, t_, better, iex=ix))
                if basis == "P-TOD":
                    sens["spread_required"] = {m: SE.spread_required(spec, I, P, m)
                                               for m in ("discom_day_benefit", "society_day_benefit")}
                sens["consistency_base"] = SE.headline(spec, I, P, basis, ix)
            doc = normal_doc(ev, I, P, sc, run_meta, pack_ref, sens, variants,
                             internal_arrays=() if internal else internal_arrays)
            fn = (out / "internal" if internal else out / "scenarios") / f"{spec['id']}__{basis}.json"
            wj(fn, doc, public=not internal)
            key = f"{spec['id']}__{basis}"
            pr = ev["projections"]
            summary["normal"][key] = dict(
                internal=internal, title=spec["title"], label=ev["decomposition"]["label"],
                net_change_kwh=ev["decomposition"]["net_change_kwh"], shifted_kwh=ev["decomposition"]["shifted_kwh"],
                procurement_delta=ev["procurement_delta"],
                discom_day_net_benefit={c: -v for c, v in pr["scenario_day"]["DISCOM"]["net_cost"].items()},
                society_day_net_benefit={c: -v for c, v in pr["scenario_day"]["SOCIETY"]["net_cost"].items()},
                households_day_bill_change=ev["household_revenue_delta"],
                sites_day_bill_change={c: ev["site_bills"][c]["total"] for c in CASES},
                annualised_discom_cost=pr["annualised"]["DISCOM"]["net_cost"],
                annualised_society_cost=pr["annualised"]["SOCIETY"]["net_cost"],
                grid_tco2=ev["emissions"]["grid_tco2"], checks_ok=all(c["ok"] for c in doc["reconciliation"]),
                breakeven=doc["appraisal"]["breakeven"], variants=variants)
            if sens:
                summary["sensitivity"][key] = sens
    # run-level identity: zero participation (C1_p00 vs E3: residential identical, sites + battery identical)
    zs = spec_full(dict(id="ZERO", title="zero-participation identity", scenario="C1_p00",
                        counterfactual="E3_sites_with_bess", programme=False, bess=False), sc, unm)
    zev = LG.evaluate_normal(zs, I, P, "P-FLAT")
    summary["zero_participation_check"] = RC.zero_participation(zev["components"]["by_party_kwh"],
                                                                zev["household_revenue_delta"]["base"])
    # participation sweep threshold (P-TOD, DISCOM day net benefit minus daily availability cost)
    for basis in ("P-FLAT", "P-TOD"):
        pts = []
        for pid, share in (("E4_p30", 0.3), ("E4_p60", 0.6), ("E4_p90", 0.9)):
            v = summary["normal"][f"{pid}__{basis}"]
            pts.append((share, v["discom_day_net_benefit"]["base"],
                        v["discom_day_net_benefit"]["base"] - v["annualised_discom_cost"]["base"] / 365))
        summary["breakeven"][f"participation__{basis}"] = dict(
            points=[dict(participation=a, discom_day_net_benefit=b, net_of_daily_availability_cost=c)
                    for a, b, c in pts],
            reached=[a for a, b, c in pts if c >= 0],
            note="participation at which the scenario day's DISCOM benefit covers a 1/365 share of the annual "
                 "programme cost; a threshold under assumptions, not a forecast")
    # ---- reliability
    for s in sc["reliability"]:
        ev = LG.evaluate_reliability(s, I, P)
        doc = reliability_doc(ev, run_meta, pack_ref, P)
        wj(out / "scenarios" / f"{s['id']}__reliability.json", doc)
        summary["reliability"][s["id"]] = dict(title=s["title"], delta=rnd(ev["physical"]["delta"]),
                                               scenario=dict(ens_kwh=ev["physical"]["scenario"]["ens_kwh"],
                                                             critical=ev["physical"]["scenario"]["critical"]),
                                               society_day=ev["projections"]["scenario_day"]["SOCIETY"],
                                               checks_ok=all(c["ok"] for c in doc["reconciliation"]))
    # ---- 11G interface (public bases only)
    rows = []
    for k, v in summary["normal"].items():
        if v["internal"]:
            continue
        sid, basis = k.split("__")
        for metric in ("discom_day_net_benefit", "society_day_net_benefit", "households_day_bill_change",
                       "sites_day_bill_change", "procurement_delta", "annualised_discom_cost", "grid_tco2"):
            unit = "tCO2" if metric == "grid_tco2" else "INR/year" if metric.startswith("annualised") else "INR/day"
            rows.append(dict(scenario=sid, price_basis=basis, metric=metric, value=rnd(v[metric]), unit=unit,
                             perspective=metric.split("_")[0], temporal_basis="ANNUALISED_COST" if "annualised" in metric
                             else "SCENARIO_DAY", evidence="MODELLED" if metric != "annualised_discom_cost"
                             else "HYPOTHETICAL",
                             source=f"results/stage11d/scenarios/{k}.json"))
        rows.append(dict(scenario=sid, price_basis=basis, metric="energy_label", value=v["label"], unit="-",
                         perspective="physical", temporal_basis="SCENARIO_DAY", evidence="MODELLED",
                         source=f"results/stage11d/scenarios/{k}.json"))
    for k, v in summary["reliability"].items():
        rows.append(dict(scenario=k, price_basis="n/a", metric="ens_kwh_delta", value=rnd(v["delta"]["ens_kwh"]),
                         unit="kWh", perspective="physical", temporal_basis="SCENARIO_DAY", evidence="MODELLED",
                         label="PROVISIONAL - SCENARIO LEVEL", source=f"results/stage11d/scenarios/{k}__reliability.json"))
    g = dict(schema_version=SCHEMA_VERSION, interface="econ_11g", city=CC.PHRASE, disclaimer=CC.DISCLAIMER,
             public_price_bases=["P-FLAT", "P-TOD"], rows=rows)
    wj(out / "econ_11g.json", g)
    pub = {k: v for k, v in summary["normal"].items() if not v["internal"]}
    wj(out / "reports" / "summary.json", rnd(dict(normal=pub, reliability=summary["reliability"],
                                                 sensitivity={k: v for k, v in summary["sensitivity"].items()
                                                              if "P-IEX" not in k},
                                                 breakeven=summary["breakeven"],
                                                 zero_participation_check=summary["zero_participation_check"],
                                                 context=dict(
                                                     smart_meter=pack["smart_meter"],
                                                     sector=pack["sector_comparison"],
                                                     electricity={k: v for k, v in pack["electricity"].items()
                                                                  if k != "monthly"},
                                                     weather=pack["weather"]["comparison"],
                                                     shape=pack["household_shape_vs_simulation"]))))
    wj(out / "internal" / "summary_internal.json", rnd({k: v for k, v in summary["normal"].items() if v["internal"]}
                                                       | dict(sensitivity={k: v for k, v in summary["sensitivity"].items()
                                                                          if "P-IEX" in k})), public=False)
    canon_hash = canon({k: v for k, v in w.items()})
    man = dict(schema_version=SCHEMA_VERSION, run=run_meta, executed=time.strftime("%Y-%m-%d %H:%M"),
               runtime_s=round(time.time() - t0, 1), parameter_file=dict(path="data/catalogue/ECONOMIC_PARAMETERS.csv",
                                                                       sha256=P.sha256),
               input_files=I.upstream, export_manifest=I.manifest["files"], export_hash_gate=I.manifest["hash_gate"],
               export_run_hash=canon(I.manifest["files"]),
               source_data={sid: CC.verify_local(r) for sid, r in reg.items() if r["local_path"]},
               price_bases=dict(public=["P-FLAT", "P-TOD"], internal=["P-IEX"]),
               licence_flags=dict(iex="INTERNAL ONLY - results/stage11d/internal (gitignored)",
                                  ceew="aggregates only; no per-home records", traffic="metadata only"),
               upstream_acceptance=UPSTREAM_STATUS,
               environment=dict(python=platform.python_version(), numpy=np.__version__, platform=platform.platform()),
               outputs=w, canonical_outputs_hash=canon_hash)
    (out / "manifest.json").write_text(json.dumps(man, indent=1, sort_keys=True, default=str), encoding="utf-8")
    print(json.dumps(dict(outputs=len(w), canonical_outputs_hash=canon_hash, runtime_s=man["runtime_s"])))
    return man


if __name__ == "__main__":
    o = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else ROOT / "results" / "stage11d"
    main(Path(o))
