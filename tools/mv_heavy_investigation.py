"""
Stage 3.5: heavy-day M&V investigation.

    python tools/mv_heavy_investigation.py simulate   # managed runs on high/extreme days (cached, resumable, ~25 min)
    python tools/mv_heavy_investigation.py analyse    # writes results/mv_heavy_investigation.json

Design (fixed before the held-out results were computed; see PRE-REGISTERED below and the commit history):
  * Days are split by ISO week: even weeks = DEVELOPMENT, odd weeks = HELD-OUT. Every tuning choice (ridge, k, lag
    weight, adjustment window, cap) is made on development days only; held-out days are used only to report.
  * Loading condition of a day = REALISED unmanaged daily peak loading (simulation truth): ordinary < 80 %,
    high 80-90 %, extreme >= 90 %. Also EX-ANTE condition from a weather-only prediction (same stratum sizes).
  * Placebo tests: on uncontrolled days the true effect is zero, so a method's estimate is its error.
  * Managed tests: original scenario, tariff (diverse), static (guarded) and SuryaSetu run on every high/extreme
    day; the estimator sees the CONTROLLED day, so pre-event control actions contaminate any same-day adjustment.
  * Event-selection rules: random, day-ahead forecast, intraday trigger (16:00-17:45 load), oracle (realised peak).
  * Household holdout (Stage 1 design b, unchanged) on held-out days: placebo and managed (50 % treated).
  * Robustness: density_high, ev_high, diversity_resample (placebo + Stage 3 sweep cases), no re-tuning.
The accepted Stage 1 method (suryasetu/mv_design.py) is not modified.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import subprocess
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import run_prototype as P                                    # noqa: E402
from suryasetu import mv_design as M                         # noqa: E402
from suryasetu import mv_heavy as H                          # noqa: E402
from suryasetu import realdt as R                            # noqa: E402
from suryasetu.simulate import flatten                       # noqa: E402

CACHE = ROOT / "results" / "mv_heavy_cache"                  # git-ignored (derived from CEEW meters)
SC_CACHE = ROOT / "results" / "scenario_cache"
MV_CACHE = ROOT / "results" / "mv_cache"
OUT = ROOT / "results" / "mv_heavy_investigation.json"
STRATS = ("tariff_diverse", "static_guarded", "suryasetu")
ROBUST = ("density_high", "ev_high", "diversity_resample")
METRIC = "window_avg_kw"
T0 = time.time()

# ------------------------------------------------------------------------------------------ PRE-REGISTERED
# A method "supports reliable heavy-day measurement" only if, on HELD-OUT days of the original scenario, in BOTH the
# high and the extreme realised conditions:
CRITERIA = dict(
    max_abs_bias_kw=2.0,          # C1 |mean error| <= 2 kW on placebo days (~10 % of the heavy-day window effect)
    min_coverage_pct=80.0,        # C2 per-day coverage of the nominal 90 % interval >= 80 % on placebo days
    max_abs_managed_bias_kw=2.0,  # C3 |mean error| <= 2 kW on managed days for EACH of the three strategies
    min_managed_coverage_pct=80.0,  # C4 per-day coverage >= 80 % on managed days, each strategy
    robust_scenarios_needed=2,    # C5 C1 holds (extreme, placebo) in >= 2 of the 3 robustness scenarios
)
GRID = dict(
    weather_ext=[dict(ridge=r) for r in (0.3, 3.0, 30.0)],
    similar_day=[dict(k=k) for k in (3, 5, 10)],
    lag=[dict(lag_rho=r) for r in (0.3, 0.5, 0.7)],
    adj=[dict(adj=a, cap=c) for a in H.ADJ_WINDOWS for c in (None, 0.2)],
)
CAMPAIGN = dict(k=10, reps=100, subset=0.5, seed=35)


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


# ------------------------------------------------------------------------------------------ data
def scenario_year(name):
    z = np.load(SC_CACHE / f"{name}_baseline_year.npz")
    return pd.to_datetime(z["dates"]), z["net"]


def context(name, rd):
    from suryasetu.scenario import Scenario
    sc = Scenario.load(name)
    dates, Y = scenario_year(name)
    w = H.day_weather(rd.temp + sc.temp_offset_c, rd.irr, dates)
    peak = Y.max(1) / sc.power_factor / sc.rating_kva
    return dict(name=name, dates=dates, Y=Y, w=w, peak=peak, cond=H.condition_of(peak), held=H.week_split(dates),
                rating=sc.rating_kva, pf=sc.power_factor)


def heavy_days(ctx):
    return [i for i in range(len(ctx["Y"])) if ctx["cond"][i] != "ordinary" and i >= P.WARM_DAYS]


# ------------------------------------------------------------------------------------------ simulate
def _treat_mask(homes, d):
    el = np.array([bool(h.devices) for h in homes])
    rng = np.random.default_rng(int(d.strftime("%Y%m%d")) * 10 + 35)
    tr = np.zeros(len(homes), bool)
    idx = np.where(el)[0]
    tr[rng.choice(idx, len(idx) // 2, replace=False)] = True
    return tr


def _run(arg):
    date, mode = arg
    d = pd.Timestamp(date)
    f = CACHE / f"{mode}_{d.date()}.npz"
    if mode == "holdout":
        homes, _ = P.G["dt"].day(d)
        tr = _treat_mask(homes, d)
        h, a, r = P.chain(d, "suryasetu", enrol=lambda hs: np.array([tr[dv.home] for dv in flatten(hs)]))
        np.savez_compressed(f, net=r.net_kw, home=M.home_net_kw(a, h, flatten(h), r).astype(np.float32), treated=tr)
    else:
        _, _, r = P.chain(d, mode)
        np.savez_compressed(f, net=r.net_kw)
    return f.name


def simulate():
    CACHE.mkdir(parents=True, exist_ok=True)
    P.setup()                                              # original_dt4417 (stored scenario)
    rd = P.G["rd"]
    ctx = context("original_dt4417", rd)
    days = heavy_days(ctx)
    jobs = [(str(ctx["dates"][i].date()), m) for i in days for m in STRATS]
    jobs += [(str(ctx["dates"][i].date()), "holdout") for i in days if ctx["held"][i]]
    todo = [j for j in jobs if not (CACHE / f"{j[1]}_{j[0]}.npz").exists()]
    log(f"{len(days)} high/extreme days; {len(todo)} of {len(jobs)} runs to do")
    with mp.get_context("fork").Pool(2) as pool:
        for k, name in enumerate(pool.imap_unordered(_run, todo), 1):
            if k % 20 == 0:
                log(f"{k}/{len(todo)} runs")
    log("simulate done")


# ------------------------------------------------------------------------------------------ analysis helpers
def managed_rows(ctx, bl, spec, days, strat):
    """Per-day (estimate - truth) on managed days; each managed day is the only event (others uncontrolled)."""
    err, truth, ests = [], [], []
    train = np.ones(len(ctx["Y"]), bool)
    for i in days:
        f = CACHE / f"{strat}_{ctx['dates'][i].date()}.npz"
        if not f.exists():
            err.append(np.nan); truth.append(np.nan); ests.append(np.nan)
            continue
        obs = np.load(f)["net"]
        tr = train.copy()
        tr[i] = False
        p = bl.predict(spec, i, tr, observed_d=obs)
        e, pk = H.estimate(p, obs, METRIC)
        t = M.true_effect(ctx["Y"][i], obs, pk=pk)[METRIC]
        err.append(e - t); truth.append(t); ests.append(e)
    return np.array(err), np.array(truth), np.array(ests)


def sweep_managed(ctx, bl, spec, strat):
    """Stage 3 sweep cases (32 days, mostly ordinary) for any scenario."""
    idx = {str(d.date()): i for i, d in enumerate(ctx["dates"])}
    rows = []
    for f in sorted(SC_CACHE.glob(f"case_{ctx['name']}_*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        i = idx[r["date"]]
        obs = np.asarray(r[strat]["net"])
        tr = np.ones(len(ctx["Y"]), bool)
        tr[i] = False
        p = bl.predict(spec, i, tr, observed_d=obs)
        e, pk = H.estimate(p, obs, METRIC)
        t = M.true_effect(ctx["Y"][i], obs, pk=pk)[METRIC]
        rows.append((i, e - t, t))
    return rows


def by_condition(ctx, err, sel, lo=None, hi=None, truth=None, cond_key="cond"):
    out = {}
    for c in H.CONDITIONS:
        m = sel & (ctx[cond_key] == c)
        out[c] = H.summarise(err[m], None if lo is None else lo[m], None if hi is None else hi[m],
                             None if truth is None else truth[m])
    return out


def intervals(err_placebo, est, days, strata=None):
    lo, hi = np.full(len(est), np.nan), np.full(len(est), np.nan)
    for i in days:
        if not np.isnan(est[i]):
            lo[i], hi[i] = H.interval(H.pool_for(err_placebo, i, strata), est[i])
    return lo, hi


def objective(ctx, bl, spec, err_pl=None):
    """Development objective: RMSE over development high+extreme days of placebo errors and managed errors."""
    dev = (~ctx["held"]) & (ctx["cond"] != "ordinary")
    days = np.where(dev)[0]
    e_pl = H.placebo_errors(bl, spec, np.ones(len(ctx["Y"]), bool), METRIC, days=days) if err_pl is None else err_pl
    pool = list(e_pl[days])
    for s in STRATS:
        pool += list(managed_rows(ctx, bl, spec, days, s)[0])
    a = np.asarray(pool, float)
    a = a[~np.isnan(a)]
    return float(np.sqrt((a ** 2).mean())), len(a)


def tune(ctx, bl):
    """Pick each family's settings on DEVELOPMENT days only."""
    base = H.Spec()
    log_ = {}
    best = {"stage1": base}
    for fam, opts in GRID.items():
        cands = []
        for o in opts:
            if fam == "weather_ext":
                s = H.Spec(base="weather_ext", **o)
            elif fam == "similar_day":
                s = H.Spec(base="similar_day", **o)
            else:
                s = replace(base, **o)
            rmse, n = objective(ctx, bl, s)
            cands.append((rmse, s))
            log_[s.label()] = dict(dev_rmse_kw=rmse, n=n)
        best[fam] = min(cands, key=lambda x: x[0])[1]
    # combined: best weather-type base, then best adjustment and lag on top (development only)
    bases = [best["stage1"], best["weather_ext"], best["similar_day"]]
    b = min(bases, key=lambda s: objective(ctx, bl, s)[0])
    combo = []
    for o in GRID["adj"]:
        for lr in (0.0, best["lag"].lag_rho):
            s = replace(b, adj=o["adj"], cap=o["cap"], lag_rho=lr, name="")
            rmse, n = objective(ctx, bl, s)
            combo.append((rmse, s))
            log_["combined:" + s.label()] = dict(dev_rmse_kw=rmse, n=n)
    best["combined"] = min(combo, key=lambda x: x[0])[1]
    return best, log_


def campaigns(ctx, bl, spec, err_pl_all, rule, rng):
    """Placebo campaigns on held-out uncontrolled days under an event-selection rule. Returns per-rep campaign error
    and coverage of the Stage 1 spacing-matched interval (placebo pool = full-year leave-one-out errors)."""
    held = np.where(ctx["held"] & (np.arange(len(ctx["Y"])) >= 28))[0]
    pred_peak = ctx["pred_peak"]
    pre = ctx["Y"][:, H.ADJ_WINDOWS["late_16_18"][0]:H.ADJ_WINDOWS["late_16_18"][1]].mean(1)
    score = dict(forecast=pred_peak, intraday=pre, oracle=ctx["Y"][:, H.EVE].max(1))
    errs, cover, mean_peak = [], [], []
    for _ in range(CAMPAIGN["reps"]):
        sub = rng.choice(held, int(len(held) * CAMPAIGN["subset"]), replace=False)
        if rule == "random":
            ev = rng.choice(sub, CAMPAIGN["k"], replace=False)
        else:
            ev = sub[np.argsort(-score[rule][sub])[:CAMPAIGN["k"]]]
        ev = np.sort(ev)
        train = np.ones(len(ctx["Y"]), bool)
        train[ev] = False
        e = []
        for d in ev:
            p = bl.predict(spec, d, train)
            e.append(H.estimate(p, ctx["Y"][d], METRIC)[0] if p is not None else np.nan)
        est = float(np.nanmean(e))
        boots = M._spaced_bootstrap_means(err_pl_all, ev, 1000, rng)
        lo, hi = est - np.quantile(boots, 0.95), est - np.quantile(boots, 0.05)
        errs.append(est)
        cover.append(lo <= 0 <= hi)
        mean_peak.append(float(ctx["peak"][ev].mean()))
    return dict(bias_kw=float(np.mean(errs)), mae_kw=float(np.mean(np.abs(errs))),
                coverage_pct=float(np.mean(cover) * 100), mean_event_peak_loading_pct=float(np.mean(mean_peak) * 100))


def holdout_eval(ctx):
    B = np.load(MV_CACHE / "baseline_ev15.npz")
    assert np.array_equal(B["net"], ctx["Y"]), "home-level cache must be the original scenario"
    home, el, cl = B["home"], B["eligible"], B["cluster"]
    out = {"placebo": {}, "managed": {}}
    held = np.where(ctx["held"] & (np.arange(len(ctx["Y"])) >= 14))[0]
    pe, plo, phi = np.full(len(ctx["Y"]), np.nan), np.full(len(ctx["Y"]), np.nan), np.full(len(ctx["Y"]), np.nan)
    for d in held:
        rng = np.random.default_rng(d)
        tr = np.zeros(home.shape[1], bool)
        idx = np.where(el)[0]
        tr[rng.choice(idx, len(idx) // 2, replace=False)] = True
        res = M.holdout_verify(home[d], tr, el, cl, pre_home_kw=home[d - 14:d], n_boot=500, seed=int(d))
        pe[d], plo[d], phi[d] = res.estimate[METRIC], res.lo[METRIC], res.hi[METRIC]
    sel = np.zeros(len(ctx["Y"]), bool)
    sel[held] = True
    out["placebo"] = by_condition(ctx, pe, sel, plo, phi)
    me, mt, mlo, mhi = (np.full(len(ctx["Y"]), np.nan) for _ in range(4))
    for d in held:
        f = CACHE / f"holdout_{ctx['dates'][d].date()}.npz"
        if not f.exists():
            continue
        z = np.load(f)
        res = M.holdout_verify(z["home"], z["treated"], el, cl, pre_home_kw=home[d - 14:d], n_boot=500, seed=int(d))
        t = M.true_effect(ctx["Y"][d], z["net"], pk=res.peak_blocks)[METRIC]
        me[d], mt[d], mlo[d], mhi[d] = res.estimate[METRIC] - t, t, res.lo[METRIC], res.hi[METRIC]
    msel = ~np.isnan(me)
    out["managed"] = by_condition(ctx, me, msel, mlo + 0, mhi + 0, None)
    # coverage for managed must be against the truth: recompute with truth
    for c in H.CONDITIONS:
        m = msel & (ctx["cond"] == c)
        if m.any():
            est = me[m] + mt[m]
            out["managed"][c].update(coverage_pct=float(np.mean((mlo[m] <= mt[m]) & (mt[m] <= mhi[m])) * 100),
                                     width_kw=float(np.mean(mhi[m] - mlo[m])), mean_true_kw=float(mt[m].mean()),
                                     mean_estimate_kw=float(est.mean()))
    return out


def lag_correlation(ctx, bl):
    """How much of today's evening residual is predictable from yesterday's (unmanaged, full year)."""
    e = H.placebo_errors(bl, H.Spec(), np.ones(len(ctx["Y"]), bool), METRIC)
    a, b = e[1:], e[:-1]
    ok = ~np.isnan(a) & ~np.isnan(b)
    pre_res = []
    tr = np.ones(len(ctx["Y"]), bool)
    for d in range(len(ctx["Y"])):
        t = tr.copy()
        t[d] = False
        p = bl.raw(H.Spec(), d, t)
        if p is None:
            pre_res.append((np.nan, np.nan, np.nan))
            continue
        r = ctx["Y"][d] - p
        pre_res.append((r[H.ADJ_WINDOWS["morning_07_10"][0]:H.ADJ_WINDOWS["morning_07_10"][1]].mean(),
                        r[H.ADJ_WINDOWS["late_16_18"][0]:H.ADJ_WINDOWS["late_16_18"][1]].mean(), r[H.EVE].mean()))
    pr = np.array(pre_res)
    ok2 = ~np.isnan(pr).any(1)
    return dict(lag1_corr_evening_residual=float(np.corrcoef(a[ok], b[ok])[0, 1]),
                corr_morning_vs_evening_residual=float(np.corrcoef(pr[ok2, 0], pr[ok2, 2])[0, 1]),
                corr_late_afternoon_vs_evening_residual=float(np.corrcoef(pr[ok2, 1], pr[ok2, 2])[0, 1]),
                mean_evening_residual_by_condition_kw={c: float(np.nanmean(pr[ok2 & (ctx["cond"] == c), 2]))
                                                       for c in H.CONDITIONS})


def evaluate(ctx, bl, specs, managed=True):
    """Held-out placebo (+ managed) results per method, by realised and ex-ante condition."""
    D = len(ctx["Y"])
    held = ctx["held"] & (np.arange(D) >= 28)
    days = np.where(held)[0]
    all_days = np.ones(D, bool)
    res = {}
    for key, spec in specs.items():
        err = H.placebo_errors(bl, spec, all_days, METRIC)          # full-year LOO placebo errors (pool + held-out)
        out = dict(spec=asdict(spec), label=spec.label())
        for iv, strata in (("stage1_interval", None), ("conditional_interval", ctx["exante"])):
            lo, hi = intervals(err, err, days, strata)
            out[iv] = dict(realised=by_condition(ctx, err, held, lo, hi),
                           ex_ante=by_condition(ctx, err, held, lo, hi, cond_key="exante"))
        if managed:
            out["managed"] = {}
            hd = [i for i in days if ctx["cond"][i] != "ordinary"]
            for s in STRATS:
                e, t, est = managed_rows(ctx, bl, spec, hd, s)
                ef, tf, estf = (np.full(D, np.nan) for _ in range(3))
                ef[hd], tf[hd], estf[hd] = e, t, est
                out["managed"][s] = {}
                for iv, strata in (("stage1_interval", None), ("conditional_interval", ctx["exante"])):
                    lo, hi = intervals(err, estf, hd, strata)
                    out["managed"][s][iv] = by_condition(ctx, ef, ~np.isnan(ef), lo, hi, tf)
        res[key] = out
        log(f"  {ctx['name']}: evaluated {spec.label()}")
    return res


def verdict(res, robust):
    v = {}
    for key, r in res.items():
        pl = r["stage1_interval"]["realised"]
        plc = r["conditional_interval"]["realised"]
        checks = {}
        for iv_name, P_ in (("stage1_interval", pl), ("conditional_interval", plc)):
            c1 = all(abs(P_[c].get("bias_kw", 1e9)) <= CRITERIA["max_abs_bias_kw"] for c in ("high", "extreme"))
            c2 = all(P_[c].get("coverage_pct", 0) >= CRITERIA["min_coverage_pct"] for c in ("high", "extreme"))
            c3 = all(abs(r["managed"][s][iv_name][c].get("bias_kw", 1e9)) <= CRITERIA["max_abs_managed_bias_kw"]
                     for s in STRATS for c in ("high", "extreme"))
            c4 = all(r["managed"][s][iv_name][c].get("coverage_pct", 0) >= CRITERIA["min_managed_coverage_pct"]
                     for s in STRATS for c in ("high", "extreme"))
            n5 = sum(abs(robust[sc][key]["stage1_interval"]["realised"]["extreme"].get("bias_kw", 1e9))
                     <= CRITERIA["max_abs_bias_kw"] for sc in robust)
            c5 = n5 >= CRITERIA["robust_scenarios_needed"]
            checks[iv_name] = dict(C1_bias=c1, C2_coverage=c2, C3_managed_bias=c3, C4_managed_coverage=c4,
                                   C5_robust=c5, robust_scenarios_passing=n5, passes=all((c1, c2, c3, c4, c5)))
        v[key] = checks
    return v


def analyse():
    rd = R.load_real(verbose=False)
    ctx = context("original_dt4417", rd)
    bl = H.Baseliner(ctx["Y"], ctx["w"])
    # ex-ante strata: weather-only Stage 1 prediction of the daily peak (no same-day load)
    tr = np.ones(len(ctx["Y"]), bool)
    pp = np.zeros(len(ctx["Y"]))
    for d in range(len(ctx["Y"])):
        t = tr.copy()
        t[d] = False
        p = bl.raw(H.Spec(), d, t)
        pp[d] = np.nan if p is None else p.max()
    pp = np.nan_to_num(pp, nan=np.nanmedian(pp))
    counts = {c: int((ctx["cond"] == c).sum()) for c in H.CONDITIONS}
    ctx["pred_peak"], ctx["exante"] = pp, H.ex_ante_condition(pp, counts)
    log("tuning on development days")
    best, tune_log = tune(ctx, bl)
    specs = {k: v for k, v in best.items()}
    for k, s in specs.items():
        log(f"  selected {k}: {s.label()}")
    log("held-out evaluation, original scenario")
    res = evaluate(ctx, bl, specs, managed=True)
    log("event-selection campaigns")
    rng = np.random.default_rng(CAMPAIGN["seed"])
    camp = {}
    for k, s in specs.items():
        e_all = H.placebo_errors(bl, s, np.ones(len(ctx["Y"]), bool), METRIC)
        camp[k] = {rule: campaigns(ctx, bl, s, e_all, rule, rng) for rule in ("random", "forecast", "intraday", "oracle")}
    log("household holdout")
    hold = holdout_eval(ctx)
    log("robustness scenarios")
    robust, robust_sweep = {}, {}
    for name in ROBUST:
        c2 = context(name, rd)
        b2 = H.Baseliner(c2["Y"], c2["w"])
        c2["exante"] = ctx["exante"]                                   # same weather; strata sizes from original
        robust[name] = evaluate(c2, b2, specs, managed=False)
        robust_sweep[name] = {}
        for k, s in specs.items():
            rows = {st: sweep_managed(c2, b2, s, st) for st in STRATS}
            robust_sweep[name][k] = {st: {c: H.summarise([e for i, e, t in v if c2["cond"][i] == c])
                                          for c in H.CONDITIONS} for st, v in rows.items()}
    orig_sweep = {k: {st: {c: H.summarise([e for i, e, t in sweep_managed(ctx, bl, s, st) if ctx["cond"][i] == c])
                           for c in H.CONDITIONS} for st in STRATS} for k, s in specs.items()}
    stage3_heavy = json.loads((ROOT / "results" / "p_ev.json").read_text(encoding="utf-8"))["days"]
    idx = {str(d.date()): i for i, d in enumerate(ctx["dates"])}
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                                capture_output=True, text=True).stdout.strip())
    out = dict(
        label="SIMULATED (real CEEW meters, NASA POWER weather; modelled devices). Stage 3.5 investigation.",
        git_commit=commit, working_tree_dirty=dirty, metric=METRIC, criteria=CRITERIA, grid=GRID, campaign=CAMPAIGN,
        conditions=dict(edges=H.LOAD_EDGES, counts_all=counts,
                        counts_heldout={c: int(((ctx["cond"] == c) & ctx["held"]).sum()) for c in H.CONDITIONS},
                        counts_development={c: int(((ctx["cond"] == c) & ~ctx["held"]).sum()) for c in H.CONDITIONS},
                        exante_agreement_pct={c: float(np.mean(ctx["exante"][ctx["cond"] == c] == c) * 100)
                                              for c in H.CONDITIONS},
                        stage3_heavy_days={d: dict(condition=str(ctx["cond"][idx[d]]), held_out=bool(ctx["held"][idx[d]]),
                                                   peak_loading_pct=float(ctx["peak"][idx[d]] * 100))
                                           for d in stage3_heavy}),
        residual_structure=lag_correlation(ctx, bl),
        tuning_development=tune_log, selected={k: s.label() for k, s in specs.items()},
        heldout_original=res, campaigns=camp, household_holdout=hold,
        robustness_placebo=robust, robustness_sweep_managed=robust_sweep, original_sweep_managed=orig_sweep,
        verdict=verdict(res, robust))
    OUT.write_text(json.dumps(out, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)), encoding="utf-8")
    log(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    {"simulate": simulate, "analyse": analyse}[sys.argv[1]]()
