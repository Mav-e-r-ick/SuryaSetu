"""
Stage 3 diagnostic: why the Stage 1 event-day M&V campaign intervals miss the truth in the scenario sweep.

    python tools/scenario_mv_check.py        (needs results/scenario_cache from tools/scenario_sweep.py)

The M&V method (suryasetu/mv_design.py) is NOT changed. This script re-runs it on the cached sweep days and splits the
per-day error into the 26 fortnightly "year" days and the 6 "heavy" days (chosen because they are the year's most
loaded days). It also re-runs the campaign with only the fortnightly days as events.
Writes results/scenario_mv_check.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from suryasetu import mv_design as M  # noqa: E402
import scenario_sweep as S  # noqa: E402

CACHE = ROOT / "results" / "scenario_cache"
METRIC = "window_avg_kw"


def run(name, strat, only_tag=None):
    z = np.load(CACHE / f"{name}_baseline_year.npz")
    dates = [str(x.date()) for x in pd.to_datetime(z["dates"])]
    base = z["net"]
    X = np.column_stack([np.ones(len(base)), z["tmax"], z["tmin"], z["weekend"].astype(float)])
    idx = {d: i for i, d in enumerate(dates)}
    cases = [(d, "year") for d in S.YEAR_SAMPLE] + [(d, "heavy") for d in S.HEAVY]
    Y, mask, tag = base.copy(), np.zeros(len(base), bool), {}
    for d, t in cases:
        if only_tag and t != only_tag:
            continue
        r = json.loads((CACHE / f"case_{name}_{d}_{t}.json").read_text(encoding="utf-8"))
        Y[idx[d]] = np.asarray(r[strat]["net"])
        mask[idx[d]] = True
        tag[idx[d]] = t
    ev = M.event_day_verify(Y, X, mask, seed=7)
    per = {"year": [], "heavy": []}
    truth_all = []
    for j, di in enumerate(ev.event_days):
        t = M.true_effect(base[di], Y[di], pk=ev.peak_blocks[j])[METRIC]
        truth_all.append(t)
        per[tag[di]].append((ev.estimates[METRIC][j] - t, ev.pi_lo[METRIC][j] <= t <= ev.pi_hi[METRIC][j]))
    c = ev.campaign[METRIC]
    out = dict(campaign_estimate=c["est"], campaign_lo90=c["lo"], campaign_hi90=c["hi"],
               campaign_true=float(np.mean(truth_all)),
               campaign_covered=bool(c["lo"] <= np.mean(truth_all) <= c["hi"]))
    for t, v in per.items():
        if v:
            out[f"{t}_days"] = len(v)
            out[f"{t}_mean_error_kw"] = float(np.mean([e for e, _ in v]))
            out[f"{t}_coverage_pct"] = float(np.mean([k for _, k in v]) * 100)
    return out


def main():
    res = {}
    for n in S.ORDER:
        res[n] = {}
        for m in ("tariff_diverse", "static_guarded", "suryasetu"):
            res[n][m] = dict(all_32_days=run(n, m), year_26_days_only=run(n, m, "year"))
        a, y = res[n]["suryasetu"]["all_32_days"], res[n]["suryasetu"]["year_26_days_only"]
        print(f"{n:20s} year err {a['year_mean_error_kw']:+5.2f} cov {a['year_coverage_pct']:3.0f}% | heavy err "
              f"{a['heavy_mean_error_kw']:+6.2f} cov {a['heavy_coverage_pct']:3.0f}% | year-only campaign covered "
              f"{y['campaign_covered']}")
    out = ROOT / "results" / "scenario_mv_check.json"
    out.write_text(json.dumps(dict(
        metric=METRIC, method="suryasetu/mv_design.py event_day_verify (unchanged), seed 7",
        note="heavy days are selected on the outcome (the year's most loaded days); the weather-regression baseline "
             "under-predicts them, so the effect is under-credited there", scenarios=res), indent=1), encoding="utf-8")
    print("wrote", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
