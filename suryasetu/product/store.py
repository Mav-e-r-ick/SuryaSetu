"""
Customer accounts for SuryaSetu Home and Business: accounts, sites, meters/data sources, tariffs, solar, equipment,
preferences, consent, decisions, commands, audit and product metrics.

Each account is one JSON document under var/product/accounts/<account_id>.json, written atomically. Every read and
write goes through an account id; a site is only reachable through the account that owns it (site isolation).
Demonstration accounts are seeded from the read-only Surya300 package and are labelled SIMULATED throughout.
"""
from __future__ import annotations

import copy
import csv
import io
import json
import re
import threading
import time
import uuid
from pathlib import Path

import os
import numpy as np

from . import catalogue as CA, tariff as TF

ROOT = Path(os.environ.get("SURYASETU_PRODUCT_ROOT") or Path(__file__).resolve().parents[2] / "var" / "product") / "accounts"
_LOCK = threading.RLock()
NOW = lambda: time.strftime("%Y-%m-%dT%H:%M:%S+05:30")

PERMISSIONS = {
    "read_meter": ("Read meter data", "Show your consumption and bills", "Kept while your account is active; deleted 90 days after closure"),
    "read_inverter": ("Read solar inverter data", "Show solar generation and self-use", "As above"),
    "read_equipment": ("Read equipment data", "Know which equipment is running", "As above"),
    "recommendations": ("Generate recommendations", "Plan tomorrow and suggest actions", "Plans kept 13 months for your reports"),
    "share_utility": ("Share data with your utility or an aggregator", "Take part in a flexibility programme", "Only aggregated interval data; withdrawable at any time"),
    "schedule_equipment": ("Schedule equipment", "Turn approved plans into schedules", "Schedule history kept 13 months"),
    "send_commands": ("Send device commands", "Let SuryaSetu send approved schedules to connected devices", "Command audit kept 7 years"),
    "standing_automation": ("Standing automation", "Apply recommendations of a type you pre-approve without asking each time", "Withdrawable at any time"),
}
DEFAULT_CONSENT = dict(read_meter=True, read_inverter=True, read_equipment=True, recommendations=True, share_utility=False,
                       schedule_equipment=True, send_commands=False, standing_automation=False)


class NotFound(KeyError):
    pass


class Forbidden(PermissionError):
    pass


class Invalid(ValueError):
    pass


# ------------------------------------------------------------------ persistence
def _path(aid: str) -> Path:
    if not re.fullmatch(r"ACC-[A-Z0-9-]{2,40}", aid or ""):
        raise NotFound("unknown account")
    return ROOT / f"{aid}.json"


def load(aid: str) -> dict:
    p = _path(aid)
    if not p.exists():
        if aid in DEMOS:
            return seed(aid)
        raise NotFound("unknown account")
    return json.loads(p.read_text(encoding="utf-8"))


def save(acc: dict) -> dict:
    with _LOCK:
        ROOT.mkdir(parents=True, exist_ok=True)
        p = _path(acc["account_id"])
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(acc, ensure_ascii=False, default=float), encoding="utf-8")
        tmp.replace(p)
    return acc


def audit(acc: dict, actor: str, action: str, detail: str, site: str | None = None):
    acc.setdefault("audit", []).append(dict(at=NOW(), actor=actor, action=action, detail=detail, site_id=site))
    acc["audit"] = acc["audit"][-2000:]


def metric(acc: dict, key: str, inc: float = 1.0):
    m = acc.setdefault("metrics", {})
    m[key] = m.get(key, 0) + inc


def site_of(acc: dict, sid: str) -> dict:
    for s in acc["sites"]:
        if s["site_id"] == sid:
            return s
    raise Forbidden("this site does not belong to the account")


def need(acc: dict, perm: str):
    if not acc["consent"].get(perm, {}).get("granted"):
        raise Forbidden(f"permission '{PERMISSIONS[perm][0]}' is not granted")


# ------------------------------------------------------------------ demonstration accounts (Surya300, SIMULATED)
DEMOS = {
    "ACC-HOME-DEMO": dict(kind="home", name="Demonstration household", sites=[("SITE-001", "Home · Garden Lane (Modelled Home 1)")]),
    "ACC-BIZ-DEMO": dict(kind="business", name="Surya Nagar Retail & Offices (demonstration portfolio)",
                         sites=[("SITE-281", "Mall · Surya Central (Modelled Mall 281)"), ("SITE-291", "Office · Tech Park A (Modelled Office 291)"),
                                ("SITE-300", "Fertiliser plant (Modelled Fertiliser 300)")]),
}
ENV_MAP = {  # Surya300 operating-envelope equipment → catalogue type
    "AC": "split_ac", "Refrigerator": "refrigerator", "Geyser": "geyser", "Lighting and sockets": "lighting_home", "Washer": "washing_machine",
    "Water pump": "water_pump", "EV charger": "ev_ac_charger", "Storage inverter": "home_battery",
    "Lighting": "lighting_indoor", "Chiller": "chiller", "Tower fans": "cooling_tower", "Pumps": "chw_pump", "AHU": "ahu", "Lifts": "lifts", "IT": "it_load",
    "Refrigeration": "display_refrigeration", "Escalators": "escalators", "Safety and ventilation": "ventilation_safety", "EV chargers": "ev_fleet",
    "Water treatment": "water_treatment", "Packing": "packing_line",
}


def _consent():
    return {k: dict(granted=v, label=PERMISSIONS[k][0], purpose=PERMISSIONS[k][1], retention=PERMISSIONS[k][2], changed=NOW(), source="demonstration default")
            for k, v in DEFAULT_CONSENT.items()}


def seed(aid: str) -> dict:
    from ..s300 import service as SV
    d = DEMOS[aid]
    run = SV.compute({})
    acc = dict(account_id=aid, kind=d["kind"], name=d["name"], created=NOW(), demo=True, consent=_consent(), sites=[], audit=[], metrics={},
               onboarding=dict(done=True, steps={k: True for k in ("account", "data", "solar", "tariff", "equipment", "preferences", "assessment")}),
               automation_paused=False)
    for sid, name in d["sites"]:
        sd = SV.site_detail(run, sid)
        m = sd["site"]
        site = dict(site_id=sid, name=name, kind=m["category"], location="Surya Nagar (fictional)", utility="DISCOM-001 (hypothetical)",
                    consumer_category={"Home": "LT domestic", "Mall": "LT/HT commercial", "Office": "HT commercial", "Fertiliser": "HT industrial (33 kV)"}[m["category"]],
                    connection="1-phase LT" if m["category"] == "Home" else "3-phase HT", sanctioned_kw=m["limit_kw"],
                    opening=int(m["opening"]), closing=int(m["closing"]), source="surya300", provenance="SIMULATED — Surya300 hypothetical dataset (synthetic 15-minute profiles)")
        site["data_sources"] = [dict(id="DS-1", kind="dataset", label="Surya300 demonstration dataset", status="CONNECTED · DEMONSTRATION DATA", interval_min=15,
                                     last_update="2026-03-29 23:45 IST (end of replay)", quality="complete: 0 missing intervals in the package", missing=0, import_export=True,
                                     provenance="SIMULATED synthetic data — not a smart meter"),
                                dict(id="DS-2", kind="smart_meter", label=f"Smart meter {m['meter_id']} (DLMS/COSEM)", status="NOT CONNECTED", interval_min=None,
                                     last_update=None, quality="—", missing=None, import_export=None, provenance="Authorised AMI/HES access needed; not available in this build")]
        pv = sd["pv"]
        site["solar"] = dict(installed=bool(pv["installed"]), dc_kwp=pv.get("dc_kwp"), ac_kw=pv.get("ac_kw"), inverters=1 if pv["installed"] else 0,
                             manufacturer=None, model=None, azimuth_deg=pv.get("azimuth_deg"), tilt_deg=pv.get("tilt_deg"), shading="unknown",
                             config="hybrid" if m.get("battery_kwh") else "grid-connected", export_limit_kw=pv.get("export_limit_kw"), source="Surya300 package (MODELLED)")
        site["tariff"] = _package_tariff(run, sid, m)
        site["equipment"] = _seed_equipment(sid, sd, m)
        site["preferences"] = _prefs(m["category"], m)
        site["decisions"] = {}
        site["commands"] = []
        acc["sites"].append(site)
    audit(acc, "system", "seed", "demonstration account created from the Surya300 package (SIMULATED)")
    return save(acc)


def _package_tariff(run, sid, m):
    j = run.model.pos[sid]
    pr = run.model.price[:96, j]
    hr = [float(pr[h * 4]) for h in range(24)]
    blocks, s = [], 0
    for h in range(1, 25):
        if h == 24 or hr[h] != hr[s]:
            blocks.append(dict(start=s, end=h, rate=hr[s]))
            s = h
    md = float(run.model.md[j])
    return TF.validate(dict(kind="tod", name="Package ToD tariff (ASSUMED)", source="Surya300 package tariff (ASSUMED)", blocks=blocks,
                            fixed_inr_month=0, demand=dict(basis="kW", rate_inr_month=md, contract_kw=m["limit_kw"]),
                            power_factor=dict(pf=None), export=dict(scheme="net_billing", rate=float(run.model.C["export_inr"]))))


def _seed_equipment(sid, sd, m):
    out, n = [], 0
    for e in sd["equipment"]:
        t = ENV_MAP.get(e["equipment"])
        if not t:
            t = "process_critical" if m["category"] == "Fertiliser" else None
        if not t:
            continue
        n += 1
        o = dict(name=e["equipment"], rated_kw=round(float(e["rated_kw"]), 2))
        if t == "ev_ac_charger":
            j = sd["flexible_job"]
            need_kwh = j["kw"] * j["duration_h"]
            o["params"] = dict(battery_kwh=30.0, target_pct=80.0, soc_pct=round(80 - need_kwh * 0.9 / 30 * 100, 1), plug_in=10, departure=8,
                               usual_start=float(j["baseline_start_h"]), max_kw=j["kw"], eff=0.9)
            o["name"] = "EV charger"
        if t == "home_battery":
            o["params"] = dict(capacity_kwh=float(m["battery_kwh"]), max_charge_kw=round(0.5 * m["battery_kwh"], 2), max_discharge_kw=round(0.5 * m["battery_kwh"], 2), rte=0.9025)
            o["rated_kw"] = round(0.5 * m["battery_kwh"], 2)
        if t == "ev_fleet":
            o["params"] = dict(charger_kw=round(e["rated_kw"] / 6, 2), group_limit_kw=round(e["rated_kw"] * 0.6, 1))
        if t == "chiller":
            o["params"] = dict(open_from=int(m["opening"]), open_to=int(m["closing"]), thermal_kwh_per_c=round(e["rated_kw"] * 1.5, 0), loss_kw_per_c=round(e["rated_kw"] * 0.27, 1))
        if t == "water_treatment":
            j = sd["flexible_job"]
            o["params"] = dict(run_h=j["duration_h"], usual_start=float(j["baseline_start_h"]), earliest=int(m["opening"]), latest_end=int(m["closing"]))
        if t == "ahu":
            o["params"] = dict(window_from=17, window_to=min(22, int(m["closing"])))
        if t in ("process_critical",):
            o["name"] = e["equipment"]
        try:
            a = CA.make_asset(sid, t, f"{sid}-EQ{n:02d}", o)
        except CA.ValidationError:
            a = CA.make_asset(sid, t, f"{sid}-EQ{n:02d}", dict(name=o["name"], rated_kw=o["rated_kw"]))
        a["source"] = f"Surya300 operating envelope {e['asset_id']} ({e['evidence']})"
        if m["category"] == "Fertiliser" and t == "packing_line":
            a["flex_class"] = "E"
        out.append(a)
    if m["category"] == "Mall":       # split the package's single lighting load into occupied-area and non-essential lighting (ASSUMED 80/20)
        for a in out:
            if a["name"] == "Lighting":
                tot = a["rated_kw"]
                a.update(CA.make_asset(sid, "lighting_indoor", a["asset_id"], dict(name="Indoor lighting (occupied areas)", rated_kw=round(tot * .8, 1))))
                n += 1
                b = CA.make_asset(sid, "lighting_nonessential", f"{sid}-EQ{n:02d}", dict(name="Decorative and common-area lighting", rated_kw=round(tot * .2, 1),
                                                                                         params=dict(window_from=18, window_to=int(m["closing"]))))
                b["source"] = "ASSUMED 20 % of the package lighting load"
                out.append(b)
                break
    return out


def _prefs(cat, m):
    if cat == "Home":
        return dict(comfort_c=25, ev_departure=8, ev_target_pct=80, water_ready_by=6, quiet_from=22, quiet_to=7, override="always allowed", automation="ask every time")
    return dict(opening=int(m["opening"]), closing=int(m["closing"]), shifts="single shift" if cat != "Fertiliser" else "continuous 24×7",
                occupancy=f"{int(m['opening']):02d}:00–{int(m['closing']):02d}:00", temp_limits="22.5–25.5 °C occupied", maintenance_window="Sunday 06:00–08:00",
                approved_windows="10:00–16:00 for shiftable loads", essential="life safety, IT, lifts, refrigeration")


# ------------------------------------------------------------------ onboarding (new accounts)
def create_account(kind: str, name: str, site: dict) -> dict:
    if kind not in ("home", "business"):
        raise Invalid("customer type must be home or business")
    if not (name or "").strip():
        raise Invalid("account name is required")
    aid = f"ACC-{uuid.uuid4().hex[:10].upper()}"
    acc = dict(account_id=aid, kind=kind, name=name.strip()[:80], created=NOW(), demo=False, consent=_consent(), sites=[], audit=[], metrics={},
               onboarding=dict(done=False, steps=dict(account=True, data=False, solar=False, tariff=False, equipment=False, preferences=False, assessment=False)),
               automation_paused=False)
    for k in acc["consent"]:
        acc["consent"][k]["granted"] = k in ("read_meter", "read_inverter", "read_equipment", "recommendations")
        acc["consent"][k]["source"] = "chosen during onboarding"
    add_site(acc, site)
    metric(acc, "onboarding_started")
    audit(acc, "customer", "account created", f"{kind} account")
    return save(acc)


def add_site(acc: dict, s: dict) -> dict:
    s = dict(s or {})
    name = (s.get("name") or "").strip()
    if not name:
        raise Invalid("site name is required")
    kind = s.get("kind") or ("Home" if acc["kind"] == "home" else "Office")
    if kind not in ("Home", "Mall", "Office", "Hotel", "Warehouse", "Cold storage", "Commercial building", "Industrial"):
        raise Invalid("unsupported site type")
    sid = f"SITE-{uuid.uuid4().hex[:8].upper()}"
    sk = s.get("sanctioned_kw")
    site = dict(site_id=sid, name=name[:80], kind=kind, location=(s.get("location") or "")[:120], utility=(s.get("utility") or "")[:80],
                consumer_category=(s.get("consumer_category") or "")[:60], connection=s.get("connection") or ("1-phase LT" if kind == "Home" else "3-phase LT"),
                sanctioned_kw=None if sk in (None, "") else _f(sk, "sanctioned load", 0.1, 1e5), opening=int(s.get("opening", 9)), closing=int(s.get("closing", 21)),
                source="customer", provenance="CUSTOMER ENTERED", data_sources=[], solar=dict(installed=False), tariff=None, equipment=[],
                preferences=_prefs("Home" if kind == "Home" else "Office", dict(opening=s.get("opening", 9), closing=s.get("closing", 21))), decisions={}, commands=[], series=None, bills=[])
    if not 0 <= site["opening"] < site["closing"] <= 24:
        raise Invalid("opening hours invalid")
    acc["sites"].append(site)
    audit(acc, "customer", "site added", name, sid)
    return site


def _f(v, n, lo, hi):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise Invalid(f"{n} must be a number")
    if not lo <= x <= hi:
        raise Invalid(f"{n} must be between {lo} and {hi}")
    return x


def import_csv(acc: dict, sid: str, text: str, unit: str = "auto") -> dict:
    """Interval data upload: columns timestamp + kWh (per interval) or kW. Raw rows are kept; gaps are counted, never filled."""
    site = site_of(acc, sid)
    rows = list(csv.reader(io.StringIO(text)))
    if len(rows) < 3:
        raise Invalid("the file needs a header and at least two interval rows")
    head = [h.strip().lower() for h in rows[0]]
    ti = next((i for i, h in enumerate(head) if h in ("timestamp", "time", "datetime", "date_time", "interval_start")), None)
    vi = next((i for i, h in enumerate(head) if h in ("kwh", "energy_kwh", "import_kwh", "kw", "power_kw", "demand_kw")), None)
    ei = next((i for i, h in enumerate(head) if h in ("export_kwh", "export_kw")), None)
    if ti is None or vi is None:
        raise Invalid("expected a timestamp column and a kWh or kW column")
    is_kw = head[vi].endswith("kw") and not head[vi].endswith("kwh") if unit == "auto" else unit == "kW"
    from datetime import datetime
    pts, bad = [], 0
    for r in rows[1:]:
        if len(r) <= max(ti, vi):
            bad += 1
            continue
        try:
            t = datetime.fromisoformat(r[ti].strip().replace("Z", "+00:00"))
            v = float(r[vi])
            x = float(r[ei]) if ei is not None and r[ei].strip() else 0.0
        except ValueError:
            bad += 1
            continue
        if v < 0:
            bad += 1
            continue
        pts.append((t, v, x))
    if len(pts) < 2:
        raise Invalid("no valid interval rows")
    pts.sort(key=lambda p: p[0])
    steps = np.diff([p[0].timestamp() for p in pts]) / 60
    step = float(np.median(steps))
    if step not in (15.0, 30.0, 60.0):
        raise Invalid(f"interval of {step:.0f} minutes is not supported (15, 30 or 60)")
    dup = int((steps == 0).sum())
    span = (pts[-1][0] - pts[0][0]).total_seconds() / 60 / step + 1
    missing = int(round(span - (len(pts) - dup)))
    k = step / 60
    series = dict(start=pts[0][0].isoformat(), interval_min=step, ts=[p[0].isoformat() for p in pts],
                  import_kw=[round(p[1] if is_kw else p[1] / k, 4) for p in pts], export_kw=[round(p[2] if is_kw else p[2] / k, 4) for p in pts],
                  raw_rows=len(rows) - 1)
    site["series"] = series
    ds = dict(id=f"DS-{len(site['data_sources']) + 1}", kind="csv", label="Uploaded interval file", status="UPLOADED · CUSTOMER FILE", interval_min=step,
              last_update=pts[-1][0].isoformat(), quality=f"{len(pts)} rows, {missing} missing intervals, {dup} duplicates, {bad} unreadable rows",
              missing=missing, import_export=ei is not None, provenance="CUSTOMER UPLOAD — not live smart-meter data; gaps are not filled")
    site["data_sources"].append(ds)
    acc["onboarding"]["steps"]["data"] = True
    metric(acc, "data_connected")
    audit(acc, "customer", "data uploaded", ds["quality"], sid)
    return ds


def add_bill(acc: dict, sid: str, b: dict) -> dict:
    site = site_of(acc, sid)
    bill = dict(month=str(b.get("month", ""))[:7], kwh=_f(b.get("kwh"), "billed kWh", 0, 1e8), amount_inr=_f(b.get("amount_inr"), "bill amount", 0, 1e9),
                max_demand_kw=None if b.get("max_demand_kw") in (None, "") else _f(b["max_demand_kw"], "maximum demand", 0, 1e6))
    if not re.fullmatch(r"\d{4}-\d{2}", bill["month"]):
        raise Invalid("month must be YYYY-MM")
    site.setdefault("bills", []).append(bill)
    site["data_sources"].append(dict(id=f"DS-{len(site['data_sources']) + 1}", kind="bill", label=f"Electricity bill {bill['month']} (manual entry)", status="MANUAL ENTRY",
                                     interval_min=None, last_update=bill["month"], quality="monthly totals only — no interval profile", missing=None, import_export=False,
                                     provenance="CUSTOMER ENTERED bill — not metered interval data"))
    acc["onboarding"]["steps"]["data"] = True
    audit(acc, "customer", "bill entered", bill["month"], sid)
    return bill


def set_solar(acc, sid, s):
    site = site_of(acc, sid)
    inst = bool(s.get("installed"))
    sol = dict(installed=inst)
    if inst:
        sol.update(dc_kwp=_f(s.get("dc_kwp"), "installed capacity", 0.1, 1e5), inverters=int(_f(s.get("inverters", 1), "inverters", 1, 1000)),
                   manufacturer=(s.get("manufacturer") or None), model=(s.get("model") or None), azimuth_deg=_f(s.get("azimuth_deg", 180), "orientation", 0, 360),
                   tilt_deg=_f(s.get("tilt_deg", 20), "tilt", 0, 90), shading=(s.get("shading") or "unknown"), config=s.get("config", "grid-connected"),
                   export_limit_kw=None if s.get("export_limit_kw") in (None, "") else _f(s["export_limit_kw"], "export limit", 0, 1e5), source="CUSTOMER ENTERED")
        if sol["config"] not in ("grid-connected", "hybrid", "off-grid"):
            raise Invalid("configuration must be grid-connected, hybrid or off-grid")
    site["solar"] = sol
    acc["onboarding"]["steps"]["solar"] = True
    audit(acc, "customer", "solar configured", json.dumps(sol), sid)
    return sol


def set_tariff(acc, sid, t):
    site = site_of(acc, sid)
    try:
        site["tariff"] = TF.validate(t)
    except TF.TariffError as e:
        raise Invalid(str(e))
    acc["onboarding"]["steps"]["tariff"] = True
    audit(acc, "customer", "tariff set", site["tariff"]["kind"], sid)
    return site["tariff"]


def add_equipment(acc, sid, type_, o):
    site = site_of(acc, sid)
    n = len(site["equipment"]) + 1
    aid = f"{sid}-EQ{n:02d}"
    while any(a["asset_id"] == aid for a in site["equipment"]):
        n += 1
        aid = f"{sid}-EQ{n:02d}"
    try:
        a = CA.make_asset(sid, type_, aid, o)
    except CA.ValidationError as e:
        raise Invalid(str(e))
    a["source"] = "CUSTOMER CONFIGURED"
    site["equipment"].append(a)
    acc["onboarding"]["steps"]["equipment"] = True
    audit(acc, "customer", "equipment added", f"{a['name']} ({type_})", sid)
    return a


def edit_equipment(acc, sid, asset_id, changes):
    site = site_of(acc, sid)
    for i, a in enumerate(site["equipment"]):
        if a["asset_id"] == asset_id:
            try:
                new = CA.update_asset(a, changes)
            except CA.ValidationError as e:
                raise Invalid(str(e))
            new["source"] = a.get("source", "CUSTOMER CONFIGURED")
            site["equipment"][i] = new
            audit(acc, "customer", "equipment edited", f"{asset_id}: {', '.join(changes)}", sid)
            return new
    raise NotFound("unknown asset")


def remove_equipment(acc, sid, asset_id):
    site = site_of(acc, sid)
    n = len(site["equipment"])
    site["equipment"] = [a for a in site["equipment"] if a["asset_id"] != asset_id]
    if len(site["equipment"]) == n:
        raise NotFound("unknown asset")
    audit(acc, "customer", "equipment removed", asset_id, sid)


def set_preferences(acc, sid, prefs):
    site = site_of(acc, sid)
    allowed = set(site["preferences"])
    bad = [k for k in prefs if k not in allowed]
    if bad:
        raise Invalid(f"unknown preference: {', '.join(bad)}")
    site["preferences"].update({k: v for k, v in prefs.items()})
    acc["onboarding"]["steps"]["preferences"] = True
    audit(acc, "customer", "preferences changed", ", ".join(prefs), sid)
    return site["preferences"]


def set_consent(acc, perm, granted: bool, actor="customer"):
    if perm not in PERMISSIONS:
        raise Invalid("unknown permission")
    c = acc["consent"][perm]
    c.update(granted=bool(granted), changed=NOW(), source=actor)
    audit(acc, actor, "permission " + ("granted" if granted else "withdrawn"), PERMISSIONS[perm][0])
    if perm in ("send_commands", "standing_automation") and not granted:
        for s in acc["sites"]:
            for cmd in s.get("commands", []):
                if cmd["state"] in ("Prepared", "Scheduled", "Command sent", "Command acknowledged"):
                    cmd["state"] = "Manually overridden"
                    cmd["log"].append(dict(at=NOW(), event="cancelled: the customer withdrew the permission; usual operation"))
    return c


def reset_demo(aid):
    if aid not in DEMOS:
        raise Invalid("only demonstration accounts can be reset")
    p = _path(aid)
    if p.exists():
        p.unlink()
    return seed(aid)
