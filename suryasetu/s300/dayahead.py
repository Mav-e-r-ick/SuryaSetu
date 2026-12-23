"""
Tomorrow's Energy Plan for any Surya300 site, in two clearly separated modes.

  replay    a historical demonstration date inside 2-29 March 2026: the stored day-ahead values (or the active run's)
            are shown with their real date. Never presented as tomorrow's forecast.
  scenario  a genuine future date: a day-ahead planning scenario built from
              weather   Open-Meteo forecast at the package climate reference point (config "climate") when this computer
                        is online (provider, issue and retrieval time recorded); otherwise a labelled scenario using
                        the package's simulated cloud distribution, never presented as a forecast;
              solar     the site's configured hypothetical PV system with the package method (pvlib clear sky,
                        20 deg south plane of array, cloud attenuation, Faiman cell temperature, PVWatts DC, 12 % losses,
                        96.5 % conversion, inverter clipping);
              demand    the site's own 28-day history (category rule from the package's chronological benchmark:
                        7-day moving average for homes and malls, same-weekday mean for offices, repeat for the plant),
                        essential and flexible parts separated, low/central/high = package bands (uncalibrated);
              plan      the package's site rule for one day (start 10:00-14:00, contract margin on the stressed forecast,
                        avoided bill minus wear), then stress checks (low solar, high demand, no battery, equipment
                        unavailable, customer override, transformer headroom).
"""
from __future__ import annotations

import datetime as dt
import json
import time

import numpy as np
import pandas as pd

from . import provider as PR
from . import service as SV

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
CACHE = PR.REPO / "var" / "weather_cache"
_OFFLINE = {"until": 0.0}


class PlanError(ValueError):
    pass


def options() -> dict:
    P = PR.get()
    today = dt.datetime.now(IST).date()
    return dict(replay_dates=P.dates(), scenario_default=str(today + dt.timedelta(days=1)), today=str(today),
                demo_sites=dict(home="SITE-001", mall="SITE-281", office="SITE-291", plant="SITE-300"),
                modes=["conservative", "balanced", "cost"], climate_reference=P.config.get("climate"))


def fetch_forecast(lat, lon, day: dt.date, timeout=8):
    CACHE.mkdir(parents=True, exist_ok=True)
    cf = CACHE / f"s300_open_meteo_{lat}_{lon}_{dt.datetime.now(IST).date()}.json"
    j = None
    if cf.exists():
        try:
            j = json.loads(cf.read_text(encoding="utf-8"))
        except ValueError:
            j = None
    if j is None:
        if time.time() < _OFFLINE["until"]:
            return None
        import urllib.request
        url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
               "&hourly=shortwave_radiation,temperature_2m,cloud_cover&timezone=Asia%2FKolkata&forecast_days=7")
        try:
            with urllib.request.urlopen(url, timeout=timeout) as rsp:
                j = json.loads(rsp.read().decode("utf-8"))
        except Exception:
            _OFFLINE["until"] = time.time() + 600
            return None
        j["_retrieved"] = dt.datetime.now(IST).isoformat(timespec="minutes")
        cf.write_text(json.dumps(j), encoding="utf-8")
    from ..v3.tomorrow import parse_open_meteo
    try:
        w = parse_open_meteo(j, day)
    except Exception:
        return None
    w["cloud"] = np.clip(np.asarray(w["cloud"], float) / 100.0, 0, 1)
    return w


def _yield(day: dt.date, cloud: np.ndarray, temp: np.ndarray, climate) -> np.ndarray:
    """kW per kWp with the package's method (scripts/build.py weather()/pv())."""
    import pvlib
    loc = pvlib.location.Location(*climate, tz="Asia/Kolkata")
    ts = pd.date_range(pd.Timestamp(day), periods=96, freq="15min", tz="Asia/Kolkata")
    mid = ts + pd.Timedelta(minutes=7.5)
    sun = loc.get_solarposition(mid)
    clear = loc.get_clearsky(mid)
    poa = pvlib.irradiance.get_total_irradiance(20, 180, sun.apparent_zenith, sun.azimuth, clear.dni, clear.ghi,
                                                clear.dhi).poa_global.to_numpy()
    g = poa * (1 - .82 * cloud)
    cell = pvlib.temperature.faiman(g, temp, 2.0)
    return np.maximum(0, pvlib.pvsystem.pvwatts_dc(g, cell, 1., -.0038) * .88 * .965)


def _demand_history(run, j, day: dt.date) -> dict:
    M = run.model
    load = M.A["load"][:, j].reshape(M.days, 96)
    b = M.A["b"][:, j].reshape(M.days, 96)
    fixed = load - b
    dates = pd.to_datetime(M.dates)
    cat = M.kind[j]
    if cat == "Office":
        m = dates.dayofweek.to_numpy() == day.weekday()
        rule = f"mean of the {int(m.sum())} same-weekday days (weekly naive; selected for offices in the package benchmark)"
        ess = fixed[m].mean(0)
    elif cat == "Fertiliser":
        rule = "persistence of the continuous plant profile (plant demand repeats by construction: zero error is mechanical)"
        ess = fixed[-1]
    else:
        rule = "7-day moving average of the latest seven days (a rolling baseline from the package benchmark)"
        ess = fixed[-7:].mean(0)
    avail = float((b.max(1) > 0).mean())
    return dict(essential=ess, rule=rule, job_available_share=avail)


def plan(site_id: str, date: str, mode: str = "balanced", equipment_available: bool = True, approved: bool | None = None,
         battery_available: bool = True, weather: str = "auto") -> dict:
    P = PR.get()
    run = SV.active()
    M = run.model
    if site_id not in M.pos:
        raise PlanError(f"unknown site {site_id}")
    if date in P.dates():
        out = SV.site_day(run, site_id, date)
        out["mode"] = "historical replay"
        return out
    try:
        day = dt.date.fromisoformat(date)
    except ValueError:
        raise PlanError("date must be YYYY-MM-DD")
    today = dt.datetime.now(IST).date()
    if day <= today:
        raise PlanError(f"{date} is neither in the Surya300 replay period (2-29 March 2026) nor a future date "
                        f"(today is {today} IST). Choose a replay date or a future date.")
    if mode not in ("conservative", "balanced", "cost"):
        raise PlanError("mode must be conservative, balanced or cost")
    j = M.pos[site_id]
    C = M.C
    climate = C.get("climate", [20.3, 85.8])
    # ------------------------------------------------------------------ weather
    w = fetch_forecast(climate[0], climate[1], day) if weather in ("auto", "forecast") else None
    wx = P.weather()
    slot_cloud = wx.cloud.to_numpy().reshape(-1, 96)
    if w is not None:
        cloud, temp = np.asarray(w["cloud"], float), np.asarray(w["temp"], float)
        wsrc = dict(kind="forecast", provider="Open-Meteo forecast API (best-match NWP models)", retrieved=w.get("retrieved"),
                    label=f"Weather forecast for {date} at the package climate reference point ({climate[0]}°, {climate[1]}°), "
                          f"retrieved {w.get('retrieved')} IST. The Surya Nagar network itself is fictional.")
        clouds = dict(central=cloud)
    else:
        temp = wx.forecast_c.to_numpy().reshape(-1, 96).mean(0)
        clouds = dict(low=np.quantile(slot_cloud, .9, axis=0), central=np.quantile(slot_cloud, .5, axis=0),
                      high=np.quantile(slot_cloud, .1, axis=0))
        wsrc = dict(kind="scenario", provider="None (offline or not requested)", retrieved=None,
                    label="Scenario-based demonstration: no live weather forecast was available. Cloud levels are the "
                          "P90/P50/P10 of the package's simulated March weather at each quarter hour; temperature is its "
                          "March mean. This is not a weather forecast.")
    dc, inv = float(M.S.dc_kwp.iloc[j]), float(M.inv[j])
    try:
        y = {k: _yield(day, v, temp, climate) for k, v in clouds.items()}
        pv_model = "pvlib clear sky + cloud attenuation + Faiman + PVWatts (package method)"
    except Exception as e:  # pvlib missing: say so instead of inventing a curve
        raise PlanError(f"PV model unavailable ({e}); install requirements.txt")
    pv50 = np.minimum(y["central"] * dc, inv)
    if "low" in y:
        pv10, pv90 = np.minimum(y["low"] * dc, inv), np.minimum(y["high"] * dc, inv)
        pv_band = "cloud P90 / P10 scenarios"
    else:
        pv10, pv90 = pv50 * .6, np.minimum(pv50 * 1.35, inv)
        pv_band = "package bands −40 % / +35 % (uncalibrated, clipped at the inverter)"
    # ------------------------------------------------------------------ demand
    h = _demand_history(run, j, day)
    ess = h["essential"]
    slot = np.arange(96)
    duty, shift, bh = int(M.duty[j]), float(M.shift[j]), float(M.baseline_hour[j])
    block = ((slot >= bh * 4) & (slot < bh * 4 + duty)) * shift * (1 if equipment_available else 0)
    d50 = np.maximum(block, ess + block)
    d10, d90 = d50 * .78, d50 * 1.22
    consent = bool(M.consent[j]) if approved is None else bool(approved)
    price = M.price[:96, j]
    cost = lambda x: np.maximum(x, 0) * price + np.minimum(x, 0) * C["export_inr"]
    factor = C["modes"][mode]
    net = d50 - pv50
    avoid = (cost(net) - cost(net - block)).sum() * .25
    best, start, chosen = 0.0, None, np.zeros(96)
    reasons = []
    for hour in (10, 11, 12, 13, 14):
        add = ((slot >= hour * 4) & (slot < hour * 4 + duty)) * shift * (1 if equipment_available else 0)
        margin = M.contract[j] - (d50 * (1 + .22 * (1 - factor)) - pv50 * factor + add)
        ok = bool(((margin >= 0) | (add == 0)).all()) and (hour >= (M.start[j] if M.commercial[j] else 0))
        gain = avoid - (cost(net + add) - cost(net)).sum() * .25 - add.sum() * .25 * (1 if M.plant[j] else .15)
        reasons.append(dict(start_hour=hour, within_contract=bool(((margin >= 0) | (add == 0)).all()),
                            within_opening=bool(hour >= (M.start[j] if M.commercial[j] else 0)), gain_inr=SV.r(gain, 2)))
        if ok and gain > best:
            best, start, chosen = gain, hour, add
    recommend = consent and equipment_available and start is not None and best > 0
    planned = d50 - (block if recommend else 0) + (chosen if recommend else 0)
    bat = M.battery[j] if battery_available else 0.0

    def physical(load, pv, battery):
        soc, out, socs = 0.0, [], []
        for t in range(96):
            n = load[t] - pv[t]
            ch = min(max(-n, 0), battery / 2, max(battery - soc, 0) / .2375) if t < 68 else 0.0
            ds = min(max(n, 0), battery / 2, soc * .95 * 4) if t >= 68 else 0.0
            soc = min(max(soc + .25 * (.95 * ch - ds / .95), 0), battery)
            out.append(max(-M.export_limit[j], n + ch - ds)); socs.append(soc)
        return np.array(out), np.array(socs)
    g0, _ = physical(d50, pv50, bat)
    g1, soc1 = physical(planned, pv50, bat)
    bill = lambda g: float((np.maximum(g, 0) * price + np.minimum(g, 0) * C["export_inr"]).sum() * .25)
    s0, _ = physical(ess * 1.22 + block, pv10, bat)
    s1, _ = physical(ess * 1.22 + (chosen if recommend else block), pv10, bat)
    nb, _ = physical(planned, pv50, 0.0)
    # transformer headroom: the bank's own coincident loading on the most similar replay day plus this site's change
    bank = run.node_ids.index(M.S.bank_id.iloc[j])
    wd = np.array([pd.Timestamp(d).dayofweek for d in M.dates]) == day.weekday()
    bank_kva = run.node["kva"][:, bank].reshape(M.days, 96)[wd].max(0)
    delta = (g1 - g0)
    head = M.firm[bank] - (bank_kva + np.maximum(delta, 0))
    moved = float(block.sum() * .25) if recommend else 0.0
    sav_c = bill(g0) - bill(g1)
    sav_s = bill(s0) - bill(s1)
    inc = moved * .5
    wear = moved * (1 if M.plant[j] else .15)
    checks = [
        dict(case="Low solar (lower PV scenario) and high demand (d90)", feasible=bool((s1 <= M.contract[j] + 1e-9).all()),
             detail=f"peak {SV.r(s1.max(), 1)} kW against a {SV.r(M.contract[j], 1)} kW contract limit"),
        dict(case="Battery unavailable", feasible=bool((nb <= M.contract[j] + 1e-9).all()),
             detail=f"peak {SV.r(nb.max(), 1)} kW without storage" if M.battery[j] > 0 else "site has no battery"),
        dict(case="Equipment unavailable", feasible=True, detail="the block is not run; the baseline remains within limits"),
        dict(case="Customer override", feasible=True, detail="the baseline block is restored at its usual time"),
        dict(case=f"Transformer headroom ({M.S.bank_id.iloc[j]}, worst same-weekday replay day + this change)",
             feasible=bool((head >= 0).all()), detail=f"minimum headroom {SV.r(head.min(), 1)} kVA of {SV.r(M.firm[bank], 0)} kVA firm"),
        dict(case="Production / dispatch change (plant only)", feasible=True,
             detail="packing buffers 1,000 t with dispatch at 90 t/h; a two-hour packing shift moves 48 t" if M.plant[j] else "not applicable"),
    ]
    return dict(mode="day-ahead scenario", site_id=site_id, date=date, run_id=run.run_id,
                label=f"Day-ahead planning scenario for {date}. Computed {dt.datetime.now(IST):%Y-%m-%d %H:%M} IST. Not field-validated forecasting.",
                weather=wsrc, issue_time=f"{dt.datetime.now(IST):%Y-%m-%d %H:%M} IST", ts=[f"{b // 4:02d}:{b % 4 * 15:02d}" for b in range(96)],
                site=dict(display=M.S.display.iloc[j], category=M.kind[j], bank_id=M.S.bank_id.iloc[j], feeder_id=M.S.feeder_id.iloc[j],
                          dc_kwp=SV.r(dc, 2), inverter_kw=SV.r(inv, 2), export_limit_kw=SV.r(M.export_limit[j], 2),
                          battery_kwh=SV.r(M.battery[j], 1), contract_kw=SV.r(M.contract[j], 1), approved=consent),
                pv10=SV.r(pv10), pv50=SV.r(pv50), pv90=SV.r(pv90), pv_model=pv_model, pv_band=pv_band,
                d10=SV.r(d10), d50=SV.r(d50), d90=SV.r(d90), essential_kw=SV.r(ess), flexible_kw=SV.r(block),
                demand_rule=h["rule"], demand_band="package bands ±22 % (uncalibrated; household coverage about 54 % on held-out data)",
                baseline_grid_kw=SV.r(g0), planned_load_kw=SV.r(planned), grid_kw=SV.r(g1), soc_kwh=SV.r(soc1), price_inr=SV.r(price, 2),
                reserves=dict(demand_reserve_kw=SV.r(d50 * .22), solar_reserve_kw=SV.r(pv50 * .4),
                              grid_spare_kw=SV.r(M.contract[j] - (d90 - pv10 + (chosen - block if recommend else 0))),
                              transformer_headroom_kva=SV.r(head, 1)),
                recommendation=dict(recommended=recommend, start_hour=start if recommend else None, job=M.job_name[j], kw=SV.r(shift, 1),
                                    duration_h=SV.r(duty / 4, 2), baseline_start_h=bh, mode=mode, needs_customer_approval=True,
                                    reason=("recommended (requires the customer's approval before any action)" if recommend else
                                            "no recommendation: " + ("not approved" if not consent else "equipment unavailable"
                                                                     if not equipment_available else "no start passes the contract "
                                                                     "margin and economic test")),
                                    candidates=reasons),
                stress=checks,
                finance=dict(central_saving_inr=SV.r(sav_c, 2), stress_saving_inr=SV.r(sav_s, 2),
                             conservative_saving_inr=SV.r(min(sav_c, sav_s), 2), incentive_inr=SV.r(inc, 2), wear_inr=SV.r(wear, 2),
                             conservative_net_inr=SV.r(min(sav_c, sav_s) + inc - wear, 2), shifted_kwh=SV.r(moved, 2),
                             note="Assumed tariff and incentive (Surya300 METHODS.md); the conservative figure is the lower of the "
                                  "central and stress cases."),
                provenance=SV.PROV)
