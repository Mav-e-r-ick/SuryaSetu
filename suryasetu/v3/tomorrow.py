"""
Tomorrow's Energy Plan for the three demonstration sites (residential home, shopping mall, cement grinding unit).

  weather   Open-Meteo forecast for tomorrow when the computer is online (provider, issue time and retrieval time are
            recorded); otherwise the reference day (NASA POWER observations, Mathura, 19 Jun 2020), labelled as
            historical and never as a forecast.
  solar     pvlib physical model: solar position, Erbs decomposition, Hay-Davies plane-of-array irradiance, Faiman cell
            temperature, PVWatts DC with temperature coefficient, system losses (soiling, shading, wiring, mismatch,
            availability) and PVWatts inverter with AC clipping.
  bands     q10 / q50 / q90 for solar and demand from day-ahead errors calibrated on 2020 data
            (results/v3/uncertainty.json; mall and cement bands are ASSUMED and labelled so).
  plans     the existing site MILP (suryasetu.platform.scheduler via suryasetu.v3.cases.run_case):
              cost-optimised  schedules on q50 solar and q50 demand
              balanced        schedules on the midpoint of q10/q50 solar and q50/q90 demand
              conservative    schedules on q10 solar and q90 demand
            each plan is then evaluated on the central day and on the stress day (q10 solar, q90 demand); the fallback
            re-optimises on the stress day as the intraday update would.
  reserves  solar uncertainty reserve, demand uncertainty reserve, uncommitted flexible load, battery reserve and
            grid-import headroom are reported separately and never summed.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..platform import scheduler as SCH
from . import cases as C

ROOT = Path(__file__).resolve().parents[2]
UNC = ROOT / "results" / "v3" / "uncertainty.json"
CACHE = ROOT / "var" / "weather_cache"
BLOCKS, DT_H = 96, 0.25
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))

SITES = {
    "home": dict(case="home", name="Residential home (3 kWp rooftop PV)", type="residential",
                 lat=27.49, lon=77.67, location="Mathura, Uttar Pradesh (demonstration location)",
                 pv=dict(dc_kwp=3.0, ac_kw=3.0, tilt=20, azimuth=180, gamma=-0.0037, losses_pct=14.0, soiling_pct=3.0,
                         shading_pct=2.0, inverter_eff=0.96, availability=0.99, export_limit_kw=3.0,
                         status="commissioned"),
                 battery=dict(installed=False, optional_kwh=5.0, optional_kw=2.5),
                 meter="aggregate smart meter (modelled; appliance values are estimates, not sub-metered)",
                 demand_band="household"),
    "mall": dict(case="mall", name="Shopping mall, 40,000 m² (500 kWp rooftop PV)", type="commercial",
                 lat=27.49, lon=77.67, location="Mathura, Uttar Pradesh (demonstration location)",
                 pv=dict(dc_kwp=500.0, ac_kw=450.0, tilt=10, azimuth=180, gamma=-0.0037, losses_pct=14.0,
                         soiling_pct=4.0, shading_pct=2.0, inverter_eff=0.97, availability=0.99, export_limit_kw=0.0,
                         status="commissioned"),
                 battery=dict(installed=False, optional_kwh=1000.0, optional_kw=500.0),
                 meter="main incomer meter (modelled)", demand_band="mall"),
    "cement": dict(case="cement", name="Cement grinding unit (1.5 MWp rooftop and ground PV)", type="industrial",
                   lat=27.49, lon=77.67, location="Mathura, Uttar Pradesh (demonstration location)",
                   pv=dict(dc_kwp=1500.0, ac_kw=1250.0, tilt=15, azimuth=180, gamma=-0.0037, losses_pct=14.0,
                           soiling_pct=5.0, shading_pct=1.0, inverter_eff=0.98, availability=0.99,
                           export_limit_kw=0.0, status="commissioned"),
                   battery=dict(installed=False, optional_kwh=4000.0, optional_kw=2000.0),
                   meter="main incomer meter (modelled)", demand_band="cement",
                   production=dict(mill_kw=3000.0, sec_kwh_t=36.0, target_t=1600.0, dispatch_from_h=6.0,
                                   dispatch_to_h=22.0, silo_capacity_t=4000.0, silo_start_t=1600.0,
                                   min_run_h=2.0, max_mill_hours=22.0,
                                   clinker_stock_t=6000.0, basis="ASSUMED engineering parameters; grinding SEC "
                                   "≈ 30-45 kWh/t (library entry ind_cement_mill)")),
}
MODES = {"cost": "Cost-optimised", "balanced": "Balanced", "conservative": "Conservative"}


# --------------------------------------------------------------------------------------------- weather
def _reference_weather():
    ghi, temp = C.weather()
    return dict(ghi=np.asarray(ghi, float), temp=np.asarray(temp, float), cloud=None, source="reference",
                provider="NASA POWER (historical observations)", issue_time=None,
                retrieved=None, date=str(C.DAY.date()),
                label="Reference day: observed weather, Mathura, 19 Jun 2020. Historical data, not a forecast for "
                      "tomorrow.")


_OFFLINE = {"until": 0.0}


def fetch_open_meteo(lat, lon, timeout=8):
    """Tomorrow's forecast from Open-Meteo (hourly shortwave radiation, temperature, cloud cover), interpolated to
    15-minute intervals. Returns None when offline. Cached per date in var/weather_cache."""
    tomorrow = (dt.datetime.now(IST) + dt.timedelta(days=1)).date()
    CACHE.mkdir(parents=True, exist_ok=True)
    cf = CACHE / f"open_meteo_{lat}_{lon}_{tomorrow}.json"
    if cf.exists():
        try:
            return parse_open_meteo(json.loads(cf.read_text(encoding="utf-8")), tomorrow)
        except Exception:
            pass
    if time.time() < _OFFLINE["until"]:                      # recently unreachable: do not wait again
        return None
    import urllib.request
    url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
           "&hourly=shortwave_radiation,temperature_2m,cloud_cover&timezone=Asia%2FKolkata&forecast_days=3")
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            j = json.loads(r.read().decode("utf-8"))
    except Exception:
        _OFFLINE["until"] = time.time() + 600
        return None
    j["_retrieved"] = dt.datetime.now(IST).isoformat(timespec="minutes")
    cf.write_text(json.dumps(j), encoding="utf-8")
    return parse_open_meteo(j, tomorrow)


def parse_open_meteo(j, day):
    h = j["hourly"]
    idx = pd.to_datetime(h["time"])
    df = pd.DataFrame(dict(ghi=h["shortwave_radiation"], temp=h["temperature_2m"], cloud=h["cloud_cover"]), index=idx)
    d0 = pd.Timestamp(day)
    day_df = df[(df.index >= d0 - pd.Timedelta(hours=1)) & (df.index <= d0 + pd.Timedelta(hours=24))]
    if len(day_df) < 24:
        raise ValueError("forecast does not cover tomorrow")
    q = pd.date_range(d0, periods=BLOCKS, freq="15min")
    # Open-Meteo radiation is the mean of the preceding hour: centre it on the half hour before interpolating
    src = day_df.copy()
    src.index = src.index - pd.Timedelta(minutes=30)
    out = src.reindex(src.index.union(q)).interpolate("time").reindex(q)
    return dict(ghi=np.clip(out["ghi"].values, 0, None), temp=out["temp"].values, cloud=out["cloud"].values,
                source="forecast", provider="Open-Meteo forecast API (best-match NWP models)",
                issue_time=j.get("generationtime_ms") and j.get("_retrieved"), retrieved=j.get("_retrieved"),
                date=str(day), label=f"Weather forecast for {day} retrieved {j.get('_retrieved')} from Open-Meteo.")


def weather_for(site: dict, source: str = "auto"):
    if source in ("auto", "forecast"):
        w = fetch_open_meteo(site["lat"], site["lon"])
        if w is not None:
            return w
    return _reference_weather()


# --------------------------------------------------------------------------------------------- PV (pvlib)
def pv_power(site: dict, ghi, temp, day: str, cloud_scale: float = 1.0) -> dict:
    """15-min AC power (kW) from a pvlib physical model; returns power and the loss chain."""
    import pvlib
    p = site["pv"]
    times = pd.date_range(pd.Timestamp(day) + pd.Timedelta(minutes=7.5), periods=BLOCKS, freq="15min",
                          tz="Asia/Kolkata")
    ghi = np.clip(np.asarray(ghi, float) * cloud_scale, 0, None)
    temp = np.asarray(temp, float)
    sp = pvlib.solarposition.get_solarposition(times, site["lat"], site["lon"])
    erbs = pvlib.irradiance.erbs(ghi, sp["zenith"].values, times)
    dni_extra = pvlib.irradiance.get_extra_radiation(times).values
    poa = pvlib.irradiance.get_total_irradiance(p["tilt"], p["azimuth"], sp["apparent_zenith"].values,
                                                sp["azimuth"].values, erbs["dni"], ghi, erbs["dhi"],
                                                dni_extra=dni_extra, model="haydavies")
    poa_g = np.nan_to_num(np.asarray(poa["poa_global"], float))
    tcell = pvlib.temperature.faiman(poa_g, temp, wind_speed=1.0)
    pdc0 = p["dc_kwp"] * 1000.0
    dc = pvlib.pvsystem.pvwatts_dc(poa_g, tcell, pdc0, p["gamma"])
    losses = 1 - (1 - p["losses_pct"] / 100) * (1 - p["soiling_pct"] / 100) * (1 - p["shading_pct"] / 100)
    dc_net = dc * (1 - losses) * p["availability"]
    ac = pvlib.inverter.pvwatts(dc_net, p["ac_kw"] * 1000.0 / p["inverter_eff"], eta_inv_nom=p["inverter_eff"])
    ac = np.clip(np.nan_to_num(np.asarray(ac, float)), 0, None) / 1000.0
    unclipped = np.nan_to_num(np.asarray(dc_net, float)) * p["inverter_eff"] / 1000.0
    return dict(ac_kw=ac, poa_w_m2=poa_g, cell_c=np.asarray(tcell, float),
                clipped_kwh=float(np.clip(unclipped - ac, 0, None).sum() * DT_H),
                temp_loss_pct=float(100 * (1 - dc.sum() / max((poa_g / 1000 * pdc0).sum(), 1e-9))),
                system_loss_pct=float(100 * losses))


# --------------------------------------------------------------------------------------------- uncertainty
def bands():
    u = json.loads(UNC.read_text(encoding="utf-8")) if UNC.exists() else None
    def nrm(d):
        return dict(q10=d["q10"] / d["q50"], q90=d["q90"] / d["q50"])
    if u is None:
        return dict(solar=dict(q10=0.8, q90=1.25), household=dict(q10=0.8, q90=1.5), mall=dict(q10=0.92, q90=1.08),
                    cement=dict(q10=0.97, q90=1.03), calibrated=False, label="ASSUMED bands (calibration file missing)")
    return dict(solar=nrm(u["solar_daily_ratio"]), household=nrm(u["household_daily_ratio"]),
                mall=u["assumed"]["mall"], cement=u["assumed"]["cement"], calibrated=True, label=u["label"])


# --------------------------------------------------------------------------------------------- scenario inputs
DEFAULTS = dict(solar_scale=1.0, cloud_cover=None, temp_offset=0.0, demand_scale=1.0, occupancy=1.0,
                unavailable=[], battery=False, ev_arrival_h=19.0, ev_departure_h=7.5, ev_need_kwh=8.0,
                cement_target_t=1600.0, dispatch_to_h=22.0, mill_maintenance=None, mode="balanced",
                weather="auto")


def _device_mods(site_id, s):
    """Translate scenario inputs into scheduler device overrides for the site."""
    ov, rem, extra = {}, list(s.get("unavailable") or []), []
    site = SITES[site_id]
    if site_id == "home":
        ov["EV (3.3 kW charger)"] = dict(plugged=[C.hb(s["ev_arrival_h"]), C.hb(s["ev_departure_h"])],
                                          need_kwh=float(s["ev_need_kwh"]))
    if site_id == "cement":
        P = site["production"]
        tgt = float(s["cement_target_t"])
        to_h = float(s["dispatch_to_h"])
        hours = max(to_h - P["dispatch_from_h"], 1.0)
        draw = C._prof(tgt * P["sec_kwh_t"] / hours, P["dispatch_from_h"], to_h)
        level0 = P["silo_start_t"] * P["sec_kwh_t"]
        o = dict(draw_kw=draw.tolist(), level0_kwh=level0, level_max_kwh=P["silo_capacity_t"] * P["sec_kwh_t"],
                 level_target_kwh=level0, max_runtime_blocks=int(P["max_mill_hours"] * 4))
        if s.get("mill_maintenance"):
            a, b = s["mill_maintenance"]
            o["window"] = [C.hb(b), C.hb(a)]                       # available outside the maintenance window
        ov["Cement finish mill (fills cement silos)"] = o
    if s.get("battery") and not site["battery"]["installed"]:
        b = site["battery"]
        extra.append(C.battery("ind_battery" if site_id != "home" else "res_battery", "Battery (scenario)",
                               b["optional_kwh"], b["optional_kw"], grid=False))
    return ov, rem, extra


def _run(site_id, pv, temp, demand_scale, s):
    ov, rem, extra = _device_mods(site_id, s)
    return C.run_case(SITES[site_id]["case"], pv_kw=pv, temp_c=temp, fixed_scale=demand_scale,
                      device_overrides=ov, remove_devices=rem, extra_devices=extra)


def _evaluate_plan(site_id, plan, pv, temp, demand_scale, s):
    """Bill and import of a fixed device schedule (from `plan`) on another weather/demand realisation."""
    c = SITES[site_id]
    case = C.CASES[c["case"]]
    ov, rem, extra = _device_mods(site_id, s)
    devs = [d for d in copy.deepcopy(case["devices"]) if d["name"] not in set(rem)] + copy.deepcopy(extra)
    for d in devs:
        for k, v in ov.get(d["name"], {}).items():
            d["params"][k] = v
        if d["kind"] == "fixed" and not d["critical"]:
            d["params"]["profile_kw"] = (np.asarray(d["params"]["profile_kw"], float) * demand_scale).tolist()
    flex = [d for d in devs if d["kind"] != "fixed"]
    fixed = sum((np.asarray(d["params"]["profile_kw"], float) for d in devs if d["kind"] == "fixed"), np.zeros(BLOCKS))
    by = {d["name"]: np.asarray(d["plan_kw"], float) for d in plan["devices"] if d["kind"] != "fixed"}
    kw = [by.get(d["name"], SCH.habitual(d, temp)) for d in flex]
    tariff = C.tariff_ci() if case["tariff"] == "ci" else C.tariff_res()
    monthly = 30 * float(sum(SCH.habitual(d, temp).sum() for d in devs) * DT_H)
    ev = SCH.evaluate(flex, kw, fixed, pv, tariff, monthly, case["contract_kw"])
    cv = sum(SCH.comfort_violation_kh(d, k, temp) for d, k in zip(flex, kw) if d["kind"] == "thermal")
    return dict(bill_rs=ev["bill"]["total_rs"], energy_rs=ev["bill"]["energy_rs"], demand_rs=ev["bill"]["demand_rs"],
                import_kw=np.asarray(ev["import_kw"]).tolist(),
                export_kw=np.asarray(ev["export_kw"]).tolist(), comfort_violation_kh=float(cv),
                peak_import_kw=float(np.max(ev["import_kw"])), balanced=bool(ev["balanced"]))


def _runs(x, thr=1e-3):
    on = np.asarray(x) > thr
    out, i = [], 0
    while i < BLOCKS:
        if on[i]:
            j = i
            while j < BLOCKS and on[j]:
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def _hh(b):
    b = int(b)
    return "24:00" if b >= BLOCKS else f"{b // 4:02d}:{(b % 4) * 15:02d}"


def plan(site_id: str, scenario: dict | None = None) -> dict:
    t0 = time.time()
    if site_id not in SITES:
        raise KeyError(site_id)
    s = dict(DEFAULTS)
    s.update({k: v for k, v in (scenario or {}).items() if k in DEFAULTS and v is not None})
    _validate(site_id, s)
    site = SITES[site_id]
    W = weather_for(site, s["weather"])
    temp = W["temp"] + float(s["temp_offset"])
    cloud_scale = 1.0
    if s["cloud_cover"] is not None:                              # Kasten-Czeplak attenuation of the clear part
        n = float(s["cloud_cover"]) / 100.0
        cloud_scale = 1 - 0.75 * n ** 3.4
    pvm = pv_power(site, W["ghi"], temp, W["date"], cloud_scale * float(s["solar_scale"]))
    B = bands()
    pv50 = pvm["ac_kw"]
    pv10 = np.minimum(pv50 * B["solar"]["q10"], site["pv"]["ac_kw"])
    pv90 = np.minimum(pv50 * B["solar"]["q90"], site["pv"]["ac_kw"])
    db = B[site["demand_band"]]
    dscale = float(s["demand_scale"]) * (float(s["occupancy"]) if site_id == "mall" else 1.0)
    d10, d90 = dscale * db["q10"], dscale * db["q90"]
    # scheduling inputs per risk mode
    sched = {"cost": (pv50, dscale), "balanced": ((pv10 + pv50) / 2, (dscale + d90) / 2), "conservative": (pv10, d90)}
    spv, sds = sched[s["mode"]]
    central = _run(site_id, pv50, temp, dscale, s)                # unmanaged + plan on the central day
    chosen = central if s["mode"] == "cost" else _run(site_id, spv, temp, sds, s)
    if chosen["infeasible"].get("E") or central["infeasible"].get("E"):
        return dict(status="INFEASIBLE", site=_site_info(site_id, W), scenario=s,
                    reasons=chosen["infeasible"].get("E") or central["infeasible"].get("E"),
                    runtime_s=round(time.time() - t0, 1))
    stress = _run(site_id, pv10, temp, d90, s)                    # fallback: re-optimised on the stress day
    on_central = _evaluate_plan(site_id, chosen, pv50, temp, dscale, s)
    on_stress = _evaluate_plan(site_id, chosen, pv10, temp, d90, s)
    A_c, A_s = central["strategies"]["A"], stress["strategies"]["A"]
    # demand bands (unmanaged load, kW): essential = fixed/critical, flexible = devices
    load_c = np.asarray(A_c["load_kw"], float)
    ess = sum((np.asarray(d["habitual_kw"], float) for d in central["devices"] if d["kind"] == "fixed"),
              np.zeros(BLOCKS))
    flexl = load_c - ess
    # reserves (kept separate)
    pk = int(np.argmax(on_stress["import_kw"]))
    plan_dev = [d for d in chosen["devices"] if d["kind"] != "fixed"]
    uncommitted = sum(max(0.0, max(d["habitual_kw"]) - d["plan_kw"][pk]) for d in plan_dev if d["kind"] != "battery")
    batt = [d for d in plan_dev if d["kind"] == "battery"]
    contract = C.CASES[site["case"]]["contract_kw"]
    reserves = dict(
        solar_uncertainty=dict(kw=float(np.max(pv50 - pv10)), kwh=float((pv50 - pv10).sum() * DT_H),
                               note="central minus low (q10) solar"),
        demand_uncertainty=dict(kw=float(np.max(load_c * (d90 / dscale - 1))), kwh=float((load_c * (d90 / dscale - 1)
                                                                                           ).sum() * DT_H),
                                note="high (q90) minus central demand, unmanaged"),
        uncommitted_flexible=dict(kw=float(uncommitted), note=f"flexible rated power not scheduled at {_hh(pk)}, "
                                  "the stress-day import peak"),
        battery=dict(kwh=float(sum(b_["energy_kwh_A"] for b_ in batt)) if batt else None,
                     note="battery present (scenario)" if batt else "no battery installed"),
        grid_headroom=dict(kw=float(contract - on_stress["peak_import_kw"]), note=f"contract {contract:,.0f} kW minus "
                           "the plan's peak import on the stress day"))
    recs = []
    for d in plan_dev:
        a, e = np.asarray(d["habitual_kw"]), np.asarray(d["plan_kw"])
        if np.abs(a - e).sum() * DT_H < 0.05:
            continue
        r = _runs(e)
        win = ", ".join(f"{_hh(i)}–{_hh(j)}" for i, j in r[:3]) or "off"
        lib = C.LIB.BY_ID[d["lib"]]
        recs.append(dict(device=d["name"], action=("Charge" if d["kind"] in ("ev", "battery") else "Pre-cool" if
                                                    d["kind"] == "thermal" else "Run"), window=win,
                         energy_kwh=float(e.clip(0).sum() * DT_H),
                         evening_kwh_moved=float(d["evening_kwh_A"] - d["evening_kwh_E"]),
                         constraint=lib["limits"], risk_scenario=MODES[s["mode"]]))
    fin = dict(baseline_rs=A_c["bill_rs"], optimised_rs=on_central["bill_rs"],
               expected_saving_rs=A_c["bill_rs"] - on_central["bill_rs"],
               conservative_saving_rs=A_s["bill_rs"] - on_stress["bill_rs"],
               stress_unmanaged_rs=A_s["bill_rs"], plan_on_stress_rs=on_stress["bill_rs"],
               fallback_rs=stress["strategies"]["E"]["bill_rs"],
               fallback_saving_rs=A_s["bill_rs"] - stress["strategies"]["E"]["bill_rs"],
               battery_note="battery capital cost not included in the daily plan; see Facility economics" if batt
               else None)
    checks = dict(energy_balanced=bool(central["checks"]["energy_balanced"] and on_central["balanced"]
                                       and on_stress["balanced"]),
                  contract_respected=bool(on_stress["peak_import_kw"] <= contract + 1e-6
                                          and on_central["peak_import_kw"] <= contract + 1e-6),
                  critical_untouched=bool(central["checks"]["critical_untouched"]),
                  comfort_kh_central=on_central["comfort_violation_kh"], comfort_kh_stress=on_stress["comfort_violation_kh"],
                  comfort_kh_unmanaged=A_c["comfort_violation_kh"])
    out = dict(status="OK", site=_site_info(site_id, W), scenario=s, mode=MODES[s["mode"]], weather=dict(
        source=W["source"], provider=W["provider"], date=W["date"], retrieved=W["retrieved"], label=W["label"],
        temp_c=np.round(temp, 2).tolist(), cloud_pct=None if W["cloud"] is None else np.round(W["cloud"], 1).tolist()),
        solar=dict(q10=pv10.round(3).tolist(), q50=pv50.round(3).tolist(), q90=pv90.round(3).tolist(),
                   kwh=dict(q10=float(pv10.sum() * DT_H), q50=float(pv50.sum() * DT_H), q90=float(pv90.sum() * DT_H)),
                   peak_kw=float(pv50.max()), clipped_kwh=pvm["clipped_kwh"], system_loss_pct=pvm["system_loss_pct"],
                   temp_loss_pct=pvm["temp_loss_pct"], model="pvlib: Erbs, Hay-Davies POA, Faiman, PVWatts DC + inverter",
                   label="MODELLED (not calibrated against inverter output)"),
        demand=dict(q10=(load_c * d10 / dscale).round(3).tolist(), q50=load_c.round(3).tolist(),
                    q90=(load_c * d90 / dscale).round(3).tolist(), essential=ess.round(3).tolist(),
                    flexible=flexl.round(3).tolist(), kwh=float(load_c.sum() * DT_H),
                    band_label=("calibrated on 2020 household meter errors" if site["demand_band"] == "household"
                                else B[site["demand_band"]]["basis"])),
        grid=dict(expected=np.round(on_central["import_kw"], 3).tolist(),
                  conservative=np.round(on_stress["import_kw"], 3).tolist(),
                  unmanaged=np.round(A_c["import_kw"], 3).tolist(), limit_kw=contract,
                  export_central_kwh=float(np.sum(on_central["export_kw"]) * DT_H),
                  self_consumption_kwh=float((pv50.sum() - np.sum(on_central["export_kw"])) * DT_H)),
        reserves=reserves, recommendations=recs, financial=fin, checks=checks,
        uncertainty=dict(calibrated=B["calibrated"], label=B["label"], solar=B["solar"], demand=db),
        plan_devices=[dict(name=d["name"], kind=d["kind"], plan_kw=d["plan_kw"], habitual_kw=d["habitual_kw"])
                      for d in plan_dev],
        funnel=chosen["funnel"],
        bill_parts=dict(energy_A_rs=A_c.get("energy_rs"), energy_E_rs=on_central.get("energy_rs"),
                        demand_A_rs=A_c.get("demand_rs"), demand_E_rs=on_central.get("demand_rs"),
                        basis="unmanaged (A) and the chosen plan on the central forecast; demand charge is a "
                              "day-equivalent (monthly charge / 30)",
                        export_A_kwh=A_c.get("export_kwh"), export_E_kwh=float(np.sum(on_central["export_kw"]) * DT_H),
                        self_A_kwh=float((pv50.sum() - np.sum(A_c["export_kw"])) * DT_H)),
        runtime_s=round(time.time() - t0, 1))
    if site_id == "cement":
        out["production"] = _production(chosen, s)
    return out


def _production(r, s):
    P = SITES["cement"]["production"]
    mill = next(d for d in r["devices"] if d["name"].startswith("Cement finish mill"))
    kw = np.asarray(mill["plan_kw"], float)
    t = kw * DT_H / P["sec_kwh_t"]
    to_h = float(s["dispatch_to_h"])
    disp = C._prof(float(s["cement_target_t"]) / max(to_h - P["dispatch_from_h"], 1), P["dispatch_from_h"], to_h) * DT_H
    silo = P["silo_start_t"] + np.cumsum(t - disp)
    return dict(ground_t=float(t.sum()), target_t=float(s["cement_target_t"]), dispatched_t=float(disp.sum()),
                silo_t=silo.round(1).tolist(), silo_min_t=float(silo.min()), silo_max_t=float(silo.max()),
                silo_capacity_t=P["silo_capacity_t"], mill_hours=float((kw > 1).sum() * DT_H),
                windows=[f"{_hh(i)}–{_hh(j)}" for i, j in _runs(kw, 1.0)],
                compliant=bool(silo.min() >= -1e-6 and silo.max() <= P["silo_capacity_t"] + 1e-6
                               and t.sum() + 1e-6 >= disp.sum() - P["silo_start_t"] * 0),
                clinker_stock_t=P["clinker_stock_t"], clinker_ok=bool(t.sum() * 0.95 <= P["clinker_stock_t"]),
                basis=P["basis"])


def _site_info(site_id, W):
    s = SITES[site_id]
    return dict(id=site_id, name=s["name"], type=s["type"], location=s["location"], lat=s["lat"], lon=s["lon"],
                pv=s["pv"], battery=s["battery"], meter=s["meter"], forecast_issue=W["retrieved"] or "reference day",
                weather_source=W["source"])


class ScenarioError(ValueError):
    pass


def _validate(site_id, s):
    def rng(k, lo, hi):
        try:
            v = float(s[k])
        except (TypeError, ValueError):
            raise ScenarioError(f"{k} must be a number")
        if not lo <= v <= hi:
            raise ScenarioError(f"{k} must be between {lo} and {hi}")
    rng("solar_scale", 0.0, 1.5)
    rng("temp_offset", -10, 10)
    rng("demand_scale", 0.5, 2.0)
    rng("occupancy", 0.3, 2.0)
    rng("ev_arrival_h", 0, 24)
    rng("ev_departure_h", 0, 24)
    rng("ev_need_kwh", 0, 60)
    rng("cement_target_t", 0, 5000)
    rng("dispatch_to_h", 8, 24)
    if s["cloud_cover"] is not None:
        rng("cloud_cover", 0, 100)
    if s["mode"] not in MODES:
        raise ScenarioError("mode must be cost, balanced or conservative")
    if s["weather"] not in ("auto", "forecast", "reference"):
        raise ScenarioError("weather must be auto, forecast or reference")
    names = {d["name"] for d in C.CASES[SITES[site_id]["case"]]["devices"] if d["kind"] != "fixed"}
    bad = [u for u in s["unavailable"] or [] if u not in names]
    if bad:
        raise ScenarioError(f"unknown equipment: {bad}")
    if s.get("mill_maintenance") is not None:
        mm = s["mill_maintenance"]
        try:
            a, b = (mm.split(",") if isinstance(mm, str) else mm)
            a, b = float(a), float(b)
        except (TypeError, ValueError):
            raise ScenarioError("mill_maintenance must be [from_h, to_h] within the day")
        if not (0 <= a < b <= 24):
            raise ScenarioError("mill_maintenance must be [from_h, to_h] within the day")
        s["mill_maintenance"] = [a, b]


def site_equipment(site_id):
    return [dict(name=d["name"], kind=d["kind"], critical=d["critical"], lib=d["lib"],
                 flex_class=C.LIB.BY_ID[d["lib"]]["flex_class"]) for d in C.CASES[SITES[site_id]["case"]]["devices"]]
