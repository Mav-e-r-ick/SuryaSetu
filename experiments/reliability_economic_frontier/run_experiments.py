"""
Phases 3-4: experiments A-F of the reliability-constrained economic optimisation.

Run:  python experiments/reliability_economic_frontier/run_experiments.py
Writes (in this folder only): scenario_results.json, comparison.csv, run_log.txt
Nothing under suryasetu/, results/ or docs/ is written. The judge run 2bdbb2a7df23e367 is re-solved and checked
unchanged at the start and at the end.
"""
from __future__ import annotations

import csv
import json
import time
from pathlib import Path

import numpy as np

import relecon as R

HERE = Path(__file__).resolve().parent
LOG = HERE / "run_log.txt"
MARGINS = (100.0, 95.0, 90.0)
FRONTIER_MARGINS = (100.0, 99.75, 99.5, 99.25, 99.1, 99.0, 98.0, 95.0, 90.0)
ERRORS = (-10, -5, -2, -1, 1, 2, 5, 10)
ASSUMED_FEEDER_LIFE_Y = (15, 25, 35)      # ASSUMED for the break-even annuity only (no asset-life input exists)
RATINGS = (90.0, 95.0, 97.5, 100.0, 102.5, 105.0, 107.5, 110.0)
SMOKE = bool(__import__("os").environ.get("RELECON_SMOKE"))
if SMOKE:                                  # quick wiring check only; never used for reported results
    MARGINS, FRONTIER_MARGINS, ERRORS, RATINGS = (100.0, 95.0), (98.0,), (2,), (95.0, 100.0)


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with LOG.open("a") as f:
        f.write(line + "\n")


# ===================================================================================================== helpers
def kpi(rec, strategy, margin, extra=None):
    """One KPI row (brief section E), judged against the TRUE ratings."""
    ev, eco = rec["ev"], rec["eco"]
    fd = ev["assets"]["optimised"]["FDR-01"]
    a, b = eco["basis_A_procurement"], eco["basis_B_market_position"]
    feasible = rec["plan_status"] == "FEASIBLE" if rec["plan_status"] else ev["feasible_at_margin"]
    row = dict(
        strategy=strategy, margin_pct=margin, run_id=rec["run_id"], order=rec["order"],
        plan_status=rec["plan_status"] or ("FEASIBLE" if feasible else "NO FEASIBLE PLAN"),
        feasible_at_margin=bool(ev["feasible_at_margin"]), feasible_at_true_rating=bool(ev["feasible_at_true_rating"]),
        residential_participation_pct=rec["cfg"]["segments"]["residential"]["participation_pct"],
        bess1_availability_pct=rec["cfg"]["segments"]["bess"]["availability_pct"],
        overload_true_kwh=ev["overload_true"]["optimised"]["total_kwh"],
        margin_exceedance_kwh=ev["margin_target"]["optimised"]["total_kwh"],
        fdr01_max_utilisation_pct=fd["max_utilisation_pct"], fdr01_min_headroom_kw=fd["min_headroom_kw"],
        system_max_utilisation_pct=max(v["max_utilisation_pct"] for v in ev["assets"]["optimised"].values()),
        system_min_headroom_pct=min(100 - v["max_utilisation_pct"] for v in ev["assets"]["optimised"].values()),
        shifted_kwh=ev["energy"]["shifted_kwh"], net_energy_kwh=ev["energy"]["net_change_kwh"],
        evening_peak_reduction_kw=ev["energy"]["evening_peak_reduction_kw"],
        evening_peak_reduction_pct=ev["energy"]["evening_peak_reduction_pct"],
        A_procurement_reduction_rs=a["gross_value_rs"], B_market_position_benefit_rs=b["gross_value_rs"],
        rewards_paid_A_rs=a["reward_paid_rs"], rewards_paid_B_rs=b["reward_paid_rs"],
        programme_cost_rs_day_eq=a["residential_programme_rs_day_eq"], transaction_rs=a["transaction_rs"],
        bess1_annualised_rs_day_eq=a["bess_annualised_rs_day_eq"],
        net_value_A_rs_day_eq=a["net_system_value_rs_day_eq"], net_value_B_rs_day_eq=b["net_system_value_rs_day_eq"],
        verified_evening_kwh=eco["verified_evening_kwh"], bill_changes_rs=eco["bill_changes_total_rs"])
    if not row["feasible_at_margin"]:
        row["note"] = ("NO FEASIBLE PLAN at this margin: least-exceedance schedule shown for diagnosis only; not an "
                       "approvable operating plan, so its economics are not an outcome")
    row.update(extra or {})
    return row


def unmanaged_row(rec, margin):
    ev = rec["ev"]
    fd = ev["assets"]["unmanaged"]["FDR-01"]
    return dict(strategy="BASELINE unmanaged (no SuryaSetu)", margin_pct=margin, run_id="-", order=None,
                plan_status="REFERENCE", feasible_at_margin=ev["margin_target"]["unmanaged"]["total_kwh"] <= 1e-3,
                feasible_at_true_rating=ev["overload_true"]["unmanaged"]["total_kwh"] <= 1e-3,
                residential_participation_pct=0.0, bess1_availability_pct=0.0,
                overload_true_kwh=ev["overload_true"]["unmanaged"]["total_kwh"],
                margin_exceedance_kwh=ev["margin_target"]["unmanaged"]["total_kwh"],
                fdr01_max_utilisation_pct=fd["max_utilisation_pct"], fdr01_min_headroom_kw=fd["min_headroom_kw"],
                system_max_utilisation_pct=max(v["max_utilisation_pct"] for v in ev["assets"]["unmanaged"].values()),
                system_min_headroom_pct=min(100 - v["max_utilisation_pct"] for v in ev["assets"]["unmanaged"].values()),
                shifted_kwh=0.0, net_energy_kwh=0.0, evening_peak_reduction_kw=0.0, evening_peak_reduction_pct=0.0,
                A_procurement_reduction_rs=0.0, B_market_position_benefit_rs=0.0, rewards_paid_A_rs=0.0,
                rewards_paid_B_rs=0.0, programme_cost_rs_day_eq=0.0, transaction_rs=0.0, bess1_annualised_rs_day_eq=0.0,
                net_value_A_rs_day_eq=0.0, net_value_B_rs_day_eq=0.0, verified_evening_kwh=0.0, bill_changes_rs=0.0)


def residual(rec, margin):
    """Shortfall below the margin target on FDR-01 after flexibility's best effort (what another resource must do)."""
    L = rec["ev"]["assets"]["optimised"]["FDR-01"]["limit_kw"]
    T = L * margin / 100.0
    f = np.abs(np.asarray(rec["raw"]["res"]["flows"]["FDR-01"], float))
    ex = np.clip(f - T, 0, None)
    return f, T, ex


def size_downstream_bess(rec, margin, price, P):
    """HYPOTHETICAL battery below FDR-01 (no validated site exists): sequential sizing on the residual after flexibility.
    Same technical parameters as BESS-1 (eff 0.95 each way, SoC 10-90 %, C-rate 250/600). Charging is placed in the
    cheapest intervals that have headroom below the target, so the battery never creates a new exceedance."""
    from suryasetu.econ import bess as BS
    f, T, ex = residual(rec, margin)
    if ex.sum() * R.DT_H <= 1e-3:                         # same 0.001 tolerance as the plan checks
        return dict(needed=False)
    eff, dod, c_rate = 0.95, 0.80, 250.0 / 600.0
    p_kw = float(ex.max())
    e_dis = float(ex.sum() * R.DT_H)                       # energy delivered at the terminals
    e_nom = max(e_dis / eff / dod, p_kw / c_rate)
    e_charge = e_dis / eff / eff
    head = np.clip(T - f, 0, None)
    head[ex > 0] = 0
    order = np.argsort(np.asarray(price, float))
    ch = np.zeros(96)
    need = e_charge
    for t in order:
        if need <= 1e-9:
            break
        q = min(head[t], p_kw, need / R.DT_H)
        ch[t] = q
        need -= q * R.DT_H
    feasible = need <= 1e-6
    new = f - ex + ch
    value_a = float(((ex - ch) * np.asarray(price, float)).sum() * R.DT_H)
    cost = BS.route_a(P, e_nom)
    contract = BS.route_b(P, p_kw)
    return dict(needed=True, label="HYPOTHETICAL - NOT VALIDATED (no site, LV/11 kV connection, protection or space study "
                                   "in the repository)",
                location="below FDR-01 (any point on BR-01/BR-02 above the DTs: FDR-01 is on its path to SS-1)",
                power_kw=p_kw, discharge_kwh=e_dis, nominal_kwh=e_nom, charge_kwh=e_charge,
                recharge_fits_in_headroom=bool(feasible), max_fdr01_after_kw=float(new.max()), target_kw=T,
                procurement_value_A_rs=value_a,
                ownership_route_a_rs_day_eq={c: cost[c]["daily_equivalent_inr"] for c in ("low", "base", "high")},
                capacity_contract_route_b_rs_day_eq={c: contract[c]["daily_equivalent_inr"] for c in ("low", "base", "high")},
                method="sequential sizing: flexibility first minimises the exceedance (production LP); the battery covers "
                       "the residual. Discharge energy is the minimum any resource below FDR-01 must supply given that "
                       "schedule; power may be reducible by co-optimisation (NOT COMPUTED - needs an engine change).")


def hb_row(r, hb, L):
    """KPI row for best-effort flexibility (100 % homes) plus the HYPOTHETICAL battery below FDR-01. The battery's
    energy losses and procurement value (basis A) are added; basis B is NOT COMPUTED for the combination."""
    r = dict(r, strategy="FLEX(100%)+HYPOTHETICAL BESS below FDR-01", plan_status="CONDITIONAL (hypothetical battery)",
             feasible_at_margin=bool(hb["recharge_fits_in_headroom"]), feasible_at_true_rating=True,
             overload_true_kwh=0.0, margin_exceedance_kwh=0.0,
             fdr01_max_utilisation_pct=100 * hb["max_fdr01_after_kw"] / L, fdr01_min_headroom_kw=L - hb["max_fdr01_after_kw"],
             net_energy_kwh=r["net_energy_kwh"] + hb["charge_kwh"] - hb["discharge_kwh"],
             A_procurement_reduction_rs=r["A_procurement_reduction_rs"] + hb["procurement_value_A_rs"],
             B_market_position_benefit_rs=None, rewards_paid_B_rs=None,
             hypothetical_bess_rs_day_eq=hb["ownership_route_a_rs_day_eq"]["base"],
             net_value_A_rs_day_eq=r["net_value_A_rs_day_eq"] + hb["procurement_value_A_rs"]
             - hb["ownership_route_a_rs_day_eq"]["base"], net_value_B_rs_day_eq=None,
             note="hypothetical battery (route A base cost); flexibility part is the NO FEASIBLE PLAN best-effort schedule, "
                  "made feasible by the battery; basis B NOT COMPUTED for the combination")
    return r


def reinforcement(peak_kw, margin, alt_rs_day, P):
    """Break-even for raising the FDR-01 rating so that peak_kw <= margin x new rating. No cost quotation exists:
    returns the annualised cost (and capex per kW under ASSUMED lives at the repository's 11 % DISCOM rate) at which
    reinforcement equals the alternative's daily cost."""
    from suryasetu.econ import appraisal as AP
    L = 265.2
    need = peak_kw / (margin / 100.0)
    add = max(0.0, need - L)
    out = dict(required_rating_kw=need, added_capacity_kw=add, added_pct=100 * add / L,
               cost="NOT AVAILABLE: no reinforcement quotation, rating-upgrade option or asset-life input in the repository",
               break_even_vs_rs_day_eq=alt_rs_day)
    if add > 1e-6 and alt_rs_day is not None:
        annual = alt_rs_day * 365.0
        rate = P.get("P_DISC_DISCOM", "DISCOUNT_RATE")
        out["break_even_annual_cost_rs"] = annual
        out["break_even_annual_cost_rs_per_added_kw"] = annual / add
        out["break_even_capex_rs_per_added_kw"] = {
            f"{n}y": annual / add / (rate / (1 - (1 + rate) ** -n)) for n in ASSUMED_FEEDER_LIFE_Y}
        out["annuity_basis"] = f"rate {rate:.2%} (repository DISCOM discount rate); lives {ASSUMED_FEEDER_LIFE_Y} y ASSUMED"
    return out


# ===================================================================================================== experiments
def main():
    LOG.write_text("")
    t0 = time.time()
    run = R.Runner(log=log)
    ctx = run.ctx
    judge = R.judge_cfg()
    assert R.EN.config_hash(judge) == R.JUDGE_RUN_ID
    J = run.solve(judge)
    judge_fdr = np.abs(np.asarray(J["raw"]["res"]["flows"]["FDR-01"], float)).copy()
    out = dict(generated=time.strftime("%Y-%m-%d %H:%M:%S"), judge_run_id=J["run_id"])
    rows = []
    price = ctx.prices["P-DAM"]
    L = ctx.lims["FDR-01"]

    # ---------------------------------------------------------------------------------------------- orders (D)
    log("D: enrolment orders")
    orders = enrolment_orders(ctx, price, J["raw"]["base"]["flows"]["FDR-01"])
    out["D_orders"] = {k: dict(definition=v["definition"], first_10=(v["order"] or list(ctx.home_order))[:10]) for k, v in orders.items()}

    # ---------------------------------------------------------------------------------------------- A + C
    log("A/C: margins x strategies")
    strat = {}
    A = {}
    for m in MARGINS:
        log(f" margin {m}")
        res = {}
        base_rec = run.solve(R.with_(judge, margin_pct=m, name=f"relecon hybrid m{m:g}"))
        rows.append(unmanaged_row(base_rec, m))
        # flexibility thresholds (households + C&I; with and without BESS-1 - BESS-1 cannot reach FDR-01)
        thr_flex = run.threshold(R.with_(judge, margin_pct=m, bess=0))
        thr_hyb = run.threshold(R.with_(judge, margin_pct=m))
        p_flex = thr_flex if thr_flex is not None else 100
        p_hyb = thr_hyb if thr_hyb is not None else 100
        mv_flex_100 = run.min_violation(R.with_(judge, margin_pct=m, bess=0, res_pct=100))
        flex = run.solve(R.with_(judge, margin_pct=m, bess=0, res_pct=p_flex, name=f"relecon flex m{m:g} p{p_flex}"))
        hyb = run.solve(R.with_(judge, margin_pct=m, res_pct=p_hyb, name=f"relecon hybrid m{m:g} p{p_hyb}"))
        bes = run.solve(R.with_(judge, margin_pct=m, res_pct=0, facilities=0, decisions=False,
                                name=f"relecon bess-only m{m:g}"))
        resonly = run.solve(R.with_(judge, margin_pct=m, bess=0, facilities=0, res_pct=p_flex,
                                    name=f"relecon households-only m{m:g} p{p_flex}"))
        cionly = run.solve(R.with_(judge, margin_pct=m, bess=0, res_pct=0, decisions=False,
                                   name=f"relecon C&I-only m{m:g}"))
        for k, rec in (("FLEX", flex), ("HYBRID", hyb), ("BESS1_ONLY", bes), ("HOUSEHOLDS_ONLY", resonly),
                       ("C&I_ONLY", cionly)):
            res[k] = rec
            rows.append(kpi(rec, k, m))
        # hypothetical downstream battery on the residual of the best flexibility schedule (100 % households)
        flex100 = run.solve(R.with_(judge, margin_pct=m, bess=0, res_pct=100, name=f"relecon flex m{m:g} p100"))
        hb = size_downstream_bess(flex100 if thr_flex is None else flex, m, price, ctx.P)
        # reinforcement: (i) alone, (ii) on top of best-effort flexibility
        unm_peak = float(np.abs(np.asarray(base_rec["raw"]["base"]["flows"]["FDR-01"], float)).max())
        flex_peak = float(np.abs(np.asarray(flex100["raw"]["res"]["flows"]["FDR-01"], float)).max())
        alt = None
        if hb.get("needed"):
            alt = hb["ownership_route_a_rs_day_eq"]["base"]
        elif thr_flex is not None:
            alt = -min(0.0, kpi(flex, "FLEX", m)["net_value_A_rs_day_eq"]) or None
        reinf = dict(alone=reinforcement(unm_peak, m, alt, ctx.P),
                     with_flexibility_100pct=reinforcement(flex_peak, m, alt, ctx.P))
        new_bottlenecks = {}
        for k in ("FLEX", "HYBRID"):
            un, op = res[k]["ev"]["assets"]["unmanaged"], res[k]["ev"]["assets"]["optimised"]
            new_bottlenecks[k] = sorted(a for a in op if op[a]["peak_kw"] >= op[a]["target_kw"] - 0.1
                                        and un[a]["peak_kw"] < un[a]["target_kw"] - 0.1)
        A[m] = dict(
            target_fdr01_kw=L * m / 100, threshold_participation_flex_pct=thr_flex,
            threshold_participation_hybrid_pct=thr_hyb,
            feasible_with_existing_resources=thr_flex is not None,
            min_exceedance_at_100pct_households_kwh=mv_flex_100,
            flexibility_required=dict(
                residual_after_all_households_kwh=mv_flex_100,
                residual_worst_kw=float(residual(flex100, m)[2].max()),
                note="energy that a resource BELOW FDR-01 would have to remove; no customer above FDR-01 can help"),
            who_provides_fdr01_relief={s: v["contribution"]["FDR-01"] for s, v in res["HYBRID"]["ev"]["segments"].items()},
            new_bottlenecks=new_bottlenecks,
            true_rating_overload_of_best_effort_kwh=flex100["ev"]["overload_true"]["optimised"]["total_kwh"],
            hypothetical_downstream_bess=hb, reinforcement=reinf)
        if hb.get("needed"):
            rows.append(hb_row(kpi(flex100, "FLEX(100%)+HYPOTHETICAL BESS below FDR-01", m), hb, L))
        rows.append(dict(strategy="REINFORCEMENT only (FDR-01 rating raised)", margin_pct=m, run_id="-",
                         plan_status="CONDITIONAL (cost unknown)", feasible_at_margin=True, feasible_at_true_rating=True,
                         overload_true_kwh=0.0, margin_exceedance_kwh=0.0,
                         required_rating_kw=reinf["alone"]["required_rating_kw"],
                         added_capacity_kw=reinf["alone"]["added_capacity_kw"],
                         net_value_A_rs_day_eq=None, net_value_B_rs_day_eq=None,
                         note="cost NOT AVAILABLE; see break-even"))
        strat[m] = {k: v["run_id"] for k, v in res.items()}
    out["A_margins"] = A
    out["C_strategy_runs"] = strat

    # ---------------------------------------------------------------------------------------------- frontier margins
    log("A/F: intermediate margins (frontier)")
    F = []
    best_order_name = None
    D = {}
    log("D: thresholds per enrolment order (100 % margin, flexibility without BESS-1)")
    for name, o in orders.items():
        if SMOKE and name.startswith("random") and name != "random_seed1001":
            continue
        thr = run.threshold(R.with_(judge, bess=0), order=o["order"])
        rec = run.solve(R.with_(judge, bess=0, res_pct=thr, name=f"relecon order {name} p{thr}"), order=o["order"]) \
            if thr is not None else None
        D[name] = dict(threshold_pct=thr, run=None if rec is None else kpi(rec, f"FLEX order={name}", 100.0),
                       enrolled_homes=None if thr is None else int(round(thr / 100 * len(ctx.home_order))),
                       programme_detail=None if rec is None else programme_detail(ctx, rec["cfg"], o["order"]),
                       non_delivery=None if rec is None else {k: v for k, v in rec["eco"]["non_delivery"].items()
                                                              if k in ("R100", "R75", "R50", "DECLINE", "ACCEPT_FAIL")})
        if rec is not None:
            rows.append(D[name]["run"])
        log(f"  order {name}: threshold {thr}")
    targeted = {k: v for k, v in D.items() if not k.startswith("random") and v["threshold_pct"] is not None}
    best_order_name = min(targeted, key=lambda k: (targeted[k]["threshold_pct"],
                                                   -(targeted[k]["run"]["net_value_A_rs_day_eq"] or -1e18)))
    out["D_enrolment"] = D
    out["D_best_targeted_order"] = best_order_name
    # residential viability: programme-cost reduction needed
    out["D_residential_viability"] = residential_viability(run, judge, orders, D)

    for m in FRONTIER_MARGINS:
        for oname in ("default", best_order_name):
            o = orders[oname]["order"]
            for bess in (0, 100):
                thr = run.threshold(R.with_(judge, margin_pct=m, bess=bess), order=o)
                pp = thr if thr is not None else 100
                rec = run.solve(R.with_(judge, margin_pct=m, bess=bess, res_pct=pp,
                                        name=f"relecon frontier m{m:g} {oname} b{bess} p{pp}"), order=o)
                r = kpi(rec, f"{'HYBRID' if bess else 'FLEX'} order={oname}", m, dict(threshold_pct=thr))
                F.append(r)
        log(f"  frontier margin {m} done")
    out["F_points"] = F
    out["F_max_feasible_margin"] = max_feasible_margin(run, judge, orders["default"]["order"])

    # ---------------------------------------------------------------------------------------------- B robustness
    log("B: robustness")
    out["B_robustness"] = robustness(run, judge, J, judge_fdr, F)

    # ---------------------------------------------------------------------------------------------- participation vs rating
    log("A: participation vs FDR-01 rating (rating scaled; all other assets at their rating)")
    pv = []
    for s in RATINGS:
        net = None if s == 100.0 else dict(limit_scale_pct=s, scope="FDR-01")
        row = dict(fdr01_rating_pct=s, fdr01_rating_kw=L * s / 100)
        for oname in ("default", best_order_name):
            o = orders[oname]["order"]

            def mv(p, net=net, o=o):
                c = R.with_(judge, bess=0, res_pct=p)
                if net:
                    c = R.EN.validate(dict(c, network=net))
                return run.min_violation(c, o)
            row[f"threshold_{oname}"] = R.DG.threshold(mv, 0, 100)
        pv.append(row)
        log(f"  rating {s}: {row}")
    out["A_participation_vs_rating"] = pv

    # ---------------------------------------------------------------------------------------------- segment economics
    log("E: segment economics")
    out["E_segments"] = segment_economics(J)

    # ---------------------------------------------------------------------------------------------- judge unchanged
    J2 = R.Runner(ctx=ctx, log=lambda *_: None).solve(judge)
    out["judge_unchanged"] = dict(run_id=J2["run_id"], status=J2["plan_status"],
                                  max_abs_flow_diff_kw=max(float(np.max(np.abs(np.asarray(J2["raw"]["res"]["flows"][a])
                                                                               - np.asarray(J["raw"]["res"]["flows"][a]))))
                                                           for a in ctx.lims),
                                  procurement_reduction_rs=J2["ev"]["procurement"]["reduction_rs"])
    out["rows"] = rows
    out["runtime_s"] = round(time.time() - t0, 1)
    if SMOKE:
        out["SMOKE"] = True
    (HERE / ("smoke_results.json" if SMOKE else "scenario_results.json")).write_text(json.dumps(R.jsonable(out), indent=1))
    if not SMOKE:
        write_csv(rows + F)
    log(f"done in {out['runtime_s']} s; {len(run.cache)} schedules solved")


# ===================================================================================================== D helpers
def programme_detail(ctx, cfg, order):
    with R.OrderedCtx(ctx, order) as c:
        inp = R.EN.scenario_inputs(c, cfg)[0]
        d = R.CM.programme_daily(c.P, inp, bess=False)
    return dict(residential_rs_day_eq=d["residential"], **d["residential_detail"])


def enrolment_orders(ctx, price, base_fdr):
    """Ex-ante home scores from the recorded device profiles (no response probabilities are used or invented).
    base_fdr: the UNMANAGED FDR-01 flow (independent of participation)."""
    p = np.asarray(price, float)
    L = ctx.lims["FDR-01"]
    over = np.abs(np.asarray(base_fdr, float)) > L
    pday = float(p[R.DAY[0]:R.DAY[1]].mean())
    score = {}
    for t, rr in ctx.inp.res.items():
        for d in rr.devices:
            if not d["available"]:
                continue
            k = (t, d["home"])
            s = score.setdefault(k, dict(kw=0.0, net=0.0, eco=0.0))
            b = np.asarray(d["base_kw"], float)
            s["kw"] += float(d["p_max"])
            s["net"] += float(b[over].sum() * R.DT_H)
            s["eco"] += float((b[R.EVE[0]:R.EVE[1]] * (p[R.EVE[0]:R.EVE[1]] - pday)).sum() * R.DT_H)
    homes = list(ctx.home_order)
    missing = [h for h in homes if h not in score]
    assert not missing, f"eligible homes without available devices: {missing[:5]}"
    pos = {h: i for i, h in enumerate(homes)}               # tie-break: the engine's seeded order

    def by(key):
        return sorted(homes, key=lambda h: (-score[h][key], pos[h]))
    rk = {key: {h: i for i, h in enumerate(by(key))} for key in ("net", "eco")}
    combined = sorted(homes, key=lambda h: ((rk["net"][h] + rk["eco"][h]) / 2, pos[h]))
    out = dict(default=dict(order=None, definition="engine's seeded random permutation (seed 4417) - the baseline"))
    for i in range(1, 6):
        perm = np.random.default_rng(1000 + i).permutation(len(homes))
        out[f"random_seed{1000 + i}"] = dict(order=[homes[j] for j in perm],
                                             definition=f"random permutation, numpy default_rng({1000 + i})")
    out["max_flexible_kw"] = dict(order=by("kw"), definition="sum of rated kW of the home's available devices, high first")
    out["network_contribution"] = dict(order=by("net"), definition="device energy (kWh) inside the 16 intervals where the "
                                       "UNMANAGED FDR-01 flow exceeds 265.2 kW, high first")
    out["economic_value"] = dict(order=by("eco"), definition="evening device energy x (interval P-DAM price - mean "
                                 "09:00-17:00 P-DAM price), high first (value of moving it to the solar window)")
    out["combined"] = dict(order=combined, definition="mean of the network and economic ranks")
    return out


def residential_viability(run, judge, orders, D):
    """Residential-only value vs residential costs at each order's threshold: programme-cost reduction needed so that
    the household segment covers its own costs (value - rewards - transaction >= programme)."""
    out = {}
    for name in ("default", "network_contribution", "economic_value", "combined", "max_flexible_kw"):
        thr = D[name]["threshold_pct"]
        if thr is None:
            continue
        o = orders[name]["order"]
        rec = run.solve(R.with_(judge, bess=0, facilities=0, res_pct=thr, name=f"relecon households-only {name} p{thr}"),
                        order=o)
        a, b = rec["eco"]["basis_A_procurement"], rec["eco"]["basis_B_market_position"]
        r = {}
        for basis, x in (("A", a), ("B", b)):
            cover = x["gross_value_rs"] - x["transaction_rs"] - x["reward_requested_rs"]
            prog = x["residential_programme_rs_day_eq"]
            r[basis] = dict(value_rs=x["gross_value_rs"], rewards_requested_rs=x["reward_requested_rs"],
                            transaction_rs=x["transaction_rs"], programme_rs_day_eq=prog,
                            programme_cost_reduction_needed_pct=max(0.0, 100 * (1 - cover / prog)) if prog > 0 else None,
                            programme_cost_reduction_needed_with_zero_rewards_pct=max(
                                0.0, 100 * (1 - (x["gross_value_rs"] - x["transaction_rs"]) / prog)) if prog > 0 else None)
        out[name] = dict(threshold_pct=thr, run_id=rec["run_id"], overload_true_kwh=rec["ev"]["overload_true"]["optimised"]["total_kwh"], **r)
    return out


def max_feasible_margin(run, judge, order):
    """Tightest all-asset margin (0.1 % steps) flexibility can meet at 100 % households (bisection; never relaxed)."""
    lo, hi = 90.0, 100.0
    f = lambda m: run.min_violation(R.with_(judge, margin_pct=m, bess=0, res_pct=100), order)
    if f(hi) > 1e-3:
        return None
    for _ in range(12):
        mid = round((lo + hi) / 2, 2)
        if f(mid) <= 1e-3:
            hi = mid
        else:
            lo = mid
    return dict(max_feasible_margin_pct=hi, infeasible_at_pct=lo, fdr01_target_kw=265.2 * hi / 100,
                headroom_kw=265.2 * (1 - hi / 100))


# ===================================================================================================== B helpers
def robustness(run, judge, J, judge_fdr, F):
    ctx = run.ctx
    L = ctx.lims["FDR-01"]
    hb = R.household_base_fdr01(ctx)
    out = dict(labels="DETERMINISTIC STRESS TESTS (not a forecast-error distribution): historical forecast-error series "
                      "at FDR-01 resolution with their time structure are not stored in the repository, so no "
                      "probability is attached to any multiplier",
               definitions=dict(
                   total="whole FDR-01 net flow x (1+e) (red-team definition, reproduced; scales PV and shifted loads too)",
                   base="non-controllable household base load of DT-01/02/03 x (1+e); devices, PV, facilities unchanged"))
    # mode 1: fixed judge schedule
    m1 = {}
    for e in ERRORS:
        tot = np.clip(judge_fdr * (1 + e / 100) - L, 0, None)
        bas = np.clip(judge_fdr + hb * e / 100 - L, 0, None)
        m1[e] = dict(total_def_overload_kwh=float(tot.sum() * R.DT_H), base_def_overload_kwh=float(bas.sum() * R.DT_H),
                     base_def_worst_kw=float(bas.max()), base_def_intervals=int((bas > R.TOL_KW).sum()))
    out["mode1_fixed_judge_schedule"] = m1
    # mode 2: plans optimised on the central forecast at margin m (margin as the hedge), demand then differs by e
    m2 = {}
    for p in F:
        if not p["strategy"].startswith("FLEX order=default"):
            continue
        rec = next(v for v in run.cache.values() if v["run_id"] == p["run_id"] and v["order"] is None)
        f = np.abs(np.asarray(rec["raw"]["res"]["flows"]["FDR-01"], float))
        m2[p["margin_pct"]] = dict(
            plan_status=p["plan_status"], participation_pct=p["residential_participation_pct"],
            approvable=p["plan_status"] == "FEASIBLE",
            overload_true_kwh_by_error={e: float(np.clip(f + hb * e / 100 - L, 0, None).sum() * R.DT_H) for e in ERRORS})
    out["mode2_margin_hedged_plans"] = m2
    # mode 3: re-optimisation with the updated demand known (perfect intraday update)
    m3 = {}
    for e in ERRORS:
        c = R.demand_ctx(ctx, e)
        unm = run.min_violation(R.with_(judge, res_pct=0, facilities=0, bess=0), ctx=c)
        mv88 = run.min_violation(judge, ctx=c)
        mv100 = run.min_violation(R.with_(judge, res_pct=100), ctx=c)
        thr = R.DG.threshold(lambda pp: run.min_violation(R.with_(judge, res_pct=pp), ctx=c), 0, 100)
        rec = run.solve(R.with_(judge, res_pct=thr, name=f"relecon reopt e{e} p{thr}"), ctx=c, tag=f"e{e}") \
            if thr is not None else None
        m3[e] = dict(unmanaged_overload_kwh=unm, reoptimised_88pct_overload_kwh=mv88,
                     reoptimised_100pct_overload_kwh=mv100, threshold_participation_pct=thr,
                     at_threshold=None if rec is None else dict(
                         run_id=rec["run_id"], plan_status=rec["plan_status"],
                         A_rs=rec["ev"]["procurement"]["reduction_rs"],
                         overload_true_kwh=rec["ev"]["overload_true"]["optimised"]["total_kwh"]))
        log(f"  e={e:+d}%: unmanaged {unm:.1f}, reopt@88 {mv88:.2f}, reopt@100 {mv100:.2f}, threshold {thr}")
    out["mode3_reoptimised"] = m3
    # largest demand rise re-optimisation can absorb at 100 % households (0.1 % steps)
    lo, hi = 0.0, 10.0
    f = lambda e: run.min_violation(R.with_(judge, res_pct=100), ctx=R.demand_ctx(ctx, e))
    if f(hi) <= 1e-3:
        out["mode3_max_absorbable_rise_pct"] = f">= {hi}"
    else:
        for _ in range(10):
            mid = (lo + hi) / 2
            if f(mid) <= 1e-3:
                lo = mid
            else:
                hi = mid
        out["mode3_max_absorbable_rise_pct"] = round(lo, 2)
    return out


# ===================================================================================================== E helpers
def segment_economics(J):
    """Per-segment value (basis A, additive and reconciled to the total) vs the costs that can be attributed.
    Rewards are split by each segment's verified evening reduction. Facility programme cost NOT COMPUTED."""
    raw, ev, eco = J["raw"], J["ev"], J["eco"]
    ver = {}
    for d in R.LG.deltas(raw):
        if d["sector"] == "bess":
            continue
        s = R.SECTOR_SEGMENT.get(d["sector"], d["sector"])
        ver[s] = ver.get(s, 0.0) - float(d["delta"][R.EVE[0]:R.EVE[1]].sum() * R.DT_H)
    tot_ver = sum(ver.values())
    a = eco["basis_A_procurement"]
    out = {}
    for s, v in ev["segments"].items():
        share = ver.get(s, 0.0) / tot_ver if tot_ver > 0 else 0.0
        rew = a["reward_paid_rs"] * share
        tr = a["transaction_rs"] * share
        prog = a["residential_programme_rs_day_eq"] if s == "residential" else (
            a["bess_annualised_rs_day_eq"] if s == "bess" else None)
        out[s] = dict(value_A_rs=v["procurement_value_rs"], evening_reduction_kwh=ver.get(s, 0.0),
                      reward_share_rs=rew, transaction_share_rs=tr,
                      programme_or_ownership_rs_day_eq=prog,
                      net_A_rs_day_eq=v["procurement_value_rs"] - rew - tr - (prog or 0.0),
                      costs_complete=s in ("residential", "bess"),
                      fdr01_relief_kwh=-v["contribution"]["FDR-01"]["energy_change_in_stressed_intervals_kwh"],
                      upstream_of_fdr01=v["contribution"]["FDR-01"]["electrically_upstream"])
    out["_reconciliation"] = dict(sum_value_A_rs=sum(v["value_A_rs"] for k, v in out.items() if not k.startswith("_")),
                                  total_A_rs=ev["procurement"]["reduction_rs"])
    return out


def write_csv(rows):
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    with (HERE / "comparison.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in R.jsonable(r).items()})


# ===================================================================================================== supplement
def supplement():
    """Second pass (python run_experiments.py --supplement): adds three derived results to scenario_results.json.
    1 fixed-schedule exposure of the TARGETED-order plans (mode 2 for the best targeted order)
    2 reinforcement break-even at the 100 % rating: C&I-only + reinforcement vs household flexibility
    3 BESS-1 as a sunk asset: incremental operating value of HYBRID over FLEX net of throughput wear"""
    path = HERE / "scenario_results.json"
    S = json.loads(path.read_text())
    run = R.Runner(log=log)
    ctx = run.ctx
    judge = R.judge_cfg()
    J = run.solve(judge, economics_too=False)
    orders = enrolment_orders(ctx, ctx.prices["P-DAM"], J["raw"]["base"]["flows"]["FDR-01"])
    best = S["D_best_targeted_order"]
    hb = R.household_base_fdr01(ctx)
    L = ctx.lims["FDR-01"]
    m2 = {}
    for p in S["F_points"]:
        if p["strategy"] != f"FLEX order={best}" or p["plan_status"] != "FEASIBLE":
            continue
        rec = run.solve(R.with_(judge, margin_pct=p["margin_pct"], bess=0, res_pct=p["residential_participation_pct"],
                                name=f"relecon frontier m{p['margin_pct']:g} {best} b0 p{p['residential_participation_pct']:g}"),
                        order=orders[best]["order"], economics_too=False)
        assert rec["run_id"] == p["run_id"], "supplement must re-solve the same plan"
        f = np.abs(np.asarray(rec["raw"]["res"]["flows"]["FDR-01"], float))
        m2[p["margin_pct"]] = dict(participation_pct=p["residential_participation_pct"], run_id=p["run_id"],
                                   overload_true_kwh_by_error={e: float(np.clip(f + hb * e / 100 - L, 0, None).sum()
                                                                        * R.DT_H) for e in ERRORS})
    rows = {(r["strategy"], r["margin_pct"]): r for r in S["rows"]}
    ci = rows[("C&I_ONLY", 100.0)]
    flex = rows[("FLEX", 100.0)]
    tgt = rows[(f"FLEX order={best}", 100.0)]
    unm_peak = float(np.abs(np.asarray(J["raw"]["base"]["flows"]["FDR-01"], float)).max())
    rb = {}
    for name, r in (("vs_FLEX_random_order", flex), (f"vs_FLEX_{best}", tgt)):
        for basis in ("A", "B"):
            gap = ci[f"net_value_{basis}_rs_day_eq"] - r[f"net_value_{basis}_rs_day_eq"]
            rb[f"{name}_{basis}"] = dict(reinforcement(unm_peak, 100.0, gap, ctx.P), net_value_gap_rs_day_eq=gap,
                                         meaning="C&I flexibility + FDR-01 reinforcement beats household flexibility "
                                                 "only if reinforcement costs less than this (annualised)")
    hyb = rows[("HYBRID", 100.0)]
    wear = next(v for v in run.cache.values() if v["run_id"] == J["run_id"])["engine"]["economics"]["bess_throughput_wear_rs"]
    sunk = dict(incremental_value_A_rs=hyb["A_procurement_reduction_rs"] - flex["A_procurement_reduction_rs"],
                incremental_value_B_rs=hyb["B_market_position_benefit_rs"] - flex["B_market_position_benefit_rs"],
                throughput_wear_rs=wear, ownership_rs_day_eq=hyb["bess1_annualised_rs_day_eq"],
                fdr01_effect_kw=0.0,
                note="if BESS-1 already exists (capital sunk), operating it adds the incremental value minus wear; "
                     "as a new investment its annualised ownership cost applies")
    for i, r in enumerate(S["rows"]):
        if r["strategy"].startswith("FLEX(100%)+HYPOTHETICAL"):
            base_row = rows[("FLEX", r["margin_pct"])]
            assert base_row["residential_participation_pct"] == 100.0
            S["rows"][i] = hb_row(base_row, S["A_margins"][str(r["margin_pct"])]["hypothetical_downstream_bess"], L)
    write_csv(S["rows"] + S["F_points"])
    S["SUPPLEMENT"] = dict(mode2_targeted_plans=m2, reinforcement_break_even_100pct=rb, bess1_sunk_view=sunk,
                           generated=time.strftime("%Y-%m-%d %H:%M:%S"))
    path.write_text(json.dumps(R.jsonable(S), indent=1))
    log("supplement written")


if __name__ == "__main__":
    import sys as _s
    if "--supplement" in _s.argv:
        supplement()
    else:
        main()
