"""
SuryaSetu platform application: JSON API + persona web interface (web/platform/).

    python -m suryasetu.platform.app             # http://127.0.0.1:8096   (SURYASETU_PLATFORM_PORT to change)

Demo environment: persona switching via /api/auth/demo-login works only for accounts flagged demo=1 and only when
SURYASETU_DEMO is not "0". Every simulated function is labelled SIMULATED in its response; no endpoint sends a
command to a physical device.
"""
from __future__ import annotations

import io
import json
import os
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import Body, Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from . import assets as AS
from . import balance as BAL
from . import integrations as IN
from . import scenarios as SN
from . import ami as AMI
from . import network as NW
from . import pricing as PRC
from . import provenance as PV
from . import service as SV
from . import studio as STU
from . import triggers as TR
from .automation import Automation, Gate, SimulatedDevice
from .db import DB, ROOT, new_id
from .quality import check
from .security import (CUSTOMER_ROLES, PERMISSIONS, AccessDenied, ValidationError, demo_login, discom_scope,
                       has_consent, login, logout, num, pseudonym, require, set_consent, site_access, text,
                       user_for_token)

WEB = ROOT / "web" / "platform"
DB_PATH = Path(os.environ.get("SURYASETU_PLATFORM_DB", ROOT / "var" / "platform.db"))
DEMO = os.environ.get("SURYASETU_DEMO", "1") != "0"
PUBLIC_SAFE = os.environ.get("SURYASETU_PUBLIC_SAFE") == "1"
_lock = threading.Lock()
_db: DB | None = None
DEVICE = SimulatedDevice()            # one simulated device bus for the process (faults can be injected by admin)


def get_db() -> DB:
    global _db
    with _lock:
        if _db is None:
            _db = ensure_db(DB_PATH)
            NW.seed_feeder2(_db)                       # V2: feeder F-2 (idempotent)
        return _db


def ensure_db(path: Path) -> DB:
    if path.exists():
        return DB(path)
    from .demo import LOCAL, build_platform_db
    det = LOCAL / "demo_households.json"
    s = SV.demo_summary()
    if s is None:
        raise RuntimeError("results/platform/demo_summary.json missing: run python -m suryasetu.platform.demo")
    if det.exists():
        return build_platform_db(s, json.loads(det.read_text(encoding="utf-8")), path)
    # public copy without household-level data: rebuild from the published aggregates
    from .seed import seed_showcase
    from .demo import seed_core
    db = DB(path)
    ids = seed_core(db)
    db.set_setting("demo_day", s["scenario"]["demo_day"])
    seed_showcase(db, ids, s["scenario"]["demo_day"])
    db.set_setting("household_detail", "not available in this copy (aggregates only)")
    db.set_setting("demo_built", s.get("generated", "unknown") + " (rebuilt from published aggregates)")
    return db


app = FastAPI(title="SuryaSetu platform", version="1.0-demonstrator")


@app.exception_handler(AccessDenied)
def _denied(_, e):
    return JSONResponse(status_code=403, content=dict(error=str(e)))


@app.exception_handler(ValidationError)
def _invalid(_, e):
    return JSONResponse(status_code=422, content=dict(error=str(e)))


@app.exception_handler(Gate)
def _gate(_, e):
    return JSONResponse(status_code=409, content=dict(error=str(e), step=e.step))


def user(authorization: str | None = Header(None)) -> dict:
    tok = authorization.split(" ", 1)[1] if authorization and authorization.startswith("Bearer ") else None
    return user_for_token(get_db(), tok)


def _j(x):
    return json.loads(json.dumps(x, default=lambda o: o.tolist() if hasattr(o, "tolist") else float(o)))


# ---------------------------------------------------------------------------------------------- web
@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/demo-studio")
def demo_studio_page():
    return FileResponse(WEB / "studio.html")


@app.get("/static/{name}")
def static(name: str):
    p = (WEB / name).resolve()
    if WEB.resolve() not in p.parents or not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


# ---------------------------------------------------------------------------------------------- auth
@app.get("/api/demo/personas")
def personas():
    if not DEMO:
        raise HTTPException(404)
    db = get_db()
    rows = db.query("SELECT u.username, u.role, c.display_name FROM users u LEFT JOIN customers c ON c.id = "
                    "u.customer_id WHERE u.demo = 1 ORDER BY u.role")
    return dict(personas=rows, note="DEMO ENVIRONMENT: persona switching, no passwords shared")


@app.post("/api/auth/demo-login")
def auth_demo(body: dict = Body(...)):
    if not DEMO:
        raise HTTPException(404)
    return dict(token=demo_login(get_db(), text(body.get("username"), 40, "username")))


@app.post("/api/auth/login")
def auth_login(body: dict = Body(...)):
    return dict(token=login(get_db(), text(body.get("username"), 40, "username"), str(body.get("password", ""))))


@app.post("/api/auth/logout")
def auth_logout(authorization: str | None = Header(None)):
    if authorization and authorization.startswith("Bearer "):
        logout(get_db(), authorization.split(" ", 1)[1])
    return dict(ok=True)


@app.get("/api/me")
def me(u=Depends(user)):
    db = get_db()
    c = db.get("customers", u["customer_id"]) if u["customer_id"] else None
    return dict(user=u, customer=c, permissions=sorted(PERMISSIONS[u["role"]]), demo_day=db.setting("demo_day"),
                public_safe=PUBLIC_SAFE)


# ---------------------------------------------------------------------------------------------- customer: sites
@app.get("/api/sites")
def sites(u=Depends(user)):
    require(u, "site:read")
    return dict(sites=get_db().query("SELECT * FROM sites WHERE customer_id = ?", (u["customer_id"],)))


@app.post("/api/sites")
def create_site(body: dict = Body(...), u=Depends(user)):
    require(u, "site:write")
    db = get_db()
    sid = new_id("sit")
    pv = body.get("pv") or {}
    solar = body.get("solar_status", "none")
    if solar not in ("none", "existing", "planned"):
        raise ValidationError("solar_status must be none, existing or planned")
    row = dict(id=sid, customer_id=u["customer_id"], name=text(body.get("name"), 80, "name"),
               subtype=text(body.get("subtype", u["role"]), 40, "subtype"), state=text(body.get("state", "UP"), 4,
                                                                                         "state"),
               discom_area=body.get("discom_area", "Demo Sub-division 3"), lat=num(body.get("lat", 27.49), -90, 90),
               lon=num(body.get("lon", 77.67), -180, 180), transformer_id=None,
               connection_kw=num(body.get("connection_kw", 5), 0.1, 100000, "connection_kw"),
               contract_demand_kva=num(body["contract_demand_kva"], 1, 100000) if body.get("contract_demand_kva") else None,
               smart_meter=int(bool(body.get("smart_meter", True))), solar_status=solar,
               json=dict(pv=dict(kwp=num(pv.get("kwp", 0), 0, 100000, "kWp"), tilt=num(pv.get("tilt", 20), 0, 90),
                                 azimuth=num(pv.get("azimuth", 180), 0, 360), lat=num(body.get("lat", 27.49), -90, 90),
                                 lon=num(body.get("lon", 77.67), -180, 180),
                                 inverter=str(pv.get("inverter", ""))[:60]),
                         onboarding=dict(battery=bool(body.get("battery")), preferences=body.get("preferences"),
                                         consumer_category=body.get("consumer_category"))))
    db.insert("sites", row)
    db.insert("meters", dict(id=f"mtr_{sid}", site_id=sid, transformer_id=None, meter_no=str(body.get("meter_no", ""))[:30],
                             kind="consumer", interval_min=15, import_export=int(solar == "existing"),
                             protocol="DLMS/COSEM (MOCK adapter)", connector_id=None))
    db.audit(u["username"], "site_registered", sid, "ok", role=u["role"])
    return dict(site=db.get("sites", sid))


@app.get("/api/sites/{sid}")
def site(sid: str, u=Depends(user)):
    db = get_db()
    s = site_access(db, u, sid)
    a = db.query("SELECT * FROM assets WHERE site_id = ?", (sid,))
    c = db.query("SELECT * FROM connectors WHERE site_id = ?", (sid,))
    cust = db.get("customers", s["customer_id"])
    n = db.one("SELECT COUNT(*) AS n FROM measurements WHERE site_id = ?", (sid,))["n"]
    return dict(site=s, assets=a, connectors=c, tariff=BAL.tariff(cust["tariff_id"]), measurements=n)


@app.get("/api/catalogue/{segment}")
def catalogue(segment: str, u=Depends(user)):
    if segment not in CUSTOMER_ROLES:
        raise ValidationError("segment")
    return dict(catalogue=AS.catalogue_for(segment), controllers=sorted(__import__(
        "suryasetu.platform.automation", fromlist=["SUPPORTED"]).SUPPORTED))


@app.post("/api/sites/{sid}/assets")
def add_asset(sid: str, body: dict = Body(...), u=Depends(user)):
    db = get_db()
    site_access(db, u, sid, "asset:write")
    kind = body.get("kind")
    if kind not in AS.CATALOGUE or u["role"] not in AS.CATALOGUE[kind]["segments"]:
        raise ValidationError(f"equipment type {kind!r} is not available for {u['role']} sites")
    fields = {k: num(v, -1e6, 1e6, k) for k, v in (body.get("fields") or {}).items() if v not in (None, "")}
    v, cls = AS.field_values(kind, fields)
    AS.device_model(kind, v)                              # validates the parameters build a model
    t = AS.CATALOGUE[kind]
    ctl = body.get("controller") or None
    aid = new_id("ast")
    db.insert("assets", dict(id=aid, site_id=sid, kind=kind, name=text(body.get("name") or t["label"], 60, "name"),
                             params=dict(template=kind, values=v, data_class=cls), critical=int(t["critical"]),
                             controllable=int(t["controllable"] and not t["critical"]),
                             controller=None if t["critical"] else ctl, data_class="USER_ENTERED", status="active"))
    if ctl and not t["critical"]:
        db.insert("connectors", dict(id=new_id("con"), kind=ctl, site_id=sid, transformer_id=None, mode="mock",
                                     status="online", last_seen=time.time(), json=dict(label="MOCK adapter")))
    db.audit(u["username"], "asset_registered", aid, "ok", kind=kind)
    return dict(asset=db.get("assets", aid), note="critical equipment is registered but never controlled"
                if t["critical"] else None)


@app.post("/api/assets/{aid}/status")
def asset_status(aid: str, body: dict = Body(...), u=Depends(user)):
    db = get_db()
    a = db.get("assets", aid)
    if not a:
        raise HTTPException(404)
    site_access(db, u, a["site_id"], "asset:write")
    st = body.get("status")
    if st not in ("active", "unavailable", "removed"):
        raise ValidationError("status")
    db.update("assets", "id", aid, status=st)
    db.audit(u["username"], "asset_status", aid, "ok", status=st)
    return dict(asset=db.get("assets", aid))


@app.post("/api/sites/{sid}/import")
def import_data(sid: str, body: dict = Body(...), u=Depends(user)):
    """CSV text with columns ts,value. unit kW|W|kWh|Wh; cumulative for register readings."""
    db = get_db()
    site_access(db, u, sid, "data:import")
    raw = body.get("csv", "")
    if not isinstance(raw, str) or len(raw) > 5_000_000:
        raise ValidationError("csv text up to 5 MB")
    try:
        df = pd.read_csv(io.StringIO(raw))
    except Exception as e:
        raise ValidationError(f"unreadable CSV: {e}")
    cols = {c.lower().strip(): c for c in df.columns}
    if "ts" not in cols or "value" not in cols:
        raise ValidationError("CSV needs columns ts,value")
    df = df.rename(columns={cols["ts"]: "ts", cols["value"]: "value"})
    unit = body.get("unit", "kW")
    q = check(df[["ts", "value"]], quantity="consumption_kw", unit=unit, cumulative=bool(body.get("cumulative")),
              max_kw=float(db.get("sites", sid)["connection_kw"] or 100) * 2)
    rep, ser = q["report"], q["series"]
    if not rep["usable"]:
        db.audit(u["username"], "data_import", sid, "rejected", completeness=rep["completeness_pct"])
        return dict(stored=0, report=rep, note="less than 90 % usable intervals: not stored")
    db.execute("DELETE FROM measurements WHERE site_id = ? AND quantity = 'consumption_kw'", (sid,))
    rows = [dict(site_id=sid, asset_id=None, meter_id=f"mtr_{sid}", ts=pd.Timestamp(t).tz_localize(None).isoformat()
                 if pd.Timestamp(t).tzinfo else pd.Timestamp(t).isoformat(), tz="Asia/Kolkata",
                 quantity="consumption_kw", unit="kW", value=None if not np.isfinite(v) else float(v),
                 source="customer upload (CSV)", quality=ql, data_class="MEASURED" if ql == "GOOD" else "ESTIMATED")
            for t, v, ql in zip(ser["ts"], ser["value"], ser["quality"]) if ql != "MISSING"]
    db.insert_many("measurements", rows)
    db.audit(u["username"], "data_import", sid, "ok", rows=len(rows))
    return dict(stored=len(rows), report=rep)


@app.get("/api/sites/{sid}/dashboard")
def dashboard(sid: str, u=Depends(user)):
    db = get_db()
    site_access(db, u, sid)
    return _j(SV.dashboard(db, sid))


@app.post("/api/sites/{sid}/plan")
def plan(sid: str, u=Depends(user)):
    db = get_db()
    site_access(db, u, sid, "forecast:run")
    return _j(SV.plan(db, sid, u["username"]))


@app.get("/api/sites/{sid}/recommendations")
def recs(sid: str, u=Depends(user)):
    db = get_db()
    site_access(db, u, sid, "rec:read")
    return dict(recommendations=db.query("SELECT * FROM recommendations WHERE site_id = ? AND status != 'expired' "
                                         "ORDER BY created_at DESC LIMIT 50", (sid,)))


@app.post("/api/recommendations/{rid}/decision")
def decide(rid: str, body: dict = Body(...), u=Depends(user)):
    db = get_db()
    r = db.get("recommendations", rid)
    if not r:
        raise HTTPException(404)
    site_access(db, u, r["site_id"], "rec:decide")
    dec = body.get("decision")
    if dec not in ("approve", "reject"):
        raise ValidationError("decision must be approve or reject")
    if r["status"] != "proposed":
        raise ValidationError(f"recommendation is {r['status']}")
    db.insert("approvals", dict(id=new_id("apr"), recommendation_id=rid, user_id=u["id"], decision=dec,
                                mode="standing" if body.get("standing") else "one_time", at=time.time(),
                                note=str(body.get("note", ""))[:200]))
    db.update("recommendations", "id", rid, status="approved" if dec == "approve" else "rejected")
    out = dict(recommendation=db.get("recommendations", rid))
    st = body.get("standing")
    if dec == "approve" and st:
        rule = Automation(db, DEVICE).create_standing(
            r["site_id"], r["asset_id"], u["username"],
            (num(st.get("from_h"), 0, 23.75, "from_h"), num(st.get("to_h"), 0.25, 24, "to_h")),
            num(st.get("max_runtime_min", 60), 15, 1440, "max_runtime_min"), st.get("conditions") or [],
            int(num(st.get("days_valid", 30), 1, 365, "days_valid")), "assisted" if st.get("assisted") else "standing")
        out["standing_permission"] = rule
    db.audit(u["username"], "recommendation_" + dec, rid, "ok")
    return out


@app.post("/api/recommendations/{rid}/modify")
def modify(rid: str, body: dict = Body(...), u=Depends(user)):
    db = get_db()
    r = db.get("recommendations", rid)
    if not r:
        raise HTTPException(404)
    site_access(db, u, r["site_id"], "rec:decide")
    if r["status"] != "proposed":
        raise ValidationError(f"recommendation is {r['status']}")
    try:
        return dict(recommendation=SV.modify_recommendation(db, rid, num(body.get("start_h"), 0, 23.75, "start_h"),
                                                            u["username"]))
    except ValueError as e:
        raise ValidationError(str(e))


@app.post("/api/recommendations/{rid}/execute")
def execute(rid: str, u=Depends(user)):
    db = get_db()
    r = db.get("recommendations", rid)
    if not r:
        raise HTTPException(404)
    site_access(db, u, r["site_id"], "automation:simulate")
    out = Automation(db, DEVICE, u["username"]).execute(r, u["username"])
    return dict(command=out, label="SIMULATED - no physical device was switched")


@app.get("/api/sites/{sid}/automation")
def automation(sid: str, u=Depends(user)):
    db = get_db()
    site_access(db, u, sid)
    Automation(db, DEVICE).expire_rules()
    return dict(rules=db.query("SELECT * FROM automation_rules WHERE site_id = ? ORDER BY created_at DESC", (sid,)),
                commands=db.query("SELECT * FROM control_commands WHERE site_id = ? ORDER BY created_at DESC LIMIT 30",
                                  (sid,)), emergency_stop=db.setting(f"estop:{sid}") == "1",
                consent_automation=has_consent(db, db.get("sites", sid)["customer_id"], "automation"))


@app.post("/api/sites/{sid}/rules")
def new_rule(sid: str, body: dict = Body(...), u=Depends(user)):
    db = get_db()
    site_access(db, u, sid, "automation:configure")
    rule = Automation(db, DEVICE).create_standing(
        sid, text(body.get("asset_id"), 40, "asset_id"), u["username"],
        (num(body.get("from_h"), 0, 23.75, "from_h"), num(body.get("to_h"), 0.25, 24, "to_h")),
        num(body.get("max_runtime_min", 60), 15, 1440, "max_runtime_min"), body.get("conditions") or [],
        int(num(body.get("days_valid", 30), 1, 365, "days_valid")), "assisted" if body.get("assisted") else "standing",
        body.get("max_power_kw"))
    return dict(rule=rule)


@app.post("/api/rules/{rule_id}/revoke")
def revoke(rule_id: str, u=Depends(user)):
    db = get_db()
    r = db.get("automation_rules", rule_id)
    if not r:
        raise HTTPException(404)
    site_access(db, u, r["site_id"], "automation:configure")
    Automation(db, DEVICE).revoke(rule_id, u["username"])
    return dict(rule=db.get("automation_rules", rule_id))


@app.post("/api/sites/{sid}/emergency-stop")
def estop(sid: str, body: dict = Body(default={}), u=Depends(user)):
    db = get_db()
    site_access(db, u, sid, "automation:override")
    a = Automation(db, DEVICE)
    if body.get("clear"):
        a.clear_emergency(u["username"], sid)
        return dict(emergency_stop=False)
    return dict(emergency_stop=True, released=a.emergency_stop(u["username"], sid))


@app.post("/api/commands/{cid}/override")
def override(cid: str, u=Depends(user)):
    db = get_db()
    c = db.get("control_commands", cid)
    if not c:
        raise HTTPException(404)
    site_access(db, u, c["site_id"], "automation:override")
    return Automation(db, DEVICE).override(cid, u["username"])


@app.post("/api/sites/{sid}/scenarios")
def scenarios(sid: str, body: dict = Body(default={}), u=Depends(user)):
    db = get_db()
    site_access(db, u, sid, "forecast:run")
    ids = body.get("ids")
    return _j(dict(scenarios=SV.scenarios(db, sid, ids)))


@app.get("/api/scenarios")
def scenario_catalogue(u=Depends(user)):
    return dict(scenarios=SN.catalogue())


@app.post("/api/sites/{sid}/economics")
def economics(sid: str, body: dict = Body(default={}), u=Depends(user)):
    db = get_db()
    site_access(db, u, sid, "economics:read")
    b = body.get("budget_rs")
    return _j(SV.investments(db, sid, num(b, 0, 1e9, "budget") if b not in (None, "") else None,
                             num(body["add_kwp"], 0, 10000) if body.get("add_kwp") not in (None, "") else None,
                             num(body["battery_kwh"], 0, 100000) if body.get("battery_kwh") not in (None, "") else None,
                             bool(body.get("pm_surya_ghar", True))))


@app.get("/api/consents")
def consents(u=Depends(user)):
    require(u, "consent:manage")
    from .security import CONSENT_PURPOSES
    db = get_db()
    return dict(consents={p: has_consent(db, u["customer_id"], p) for p in CONSENT_PURPOSES})


@app.post("/api/consents")
def set_consents(body: dict = Body(...), u=Depends(user)):
    require(u, "consent:manage")
    set_consent(get_db(), u["customer_id"], text(body.get("purpose"), 40, "purpose"), bool(body.get("granted")),
                u["username"])
    return consents(u)


# ---------------------------------------------------------------------------------------------- DISCOM
def _summary():
    s = SV.demo_summary()
    if s is None:
        raise HTTPException(503, "demonstration results missing")
    return s


@app.get("/api/discom/overview")
def discom_overview(u=Depends(user)):
    require(u, "network:read")
    db = get_db()
    s = _summary()
    org = u["org_id"] if u["role"] == "discom" else None
    units = db.query("SELECT * FROM network_units" + (" WHERE discom_id = ?" if org else ""), (org,) if org else ())
    dts = db.query("""SELECT t.*, f.name AS feeder FROM transformers t JOIN feeders f ON f.id = t.feeder_id
                      JOIN network_units nu ON nu.id = f.unit_id""" + (" WHERE nu.discom_id = ?" if org else ""),
                   (org,) if org else ())
    tv = s["transformer"]
    return _j(dict(discom=db.get("organisations", org) if org else None, units=units, transformers=[dict(
        t, status="above operating threshold" if tv["profiles"]["unmanaged"]["intervals_above_threshold"] else "ok",
        households=s["scenario"]["households"], participating=s["consumers"]["participating"],
        peak_unmanaged_kw=tv["profiles"]["unmanaged"]["peak_kw"], peak_managed_kw=tv["profiles"]["managed"]["peak_kw"])
        for t in dts], demo_day=s["scenario"]["demo_day"], labels=s["scenario"]["labels"]))


@app.get("/api/discom/transformers/{tid}")
def discom_dt(tid: str, u=Depends(user)):
    db = get_db()
    discom_scope(db, u, tid)
    s = _summary()
    return _j(dict(transformer=s["transformer"], series=s["series"], forecast=s["forecast"],
                   flexibility=s["flexibility"], strategies={k: {kk: vv for kk, vv in v.items() if kk != "net_kw"}
                                                             for k, v in s["strategies"].items()},
                   strategy_series={k: v["net_kw"] for k, v in s["strategies"].items()}, participation=s["participation"],
                   triggers=s["triggers"], failures=s["failures"], script=s["script"], mv=s["mv"]))


@app.get("/api/discom/report")
def discom_report(u=Depends(user)):
    require(u, "report:discom")
    s = _summary()
    return _j(dict(consumers=s["consumers"], discom=s["discom"], emissions=s["emissions"], mv=s["mv"],
                   recommendations=s["recommendations"], execution=s["execution"], data_quality=s["data_quality"],
                   integrity=s["integrity"], labels=s["scenario"]["labels"],
                   estimates_vs_verified=dict(
                       estimate=dict(planned_evening_reduction_kwh=s["flexibility"]["evening_kwh"]["approved_plan"]),
                       verified=dict(delivered_evening_kwh=s["flexibility"]["evening_kwh"]["delivered"],
                                     household_verified_kwh=s["mv"]["household_verified_evening_kwh"],
                                     basis="SIMULATED delivery, twin counterfactual"))))


@app.get("/api/discom/participation")
def discom_participation(u=Depends(user)):
    require(u, "aggregate:read")
    db = get_db()
    det = Path(ROOT / "var" / "demo_households.json")
    if PUBLIC_SAFE or not det.exists():
        s = _summary()
        return dict(level="aggregate only", participating=s["consumers"]["participating"],
                    households=s["scenario"]["households"])
    rows = []
    for r in json.loads(det.read_text(encoding="utf-8"))["households"]:
        cid = f"cus_h{r['home']:03d}"
        if not has_consent(db, cid, "aggregated_reporting"):
            continue
        rows.append(dict(household=pseudonym(db, cid), participating=r["participating"],
                         evening_reduction_kwh=round(r["evening_reduction_kwh"], 3), verifiable=r["verifiable"],
                         reward_rs=round(r["reward_rs"], 2)))
    return dict(level="pseudonymous, consented (no appliance activity, no names)", households=rows)


@app.get("/api/discom/events")
def events(u=Depends(user)):
    require(u, "aggregate:read")
    return dict(events=get_db().query("SELECT * FROM flex_events ORDER BY created_at DESC"))


@app.post("/api/discom/events")
def new_event(body: dict = Body(...), u=Depends(user)):
    require(u, "event:manage")
    db = get_db()
    tid = text(body.get("transformer_id", "dt_01"), 20, "transformer_id")
    discom_scope(db, u, tid)
    sb, eb = int(num(body.get("start_block"), 0, 95, "start_block")), int(num(body.get("end_block"), 1, 96, "end_block"))
    if eb <= sb:
        raise ValidationError("end must be after start")
    target = num(body.get("target_kw"), 0, 1e5, "target_kw")
    s = _summary()
    dt_row = db.get("transformers", tid)
    if tid.startswith("dt_f2_") and NW.feeder2():
        f2 = NW.feeder2()
        eid_ = dt_row["json"]["engine_id"]
        unm = np.asarray(f2["strategies"]["baseline"]["transformers"][eid_]["net_kw"])
        plan_ = np.asarray(f2["strategies"]["coordinated"]["transformers"][eid_]["net_kw"])
        basis = "coordinated feeder plan vs unmanaged (Stage 4B engine, SIMULATED)"
    else:
        unm, plan_ = np.asarray(s["series"]["unmanaged"]), np.asarray(s["series"]["planned"])
        basis = "approved flexibility in the day-ahead plan (MODELLED)"
    avail = float(np.clip(unm[sb:eb] - plan_[sb:eb], 0, None).mean()) if eb > sb else 0.0
    status = "accepted (simulated)" if avail >= target else "partially available (simulated)"
    eid = new_id("evt")
    db.insert("flex_events", dict(id=eid, transformer_id=tid, requested_by=u["username"], target_date=s["scenario"][
        "demo_day"], start_block=sb, end_block=eb, target_kw=target, status=status,
        json=dict(available_kw_mean=avail, basis=basis),
        created_at=time.time()))
    db.audit(u["username"], "flex_event_requested", eid, "ok", target_kw=target)
    xml = IN.OpenADRAdapter().event(dt_row["name"] if dt_row else "DT-01", s["scenario"]["demo_day"], sb,
                                    [target] * (eb - sb))
    return dict(event=db.get("flex_events", eid), openadr_preview=xml[:1500],
                note="informational event; dispatch needs programme qualification and authorisation")


# ---------------------------------------------------------------------------------------------- SLDC
@app.get("/api/sldc/report")
def sldc(u=Depends(user)):
    require(u, "report:sldc")
    s = _summary()
    rep = s["sldc"]
    xml = IN.OpenADRAdapter().report("DT-01", s["scenario"]["demo_day"], 72,
                                     [r["delivered_kw"] or 0.0 for r in rep["time_blocks"]][:8])
    return _j(dict(report=rep, events=get_db().query("SELECT id, target_date, start_block, end_block, target_kw, "
                                                     "status FROM flex_events"), openadr_report_preview=xml[:1500],
                   geography=_sldc_geography(rep)))


def _sldc_geography(rep):
    rows = [dict(area="Demo Sub-division 3 / Feeder F-1", feeders=1, transformers=1,
                 approved_mwh=rep["expected_mwh"], delivered_mwh=rep["delivered_mwh"],
                 basis="platform demonstration (SIMULATED delivery)")]
    f2 = NW.feeder2()
    if f2:
        b, c = np.asarray(f2["strategies"]["baseline"]["head_kw"]), np.asarray(f2["strategies"]["coordinated"]["head_kw"])
        red = float(np.clip(b - c, 0, None)[72:96].sum() * 0.25) / 1000
        rows.append(dict(area="Demo Sub-division 3 / Feeder F-2", feeders=1, transformers=len(f2["transformers"]),
                         approved_mwh=red, delivered_mwh=red,
                         basis="Stage 4B feeder engine, coordinated vs unmanaged, 18:00-24:00 (SIMULATED; planned = "
                               "delivered in that engine run)"))
    return rows


# ---------------------------------------------------------------------------------------------- admin
@app.get("/api/admin/overview")
def admin(u=Depends(user)):
    require(u, "admin:users")
    db = get_db()
    return dict(users=db.query("SELECT id, username, role, org_id, customer_id, active, demo FROM users"),
                counts=db.counts(), connectors=db.query("SELECT * FROM connectors"),
                integrations=IN.registry(), triggers=TR.catalogue(), demo_built=db.setting("demo_built"))


@app.get("/api/admin/audit")
def audit(u=Depends(user)):
    require(u, "admin:audit")
    return dict(audit=get_db().query("SELECT * FROM audit_log ORDER BY id DESC LIMIT 200"))


@app.post("/api/admin/connectors/{cid}")
def connector(cid: str, body: dict = Body(...), u=Depends(user)):
    require(u, "admin:connectors")
    db = get_db()
    st = body.get("status")
    if st not in ("online", "offline", "error"):
        raise ValidationError("status")
    db.update("connectors", "id", cid, status=st, last_seen=time.time())
    db.audit(u["username"], "connector_status", cid, "ok", status=st)
    return dict(connector=db.get("connectors", cid))


@app.post("/api/admin/device-faults")
def faults(body: dict = Body(...), u=Depends(user)):
    require(u, "admin:connectors")
    f = body.get("faults") or {}
    if any(v not in ("no_ack", "no_response", "late_ack", None) for v in f.values()):
        raise ValidationError("fault must be no_ack, no_response or late_ack")
    DEVICE.faults = {k: v for k, v in f.items() if v}
    get_db().audit(u["username"], "simulated_faults", None, "ok", faults=DEVICE.faults)
    return dict(faults=DEVICE.faults, label="SIMULATED device bus")


@app.get("/api/health")
def health():
    db = get_db()
    return dict(ok=True, demo_built=db.setting("demo_built"), demo_day=db.setting("demo_day"),
                integration_mode="B - DEMONSTRATION (no live meter, utility or device connection)",
                summary=SV.demo_summary() is not None, public_safe=PUBLIC_SAFE)


# ---------------------------------------------------------------------------------------------- V2: network
@app.get("/api/network/tree")
def network_tree(u=Depends(user)):
    require(u, "network:read")
    return _j(NW.tree(get_db(), u["org_id"] if u["role"] == "discom" else None, _summary()))


@app.get("/api/network/transformers")
def network_transformers(series: int = 0, u=Depends(user)):
    require(u, "network:read")
    rows = NW.transformers(get_db(), _summary())
    if not series:
        rows = [{k: v for k, v in t.items() if k not in ("unmanaged_kw", "managed_kw", "forecast_kw")} for t in rows]
    return _j(dict(transformers=rows))


@app.get("/api/network/feeders/{fid}")
def network_feeder(fid: str, head_kva: float | None = None, u=Depends(user)):
    require(u, "network:read")
    if head_kva is not None:
        num(head_kva, 50, 5000, "head_kva")
    try:
        return _j(NW.feeder_view(fid, _summary(), head_kva))
    except KeyError:
        raise HTTPException(404, "no such feeder")


@app.post("/api/network/compare")
def network_compare(body: dict = Body(...), u=Depends(user)):
    require(u, "network:read")
    ids = body.get("ids") or []
    if not isinstance(ids, list) or not 1 <= len(ids) <= 8:
        raise ValidationError("choose 1 to 8 transformers")
    db = get_db()
    for i in ids:
        discom_scope(db, u, text(i, 20, "id"))
    return _j(NW.compare(db, _summary(), ids))


@app.get("/api/business/pricing")
def pricing_fields(u=Depends(user)):
    return dict(fields=PRC.fields(), note="Every input is yours; SuryaSetu has no published price list.")


@app.post("/api/business/pricing")
def pricing_calc(body: dict = Body(default={}), u=Depends(user)):
    try:
        return _j(PRC.calculate(body))
    except PRC.PricingError as e:
        raise ValidationError(str(e))


@app.post("/api/network/report")
def network_report(body: dict = Body(default={}), u=Depends(user)):
    require(u, "report:discom")
    scope = text(body.get("scope", "Demo Sub-division 3"), 80, "scope")
    return NW.report(get_db(), _summary(), scope, u["username"])


# ---------------------------------------------------------------------------------------------- V2: Demo Studio
def _studio_user(authorization):
    """Demo Studio needs no account in the labelled demo environment; outside it, any signed-in user."""
    if DEMO:
        return None
    return user(authorization)


@app.get("/api/studio/controls")
def studio_controls(authorization: str | None = Header(None)):
    _studio_user(authorization)
    return dict(site=STU.CONTROLS, discom=STU.DISCOM_CONTROLS, defaults=STU.defaults(), segments=list(STU.SITES))


@app.post("/api/studio/run")
def studio_run(body: dict = Body(...), authorization: str | None = Header(None)):
    _studio_user(authorization)
    seg = text(body.get("segment", "residential"), 20, "segment")
    try:
        if seg in ("discom", "sldc"):
            return _j(STU.discom_day(_summary(), body.get("controls")))
        return _j(STU.run(get_db(), seg, body.get("controls")))
    except ValueError as e:
        raise ValidationError(str(e))


# ---------------------------------------------------------------------------------------------- V2: AMI / admin
def _api_key(db, key, scope):
    import hashlib
    if not key:
        return None
    r = db.one("SELECT * FROM api_keys WHERE key_hash = ? AND revoked_at IS NULL",
               (hashlib.sha256(key.encode()).hexdigest(),))
    if not r or scope not in r["scope"].split(","):
        db.audit("api_key", scope, None, "denied", reason="unknown, revoked or out-of-scope key")
        raise AccessDenied("API key not valid for this scope")
    db.update("api_keys", "id", r["id"], last_used=time.time())
    return r


@app.get("/api/integrations/status")
def integrations_status(u=Depends(user)):
    require(u, "admin:connectors")
    db = get_db()
    return _j(dict(mode=AMI.MODE, ami=AMI.health(db), adapters=IN.registry(),
                   connectors=db.query("SELECT id, kind, site_id, mode, status, last_seen FROM connectors")))


@app.get("/api/integrations/mdms/sample")
def mdms_sample(site_id: str = "sit_meena", u=Depends(user)):
    require(u, "admin:connectors")
    return dict(csv=AMI.sample_export(get_db(), text(site_id, 40, "site_id")), mode=AMI.MODE,
                label="DEMONSTRATION file (mode B): generated from the site's own history, not real meter data")


@app.post("/api/integrations/mdms/ingest")
def mdms_ingest(body: dict = Body(...), authorization: str | None = Header(None),
                x_api_key: str | None = Header(None)):
    db = get_db()
    if x_api_key:
        k = _api_key(db, x_api_key, "mdms:ingest")
        actor = f"api_key:{k['name']}"
    else:
        u = user(authorization)
        require(u, "admin:connectors")
        actor = u["username"]
    csv_text = body.get("csv") or ""
    if not isinstance(csv_text, str) or len(csv_text) > 5_000_000:
        raise ValidationError("csv must be text up to 5 MB")
    return _j(AMI.ingest(db, csv_text, actor))


@app.get("/api/admin/api-keys")
def api_keys(u=Depends(user)):
    require(u, "admin:users")
    return dict(keys=get_db().query("SELECT id, name, org_id, scope, created_by, created_at, revoked_at, last_used "
                                    "FROM api_keys ORDER BY created_at DESC"))


@app.post("/api/admin/api-keys")
def api_key_create(body: dict = Body(...), u=Depends(user)):
    import hashlib
    import secrets as _s
    require(u, "admin:users")
    name = text(body.get("name", ""), 60, "name")
    scope = text(body.get("scope", "mdms:ingest"), 60, "scope")
    if not name or scope not in ("mdms:ingest",):
        raise ValidationError("name required; scope must be mdms:ingest")
    key = "ssk_" + _s.token_urlsafe(24)
    db = get_db()
    kid = new_id("key")
    db.insert("api_keys", dict(id=kid, name=name, org_id=body.get("org_id"), scope=scope,
                               key_hash=hashlib.sha256(key.encode()).hexdigest(), created_by=u["username"],
                               created_at=time.time()))
    db.audit(u["username"], "api_key_created", kid, "ok", scope=scope)
    return dict(id=kid, key=key, note="Shown once. Only its SHA-256 hash is stored.")


@app.post("/api/admin/api-keys/{kid}/revoke")
def api_key_revoke(kid: str, u=Depends(user)):
    require(u, "admin:users")
    db = get_db()
    if not db.get("api_keys", kid):
        raise HTTPException(404, "no such key")
    db.update("api_keys", "id", kid, revoked_at=time.time())
    db.audit(u["username"], "api_key_revoked", kid, "ok")
    return dict(id=kid, revoked=True)


@app.get("/api/admin/models")
def admin_models(u=Depends(user)):
    import hashlib
    require(u, "admin:audit")
    src = ROOT / "suryasetu"
    rows = []
    for name, f, role, evid in (
            ("Household demand forecast (validation-selected baseline)", "platform/forecasting.py", "site forecast",
             "results/platform/forecast_validation.json"),
            ("DT demand forecast (LightGBM quantile)", "forecast.py", "DT P10/P50/P90", "Stage 4C report"),
            ("Site PV model", "platform/solar.py", "PV from irradiance", "4.16 kWh/kWp-day sanity check"),
            ("Site MILP scheduler", "platform/scheduler.py", "strategies A-E", "tests/test_platform.py"),
            ("DT simulator", "simulate.py", "DT-01 demonstration", "engine tests"),
            ("Feeder optimiser", "feeder_opt.py", "feeder F-2", "Stage 4B report"),
            ("Transformer thermal model (IEC 60076-7)", "thermal.py", "hot-spot, loss of life", "engine tests"),
            ("M&V", "mv.py", "verified kWh", "approved M&V policy")):
        p = src / f
        rows.append(dict(model=name, file=f"suryasetu/{f}", role=role, evidence=evid,
                         sha256=hashlib.sha256(p.read_bytes()).hexdigest()[:16] if p.exists() else None))
    return dict(models=rows, demo_built=get_db().setting("demo_built"))


@app.get("/api/admin/simulation-config")
def admin_sim_config(u=Depends(user)):
    require(u, "admin:audit")
    from .demo import SCRIPT
    s = _summary()
    return _j(dict(demo_script=SCRIPT, demo_day=s["scenario"]["demo_day"], dt01=s["scenario"]["transformer"],
                   feeder_f2=(NW.feeder2() or {}).get("config"), studio_controls=STU.CONTROLS,
                   provenance=PV.catalogue()))


@app.get("/api/admin/data-quality")
def admin_dq(u=Depends(user)):
    require(u, "admin:audit")
    db = get_db()
    rows = db.query("SELECT site_id, quality, COUNT(*) AS n FROM measurements WHERE site_id IS NOT NULL "
                    "GROUP BY site_id, quality")
    by = {}
    for r in rows:
        by.setdefault(r["site_id"], {})[r["quality"]] = r["n"]
    alerts = []
    for sid, f in by.items():
        tot = sum(f.values())
        good = f.get("GOOD", 0) / tot * 100 if tot else 0
        bad = f.get("REJECTED", 0) + f.get("MISSING", 0)
        if good < 95 or bad:
            alerts.append(dict(site_id=sid, good_pct=round(good, 1), rejected_or_missing=bad,
                               severity="high" if good < 90 else "medium"))
    return dict(sites=by, alerts=alerts, ami=AMI.health(db))


@app.get("/api/admin/consents")
def admin_consents(u=Depends(user)):
    require(u, "admin:audit")
    db = get_db()
    rows = db.query("SELECT customer_id, purpose, granted, at, actor FROM consents ORDER BY at DESC LIMIT 300")
    return dict(consents=[dict(r, customer=pseudonym(db, r["customer_id"])) for r in rows],
                note="customers shown as pseudonyms; no personal data")


@app.get("/api/admin/support/{site_id}")
def admin_support(site_id: str, u=Depends(user)):
    require(u, "admin:audit")
    db = get_db()
    site = db.get("sites", site_id)
    if not site:
        raise HTTPException(404, "no such site")
    return _j(dict(site=dict(id=site["id"], name=site["name"], segment=db.get("customers", site["customer_id"])["segment"]),
                   commands=db.query("SELECT id, asset_id, status, created_at FROM control_commands WHERE site_id = ? "
                                     "ORDER BY created_at DESC LIMIT 30", (site_id,)),
                   rules=db.query("SELECT id, asset_id, status, valid_to FROM automation_rules WHERE site_id = ?",
                                  (site_id,)),
                   connectors=db.query("SELECT id, kind, status FROM connectors WHERE site_id = ?", (site_id,)),
                   note="support view: no personal data, no device control"))


@app.get("/api/provenance")
def provenance():
    return PV.catalogue()


def main():
    import uvicorn
    port = int(os.environ.get("SURYASETU_PLATFORM_PORT", "8096"))
    get_db()
    print(f"SuryaSetu platform on http://127.0.0.1:{port}  (demo environment: {DEMO})")
    uvicorn.run(app, host=os.environ.get("SURYASETU_PLATFORM_HOST", "127.0.0.1"), port=port, log_level="warning")


if __name__ == "__main__":
    main()
