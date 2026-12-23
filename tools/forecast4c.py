"""
Stage 4C: does better day-ahead forecasting give feeder-wide coordination a real operational advantage?

    python tools/forecast4c.py forecast    # datasets, hyper-parameters (validation period), rolling-origin forecasts,
                                           # forecast-error and constraint-detection metrics -> results/forecast4c/
    python tools/forecast4c.py run         # independent + coordinated SuryaSetu with every model's forecast (resumable)
    python tools/forecast4c.py summarise   # operational comparison -> results/forecast4c/operational_*.json

Forecast models: suryasetu.forecast4c.MODELS. Perfect foresight is NOT a model here; the accepted Stage 4B oracle runs
are quoted only as an upper-bound DIAGNOSTIC. Unmanaged, tariff-only and static strategies use no forecast; their
Stage 4B results are quoted unchanged.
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

import feeder_compare as FC                                     # noqa: E402
import run_prototype as P                                       # noqa: E402
from suryasetu import feeder as F                               # noqa: E402
from suryasetu import feeder_opt as FO                          # noqa: E402
from suryasetu import forecast4c as Q                           # noqa: E402
from suryasetu import realdt as R                               # noqa: E402
from suryasetu.config import DT_H                               # noqa: E402

CACHE = ROOT / "results" / "forecast4c_cache"                    # git-ignored (derived from CEEW meters)
OUT = ROOT / "results" / "forecast4c"
# scenarios with a binding shared or local limit in Stage 4B, and the 4A year run that holds their unmanaged loads
OPS_SCEN = ("s4b_head_tight", "s4b_head_insufficient", "s4b_branch_limit", "s4b_low_enrolment", "s4b_local_binding")
DETECT_SCEN = ("uc_head_constraint",) + OPS_SCEN
YEAR = {"three_dt_reference": "three_dt_reference", "uc_head_constraint": "three_dt_reference",
        "s4b_head_tight": "three_dt_reference", "s4b_head_insufficient": "three_dt_reference",
        "s4b_branch_limit": "three_dt_reference", "s4b_low_enrolment": "three_dt_reference",
        "s4b_local_binding": "uc_density_mix"}
VERSION = 1
LABEL = ("SYNTHETIC / SIMULATED feeder. Household load REAL - HISTORICAL (CEEW 2020, resampled); weather REAL (NASA "
         "POWER 2020) with a SYNTHETIC day-ahead forecast error (ASSUMPTION W1); PV MODELLED; EV sessions SIMULATED "
         "(no EV forecast is validated on real behaviour). Forecasts are issued at 00:00 with data up to the end of the "
         "previous day; models are refitted on a rolling origin. Active-power accounting only.")
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


def _git():
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return None


def _np(o):
    return FC._np(o)


# ============================================================================================ datasets and forecasts
def data_key(scen):
    """Scenarios whose unmanaged loads are identical share one dataset (limits/enrolment do not change them)."""
    return YEAR[scen]


def dataset(key, rd=None):
    f = CACHE / f"dataset_{key}.npz"
    if f.exists():
        z = np.load(f, allow_pickle=False)
        ds = {k: z[k] for k in z.files}
        ds["tids"] = [str(x) for x in ds["tids"]]
        ds["dates"] = np.array([str(x) for x in ds["dates"]])
        return ds
    rd = rd or R.load_real(verbose=False)
    net = F.Network(F.FeederConfig.load(key), rd)
    z = np.load(ROOT / "results" / "feeder_cache" / f"{key}.npz")
    ds = Q.build_dataset(net, z["tx"])
    if not np.allclose(ds["TX"].sum(0), z["head"]):
        raise RuntimeError("4A year cache: DT loads do not add up to the head")
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(f, **{k: (np.array(v) if not isinstance(v, np.ndarray) else v) for k, v in ds.items()})
    return dataset(key)


def _day_range(ds, a, b):
    d = pd.DatetimeIndex(ds["dates"])
    return [i for i in range(len(d)) if pd.Timestamp(a) <= d[i] <= pd.Timestamp(b)]


def _mae(ds, fc, days, key):
    return float(np.nanmean(np.abs(ds[key][:, days] - fc[key][:, days])))


def select_alpha(ds, cfg, model):
    """Ridge strength chosen on the VALIDATION period only (forecasts there are themselves rolling-origin)."""
    val = _day_range(ds, *Q.VALID)
    scores = {}
    for a in Q.RIDGE_ALPHAS:
        fc = Q.forecast_year(ds, cfg, model, alpha=a, days=val)
        scores[a] = _mae(ds, fc, val, "U") + _mae(ds, fc, val, "TX")
    best = min(scores, key=scores.get)
    return best, {str(k): v for k, v in scores.items()}


def forecasts(key):
    """Rolling-origin forecasts of every model from the validation start to the end of the year."""
    ds = dataset(key)
    cfg = F.FeederConfig.load(key)
    days = list(range(_day_range(ds, *Q.VALID)[0], len(ds["dates"])))
    meta = {}
    for m in Q.MODELS:
        f = CACHE / f"fc_{key}_{m}.npz"
        if f.exists():
            meta[m] = json.loads((CACHE / f"fc_{key}_{m}.json").read_text(encoding="utf-8"))
            continue
        t1 = time.time()
        alpha, scores = (select_alpha(ds, cfg, m) if m in ("regression", "feeder_aware") else (None, None))
        fc = Q.forecast_year(ds, cfg, m, alpha=alpha or 3.0, days=days, verbose=True)
        for k in ("U", "TX"):
            if f"{k}_p10" not in fc:
                fc[f"{k}_p10"], fc[f"{k}_p90"] = Q.empirical_bands(ds, fc, k)
        np.savez_compressed(f, **fc)
        meta[m] = dict(alpha=alpha, validation_scores=scores, seconds=time.time() - t1,
                       bands="model quantiles + conformal widening (existing DTForecaster)" if m == "lgbm" else
                       "empirical P10/P90 of the model's own past 28 days of out-of-sample residuals")
        (CACHE / f"fc_{key}_{m}.json").write_text(json.dumps(meta[m]), encoding="utf-8")
        log(f"{key} {m}: {time.time() - t1:.0f}s alpha={alpha}")
    return meta


def load_fc(key, m):
    src = Q.ABLATIONS.get(m, m)
    z = np.load(CACHE / f"fc_{key}_{src}.npz")
    fc = {k: z[k] for k in z.files}
    if m in Q.ABLATIONS:                       # regression_no_ac: same load forecast, device forecasts unchanged
        fc["ACR"] = np.ones_like(fc["ACR"])
    return fc


# ============================================================================================ forecast metrics
def _err(y, f):
    e = f - y
    return dict(mae_kw=float(np.nanmean(np.abs(e))), rmse_kw=float(np.sqrt(np.nanmean(e ** 2))),
                bias_kw=float(np.nanmean(e)),
                nmae_pct=float(100 * np.nanmean(np.abs(e)) / max(1e-9, np.nanmean(np.abs(y)))))


def forecast_metrics(key, ds, fcs, cfg):
    test = _day_range(ds, *Q.TEST)
    nodes, S = Q.hierarchy(cfg)
    tix = {t: i for i, t in enumerate(ds["tids"])}
    head = ds["TX"].sum(0)
    thr = np.quantile(head[test].max(1), 0.8)
    stress = [d for d in test if head[d].max() >= thr]               # top-20 % unmanaged head-peak days
    ordinary = [d for d in test if d not in stress]
    hours = {"00-06": slice(0, 24), "06-12": slice(24, 48), "12-18": slice(48, 72), "18-24": slice(72, 96)}
    out = dict(test_days=len(test), stress_definition="top 20 % of test days by unmanaged head peak "
               f"(>= {thr:.1f} kW)", stress_days=len(stress), models={})
    for m, fc in fcs.items():
        res = {}
        for name, ts in nodes:
            idx = [tix[t] for t in ts]
            for tgt in ("U", "TX"):
                y = ds[tgt][idx].sum(0)
                f = fc[tgt][idx].sum(0)
                lo = fc[f"{tgt}_p10"][idx].sum(0) if len(idx) == 1 else None
                hi = fc[f"{tgt}_p90"][idx].sum(0) if len(idx) == 1 else None
                r = dict(all=_err(y[test], f[test]), stress=_err(y[stress], f[stress]),
                         ordinary=_err(y[ordinary], f[ordinary]),
                         by_horizon={h: _err(y[test][:, s], f[test][:, s]) for h, s in hours.items()},
                         daily_peak=dict(**_err(y[test].max(1), f[test].max(1)),
                                         stress_bias_kw=float(np.mean(f[stress].max(1) - y[stress].max(1)))))
                if lo is not None:
                    inside = (y[test] >= lo[test]) & (y[test] <= hi[test])
                    ok = ~np.isnan(lo[test])
                    r["p10_p90_coverage_pct"] = float(100 * inside[ok].mean())
                    r["p10_p90_width_kw"] = float(np.nanmean(hi[test] - lo[test]))
                    ins = (y[stress] >= lo[stress]) & (y[stress] <= hi[stress])
                    r["p10_p90_coverage_stress_pct"] = float(100 * ins[~np.isnan(lo[stress])].mean())
                res[f"{name}|{tgt}"] = r
        # PV (MODELLED) and AC device forecast, per DT
        for k, t in enumerate(ds["tids"]):
            pvf = ds["pv_kw_per_ghi"][k] * ds["ghi_fc"]
            res[f"transformer:{t}|PV"] = dict(all=_err(ds["PV"][k][test], pvf[test]),
                                             note="identical for every model (PV = derate x kWp x forecast GHI)")
            ac_fc = fc["AC"][k] if m in ("regression", "feeder_aware") else ds["ACF"][k]
            res[f"transformer:{t}|AC"] = dict(all=_err(ds["AC"][k][test], ac_fc[test]),
                                             stress=_err(ds["AC"][k][stress], ac_fc[stress]))
        out["models"][m] = res
    return out


def detection_metrics(scen, ds, fcs, cfg):
    """Day-ahead constraint detection on the TEST period: does the forecast of UNMANAGED load exceed a configured
    limit (head, branch, transformer) on the days when the realised unmanaged load does?"""
    test = _day_range(ds, *Q.TEST)
    tix = {t: i for i, t in enumerate(ds["tids"])}
    cons = [(f"head:{cfg.feeder.id}", [t.id for t in cfg.transformers], cfg.head_limit_kw(), 1.0)]
    for b in cfg.branches:
        if b.limit_kw() is not None:
            cons.append((f"branch:{b.id}", cfg.transformers_under(b.id), b.limit_kw(), 1.0))
    for t in cfg.transformers:
        cons.append((f"transformer:{t.id}", [t.id], t.rating_kva * t.capacity_limit_pu * t.power_factor, 1.0))
    out = {}
    for name, ts, lim, _ in cons:
        idx = [tix[t] for t in ts]
        y = ds["TX"][idx].sum(0)[test]
        actual = np.abs(y).max(1) > lim
        if not actual.any() and name.startswith("transformer"):
            continue
        row = dict(limit_kw=lim, actual_violation_days=int(actual.sum()), models={})
        for m, fc in fcs.items():
            r = {}
            for q in ("p50", "p90"):
                key = "TX" if q == "p50" else "TX_p90"
                f = fc[key][idx].sum(0)[test] if q == "p50" or len(idx) == 1 else \
                    (fc["TX"][idx].sum(0) + np.sqrt(((fc["TX_p90"][idx] - fc["TX"][idx]) ** 2).sum(0)))[test]
                pred = np.abs(f).max(1) > lim
                tp, fp, fn = int((pred & actual).sum()), int((pred & ~actual).sum()), int((~pred & actual).sum())
                lead, timing = [], []
                for j in np.where(pred & actual)[0]:
                    a0 = int(np.argmax(np.abs(y[j]) > lim))
                    f0 = int(np.argmax(np.abs(f[j]) > lim))
                    lead.append(a0 * DT_H)                       # issued at 00:00 of the day
                    timing.append((f0 - a0) * DT_H)
                blk_a, blk_p = np.abs(y) > lim, np.abs(f) > lim
                r[q] = dict(true_positive_days=tp, false_alarm_days=fp, missed_days=fn,
                            precision=tp / (tp + fp) if tp + fp else None, recall=tp / (tp + fn) if tp + fn else None,
                            lead_time_h_median=float(np.median(lead)) if lead else None,
                            first_exceedance_timing_error_h_median=float(np.median(timing)) if timing else None,
                            block_recall=float((blk_a & blk_p).sum() / max(1, blk_a.sum())),
                            block_false_alarm_blocks=int((blk_p & ~blk_a).sum()),
                            missed_exceedance_kwh=float((np.clip(np.abs(y) - lim, 0, None) * (~pred)[:, None]).sum() * DT_H))
            row["models"][m] = r
        out[name] = row
    return out


def forecast():
    keys = sorted({data_key(s) for s in DETECT_SCEN})
    rd = R.load_real(verbose=False)
    meta, fm, det = {}, {}, {}
    for key in keys:
        dataset(key, rd)
        meta[key] = forecasts(key)
        ds = dataset(key)
        cfg = F.FeederConfig.load(key)
        fcs = {m: load_fc(key, m) for m in Q.MODELS}
        fm[key] = forecast_metrics(key, ds, fcs, cfg)
        for s in DETECT_SCEN:
            if data_key(s) == key:
                det[s] = detection_metrics(s, ds, fcs, F.FeederConfig.load(s))
        log(f"metrics {key}")
    OUT.mkdir(parents=True, exist_ok=True)
    common = dict(label=LABEL, git_commit=_git(), version=VERSION, weather_forecast_error=Q.WEATHER_ERR,
                  periods=dict(train_from_day_index=Q.TRAIN_START, validation=Q.VALID, test=Q.TEST,
                               refit_every_days=Q.REFIT_EVERY, lgbm_refit_every_days=Q.LGBM_REFIT_EVERY,
                               min_train_days=Q.MIN_TRAIN_DAYS))
    (OUT / "forecast_metrics.json").write_text(json.dumps(dict(common, model_meta=meta, metrics=fm), indent=1, default=_np), encoding="utf-8")
    (OUT / "constraint_detection.json").write_text(json.dumps(dict(common, scenarios=det), indent=1, default=_np), encoding="utf-8")


# ============================================================================================ operational runs
def ops_units():
    fams, jobs = FC.units()
    out = []
    for fam, date, tag, scen in jobs:
        sel = tuple(s for s in scen if s in OPS_SCEN)
        if not sel or not (pd.Timestamp(Q.TEST[0]) <= pd.Timestamp(date) <= pd.Timestamp(Q.TEST[1])):
            continue                                       # operational evaluation on TEST-period days only
        for m in Q.OPS_MODELS:
            out.append((m, fam, date, tag, sel))
    return out


def _limit_detection(fr, lim):
    """Per shared limit: re-plan times (block) at which the plan showed the limit binding or violated."""
    return {L.name: [int(l["t0"]) for l in fr.logs
                     if l["limits"][L.name]["binding_blocks"] > 0 or l["limits"][L.name]["planned_violation_blocks"] > 0]
            for L in lim}


def run_ops_unit(arg):
    m, fam, date, tag, scen = arg
    f = CACHE / f"ops_{m}_{fam}_{date}.json"
    if f.exists() and json.loads(f.read_text(encoding="utf-8")).get("version") == VERSION:
        return f.name
    rd = R.load_real(verbose=False)
    nets = {s: F.Network(F.FeederConfig.load(s), rd) for s in scen}
    net = nets[scen[0]]
    tids = [t.id for t in net.cfg.transformers]
    key = data_key(scen[0])
    ds = dataset(key)
    prov = Q.Provider(load_fc(key, m), ds)
    d = pd.Timestamp(date)
    base = {t: P.chain(d, "baseline", dtx=net.dt[t], cfg=net.txcfg[t])[2] for t in tids}
    ref = json.loads((FC.CACHE / f"{fam}_{date}.json").read_text(encoding="utf-8"))

    def rec(n2, runs):
        r = {}
        for (h, a, rr), t in zip(runs, tids):
            enrol = n2.scen[t].enrol_fn(n2.dt[t])
            r[t] = FC._tx_record(n2.txcfg[t], h, a, rr, base[t], enrol(h) if enrol else None)
            if r[t]["sig"] != ref["strategies"]["baseline"][t]["sig"]:
                raise RuntimeError(f"{m} {fam} {date} {t}: inputs differ from Stage 4B")
        return r
    out = dict(model=m, family=fam, date=date, tag=tag, scenarios=list(scen), version=VERSION, label=LABEL)
    t1 = time.time()
    runs, fr = FO.chain_feeder(net, d, "independent", forecast=prov)
    out["independent"] = dict(tx=rec(net, runs), wall_s=time.time() - t1, solve_s=fr.solve_s)
    out["coordinated"] = {}
    for s in scen:
        n2 = nets[s]
        lim = FO.shared_limits(n2.cfg)
        t1 = time.time()
        runs, fr = FO.chain_feeder(n2, d, "coordinated", lim, forecast=Q.Provider(load_fc(key, m), ds))
        st = {}
        for l in fr.logs:
            st[l["status"]] = st.get(l["status"], 0) + 1
        out["coordinated"][s] = dict(tx=rec(n2, runs), wall_s=time.time() - t1, solve_s=fr.solve_s,
                                     replans=len(fr.logs), statuses=st,
                                     relaxed=sum(l["status"] == "relaxed" for l in fr.logs),
                                     max_solve_s=max(l["solve_s"] for l in fr.logs),
                                     detect_t0=_limit_detection(fr, lim),
                                     service_slack_excess_max=max(l.get("service_slack_plan", 0.0) -
                                                                  l.get("service_slack_ref", 0.0) for l in fr.logs))
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, default=_np), encoding="utf-8")
    return f.name


def run():
    todo = [u for u in ops_units() if not (CACHE / f"ops_{u[0]}_{u[1]}_{u[2]}.json").exists() or
            json.loads((CACHE / f"ops_{u[0]}_{u[1]}_{u[2]}.json").read_text(encoding="utf-8")).get("version") != VERSION]
    log(f"{len(ops_units())} operational units, {len(todo)} to run")
    todo.sort(key=lambda u: (-len(u[4]), Q.OPS_MODELS.index(u[0])))
    with mp.get_context("fork").Pool(2) as pool:
        for k, name in enumerate(pool.imap_unordered(run_ops_unit, todo), 1):
            log(f"{k}/{len(todo)} {name}")


# ============================================================================================ operational summary
def summarise():
    import fallback_experiment as FX
    units = ops_units()
    rows = {}
    for m, fam, date, tag, scen in units:
        r = json.loads((CACHE / f"ops_{m}_{fam}_{date}.json").read_text(encoding="utf-8"))
        ref = json.loads((FC.CACHE / f"{fam}_{date}.json").read_text(encoding="utf-8"))
        orc = FC.CACHE / f"oracle_{fam}_{date}.json"
        orc = json.loads(orc.read_text(encoding="utf-8")) if orc.exists() else None
        for s in scen:
            rows.setdefault(s, {}).setdefault(date, dict(tag=tag, ref=ref, oracle=orc, fam=fam))[m] = r
    OUT.mkdir(parents=True, exist_ok=True)
    allres = dict(label=LABEL, git_commit=_git(), version=VERSION,
                  note="Unmanaged, tariff-only and static strategies use no forecast; quoted from Stage 4B. "
                       "persistence here is re-run under the Stage 4C information boundary (day-ahead temperature "
                       "forecast in the planner instead of the realised temperature used in Stage 4B); "
                       "stage4b_persistence is the accepted Stage 4B result for the same days.",
                  scenarios={})
    for s, by_date in rows.items():
        cfg = F.FeederConfig.load(s)
        tids = [t.id for t in cfg.transformers]
        ds = dataset(data_key(s))
        dix = {d: i for i, d in enumerate(ds["dates"])}
        lims = FO.shared_limits(cfg)
        res = dict(name=s, description=cfg.description, label=LABEL, periods={})
        for tag in ("stress", "ordinary", "all"):
            dd = sorted(d for d, v in by_date.items() if tag == "all" or v["tag"] == tag)
            if not dd:
                continue
            per = {}

            def ev(get):
                X = {t: np.array([get(by_date[d])[t]["net"] for d in dd]) for t in tids}
                return FX.evaluate(cfg, X, [get(by_date[d]) for d in dd])
            for strat in ("baseline", "tariff_diverse", "static_guarded"):
                per[strat] = ev(lambda v, st=strat: v["ref"]["strategies"][st])
            per["stage4b_persistence|independent"] = ev(lambda v: v["ref"]["strategies"]["independent"])
            per["stage4b_persistence|coordinated"] = ev(lambda v: v["ref"]["coordinated"][s]["tx"])
            if all(by_date[d]["oracle"] and s in by_date[d]["oracle"].get("coordinated_oracle", {}) for d in dd):
                per["perfect_foresight_DIAGNOSTIC|independent"] = ev(lambda v: v["oracle"]["independent_oracle"]["tx"])
                per["perfect_foresight_DIAGNOSTIC|coordinated"] = ev(lambda v: v["oracle"]["coordinated_oracle"][s]["tx"])
            for m in Q.OPS_MODELS:
                per[f"{m}|independent"] = ev(lambda v, mm=m: v[mm]["independent"]["tx"])
                e = ev(lambda v, mm=m: v[mm]["coordinated"][s]["tx"])
                cc = [by_date[d][m]["coordinated"][s] for d in dd]
                e["solver"] = dict(relaxed_replans=int(sum(c["relaxed"] for c in cc)),
                                   replans=int(sum(c["replans"] for c in cc)),
                                   statuses=FX._merge([c["statuses"] for c in cc]),
                                   solve_s_day_mean=float(np.mean([c["solve_s"] for c in cc])),
                                   max_solve_s_per_replan=float(max(c["max_solve_s"] for c in cc)),
                                   service_slack_excess_max=float(max(c["service_slack_excess_max"] for c in cc)))
                e["solve_s_day_mean_independent"] = float(np.mean([sum(by_date[d][m]["independent"]["tx"][t]["solve_s"]
                                                                       for t in tids) for d in dd]))
                # operational detection: did the coordinated planner see each shared limit before the unmanaged
                # load first exceeded it that day?
                det = {}
                for L in lims:
                    idx = [ds["tids"].index(cfg.transformers[i].id) for i in L.tx]
                    lead, miss, fa, hit = [], 0, 0, 0
                    for d, c in zip(dd, cc):
                        y = ds["TX"][idx, dix[d]].sum(0)
                        exc = np.abs(y) > L.limit_kw
                        seen = c["detect_t0"][L.name]
                        if exc.any():
                            a0 = int(np.argmax(exc))
                            early = [t0 for t0 in seen if t0 <= a0]
                            if early:
                                hit += 1
                                lead.append((a0 - min(early)) * DT_H)
                            else:
                                miss += 1
                        elif seen:
                            fa += 1
                    det[L.name] = dict(days_with_unmanaged_exceedance=hit + miss, seen_before_first_exceedance=hit,
                                       missed=miss, days_flagged_without_unmanaged_exceedance=fa,
                                       lead_time_h_median=float(np.median(lead)) if lead else None)
                e["operational_detection"] = det
                per[f"{m}|coordinated"] = e
            for m in Q.OPS_MODELS:
                a, b = per[f"{m}|independent"], per[f"{m}|coordinated"]
                per[f"{m}|coordinated_minus_independent"] = dict(
                    total_exceedance_kwh=b["total_exceedance_kwh"] - a["total_exceedance_kwh"],
                    total_hours_above=b["total_hours_above"] - a["total_hours_above"],
                    max_violation_pct_of_limit=b["max_violation_pct_of_limit"] - a["max_violation_pct_of_limit"],
                    cost_rs_day=b["cost_rs_day"] - a["cost_rs_day"])
            res["periods"][tag] = dict(days=dd, **per)
        (OUT / f"operational_{s}.json").write_text(json.dumps(res, indent=1, default=_np), encoding="utf-8")
        st = res["periods"]["stress"]
        allres["scenarios"][s] = {k: dict(exceedance_kwh=v["total_exceedance_kwh"], hours_above=v["total_hours_above"],
                                          max_violation_pct=v["max_violation_pct_of_limit"],
                                          worst=v["worst_constraint"], ev_readiness_pct=v["ev_readiness_pct"])
                                  for k, v in st.items() if isinstance(v, dict) and "worst_constraint" in v}
        log(f"summarised {s}")
    (OUT / "operational_summary.json").write_text(json.dumps(allres, indent=1, default=_np), encoding="utf-8")


if __name__ == "__main__":
    {"forecast": forecast, "run": run, "summarise": summarise}[sys.argv[1]]()
