"""Multi-transformer feeder results for the platform's DISCOM views (V2).

    python tools/platform_feeder.py            # ~several minutes on 2 cores; needs data/external

Runs the EXISTING, unchanged Stage 4A/4B feeder engine (suryasetu.feeder, suryasetu.feeder_opt) on feeder
configuration `s4b_head_tight` (three DTs of 250 / 160 / 100 kVA; the 11 kV head limited to 331.5 kVA, i.e. 0.65 x the
sum of DT ratings) for the platform demo day, in three strategies on identical inputs:

  baseline      unmanaged (run_prototype.chain "baseline")
  independent   the SuryaSetu optimiser on each DT separately, blind to the shared head limit
  coordinated   one feeder-wide plan (feeder_opt.chain_feeder) that respects the head limit and every DT

Writes results/platform/feeder_fdr2.json: DT-level and head-level AGGREGATES only (no household rows), so the file is
public-safe. Active-power accounting only: no voltage, losses or reactive power (the engine's own stated limit).
"""
from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
warnings.filterwarnings("ignore")

CONFIG = "s4b_head_tight"
DAY = "2020-06-19"
OUT = ROOT / "results" / "platform" / "feeder_fdr2.json"


def main(day=DAY):
    import run_prototype as P
    from suryasetu import feeder as F
    from suryasetu import feeder_opt as FO
    from suryasetu import realdt as R
    from suryasetu import thermal as TH
    from suryasetu.config import DT_H, TransformerCfg
    from suryasetu.simulate import flatten

    t0 = time.time()
    rd = R.load_real(verbose=False)
    net = F.Network(F.FeederConfig.load(CONFIG), rd)
    cfg = net.cfg
    d = pd.Timestamp(day)
    tids = [t.id for t in cfg.transformers]
    lim = FO.shared_limits(cfg)
    out = dict(config=CONFIG, day=day, generated=time.strftime("%Y-%m-%d %H:%M"),
               label="SIMULATED feeder (Stage 4A/4B engine, unchanged): household loads REAL 2020 CEEW meters "
                     "(repeated); EV, PV, devices and enrolment MODELLED; delivery SIMULATED. Active-power "
                     "accounting only - no voltage, losses or reactive power.",
               feeder=dict(id=cfg.feeder.id, head_capacity_kva=cfg.feeder.head_capacity_kva,
                           head_power_factor=cfg.feeder.head_power_factor, head_limit_kw=cfg.head_limit_kw(),
                           voltage_kv=cfg.feeder.voltage_kv, description=cfg.feeder.description),
               branches=[dict(id=b.id, parent=b.parent, description=b.description) for b in cfg.branches],
               transformers={}, strategies={}, runtime_s={})
    homes0, acts = {}, {}
    for t in cfg.transformers:
        h, a = net.dt[t.id].day(d)
        homes0[t.id], acts[t.id] = h, a
        devs = flatten(h)
        fc = R.persistence_forecast(net.dt[t.id], d)
        out["transformers"][t.id] = dict(
            id=t.id, branch=t.branch, rating_kva=t.rating_kva, power_factor=t.power_factor,
            limit_kw=t.rating_kva * t.power_factor * t.capacity_limit_pu, homes=len(h),
            pv_homes=int((np.asarray(a.solar_kw).max(1) > 0).sum()),
            devices={k: int(sum(dv.kind == k for dv in devs)) for k in ("ac", "pump", "ev", "geyser", "inverter")},
            solar_kw=np.round(a.solar_kw.sum(0), 3).tolist(),
            forecast_kw=np.round(fc, 3).tolist(), temp_c=np.round(a.temp, 2).tolist())
    runs = {}
    t1 = time.time()
    runs["baseline"] = {t: P.chain(d, "baseline", dtx=net.dt[t], cfg=net.txcfg[t])[2] for t in tids}
    out["runtime_s"]["baseline"] = round(time.time() - t1, 1)
    t1 = time.time()
    runs["independent"] = {}
    for t in tids:
        enrol = net.scen[t].enrol_fn(net.dt[t])
        runs["independent"][t] = P.chain(d, "suryasetu", dtx=net.dt[t], cfg=net.txcfg[t], enrol=enrol)[2]
    out["runtime_s"]["independent"] = round(time.time() - t1, 1)
    t1 = time.time()
    res, fr = FO.chain_feeder(net, d, "coordinated", lim)
    runs["coordinated"] = {t: r for (h, a, r), t in zip(res, tids)}
    out["runtime_s"]["coordinated"] = round(time.time() - t1, 1)
    out["coordination"] = dict(replans=len(fr.logs), relaxed_replans=sum(l["status"] == "relaxed" for l in fr.logs),
                               solve_s=round(fr.solve_s, 2))
    head_lim = cfg.head_limit_kw()
    for m, rr in runs.items():
        tx = {}
        for t in cfg.transformers:
            r = rr[t.id]
            net_kw = np.asarray(r.net_kw, float)
            lim_kw = out["transformers"][t.id]["limit_kw"]
            th = TH.day_cycle(np.maximum(net_kw, 0) / t.power_factor / t.rating_kva, acts[t.id].temp,
                              TransformerCfg(rating_kva=t.rating_kva, power_factor=t.power_factor))
            base = np.asarray(runs["baseline"][t.id].net_kw, float)
            tx[t.id] = dict(net_kw=np.round(net_kw, 3).tolist(), peak_kw=float(net_kw.max()),
                            peak_at=int(net_kw.argmax()), peak_loading_pct=float(net_kw.max() / (t.rating_kva *
                                                                                                    t.power_factor) * 100),
                            intervals_above_80=int((net_kw > 0.8 * t.rating_kva * t.power_factor).sum()),
                            intervals_above_limit=int((net_kw > lim_kw + 1e-6).sum()),
                            import_kwh=float(np.clip(net_kw, 0, None).sum() * DT_H),
                            export_kwh=float(np.clip(-net_kw, 0, None).sum() * DT_H),
                            max_hotspot_c=float(np.max(th["hotspot"])), loss_of_life_h=float(th["loss_of_life_h"]),
                            new_peak_vs_baseline_kw=float(max(0.0, net_kw.max() - base.max())),
                            rebound_kwh=float(np.clip(net_kw - base, 0, None).sum() * DT_H),
                            ev_short_kwh=float((r.unmet or {}).get("ev_kwh", 0.0)),
                            ac_kelvin_blocks=float((r.unmet or {}).get("ac_kelvin_blocks", 0.0)))
        head = sum(np.asarray(rr[t].net_kw, float) for t in tids)
        out["strategies"][m] = dict(
            transformers=tx, head_kw=np.round(head, 3).tolist(), head_peak_kw=float(head.max()),
            head_peak_at=int(head.argmax()), sum_of_dt_peaks_kw=float(sum(tx[t]["peak_kw"] for t in tids)),
            head_intervals_above_limit=int((head > head_lim + 1e-6).sum()),
            head_exceedance_kw_max=float(max(0.0, head.max() - head_lim)),
            all_limits_met=bool((head <= head_lim + 1e-6).all() and all(tx[t]["intervals_above_limit"] == 0
                                                                          for t in tids)))
    out["runtime_s"]["total"] = round(time.time() - t0, 1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out), encoding="utf-8")
    s = out["strategies"]
    print({m: (round(v["head_peak_kw"], 1), v["head_intervals_above_limit"], v["all_limits_met"]) for m, v in s.items()},
          out["runtime_s"])


if __name__ == "__main__":
    main(*sys.argv[1:2])
