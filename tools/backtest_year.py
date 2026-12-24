"""
WP5 — 12-month backtest of one Business mall with M&V, in one command:

    python tools/backtest_year.py --site SITE-281 --tariff MH_TPC-D_HT-II-Commercial_FY2025-26.json --year 2025
    python tools/backtest_year.py --site SITE-035 --year 2025      (a Surya300 home, LT I (B) Residential)
    python tools/backtest_year.py --site SITE-300 --year 2025      (the fertiliser plant, HT I Industry)

--year 2025 is the financial year April 2025 - March 2026; the year before it is the baseline (M&V) year.
Writes results/hackathon/backtest/<run_id>/ (see suryasetu/backtest/report.py) and prints the headline.
--tariff defaults to the site's category (mall HT II, home LT I (B), plant HT I).
--sensitivity (malls only) also runs a better-run baseline (cooling starts 1 h before opening) and adds it to the report.
Needs the Surya300 package (SURYASETU_DATA_ROOT or surya300_path.txt) and the NASA POWER Mumbai files
(tools/fetch_nasa_power.py, or bash data/fetch_data.sh).
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SURYASETU_PRODUCT_ROOT", tempfile.mkdtemp(prefix="ss_product_"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", default="SITE-281")
    ap.add_argument("--tariff", default=None, help="tariff file (default: the site category's TPC-D FY2025-26 version)")
    ap.add_argument("--year", type=int, default=2025)
    ap.add_argument("--n-boot", type=int, default=400, help="M&V bootstrap replicates")
    ap.add_argument("--baseline-early-start", type=float, default=0.0, help="hours the usual controller starts before opening")
    ap.add_argument("--sensitivity", action="store_true", help="also run the baseline with a 1 h early start")
    ap.add_argument("--out", default=None, help="output root (default results/hackathon/backtest)")
    a = ap.parse_args(argv)
    from suryasetu.backtest import report as RP
    from suryasetu.backtest import runner as BR
    a.tariff = a.tariff or BR.tariff_for(a.site)
    if a.sensitivity and BR.site_kind(a.site) != "Mall":
        ap.error("--sensitivity (early-start cooling) applies to malls only")
    cfg = BR.Config.for_year(a.site, a.tariff, a.year, baseline_early_start_h=a.baseline_early_start, n_boot=a.n_boot)
    cmd = (f"python tools/backtest_year.py --site {a.site} --tariff {a.tariff} --year {a.year} --n-boot {a.n_boot}"
           + (f" --baseline-early-start {a.baseline_early_start:g}" if a.baseline_early_start else "")
           + (" --sensitivity" if a.sensitivity else ""))
    t0 = time.time()

    def prog(k, n, r):
        if k % 30 == 0 or k == n:
            print(f"  day {k}/{n} {r['date']}  {time.time() - t0:.0f}s", flush=True)
    sens = None
    if a.sensitivity:
        print("sensitivity: baseline cooling starts 1 h before opening")
        s_cfg = replace(cfg, baseline_early_start_h=1.0)
        s_sim = BR.simulate(s_cfg, prog)
        s_out = RP.write(s_sim, None, cmd.replace(" --sensitivity", "") + " --baseline-early-start 1", a.out)
        sv = s_out["statement"]
        sens = dict(run_id=sv["run_id"], true=sv["headline"]["simulated_true_saving_inr"], placebo=sv["placebo"]["passed"],
                    **sv["headline"]["verified_saving_inr"])
        print(f"  -> {s_out['folder']}")
    print(f"{cfg.site_id} {cfg.start}..{cfg.end} (baseline year from {cfg.pre_start})")
    sim = BR.simulate(cfg, prog)
    out = RP.write(sim, None, cmd, a.out, sens)
    st = out["statement"]
    h, v = st["headline"], st["headline"]["verified_saving_inr"]
    print(f"run {st['run_id']}  ->  {out['folder']}")
    print(f"{st['banner']}")
    print(f"verified saving P10 / P50 / P90: Rs {v['p10']:,.0f} / {v['p50']:,.0f} / {v['p90']:,.0f}"
          f"  (simulated true Rs {h['simulated_true_saving_inr']:,.0f}, inside range: {h['true_inside_verified_range']})")
    print(f"placebo {'PASSED' if st['placebo']['passed'] else 'FAILED'}; ledger {'ok' if st['ledger']['ok'] else 'FAILED'}; "
          f"bad months {len(st['bad_months'])}; {time.time() - t0:.0f}s")
    return out


if __name__ == "__main__":
    main()
