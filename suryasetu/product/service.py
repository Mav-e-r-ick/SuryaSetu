"""
SuryaSetu Home and Business product service: assessment, Today, energy performance, Tomorrow's plan with recommendations
and approvals, equipment flexibility inventory, savings, reports, assistant and metrics.

Data per site comes from exactly one place, labelled everywhere:
  * Surya300 demonstration sites — SIMULATED synthetic 15-minute data and the package's day-ahead forecasts (q10/q50/q90
    demand and solar, forecast temperature). "Today" is the package replay day; "tomorrow" is the next replay day.
  * Customer sites — the customer's uploaded interval file (CUSTOMER UPLOAD) or bills (CUSTOMER ENTERED). Forecasts for
    them are simple site-specific baselines (same-weekday profile); missing intervals are counted, never filled.
"""
from __future__ import annotations

import csv
import io
import time
from datetime import datetime, timedelta, timezone

import numpy as np

from . import catalogue as CA, commands as CM, planner as PL, store as ST, tariff as TF

TODAY, TOMORROW = "2026-03-26", "2026-03-27"
DT = 0.25
DUTY = {"refrigerator": .45, "freezer": .45, "lighting_home": .3, "air_cooler": .2, "ceiling_fan": .4, "microwave": .02, "induction": .06, "water_purifier": .1,
        "medical_home": 1, "pressure_pump": .05, "ventilation": .2, "chw_pump": .6, "cooling_tower": .5, "lighting_indoor": .55, "lighting_emergency": 1, "lifts": .25,
        "escalators": .45, "it_load": .9, "display_refrigeration": .6, "ventilation_safety": .15, "fire_protection": .05, "stp": .5, "vrf": .4, "process_critical": .9}


def _run():
    from ..s300 import service as SV
    return SV, SV.compute({})


def is_demo(site):
    return site.get("source") == "surya300"


def clock():
    """Demonstration clock: today's replay day at the customer's current IST time of day."""
    now = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=5, minutes=30)
    k = min(95, (now.hour * 60 + now.minute) // 15)
    return k, f"{now.hour:02d}:{now.minute:02d}"


# ------------------------------------------------------------------ site day data (SIMULATED or customer)
def day(site, date):
    if is_demo(site):
        SV, run = _run()
        d = SV.site_day(run, site["site_id"], date)
        return dict(source="SIMULATED", load=np.array(d["load_kw"]), pv=np.array(d["pv_kw"]), grid_usual=np.array(d["baseline_grid_kw"]), grid=np.array(d["grid_kw"]),
                    d10=d["d10"], d50=d["d50"], d90=d["d90"], pv10=d["pv10"], pv50=d["pv50"], pv90=d["pv90"], temp=d["weather"]["forecast_c"],
                    temp_actual=d["weather"]["temp_c"], contract=d["contract_kw"], price=d["price_inr"], provenance="SIMULATED — Surya300 synthetic replay")
    s = site.get("series")
    if not s:
        return None
    return _series_day(site, date)


def _series_matrix(site):
    s = site["series"]
    ts = [datetime.fromisoformat(t) for t in s["ts"]]
    step = s["interval_min"]
    per = int(1440 // step)
    days = {}
    for t, v, x in zip(ts, s["import_kw"], s["export_kw"]):
        k = t.date().isoformat()
        i = (t.hour * 60 + t.minute) // int(step)
        days.setdefault(k, [np.full(per, np.nan), np.full(per, np.nan)])
        days[k][0][i], days[k][1][i] = v, x
    rep = int(96 // per)
    out = {k: (np.repeat(a, rep), np.repeat(b, rep)) for k, (a, b) in days.items()}
    return out


def _series_day(site, date):
    M = _series_matrix(site)
    keys = sorted(M)
    if date not in M:
        date = keys[-1]
    imp, exp = M[date]
    hist = [M[k][0] for k in keys if k < date][-28:] or [imp]
    wd = datetime.fromisoformat(date).weekday()
    same = [M[k][0] for k in keys if datetime.fromisoformat(k).weekday() == (wd + 1) % 7][-4:] or hist
    H = np.array(same)
    q = lambda p: np.nan_to_num(np.nanpercentile(H, p, axis=0), nan=float(np.nanmean(H)))
    pv50 = _pv_estimate(site)
    return dict(source="CUSTOMER UPLOAD", date=date, load=np.nan_to_num(imp, nan=0) + 0, pv=np.zeros(96), grid_usual=imp, grid=imp,
                d10=list(q(10)), d50=list(q(50)), d90=list(q(90)), pv10=list(pv50 * .45), pv50=list(pv50), pv90=list(pv50 * 1.25),
                temp=[30.0] * 96, temp_actual=None, contract=(site.get("tariff") or {}).get("demand", {}).get("contract_kw") or site.get("sanctioned_kw"),
                price=None, missing=int(np.isnan(imp).sum()), provenance="CUSTOMER UPLOAD — measured import from your file; forecast = same-weekday profile of up to 4 weeks (simple baseline)")


def _pv_estimate(site):
    s = site.get("solar") or {}
    if not s.get("installed"):
        return np.zeros(96)
    h = np.arange(96) / 4
    shape = np.clip(np.sin((h - 6.25) / 12.5 * np.pi), 0, None)
    return s["dc_kwp"] * 0.78 * 0.75 * shape            # clear-sky shape × typical losses × unknown cloud (ESTIMATED, no weather feed)


def tariff_of(site):
    t = site.get("tariff")
    if not t:
        return None
    return t


# ------------------------------------------------------------------ first assessment, Today, Energy
def assessment(acc, site):
    ST.need(acc, "read_meter")
    out = dict(site_id=site["site_id"], missing=[])
    if not site.get("tariff"):
        out["missing"].append("tariff — needed to calculate costs")
    if not site.get("equipment"):
        out["missing"].append("equipment — needed for recommendations (you can add it later)")
    d = day(site, TODAY)
    if d is None:
        if site.get("bills"):
            b = site["bills"][-1]
            out.update(status="bill only", avg_kwh_day=round(b["kwh"] / 30, 2), avg_cost_kwh=round(b["amount_inr"] / max(b["kwh"], 1e-9), 2),
                       note="Only monthly bill totals exist: no interval profile, so no solar, peak or schedule analysis yet. Upload interval data or connect a meter.")
        else:
            out.update(status="no data", note="No electricity data yet. Upload an interval file or enter a bill to get your first assessment.")
            out["missing"].insert(0, "electricity data")
        return out
    tar = tariff_of(site)
    hist = [day(site, k) for k in _dates(site, 7)]
    imp = float(np.nansum(np.maximum(d["grid"], 0)) * DT)
    out.update(status="ready", source=d["source"], provenance=d["provenance"], today_kwh=round(float(np.nansum(d["load"]) * DT), 2), solar_kwh=round(float(np.nansum(d["pv"]) * DT), 2),
               import_kwh=round(imp, 2), export_kwh=round(float(np.nansum(np.maximum(-d["grid"], 0)) * DT), 2), peak_kw=round(float(np.nanmax(d["grid"])), 2),
               week_kwh=round(float(sum(np.nansum(h["load"]) * DT for h in hist)), 1), cost_today=TF.bill(tar, d["load"], d["pv"], net_kw=d["grid"], days=1) if tar else None,
               equipment=len(site.get("equipment", [])))
    p = plan(acc, site) if (site.get("equipment") and tar and acc["consent"]["recommendations"]["granted"]) else None
    if p and p["recommendations"]:
        out["first_recommendation"] = p["recommendations"][0]
        acc["onboarding"]["steps"]["assessment"] = True
        if "first_recommendation_at" not in acc["metrics"]:
            acc["metrics"]["first_recommendation_at"] = ST.NOW()
    return out


def _dates(site, n):
    if is_demo(site):
        SV, run = _run()
        ds = list(run.model.dates)
        i = ds.index(TODAY)
        return ds[max(0, i - n + 1):i + 1]
    keys = sorted(_series_matrix(site)) if site.get("series") else []
    return keys[-n:]


def today(acc, site):
    ST.need(acc, "read_meter")
    d = day(site, TODAY)
    k, hhmm = clock()
    if d is None:
        return dict(status="no data", site_id=site["site_id"], note="No interval data yet.", assessment=assessment(acc, site))
    tar = tariff_of(site)
    sl = slice(0, k + 1)
    load_so_far = float(np.nansum(d["load"][sl]) * DT)
    pv_so_far = float(np.nansum(d["pv"][sl]) * DT)
    g = d["grid"][sl]
    cost = TF.bill(tar, d["load"][sl], d["pv"][sl], net_kw=g, days=(k + 1) / 96) if tar else None
    nxt = None
    if acc["consent"]["recommendations"]["granted"] and site.get("equipment") and tar:
        p = plan(acc, site)
        nxt = next((r for r in p["recommendations"] if r["state"] in ("Awaiting approval", "Recommended")), p["recommendations"][0] if p["recommendations"] else None)
    crit = []
    for a in site.get("equipment", []):
        if a["flex_class"] == "F" and a["type"] in ("display_refrigeration", "fire_protection", "it_load", "medical_home", "lighting_emergency"):
            crit.append(dict(asset=a["name"], status="no alarms (no telemetry connected — monitoring by meter only)"))
    return dict(site_id=site["site_id"], status="ok", source=d["source"], provenance=d["provenance"], replay_date=TODAY if is_demo(site) else d.get("date"),
                clock=hhmm, slot=k, now_kw=round(float(d["load"][k]), 3), now_grid_kw=round(float(d["grid"][k]), 3), now_pv_kw=round(float(d["pv"][k]), 3),
                so_far=dict(load_kwh=round(load_so_far, 2), pv_kwh=round(pv_so_far, 2), import_kwh=round(float(np.nansum(np.maximum(g, 0)) * DT), 2),
                            export_kwh=round(float(np.nansum(np.maximum(-g, 0)) * DT), 2), peak_kw=round(float(np.nanmax(g)), 2), cost=cost),
                next_hours=dict(load_q50=[round(float(x), 3) for x in d["d50"][k:k + 16]], pv_q50=[round(float(x), 3) for x in d["pv50"][k:k + 16]]),
                series=dict(load=_r(d["load"]), pv=_r(d["pv"]), grid=_r(d["grid"])), next_recommendation=nxt, critical=crit,
                freshness="Demonstration replay: data up to the replay clock (SIMULATED)" if is_demo(site) else f"Uploaded file, last interval {site['data_sources'][-1]['last_update']}")


def energy(acc, site, rng="today", start=None, end=None):
    ST.need(acc, "read_meter")
    if rng == "custom":
        if not (start and end):
            raise ST.Invalid("custom range needs start and end dates")
        dates = [x for x in _dates(site, 400) if start <= x <= end]
    else:
        n = dict(today=1, yesterday=2, d7=7, d30=30)[rng]
        dates = _dates(site, n)
        if rng == "yesterday":
            dates = dates[:1]
    if not dates:
        return dict(status="no data", note="No interval data for this period.")
    tar = tariff_of(site)
    rows, prof = [], None
    for x in dates:
        d = day(site, x)
        b = TF.bill(tar, d["load"], d["pv"], net_kw=d["grid"], days=1) if tar else None
        rows.append(dict(date=x, load_kwh=round(float(np.nansum(d["load"]) * DT), 2), pv_kwh=round(float(np.nansum(d["pv"]) * DT), 2),
                         import_kwh=round(float(np.nansum(np.maximum(d["grid"], 0)) * DT), 2), export_kwh=round(float(np.nansum(np.maximum(-d["grid"], 0)) * DT), 2),
                         peak_kw=round(float(np.nanmax(d["grid"])), 2), cost=None if b is None else b["total"], bill=b))
        prof = d
    hourly = [round(float(np.nanmean(prof["load"][h * 4:(h + 1) * 4])), 3) for h in range(24)]
    comp = None
    if len(dates) >= 2:
        comp = dict(latest=rows[-1]["load_kwh"], previous=rows[-2]["load_kwh"], change_pct=round((rows[-1]["load_kwh"] - rows[-2]["load_kwh"]) / max(rows[-2]["load_kwh"], 1e-9) * 100, 1))
    br = breakdown(site, prof)
    pf = (tar or {}).get("power_factor", {}).get("pf") if tar else None
    return dict(status="ok", range=rng, dates=dates, days=rows, profile=dict(date=dates[-1], load=_r(prof["load"]), pv=_r(prof["pv"]), grid=_r(prof["grid"]), hourly=hourly),
                comparison=comp, breakdown=br, source=prof["source"], provenance=prof["provenance"],
                power_quality="not available — no measured power-factor or voltage data" if pf is None else f"power factor {pf} (customer entered, not measured)",
                note=("Only 28 replay days exist in the demonstration dataset." if rng == "d30" and is_demo(site) else ""))


def breakdown(site, d):
    """MODELLED equipment-level split of one day's consumption."""
    eq = site.get("equipment") or []
    if not eq:
        return dict(rows=[], note="Add equipment to see where your electricity goes.")
    ctx = dict(temp_c=d["temp"], open=(site.get("opening", 9), site.get("closing", 21)))
    rows, used = [], np.zeros(96)
    for a in eq:
        if a["type"] in PL.USUAL_TYPES:
            u = PL.usual(a, ctx)
            if a["type"] in ("home_battery", "commercial_bess"):
                continue
            rows.append([a["name"], float(u.sum() * DT), a["flex_class"]])
            used += u
    total = float(np.nansum(d["load"]) * DT)
    rest = max(0.0, total - float(used.sum() * DT))
    w = [(a, a["rated_kw"] * DUTY.get(a["type"], .3)) for a in eq if a["type"] not in PL.USUAL_TYPES and a["type"] not in ("packing_line", "diesel_generator")]
    sw = sum(x for _, x in w) or 1
    for a, x in w:
        rows.append([a["name"], rest * x / sw, a["flex_class"]])
    rows.sort(key=lambda r: -r[1])
    return dict(rows=[dict(asset=n, kwh=round(k, 2), share=round(k / max(total, 1e-9), 3), flex_class=c) for n, k, c in rows],
                note="MODELLED split: planned equipment from its configured usual operation; the remainder shared by rated power × typical duty. Not measured.")


def _r(v):
    return [None if (x is None or (isinstance(x, float) and np.isnan(x))) else round(float(x), 3) for x in np.asarray(v, float)]


# ------------------------------------------------------------------ Tomorrow's plan
def _apply_decisions(site, date):
    """Equipment as the planner should see it after customer decisions for that date."""
    dec = site["decisions"].get(date, {})
    eq = []
    for a in site.get("equipment", []):
        x = dec.get(a["asset_id"])
        b = dict(a, params=dict(a["params"]))
        if x and x["action"] in ("reject", "override", "unavailable"):
            b["flex_enabled"] = False
        if x and x["action"] == "modify" and x.get("hour") is not None:
            h = float(x["hour"])
            p = b["params"]
            if b["type"] in ("washing_machine", "dishwasher", "dryer"):
                p["earliest"], p["deadline"] = h, min(24, h + p["cycle_min"] / 60)
                p["quiet_from"] = p["quiet_to"] = 0
            elif b["type"] == "water_treatment":
                p["earliest"], p["latest_end"] = h, min(24, h + p["run_h"])
            elif b["type"] in ("ev_ac_charger", "ev_smart_charger"):
                p["plug_in"] = h
        eq.append(b)
    return eq, dec


def plan(acc, site, date=TOMORROW):
    ST.need(acc, "recommendations")
    d = day(site, date)
    tar = tariff_of(site)
    if d is None:
        return dict(status="data unavailable", recommendations=[], note="No interval data: tomorrow's plan needs at least one week of 15-, 30- or 60-minute data.")
    if not tar:
        return dict(status="tariff missing", recommendations=[], note="Add your tariff so the plan can price each hour.")
    eq, dec = _apply_decisions(site, date)
    ctx = dict(base_q10=d["d10"], base_q50=d["d50"], base_q90=d["d90"], pv_q10=d["pv10"], pv_q50=d["pv50"], pv_q90=d["pv90"], temp_c=d["temp"], tariff=tar,
               contract_kw=(tar.get("demand") or {}).get("contract_kw") or site.get("sanctioned_kw"), open=(site.get("opening", 9), site.get("closing", 21)))
    t0 = time.time()
    res = PL.plan(ctx, eq)
    res["solve_s"] = round(time.time() - t0, 2)
    recs = []
    for r in res["assets"]:
        a = next(x for x in eq if x["asset_id"] == r["asset_id"])
        rec = _recommendation(acc, site, a, r, res, dec.get(a["asset_id"]), date, ctx)
        if rec:
            recs.append(rec)
    if site["site_id"] == "SITE-300":
        pk = _plant_packing(acc, site, date, dec)
        recs += pk
        for r in pk:   # the packing block is priced by the Surya300 process engine, not by the site MILP: add it to the plan totals once
            if r["state"] != "Rejected":
                g = r["saving_inr"]
                m = res["money"]
                m["saving_q50"] = round(m["saving_q50"] + g, 2)
                m["saving_low_solar_high_demand"] = round(m["saving_low_solar_high_demand"] + g, 2)
                m["plan_bill"] = dict(m["plan_bill"], total=round(m["plan_bill"]["total"] - g, 2))
                res["energy"]["shifted_kwh"] = round(res["energy"]["shifted_kwh"] + r["shifted_kwh"], 3)
                res["notes"].append("Plan totals include the packing re-timing priced by the Surya300 process engine (product buffer 0–1,000 t).")
    recs.sort(key=lambda x: (x["state"] not in ("Awaiting approval", "Recommended"), -x["saving_inr"]))
    res.update(date=date, site_id=site["site_id"], source=d["source"], provenance=d["provenance"], recommendations=recs,
               flexibility=flexibility(acc, site, date, res, eq), safe_count=sum(1 for x in recs if x["safe"] and x["state"] == "Awaiting approval"),
               automation_paused=acc.get("automation_paused", False), uncertainty=dict(note="q10/q50/q90 demand and solar from the forecast; the plan's site limit is checked on high demand (q90) with low solar (q10)." if is_demo(site) else
                                                                                        "Uploaded-data site: q10/q50/q90 from the spread of the same weekday over up to four weeks; solar ESTIMATED from your system size without a weather feed (wide band)."))
    return res


def _recommendation(acc, site, a, r, res, dec, date, ctx):
    if not r["planned"] and not r["reason"]:
        return None
    moved = r["shifted_kwh"] + r["avoided_kwh"]
    material = r["est_saving_inr"] >= 0.5 or (moved >= 0.2 and r["est_saving_inr"] > 0)
    action = dec["action"] if dec else None
    if not r["planned"]:
        state = {"reject": "Rejected", "override": "Manually overridden", "unavailable": "Unavailable"}.get(action)
        if not state:
            state = "Connected but monitoring only" if a["flex_class"] == "F" else "Eligible for scheduling"
        if not (action or "infeasible" in r["reason"]):
            return None
    elif not material and not action:          # a recommendation the customer has acted on always stays visible
        return None
    else:
        state = {"approve": "Approved", "modify": "Approved"}.get(action, "Awaiting approval")
        if state == "Approved" and acc["consent"]["schedule_equipment"]["granted"]:
            state = "Scheduled"
        cmds = [c for c in site.get("commands", []) if c["asset_id"] == a["asset_id"] and c["date"] == date]
        if cmds and state == "Scheduled":
            state = cmds[-1]["state"] if cmds[-1]["state"] not in ("Scheduled",) else "Scheduled"
    p = a["params"]
    title, why, cons, fail, inconv = _words(a, r, res, ctx)
    conf = _confidence(site, a, r, res)
    opts = _options(a, ctx) if r["planned"] or action == "modify" else []
    safe = a["flex_class"] in ("A", "D") or (a["flex_class"] == "B" and p.get("policy", "precool_only") == "precool_only" and a["type"] != "cold_room")
    prof = [(round(i / 4, 2), round(v, 3)) for i, v in enumerate(r["plan_kw"]) if v > 1e-6]
    return dict(rec_id=f"{date}:{a['asset_id']}", asset_id=a["asset_id"], asset=a["name"], type=a["type"], flex_class=a["flex_class"], date=date,
                title=title, why=why, constraints=cons, failure=fail, inconvenience=inconv, confidence=conf, state=state, decision=action,
                decision_hour=(dec or {}).get("hour"), start=r["start"], end=r["end"], usual_start=_first(r["usual_kw"]),
                kwh=r["energy_kwh"], shifted_kwh=r["shifted_kwh"], avoided_kwh=r["avoided_kwh"], evening_kw_change=r["evening_kw_change"], peak_kw_change=r["peak_kw_change"],
                saving_inr=r["est_saving_inr"], saving_energy_inr=r.get("saving_energy_inr", r["est_saving_inr"]), saving_demand_inr=r.get("saving_demand_inr", 0.0),
                saving_label="ESTIMATED for tomorrow (q50 forecast, your tariff)" + ("; the demand-charge part is a daily share and is realised only if tomorrow would set the month's maximum demand" if r.get("saving_demand_inr", 0) > 0.005 else ""),
                planned=r["planned"], reason=r["reason"],
                usual_kw=r["usual_kw"], plan_kw=r["plan_kw"], extra=r["extra"], options=opts, safe=safe and r["planned"], profile=prof,
                plan_kw_max=round(max(r["plan_kw"]), 3), can=dict(approve=r["planned"] and action is None, modify=bool(opts) and action in (None, "modify"),
                                                               reject=r["planned"] and action is None, undo=action is not None))


def _first(v):
    for i, x in enumerate(v):
        if x > 1e-6:
            return i / 4
    return None


def hh(h):
    if h is None:
        return "—"
    h = h % 24
    return f"{int(h):02d}:{int(round((h % 1) * 60)):02d}"


def _words(a, r, res, ctx):
    p, t = a["params"], a["type"]
    s, e = hh(r["start"]), hh(r["end"])
    us = hh(_first(r["usual_kw"]))
    pv = np.asarray(ctx["pv_q50"])
    solar_share = 0.0
    if r["energy_kwh"] > 0:
        pk = np.asarray(r["plan_kw"])
        solar_share = float(np.minimum(pk, np.maximum(pv - np.asarray(ctx["base_q50"]) + pk, 0)).sum() * DT / r["energy_kwh"])
    if not r["planned"]:
        return (f"{a['name']}: usual schedule kept", [r["reason"]], [a["constraint_text"]], ["Nothing changes: the equipment runs as usual."], "none")
    cons = [a["constraint_text"]]
    fail = []
    if t.startswith("ev_ac") or t.startswith("ev_smart"):
        need = (p["target_pct"] - p["soc_pct"]) / 100 * p["battery_kwh"]
        title = f"Charge your EV {s}–{e}" + (" during the solar window" if solar_share > .3 else "")
        why = [f"Moves {r['shifted_kwh']:.1f} kWh of charging away from {us}, when your tariff is higher.",
               f"About {solar_share * 100:.0f} % of this charging can come from your own solar (forecast q50)." if solar_share > 0.05 else "Charging falls in lower-priced hours."]
        cons = [f"Reaches {p['target_pct']:.0f} % ({need:.1f} kWh added) before your {int(p['departure']):02d}:00 departure — guaranteed by the plan.",
                f"Charger between {p['min_kw']} and {p['max_kw']} kW while plugged in ({int(p['plug_in']):02d}:00–{int(p['departure']):02d}:00).", "No vehicle-to-home or vehicle-to-grid."]
        fail = ["If solar is lower than forecast, the same charging takes more grid electricity; the departure charge is still met.",
                "If the car is not plugged in by the start time, charging begins when you plug in.", "You can override at the charger or in the app at any time."]
        inc = "The car must be plugged in during the day."
    elif t in ("water_pump", "borewell_pump", "domestic_pumps_biz"):
        lv = r["extra"].get("tank_l") or []
        title = f"Fill the water tank {s}–{e}" if r["shifted_kwh"] > 0 else "Keep pumping as usual"
        why = [f"Pumping moves {r['shifted_kwh']:.2f} kWh to cheaper or sunnier hours."]
        cons = [f"Tank never below {p['min_level_l']:.0f} L (plan minimum {min(lv):.0f} L of {p['tank_l']:.0f} L)." if lv else a["constraint_text"],
                f"Ends the day at least as full as usual.", f"Pump only between {int(p['earliest']):02d}:00 and {int(p['latest']) % 24:02d}:00."]
        fail = ["If water use is higher than expected, the float switch takes over and the pump runs as usual.", "Tank level is estimated (no level sensor connected)."]
        inc = "None expected."
    elif t in ("washing_machine", "dishwasher", "dryer"):
        title = f"Run the {a['name'].lower()} at {s}"
        why = [f"Instead of {us}: {r['shifted_kwh']:.2f} kWh in a cheaper or sunnier slot."]
        cons = [f"Finishes by {int(p['deadline']):02d}:00; not during quiet hours ({int(p['quiet_from']):02d}:00–{int(p['quiet_to']):02d}:00)."]
        fail = ["Needs a smart plug or the appliance's delay-start; otherwise start it yourself at the suggested time."]
        inc = "Laundry or dishes ready at a different time."
    elif t == "geyser":
        title = f"Heat water {s}–{e}"
        why = ["Heating finishes in time with less expensive electricity." if r["est_saving_inr"] > 0 else "Heating stays at the usual time."]
        cons = [f"Hot water ready by {int(p['ready_by']):02d}:00 at {p['hot_c']:.0f} °C."]
        fail = ["Standby losses mean heating very early wastes energy; the plan heats at most 3 hours ahead."]
        inc = "None expected."
    elif t in ("split_ac", "chiller", "cold_room"):
        T = r["extra"].get("temp_c") or []
        title = {"split_ac": "Pre-cool your home before the evening peak", "chiller": "Pre-cool the building before peak hours", "cold_room": "Pre-chill the cold room before peak hours"}[t]
        why = [f"Cooling a little earlier lowers cooling during {hh(17)}–{hh(22)} by {-r['evening_kw_change']:.2f} kW on average." if r["evening_kw_change"] < 0 else "Cooling is timed to the cheaper hours."]
        band = f"{p['min_c']}–{p['setpoint_c'] + 0.25 if p.get('policy', 'comfort_band') == 'precool_only' and t != 'cold_room' else p['max_c']} °C"
        cons = [f"Temperature kept within {band} while occupied (plan range {min(T[1:]):.1f}–{max(T[1:]):.1f} °C)." if T else a["constraint_text"],
                "Never switched off; never warmer than your setpoint under the pre-cool policy." if t != "cold_room" else "Product temperature limits always respected."]
        if t == "chiller":
            cons.append(f"Minimum load {p['min_load_pct']:.0f} % while open; sequencing stays with the BMS.")
        fail = ["The thermal model is simplified (first order, ASSUMED building data); actual temperatures may differ.",
                "If the space warms faster than expected, the thermostat/BMS cools as usual — comfort and product safety come first."]
        inc = "Slightly cooler space before peak hours."
    elif t in ("home_battery", "commercial_bess"):
        so = r["extra"].get("soc_kwh") or []
        title = "Use your battery for the evening peak"
        why = ["Charges from surplus solar or cheaper hours and supplies your own evening use."]
        cons = [f"Never below the {r['extra'].get('reserve_kwh', 0):.1f} kWh backup reserve (plan minimum {min(so):.1f} kWh).", "No export from the battery unless permitted.",
                "Ends the day at least as charged as it started."]
        fail = ["If solar is low, the battery charges less and discharges less; the backup reserve is kept."]
        inc = "None."
    elif t in ("ahu", "lighting_nonessential"):
        title = "Limit AHU fan speed during peak" if t == "ahu" else "Dim decorative lighting during peak"
        why = [f"Reduces {r['avoided_kwh'] + (r['extra'].get('reduced_kwh', 0) if t == 'ahu' else 0) * 0:.2f} kWh in peak hours."]
        cons = [f"At most {p['max_reduction_pct']:.0f} % for {p['max_duration_min']:.0f} min between {int(p['window_from']):02d}:00 and {int(p['window_to']):02d}:00."]
        if t == "ahu":
            cons.append(f"Recovery energy after the window: {r['extra'].get('recovered_kwh', 0):.2f} kWh (rebound).")
        fail = ["Needs a BMS write path; with no connected BMS this is advice for the facility team."]
        inc = "Lower fan speed or lighting level in common areas."
    elif t == "ev_fleet":
        title = "Coordinate EV charging across the charger group"
        why = [f"Spreads charging so the group never exceeds {p['group_limit_kw']:.0f} kW and avoids starting together."]
        cons = [f"Each of {len(p['sessions'])} sessions gets its energy before departure."]
        fail = ["A late arrival or early departure changes the plan; drivers can always override at the charger."]
        inc = "Charging power varies during the stay."
    elif t == "water_treatment":
        title = f"Run water treatment at {s}"
        why = [f"Instead of {us}, using cheaper or sunnier hours."]
        cons = [f"Completes inside the approved window {int(p['earliest']):02d}:00–{int(p['latest_end']) % 24:02d}:00."]
        fail = ["If the process needs to run at the usual time, the operator keeps it there."]
        inc = "Treatment runs at a different time."
    else:
        title, why, inc = f"{a['name']}", [], "—"
    return title, why, cons, fail, inc


def _confidence(site, a, r, res):
    pv = np.asarray(res["site"]["pv_q50"])
    width = float((np.asarray(res["site"]["pv_q90"]) - np.asarray(res["site"]["pv_q10"])).sum() / max(pv.sum(), 1e-9)) if pv.sum() > 0 else 0
    if not is_demo(site):
        return dict(level="low", why="uploaded-data site: simple baseline forecast and no weather feed")
    lvl = "medium"
    why = "SIMULATED data and uncalibrated forecast bands"
    if a["type"] in ("split_ac", "chiller", "cold_room"):
        lvl, why = "low", "simplified thermal model with ASSUMED building parameters"
    elif width > 1.2 and r["est_saving_inr"] > 0 and a["type"] in ("ev_ac_charger", "ev_smart_charger", "home_battery"):
        why += "; solar forecast band is wide"
    return dict(level=lvl, why=why)


def _options(a, ctx):
    p, t = a["params"], a["type"]
    if t in ("washing_machine", "dishwasher", "dryer"):
        ok = PL.starts(a)
        return [h for h in range(24) if ok[h * 4]]
    if t == "water_treatment":
        return [h for h in range(int(p["earliest"]), int(p["latest_end"] - p["run_h"]) + 1)]
    if t in ("ev_ac_charger", "ev_smart_charger"):
        need = (p["target_pct"] - p["soc_pct"]) / 100 * p["battery_kwh"] / p["eff"]
        hrs = []
        for h in range(24):
            win = PL.in_window(h, p["departure"]).sum() * DT
            if PL.in_window(p["plug_in"], p["departure"])[h * 4] and need <= p["max_kw"] * win:
                hrs.append(h)
        return hrs
    return []


def _plant_packing(acc, site, date, dec):
    """SITE-300 packing reuses the Surya300 engine's process-constrained options (product buffer 0–1000 t)."""
    from ..s300 import recommend as RC
    SV, run = _run()
    rec = RC.recommendation(run, "SITE-300", date)
    if rec.get("proposed_hour") is None:
        return []
    a = next((x for x in site["equipment"] if x["type"] == "packing_line"), None)
    if not a:
        return []
    x = dec.get(a["asset_id"])
    state = {"approve": "Scheduled", "modify": "Scheduled", "reject": "Rejected"}.get(x["action"] if x else None, "Awaiting approval")
    h = float(x["hour"]) if (x and x.get("hour") is not None) else rec["proposed_hour"]
    u0 = rec["job"].get("usual_start_h")
    eve = lambda s0: 1.0 if (s0 is not None and s0 < 22 and s0 + 2 > 17) else 0.0      # the 2 h block overlaps 17–22 h
    d_eve = round((eve(h) - eve(u0)) * rec["job"]["kw"], 1)
    gain = round(rec["expected"]["gain_inr"] or 0, 2)
    return [dict(rec_id=f"{date}:{a['asset_id']}", asset_id=a["asset_id"], asset=a["name"], type="packing_line", flex_class="E", date=date,
                 title=f"Run the packing block at {hh(h)}", why=rec["why"][:2], constraints=rec["constraints"][:3] + ["Ammonia/urea synthesis, steam, utilities and safety systems stay locked."],
                 failure=rec["risks"][:2], inconvenience="Packing crew timing changes.", confidence=dict(level=rec["confidence"]["level"], why="Surya300 process model"),
                 state=state, decision=x["action"] if x else None, decision_hour=(x or {}).get("hour"), start=h, end=h + 2, usual_start=rec["job"].get("usual_start_h"),
                 kwh=rec["job"]["energy_kwh"], shifted_kwh=rec["job"]["energy_kwh"], avoided_kwh=0.0, evening_kw_change=d_eve, peak_kw_change=0.0,
                 saving_inr=gain, saving_energy_inr=gain, saving_demand_inr=0.0, saving_label="ESTIMATED by the Surya300 engine (forecast)", planned=True, reason="",
                 usual_kw=[], plan_kw=[], extra={}, options=[o["hour"] for o in rec["options"] if o["feasible"]], safe=False, profile=[], plan_kw_max=rec["job"]["kw"],
                 can=dict(approve=x is None, modify=x is None, reject=x is None, undo=x is not None))]


def decide(acc, site, date, asset_id, action, hour=None):
    if action not in ("approve", "modify", "reject", "undo", "override", "unavailable"):
        raise ST.Invalid("unknown action")
    if action in ("approve", "modify"):
        ST.need(acc, "schedule_equipment")
    if not any(a["asset_id"] == asset_id for a in site["equipment"]):
        raise ST.NotFound("unknown asset")
    d = site["decisions"].setdefault(date, {})
    if action == "undo":
        d.pop(asset_id, None)
        site["commands"] = [c for c in site["commands"] if not (c["asset_id"] == asset_id and c["date"] == date and c["state"] != "Command acknowledged")]
    else:
        if action == "modify":
            if hour is None:
                raise ST.Invalid("modify needs a start hour")
            a = next(x for x in site["equipment"] if x["asset_id"] == asset_id)
            opts = _options(a, {}) if a["type"] != "packing_line" else None
            if opts is not None and int(hour) not in opts:
                raise ST.Invalid(f"{hh(float(hour))} is not a feasible start for {a['name']}")
        d[asset_id] = dict(action=action, hour=None if hour is None else float(hour), at=ST.NOW())
    ST.metric(acc, f"decision_{action}")
    ST.audit(acc, "customer", f"recommendation {action}", f"{asset_id} {date}" + (f" at {hh(float(hour))}" if hour is not None else ""), site["site_id"])
    return d.get(asset_id)


def approve_safe(acc, site, date=TOMORROW):
    p = plan(acc, site, date)
    n = 0
    for r in p["recommendations"]:
        if r["safe"] and r["state"] == "Awaiting approval":
            decide(acc, site, date, r["asset_id"], "approve")
            n += 1
    return n


def execute(acc, site, date=TOMORROW, mode="simulation"):
    """Hand approved, scheduled actions to the command service (separate module)."""
    p = plan(acc, site, date)
    out = []
    for r in p["recommendations"]:
        if r["decision"] in ("approve", "modify") and r["state"] in ("Scheduled",):
            a = next(x for x in site["equipment"] if x["asset_id"] == r["asset_id"])
            if any(c["asset_id"] == a["asset_id"] and c["date"] == date and c["state"] in ("Command acknowledged", "Command sent") for c in site["commands"]):
                continue
            out.append(CM.dispatch(acc, site, a, r, mode))
    return out


# ------------------------------------------------------------------ flexibility inventory
def flexibility(acc, site, date, res, eq):
    rows = []
    usual = {r["asset_id"]: np.asarray(r["usual_kw"]) for r in res["assets"]}
    planned = {r["asset_id"]: np.asarray(r["plan_kw"]) for r in res["assets"]}
    pk = (PL.HOURS >= 17) & (PL.HOURS < 22)
    down = np.zeros(96)
    for a in eq:
        p, t = a["params"], a["type"]
        u = usual.get(a["asset_id"], np.zeros(96))
        r = dict(asset_id=a["asset_id"], asset=a["name"], flex_class=a["flex_class"], connected_kw=a["rated_kw"], available_kw=0.0, up_kw=0.0, down_kw=0.0,
                 shiftable_kwh=0.0, curtailable_kwh=0.0, storage_kwh=0.0, duration_h=0.0, response="—", rebound="—", confidence="—", window=a.get("availability_window"),
                 state=None, reason=None)
        if not a["flex_enabled"] or a["essential"] or a["flex_class"] == "F" or t not in PL.USUAL_TYPES:
            r.update(state="Connected but monitoring only" if a["flex_class"] == "F" else ("Unavailable" if not a["flex_enabled"] else "Eligible for scheduling"),
                     reason=a["constraint_text"] if a["flex_class"] == "F" else ("flexibility switched off" if not a["flex_enabled"] else "process model handled by the plant engine"))
            if t == "packing_line":
                r.update(shiftable_kwh=a["rated_kw"] * p["run_h"], down_kw=a["rated_kw"], available_kw=a["rated_kw"], duration_h=p["run_h"], rebound="100 % (re-timed)", confidence="medium", state="Eligible for scheduling")
            rows.append(r)
            continue
        dn = u.copy()
        if t in ("ev_ac_charger", "ev_smart_charger"):
            need = (p["target_pct"] - p["soc_pct"]) / 100 * p["battery_kwh"] / p["eff"]
            win = PL.in_window(p["plug_in"], p["departure"]).sum() * DT
            r.update(shiftable_kwh=need, down_kw=float(u.max()), up_kw=p["max_kw"], duration_h=max(0.0, win - need / p["max_kw"]), response="< 1 min (OCPP) / minutes (cloud API)", rebound="100 % — the energy is still delivered before departure")
        elif t == "ev_fleet":
            need = sum(s["kwh"] for s in p["sessions"]) / p["eff"]
            r.update(shiftable_kwh=need, down_kw=float(u.max()), up_kw=p["group_limit_kw"], duration_h=0.0, response="< 1 min (OCPP)", rebound="100 %")
        elif t in ("water_pump", "borewell_pump", "domestic_pumps_biz"):
            rate = p["demand_l_day"] / 24
            r.update(shiftable_kwh=float(u.sum() * DT), down_kw=a["rated_kw"], up_kw=a["rated_kw"], duration_h=max(0.0, (p["level_l"] - p["min_level_l"]) / max(rate, 1e-9)), response="seconds (relay)", rebound="100 % — the tank must be refilled")
        elif t in ("washing_machine", "dishwasher", "dryer", "water_treatment"):
            r.update(shiftable_kwh=float(u.sum() * DT), down_kw=float(u.max()), up_kw=float(u.max()), duration_h=float(len(_options(a, {}))), response="next cycle", rebound="100 %")
        elif t == "geyser":
            r.update(shiftable_kwh=float(u.sum() * DT), down_kw=a["rated_kw"], up_kw=a["rated_kw"], duration_h=3.0, response="seconds (relay)", rebound="100 % + standby loss")
        elif t in ("split_ac", "chiller", "cold_room"):
            band = (p["max_c"] if p.get("policy", "comfort_band") == "comfort_band" or t == "cold_room" else p["setpoint_c"] + .25) - p["min_c"]
            dur = band * p["thermal_kwh_per_c"] / max(p["loss_kw_per_c"] * 5, 1e-9)
            r.update(down_kw=float(u[pk].max()) if u[pk].any() else 0.0, up_kw=max(0.0, a["rated_kw"] - float(u.max())), duration_h=round(min(dur, 4.0), 2),
                     storage_kwh=round(band * p["thermal_kwh_per_c"] / p["cop"], 2), response="minutes (thermostat / BMS)", rebound="pre-cooling energy before; partial recovery after")
        elif t in ("ahu", "lighting_nonessential"):
            red = p["max_reduction_pct"] / 100 * u
            dn = red
            r.update(down_kw=float(red.max()), curtailable_kwh=float(min(red.sum() * DT, red.max() * p["max_duration_min"] / 60)), duration_h=p["max_duration_min"] / 60,
                     response="minutes (BMS)", rebound="30 % recovered after the window (ASSUMED)" if t == "ahu" else "none — the energy is avoided")
        elif t in ("home_battery", "commercial_bess"):
            cap = p["capacity_kwh"]
            rs = max(p["min_reserve_pct"], p["backup_reserve_pct"]) / 100 * cap
            avail = max(0.0, p["soc_pct"] / 100 * cap - rs)
            r.update(down_kw=p["max_discharge_kw"], up_kw=p["max_charge_kw"], storage_kwh=round(cap - rs, 2), duration_h=round(avail / max(p["max_discharge_kw"], 1e-9), 2),
                     response="seconds (inverter)", rebound="recharge later at round-trip efficiency")
            dn = np.full(96, min(p["max_discharge_kw"], avail / 5 * 1))
        r["available_kw"] = round(float(dn[pk].mean()) if pk.any() else 0.0, 3)
        r["confidence"] = "low" if t in ("split_ac", "chiller", "cold_room") else "medium"
        r["state"] = "Available for flexibility"
        down += dn
        rows.append(r)
    res_site = np.maximum(np.asarray(res["site"]["usual_kw"]), 0)
    coinc = np.minimum(down, res_site)
    for r in rows:
        for k in ("connected_kw", "available_kw", "up_kw", "down_kw", "shiftable_kwh", "curtailable_kwh", "storage_kwh", "duration_h"):
            r[k] = round(float(r[k]), 3)
    return dict(rows=rows, sum_rated_kw=round(sum(r["connected_kw"] for r in rows), 2), sum_flexible_rated_kw=round(sum(r["connected_kw"] for r in rows if r["state"] == "Available for flexibility"), 2),
                coincident_evening_kw=round(float(coinc[pk].mean()), 3), coincident_evening_min_kw=round(float(coinc[pk].min()), 3),
                note="Coincident flexibility = per-slot sum of each asset's realistic reduction, capped by the site's own import; not the sum of rated power. "
                     "Transformer and feeder limits are applied only where validated network data exists (Surya300 network data is HYPOTHETICAL).")


# ------------------------------------------------------------------ savings
def savings(acc, site):
    ST.need(acc, "read_meter")
    tar = tariff_of(site)
    if not tar:
        return dict(status="tariff missing", note="Add your tariff to calculate costs and savings.")
    if not is_demo(site):
        return dict(status="estimate only", note="Savings need a period with SuryaSetu plans applied and a baseline; with uploaded data only the plan estimate for tomorrow is available.",
                    plan=_plan_money(acc, site))
    SV, run = _run()
    j = run.model.pos[site["site_id"]]
    p0, p1, pv = run.site["p0"][:, j], run.site["p1"][:, j], run.site["gen"][:, j]
    load0 = p0 + pv
    days = run.model.days
    b0, b1 = TF.bill(tar, load0, pv, net_kw=p0, days=days), TF.bill(tar, load0, pv, net_kw=p1, days=days)
    moved = float(run.site["delivered"][:, j].sum() * DT)
    self0 = float(np.minimum(load0, pv).sum() * DT)
    fee_day = {"Home": .8, "Mall": 45, "Office": 25, "Fertiliser": 320}.get(site["kind"], 25)
    wear = moved * (1.0 if site["site_id"] == "SITE-300" else .15)
    gross = b0["total"] - b1["total"]
    sub = fee_day * days
    m = 30 / days
    out = dict(status="ok", period=f"{run.model.dates[0]} – {run.model.dates[-1]} ({days} days, SIMULATED replay)",
               baseline_bill=b0, actual_bill=b1, actual_label="SIMULATED: the replay with SuryaSetu schedules applied — not a metered bill",
               metered_bill="not available — no metered bill or smart-meter data connected",
               rows=[dict(item="Energy shifted (moved in time, not saved)", value=round(moved, 2), unit="kWh"),
                     dict(item="Energy avoided", value=0.0, unit="kWh", note="the plan in this replay only re-times energy"),
                     dict(item="Solar self-consumption", value=round(self0, 2), unit="kWh"),
                     dict(item="Grid import avoided", value=round(b0["import_kwh"] - b1["import_kwh"], 2), unit="kWh"),
                     dict(item="Energy-charge saving", value=round(b0["energy"] - b1["energy"] - (b0["export_credit"] - b1["export_credit"]), 2), unit="₹"),
                     dict(item="Demand-charge saving", value=round(b0["demand"] - b1["demand"], 2), unit="₹"),
                     dict(item="Equipment operating cost (wear)", value=round(-wear, 2), unit="₹"),
                     dict(item="SuryaSetu subscription", value=round(-sub, 2), unit="₹", note=f"₹{fee_day}/day (ASSUMED price)"),
                     dict(item="Net customer benefit (estimated)", value=round(gross - wear - sub, 2), unit="₹")],
               monthly=dict(bill_baseline=round(b0["total"] * m, 0), bill_with=round(b1["total"] * m, 0), net_benefit=round((gross - wear - sub) * m, 0)),
               verified=dict(value=None, note="VERIFIED savings need metered delivery against a baseline (M&V). None exists in this demonstration."),
               plan=_plan_money(acc, site), by_recommendation=_plan_money(acc, site).get("by_recommendation", []),
               budget=site["preferences"].get("budget_inr_month"))
    return out


def _plan_money(acc, site):
    try:
        p = plan(acc, site)
    except ST.Forbidden:
        return dict(status="permission denied")
    if "money" not in p:
        return dict(status=p.get("status"))
    return dict(date=p["date"], usual=p["money"]["usual_bill"]["total"], plan=p["money"]["plan_bill"]["total"], saving=p["money"]["saving_q50"],
                saving_stressed=p["money"]["saving_low_solar_high_demand"], by_recommendation=[dict(asset=r["asset"], title=r["title"], saving=r["saving_inr"], state=r["state"]) for r in p["recommendations"]])


# ------------------------------------------------------------------ reports (CSV) and metrics
def report_csv(acc, site, kind):
    ST.need(acc, "read_meter")
    buf = io.StringIO()
    w = csv.writer(buf)
    if kind == "daily":
        e = energy(acc, site, "d30")
        w.writerow(["date", "consumption_kwh", "solar_kwh", "grid_import_kwh", "grid_export_kwh", "peak_kw", "cost_inr", "data_label"])
        for r in e.get("days", []):
            w.writerow([r["date"], r["load_kwh"], r["pv_kwh"], r["import_kwh"], r["export_kwh"], r["peak_kw"], r["cost"], e["source"]])
    elif kind == "recommendations":
        p = plan(acc, site)
        w.writerow(["date", "asset", "recommendation", "state", "start", "end", "kwh", "shifted_kwh", "estimated_saving_inr", "confidence"])
        for r in p.get("recommendations", []):
            w.writerow([r["date"], r["asset"], r["title"], r["state"], hh(r["start"]), hh(r["end"]), r["kwh"], r["shifted_kwh"], r["saving_inr"], r["confidence"]["level"]])
    elif kind == "equipment":
        w.writerow(["asset_id", "name", "type", "flex_class", "rated_kw", "essential", "flexibility", "control_interface", "constraint"])
        for a in site["equipment"]:
            w.writerow([a["asset_id"], a["name"], a["type"], a["flex_class"], a["rated_kw"], a["essential"], a["flex_enabled"], a["control_interface"], a["constraint_text"]])
    elif kind == "audit":
        w.writerow(["at", "actor", "action", "detail", "site_id"])
        for x in acc["audit"]:
            if x.get("site_id") in (None, site["site_id"]):
                w.writerow([x["at"], x["actor"], x["action"], x["detail"], x.get("site_id")])
    else:
        raise ST.Invalid("unknown report")
    return buf.getvalue()


def metrics(acc):
    m = acc.get("metrics", {})
    dec = {k: m.get(f"decision_{k}", 0) for k in ("approve", "modify", "reject", "undo", "override")}
    tot = dec["approve"] + dec["modify"] + dec["reject"]
    st = acc["onboarding"]["steps"]
    sites = acc["sites"]
    eq = [a for s in sites for a in s["equipment"]]
    return dict(onboarding_completion=round(sum(st.values()) / len(st), 3), data_connected=any(st.get("data") for _ in [0]) or any(s.get("source") == "surya300" for s in sites),
                first_recommendation_at=m.get("first_recommendation_at"), created=acc["created"],
                acceptance_rate=None if not tot else round((dec["approve"] + dec["modify"]) / tot, 3), modification_rate=None if not tot else round(dec["modify"] / tot, 3),
                rejection_rate=None if not tot else round(dec["reject"] / tot, 3), decisions=dec,
                asset_availability=round(sum(1 for a in eq if a["flex_enabled"]) / max(1, sum(1 for a in eq if a["flex_class"] != "F")), 3),
                execution=dict(simulated_acknowledged=m.get("commands_acknowledged_simulated", 0), failed_safely=m.get("commands_failed_safely", 0), not_sent=m.get("commands_not_sent", 0),
                               real_execution="none — no device connected"),
                verified=dict(kwh_shifted=None, kwh_avoided=None, inr=None, note="not available: no metered verification"),
                retention="not measurable in a demonstration", safety_comfort_violations=0,
                primary=dict(name="Verified net customer value per active site per month", value=None, note="not available until metered verification exists; estimated value is on the Savings page"))


# ------------------------------------------------------------------ assistant
INTENTS = [("bill", r"bill|cost|expensive|higher"), ("ev", r"\bev\b|charge|car|vehicle"), ("top", r"most|biggest|which equipment uses|uses the most"),
           ("ac", r"\bac\b|air.?con|cool"), ("solar", r"solar|pv"), ("reject", r"reject|don'?t follow|ignore"), ("peak", r"peak|demand"),
           ("flex", r"flexib|available|which equipment can")]


def assistant(acc, site, text):
    import re as _re
    t = (text or "").lower()
    intent = next((k for k, rx in INTENTS if _re.search(rx, t)), "help")
    facts, link = [], None
    try:
        if intent == "bill":
            e = energy(acc, site, "d7")
            if e.get("status") != "ok" or not e["days"][0]["cost"]:
                return _ans(intent, "I can't compare bills yet: I need interval data and your tariff.", [], "settings")
            d = e["days"]
            a, b = sum(x["cost"] for x in d[-3:]) / 3, sum(x["cost"] for x in d[:3]) / 3
            facts = [f"Average daily cost, last 3 days: ₹{a:.0f}; first 3 days of the week: ₹{b:.0f} ({(a - b) / b * 100:+.0f} %).",
                     f"Consumption {sum(x['load_kwh'] for x in d[-3:]) / 3:.1f} vs {sum(x['load_kwh'] for x in d[:3]) / 3:.1f} kWh/day.", f"Source: {e['source']}."]
            top = (e["breakdown"]["rows"] or [{}])[0]
            if top:
                facts.append(f"Largest modelled use: {top.get('asset')} ({top.get('share', 0) * 100:.0f} % of the day, MODELLED).")
            return _ans(intent, "Here is what changed in your costs.", facts, "energy")
        p = plan(acc, site) if intent in ("ev", "reject", "flex", "ac", "peak") else None
        if intent == "ev":
            r = next((x for x in p["recommendations"] if x["type"].startswith("ev")), None)
            if not r:
                return _ans(intent, "No EV charger is configured for this site.", [], "devices")
            facts = [r["title"] + f" — estimated saving ₹{r['saving_inr']:.2f} tomorrow."] + r["why"] + r["constraints"][:1] + r["failure"][:1]
            return _ans(intent, "Charge later, in the planned window, unless you need the car sooner." if r["planned"] else "Keep your usual charging.", facts, "plan")
        if intent == "top":
            e = energy(acc, site, "today")
            rows = e["breakdown"]["rows"][:4]
            return _ans(intent, "Your largest uses today (MODELLED, not measured):", [f"{x['asset']}: {x['kwh']:.1f} kWh ({x['share'] * 100:.0f} %)" for x in rows], "energy")
        if intent == "ac":
            a = next((x for x in site["equipment"] if x["type"] in ("split_ac", "window_ac", "chiller")), None)
            if not a:
                return _ans(intent, "No air conditioner or chiller is configured.", [], "devices")
            facts = [a["constraint_text"], f"Policy: {a['params'].get('policy', 'precool_only').replace('_', ' ')}.",
                     "Fixed-speed ACs only get setpoint advice (compressor protection)." if a["type"] == "window_ac" else "The thermal model is simplified, so confidence is low."]
            return _ans(intent, "AC recommendations are restricted to protect comfort.", facts, "devices")
        if intent == "solar":
            e = energy(acc, site, "today")
            d = e["days"][-1]
            if d["pv_kwh"] <= 0:
                return _ans(intent, "No solar generation is recorded for this site.", [], "settings")
            facts = [f"Generated {d['pv_kwh']:.1f} kWh today; exported {d['export_kwh']:.1f} kWh.", f"So about {d['pv_kwh'] - d['export_kwh']:.1f} kWh ({(d['pv_kwh'] - d['export_kwh']) / d['pv_kwh'] * 100:.0f} %) was used on site.", f"Source: {e['source']}."]
            return _ans(intent, "Your solar use today:", facts, "energy")
        if intent == "reject":
            m = p.get("money", {})
            facts = [f"Tomorrow's usual-schedule bill: ₹{m['usual_bill']['total']:.0f}; with the plan: ₹{m['plan_bill']['total']:.0f} (estimate)." if m else "No plan yet.",
                     "Rejecting keeps every device on its usual schedule; nothing is sent to any device."]
            return _ans(intent, "Nothing bad happens if you reject — you just keep your usual costs.", facts, "plan")
        if intent == "peak":
            e = p["energy"]
            facts = [f"Tomorrow's forecast peak: {e['peak_kw'][0]:.1f} kW usual → {e['peak_kw'][1]:.1f} kW with the plan.",
                     f"Stressed peak (high demand, low solar): {e['stressed_peak_kw'][0]:.1f} → {e['stressed_peak_kw'][1]:.1f} kW.", "Peak contributors are MODELLED from your equipment list."]
            return _ans(intent, "About your demand peak:", facts, "performance")
        if intent == "flex":
            f = p["flexibility"]
            av = [r for r in f["rows"] if r["state"] == "Available for flexibility"]
            facts = [f"{len(av)} assets are available; coincident evening flexibility about {f['coincident_evening_kw']:.1f} kW (not the {f['sum_flexible_rated_kw']:.0f} kW of rated power)."] + [f"{r['asset']} (class {r['flex_class']})" for r in av[:5]]
            return _ans(intent, "Equipment with available flexibility:", facts, "devices")
    except ST.Forbidden as e:
        return _ans(intent, f"I can't answer that: {e}.", [], "settings")
    return _ans("help", "I can answer questions about your bill, EV charging, your largest uses, AC restrictions, solar use, rejecting the plan, demand peaks and flexibility.", [], None)


def _ans(intent, reply, facts, link):
    return dict(intent=intent, reply=reply, facts=facts, link=link, note="Deterministic answer from this site's data and plan; no language model; nothing is executed.")
