"""
Phase 1: reproduce the judge baseline (run 2bdbb2a7df23e367) and recompute every headline figure independently.

Run:  python experiments/reliability_economic_frontier/phase1_baseline.py
Writes experiments/reliability_economic_frontier/baseline_reproduction.json (nothing else is written).
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import numpy as np

import relecon as R

HERE = Path(__file__).resolve().parent
OUT = HERE / "baseline_reproduction.json"

CLAIMED = dict(
    fdr01_limit_kw=265.2, unmanaged_overload_kwh=93.3, optimised_overload_kwh=0.0, participation_pct=88.0,
    intervals_at_limit=23, ss1_evening_peak_unmanaged_kw=1776.0, ss1_evening_peak_optimised_kw=1629.0,
    shifted_kwh=1610.0, evening_removed_kwh=808.0, daytime_added_kwh=977.0, net_change_kwh=1.71,
    procurement_reduction_rs=4073.0, market_position_benefit_rs=4632.0,
    stress_fixed_plan_overload_kwh={"+1%": 15.4, "+2%": 31.4, "+5%": 85.5, "+10%": 182.7})
TOLS = dict(fdr01_limit_kw=0.05, unmanaged_overload_kwh=0.05, optimised_overload_kwh=1e-3, participation_pct=0,
            intervals_at_limit=0, ss1_evening_peak_unmanaged_kw=0.5, ss1_evening_peak_optimised_kw=0.5,
            shifted_kwh=0.5, evening_removed_kwh=0.5, daytime_added_kwh=0.5, net_change_kwh=0.005,
            procurement_reduction_rs=0.5, market_position_benefit_rs=0.5)


def git(*a):
    return subprocess.run(["git", *a], cwd=R.ROOT, capture_output=True, text=True).stdout.strip()


def main():
    t0 = time.time()
    run = R.Runner()
    ctx = run.ctx
    cfg = R.judge_cfg()
    rid = R.EN.config_hash(cfg)
    rec = run.solve(cfg)
    ev, eng, raw = rec["ev"], rec["engine"], rec["raw"]
    L = ctx.lims["FDR-01"]
    f_opt = np.asarray(raw["res"]["flows"]["FDR-01"], float)
    f_base = np.asarray(raw["base"]["flows"]["FDR-01"], float)

    # ---------------------------------------------------------------- independent recomputation
    mine = dict(
        fdr01_limit_kw=L,
        unmanaged_overload_kwh=float(np.clip(f_base - L, 0, None).sum() * R.DT_H),
        optimised_overload_kwh=float(np.clip(f_opt - L, 0, None).sum() * R.DT_H),
        participation_pct=cfg["segments"]["residential"]["participation_pct"],
        intervals_at_limit=int((f_opt / L >= 1 - R.AT_LIMIT_REL).sum()),
        ss1_evening_peak_unmanaged_kw=ev["energy"]["evening_peak_unmanaged_kw"],
        ss1_evening_peak_optimised_kw=ev["energy"]["evening_peak_optimised_kw"],
        shifted_kwh=ev["energy"]["shifted_kwh"], evening_removed_kwh=ev["energy"]["evening_removed_kwh"],
        daytime_added_kwh=ev["energy"]["daytime_added_kwh"], net_change_kwh=ev["energy"]["net_change_kwh"],
        procurement_reduction_rs=ev["procurement"]["reduction_rs"],
        market_position_benefit_rs=rec["eco"]["basis_B_market_position"]["gross_value_rs"])
    # engine's own figures for the same quantities (second, independent path through the production code)
    en = eng["energy"]
    engine_vals = dict(
        fdr01_limit_kw=eng["network"]["assets"]["FDR-01"]["limit_kw"],
        unmanaged_overload_kwh=eng["network"]["assets"]["FDR-01"]["base_overload_kwh"],
        optimised_overload_kwh=eng["network"]["assets"]["FDR-01"]["overload_kwh"],
        participation_pct=eng["config"]["segments"]["residential"]["participation_pct"],
        intervals_at_limit=eng["network"]["assets"]["FDR-01"]["blocks_ge_100"],
        ss1_evening_peak_unmanaged_kw=en["evening_peak_unmanaged_kw"],
        ss1_evening_peak_optimised_kw=en["evening_peak_optimised_kw"],
        shifted_kwh=en["shifted_kwh"], evening_removed_kwh=en["evening_energy_removed_kwh"],
        daytime_added_kwh=en["afternoon_energy_added_kwh"], net_change_kwh=en["net_daily_change_kwh"],
        procurement_reduction_rs=eng["economics"]["modelled_procurement_cost_reduction_rs"],
        market_position_benefit_rs=R.LG.procurement(raw, ctx)["benefit"]["rs"])
    stored = json.loads((R.ROOT / "results/submission/demo_results.json").read_text())
    rows, ok_all = [], True
    for k, claimed in CLAIMED.items():
        if k == "stress_fixed_plan_overload_kwh":
            continue
        tol = TOLS[k]
        disp_tol = max(tol, 0.5 * 10 ** -_decimals(claimed))           # claimed values are rounded for display
        ok = abs(mine[k] - claimed) <= disp_tol + 1e-9 and abs(mine[k] - engine_vals[k]) <= max(tol, 1e-6) + 1e-9
        ok_all &= ok
        rows.append(dict(item=k, claimed=claimed, recomputed=mine[k], engine=engine_vals[k],
                         abs_diff_vs_claim=abs(mine[k] - claimed), abs_diff_vs_engine=abs(mine[k] - engine_vals[k]),
                         reproduced=bool(ok)))

    # ---------------------------------------------------------------- stress: fixed plan x (1+e) on FDR-01
    stress = {}
    for e in (1, 2, 5, 10):
        ex = np.clip(f_opt * (1 + e / 100) - L, 0, None)
        stress[f"+{e}%"] = dict(overload_kwh=float(ex.sum() * R.DT_H), intervals=int((ex > R.TOL_KW).sum()),
                                worst_kw=float(ex.max()), claimed=CLAIMED["stress_fixed_plan_overload_kwh"][f"+{e}%"])
        stress[f"+{e}%"]["reproduced"] = abs(stress[f"+{e}%"]["overload_kwh"] - stress[f"+{e}%"]["claimed"]) <= 0.05
        ok_all &= stress[f"+{e}%"]["reproduced"]

    # ---------------------------------------------------------------- the two benefits: reconcile, never add
    proc = R.LG.procurement(raw, ctx)
    benefits = dict(
        A_procurement_cost_reduction_rs=dict(
            value=mine["procurement_reduction_rs"], definition="sum over 96 intervals of (unmanaged SS-1 import - "
            "optimised SS-1 import) x P-DAM price x 0.25 h: every kWh valued at the run price", label="MODELLED"),
        B_market_position_benefit_rs=dict(
            value=mine["market_position_benefit_rs"], definition="baseline market net cost - optimised market net cost "
            "under the ASSUMED contracted portfolio (take-or-pay conventional block, contracted solar, DAM/G-DAM/RTM)",
            label="MODELLED on an ASSUMED portfolio",
            conventional_change_kwh=proc["benefit"]["conventional_change_kwh"],
            dam_kwh=[proc["markets"]["baseline"]["dam_kwh"], proc["markets"]["case"]["dam_kwh"]],
            gdam_kwh=[proc["markets"]["baseline"]["gdam_kwh"], proc["markets"]["case"]["gdam_kwh"]],
            contracted_re_spilled_kwh=[proc["markets"]["baseline"]["contracted_re_spilled_kwh"],
                                       proc["markets"]["case"]["contracted_re_spilled_kwh"]],
            ledger_reconciles=proc["reconciliation"]["items_reconcile"]),
        why_they_differ=(
            "A values every kWh moved at the DAM price. B prices only the market purchases that change: the +"
            f"{proc['benefit']['conventional_change_kwh']:.0f} kWh of extra conventional energy taken inside the "
            "take-or-pay block costs nothing at the margin, and contracted solar that was spilled is used instead "
            "of bought. B is therefore higher than A only because of the ASSUMED portfolio; it is not trading profit."),
        rule="Two views of the same physical change. They are never added.",
        difference_rs=mine["market_position_benefit_rs"] - mine["procurement_reduction_rs"])

    # ---------------------------------------------------------------- repository state
    repo = dict(branch=git("branch", "--show-current"), head=git("rev-parse", "--short", "HEAD"),
                main=git("rev-parse", "--short", "main"), status_porcelain=git("status", "--porcelain").splitlines(),
                stored_judge_run_id=stored["judge_run"]["run_id"],
                stored_results_unchanged=git("diff", "--stat", "main", "--", "results").strip() == "")
    out = dict(
        generated=time.strftime("%Y-%m-%d %H:%M:%S"), runtime_s=round(time.time() - t0, 1),
        judge_run_id=dict(expected=R.JUDGE_RUN_ID, reproduced=rid, match=rid == R.JUDGE_RUN_ID),
        plan_status=rec["plan_status"],
        engine_vs_raw_schedule_max_diff_kw=rec["engine_vs_raw_max_diff_kw"],
        figures=rows, stress_fixed_plan_fdr01=dict(
            method="optimised FDR-01 flow of the judge schedule x (1+e), schedule held fixed, against the true 265.2 kW "
                   "rating; DETERMINISTIC STRESS TEST, not a forecast-error distribution", results=stress),
        benefits=benefits,
        fdr01_series_kw=dict(unmanaged=[round(float(x), 4) for x in f_base], optimised=[round(float(x), 4) for x in f_opt]),
        all_assets_true_rating=ev["overload_true"], segments_rs=dict(
            {k: v["procurement_value_rs"] for k, v in ev["segments"].items()},
            sum=sum(v["procurement_value_rs"] for v in ev["segments"].values())),
        economics=rec["eco"], repository=repo, all_reproduced=bool(ok_all and rid == R.JUDGE_RUN_ID))
    OUT.write_text(json.dumps(R.jsonable(out), indent=1))
    print(json.dumps(R.jsonable(dict(run=out["judge_run_id"], status=out["plan_status"], all=out["all_reproduced"],
                                     figures=[(r["item"], round(r["recomputed"], 3), r["reproduced"]) for r in rows],
                                     stress={k: round(v["overload_kwh"], 2) for k, v in stress.items()},
                                     A=benefits["A_procurement_cost_reduction_rs"]["value"],
                                     B=benefits["B_market_position_benefit_rs"]["value"])), indent=1))


def _decimals(x):
    s = repr(float(x))
    return 0 if s.endswith(".0") else len(s.split(".")[1])


if __name__ == "__main__":
    main()
