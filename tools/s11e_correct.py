"""
Stage 11E review-condition corrections (S11E-D10, verdict B). Writes ONLY results/stage11e_corrected/; the reviewed
outputs in results/stage11e/ (b0ef67c) are read, hashed and never modified.

  commercial_reconciliation.json  F06/F07: operating / society / DISCOM perspectives without the BESS wear double count
  restoration_reserve.json        F01/F02: TIE-12 and healthy PF-1 excess by block for S0, S6, S8 (BESS-1 charging)
  coordination_conventions.json   F08: network-aware (reported) vs network-blind standalone conventions, S1_head
  loading_margin.json             F09: assets at ~100 % loading proxy in S6
  national_costs.json             F11: conditional national values beside investment and software costs

The few LPs re-solved here (S0, S6, S8 on the default network; seven network-blind standalone sector LPs on S1_head)
reproduce committed cases or add the alternative convention; they do not change any reviewed result.

    python tools/s11e_correct.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from suryasetu.econ import bess as BS                                        # noqa: E402
from suryasetu.econ.params import ParamSet                                   # noqa: E402
from suryasetu.experiments.renewable_flexibility import market_data as MD   # noqa: E402
from suryasetu.experiments.stage11e import DT_H, LABEL                       # noqa: E402
from suryasetu.experiments.stage11e import cityopt as CX                    # noqa: E402
from suryasetu.experiments.stage11e import commercial as CM                 # noqa: E402
from suryasetu.experiments.stage11e import inputs as IN                     # noqa: E402
from suryasetu.experiments.stage11e import network as NW                    # noqa: E402
from suryasetu.experiments.stage11e import schema as SC                     # noqa: E402

SRC = ROOT / "results" / "stage11e"
OUT = ROOT / "results" / "stage11e_corrected"
STATUS = "IMPLEMENTED - REVIEW CONDITIONS ADDRESSED - READY FOR PROJECT-OWNER ACCEPTANCE"
REVIEW = "S11E-D10 independent review of b0ef67c: verdict B - ACCEPT WITH CONDITIONS"
SECTORS = dict(residential=("DT-01", "DT-02", "DT-03"), industrial=("IND-1",), commercial=("COM-1",),
               institutional=("HOS-1",), municipal=("WTR-1",), transport=("DEP-1",), bess=("BESS-1",))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def J(p):
    return json.loads((SRC / p).read_text(encoding="utf-8"))


def hhmm(b):
    return f"{b // 4:02d}:{b % 4 * 15:02d}"


def base_doc(name, sources, logic, **k):
    return dict(experiment="STAGE11E", correction=name, status=STATUS, label=LABEL, review=REVIEW,
                reviewed_commit="b0ef67c", original_outputs={s: sha(SRC / s) for s in sources}, correction_logic=logic,
                temporal_basis="one reference day: load 2020-06-20 (Engine 2); IEX DAM 2025-06-20 (NON-CONTEMPORANEOUS, "
                               "internal; aggregates only); annualised costs as daily equivalents",
                **k)


def commercial():
    cm = J("commercial_results/commercial_results.json")
    prog = cm["programme_daily_equivalent_rs"]
    rows = {}
    for k, v in cm["cases"].items():
        players = J("strategy_comparison/strategies_P-DAM.json")["strategies"][k.split("-")[0]]["players"]
        has_res = any(p in players for p in SECTORS["residential"])
        has_bess = "BESS-1" in players
        bills = v["household_bill_distribution"]["ASSUMED_base"]["total_change_rs"] + \
            sum(x["change_rs"] for x in v["facility_bills"].values())
        p = CM.perspectives(v["procurement_benefit_rs"], v["battery_wear_rs"], bills,
                            prog["residential"]["base"] if has_res else 0.0,
                            prog["bess_1"]["base"] if has_bess else 0.0)
        p["original_net_commercial_rs"] = v["net_commercial_benefit_day_equivalent_rs"]
        p["original_double_counted_wear_rs"] = v["battery_wear_rs"] if has_bess else 0.0
        p["residual_original_vs_corrected_society"] = (p["society_resource_upper_bound_rs_day_eq"] - p[
            "original_net_commercial_rs"]) - p["original_double_counted_wear_rs"]
        p["original_ledgers"] = v["ledgers"]
        rows[k] = p
    s6 = rows["S6-P-DAM"]
    bridge = [("Gross procurement reduction", s6["inputs"]["gross_procurement_reduction_rs"]),
              ("Household and facility retail bill changes (lost DISCOM revenue)", s6["inputs"]["retail_bill_changes_rs"]),
              ("DISCOM after bill changes", s6["discom_after_bill_changes_rs"]),
              ("Residential programme annualised cost", -s6["inputs"]["residential_programme_annualised_rs_day"]),
              ("BESS-1 annualised availability cost", -s6["inputs"]["bess_annualised_availability_rs_day"]),
              ("DISCOM position (upper bound)", s6["discom_position_upper_bound_rs_day_eq"]),
              ("Facility programme costs", "NOT_COMPUTED")]
    soc = [("Gross procurement reduction", s6["inputs"]["gross_procurement_reduction_rs"]),
           ("Residential programme annualised cost", -s6["inputs"]["residential_programme_annualised_rs_day"]),
           ("BESS-1 annualised availability cost", -s6["inputs"]["bess_annualised_availability_rs_day"]),
           ("Society resource-value upper bound", s6["society_resource_upper_bound_rs_day_eq"]),
           ("Facility programme costs", "NOT_COMPUTED")]
    return base_doc("F06/F07 commercial perspectives", ["commercial_results/commercial_results.json",
                                                        "strategy_comparison/strategies_P-DAM.json"],
                    "society = gross procurement reduction - annualised residential programme - annualised BESS "
                    "(throughput wear NOT deducted again); discom = gross reduction + retail bill changes - programme "
                    "- annualised BESS; operating = gross reduction - throughput wear",
                    perspectives=rows, s6_discom_bridge=bridge, s6_society_bridge=soc,
                    programme_daily_equivalent_rs=prog, facility_programme_cost="NOT_COMPUTED",
                    perspective_note="three perspectives, not interchangeable; none is commercial profit; every net "
                                     "figure is an upper bound")


def restoration(c):
    net, lims = c["inp"].net, c["lims"]
    tie = net.switching["TIE-12"]
    tie_kw = tie["capacity_kva"] * tie["power_factor"]
    out = {}
    for k, res in c["runs"].items():
        F = res["flows"]
        h, pf1 = F["DT-H1"], F["PF-1"]
        bess = next((x for x in res["comps"] if x["kind"] == "battery" and x.get("charge") is not None), None)
        ch = bess["charge"] if bess else np.zeros(96)
        dis = bess["discharge"] if bess else np.zeros(96)
        over_t = np.clip(h - tie_kw, 0, None)
        over_f = np.clip(pf1 + h - lims["PF-1"], 0, None)
        over_s = np.clip(F["SS-1"] - lims["SS-1"], 0, None)
        hos = {x["name"]: x for x in res["comps"] if x["player"] == "HOS-1"}
        bt = np.flatnonzero(over_t > 1e-6)
        bf = np.flatnonzero(over_f > 1e-6)
        out[k] = dict(dt_h1_peak_kw=float(h.max()), tie_limit_kw=tie_kw, tie_excess_blocks=[hhmm(b) for b in bt],
                      tie_excess_kwh=float(over_t.sum() * DT_H), tie_max_excess_kw=float(over_t.max()),
                      pf1_limit_kw=lims["PF-1"], pf1_plus_dt_h1_peak_kw=float((pf1 + h).max()),
                      pf1_excess_blocks=[hhmm(b) for b in bf], pf1_excess_kwh=float(over_f.sum() * DT_H),
                      pf1_max_excess_kw=float(over_f.max()),
                      bess1_charge_kw_in_pf1_excess_blocks=[float(ch[b]) for b in bf],
                      bess1_net_kw_in_pf1_excess_blocks=[float(ch[b] - dis[b]) for b in bf],
                      ss1_excess_after_transfer_kwh=float(over_s.sum() * DT_H),
                      hospital_flexible_kw_in_tie_excess_blocks={n: [float(v["p"][b]) for b in bt]
                                                                 for n, v in hos.items()},
                      hospital_flexible_unmanaged_kw_in_tie_excess_blocks={n: [float(v["base"][b]) for b in bt]
                                                                           for n, v in hos.items()},
                      feasible=bool(over_t.max() <= 1e-6 and over_f.max() <= 1e-6 and over_s.max() <= 1e-6))
    return base_doc("F01/F02 restoration reserve", ["full_city_optimisation/full_city.json"],
                    "TIE-12 transfer of DT-H1 after a PF-2 fault: tie limit 400 kVA x 0.9; healthy PF-1 headroom = "
                    "990 kW - (PF-1 flow + DT-H1 flow); SS-1 unchanged (load moves within SS-1); checked in every block "
                    "of the day on expected (planned) schedules",
                    cases=out, check_basis="Stage 11E: whole-day envelope on expected schedules (more conservative in "
                                           "time coverage). Stage 11B GridModel: outage-window transfer check. Neither "
                                           "validates switching, protection or field restoration.",
                    statement="The full-city economic schedule is not automatically restoration-feasible. It is feasible "
                              "under normal-operation limits but can reduce emergency hospital transfer capability. No "
                              "Stage 11E resilience or restoration claim is justified from the optimised schedule.",
                    prerequisite=dict(
                        option_a="pre-outage emergency transferable-load reserve: protect TIE-12 capacity, healthy PF-1 "
                                 "headroom, the critical restoration load and an operating margin in every block",
                        option_b="post-fault recourse feasibility: show non-essential loads can be rescheduled or shed "
                                 "within the switching delay and service limits",
                        note="a hospital-only constraint is insufficient (PF-1 headroom also binds); the reviewer's "
                             "post-fault re-dispatch result is not an implemented capability; NOT_IMPLEMENTED - FUTURE "
                             "PREREQUISITE for any pilot or resilience claim"))


def coordination(c):
    inp = IN.build(scenario="S1_head")
    lims = NW.limits_kw(inp.net)
    base = CX.CityProblem(inp, []).solve("unmanaged")[0]
    p = c["price"]
    rows, leaf = {}, {k: v.copy() for k, v in base["leaf"].items()}
    tot = 0.0
    for s, pl in SECTORS.items():
        r = CX.CityProblem(inp, pl, limits=lims, wear_rs_kwh=c["wear"], network=False).solve("cost", price=p)[0]
        wear = sum(float(x["discharge"].sum() * DT_H * c["wear"]) for x in r["comps"] if x["kind"] == "battery"
                   and x.get("discharge") is not None)
        v = float(((base["flows"]["SS-1"] - r["flows"]["SS-1"]) * p).sum() * DT_H) - wear
        rows[s] = v
        tot += v
        for lf in {x["leaf"] for x in r["comps"]}:
            leaf[lf] = r["leaf"][lf]
    F = NW.aggregate(inp.net, leaf)
    chk = NW.check_limits(inp.net, F, lims)
    over = {k: v["overload_kwh"] for k, v in chk.items() if v["status"] == "OVERLOAD"}
    cv = J("coordination_value/coordination_value.json")
    cg = cv["congested_S1_head"]
    st = J("strategy_comparison/strategies_S1_head-P-DAM.json")["strategies"]
    return base_doc("F08 coordination conventions", ["coordination_value/coordination_value.json",
                                                     "strategy_comparison/strategies_S1_head-P-DAM.json"],
                    "coordination value = integrated value - sum of standalone values; two standalone conventions",
                    network_aware_reported=dict(integrated_rs=cg["integrated_rs"],
                                                independent_combined_rs=cg["independent_combined_rs"],
                                                coordination_value_rs=cg["coordination_value_rs"],
                                                independent_combined_overload_kwh=cg["independent_overload_kwh"],
                                                integrated_overload_kwh=cg["integrated_overload_kwh"],
                                                unmanaged_overload_kwh=cg["unmanaged_overload_kwh"],
                                                note="each standalone LP minimises network violation first, so each "
                                                     "bears part of the shared pre-existing overload; standalone "
                                                     "schedules individually retain residual overload (they do not "
                                                     "each respect every limit)"),
                    network_blind_alternative=dict(standalone_rs=rows, sum_rs=tot,
                                                   coordination_value_rs=cg["integrated_rs"] - tot,
                                                   combined_overload_kwh=float(sum(over.values())),
                                                   combined_overloads=over),
                    integrated_s6_overload_kwh=st["S6"]["metrics"]["overload_kwh_total"],
                    statement="The robust finding is physical: independently optimised sector schedules are not jointly "
                              "network-feasible under the congested scenario, while integrated optimisation produces a "
                              "feasible combined schedule. The reported Rs 443/day coordination value is "
                              "convention-dependent because network-aware standalone optimisations each bear part of "
                              "the shared pre-existing overload.",
                    shapley_note="Shapley shares are mathematical attribution under the chosen coalition game, not "
                                 "financial ownership or commercial entitlement; zero interaction on the default "
                                 "network is genuine")


def margin(c):
    F = c["runs"]["S6"]["flows"]
    out = {}
    for a, L in c["lims"].items():
        f = np.abs(F[a])
        if f.max() / L >= 0.999:
            out[a] = dict(peak_kw=float(f.max()), limit_kw=L, loading_proxy_pct=float(f.max() / L * 100),
                          blocks_at_or_above_99_9_pct=int((f / L >= 0.999).sum()))
    return base_doc("F09 loading margin", ["strategy_comparison/strategies_P-DAM.json"],
                    "assets whose S6 loading proxy reaches >= 99.9 % in any block",
                    zero_margin_assets=out,
                    note="zero modelled operating margin; 15-minute average active-power proxy with perfect foresight; "
                         "not a safe operational reserve")


def energy(c):
    res = c["runs"]["S6"]
    by = {}
    for x in res["comps"]:
        key = ("household_" if x["sector"] == "residential" else "facility_") + x["kind"] \
            if x["kind"] != "battery" else "bess_losses"
        if x["kind"] == "battery":
            st = x["store"]
            soc_end = st.s0 + float((st.eff * x["charge"] - x["discharge"] / st.eff_dis).sum() * DT_H)
            v = float((x["charge"].sum() - x["discharge"].sum()) * DT_H) - (soc_end - st.s0)
        else:
            v = float((x["p"] - x["base"]).sum() * DT_H)
        by[key] = by.get(key, 0.0) + v
    tot = float((res["flows"]["SS-1"] - c["runs"]["S0"]["flows"]["SS-1"]).sum() * DT_H)
    ev_two = 0
    n_ev = 0
    for r in c["inp"].res.values():
        for d in r.devices:
            if d["kind"] != "ev":
                continue
            n_ev += 1
            av = (np.asarray(d["params"].get("avail"), float) > 0).astype(int)
            runs = int(((np.roll(av, 1) == 0) & (av == 1)).sum())       # cyclic count of availability windows
            ev_two += runs >= 2
    return base_doc("F13/F14 energy decomposition", ["strategy_comparison/strategies_P-DAM.json"],
                    "S6 minus S0 energy by component class; battery losses = charge - discharge - SoC change",
                    s6_net_change_kwh=tot, by_class_kwh=by, residual_kwh=tot - sum(by.values()),
                    facility_store_note="facility thermal and tank stores are lossless by model construction (draw "
                                        "independent of stored state); not evidence that real facility storage is "
                                        "lossless",
                    household_ev=dict(n=n_ev, with_two_or_more_availability_windows=ev_two,
                                      note="cyclic same-day energy within availability windows; no physical SoC or "
                                           "explicit departure-time state is tracked"))


def national():
    n = J("national_sensitivity/national_scaling.json")
    rows = {}
    for k, v in n["conditional_100k_dt"].items():
        rows[k] = dict(derate=v["derate"], factors=v["factors"], operating_days=v["factors"]["seasonal_days"],
                       theoretical_gw=v["theoretical_gw"], deliverable_coincident_gw=v["deliverable_coincident_gw"],
                       shifted_twh_moved_not_saved=v["shifted_twh_moved_not_saved"],
                       conditional_value_crore_per_year=v["procurement_value_crore_conditional"],
                       investment_crore=v["investment_crore"], software_crore_per_year=v["software_crore_yr"],
                       value_minus_software_crore_per_year=v["procurement_value_crore_conditional"] - v["software_crore_yr"])
    return base_doc("F11 national costs", ["national_sensitivity/national_scaling.json"],
                    "costs copied beside the conditional values (PPT-BCE-01 scaling module: Rs 1,20,000 capex and "
                    "Rs 12,000/yr software per DT x 100,000 DTs)",
                    cases=rows, scope="residential component only; no facility scaling; per-DT evening kW partly "
                                      "reflects removal of the synthetic FDR-01 head overload; all factors ASSUMED; "
                                      "CONDITIONAL illustration, not deployable flexibility")


def setup():
    inp = IN.build()
    lims = NW.limits_kw(inp.net)
    P = ParamSet.load()
    wear = BS.capex_inr(P, 1.0)[1] / (P.get("P_BESS_CYCLES") * 0.8)
    M, _ = MD.load_markets()
    price = M["DAM"].day("2025-06-20")
    base = CX.CityProblem(inp, []).solve("unmanaged")[0]
    s6 = CX.CityProblem(inp, CX.PLAYERS, wear_rs_kwh=wear).solve("cost", price=price)[0]
    s8 = CX.CityProblem(inp, CX.PLAYERS, wear_rs_kwh=wear).solve(
        "cost_peakcap", price=price, peak_cap=float(base["flows"]["SS-1"].max()), peak_asset="SS-1")[0]
    st = J("strategy_comparison/strategies_P-DAM.json")["strategies"]
    for k, r in (("S6", s6), ("S8", s8)):            # reproduction check against the committed (reviewed) case
        ref = st[k]["metrics"]["network"]["SS-1"]["peak_kw"]
        if abs(float(r["flows"]["SS-1"].max()) - ref) > 1e-3:
            raise SystemExit(f"{k} reproduction mismatch: {r['flows']['SS-1'].max()} vs {ref}")
    return dict(inp=inp, lims=lims, wear=wear, price=price, runs=dict(S0=base, S6=s6, S8=s8),
                curves=[M[x].day("2025-06-20") for x in ("DAM", "GDAM", "RTM")])


def main():
    before = {str(p.relative_to(SRC)): sha(p) for p in sorted(SRC.rglob("*")) if p.is_file() and
              "internal" not in p.parts}
    c = setup()
    docs = {"commercial_reconciliation.json": commercial(), "restoration_reserve.json": restoration(c),
            "coordination_conventions.json": coordination(c), "loading_margin.json": margin(c),
            "national_costs.json": national(), "energy_decomposition.json": energy(c)}
    OUT.mkdir(parents=True, exist_ok=True)
    for name, d in docs.items():
        d = SC.round_floats(d)
        SC.scan_public(d, c["curves"])
        (OUT / name).write_text(json.dumps(d, indent=1, sort_keys=True, default=str), encoding="utf-8")
    after = {str(p.relative_to(SRC)): sha(p) for p in sorted(SRC.rglob("*")) if p.is_file() and
             "internal" not in p.parts}
    if before != after:
        raise SystemExit("reviewed results/stage11e changed - aborting")
    man = dict(experiment="STAGE11E", status=STATUS, review=REVIEW, reviewed_commit="b0ef67c",
               reviewed_outputs_unchanged=True, reviewed_output_hashes=before,
               files={n: sha(OUT / n) for n in docs}, generator="tools/s11e_correct.py")
    (OUT / "manifest.json").write_text(json.dumps(man, indent=1, sort_keys=True), encoding="utf-8")
    s6 = docs["commercial_reconciliation.json"]["perspectives"]["S6-P-DAM"]
    r = docs["restoration_reserve.json"]["cases"]
    co = docs["coordination_conventions.json"]["network_blind_alternative"]
    print(json.dumps(dict(operating=s6["operating_benefit_net_of_wear_rs"],
                          society=s6["society_resource_upper_bound_rs_day_eq"],
                          discom=s6["discom_position_upper_bound_rs_day_eq"], bills=s6["inputs"]["retail_bill_changes_rs"],
                          s6_tie=(r["S6"]["tie_excess_blocks"], r["S6"]["tie_excess_kwh"]),
                          s6_pf1=(r["S6"]["pf1_excess_blocks"], r["S6"]["pf1_excess_kwh"], r["S6"]["pf1_max_excess_kw"]),
                          s8_tie=(len(r["S8"]["tie_excess_blocks"]), r["S8"]["tie_excess_kwh"],
                                  r["S8"]["pf1_plus_dt_h1_peak_kw"]),
                          blind=(co["coordination_value_rs"], co["combined_overload_kwh"]),
                          margin={k: v["blocks_at_or_above_99_9_pct"] for k, v in
                                  docs["loading_margin.json"]["zero_margin_assets"].items()}), default=float))


if __name__ == "__main__":
    main()
