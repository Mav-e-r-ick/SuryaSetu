"""
Stage 2: four-strategy comparison on identical inputs.

    python tools/strategy_compare.py            # about 25 min on 2 cores -> results/strategy_comparison.json
                                                #                            results/strategy_config.json

Strategies: baseline (unmanaged), tariff (tariff-only), static_guarded (static local rules, corrected EV target +
readiness guard), suryasetu (forecast + LP, default settings). The ORIGINAL static rules (mode "offline") are also
run so the old and new comparisons sit side by side.

Identical across strategies: the transformer, the 251 real homes and their meters, the date, weather, prices, the
EV fleet and each EV's actual plug-in window and energy, PV, overrides (none), the warm-up days and the evaluation
windows. Only the control strategy changes. All results are SIMULATED (real 2020 meters, modelled EVs/PV).
"""
from __future__ import annotations

import json
import multiprocessing as mp
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import run_prototype as P                                          # noqa: E402
from suryasetu import mv_design as M                               # noqa: E402
from suryasetu import realdt as R                                  # noqa: E402
from suryasetu.config import DT_H                                  # noqa: E402
from suryasetu.economics import dt_economics, kit_cost             # noqa: E402
from suryasetu.simulate import flatten                             # noqa: E402

OUT = ROOT / "results" / "strategy_comparison.json"
CFG_OUT = ROOT / "results" / "strategy_config.json"
STRATS = ("baseline", "tariff", "tariff_diverse", "static_guarded", "suryasetu", "offline")
LABEL = {"baseline": "Unmanaged", "tariff": "Tariff-only (synchronised timers)",
         "tariff_diverse": "Tariff-only (diverse timers)", "static_guarded": "Static rules (guarded)",
         "suryasetu": "SuryaSetu", "offline": "Static rules (original, prior results)"}
YEAR_DAYS = [str(d.date()) for d in pd.date_range("2020-01-03", periods=52, freq="7D")]   # = annual stage
HEAVY_DAYS = json.loads((ROOT / "results" / "p_ev.json").read_text(encoding="utf-8"))["days"]             # = EV stage selection
CASES = [("year", d, 0.15) for d in YEAR_DAYS] + [("heavy", d, 0.15) for d in HEAVY_DAYS] + \
        [("heavy30", d, 0.30) for d in HEAVY_DAYS]
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


def ev_readiness(h, r):
    """Per EV at its 07:30 departure: energy held vs this morning's trip. Returns (n, ready, short_kwh)."""
    devs = flatten(h)
    n = ready = 0
    short = 0.0
    for i, d in enumerate(devs):
        if d.kind != "ev":
            continue
        pr = d.params
        dep = pr["depart_block"]
        due = pr.get("need_due", pr["need_kwh"])
        held = r.dev_state[i, dep] + r.dev_kw[i, dep] * DT_H
        gap = max(0.0, due - held)
        n += 1
        ready += gap <= 0.01
        short += gap
    return n, ready, short


def _case(arg):
    tag, date, share = arg
    d = pd.Timestamp(date)
    cfg = P.G["cfg"]
    runs = {}
    for m in STRATS:
        h, a, r = P.chain(d, m, ev_share=share)
        runs[m] = (h, a, r)
    h, a, base = runs["baseline"]
    cmp = P.compare(cfg, h, a, base, {m: runs[m][2] for m in STRATS if m != "baseline"})
    rated = cfg.dt.rating_kva * cfg.dt.power_factor
    out = dict(tag=tag, date=date, ev_share=share, tmax=float(a.temp.max()), base_kmax=float(base.net_kw.max() / rated))
    for m in STRATS:
        hh, aa, r = runs[m]
        ev = [i for i, x in enumerate(flatten(hh)) if x.kind == "ev"]
        n, ready, short = ev_readiness(hh, r)
        met = cmp["base"] if m == "baseline" else cmp[m]
        te = M.true_effect(base.net_kw, r.net_kw)
        out[m] = dict(
            peak_kw=float(r.net_kw.max()), peak_time=float(r.net_kw.argmax() / 4), kmax=met["kmax"],
            window_kwh=float(r.net_kw[M.W_START:M.W_END].sum() * DT_H),
            ev_kwh=float(r.dev_kw[ev].sum() * DT_H), ev_n=n, ev_ready=ready, ev_short_kwh=short,
            unmet_ev_kwh=met["unmet_ev_kwh"], warm_k_hours=met["warm_k_hours"],
            cost=met["cost"], lol=met["lol"], hotspot=met["hotspot"], blocks80=met["blocks80"], blocks100=met["blocks100"],
            hh_saving_rs=met.get("hh_saving_rs", 0.0), no_loss_credit_rs=met.get("no_loss_credit_rs", 0.0),
            kwh=met["kwh"], aligned={k: te[k] for k in (*M.METRICS, "peak_demand_change_kw", "rebound_peak_kw",
                                                        "rebound_pos_kwh")},
            net=r.net_kw.round(2).tolist())
    return out


def _ci(x, seed=1, n=4000):
    x = np.asarray(x, float)
    rng = np.random.default_rng(seed)
    bs = [rng.choice(x, len(x)).mean() for _ in range(n)]
    return [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]


def summarise(rows, pv):
    out = {}
    yr = 365 / len(rows)
    base = rows[0]["baseline"]
    for m in STRATS:
        g = lambda k: np.array([r[m][k] for r in rows])
        gb = lambda k: np.array([r["baseline"][k] for r in rows])
        ga = lambda k: np.array([r[m]["aligned"][k] for r in rows])
        heavy = np.array([r["base_kmax"] >= 0.8 for r in rows])
        cut = gb("peak_kw") - g("peak_kw")
        s = dict(
            label=LABEL[m], days=len(rows),
            peak_kw_mean=float(g("peak_kw").mean()), peak_cut_kw_mean=float(cut.mean()), peak_cut_kw_ci95=_ci(cut),
            peak_cut_kw_days_ge80=float(cut[heavy].mean()) if heavy.any() else None, days_ge80=int(heavy.sum()),
            max_loading_pct=float(g("kmax").max() * 100), hours80_yr=float(g("blocks80").sum() * yr / 4),
            hours100_yr=float(g("blocks100").sum() * yr / 4), lol_h_yr=float(g("lol").sum() * yr),
            window_kwh_day=float(g("window_kwh").mean()),
            window_avg_cut_kw=float(ga("window_avg_kw").mean()), peak_interval_cut_kw=float(ga("peak_interval_kw").mean()),
            rebound_kwh_day=float(ga("rebound_kwh").mean()), rebound_pos_kwh_day=float(ga("rebound_pos_kwh").mean()),
            new_peak_outside_window_days=int((ga("rebound_peak_kw") > 0.5).sum()),
            new_peak_outside_window_kw_mean=float(np.clip(ga("rebound_peak_kw"), 0, None).mean()),
            solar_added_kwh_day=float(ga("solar_added_kwh").mean()), net_energy_kwh_day=float(ga("net_energy_kwh").mean()),
            ev_kwh_day=float(g("ev_kwh").mean()),
            ev_readiness_pct=float(g("ev_ready").sum() / max(g("ev_n").sum(), 1) * 100),
            ev_short_kwh_day=float(g("ev_short_kwh").mean()), unmet_ev_kwh_day_engine=float(g("unmet_ev_kwh").mean()),
            ac_warm_k_hours_day=float(g("warm_k_hours").mean()),
            purchase_cost_rs_day=float(g("cost").mean()),
            purchase_saving_rs_yr=float((gb("cost") - g("cost")).mean() * 365),
            hh_tod_saving_rs_yr=float(g("hh_saving_rs").mean() * 365),
            no_loss_credit_rs_yr=float(g("no_loss_credit_rs").mean() * 365),
        )
        s["discom_value_before_costs_rs_yr"] = s["purchase_saving_rs_yr"] - s["hh_tod_saving_rs_yr"] - s["no_loss_credit_rs_yr"]
        out[m] = s
    # economics: what each strategy needs, [ASSUME] tagged in economics.py
    full = kit_cost(pv["ev_homes"], pv["ac_controllers"], pv["pump_relays"])
    hb = out["baseline"]["hours100_yr"]
    out["tariff_diverse"]["economics"] = dict(model="As tariff-only (synchronised); timers differ between homes",
                                              discom_net_rs_yr=out["tariff_diverse"]["discom_value_before_costs_rs_yr"],
                                              capex_rs=0)
    out["tariff"]["economics"] = dict(
        model="Tariff-only: households' own charger/pump timers under the existing ToD tariff. No DISCOM kit, no "
              "SuryaSetu fee, no incentives [ASSUME]. DISCOM net = purchase saving - ToD revenue given up.",
        discom_net_rs_yr=out["tariff"]["discom_value_before_costs_rs_yr"], capex_rs=0)
    e = dt_economics(out["static_guarded"]["purchase_saving_rs_yr"], full, hb, out["static_guarded"]["max_loading_pct"], 0,
                     software_rs_yr=0, tod_loss_rs_yr=out["static_guarded"]["hh_tod_saving_rs_yr"],
                     credit_rs_yr=out["static_guarded"]["no_loss_credit_rs_yr"], fee_share=0.0)
    out["static_guarded"]["economics"] = dict(model="Static rules: same relays/controllers and gateway as SuryaSetu, "
                                              "same incentives, no cloud fee [ASSUME]", **e)
    e = dt_economics(out["suryasetu"]["purchase_saving_rs_yr"], full, hb, out["suryasetu"]["max_loading_pct"], 0,
                     tod_loss_rs_yr=out["suryasetu"]["hh_tod_saving_rs_yr"],
                     credit_rs_yr=out["suryasetu"]["no_loss_credit_rs_yr"])
    out["suryasetu"]["economics"] = dict(model="SuryaSetu: full kit, incentives, cloud Rs 12k/yr, 30% fee (as the "
                                         "annual stage)", **e)
    return out


def incremental(rows, a="suryasetu", b="tariff"):
    """Paired per-day difference a - b (positive = a better for cuts/savings), with bootstrap 95% CI."""
    def pair(f):
        x = np.array([f(r, a) - f(r, b) for r in rows])
        return dict(mean=float(x.mean()), ci95=_ci(x), better_days=int((x > 0).sum()), days=len(x))
    return dict(
        peak_cut_kw=pair(lambda r, m: -r[m]["peak_kw"]),
        window_avg_cut_kw=pair(lambda r, m: r[m]["aligned"]["window_avg_kw"]),
        peak_interval_cut_kw=pair(lambda r, m: r[m]["aligned"]["peak_interval_kw"]),
        window_kwh_less=pair(lambda r, m: -r[m]["window_kwh"]),
        new_peak_outside_window_kw_less=pair(lambda r, m: -max(r[m]["aligned"]["rebound_peak_kw"], 0)),
        lol_h_less=pair(lambda r, m: -r[m]["lol"]),
        purchase_saving_rs_day=pair(lambda r, m: -r[m]["cost"]),
        ev_short_kwh_less=pair(lambda r, m: -r[m]["ev_short_kwh"]),
    )


def main():
    g = P.setup()
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                                capture_output=True, text=True).stdout.strip())
    cfg = g["cfg"]
    config = dict(
        generated=time.strftime("%Y-%m-%d %H:%M"), git_commit=commit, working_tree_dirty=dirty,
        strategies=LABEL, evaluation_window=f"{M.W_START // 4:02d}:00-24:00", peak_interval="4 blocks of the window with "
        "the highest baseline", cases=dict(year=YEAR_DAYS, heavy=HEAVY_DAYS, heavy30=HEAVY_DAYS),
        ev_share=dict(year=0.15, heavy=0.15, heavy30=0.30), pv_share=R.PV_SHARE, ev_stochastic=R.EV_STOCHASTIC,
        seeds=dict(dt=4417, ev_fleet=11, ev_day="home*10007 + day + 1e6", heavy_days="as results/p_ev.json"),
        engine=dict(replan_blocks=4, warm_days=P.WARM_DAYS, warm_replan_blocks=12,
                    rating_kva=cfg.dt.rating_kva, power_factor=cfg.dt.power_factor),
        tariff=dict(normal_rs_kwh=cfg.tariff.normal_rs_kwh, solar_hours=cfg.tariff.solar_hours,
                    peak_hours=cfg.tariff.peak_hours, solar_discount=cfg.tariff.solar_discount,
                    peak_premium=cfg.tariff.peak_premium),
        prices="IEX DAM 2024, same calendar date", homes=g["n"], provenance=g["dt"].provenance())
    CFG_OUT.write_text(json.dumps(config, indent=1, default=str), encoding="utf-8")
    log(f"{len(CASES)} cases x {len(STRATS)} strategies")
    rows = []
    with mp.get_context("fork").Pool(2) as pool:
        for o in pool.imap_unordered(_case, CASES):
            rows.append(o)
            log(f"{o['tag']} {o['date']} done")
    rows.sort(key=lambda r: (r["tag"], r["date"]))
    pv = g["dt"].provenance()
    res = dict(label="SIMULATED: real 2020 meters (251 homes from 84), modelled EVs/PV; one transformer",
               config_file=str(CFG_OUT.relative_to(ROOT)))
    for tag in ("year", "heavy", "heavy30"):
        rr = [r for r in rows if r["tag"] == tag]
        res[tag] = dict(summary=summarise(rr, pv), suryasetu_vs_tariff=incremental(rr),
                        suryasetu_vs_tariff_diverse=incremental(rr, "suryasetu", "tariff_diverse"),
                        static_vs_tariff_diverse=incremental(rr, "static_guarded", "tariff_diverse"),
                        suryasetu_vs_static=incremental(rr, "suryasetu", "static_guarded"),
                        static_vs_tariff=incremental(rr, "static_guarded", "tariff"))
    old = json.loads((ROOT / "results" / "p_annual.json").read_text(encoding="utf-8"))["annual"]
    res["old_vs_new"] = dict(
        note="Old = results/p_annual.json (26 Nov run, same 52 days). New = this run.",
        suryasetu_peak_cut_kw=dict(old=old["peak_cut_kw_mean"], new=res["year"]["summary"]["suryasetu"]["peak_cut_kw_mean"]),
        static_original_peak_cut_kw=dict(old=old["offline_peak_cut_kw_mean"],
                                         new=res["year"]["summary"]["offline"]["peak_cut_kw_mean"]),
        static_guarded_peak_cut_kw=res["year"]["summary"]["static_guarded"]["peak_cut_kw_mean"],
        tariff_peak_cut_kw=res["year"]["summary"]["tariff"]["peak_cut_kw_mean"],
        tariff_diverse_peak_cut_kw=res["year"]["summary"]["tariff_diverse"]["peak_cut_kw_mean"])
    res["days"] = [{k: v for k, v in r.items() if k not in STRATS} |
                   {m: {k: v for k, v in r[m].items() if k != "net"} for m in STRATS} for r in rows]
    res["series"] = {f"{r['tag']}:{r['date']}": {m: r[m]["net"] for m in STRATS} for r in rows if r["tag"] != "year"}
    OUT.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    log(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
