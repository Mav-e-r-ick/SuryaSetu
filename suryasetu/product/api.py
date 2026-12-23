"""
/api/product/* — SuryaSetu Home and Business.

Every request names an account in the X-SuryaSetu-Account header (or ?account=). A site is reachable only through the
account that owns it. This is demonstration scoping, not production authentication (no login, no tokens).
"""
from __future__ import annotations

import threading

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import PlainTextResponse

from . import catalogue as CA, commands as CM, service as SVC, store as ST

router = APIRouter(prefix="/api/product")
_LOCK = threading.RLock()


def _acc(request: Request):
    aid = request.headers.get("X-SuryaSetu-Account") or request.query_params.get("account")
    if not aid:
        raise HTTPException(401, "an account is required (X-SuryaSetu-Account)")
    try:
        return ST.load(aid)
    except ST.NotFound:
        raise HTTPException(404, "unknown account")


def _site(acc, sid):
    try:
        return ST.site_of(acc, sid)
    except ST.Forbidden as e:
        raise HTTPException(403, str(e))


def _do(fn, save=None):
    try:
        out = fn()
    except ST.Forbidden as e:
        raise HTTPException(403, str(e))
    except ST.NotFound as e:
        raise HTTPException(404, str(e).strip("'"))
    except (ST.Invalid, CA.ValidationError, ValueError) as e:
        raise HTTPException(422, str(e))
    if save is not None:
        ST.save(save)
    return _clean(out)


def _clean(x):
    import numpy as np
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, (np.floating,)):
        return None if np.isnan(x) else float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, np.ndarray):
        return _clean(x.tolist())
    if isinstance(x, float) and x != x:
        return None
    return x


# ------------------------------------------------------------------ Business (mall) workspace: the one site optimiser
def _business(request: Request):
    acc = _acc(request)
    if acc.get("kind") != "business":
        raise HTTPException(403, "the Business workspace needs a business account")
    return acc


@router.get("/business/malls")
def business_malls(request: Request):
    from ..s300 import business_plan as BP
    _business(request)
    return dict(sites=list(BP.MALLS), tariff_id=BP.TARIFF_ID, banner=BP.BANNER,
                note="Surya300 mall sites (SYNTHETIC) billed under MERC TPC-D HT II Commercial FY2025-26 (REAL_PUBLIC)")


@router.get("/business/plan")
def business_plan(request: Request, site_id: str = "SITE-281", date: str = "2026-03-20", contract: str = "sized",
                  objective: str = "full", md_target: float | None = None):
    from ..s300 import business_plan as BP
    _business(request)
    with _LOCK:
        return _do(lambda: BP.plan_day(site_id, date, contract, objective, md_target))


@router.get("/business/compare")
def business_compare(request: Request, site_id: str = "SITE-281", date: str = "2026-03-20", contract: str = "sized"):
    from ..s300 import business_plan as BP
    _business(request)
    with _LOCK:
        return _do(lambda: BP.compare_day(site_id, date, contract))


@router.post("/business/replan")
def business_replan(request: Request, site_id: str = "SITE-281", from_ts: str = "2026-03-20T13:00", contract: str = "sized"):
    from ..s300 import business_plan as BP
    _business(request)
    with _LOCK:
        return _do(lambda: BP.replan_day(site_id, from_ts, BP.plan_day(site_id, from_ts[:10], contract), contract))


@router.get("/catalogue")
def catalogue(segment: str = ""):
    return CA.catalogue(segment or None)


@router.get("/demo-accounts")
def demos():
    return [dict(account_id=k, kind=v["kind"], name=v["name"], sites=[s for s, _ in v["sites"]]) for k, v in ST.DEMOS.items()]


@router.post("/demo/reset")
def reset(request: Request):
    aid = request.headers.get("X-SuryaSetu-Account") or request.query_params.get("account")
    with _LOCK:
        return _do(lambda: dict(account_id=ST.reset_demo(aid)["account_id"]))


@router.post("/accounts")
def create(body: dict = Body(default={})):
    with _LOCK:
        acc = _do(lambda: ST.create_account(body.get("kind"), body.get("name"), body.get("site") or {}))
    return dict(account_id=acc["account_id"], site_id=acc["sites"][0]["site_id"])


@router.get("/account")
def account(request: Request):
    acc = _acc(request)
    return _clean(dict(account_id=acc["account_id"], kind=acc["kind"], name=acc["name"], demo=acc.get("demo"), onboarding=acc["onboarding"],
                       automation_paused=acc.get("automation_paused", False),
                       sites=[dict(site_id=s["site_id"], name=s["name"], kind=s["kind"], location=s.get("location"), provenance=s.get("provenance"),
                                   equipment=len(s.get("equipment", [])), solar=s.get("solar", {}).get("installed"), tariff=(s.get("tariff") or {}).get("kind")) for s in acc["sites"]]))


@router.post("/sites")
def add_site(request: Request, body: dict = Body(default={})):
    with _LOCK:
        acc = _acc(request)
        if acc["kind"] != "business" and len(acc["sites"]) >= 3:
            raise HTTPException(422, "home accounts support up to three homes")
        return _do(lambda: ST.add_site(acc, body), acc)


@router.get("/sites/{sid}")
def site(request: Request, sid: str):
    acc = _acc(request)
    s = _site(acc, sid)
    return _clean({k: v for k, v in s.items() if k not in ("series", "commands", "decisions")} | dict(has_series=bool(s.get("series"))))


@router.post("/sites/{sid}/data/csv")
def upload(request: Request, sid: str, body: dict = Body(default={})):
    with _LOCK:
        acc = _acc(request)
        _site(acc, sid)
        if len(body.get("text") or "") > 6_000_000:
            raise HTTPException(413, "file too large (6 MB limit in this build)")
        return _do(lambda: ST.import_csv(acc, sid, body.get("text") or "", body.get("unit", "auto")), acc)


@router.post("/sites/{sid}/data/bill")
def bill(request: Request, sid: str, body: dict = Body(default={})):
    with _LOCK:
        acc = _acc(request)
        _site(acc, sid)
        return _do(lambda: ST.add_bill(acc, sid, body), acc)


@router.post("/sites/{sid}/data/connect")
def connect(request: Request, sid: str, body: dict = Body(default={})):
    acc = _acc(request)
    _site(acc, sid)
    kind = body.get("kind", "smart_meter")
    return dict(status="NOT AVAILABLE", kind=kind,
                note={"smart_meter": "Authorised smart-meter (AMI/HES/MDMS) access needs your utility's consent process and an AMISP integration; not available in this build.",
                      "meter_api": "No supported meter API is configured in this build.",
                      "utility_export": "Upload the utility's interval export as CSV instead."}.get(kind, "Not available in this build."))


@router.put("/sites/{sid}/solar")
def solar(request: Request, sid: str, body: dict = Body(default={})):
    with _LOCK:
        acc = _acc(request)
        _site(acc, sid)
        return _do(lambda: ST.set_solar(acc, sid, body), acc)


@router.put("/sites/{sid}/tariff")
def tariff(request: Request, sid: str, body: dict = Body(default={})):
    with _LOCK:
        acc = _acc(request)
        _site(acc, sid)
        return _do(lambda: ST.set_tariff(acc, sid, body), acc)


@router.post("/sites/{sid}/equipment")
def add_eq(request: Request, sid: str, body: dict = Body(default={})):
    with _LOCK:
        acc = _acc(request)
        _site(acc, sid)
        b = dict(body)
        t = b.pop("type", None)
        return _do(lambda: ST.add_equipment(acc, sid, t, b), acc)


@router.patch("/sites/{sid}/equipment/{asset}")
def edit_eq(request: Request, sid: str, asset: str, body: dict = Body(default={})):
    with _LOCK:
        acc = _acc(request)
        _site(acc, sid)
        return _do(lambda: ST.edit_equipment(acc, sid, asset, body), acc)


@router.delete("/sites/{sid}/equipment/{asset}")
def del_eq(request: Request, sid: str, asset: str):
    with _LOCK:
        acc = _acc(request)
        _site(acc, sid)
        return _do(lambda: (ST.remove_equipment(acc, sid, asset), dict(removed=asset))[1], acc)


@router.put("/sites/{sid}/preferences")
def prefs(request: Request, sid: str, body: dict = Body(default={})):
    with _LOCK:
        acc = _acc(request)
        _site(acc, sid)
        return _do(lambda: ST.set_preferences(acc, sid, body), acc)


def _read(request, sid, fn):
    acc = _acc(request)
    s = _site(acc, sid)
    with _LOCK:
        return _do(lambda: fn(acc, s), acc)


@router.get("/sites/{sid}/assessment")
def assess(request: Request, sid: str):
    return _read(request, sid, SVC.assessment)


@router.get("/sites/{sid}/today")
def today(request: Request, sid: str):
    return _read(request, sid, SVC.today)


@router.get("/sites/{sid}/energy")
def energy(request: Request, sid: str, range: str = "today", start: str = "", end: str = ""):
    if range not in ("today", "yesterday", "d7", "d30", "custom"):
        raise HTTPException(422, "range must be today, yesterday, d7, d30 or custom")
    return _read(request, sid, lambda a, s: SVC.energy(a, s, range, start or None, end or None))


@router.get("/sites/{sid}/plan")
def plan(request: Request, sid: str):
    return _read(request, sid, SVC.plan)


@router.post("/sites/{sid}/decision")
def decision(request: Request, sid: str, body: dict = Body(default={})):
    return _read(request, sid, lambda a, s: dict(decision=SVC.decide(a, s, body.get("date", SVC.TOMORROW), body.get("asset_id"), body.get("action"), body.get("hour"))))


@router.post("/sites/{sid}/approve-safe")
def approve_safe(request: Request, sid: str):
    return _read(request, sid, lambda a, s: dict(approved=SVC.approve_safe(a, s)))


@router.post("/sites/{sid}/execute")
def execute(request: Request, sid: str, body: dict = Body(default={})):
    mode = body.get("mode", "simulation")
    if mode not in ("simulation", "comm_failure"):
        raise HTTPException(422, "mode must be simulation or comm_failure")
    return _read(request, sid, lambda a, s: dict(commands=SVC.execute(a, s, mode=mode)))


@router.get("/sites/{sid}/commands")
def commands(request: Request, sid: str):
    acc = _acc(request)
    s = _site(acc, sid)
    return _clean(dict(commands=s.get("commands", []), policy=CM.POLICY, adapters=CM.ADAPTERS, automation_paused=acc.get("automation_paused", False)))


@router.post("/sites/{sid}/stop")
def stop(request: Request, sid: str):
    return _read(request, sid, lambda a, s: dict(cancelled=CM.emergency_stop(a, s), automation_paused=True))


@router.post("/automation")
def automation(request: Request, body: dict = Body(default={})):
    with _LOCK:
        acc = _acc(request)
        acc["automation_paused"] = bool(body.get("paused"))
        ST.audit(acc, "customer", "automation " + ("paused" if acc["automation_paused"] else "resumed"), "")
        ST.save(acc)
        return dict(automation_paused=acc["automation_paused"])


@router.get("/sites/{sid}/savings")
def savings(request: Request, sid: str):
    return _read(request, sid, SVC.savings)


@router.get("/sites/{sid}/report/{kind}.csv", response_class=PlainTextResponse)
def report(request: Request, sid: str, kind: str):
    acc = _acc(request)
    s = _site(acc, sid)
    try:
        txt = SVC.report_csv(acc, s, kind)
    except ST.Forbidden as e:
        raise HTTPException(403, str(e))
    except ST.Invalid as e:
        raise HTTPException(422, str(e))
    return PlainTextResponse(txt, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{sid}-{kind}.csv"'})


@router.post("/sites/{sid}/assistant")
def assistant(request: Request, sid: str, body: dict = Body(default={})):
    return _read(request, sid, lambda a, s: SVC.assistant(a, s, body.get("text", "")))


@router.get("/consent")
def consent(request: Request):
    acc = _acc(request)
    return dict(permissions=acc["consent"], history=[x for x in acc["audit"] if x["action"].startswith("permission")][-50:],
                integrations=[dict(site=s["name"], sources=s.get("data_sources", [])) for s in acc["sites"]])


@router.put("/consent/{perm}")
def set_consent(request: Request, perm: str, body: dict = Body(default={})):
    with _LOCK:
        acc = _acc(request)
        return _do(lambda: ST.set_consent(acc, perm, bool(body.get("granted"))), acc)


@router.get("/audit")
def audit(request: Request):
    acc = _acc(request)
    return dict(events=acc["audit"][-300:])


@router.get("/metrics")
def metrics(request: Request):
    return _clean(SVC.metrics(_acc(request)))
