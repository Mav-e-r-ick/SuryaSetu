"""
Stage 11B: run the approved fault scenarios (R1, R2a/R2b, R3, R4, R6a/R6b) under two methods.
    python tools/reliability_run.py                 # all scenarios x {unmanaged, multi_sector}
    python tools/reliability_run.py R3 --method unmanaged
Raw outputs: results/stage11/reliability/<scenario>__<method>.json ; summary: results/stage11/reliability/summary.json
Independent audit: python tools/audit_reliability.py  ->  results/stage11/audit/
Only aggregates and synthetic sector data are written (no meter-level series).
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from suryasetu import realdt as R                          # noqa: E402
from suryasetu.reliability_sim import METHODS, ReliabilitySim  # noqa: E402

OUT = ROOT / "results" / "stage11" / "reliability"
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


def default(o):
    import numpy as np
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.bool_,)):
        return bool(o)
    raise TypeError(type(o))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("scenarios", nargs="*")
    ap.add_argument("--method", choices=list(METHODS), action="append")
    a = ap.parse_args()
    rd = R.load_real(verbose=False)
    sim = ReliabilitySim(rd, log=log)
    scen = a.scenarios or list(sim.rel["scenarios"])
    meths = a.method or list(METHODS)
    OUT.mkdir(parents=True, exist_ok=True)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "suryasetu", "cities", "tools", "run_prototype.py"],
                                cwd=ROOT, capture_output=True, text=True).stdout.strip())
    for m in meths:
        for s in scen:
            r = sim.run(s, m)
            r["provenance"] = dict(commit=commit, code_modified_since_commit=dirty,
                                   generated=time.strftime("%Y-%m-%d %H:%M"), cpu_s=round(time.process_time(), 1))
            (OUT / f"{s}__{m}.json").write_text(json.dumps(r, indent=1, default=default), encoding="utf-8")
            mt = r["metrics"]
            log(f"{s} {m}: customers {mt['distinct_customers_interrupted']}, SAIDI {mt['saidi_min_per_customer']:.2f} "
                f"min, ENS {mt['ens_kwh']:.0f} kWh, audit {r['audit_match']}, {r['runtime_s']}s")
    summ = {}
    for f in sorted(OUT.glob("R*__*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        mt = r["metrics"]
        summ[f.stem] = dict(title=r["scenario"]["title"], method=r["method"],
                            customers_interrupted=mt["distinct_customers_interrupted"],
                            customer_hours=round(mt["customer_hours_interrupted"], 2),
                            saidi_min=round(mt["saidi_min_per_customer"], 3), saifi=round(mt["saifi_per_customer"], 4),
                            caidi_min=None if mt["caidi_min"] is None else round(mt["caidi_min"], 1),
                            ens_kwh=round(mt["ens_kwh"], 1), momentary_events=mt["momentary_events"],
                            critical={k: dict(availability_window=v["availability_window"],
                                              unserved_critical_kwh=round(v["unserved_critical_kwh"], 1))
                                      for k, v in mt.get("critical", {}).items() if v["window_demand_kwh"] > 0},
                            transfer=r["transfer"], proposals=[(p["kind"], p.get("nodes") or p.get("resource"),
                                                                 p["status"]) for p in r["proposals"]],
                            backup=[{k: b.get(k) for k in ("id", "served_kwh", "fuel_used_l", "exhausted_at",
                                                           "reserve_reached_at", "island_capable")} for b in r["backup"]],
                            congestion=r["congestion"], residential_service=r["residential_service"],
                            sector_service_ok={k: v["service_ok"] for k, v in r["sector_service"].items()},
                            fleet=r["sector_service"]["DEP-1"]["fleet"], audit_match=r["audit_match"],
                            runtime_s=r["runtime_s"], provenance=r.get("provenance"))
    (OUT / "summary.json").write_text(json.dumps(summ, indent=1, default=default), encoding="utf-8")
    log(f"done; process CPU {time.process_time():.0f} s")
