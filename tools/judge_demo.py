"""
Judge demonstration, reproduced through the website's own backend (FastAPI app, in-process).

    python tools/judge_demo.py            # writes results/submission/demo_results.json (aggregate values only)

It follows the JUDGE_DEMO_SCRIPT steps: Stage 13 feasible plan -> modelled customer accepts the pump -> backend run ->
run ID -> feasibility checks -> procurement and market position -> customer reward -> carbon -> non-delivery cases.
No value in docs/submission/DEMO_RESULTS.md is typed by hand: every one is read from this file.
Withheld: whole-home series and bills (CEEW base load, licence unverified). Only modelled appliance figures are kept.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "results/submission/demo_results.json"
HOME = dict(dt="DT-02", home=48)


def main():
    from fastapi.testclient import TestClient
    from suryasetu.experiments.fullsite import server
    c = TestClient(server.app)
    t0 = time.time()

    def get(p, **q):
        r = c.get(p, params=q)
        r.raise_for_status()
        return r.json()

    def post(p, body):
        r = c.post(p, json=body)
        r.raise_for_status()
        return r.json()

    lay = get("/api/city/layout")
    demo = get("/api/stage13/demo")
    cfg = demo["config"]
    plan = post("/api/run", cfg)                                                   # step 10a: plan without her decision
    # the same configuration the website builds when the customer presses Accept (stage13.js withDecisions)
    cfg_acc = dict(cfg, customer_decisions=[dict(**HOME, kind="pump", decision="accept")],
                   name=(cfg["name"] + " + Meena's decisions")[:80])
    run = post("/api/run", cfg_acc)                                                 # step 10: judge run
    rid = run["run_id"]
    hh = get("/api/household", run=rid)
    pump = next(d for d in hh.get("devices", hh.get("equipment", [])) if d.get("kind") == "pump") \
        if isinstance(hh.get("devices", hh.get("equipment")), list) else None
    dis = {s: get("/api/discom", run=rid, scen=s) for s in ("R100", "R25", "ACCEPT_FAIL")}
    proc = get("/api/re/procurement", run=rid)
    imp = get("/api/impact", run=rid)
    from suryasetu.experiments.fullsite import engine as EN
    std40 = post("/api/run", EN.PRESETS["base_mixed"])                              # default standard-mode 40 % run
    # every page reads the same run id
    pages = {"household": hh.get("run_id"), "discom": dis["R100"]["run_id"],
             "procurement": proc["run_id"], "impact": imp.get("run_id")}

    def nd(s):
        d = dis[s]
        return dict(scenario=s, fdr01_overload_kwh=d["constraints"]["total_overload_kwh"] if set(d["constraints"]["overloaded_assets"]) <= {"FDR-01"} else None,
                    overloaded_assets=d["constraints"]["overloaded_assets"],
                    constraints=d["constraints"], market_benefit_rs=d["procurement"]["scenario"].get("benefit_vs_baseline_rs"),
                    rtm_buy_kwh=d["backup"]["rtm_buy_kwh"], rtm_cost_rs=d["backup"]["rtm_cost_rs"],
                    delivered_kwh=d["flexibility"]["delivered_kwh"], verified_kwh=d["flexibility"]["verified_kwh"],
                    reward_paid_rs=d["incentive"]["paid_rs"], net_system_value_rs=d["incentive"]["net_system_value_rs"],
                    evening_peak_scenario_kw=d["demand"]["evening_peak_scenario_kw"])

    out = dict(
        generated=time.strftime("%Y-%m-%d %H:%M:%S"), runtime_s=None,
        network=dict(summary={k: v for k, v in lay.items() if isinstance(v, (int, float, str))},
                     assets=len(lay.get("assets", [])) if isinstance(lay.get("assets"), list) else None),
        scenario=dict(name=cfg["name"], mode=cfg["mode"], participation_pct=cfg["segments"]["residential"]["participation_pct"],
                      energy_allowance_kwh=cfg["energy_allowance_kwh"], price=cfg.get("price"), note=demo["note"],
                      household=demo["household"], decision=cfg_acc["customer_decisions"]),
        plan_without_decision=dict(run_id=plan["run_id"], status=(plan.get("plan") or {}).get("status")),
        judge_run=dict(run_id=rid, plan=run.get("plan"), energy=run["energy"], network=run.get("network"),
                       economics={k: v for k, v in run["economics"].items() if not isinstance(v, (list,))},
                       pv_bess=run.get("pv_bess"), reconciliation=run.get("reconciliation")),
        pages_run_ids=pages, standard_mode_reference=dict(run_id=std40.get("run_id"), name=std40.get("config", {}).get("name"),
                                                          plan=std40.get("plan")),
        procurement=dict(benefit=proc["benefit"], markets=proc.get("markets")),
        carbon=imp.get("carbon"), customer=dict(reward=hh.get("reward"), programme=hh.get("programme"),
                                                advice=hh.get("advice"), pump=pump),
        non_delivery=[nd(s) for s in ("R100", "R25", "ACCEPT_FAIL")])
    out["runtime_s"] = round(time.time() - t0, 1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(OUT, rid, out["runtime_s"], "s")
    return out


def report(d=None):
    """Write docs/judge/DEMO_RESULTS.md from results/submission/demo_results.json (no hand-typed values)."""
    d = d or json.loads(OUT.read_text(encoding="utf-8"))
    j, e, ec = d["judge_run"], d["judge_run"]["energy"], d["judge_run"]["economics"]
    pr, ca, cu = d["procurement"]["benefit"], d["carbon"], d["customer"]
    m = d["procurement"]["markets"]
    pump = cu["pump"] or {}
    n0, rs = pump.get("normal", {}), pump.get("run_schedule", {})
    f = lambda x, n=0: f"{x:,.{n}f}"
    nd = {r["scenario"]: r for r in d["non_delivery"]}
    L = ["# Demonstration results (backend-generated)", "",
         f"Generated {d['generated']} by `python tools/judge_demo.py` from the website's own backend. "
         "Every value below is read from `results/submission/demo_results.json`; none is typed by hand.", "",
         "**Status:** simulation on a representative synthetic distribution network. 88 % household participation is an "
         "ASSUMED SCENARIO. Prices are IEX 20 June 2025 replayed against the 20 June 2020 load (non-contemporaneous).", "",
         "## Run identities", "", "| Step | Run ID | Status |", "|---|---|---|",
         f"| Stage 13 plan, before the customer's decision | `{d['plan_without_decision']['run_id']}` | {d['plan_without_decision']['status']} |",
         f"| After the modelled customer accepts the pump (judge run) | `{j['run_id']}` | {j['plan']['status']} |",
         f"| Standard-mode reference, base preset 40 % | `{d['standard_mode_reference']['run_id']}` | no plan status (standard mode) |", "",
         "Pages that returned the judge run ID: " + ", ".join(f"{k} `{v}`" for k, v in d["pages_run_ids"].items()) + ".", "",
         "## Network feasibility", "", "| Check | Passed | Evidence |", "|---|---|---|"]
    L += [f"| {c['check']} | {'yes' if c['passed'] else 'NO'} | {c['evidence']} |" for c in j["plan"]["checks"]]
    fd = j["network"]["assets"]["FDR-01"]
    L += ["", f"FDR-01: unmanaged overload {f(fd['base_overload_kwh'],1)} kWh → {f(fd['overload_kwh'],1)} kWh; "
          f"peak loading {f(fd['base_loading_pct'],1)} % → {f(fd['loading_pct'],1)} % (at its limit in {fd['blocks_ge_100']} intervals: binding, no overload).", "",
          "## Energy", "", "| Measure | Value |", "|---|---|",
          f"| SS-1 evening peak (18:00–23:00) | {f(e['evening_peak_unmanaged_kw'])} → {f(e['evening_peak_optimised_kw'])} kW |",
          f"| SS-1 whole-day peak | {f(e['day_peak_unmanaged_kw'])} → {f(e['day_peak_optimised_kw'])} kW |",
          f"| SS-1 daytime peak (09:00–17:00) | {f(e['daytime_peak_unmanaged_kw'])} → {f(e['daytime_peak_optimised_kw'])} kW |",
          f"| Energy shifted | {f(e['shifted_kwh'])} kWh |",
          f"| Evening energy removed | {f(e['evening_energy_removed_kwh'])} kWh |",
          f"| Daytime energy added | {f(e['afternoon_energy_added_kwh'])} kWh |",
          f"| Net energy change | {e['net_daily_change_kwh']:+.2f} kWh ({e['label']}) |",
          f"| Battery losses | {f(j['pv_bess']['bess']['losses_kwh'],2)} kWh |", "",
          "## Money (one reference day; never added together)", "", "| Measure | Value |", "|---|---|",
          f"| Gross procurement-cost reduction (all energy at DAM) | ₹{f(ec['procurement_cost_unmanaged_rs'])} → ₹{f(ec['procurement_cost_optimised_rs'])}: ₹{f(ec['modelled_procurement_cost_reduction_rs'])} |",
          f"| Market-position benefit (assumed contracted portfolio) | ₹{f(pr['rs'])} |",
          f"| DAM / G-DAM / RTM purchases | {f(m['baseline']['dam_kwh'])} → {f(m['case']['dam_kwh'])} / {f(m['baseline']['gdam_kwh'])} → {f(m['case']['gdam_kwh'])} / {f(m['baseline']['rtm_buy_kwh'])} → {f(m['case']['rtm_buy_kwh'])} kWh |",
          f"| Contracted conventional energy taken (take-or-pay, sunk) | {pr['conventional_change_kwh']:+,.0f} kWh |",
          f"| Battery wear | ₹{f(ec['bess_throughput_wear_rs'])} |",
          f"| Residential programme cost (daily equivalent) | ₹{f(ec['residential_programme_rs_day_eq'])} |",
          f"| Customer rewards paid (R100) | ₹{f(cu['programme']['paid_rs'])} for {f(cu['programme']['verified_kwh'])} verified kWh (cap ₹{f(cu['programme']['budget_cap_rs'])}) |",
          f"| Net system value after rewards (market position) | ₹{f(cu['programme']['net_system_value_rs'])} |",
          f"| DISCOM view after programme, BESS and bill changes (upper bound; website figure) | ₹{f(ec['perspectives']['discom_position_upper_bound_rs_day_eq'])} |",
          f"| Procurement reduction minus bill changes only (before programme and BESS costs) | ₹{f(ec['perspectives']['discom_after_bill_changes_rs'])} |",
          f"| Society upper bound after programme and BESS costs | ₹{f(ec['perspectives']['society_resource_upper_bound_rs_day_eq'])} per day-equivalent |",
          f"| Trading profit | {pr['trading_profit']} |", "",
          "## Modelled customer (DT-02, home 48): water pump", "", "| Measure | Value |", "|---|---|",
          f"| Normal evening energy | {f(n0.get('evening_kwh',0),2)} kWh |",
          f"| Schedule in the judge run | {', '.join(rs.get('times', []))} |",
          f"| Evening energy after | {f(rs.get('evening_kwh',0),2)} kWh |",
          f"| Tank standing loss added | {rs.get('net_change_kwh',0):+.3f} kWh |",
          f"| Bill effect (ASSUMED ToD tariff) | ₹{rs.get('bill_change_rs',0):+.2f}/day |",
          f"| Reward (R100) | ₹{cu['reward']['reward_rs']:.2f} = {cu['reward']['verified_evening_kwh']:.2f} kWh × ₹{cu['reward']['rate_rs_per_kwh']:.2f} × {cu['reward']['pro_rata_factor']:.2f} |", "",
          "## Carbon (two methods; neither marginal)", "", "| Method | Change | Basis |", "|---|---|---|",
          f"| Average factor | {ca['average']['change_kg']:+.1f} kg CO₂/day ({ca['average']['direction']}) | {ca['average']['source']} |",
          f"| Time-specific grid factor | {ca['time_specific']['change_kg']:+.1f} kg CO₂/day ({ca['time_specific']['direction']}) | {ca['time_specific']['source']} |",
          f"| Marginal | {ca['marginal']} | |", f"| Avoided curtailment | {ca['curtailment']} | |", "",
          "## Non-delivery comparison (explicit assumptions, not probabilities)", "",
          "| Scenario | Overloaded assets | Overload kWh | Market-position benefit | RTM purchase | Verified kWh | Rewards paid |", "|---|---|---|---|---|---|---|"]
    for k in ("R100", "R25", "ACCEPT_FAIL"):
        r = nd[k]
        L.append(f"| {k} | {', '.join(r['overloaded_assets']) or 'none'} | {f(r['constraints']['total_overload_kwh'],1)} | ₹{f(r['market_benefit_rs'])} | "
                 f"{f(r['rtm_buy_kwh'])} kWh (₹{f(r['rtm_cost_rs'])}) | {f(r['verified_kwh'])} | ₹{f(r['reward_paid_rs'])} |")
    L += ["", "R25 pays no rewards because its net system value is negative, so the budget cap is zero."]
    p = ROOT / "docs/judge/DEMO_RESULTS.md"
    p.write_text(("\n".join(L) + "\n").replace("₹-", "−₹"), encoding="utf-8")
    return p


if __name__ == "__main__":
    if "--report-only" not in sys.argv:
        main()
    print(report())
