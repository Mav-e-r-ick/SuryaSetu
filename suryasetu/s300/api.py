"""/api/s300/* routes (mounted on the V3 product server). Every response carries the run ID it was computed from."""
from __future__ import annotations

import threading

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import PlainTextResponse

from . import batch as BT
from . import dayahead as DA
from . import engine as EN
from . import evaluator as EVL
from . import finance as FIN
from . import provider as PR
from . import integrations as IC
from . import recommend as RC
from . import service as SV
from . import system as SY

router = APIRouter(prefix="/api/s300", tags=["Surya300"])
_RUN_LOCK = threading.Lock()


def _guard(fn, *a, **k):
    try:
        return SV.clean(fn(*a, **k))
    except PR.DataUnavailable as e:
        raise HTTPException(503, f"Surya300 data unavailable: {e}")
    except (EN.ScenarioError, DA.PlanError, BT.BatchError, ValueError) as e:
        raise HTTPException(422, str(e))
    except KeyError as e:
        raise HTTPException(404, f"unknown id {e}")


def _run(rid):
    return SV.by_id(rid) if rid else SV.active()


# ------------------------------------------------------------------ role scoping (mirrors suryasetu/platform/security.py)
# consumer  only its own site (as_site) and the aggregated impact of its own decisions
# discom    network, portfolio and programme data; no appliance-level detail, no consumer actions
# sldc      aggregated system data only: no site, transformer-bank or appliance data
# (none)    planner / analyst view used by the planning pages and the existing tests
ROLES = ("consumer", "discom", "sldc")
SCOPE = {
    "consumer": {"status", "run", "site", "site_day", "recommendation", "assistant", "decision", "impact", "prefs", "dayahead",
                 "directory", "plant", "integrations"},
    "discom": {"status", "run", "runs", "portfolio", "site", "site_day", "network", "network_day", "node", "vb", "discom", "sldc",
               "finance", "flex", "demand", "system", "compare", "batch", "integrations", "forecast", "dayahead", "plant", "constraints", "bank_board", "flow", "hero", "economics", "redteam", "finance"},
    "sldc": {"status", "run", "runs", "network_agg", "sldc", "system", "compare", "finance", "integrations", "forecast", "batch",
             "hero_grid", "flow_grid", "economics", "redteam", "finance"},
}


def scope(request: Request, kind: str, site: str | None = None):
    role = (request.headers.get("X-SuryaSetu-Role") or request.query_params.get("role") or "").lower()
    if not role:
        return None
    if role not in ROLES:
        raise HTTPException(400, f"role must be one of {ROLES}")
    if kind not in SCOPE[role]:
        raise HTTPException(403, f"the {role} role is not authorised for this data ({kind})")
    if role == "consumer" and site is not None:
        own = request.query_params.get("as_site") or request.headers.get("X-SuryaSetu-Site")
        if not own or own != site:
            raise HTTPException(403, "a consumer may only see its own site")
        if kind == "plant" and own != "SITE-300":
            raise HTTPException(403, "a consumer may only see its own site")
    return role


@router.get("/status")
def status():
    return SV.clean(PR.status())


@router.get("/run")
def run_active():
    return _guard(lambda: SV.run_info(SV.active()))


@router.get("/run/options")
def run_options():
    return _guard(lambda: dict(modes=list(EN.MODES), scenarios=EN.STRESS, finance=[dict(key=k, label=v, default=EN.FIN_DEFAULTS[k])
                                                                                 for k, v in EN.FIN_LABELS.items()],
                               dates=PR.get().dates(), reference="S300R-reference"))


@router.post("/run")
def run_submit(body: dict = Body(default={}), activate: int = 1):
    def go():
        with _RUN_LOCK:
            run = SV.activate(body) if activate else SV.compute(body)
        return SV.run_info(run)
    return _guard(go)


@router.get("/runs")
def runs():
    return dict(runs=SV.listing())


@router.get("/run/{rid}")
def run_get(rid: str):
    return _guard(lambda: SV.run_info(SV.by_id(rid)))


@router.post("/run/{rid}/activate")
def run_activate(rid: str):
    def go():
        run = SV.by_id(rid)
        with _RUN_LOCK:
            SV.activate(run.params.as_dict())
        return SV.run_info(run)
    return _guard(go)


@router.get("/reference-proof")
def reference_proof():
    return _guard(SV.reference_proof)


@router.get("/portfolio")
def portfolio(request: Request, run: str = ""):
    scope(request, "portfolio")
    return _guard(lambda: SV.portfolio(_run(run)))


@router.get("/site/{sid}")
def site(request: Request, sid: str, run: str = ""):
    role = scope(request, "site", sid)
    d = _guard(lambda: SV.site_detail(_run(run), sid))
    if role == "discom":
        d.pop("equipment", None); d["equipment_note"] = "Appliance-level data is not shared with the DISCOM role."
    return d


@router.get("/site/{sid}/day")
def site_day(request: Request, sid: str, date: str = "2026-03-26", run: str = ""):
    scope(request, "site_day", sid)
    return _guard(lambda: SV.site_day(_run(run), sid, date))


@router.get("/network")
def network(request: Request, run: str = ""):
    role = scope(request, "network_agg" if (request.query_params.get("role") or request.headers.get("X-SuryaSetu-Role") or "").lower() == "sldc" else "network")
    d = _guard(lambda: SV.node_meta(_run(run)))
    if role == "sldc":
        d["nodes"] = [dict(n, children=[c for c in n["children"] if not c.startswith(("SITE-", "BANK-"))], line=None, condition=None)
                      for n in d["nodes"] if n["level"] != "bank"]
        d["scope"] = "aggregated: feeders, stations and GRID-001 only"
    return d


@router.get("/network/day")
def network_day(request: Request, date: str = "2026-03-26", run: str = ""):
    scope(request, "network_day")
    return _guard(lambda: SV.network_day(_run(run), date))


@router.get("/node/{nid}/day")
def node_day(request: Request, nid: str, date: str = "2026-03-26", run: str = ""):
    scope(request, "node")
    return _guard(lambda: SV.node_day(_run(run), nid, date))


@router.get("/node/{nid}/vb")
def node_vb(request: Request, nid: str, date: str = "", run: str = ""):
    scope(request, "vb")
    return _guard(lambda: dict(run_id=_run(run).run_id, **SV.vb_metrics(_run(run), nid, date or None)))


@router.get("/discom")
def discom(request: Request, date: str = "", run: str = ""):
    scope(request, "discom")
    return _guard(lambda: SV.discom(_run(run), date or None))


@router.get("/sldc")
def sldc(request: Request, date: str = "2026-03-26", run: str = ""):
    scope(request, "sldc")
    return _guard(lambda: SV.sldc(_run(run), date))


@router.get("/finance")
def finance(request: Request, scenario: str = "base", run: str = ""):
    scope(request, "finance")
    if scenario not in ("low", "base", "high"):
        raise HTTPException(422, "scenario must be low, base or high")
    return _guard(lambda: SV.finance(_run(run), scenario))


@router.get("/plant")
def plant(request: Request, date: str = "2026-03-26", run: str = ""):
    scope(request, "plant", "SITE-300")
    return _guard(lambda: SV.plant(_run(run), date))


@router.get("/forecast")
def forecast():
    return _guard(SV.forecast_evidence)


@router.get("/dayahead/options")
def dayahead_options():
    return _guard(DA.options)


@router.post("/dayahead")
def dayahead(request: Request, body: dict = Body(default={})):
    scope(request, "dayahead", body.get("site_id", "SITE-001"))
    return _guard(lambda: DA.plan(body.get("site_id", "SITE-001"), body.get("date") or DA.options()["scenario_default"],
                                  mode=body.get("mode", "balanced"), equipment_available=bool(body.get("equipment_available", True)),
                                  approved=body.get("approved"), battery_available=bool(body.get("battery_available", True)),
                                  weather=body.get("weather", "auto")))


@router.get("/batch/options")
def batch_options():
    return _guard(BT.options)


@router.get("/batch/stored/{which}")
def batch_stored(which: str):
    return _guard(lambda: BT.stored(which))


@router.post("/batch")
def batch_submit(body: dict = Body(default={})):
    return _guard(lambda: BT.submit(body))


@router.get("/batches")
def batches():
    return dict(batches=BT.listing())


@router.get("/batch/{bid}")
def batch_get(bid: str):
    return _guard(lambda: BT.get(bid))


@router.get("/batch/{bid}/report.csv", response_class=PlainTextResponse)
def batch_report(bid: str):
    txt = _guard(lambda: BT.report_csv(bid))
    return PlainTextResponse(txt, media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{bid}.csv"'})


@router.get("/perf/annual")
def perf_annual():
    return _guard(lambda: PR.get().annual_scan())


# ------------------------------------------------------------------ consumer recommendations, decisions, assistant, impact
@router.get("/directory")
def directory(request: Request):
    scope(request, "directory")
    return _guard(RC.directory)


@router.get("/recommendation/{sid}")
def recommendation(request: Request, sid: str, date: str = "2026-03-26", run: str = ""):
    scope(request, "recommendation", sid)
    return _guard(lambda: RC.recommendation(_run(run), sid, date))


@router.post("/decision")
def decision(request: Request, body: dict = Body(default={})):
    sid = str(body.get("site", ""))
    scope(request, "decision", sid)
    def go():
        with _RUN_LOCK:
            return RC.decide(sid, str(body.get("date", "")), str(body.get("action", "")), body.get("hour"))
    return _guard(go)


@router.post("/assistant")
def assistant(request: Request, body: dict = Body(default={})):
    sid = str(body.get("site", ""))
    scope(request, "assistant", sid)
    return _guard(lambda: RC.assistant(_run(body.get("run", "")), sid, str(body.get("date", "2026-03-26")),
                                       body.get("intent"), body.get("text")))


@router.get("/impact/{sid}")
def impact(request: Request, sid: str, date: str = "2026-03-26", run: str = ""):
    scope(request, "impact", sid)
    return _guard(lambda: RC.impact(_run(run), sid, date))


@router.get("/prefs/{sid}")
def prefs_get(request: Request, sid: str):
    scope(request, "prefs", sid)
    return dict(site_id=sid, preferences=RC.prefs(sid))


@router.post("/prefs/{sid}")
def prefs_set(request: Request, sid: str, body: dict = Body(default={})):
    scope(request, "prefs", sid)
    return _guard(lambda: dict(site_id=sid, preferences=RC.set_prefs(sid, body)))


@router.post("/demo/reset")
def demo_reset():
    """Return the demonstration to its initial state: the stored-equivalent reference run, no decisions."""
    def go():
        with _RUN_LOCK:
            run = SV.activate({})
            if RC.PREFS.exists():
                RC.PREFS.unlink()                       # demonstration preferences only (var/s300), never package data
        return dict(run=SV.run_info(run), note="Reset to S300R-reference (reproduces the stored S300-28-balanced run); demonstration preferences cleared.")
    return _guard(go)


# ------------------------------------------------------------------ SLDC system helpers and integration centre
@router.get("/system/supply")
def system_supply(request: Request, date: str = "2026-03-26", run: str = "", must_run_mw: float | None = None,
                  utility_solar_mwp: float | None = None, thermal_min_mw: float | None = None):
    scope(request, "system")
    a = {k: v for k, v in dict(must_run_mw=must_run_mw, utility_solar_mwp=utility_solar_mwp, thermal_min_mw=thermal_min_mw).items() if v is not None}
    return _guard(lambda: SY.supply(_run(run), date, a))


@router.get("/system/compare")
def system_compare(request: Request, date: str = "2026-03-26", run: str = ""):
    scope(request, "compare")
    return _guard(lambda: SY.compare(_run(run), date))


@router.get("/integrations")
def integrations(request: Request, date: str = "2026-03-26"):
    scope(request, "integrations")
    return _guard(lambda: IC.centre(date))


@router.get("/discom/flex")
def discom_flex(request: Request, date: str = "", run: str = ""):
    scope(request, "flex")
    return _guard(lambda: SY.discom_flex(_run(run), date or None))


@router.get("/discom/demand")
def discom_demand(request: Request, date: str = "2026-03-26", run: str = ""):
    scope(request, "demand")
    return _guard(lambda: SY.discom_demand(_run(run), date))


@router.get("/site/{sid}/history")
def site_history(request: Request, sid: str, run: str = ""):
    scope(request, "site_day", sid)
    return _guard(lambda: SV.site_history(_run(run), sid))


# ------------------------------------------------------------------ evaluator layer: live simulation, energy flow, economics, red team
@router.get("/live/constraints")
def live_constraints(request: Request, date: str = "2026-03-26", run: str = ""):
    scope(request, "constraints")
    return _guard(lambda: EVL.constraint_scan(_run(run), date))


@router.get("/live/bank/{bank}")
def live_bank(request: Request, bank: str, date: str = "2026-03-26", run: str = ""):
    scope(request, "bank_board")
    if not bank.startswith("BANK-"):
        raise HTTPException(422, "a transformer bank id (BANK-nnn) is required")
    return _guard(lambda: EVL.bank_board(_run(run), bank, date))


@router.post("/live/decide")
def live_decide(request: Request, body: dict = Body(default={})):
    """Several consumer decisions applied as ONE input change: one engine run, one new run ID (planner view only)."""
    if scope(request, "live_decide") is not None:
        raise HTTPException(403, "only the planner (evaluator) view may apply decisions for several sites")
    decs = body.get("decisions") or []
    if not isinstance(decs, list) or not decs or len(decs) > 300:
        raise HTTPException(422, "decisions must be a non-empty list (at most 300)")
    def go():
        with _RUN_LOCK:
            return EVL.decide_many([dict(site=str(d.get("site", "")), date=str(d.get("date", "")), action=str(d.get("action", "")),
                                         hour=d.get("hour")) for d in decs])
    return _guard(go)


@router.get("/flow")
def flow(request: Request, date: str = "", node: str = "", run: str = ""):
    role = request.headers.get("X-SuryaSetu-Role") or request.query_params.get("role")
    if role and role.lower() == "sldc":
        scope(request, "flow_grid")
        if node and node != "GRID-001":
            raise HTTPException(403, "the sldc role sees the aggregate (GRID-001) only")
    else:
        scope(request, "flow")
    return _guard(lambda: EVL.energy_flow(_run(run), date or None, node or None))


@router.get("/hero")
def hero(request: Request, date: str = "2026-03-26", node: str = "GRID-001", run: str = ""):
    role = request.headers.get("X-SuryaSetu-Role") or request.query_params.get("role")
    if role and role.lower() == "sldc":
        scope(request, "hero_grid")
        if node != "GRID-001":
            raise HTTPException(403, "the sldc role sees the aggregate (GRID-001) only")
    else:
        scope(request, "hero")
    return _guard(lambda: EVL.hero(_run(run), date, node))


@router.get("/economics")
def economics(request: Request, run: str = ""):
    scope(request, "economics")
    return _guard(lambda: EVL.economics(_run(run)))


@router.get("/economics/sensitivity")
def economics_sensitivity(request: Request):
    scope(request, "economics")
    def go():
        with _RUN_LOCK:
            return EVL.sensitivity()
    return _guard(go)


@router.get("/redteam")
def redteam(request: Request, date: str = "2026-03-26"):
    scope(request, "redteam")
    def go():
        with _RUN_LOCK:
            return EVL.redteam(date)
    return _guard(go)


# ------------------------------------------------------------------ financial engine (stakeholder accounts, scenarios, break-even)
_FIN_CACHE: dict = {}


def _fin(request: Request, body: dict, fn, run: str = ""):
    scope(request, "finance")
    import json as _json
    key = (fn.__name__, _run(run).run_id, _json.dumps(body, sort_keys=True, default=str))
    if key in _FIN_CACHE:
        return _FIN_CACHE[key]
    def go():
        try:
            return fn(_run(run), body)
        except ValueError as e:
            raise HTTPException(422, str(e))
    res = _guard(go)
    if len(_FIN_CACHE) > 64:
        _FIN_CACHE.clear()
    _FIN_CACHE[key] = res
    return res


@router.get("/finance/assumptions")
def finance_assumptions(request: Request):
    scope(request, "finance")
    return FIN.registry()


@router.post("/finance/evaluate")
def finance_evaluate(request: Request, body: dict = Body(default={}), run: str = ""):
    return _fin(request, body, FIN.evaluate, run)


@router.get("/finance/evaluate")
def finance_evaluate_get(request: Request, scenario: str = "A", case: str = "base", run: str = ""):
    return _fin(request, dict(scenario=scenario, case=case), FIN.evaluate, run)


@router.post("/finance/breakeven")
def finance_breakeven(request: Request, body: dict = Body(default={}), run: str = ""):
    return _fin(request, body, FIN.breakeven, run)


@router.post("/finance/sweep")
def finance_sweep(request: Request, body: dict = Body(default={}), run: str = ""):
    b = dict(body)
    k = b.pop("key", "")
    def fn(r, d):
        return FIN.sweep(r, d, k)
    fn.__name__ = f"sweep_{k}"
    return _fin(request, b, fn, run)


@router.post("/finance/compare")
def finance_compare(request: Request, body: dict = Body(default={}), run: str = ""):
    return _fin(request, body, FIN.compare, run)


@router.post("/finance/gtm")
def finance_gtm(request: Request, body: dict = Body(default={}), run: str = ""):
    b = dict(body)
    ci, m2 = b.pop("c_and_i", None), b.pop("model2", None)
    def fn(r, d):
        return FIN.gtm(r, d, ci, m2)
    fn.__name__ = "gtm_" + str(sorted((ci or {}).items())) + str(sorted((m2 or {}).items()))
    return _fin(request, b, fn, run)


@router.post("/finance/participation")
def finance_participation(request: Request, body: dict = Body(default={})):
    scope(request, "finance")
    def go():
        with _RUN_LOCK:
            try:
                return FIN.participation(body)
            except ValueError as e:
                raise HTTPException(422, str(e))
    return _guard(go)
