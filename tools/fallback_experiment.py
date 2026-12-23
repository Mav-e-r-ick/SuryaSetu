"""
EXPERIMENTAL objective study (after the Stage 4B review). NOT production.

Compares three infeasibility fallbacks of the coordinated feeder optimiser on identical inputs:
  l1       PRODUCTION: minimise total violation energy (kWh), then the original objective
           (results reused from the accepted Stage 4B run, results/feeder_opt_cache/, COORD_VERSION 3)
  minimax  minimise the maximum violation normalised by each constraint's own configured limit, then the original objective
  lex      minimax first; among plans within a tiny tolerance of it, minimise total violation energy; then the original objective
All three hold household service first (level 0) and leave the optimiser objective terms untouched.

    python tools/fallback_experiment.py run        # all 11 Stage 4B scenarios, all 10 days (resumable)
    python tools/fallback_experiment.py oracle     # DIAGNOSTIC: perfect foresight, stress days, scenarios that relax
    python tools/fallback_experiment.py summarise  # -> results/fallback_experiment/<scenario>.json, summary.json

Every limit is evaluated on REALISED loads (physics), independently of the optimiser.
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
from suryasetu import realdt as R                               # noqa: E402
from suryasetu.config import DT_H                               # noqa: E402

CACHE = ROOT / "results" / "fallback_exp_cache"                  # git-ignored (derived from CEEW meters)
OUT = ROOT / "results" / "fallback_experiment"
VARIANTS = ("minimax", "lex")                                    # "l1" is reused from the accepted Stage 4B run
ALL = ("l1",) + VARIANTS
ORACLE_SCEN = ("s4b_head_insufficient", "s4b_low_enrolment", "s4b_local_binding")
EXP_VERSION = 2
LABEL = ("EXPERIMENTAL objective comparison; SYNTHETIC / SIMULATED. Production objective unchanged (l1). Active-power "
         "accounting only; kVA = kW / pf (A18). Percentages are of each constraint's own configured limit.")
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


def _coord_record(n2, runs, fr, base, tids, lim):
    recs = {}
    for (h, a, r), t in zip(runs, tids):
        enrol = n2.scen[t].enrol_fn(n2.dt[t])
        recs[t] = FC._tx_record(n2.txcfg[t], h, a, r, base[t], enrol(h) if enrol else None)
    statuses = {}
    for l in fr.logs:
        statuses[l["status"]] = statuses.get(l["status"], 0) + 1
    return dict(tx=recs, solve_s=fr.solve_s, wall_s=fr.wall_s, replans=len(fr.logs), statuses=statuses,
                relaxed=sum(l["status"] == "relaxed" for l in fr.logs),
                max_solve_s=max(l["solve_s"] for l in fr.logs),
                planned_max_norm_violation=max((l.get("max_normalised_violation_planned") or 0.0) for l in fr.logs),
                service_slack_excess_max=max(l.get("service_slack_plan", 0.0) - l.get("service_slack_ref", 0.0)
                                             for l in fr.logs),
                service_tol_max=max((l.get("service_tol") or 0.0) for l in fr.logs))


def _unit(fam, date, tag, scen_names, forecast):
    pre = "oracle_" if forecast == "oracle" else ""
    f = CACHE / f"{pre}{fam}_{date}.json"
    if f.exists() and json.loads(f.read_text(encoding="utf-8")).get("exp_version") == EXP_VERSION:
        return f.name
    rd = R.load_real(verbose=False)
    nets = {s: F.Network(F.FeederConfig.load(s), rd) for s in scen_names}
    net = nets[scen_names[0]]
    tids = [t.id for t in net.cfg.transformers]
    d = pd.Timestamp(date)
    base = {t: P.chain(d, "baseline", dtx=net.dt[t], cfg=net.txcfg[t])[2] for t in tids}
    ref = json.loads((FC.CACHE / f"{pre}{fam}_{date}.json").read_text(encoding="utf-8"))
    if ref.get("coord_version") != FC.COORD_VERSION:
        raise RuntimeError(f"{f.name}: Stage 4B reference is not COORD_VERSION {FC.COORD_VERSION}")
    out = dict(family=fam, date=date, tag=tag, forecast=forecast, scenarios=list(scen_names),
               exp_version=EXP_VERSION, coord_version=FC.COORD_VERSION, variants={})
    if forecast == "oracle":
        out["label"] = "DIAGNOSTIC: perfect-foresight forecast; not deployable"
    refsig = (ref["strategies"]["baseline"] if forecast != "oracle" else ref["independent_oracle"]["tx"])
    l1ref = ref["coordinated"] if forecast != "oracle" else ref["coordinated_oracle"]
    out["variants"] = {v: {} for v in VARIANTS}
    for s in scen_names:
        n2 = nets[s]
        lim = FO.shared_limits(n2.cfg)
        # "lex" first. A fallback variant can differ from production only on a re-plan that relaxes; if no re-plan
        # relaxed (warm-up days included), the run must reproduce the production (l1) run bit for bit - checked
        # here - and pure minimax is then identical by construction, so it is recorded rather than re-solved.
        runs, fr = FO.chain_feeder(n2, d, "coordinated", lim, forecast=forecast, fallback="lex")
        rec = _coord_record(n2, runs, fr, base, tids, lim)
        rec["warm_relaxed"] = fr.warm_relaxed
        out["variants"]["lex"][s] = rec
        for t in tids:                                            # identical inputs to the accepted Stage 4B run
            if rec["tx"][t]["sig"] != refsig[t]["sig"]:
                raise RuntimeError(f"{fam} {date} {s}: inputs differ from Stage 4B")
        if rec["relaxed"] == 0 and fr.warm_relaxed == 0:
            for t in tids:
                if not np.array_equal(np.asarray(rec["tx"][t]["net"]), np.asarray(l1ref[s]["tx"][t]["net"])):
                    raise RuntimeError(f"{fam} {date} {s}: no relaxation yet result differs from production l1")
            out["variants"]["minimax"][s] = dict(rec, identical_by_construction=True)
            out["variants"]["lex"][s]["identical_to_l1_verified"] = True
            continue
        runs, fr = FO.chain_feeder(n2, d, "coordinated", lim, forecast=forecast, fallback="minimax")
        out["variants"]["minimax"][s] = _coord_record(n2, runs, fr, base, tids, lim)
        out["variants"]["minimax"][s]["warm_relaxed"] = fr.warm_relaxed
    out["inputs_identical_to_stage4b"] = True
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, default=FC._np), encoding="utf-8")
    return f.name


def run_unit(arg):
    return _unit(*arg, "persistence")


def run_oracle_unit(arg):
    return _unit(*arg, "oracle")


def _stale(f):
    return not f.exists() or json.loads(f.read_text(encoding="utf-8")).get("exp_version") != EXP_VERSION


def run():
    _, jobs = FC.units()
    todo = sorted([j for j in jobs if _stale(CACHE / f"{j[0]}_{j[1]}.json")], key=lambda j: -len(j[3]))
    log(f"{len(jobs)} units, {len(todo)} to run")
    with mp.get_context("fork").Pool(2) as pool:
        for k, name in enumerate(pool.imap_unordered(run_unit, todo), 1):
            log(f"{k}/{len(todo)} {name}")


def oracle():
    _, jobs = FC.units()
    todo = []
    for fam, date, tag, scen in jobs:
        sel = tuple(s for s in scen if s in ORACLE_SCEN)
        if tag == "stress" and sel and _stale(CACHE / f"oracle_{fam}_{date}.json"):
            todo.append((fam, date, tag, sel))
    log(f"{len(todo)} oracle units to run")
    with mp.get_context("fork").Pool(2) as pool:
        for k, name in enumerate(pool.imap_unordered(run_oracle_unit, todo), 1):
            log(f"{k}/{len(todo)} {name}")


# ============================================================================================ evaluation
def constraints(cfg):
    """Every configured hard limit, evaluated on realised net load. Each: (name, transformers, limit, unit, pf)."""
    out = [(f"head:{cfg.feeder.id}", [t.id for t in cfg.transformers], cfg.head_limit_kw(), "kW",
            cfg.feeder.head_power_factor, cfg.feeder.head_capacity_kva)]
    for b in cfg.branches:
        if b.limit_kw() is not None:
            out.append((f"branch:{b.id}", cfg.transformers_under(b.id), b.limit_kw(), "kW", b.power_factor,
                        b.capacity_kva))
    for t in cfg.transformers:                         # transformer limit = rating x capacity_limit_pu, in kVA
        out.append((f"transformer:{t.id}", [t.id], t.rating_kva * t.capacity_limit_pu, "kVA", t.power_factor,
                    t.rating_kva * t.capacity_limit_pu))
    return out


def evaluate(cfg, X, recs):
    """X: {tid: array (days, 96) realised net kW}. recs: per-day {tid: tx_record}. Returns constraint metrics."""
    cons = {}
    for name, ts, lim, unit, pf, lim_kva in constraints(cfg):
        flow = sum(X[t] for t in ts)
        if unit == "kW":                               # shared limits: both flow directions, kW
            exc_kw = np.clip(np.abs(flow) - lim, 0, None)
            exc_kva = exc_kw / pf
            norm = exc_kw / lim
        else:                                          # transformer: |kW| / pf against the kVA limit
            exc_kva = np.clip(np.abs(flow) / pf - lim, 0, None)
            exc_kw = exc_kva * pf
            norm = exc_kva / lim
        viol = exc_kw > 1e-6
        cons[name] = dict(limit=lim, unit=unit, limit_kva=lim_kva, power_factor=pf,
                          max_violation_kw=float(exc_kw.max()), max_violation_kva=float(exc_kva.max()),
                          max_violation_pct_of_limit=float(100 * norm.max()),
                          exceedance_kwh=float(exc_kw.sum() * DT_H), hours_above=float(viol.sum() * DT_H),
                          days_violated=int(viol.any(1).sum()),
                          peak_utilisation_pct=float(100 * ((np.abs(flow) if unit == "kW" else np.abs(flow) / pf) / lim).max()))
    viol = {k: v for k, v in cons.items() if v["hours_above"] > 0}
    worst = max(viol.items(), key=lambda kv: kv[1]["max_violation_pct_of_limit"]) if viol else (None, None)
    ev_n = sum(r[t]["ev_n"] for r in recs for t in r)
    ev_ok = sum(r[t]["ev_ready"] for r in recs for t in r)
    unmet = {}
    for r in recs:
        for t in r:
            for k, v in r[t]["unmet"].items():
                unmet[k] = unmet.get(k, 0.0) + v
    return dict(constraints=cons, violated_constraints=sorted(viol), n_violated_constraints=len(viol),
                worst_constraint=worst[0], max_violation_pct_of_limit=float(worst[1]["max_violation_pct_of_limit"]) if viol else 0.0,
                total_exceedance_kwh=float(sum(v["exceedance_kwh"] for v in cons.values())),
                total_hours_above=float(sum(v["hours_above"] for v in cons.values())),
                ev_readiness_pct=float(100 * ev_ok / max(1, ev_n)), ev_sessions=int(ev_n),
                ev_short_kwh=float(sum(r[t]["ev_short_kwh"] for r in recs for t in r)),
                unmet_service_total=unmet, cost_rs_day=float(np.mean([sum(r[t]["cost_rs"] for t in r) for r in recs])),
                flex_kwh_day=float(np.mean([sum(r[t]["flex_kwh"] for t in r) for r in recs])))


def summarise():
    fams, jobs = FC.units()
    by_s = {}
    for fam, date, tag, scen in jobs:
        base = json.loads((FC.CACHE / f"{fam}_{date}.json").read_text(encoding="utf-8"))
        exp = json.loads((CACHE / f"{fam}_{date}.json").read_text(encoding="utf-8"))
        if base.get("coord_version") != FC.COORD_VERSION or exp.get("exp_version") != EXP_VERSION:
            raise RuntimeError(f"stale unit {fam} {date}")
        orc = CACHE / f"oracle_{fam}_{date}.json"
        orb = FC.CACHE / f"oracle_{fam}_{date}.json"
        orc = json.loads(orc.read_text(encoding="utf-8")) if orc.exists() else None
        orb = json.loads(orb.read_text(encoding="utf-8")) if orb.exists() else None
        for s in scen:
            row = dict(tag=tag, date=date, l1=base["coordinated"][s], independent=dict(tx=base["strategies"]["independent"]))
            for v in VARIANTS:
                row[v] = exp["variants"][v][s]
            if orc and s in orc["variants"]["minimax"] and orb and s in orb.get("coordinated_oracle", {}):
                row["oracle"] = dict(l1=orb["coordinated_oracle"][s], **{v: orc["variants"][v][s] for v in VARIANTS})
            by_s.setdefault(s, []).append(row)
    OUT.mkdir(parents=True, exist_ok=True)
    summary = dict(label=LABEL, git_commit=_git(), exp_version=EXP_VERSION, scenarios={})
    for s, rows in by_s.items():
        cfg = F.FeederConfig.load(s)
        tids = [t.id for t in cfg.transformers]
        res = dict(name=s, description=cfg.description, label=LABEL, periods={})
        for tag in ("stress", "ordinary", "all"):
            rr = [r for r in rows if tag == "all" or r["tag"] == tag]
            per = {}
            for v in ("independent",) + ALL:
                X = {t: np.array([r[v]["tx"][t]["net"] for r in rr]) for t in tids}
                e = evaluate(cfg, X, [r[v]["tx"] for r in rr])
                if v != "independent":
                    e["solver"] = dict(replans=int(sum(r[v]["replans"] for r in rr)),
                                       relaxed_replans=int(sum(r[v]["relaxed"] for r in rr)),
                                       statuses=_merge([r[v].get("statuses", {"relaxed": r[v]["relaxed"],
                                                                              "optimal": r[v]["replans"] - r[v]["relaxed"]})
                                                        for r in rr]),
                                       solve_s_day_mean=float(np.mean([r[v]["solve_s"] for r in rr])),
                                       max_solve_s_per_replan=float(max(r[v]["max_solve_s"] for r in rr)),
                                       service_slack_excess_max=float(max(r[v].get("service_slack_excess_max", 0.0) for r in rr)),
                                       service_tol_max=float(max(r[v].get("service_tol_max", 0.0) for r in rr)))
                per[v] = e
            per["transfer_vs_l1"] = {v: _transfer(per["l1"], per[v]) for v in VARIANTS}
            ro = [r for r in rr if "oracle" in r]
            if ro and tag == "stress":
                po = {}
                for v in ALL:
                    X = {t: np.array([r["oracle"][v]["tx"][t]["net"] for r in ro]) for t in tids}
                    po[v] = evaluate(cfg, X, [r["oracle"][v]["tx"] for r in ro])
                    po[v]["relaxed_replans"] = int(sum(r["oracle"][v]["relaxed"] for r in ro))
                po["transfer_vs_l1"] = {v: _transfer(po["l1"], po[v]) for v in VARIANTS}
                per["oracle_DIAGNOSTIC_not_deployable"] = po
            res["periods"][tag] = dict(days=[r["date"] for r in rr], **per)
        (OUT / f"{s}.json").write_text(json.dumps(res, indent=1, default=FC._np), encoding="utf-8")
        st = res["periods"]["stress"]
        summary["scenarios"][s] = {v: dict(max_violation_pct=st[v]["max_violation_pct_of_limit"],
                                           worst=st[v]["worst_constraint"],
                                           exceedance_kwh=st[v]["total_exceedance_kwh"],
                                           hours_above=st[v]["total_hours_above"],
                                           n_violated=st[v]["n_violated_constraints"],
                                           ev_readiness_pct=st[v]["ev_readiness_pct"],
                                           relaxed_replans=st[v].get("solver", {}).get("relaxed_replans"))
                                   for v in ("independent",) + ALL}
        log(f"summarised {s}")
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=FC._np), encoding="utf-8")


def _merge(ds):
    out = {}
    for d in ds:
        for k, v in d.items():
            out[k] = out.get(k, 0) + v
    return out


def _transfer(a, b):
    """Does variant b move violation from the head onto a transformer or branch (relative to a = l1)?"""
    rows = {}
    for k in a["constraints"]:
        ca, cb = a["constraints"][k], b["constraints"][k]
        rows[k] = dict(d_max_violation_kw=cb["max_violation_kw"] - ca["max_violation_kw"],
                       d_exceedance_kwh=cb["exceedance_kwh"] - ca["exceedance_kwh"],
                       d_hours_above=cb["hours_above"] - ca["hours_above"],
                       d_peak_utilisation_pct=cb["peak_utilisation_pct"] - ca["peak_utilisation_pct"])
    worse = [k for k, r in rows.items() if not k.startswith("head") and
             (r["d_exceedance_kwh"] > 1e-3 or r["d_hours_above"] > 0 or r["d_max_violation_kw"] > 1e-3)]
    new = [k for k in b["violated_constraints"] if k not in a["violated_constraints"]]
    return dict(per_constraint=rows, local_or_branch_constraints_worse=worse, newly_violated_constraints=new)


def _git():
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return None


if __name__ == "__main__":
    {"run": run, "oracle": oracle, "summarise": summarise}[sys.argv[1]]()
