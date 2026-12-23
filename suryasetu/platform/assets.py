"""
Equipment templates for residential, commercial and industrial sites, and the builder that turns a registered asset
(user-entered fields) into a scheduler device model.

Every template states its model kind (scheduler.py), which fields the user enters, defaults (ASSUMED typical values,
editable), whether it is safety-critical (critical assets are NEVER scheduled or switched) and whether it can be
controlled at all. Defaults are typical orders of magnitude, not measurements; the asset register records the data
class of every value (USER_ENTERED / ESTIMATED / MEASURED / MODELLED).
"""
from __future__ import annotations

import numpy as np

BLOCKS = 96
DT_H = 0.25


def hb(h: float) -> int:
    return int(round(h * 4)) % BLOCKS


# field: (default, unit, description)
CATALOGUE = {
    # ------------------------------------------------------------------ residential
    "refrigerator": dict(segments=["residential", "commercial"], model="fixed", critical=True, controllable=False,
                         label="Refrigerator", fields=dict(avg_kw=(0.1, "kW", "average power"))),
    "ac": dict(segments=["residential"], model="thermal", critical=False, controllable=True, label="Air conditioner",
               fields=dict(power_kw=(1.5, "kW", "electrical input at full load"), cop=(3.2, "-", "cooling COP"),
                           comfort_max_c=(27.0, "degC", "warmest acceptable room temperature when occupied"),
                           comfort_min_c=(23.0, "degC", "coolest acceptable"), setpoint_c=(25.0, "degC", "thermostat"),
                           occupied_from_h=(18.0, "h", "occupied from"), occupied_to_h=(7.0, "h", "occupied until"),
                           room_c_kwh_per_k=(1.2, "kWh/K", "room thermal capacity (ESTIMATED)"),
                           ua_kw_per_k=(0.12, "kW/K", "room heat-loss coefficient (ESTIMATED)"))),
    "geyser": dict(segments=["residential"], model="store", critical=False, controllable=True, label="Water heater",
                   fields=dict(power_kw=(2.0, "kW", "element rating"), hot_water_kwh=(2.5, "kWh", "daily hot-water energy"),
                               ready_by_h=(7.0, "h", "hot water needed by"), window_from_h=(5.0, "h", "allowed from"),
                               window_to_h=(17.0, "h", "allowed until"), baseline_start_h=(6.0, "h", "usual start"))),
    "water_pump": dict(segments=["residential", "commercial"], model="store", critical=False, controllable=True,
                       label="Water pump", fields=dict(power_kw=(0.75, "kW", "motor input"),
                                                       pumping_minutes=(60, "min", "daily pumping needed"),
                                                       window_from_h=(10.0, "h", "allowed from"),
                                                       window_to_h=(16.0, "h", "allowed until"),
                                                       baseline_start_h=(19.0, "h", "usual start"),
                                                       max_runtime_minutes=(60, "min", "maximum daily runtime"))),
    "washing_machine": dict(segments=["residential"], model="run", critical=False, controllable=True,
                            label="Washing machine", fields=dict(power_kw=(0.5, "kW", "average power over the cycle"),
                                                                 cycle_minutes=(60, "min", "cycle length (not interruptible)"),
                                                                 window_from_h=(8.0, "h", "allowed from"),
                                                                 window_to_h=(21.0, "h", "allowed until"),
                                                                 baseline_start_h=(19.0, "h", "usual start"))),
    "ev_charger": dict(segments=["residential", "commercial", "industrial"], model="ev", critical=False,
                       controllable=True, label="EV charger",
                       fields=dict(power_kw=(3.3, "kW", "charger rating"), need_kwh=(8.0, "kWh", "energy needed"),
                                   plug_in_h=(19.0, "h", "plugged in at"), depart_h=(7.5, "h", "ready by"))),
    "battery": dict(segments=["residential", "commercial", "industrial"], model="battery", critical=False,
                    controllable=True, label="Battery",
                    fields=dict(capacity_kwh=(5.0, "kWh", "usable capacity"), power_kw=(2.5, "kW", "charge/discharge"),
                                soc0=(0.5, "-", "state of charge at midnight"), soc_min=(0.1, "-", "minimum SoC"),
                                soc_max=(0.95, "-", "maximum SoC"),
                                degradation_rs_kwh=(1.5, "Rs/kWh", "wear cost per kWh discharged (ASSUMED)"),
                                grid_charging=(0, "0/1", "may charge from the grid"))),
    "other_fixed": dict(segments=["residential", "commercial", "industrial"], model="fixed", critical=False,
                        controllable=False, label="Other equipment (not flexible)",
                        fields=dict(avg_kw=(0.2, "kW", "average power"), from_h=(0.0, "h", "on from"),
                                    to_h=(24.0, "h", "on until"))),
    # ------------------------------------------------------------------ commercial
    "hvac_zone": dict(segments=["commercial"], model="thermal", critical=False, controllable=True,
                      label="HVAC / chiller zone (pre-cooling)",
                      fields=dict(power_kw=(40.0, "kW", "electrical input"), cop=(3.0, "-", "system COP"),
                                  comfort_max_c=(26.0, "degC", "max during occupancy"), comfort_min_c=(22.0, "degC", ""),
                                  setpoint_c=(24.0, "degC", ""), occupied_from_h=(9.0, "h", ""),
                                  occupied_to_h=(19.0, "h", ""), room_c_kwh_per_k=(60.0, "kWh/K", "ESTIMATED"),
                                  ua_kw_per_k=(5.0, "kW/K", "ESTIMATED"))),
    "refrigeration": dict(segments=["commercial", "industrial"], model="thermal", critical=False, controllable=True,
                          label="Refrigeration / cold room (safe band)",
                          fields=dict(power_kw=(8.0, "kW", ""), cop=(2.0, "-", ""), comfort_max_c=(4.0, "degC",
                                      "food-safety maximum (hard limit in operations)"), comfort_min_c=(1.0, "degC", ""),
                                      setpoint_c=(2.5, "degC", ""), room_c_kwh_per_k=(15.0, "kWh/K", "ESTIMATED"),
                                      ua_kw_per_k=(0.35, "kW/K", "ESTIMATED"),
                                      ambient_c=(30.0, "degC", "temperature around the cold room (indoors)"))),
    "lighting": dict(segments=["commercial"], model="fixed", critical=False, controllable=False, label="Lighting",
                     fields=dict(avg_kw=(15.0, "kW", ""), from_h=(8.0, "h", ""), to_h=(20.0, "h", ""))),
    "lifts_emergency": dict(segments=["commercial"], model="fixed", critical=True, controllable=False,
                            label="Lifts, fire and emergency systems (critical)",
                            fields=dict(avg_kw=(6.0, "kW", ""), from_h=(0.0, "h", ""), to_h=(24.0, "h", ""))),
    "hospital_critical": dict(segments=["commercial"], model="fixed", critical=True, controllable=False,
                              label="Hospital critical load (never controlled)",
                              fields=dict(avg_kw=(30.0, "kW", ""), from_h=(0.0, "h", ""), to_h=(24.0, "h", ""))),
    "backup_generator": dict(segments=["commercial", "industrial"], model="fixed", critical=True, controllable=False,
                             label="Backup generator (outage use only; not dispatched)", fields=dict(avg_kw=(0.0, "kW", ""))),
    # ------------------------------------------------------------------ industrial
    "process_line": dict(segments=["industrial"], model="fixed", critical=True, controllable=False,
                         label="Production line (on the production schedule)",
                         fields=dict(avg_kw=(180.0, "kW", ""), from_h=(6.0, "h", "shift start"),
                                     to_h=(22.0, "h", "shift end"))),
    "air_compressor": dict(segments=["industrial"], model="store", critical=False, controllable=True,
                           label="Air compressor + receiver",
                           fields=dict(power_kw=(55.0, "kW", ""), demand_kw=(30.0, "kW-equiv",
                                       "air demand during the shift"), shift_from_h=(6.0, "h", ""),
                                       shift_to_h=(22.0, "h", ""), buffer_kwh=(20.0, "kWh-equiv",
                                       "usable receiver pressure band"), min_run_minutes=(30, "min", ""))),
    "cooling_tower_pump": dict(segments=["industrial"], model="store", critical=False, controllable=True,
                               label="Cooling tower / utility water pump",
                               fields=dict(power_kw=(22.0, "kW", ""), pumping_minutes=(480, "min", "daily"),
                                           window_from_h=(6.0, "h", ""), window_to_h=(20.0, "h", ""),
                                           baseline_start_h=(14.0, "h", ""), max_runtime_minutes=(600, "min", ""))),
    "batch_process": dict(segments=["industrial"], model="run", critical=False, controllable=True,
                          label="Movable batch process (e.g. grinding, mixing)",
                          fields=dict(power_kw=(75.0, "kW", ""), cycle_minutes=(120, "min", "batch length"),
                                      window_from_h=(6.0, "h", "within the shift"), window_to_h=(22.0, "h", ""),
                                      baseline_start_h=(18.0, "h", "usual start"))),
    "process_heating": dict(segments=["industrial"], model="store", critical=False, controllable=True,
                            label="Electric process heating with thermal storage",
                            fields=dict(power_kw=(60.0, "kW", ""), heat_kwh=(240.0, "kWh", "daily heat demand"),
                                        storage_kwh=(150.0, "kWh", "storage"), window_from_h=(0.0, "h", ""),
                                        window_to_h=(24.0, "h", ""), baseline_start_h=(6.0, "h", ""))),
}


def field_values(kind: str, given: dict | None) -> tuple[dict, dict]:
    """Merge user fields with defaults; record which values were entered and which are defaults (ESTIMATED)."""
    t = CATALOGUE[kind]
    given = given or {}
    vals, cls = {}, {}
    for f, (default, unit, _) in t["fields"].items():
        if f in given and given[f] is not None and given[f] != "":
            vals[f] = float(given[f])
            cls[f] = "USER_ENTERED"
        else:
            vals[f] = float(default)
            cls[f] = "ESTIMATED"
    return vals, cls


def _profile(avg, a, b):
    m = np.zeros(BLOCKS)
    if b > a:
        m[hb(a):hb(b) if b < 24 else BLOCKS] = avg
    elif b < a:
        m[hb(a):] = avg
        m[:hb(b)] = avg
    return m


def device_model(kind: str, values: dict, name: str | None = None, asset_id: str | None = None,
                 temp_c=None) -> dict:
    """Scheduler device dict for one asset."""
    t = CATALOGUE[kind]
    v = values
    nm = name or t["label"]
    base = dict(kind=t["model"], name=nm, id=asset_id or nm, asset_type=kind, critical=t["critical"],
                controllable=t["controllable"] and not t["critical"])
    if t["model"] == "fixed":
        if kind == "refrigerator":
            prof = np.full(BLOCKS, v["avg_kw"])
        else:
            prof = _profile(v["avg_kw"], v.get("from_h", 0.0), v.get("to_h", 24.0))
        return dict(base, params=dict(profile_kw=prof.tolist()))
    if t["model"] == "thermal":
        occ = [hb(v["occupied_from_h"]), hb(v["occupied_to_h"])] if "occupied_from_h" in v else None
        return dict(base, params=dict(power_kw=v["power_kw"], cop=v["cop"], c_kwh_per_k=v["room_c_kwh_per_k"],
                                      ua_kw_per_k=v["ua_kw_per_k"], comfort_max_c=v["comfort_max_c"],
                                      comfort_min_c=v["comfort_min_c"], setpoint_c=v["setpoint_c"],
                                      t0_c=v["setpoint_c"], occupied=occ,
                                      unoccupied_max_c=v["comfort_max_c"] + {"ac": 12.0, "hvac_zone": 6.0}.get(kind, 0.0),
                                      baseline_on=occ, ambient_c=v.get("ambient_c"),
                                      safety_band=kind == "refrigeration"))     # cold chain: food-safety band
    if t["model"] == "run":
        n = max(1, int(round(v["cycle_minutes"] / 15)))
        return dict(base, params=dict(power_kw=v["power_kw"], n_blocks=n, interruptible=False,
                                      window=[hb(v["window_from_h"]), hb(v["window_to_h"])],
                                      baseline_start=hb(v["baseline_start_h"])))
    if t["model"] == "ev":
        return dict(base, params=dict(power_kw=v["power_kw"], need_kwh=v["need_kwh"], eff=0.92,
                                      plugged=[hb(v["plug_in_h"]), hb(v["depart_h"])]))
    if t["model"] == "battery":
        return dict(base, params=dict(capacity_kwh=v["capacity_kwh"], power_kw=v["power_kw"], soc0=v["soc0"],
                                      soc_min=v["soc_min"], soc_max=v["soc_max"],
                                      degradation_rs_kwh=v["degradation_rs_kwh"],
                                      grid_charging=bool(v["grid_charging"])))
    if t["model"] == "store":
        if kind == "water_pump" or kind == "cooling_tower_pump":
            need = v["power_kw"] * v["pumping_minutes"] / 60.0          # tank deficit in pump-kWh
            return dict(base, params=dict(power_kw=v["power_kw"], eff=1.0, level0_kwh=0.0, level_min_kwh=0.0,
                                          level_max_kwh=need * 1.5, level_target_kwh=need, draw_kw=[0.0] * BLOCKS,
                                          window=[hb(v["window_from_h"]), hb(v["window_to_h"])],
                                          baseline_start=hb(v["baseline_start_h"]),
                                          max_runtime_blocks=int(np.ceil(v["max_runtime_minutes"] / 15)),
                                          on_off=True))
        if kind == "geyser":
            draw = np.zeros(BLOCKS)
            r = hb(v["ready_by_h"])
            draw[r:r + 4] = v["hot_water_kwh"] / (4 * DT_H)             # drawn in the hour after ready-by
            return dict(base, params=dict(power_kw=v["power_kw"], eff=0.95, level0_kwh=0.3, level_min_kwh=0.0,
                                          level_max_kwh=v["hot_water_kwh"] * 1.4, level_target_kwh=0.3,
                                          draw_kw=draw.tolist(), loss_kwh_per_block=0.005,
                                          window=[hb(v["window_from_h"]), hb(v["window_to_h"])],
                                          baseline_start=hb(v["baseline_start_h"]), on_off=True))
        if kind == "air_compressor":
            draw = _profile(v["demand_kw"], v["shift_from_h"], v["shift_to_h"])
            return dict(base, params=dict(power_kw=v["power_kw"], eff=1.0, level0_kwh=v["buffer_kwh"] * 0.6,
                                          level_min_kwh=0.0, level_max_kwh=v["buffer_kwh"],
                                          level_target_kwh=v["buffer_kwh"] * 0.6, draw_kw=draw.tolist(),
                                          window=None, baseline_start=hb(v["shift_from_h"]), on_off=False))
        if kind == "process_heating":
            draw = _profile(v["heat_kwh"] / 16.0, 6.0, 22.0)
            return dict(base, params=dict(power_kw=v["power_kw"], eff=0.98, level0_kwh=v["storage_kwh"] * 0.5,
                                          level_min_kwh=v["storage_kwh"] * 0.1, level_max_kwh=v["storage_kwh"],
                                          level_target_kwh=v["storage_kwh"] * 0.5, draw_kw=draw.tolist(),
                                          loss_kwh_per_block=0.2, window=[hb(v["window_from_h"]),
                                                                          hb(v["window_to_h"])],
                                          baseline_start=hb(v["baseline_start_h"]), on_off=False))
    raise ValueError(kind)


def habitual_store_fix(dev):
    """Store devices with a continuous demand (compressor, process heat) follow the demand in the habitual case."""
    p = dev["params"]
    if dev["kind"] == "store" and not p.get("on_off", True):
        return np.asarray(p["draw_kw"], float) / p.get("eff", 1.0) + p.get("loss_kwh_per_block", 0.0) / DT_H
    return None


def catalogue_for(segment: str) -> dict:
    return {k: dict(label=v["label"], model=v["model"], critical=v["critical"], controllable=v["controllable"],
                    fields={f: dict(default=d, unit=u, help=h) for f, (d, u, h) in v["fields"].items()})
            for k, v in CATALOGUE.items() if segment in v["segments"]}
