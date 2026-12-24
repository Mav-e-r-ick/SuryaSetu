"""
WP6 approvals and dispatch for the Business (mall) workspace, on the one approval service
suryasetu/platform/automation.py (recommendation -> approval or standing permission -> prepare -> permission ->
compatibility -> execute -> verify -> fail-safe, every step audited).

The mall sites, their customers, demo users, controllable assets, connectors and the automation consent live in a
platform database of their own (SURYASETU_BUSINESS_DB, default <product root>/business.db), seeded on first use:

  users      mall281 … mall290  role 'commercial', one customer per mall (sees and decides only its own site)
             home035            role 'residential', the real-proof home SITE-035 (WP11)
             plant300           role 'industrial', the fertiliser plant SITE-300 (WP11)
             admin              role 'admin' (reads every commercial and industrial site, never a household;
                                never approves or controls)
  assets     the planned assets of each mall, with the controller their commands travel on:
             chiller plant / AHU -> 'bms' (Modbus TCP building controller), EV chargers -> 'ocpp_charger' (OCPP 1.6J),
             decorative lighting -> 'relay'; the home's EV charger -> 'ocpp_charger'; the plant's packing line ->
             'operator' (no PLC protocol in this build: an approved run becomes an operator instruction, not a command)
Tomorrow's plan (business_plan.plan_day) becomes one recommendation per asset and day. A recommendation can be
approved, modified (narrower window or lower power cap: a new recommendation replaces it, its rupee estimate is scaled
by the share of the change kept and flagged as not re-optimised), rejected, or covered by a standing permission.
Dispatch sends every approved or covered recommendation through Automation.execute with the device bridge of
suryasetu/integrations (SIMULATED by default; the protocol adapters in CONTROLLED mode against local simulators).
A command that is not acknowledged is released (the device returns to its baseline schedule) and the day is
re-optimised with that asset held on its usual schedule.
"""
from __future__ import annotations

import os
import secrets
import threading
import time
from pathlib import Path

import numpy as np

from ..platform import automation as AU
from ..platform import security as SEC
from ..platform.db import DB, new_id
from . import business_plan as BP

CONTROLLER = {"chiller": "bms", "ahu": "bms", "ev_fleet": "ocpp_charger", "lighting_nonessential": "relay",
              "ev_ac_charger": "ocpp_charger", "packing_line": "operator"}
MODEL = {"chiller": "thermal", "ahu": "thermal", "ev_fleet": "ev", "lighting_nonessential": "curtail",
         "ev_ac_charger": "ev", "packing_line": "run"}
# the real-proof home and plant next to the malls: (user, role / segment, category, display name, subtype)
OTHERS = {BP.HOME_SITE: ("home035", "residential", "LT I (B)", "Modelled Home 035 (synthetic)", "home"),
          BP.INDUSTRY_SITE: ("plant300", "industrial", "HT I", "Modelled Fertiliser Plant 300 (synthetic)", "fertiliser")}
ADMIN = "admin"
_LOCK = threading.RLock()
_DB: dict = {}


def db_path() -> str:
    p = os.environ.get("SURYASETU_BUSINESS_DB")
    if p:
        return p
    root = os.environ.get("SURYASETU_PRODUCT_ROOT") or str(Path(__file__).resolve().parents[2] / "var" / "product")
    return str(Path(root) / "business.db")


def db() -> DB:
    path = db_path()
    with _LOCK:
        if path not in _DB:
            d = DB(path)
            seed(d)
            _DB[path] = d
        return _DB[path]


def user_name(sid: str) -> str:
    return OTHERS[sid][0] if sid in OTHERS else f"mall{sid[-3:]}"


def seed(d: DB):
    """Idempotent: organisation, one customer + demo user per mall, the admin user, consent for automation."""
    if d.get("organisations", "org_platform") is None:
        d.insert("organisations", dict(id="org_platform", name="SuryaSetu platform (demo)", kind="platform"))
    for sid in BP.SITES:
        cid = f"CUS-{sid}"
        _, seg, cat, name, sub = OTHERS.get(sid, (None, "commercial", "HT II", f"Modelled Mall {sid[-3:]} (synthetic)", "mall"))
        if d.get("customers", cid) is None:
            d.insert("customers", dict(id=cid, org_id=None, discom_id=None, segment=seg, display_name=name,
                                       consumer_category=cat, tariff_id=None, created_at=time.time(), demo=1))
            d.insert("sites", dict(id=sid, customer_id=cid, name=name.replace("(synthetic)", "(Surya300, synthetic)"),
                                   subtype=sub, state="Maharashtra", discom_area="TPC-D", smart_meter=1,
                                   solar_status="none" if sid == BP.HOME_SITE else "existing",
                                   json=dict(banner=BP.BANNER, provenance="SYNTHETIC")))
            SEC.set_consent(d, cid, "automation", True, "demo-seed")
        if d.one("SELECT id FROM users WHERE username = ?", (user_name(sid),)) is None:
            SEC.create_user(d, user_name(sid), secrets.token_hex(16), seg, customer_id=cid, demo=True)
    if d.one("SELECT id FROM users WHERE username = ?", (ADMIN,)) is None:
        SEC.create_user(d, ADMIN, secrets.token_hex(16), "admin", org_id="org_platform", demo=True)


def ensure_assets(d: DB, sid: str, plan: dict):
    for a in plan["assets"]:
        ctl = CONTROLLER.get(a["type"])
        if ctl is None or d.get("assets", a["asset_id"]) is not None:
            continue
        d.insert("assets", dict(id=a["asset_id"], site_id=sid, kind=a["type"], name=a["name"],
                                params=dict(flex_class=a.get("flex_class")), critical=0, controllable=1, controller=ctl,
                                data_class="SIMULATED"))
    for ctl in sorted({CONTROLLER[a["type"]] for a in plan["assets"] if a["type"] in CONTROLLER} - {"operator"}):
        cid = f"conn-{sid}-{ctl}"
        if d.get("connectors", cid) is None:
            d.insert("connectors", dict(id=cid, kind=ctl, site_id=sid, mode="mock", status="online", last_seen=time.time(),
                                        json=dict(note="local simulator (WP7)")))


# ---------------------------------------------------------------------------------------------- recommendations
def _rec_json(a: dict, plan: dict, date: str) -> dict | None:
    u, p = np.asarray(a["usual_kw"], float), np.asarray(a["plan_kw"], float)
    d = p - u
    tol = max(0.02 * max(np.abs(u).max(), 1.0), 0.5)
    ch = np.where(np.abs(d) > tol)[0]
    if not len(ch) or float(np.abs(d).sum() * 0.25) < 1.0:
        return None
    s, e = int(ch[0]), int(ch[-1]) + 1
    from .business_ops import actions
    acts = [x for x in actions(dict(plan, assets=[a]), pf=(plan.get("tariff") or {}).get("pf")) if x["asset_id"] == a["asset_id"]]
    return dict(model=MODEL[a["type"]], asset_type=a["type"], date=date, plan_run_id=plan["run_id"], start_block=s,
                end_block=e, runtime_min=(e - s) * 15, power_kw=round(float(np.abs(d).max()), 2),
                profile_kw=[round(float(x), 3) if abs(x) > tol else 0.0 for x in d], plan_kw=[round(float(x), 3) for x in p],
                usual_kw=[round(float(x), 3) for x in u], window=f"{s // 4:02d}:{s % 4 * 15:02d}-{e // 4:02d}:{e % 4 * 15:02d}",
                est_saving_inr=a.get("est_saving_inr"), actions=acts, conditions_met={},
                zone_c=(a.get("extra") or {}).get("temp_c"), band_c=(a.get("extra") or {}).get("band"),
                provenance="SYNTHETIC plan; execution SIMULATED_EXECUTION")


def sync(sid: str, date: str, plan: dict | None = None) -> list:
    """Turn tomorrow's plan into recommendations (once per plan run id)."""
    d = db()
    plan = plan or BP.plan_day(sid, date)
    with _LOCK:
        ensure_assets(d, sid, plan)
        have = d.query("SELECT * FROM recommendations WHERE site_id = ? AND target_date = ?", (sid, date))
        if any(r["json"].get("plan_run_id") == plan["run_id"] for r in have):
            return recommendations(sid, date)
        for r in have:
            if r["status"] == "proposed":
                d.update("recommendations", "id", r["id"], status="expired")
        for a in plan["assets"]:
            if a["type"] not in MODEL or not a.get("planned"):
                continue
            j = _rec_json(a, plan, date)
            if j is None:
                continue
            d.insert("recommendations", dict(id=new_id("rec"), site_id=sid, asset_id=a["asset_id"], target_date=date,
                                             created_at=time.time(), status="proposed", json=j))
        d.audit("planner", "recommendations_created", sid, "ok", plan=plan["run_id"], date=date)
    return recommendations(sid, date)


def _decision(d: DB, rid: str):
    return d.one("SELECT * FROM approvals WHERE recommendation_id = ? ORDER BY at DESC LIMIT 1", (rid,))


def recommendations(sid: str, date: str) -> list:
    d = db()
    out = []
    for r in d.query("SELECT * FROM recommendations WHERE site_id = ? AND target_date = ? ORDER BY created_at", (sid, date)):
        a = d.get("assets", r["asset_id"]) or {}
        ap = _decision(d, r["id"])
        rule = AU.Automation(d).covering_rule(r) if r["status"] == "proposed" else None
        j = r["json"]
        out.append(dict(id=r["id"], asset_id=r["asset_id"], asset=a.get("name"), asset_type=j.get("asset_type"), controller=a.get("controller"),
                        status=r["status"], decision=ap["decision"] if ap else None, decided_by=ap["user_id"] if ap else None,
                        covered_by=rule["id"] if rule else None, window=j["window"], start_block=j["start_block"],
                        end_block=j["end_block"], power_kw=j["power_kw"], est_saving_inr=j.get("est_saving_inr"),
                        actions=j.get("actions", []), modified_from=j.get("modified_from"), note=j.get("note"),
                        plan_run_id=j.get("plan_run_id"), provenance=j.get("provenance")))
    return out


def _rec(d: DB, sid: str, rid: str) -> dict:
    r = d.get("recommendations", rid)
    if not r or r["site_id"] != sid:
        raise SEC.AccessDenied("no such recommendation on this site")
    return r


def decide(user: dict, sid: str, rid: str, decision: str, note: str = "") -> dict:
    d = db()
    with _LOCK:
        r = _rec(d, sid, rid)
        if decision not in ("approve", "reject"):
            raise ValueError("decision must be approve or reject")
        if r["status"] not in ("proposed", "approved"):
            raise ValueError(f"recommendation is {r['status']}")
        d.insert("approvals", dict(id=new_id("apr"), recommendation_id=rid, user_id=user["username"], decision=decision,
                                   mode="one_time", at=time.time(), note=note))
        d.update("recommendations", "id", rid, status="approved" if decision == "approve" else "rejected")
        d.audit(user["username"], f"recommendation_{decision}", rid, "ok", role=user["role"])
    return dict(id=rid, status="approved" if decision == "approve" else "rejected")


def modify(user: dict, sid: str, rid: str, start_h: float | None = None, end_h: float | None = None,
           max_kw: float | None = None) -> dict:
    """Keep only the part of the change inside [start_h, end_h) and below max_kw; a new recommendation replaces the old
    one and is approved at once (the customer authored it)."""
    d = db()
    with _LOCK:
        r = _rec(d, sid, rid)
        if r["status"] not in ("proposed", "approved"):
            raise ValueError(f"recommendation is {r['status']}")
        j = dict(r["json"])
        prof = np.asarray(j["profile_kw"], float)
        keep = np.ones(96, bool)
        if start_h is not None or end_h is not None:
            a, b = int(round(4 * (start_h if start_h is not None else 0))), int(round(4 * (end_h if end_h is not None else 24)))
            if not 0 <= a < b <= 96:
                raise ValueError("window: 0 <= start < end <= 24")
            keep[:] = False
            keep[a:b] = True
        new = np.where(keep, prof, 0.0)
        if max_kw is not None:
            if max_kw <= 0:
                raise ValueError("max_kw must be positive")
            new = np.clip(new, -max_kw, max_kw)
        if not np.abs(new).sum():
            raise ValueError("nothing of the change is left inside that window")
        share = float(np.abs(new).sum() / max(np.abs(prof).sum(), 1e-9))
        ch = np.where(np.abs(new) > 0)[0]
        s, e = int(ch[0]), int(ch[-1]) + 1
        usual = np.asarray(j["usual_kw"], float)
        j.update(profile_kw=[round(float(x), 3) for x in new], plan_kw=[round(float(x), 3) for x in usual + new],
                 start_block=s, end_block=e, runtime_min=(e - s) * 15, power_kw=round(float(np.abs(new).max()), 2),
                 window=f"{s // 4:02d}:{s % 4 * 15:02d}-{e // 4:02d}:{e % 4 * 15:02d}", modified_from=rid,
                 est_saving_inr=None if j.get("est_saving_inr") is None else round(j["est_saving_inr"] * share, 2),
                 note=(f"modified by {user['username']}: {share * 100:.0f} % of the planned change kept; rupee estimate "
                       "scaled by that share, not re-optimised"))
        nid = new_id("rec")
        d.update("recommendations", "id", rid, status="expired")
        d.insert("recommendations", dict(id=nid, site_id=sid, asset_id=r["asset_id"], target_date=r["target_date"],
                                         created_at=time.time(), status="proposed", json=j))
        d.audit(user["username"], "recommendation_modified", rid, "ok", role=user["role"], replaced_by=nid)
    decide(user, sid, nid, "approve", "customer modification")
    return dict(id=nid, replaces=rid, status="approved", note=j["note"])


def standing(user: dict, sid: str, asset_id: str, start_h: float, end_h: float, max_runtime_min: float,
             max_kw: float | None = None, days_valid: int = 30) -> dict:
    d = db()
    with _LOCK:
        a = d.get("assets", asset_id)
        if not a or a["site_id"] != sid:
            raise SEC.AccessDenied("asset not on this site")
        return AU.Automation(d, actor=user["username"]).create_standing(
            sid, asset_id, user["username"], (float(start_h), float(end_h)), float(max_runtime_min), days_valid=days_valid,
            max_power_kw=max_kw)


def rules(sid: str) -> list:
    return db().query("SELECT * FROM automation_rules WHERE site_id = ? ORDER BY created_at DESC", (sid,))


def revoke(user: dict, sid: str, rule_id: str) -> dict:
    d = db()
    r = d.get("automation_rules", rule_id)
    if not r or r["site_id"] != sid:
        raise SEC.AccessDenied("no such permission on this site")
    AU.Automation(d).revoke(rule_id, user["username"])
    return dict(id=rule_id, status="revoked")


def emergency_stop(user: dict, sid: str, clear: bool = False) -> dict:
    d = db()
    A = AU.Automation(d, device=_device())
    if clear:
        A.clear_emergency(user["username"], sid)
        return dict(site_id=sid, emergency_stop=False)
    return dict(site_id=sid, emergency_stop=True, released=A.emergency_stop(user["username"], sid))


# ---------------------------------------------------------------------------------------------- dispatch
def _device():
    """The device bridge (suryasetu/integrations): in-process twins by default, Modbus TCP and OCPP 1.6J to the local
    simulators when SURYASETU_DEVICE_MODE=CONTROLLED. Its watchdog calls failsafe_replan when a device goes silent."""
    from ..integrations import bridge
    dev = bridge.default()
    if dev.on_lost is None:
        dev.on_lost = failsafe_replan
    return dev


def failsafe_replan(ev: dict) -> dict | None:
    """Watchdog callback: the devices in `ev` lost their heartbeat or acknowledgement and reverted to their baseline
    schedule. Mark their commands released, audit it, and re-optimise each affected site-day without them."""
    d = db()
    out = None
    with _LOCK:
        for aid in ev["assets"]:
            c = d.one("SELECT * FROM control_commands WHERE asset_id = ? AND status = 'executed' ORDER BY created_at DESC LIMIT 1", (aid,))
            if c:
                d.update("control_commands", "id", c["id"], status="failsafe_released")
            d.audit("watchdog", "failsafe_release", aid, "ok", reason=ev["reason"], asset=aid)
    for sid in ev.get("sites") or sorted({a.rsplit("-EQ", 1)[0] for a in ev["assets"]}):
        for date in ev.get("dates") or []:
            hold = [a for a in ev["assets"] if a.startswith(sid)]
            out = reoptimise(sid, date, hold)
            with _LOCK:
                d.audit("watchdog", "failsafe_replan", sid, "ok", run_id=out["run_id"], held=hold, date=date)
    return out


def dispatch(user: dict, sid: str, date: str) -> dict:
    """Send every approved (or permission-covered) recommendation of the day through the eight steps. A command that
    fails is released to the baseline schedule and the day is re-optimised with that asset on its usual schedule."""
    d = db()
    dev = _device()
    A = AU.Automation(d, device=dev, actor=user["username"])
    out, failed = [], []
    with _LOCK:
        for r in d.query("SELECT * FROM recommendations WHERE site_id = ? AND target_date = ? AND status IN "
                         "('approved','proposed')", (sid, date)):
            if r["status"] == "proposed" and A.covering_rule(r) is None:
                continue
            if CONTROLLER.get(r["json"].get("asset_type")) == "operator":
                out.append(_operator_instruction(d, user, r))
                continue
            if hasattr(dev, "prepare"):
                dev.prepare(r)
            c = A.execute(r, approver=user["username"])
            out.append(dict(id=c["id"], recommendation_id=r["id"], asset_id=r["asset_id"], status=c["status"],
                            attempts=c["attempts"], steps=c["result"]["steps"], device=c["result"].get("device")))
            if c["status"] in ("failed", "blocked_execute"):
                failed.append(r["asset_id"])
    replan = None
    if failed:
        replan = reoptimise(sid, date, failed)
    return dict(site_id=sid, date=date, commands=out, failed_assets=failed, replan=replan,
                run_id=getattr(dev, "run_id", None), banner=BP.BANNER,
                provenance=dict(execution="SIMULATED_EXECUTION: " + getattr(dev, "label", "simulated device"),
                                approvals="platform/automation.py (one approval service)"))


def _operator_instruction(d: DB, user: dict, r: dict) -> dict:
    """An approved run of an asset with no device protocol (the packing line): SuryaSetu sends nothing; the plant's
    operator gets the start time. Audited like a command, never counted as an executed one."""
    j = r["json"]
    hm = lambda k: f"{k // 4:02d}:{k % 4 * 15:02d}"
    up = [i for i, (p, u) in enumerate(zip(j["plan_kw"], j["usual_kw"])) if p > u + 1e-6]
    was = [i for i, (p, u) in enumerate(zip(j["plan_kw"], j["usual_kw"])) if u > p + 1e-6]
    start = up[0] if up else j["start_block"]
    text = (f"Start the packing run at {hm(start)} on {j['date']}"
            + (f" instead of the usual {hm(was[0])}" if was else "")
            + "; keep product buffers inside 388-676 t (A-BT-18).")
    d.audit(user["username"], "operator_instruction", r["id"], "ok", asset=r["asset_id"], text=text)
    d.update("recommendations", "id", r["id"], status="scheduled")      # issued once; the operator runs it
    return dict(id=None, recommendation_id=r["id"], asset_id=r["asset_id"], status="operator_instruction", attempts=0,
                steps=[("approval", f"approved recommendation {r['id']}"), ("instruction", text),
                       ("execute", "not by SuryaSetu: no PLC protocol in this build; the operator starts the run "
                                   "(the backtest simulates it: SIMULATED_EXECUTION)")],
                device=None)


def reoptimise(sid: str, date: str, hold: list) -> dict:
    """Fail-safe re-plan: the assets in `hold` stay on their usual schedule; the others are re-optimised around them."""
    from ..core import site_optimiser as SO
    from dataclasses import replace
    site = BP.site(sid)
    site = replace(site, assets=[dict(a, flex_enabled=False) if a["asset_id"] in hold else a for a in site.assets])
    res = SO.optimise(site, date, BP.forecast(sid, date), BP.month_state(site, date))
    return dict(run_id=res["run_id"], status=res["plan_status"]["status"], held_on_usual=hold,
                saving_q50=res["money"]["saving_q50"],
                note="fail-safe: the device(s) above reverted to their baseline schedule; the rest of the plan was re-optimised")


def commands(sid: str, limit: int = 50) -> list:
    return db().query("SELECT * FROM control_commands WHERE site_id = ? ORDER BY created_at DESC LIMIT ?", (sid, limit))


def audit(sid: str | None = None, limit: int = 100) -> list:
    d = db()
    if sid is None:
        return d.query("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))
    rids = {r["id"] for r in d.query("SELECT id FROM recommendations WHERE site_id = ?", (sid,))}
    rows = d.query("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit * 5,))
    return [r for r in rows if r["object"] in rids or r["object"] == sid or (r.get("detail") or {}).get("asset", "").startswith(sid)][:limit]
