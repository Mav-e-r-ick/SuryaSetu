"""
Run the full-site demonstrator presets and a bounded sensitivity set through the real backend and write the
evidence pack to results/full_site_demo/ (per-run website outputs go to results/full_site_demo/runs/, git-ignored).

    python tools/fullsite_presets.py
"""
from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from suryasetu.experiments.fullsite import STATUS                       # noqa: E402
from suryasetu.experiments.fullsite import engine as EN                 # noqa: E402

OUT = ROOT / "results" / "full_site_demo"
INPUTS = ("cities/reference_city.json", "cities/reference_city_reliability.json", "feeders/s4b_head_tight.json",
          "data/external/iexinsider/IEX_Market_Data.csv")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def sensitivity_configs():
    base = EN.PRESETS["base_mixed"]
    out = {}
    for p in ("P-TOD", "P-FLAT", "P-GDAM", "P-RTM"):
        out[f"base_mixed_{p}"] = dict(copy.deepcopy(base), name=f"Base mixed, {p}", price=p)
    for o in ("peak", "balanced"):
        out[f"base_mixed_obj_{o}"] = dict(copy.deepcopy(base), name=f"Base mixed, objective {o}", objective=o)
    for r in (0, 25, 50, 75, 100):
        c = copy.deepcopy(base)
        c["segments"]["residential"]["participation_pct"] = r
        out[f"base_mixed_res{r}"] = dict(c, name=f"Base mixed, residential {r} %")
    c = copy.deepcopy(base)
    c["segments"]["pv"]["availability_pct"] = 50
    out["base_mixed_pv50"] = dict(c, name="Base mixed, PV 50 %")
    c = copy.deepcopy(EN.PRESETS["maximum_feasible"])
    c["segments"]["residential"]["devices"] = dict(ac=False, pump=True, ev=True)
    out["maximum_no_ac"] = dict(c, name="Maximum feasible without household AC")
    return out


def main():
    t0 = time.time()
    ctx = EN.Context()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "intervals").mkdir(exist_ok=True)
    results, rows = {}, []
    for k, cfg in EN.PRESETS.items():
        o = EN.public(EN.run(ctx, cfg))
        results[k] = o
        rows.append(dict(preset=k, **EN.summary_row(o)))
        (OUT / "intervals" / f"{k}.csv").write_text(EN.intervals_csv(o), encoding="utf-8")
    sens_rows = []
    for k, cfg in sensitivity_configs().items():
        o = EN.public(EN.run(ctx, cfg))
        sens_rows.append(dict(case=k, **EN.summary_row(o)))
    seg_rows = []
    for k, o in results.items():
        for s, v in o["segments"].items():
            seg_rows.append(dict(preset=k, segment=s, participation=json.dumps(v["participation"], sort_keys=True),
                                 shifted_kwh=v["shifted_kwh"], afternoon_added_kwh=v["afternoon_added_kwh"],
                                 evening_removed_kwh=v["evening_removed_kwh"], net_change_kwh=v["net_change_kwh"],
                                 procurement_reduction_rs=v["procurement_reduction_rs"], label=v["label"]))
    strip = lambda o: {k: v for k, v in o.items() if k != "series"}
    (OUT / "site_registry.json").write_text(json.dumps(EN.public(ctx.registry), indent=1, sort_keys=True), encoding="utf-8")
    (OUT / "scenario_configs.json").write_text(json.dumps(dict(label=EN.PRESET_LABEL, presets=EN.PRESETS,
                                                               sensitivity=sensitivity_configs()), indent=1, sort_keys=True), encoding="utf-8")
    (OUT / "scenario_comparison.csv").write_text(EN.rows_csv(rows), encoding="utf-8")
    (OUT / "segment_summary.csv").write_text(EN.rows_csv(seg_rows), encoding="utf-8")
    (OUT / "sensitivity.csv").write_text(EN.rows_csv(sens_rows), encoding="utf-8")
    (OUT / "network_feasibility.json").write_text(json.dumps({k: o["network"] for k, o in results.items()}, indent=1,
                                                             sort_keys=True), encoding="utf-8")
    (OUT / "commercial_reconciliation.json").write_text(json.dumps(
        {k: dict(economics=o["economics"], energy=o["energy"]) for k, o in results.items()}, indent=1, sort_keys=True), encoding="utf-8")
    (OUT / "customer_economics.json").write_text(json.dumps({k: o["customers"] for k, o in results.items()}, indent=1,
                                                            sort_keys=True), encoding="utf-8")
    (OUT / "preset_results.json").write_text(json.dumps({k: strip(o) for k, o in results.items()}, indent=1,
                                                        sort_keys=True), encoding="utf-8")
    (OUT / "slide_tables.md").write_text(slide_tables(results, sens_rows), encoding="utf-8")
    files = sorted(p for p in OUT.rglob("*") if p.is_file() and "runs" not in p.parts and p.name != "manifest.json")
    man = dict(experiment="FULL-SITE DEMONSTRATOR", status=STATUS, branch=git("branch", "--show-current"),
               commit=git("rev-parse", "--short", "HEAD"), working_tree_clean=git("status", "--short") == "",
               executed=time.strftime("%Y-%m-%d"), seed=EN.SEED, reference_day="load 2020-06-20; prices 2025-06-20",
               inputs={f: sha(ROOT / f) for f in INPUTS}, n_presets=len(results), n_sensitivity=len(sens_rows),
               files={str(p.relative_to(OUT)): sha(p) for p in files},
               note="manifest commit = the commit the generator ran on; outputs are committed in the following commit")
    (OUT / "manifest.json").write_text(json.dumps(man, indent=1, sort_keys=True), encoding="utf-8")
    print(f"{len(results)} presets + {len(sens_rows)} sensitivity runs in {time.time() - t0:.0f} s")
    for r in rows:
        print(f"{r['preset']:18s} shift {r['shifted_kwh']:7.0f}  red {r['modelled_procurement_cost_reduction_rs']:7.0f}  "
              f"soc {r['society_upper_bound_rs_day_eq']:7.0f}  disc {r['discom_upper_bound_rs_day_eq']:7.0f}  "
              f"ovl {r['overload_kwh']:5.1f}")


def slide_tables(res, sens):
    f = lambda x, d=0: f"{x:,.{d}f}"
    L = ["# SuryaSetu full-site demonstrator — slide tables", "",
         f"_{STATUS}. One reference day (load 2020-06-20, IEX DAM 2025-06-20, non-contemporaneous). Representative "
         "synthetic network, not TPDDL. Participation values are ASSUMED_SCENARIO inputs. Modelled procurement-cost "
         "reduction is not profit or realised savings; society and DISCOM views are upper bounds (facility programme "
         "costs NOT_COMPUTED)._", "", "## Presets (P-DAM, cost objective)", "",
         "| Preset | Shifted kWh | Added 09–17 | Removed 18–23 | Net kWh | Evening peak kW | Day peak kW | Procurement "
         "reduction ₹/day | Society (UB) ₹/day-eq. | DISCOM (UB) ₹/day-eq. | Overload kWh |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for k, o in res.items():
        e, ec, p = o["energy"], o["economics"], o["economics"]["perspectives"]
        L.append(f"| {o['config']['name']} | {f(e['shifted_kwh'])} | {f(e['afternoon_energy_added_kwh'])} | "
                 f"{f(e['evening_energy_removed_kwh'])} | {f(e['net_daily_change_kwh'], 1)} | "
                 f"{f(e['evening_peak_unmanaged_kw'])}→{f(e['evening_peak_optimised_kw'])} | "
                 f"{f(e['day_peak_unmanaged_kw'])}→{f(e['day_peak_optimised_kw'])} | "
                 f"{f(ec['modelled_procurement_cost_reduction_rs'])} | {f(p['society_resource_upper_bound_rs_day_eq'])} | "
                 f"{f(p['discom_position_upper_bound_rs_day_eq'])} | {f(o['network']['total_overload_kwh'], 1)} |")
    L += ["", "## Segment contribution — base mixed participation", "",
          "| Segment | Participation | Shifted kWh | Added 09–17 | Removed 18–23 | Net kWh | Procurement ₹ |",
          "|---|---|---:|---:|---:|---:|---:|"]
    for s, v in res["base_mixed"]["segments"].items():
        L.append(f"| {s} | {json.dumps(v['participation'])} | {f(v['shifted_kwh'], 1)} | {f(v['afternoon_added_kwh'], 1)} | "
                 f"{f(v['evening_removed_kwh'], 1)} | {f(v['net_change_kwh'], 1)} | {f(v['procurement_reduction_rs'])} |")
    L += ["", "## Sensitivity (base mixed unless stated)", "",
          "| Case | Procurement reduction ₹/day | Society (UB) | DISCOM (UB) | Shifted kWh | Net kWh | Day peak kW |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    for r in sens:
        L.append(f"| {r['scenario']} | {f(r['modelled_procurement_cost_reduction_rs'])} | {f(r['society_upper_bound_rs_day_eq'])} | "
                 f"{f(r['discom_upper_bound_rs_day_eq'])} | {f(r['shifted_kwh'])} | {f(r['net_energy_change_kwh'], 1)} | "
                 f"{f(r['day_peak_after_kw'])} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
