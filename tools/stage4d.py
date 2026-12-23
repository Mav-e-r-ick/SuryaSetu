"""
Stage 4D runner (EXPERIMENTAL). Frozen manifest: experiments/stage4d_manifest.json (sha256 checked before any run).

    python tools/stage4d.py prepare    # as-of datasets, forecasts (3 weather sigmas), AC grouped evaluation,
                                       # forecast metrics, integrity diagnostics -> results/stage4d/*.json
    python tools/stage4d.py run        # the pre-registered arms (resumable; cache results/stage4d_cache, git-ignored)
    python tools/stage4d.py summarise  # results/stage4d/summary.json + per-scenario files

Every network limit is evaluated on REALISED loads by the Stage 4B / objective-study evaluator, independently of
the optimiser. Nothing here changes production behaviour.
"""
from __future__ import annotations

import hashlib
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

import fallback_experiment as FX                                # noqa: E402
import feeder_compare as FC                                     # noqa: E402
import run_prototype as P                                       # noqa: E402
from suryasetu import asof as A                                 # noqa: E402
from suryasetu import feeder as F                               # noqa: E402
from suryasetu import feeder_opt as FO                          # noqa: E402
from suryasetu import forecast4c as Q                           # noqa: E402
from suryasetu import forecast4d as Z                           # noqa: E402
from suryasetu import realdt as R                               # noqa: E402
from suryasetu.config import BLOCKS, DT_H                       # noqa: E402
from suryasetu.simulate import Override, flatten                # noqa: E402

MANIFEST = ROOT / "experiments" / "stage4d_manifest.json"
SHA = ROOT / "experiments" / "stage4d_manifest.sha256"
CACHE = ROOT / "results" / "stage4d_cache"
OUT = ROOT / "results" / "stage4d"
KEY = {"453688f74a21": "three_dt_reference", "783495e79b81": "uc_density_mix"}
VERSION = 1
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


def manifest():
    raw = MANIFEST.read_bytes()
    h = hashlib.sha256(raw).hexdigest()
    if SHA.exists() and SHA.read_text(encoding="utf-8").split()[0] != h:
        raise RuntimeError("experiment manifest changed after it was frozen (sha256 mismatch)")
    return json.loads(raw), h


def _git():
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return None


def _np(o):
    return FC._np(o)


# ============================================================================================ prepare
def ds_path(key):
    return CACHE / f"ds_{key}.npz"


def load_ds(key, sigma=1.0, rd=None):
    z = np.load(ds_path(key), allow_pickle=False)
    ds = {k: z[k] for k in z.files}
    ds["tids"] = [str(x) for x in ds["tids"]]
    ds["dates"] = np.array([str(x) for x in ds["dates"]])
    if sigma != 1.0:
        rd = rd or R.load_real(verbose=False)
        ds = Z.with_weather(ds, rd, sigma)
    return ds


def fc_path(key, model, sigma):
    return CACHE / f"fc_{key}_{model}_s{sigma}.npz"


def load_fc(key, model, sigma=1.0):
    s = 1.0 if model == "persistence" else sigma
    z = np.load(fc_path(key, model, s))
    return {k: z[k] for k in z.files}


def _days(ds, a, b):
    d = pd.DatetimeIndex(ds["dates"])
    return [i for i in range(len(d)) if pd.Timestamp(a) <= d[i] <= pd.Timestamp(b)]


def _err(y, f):
    e = f - y
    return dict(mae_kw=float(np.nanmean(np.abs(e))), rmse_kw=float(np.sqrt(np.nanmean(e ** 2))),
                bias_kw=float(np.nanmean(e)), nmae_pct=float(100 * np.nanmean(np.abs(e)) / max(1e-9, np.nanmean(np.abs(y)))))


def prepare():
    man, h = manifest()
    rd = R.load_real(verbose=False)
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    nets = {}
    for fam, key in KEY.items():
        net = A.enable(F.Network(F.FeederConfig.load(key), rd))
        nets[key] = net
        if not ds_path(key).exists():
            z = np.load(ROOT / "results" / "feeder_cache" / f"{key}.npz")
            ds = Z.dataset_asof(net, z["tx"])
            np.savez_compressed(ds_path(key), **{k: (np.array(v) if not isinstance(v, np.ndarray) else v)
                                                for k, v in ds.items()})
            log(f"dataset {key}")
    # ---- forecasts: persistence + regression (ridge strength chosen on VALIDATION, as-of, sigma 1.0)
    alphas = {}
    for key in KEY.values():
        ds = load_ds(key)
        cfg = F.FeederConfig.load(key)
        val = _days(ds, *Q.VALID)
        dsr = dict(ds)
        scores = {}
        for a in Q.RIDGE_ALPHAS:
            f = Q.forecast_year(ds, cfg, "regression", alpha=a, days=val)
            scores[a] = float(np.nanmean(np.abs(ds["U_real"][:, val] - f["U"][:, val])) +
                              np.nanmean(np.abs(ds["TX_real"][:, val] - f["TX"][:, val])))
        alphas[key] = dict(chosen=min(scores, key=scores.get), validation=scores)
        days = list(range(val[0], len(ds["dates"])))
        if not fc_path(key, "persistence", 1.0).exists():
            np.savez_compressed(fc_path(key, "persistence", 1.0), **Q.forecast_year(ds, cfg, "persistence", days=days))
        for s in Z.WEATHER_SIGMAS:
            if not fc_path(key, "regression", s).exists():
                dss = load_ds(key, s, rd)
                np.savez_compressed(fc_path(key, "regression", s),
                                    **Q.forecast_year(dss, cfg, "regression", alpha=alphas[key]["chosen"], days=days))
        log(f"forecasts {key} alpha={alphas[key]['chosen']}")
    fm = forecast_metrics(rd)
    ac = ac_evaluation(rd, nets)
    integ = integrity(rd, nets)
    common = dict(label=man["label"], manifest_sha256=h, git_commit=_git(), ridge_alpha=alphas)
    (OUT / "forecast_metrics.json").write_text(json.dumps(dict(common, **fm), indent=1, default=_np), encoding="utf-8")
    (OUT / "ac_forecast_evaluation.json").write_text(json.dumps(dict(common, **ac), indent=1, default=_np), encoding="utf-8")
    (OUT / "integrity.json").write_text(json.dumps(dict(common, **integ), indent=1, default=_np), encoding="utf-8")


def forecast_metrics(rd):
    """DT/head forecast error (as-of) against REALISED loads, by weather sigma, location, horizon and condition."""
    out = {}
    hours = {"00-06": slice(0, 24), "06-12": slice(24, 48), "12-18": slice(48, 72), "18-24": slice(72, 96)}
    for key in KEY.values():
        ds = load_ds(key)
        cfg = F.FeederConfig.load(key)
        test = _days(ds, *Q.TEST)
        head = ds["TX_real"].sum(0)
        thr = np.quantile(head[test].max(1), 0.8)
        stress = [d for d in test if head[d].max() >= thr]
        res = dict(stress_definition=f"top 20 % of test days by unmanaged head peak (>= {thr:.1f} kW)", models={})
        nodes, _ = Q.hierarchy(cfg)
        tix = {t: i for i, t in enumerate(ds["tids"])}
        for model, sigmas in (("persistence", (1.0,)), ("regression", Z.WEATHER_SIGMAS)):
            for s in sigmas:
                fc = load_fc(key, model, s)
                r = {}
                for name, ts in nodes:
                    idx = [tix[t] for t in ts]
                    for tgt, act in (("U", "U_real"), ("TX", "TX_real")):
                        y, f = ds[act][idx].sum(0), fc[tgt][idx].sum(0)
                        r[f"{name}|{tgt}"] = dict(all=_err(y[test], f[test]), stress=_err(y[stress], f[stress]),
                                                  by_horizon={k: _err(y[test][:, v], f[test][:, v]) for k, v in hours.items()},
                                                  stress_peak_bias_kw=float(np.mean(f[stress].max(1) - y[stress].max(1))))
                res["models"][f"{model}|sigma{s}"] = r
        out[key] = res
    return dict(forecast_metrics=out, note="as-of layer; actual = realised day; stage 4C (pre-as-of) metrics are in results/forecast4c/")


def _meter_dt(net):
    return {m: t for t, dt in net.dt.items() for m, _ in dt.picks}


def ac_evaluation(rd, nets):
    """Home-specific AC forecasts vs percentile baselines, GROUPED validation by original AC meter (live days only,
    test period, monthly rolling cut-offs); plus DT-aggregate error with and without copies."""
    net = nets["three_dt_reference"]
    dt0 = next(iter(net.dt.values()))
    meters = np.where(dt0.has_ac)[0]
    ds = load_ds("three_dt_reference")
    tfc = ds["temp_fc"]
    fc_reg = load_fc("three_dt_reference", "regression", 1.0)
    mdt = _meter_dt(net)
    tix = {t: i for i, t in enumerate(ds["tids"])}
    mac = Z.MeterAC(rd, meters, tfc)
    test = _days(ds, *Q.TEST)
    tmax = rd.temp.max(1)
    hot_thr = np.quantile(tmax[test], 0.8)
    months = sorted({pd.Timestamp(str(ds["dates"][d])).to_period("M") for d in test})
    rows = []
    for g, fold in enumerate(Z.grouped_folds(meters)):
        train = np.array([m for m in meters if m not in set(fold.tolist())])
        for mo in months:
            cut = int((mo.to_timestamp() - pd.Timestamp(rd.dates[0])).days)
            model = mac.fit(cut, train)
            for t in [d for d in test if pd.Timestamp(str(ds["dates"][d])).to_period("M") == mo]:
                for m in fold:
                    if not mac.live[t, m]:
                        continue
                    p = mac.predict(m, t, t, model)
                    if p is None:
                        rows.append(dict(m=int(m), t=t, insufficient=True))
                        continue
                    y = rd.ac[t, :, m].astype(float)
                    acr = float(fc_reg["ACR"][tix[mdt[m]], t])
                    rows.append(dict(m=int(m), t=t, insufficient=False, hot=bool(tmax[t] >= hot_thr), y=y,
                                     on=bool(y.sum() * DT_H >= Z.ON_KWH), p_on=p["p_on"],
                                     f=dict(C_home_specific=p["expected"], A_q30=p["q30"], A_median=p["med"],
                                            A_mean7=p["mean7"], B_stage4c_dt_ratio=p["q30"] * acr)))
        log(f"AC fold {g + 1}/{Z.FOLDS}")
    ok = [r for r in rows if not r["insufficient"]]
    models = list(ok[0]["f"])
    res = dict(meters=len(meters), folds=Z.FOLDS, meter_days=len(rows), usable=len(ok),
               insufficient_history=len(rows) - len(ok), hot_meter_days=int(sum(r["hot"] for r in ok)),
               hot_definition=f"test days with daily max temperature >= {hot_thr:.1f} C (top 20 %)", models={})
    act = np.array([r["y"].sum() * DT_H for r in ok])
    hot = np.array([r["hot"] for r in ok])
    mids = np.array([r["m"] for r in ok])
    for k in models:
        F_ = np.array([r["f"][k] for r in ok])
        Y = np.array([r["y"] for r in ok])
        fd = F_.sum(1) * DT_H
        blk = np.abs(F_ - Y).mean(1)
        per_m = pd.DataFrame(dict(m=mids, mae=blk, bias=fd - act)).groupby("m").mean()
        res["models"][k] = dict(daily_bias_kwh=dict(all=float((fd - act).mean()), hot=float((fd - act)[hot].mean())),
                                block_mae_kw=dict(all=float(blk.mean()), hot=float(blk[hot].mean())),
                                block_rmse_kw=float(np.sqrt(((F_ - Y) ** 2).mean())),
                                per_meter_mae_kw={q: float(np.quantile(per_m.mae, v)) for q, v in
                                                  (("p10", .1), ("p50", .5), ("p90", .9), ("max", 1.0))},
                                per_meter_daily_bias_kwh={q: float(np.quantile(per_m.bias, v)) for q, v in
                                                          (("p10", .1), ("p50", .5), ("p90", .9), ("max", 1.0), ("min", 0.0))},
                                over_forecast_kwh_per_meter_day=float(np.clip(F_ - Y, 0, None).sum(1).mean() * DT_H))
    pon = np.array([r["p_on"] for r in ok])
    on = np.array([r["on"] for r in ok], float)
    bins = np.clip((pon * 10).astype(int), 0, 9)
    res["p_on_calibration"] = dict(brier=float(np.mean((pon - on) ** 2)),
                                   brier_climatology=float(np.mean((on.mean() - on) ** 2)),
                                   deciles=[dict(bin=b / 10, n=int((bins == b).sum()), mean_p=float(pon[bins == b].mean()),
                                                 observed=float(on[bins == b].mean())) for b in range(10) if (bins == b).any()])
    res["dt_aggregate"] = dt_aggregate(rd, nets, mac)
    return dict(ac_forecast_evaluation=res,
                note="original meters only; copies never used as independent households; grouped folds by meter")


def dt_aggregate(rd, nets, mac):
    """DT-aggregate AC error of each per-home forecast summed over the DT's controllable AC homes (test period).
    'all homes' includes copies (replay contamination, flagged); 'originals' sums original homes only."""
    out = {}
    for key, net in nets.items():
        ds = load_ds(key)
        fc_reg = load_fc(key, "regression", 1.0)
        test = _days(ds, *Q.TEST)
        tmax = rd.temp.max(1)
        hot = set(d for d in test if tmax[d] >= np.quantile(tmax[test], 0.8))
        res = {}
        for k, t in enumerate(ds["tids"]):
            dt = net.dt[t]
            acc = {n: dict(all=[], orig=[]) for n in ("A_q30_asof", "B_stage4c_dt_ratio", "D_home_specific_expected")}
            act_all, act_orig, hotm = [], [], []
            for d in test:
                h, _ = dt.day(pd.Timestamp(str(ds["dates"][d])))
                q30_all = q30_o = e_all = e_o = y_all = y_o = 0.0
                for x in h:
                    for dv in x.devices:
                        if dv.kind != "ac" or not dv.params.get("svc"):
                            continue
                        i = x.idx
                        m, sh = dt.picks[i]
                        f = 1.0 if dt.home_scale is None else float(dt.home_scale[i])
                        p = mac.predict(m, d + sh, d, mac.model_for(d + sh))
                        e = (p["expected"].sum() * DT_H * f) if p is not None else float(dv.params["b_fc"].sum() * DT_H)
                        q = float(dv.params["b_fc"].sum() * DT_H)
                        y = float(dv.params["b"].sum() * DT_H)
                        q30_all += q
                        e_all += e
                        y_all += y
                        if sh == 0:
                            q30_o += q
                            e_o += e
                            y_o += y
                acr = float(fc_reg["ACR"][k, d])
                acc["A_q30_asof"]["all"].append(q30_all - y_all)
                acc["A_q30_asof"]["orig"].append(q30_o - y_o)
                acc["B_stage4c_dt_ratio"]["all"].append(q30_all * acr - y_all)
                acc["B_stage4c_dt_ratio"]["orig"].append(q30_o * acr - y_o)
                acc["D_home_specific_expected"]["all"].append(e_all - y_all)
                acc["D_home_specific_expected"]["orig"].append(e_o - y_o)
                act_all.append(y_all)
                act_orig.append(y_o)
                hotm.append(d in hot)
            hm = np.array(hotm)
            res[t] = dict(actual_daily_kwh_mean=float(np.mean(act_all)), actual_daily_kwh_mean_originals=float(np.mean(act_orig)),
                          models={n: dict(bias_all_homes=float(np.mean(v["all"])), mae_all_homes=float(np.mean(np.abs(v["all"]))),
                                          hot_bias_all_homes=float(np.mean(np.array(v["all"])[hm])),
                                          bias_originals=float(np.mean(v["orig"])), mae_originals=float(np.mean(np.abs(v["orig"]))),
                                          hot_bias_originals=float(np.mean(np.array(v["orig"])[hm])))
                                  for n, v in acc.items()})
        out[key] = res
    return out


def integrity(rd, nets):
    net = nets["three_dt_reference"]
    dt0 = next(iter(net.dt.values()))
    cut = int((pd.Timestamp(Q.TEST[0]) - pd.Timestamp(rd.dates[0])).days)
    a, b = A.enrolment_asof(rd, cut, R.ENROL_AC_KWH_DAY, R.ENROL_PUMP_KWH_DAY, dt0.burst_share)
    return dict(L1_forward_fill=A.forward_fill_exposure(rd),
                L2_start_of_year="history view returns MISSING; tested (tests/test_asof.py)",
                L3_replay={k: A.replay_share(n, "2020-07-20") for k, n in nets.items()},
                L4_enrolment=dict(accepted_ac_meters=int(dt0.has_ac.sum()), asof_pre_test_ac_meters=int(a.sum()),
                                  ac_classification_differs=int((a != dt0.has_ac).sum()),
                                  accepted_pump_meters=int(dt0.has_burst.sum()), asof_pre_test_pump_meters=int(b.sum()),
                                  pump_classification_differs=int((b != dt0.has_burst).sum()),
                                  note="accepted enrolment kept for every arm so inputs stay identical to Stage 4B"))


# ============================================================================================ runs
def units(man):
    out = []
    for arm in man["arms"]:
        for fam, spec in man["days"].items():
            if fam == "rule":
                continue
            scen = [s for s in spec["scenarios"] if arm["scenarios"] == "all" or s in arm["scenarios"]]
            if not scen:
                continue
            days = [(d, "stress") for d in spec["stress"]] + \
                ([(d, "ordinary") for d in spec["ordinary"]] if arm["days"] == "all" else [])
            for d, tag in days:
                out.append((arm["id"], fam, d, tag, tuple(scen)))
    return out


def _unit_file(arm, fam, date):
    return CACHE / f"run_{arm}_{fam}_{date}.json"


def _household_fn(spec, seed):
    def fn(tid, day, homes):
        h = int(hashlib.sha256(f"{seed}|{tid}|{pd.Timestamp(day).date()}".encode()).hexdigest()[:8], 16)
        rng = np.random.default_rng(h)
        devs = flatten(homes)
        ack = rng.random(len(devs)) >= spec["non_ack_share"]
        evs = sorted({d.home for d in devs if d.kind == "ev"})
        k = int(round(spec["ev_override_share"] * len(evs)))
        pick = rng.choice(evs, size=k, replace=False) if k else []
        a, b = spec["override_window_blocks"]
        return dict(ack=ack, overrides=[Override(int(hm), "ev", a, b) for hm in pick])
    return fn


def _provider(arm, key, net, rd, sigma):
    ds = load_ds(key, sigma, rd)
    if arm["forecast"] == "persistence_asof":
        return Q.Provider(load_fc(key, "persistence"), ds)
    if arm["forecast"] == "regression_asof":
        return Q.Provider(load_fc(key, "regression", sigma), ds)
    if arm["forecast"] == "acdc":
        meters = np.where(next(iter(net.dt.values())).has_ac)[0]
        return Z.ProviderACDC(load_fc(key, "regression", sigma), ds, net, Z.MeterAC(rd, meters, ds["temp_fc"]))
    raise ValueError(arm["forecast"])


def _zone_band(h, r):
    """K.h above the household's own setting per controlled AC zone (within the 1 K band) and the peak excursion."""
    devs = flatten(h)
    out, peak = [], 0.0
    for i, d in enumerate(devs):
        if d.kind == "ac" and d.params.get("svc"):
            k = d.params.get("k_per_kwh", 0.0)
            dk = np.maximum(-np.asarray(r.dev_state[i, 1:]), 0.0) * k
            out.append(float(dk.sum() * DT_H))
            peak = max(peak, float(dk.max()))
    return out, peak


def run_unit(u):
    arm_id, fam, date, tag, scen = u
    f = _unit_file(arm_id, fam, date)
    if f.exists() and json.loads(f.read_text(encoding="utf-8")).get("version") == VERSION:
        return f.name
    man, h = manifest()
    arm = next(a for a in man["arms"] if a["id"] == arm_id)
    sigma = float(arm.get("weather_sigma_c", man["weather_sigma_default_c"]))
    rd = R.load_real(verbose=False)
    key = KEY[fam]
    nets = {s: A.enable(F.Network(F.FeederConfig.load(s), rd)) for s in scen}
    net0 = nets[scen[0]]
    tids = [t.id for t in net0.cfg.transformers]
    d = pd.Timestamp(date)
    ref = json.loads((FC.CACHE / f"{fam}_{date}.json").read_text(encoding="utf-8"))
    base = {t: P.chain(d, "baseline", dtx=net0.dt[t], cfg=net0.txcfg[t])[2] for t in tids}
    hh = _household_fn(arm["household"], man["seeds"]["household_overrides_and_non_ack"]) if arm.get("household") else None
    kw = dict(fallback=arm["fallback"], planner_guard=arm["planner_guard"], exec_guard=arm["exec_guard"],
              household_fn=hh)

    def rec(n2, runs, fr, wall):
        out = {}
        for (hm, a, r), t in zip(runs, tids):
            enrol = n2.scen[t].enrol_fn(n2.dt[t])
            x = FC._tx_record(n2.txcfg[t], hm, a, r, base[t], enrol(hm) if enrol else None)
            if x["sig"] != ref["strategies"]["baseline"][t]["sig"]:
                raise RuntimeError(f"{arm_id} {fam} {date} {t}: inputs differ from Stage 4B")
            x["zone_band_kh"], x["zone_peak_k"] = _zone_band(hm, r)
            out[t] = x
        st = {}
        for l in fr.logs:
            st[l["status"]] = st.get(l["status"], 0) + 1
        return dict(tx=out, wall_s=wall, solve_s=fr.solve_s, replans=len(fr.logs), statuses=st,
                    relaxed=sum(l["status"] == "relaxed" for l in fr.logs), warm_relaxed=fr.warm_relaxed,
                    max_solve_s=max((l.get("solve_s", 0.0) for l in fr.logs), default=0.0),
                    exec_log=fr.exec_log,
                    service_min_planned=float(sum(l.get("service_min_planned", 0.0) for l in fr.logs)),
                    network_forced_service=float(sum(l.get("network_forced_service", 0.0) or 0.0 for l in fr.logs)))
    out = dict(arm=arm_id, family=fam, date=date, tag=tag, scenarios=list(scen), version=VERSION,
               manifest_sha256=h, sigma=sigma, coordinated={})
    if "independent" in arm["modes"]:
        t1 = time.time()
        runs, fr = FO.chain_feeder(net0, d, "independent", forecast=_provider(arm, key, net0, rd, sigma), **kw)
        out["independent"] = rec(net0, runs, fr, time.time() - t1)
    for s in scen if "coordinated" in arm["modes"] else ():
        n2 = nets[s]
        lim = FO.shared_limits(n2.cfg)
        if arm["id"] == "L8":                            # exactness shortcut (objective study): identical to R2
            r2f = _unit_file("R2", fam, date)
            if r2f.exists():
                r2 = json.loads(r2f.read_text(encoding="utf-8"))["coordinated"].get(s)
                if r2 and r2["relaxed"] == 0 and r2["warm_relaxed"] == 0:
                    out["coordinated"][s] = dict(r2, identical_by_construction="no relaxed re-plan in R2 (l1)")
                    continue
        t1 = time.time()
        runs, fr = FO.chain_feeder(n2, d, "coordinated", lim, forecast=_provider(arm, key, n2, rd, sigma), **kw)
        out["coordinated"][s] = rec(n2, runs, fr, time.time() - t1)
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, default=_np), encoding="utf-8")
    return f.name


def run():
    man, _ = manifest()
    us = units(man)
    order = {a["id"]: i for i, a in enumerate(man["arms"])}
    todo = [u for u in us if not _unit_file(*u[:3]).exists() or
            json.loads(_unit_file(*u[:3]).read_text(encoding="utf-8")).get("version") != VERSION]
    todo.sort(key=lambda u: (order[u[0]] if u[0] != "L8" else 99, -len(u[4])))
    log(f"{len(us)} units, {len(todo)} to run")
    with mp.get_context("fork").Pool(2) as pool:
        for k, name in enumerate(pool.imap_unordered(run_unit, todo), 1):
            log(f"{k}/{len(todo)} {name}")


# ============================================================================================ summary
def _band_stats(vals):
    v = np.asarray(vals, float)
    if not len(v):
        return dict(n_zone_days=0)
    return dict(n_zone_days=int(len(v)), mean_kh=float(v.mean()), p95_kh=float(np.quantile(v, 0.95)),
                max_kh=float(v.max()), zero_share_pct=float(100 * (v <= 1e-9).mean()))


def _evaluate(cfg, recs):
    tids = [t.id for t in cfg.transformers]
    X = {t: np.array([r[t]["net"] for r in recs]) for t in tids}
    e = FX.evaluate(cfg, X, recs)
    zones = [v for r in recs for t in tids for v in r[t].get("zone_band_kh", [])]
    e["ac_band"] = _band_stats(zones)
    e["ac_band_peak_k"] = float(max((r[t].get("zone_peak_k", 0.0) for r in recs for t in tids), default=0.0))
    e["ac_band_limit_breaches"] = int(sum(r[t].get("zone_peak_k", 0.0) > 1.0 + 1e-6 for r in recs for t in tids))
    return e, zones


def summarise():
    man, h = manifest()
    us = units(man)
    data = {}
    for arm_id, fam, date, tag, scen in us:
        f = _unit_file(arm_id, fam, date)
        if not f.exists():
            raise RuntimeError(f"missing unit {f.name}")
        r = json.loads(f.read_text(encoding="utf-8"))
        for s in scen:
            for mode in ("independent", "coordinated"):
                blk = r.get(mode) if mode == "independent" else r["coordinated"].get(s)
                if blk:
                    data.setdefault((s, mode, arm_id), {})[date] = dict(tag=tag, **blk)
    OUT.mkdir(parents=True, exist_ok=True)
    summary = dict(label=man["label"], manifest_sha256=h, git_commit=_git(), version=VERSION, scenarios={})
    for s in man["scenarios"]:
        cfg = F.FeederConfig.load(s)
        tids = [t.id for t in cfg.transformers]
        fam = next(k for k, v in man["days"].items() if k != "rule" and s in v["scenarios"])
        spec = man["days"][fam]
        res = dict(name=s, description=cfg.description, periods={})
        for period in ("stress", "ordinary", "all"):
            dates = ([*spec["stress"]] if period == "stress" else [*spec["ordinary"]] if period == "ordinary"
                     else [*spec["stress"], *spec["ordinary"]])
            per, zones = {}, {}
            refs = {d: json.loads((FC.CACHE / f"{fam}_{d}.json").read_text(encoding="utf-8")) for d in dates}
            for name, get in (("unmanaged", lambda r: r["strategies"]["baseline"]),
                              ("static_guarded", lambda r: r["strategies"]["static_guarded"]),
                              ("R0_stage4b_persistence|independent", lambda r: r["strategies"]["independent"]),
                              ("R0_stage4b_persistence|coordinated", lambda r: r["coordinated"][s]["tx"])):
                per[name], _ = _evaluate(cfg, [get(refs[d]) for d in dates])
            for m4c in ("regression", "feeder_aware", "regression_no_ac"):        # Stage 4C historical (pre-as-of)
                fs = [ROOT / "results" / "forecast4c_cache" / f"ops_{m4c}_{fam}_{d}.json" for d in dates]
                if all(x.exists() for x in fs):
                    rr = [json.loads(x.read_text(encoding="utf-8")) for x in fs]
                    if all(s in x["coordinated"] for x in rr):
                        per[f"stage4c_{m4c}_historical|independent"], _ = _evaluate(cfg, [x["independent"]["tx"] for x in rr])
                        per[f"stage4c_{m4c}_historical|coordinated"], _ = _evaluate(cfg, [x["coordinated"][s]["tx"] for x in rr])
            for (ss, mode, arm_id), byd in data.items():
                if ss != s or not all(d in byd for d in dates):
                    continue
                blks = [byd[d] for d in dates]
                e, z = _evaluate(cfg, [b["tx"] for b in blks])
                xl = {}
                for b in blks:
                    for lg in b.get("exec_log") or []:
                        for k, v in lg.items():
                            xl[k] = xl.get(k, 0) + v
                e["exec_guard"] = xl
                e["planner_guard"] = dict(service_min_planned=float(sum(b["service_min_planned"] for b in blks)),
                                          network_forced_service=float(sum(b["network_forced_service"] for b in blks)))
                st = {}
                for b in blks:
                    for k, v in b["statuses"].items():
                        st[k] = st.get(k, 0) + v
                e["solver"] = dict(statuses=st, relaxed_replans=int(sum(b["relaxed"] for b in blks)),
                                   solve_s_day_mean=float(np.mean([b["solve_s"] for b in blks])),
                                   wall_s_day_mean=float(np.mean([b["wall_s"] for b in blks])),
                                   max_solve_s_per_replan=float(max(b["max_solve_s"] for b in blks)),
                                   identical_by_construction_days=int(sum(bool(b.get("identical_by_construction")) for b in blks)))
                per[f"{arm_id}|{mode}"] = e
                zones[f"{arm_id}|{mode}"] = (z, [b["tx"] for b in blks])
            # comparisons vs R1 (same mode): network deltas, per-day sign counts, band rule, stress transfer
            comp = {}
            for k, e in per.items():
                if "|" not in k or k.startswith(("R1|", "R0", "stage4c", "unmanaged", "static")):
                    continue
                arm_id, mode = k.split("|")
                r1 = per.get(f"R1|{mode}")
                if not r1:
                    continue
                c = dict(d_exceedance_kwh=e["total_exceedance_kwh"] - r1["total_exceedance_kwh"],
                         d_hours_above=e["total_hours_above"] - r1["total_hours_above"],
                         d_worst_pct=e["max_violation_pct_of_limit"] - r1["max_violation_pct_of_limit"],
                         d_cost_rs_day=e["cost_rs_day"] - r1["cost_rs_day"],
                         d_ev_short_kwh=e["ev_short_kwh"] - r1["ev_short_kwh"],
                         transfer=FX._transfer(r1, e))
                if f"R1|{mode}" in zones and k in zones:
                    z1, rec1 = zones[f"R1|{mode}"]
                    za, reca = zones[k]
                    m1 = float(np.mean(z1)) if z1 else 0.0
                    ma = float(np.mean(za)) if za else 0.0
                    zero = [b for a, b in zip(z1, za) if a <= 1e-9] if len(z1) == len(za) else []
                    c["band_rule"] = dict(r1_mean_kh=m1, arm_mean_kh=ma, ratio=(ma / m1) if m1 > 1e-9 else None,
                                          pass_plus10pct=bool(ma <= 1.10 * m1 + 1e-9) if m1 > 1e-9 else None,
                                          zero_baseline_zone_days=len(zero),
                                          zero_baseline_arm_mean_kh=float(np.mean(zero)) if zero else 0.0)
                    days_better = days_worse = 0
                    for ra, rb in zip(rec1, reca):
                        e1, e2 = FX.evaluate(cfg, {t: np.array([ra[t]["net"]]) for t in tids}, [ra]), \
                            FX.evaluate(cfg, {t: np.array([rb[t]["net"]]) for t in tids}, [rb])
                        dd = e2["total_exceedance_kwh"] - e1["total_exceedance_kwh"]
                        days_better += dd < -1e-6
                        days_worse += dd > 1e-6
                    c["days_better_worse_equal"] = [days_better, days_worse, len(rec1) - days_better - days_worse]
                comp[k] = c
            for arm_id in {k.split("|")[0] for k in per if "|" in k}:
                a, b = per.get(f"{arm_id}|independent"), per.get(f"{arm_id}|coordinated")
                if a and b:
                    comp[f"{arm_id}|coordinated_minus_independent"] = dict(
                        d_exceedance_kwh=b["total_exceedance_kwh"] - a["total_exceedance_kwh"],
                        d_worst_pct=b["max_violation_pct_of_limit"] - a["max_violation_pct_of_limit"],
                        transfer=FX._transfer(a, b))
            res["periods"][period] = dict(days=dates, results=per, comparisons=comp)
        (OUT / f"{s}.json").write_text(json.dumps(res, indent=1, default=_np), encoding="utf-8")
        summary["scenarios"][s] = {k: dict(exceedance_kwh=v["total_exceedance_kwh"], hours=v["total_hours_above"],
                                           worst_pct=v["max_violation_pct_of_limit"], worst=v["worst_constraint"],
                                           ev_ready_pct=v["ev_readiness_pct"], ev_short_kwh=v["ev_short_kwh"],
                                           band_mean_kh=v["ac_band"].get("mean_kh"), band_p95_kh=v["ac_band"].get("p95_kh"),
                                           band_max_kh=v["ac_band"].get("max_kh"), cost=v["cost_rs_day"])
                                   for k, v in res["periods"]["stress"]["results"].items()}
        log(f"summarised {s}")
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=_np), encoding="utf-8")


if __name__ == "__main__":
    {"prepare": prepare, "run": run, "summarise": summarise}[sys.argv[1]]()
