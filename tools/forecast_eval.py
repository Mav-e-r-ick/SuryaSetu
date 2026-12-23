"""WP3: evaluate the forecasting service on the Surya300 malls (SYNTHETIC) against the mandatory 7-day same-hour mean
baseline and the package's own forecast, and write results/hackathon/forecast_eval/<run_id>.json.

Rolling origin: each test day is forecast at 00:00 IST from a model fitted on the days before it only.
Usage:  python tools/forecast_eval.py [--first 2026-03-16] [--refit-every 1]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from suryasetu.core import forecasting as FC  # noqa: E402
from suryasetu.s300 import business_plan as BP  # noqa: E402


def main(argv=None) -> dict:
    ap = argparse.ArgumentParser()
    ap.add_argument("--first", default=BP.SERVICE_FROM, help="first test day (needs 7 lag days and 7 training days before it)")
    ap.add_argument("--refit-every", type=int, default=1)
    a = ap.parse_args(argv)
    sites, ref = BP.history_sites()
    days = [d for d in BP.package_days() if d >= a.first]
    r = FC.evaluate(sites, days, a.refit_every, reference=ref, data_provenance="SYNTHETIC",
                    label=f"Surya300 malls {BP.MALLS[0]}..{BP.MALLS[-1]}, package days {days[0]}..{days[-1]}")
    s, b = r["results"]["service"], r["results"]["baseline_7day"]
    print(f"{r['run_id']}  ->  {r['path']}")
    print(f"load   service  MAE {s['mae_kw']:.1f} kW  WAPE {s['wape_pct']:.2f} %  P10-P90 {s['coverage_p10_p90_pct']:.1f} % ({s['coverage_verdict']}; {s['below_p10_pct']:.1f} below / {s['above_p90_pct']:.1f} above)  peak MAE {s['peak_mae_kw']:.1f} kW")
    print(f"       7-day    MAE {b['mae_kw']:.1f} kW  WAPE {b['wape_pct']:.2f} %  P10-P90 {b['coverage_p10_p90_pct']:.1f} % ({b['coverage_verdict']}; {b['below_p10_pct']:.1f} below / {b['above_p90_pct']:.1f} above)  peak MAE {b['peak_mae_kw']:.1f} kW")
    if "reference" in r["results"]:
        p = r["results"]["reference"]
        print(f"       package  MAE {p['mae_kw']:.1f} kW  WAPE {p['wape_pct']:.2f} %  P10-P90 {p['coverage_p10_p90_pct']:.1f} % ({p['coverage_verdict']}; {p['below_p10_pct']:.1f} below / {p['above_p90_pct']:.1f} above)  peak MAE {p['peak_mae_kw']:.1f} kW")
    for k, v in r["solar"].items():
        print(f"solar  {k:13s} MAE {v['mae_kw']:.1f} kW  daylight P10-P90 {v['daylight_coverage_p10_p90_pct']:.1f} % ({v['coverage_verdict']}; {v['daylight_below_p10_pct']:.1f} below / {v['daylight_above_p90_pct']:.1f} above)")
    print(json.dumps(r["skill"]), json.dumps(r["verdict"]))
    return r


if __name__ == "__main__":
    main()
