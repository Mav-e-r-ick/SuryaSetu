"""Run every SuryaSetu V3 facility case (site MILP, unchanged scheduler) with and without a DISCOM evening signal and
store the results in results/v3/cases.json.   python tools/v3_cases.py   (≈ 4-6 min on 2 cores)"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from suryasetu.v3 import cases as C  # noqa: E402

SIGNAL = 3.0   # ASSUMED DISCOM evening adder, Rs/kWh, 18:00-23:00


def main():
    out = dict(label="SuryaSetu V3 facility cases: design day 2020-06-19 (NASA POWER Mathura weather); equipment from the "
                     "V3 library (ASSUMED engineering ranges); schedules MODELLED by the site MILP; delivery SIMULATED.",
               signal_rs_kwh=SIGNAL, cases={})
    for cid in C.CASES:
        t = time.time()
        out["cases"][cid] = dict(site=C.run_case(cid), network=C.run_case(cid, network_signal=SIGNAL))
        print(cid, f"{time.time() - t:.0f}s", flush=True)
    p = ROOT / "results" / "v3" / "cases.json"
    p.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print("wrote", p, p.stat().st_size // 1024, "kB")


if __name__ == "__main__":
    main()
