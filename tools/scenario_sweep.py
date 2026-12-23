"""
Stage 3: transformer-loading sensitivity across explicit scenarios, four strategies each.

    python tools/scenario_catalogue.py      # writes scenarios/*.json (already committed)
    python tools/scenario_sweep.py          # about 2-3 h on 2 cores -> results/scenario_sweep.json (+ _config.json)

For every scenario in scenarios/*.json:
  1. the UNMANAGED year (all 366 days) -> calculated loading statistics (no optimiser, cheap);
  2. four strategies (unmanaged, tariff-only with diverse timers, guarded static rules, SuryaSetu) on the same
     sampled days: 26 fortnightly days of 2020 + the 6 heaviest days of the original DT (results/p_ev.json);
  3. Stage 1 event-day M&V on those days (unchanged method): campaign estimate, 90% interval, true value.

Identical inputs across strategies within a scenario: the same RealDT (households, meters, EVs, PV), the same day,
weather, prices, enrolment and warm-up. All results SIMULATED (real 2020 meters; modelled EVs/PV).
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
sys.path.insert(0, str(ROOT / "tools"))

import run_prototype as P                                      # noqa: E402
from strategy_compare import _ci, ev_readiness                 # noqa: E402  (Stage 2 harness)
from suryasetu import mv_design as M                           # noqa: E402
from suryasetu import realdt as R                              # noqa: E402
from suryasetu.config import DT_H                              # noqa: E402
from suryasetu.scenario import SCENARIO_DIR, Scenario, baseline_year, loading, loading_summary  # noqa: E402
from suryasetu.simulate import flatten                         # noqa: E402

OUT = ROOT / "results" / "scenario_sweep.json"
CFG_OUT = ROOT / "results" / "scenario_sweep_config.json"
CACHE = ROOT / "results" / "scenario_cache"                    # git-ignored (derived from CEEW meters)
STRATS = ("baseline", "tariff_diverse", "static_guarded", "suryasetu")
LABEL = {"baseline": "Unmanaged", "tariff_diverse": "Tariff-only (diverse timers)",
         "static_guarded": "Static rules (guarded)", "suryasetu": "SuryaSetu"}
YEAR_SAMPLE = [str(d.date()) for d in pd.date_range("2020-01-03", periods=52, freq="7D")][::2]   # 26 fortnightly
HEAVY = json.loads((ROOT / "results" / "p_ev.json").read_text(encoding="utf-8"))["days"]
ORDER = ["original_dt4417", "density_low", "density_high", "ev_low", "ev_high", "pv_low", "pv_high",
         "enrol_25", "enrol_50", "diversity_resample"]
RD = None
_DT = {}
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


def scenario_dt(name):
    if name not in _DT:
        sc = Scenario.load(name)
        dt, cfg = sc.build(RD)
        _DT[name] = (sc, dt, cfg, sc.enrol_fn(dt))
    return _DT[name]


def _case(arg):
    name, date, tag = arg
    sc, dt, cfg, enrol = scenario_dt(name)
    d = pd.Timestamp(date)
    runs = {m: P.chain(d, m, dtx=dt, cfg=cfg, enrol=None if m == "baseline" else enrol) for m in STRATS}
    h, a, base = runs["baseline"]
    cmp = P.compare(cfg, h, a, base, {m: runs[m][2] for m in STRATS if m != "baseline"})
    out = dict(scenario=name, date=date, tag=tag)
    for m in STRATS:
        hh, aa, r = runs[m]
        K = loading(r.net_kw, cfg.dt.rating_kva, cfg.dt.power_factor)
        n, ready, short = ev_readiness(hh, r)
        ev = [i for i, x in enumerate(flatten(hh)) if x.kind == "ev"]
        te = M.true_effect(base.net_kw, r.net_kw)
        met = cmp["base"] if m == "baseline" else cmp[m]
        outside = ~M.window_mask()
        out[m] = dict(
            peak_kw=float(r.net_kw.max()), kmax=float(K.max()), kmean=float(K.mean()),
            b80=int((K > 0.8).sum()), b90=int((K > 0.9).sum()), b100=int((K > 1.0).sum()),
            window_kwh=float(r.net_kw[M.W_START:M.W_END].sum() * DT_H),
            ev_kwh=float(r.dev_kw[ev].sum() * DT_H) if ev else 0.0, ev_n=n, ev_ready=ready, ev_short_kwh=short,
            outside_peak_kw=float(r.net_kw[outside].max()), outside_peak_hour=float(np.where(outside)[0][r.net_kw[outside].argmax()] / 4),
            cost=met["cost"], lol=met["lol"], hh_saving_rs=met.get("hh_saving_rs", 0.0),
            no_loss_credit_rs=met.get("no_loss_credit_rs", 0.0), warm_k_hours=met["warm_k_hours"],
            aligned={k: te[k] for k in (*M.METRICS, "peak_demand_change_kw", "rebound_peak_kw")},
            net=r.net_kw.round(3).tolist())
    return out


def summarise(rows, cfg):
    yr_rows = [r for r in rows if r["tag"] == "year"]
    hv_rows = [r for r in rows if r["tag"] == "heavy"]
    yr = 365 / max(len(yr_rows), 1)
    out = {}
    for m in STRATS:
        g = lambda k, rr=yr_rows: np.array([r[m][k] for r in rr])
        ga = lambda k, rr=yr_rows: np.array([r[m]["aligned"][k] for r in rr])
        gb = lambda k, rr=yr_rows: np.array([r["baseline"][k] for r in rr])
        cut = gb("peak_kw") - g("peak_kw")
        hcut = gb("peak_kw", hv_rows) - g("peak_kw", hv_rows)
        heavy_in_sample = gb("kmax") >= 0.8
        newp = ga("rebound_peak_kw") > 0.5
        s = dict(
            label=LABEL[m],
            max_loading_pct=float(max(g("kmax").max(), g("kmax", hv_rows).max()) * 100),
            mean_loading_pct=float(g("kmean").mean() * 100), mean_daily_max_pct=float(g("kmax").mean() * 100),
            hours_above_80_yr=float(g("b80").sum() * DT_H * yr), hours_above_90_yr=float(g("b90").sum() * DT_H * yr),
            hours_above_100_yr=float(g("b100").sum() * DT_H * yr),
            heavy_hours_above_100=float(g("b100", hv_rows).sum() * DT_H),
            peak_cut_kw=float(cut.mean()), peak_cut_kw_ci95=_ci(cut) if m != "baseline" else [0.0, 0.0],
            peak_cut_kw_heavy6=float(hcut.mean()),
            peak_cut_kw_sample_days_ge80=float(cut[heavy_in_sample].mean()) if heavy_in_sample.any() else None,
            sample_days_ge80=int(heavy_in_sample.sum()),
            new_peak_days=int(newp.sum()), new_peak_kw_mean=float(np.clip(ga("rebound_peak_kw"), 0, None).mean()),
            new_peak_kw_when_present=float(ga("rebound_peak_kw")[newp].mean()) if newp.any() else 0.0,
            new_peak_hour_median=float(np.median(g("outside_peak_hour")[newp])) if newp.any() else None,
            ev_kwh_day=float(g("ev_kwh").mean()),
            ev_readiness_pct=float(g("ev_ready").sum() / max(g("ev_n").sum(), 1) * 100) if g("ev_n").sum() else None,
            ev_short_kwh_day=float(g("ev_short_kwh").mean()),
            window_avg_cut_kw=float(ga("window_avg_kw").mean()), window_kwh_day=float(g("window_kwh").mean()),
            peak_interval_cut_kw=float(ga("peak_interval_kw").mean()), rebound_kwh_day=float(ga("rebound_kwh").mean()),
            solar_added_kwh_day=float(ga("solar_added_kwh").mean()), net_energy_kwh_day=float(ga("net_energy_kwh").mean()),
            ac_warm_k_hours_day=float(g("warm_k_hours").mean()),
            purchase_saving_rs_yr=float((gb("cost") - g("cost")).mean() * 365),
            discom_value_before_costs_rs_yr=float((gb("cost") - g("cost") - g("hh_saving_rs") - g("no_loss_credit_rs")).mean() * 365),
            lol_h_yr=float(g("lol").sum() * yr))
        out[m] = s
    return out


def mv_estimates(name, rows, base_dates, base_year, X):
    """Stage 1 event-day method, unchanged: every sampled day is an event day of that strategy."""
    idx = {d: i for i, d in enumerate(base_dates)}
    res = {}
    for m in STRATS[1:]:
        days = sorted({r["date"] for r in rows})
        Y = base_year.copy()
        mask = np.zeros(len(Y), bool)
        for r in rows:
            i = idx[r["date"]]
            Y[i] = np.asarray(r[m]["net"])
            mask[i] = True
        ev = M.event_day_verify(Y, X, mask, seed=7)
        truth = {k: [] for k in ("window_avg_kw", "peak_interval_kw")}
        cover = {k: [] for k in truth}
        for j, d in enumerate(ev.event_days):
            t = M.true_effect(base_year[d], Y[d], pk=ev.peak_blocks[j])
            for k in truth:
                truth[k].append(t[k])
                cover[k].append(ev.pi_lo[k][j] <= t[k] <= ev.pi_hi[k][j])
        res[m] = {k: dict(campaign_estimate=ev.campaign[k]["est"], campaign_lo90=ev.campaign[k]["lo"],
                          campaign_hi90=ev.campaign[k]["hi"], campaign_true=float(np.mean(truth[k])),
                          campaign_covered=bool(ev.campaign[k]["lo"] <= np.mean(truth[k]) <= ev.campaign[k]["hi"]),
                          per_day_coverage_pct=float(np.mean(cover[k]) * 100),
                          per_day_mean_width=float(np.mean(ev.pi_hi[k] - ev.pi_lo[k])), event_days=len(days))
                  for k in truth}
    return res


def main():
    global RD
    RD = R.load_real(verbose=False)
    CACHE.mkdir(parents=True, exist_ok=True)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                                capture_output=True, text=True).stdout.strip())
    scen = {n: Scenario.load(n) for n in ORDER}
    CFG_OUT.write_text(json.dumps(dict(
        generated=time.strftime("%Y-%m-%d %H:%M"), git_commit=commit, working_tree_dirty=dirty,
        scenarios={n: s.to_dict() for n, s in scen.items()}, strategies=LABEL,
        sample_days=dict(year=YEAR_SAMPLE, heavy=HEAVY), engine=dict(replan_blocks=4, warm_days=P.WARM_DAYS,
                                                                     warm_replan_blocks=12),
        mv="Stage 1 event-day design (suryasetu/mv_design.py, unchanged), sampled days as event days"),
        indent=1, default=str), encoding="utf-8")
    # 1. unmanaged year per scenario (calculated loading)
    years = {}
    for n in ORDER:
        f = CACHE / f"{n}_baseline_year.npz"
        sc, dt, cfg, _ = scenario_dt(n)
        if f.exists():
            z = np.load(f)
            dates, Y = list(pd.to_datetime(z["dates"])), z["net"]
        else:
            dates, Y = baseline_year(dt, cfg)
            tm = np.array([dt.day(d)[1].temp for d in dates])
            np.savez_compressed(f, dates=np.array([str(d.date()) for d in dates]), net=Y,
                                tmax=tm.max(1), tmin=tm.min(1), weekend=np.array([d.dayofweek >= 5 for d in dates]))
        years[n] = (dates, Y)
        log(f"{n}: {dt.n} homes, unmanaged max loading {loading(Y, cfg.dt.rating_kva, cfg.dt.power_factor).max() * 100:.1f}%")
    # 2. strategies on sampled days
    cases = [(n, d, "year") for n in ORDER for d in YEAR_SAMPLE] + [(n, d, "heavy") for n in ORDER for d in HEAVY]
    rows, todo = [], []
    for c in cases:                                                   # resumable: each finished case is cached
        f = CACHE / f"case_{c[0]}_{c[1]}_{c[2]}.json"
        if f.exists():
            rows.append(json.loads(f.read_text(encoding="utf-8")))
        else:
            todo.append(c)
    log(f"{len(todo)} cases to run, {len(rows)} cached")
    with mp.get_context("fork").Pool(2) as pool:
        for o in pool.imap_unordered(_case, todo):
            (CACHE / f"case_{o['scenario']}_{o['date']}_{o['tag']}.json").write_text(json.dumps(o, default=float), encoding="utf-8")
            rows.append(o)
            if len(rows) % 10 == 0:
                log(f"{len(rows)}/{len(cases)} cases")
    # 3. summaries
    res = dict(label="SIMULATED: real 2020 CEEW meters (84) assigned to households; modelled EVs/PV; one transformer",
               config_file=str(CFG_OUT.relative_to(ROOT)), scenarios={})
    for n in ORDER:
        sc, dt, cfg, _ = scenario_dt(n)
        dates, Y = years[n]
        z = np.load(CACHE / f"{n}_baseline_year.npz")
        X = M.day_features(z["tmax"], z["tmin"], z["weekend"])
        rr = sorted([r for r in rows if r["scenario"] == n], key=lambda r: (r["tag"], r["date"]))
        mv_rows = {r["date"]: r for r in rr}.values()                 # one row per distinct day
        res["scenarios"][n] = dict(
            description=sc.description, homes=dt.n, homes_per_kva=round(dt.n / cfg.dt.rating_kva, 3),
            rating_kva=cfg.dt.rating_kva, provenance=dt.provenance(),
            enrolled_homes=int(sc.enrolled_homes(dt).sum()),
            unmanaged_year=loading_summary(Y, cfg.dt.rating_kva, cfg.dt.power_factor),
            strategies=summarise(rr, cfg),
            mv=mv_estimates(n, list(mv_rows), [str(d.date()) for d in dates], Y, X),
            days=[{k: v for k, v in r.items() if k not in STRATS} |
                  {m: {k: v for k, v in r[m].items() if k != "net"} for m in STRATS} for r in rr])
    OUT.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    log(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
