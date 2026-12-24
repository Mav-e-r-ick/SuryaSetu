"""
SuryaSetu equipment intelligence catalogue.

One common schema for every asset (COMMON), plus a type library (TYPES) that fixes each type's flexibility class,
default parameters (ASSUMED until the customer edits them), the parameters the planner needs, control interfaces and
safety rules. Flexibility classes:

    A  Shiftable              changes when it runs, not what it delivers
    B  Thermally flexible     changes consumption within a temperature band
    C  Curtailable            temporarily reduces power within approved limits
    D  Storage                absorbs or releases energy within reserve and power limits
    E  Process-flexible       re-timed only inside strict, site-specific process limits
    F  Essential / monitored  never shifted or interrupted automatically (locked)

Essential status is decided by the type and the customer, never by size. Locked types cannot be made flexible by a
parameter edit; they need a different type (for example "non-essential lighting" vs "emergency lighting").
"""
from __future__ import annotations

import copy
import time

CLASSES = {
    "A": ("Shiftable", "Can run at a different time without changing the service delivered."),
    "B": ("Thermally flexible", "Can change consumption for a while within a temperature or comfort band."),
    "C": ("Curtailable", "Can reduce power for a limited time within approved limits; the reduced energy is avoided, not shifted."),
    "D": ("Storage", "Can store and release energy within reserve, power and warranty limits."),
    "E": ("Process-flexible", "Can be re-timed only inside site-specific process limits."),
    "F": ("Essential or monitored", "Locked: never shifted or interrupted automatically."),
}

STATES = ["Not connected", "Connected but monitoring only", "Eligible for scheduling", "Available for flexibility", "Recommended",
          "Awaiting approval", "Approved", "Scheduled", "Command sent", "Command acknowledged", "Action observed", "Unavailable",
          "Rejected", "Manually overridden", "Failed safely"]

INTERFACES = {
    "none": "No control interface (monitoring by meter only)",
    "smart_plug": "Smart plug / relay (OEM app or local API)",
    "ocpp": "OCPP 1.6J charge point",
    "oem_api": "Manufacturer cloud API",
    "modbus": "Modbus TCP/RTU",
    "sunspec": "SunSpec Modbus (inverter / battery)",
    "bacnet": "BACnet/IP via the building management system",
    "ir": "Infrared / Wi-Fi AC controller",
    "plc": "Plant PLC / DCS (read-only unless operator-approved)",
}

# Common attributes every asset carries (value None = unknown until measured or configured).
COMMON = ["asset_id", "site_id", "category", "type", "name", "manufacturer", "model", "rated_kw", "measured_kw", "phase",
          "status", "operating_hours", "min_run_min", "max_run_min", "min_down_min", "max_starts_day", "cycle_kwh", "deadline",
          "availability_window", "priority", "criticality", "constraint_text", "flex_class", "control_interface", "telemetry",
          "automation_permitted", "manual_override", "data_confidence", "updated", "essential", "flex_enabled", "params"]

# type -> definition. params: default values (ASSUMED); req: params the planner needs.
T = dict
TYPES = {
    # ---------------- residential: cooling and heating
    "split_ac": T(cat="Cooling and heating", segment="home", cls="B", label="Split AC (inverter)", rated_kw=1.6, icon="ac", iface="ir",
                  params=dict(setpoint_c=25.0, min_c=23.0, max_c=27.0, occupied_from=13, occupied_to=24, cop=3.2, thermal_kwh_per_c=1.8, loss_kw_per_c=0.12, inverter=True, min_on_min=15, policy="precool_only"),
                  rule="Default policy: pre-cool only — the room is never allowed warmer than your setpoint. Using the full comfort band needs your explicit approval of the 'comfort band' policy."),
    "window_ac": T(cat="Cooling and heating", segment="home", cls="B", label="Window AC (fixed speed)", rated_kw=1.5, icon="ac", iface="ir",
                   params=dict(setpoint_c=25.0, min_c=23.0, max_c=27.0, occupied_from=13, occupied_to=24, cop=2.6, thermal_kwh_per_c=1.8, loss_kw_per_c=0.12, inverter=False, min_on_min=15),
                   rule="Fixed-speed compressor: only setpoint advice; no automatic cycling (compressor protection)."),
    "air_cooler": T(cat="Cooling and heating", segment="home", cls="F", label="Air cooler", rated_kw=0.2, icon="fan", iface="none", params={}, rule="Comfort device; monitored only."),
    "room_heater": T(cat="Cooling and heating", segment="home", cls="B", label="Room heater", rated_kw=2.0, icon="flame", iface="smart_plug", params=dict(setpoint_c=21.0, min_c=19.0, max_c=23.0), rule="Comfort band applies; never left running unattended by automation."),
    "heat_pump": T(cat="Cooling and heating", segment="home", cls="B", label="Heat pump", rated_kw=1.8, icon="ac", iface="oem_api", params=dict(setpoint_c=24.0, min_c=22.0, max_c=26.0), rule="Comfort band applies."),
    "ceiling_fan": T(cat="Cooling and heating", segment="home", cls="F", label="Ceiling fans", rated_kw=0.25, icon="fan", iface="none", params={}, rule="Comfort device; monitored only."),
    "ventilation": T(cat="Cooling and heating", segment="home", cls="F", label="Ventilation / exhaust", rated_kw=0.1, icon="wind", iface="none", params={}, rule="Air quality; monitored only."),
    # ---------------- residential: water
    "water_pump": T(cat="Water", segment="home", cls="A", label="Overhead tank pump", rated_kw=0.75, icon="pump", iface="smart_plug",
                    params=dict(flow_lpm=40.0, tank_l=1000.0, level_l=600.0, min_level_l=250.0, demand_l_day=900.0, demand_profile="home", earliest=5, latest=22),
                    rule="Schedules pumping so the tank never falls below the minimum level; storage is finite."),
    "borewell_pump": T(cat="Water", segment="home", cls="A", label="Borewell pump", rated_kw=1.1, icon="pump", iface="smart_plug",
                       params=dict(flow_lpm=55.0, tank_l=2000.0, level_l=1200.0, min_level_l=500.0, demand_l_day=900.0, demand_profile="home", earliest=5, latest=22),
                       rule="Tank minimum level always kept."),
    "pressure_pump": T(cat="Water", segment="home", cls="F", label="Pressure pump", rated_kw=0.5, icon="pump", iface="none", params={}, rule="Runs on demand for water pressure; monitored only."),
    "geyser": T(cat="Water", segment="home", cls="B", label="Water heater (geyser)", rated_kw=2.0, icon="geyser", iface="smart_plug",
                params=dict(tank_l=25.0, ready_by=7, hot_c=55.0, min_c=45.0, standby_loss_c_h=1.5, inlet_c=22.0),
                rule="Hot water must be ready by your chosen time; heating may move earlier, never later."),
    # ---------------- residential: EV
    "ev_ac_charger": T(cat="Electric vehicle", segment="home", cls="A", label="EV home charger (AC)", rated_kw=3.3, icon="ev", iface="oem_api",
                       params=dict(battery_kwh=30.0, soc_pct=40.0, target_pct=80.0, plug_in=18, departure=8, usual_start=18, eff=0.9, min_kw=1.4, max_kw=3.3, bidirectional=False, priority="high"),
                       rule="Your departure charge is guaranteed if power allows; otherwise the usual charging is kept. No vehicle-to-home or vehicle-to-grid unless hardware supports it."),
    "ev_smart_charger": T(cat="Electric vehicle", segment="home", cls="A", label="Smart EV charger (OCPP)", rated_kw=7.4, icon="ev", iface="ocpp",
                          params=dict(battery_kwh=40.0, soc_pct=35.0, target_pct=85.0, plug_in=18, departure=8, usual_start=18, eff=0.92, min_kw=1.4, max_kw=7.4, bidirectional=False, priority="high"),
                          rule="Departure requirement first; bidirectional use never assumed."),
    # ---------------- residential: appliances
    "washing_machine": T(cat="Appliances", segment="home", cls="A", label="Washing machine", rated_kw=0.5, icon="washer", iface="smart_plug",
                         params=dict(cycle_min=90, cycle_kwh=0.75, earliest=7, deadline=20, quiet_from=22, quiet_to=7, usual_start=19), rule="Runs once in your window, finishing before the deadline and outside quiet hours."),
    "dishwasher": T(cat="Appliances", segment="home", cls="A", label="Dishwasher", rated_kw=1.2, icon="washer", iface="smart_plug",
                    params=dict(cycle_min=120, cycle_kwh=1.1, earliest=10, deadline=23, quiet_from=23, quiet_to=6, usual_start=21), rule="Runs once, done by the deadline."),
    "dryer": T(cat="Appliances", segment="home", cls="A", label="Clothes dryer", rated_kw=2.2, icon="washer", iface="smart_plug",
               params=dict(cycle_min=60, cycle_kwh=2.0, earliest=9, deadline=21, quiet_from=22, quiet_to=7, usual_start=20), rule="Runs once in your window."),
    "refrigerator": T(cat="Appliances", segment="home", cls="F", label="Refrigerator", rated_kw=0.15, icon="fridge", iface="none", params=dict(min_c=2.0, max_c=5.0),
                      rule="Food safety: monitored only, never interrupted (thermal constraint 2–5 °C)."),
    "freezer": T(cat="Appliances", segment="home", cls="F", label="Freezer", rated_kw=0.12, icon="fridge", iface="none", params=dict(min_c=-22.0, max_c=-15.0), rule="Food safety: monitored only."),
    "microwave": T(cat="Appliances", segment="home", cls="F", label="Microwave", rated_kw=1.2, icon="bulb", iface="none", params={}, rule="Cooking follows your meals, not the tariff."),
    "induction": T(cat="Appliances", segment="home", cls="F", label="Induction cooktop", rated_kw=2.0, icon="flame", iface="none", params={}, rule="Cooking follows your meals, not the tariff."),
    "water_purifier": T(cat="Appliances", segment="home", cls="F", label="Water purifier", rated_kw=0.06, icon="water", iface="none", params={}, rule="Drinking water: monitored only."),
    "lighting_home": T(cat="Appliances", segment="home", cls="F", label="Lighting and sockets", rated_kw=0.4, icon="bulb", iface="none", params={}, rule="Monitored only."),
    "medical_home": T(cat="Appliances", segment="home", cls="F", label="Medical equipment", rated_kw=0.3, icon="shield", iface="none", params={}, rule="Life-critical: always locked."),
    # ---------------- storage
    "home_battery": T(cat="Solar and storage", segment="home", cls="D", label="Home battery / inverter", rated_kw=2.5, icon="battery", iface="sunspec",
                      params=dict(capacity_kwh=5.0, soc_pct=50.0, max_charge_kw=2.5, max_discharge_kw=2.5, rte=0.9, min_reserve_pct=10.0, backup_reserve_pct=20.0, export_allowed=False, wear_inr_kwh=2.0),
                      rule="Never below your backup reserve; manufacturer charge and discharge limits apply."),
    # ---------------- commercial: HVAC
    "chiller": T(cat="HVAC", segment="business", cls="B", label="Chiller plant", rated_kw=600.0, icon="chiller", iface="bacnet",
                 params=dict(setpoint_c=24.0, min_c=22.5, max_c=25.5, open_from=10, open_to=22, cop=4.5, thermal_kwh_per_c=900.0, loss_kw_per_c=160.0, min_load_pct=30.0, precool_h=2, min_on_min=30, policy="precool_only"),
                 rule="Pre-cooling within the occupied setpoint band; minimum load and run time respected; sequencing stays with the BMS."),
    "chw_pump": T(cat="HVAC", segment="business", cls="F", label="Chilled-water pumps", rated_kw=90.0, icon="pump", iface="bacnet", params={}, rule="Follows the chiller; monitored."),
    "cooling_tower": T(cat="HVAC", segment="business", cls="F", label="Cooling-tower fans", rated_kw=80.0, icon="fan", iface="bacnet", params={}, rule="Follows the chiller; monitored."),
    "ahu": T(cat="HVAC", segment="business", cls="C", label="AHU / FCU fans", rated_kw=180.0, icon="fan", iface="bacnet",
             params=dict(max_reduction_pct=15.0, max_duration_min=60, window_from=17, window_to=22, recovery_min=30), rule="Fan-speed limit only within ventilation and comfort limits."),
    "vrf": T(cat="HVAC", segment="business", cls="B", label="VRF system", rated_kw=120.0, icon="ac", iface="bacnet", params=dict(setpoint_c=24.0, min_c=23.0, max_c=25.5), rule="Setpoint band only."),
    "ventilation_safety": T(cat="HVAC", segment="business", cls="F", label="Safety and smoke ventilation", rated_kw=150.0, icon="shield", iface="none", params={}, rule="Life safety: locked."),
    # ---------------- commercial: refrigeration
    "cold_room": T(cat="Refrigeration", segment="business", cls="B", label="Cold room", rated_kw=40.0, icon="chiller", iface="modbus",
                   params=dict(setpoint_c=3.0, min_c=1.0, max_c=4.0, cop=2.2, thermal_kwh_per_c=60.0, loss_kw_per_c=3.0, ambient_c=30.0, product_sensitivity="high"),
                   rule="Food safety first: pre-chilling only within 1–4 °C; never warmer than the product limit."),
    "display_refrigeration": T(cat="Refrigeration", segment="business", cls="F", label="Display refrigeration", rated_kw=250.0, icon="fridge", iface="none", params={}, rule="Product integrity: locked."),
    # ---------------- commercial: water
    "water_treatment": T(cat="Water", segment="business", cls="E", label="Water treatment plant", rated_kw=20.0, icon="water", iface="plc",
                         params=dict(run_h=1.0, earliest=6, latest_end=22, usual_start=16), rule="Daily treatment must complete within the approved window."),
    "domestic_pumps_biz": T(cat="Water", segment="business", cls="A", label="Domestic water transfer pumps", rated_kw=15.0, icon="pump", iface="modbus",
                            params=dict(flow_lpm=600.0, tank_l=50000.0, level_l=30000.0, min_level_l=12000.0, demand_l_day=60000.0, demand_profile="business", earliest=5, latest=23),
                            rule="Overhead tank minimum level always kept."),
    "stp": T(cat="Water", segment="business", cls="F", label="Sewage treatment", rated_kw=30.0, icon="water", iface="none", params={}, rule="Regulatory process: monitored."),
    # ---------------- commercial: lighting
    "lighting_nonessential": T(cat="Lighting", segment="business", cls="C", label="Non-essential lighting (decorative, common areas)", rated_kw=60.0, icon="bulb", iface="bacnet",
                               params=dict(max_reduction_pct=30.0, max_duration_min=180, window_from=18, window_to=22), rule="Dimming only in approved windows."),
    "lighting_indoor": T(cat="Lighting", segment="business", cls="F", label="Indoor lighting (occupied areas)", rated_kw=220.0, icon="bulb", iface="bacnet", params={}, rule="Monitored."),
    "lighting_emergency": T(cat="Lighting", segment="business", cls="F", label="Emergency lighting", rated_kw=10.0, icon="shield", iface="none", params={}, rule="Legally required: locked."),
    # ---------------- commercial: EV
    "ev_fleet": T(cat="EV charging", segment="business", cls="A", label="EV charging group", rated_kw=66.0, icon="ev", iface="ocpp",
                  params=dict(chargers=6, charger_kw=11.0, group_limit_kw=40.0, sessions=[dict(arrive=10, depart=18, kwh=22.0), dict(arrive=11, depart=17, kwh=18.0), dict(arrive=12, depart=20, kwh=25.0),
                                                                                         dict(arrive=14, depart=21, kwh=15.0), dict(arrive=17, depart=22, kwh=12.0), dict(arrive=18, depart=23, kwh=10.0)], eff=0.92, usual="charge on arrival"),
                  rule="Every session reaches its energy by departure; the group never exceeds its distribution limit."),
    # ---------------- commercial: vertical transport, IT, safety, generation
    "lifts": T(cat="Vertical transport", segment="business", cls="F", label="Lifts", rated_kw=110.0, icon="lift", iface="none", params={}, rule="Passenger service: monitored only; OEM approval needed for any control."),
    "escalators": T(cat="Vertical transport", segment="business", cls="F", label="Escalators", rated_kw=110.0, icon="escalator", iface="none", params={}, rule="Passenger safety: monitored only."),
    "it_load": T(cat="IT and communication", segment="business", cls="F", label="IT and communications", rated_kw=80.0, icon="server", iface="none", params={}, rule="Essential communication: locked."),
    "fire_protection": T(cat="Life safety", segment="business", cls="F", label="Fire protection systems", rated_kw=20.0, icon="shield", iface="none", params={}, rule="Life safety: locked."),
    "commercial_bess": T(cat="Solar and storage", segment="business", cls="D", label="Battery energy storage", rated_kw=100.0, icon="battery", iface="modbus",
                         params=dict(capacity_kwh=200.0, soc_pct=50.0, max_charge_kw=100.0, max_discharge_kw=100.0, rte=0.9, min_reserve_pct=10.0, backup_reserve_pct=20.0, export_allowed=False, wear_inr_kwh=3.0),
                         rule="Reserve and power limits always respected."),
    "diesel_generator": T(cat="Solar and storage", segment="business", cls="F", label="Diesel generator (backup)", rated_kw=500.0, icon="flame", iface="none", params={},
                          rule="Backup only. Never scheduled to cut the electricity bill: fuel, emissions, wear and operating rules are not modelled."),
    # ---------------- industrial (SITE-300 model; not generalised)
    "process_critical": T(cat="Process", segment="industry", cls="F", label="Critical process equipment", rated_kw=1000.0, icon="factory", iface="plc", params={}, rule="Synthesis, compressors, steam, utilities, safety: locked."),
    "packing_line": T(cat="Process", segment="industry", cls="E", label="Downstream packing block", rated_kw=400.0, icon="pkg", iface="plc",
                      params=dict(run_h=2.0, buffer_t=500.0, buffer_min_t=0.0, buffer_max_t=1000.0, usual_start=18.0, earliest=10, latest_end=16,
                                  block_plan=False),
                      rule="Re-timed only within the plant's product-buffer model (0–1000 t). block_plan: planned as one block in the site MILP "
                           "(Business real-proof backtest, window earliest..latest_end); otherwise re-timed by the Surya300 process engine."),
}

PLANNED = {"split_ac", "window_ac", "water_pump", "borewell_pump", "geyser", "ev_ac_charger", "ev_smart_charger", "washing_machine", "dishwasher", "dryer",
           "home_battery", "chiller", "ahu", "cold_room", "water_treatment", "domestic_pumps_biz", "lighting_nonessential", "ev_fleet", "commercial_bess", "packing_line"}


class ValidationError(ValueError):
    pass


def catalogue(segment: str | None = None) -> dict:
    out = []
    for k, v in TYPES.items():
        if segment and v["segment"] not in (segment, "industry" if segment == "business" else segment):
            continue
        out.append(dict(type=k, label=v["label"], category=v["cat"], segment=v["segment"], flex_class=v["cls"], class_name=CLASSES[v["cls"]][0],
                        rated_kw=v["rated_kw"], icon=v["icon"], control_interface=v["iface"], interface_label=INTERFACES[v["iface"]],
                        params=copy.deepcopy(v["params"]), rule=v["rule"], planned=k in PLANNED, locked=v["cls"] == "F"))
    return dict(types=out, classes={k: dict(name=a, meaning=b) for k, (a, b) in CLASSES.items()}, states=STATES, interfaces=INTERFACES, common=COMMON)


def _num(v, name, lo=None, hi=None):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValidationError(f"{name} must be a number")
    if x != x or (lo is not None and x < lo) or (hi is not None and x > hi):
        raise ValidationError(f"{name} must be between {lo} and {hi}")
    return x


RANGES = dict(rated_kw=(0, 20000), setpoint_c=(-30, 40), min_c=(-30, 40), max_c=(-30, 40), tank_l=(1, 1e7), level_l=(0, 1e7), min_level_l=(0, 1e7),
              flow_lpm=(0.1, 1e5), demand_l_day=(0, 1e7), battery_kwh=(1, 300), soc_pct=(0, 100), target_pct=(0, 100), plug_in=(0, 23), departure=(0, 23),
              eff=(0.5, 1), min_kw=(0, 500), max_kw=(0.1, 500), cycle_min=(15, 480), cycle_kwh=(0, 100), earliest=(0, 23), deadline=(1, 24), usual_start=(0, 23),
              capacity_kwh=(0.5, 1e5), max_charge_kw=(0.1, 1e4), max_discharge_kw=(0.1, 1e4), rte=(0.5, 1), min_reserve_pct=(0, 100), backup_reserve_pct=(0, 100),
              occupied_from=(0, 23), occupied_to=(1, 24), open_from=(0, 23), open_to=(1, 24), max_reduction_pct=(0, 50), max_duration_min=(15, 480),
              window_from=(0, 23), window_to=(1, 24), ready_by=(0, 23), hot_c=(30, 75), group_limit_kw=(1, 1e4), chargers=(1, 200), charger_kw=(1, 400), run_h=(0.25, 12),
              latest_end=(1, 24), quiet_from=(0, 24), quiet_to=(0, 24), cop=(0.5, 8), thermal_kwh_per_c=(0.01, 1e5), loss_kw_per_c=(0.001, 1e4), min_load_pct=(0, 100),
              precool_h=(0, 6), wear_inr_kwh=(0, 50), latest=(1, 24), hot_by=(0, 23))


def make_asset(site_id: str, type_: str, asset_id: str, overrides: dict | None = None) -> dict:
    """Build a validated asset record from a type and the customer's overrides."""
    if type_ not in TYPES:
        raise ValidationError(f"unknown equipment type {type_}")
    d = TYPES[type_]
    o = dict(overrides or {})
    params = copy.deepcopy(d["params"])
    for k, v in (o.pop("params", None) or {}).items():
        if k not in params:
            raise ValidationError(f"{k} is not a parameter of {d['label']}")
        if isinstance(params[k], bool):
            params[k] = bool(v)
        elif isinstance(params[k], (int, float)):
            lo, hi = RANGES.get(k, (None, None))
            params[k] = _num(v, k, lo, hi)
        elif isinstance(params[k], list):
            if not isinstance(v, list):
                raise ValidationError(f"{k} must be a list")
            params[k] = v
        else:
            params[k] = str(v)
    essential = bool(o.pop("essential", d["cls"] == "F"))
    flex_enabled = bool(o.pop("flex_enabled", d["cls"] != "F"))
    if d["cls"] == "F" and flex_enabled:
        raise ValidationError(f"{d['label']} is essential or monitored-only and cannot be made flexible")
    if essential:
        flex_enabled = False
    a = dict(asset_id=asset_id, site_id=site_id, category=d["cat"], type=type_, name=o.pop("name", d["label"]), manufacturer=o.pop("manufacturer", None),
             model=o.pop("model", None), rated_kw=_num(o.pop("rated_kw", d["rated_kw"]), "rated_kw", 0, 20000), measured_kw=None, phase=o.pop("phase", "1-phase" if d["segment"] == "home" else "3-phase"),
             status="Connected but monitoring only" if d["iface"] == "none" else "Not connected", operating_hours=o.pop("operating_hours", None),
             min_run_min=params.get("min_on_min") or params.get("cycle_min"), max_run_min=params.get("max_duration_min"), min_down_min=params.get("min_on_min"),
             max_starts_day=1 if d["cls"] in ("A", "E") else None, cycle_kwh=params.get("cycle_kwh"), deadline=params.get("deadline") or params.get("departure") or params.get("ready_by"),
             availability_window=_window(params), priority=o.pop("priority", "normal"), criticality="essential" if essential else ("monitored" if d["cls"] == "F" else "flexible"),
             constraint_text=d["rule"], flex_class=d["cls"], control_interface=d["iface"], telemetry="none (meter-level only)", automation_permitted=False,
             manual_override=True, data_confidence="ASSUMED defaults" if not overrides else "CUSTOMER CONFIGURED", updated=time.strftime("%Y-%m-%dT%H:%M:%S+05:30"),
             essential=essential, flex_enabled=flex_enabled, params=params, icon=d["icon"], label=d["label"])
    if o:
        raise ValidationError(f"unknown fields: {', '.join(o)}")
    _check(a)
    return a


def _window(p):
    for a, b in (("plug_in", "departure"), ("earliest", "deadline"), ("window_from", "window_to"), ("occupied_from", "occupied_to"), ("open_from", "open_to"), ("earliest", "latest")):
        if a in p and b in p:
            return f"{int(p[a]):02d}:00–{int(p[b]) % 24:02d}:00"
    return None


def _check(a):
    p = a["params"]
    if "min_c" in p and "max_c" in p and not p["min_c"] < p["max_c"]:
        raise ValidationError("minimum temperature must be below maximum temperature")
    if "setpoint_c" in p and "min_c" in p and not p["min_c"] <= p["setpoint_c"] <= p["max_c"]:
        raise ValidationError("setpoint must lie inside the comfort band")
    if "min_level_l" in p and not p["min_level_l"] < p["tank_l"]:
        raise ValidationError("minimum tank level must be below tank capacity")
    if "level_l" in p and p["level_l"] > p["tank_l"]:
        raise ValidationError("current level cannot exceed tank capacity")
    if "plug_in" in p and "usual_start" in p and not in_window_h(p["plug_in"], p["departure"], p["usual_start"]):
        raise ValidationError("usual charging start must be while the vehicle is plugged in")
    if "min_kw" in p and "max_kw" in p and p["min_kw"] > p["max_kw"]:
        raise ValidationError("minimum charging power exceeds maximum")
    if "backup_reserve_pct" in p and p["backup_reserve_pct"] < p["min_reserve_pct"]:
        raise ValidationError("backup reserve cannot be below the minimum reserve")
    if "bidirectional" in p and p["bidirectional"]:
        raise ValidationError("bidirectional charging needs certified hardware and approvals; it cannot be enabled in this build")
    if "policy" in p and p["policy"] not in ("precool_only", "comfort_band"):
        raise ValidationError("policy must be precool_only or comfort_band")
    if "earliest" in p and "deadline" in p and p["earliest"] >= p["deadline"]:
        raise ValidationError("earliest start must be before the deadline")


def in_window_h(a, b, h):
    a, b, h = a % 24, b % 24, h % 24
    return a <= h < b if a < b else (h >= a or h < b)


def update_asset(a: dict, changes: dict) -> dict:
    o = dict(changes or {})
    base = dict(name=a["name"], manufacturer=a["manufacturer"], model=a["model"], rated_kw=a["rated_kw"], priority=a["priority"],
                essential=a["essential"], flex_enabled=a["flex_enabled"], params=dict(a["params"]))
    for k, v in o.items():
        if k == "params":
            base["params"].update(v)
        elif k in base:
            base[k] = v
        else:
            raise ValidationError(f"{k} cannot be edited")
    new = make_asset(a["site_id"], a["type"], a["asset_id"], base)
    new["status"] = a["status"]
    new["data_confidence"] = "CUSTOMER CONFIGURED"
    return new
