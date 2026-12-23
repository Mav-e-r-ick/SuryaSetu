"""
Stage 4B: five strategies on identical feeder inputs, at transformer, branch and feeder level.

    python tools/feeder_compare.py run         # resumable; caches each (load family, date) in results/feeder_opt_cache/
    python tools/feeder_compare.py summarise   # writes results/feeder_opt/<scenario>.json and summary.json

Strategies (identical network, households, EV, PV and enrolment within a scenario):
  baseline        unmanaged
  tariff_diverse  tariff-only with diverse timers (Stage 2)
  static_guarded  guarded static rules (Stage 2)
  independent     the existing SuryaSetu optimiser on each transformer separately (run_prototype.chain)
  coordinated     one feeder-wide LP (suryasetu.feeder_opt) with the head and configured branch limits

Days: per load family, the 6 days with the highest unmanaged feeder-head peak ("stress") and 4 fixed ordinary days.
A load family = scenarios with identical households, devices and enrolment (only configured limits differ); the
first four strategies are run once per family and date and shared, the coordinated optimiser runs per scenario.
Every limit is checked on REALISED loads (physics), not on optimiser output.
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

import run_prototype as P                                       # noqa: E402
from strategy_compare import ev_readiness                       # noqa: E402
from suryasetu import feeder as F                               # noqa: E402
from suryasetu import feeder_opt as FO                          # noqa: E402
from suryasetu import mv_design as M                            # noqa: E402
from suryasetu import realdt as R                               # noqa: E402
from suryasetu.config import DT_H                               # noqa: E402
from suryasetu.simulate import flatten                          # noqa: E402

CACHE = ROOT / "results" / "feeder_opt_cache"                    # git-ignored (derived from CEEW meters)
OUT = ROOT / "results" / "feeder_opt"
STRATS = ("baseline", "tariff_diverse", "static_guarded", "independent", "coordinated")
SHARED = STRATS[:4]
# scenario -> 4A configuration whose unmanaged year gives the same loads (for stress-day selection)
SCENARIOS = {
    "three_dt_reference": "three_dt_reference",
    "uc_heavy_light": "uc_heavy_light",
    "uc_head_constraint": "three_dt_reference",
    "s4b_head_tight": "three_dt_reference",
    "s4b_head_insufficient": "three_dt_reference",
    "s4b_local_binding": "uc_density_mix",
    "uc_density_mix": "uc_density_mix",
    "uc_ev_mix": "uc_ev_mix",
    "uc_pv_mix": "uc_pv_mix",
    "s4b_low_enrolment": "three_dt_reference",
    "s4b_branch_limit": "three_dt_reference",
}
ORDINARY = ("2020-02-15", "2020-05-15", "2020-08-15", "2020-11-15")
N_STRESS = 6
COORD_VERSION = 3          # 2: local nameplate breaches enter the minimum-violation pass (handbook Step 4B)
                           # 3: household service capped at the unconstrained level before network relief (handbook
                           #    Step 2: no better peak by leaving EVs short); oracle also foresees metered AC/pump and EVs
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


def family_key(cfg: F.FeederConfig):
    """Scenarios that differ only in configured limits share households, devices and enrolment."""
    d = cfg.to_dict()
    for k in ("name", "description"):
        d.pop(k)
    d["feeder"].pop("head_capacity_kva")
    for b in d["branches"]:
        b.pop("capacity_kva", None)
        b.pop("power_factor", None)
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:12]


def days_for(source):
    z = np.load(ROOT / "results" / "feeder_cache" / f"{source}.npz")
    dates, head = [str(x) for x in z["dates"]], z["head"]
    ok = np.arange(len(dates)) >= 12                      # persistence forecast + 4 warm-up days need 11 days before
    order = [i for i in np.argsort(-head.max(1), kind="stable") if ok[i]]
    stress = sorted(dates[i] for i in order[:N_STRESS])
    return [(d, "stress") for d in stress] + [(d, "ordinary") for d in ORDINARY if d not in stress]


def _sig(h, a):
    """Input signature: identical across strategies or the comparison is invalid."""
    ev = [round(d.params.get("need_kwh", 0.0), 9) for d in flatten(h) if d.kind == "ev"]
    m = hashlib.sha256()
    for arr in (a.base_kw, a.solar_kw, a.price, a.temp):
        m.update(np.ascontiguousarray(arr, dtype=np.float64).tobytes())
    m.update(json.dumps([len(flatten(h)), ev]).encode())
    return m.hexdigest()[:16]


def _tx_record(cfg_t, h, a, r, base_r, enrolled_mask):
    n, ready, short = ev_readiness(h, r)
    te = M.true_effect(base_r.net_kw, r.net_kw)
    flex = float(0.5 * np.abs(r.dev_kw - base_r.dev_kw).sum() * DT_H)
    return dict(net=np.round(r.net_kw, 4).tolist(), ev_n=int(n), ev_ready=int(ready), ev_short_kwh=float(short),
                unmet={k: float(v) for k, v in r.unmet.items()}, flex_kwh=flex,
                cost_rs=float((a.price * r.net_kw).sum() * DT_H), solve_s=float(r.solve_s),
                aligned={k: float(te[k]) for k in (*M.METRICS, "peak_demand_change_kw", "rebound_peak_kw")},
                enrolled_devices=int(enrolled_mask.sum()) if enrolled_mask is not None else len(flatten(h)),
                devices=len(flatten(h)), sig=_sig(h, a))


def run_unit(arg):
    fam, date, tag, scen_names = arg
    f = CACHE / f"{fam}_{date}.json"
    old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    if old is not None and old.get("coord_version") == COORD_VERSION:
        return f.name
    rd = R.load_real(verbose=False)
    nets = {s: F.Network(F.FeederConfig.load(s), rd) for s in scen_names}
    net = nets[scen_names[0]]
    tids = [t.id for t in net.cfg.transformers]
    d = pd.Timestamp(date)
    out = dict(family=fam, date=date, tag=tag, scenarios=list(scen_names), strategies={}, wall_s={},
               coord_version=COORD_VERSION)
    base = {}
    if old is not None:                                   # the four shared strategies do not depend on feeder_plan
        out["strategies"], out["wall_s"] = old["strategies"], old["wall_s"]
        out["shared_strategies_reused_from_cache"] = True
        for t in tids:
            _, _, base[t] = P.chain(d, "baseline", dtx=net.dt[t], cfg=net.txcfg[t])
    for m in (SHARED if old is None else ()):
        t1 = time.time()
        recs = {}
        for t in tids:
            dt, cfg, sc = net.dt[t], net.txcfg[t], net.scen[t]
            enrol = sc.enrol_fn(dt)
            if m == "independent":
                h, a, r = P.chain(d, "suryasetu", dtx=dt, cfg=cfg, enrol=enrol)
            else:
                h, a, r = P.chain(d, m, dtx=dt, cfg=cfg, enrol=None if m == "baseline" else enrol)
            if m == "baseline":
                base[t] = r
            mask = enrol(h) if enrol else None
            recs[t] = _tx_record(cfg, h, a, r, base[t], mask)
        out["strategies"][m] = recs
        out["wall_s"][m] = time.time() - t1
    out["coordinated"] = {}
    for s in scen_names:
        n2 = nets[s]
        lim = FO.shared_limits(n2.cfg)
        t1 = time.time()
        runs, fr = FO.chain_feeder(n2, d, "coordinated", lim)
        recs = {}
        for (h, a, r), t in zip(runs, tids):
            enrol = n2.scen[t].enrol_fn(n2.dt[t])
            recs[t] = _tx_record(n2.txcfg[t], h, a, r, base[t], enrol(h) if enrol else None)
        out["coordinated"][s] = dict(
            tx=recs, wall_s=time.time() - t1, solve_s=fr.solve_s,
            replans=len(fr.logs), relaxed=sum(l["status"] == "relaxed" for l in fr.logs),
            max_min_violation_kwh=max(l["min_violation_kwh"] for l in fr.logs),
            max_solve_s=max(l["solve_s"] for l in fr.logs), n_vars=fr.logs[-1]["n_vars"], n_rows=fr.logs[-1]["n_rows"],
            limits={L.name: dict(binding_replans=sum(l["limits"][L.name]["binding_blocks"] > 0 for l in fr.logs),
                                 relaxed_replans=sum(l["limits"][L.name]["planned_violation_blocks"] > 0 for l in fr.logs),
                                 planned_violation_kw_max=max(l["limits"][L.name]["planned_violation_kw_max"]
                                                              for l in fr.logs)) for L in lim},
            local_hardcap_planned_kw_max=[max(l["local_hardcap_planned_kw"][i] for l in fr.logs)
                                          for i in range(len(tids))],
            service_slack_excess_max=max(l.get("service_slack_plan", 0.0) - l.get("service_slack_ref", 0.0)
                                         for l in fr.logs),
            service_tol_max=max((l.get("service_tol") or 0.0) for l in fr.logs))
    sigs = {m: {t: out["strategies"][m][t]["sig"] for t in tids} for m in SHARED}
    sigs.update({f"coordinated:{s}": {t: out["coordinated"][s]["tx"][t]["sig"] for t in tids} for s in scen_names})
    if len({json.dumps(v, sort_keys=True) for v in sigs.values()}) != 1:
        raise RuntimeError(f"{fam} {date}: strategies saw different inputs {sigs}")
    out["inputs_identical"] = True
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, default=_np), encoding="utf-8")
    return f.name


def _np(o):
    """JSON fallback for numpy scalars and arrays."""
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o))


# ----------------------------------------------------------------- diagnostic: perfect-foresight forecast (NOT deployable)
ORACLE_SCEN = ("uc_head_constraint", "s4b_head_tight", "s4b_head_insufficient", "s4b_branch_limit",
               "s4b_low_enrolment", "s4b_local_binding")


def run_oracle_unit(arg):
    fam, date, tag, scen_names = arg
    f = CACHE / f"oracle_{fam}_{date}.json"
    if f.exists() and json.loads(f.read_text(encoding="utf-8")).get("coord_version") == COORD_VERSION:
        return f.name
    rd = R.load_real(verbose=False)
    base_rec = json.loads((CACHE / f"{fam}_{date}.json").read_text(encoding="utf-8"))
    nets = {s: F.Network(F.FeederConfig.load(s), rd) for s in scen_names}
    net = nets[scen_names[0]]
    tids = [t.id for t in net.cfg.transformers]
    d = pd.Timestamp(date)
    base = {}
    for t in tids:
        _, _, base[t] = P.chain(d, "baseline", dtx=net.dt[t], cfg=net.txcfg[t])

    def mask(n_, t, h):
        fn = n_.scen[t].enrol_fn(n_.dt[t])
        return fn(h) if fn else None

    out = dict(family=fam, date=date, tag=tag, scenarios=list(scen_names),
               coord_version=COORD_VERSION,
               label="DIAGNOSTIC: perfect-foresight forecast of uncontrolled load, PV, metered AC/pump use and EV "
                     "sessions; not deployable")
    t1 = time.time()
    runs, fr = FO.chain_feeder(net, d, "independent", forecast="oracle")
    out["independent_oracle"] = dict(tx={t: _tx_record(net.txcfg[t], h, a, r, base[t], mask(net, t, h))
                                         for (h, a, r), t in zip(runs, tids)}, wall_s=time.time() - t1)
    out["coordinated_oracle"] = {}
    for s in scen_names:
        n2 = nets[s]
        t1 = time.time()
        runs, fr = FO.chain_feeder(n2, d, "coordinated", FO.shared_limits(n2.cfg), forecast="oracle")
        out["coordinated_oracle"][s] = dict(
            tx={t: _tx_record(n2.txcfg[t], h, a, r, base[t], mask(n2, t, h)) for (h, a, r), t in zip(runs, tids)},
            wall_s=time.time() - t1, replans=len(fr.logs), relaxed=sum(l["status"] == "relaxed" for l in fr.logs),
            max_min_violation_kwh=max(l["min_violation_kwh"] for l in fr.logs),
            service_slack_excess_max=max(l.get("service_slack_plan", 0.0) - l.get("service_slack_ref", 0.0)
                                         for l in fr.logs),
            service_tol_max=max((l.get("service_tol") or 0.0) for l in fr.logs))
    for t in tids:                                      # same inputs as the deployable runs
        if out["independent_oracle"]["tx"][t]["sig"] != base_rec["strategies"]["baseline"][t]["sig"]:
            raise RuntimeError(f"oracle run inputs differ for {t} on {date}")
    f.write_text(json.dumps(out, default=_np), encoding="utf-8")
    return f.name


def oracle():
    fams, jobs = units()
    todo = []
    for fam, date, tag, scen in jobs:
        sel = tuple(s for s in scen if s in ORACLE_SCEN)
        if tag == "stress" and sel and _stale(CACHE / f"oracle_{fam}_{date}.json"):
            todo.append((fam, date, tag, sel))
    log(f"{len(todo)} oracle units to run")
    with mp.get_context("fork").Pool(2) as pool:
        for k, name in enumerate(pool.imap_unordered(run_oracle_unit, todo), 1):
            log(f"{k}/{len(todo)} {name}")


def units():
    fams = {}
    for s, src in SCENARIOS.items():
        cfg = F.FeederConfig.load(s)
        fams.setdefault(family_key(cfg), dict(source=src, scen=[]))["scen"].append(s)
    jobs = []
    for fam, v in fams.items():
        for date, tag in days_for(v["source"]):
            jobs.append((fam, date, tag, tuple(v["scen"])))
    return fams, jobs


def _stale(f):
    """A cached unit must be (re)computed if missing or produced by another coordination version."""
    return not f.exists() or json.loads(f.read_text(encoding="utf-8")).get("coord_version") != COORD_VERSION


def run():
    fams, jobs = units()
    todo = [j for j in jobs if _stale(CACHE / f"{j[0]}_{j[1]}.json")]
    log(f"{len(fams)} load families, {len(jobs)} units, {len(todo)} to run")
    todo.sort(key=lambda j: -len(j[3]))                  # biggest units first
    with mp.get_context("fork").Pool(2) as pool:
        for k, name in enumerate(pool.imap_unordered(run_unit, todo), 1):
            log(f"{k}/{len(todo)} {name}")


# ============================================================================================ summary
def _hours(x):
    return float(np.asarray(x).sum() * DT_H)


def summarise_scenario(s, rows):
    cfg = F.FeederConfig.load(s)
    tids = [t.id for t in cfg.transformers]
    lims = FO.shared_limits(cfg)
    head_L = cfg.head_limit_kw()
    res = dict(name=s, description=cfg.description, label="SYNTHETIC / SIMULATED (handbook labels): synthetic feeder; household "
               "loads REAL - HISTORICAL (84 CEEW 2020 meters, repeated); EV, PV, devices, enrolment SIMULATED; costs "
               "MODELLED / ESTIMATED. Active-power accounting only (no voltage, current, losses, reactive power, "
               "unbalance or thermal state). Limits in kW = configured kVA x power factor (ASSUMPTION A18/A20). "
               "80/90/100 % thresholds are project screening indicators, not statutory limits (A21)",
               limits={L.name: dict(limit_kw=L.limit_kw, limit_kva=L.limit_kva, power_factor=L.power_factor,
                                    transformers=[tids[i] for i in L.tx]) for L in lims},
               transformer_limits={t.id: dict(rating_kva=t.rating_kva, power_factor=t.power_factor,
                                              limit_kw=t.rating_kva * t.power_factor * t.capacity_limit_pu)
                                   for t in cfg.transformers},
               days={tag: [r["date"] for r in rows if r["tag"] == tag] for tag in ("stress", "ordinary")},
               strategies={})

    def get(r, m):
        if m == "coordinated":
            return r["coordinated"][s]["tx"]
        if m == "coordinated_oracle":
            return r["coordinated_oracle"][s]["tx"]
        return r["strategies"][m]

    has_or = [r for r in rows if s in r.get("coordinated_oracle", {})]
    strat_list = STRATS + (("independent_oracle", "coordinated_oracle") if has_or else ())
    for m in strat_list:
        res["strategies"][m] = {}
        for tag in ("stress", "ordinary", "all"):
            rr = [r for r in rows if tag == "all" or r["tag"] == tag]
            if m.endswith("_oracle"):
                rr = [r for r in rr if s in r.get("coordinated_oracle", {})]
            if not rr:
                continue
            X = {t: np.array([get(r, m)[t]["net"] for r in rr]) for t in tids}
            B = {t: np.array([get(r, "baseline")[t]["net"] for r in rr]) for t in tids}
            head = sum(X.values())
            bhead = sum(B.values())
            txo = {}
            for tdef in cfg.transformers:
                t = tdef.id
                L = F.transformer_loading(X[t], tdef)
                evening = slice(M.W_START, M.W_END)
                outside = ~M.window_mask()
                newp = X[t][:, outside].max(1) > B[t][:, evening].max(1) + 0.5
                over_kva = np.clip(np.abs(X[t]) / tdef.power_factor - tdef.rating_kva * tdef.capacity_limit_pu, 0, None)
                recs = [get(r, m)[t] for r in rr]
                txo[t] = dict(
                    peak_kw=float(X[t].max()), peak_loading_pct=float(L.max() * 100),
                    hours_above_80=_hours(L > 0.8), hours_above_90=_hours(L > 0.9), hours_above_100=_hours(L > 1.0),
                    peak_reduction_kw_mean=float((B[t].max(1) - X[t].max(1)).mean()),
                    new_peak_days=int(newp.sum()),
                    new_peak_kw_mean=float((X[t][:, outside].max(1) - B[t][:, evening].max(1))[newp].mean()) if newp.any() else 0.0,
                    new_peak_hour_median=float(np.median([np.where(outside)[0][x[outside].argmax()] / 4 for x in X[t][newp]])) if newp.any() else None,
                    flex_kwh_day=float(np.mean([x["flex_kwh"] for x in recs])),
                    ev_n=int(sum(x["ev_n"] for x in recs)), ev_ready=int(sum(x["ev_ready"] for x in recs)),
                    ev_short_kwh=float(sum(x["ev_short_kwh"] for x in recs)),
                    remaining_overload_kva_max=float(over_kva.max()), remaining_overload_hours=_hours(over_kva > 1e-6),
                    rebound_kwh_day=float(np.mean([x["aligned"]["rebound_kwh"] for x in recs])),
                    window_avg_cut_kw=float(np.mean([x["aligned"]["window_avg_kw"] for x in recs])),
                    solar_added_kwh_day=float(np.mean([x["aligned"]["solar_added_kwh"] for x in recs])),
                    cost_rs_day=float(np.mean([x["cost_rs"] for x in recs])),
                    enrolled_devices=recs[0]["enrolled_devices"], devices=recs[0]["devices"])
            br = {}
            for b in cfg.branches:
                flow = sum(X[t] for t in cfg.transformers_under(b.id))
                e = dict(transformers=cfg.transformers_under(b.id), peak_import_kw=float(flow.max()),
                         peak_export_kw=float(max(0.0, -flow.min())), reverse_flow_hours=_hours(flow < 0),
                         direction="import" if flow.min() >= 0 else "import and export (reverse flow)")
                if b.limit_kw() is not None:
                    Lb = b.limit_kw()
                    e.update(capacity_kva=b.capacity_kva, power_factor=b.power_factor, limit_kw=Lb,
                             utilisation_max_pct=float((np.abs(flow) / b.power_factor / b.capacity_kva).max() * 100),
                             violation_hours=_hours(np.abs(flow) > Lb + 1e-6),
                             violation_kw_max=float(max(0.0, (np.abs(flow) - Lb).max())))
                br[b.id] = e
            exceed = np.clip(np.abs(head) - head_L, 0, None)
            hd = dict(
                import_kwh_day=float(np.clip(head, 0, None).sum(1).mean() * DT_H),
                export_kwh_day=float(-np.clip(head, None, 0).sum(1).mean() * DT_H),
                peak_kw=float(head.max()), peak_kva=float(np.abs(head).max() / cfg.feeder.head_power_factor),
                limit_kw=head_L, limit_kva=cfg.feeder.head_capacity_kva,
                hours_above_limit=_hours(exceed > 1e-6), exceedance_kw_max=float(exceed.max()),
                exceedance_kva_max=float(exceed.max() / cfg.feeder.head_power_factor),
                peak_reduction_kw_mean=float((bhead.max(1) - head.max(1)).mean()),
                flex_kwh_day=float(sum(v["flex_kwh_day"] for v in txo.values())),
                ev_readiness_pct=float(100 * sum(v["ev_ready"] for v in txo.values()) / max(1, sum(v["ev_n"] for v in txo.values()))),
                ev_short_kwh=float(sum(v["ev_short_kwh"] for v in txo.values())),
                cost_rs_day=float(sum(v["cost_rs_day"] for v in txo.values())),
                enrolled_devices=int(sum(v["enrolled_devices"] for v in txo.values())),
                devices=int(sum(v["devices"] for v in txo.values())))
            violations = []
            if hd["hours_above_limit"] > 0:
                violations.append(dict(constraint=f"head:{cfg.feeder.id}", hours=hd["hours_above_limit"],
                                       max_kw=hd["exceedance_kw_max"], max_kva=hd["exceedance_kva_max"]))
            for b, e in br.items():
                if e.get("violation_hours", 0) > 0:
                    violations.append(dict(constraint=f"branch:{b}", hours=e["violation_hours"],
                                           max_kw=e["violation_kw_max"], max_kva=e["violation_kw_max"] / e["power_factor"]))
            for t, v in txo.items():
                if v["remaining_overload_hours"] > 0:
                    violations.append(dict(constraint=f"transformer:{t}", hours=v["remaining_overload_hours"],
                                           max_kva=v["remaining_overload_kva_max"],
                                           max_kw=v["remaining_overload_kva_max"] * cfg.tx(t).power_factor))
            entry = dict(transformers=txo, branches=br, feeder=hd, realised_violations=violations,
                         all_limits_met=not violations)
            if m == "coordinated_oracle":
                cc = [r["coordinated_oracle"][s] for r in rr]
                entry["solver"] = dict(replans=int(sum(c["replans"] for c in cc)),
                                       relaxed_replans=int(sum(c["relaxed"] for c in cc)),
                                       max_min_violation_kwh=float(max(c["max_min_violation_kwh"] for c in cc)),
                                       service_slack_excess_max=float(max(c.get("service_slack_excess_max", 0.0) for c in cc)),
                                       service_tol_max=float(max(c.get("service_tol_max", 0.0) for c in cc)))
                entry["label"] = "DIAGNOSTIC: perfect-foresight forecast; not deployable"
            elif m == "independent_oracle":
                entry["label"] = "DIAGNOSTIC: perfect-foresight forecast; not deployable"
            if m == "coordinated":
                cc = [r["coordinated"][s] for r in rr]
                entry["solver"] = dict(replans=int(sum(c["replans"] for c in cc)),
                                       relaxed_replans=int(sum(c["relaxed"] for c in cc)),
                                       days_with_relaxed_plans=int(sum(c["relaxed"] > 0 for c in cc)),
                                       max_min_violation_kwh=float(max(c["max_min_violation_kwh"] for c in cc)),
                                       solve_s_day_mean=float(np.mean([c["solve_s"] for c in cc])),
                                       max_solve_s_per_replan=float(max(c["max_solve_s"] for c in cc)),
                                       wall_s_day_mean=float(np.mean([c["wall_s"] for c in cc])),
                                       lp_size=dict(n_vars=cc[0]["n_vars"], n_rows=cc[0]["n_rows"]),
                                       service_slack_excess_max=float(max(c.get("service_slack_excess_max", 0.0) for c in cc)),
                                       service_tol_max=float(max(c.get("service_tol_max", 0.0) for c in cc)),
                                       limits={k: dict(binding_replans=int(sum(c["limits"][k]["binding_replans"] for c in cc)),
                                                       relaxed_replans=int(sum(c["limits"][k]["relaxed_replans"] for c in cc)),
                                                       planned_violation_kw_max=float(max(c["limits"][k]["planned_violation_kw_max"] for c in cc)))
                                               for k in cc[0]["limits"]})
            elif m == "independent":
                entry["solver"] = dict(solve_s_day_mean=float(np.mean([sum(get(r, m)[t]["solve_s"] for t in tids) for r in rr])),
                                       status="optimal (each transformer LP)")
            if violations:
                worst = max(violations, key=lambda v: v["max_kva"])
                what = (f"{worst['constraint']} exceeded for {worst['hours']:.2f} h, up to {worst['max_kw']:.1f} kW "
                        f"({worst['max_kva']:.1f} kVA) above its limit on these days")
                if m == "baseline":
                    cause = "Unmanaged load exceeds a configured limit"
                elif m in ("tariff_diverse", "static_guarded"):
                    cause = "Limit violated under this strategy (it has no transformer or feeder information)"
                elif m in ("independent", "independent_oracle"):
                    cause = "Limit violated under independent optimisation (it does not see shared limits)" \
                        if not worst["constraint"].startswith("transformer") else \
                        "Transformer limit still violated after its local flexibility"
                else:
                    sol = entry.get("solver", {})
                    if sol.get("relaxed_replans", 0) > 0:
                        cause = ("Coordinated optimiser could not meet the shared limits even on its forecast "
                                 f"({sol['relaxed_replans']} of {sol['replans']} plans relaxed): available flexibility "
                                 "is insufficient")
                    else:
                        cause = ("Coordinated plans met every shared limit on the forecast, but the realised load "
                                 "exceeded it: the forecast under-predicted these days")
                    if worst["constraint"].startswith("transformer"):
                        cause += "; a transformer limit remains violated after its local flexibility"
                entry["warning"] = (f"{cause}. {what}. Not a successful reliability intervention for this constraint. "
                                    "Reinforcement, a better forecast or another engineering intervention may be needed. "
                                    f"Model estimate of additional capacity (these days only): {worst['max_kva']:.1f} kVA "
                                    f"at {worst['constraint']}.")
            res["strategies"][m][tag] = entry
    # independent vs coordinated, paired by day
    pair = {}
    for tag in ("stress", "ordinary"):
        rr = [r for r in rows if r["tag"] == tag]
        if not rr:
            continue
        hi = np.array([sum(np.array(r["strategies"]["independent"][t]["net"]) for t in tids) for r in rr])
        hc = np.array([sum(np.array(r["coordinated"][s]["tx"][t]["net"]) for t in tids) for r in rr])
        d = dict(head_peak_kw_indep_minus_coord=float((hi.max(1) - hc.max(1)).mean()),
                 head_hours_above_limit_indep=_hours(np.abs(hi) > head_L + 1e-6),
                 head_hours_above_limit_coord=_hours(np.abs(hc) > head_L + 1e-6),
                 head_exceedance_kwh_indep=float(np.clip(np.abs(hi) - head_L, 0, None).sum() * DT_H),
                 head_exceedance_kwh_coord=float(np.clip(np.abs(hc) - head_L, 0, None).sum() * DT_H),
                 stress_transfer={})
        for tdef in cfg.transformers:
            t = tdef.id
            xi = np.array([r["strategies"]["independent"][t]["net"] for r in rr])
            xc = np.array([r["coordinated"][s]["tx"][t]["net"] for r in rr])
            Li, Lc = F.transformer_loading(xi, tdef), F.transformer_loading(xc, tdef)
            d["stress_transfer"][t] = dict(peak_kw_change=float(xc.max() - xi.max()),
                                           daily_peak_kw_change_mean=float((xc.max(1) - xi.max(1)).mean()),
                                           hours_above_80_change=_hours(Lc > 0.8) - _hours(Li > 0.8),
                                           hours_above_100_change=_hours(Lc > 1.0) - _hours(Li > 1.0))
        for b in cfg.branches:
            if b.limit_kw() is not None:
                fi = sum(np.array([r["strategies"]["independent"][t]["net"] for r in rr]) for t in cfg.transformers_under(b.id))
                fc_ = sum(np.array([r["coordinated"][s]["tx"][t]["net"] for r in rr]) for t in cfg.transformers_under(b.id))
                d[f"branch_{b.id}_hours_above_limit_indep"] = _hours(np.abs(fi) > b.limit_kw() + 1e-6)
                d[f"branch_{b.id}_hours_above_limit_coord"] = _hours(np.abs(fc_) > b.limit_kw() + 1e-6)
        ci = [sum(r["strategies"]["independent"][t]["cost_rs"] for t in tids) for r in rr]
        cc = [sum(r["coordinated"][s]["tx"][t]["cost_rs"] for t in tids) for r in rr]
        d["cost_rs_day_coord_minus_indep"] = float(np.mean(np.array(cc) - np.array(ci)))
        d["flex_kwh_day_coord_minus_indep"] = float(np.mean([sum(r["coordinated"][s]["tx"][t]["flex_kwh"] - r["strategies"]["independent"][t]["flex_kwh"] for t in tids) for r in rr]))
        pair[tag] = d
    res["independent_vs_coordinated"] = pair
    # Recommendation (handbook rules 11-12, Scenario 4): the simplest strategy that meets every configured limit on
    # the stress days, with all EVs ready; otherwise state that flexibility is insufficient.
    order = [("baseline", "no event needed"), ("tariff_diverse", "tariff-only timing is sufficient"),
             ("static_guarded", "simple guarded rules are sufficient"),
             ("independent", "independent transformer optimisation is sufficient; feeder coordination not needed"),
             ("coordinated", "feeder-wide coordination is required")]
    rec = None
    for m, text in order:
        e = res["strategies"][m].get("stress")
        if e and e["all_limits_met"] and e["feeder"]["ev_readiness_pct"] >= 99.99:
            rec = dict(strategy=m, text=text)
            break
    if rec is None:
        e = res["strategies"]["coordinated"]["stress"]
        rec = dict(strategy=None, text="no strategy meets every configured limit on the stress days: flexibility is "
                   "insufficient; reinforcement, load transfer through an authorised switching plan, a better forecast "
                   "or another engineering intervention may be needed", residual=e["realised_violations"])
    res["recommendation_stress_days"] = rec
    if has_or:
        rr = has_or
        hi = np.array([sum(np.array(r["strategies"]["independent_oracle"][t]["net"]) for t in tids) for r in rr])
        hc = np.array([sum(np.array(r["coordinated_oracle"][s]["tx"][t]["net"]) for t in tids) for r in rr])
        d = dict(days=len(rr), head_peak_kw_indep_minus_coord=float((hi.max(1) - hc.max(1)).mean()),
                 head_hours_above_limit_indep=_hours(np.abs(hi) > head_L + 1e-6),
                 head_hours_above_limit_coord=_hours(np.abs(hc) > head_L + 1e-6),
                 head_exceedance_kwh_indep=float(np.clip(np.abs(hi) - head_L, 0, None).sum() * DT_H),
                 head_exceedance_kwh_coord=float(np.clip(np.abs(hc) - head_L, 0, None).sum() * DT_H), stress_transfer={})
        for tdef in cfg.transformers:
            t = tdef.id
            xi = np.array([r["strategies"]["independent_oracle"][t]["net"] for r in rr])
            xc = np.array([r["coordinated_oracle"][s]["tx"][t]["net"] for r in rr])
            Li, Lc = F.transformer_loading(xi, tdef), F.transformer_loading(xc, tdef)
            d["stress_transfer"][t] = dict(peak_kw_change=float(xc.max() - xi.max()),
                                           hours_above_80_change=_hours(Lc > 0.8) - _hours(Li > 0.8),
                                           hours_above_100_change=_hours(Lc > 1.0) - _hours(Li > 1.0))
        for b in cfg.branches:
            if b.limit_kw() is not None:
                fi = sum(np.array([r["strategies"]["independent_oracle"][t]["net"] for r in rr]) for t in cfg.transformers_under(b.id))
                fc_ = sum(np.array([r["coordinated_oracle"][s]["tx"][t]["net"] for r in rr]) for t in cfg.transformers_under(b.id))
                d[f"branch_{b.id}_hours_above_limit_indep"] = _hours(np.abs(fi) > b.limit_kw() + 1e-6)
                d[f"branch_{b.id}_hours_above_limit_coord"] = _hours(np.abs(fc_) > b.limit_kw() + 1e-6)
        res["independent_vs_coordinated_oracle_DIAGNOSTIC"] = d
    return res


def summarise():
    fams, jobs = units()
    OUT.mkdir(parents=True, exist_ok=True)
    allrows = {}
    for fam, date, tag, scen in jobs:
        r = json.loads((CACHE / f"{fam}_{date}.json").read_text(encoding="utf-8"))
        if r.get("coord_version") != COORD_VERSION:
            raise RuntimeError(f"{fam} {date}: cached unit is coord_version {r.get('coord_version')}, "
                               f"expected {COORD_VERSION}; run `feeder_compare.py run` first")
        fo = CACHE / f"oracle_{fam}_{date}.json"
        if fo.exists() and json.loads(fo.read_text(encoding="utf-8")).get("coord_version") == COORD_VERSION:
            o = json.loads(fo.read_text(encoding="utf-8"))
            r["strategies"]["independent_oracle"] = o["independent_oracle"]["tx"]
            r["coordinated_oracle"] = o["coordinated_oracle"]
        for s in scen:
            allrows.setdefault(s, []).append(r)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                                capture_output=True, text=True).stdout.strip())
    summ = {}
    for s in SCENARIOS:
        res = summarise_scenario(s, allrows[s])
        res.update(git_commit=commit, working_tree_dirty=dirty, coord_version=COORD_VERSION, config=F.FeederConfig.load(s).to_dict())
        (OUT / f"{s}.json").write_text(json.dumps(res, indent=1, default=_np), encoding="utf-8")
        summ[s] = {m: {tag: dict(head_peak_kw=v["feeder"]["peak_kw"], head_hours_above_limit=v["feeder"]["hours_above_limit"],
                                 all_limits_met=v["all_limits_met"], ev_readiness_pct=v["feeder"]["ev_readiness_pct"])
                       for tag, v in res["strategies"][m].items()} for m in STRATS}
        log(f"summarised {s}")
    (OUT / "summary.json").write_text(json.dumps(dict(git_commit=commit, working_tree_dirty=dirty, coord_version=COORD_VERSION, scenarios=summ,
                                                      families={k: v["scen"] for k, v in fams.items()}), indent=1), encoding="utf-8")


if __name__ == "__main__":
    {"run": run, "oracle": oracle, "summarise": summarise}[sys.argv[1]]()
