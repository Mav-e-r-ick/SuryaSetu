"""
City PoC Workstream E: why are some households worse off on the Engine 1 demo day? (Evidence preserved, not changed.)
    python tools/engine1_household_impact.py [--quick] [--out DIR]
Re-runs the Engine 1 demo day exactly as run_prototype.stage_demo does (same forecaster, overrides and settings)
for the baseline and SuryaSetu runs, recomputes each home's ToD bill with suryasetu.mv.household_bills, and splits
each flexible home's bill change into
    time-shift effect    sum_t dP_t (rate_t - normal rate) dt   (moving use between tariff windows)
    energy effect        normal rate x (extra device energy - extra energy banked in stores at day end)
Writes <out>/engine1_household_impact.json (aggregates and distributions only, no meter-level series).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run_prototype as P                              # noqa: E402
from suryasetu import realdt as R                      # noqa: E402
from suryasetu.config import BLOCKS, DT_H, block_of    # noqa: E402
from suryasetu.mv import household_bills, tod_rate     # noqa: E402
from suryasetu.simulate import Override, flatten       # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--quick", action="store_true")
ap.add_argument("--out", default=str(ROOT / "results" / "city"))
a = ap.parse_args()
from suryasetu.forecast import DTForecaster            # noqa: E402

g = P.setup()
rd, dt, cfg = g["rd"], g["dt"], g["cfg"]
every = 4 if a.quick else 1
day = pd.Timestamp(R.DEMO_DAY)
price = rd.prices_latest[day.date()]
homes, actual = dt.day(day, price=price)
devs = flatten(homes)
hist = R.real_history(dt, day, 56)
fcst = DTForecaster().fit(hist)
rs = np.random.default_rng(21)                          # identical to run_prototype.stage_demo
temp_fc = actual.temp + rs.normal(0, 0.8, BLOCKS)
irr_fc = np.clip(actual.irr * rs.normal(1, 0.05, BLOCKS), 0, 1)
pred = fcst.predict(temp_fc, irr_fc, float(actual.temp.max()) + 0.5, day.dayofweek >= 5, hist[-1])
pick = lambda kind: [d.home for d in devs if d.kind == kind and d.home != dt.meena]
meena_kinds = [d.kind for d in devs if d.home == dt.meena]
overrides = [Override(h, "ac", block_of(22), block_of(23, 15)) for h in pick("ac")[2:6]] + \
            [Override(h, "pump", block_of(21, 30), block_of(22)) for h in pick("pump")[3:5]]
if "ac" in meena_kinds:
    overrides.append(Override(dt.meena, "ac", block_of(22, 15), block_of(22, 45)))
_, _, base = P.chain(day, "baseline", price=price)
_, _, ss = P.chain(day, "suryasetu", every=every, warm_every=4, price=price, fc_base=pred["uncontrolled"]["p50"],
                   overrides=overrides)
bb = household_bills(cfg, homes, actual, devs, base)
bs = household_bills(cfg, homes, actual, devs, ss, ref=base)
rate = tod_rate(cfg)
rn = cfg.tariff.normal_rs_kwh
flex = [h.idx for h in homes if h.devices]
shift = np.zeros(len(homes))
energy = np.zeros(len(homes))
kinds = {h.idx: sorted({d.kind for d in h.devices}) for h in homes}
for i, d in enumerate(devs):
    dp = ss.dev_kw[i] - base.dev_kw[i]
    shift[d.home] += float((dp * (rate - rn)).sum() * DT_H)
    banked = 0.0
    if d.kind in ("pump", "geyser", "inverter", "ev") or d.params.get("svc"):
        banked = ((ss.dev_state[i, -1] - ss.dev_state[i, 0]) - (base.dev_state[i, -1] - base.dev_state[i, 0])) / \
            d.params.get("eta", 1.0)
    energy[d.home] += rn * (float(dp.sum() * DT_H) - banked)
delta = bs - bb                                         # > 0: household pays more
chk = float(np.abs(delta[flex] - (shift[flex] + energy[flex])).max())
worse = [h for h in flex if delta[h] > 0.01]
mat = [h for h in flex if delta[h] > 1.0]
over_homes = {o.home for o in overrides}


def grp(hs):
    if not hs:
        return {}
    d = np.array([delta[h] for h in hs])
    return dict(n=len(hs), mean_rs_day=float(d.mean()), max_rs_day=float(d.max()),
                shift_effect_rs_day=float(np.mean([shift[h] for h in hs])),
                energy_effect_rs_day=float(np.mean([energy[h] for h in hs])),
                energy_dominated=int(sum(energy[h] > shift[h] for h in hs)),
                with_override=int(sum(h in over_homes for h in hs)),
                device_mix={k: int(sum(k in kinds[h] for h in hs)) for k in ("ac", "pump", "ev", "geyser", "inverter")})


out = dict(
    source="Engine 1 demo day, recomputed with run_prototype.chain and suryasetu.mv.household_bills",
    date=str(day.date()), quick=bool(a.quick), replan_minutes=15 * every,
    homes=len(homes), homes_with_devices=len(flex), decomposition_check_max_abs_rs=chk,
    worse_off=grp(worse), worse_off_material=grp(mat),
    better_off=grp([h for h in flex if delta[h] < -0.01]),
    unchanged=len([h for h in flex if abs(delta[h]) <= 0.01]),
    total_bill_change_rs_day=float(delta[flex].sum()),
    no_loss_credit_rs_day=float(np.clip(delta[flex], 0, None).sum()),
    distribution_rs_day=dict(p05=float(np.percentile(delta[flex], 5)), p50=float(np.percentile(delta[flex], 50)),
                             p95=float(np.percentile(delta[flex], 95)), max=float(delta[flex].max()),
                             min=float(delta[flex].min())),
    histogram=dict(edges=["<-5", "-5..-1", "-1..-0.01", "~0", "0.01..1", "1..5", ">5"],
                   counts=np.histogram(delta[flex], [-1e9, -5, -1, -0.01, 0.01, 1, 5, 1e9])[0].tolist()),
    note="Tariff: Engine 1 household ToD (normal Rs 6.50/kWh ASSUMED; solar hours -20 %, 18-23 h +10 % [STD]). "
         "Stored energy above the baseline at day end is credited at the normal rate (mv.household_bills).")
Path(a.out).mkdir(parents=True, exist_ok=True)
(Path(a.out) / "engine1_household_impact.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps({k: out[k] for k in ("worse_off", "worse_off_material", "unchanged", "decomposition_check_max_abs_rs")},
                 indent=1))
