"""
SuryaSetu V3 facility cases: residential, commercial and industrial sites built from the equipment and process library
(suryasetu.v3.library) and scheduled with the existing site MILP (suryasetu.platform.scheduler, unchanged).

Every case is a design-day model: one summer weekday (2020-06-19, Mathura weather from NASA POWER), equipment sizes and
schedules from the library's engineering ranges and, for commercial buildings, an annual energy calibrated against the
BEE Energy Performance Index for the building type (SR11). Nothing here is a measured site: data class
MODELLED_FROM_REAL_INPUTS (weather, tariff windows) with ASSUMED equipment parameters.

run_case(case_id, approvals=None, failures=None) returns
  strategies A-E (the scheduler's own comparison: habitual, tariff-only, solar-only, static timers, SuryaSetu),
  the flexibility funnel (kW and kWh kept apart), the process / load breakdown, constraint checks and financials.
"""
from __future__ import annotations

import copy
import time

import numpy as np
import pandas as pd

from ..platform import balance as BAL
from ..platform import economics as ECO
from ..platform import scheduler as SCH
from ..platform.solar import pv_ac_kw
from . import library as LIB

DAY = pd.Timestamp("2020-06-19")
LAT, LON = 27.49, 77.67                       # Mathura
BLOCKS, DT_H = 96, 0.25
EVENING = (72, 92)                            # 18:00-23:00, the distribution peak window used throughout SuryaSetu
SOLAR = (36, 64)                              # 09:00-16:00


def hb(h):
    return int(round(h * 4)) % BLOCKS


def _prof(kw, a, b):
    m = np.zeros(BLOCKS)
    A, Bb = hb(a), hb(b) if b < 24 else BLOCKS
    if b >= 24 or Bb > A:
        m[A:Bb] = kw
    else:
        m[A:] = kw
        m[:Bb] = kw
    return m


# ---------------------------------------------------------------------------------------------- device builders
def fixed(lib, name, kw, a=0, b=24, profile=None):
    e = LIB.BY_ID[lib]
    p = np.asarray(profile, float) if profile is not None else _prof(kw, a, b)
    return dict(kind="fixed", name=name, id=name, lib=lib, critical=e["critical"], controllable=False,
                params=dict(profile_kw=p.tolist()))


def thermal(lib, name, kw, cop, occ, band, c_per_kw=1.5, ua_per_kw=0.125, setpoint=None, ambient=None, safety=False,
            unocc_rise=6.0):
    lo, hi = band
    sp = setpoint if setpoint is not None else (lo + hi) / 2
    return dict(kind="thermal", name=name, id=name, lib=lib, critical=False, controllable=True,
                params=dict(power_kw=kw, cop=cop, c_kwh_per_k=c_per_kw * kw, ua_kw_per_k=ua_per_kw * kw,
                            comfort_max_c=hi, comfort_min_c=lo, setpoint_c=sp, t0_c=sp,
                            occupied=None if occ is None else [hb(occ[0]), hb(occ[1])],
                            unoccupied_max_c=hi + (0.0 if safety else unocc_rise), baseline_on=None if occ is None
                            else [hb(occ[0]), hb(occ[1])], ambient_c=ambient, safety_band=safety))


def store(lib, name, kw, need_kwh, window, start_h, cap_kwh=None, draw=None, level0=0.0, on_off=True, eff=1.0,
          max_hours=None):
    """A buffer (tank, silo, ice bank, receiver) filled by the device and drawn by use. need_kwh = net fill over the day
    (end level - start level + draws)."""
    d = np.zeros(BLOCKS) if draw is None else np.asarray(draw, float)
    target = level0 + need_kwh - d.sum() * DT_H
    p = dict(power_kw=kw, eff=eff, level0_kwh=level0, level_min_kwh=0.0,
             level_max_kwh=cap_kwh if cap_kwh is not None else max(need_kwh, 1.0) * 1.5,
             level_target_kwh=max(target, 0.0), draw_kw=d.tolist(),
             window=None if window is None else [hb(window[0]), hb(window[1])], baseline_start=hb(start_h),
             on_off=on_off)
    if max_hours:
        p["max_runtime_blocks"] = int(np.ceil(max_hours * 4))
    return dict(kind="store", name=name, id=name, lib=lib, critical=False, controllable=True, params=p)


def run(lib, name, kw, hours, window, start_h, interruptible=False, min_run_h=None):
    n = max(1, int(round(hours * 4)))
    p = dict(power_kw=kw, n_blocks=n, interruptible=interruptible, window=[hb(window[0]), hb(window[1])],
             baseline_start=hb(start_h))
    if min_run_h:
        p["min_run"] = max(1, int(round(min_run_h * 4)))
    return dict(kind="run", name=name, id=name, lib=lib, critical=False, controllable=True, params=p)


def ev(lib, name, kw, need, plug, depart):
    return dict(kind="ev", name=name, id=name, lib=lib, critical=False, controllable=True,
                params=dict(power_kw=kw, need_kwh=need, eff=0.92, plugged=[hb(plug), hb(depart)]))


def battery(lib, name, kwh, kw, grid=False):
    return dict(kind="battery", name=name, id=name, lib=lib, critical=False, controllable=True,
                params=dict(capacity_kwh=kwh, power_kw=kw, soc0=0.5, soc_min=0.1, soc_max=0.95,
                            degradation_rs_kwh=2.0, grid_charging=grid))


# ---------------------------------------------------------------------------------------------- tariffs
def tariff_ci():
    """UP C&I with the reported summer ToD (UPERC FY2026-27 as reported: -15 % 07-16 h, +15 % 19-02 h). Rates ASSUMED.
    Behind-the-meter PV settled by net billing at an ASSUMED Rs 3.0/kWh for exports."""
    t = copy.deepcopy(BAL.tariff("UP-CI-TOD-REPORTED"))
    t["settlement"] = dict(mode="net_billing", export_rate_rs_kwh=3.0, max_kw=5000.0)
    t["id"] = "UP-CI-TOD-REPORTED/net-billing"
    return t


def tariff_res():
    return copy.deepcopy(BAL.tariff("UP-IL-RES"))


# ---------------------------------------------------------------------------------------------- cases
def _office():
    occ = (9, 19)
    return dict(id="office", segment="commercial", name="Office building, 20,000 m² (composite climate, >50 % AC)",
                area_m2=20000, epi=179, epi_src="BEE office EPI, composite, >50 % AC: 179 kWh/m²/yr (SR11)",
                kwp=300, contract_kw=1600, tariff="ci",
                devices=[thermal("com_chiller", "Chiller plant (incl. CHW pumps)", 750, 3.6, occ, (22.5, 26.0)),
                         thermal("com_vrf", "VRF zones (meeting rooms, server-side offices)", 120, 3.2, occ, (23, 26)),
                         fixed("com_ahu", "AHUs and ventilation fans", 100, 8, 20),
                         fixed("com_lighting", "Lighting", 110, 8, 20),
                         fixed("com_lighting", "Plug loads and IT (office)", 170, 8, 20),
                         fixed("com_lighting", "Night base (security, servers, exterior)", 45, 0, 24),
                         fixed("com_lifts", "Lifts, fire and life-safety systems", 60, 7, 22),
                         store("com_pumps", "Domestic water transfer pumps", 22, 22 * 4, (6, 18), 7.0),
                         ev("com_ev_fleet", "Staff EV chargers (10 × 7.4 kW)", 74, 220, 9.5, 18.0)])


def _hotel():
    return dict(id="hotel", segment="commercial", name="Business hotel, 180 rooms, 15,000 m² (above 3-star)",
                area_m2=15000, epi=290, epi_src="BEE hotel benchmark, composite, above 3-star: 290 kWh/m²/yr (SR11; "
                "table mapping read from the BEE flyer, medium confidence)",
                kwp=150, contract_kw=1200, tariff="ci",
                devices=[thermal("com_chiller", "Chiller plant (guest rooms + public areas)", 600, 3.4, (0, 24),
                                 (22.5, 25.5)),
                         fixed("com_ahu", "AHUs, kitchen exhaust, ventilation", 90, 0, 24),
                         fixed("com_lighting", "Lighting and guest-room loads", 110, 0, 24),
                         fixed("com_lighting", "Kitchen (electric) and restaurant", 60, 6, 23),
                         fixed("com_lifts", "Lifts, fire and life-safety systems", 45, 0, 24),
                         run("com_laundry", "Laundry batch A (washer-extractors + dryer)", 90, 3.0, (7, 22), 17.0),
                         run("com_laundry", "Laundry batch B", 90, 3.0, (7, 22), 20.0),
                         store("com_hw_hp", "Heat-pump hot water + storage", 60, 360, (0, 24), 4.0, cap_kwh=480,
                               draw=_prof(30, 6, 10) + _prof(30, 19, 23), level0=200)])


def _hospital():
    return dict(id="hospital", segment="commercial", name="Multispecialty hospital, 300 beds, 25,000 m²",
                area_m2=25000, epi=327, epi_src="BEE indicative EPI table, composite: 327 kWh/m²/yr read as hospitals "
                "(flyer table order; LOW confidence mapping)", kwp=250, contract_kw=2200, tariff="ci",
                devices=[fixed("com_hospital_critical", "ICU, OT, imaging, critical HVAC (never controlled)", 650, 0, 24),
                         thermal("com_chiller", "Chiller share for non-clinical areas (OPD, admin)", 450, 3.4,
                                 (8, 20), (23, 26)),
                         fixed("com_lighting", "Wards, lighting, general loads", 300, 0, 24),
                         fixed("com_lifts", "Lifts, fire and life-safety", 70, 0, 24),
                         run("com_laundry", "Laundry", 110, 4.0, (7, 21), 16.0),
                         store("com_hw_hp", "Hot water (heat pump + tank)", 80, 520, (0, 24), 3.0, cap_kwh=700,
                               draw=_prof(25, 5, 23), level0=300),
                         store("com_pumps", "Water transfer pumps", 30, 150, (6, 18), 6.0)])


def _mall():
    occ = (10, 22)
    return dict(id="mall", segment="commercial", name="Shopping mall, 40,000 m²", area_m2=40000, epi=264,
                epi_src="BEE shopping-mall EPI, composite: 264 kWh/m²/yr (SR11)", kwp=500, contract_kw=4500,
                tariff="ci",
                devices=[thermal("com_chiller", "Chiller plant (common areas + anchor stores)", 2200, 3.6, occ,
                                 (23.0, 26.0), c_per_kw=2.2),
                         fixed("com_ahu", "AHUs and car-park ventilation", 260, 9, 23),
                         fixed("com_lighting", "Lighting (common areas, signage)", 300, 9, 23),
                         fixed("com_lighting", "Tenant loads", 600, 10, 22),
                         fixed("com_lifts", "Escalators, lifts, fire systems", 160, 9, 23),
                         fixed("com_lighting", "Night base", 120, 0, 24),
                         ev("com_ev_fleet", "Visitor EV chargers (8 × 22 kW)", 176, 600, 11.0, 22.0)])


def _warehouse():
    return dict(id="warehouse", segment="commercial", name="Logistics warehouse, 30,000 m², 2 shifts",
                area_m2=30000, epi=None, epi_src="no BEE benchmark for warehouses: ASSUMED", kwp=800, contract_kw=600,
                tariff="ci",
                devices=[fixed("com_lighting", "High-bay LED lighting", 120, 6, 22),
                         fixed("ind_process_line", "Conveyors and sortation", 140, 6, 22),
                         fixed("com_ahu", "Ventilation and office HVAC", 60, 8, 20),
                         ev("com_ev_fleet", "Electric forklifts and tuggers (24 × 3 kW chargers)", 72, 380, 14.0, 23.5),
                         ev("com_ev_fleet", "Delivery EV fleet (12 × 7.4 kW)", 89, 420, 19.0, 6.0),
                         battery("ind_battery", "Battery 400 kWh / 200 kW", 400, 200)])


def _cold_chain_wh():
    return dict(id="coldchain", segment="commercial", name="Cold-chain distribution warehouse (multi-temperature)",
                area_m2=6000, epi=None, epi_src="no BEE benchmark: ASSUMED", kwp=200, contract_kw=500, tariff="ci",
                devices=[thermal("ind_cold_room", "Chilled rooms 2-4 °C", 160, 2.4, None, (2.0, 4.0), c_per_kw=3.0,
                                 ua_per_kw=0.02, setpoint=3.0, ambient=32.0, safety=True),
                         thermal("ind_cold_room", "Frozen rooms −20 to −18 °C (narrow band)", 120, 1.6, None,
                                 (-20.0, -18.0), c_per_kw=3.0, ua_per_kw=0.012, setpoint=-19.0, ambient=32.0,
                                 safety=True),
                         fixed("com_lighting", "Dock, lighting, offices", 45, 6, 22),
                         ev("com_ev_fleet", "Reefer-truck shore power / EV vans", 60, 260, 20.0, 5.0)])


def _steel():
    return dict(id="steel", segment="industrial", sector="steel",
                name="Secondary steel melt shop: 2 × 1,500 kW induction furnaces (6 t), 2 shifts + night",
                kwp=1000, contract_kw=4200, tariff="ci",
                production="≈ 24 heats/week per furnace target; 5 heats/day each on the design day; ≈ 625 kWh/t",
                devices=[run("ind_if_melt", "Furnace 1 melting (5 heats × 2.5 h)", 1500, 12.5, (0, 24), 6.0,
                             interruptible=True, min_run_h=2.5),
                         run("ind_if_melt", "Furnace 2 melting (5 heats × 2.5 h)", 1500, 12.5, (0, 24), 8.0,
                             interruptible=True, min_run_h=2.5),
                         fixed("ind_if_holding", "Holding / superheat and furnace auxiliaries (never curtailed)", 160,
                               0, 24),
                         store("ind_scrap_prep", "Scrap shearing and baling (feeds the furnaces)", 220, 220 * 8,
                               (6, 22), 8.0, cap_kwh=220 * 12),
                         fixed("ind_rolling_aux", "Cooling-water pumps, fume extraction, cranes", 380, 0, 24),
                         store("ind_aux_compressed_air", "Air compressors + receivers", 90, 60 * 24, None, 0.0,
                               cap_kwh=110, draw=_prof(60, 0, 24), level0=60, on_off=False)])


def _cement():
    return dict(id="cement", segment="industrial", sector="cement",
                name="Cement grinding unit: 1 × 3,000 kW finish mill, 4,000 t cement silo capacity",
                kwp=1500, contract_kw=5200, tariff="ci",
                production="≈ 1,600 t/day cement despatched 06:00-22:00; grinding ≈ 36 kWh/t; silo 4,000 t",
                devices=[store("ind_cement_mill", "Cement finish mill (fills cement silos)", 3000, 57600,
                               None, 0.0, cap_kwh=4000 * 36, level0=57600, draw=_prof(3600, 6, 22), max_hours=22),
                         store("ind_crusher", "Clinker/gypsum handling and conveyors", 350, 350 * 10, (6, 22), 6.0,
                               cap_kwh=350 * 16),
                         fixed("ind_packing", "Packing plant and despatch", 420, 6, 22),
                         fixed("ind_process_line", "Mill auxiliaries always on (lube, separator standby, lighting)",
                               280, 0, 24),
                         store("ind_aux_compressed_air", "Compressed air + receivers", 150, 90 * 24, None, 0.0,
                               cap_kwh=180, draw=_prof(90, 0, 24), level0=100, on_off=False)])


def _fertiliser():
    return dict(id="fertiliser", segment="industrial", sector="fertiliser",
                name="Urea complex utilities block (process-critical loads fixed; auxiliaries only)",
                kwp=2000, contract_kw=14000, tariff="ci",
                production="ammonia/urea synthesis continuous; only auxiliaries considered",
                devices=[fixed("ind_ammonia_loop", "Ammonia/urea synthesis, syngas & CO2 compressors (process-critical)",
                               9500, 0, 24),
                         fixed("ind_cw_pumps", "Process cooling-water pumps (safety-related)", 1200, 0, 24),
                         store("ind_water_treatment", "Raw- and DM-water treatment, filling storage tanks", 650,
                               650 * 16, None, 0.0, cap_kwh=650 * 20, level0=650 * 6, draw=_prof(433.3, 0, 24)),
                         store("ind_aux_compressed_air", "Instrument/plant air compressors + receivers", 400, 320 * 24,
                               None, 0.0, cap_kwh=260, draw=_prof(320, 0, 24), level0=150, on_off=False),
                         store("ind_etp", "Effluent treatment transfer pumps (equalisation tank)", 120, 120 * 12,
                               None, 10.0, cap_kwh=120 * 16),
                         run("ind_batch_process", "Bagging / product conveying batch (warehouse transfer)", 300, 6.0,
                             (6, 22), 16.0, interruptible=True, min_run_h=2.0)])


def _textile():
    return dict(id="textile", segment="industrial", sector="textile",
                name="Textile processing mill (spinning + dyeing + finishing), 3 shifts",
                kwp=800, contract_kw=3500, tariff="ci",
                production="spinning continuous; dyeing in batches; finishing line 2 shifts",
                devices=[fixed("ind_spinning", "Ring frames and preparatory (continuous)", 1400, 0, 24),
                         fixed("ind_humidification", "Humidification plant", 260, 0, 24),
                         fixed("ind_stenter", "Stenter and finishing line drives", 300, 6, 22),
                         run("ind_dyeing", "Jet dyeing lot 1 (drives, pumps)", 160, 5.0, (6, 22), 15.0),
                         run("ind_dyeing", "Jet dyeing lot 2", 160, 5.0, (6, 22), 17.0),
                         store("ind_etp", "ETP transfer pumping and part of aeration (equalisation tank)", 180,
                               180 * 14, None, 12.0, cap_kwh=180 * 18),
                         store("ind_aux_compressed_air", "Compressors + receivers", 200, 115 * 24, None, 0.0,
                               cap_kwh=150, draw=_prof(115, 0, 24), level0=90, on_off=False)])


def _dairy():
    return dict(id="dairy", segment="industrial", sector="dairy",
                name="Dairy plant, 200,000 l/day: milk reception, chilling with ice bank, processing",
                kwp=600, contract_kw=1800, tariff="ci",
                production="milk reception 05:00-09:00 and 16:00-20:00",
                devices=[store("ind_milk_chilling", "Ice-bank refrigeration (builds ice for milk chilling)", 450,
                               450 * 14, None, 22.0, cap_kwh=450 * 18, level0=450 * 8,
                               draw=_prof(700, 5, 9) + _prof(700, 16, 20)),
                         fixed("ind_pasteuriser", "Pasteurisers, homogenisers, separators (food safety)", 380, 6, 22),
                         thermal("ind_cold_room", "Finished-product cold rooms 2-4 °C", 220, 2.4, None, (2.0, 4.0),
                                 c_per_kw=3.0, ua_per_kw=0.02, setpoint=3.0, ambient=32.0, safety=True),
                         run("ind_cip", "CIP cycle (after morning run)", 90, 2.0, (10, 16), 10.0),
                         run("ind_cip", "CIP cycle (after evening run)", 90, 2.0, (20, 24), 21.0),
                         fixed("ind_process_line", "Packing lines, utilities, lighting", 300, 5, 23),
                         store("ind_aux_compressed_air", "Compressors + receivers", 75, 45 * 24, None, 0.0,
                               cap_kwh=60, draw=_prof(45, 0, 24), level0=35, on_off=False)])


def _coldstore():
    return dict(id="coldstore", segment="industrial", sector="cold storage",
                name="Bulk potato cold store, 10,000 t (2-4 °C), storage season",
                kwp=400, contract_kw=700, tariff="ci",
                production="storage season Mar-Nov; product mass ≈ 10,000 t",
                devices=[thermal("ind_cold_room", "Ammonia refrigeration, chambers 1-4 (product mass)", 420, 2.6, None,
                                 (2.0, 4.0), c_per_kw=12.0, ua_per_kw=0.03, setpoint=3.0, ambient=36.0, safety=True),
                         fixed("com_ahu", "Air circulation fans and humidification", 70, 0, 24),
                         fixed("com_lighting", "Lighting, office, loading", 25, 6, 20)])


def _home():
    return dict(id="home", segment="residential", name="Household with 3 kWp rooftop PV, EV, AC and water heater",
                kwp=3.0, contract_kw=5.0, tariff="res",
                devices=[thermal("res_ac", "Bedroom AC (1.5 TR)", 1.5, 3.2, (18, 7), (23.0, 27.0), c_per_kw=0.8,
                                 ua_per_kw=0.08, setpoint=25.0, unocc_rise=12.0),
                         store("res_geyser", "Water heater 25 l", 2.0, 2.5, (5, 17), 6.0, cap_kwh=3.5,
                               draw=_prof(2.5, 7, 8) * 1.0, level0=0.3),
                         store("res_pump", "Overhead-tank pump", 0.75, 0.75, (10, 16), 19.0, cap_kwh=1.2),
                         run("res_washer", "Washing machine", 0.5, 1.0, (8, 21), 19.0),
                         ev("res_ev", "EV (3.3 kW charger)", 3.3, 8.0, 19.0, 7.5),
                         fixed("res_fridge", "Refrigerator", 0.12, 0, 24),
                         fixed("res_fan_light", "Fans, lighting, TV", 0.35, 18, 24),
                         fixed("res_fan_light", "Day loads", 0.25, 7, 18),
                         fixed("res_cooking", "Induction cooking", 1.4, 19.5, 20.5)])


CASES = {c["id"]: c for c in (_home(), _office(), _hotel(), _hospital(), _mall(), _warehouse(), _cold_chain_wh(),
                              _steel(), _cement(), _fertiliser(), _textile(), _dairy(), _coldstore())}

CAPEX = {   # ASSUMED controls and integration cost per case (Rs) and annual O&M; labelled as such everywhere
    "home": (6000, 300), "office": (900000, 90000), "hotel": (700000, 70000), "hospital": (800000, 80000),
    "mall": (1200000, 120000), "warehouse": (600000, 60000), "coldchain": (500000, 50000),
    "steel": (1500000, 150000), "cement": (2000000, 200000), "fertiliser": (2500000, 250000),
    "textile": (1200000, 120000), "dairy": (900000, 90000), "coldstore": (600000, 60000)}
EQUIV_DAYS = {"residential": 150, "commercial": 250, "industrial": 280}   # ASSUMED design-day equivalents per year


# ---------------------------------------------------------------------------------------------- weather and PV
_W = {}


def weather():
    if not _W:
        try:
            from ..platform.seed import weather_days
            gh, tp, _ = weather_days(DAY, days=2)
            _W["ghi"], _W["temp"] = np.asarray(gh[-1], float), np.asarray(tp[-1], float)
        except Exception:                      # public data not downloaded: use the published copy of the same day
            import json
            from ..platform.seed import SHOWCASE_INPUTS
            j = json.loads(SHOWCASE_INPUTS.read_text(encoding="utf-8"))
            if j["demo_day"] != str(DAY.date()):
                raise
            _W["ghi"], _W["temp"] = np.asarray(j["ghi"][-1], float), np.asarray(j["temp_c"][-1], float)
    return _W["ghi"], _W["temp"]


def pv_profile(kwp):
    ghi, temp = weather()
    return np.asarray(pv_ac_kw(ghi, temp, DAY.dayofyear, kwp, LAT, LON), float)


# ---------------------------------------------------------------------------------------------- runner
def _ev_kwh(x, w=EVENING):
    return float(np.asarray(x, float)[w[0]:w[1]].sum() * DT_H)


def run_case(case_id: str, approvals: dict | None = None, failures: list | None = None, pv_scale: float = 1.0,
             network_signal: float = 0.0, pv_kw=None, temp_c=None, fixed_scale: float = 1.0,
             device_overrides: dict | None = None, remove_devices: list | None = None,
             extra_devices: list | None = None, case: dict | None = None) -> dict:
    """Schedule one case. approvals: {device name: False} removes a device from the optimisation (it keeps its
    habitual schedule). failures: device names whose commands fail on the day (SIMULATED delivery)."""
    t0 = time.time()
    c = case or CASES[case_id]
    ghi, temp = weather()
    if temp_c is not None:
        temp = np.asarray(temp_c, float)
    pv = (np.asarray(pv_kw, float) if pv_kw is not None else pv_profile(c["kwp"])) * pv_scale
    tariff = tariff_ci() if c["tariff"] == "ci" else tariff_res()
    approvals = approvals or {}
    failures = set(failures or [])
    devs = [d for d in copy.deepcopy(c["devices"]) if d["name"] not in set(remove_devices or [])]
    devs += copy.deepcopy(extra_devices or [])
    for d in devs:
        for k, v in (device_overrides or {}).get(d["name"], {}).items():
            d["params"][k] = v
        if d["kind"] == "fixed" and not d["critical"] and fixed_scale != 1.0:
            d["params"]["profile_kw"] = (np.asarray(d["params"]["profile_kw"], float) * fixed_scale).tolist()
    approved, held = [], []
    for d in devs:
        if d["kind"] != "fixed" and approvals.get(d["name"], True) is False:
            h = SCH.habitual(d, temp)
            held.append(dict(kind="fixed", name=d["name"], id=d["id"], lib=d["lib"], critical=False,
                             controllable=False, held=True, params=dict(profile_kw=h.tolist())))
        else:
            approved.append(d)
    model_devs = approved + held
    base = np.zeros(BLOCKS)
    monthly = 30 * float(sum(SCH.habitual(d, temp).sum() for d in devs) * DT_H)
    th_kw = sum(d["params"]["power_kw"] for d in approved if d["kind"] == "thermal")
    weights = dict(comfort=50.0 * max(1.0, th_kw / 1.5))     # comfort penalty scales with plant size: effectively hard
    congestion = None
    if network_signal:                                       # DISCOM evening signal (ASSUMED adder, Rs/kWh, 18-23 h)
        add = np.zeros(BLOCKS)
        add[EVENING[0]:EVENING[1]] = float(network_signal)
        congestion = dict(adder_rs_kwh=add.tolist())
    cmp = SCH.compare(model_devs, base, pv, temp, tariff, monthly_kwh=monthly, connected_kw=c["contract_kw"],
                      contract_kw=c["contract_kw"], weights=weights, congestion=congestion)
    st = cmp["strategies"]
    flex = [d for d in model_devs if d["kind"] != "fixed"]
    A, E = st["A"], st.get("E")
    # ------------------------------------------------------------------ delivery (SIMULATED): failed devices stay on A
    dev_A = [np.asarray(x, float) for x in A["device_kw"]]
    dev_E = [np.asarray(x, float) for x in E["device_kw"]] if E else dev_A
    dev_D = [a if d["name"] in failures else e for d, a, e in zip(flex, dev_A, dev_E)]
    fixed_kw = sum((np.asarray(d["params"]["profile_kw"], float) for d in model_devs if d["kind"] == "fixed"),
                   np.zeros(BLOCKS))
    delivered = SCH.evaluate(flex, dev_D, fixed_kw, pv, tariff, monthly, c["contract_kw"]) if E else None
    # ------------------------------------------------------------------ funnel (kWh in the evening window; kW at A's evening peak block)
    all_dev = copy.deepcopy(devs)
    hab_all = {d["name"]: SCH.habitual(d, temp) for d in all_dev}
    pk = EVENING[0] + int(np.argmax(np.asarray(A["import_kw"])[EVENING[0]:EVENING[1]]))
    def tier(names):
        e = sum(_ev_kwh(hab_all[n]) for n in names)
        k = sum(float(hab_all[n][pk]) for n in names)
        return dict(kwh=e, kw=k, devices=sorted(names))
    noncrit = [d["name"] for d in all_dev if not d["critical"] and d["kind"] != "fixed" or
               (d["kind"] == "fixed" and not d["critical"] and LIB.BY_ID[d["lib"]]["flex_class"] in
                ("CURTAILABLE", "MODULATING"))]
    tech = [d["name"] for d in all_dev if d["kind"] != "fixed" and d["controllable"] and d["kind"] != "battery"]
    appr = [n for n in tech if approvals.get(n, True) is not False]
    red = {}
    for d, a, e in zip(flex, dev_A, dev_E):
        if d["kind"] == "battery":
            continue
        red[d["name"]] = (_ev_kwh(a) - _ev_kwh(e), float(a[pk] - e[pk]))
    selected = [n for n in appr if red.get(n, (0, 0))[0] > 0.01]
    sched_kwh = sum(max(red[n][0], 0.0) for n in selected)
    _evmax = lambda x: float(np.max(np.asarray(x, float)[EVENING[0]:EVENING[1]]))
    sched_kw = _evmax(A["import_kw"]) - _evmax(E["import_kw"]) if E else 0.0
    deliv_kwh = sum(max(red[n][0], 0.0) for n in selected if n not in failures)
    deliv_kw = _evmax(A["import_kw"]) - _evmax(delivered["import_kw"]) if delivered else 0.0
    rebound = float(np.clip(np.asarray(E["import_kw"]) - np.asarray(A["import_kw"]), 0, None).sum() * DT_H) if E else 0
    funnel = [dict(stage="Theoretical", **tier(noncrit), note="all non-critical equipment operating in the evening window"),
              dict(stage="Technically available", **tier(tech), note="controllable interface and movable within its own limits"),
              dict(stage="Customer approved", **tier(appr), note="approved by the site (standing permission or plan approval)"),
              dict(stage="Economically selected", **tier(selected), note="moved by the optimiser because it lowers the bill"),
              dict(stage="Scheduled", kwh=sched_kwh, kw=sched_kw, devices=selected,
                   note="kWh: evening energy moved out by selected devices; kW: reduction of the site's evening peak import (can be negative if load moves within the window)"),
              dict(stage="Delivered (simulated)", kwh=deliv_kwh, kw=deliv_kw,
                   devices=[n for n in selected if n not in failures], note="SIMULATED execution; failed commands stay on the habitual schedule"),
              dict(stage="Verified", kwh=None, kw=None, devices=[],
                   note="not field-verified: no metered site. M&V method is defined; values appear only with metered data")]
    # ------------------------------------------------------------------ breakdown, financials, checks
    groups = {}
    for d in all_dev:
        e = LIB.BY_ID[d["lib"]]
        g = "critical / process" if d["critical"] else e["flex_class"].replace("_", " ").lower()
        groups.setdefault(g, 0.0)
        groups[g] += float(hab_all[d["name"]].sum() * DT_H)
    day_saving = (A["bill_rs"] - E["bill_rs"]) if E else 0.0
    day_saving_deliv = (A["bill_rs"] - delivered["bill"]["total_rs"]) if delivered else 0.0
    yrs = 10 if c["segment"] != "residential" else 8
    capex, om = CAPEX[case_id]
    ann = day_saving * EQUIV_DAYS[c["segment"]]
    fin = ECO.appraise(capex, ann, yrs, rate=0.10, om_per_year=om)
    fin.update(capex_rs=capex, om_rs=om, annual_saving_rs=ann, equivalent_days=EQUIV_DAYS[c["segment"]],
               life_years=yrs, max_annual_platform_fee_rs=max(0.0, ann - om - capex / yrs),
               basis="ASSUMED controls/integration capex and O&M; design-day saving × ASSUMED equivalent days; "
                     "10 % discount rate; platform fee excluded (no published price): the last figure is the fee at "
                     "which simple annual benefit reaches zero")
    energy_A = float(np.asarray(A["load_kw"]).sum() * DT_H)
    checks = dict(energy_balanced=bool(E["balanced"]) if E else None,
                  contract_respected=bool(max(E["import_kw"]) <= c["contract_kw"] + 1e-6) if E else None,
                  critical_untouched=all(np.allclose(np.asarray(d["params"]["profile_kw"]), hab_all[d["name"]])
                                         for d in model_devs if d["kind"] == "fixed" and not d.get("held")),
                  energy_A_kwh=energy_A, energy_E_kwh=float(np.asarray(E["load_kw"]).sum() * DT_H) if E else None,
                  comfort_violation_kh_E=E["comfort_violation_kh"] if E else None,
                  comfort_violation_kh_A=A["comfort_violation_kh"])
    if c.get("area_m2") and c.get("epi"):
        annual_model = energy_A * EQUIV_DAYS["commercial"] * 1.0 + energy_A * 0.6 * (365 - EQUIV_DAYS["commercial"])
        checks["epi_check"] = dict(model_kwh_m2_yr=annual_model / c["area_m2"], benchmark=c["epi"],
                                   ratio=annual_model / c["area_m2"] / c["epi"],
                                   note="summer design day × 250 + 60 % on other days (ASSUMED) vs BEE EPI")
    labels = dict(weather="REAL_WEATHER (NASA POWER Mathura 2020)", equipment="ASSUMED (library engineering ranges)",
                  tariff=tariff.get("label", tariff["id"]), schedule="MODELLED", delivery="SIMULATED",
                  verification="NOT AVAILABLE (no metered site)")
    devices = []
    for d, a, e in zip(flex, dev_A, dev_E):
        L = LIB.BY_ID[d["lib"]]
        devices.append(dict(name=d["name"], lib=d["lib"], kind=d["kind"], flex_class=L["flex_class"],
                            control=L["control"], habitual_kw=a.round(3).tolist(), plan_kw=e.round(3).tolist(),
                            evening_kwh_A=_ev_kwh(a), evening_kwh_E=_ev_kwh(e), energy_kwh_A=float(a.sum() * DT_H),
                            energy_kwh_E=float(e.sum() * DT_H), failed=d["name"] in failures,
                            approved=approvals.get(d["name"], True) is not False))
    for d in model_devs:
        if d["kind"] == "fixed":
            L = LIB.BY_ID[d["lib"]]
            devices.append(dict(name=d["name"], lib=d["lib"], kind="fixed", flex_class=L["flex_class"],
                                control=L["control"], critical=d["critical"], held=bool(d.get("held")),
                                habitual_kw=np.asarray(d["params"]["profile_kw"]).round(3).tolist(),
                                energy_kwh_A=float(np.sum(d["params"]["profile_kw"]) * DT_H)))
    return dict(case=dict({k: v for k, v in c.items() if k != "devices"}), tariff=dict(id=tariff["id"],
                label=tariff.get("label"), tod=tariff.get("tod")), pv_kw=pv.round(3).tolist(),
                temp_c=np.asarray(temp).round(2).tolist(), peak_block=pk,
                strategies={k: {kk: (np.round(vv, 3).tolist() if isinstance(vv, list) and kk != "device_kw" else vv)
                                for kk, vv in v.items() if kk != "device_kw"} for k, v in st.items()},
                infeasible=cmp["infeasible"], delivered=dict(
                    import_kw=np.round(delivered["import_kw"], 3).tolist(), bill_rs=delivered["bill"]["total_rs"],
                    saving_rs=day_saving_deliv) if delivered else None,
                funnel=funnel, breakdown_kwh=groups, devices=devices, financial=fin, checks=checks,
                rebound_kwh=rebound, day_saving_rs=day_saving, network_signal=network_signal, labels=labels, runtime_s=round(time.time() - t0, 1),
                failures=sorted(failures))


def catalogue():
    return [dict(id=k, segment=v["segment"], sector=v.get("sector"), name=v["name"], kwp=v["kwp"],
                 contract_kw=v["contract_kw"], production=v.get("production"), epi_src=v.get("epi_src"),
                 devices=[dict(name=d["name"], lib=d["lib"], kind=d["kind"], critical=d["critical"])
                          for d in v["devices"]]) for k, v in CASES.items()]
