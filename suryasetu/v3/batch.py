"""
Run Batch: execute several (site x operating scenario x risk mode) plans in the background, track each scenario,
validate its results, persist everything and produce a comparison report.

Design (no external infrastructure):
  * one worker thread per server process runs scenarios one at a time (each is a MILP solve of 0.1-10 s);
  * job state is written to var/batches/<batch_id>.json after every scenario, so a restart loses nothing completed;
  * the batch id is a hash of the normalised request: submitting the same request while it is queued or running
    returns the existing batch (duplicate-submission protection);
  * a scenario is COMPLETED only if the plan is feasible AND passes validation (energy balance, contract demand,
    critical loads untouched, finite numbers); infeasible plans are FAILED with the solver's reason;
  * batch status: QUEUED, RUNNING, COMPLETED, PARTIALLY_COMPLETED, FAILED, CANCELLED;
  * failed scenarios can be retried; a running batch can be cancelled between scenarios;
  * there is no randomness: scenarios are deterministic, so no seeds are needed.
"""
from __future__ import annotations

import hashlib
import json
import math
import queue
import threading
import time
import traceback
from pathlib import Path

from . import tomorrow as T

ROOT = Path(__file__).resolve().parents[2]
DIR = ROOT / "var" / "batches"
SCENARIOS = {
    "normal": dict(label="Normal weather", inputs={}),
    "low_solar": dict(label="Lower-than-forecast solar (−40 %)", inputs=dict(solar_scale=0.6)),
    "cloudy": dict(label="Heavy cloud cover (80 %)", inputs=dict(cloud_cover=80)),
    "high_demand": dict(label="Higher-than-forecast demand (+20 %)", inputs=dict(demand_scale=1.2)),
    "hot_day": dict(label="Hotter day (+3 °C)", inputs=dict(temp_offset=3.0)),
    "equipment_unavailable": dict(label="Main flexible equipment unavailable", inputs=dict(_unavailable_main=True)),
    "high_target": dict(label="Cement target beyond mill capacity (2,600 t)", inputs=dict(cement_target_t=2600),
                        sites=["cement"]),
    "early_dispatch": dict(label="Dispatch deadline 18:00", inputs=dict(dispatch_to_h=18.0), sites=["cement"]),
}
MAIN_FLEX = {"home": "EV (3.3 kW charger)", "mall": "Visitor EV chargers (8 × 22 kW)",
             "cement": "Clinker/gypsum handling and conveyors"}
TERMINAL = {"COMPLETED", "PARTIALLY_COMPLETED", "FAILED", "CANCELLED"}
TIMEOUT_S = 180.0

_lock = threading.RLock()
_jobs: dict = {}
_q: queue.Queue = queue.Queue()
_worker = None


class BatchError(ValueError):
    pass


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def normalise(req: dict) -> dict:
    sites = req.get("sites") or []
    scens = req.get("scenarios") or []
    modes = req.get("modes") or ["balanced"]
    weather = req.get("weather", "reference")
    if not sites or not scens:
        raise BatchError("choose at least one site and one scenario")
    bad = [s for s in sites if s not in T.SITES] + [s for s in scens if s not in SCENARIOS] + \
          [m for m in modes if m not in T.MODES]
    if bad:
        raise BatchError(f"unknown identifiers: {bad}")
    if weather not in ("auto", "forecast", "reference"):
        raise BatchError("weather must be auto, forecast or reference")
    if len(sites) * len(scens) * len(modes) > 60:
        raise BatchError("a batch is limited to 60 scenarios")
    out = dict(sites=sorted(set(sites)), scenarios=sorted(set(scens)), modes=sorted(set(modes)), weather=weather)
    if req.get("network"):
        out["network"] = True              # also propagate each scenario through the integrated network run
    return out


def batch_id(norm: dict) -> str:
    return "B" + hashlib.sha256(json.dumps(norm, sort_keys=True).encode()).hexdigest()[:10]


def _items(norm):
    out = []
    for site in norm["sites"]:
        for sc in norm["scenarios"]:
            spec = SCENARIOS[sc]
            if spec.get("sites") and site not in spec["sites"]:
                continue
            for m in norm["modes"]:
                out.append(dict(id=f"{site}:{sc}:{m}", site=site, scenario=sc, mode=m, status="QUEUED", error=None,
                                started=None, finished=None, runtime_s=None, result=None, attempts=0))
    if not out:
        raise BatchError("no applicable scenario for the chosen sites")
    return out


def _path(bid):
    return DIR / f"{bid}.json"


def _save(job):
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = _path(job["id"]).with_suffix(".tmp")
    tmp.write_text(json.dumps(job, separators=(",", ":")), encoding="utf-8")
    tmp.replace(_path(job["id"]))


def _status(job):
    st = [i["status"] for i in job["items"]]
    if job.get("cancel_requested") and any(s in ("QUEUED", "RUNNING") for s in st):
        return "CANCELLED" if not any(s == "RUNNING" for s in st) else "RUNNING"
    if any(s in ("QUEUED", "RUNNING") for s in st):
        return "RUNNING" if any(s != "QUEUED" for s in st) else "QUEUED"
    ok = sum(s == "COMPLETED" for s in st)
    if job.get("cancel_requested") and ok < len(st):
        return "CANCELLED"
    return "COMPLETED" if ok == len(st) else "FAILED" if ok == 0 else "PARTIALLY_COMPLETED"


def _summary(r):
    f, g = r["financial"], r["grid"]
    out = dict(baseline_rs=f["baseline_rs"], optimised_rs=f["optimised_rs"], expected_saving_rs=f["expected_saving_rs"],
               conservative_saving_rs=f["conservative_saving_rs"], fallback_rs=f["fallback_rs"],
               solar_kwh=r["solar"]["kwh"]["q50"], solar_q10_kwh=r["solar"]["kwh"]["q10"],
               demand_kwh=r["demand"]["kwh"], peak_import_kw=max(g["expected"]),
               conservative_peak_kw=max(g["conservative"]), headroom_kw=r["reserves"]["grid_headroom"]["kw"],
               evening_import_kwh=sum(g["expected"][72:92]) / 4, unmanaged_evening_kwh=sum(g["unmanaged"][72:92]) / 4,
               comfort_kh=r["checks"]["comfort_kh_stress"], recommendations=len(r["recommendations"]),
               weather=r["weather"]["source"])
    if r.get("production"):
        p = r["production"]
        out.update(ground_t=p["ground_t"], silo_min_t=p["silo_min_t"], production_compliant=p["compliant"])
    return out


def validate(r) -> list[str]:
    errs = []
    if r.get("status") != "OK":
        return ["no feasible plan: " + "; ".join(r.get("reasons") or ["unknown"])]
    c = r["checks"]
    if not c["energy_balanced"]:
        errs.append("energy balance violated")
    if not c["contract_respected"]:
        errs.append("contract demand exceeded")
    if not c["critical_untouched"]:
        errs.append("a critical load was rescheduled")
    if r.get("production") and not r["production"]["compliant"]:
        errs.append("production / silo constraint violated")
    for k, v in _summary(r).items():
        if isinstance(v, float) and not math.isfinite(v):
            errs.append(f"{k} is not finite")
    return errs


def _run_item(job, it):
    inp = dict(SCENARIOS[it["scenario"]]["inputs"])
    if inp.pop("_unavailable_main", False):
        inp["unavailable"] = [MAIN_FLEX[it["site"]]]
    inp.update(mode=it["mode"], weather=job["request"]["weather"])
    t0 = time.time()
    it.update(status="RUNNING", started=_now(), attempts=it["attempts"] + 1, error=None)
    _save(job)
    try:
        r = T.plan(it["site"], inp)
        errs = validate(r)
        dt_ = time.time() - t0
        if dt_ > TIMEOUT_S:
            errs.append(f"exceeded the {TIMEOUT_S:.0f} s scenario time limit ({dt_:.0f} s)")
        if errs:
            it.update(status="FAILED", error="; ".join(errs), result=_summary(r) if r.get("status") == "OK" else None)
        else:
            res = _summary(r)
            if job["request"].get("network"):
                res.update(_network_summary(job, it, inp))
            it.update(status="COMPLETED", result=res)
    except Exception as e:                                      # never hide: record the error and the trace tail
        it.update(status="FAILED", error=f"{type(e).__name__}: {e}", trace=traceback.format_exc()[-1500:])
    it.update(finished=_now(), runtime_s=round(time.time() - t0, 2))


def _network_summary(job, it, inp):
    """Run the scenario through the integrated network model: the scenario replaces this site's inputs in the
    active run (other sites, participation and economic case unchanged). The run is stored, not activated."""
    from . import integrated as IR
    base = IR.active()["inputs"]
    sites = dict(base["sites"])
    sites[it["site"]] = inp
    rr = IR.run(dict(sites=sites, network=base["network"], econ=base["econ"],
                     label=f"batch {job['id']} {it['id']}"), activate=False)
    A = {a["id"]: a for a in rr["network"]["assets"]}
    dt = IR.DT_OF_SITE[it["site"]]
    fd = IR.FEEDER_OF[dt]
    e = rr["economics"]["cases"][rr["economics"]["active_case"]]
    return dict(run_id=rr["run_id"], dt=dt, dt_peak_kw=A[dt]["stats"]["planned"]["peak_kw"],
                dt_blocks_over=A[dt]["stats"]["planned"]["blocks_above_threshold"], feeder=fd,
                feeder_peak_kw=A[fd]["stats"]["planned"]["peak_kw"],
                substation_peak_kw=A["SS-A"]["stats"]["planned"]["peak_kw"],
                sldc_evening_delivered_sim_kwh=sum(v["delivered_simulated"] for v in rr["flexibility"]["by_asset"].values()),
                discom_net_rs_year=e["discom"]["annual_net_rs"],
                site_net_rs_year=e["household_reference" if it["site"] == "home" else it["site"]]["annual_net_rs"])


def _loop():
    while True:
        bid = _q.get()
        with _lock:
            job = _jobs.get(bid)
        if job is None:
            continue
        if not job.get("started"):
            job["started"] = _now()
        for it in job["items"]:
            if job.get("cancel_requested"):
                break
            if it["status"] != "QUEUED":
                continue
            _run_item(job, it)
            with _lock:
                job["status"] = _status(job)
                _save(job)
        with _lock:
            if job.get("cancel_requested"):
                for it in job["items"]:
                    if it["status"] == "QUEUED":
                        it["status"] = "CANCELLED"
            job["status"] = _status(job)
            job["finished"] = _now()
            _save(job)


def _ensure_worker():
    global _worker
    if _worker is None or not _worker.is_alive():
        _worker = threading.Thread(target=_loop, name="suryasetu-batch", daemon=True)
        _worker.start()


def submit(req: dict) -> dict:
    norm = normalise(req)
    bid = batch_id(norm)
    with _lock:
        cur = get(bid)
        if cur and cur["status"] in ("QUEUED", "RUNNING"):
            return dict(cur, duplicate=True)
        job = dict(id=bid, request=norm, created=_now(), started=None, finished=None, status="QUEUED",
                   items=_items(norm), cancel_requested=False)
        _jobs[bid] = job
        _save(job)
    _ensure_worker()
    _q.put(bid)
    return job


def get(bid: str) -> dict | None:
    with _lock:
        if bid in _jobs:
            return _jobs[bid]
        p = _path(bid)
        if p.exists():
            job = json.loads(p.read_text(encoding="utf-8"))
            if job["status"] in ("QUEUED", "RUNNING"):             # interrupted by a restart: mark honestly
                for it in job["items"]:
                    if it["status"] in ("QUEUED", "RUNNING"):
                        it.update(status="FAILED", error="interrupted: the server stopped before this scenario ran")
                job["status"] = _status(job)
            _jobs[bid] = job
            return job
    return None


def listing() -> list:
    DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for p in sorted(DIR.glob("B*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:30]:
        j = get(p.stem)
        if j:
            out.append(view(j, brief=True))
    return out


def view(job, brief=False):
    items = job["items"]
    c = {s: sum(i["status"] == s for i in items) for s in ("QUEUED", "RUNNING", "COMPLETED", "FAILED", "CANCELLED")}
    v = dict(id=job["id"], status=job["status"], created=job["created"], started=job.get("started"),
             finished=job.get("finished"), total=len(items), counts=c,
             progress=round(100 * (c["COMPLETED"] + c["FAILED"] + c["CANCELLED"]) / len(items), 1),
             request=job["request"], results_available=c["COMPLETED"] > 0,
             errors=[dict(id=i["id"], error=i["error"]) for i in items if i["status"] == "FAILED"])
    if not brief:
        v["items"] = [{k: i[k] for k in ("id", "site", "scenario", "mode", "status", "error", "started", "finished",
                                          "runtime_s", "attempts", "result")} for i in items]
    return v


def retry(bid: str) -> dict:
    with _lock:
        job = get(bid)
        if job is None:
            raise KeyError(bid)
        if job["status"] in ("QUEUED", "RUNNING"):
            raise BatchError("the batch is still running")
        n = 0
        for it in job["items"]:
            if it["status"] in ("FAILED", "CANCELLED"):
                it.update(status="QUEUED", error=None)
                n += 1
        if not n:
            raise BatchError("nothing to retry")
        job.update(cancel_requested=False, status="QUEUED", finished=None)
        _save(job)
    _ensure_worker()
    _q.put(bid)
    return job


def cancel(bid: str) -> dict:
    with _lock:
        job = get(bid)
        if job is None:
            raise KeyError(bid)
        if job["status"] in TERMINAL:
            raise BatchError(f"batch already {job['status']}")
        job["cancel_requested"] = True
        _save(job)
        return job


def report(bid: str) -> str:
    job = get(bid)
    if job is None:
        raise KeyError(bid)
    v = view(job)
    L = [f"# SuryaSetu batch report {job['id']}", "",
         f"Status **{v['status']}** · created {v['created']} · finished {v.get('finished') or '-'} · "
         f"{v['counts']['COMPLETED']} completed, {v['counts']['FAILED']} failed, {v['counts']['CANCELLED']} cancelled "
         f"of {v['total']}.", "",
         f"Request: sites {', '.join(job['request']['sites'])}; scenarios {', '.join(job['request']['scenarios'])}; "
         f"risk modes {', '.join(job['request']['modes'])}; weather {job['request']['weather']}.", "",
         "Results are MODELLED (site MILP on modelled facilities); execution is not involved. Reference-day weather is "
         "historical (19 Jun 2020), not a forecast.", "",
         "| Scenario | Status | Baseline ₹ | Plan ₹ | Expected saving ₹ | Conservative saving ₹ | Fallback ₹ | Peak import kW | "
         "Evening import kWh (unmanaged → plan) | Headroom kW | Note |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for i in v["items"]:
        r = i["result"] or {}
        f = lambda k, d=0: f"{r[k]:,.{d}f}" if k in r and r[k] is not None else "-"
        note = i["error"] or ("production compliant" if r.get("production_compliant") else "")
        L.append(f"| {i['id']} | {i['status']} | {f('baseline_rs')} | {f('optimised_rs')} | {f('expected_saving_rs')} | "
                 f"{f('conservative_saving_rs')} | {f('fallback_rs')} | {f('peak_import_kw')} | "
                 f"{f('unmanaged_evening_kwh')} → {f('evening_import_kwh')} | {f('headroom_kw')} | {note} |")
    return "\n".join(L) + "\n"
