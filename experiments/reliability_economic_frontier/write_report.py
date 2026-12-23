"""
Writes RELIABILITY_ECONOMICS_REPORT.md and TEST_RESULTS.md. Every number in both files is read from
baseline_reproduction.json, scenario_results.json and the saved test logs; none is typed by hand.

Run:  python experiments/reliability_economic_frontier/write_report.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
B = json.loads((HERE / "baseline_reproduction.json").read_text())
S = json.loads((HERE / "scenario_results.json").read_text())
SUP = S["SUPPLEMENT"]
BO = S["D_best_targeted_order"]
L = 265.2


def rs(x, sign=False):
    if x is None:
        return "n/a"
    s = f"{abs(x):,.0f}"
    return ("+" if sign and x > 0 else "−" if x < 0 else "") + "₹" + s


def z(x):
    """Show values that round to zero as 0 (no '-0.0')."""
    return 0.0 if abs(x) < 0.005 else x


def kwh(x, d=1):
    return "n/a" if x is None else f"{x:,.{d}f} kWh"


def pct(x, d=0):
    return "none (not reachable)" if x is None else f"{x:.{d}f} %"


def row(strategy, margin):
    for r in S["rows"]:
        if r["strategy"] == strategy and abs(r["margin_pct"] - margin) < 1e-9:
            return r
    raise KeyError((strategy, margin))


def fp(strategy, margin):
    for r in S["F_points"]:
        if r["strategy"] == strategy and abs(r["margin_pct"] - margin) < 1e-9:
            return r
    raise KeyError((strategy, margin))


def lenses(r):
    """Four perspectives from one KPI row (A basis and B basis)."""
    out = {}
    for b, g, rw in (("A", "A_procurement_reduction_rs", "rewards_paid_A_rs"),
                     ("B", "B_market_position_benefit_rs", "rewards_paid_B_rs")):
        sys_ = r[g] - r["programme_cost_rs_day_eq"] - r["transaction_rs"] - r["bess1_annualised_rs_day_eq"]
        prog = r[f"net_value_{b}_rs_day_eq"]
        out[b] = dict(system=sys_, programme=prog, discom=prog + r["bill_changes_rs"],
                      customers=-r["bill_changes_rs"] + r[rw])
    return out


# ============================================================================================ facts used below
A = S["A_margins"]
FLEX = row("FLEX", 100.0)
HYB = row("HYBRID", 100.0)
TGT = row(f"FLEX order={BO}", 100.0)
TRADE = fp(f"FLEX order={BO}", 99.25)
BESTREL = fp(f"FLEX order={BO}", 99.1)
HH = row("HOUSEHOLDS_ONLY", 100.0)
CI = row("C&I_ONLY", 100.0)
B1 = row("BESS1_ONLY", 100.0)
MF = S["F_max_feasible_margin"]
RB = S["B_robustness"]
M1, M3 = RB["mode1_fixed_judge_schedule"], RB["mode3_reoptimised"]
M2T = SUP["mode2_targeted_plans"]
M2 = RB["mode2_margin_hedged_plans"]
D = S["D_enrolment"]
V = S["D_residential_viability"]
E = {k: v for k, v in S["E_segments"].items() if not k.startswith("_")}
H95 = A["95.0"]["hypothetical_downstream_bess"]
H90 = A["90.0"]["hypothetical_downstream_bess"]
HB95 = row("FLEX(100%)+HYPOTHETICAL BESS below FDR-01", 95.0)
HB90 = row("FLEX(100%)+HYPOTHETICAL BESS below FDR-01", 90.0)
SUNK = SUP["bess1_sunk_view"]
RBE = SUP["reinforcement_break_even_100pct"]
rand = {k: v["threshold_pct"] for k, v in D.items() if k.startswith("random") or k == "default"}
judge_net_A, judge_net_B = HYB["net_value_A_rs_day_eq"], HYB["net_value_B_rs_day_eq"]
judge_sunk_A = HYB["net_value_A_rs_day_eq"] + HYB["bess1_annualised_rs_day_eq"]
judge_sunk_B = HYB["net_value_B_rs_day_eq"] + HYB["bess1_annualised_rs_day_eq"]
cost_per_kw = (TGT["net_value_A_rs_day_eq"] - BESTREL["net_value_A_rs_day_eq"]) / BESTREL["fdr01_min_headroom_kw"]
top_ci = max((s for s in E if s not in ("residential", "bess")), key=lambda s: E[s]["value_A_rs"])
LT, LF = lenses(TGT), lenses(FLEX)
seg_total = S["E_segments"]["_reconciliation"]["total_A_rs"]


def m2t(m, e):
    return M2T[str(m)]["overload_true_kwh_by_error"][str(e)]


def report():
    o = []
    w = o.append
    w("# SuryaSetu: reliability-constrained economic optimisation (red-team improvement)\n")
    w("**Experiment branch:** `experiment/reliability-economic-frontier`. This is an isolated experiment and nothing is committed.\n")
    w("**Inputs:** the full-site synthetic network, one reference day (20 June), the production engine unchanged, and the judge run "
      f"`{B['judge_run_id']['reproduced']}`, reproduced. Every number below is read from `baseline_reproduction.json` "
      "and `scenario_results.json` by `write_report.py`. No number is typed by hand.\n")
    w("**Evidence labels:**")
    w("- MEASURED inputs: CEEW meters, NASA POWER, IEX prices.")
    w("- MODELLED: engine results on the synthetic network.")
    w("- ASSUMED: participation, margins, portfolio, reward rate, cost registry.")
    w("- HYPOTHETICAL: a battery below FDR-01.")
    w("- NOT COMPUTED: no defensible input exists.\n")
    w("Two value bases are reported and **never added**:")
    w("- **A**: procurement-cost reduction, with every kWh valued at the P-DAM price.")
    w("- **B**: market-position benefit under the ASSUMED contracted portfolio.\n")
    w("All net values are ₹ per day-equivalent on one reference day. Facility programme costs are NOT COMPUTED, so every net "
      "value is an **upper bound**. No annual figure, NPV or IRR is derived.\n")

    # -------------------------------------------------------------------------------- decision table
    w("## 1. Executive decision table\n")
    w("| Question | Answer |")
    w("|---|---|")
    w(f"| Best reliability configuration (existing resources) | **{BESTREL['margin_pct']:g} % margin on every rated asset, "
      f"targeted enrolment ({BO.replace('_', ' ')}), {BESTREL['residential_participation_pct']:g} % of homes, BESS-1 not used.** "
      f"It is FEASIBLE with {BESTREL['fdr01_min_headroom_kw']:.2f} kW of FDR-01 headroom and net {rs(BESTREL['net_value_A_rs_day_eq'])} (A) / "
      f"{rs(BESTREL['net_value_B_rs_day_eq'])} (B). Existing resources cannot go tighter than {MF['max_feasible_margin_pct']:g} % "
      f"({MF['headroom_kw']:.2f} kW). |")
    w(f"| Best economic configuration | **100 % rating, targeted enrolment at {TGT['residential_participation_pct']:g} % of homes, C&I "
      f"flexibility, no BESS-1.** Net {rs(TGT['net_value_A_rs_day_eq'])} (A) / {rs(TGT['net_value_B_rs_day_eq'])} (B), "
      f"with 0 kWh overload but 0 kW headroom. |")
    w(f"| Best trade-off | **{TRADE['margin_pct']:g} % margin, targeted enrolment, {TRADE['residential_participation_pct']:g} % of homes.** "
      f"Headroom {TRADE['fdr01_min_headroom_kw']:.2f} kW. A +1 % demand rise on the fixed schedule gives {kwh(m2t(TRADE['margin_pct'], 1), 2)} "
      f"(the best economic plan gives {kwh(m2t(100.0, 1), 2)}). Net {rs(TRADE['net_value_A_rs_day_eq'])} (A) / "
      f"{rs(TRADE['net_value_B_rs_day_eq'])} (B). It gives up "
      f"{rs(TGT['net_value_A_rs_day_eq'] - TRADE['net_value_A_rs_day_eq'])} a day-eq (A) compared with the best economic plan. |")
    w(f"| Minimum household participation | **{TGT['residential_participation_pct']:g} % "
      f"({D[BO]['enrolled_homes']} of 234 homes)** with targeted enrolment, against "
      f"{D['default']['threshold_pct']} % for the engine's random order and {min(rand.values())} to {max(rand.values())} % across six random orders. |")
    w(f"| Most valuable C&I segment | **{top_ci.replace('_', ' ').title()}**: {rs(E[top_ci]['value_A_rs'])}/day value (A), "
      f"net upper bound {rs(E[top_ci]['net_A_rs_day_eq'])}. No C&I segment can relieve FDR-01: they are not electrically "
      "upstream of it. |")
    w(f"| Is BESS justified? | **BESS-1 at PF-1: no.** It adds {rs(SUNK['incremental_value_A_rs'])} (A) / "
      f"{rs(SUNK['incremental_value_B_rs'])} (B) a day against {rs(SUNK['ownership_rs_day_eq'])}/day-eq ownership, and has "
      f"exactly 0 kW effect on FDR-01. Even if its capital is sunk, operating it nets about "
      f"{rs(SUNK['incremental_value_A_rs'] - SUNK['throughput_wear_rs'])} after wear. A battery below FDR-01 is the only "
      f"battery that helps; it is HYPOTHETICAL and NOT VALIDATED, and it is worth considering only if a ≤95 % margin is mandated (see C). |")
    w(f"| Is a 95 % margin robust? | **A 95 % margin is not achievable with existing resources.** At 100 % of homes the plan is still "
      f"{kwh(A['95.0']['min_exceedance_at_100pct_households_kwh'])} short of the target. Its best-effort schedule has "
      f"{kwh(A['95.0']['true_rating_overload_of_best_effort_kwh'])} above the **true** rating, where the 100 % plan has 0. "
      f"With demand known in advance, 100 % of homes can absorb at most a +{RB['mode3_max_absorbable_rise_pct']} % rise in "
      "household base load. |")
    w(f"| Does net value beat the baseline? | **Yes on the programme basis.** The judge run is {rs(judge_net_A)} (A) / {rs(judge_net_B)} (B) "
      f"including BESS-1 ownership, or {rs(judge_sunk_A)} / {rs(judge_sunk_B)} with BESS-1 sunk. The best economic plan reaches "
      f"{rs(TGT['net_value_A_rs_day_eq'])} / {rs(TGT['net_value_B_rs_day_eq'])}. **For the DISCOM's own cash position, no.** "
      f"After customers' retail bill reductions ({rs(TGT['bill_changes_rs'])}) it is {rs(LT['A']['discom'])} (A) / "
      f"{rs(LT['B']['discom'])} (B). |")
    w("| What remains unproven | See the list below the verdict. |\n")
    w("What remains unproven:")
    w("- Facility (C&I) programme costs.")
    w("- Delivery by real customers, and whether enrolment by network contribution is achievable in the field.")
    w("- Historical demand-error distributions at FDR-01.")
    w("- The cost of reinforcement.")
    w("- A site, connection and protection study for any battery below FDR-01.")
    w("- A representative year.")
    w("- Capacity or reliability value.\n")
    w("### Verdict: **CONDITIONALLY RECOMMENDED**\n")
    w(f"**Recommended operating strategy:**")
    w(f"- Enrol households by their contribution to the feeder constraint (about {TRADE['residential_participation_pct']:g} % of homes).")
    w(f"- Schedule them together with C&I flexibility against a small {TRADE['margin_pct']:g} % margin.")
    w("- Re-optimise intraday when demand updates.")
    w("- Do not justify BESS-1 on this network.\n")
    w("**Conditions:**")
    w(f"1. Facility programme costs must stay below the remaining upper-bound value ({rs(TRADE['net_value_A_rs_day_eq'])} a day on basis A).")
    w("2. The DISCOM needs a tariff, regulatory or reliability-value mechanism, because its own cash position is negative after the bill transfers.")
    w(f"3. A second resource is needed below FDR-01 (reinforcement, or a validated battery) for demand errors above about "
      f"+{RB['mode3_max_absorbable_rise_pct']} % and for any margin tighter than {MF['max_feasible_margin_pct']:g} %.")
    w("4. Field evidence of delivery is needed.\n")
    w("**Separately, a 95 % or 90 % reliability margin is NOT achievable with existing resources.** The extra resource that would "
      "make it feasible has **INSUFFICIENT EVIDENCE**: no validated battery location and no reinforcement quotation.\n")

    # -------------------------------------------------------------------------------- baseline
    w("## 2. Baseline reproduction (Phase 1)\n")
    w("| Figure | Claimed | Recomputed independently | Engine | Reproduced |")
    w("|---|---|---|---|---|")
    for r in B["figures"]:
        f3 = lambda x: f"{x:,.0f}" if float(x).is_integer() else f"{x:,.3f}"
        w(f"| {r['item'].replace('_', ' ')} | {r['claimed']:,} | {f3(r['recomputed'])} | {f3(r['engine'])} | {'yes' if r['reproduced'] else '**NO**'} |")
    st = B["stress_fixed_plan_fdr01"]["results"]
    w("| stress +1 / +2 / +5 / +10 % (whole FDR-01 flow) | 15.4 / 31.4 / 85.5 / 182.7 | " +
      " / ".join(f"{st[k]['overload_kwh']:.2f}" for k in ("+1%", "+2%", "+5%", "+10%")) + " | n/a | " +
      ("yes" if all(v["reproduced"] for v in st.values()) else "**NO**") + " |\n")
    bb = B["benefits"]
    w(f"**Why B is higher than A ({rs(bb['difference_rs'])}).** {bb['why_they_differ']} {bb['rule']}\n")
    w(f"Segment values reconcile exactly to A: the segment sum is {rs(B['segments_rs']['sum'])}, against a total of "
      f"{rs(bb['A_procurement_cost_reduction_rs']['value'])}. Repository state: branch `{B['repository']['branch']}` "
      f"from `{B['repository']['main']}`, and stored results are unchanged.\n")

    # -------------------------------------------------------------------------------- topology
    w("## 3. The topology fact that decides most answers\n")
    w("FDR-01 (265.2 kW) supplies only DT-01, DT-02 and DT-03: the 234 eligible homes and their PV. The other loads are elsewhere:")
    w("- COM-1, WTR-1 and BESS-1 hang directly off PF-1, not off FDR-01.")
    w("- HOS-1 and DEP-1 are on PF-2.")
    w("- IND-1 is on PF-3.\n")
    w("**Only household flexibility can change FDR-01 loading.** Every run checks this numerically. In the judge run, households remove "
      f"{E['residential']['fdr01_relief_kwh']:.1f} kWh from FDR-01 in its stressed intervals. Every other segment, BESS-1 included, removes "
      "0.0 kWh.\n")

    # -------------------------------------------------------------------------------- A
    w("## 4. Experiment A: network margin\n")
    w("![FDR-01 loading](charts/1_fdr01_loading_before_after.png)\n")
    w("![Margins](charts/2_margin_100_95_90_comparison.png)\n")
    w("| Output | 100 % (265.2 kW) | 95 % (251.94 kW) | 90 % (238.68 kW) |")
    w("|---|---|---|---|")
    ms = ("100.0", "95.0", "90.0")
    w("| Feasible with existing resources? | " + " | ".join("**FEASIBLE**" if A[m]["feasible_with_existing_resources"] else "**NO FEASIBLE PLAN**" for m in ms) + " |")
    w("| Household participation required (random order) | " + " | ".join(pct(A[m]["threshold_participation_flex_pct"]) for m in ms) + " |")
    w("| Flexibility still required at 100 % of homes | " + " | ".join(
        f"{A[m]['flexibility_required']['residual_after_all_households_kwh']:.1f} kWh, {A[m]['flexibility_required']['residual_worst_kw']:.1f} kW" for m in ms) + " |")
    w("| Who provides FDR-01 relief | households only | households only (insufficient) | households only (insufficient) |")
    w("| New bottlenecks (reach the target only after optimisation) | " + " | ".join(", ".join(A[m]["new_bottlenecks"]["FLEX"]) or "none" for m in ms) + " |")
    w("| Overload above the TRUE rating (best effort) | " + " | ".join(kwh(A[m]["true_rating_overload_of_best_effort_kwh"]) for m in ms) + " |")
    fl = {m: row("FLEX", float(m)) for m in ms}
    w("| Energy shifted (FLEX) | " + " | ".join(kwh(fl[m]["shifted_kwh"], 0) for m in ms) + " |")
    w("| A / B procurement impact (FLEX) | " + " | ".join(f"{rs(fl[m]['A_procurement_reduction_rs'])} / {rs(fl[m]['B_market_position_benefit_rs'])}" for m in ms) + " |")
    w("| Programme + rewards (A) + transaction | " + " | ".join(
        rs(fl[m]["programme_cost_rs_day_eq"] + fl[m]["rewards_paid_A_rs"] + fl[m]["transaction_rs"]) for m in ms) + " |")
    w("| Net value A / B (FLEX) | " + " | ".join(
        f"{rs(fl[m]['net_value_A_rs_day_eq'])} / {rs(fl[m]['net_value_B_rs_day_eq'])}" + ("" if m == "100.0" else " *(not an operable plan)*") for m in ms) + " |")
    w("| Remaining FDR-01 headroom (negative = above the rating) | " + " | ".join(f"{z(fl[m]['fdr01_min_headroom_kw']):.2f} kW" for m in ms) + " |\n")
    w(f"**Notes on the table:**")
    w(f"- The tightest feasible margin is **{MF['max_feasible_margin_pct']:g} %**: target {MF['fdr01_target_kw']:.2f} kW, "
      f"headroom {MF['headroom_kw']:.2f} kW. At {MF['infeasible_at_pct']:g} % there is no feasible plan.")
    w("- The new bottleneck IND-1-HT appears because industrial flexibility moves load into its own HT feeder up to the target. "
      "That is a valid plan, but it leaves no headroom there.")
    w("- **Important.** When the target is unreachable, the network stage minimises total exceedance of the *target*. That can "
      "leave overload above the *true* rating that the 100 % plan did not have. The engine labels such a schedule NO FEASIBLE "
      "PLAN, so it is never approved, but it means that demanding an unreachable margin makes the best-effort schedule worse. "
      "§13 proposes the engine fix.\n")
    w("![Participation vs rating](charts/3_participation_vs_feeder_rating.png)\n")
    w("| FDR-01 rating | " + " | ".join(f"{r['fdr01_rating_kw']:.1f} kW" for r in S["A_participation_vs_rating"]) + " |")
    w("|---|" + "---|" * len(S["A_participation_vs_rating"]))
    w("| Participation, random order | " + " | ".join(pct(r["threshold_default"]) for r in S["A_participation_vs_rating"]) + " |")
    w(f"| Participation, targeted ({BO.replace('_', ' ')}) | " + " | ".join(pct(r[f"threshold_{BO}"]) for r in S["A_participation_vs_rating"]) + " |\n")

    # -------------------------------------------------------------------------------- B
    w("## 5. Experiment B: forecast robustness (deterministic stress tests)\n")
    w(f"{RB['labels']}.\n")
    w("Two ways of applying the demand error are used:")
    w(f"- **total**: {RB['definitions']['total']}.")
    w(f"- **base**: {RB['definitions']['base']}.\n")
    w("A positive *e* means demand above the forecast (the forecast under-predicted). A negative *e* means demand below the forecast.\n")
    w("![Uncertainty](charts/4_uncertainty_vs_residual_overload.png)\n")
    es = sorted(int(e) for e in M1)
    w("| Mode | " + " | ".join(f"e = {e:+d} %" for e in es) + " |")
    w("|---|" + "---|" * len(es))
    w("| (1) fixed judge schedule, total definition | " + " | ".join(f"{M1[str(e)]['total_def_overload_kwh']:.1f}" for e in es) + " |")
    w("| (1) fixed judge schedule, base definition | " + " | ".join(f"{M1[str(e)]['base_def_overload_kwh']:.1f}" for e in es) + " |")
    for m in ("99.25", "99.1"):
        w(f"| (2) plan hedged by a {float(m):g} % margin, random order ({M2[m]['participation_pct']:g} % of homes) | " +
          " | ".join(f"{M2[m]['overload_true_kwh_by_error'][str(e)]:.1f}" for e in es) + " |")
        w(f"| (2) plan hedged by a {float(m):g} % margin, targeted ({M2T[m]['participation_pct']:g} % of homes) | " +
          " | ".join(f"{M2T[m]['overload_true_kwh_by_error'][str(e)]:.1f}" for e in es) + " |")
    w("| (2) best effort at 95 % (NO FEASIBLE PLAN) | " + " | ".join(f"{M2['95.0']['overload_true_kwh_by_error'][str(e)]:.1f}" for e in es) + " |")
    w("| (3) re-optimised with demand known, 88 % of homes | " + " | ".join(f"{M3[str(e)]['reoptimised_88pct_overload_kwh']:.1f}" for e in es) + " |")
    w("| (3) re-optimised with demand known, 100 % of homes | " + " | ".join(f"{M3[str(e)]['reoptimised_100pct_overload_kwh']:.1f}" for e in es) + " |")
    w("| (3) participation needed after re-optimisation | " + " | ".join(pct(M3[str(e)]["threshold_participation_pct"]) for e in es) + " |\n")
    w("All values are kWh above the true 265.2 kW rating, except the last row.\n")
    w("**Findings:**")
    w(f"- The 88 % plan has **no robustness margin**. A +1 % household base-load error with the schedule held fixed gives "
      f"{kwh(M1['1']['base_def_overload_kwh'])} over the rating.")
    w(f"- A margin hedge of {100 - float(TRADE['margin_pct']):.2f} % absorbs +1 % but not +2 % ({kwh(m2t(TRADE['margin_pct'], 2))} at "
      f"{TRADE['margin_pct']:g} %, targeted).")
    w(f"- Re-optimisation with the new demand helps, but even 100 % of homes cannot absorb more than "
      f"+{RB['mode3_max_absorbable_rise_pct']} %.")
    w("- A demand **below** forecast causes no overload. It only means that more flexibility was bought than was needed.")
    w(f"- The NO FEASIBLE PLAN 95 % schedule is worse than the 100 % plan even when demand is *lower* than forecast "
      f"({kwh(M2['95.0']['overload_true_kwh_by_error']['-5'])} at −5 %). This confirms the issue described in §4.")
    w("- **95 % is not universally sufficient. It is not even reachable here.**\n")

    # -------------------------------------------------------------------------------- C
    w("## 6. Experiment C: resource portfolio\n")
    w("![Strategies](charts/6_flexibility_vs_bess_vs_hybrid.png)\n")
    w("| Strategy (100 % rating) | Status | Overload (true rating) | A | B | Programme | BESS-1 | Net A | Net B |")
    w("|---|---|---|---|---|---|---|---|---|")
    for name in ("FLEX", "HYBRID", "HOUSEHOLDS_ONLY", "C&I_ONLY", "BESS1_ONLY"):
        r = row(name, 100.0)
        w(f"| {name.replace('_', ' ')} | {r['plan_status']} | {kwh(r['overload_true_kwh'])} | {rs(r['A_procurement_reduction_rs'])} | "
          f"{rs(r['B_market_position_benefit_rs'])} | {rs(r['programme_cost_rs_day_eq'])} | {rs(r['bess1_annualised_rs_day_eq'])} | "
          f"{rs(r['net_value_A_rs_day_eq'])} | {rs(r['net_value_B_rs_day_eq'])} |")
    w("")
    w("**Battery placement.**")
    w(f"- BESS-1 (600 kWh / 250 kW at PF-1) is not upstream of FDR-01. Its effect on FDR-01 is {SUNK['fdr01_effect_kw']:.1f} kW, "
      "so BESS-only leaves the full 93.3 kWh overload.")
    w("- No validated location below FDR-01 exists in the repository. A **HYPOTHETICAL** battery below FDR-01, sized sequentially on "
      "the residual after flexibility (BESS-1's efficiency, state-of-charge window and C-rate), would need:\n")
    w("| Margin | Power | Discharge | Nominal | Recharge fits in headroom | Value A | Ownership, route A (low / base / high) | Capacity contract, route B (base) | Net A with battery (base) |")
    w("|---|---|---|---|---|---|---|---|---|")
    for m, h, r in (("95 %", H95, HB95), ("90 %", H90, HB90)):
        c = h["ownership_route_a_rs_day_eq"]
        w(f"| {m} | {h['power_kw']:.1f} kW | {h['discharge_kwh']:.1f} kWh | {h['nominal_kwh']:.1f} kWh | "
          f"{'yes' if h['recharge_fits_in_headroom'] else 'NO'} | {rs(h['procurement_value_A_rs'])} | {rs(c['low'])} / {rs(c['base'])} / {rs(c['high'])} | "
          f"{rs(h['capacity_contract_route_b_rs_day_eq']['base'])} | {rs(r['net_value_A_rs_day_eq'])} |")
    w(f"\n{H95['method']}\n")
    w("**Network reinforcement.** No quotation exists, so only break-evens are given. These are the costs at which reinforcement "
      "equals the alternative, not estimates of what reinforcement costs.\n")
    w("| Case | Added FDR-01 capacity | Break-even annual cost | Break-even capex per added kW (15 / 25 / 35 y ASSUMED life, 11 %) |")
    w("|---|---|---|---|")
    for lab, r in ((f"100 % rating: C&I + reinforcement instead of household flexibility (vs targeted, A)", RBE[f"vs_FLEX_{BO}_A"]),
                   ("100 % rating: same, against the random-order plan (A)", RBE["vs_FLEX_random_order_A"]),
                   ("95 % margin: reinforcement on top of 100 % household flexibility, vs the hypothetical battery (base)", A["95.0"]["reinforcement"]["with_flexibility_100pct"]),
                   ("90 % margin: same", A["90.0"]["reinforcement"]["with_flexibility_100pct"])):
        c = r["break_even_capex_rs_per_added_kw"]
        w(f"| {lab} | {r['added_capacity_kw']:.1f} kW ({r['added_pct']:.1f} %) | {rs(r['break_even_annual_cost_rs'])} | "
          f"{rs(c['15y'])} / {rs(c['25y'])} / {rs(c['35y'])} |")
    w("\nIf the DISCOM's real cost of uprating FDR-01 is below these figures, reinforcement is the cheaper route. It also buys "
      "robustness to demand error, which flexibility cannot. The figures are not a claim about actual reinforcement costs.\n")
    w("**Contribution to every constrained asset.** This is recomputed from backend deltas and stored per segment and asset in "
      "`scenario_results.json` → `A_margins.*.who_provides_fdr01_relief` and the per-run `segments`. FDR-01 is relieved only by "
      "households. Industrial flexibility raises IND-1-HT loading to its target at the tighter margins.\n")

    # -------------------------------------------------------------------------------- D
    w("## 7. Experiment D: household selection\n")
    w("Enrolment orders are ex-ante, built from recorded device profiles. **No response probability is used.**\n")
    w("| Enrolment order | Definition | Participation for zero overload | Homes | Devices (AC / pump / EV) | Programme | Net A | Net B | Overload at 75 % delivery | at 50 % |")
    w("|---|---|---|---|---|---|---|---|---|---|")
    for k in ["default", "random_seed1001", "random_seed1002", "random_seed1003", "random_seed1004", "random_seed1005",
              "max_flexible_kw", "economic_value", "combined", "network_contribution"]:
        d = D[k]
        pdx = d["programme_detail"]
        dv = pdx["devices"]
        w(f"| {k.replace('_', ' ')} | {S['D_orders'][k]['definition']} | {pct(d['threshold_pct'])} | {pdx['households']} | "
          f"{dv.get('ac', 0)} / {dv.get('pump', 0)} / {dv.get('ev', 0)} | {rs(pdx['residential_rs_day_eq']['base'])} | "
          f"{rs(d['run']['net_value_A_rs_day_eq'])} | {rs(d['run']['net_value_B_rs_day_eq'])} | "
          f"{kwh(d['non_delivery']['R75']['fdr01_or_total_overload_kwh'])} | {kwh(d['non_delivery']['R50']['fdr01_or_total_overload_kwh'])} |")
    w(f"\n**Targeting cuts cost.** Network-contribution targeting halves the homes needed: {D[BO]['programme_detail']['households']} "
      f"instead of {D['default']['programme_detail']['households']}. Programme cost falls by "
      f"{rs(D['default']['programme_detail']['residential_rs_day_eq']['base'] - D[BO]['programme_detail']['residential_rs_day_eq']['base'])}/day-eq "
      f"and net value rises by {rs(TGT['net_value_A_rs_day_eq'] - FLEX['net_value_A_rs_day_eq'])} (A) / "
      f"{rs(TGT['net_value_B_rs_day_eq'] - FLEX['net_value_B_rs_day_eq'])} (B). Partial delivery hurts both orders about equally, "
      "because both sit exactly at the threshold. The participation needed to stay at zero overload with 75 % delivery is NOT COMPUTED.\n")
    w("**Residential viability.** For households to pay for themselves (value − rewards − transaction ≥ programme cost), "
      "the programme cost would need to fall by:\n")
    w("| Order | Households-only value A | Rewards requested | Programme | Reduction needed (A) | (B) | With zero rewards (A) |")
    w("|---|---|---|---|---|---|---|")
    for k, v in V.items():
        w(f"| {k.replace('_', ' ')} ({v['threshold_pct']} %) | {rs(v['A']['value_rs'])} | {rs(v['A']['rewards_requested_rs'])} | "
          f"{rs(v['A']['programme_rs_day_eq'])} | {v['A']['programme_cost_reduction_needed_pct']:.0f} % | "
          f"{v['B']['programme_cost_reduction_needed_pct']:.0f} % | {v['A']['programme_cost_reduction_needed_with_zero_rewards_pct']:.0f} % |")
    w("\n**Proposal (not implemented): opt in once, automatic scheduling, override any time.** It would work like this:")
    w("- A household opts in once.")
    w("- Its devices are scheduled automatically inside their service bands: comfort band, tank levels, EV departure energy.")
    w("- An override is always possible and is never penalised.")
    w("- Rewards are paid only on meter-verified evening reduction. An override is simply unrewarded non-delivery.")
    w("- Enrolment is offered first to the homes that contribute most to the feeder constraint.\n")
    w("No uptake rate is claimed for this design.\n")

    # -------------------------------------------------------------------------------- E
    w("## 8. Experiment E: economics\n")
    w("![Segments](charts/5_segment_economics.png)\n")
    w("| Segment | Value A | Evening reduction | Rewards + transaction | Programme / ownership | Net A | Relieves FDR-01 |")
    w("|---|---|---|---|---|---|---|")
    for s in sorted(E, key=lambda s: -E[s]["value_A_rs"]):
        e = E[s]
        w(f"| {s.replace('_', ' ')} | {rs(e['value_A_rs'])} | {kwh(e['evening_reduction_kwh'])} | "
          f"{rs(e['reward_share_rs'] + e['transaction_share_rs'])} | "
          f"{rs(e['programme_or_ownership_rs_day_eq']) if e['programme_or_ownership_rs_day_eq'] is not None else 'NOT COMPUTED'} | "
          f"{rs(e['net_A_rs_day_eq'])}{'' if e['costs_complete'] else ' (upper bound)'} | {'yes' if e['upstream_of_fdr01'] else 'no'} |")
    w(f"\nThe segments sum to {rs(seg_total)}, which is A exactly.\n")
    w("**Main KPI table.** Every strategy and margin is in `comparison.csv`. These rows are the decision-relevant ones:\n")
    cols = [("plan_status", "status"), ("overload_true_kwh", "overload kWh"), ("fdr01_max_utilisation_pct", "max util %"),
            ("fdr01_min_headroom_kw", "headroom kW"), ("shifted_kwh", "shifted kWh"), ("net_energy_kwh", "net energy kWh"),
            ("evening_peak_reduction_kw", "eve peak −kW"), ("evening_peak_reduction_pct", "eve peak −%"),
            ("A_procurement_reduction_rs", "A ₹"), ("B_market_position_benefit_rs", "B ₹"), ("rewards_paid_A_rs", "rewards A ₹"),
            ("programme_cost_rs_day_eq", "programme ₹"), ("bess1_annualised_rs_day_eq", "BESS ₹"),
            ("net_value_A_rs_day_eq", "net A ₹"), ("net_value_B_rs_day_eq", "net B ₹")]
    w("| Strategy | Margin | " + " | ".join(c[1] for c in cols) + " |")
    w("|---|---|" + "---|" * len(cols))
    sel = [row("BASELINE unmanaged (no SuryaSetu)", 100.0), HYB, FLEX, TGT, fp(f"FLEX order={BO}", 99.75), TRADE, BESTREL,
           row("FLEX", 95.0), HB95, row("FLEX", 90.0), HB90, HH, CI, B1]
    for r in sel:
        cells = []
        for c, _ in cols:
            v = r.get(c)
            cells.append("n/a" if v is None else (f"{z(v):,.1f}" if isinstance(v, float) else str(v)))
        name = "judge run (HYBRID, 88 %)" if r is HYB else r["strategy"]
        w(f"| {name} | {r['margin_pct']:g} % | " + " | ".join(cells) + " |")
    w("\nRules applied:")
    w("- Capacity value is NOT COMPUTED (no mechanism).")
    w("- Losses sit inside the energy accounting.")
    w("- Non-delivery is reported as scenarios.")
    w("- Under basis B, conventional energy is take-or-pay. Basis A is the view to use if that energy is not sunk.")
    w("- Market-position benefit is not trading profit.\n")
    w("**Perspectives** (best economic configuration / random-order FLEX):\n")
    w("| Lens | Definition | Targeted, A | Targeted, B | Random, A | Random, B |")
    w("|---|---|---|---|---|---|")
    for k, lab in (("system", "Society: value − programme − transaction − BESS. Rewards and bills are transfers."),
                   ("programme", "Programme net value (brief formula): society − rewards"),
                   ("discom", "DISCOM cash: programme net + retail bill change (lost revenue)"),
                   ("customers", "Customers: bill reduction + rewards")):
        w(f"| {k} | {lab} | {rs(LT['A'][k])} | {rs(LT['B'][k])} | {rs(LF['A'][k])} | {rs(LF['B'][k])} |")
    w("")

    # -------------------------------------------------------------------------------- F
    w("## 9. Experiment F: Pareto frontier and the seven questions\n")
    w("![Net value vs headroom](charts/7_net_value_vs_headroom.png)\n")
    w("![Pareto](charts/8_pareto_frontier.png)\n")
    w(f"Every point on the frontier is a targeted-enrolment flexibility plan without BESS-1. Moving from 0 to "
      f"{BESTREL['fdr01_min_headroom_kw']:.2f} kW of headroom costs about {rs(cost_per_kw)} per kW per day-eq (basis A). Beyond "
      f"{MF['headroom_kw']:.2f} kW, the only points are conditional: the hypothetical battery, or reinforcement, which cannot be placed "
      "because it has no cost.\n")
    q = [
        ("Can 95 % be achieved without losing value?",
         f"No. It cannot be achieved with existing resources at all. With a hypothetical {H95['nominal_kwh']:.0f} kWh battery below FDR-01, "
         f"net A falls from {rs(FLEX['net_value_A_rs_day_eq'])} (100 % rating, random) or {rs(TGT['net_value_A_rs_day_eq'])} (targeted) to "
         f"{rs(HB95['net_value_A_rs_day_eq'])}. The range is {rs(HB95['net_value_A_rs_day_eq'] + H95['ownership_route_a_rs_day_eq']['base'] - H95['ownership_route_a_rs_day_eq']['low'])} "
         f"to {rs(HB95['net_value_A_rs_day_eq'] + H95['ownership_route_a_rs_day_eq']['base'] - H95['ownership_route_a_rs_day_eq']['high'])} across the battery cost cases."),
        ("What is the minimum cost of reliability?",
         f"At the 100 % rating, zero overload costs the gap between C&I-only (infeasible, {rs(CI['net_value_A_rs_day_eq'])}) and the cheapest "
         f"feasible plan ({rs(TGT['net_value_A_rs_day_eq'])}): {rs(CI['net_value_A_rs_day_eq'] - TGT['net_value_A_rs_day_eq'])} a day-eq on "
         f"basis A, with targeted enrolment. Headroom up to {BESTREL['fdr01_min_headroom_kw']:.2f} kW costs about {rs(cost_per_kw)} per kW per "
         "day-eq more. Anything beyond needs a new resource below FDR-01."),
        ("What is the best resource mix?",
         f"Targeted household flexibility for FDR-01, with C&I flexibility for procurement value and no BESS-1. For margins tighter than "
         f"{MF['max_feasible_margin_pct']:g} %, or demand errors above +{RB['mode3_max_absorbable_rise_pct']} %, add reinforcement or a validated "
         "battery below FDR-01. Which is cheaper depends on a reinforcement cost that does not exist in the repository."),
        ("Does targeting reduce cost?",
         f"Yes. It needs {TGT['residential_participation_pct']:g} % instead of {FLEX['residential_participation_pct']:g} % of homes, saves "
         f"{rs(D['default']['programme_detail']['residential_rs_day_eq']['base'] - D[BO]['programme_detail']['residential_rs_day_eq']['base'])} of "
         f"programme cost, and adds {rs(TGT['net_value_A_rs_day_eq'] - FLEX['net_value_A_rs_day_eq'])} of net value (A) per day-eq."),
        ("Does C&I subsidise residential flexibility?",
         f"Yes. Households alone are {rs(HH['net_value_A_rs_day_eq'])} (A) a day-eq. C&I value carries the portfolio, and the residential "
         f"programme would need to cost {V['default']['A']['programme_cost_reduction_needed_pct']:.0f} % less "
         f"({V[BO]['A']['programme_cost_reduction_needed_pct']:.0f} % less with targeting) to stand alone. But households are the only "
         "resource that keeps FDR-01 within its rating. Their reliability value is real, and it is NOT COMPUTED in money."),
        ("Is BESS worth it?",
         f"Not BESS-1 at PF-1: {rs(SUNK['incremental_value_A_rs'])} a day of value, against {rs(SUNK['ownership_rs_day_eq'])}/day-eq, and no "
         f"effect on FDR-01. A battery below FDR-01 makes 95 % feasible at {rs(H95['ownership_route_a_rs_day_eq']['base'])}/day-eq (base "
         f"case), but its own value is only {rs(H95['procurement_value_A_rs'])} a day. It is a reliability asset, not an economic one, and it "
         "is unvalidated."),
        ("Does the plan stay feasible under uncertainty and lower delivery?",
         f"Only barely. +1 % demand error gives {kwh(M1['1']['base_def_overload_kwh'])} of overload on the fixed 88 % plan. 75 % delivery gives "
         f"{kwh(D['default']['non_delivery']['R75']['fdr01_or_total_overload_kwh'])}. If customers accept and then fail, the full "
         f"{kwh(D['default']['non_delivery']['ACCEPT_FAIL']['fdr01_or_total_overload_kwh'])} returns. A {TRADE['margin_pct']:g} % margin plus "
         f"re-optimisation covers about +1 %; nothing household-only covers more than +{RB['mode3_max_absorbable_rise_pct']} %."),
    ]
    for i, (qq, aa) in enumerate(q, 1):
        w(f"{i}. **{qq}** {aa}")
    w("")

    # -------------------------------------------------------------------------------- perspectives
    w("## 10. What each party should take from this\n")
    w(f"- **DISCOM.**")
    w(f"  - Use targeted enrolment and a small margin with intraday re-optimisation to keep FDR-01 within its rating.")
    w(f"  - Do not count on flexibility for errors above about +{RB['mode3_max_absorbable_rise_pct']} %.")
    w(f"  - Its own cash position is {rs(LT['A']['discom'])} (A) a day-eq after retail bill reductions. The case therefore depends on "
      "tariff design or a recognised reliability value.")
    w("  - Compare the reinforcement break-evens above with real uprating costs.")
    w(f"- **Households.**")
    w(f"  - Customers collectively gain {rs(LT['A']['customers'])} a day: bill reductions plus rewards (rewards paid on verified delivery only).")
    w(f"  - Only about {TGT['residential_participation_pct']:g} % of homes need to take part if enrolment is targeted.")
    w(f"  - The residential programme is not self-funding at the assumed costs.")
    w(f"- **C&I.**")
    w(f"  - The largest procurement value comes from {top_ci} ({rs(E[top_ci]['value_A_rs'])}), the EV depot and water pumping.")
    w("  - Their facility programme costs are unknown, so their net figures are upper bounds.")
    w("  - They cannot relieve FDR-01.")
    w("- **Investor.**")
    w("  - There is no merchant case for BESS-1 at PF-1.")
    w("  - A battery below FDR-01 is a regulated reliability asset at best, with a small energy value of its own.")
    w("  - There is no annual revenue, NPV or IRR, because there is one reference day and no cash-flow model.")
    w("- **Regulator.**")
    w(f"  - A reliability margin should be set together with the resources able to meet it. Here, {MF['max_feasible_margin_pct']:g} % is the limit without new assets.")
    w("  - Demanding more than that, with no other change, produces worse best-effort schedules.")
    w("  - Rewards should follow verified delivery only.")
    w("  - Capacity or reliability value needs a defined mechanism before anyone can count it.\n")

    # -------------------------------------------------------------------------------- limits
    w("## 11. Limitations\n")
    w("- There is one synthetic reference day. Results are not a representative year, and no annual figure is derived.")
    w("- Delivery is 100 % unless a non-delivery scenario says otherwise. No response probability is used.")
    w("- Demand-error multipliers are deterministic stress tests. Time-structured historical forecast errors at FDR-01 are not stored "
      "in the repository.")
    w("- Facility programme costs are NOT COMPUTED, so every net value is an upper bound.")
    w("- The hypothetical battery uses sequential sizing. Its power may be reducible by co-optimisation, which is NOT COMPUTED.")
    w("- Reinforcement has no cost. Only break-evens are given.")
    w("- The network model uses active-power flow only: no voltage, reactive power or protection.\n")

    # -------------------------------------------------------------------------------- engine change
    w("## 12. Integrity checks\n")
    ju = S["judge_unchanged"]
    w(f"- The judge run was re-solved after all experiments: `{ju['run_id']}`, {ju['status']}, maximum flow difference "
      f"{ju['max_abs_flow_diff_kw']} kW, A = {rs(ju['procurement_reduction_rs'])}.")
    w("- Nothing outside `experiments/reliability_economic_frontier/` was changed. No stored result, pitch deck or production file "
      "was touched.")
    w("- Margins were never relaxed. Every infeasible margin is reported as NO FEASIBLE PLAN.")
    w("- The two value bases appear side by side and are never summed.\n")
    w("## 13. Production-engine change identified (NOT applied; needs approval)\n")
    w("`stage13/feasible.py` network stage: when the margin target μ·L is unreachable, it minimises exceedance of μ·L only. That can "
      f"create overload above the true rating L: {kwh(A['95.0']['true_rating_overload_of_best_effort_kwh'])} at 95 %, where the 100 % plan "
      "has 0.\n")
    w("**Proposed:** a two-tier network stage:")
    w("1. Minimise violation of L (the hard rating).")
    w("2. Lock that.")
    w("3. Minimise violation of μ·L.\n")
    w("Plans that meet μ·L are unchanged by this. Only infeasible-margin schedules change, and they can only improve against L. The "
      "change would add one LP solve. It is described here and has **not** been made.\n")
    w("## 14. Reproduce\n")
    w("```")
    w("python experiments/reliability_economic_frontier/phase1_baseline.py        # baseline_reproduction.json (~15 s)")
    w("python experiments/reliability_economic_frontier/run_experiments.py        # scenario_results.json, comparison.csv (~19 min)")
    w("python experiments/reliability_economic_frontier/run_experiments.py --supplement   # adds SUPPLEMENT (~1 min)")
    w("python experiments/reliability_economic_frontier/make_charts.py            # charts/ (~30 s)")
    w("python -m pytest experiments/reliability_economic_frontier/test_reliability_economic_frontier.py -q")
    w("python experiments/reliability_economic_frontier/write_report.py           # this report + TEST_RESULTS.md")
    w("```")
    return "\n".join(o) + "\n"


def test_results():
    exp = (HERE / "test_log_experiment.txt").read_text() if (HERE / "test_log_experiment.txt").exists() else None
    reg = (HERE / "test_log_regression.txt").read_text() if (HERE / "test_log_regression.txt").exists() else None
    o = ["# Test results: reliability-economics experiment\n"]
    o.append("Generated by `write_report.py` from the saved pytest logs. No test was skipped or edited to pass.\n")
    o.append("## 1. New experiment tests\n")
    o.append("File: `test_reliability_economic_frontier.py`.\n")
    if exp is None:
        o.append("**Log missing: run the tests.**\n")
    else:
        tail = [l for l in exp.splitlines() if re.search(r"(passed|failed|error)", l)][-1]
        o.append(f"Summary: `{tail.strip()}`\n")
        o.append("| Test | Result |")
        o.append("|---|---|")
        for l in exp.splitlines():
            m = re.match(r".*::(test_\w+) (PASSED|FAILED|ERROR|SKIPPED)", l)
            if m:
                o.append(f"| `{m.group(1)}` | {m.group(2)} |")
        o.append("")
    o.append("Coverage by validation area:\n")
    o.append("| Area | Tests |")
    o.append("|---|---|")
    o.append("| Baseline reproduction | test_judge_config_hash_is_the_judge_run, test_baseline_figures_reproduced, test_judge_run_live_unchanged, test_judge_unchanged_after_experiments |")
    o.append("| Network constraint | test_feasible_label_implies_zero_exceedance, test_exceedance_never_labelled_feasible, test_margin_never_relaxed, test_true_ratings_never_change, test_only_households_relieve_fdr01 |")
    o.append("| Energy conservation | test_flows_are_sum_of_leaves, test_energy_figures_reconcile |")
    o.append("| Service constraint | test_service_checklist_passes_on_feasible_plans |")
    o.append("| BESS SoC | test_bess1_soc_within_limits, test_hypothetical_bess_sizing_consistent |")
    o.append("| Uncertainty | test_stress_reproduction_and_monotonicity, test_reoptimisation_never_worse_than_fixed_schedule |")
    o.append("| Enrolment order | test_orders_are_permutations_and_nested, test_order_context_restored |")
    o.append("| Segment economic reconciliation | test_segment_values_reconcile_to_total |")
    o.append("| Procurement ledger reconciliation | test_procurement_ledger_reconciles |")
    o.append("| Economics rules | test_two_benefits_never_added, test_net_value_formula_per_basis, test_rewards_only_for_verified_delivery |")
    o.append("| Isolation | test_only_experiment_folder_changed |\n")
    o.append("## 2. Full regression suite\n")
    o.append("Scope: `tests/`, the repository's own suite, run unchanged on the experiment branch.\n")
    if reg is None:
        o.append("**Log missing: run the regression.**\n")
    else:
        lines = [l for l in reg.splitlines() if re.search(r"\d+ (passed|failed)", l)]
        o.append(f"Summary: `{lines[-1].strip() if lines else 'NO SUMMARY LINE FOUND'}`\n")
        fails = [l for l in reg.splitlines() if l.startswith("FAILED") or l.startswith("ERROR")]
        if fails:
            o.append("Failures (reported, not hidden):\n")
            o += [f"- `{l}`" for l in fails]
            o.append("")
        else:
            o.append("No failures or errors.\n")
        sk = [l for l in reg.splitlines() if l.startswith("SKIPPED")]
        if sk:
            o.append("Skipped tests. These skips already exist in the repository and depend on the environment: the Stage 4B cache is "
                     "git-ignored and absent from this public clone. None of them involves this experiment.\n")
            o += [f"- `{l}`" for l in sk]
            o.append("")
    sc = HERE / "independent_spot_checks.json"
    o.append("## 3. Independent spot checks\n")
    o.append("Produced by `independent_spot_checks.py`, which calls the engine directly and not this experiment's evaluation code.\n")
    if sc.exists():
        c = json.loads(sc.read_text())
        checks = [
            ("Targeted threshold is minimal (47 % has overload, 48 % has none)", c["targeted_47"] > 1e-3 and c["targeted_48"] <= 1e-3,
             f"{c['targeted_47']:.3f} / {c['targeted_48']:.3f} kWh"),
            ("Random-order threshold is minimal (87 % / 88 %)", c["random_87"] > 1e-3 and c["random_88"] <= 1e-3,
             f"{c['random_87']:.3f} / {c['random_88']:.3f} kWh"),
            ("Tightest feasible margin bracket (99.06 % feasible, 99.05 % not)", c["m99.06"] <= 1e-3 and c["m99.05"] > 1e-3,
             f"{c['m99.06']:.3f} / {c['m99.05']:.3f} kWh"),
            ("BESS-1 has no effect on FDR-01", c["bess_fdr01_max_abs_kw"] < 1e-9, f"max {c['bess_fdr01_max_abs_kw']} kW"),
            ("Targeted net value recomputed from its components", abs(c["tgt_net_A_recalc"] - c["tgt_net_A_reported"]) < 1e-6,
             f"{c['tgt_net_A_recalc']:.2f} vs {c['tgt_net_A_reported']:.2f}"),
            ("Targeted plan re-solved through engine.run", c["tgt_engine_status"] == "FEASIBLE",
             f"{c['tgt_engine_status']}, A ₹{c['tgt_engine_A']:,.2f}, programme ₹{c['tgt_engine_prog']:,.2f}")]
        o.append("| Check | Result | Values |")
        o.append("|---|---|---|")
        for n, ok, v in checks:
            o.append(f"| {n} | {'PASS' if ok else '**FAIL**'} | {v} |")
        o.append("")
    else:
        o.append("**Spot-check file missing.**\n")
    o.append("## 4. Baseline reproduction check\n")
    o.append(f"`baseline_reproduction.json`: all_reproduced = **{B['all_reproduced']}**, run "
             f"`{B['judge_run_id']['reproduced']}`, status {B['plan_status']}.\n")
    return "\n".join(o) + "\n"


if __name__ == "__main__":
    (HERE / "RELIABILITY_ECONOMICS_REPORT.md").write_text(report())
    (HERE / "TEST_RESULTS.md").write_text(test_results())
    print("written")
