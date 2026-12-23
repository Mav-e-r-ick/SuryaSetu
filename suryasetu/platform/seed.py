"""
Demo environment: personas, showcase sites and their (MODELLED / ESTIMATED) histories.

Personas (persona switching works only in the demo environment; passwords are random per install and never stored
in the repository):
  meena            residential   Meena's home (fictional persona) on DT-01, 3 kWp rooftop PV, AC, geyser, water
                                 pump, washing machine, EV charger. History = the AVERAGE of the 150 modelled DT-01
                                 households (an aggregate, never one real home) - label ESTIMATED.
  orchid.manager   commercial    Orchid Realty (fictional): a shopping complex and a hospital wing (safety-constrained)
  ganga.energy     industrial    Ganga Foods Unit 1 (fictional food-processing plant)
  discom.operator  discom        Demo DISCOM (fictional)
  sldc.analyst     sldc          Demo SLDC (fictional)
  platform.admin   admin
"""
from __future__ import annotations

import json
import secrets
import time

import numpy as np
import pandas as pd

from . import assets as AS
from .db import DB, ROOT, new_id
from .scheduler import habitual
from .security import create_user, set_consent

LOCAL = ROOT / "var"
DAYS = 14

SHOWCASE = {
    "meena": dict(segment="residential", customer="Meena (demo persona)", tariff="UP-IL-RES", sites=[dict(
        id="sit_meena", name="Meena's home", subtype="household", transformer_id="dt_01", connection_kw=5.0,
        smart_meter=1, solar_status="existing", pv=dict(kwp=3.0, tilt=20, azimuth=180),
        assets=[("refrigerator", {}, None), ("ac", {}, "ac_controller"), ("geyser", {}, "relay"),
                ("water_pump", {}, "relay"), ("washing_machine", {}, "smart_appliance"),
                ("ev_charger", dict(power_kw=3.3, need_kwh=6.0), "ocpp_charger")])]),
    "orchid.manager": dict(segment="commercial", customer="Orchid Realty (fictional)", tariff="UP-IL-COM", sites=[
        dict(id="sit_orchid_arcade", name="Orchid Arcade (shopping complex)", subtype="shopping_complex",
             transformer_id=None, connection_kw=400.0, contract_demand_kva=350.0, smart_meter=1,
             solar_status="existing", pv=dict(kwp=120.0, tilt=10, azimuth=180),
             assets=[("hvac_zone", dict(power_kw=60.0), "bms"), ("hvac_zone", dict(power_kw=40.0, comfort_max_c=25.0),
                                                                   "bms"),
                     ("refrigeration", {}, "bms"), ("lighting", dict(avg_kw=25.0, from_h=9.0, to_h=22.0), None),
                     ("lifts_emergency", {}, None), ("ev_charger", dict(power_kw=7.4, need_kwh=30.0, plug_in_h=9.0,
                                                                        depart_h=18.0), "ocpp_charger"),
                     ("battery", dict(capacity_kwh=100.0, power_kw=50.0, grid_charging=1), "inverter_bms")]),
        dict(id="sit_sunrise_clinic", name="Sunrise Clinic (hospital wing, safety-constrained)", subtype="hospital",
             transformer_id=None, connection_kw=150.0, contract_demand_kva=120.0, smart_meter=1,
             solar_status="existing", pv=dict(kwp=40.0, tilt=10, azimuth=180),
             assets=[("hospital_critical", {}, None), ("hvac_zone", dict(power_kw=45.0, comfort_max_c=25.0,
                                                                         comfort_min_c=22.0, occupied_from_h=0.0,
                                                                         occupied_to_h=24.0), "bms"),
                     ("refrigeration", dict(power_kw=6.0, comfort_max_c=5.0, comfort_min_c=2.0), "bms"),
                     ("water_pump", dict(power_kw=3.7, pumping_minutes=120, window_from_h=8.0, window_to_h=17.0,
                                         max_runtime_minutes=150), "relay"),
                     ("backup_generator", {}, None)])]),
    "ganga.energy": dict(segment="industrial", customer="Ganga Foods Pvt (fictional)", tariff="UP-IL-IND", sites=[
        dict(id="sit_ganga_unit1", name="Ganga Foods Unit 1 (food processing)", subtype="food_processing",
             transformer_id=None, connection_kw=900.0, contract_demand_kva=700.0, smart_meter=1,
             solar_status="existing", pv=dict(kwp=500.0, tilt=15, azimuth=180),
             assets=[("process_line", {}, None), ("refrigeration", dict(power_kw=40.0, room_c_kwh_per_k=120.0,
                                                                        ua_kw_per_k=2.5), "plc_gateway"),
                     ("air_compressor", {}, "plc_gateway"), ("cooling_tower_pump", {}, "plc_gateway"),
                     ("batch_process", {}, "plc_gateway"), ("process_heating", {}, "plc_gateway"),
                     ("battery", dict(capacity_kwh=250.0, power_kw=125.0, grid_charging=1), "inverter_bms")],
             production=dict(shift="06:00-22:00, 2 shifts", units_per_day=42.0, unit="tonnes"))]),
}
INSTITUTIONAL = [("discom.operator", "discom", "org_demo_discom"), ("sldc.analyst", "sldc", "org_demo_sldc"),
                 ("platform.admin", "admin", "org_platform")]


SHOWCASE_INPUTS = ROOT / "results" / "platform" / "showcase_inputs.json"


def weather_days(day: pd.Timestamp, days=DAYS + 1):
    """NASA POWER Mathura weather for the demo window. Falls back to the published copy (results/platform/
    showcase_inputs.json) so that a public checkout without the downloaded data can rebuild the demo database."""
    idx = pd.date_range(day - pd.Timedelta(days=days - 1), day + pd.Timedelta(days=1), freq="15min", inclusive="left")
    try:
        from ..realdata import weather
        w = weather("Mathura", day.year).reindex(idx)
        return w["ghi"].values.reshape(days, 96), w["temp_air"].values.reshape(days, 96), idx
    except Exception:
        if not SHOWCASE_INPUTS.exists():
            raise
        j = json.loads(SHOWCASE_INPUTS.read_text(encoding="utf-8"))
        if j["demo_day"] != str(day.date()) or len(j["ghi"]) != days:
            raise RuntimeError("published showcase inputs are for another demo day; fetch the public data")
        return np.asarray(j["ghi"], float), np.asarray(j["temp_c"], float), idx


def export_showcase_inputs(day: pd.Timestamp, avg_history=None) -> dict:
    """Publish the aggregate inputs needed to rebuild the demo database without household-level data:
    15 days of public NASA POWER weather and the 150-household AVERAGE profile (an aggregate, never one home)."""
    gh, tp, _ = weather_days(day)
    out = dict(demo_day=str(day.date()), weather_source="NASA POWER hourly (public), Mathura, interpolated to 15 min",
               ghi=np.round(gh, 2).tolist(), temp_c=np.round(tp, 2).tolist(),
               avg_history_label="average of the 150 modelled DT-01 households (aggregate; ESTIMATED)",
               avg_history_kw=None if avg_history is None else np.round(np.asarray(avg_history)[-DAYS:], 4).tolist())
    SHOWCASE_INPUTS.parent.mkdir(parents=True, exist_ok=True)
    SHOWCASE_INPUTS.write_text(json.dumps(out), encoding="utf-8")
    return out


def site_devices(db: DB, site_id: str, temp=None) -> list[dict]:
    devs = []
    for a in db.query("SELECT * FROM assets WHERE site_id = ? AND status = 'active'", (site_id,)):
        p = a["params"]
        if not isinstance(p, dict) or "template" not in p:
            continue
        d = AS.device_model(p["template"], p["values"], a["name"], a["id"], temp_c=temp)
        d["controller"] = a["controller"]
        devs.append(d)
    return devs


def _modelled_history(devs, gh, tp, base_kw, rng):
    """C&I history: fixed loads + habitual flexible use under each day's real temperature, with +-5 % noise."""
    out = []
    for k in range(gh.shape[0]):
        load = np.asarray(base_kw, float).copy()
        for d in devs:
            if d["kind"] == "battery":
                continue
            load += np.clip(habitual(d, tp[k]), 0, None)
        out.append(load * rng.normal(1.0, 0.05, 96))
    return np.array(out)


def seed_showcase(db: DB, ids: dict, day: str | None = None):
    day = pd.Timestamp(day or db.setting("demo_day") or "2020-06-19")
    gh, tp, idx = weather_days(day)
    now = time.time()
    # weather (MEASURED, NASA POWER Mathura)
    db.insert_many("weather", [dict(location="Mathura", ts=t.isoformat(), ghi=float(g), temp_c=float(c),
                                    source="NASA POWER hourly, interpolated to 15 min", data_class="MEASURED")
                               for t, g, c in zip(idx, gh.ravel(), tp.ravel())])
    avg = None
    p = LOCAL / "demo_households.json"
    if p.exists():
        h = np.asarray(json.loads(p.read_text(encoding="utf-8"))["history_kw"], float)          # (days, homes, 96)
        avg = np.nanmean(h, axis=1)                                             # aggregate of 150 homes
        export_showcase_inputs(day, avg)
    elif SHOWCASE_INPUTS.exists() and json.loads(SHOWCASE_INPUTS.read_text(encoding="utf-8")).get("avg_history_kw"):
        avg = np.asarray(json.loads(SHOWCASE_INPUTS.read_text(encoding="utf-8"))["avg_history_kw"], float)
    rng = np.random.default_rng(2026)
    for uname, spec in SHOWCASE.items():
        cid = f"cus_{uname.split('.')[0]}"
        db.insert("customers", dict(id=cid, org_id=None, discom_id=ids["discom"], segment=spec["segment"],
                                    display_name=spec["customer"], consumer_category=spec["segment"],
                                    tariff_id=spec["tariff"], created_at=now, demo=1))
        db.insert("customer_pii", dict(customer_id=cid, legal_name=spec["customer"], phone="(demo)", address="(demo)",
                                       consumer_number="DEMO-" + cid[-6:].upper()))
        for purpose in ("grid_operations", "settlement", "aggregated_reporting", "automation"):
            set_consent(db, cid, purpose, True, "onboarding")
        create_user(db, uname, secrets.token_urlsafe(18), spec["segment"], customer_id=cid, demo=True)
        for s in spec["sites"]:
            db.insert("sites", dict(id=s["id"], customer_id=cid, name=s["name"], subtype=s["subtype"], state="UP",
                                    discom_area="Demo Sub-division 3", lat=27.49, lon=77.67,
                                    transformer_id=s.get("transformer_id"), connection_kw=s["connection_kw"],
                                    contract_demand_kva=s.get("contract_demand_kva"), smart_meter=s["smart_meter"],
                                    solar_status=s["solar_status"],
                                    json=dict(pv=dict(s["pv"], lat=27.49, lon=77.67), production=s.get("production"))))
            db.insert("meters", dict(id=f"mtr_{s['id']}", site_id=s["id"], transformer_id=s.get("transformer_id"),
                                     meter_no=f"SM-{s['id'][-6:].upper()}", kind="consumer", interval_min=15,
                                     import_export=1, protocol="DLMS/COSEM (MOCK adapter)", connector_id=None))
            for j, (kind, vals, ctl) in enumerate(s["assets"]):
                v, cls = AS.field_values(kind, vals)
                t = AS.CATALOGUE[kind]
                db.insert("assets", dict(id=f"ast_{s['id'][4:]}_{j}", site_id=s["id"], kind=kind,
                                         name=t["label"] if kind != "hvac_zone" else f"HVAC zone {j}",
                                         params=dict(template=kind, values=v, data_class=cls), critical=int(t["critical"]),
                                         controllable=int(t["controllable"] and not t["critical"]), controller=ctl,
                                         data_class="USER_ENTERED", status="active"))
            for kind in sorted({c for _, _, c in s["assets"] if c} | {"dlms_meter", "inverter_api"}):
                db.insert("connectors", dict(id=f"con_{s['id'][4:]}_{kind}", kind=kind, site_id=s["id"],
                                             transformer_id=None, mode="mock", status="online", last_seen=now,
                                             json=dict(label="MOCK adapter (same contract as the intended integration)")))
            devs = site_devices(db, s["id"])
            if s["id"] == "sit_meena" and avg is not None:
                hist = np.clip(avg[-DAYS:], 0.05, None)
                src, cls = "average of the 150 modelled DT-01 households (aggregate)", "ESTIMATED"
            else:
                fixed = np.zeros(96)
                hist = _modelled_history(devs, gh[:DAYS], tp[:DAYS], fixed, rng)
                src, cls = "MODELLED from the registered equipment, its operating hours and real temperature", "MODELLED"
            rows = []
            for k in range(DAYS):
                for b in range(96):
                    rows.append(dict(site_id=s["id"], asset_id=None, meter_id=f"mtr_{s['id']}",
                                     ts=idx[k * 96 + b].isoformat(), tz="Asia/Kolkata", quantity="consumption_kw",
                                     unit="kW", value=float(hist[k, b]), source=src, quality="GOOD", data_class=cls))
            db.insert_many("measurements", rows)
    for uname, role, org in INSTITUTIONAL:
        create_user(db, uname, secrets.token_urlsafe(18), role, org_id=org, demo=True)
    # the brief's standing-permission example, on Meena's pump
    from .automation import Automation
    pump = db.one("SELECT id FROM assets WHERE site_id='sit_meena' AND kind='water_pump'")
    Automation(db).create_standing("sit_meena", pump["id"], "meena", (10.0, 16.0), 60,
                                   conditions=["the tank requires filling"], days_valid=30)
