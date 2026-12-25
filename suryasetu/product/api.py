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
    from ..platform.security import AccessDenied
    try:
        out = fn()
    except (ST.Forbidden, AccessDenied) as e:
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
# WP6 screens and WP9 roles. A caller is either a signed-in platform user (Authorization: Bearer <token> or
# X-SuryaSetu-Token; demo personas from POST /business/login: mall281 ... mall290 'commercial', 'admin') or a product
# business account (X-SuryaSetu-Account), which reaches only the malls it owns. Consumers see and decide only their own
# site; admin reads every business site and never approves or controls (platform/security.py::business_access).
def _business(request: Request):
    acc = _acc(request)
    if acc.get("kind") != "business":
        raise HTTPException(403, "the Business workspace needs a business account")
    return acc


def _token(request: Request):
    h = request.headers.get("Authorization", "")
    return h[7:].strip() if h.lower().startswith("bearer ") else request.headers.get("X-SuryaSetu-Token")


_CUSTOMER_PERMS = {"site:read", "rec:read", "rec:decide", "automation:configure", "automation:simulate",
                   "automation:override", "economics:read"}


def _biz(request: Request, site_id: str, perm: str = "site:read", own: bool = True) -> dict:
    """The caller, allowed `perm` on `site_id` (a Surya300 mall), or 401 / 403.

    A signed-in user (Bearer token) goes through platform/security.py roles: a commercial customer reaches only its own
    site, admin reads every mall and acts on none. The older demonstration header (X-SuryaSetu-Account) keeps its
    original reach: planning views (own=False) on any mall, everything else only on the account's own sites."""
    from ..platform import security as SEC
    from ..s300 import business_actions as BA, business_plan as BP
    if site_id not in BP.SITES:
        raise HTTPException(404, f"{site_id} is not a real-proof site (malls {BP.MALLS[0]}..{BP.MALLS[-1]}, "
                                 f"home {BP.HOME_SITE}, plant {BP.INDUSTRY_SITE})")
    tok = _token(request)
    if tok:
        d = BA.db()
        try:
            u = SEC.user_for_token(d, tok)
            SEC.business_access(d, u, site_id, perm)
        except SEC.AccessDenied as e:
            raise HTTPException(401 if "signed in" in str(e) or "expired" in str(e) else 403, str(e))
        return u
    if site_id == BP.HOME_SITE:                           # a household opens only for its own householder (WP9)
        raise HTTPException(403, f"{site_id} is a household: it opens only for its own householder (sign in as "
                                 f"{BA.user_name(site_id)}), never through a business account or the admin")
    acc = _business(request)
    if own:
        _site(acc, site_id)                               # 403 unless the account owns the site
    if perm not in _CUSTOMER_PERMS:
        raise HTTPException(403, f"{perm} is not available to a customer account")
    return dict(id=acc["account_id"], username=f"account:{acc['account_id']}", role="commercial",
                customer_id=f"CUS-{site_id}", demo=acc.get("demo", False))


def _visible(request: Request) -> tuple[dict, list]:
    from ..platform import security as SEC
    from ..s300 import business_actions as BA, business_plan as BP
    tok = _token(request)
    if tok:
        d = BA.db()
        try:
            u = SEC.user_for_token(d, tok)
        except SEC.AccessDenied as e:
            raise HTTPException(401, str(e))
        if u["role"] == "admin":
            return u, [s for s in BP.SITES if s != BP.HOME_SITE]      # never a household (security.ADMIN_SEGMENTS)
        if u["role"] not in SEC.CUSTOMER_ROLES:
            raise HTTPException(403, f"role {u['role']} has no Business workspace")
        return u, [s["id"] for s in d.query("SELECT id FROM sites WHERE customer_id = ?", (u["customer_id"],))]
    acc = _business(request)
    own = {s["site_id"] for s in acc.get("sites", [])}
    rp = [s for s in BP.SITES if s != BP.HOME_SITE]
    return dict(username=f"account:{acc['account_id']}", role="commercial", owned=[s for s in rp if s in own]), rp


def _ret(out: dict, **extra) -> dict:
    out = dict(out, **extra)
    out.setdefault("run_id", None)
    out.setdefault("provenance", {})
    return _clean(out)


@router.post("/business/login")
def business_login(body: dict = Body(...)):
    """With a password: any active platform user (PBKDF2-checked, platform/security.py). Without one: the demo persona
    switch, which works only for users flagged demo (mall281 ... mall290 and admin)."""
    from ..platform import security as SEC
    from ..s300 import business_actions as BA
    name, pw = str(body.get("username", "")), body.get("password")
    try:
        tok = SEC.login(BA.db(), name, str(pw)) if pw not in (None, "") else SEC.demo_login(BA.db(), name)
    except SEC.AccessDenied as e:
        raise HTTPException(401 if pw not in (None, "") else 403, str(e))
    u = SEC.user_for_token(BA.db(), tok)
    note = "password session (8 h)" if pw not in (None, "") else "demo session (8 h); not production authentication"
    return dict(token=tok, user=u, run_id=None, provenance=dict(note=note))


@router.get("/business/session")
def business_session(request: Request):
    u, sites = _visible(request)
    return _ret(dict(user={k: u.get(k) for k in ("username", "role", "customer_id")}, sites=sites,
                     provenance=dict(note="roles from suryasetu/platform/security.py")))


@router.get("/business/impact")
def business_impact(request: Request):
    """Slide 9 told by the prototype: one transformer, the pilot and the national scale (aggregated, no customer data)."""
    from ..s300 import business_ops as BO
    _visible(request)
    return _ret(BO.grid_impact())


@router.get("/business/malls")
def business_malls(request: Request):
    from ..s300 import business_plan as BP
    u, sites = _visible(request)
    return _ret(dict(sites=sites, owned=u.get("owned", sites), all_malls=list(BP.MALLS), tariff_id=BP.TARIFF_ID, banner=BP.BANNER, role=u["role"],
                     kinds={s: BP.kind(s) for s in sites}, tariffs={s: BP.tariff_id(s) for s in sites},
                     note=("Surya300 sites (SYNTHETIC) billed under the MERC TPC-D FY2025-26 order (REAL_PUBLIC): malls HT II "
                           "Commercial, home SITE-035 LT I (B) Residential, plant SITE-300 HT I Industry")),
                provenance=dict(sites="SYNTHETIC", tariff="REAL_PUBLIC"))


@router.get("/business/plan")
def business_plan(request: Request, site_id: str = "SITE-281", date: str = "2026-03-20", contract: str = "sized",
                  objective: str = "full", md_target: float | None = None):
    from ..s300 import business_plan as BP
    _biz(request, site_id, own=False)
    with _LOCK:
        return _do(lambda: BP.plan_day(site_id, date, contract, objective, md_target))


@router.get("/business/compare")
def business_compare(request: Request, site_id: str = "SITE-281", date: str = "2026-03-20", contract: str = "sized"):
    from ..s300 import business_plan as BP
    _biz(request, site_id, own=False)
    with _LOCK:
        out = _do(lambda: BP.compare_day(site_id, date, contract))
    out.setdefault("run_id", None)
    out.setdefault("provenance", dict(site="SYNTHETIC", tariff="REAL_PUBLIC"))
    return out


@router.post("/business/replan")
def business_replan(request: Request, site_id: str = "SITE-281", from_ts: str = "2026-03-20T13:00", contract: str = "sized"):
    from ..s300 import business_plan as BP
    _biz(request, site_id, "site:read", own=False)                    # computes a plan; changes nothing
    with _LOCK:
        return _do(lambda: BP.replan_day(site_id, from_ts, BP.plan_day(site_id, from_ts[:10], contract), contract))


@router.get("/business/bill-check")
def business_bill_check(request: Request, site_id: str = "SITE-281", month: str | None = None):
    from ..s300 import business_ops as BO
    _biz(request, site_id)
    with _LOCK:
        return _ret(_do(lambda: BO.bill_check(site_id, month)))


@router.get("/business/tomorrow")
def business_tomorrow(request: Request, site_id: str = "SITE-281", date: str = "2026-03-20"):
    from ..s300 import business_ops as BO
    _biz(request, site_id)
    with _LOCK:
        return _ret(_do(lambda: BO.tomorrow(site_id, date)))


@router.get("/business/approvals")
def business_approvals(request: Request, site_id: str = "SITE-281", date: str = "2026-03-20"):
    from ..s300 import business_actions as BA, business_ops as BO
    u = _biz(request, site_id, "rec:read" if _token(request) else "site:read")
    with _LOCK:
        t = _do(lambda: BO.tomorrow(site_id, date))
        recs = _do(lambda: BA.sync(site_id, date))
        return _ret(dict(site_id=site_id, date=date, recommendations=recs, rules=_clean(BA.rules(site_id)),
                         commands=_clean(BA.commands(site_id, 20)), can_decide=u["role"] != "admin",
                         expected_saving_inr=t["expected_saving_inr"], banner=t["banner"]),
                    run_id=t["run_id"], provenance=dict(approvals="platform/automation.py (one approval service)",
                                                        plan=t["provenance"]))


@router.post("/business/approvals/{rid}/decision")
def business_decide(request: Request, rid: str, site_id: str = "SITE-281", body: dict = Body(default={})):
    from ..s300 import business_actions as BA
    u = _biz(request, site_id, "rec:decide")
    with _LOCK:
        out = _do(lambda: BA.decide(u, site_id, rid, str(body.get("decision", "")), str(body.get("note", ""))[:200]))
    return _ret(out, run_id=rid, provenance=dict(decision=f"by {u['username']} ({u['role']})"))


@router.post("/business/approvals/{rid}/modify")
def business_modify(request: Request, rid: str, site_id: str = "SITE-281", body: dict = Body(default={})):
    from ..s300 import business_actions as BA
    u = _biz(request, site_id, "rec:decide")
    f = lambda k: None if body.get(k) in (None, "") else float(body[k])  # noqa: E731
    with _LOCK:
        out = _do(lambda: BA.modify(u, site_id, rid, f("start_h"), f("end_h"), f("max_kw")))
    return _ret(out, run_id=out.get("id"), provenance=dict(note=out.get("note")))


@router.post("/business/permissions")
def business_permission(request: Request, site_id: str = "SITE-281", body: dict = Body(default={})):
    from ..s300 import business_actions as BA
    from ..platform import automation as AU
    u = _biz(request, site_id, "automation:configure")
    try:
        with _LOCK:
            r = BA.standing(u, site_id, str(body.get("asset_id", "")), float(body.get("start_h", 0)), float(body.get("end_h", 24)),
                            float(body.get("max_runtime_min", 240)), None if body.get("max_kw") in (None, "") else float(body["max_kw"]),
                            int(body.get("days_valid", 30)))
    except AU.Gate as g:
        raise HTTPException(422, str(g))
    except (TypeError, ValueError) as e:
        raise HTTPException(422, str(e))
    return _ret(dict(rule=_clean(r)), run_id=r["id"], provenance=dict(rule=r["json"]["text"]))


@router.delete("/business/permissions/{rule_id}")
def business_revoke(request: Request, rule_id: str, site_id: str = "SITE-281"):
    from ..s300 import business_actions as BA
    u = _biz(request, site_id, "automation:configure")
    with _LOCK:
        return _ret(_do(lambda: BA.revoke(u, site_id, rule_id)), run_id=rule_id)


@router.post("/business/dispatch")
def business_dispatch(request: Request, site_id: str = "SITE-281", date: str = "2026-03-20"):
    from ..s300 import business_actions as BA
    u = _biz(request, site_id, "automation:simulate")
    with _LOCK:
        return _ret(_do(lambda: BA.dispatch(u, site_id, date)))


@router.post("/business/stop")
def business_stop(request: Request, site_id: str = "SITE-281", clear: bool = False):
    from ..s300 import business_actions as BA
    u = _biz(request, site_id, "automation:override")
    with _LOCK:
        return _ret(_do(lambda: BA.emergency_stop(u, site_id, clear)), provenance=dict(execution="SIMULATED_EXECUTION"))


_CHART_KEY = __import__("secrets").token_bytes(32)          # per process: chart links expire with the server


def _chart_sig(run_id: str, name: str) -> str:
    import hashlib
    import hmac
    return hmac.new(_CHART_KEY, f"{run_id}/{name}".encode(), hashlib.sha256).hexdigest()[:32]


@router.get("/business/savings")
def business_savings(request: Request, site_id: str = "SITE-281"):
    from ..s300 import business_ops as BO
    _biz(request, site_id, "economics:read")
    out = _do(lambda: BO.savings(site_id))
    # an <img> cannot send the bearer token: the charts of a run are served only on links signed for this caller
    out["charts"] = [f"{u}?sig={_chart_sig(out['run_id'], u.rsplit('/', 1)[-1])}" for u in out.get("charts", [])]
    return _ret(out)


@router.get("/business/backtest/{run_id}/charts/{name}")
def business_chart(run_id: str, name: str, sig: str = ""):
    import hmac
    from fastapi.responses import FileResponse
    from ..s300 import business_ops as BO
    if not hmac.compare_digest(sig, _chart_sig(run_id, name)):
        raise HTTPException(403, "chart links come from /business/savings")
    try:
        return FileResponse(BO.chart_file(run_id, name), media_type="image/png")
    except FileNotFoundError:
        raise HTTPException(404, "not found")


@router.get("/business/provenance")
def business_provenance(request: Request, site_id: str = "SITE-281"):
    from ..s300 import business_ops as BO
    _biz(request, site_id)
    return _ret(_do(lambda: BO.real_vs_simulated(site_id)))


@router.get("/business/devices")
def business_devices(request: Request, site_id: str = "SITE-281", limit: int = 80):
    from ..s300 import business_actions as BA
    _biz(request, site_id)
    try:
        from ..integrations import bridge
        dev = bridge.default()
        status = dev.status()
        log = dev.log_tail(limit)
    except ImportError:
        status, log = dict(mode="SIMULATED", adapters=[]), []
    return _ret(dict(site_id=site_id, devices=status, log=log, commands=_clean(BA.commands(site_id, 20))),
                run_id=status.get("run_id"), provenance=dict(execution="SIMULATED_EXECUTION",
                                                             protocols="Modbus TCP and OCPP 1.6J against local simulators"))


@router.get("/business/audit")
def business_audit(request: Request, site_id: str = "SITE-281"):
    from ..s300 import business_actions as BA
    u = _biz(request, site_id)
    return _ret(dict(site_id=site_id, entries=_clean(BA.audit(site_id))), provenance=dict(viewer=u["role"]))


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
