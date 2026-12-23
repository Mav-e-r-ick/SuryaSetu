"""
Stage 1 M&V validation: do the corrected estimators recover a KNOWN effect?

In simulation the no-intervention counterfactual of every day is known, so each estimator's error, bias and
interval coverage can be measured. Nothing here changes the optimiser, the inputs or the default scenario: it runs
the existing engine (run_prototype.chain, default settings) on the same 52 weekly days as the annual stage.

    python tools/mv_validation.py --run        # simulations (about 1 h on 2 cores) -> results/mv_cache/ (git-ignored)
    python tools/mv_validation.py --analyse    # estimators, coverage, old vs new -> results/mv_validation.json

Scenarios (all MODELLED EVs and PV on real 2020 meters; labelled SIMULATED in every output):
  S1  EV 15% (default), full kit, every participating home controlled        -> event-day design
  S2  EV 0%, full kit (small effect)                                         -> event-day design
  S3  EV 30%, full kit (large effect)                                        -> event-day design
  S4  EV 15%, half of participating homes randomly treated, rest holdout     -> holdout design (2 draws on half the days)
  S5  EV 15%, full kit, 10% of devices fail to acknowledge                   -> dispatch ledger
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import run_prototype as P                                   # noqa: E402
from suryasetu import mv_design as M                        # noqa: E402
from suryasetu.config import BLOCKS                         # noqa: E402
from suryasetu.simulate import flatten, run_day             # noqa: E402

CACHE = ROOT / "results" / "mv_cache"
OUT = ROOT / "results" / "mv_validation.json"
DAYS = [d for d in pd.date_range("2020-01-03", periods=52, freq="7D")]
SHARES = {"S1": 0.15, "S2": 0.0, "S3": 0.30, "S4": 0.15, "S5": 0.15}
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


def _eligible(homes):
    return np.array([bool(h.devices) for h in homes])


def _treat_mask(homes, date, rep):
    """Random half of participating homes, a fresh draw per event (seeded so it is reproducible)."""
    el = _eligible(homes)
    rng = np.random.default_rng(int(pd.Timestamp(date).strftime("%Y%m%d")) * 10 + rep)
    tr = np.zeros(len(homes), bool)
    idx = np.where(el)[0]
    tr[rng.choice(idx, len(idx) // 2, replace=False)] = True
    return tr


def _case(arg):
    scen, date, rep = arg
    share = SHARES[scen]
    d = pd.Timestamp(date)
    out = dict(scen=scen, date=str(d.date()), rep=rep)
    if scen == "S4":
        homes, _ = P.G["dt"].day(d, ev_share=share)
        tr = _treat_mask(homes, d, rep)
        enrol = lambda hs: np.array([tr[dv.home] for dv in flatten(hs)])
        h, a, r = P.chain(d, "suryasetu", ev_share=share, enrol=enrol)
        out.update(net=r.net_kw, home=M.home_net_kw(a, h, flatten(h), r).astype(np.float32), treated=tr)
    elif scen == "S5":
        def ack(hs):
            rng = np.random.default_rng(int(d.strftime("%Y%m%d")))
            return rng.random(len(flatten(hs))) >= 0.10
        h, a, base = P.chain(d, "baseline", ev_share=share)
        _, _, r = P.chain(d, "suryasetu", ev_share=share, ack=ack)
        led = M.dispatch_ledger(base, r)
        out.update(net=r.net_kw, ledger=dict(window=led["window"], acknowledged=led["acknowledged"],
                                             devices=led["devices"],
                                             commanded_kw=led["commanded_kw"].tolist(),
                                             acknowledged_kw=led["acknowledged_kw"].tolist(),
                                             delivered_kw=led["delivered_kw"].tolist()),
                   true=M.true_effect(base.net_kw, r.net_kw))
    else:
        _, _, r = P.chain(d, "suryasetu", ev_share=share)
        out.update(net=r.net_kw)
    return out


def run():
    CACHE.mkdir(parents=True, exist_ok=True)
    g = P.setup()
    rd, dt, cfg = g["rd"], g["dt"], g["cfg"]
    # 1. uncontrolled year for each EV share (cheap): the "non-event day" meter readings and the true counterfactual
    for share in sorted(set(SHARES.values())):
        f = CACHE / f"baseline_ev{int(share * 100):02d}.npz"
        if f.exists():
            continue
        net, homes_kw, tmax, tmin, wk = [], [], [], [], []
        for d in rd.dates:
            h, a = dt.day(d, ev_share=share)
            r = run_day(cfg, h, a, "baseline")
            net.append(r.net_kw)
            if share == 0.15:
                homes_kw.append(M.home_net_kw(a, h, flatten(h), r).astype(np.float32))
            tmax.append(a.temp.max()), tmin.append(a.temp.min()), wk.append(d.dayofweek >= 5)
        el = _eligible(dt.day(rd.dates[0], ev_share=share)[0])
        cl = np.array([p[0] for p in dt.picks])
        np.savez_compressed(f, dates=np.array([str(x.date()) for x in rd.dates]), net=np.array(net),
                            tmax=np.array(tmax), tmin=np.array(tmin), weekend=np.array(wk), eligible=el, cluster=cl,
                            **({"home": np.array(homes_kw)} if homes_kw else {}))
        log(f"baseline year EV {share:.0%} cached")
    # 2. controlled days
    cases = [("S1", d, 0) for d in DAYS] + [("S2", d, 0) for d in DAYS[::2]] + [("S3", d, 0) for d in DAYS[::2]] + \
            [("S4", d, 0) for d in DAYS] + [("S4", d, 1) for d in DAYS[1::2]] + [("S5", d, 0) for d in DAYS[::4]]
    done = {p.stem for p in CACHE.glob("case_*.npz")} | {p.stem for p in CACHE.glob("case_*.json")}
    todo = [c for c in cases if f"case_{c[0]}_{pd.Timestamp(c[1]).date()}_{c[2]}" not in done]
    log(f"{len(todo)} controlled days to simulate ({len(cases) - len(todo)} cached)")
    with mp.get_context("fork").Pool(2) as pool:
        for o in pool.imap_unordered(_case, todo):
            stem = f"case_{o['scen']}_{o['date']}_{o['rep']}"
            arrays = {k: v for k, v in o.items() if isinstance(v, np.ndarray)}
            meta = {k: v for k, v in o.items() if not isinstance(v, np.ndarray)}
            np.savez_compressed(CACHE / f"{stem}.npz", **arrays)
            (CACHE / f"{stem}.json").write_text(json.dumps(meta, default=float), encoding="utf-8")
            log(f"done {stem}")


# ---------------------------------------------------------------------------------------------------- analysis
def _load_cases(scen):
    out = []
    for f in sorted(CACHE.glob(f"case_{scen}_*.json")):
        meta = json.loads(f.read_text(encoding="utf-8"))
        meta.update({k: v for k, v in np.load(f.with_suffix(".npz")).items()})
        out.append(meta)
    return out


def _summ(err, true, lo, hi):
    err, true, lo, hi = map(np.asarray, (err, true, lo, hi))
    cover = (true >= lo) & (true <= hi)
    return dict(n=int(len(err)), bias=float(err.mean()), mae=float(np.abs(err).mean()),
                wape_pct=float(np.abs(err).sum() / max(np.abs(true).sum(), 1e-9) * 100),
                mean_true=float(true.mean()), coverage_pct=float(cover.mean() * 100),
                mean_width=float((hi - lo).mean()), median_width=float(np.median(hi - lo)))


def event_day_study(scen, reps=300, k=None, seed=7):
    share = SHARES[scen]
    B = np.load(CACHE / f"baseline_ev{int(share * 100):02d}.npz")
    dates = list(B["dates"])
    X = M.day_features(B["tmax"], B["tmin"], B["weekend"])
    cases = {c["date"]: c["net"] for c in _load_cases(scen)}
    cand = [dates.index(d) for d in cases]
    k = k or min(20, len(cand))
    rng = np.random.default_rng(seed)
    per = {m: dict(err=[], true=[], lo=[], hi=[]) for m in M.METRICS}
    camp = {m: dict(err=[], true=[], lo=[], hi=[]) for m in M.METRICS}
    legacy_err, legacy_true = [], []
    strata = []
    rated = 250 * 0.8
    for r in range(reps):
        ev_days = np.sort(rng.choice(cand, k, replace=False))
        Y = B["net"].copy()
        for d in ev_days:
            Y[d] = cases[dates[d]]
        mask = np.zeros(len(Y), bool)
        mask[ev_days] = True
        res = M.event_day_verify(Y, X, mask, seed=r)
        truths = {m: [] for m in M.METRICS}
        for j, d in enumerate(res.event_days):
            t = M.true_effect(B["net"][d], Y[d], pk=res.peak_blocks[j])
            for m in M.METRICS:
                per[m]["err"].append(res.estimates[m][j] - t[m])
                per[m]["true"].append(t[m])
                per[m]["lo"].append(res.pi_lo[m][j])
                per[m]["hi"].append(res.pi_hi[m][j])
                truths[m].append(t[m])
            if r < 20:                                       # legacy method on the same days, same baseline estimate
                legacy_err.append(M.legacy_deployable_peak(res.baseline_hat[j], Y[d]) -
                                  M.true_effect(B["net"][d], Y[d])["peak_demand_change_kw"])
                legacy_true.append(M.true_effect(B["net"][d], Y[d])["peak_demand_change_kw"])
            strata.append((B["net"][d].max() / rated, res.estimates["window_avg_kw"][j] - truths["window_avg_kw"][-1],
                           bool(res.pi_lo["window_avg_kw"][j] <= truths["window_avg_kw"][-1] <= res.pi_hi["window_avg_kw"][j])))
        for m in M.METRICS:
            tm = float(np.mean(truths[m]))
            camp[m]["err"].append(res.campaign[m]["est"] - tm)
            camp[m]["true"].append(tm)
            camp[m]["lo"].append(res.campaign[m]["lo"])
            camp[m]["hi"].append(res.campaign[m]["hi"])
    st = np.array(strata)
    bins = {"<60%": st[:, 0] < 0.6, "60-80%": (st[:, 0] >= 0.6) & (st[:, 0] < 0.8), ">=80%": st[:, 0] >= 0.8}
    by_load = {k_: dict(n=int(b.sum()), mae_kw=float(np.abs(st[b, 1]).mean()) if b.any() else None,
                        bias_kw=float(st[b, 1].mean()) if b.any() else None,
                        coverage_pct=float(st[b, 2].mean() * 100) if b.any() else None) for k_, b in bins.items()}
    return dict(scenario=scen, ev_share=share, candidate_days=len(cand), event_days_per_campaign=k, campaigns=reps,
                per_day={m: _summ(**per[m]) for m in M.METRICS},
                campaign_mean={m: _summ(**camp[m]) for m in M.METRICS},
                window_avg_by_load=by_load,
                legacy_max_to_max=dict(n=len(legacy_err), bias_kw=float(np.mean(legacy_err)),
                                       mae_kw=float(np.mean(np.abs(legacy_err))), mean_true_kw=float(np.mean(legacy_true))))


def holdout_study():
    B = np.load(CACHE / "baseline_ev15.npz")
    dates = list(B["dates"])
    out = {"did": {m: dict(err=[], true=[], lo=[], hi=[]) for m in M.METRICS},
           "simple": {m: dict(err=[], true=[], lo=[], hi=[]) for m in M.METRICS}}
    for c in _load_cases("S4"):
        d = dates.index(c["date"])
        if d < 14:
            continue
        pre = B["home"][d - 14:d]                       # 14 pre-enrolment days, no control
        for kind, pre_ in (("did", pre), ("simple", None)):
            res = M.holdout_verify(c["home"], c["treated"], B["eligible"], B["cluster"], pre_home_kw=pre_,
                                   seed=d * 10 + c["rep"])
            t = M.true_effect(B["net"][d], c["net"], pk=res.peak_blocks)
            for m in M.METRICS:
                out[kind][m]["err"].append(res.estimate[m] - t[m])
                out[kind][m]["true"].append(t[m])
                out[kind][m]["lo"].append(res.lo[m])
                out[kind][m]["hi"].append(res.hi[m])
    return {k: {m: _summ(**v[m]) for m in M.METRICS} for k, v in out.items()}


def demo_day_side_by_side():
    """The original 0.98 kW result next to the corrected measures, on the same demo-day runs (results/p_demo.json)."""
    d = json.loads((ROOT / "results" / "p_demo.json").read_text(encoding="utf-8"))
    Bd, Sd = np.array(d["net"]["baseline"]), np.array(d["net"]["suryasetu"])
    F = np.array(d["forecast"]["total"]["p50"])
    B = np.load(CACHE / "baseline_ev15.npz")
    dates = list(B["dates"])
    i = dates.index("2020-06-19")
    Y = B["net"].copy()
    Y[i] = Sd
    mask = np.zeros(len(Y), bool)
    mask[i] = True
    X = M.day_features(B["tmax"], B["tmin"], B["weekend"])
    res = M.event_day_verify(Y, X, mask)
    pk = res.peak_blocks[0]
    truth = M.true_effect(Bd, Sd, pk=pk)
    return dict(
        old=dict(method="max(P50 forecast, 17-24h) - max(controlled, 17-24h)  [mv.verify deployable_baseline]",
                 estimate_kw=d["mv"]["deployable_baseline"]["peak_reduction_estimated_kw"],
                 true_kw=d["mv"]["peak_reduction_kw"],
                 recomputed_estimate_kw=M.legacy_deployable_peak(F, Sd),
                 recomputed_true_kw=float(Bd[68:].max() - Sd[68:].max())),
        new=dict(method="event-day regression baseline on aligned 15-min blocks; 90% placebo prediction interval",
                 peak_blocks=[f"{b // 4:02d}:{b % 4 * 15:02d}" for b in pk],
                 metrics={m: dict(estimate=float(res.estimates[m][0]), pi90=[float(res.pi_lo[m][0]), float(res.pi_hi[m][0])],
                                  true=truth[m]) for m in M.METRICS},
                 true_only=dict(peak_demand_change_kw=truth["peak_demand_change_kw"], rebound_peak_kw=truth["rebound_peak_kw"])),
        note="Same baseline and SuryaSetu runs as the original demo (results/p_demo.json). The new event-day estimate "
             "uses the uncontrolled 2020 year (EV 15%) as non-event days, so it measures 19 Jun as ONE event day: "
             "a single day's interval is wide; campaign averages (see event_day studies) are what a DISCOM would certify.")


def analyse():
    t = time.time()
    res = dict(label="SIMULATED: real 2020 meters, modelled EVs/PV; true counterfactual known in simulation",
               window="18:00-24:00", nominal_interval=0.90,
               demo_day=demo_day_side_by_side(),
               event_day={s: event_day_study(s) for s in ("S1", "S2", "S3")},
               holdout=holdout_study())
    s5 = _load_cases("S5")
    res["ledger"] = dict(days=len(s5), ack_failure_rate=0.10,
                         window_means={k: float(np.mean([c["ledger"]["window"][k] for c in s5]))
                                       for k in ("commanded_avg_kw", "acknowledged_avg_kw", "delivered_avg_kw", "delivery_ratio")},
                         acknowledged_devices=float(np.mean([c["ledger"]["acknowledged"] for c in s5])),
                         devices=s5[0]["ledger"]["devices"] if s5 else 0,
                         true_window_avg_kw=float(np.mean([c["true"]["window_avg_kw"] for c in s5])))
    OUT.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    log(f"wrote {OUT.relative_to(ROOT)} in {time.time() - t:.0f}s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--analyse", action="store_true")
    a = ap.parse_args()
    if a.run:
        run()
    if a.analyse:
        analyse()
