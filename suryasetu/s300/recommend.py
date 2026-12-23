"""
Consumer recommendations, the approval lifecycle, the System Impact panel and the deterministic Energy Assistant.

Lifecycle (every step is backed by the engine, nothing is a colour change):
  1 generated      the engine's day-ahead choice for the site's one eligible job (package method, forecast-based)
  2 reviewed       explanation: prices, solar forecast, contract margin, opening hours, deadline, protected equipment
  3 decided        approve / modify (another start hour) / reject  -> a decision in the run inputs
  4 simulated      a new run is executed (new run ID); infeasible decisions are reported, never executed
  5 propagated     bank, feeder, station, GRID-001, DISCOM and SLDC views read the same run
  6 delivery       "Physical delivery not connected" and "Verified physical delivery unavailable", always separate

The assistant is deterministic: it answers from these computed objects only. No language model is connected.
"""
from __future__ import annotations

import json
import re

import numpy as np

from . import engine as EN
from . import provider as PR
from . import service as SV

PREFS = PR.VAR / "preferences.json"
DELIVERY = "Physical delivery not connected"
VERIFY = "Verified physical delivery unavailable"
FACILITY = {"Home": "home", "Mall": "commercial", "Office": "office", "Fertiliser": "industry"}
DEMO = dict(home="SITE-001", commercial="SITE-281", office="SITE-291", industry="SITE-300", date="2026-03-26")


def prefs(site: str | None = None) -> dict:
    try:
        d = json.loads(PREFS.read_text(encoding="utf-8")) if PREFS.exists() else {}
    except ValueError:
        d = {}
    return d if site is None else d.get(site, {})


def set_prefs(site: str, values: dict) -> dict:
    M = SV.model()
    if site not in M.pos:
        raise KeyError(site)
    allowed = {"latest_finish_hour"}
    bad = [k for k in values if k not in allowed]
    if bad:
        raise ValueError(f"unknown preference {bad}")
    d = prefs()
    cur = d.get(site, {})
    for k, v in values.items():
        if v is None:
            cur.pop(k, None)
            continue
        v = int(v)
        if not 1 <= v <= 24:
            raise ValueError("latest finish must be a whole hour 1-24")
        cur[k] = v
    d[site] = cur
    PR.VAR.mkdir(parents=True, exist_ok=True)
    PREFS.write_text(json.dumps(d, indent=1), encoding="utf-8")
    return cur


def directory() -> dict:
    """Demonstration accounts for the facility selector: IDs and fictional names only (no consumption)."""
    S = SV.model().S
    out = {}
    for cat, fac in FACILITY.items():
        g = S[S.category == cat]
        out[fac] = [dict(site_id=r.site_id, display=r.display, job=r.job, pv=bool(r.dc_kwp > 0), battery=bool(r.battery_kwh > 0))
                    for r in g.itertuples()]
    return dict(facilities=out, demo=DEMO, note="Demonstration accounts on the hypothetical Surya Nagar 300 network.")


def _day_eval(run, j, k, hour):
    """Simulated replay of one site-day with the job at its usual time (hour None) or at `hour`, using the run's own
    demand, PV, tariff and the battery state at the start of that day (same physics as the engine)."""
    M = run.model
    rows = slice(k * 96, (k + 1) * 96)
    b = M.A["b"][rows, j]
    load = run.site["demand"][rows, j] - (b if hour is not None else 0)
    if hour is not None:
        slot = np.arange(96)
        load = load + ((slot >= hour * 4) & (slot < hour * 4 + M.duty[j])) * M.shift[j]
    pv = run.site["gen"][rows, j]
    bat = 0.0 if run.params.scenario == "battery_out" else M.battery[j]
    soc = float(run.site["soc"][k * 96 - 1, j]) if k > 0 else 0.0
    g = np.zeros(96)
    for t in range(96):
        n = load[t] - pv[t]
        ch = min(max(-n, 0), bat / 2, max(bat - soc, 0) / .2375) if t < 68 else 0.0
        ds = min(max(n, 0), bat / 2, soc * .95 * 4) if t >= 68 else 0.0
        soc = min(max(soc + .25 * (.95 * ch - ds / .95), 0), bat)
        g[t] = max(-M.export_limit[j], n + ch - ds)
    price = M.price[rows, j]
    bill = float((np.maximum(g, 0) * price + np.minimum(g, 0) * M.C["export_inr"]).sum() / 4)
    return dict(grid=g, load=load, bill=bill, import_kwh=float(g.clip(0).sum() / 4), peak_kw=float(g.max()),
                evening_kwh=float(g[68:88].clip(0).sum() / 4))


def _confidence(cat: str) -> dict:
    perf = PR.get().table("performance").set_index("category")
    if cat not in perf.index:
        return dict(level="unknown", basis="no category benchmark")
    c = float(perf.coverage[cat])
    lvl = "low" if c < .6 else "moderate" if c < .85 else "high (mechanical)" if cat == "Fertiliser" else "moderate-high"
    return dict(level=lvl, demand_band_coverage=round(c, 3), solar_band_coverage=round(float(perf.solar_coverage[cat]), 3),
                basis=f"{cat} held-out coverage of the uncalibrated ±22 % demand band is {c:.0%}"
                      + (" (plant demand repeats by construction: not forecasting skill)" if cat == "Fertiliser" else ""))


def recommendation(run, sid: str, date: str) -> dict:
    M, P = run.model, PR.get()
    if sid not in M.pos:
        raise KeyError(sid)
    P.check_date(date)
    j, k = M.pos[sid], M.dates.index(date)
    rows = slice(k * 96, (k + 1) * 96)
    sch = run.sched
    cat = M.kind[j]
    base_h = int(M.baseline_hour[j])
    dur_h = M.duty[j] / 4
    job_day = bool(M.A["b"][rows, j].sum() > 0)
    dec = next((x for x in getattr(run, "decisions", []) if x["site"] == sid and x["date"] == date), None)
    eng_h = int(sch["hour"][k, j]) if sch["hour"][k, j] >= 0 else None
    gross, fc = run.site["gross_forecast"], run.site["pv_forecast"]
    options = []
    for h in range(0, 24):
        if h * 4 + M.duty[j] > 96:
            continue
        o = M.day_option(gross, fc, run.params.mode, k, j, h)
        options.append(dict(hour=h, feasible=o["feasible"], gain_inr=round(o["gain"], 2), reasons=o["reasons"],
                            candidate=10 <= h <= 14))
    pref = prefs(sid)
    deadline = pref.get("latest_finish_hour")
    for o in options:
        o["meets_deadline"] = deadline is None or o["hour"] + dur_h <= deadline
    # status in the lifecycle
    done, booked, selected = bool(sch["done"][k, j]), bool(sch["booked"][k, j]), bool(sch["selected"][k, j])
    proposed_h = dec["hour"] if dec and dec.get("hour") is not None else eng_h
    if not job_day:
        status, note = "No recommendation", "no eligible flexible job on this day"
    elif dec:
        status = {"Rejected": "Rejected", "Infeasible": "Infeasible"}.get(dec["status"],
                                                                         "Modified" if dec["action"] == "modify" else "Approved in demonstration")
        note = dec["reason"]
    elif eng_h is None:
        status, note = "No recommendation", "no start between 10:00 and 14:00 passes the contract margin and economic test"
    elif done:
        status, note = "Scheduled in simulation", "scheduled under the dataset's assumed programme consent; you can modify or reject it"
    elif booked and (sch["override"][k, j] or sch["user_override"][k, j]):
        status, note = "Awaiting approval", "the dataset's customer-override rotation kept the usual time on this day"
    elif selected:
        status, note = "Awaiting approval", "proposed; the programme holdback (participation rate) did not book it without your approval"
    else:
        status, note = "Awaiting approval", "proposed; this site is not enrolled by default, so it needs your approval"
    if run.params.scenario == "override" and status == "Scheduled in simulation":
        status = "Infeasible"
    if deadline is not None and proposed_h is not None and proposed_h + dur_h > deadline and status == "Awaiting approval":
        status, note = "Infeasible", f"the proposed window ends after your latest finish time ({deadline}:00)"
    scheduled_now = done
    ev_base = _day_eval(run, j, k, None)
    ev_prop = _day_eval(run, j, k, proposed_h) if proposed_h is not None else None
    price = M.price[rows, j]
    pv50 = fc[rows, j]
    q = gross[rows, j]

    def win(h):
        s = slice(int(h * 4), int(h * 4 + M.duty[j]))
        return dict(start=f"{int(h):02d}:00", end=f"{int(h + dur_h) % 24:02d}:{int(round((h + dur_h) % 1 * 60)):02d}",
                    mean_price_inr=round(float(price[s].mean()), 2), pv_forecast_kwh=round(float(pv50[s].sum() / 4), 2),
                    demand_forecast_kw=round(float(q[s].mean()), 2), net_import_forecast_kw=round(float((q - pv50)[s].mean()), 2))
    opt = next((o for o in options if o["hour"] == proposed_h), None)
    eq = P.equipment(sid)
    protected = eq[~eq.eligible].equipment.tolist()
    bank = M.S.bank_id.iloc[j]
    bi = run.node_ids.index(bank)
    lo = run.node["loading"][rows, bi]
    conf = _confidence(cat)
    moved = float(M.shift[j] * dur_h) if proposed_h is not None else 0.0
    inc = moved * EN.FIN_DEFAULTS["incentive_inr_kwh"] if "incentive_inr_kwh" not in run.params.finance else moved * run.params.finance["incentive_inr_kwh"]
    wear = moved * (1 if M.plant[j] else .15)
    rec = dict(
        run_id=run.run_id, site_id=sid, date=date, facility=FACILITY[cat], status=status, status_note=note,
        delivery=DELIVERY, verification=VERIFY, scheduled_in_run=scheduled_now,
        decision=dec, engine_hour=eng_h, proposed_hour=proposed_h,
        job=dict(asset_id=M.job_asset[j], name=M.job_name[j], kw=float(M.shift[j]), duration_h=dur_h, usual_start_h=base_h,
                 energy_kwh=float(M.shift[j] * dur_h)),
        title=(f"Move {M.job_name[j]} ({M.shift[j]:g} kW, {dur_h:g} h) from {base_h:02d}:00 to {proposed_h:02d}:00"
               if proposed_h is not None else f"Keep {M.job_name[j]} at its usual time ({base_h:02d}:00)"),
        windows=dict(usual=win(base_h), proposed=win(proposed_h) if proposed_h is not None else None),
        why=[], constraints=[], risks=[], confidence=conf,
        expected=dict(basis="day-ahead forecast (d50, pv50), issued 00:00 IST the same day",
                      gain_inr=round(opt["gain_inr"], 2) if opt else None,
                      min_contract_margin_kw=round(M.day_option(gross, fc, run.params.mode, k, j, proposed_h)["min_margin_kw"], 2)
                      if proposed_h is not None else None),
        simulated=dict(basis="historical replay of the synthetic actuals (simulated, not measured)",
                       bill_usual_inr=round(ev_base["bill"], 2), bill_proposed_inr=round(ev_prop["bill"], 2) if ev_prop else None,
                       saving_inr=round(ev_base["bill"] - ev_prop["bill"], 2) if ev_prop else None,
                       import_usual_kwh=round(ev_base["import_kwh"], 2), import_proposed_kwh=round(ev_prop["import_kwh"], 2) if ev_prop else None,
                       evening_import_usual_kwh=round(ev_base["evening_kwh"], 2),
                       evening_import_proposed_kwh=round(ev_prop["evening_kwh"], 2) if ev_prop else None,
                       peak_usual_kw=round(ev_base["peak_kw"], 2), peak_proposed_kw=round(ev_prop["peak_kw"], 2) if ev_prop else None,
                       incentive_inr=round(inc, 2), wear_inr=round(wear, 2),
                       net_inr=round(ev_base["bill"] - ev_prop["bill"] + inc - wear, 2) if ev_prop else None),
        compare=dict(ts=[f"{b // 4:02d}:{b % 4 * 15:02d}" for b in range(96)], grid_usual_kw=SV.r(ev_base["grid"]),
                     grid_proposed_kw=SV.r(ev_prop["grid"]) if ev_prop else None, load_usual_kw=SV.r(ev_base["load"]),
                     load_proposed_kw=SV.r(ev_prop["load"]) if ev_prop else None, pv_forecast_kw=SV.r(pv50), price_inr=SV.r(price, 2),
                     bank_loading=SV.r(lo, 4)),
        options=options, deadline=deadline, protected=protected,
        network=dict(bank=bank, feeder=M.S.feeder_id.iloc[j], station=M.S.substation_id.iloc[j],
                     bank_loading_usual_window=round(float(lo[base_h * 4: base_h * 4 + M.duty[j]].mean()), 4),
                     bank_loading_proposed_window=round(float(lo[proposed_h * 4: proposed_h * 4 + M.duty[j]].mean()), 4)
                     if proposed_h is not None else None),
        actions=dict(approve=status == "Awaiting approval" and proposed_h is not None,
                     modify=job_day and run.params.scenario != "override",
                     reject=status in ("Awaiting approval", "Scheduled in simulation", "Approved in demonstration", "Modified"),
                     undo=dec is not None))
    if proposed_h is not None:
        u, p_ = rec["windows"]["usual"], rec["windows"]["proposed"]
        rec["why"] = [
            f"Usual window {u['start']}–{u['end']}: tariff ₹{u['mean_price_inr']}/kWh; proposed {p_['start']}–{p_['end']}: ₹{p_['mean_price_inr']}/kWh "
            f"(assumed time-of-day tariff: +₹3 at 17–22 h, −₹1 at 10–16 h).",
            f"Day-ahead solar forecast in the proposed window: {p_['pv_forecast_kwh']} kWh" + (" (no PV at this site)." if M.S.dc_kwp.iloc[j] == 0 else "."),
            f"Forecast net import in the proposed window averages {p_['net_import_forecast_kw']} kW against a {M.contract[j]:g} kW contract limit.",
            f"Expected benefit on the forecast: ₹{rec['expected']['gain_inr']} for the day (avoided bill minus wear)." if opt else "",
        ]
        rec["why"] = [w for w in rec["why"] if w]
    rec["constraints"] = [
        f"Only the {M.job_name[j]} moves; the whole {dur_h:g} h block runs intact within the same day.",
        f"Contract limit {M.contract[j]:g} kW checked on the stressed forecast (policy {run.params.mode}).",
    ]
    if M.commercial[j]:
        rec["constraints"].append(f"Opening hours {int(M.start[j])}:00–{int(M.S.closing.iloc[j])}:00: a move may not start before opening.")
    if deadline is not None:
        rec["constraints"].append(f"Your latest finish time: {deadline}:00.")
    if M.plant[j]:
        rec["constraints"].append("Bulk and finished-product buffers must stay within 0–1,000 t with dispatch at 90 t/h; "
                                  "ammonia, urea and utility circuits never move.")
    rec["constraints"].append("Protected (never switched): " + ", ".join(protected[:12]) + ("…" if len(protected) > 12 else ""))
    rec["risks"] = [
        f"Forecast uncertainty: {conf['basis']}.",
        "PV bands are assumed (−40 %/+35 %); cloud can reduce solar in the proposed window.",
        "Execution is simulated: no charger, BMS or plant system receives a command.",
    ]
    if M.battery[j] > 0:
        rec["risks"].append("Battery behaviour is a simple daily cycle model (charge before 17:00, discharge after).")
    return rec


def decide(site: str, date: str, action: str, hour=None) -> dict:
    """Record a consumer decision in the active run's inputs and execute the new run."""
    run = SV.active()
    p = run.params.as_dict()
    decs = [x for x in p.get("decisions", []) if not (x["site"] == site and x["date"] == date)]
    if action != "undo":
        if action not in EN.DECISIONS:
            raise EN.ScenarioError(f"action must be approve, modify, reject or undo")
        decs.append(dict(site=site, date=date, action=action, hour=hour))
    p["decisions"] = decs
    new = SV.activate(p)
    return dict(run=SV.run_info(new), previous_run_id=run.run_id, recommendation=recommendation(new, site, date))


def impact(run, sid: str, date: str) -> dict:
    """System Impact panel: this run against the unmanaged baseline and against the stored reference scenario."""
    M = run.model
    ref = SV.compute({})
    j, k = M.pos[sid], M.dates.index(date)
    rows = slice(k * 96, (k + 1) * 96)
    path = [M.S.bank_id.iloc[j], M.S.feeder_id.iloc[j], M.S.substation_id.iloc[j], "GRID-001"]
    levels = []
    for n in path:
        i = run.node_ids.index(n)
        ri = ref.node_ids.index(n)
        levels.append(dict(node_id=n, level=run.ratings.level.iloc[i],
                           day_unmanaged_peak_kw=round(float(run.node["baseline_kw"][rows, i].max()), 2),
                           day_run_peak_kw=round(float(run.node["coordinated_kw"][rows, i].max()), 2),
                           day_reference_peak_kw=round(float(ref.node["coordinated_kw"][rows, ri].max()), 2),
                           day_max_loading=round(float(run.node["loading"][rows, i].max()), 4),
                           day_moved_kwh=round(float(run.node["delivered_kw"][rows, i].sum() / 4), 2),
                           day_moved_reference_kwh=round(float(ref.node["delivered_kw"][rows, ri].sum() / 4), 2),
                           evening_kwh_run=round(float(run.node["coordinated_kw"][rows, i][68:88].sum() / 4), 2),
                           evening_kwh_reference=round(float(ref.node["coordinated_kw"][rows, ri][68:88].sum() / 4), 2)))
    f, fr = SV.finance(run), SV.finance(ref)
    site = dict(import_kwh=round(float(run.site["p1"][rows, j].clip(0).sum() / 4), 2),
                unmanaged_import_kwh=round(float(run.site["p0"][rows, j].clip(0).sum() / 4), 2),
                evening_import_kwh=round(float(run.site["p1"][rows, j][68:88].clip(0).sum() / 4), 2),
                unmanaged_evening_import_kwh=round(float(run.site["p0"][rows, j][68:88].clip(0).sum() / 4), 2),
                moved_kwh=round(float(run.site["delivered"][rows, j].sum() / 4), 2))
    return dict(run_id=run.run_id, reference_run_id=ref.run_id, label=run.label, site_id=sid, date=date, site=site, path=levels,
                discom_net_28d=f["discom_explained"]["net_cash_28_days"], discom_net_28d_reference=fr["discom_explained"]["net_cash_28_days"],
                sldc_value_28d=f["accounts"]["SLDC"]["avoided_value"], sldc_value_28d_reference=fr["accounts"]["SLDC"]["avoided_value"],
                evidence="SIMULATED on hypothetical data; scheduled flexibility is not physically delivered or verified.",
                note="Peaks are maxima of 15-minute coincident power; one small site rarely moves a feeder peak, but its moved energy "
                     "and evening import are counted at every level.")


# ------------------------------------------------------------------------------------------- deterministic assistant
INTENTS = {
    "recommend": ("What do you recommend?", r"recommend|suggest|what should|plan|advice"),
    "why": ("Why this recommendation?", r"why|reason|explain"),
    "forecast": ("What does tomorrow's forecast show?", r"forecast|solar|weather|cloud|tomorrow"),
    "constraints": ("Which constraints did you respect?", r"constraint|limit|safe|deadline|comfort|protect|essential|fridge|refriger"),
    "compare": ("Compare the current and proposed plan", r"compare|current|differ|versus|vs"),
    "savings": ("How much will I save?", r"save|saving|cost|bill|money|₹|rupee|incentive"),
    "network": ("What is the network impact?", r"network|transformer|feeder|grid|discom|sldc|impact"),
    "risk": ("What are the risks and how confident are you?", r"risk|confiden|sure|uncertain|wrong"),
    "status": ("What is the status of this plan?", r"status|approved|scheduled|deliver|verified|happen"),
}


def assistant(run, sid: str, date: str, intent: str | None = None, text: str | None = None) -> dict:
    rec = recommendation(run, sid, date)
    if not intent and text:
        t = text.lower()
        intent = next((k for k, (_, rx) in INTENTS.items() if re.search(rx, t)), "help")
    intent = intent or "recommend"
    j = rec["job"]
    w = rec["windows"]
    sim = rec["simulated"]
    facts = []
    if intent == "help" or intent not in INTENTS:
        reply = ("I can only answer from this site's computed plan. Try one of the questions below. "
                 "(Deterministic demonstration assistant: no language model is connected.)")
    elif rec["proposed_hour"] is None:
        reply = f"I have no move to recommend for {date}: {rec['status_note']}. Your {j['name']} keeps its usual time ({j['usual_start_h']:02d}:00)."
    elif intent == "recommend":
        reply = (f"Your {j['name']} ({j['kw']:g} kW for {j['duration_h']:g} h) usually runs {w['usual']['start']}–{w['usual']['end']}. "
                 f"Based on the day-ahead forecast for {date}, I recommend {w['proposed']['start']}–{w['proposed']['end']}. "
                 f"Status: {rec['status']}.")
        facts = rec["why"][:2]
    elif intent == "why":
        reply = "Here is the reasoning, from the forecast and tariff used by the scheduler:"
        facts = rec["why"]
    elif intent == "forecast":
        reply = (f"Day-ahead forecast for {date} (issued 00:00 IST, synthetic replay data): solar in the proposed window "
                 f"{w['proposed']['pv_forecast_kwh']} kWh, average demand {w['proposed']['demand_forecast_kw']} kW, "
                 f"net import {w['proposed']['net_import_forecast_kw']} kW.")
        facts = [rec["confidence"]["basis"]]
    elif intent == "constraints":
        reply = "The plan respects these constraints:"
        facts = rec["constraints"]
    elif intent == "compare":
        reply = (f"Usual plan: import {sim['import_usual_kwh']} kWh, evening (17–22 h) import {sim['evening_import_usual_kwh']} kWh, "
                 f"bill ₹{sim['bill_usual_inr']}. Proposed: import {sim['import_proposed_kwh']} kWh, evening "
                 f"{sim['evening_import_proposed_kwh']} kWh, bill ₹{sim['bill_proposed_inr']} (simulated replay).")
    elif intent == "savings":
        reply = (f"On the replay of {date}: bill change ₹{sim['saving_inr']}, incentive ₹{sim['incentive_inr']} (a transfer from the DISCOM), "
                 f"wear ₹{sim['wear_inr']}, net ₹{sim['net_inr']} for the day. On the forecast it was expected to be ₹{rec['expected']['gain_inr']}. "
                 "Tariffs and incentive are assumed.")
    elif intent == "network":
        n = rec["network"]
        reply = (f"Your connection is {n['bank']} › {n['feeder']} › {n['station']}. The bank's average loading is "
                 f"{n['bank_loading_usual_window']:.0%} in the usual window and {n['bank_loading_proposed_window']:.0%} in the proposed "
                 f"window (this run). The System Impact panel shows the change up to GRID-001, DISCOM and SLDC.")
    elif intent == "risk":
        reply = f"Confidence: {rec['confidence']['level']}."
        facts = rec["risks"]
    elif intent == "status":
        reply = f"Status: {rec['status']} ({rec['status_note']}). Delivery: {DELIVERY}. Verification: {VERIFY}."
    return dict(run_id=run.run_id, site_id=sid, date=date, intent=intent, reply=reply, facts=facts,
                questions=[dict(intent=k, text=v[0]) for k, v in INTENTS.items()],
                actions=rec["actions"], status=rec["status"],
                engine="Deterministic, data-backed demonstration assistant. No language model is connected; every number comes "
                       "from the run shown.")
