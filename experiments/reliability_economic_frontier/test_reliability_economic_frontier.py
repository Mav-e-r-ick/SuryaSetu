"""
Validation of the reliability-constrained economic experiment (Phase 5).

Run:  python -m pytest experiments/reliability_economic_frontier/test_reliability_economic_frontier.py -q
Static tests read baseline_reproduction.json / scenario_results.json / comparison.csv; live tests re-solve with the
production engine (about 1-2 minutes in total). No test is skipped to make a report pass: a missing results file is
a failure, not a skip.
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import relecon as R  # noqa: E402

BASE = HERE / "baseline_reproduction.json"
SCEN = HERE / "scenario_results.json"
CSV = HERE / "comparison.csv"


def _load(p):
    assert p.exists(), f"{p.name} missing: run the experiment scripts first"
    return json.loads(p.read_text())


@pytest.fixture(scope="module")
def base():
    return _load(BASE)


@pytest.fixture(scope="module")
def scen():
    return _load(SCEN)


@pytest.fixture(scope="module")
def rows():
    assert CSV.exists(), "comparison.csv missing"
    with CSV.open() as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def runner():
    return R.Runner(log=lambda *_: None)


@pytest.fixture(scope="module")
def judge(runner):
    return runner.solve(R.judge_cfg())


def _f(x):
    return None if x in ("", "None", None) else float(x)


# ============================================================================================ baseline reproduction
def test_judge_config_hash_is_the_judge_run():
    assert R.EN.config_hash(R.judge_cfg()) == R.JUDGE_RUN_ID == "2bdbb2a7df23e367"


def test_baseline_figures_reproduced(base):
    assert base["judge_run_id"]["match"] and base["plan_status"] == "FEASIBLE"
    bad = [r["item"] for r in base["figures"] if not r["reproduced"]]
    assert not bad, f"not reproduced: {bad}"
    assert all(v["reproduced"] for v in base["stress_fixed_plan_fdr01"]["results"].values())
    assert base["all_reproduced"] is True
    assert base["engine_vs_raw_schedule_max_diff_kw"] < 1e-9


def test_judge_run_live_unchanged(judge, base):
    ev = judge["ev"]
    assert judge["run_id"] == R.JUDGE_RUN_ID and judge["plan_status"] == "FEASIBLE"
    assert abs(ev["procurement"]["reduction_rs"] - 4073.1972638) < 1e-3
    assert ev["overload_true"]["optimised"]["total_kwh"] <= 1e-3
    assert abs(ev["overload_true"]["unmanaged"]["total_kwh"] - 93.3149210) < 1e-4
    f = np.abs(np.asarray(judge["raw"]["res"]["flows"]["FDR-01"], float))
    assert np.max(np.abs(f - np.asarray(base["fdr01_series_kw"]["optimised"]))) < 1e-3


def test_judge_unchanged_after_experiments(scen):
    j = scen["judge_unchanged"]
    assert j["run_id"] == R.JUDGE_RUN_ID and j["status"] == "FEASIBLE" and j["max_abs_flow_diff_kw"] == 0.0


# ============================================================================================ network constraint
def test_feasible_label_implies_zero_exceedance(rows):
    """A FEASIBLE plan never exceeds its margin target nor the true rating (tolerance 0.001 kWh, as the plan checks)."""
    for r in rows:
        if r["plan_status"] == "FEASIBLE":
            assert _f(r["margin_exceedance_kwh"]) <= 1e-3 + 1e-9, r["strategy"]
            assert _f(r["overload_true_kwh"]) <= 1e-3 + 1e-9, r["strategy"]


def test_exceedance_never_labelled_feasible(rows):
    for r in rows:
        if _f(r["margin_exceedance_kwh"]) is not None and _f(r["margin_exceedance_kwh"]) > 1e-3:
            assert r["plan_status"] != "FEASIBLE", r["strategy"]


def test_margin_never_relaxed(scen):
    """Infeasible margins are reported as such; no row reports a looser margin than requested."""
    A = scen["A_margins"]
    for m in ("95.0", "90.0"):
        assert A[m]["threshold_participation_flex_pct"] is None
        assert A[m]["feasible_with_existing_resources"] is False
        assert A[m]["min_exceedance_at_100pct_households_kwh"] > 1e-3
    c = R.with_(R.judge_cfg(), margin_pct=95)
    assert c["network"] == dict(limit_scale_pct=95.0, scope="all")


def test_true_ratings_never_change(runner):
    before = dict(runner.ctx.lims)
    rec = runner.solve(R.with_(R.judge_cfg(), margin_pct=95, res_pct=100, name="test m95"))
    assert runner.ctx.lims == before == runner.true_lims
    assert rec["ev"]["assets"]["optimised"]["FDR-01"]["limit_kw"] == 265.2
    assert abs(rec["engine"]["network"]["assets"]["FDR-01"]["limit_kw"] - 251.94) < 1e-9   # engine judged the target
    assert rec["plan_status"] == "NO FEASIBLE PLAN"


def test_only_households_relieve_fdr01(scen):
    for m, a in scen["A_margins"].items():
        for seg, c in a["who_provides_fdr01_relief"].items():
            if seg != "residential":
                assert not c["electrically_upstream"], (m, seg)
                assert abs(c["energy_change_in_stressed_intervals_kwh"]) < 1e-6, (m, seg)
        assert a["who_provides_fdr01_relief"]["residential"]["electrically_upstream"]


# ============================================================================================ energy conservation
def test_flows_are_sum_of_leaves(judge):
    raw = judge["raw"]
    fl = R.NW.aggregate(raw["inp"].net, raw["res"]["leaf"])
    for a in judge["ev"]["assets"]["optimised"]:
        assert np.max(np.abs(fl[a] - raw["res"]["flows"][a])) < 1e-9
    assert R.LG.identity_check(raw) < 1e-6


def test_energy_figures_reconcile(judge):
    e = judge["ev"]["energy"]
    assert abs(e["shifted_kwh"] - min(e["total_decrease_kwh"], e["total_increase_kwh"])) < 1e-9
    assert abs((e["total_increase_kwh"] - e["total_decrease_kwh"]) - e["net_change_kwh"]) < 1e-6
    assert abs((e["site_energy_optimised_kwh"] - e["site_energy_unmanaged_kwh"]) - e["net_change_kwh"]) < 1e-6
    assert e["evening_removed_kwh"] <= e["total_decrease_kwh"] + 1e-9
    assert e["daytime_added_kwh"] <= e["total_increase_kwh"] + 1e-9


# ============================================================================================ service constraints
def test_service_checklist_passes_on_feasible_plans(judge, runner, scen):
    checks = judge["engine"]["plan"]["checks"]
    assert len(checks) == 10 and all(c["passed"] for c in checks)
    best = scen["D_best_targeted_order"]
    thr = scen["D_enrolment"][best]["threshold_pct"]
    orders = __import__("run_experiments").enrolment_orders(runner.ctx, runner.ctx.prices["P-DAM"],
                                                             judge["raw"]["base"]["flows"]["FDR-01"])
    rec = runner.solve(R.with_(R.judge_cfg(), bess=0, res_pct=thr, name=f"relecon order {best} p{thr}"),
                       order=orders[best]["order"])
    assert rec["plan_status"] == "FEASIBLE"
    assert all(c["passed"] for c in rec["engine"]["plan"]["checks"])


# ============================================================================================ BESS SoC
def test_bess1_soc_within_limits(judge):
    for c in judge["raw"]["res"]["comps"]:
        if c["kind"] == "battery" and c.get("inventory") is not None:
            inv = np.asarray(c["inventory"], float)
            assert inv.min() >= 60 - 1e-6 and inv.max() <= 540 + 1e-6
            assert inv[-1] >= 300 - 1e-6


def test_hypothetical_bess_sizing_consistent(scen):
    for m, a in scen["A_margins"].items():
        hb = a["hypothetical_downstream_bess"]
        if not hb.get("needed"):
            continue
        assert "HYPOTHETICAL" in hb["label"]
        assert hb["recharge_fits_in_headroom"]
        assert hb["nominal_kwh"] * 0.8 * 0.95 >= hb["discharge_kwh"] - 1e-6        # usable energy covers discharge
        assert hb["power_kw"] <= hb["nominal_kwh"] * 250 / 600 + 1e-6              # BESS-1 C-rate
        assert hb["max_fdr01_after_kw"] <= hb["target_kw"] + 1e-6                  # charging never breaks the target


# ============================================================================================ uncertainty
def test_stress_reproduction_and_monotonicity(scen):
    m1 = scen["B_robustness"]["mode1_fixed_judge_schedule"]
    for e, v in {"1": 15.4, "2": 31.4, "5": 85.5, "10": 182.7}.items():
        assert abs(m1[e]["total_def_overload_kwh"] - v) <= 0.05
    es = sorted(int(e) for e in m1)
    for key in ("total_def_overload_kwh", "base_def_overload_kwh"):
        vals = [m1[str(e)][key] for e in es]
        assert all(b >= a - 1e-9 for a, b in zip(vals, vals[1:])), key
        assert all(m1[str(e)][key] <= 1e-9 for e in es if e < 0), key


def test_reoptimisation_never_worse_than_fixed_schedule(scen):
    """The fixed judge schedule is a candidate of the re-optimisation at 88 %, so re-optimising cannot be worse."""
    B = scen["B_robustness"]
    for e, v in B["mode3_reoptimised"].items():
        fixed = B["mode1_fixed_judge_schedule"][e]["base_def_overload_kwh"]
        assert v["reoptimised_88pct_overload_kwh"] <= fixed + 1e-6, e
        assert v["reoptimised_100pct_overload_kwh"] <= v["reoptimised_88pct_overload_kwh"] + 1e-6, e
    assert "DETERMINISTIC STRESS TESTS" in B["labels"]


# ============================================================================================ enrolment order
def test_orders_are_permutations_and_nested(runner, judge):
    import run_experiments as RX
    orders = RX.enrolment_orders(runner.ctx, runner.ctx.prices["P-DAM"], judge["raw"]["base"]["flows"]["FDR-01"])
    homes = sorted(runner.ctx.home_order)
    for k, o in orders.items():
        if o["order"] is not None:
            assert sorted(o["order"]) == homes, k
    o = orders["network_contribution"]["order"]
    mv = [runner.min_violation(R.with_(R.judge_cfg(), bess=0, res_pct=p), o) for p in (20, 40, 60, 80)]
    assert all(b <= a + 1e-6 for a, b in zip(mv, mv[1:])), mv      # more enrolled homes never hurts (nested sets)


def test_order_context_restored(runner):
    before = list(runner.ctx.home_order)
    with R.OrderedCtx(runner.ctx, list(reversed(before))):
        assert runner.ctx.home_order[0] == before[-1]
    assert runner.ctx.home_order == before


# ============================================================================================ economics
def test_segment_values_reconcile_to_total(scen, base):
    rec = scen["E_segments"]["_reconciliation"]
    assert abs(rec["sum_value_A_rs"] - rec["total_A_rs"]) < 1e-6
    s = base["segments_rs"]
    assert abs(s["sum"] - sum(v for k, v in s.items() if k != "sum")) < 1e-9
    assert abs(s["sum"] - 4073.1972638) < 1e-3


def test_procurement_ledger_reconciles(judge, runner):
    p = R.LG.procurement(judge["raw"], runner.ctx)
    rec = p["reconciliation"]
    assert rec["items_reconcile"] and rec["baseline"]["passed"] and rec["case"]["passed"]


def test_two_benefits_never_added(rows, base):
    a = base["benefits"]["A_procurement_cost_reduction_rs"]["value"]
    b = base["benefits"]["B_market_position_benefit_rs"]["value"]
    for col in rows[0]:
        assert not ("A" in col and "B_" in col and "plus" in col.lower())
    for r in rows:
        for k, v in r.items():
            x = _f(v) if k.endswith("_rs") or "value" in k else None
            if x is not None:
                assert abs(x - (a + b)) > 0.5, k                          # no column carries A + B
    for name in ("RELIABILITY_ECONOMICS_REPORT.md",):
        p = HERE / name
        if p.exists():
            t = p.read_text()
            assert "8,705" not in t and "8705" not in t


def test_net_value_formula_per_basis(rows):
    """net = gross - programme - transaction - rewards(that basis) - BESS-1 ownership, for each basis separately."""
    n = 0
    for r in rows:
        if r["run_id"] in ("-", "") or _f(r.get("net_value_B_rs_day_eq")) is None:
            continue
        for g, rw, net in (("A_procurement_reduction_rs", "rewards_paid_A_rs", "net_value_A_rs_day_eq"),
                           ("B_market_position_benefit_rs", "rewards_paid_B_rs", "net_value_B_rs_day_eq")):
            calc = _f(r[g]) - _f(r["programme_cost_rs_day_eq"]) - _f(r["transaction_rs"]) - _f(r[rw]) \
                - _f(r["bess1_annualised_rs_day_eq"])
            assert abs(calc - _f(r[net])) < 0.01, (r["strategy"], net)
        n += 1
    assert n > 10


def test_rewards_only_for_verified_delivery(judge):
    nd = judge["eco"]["non_delivery"]
    assert nd["ACCEPT_FAIL"]["verified_kwh"] == 0.0
    assert judge["eco"]["basis_A_procurement"]["reward_paid_rs"] <= \
        judge["eco"]["verified_evening_kwh"] * 2.0 + 1e-9


# ============================================================================================ isolation
def test_only_experiment_folder_changed():
    out = subprocess.run(["git", "status", "--porcelain"], cwd=R.ROOT, capture_output=True, text=True).stdout
    changed = [l[3:] for l in out.splitlines() if l.strip()]
    # production code, stored results and docs must be untouched by the experiment (clean tree is fine too)
    protected = ("suryasetu/experiments/", "results/", "docs/submission/", "docs/judge/")
    assert not [c for c in changed if c.startswith(protected)], changed
