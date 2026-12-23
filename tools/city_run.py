"""
City PoC: five-way comparison of the reference city on its representative binding scenarios.
    python tools/city_run.py                      # all scenarios of cities/reference_city.json
    python tools/city_run.py S1_head S2_local     # selected scenarios
Writes results/city/<scenario>.json and results/city/summary.json (aggregates and synthetic sector data only; the
residential part is reported as feeder-level series and household distributions, no meter-level data).
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from suryasetu import realdt as R                  # noqa: E402
from suryasetu.city_orch import METHODS, CityRun   # noqa: E402

OUT = ROOT / "results" / "city"
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


def summary_row(res):
    rows = {}
    for m, r in res["methods"].items():
        n = r["nodes"]
        lim = {k: v for k, v in n.items() if v.get("limit_kw") is not None}
        rows[m] = dict(
            city_peak_kw=n["GRID-33"]["peak_kw"],
            total_overload_kwh=round(sum(v["overload_kwh"] for v in lim.values()), 2),
            nodes_overloaded=sorted(k for k, v in lim.items() if v["binding"]),
            worst_loading_pct=round(max(v["max_loading_pct"] for v in lim.values()), 1),
            residential=dict((k, r["residential"][k]) for k in ("ev_n", "ev_ready", "ev_short_kwh", "ac_warm_k_hours",
                                                                 "worse_off", "worse_off_material", "homes_with_devices")),
            sector_service_all_met={a: o["all_service_constraints_met"] for a, o in r["sectors"]["assets"].items()},
            service_protection_kwh=round(sum(o["service_protection_kwh"] for o in r["sectors"]["assets"].values()), 2),
            fleet_ready=r["sectors"]["assets"]["DEP-1"].get("fleet"),
            runtime_s=r["runtime_s"])
    return rows


if __name__ == "__main__":
    city = json.loads((ROOT / "cities" / "reference_city.json").read_text(encoding="utf-8"))
    scen = sys.argv[1:] or list(city["scenarios"])
    OUT.mkdir(parents=True, exist_ok=True)
    rd = R.load_real(verbose=False)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "suryasetu", "cities", "tools"], cwd=ROOT,
                                capture_output=True, text=True).stdout.strip())
    for s in scen:
        log(f"scenario {s}")
        res = CityRun("reference_city", s, rd, log=log).run(METHODS)
        res["provenance"] = dict(commit=commit, code_modified_since_commit=dirty, generated=time.strftime("%Y-%m-%d %H:%M"),
                                 command="python tools/city_run.py " + " ".join(sys.argv[1:]))
        (OUT / f"{s}.json").write_text(json.dumps(res, separators=(",", ":"), default=float), encoding="utf-8")
        log(f"scenario {s} done in {res['wall_s']}s")
    summ = {}
    for f in sorted(OUT.glob("S*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        summ[f.stem] = dict(purpose=r["scenario"].get("purpose"), date=r["date"], feeder=r["residential"]["feeder"],
                            forecast_constraints=r["forecast_constraints"], methods=summary_row(r),
                            provenance=r.get("provenance"))
    (OUT / "summary.json").write_text(json.dumps(summ, indent=1, default=float), encoding="utf-8")
    log("summary written")
