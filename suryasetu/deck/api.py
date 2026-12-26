"""The SuryaSetu Grid API: /api/deck/*  (plugged into suryasetu/v3/server.py by two registration lines).

Read views of the deck runs (A1-A5, C1, C2, C4, E1) are open like the other demonstration pages. The DISCOM console
and work orders need a DISCOM persona; the household view needs the household itself (platform/security.py roles,
unchanged). Personas are demo users created at run time in the platform database the Business personas use:

    discom4417   role discom   DISCOM sub-division engineer (console, business case, DER-group API)
    lineman4417  role discom   field crew (work orders)
    meena4417    role residential   Meena's home on DT #4417 (household view, consent, override, chat)

C3 · DER-group API (/api/deck/der/*, tag "DER groups"), described by its own OpenAPI document
(GET /api/deck/der/openapi.json, written to docs/deck/der_openapi.json by `derms_client`). An "ADMS/DERMS client" can
list flexibility groups, read their available flexibility and request a simulated dispatch. Schneider Electric
product names in the deck indicate integration targets for deployment; no partnership is implied.
"""
from __future__ import annotations

import functools
import threading
import time
import uuid

import numpy as np
import pandas as pd
from fastapi import APIRouter, Body, FastAPI, HTTPException, Request

from . import common as C

router = APIRouter(prefix="/api/deck", tags=["SuryaSetu Grid"])
der = APIRouter(prefix="/der", tags=["DER groups"])
PERSONAS = {"discom4417": ("discom", "Rahul, DISCOM sub-division engineer"), "lineman4417": ("discom", "Lineman, field crew"),
            "meena4417": ("residential", "Meena, household on DT #4417")}
DISCOM_ORG = "org-deck-discom"
RUNS = dict(a1="BT-DT4417", a2="NB", a3="EV-DT4417", a4="BS", a5="BF", c1="MDMS", c2="OADR", c4="EDGE", d1="HH")
BIG = ("log", "timeline", "series", "days", "gaps", "meter_faults")
_LOCK = threading.RLock()
_CHAT: dict = {}
_DISPATCH: dict = {}


def _clean(x):
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(x) else float(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def _db():
    from ..s300 import business_actions as BA
    return BA.db()


def ensure_personas(d=None) -> None:
    from ..platform import security as SEC
    from . import household as H
    import secrets
    d = d or _db()
    with _LOCK:
        H.ensure_persona(d)
        if d.get("organisations", DISCOM_ORG) is None:
            d.insert("organisations", dict(id=DISCOM_ORG, name="DISCOM serving DT #4417 (demo)", kind="discom"))
        for name, (role, _) in PERSONAS.items():
            if role == "discom" and d.one("SELECT id FROM users WHERE username = ?", (name,)) is None:
                SEC.create_user(d, name, secrets.token_hex(16), "discom", org_id=DISCOM_ORG, demo=True)


def _token(request: Request):
    h = request.headers.get("Authorization", "")
    return h[7:].strip() if h.lower().startswith("bearer ") else request.headers.get("X-SuryaSetu-Token")


def _user(request: Request, perm: str) -> dict:
    from ..platform import security as SEC
    d = _db()
    try:
        u = SEC.user_for_token(d, _token(request))
        SEC.require(u, perm, d, "deck")
    except SEC.AccessDenied as e:
        raise HTTPException(401 if "signed in" in str(e) or "expired" in str(e) else 403, str(e))
    return u


def _guard(fn):
    try:
        return _clean(fn())
    except FileNotFoundError as e:
        raise HTTPException(503, f"not computed yet: {e}")


def _latest(key: str) -> dict:
    f = C.latest(RUNS[key])
    if f is None:
        raise FileNotFoundError(f"{key}: run its module first")
    return C.jload(f / "statement.json")


# ---------------------------------------------------------------------------------------------- open views
@router.get("/status")
def status():
    out = {}
    for k, p in RUNS.items():
        f = C.latest(p)
        out[k] = None if f is None else dict(run_id=f.name, generated=C.jload(f / "statement.json").get("generated"))
    return dict(runs=out, banner=C.BANNER, labels=C.LABELS, register="data/catalogue/ASSUMPTIONS_REGISTER_DECK.csv",
                rule="per transformer and per pilot cluster only")


@router.get("/run/{key}")
def run(key: str, full: bool = False):
    if key not in RUNS:
        raise HTTPException(404, f"unknown run {key}; one of {sorted(RUNS)}")
    st = _guard(lambda: _latest(key))
    return st if full else {k: v for k, v in st.items() if k not in BIG}


@router.get("/a1/day")
def a1_day(date: str = ""):
    def go():
        f = C.latest(RUNS["a1"])
        if f is None:
            raise FileNotFoundError("a1")
        daily = pd.read_csv(f / "daily.csv")
        se = np.load(f / "series.npz")
        i = int(daily.index[daily.date == date][0]) if date and (daily.date == date).any() else int(daily[daily.event].evening_peak_usual_kw.idxmax())
        return dict(date=str(daily.date[i]), event=bool(daily.event[i]), usual_kw=se["usual"][i].round(1).tolist(),
                    metered_kw=se["metered"][i].round(1).tolist(), forecast_loading=float(daily.forecast_loading[i]),
                    days=daily[["date", "event", "evening_peak_usual_kw", "evening_peak_metered_kw"]].round(1).to_dict(orient="records"))
    return _guard(go)


@router.get("/a3/ocpp")
def a3_ocpp(share: int = 15):
    st = _guard(lambda: _latest("a3"))
    o = next((x for x in st["ocpp"] if x["share_pct"] == share), None)
    if o is None:
        raise HTTPException(404, "share must be 5, 15 or 30")
    return o


@router.get("/relay")
def relay():
    from . import relay_sim as RS
    return _guard(lambda: {k: v for k, v in RS.scenario().items()})


@router.get("/register")
def register():
    return dict(rows=C.assumptions(), file="data/catalogue/ASSUMPTIONS_REGISTER_DECK.csv")


# ---------------------------------------------------------------------------------------------- personas
@router.post("/login")
def login(body: dict = Body(...)):
    from ..platform import security as SEC
    name = str(body.get("username", ""))
    if name not in PERSONAS:
        raise HTTPException(403, f"deck personas: {sorted(PERSONAS)}")
    d = _db()
    ensure_personas(d)
    tok = SEC.demo_login(d, name)
    return dict(token=tok, user=SEC.user_for_token(d, tok), persona=PERSONAS[name][1],
                note="demo session (8 h); not production authentication")


# ---------------------------------------------------------------------------------------------- B: DISCOM
@functools.lru_cache(maxsize=4)
def _console(date: str):
    from . import discom as D
    return D.console(date or None)


@router.get("/discom/console")
def discom_console(request: Request, date: str = ""):
    _user(request, "network:read")
    return _guard(lambda: _console(date))


@router.get("/discom/workorders")
def discom_workorders(request: Request, date: str = ""):
    _user(request, "network:read")
    from . import discom as D
    return _guard(lambda: D.work_orders(date or None))


@functools.lru_cache(maxsize=1)
def _case():
    from . import discom as D
    return D.business_case()


@router.get("/discom/business-case")
def discom_business_case(request: Request):
    _user(request, "economics:discom")
    return _guard(_case)


# ---------------------------------------------------------------------------------------------- D: household
def _household_call(request: Request, fn):
    from ..platform import security as SEC
    try:
        return _guard(lambda: fn(_token(request)))
    except SEC.AccessDenied as e:
        raise HTTPException(401 if "signed in" in str(e) or "expired" in str(e) else 403, str(e))


@router.get("/household")
def household(request: Request):
    from . import household as H
    return _household_call(request, H.view)


@router.post("/household/override")
def household_override(request: Request, body: dict = Body(default={})):
    from . import household as H
    return _household_call(request, lambda t: H.override(t, int(body.get("minutes", H.OVERRIDE_MIN))))


@router.post("/household/consent")
def household_consent(request: Request, body: dict = Body(...)):
    from . import household as H

    def go(t):
        u = H.authorise(t, "consent:manage")
        scope = str(body.get("scope", ""))
        if scope not in H.SCOPES:
            raise HTTPException(422, f"scope: one of {sorted(H.SCOPES)}")
        return H.set_consent(scope, bool(body.get("granted")), u["username"])
    return _household_call(request, go)


@router.get("/chat")
def chat(request: Request):
    from . import chat_sim as CS, household as H
    def go(t):
        H.authorise(t)
        return CS.demo()
    return _household_call(request, go)


@router.post("/chat/send")
def chat_send(request: Request, body: dict = Body(...)):
    from . import chat_sim as CS, household as H

    def go(t):
        H.authorise(t)
        ch, lang = str(body.get("channel", "whatsapp")), str(body.get("lang", "hi"))
        key = (t, ch, lang)
        with _LOCK:
            if key not in _CHAT or body.get("reset"):
                _CHAT[key] = CS.Session(H.view(t), ch, lang)
            return _CHAT[key].send(str(body.get("text", "")))
    return _household_call(request, go)


# ---------------------------------------------------------------------------------------------- C3: DER groups
def groups() -> list[dict]:
    """Flexibility groups the deck runs can stand behind, with 24 hourly P50 kW available (event-day profile)."""
    out = []
    f1 = C.latest(RUNS["a1"])
    if f1:
        st = C.jload(f1 / "statement.json")
        daily = pd.read_csv(f1 / "daily.csv")
        se = np.load(f1 / "series.npz")
        ev = daily.event.to_numpy(bool)
        flex = np.clip(se["usual"][ev] - se["metered"][ev], 0, None).reshape(int(ev.sum()), 24, 4).mean(axis=2)
        pv = st["transformer"]["provenance"]
        out.append(dict(id="DT4417-HOMES", kind="residential flexibility", transformer="DT #4417", run_id=st["run_id"],
                        members=dict(homes=st["transformer"]["homes"], ac=pv["ac_controllers"], pumps=pv["pump_relays"], ev=pv["ev_homes"]),
                        available_kw_p50=np.median(flex, axis=0).round(2).tolist(), available_kw_p10=np.quantile(flex, 0.1, axis=0).round(2).tolist(),
                        verified=False, label="SIMULATED_EXECUTION (A1 event days); M&V does not verify the reduction"))
    f3 = C.latest(RUNS["a3"])
    if f3:
        st = C.jload(f3 / "statement.json")
        o = next(x for x in st["ocpp"] if x["share_pct"] == 15)
        d = np.clip(np.asarray(o["series"]["unc"]) - np.asarray(o["series"]["readback"]), 0, None).reshape(24, 4).mean(axis=1)
        out.append(dict(id="DT4417-EV", kind="EV charging (OCPP 1.6J)", transformer="DT #4417", run_id=st["run_id"],
                        members=dict(charge_points=o["charge_points"]), available_kw_p50=d.round(2).tolist(), available_kw_p10=(0.5 * d).round(2).tolist(),
                        verified=False, label="SYNTHETIC EVs · SIMULATED_EXECUTION (one day, 15 % share)"))
    f2 = C.latest(RUNS["a2"])
    if f2:
        st = C.jload(f2 / "statement.json")
        for p in st["placement"]:
            if p["kind"] != "Mall":
                continue
            out.append(dict(id=f"{p['bank_id']}-{p['site_id']}", kind="commercial site", transformer=p["bank_id"], run_id=st["run_id"],
                            members=dict(sites=1), available_kw_p50=None, available_kw_p10=None, verified=False,
                            note="held on its usual schedule on most package days by the no-new-peak rule (A2)",
                            label="SYNTHETIC site · SIMULATED_EXECUTION"))
    return out


def _derms(request: Request, perm: str) -> dict:
    return _user(request, perm)


@der.get("/groups", summary="List DER flexibility groups")
def der_groups(request: Request):
    _derms(request, "aggregate:read")
    return _guard(lambda: dict(groups=[{k: v for k, v in g.items() if not k.startswith("available")} for g in groups()],
                               footnote="Schneider Electric product names indicate integration targets for deployment; no partnership is implied."))


@der.get("/groups/{gid}", summary="One group with its hourly available flexibility")
def der_group(request: Request, gid: str):
    _derms(request, "aggregate:read")
    g = next((x for x in _guard(groups) if x["id"] == gid), None)
    if g is None:
        raise HTTPException(404, f"no group {gid}")
    return g


@der.post("/groups/{gid}/dispatch", summary="Request a simulated dispatch from a group")
def der_dispatch(request: Request, gid: str, body: dict = Body(..., examples=[{"start_hour": 19, "end_hour": 22, "kw": 15.0}])):
    u = _derms(request, "event:manage")
    g = next((x for x in _guard(groups) if x["id"] == gid), None)
    if g is None:
        raise HTTPException(404, f"no group {gid}")
    try:
        h0, h1, kw = int(body["start_hour"]), int(body["end_hour"]), float(body["kw"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(422, "start_hour, end_hour (0-24) and kw are required")
    if not (0 <= h0 < h1 <= 24) or kw <= 0:
        raise HTTPException(422, "0 <= start_hour < end_hour <= 24 and kw > 0")
    avail = g.get("available_kw_p10")
    if avail is None:
        acc, status = [0.0] * (h1 - h0), "REJECTED: no flexibility the deck runs can stand behind"
    else:
        acc = [round(min(kw, a), 2) for a in avail[h0:h1]]
        status = "ACCEPTED" if min(acc) >= kw - 1e-6 else ("PARTIAL" if max(acc) > 0 else "REJECTED")
    did = f"DSP-{uuid.uuid4().hex[:10].upper()}"
    rec = dict(id=did, group=gid, requested_kw=kw, start_hour=h0, end_hour=h1, accepted_kw=acc, status=status,
               basis="P10 of the group's available kW (A1/A3 runs)", requested_by=u["username"], at=time.strftime("%Y-%m-%dT%H:%M:%S"),
               label="SIMULATED_EXECUTION: nothing was dispatched; delivery would be verified by M&V after the event")
    with _LOCK:
        _DISPATCH[did] = rec
    _db().audit(u["username"], "event:manage", gid, "ok", dispatch=did, simulated=True)
    return rec


@der.get("/dispatches/{did}", summary="Status of a dispatch request")
def der_dispatch_status(request: Request, did: str):
    _derms(request, "aggregate:read")
    if did not in _DISPATCH:
        raise HTTPException(404, f"no dispatch {did}")
    return _DISPATCH[did]


def openapi_spec() -> dict:
    """The DER-group API's own OpenAPI document (only the /api/deck/der routes)."""
    a = FastAPI(title="SuryaSetu DER-group API", version="1.0",
                description="Flexibility groups behind distribution transformers, for an ADMS/DERMS client. Simulated execution; "
                            "Schneider Electric product names indicate integration targets for deployment; no partnership is implied.")
    a.include_router(der, prefix="/api/deck")
    return a.openapi()


@der.get("/openapi.json", include_in_schema=False)
def der_openapi():
    return openapi_spec()


router.include_router(der)
