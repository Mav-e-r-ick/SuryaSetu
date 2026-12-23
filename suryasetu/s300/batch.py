"""
Surya300 Run Batch.

  stored  the package's precomputed comparisons (batch-all, batch-SITE-300: 3 policies x 6 stress cases, generated
          offline by scripts/batch.py). Shown as stored results, never as a new execution.
  live    new executions by the application engine in a background thread: any combination of policies, stress cases,
          plant participation and participating sites, reported for a chosen date window and economic case (risk mode).
          Where a live combination equals a stored one, the stored value and the difference are reported side by side.
"""
from __future__ import annotations

import csv
import io
import itertools
import json
import threading
import time
import uuid

import numpy as np

from . import engine as EN
from . import provider as PR
from . import service as SV

DIR = PR.VAR / "batches"
_JOBS: dict = {}
_LOCK = threading.Lock()
_SEM = threading.Semaphore(1)


class BatchError(ValueError):
    pass


def options() -> dict:
    P = PR.get()
    return dict(policies=list(EN.MODES), scenarios=EN.STRESS, plant=[True, False], risk_modes=["low", "base", "high"],
                dates=P.dates(), sites=len(P.sites()), stored=["all", "SITE-300"],
                annual_available=(P.root / PR.ANNUAL).is_dir())


def stored(which: str) -> dict:
    sb = PR.get().stored_batch(which)
    comp = sb["comparison"]
    fin = sb["financial"]
    fb = fin[(fin.scenario == "base") & fin.party.isin(["DISCOM", "Aggregator", "SLDC"])]
    return dict(which=which, kind="STORED comparison (scripts/batch.py, offline). Not a live execution.",
                comparison=SV.records(comp), financial=SV.records(fb),
                note="With plant participation disabled the same policies shift less and the peak benefit falls: plant "
                     "participation matters disproportionately. In the override case delivery and peak benefit disappear.")


def _validate(spec: dict) -> dict:
    P = PR.get()
    s = dict(policies=spec.get("policies") or ["balanced"], scenarios=spec.get("scenarios") or ["standard"],
             plant=spec.get("plant") if spec.get("plant") not in (None, []) else [True],
             sites=spec.get("sites") or [], dates=spec.get("dates") or [], risk=spec.get("risk") or "base",
             name=str(spec.get("name") or "")[:80])
    if not set(s["policies"]) <= set(EN.MODES):
        raise BatchError("unknown policy")
    if not set(s["scenarios"]) <= set(EN.STRESS):
        raise BatchError("unknown stress scenario")
    if s["risk"] not in ("low", "base", "high"):
        raise BatchError("risk mode must be low, base or high")
    s["plant"] = [bool(x) for x in s["plant"]]
    ids = set(P.sites().site_id)
    if not set(s["sites"]) <= ids:
        raise BatchError("unknown site in selection")
    if not set(s["dates"]) <= set(P.dates()):
        raise BatchError("dates must be inside the Surya300 period")
    n = len(s["policies"]) * len(s["scenarios"]) * len(s["plant"])
    if n == 0 or n > 72:
        raise BatchError("choose between 1 and 72 combinations")
    return s


def submit(spec: dict) -> dict:
    s = _validate(spec)
    bid = "S300B-" + time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
    combos = list(itertools.product(s["policies"], s["scenarios"], s["plant"]))
    job = dict(batch_id=bid, spec=s, status="queued", total=len(combos), done=0, failed=0, results=[], errors=[],
               created=time.strftime("%Y-%m-%d %H:%M:%S"), kind="LIVE execution by the application engine",
               data_run=PR.get().run_id)
    with _LOCK:
        _JOBS[bid] = job
    threading.Thread(target=_work, args=(bid, combos), daemon=True).start()
    return job


def _stored_lookup():
    try:
        out = {}
        for which, plant in (("all", True), ("SITE-300", False)):
            for row in PR.get().stored_batch(which)["comparison"].to_dict("records"):
                out[(row["mode"], row["scenario"], plant)] = row
        return out
    except PR.DataUnavailable:
        return {}


def _work(bid, combos):
    job = _JOBS[bid]
    s = job["spec"]
    with _SEM:
        job["status"] = "running"
        t0 = time.time()
        P = PR.get()
        M = SV.model()
        allsites = list(P.sites().site_id)
        opt_out = [x for x in allsites if s["sites"] and x not in s["sites"]]
        dates = s["dates"] or P.dates()
        sl = np.concatenate([np.arange(M.dates.index(d) * 96, M.dates.index(d) * 96 + 96) for d in dates])
        cols = [M.pos[x] for x in (s["sites"] or allsites)]
        look = _stored_lookup()
        full = not s["sites"] and len(dates) == len(P.dates())
        for mode, scen, plant in combos:
            try:
                p = EN.Params.parse(dict(mode=mode, scenario=scen, plant=plant, opt_out=opt_out), P)
                run = EN.execute(M, p)
                g = run.node_ids.index("GRID-001")
                bk = run.node["baseline_kw"][sl, g]; ck = run.node["coordinated_kw"][sl, g]
                e = run.econ[run.econ.scenario == s["risk"]].set_index("party")
                row = dict(run_id=p.run_id(P.run_id), policy=mode, scenario=scen, plant=plant, status="ok",
                           scheduled_kwh=SV.r(run.site["scheduled"][sl][:, cols].sum() / 4, 1),
                           delivered_kwh=SV.r(run.site["delivered"][sl][:, cols].sum() / 4, 1),
                           recovered_kwh=SV.r(run.site["rebound"][sl][:, cols].sum() / 4, 1),
                           grid_base_peak_kw=SV.r(bk.max(), 2), grid_plan_peak_kw=SV.r(ck.max(), 2),
                           grid_peak_change_kw=SV.r(bk.max() - ck.max(), 2),
                           max_bank_loading=SV.r(run.node["loading"][sl][:, :24].max(), 4),
                           node_violations=int(run.summary["node_violations"]),
                           site_exceedances=int((run.site["p1"][sl] > M.contract).sum()),
                           screen=run.summary["status"],
                           discom_net_inr=SV.r(e.loc["DISCOM"].net, 2), aggregator_net_inr=SV.r(e.loc["Aggregator"].net, 2),
                           sldc_value_inr=SV.r(e.loc["SLDC"].avoided_value, 2),
                           participants_net_inr=SV.r(e.loc[run.model.sid[cols]].net.sum(), 2),
                           checks_passed=sum(c["ok"] for c in run.checks), checks_total=len(run.checks))
                st = look.get((mode, scen, plant)) if full else None
                if st:
                    row.update(stored_delivered_kwh=SV.r(st["delivered_kwh"], 1), stored_peak_change_kw=SV.r(st["peak_change_kw"], 2),
                               diff_vs_stored_kw=SV.r(abs(st["peak_change_kw"] - (bk.max() - ck.max())), 6))
                job["results"].append(row)
            except Exception as ex:  # noqa: BLE001 - a failed scenario is reported, not hidden
                job["failed"] += 1
                job["errors"].append(dict(policy=mode, scenario=scen, plant=plant, error=str(ex)))
                job["results"].append(dict(policy=mode, scenario=scen, plant=plant, status="failed", error=str(ex)))
            job["done"] += 1
        job["status"] = "completed" if not job["failed"] else "completed with failures"
        job["seconds"] = round(time.time() - t0, 1)
        DIR.mkdir(parents=True, exist_ok=True)
        (DIR / f"{bid}.json").write_text(json.dumps(job, indent=1, default=str), encoding="utf-8")


def get(bid: str) -> dict:
    with _LOCK:
        if bid in _JOBS:
            return _JOBS[bid]
    f = DIR / f"{bid}.json"
    if not f.exists():
        raise KeyError(bid)
    return json.loads(f.read_text(encoding="utf-8"))


def listing() -> list:
    out = {b: dict(batch_id=b, status=j["status"], total=j["total"], done=j["done"], created=j["created"]) for b, j in _JOBS.items()}
    if DIR.exists():
        for f in sorted(DIR.glob("S300B-*.json"), reverse=True)[:30]:
            if f.stem not in out:
                try:
                    j = json.loads(f.read_text(encoding="utf-8"))
                    out[f.stem] = dict(batch_id=f.stem, status=j["status"], total=j["total"], done=j["done"], created=j["created"])
                except (ValueError, KeyError):
                    continue
    return sorted(out.values(), key=lambda x: x["created"], reverse=True)


def report_csv(bid: str) -> str:
    j = get(bid)
    rows = j["results"]
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    buf = io.StringIO()
    buf.write(f"# SuryaSetu Run Batch {bid} - LIVE execution by the application engine on {j['data_run']} "
              f"(hypothetical Surya Nagar 300; simulated delivery, not verified)\n")
    buf.write(f"# spec: {json.dumps(j['spec'])}\n")
    w = csv.DictWriter(buf, fieldnames=keys)
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue()
