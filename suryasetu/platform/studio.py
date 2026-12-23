"""Demo Studio: one representative day, step by step, driven by the REAL platform engines.

Nothing here is a second simulator. A studio run takes a showcase site's real context (service.site_ctx: its
equipment, forecast history, PV model, tariff), applies the evaluator's controls, and then calls the same functions the
product uses: scheduler.compare (MILP, strategies A-E), recommend.build, automation.Automation (the eight-step pipeline
on a private in-memory database, so the demo never touches customer records), scheduler.evaluate and balance.settle_day.

Every value carries a provenance label (see provenance.py). Execution is SIMULATED; the "actual" day is the forecast
day with the injected surprises - it is not measured data.
"""
from __future__ import annotations

import copy
import time

import numpy as np

from . import assets as AS
from . import balance as BAL
from . import recommend as RC
from .automation import Automation, SimulatedDevice
from .db import DB, new_id
from .scheduler import BLOCKS, DT_H, Infeasible, compare, evaluate, habitual
from .security import set_consent

SITES = {"residential": "sit_meena", "commercial": "sit_orchid_arcade", "industrial": "sit_ganga_unit1"}
EVENING = slice(72, 92)                     # 18:00-23:00

CONTROLS = {
    "solar": dict(label="Solar generation", options=["low", "normal", "high"], default="normal",
                  help="Scales the site's PV output (panel condition / size); applied to forecast and actual"),
    "weather": dict(label="Weather (forecast for tomorrow)", options=["sunny", "cloudy", "rainy"], default="sunny",
                    help="Changes forecast irradiance and temperature; the plan is made for this weather"),
    "surprise": dict(label="Surprise on the day", options=["none", "solar_dip", "evening_surge", "both"],
                     default="none", help="What the forecast did NOT know: a 40 % midday solar dip and/or +30 % "
                                          "demand 19-22 h. Evaluated with the plan made the evening before"),
    "demand": dict(label="Demand level", options=["low", "normal", "high"], default="normal",
                   help="Scales the non-flexible base load (x0.85 / x1 / x1.2)"),
    "ev": dict(label="EV charger", options=["yes", "no"], default="site",
               help="Adds or removes an EV charger (3.3 kW, 8 kWh by 07:30)"),
    "battery": dict(label="Battery", options=["yes", "no"], default="site",
                    help="Adds or removes a battery (residential 5 kWh, commercial/industrial 100 kWh)"),
    "approval": dict(label="Customer approval", options=["all", "half", "none"], default="all",
                     help="Share of recommendations the customer approves"),
    "tariff": dict(label="Tariff structure", options=["tod", "flat", "up_reported"], default="tod",
                   help="Illustrative ToD; the same without ToD (flat); or the REPORTED Uttar Pradesh tariff "
                        "(domestic: no ToD; C&I: reported summer ToD +-15 %)"),
    "export": dict(label="Export compensation", options=["standard", "low", "high", "zero"], default="standard",
                   help="Export / surplus credit x1, x0.5, x1.5 or 0"),
    "automation": dict(label="Automation mode",
                       options=["standing", "one_time", "recommendation_only", "manual"], default="standing",
                       help="standing: permissions run approved actions; one_time: each approved once; "
                            "recommendation_only: customer acts by hand (ASSUMED to follow); manual: nothing changes"),
    "comms": dict(label="Communication reliability", options=["reliable", "degraded", "outage"], default="reliable",
                  help="degraded: one device never acknowledges (fail-safe), one acknowledges late; outage: every "
                       "connector offline - commands are blocked"),
    "override": dict(label="Customer override in the evening", options=["no", "yes"], default="no",
                     help="The customer takes back the first automated device at 19:00 with one tap"),
}


def defaults():
    return {k: v["default"] for k, v in CONTROLS.items()}


def _validate(controls):
    c = defaults()
    for k, v in (controls or {}).items():
        if k not in CONTROLS:
            raise ValueError(f"unknown control {k}")
        if k in ("ev", "battery") and v == "site":
            continue
        if v not in CONTROLS[k]["options"]:
            raise ValueError(f"{k} must be one of {CONTROLS[k]['options']}")
        c[k] = v
    return c


def _hh(b):
    b = int(b) % 96
    return f"{b // 4:02d}:{(b % 4) * 15:02d}"


def _r(x, n=3):
    return np.round(np.asarray(x, float), n).tolist()


# ---------------------------------------------------------------------------------------------- controls -> inputs
def _apply(ctx, c):
    """Return planning inputs (the forecast day) and the actual-day perturbations implied by the controls."""
    seg = ctx["segment"]
    devs = copy.deepcopy(ctx["devices"])
    notes = []
    if c["ev"] == "no":
        n0 = len(devs)
        devs = [d for d in devs if d["kind"] != "ev"]
        notes.append(f"EV removed ({n0 - len(devs)} device)")
    elif c["ev"] == "yes" and not any(d["kind"] == "ev" for d in devs):
        v, _ = AS.field_values("ev_charger", {})
        d = AS.device_model("ev_charger", v, "EV charger (studio)", "studio_ev")
        d["controller"] = "ocpp_charger"
        devs.append(d)
        notes.append("EV charger added (template values, ESTIMATED)")
    if c["battery"] == "no":
        devs = [d for d in devs if d["kind"] != "battery"]
    elif c["battery"] == "yes" and not any(d["kind"] == "battery" for d in devs):
        size = 5.0 if seg == "residential" else 100.0
        v, _ = AS.field_values("battery", dict(capacity_kwh=size, power_kw=size / 2,
                                               grid_charging=0 if seg == "residential" else 1))
        d = AS.device_model("battery", v, f"Battery {size:g} kWh (studio)", "studio_bat")
        d["controller"] = "inverter_bms"
        devs.append(d)
        notes.append(f"battery {size:g} kWh added (template values, ESTIMATED)")
    solar = {"low": 0.6, "normal": 1.0, "high": 1.15}[c["solar"]]
    wpv, wt = {"sunny": (1.0, 0.0), "cloudy": (0.6, -1.0), "rainy": (0.3, -4.0)}[c["weather"]]
    dem = {"low": 0.85, "normal": 1.0, "high": 1.2}[c["demand"]]
    pv_fc = np.asarray(ctx["pv"], float) * solar * wpv
    temp = np.asarray(ctx["temp"], float) + wt
    base = np.asarray(ctx["base"], float) * dem
    tariff = copy.deepcopy(ctx["tariff"])
    if c["tariff"] == "up_reported":
        tariff = copy.deepcopy(BAL.tariff("UP-LMV1-REPORTED" if seg == "residential" else "UP-CI-TOD-REPORTED"))
        notes.append(f"tariff {tariff['id']} ({tariff['label']}): {tariff['source'][:120]}...")
    if c["tariff"] == "flat":
        tariff["tod"] = {}
        notes.append("ToD multipliers removed (flat tariff)")
    st = tariff["settlement"]
    st["export_rate_rs_kwh"] = st.get("export_rate_rs_kwh", 0.0) * {"standard": 1.0, "low": 0.5, "high": 1.5,
                                                                      "zero": 0.0}[c["export"]]
    pv_act, base_act = pv_fc.copy(), base.copy()
    if c["surprise"] in ("solar_dip", "both"):
        pv_act[48:60] *= 0.6
    if c["surprise"] in ("evening_surge", "both"):
        base_act[76:88] *= 1.3
    band = ctx["forecast"]["load"]
    scale = dem
    return dict(devices=devs, pv_fc=pv_fc, pv_act=pv_act, base_fc=base, base_act=base_act, temp=temp, tariff=tariff,
                load_p10=np.asarray(band["p10"], float) * scale, load_p50=np.asarray(band["p50"], float) * scale,
                load_p90=np.asarray(band["p90"], float) * scale,
                pv_p10=np.asarray(ctx["pv_fc"]["p10"], float) * solar * wpv,
                pv_p90=np.asarray(ctx["pv_fc"]["p90"], float) * solar * wpv, notes=notes)


def _sandbox(ctx, devs, comms):
    """Private in-memory database holding only this site's structure, so the real Automation class can run."""
    db = DB(":memory:")
    now = time.time()
    db.insert("organisations", dict(id="org_studio", name="Demo DISCOM (studio)", kind="discom"))
    cid, sid = "cus_studio", ctx["site"]["id"]
    db.insert("customers", dict(id=cid, org_id=None, discom_id="org_studio", segment=ctx["segment"],
                                display_name="studio", consumer_category="studio", tariff_id=None, created_at=now,
                                demo=1))
    db.insert("sites", dict(id=sid, customer_id=cid, name=ctx["site"]["name"], solar_status="none", smart_meter=1))
    for d in devs:
        if d["kind"] == "fixed":
            continue
        db.insert("assets", dict(id=d["id"], site_id=sid, kind=d.get("template", d["kind"]), name=d["name"],
                                 params={}, critical=int(bool(d.get("critical"))), controllable=1,
                                 controller=d.get("controller") or ""))
        ctl = d.get("controller")
        if ctl and not db.one("SELECT id FROM connectors WHERE site_id = ? AND kind = ?", (sid, ctl)):
            db.insert("connectors", dict(id=new_id("con"), site_id=sid, kind=ctl, mode="mock",
                                         status="offline" if comms == "outage" else "online"))
    set_consent(db, cid, "automation", True, "studio")
    return db, cid


# ---------------------------------------------------------------------------------------------- the day
def run(db_app: DB, segment: str, controls: dict | None = None) -> dict:
    from . import service as SV
    if segment not in SITES:
        raise ValueError(f"segment must be one of {list(SITES)}")
    c = _validate(controls)
    t0 = time.time()
    ctx = SV.site_ctx(db_app, SITES[segment])
    x = _apply(ctx, c)
    devs, tariff = x["devices"], x["tariff"]
    flex = [d for d in devs if d["kind"] != "fixed"]
    kw = dict(monthly_kwh=ctx["monthly_kwh"], connected_kw=ctx["connected_kw"])
    steps = []

    def step(time_label, block, title, **k):
        steps.append(dict(n=len(steps) + 1, time=time_label, block=block, title=title, **k))

    # ---- step 1: forecast (previous evening)
    surplus = np.clip(x["pv_fc"] - x["load_p50"], 0, None)
    step("Previous evening 18:00", -24, "Next-day forecast",
         predicted=dict(pv_kwh=float(x["pv_fc"].sum() * DT_H), load_kwh=float(x["load_p50"].sum() * DT_H),
                        surplus_kwh=float(surplus.sum() * DT_H),
                        evening_peak_kw=float(x["load_p50"][EVENING].max())),
         explain=("Tomorrow's demand is the validation-selected baseline forecast (median of the last 7 days for "
                  "homes) with empirical P10-P90 bands; solar is the site's PV model on the weather forecast. "
                  f"Weather: {c['weather']}."),
         labels=dict(load="FORECAST (MODELLED_STATISTICAL)", pv="FORECAST (MODELLED_PHYSICAL)"))
    # ---- step 2: optimise and recommend
    try:
        cmp = compare(devs, x["base_fc"], x["pv_fc"], x["temp"], tariff, ctx["monthly_kwh"], ctx["connected_kw"],
                      contract_kw=ctx["contract_kw"])
    except Infeasible as e:
        return dict(controls=c, status="infeasible", reasons=e.reasons)
    st = cmp["strategies"]
    if "E" not in st:
        return dict(controls=c, status="infeasible", reasons=cmp.get("infeasible"))
    recs = RC.build(ctx["site"], devs, cmp, x["base_fc"], dict(p10=x["pv_p10"], p50=x["pv_fc"], p90=x["pv_p90"]),
                    x["temp"], tariff, ctx["monthly_kwh"], ctx["connected_kw"], str(ctx["day"].date()))
    recs = [r for r in recs if r.get("asset_id")]
    step("Previous evening 18:30", -22, "Optimise and recommend",
         recommendation=[dict(device=r["asset_name"], window=r["window"], saving_rs=r["expected_saving_rs"],
                              evening_reduction_kwh=r["evening_reduction_kwh"], confidence=r["confidence"])
                         for r in recs],
         predicted=dict(bill_A_rs=st["A"]["bill_rs"], bill_E_rs=st["E"]["bill_rs"],
                        saving_rs=st["A"]["bill_rs"] - st["E"]["bill_rs"]),
         explain=("The MILP plans every flexible device against the tariff, export settlement, solar forecast, "
                  "comfort bands and a rebound guard. "
                  + (f"{len(recs)} change(s) are worth at least Rs 0.50 each." if recs else
                     "No change is worth Rs 0.50 or more: SuryaSetu recommends keeping today's schedule.")),
         labels=dict(plan="MODELLED"))
    # ---- step 3: approval
    sdb, cid = _sandbox(ctx, devs, c["comms"])
    approve = {"all": lambda i: True, "half": lambda i: i % 2 == 0, "none": lambda i: False}[c["approval"]]
    if c["automation"] == "manual":
        approve = lambda i: False                                    # noqa: E731
    faults = {}
    if c["comms"] == "degraded":
        ex = [r["asset_id"] for r in recs]
        if ex:
            faults[ex[0]] = "no_ack"
        if len(ex) > 1:
            faults[ex[1]] = "late_ack"
    auto = Automation(sdb, SimulatedDevice(faults), actor="studio")
    decided = []
    for i, r in enumerate(recs):
        row = dict(id=new_id("rec"), site_id=ctx["site"]["id"], asset_id=r["asset_id"],
                   target_date=r["target_date"], created_at=time.time(), status="proposed", json=r)
        sdb.insert("recommendations", row)
        ok = approve(i)
        how = "rejected" if not ok else c["automation"]
        if ok and c["automation"] == "standing":
            on = [t for t, v in enumerate(r["profile_kw"]) if abs(v) > 1e-6]
            wa, wb = (min(on) // 4, min(24, max(on) // 4 + 1)) if on else (0, 24)
            try:
                auto.create_standing(ctx["site"]["id"], r["asset_id"], "studio", (wa, wb),
                                     max(15, r["runtime_min"]), days_valid=30)
            except Exception as e:                                   # critical assets etc. are refused
                how = f"permission refused: {e}"
        elif ok and c["automation"] == "one_time":
            sdb.insert("approvals", dict(id=new_id("apr"), recommendation_id=row["id"], user_id="studio",
                                         decision="approve", mode="one_time", at=time.time()))
        elif not ok and c["automation"] != "manual":
            sdb.insert("approvals", dict(id=new_id("apr"), recommendation_id=row["id"], user_id="studio",
                                         decision="reject", mode="one_time", at=time.time()))
        decided.append(dict(rec=row, approved=ok, how=how))
    step("Previous evening 19:00", -20, "Customer decision",
         approved=[dict(device=d["rec"]["json"]["asset_name"], decision=d["how"]) for d in decided],
         explain={"standing": "Approved actions are covered by standing permissions (window, runtime, 30 days).",
                  "one_time": "Each approved action is approved once for tomorrow.",
                  "recommendation_only": "Nothing is automated; the customer is ASSUMED to follow approved advice.",
                  "manual": "Manual mode: SuryaSetu only measures; nothing is changed."}[c["automation"]])
    # ---- steps 4-5: solar check and execution (eight-step pipeline, SIMULATED)
    pv_10 = float(x["pv_act"][40:44].mean())
    step("10:00", 40, "Detect solar surplus",
         predicted=dict(pv_forecast_kw=float(x["pv_fc"][40:44].mean())),
         changed=dict(pv_actual_kw=pv_10, surplus_kw=float(max(0.0, pv_10 - x["base_act"][40:44].mean()))),
         explain="Trigger SOL-2 checks the actual surplus against the plan before devices start.",
         labels=dict(actual="SIMULATED (forecast day + injected surprise)"))
    execd, failed, cmds = [], [], []
    for d in sorted(decided, key=lambda d: d["rec"]["json"]["start_block"]):
        if c["automation"] in ("manual",) or not d["approved"] or c["automation"] == "recommendation_only":
            continue
        out = auto.execute(sdb.get("recommendations", d["rec"]["id"]), approver="studio")
        cmds.append(dict(device=d["rec"]["json"]["asset_name"], status=out["status"],
                         at=_hh(d["rec"]["json"]["start_block"]), steps=out["result"]["steps"], id=out["id"]))
        (execd if out["status"] == "executed" else failed).append(d["rec"]["json"]["asset_id"])
    manual_follow = [d["rec"]["json"]["asset_id"] for d in decided
                     if d["approved"] and c["automation"] == "recommendation_only"]
    step("11:00", 44, "Execute eligible schedules",
         executed=[x_ for x_ in cmds if x_["status"] == "executed"],
         failed=[x_ for x_ in cmds if x_["status"] != "executed"],
         explain=("Each approved action passes recommendation -> approval -> prepare -> permission -> compatibility "
                  "-> execute -> verify -> notify. Execution is SIMULATED; no physical device is switched."
                  + (f" {len(manual_follow)} action(s) left to the customer (ASSUMED followed)." if manual_follow
                     else "")))
    # ---- override
    overridden = None
    if c["override"] == "yes" and execd:
        cmd = next(x_ for x_ in cmds if x_["status"] == "executed")
        auto.override(cmd["id"], "studio")
        overridden = next(d["rec"]["json"]["asset_id"] for d in decided if d["rec"]["json"]["asset_name"] ==
                          cmd["device"])
    # ---- actual day: what each device really drew
    A = [np.asarray(v) for v in st["A"]["device_kw"]]
    E = [np.asarray(v) for v in st["E"]["device_kw"]]
    follow = set(execd) | set(manual_follow)
    actual = []
    for d, a, e in zip(flex, A, E):
        if d.get("id") in follow:
            if d.get("id") == overridden:
                actual.append(np.concatenate([e[:76], a[76:]]))      # from 19:00 back to the household's own use
            else:
                actual.append(e)
        else:
            actual.append(a)
    base_full = x["base_act"]
    ev_act = evaluate(flex, actual, _with_fixed(devs, base_full), x["pv_act"], tariff, **kw)
    ev_cf = evaluate(flex, A, _with_fixed(devs, base_full), x["pv_act"], tariff, **kw)
    ev_plan = evaluate(flex, E, _with_fixed(devs, x["base_fc"]), x["pv_fc"], tariff, **kw)
    imp_act, imp_cf, imp_plan = (np.asarray(e["import_kw"]) for e in (ev_act, ev_cf, ev_plan))
    exp_act = np.asarray(ev_act["export_kw"])
    step("12:00", 48, "Recalculate generation and consumption",
         changed=dict(pv_actual_kwh_so_far=float(x["pv_act"][:48].sum() * DT_H),
                      pv_forecast_kwh_so_far=float(x["pv_fc"][:48].sum() * DT_H),
                      import_kwh_so_far=float(imp_act[:48].sum() * DT_H)),
         explain=("Meter and inverter readings (SIMULATED here) replace the forecast for the hours that have passed."
                  + (" Solar is 40 % below forecast from 12:00 (trigger SOL-3: keep the plan, flag the forecast error)."
                     if c["surprise"] in ("solar_dip", "both") else "")))
    ratio = float(imp_act[48:64].sum() / max(imp_plan[48:64].sum(), 1e-6))
    eve_fc_upd = float(imp_plan[EVENING].sum() * DT_H * (ratio if np.isfinite(ratio) else 1.0))
    step("16:00", 64, "Update the evening forecast",
         predicted=dict(evening_import_planned_kwh=float(imp_plan[EVENING].sum() * DT_H),
                        evening_import_updated_kwh=eve_fc_upd, afternoon_actual_vs_plan=ratio),
         explain="The afternoon's actual-to-plan ratio rescales the evening import forecast (simple intraday update).")
    peak_kw = float(imp_act[EVENING].max())
    surge = c["surprise"] in ("evening_surge", "both")
    step("18:00", 72, "Evaluate evening peak risk",
         predicted=dict(evening_peak_planned_kw=float(imp_plan[EVENING].max())),
         changed=dict(evening_peak_actual_kw=peak_kw, today_schedule_peak_kw=float(imp_cf[EVENING].max())),
         explain=("Trigger DEM-3 fires: demand is above forecast this evening; SuryaSetu keeps flexible devices out of "
                  "the peak but cannot move the surge itself." if surge else
                  "Evening import is checked against the plan and the site's peak."))
    if overridden:
        step("19:00", 76, "Customer override",
             changed=dict(device=next(d["name"] for d in flex if d.get("id") == overridden)),
             explain="One tap: the command is released and the device returns to household control (trigger BEH-2).")
    eve_cut = float((imp_cf[EVENING] - imp_act[EVENING]).sum() * DT_H)
    rec_ids = {r["asset_id"] for r in recs}
    plan_cut = float(sum((np.clip(a[EVENING], 0, None) - np.clip(e[EVENING], 0, None)).sum()
                         for d, a, e in zip(flex, A, E) if d.get("id") in rec_ids) * DT_H)
    bill_act, bill_cf = ev_act["bill"]["total_rs"], ev_cf["bill"]["total_rs"]
    step("20:00", 80, "Measure actual results",
         changed=dict(bill_actual_rs=bill_act, bill_without_suryasetu_rs=bill_cf, saving_rs=bill_cf - bill_act,
                      evening_reduction_kwh=eve_cut, export_kwh=float(exp_act.sum() * DT_H)),
         explain=("Measured saving = the same actual day billed with today's habitual schedule (counterfactual) "
                  "minus the bill of what actually ran. Both use the same tariff and settlement. SIMULATED: the "
                  "'actual' day is the forecast day plus the injected surprise."),
         labels=dict(saving="SIMULATED (M&V counterfactual)"))
    record = dict(site=f"{segment}-site (pseudonymous)", transformer="DT-01" if segment == "residential" else
                  "own connection (not on DT-01)", planned_evening_reduction_kwh=plan_cut,
                  delivered_evening_reduction_kwh=eve_cut,
                  delivery_ratio=(eve_cut / plan_cut) if plan_cut > 1e-6 else None,
                  commands=dict(executed=len(execd), failed=len(failed)), verified=bool(execd) and not failed,
                  consent="aggregated_reporting")
    step("End of day", 95, "Aggregate and report",
         discom=record,
         explain=("Only a pseudonymous, consented summary leaves the site: planned and delivered evening reduction, "
                  "command counts and verification status. The DISCOM adds it to its transformer and feeder views."))
    series = dict(hours=[_hh(t) for t in range(BLOCKS)],
                  pv_forecast=_r(x["pv_fc"]), pv_p10=_r(x["pv_p10"]), pv_p90=_r(x["pv_p90"]), pv_actual=_r(x["pv_act"]),
                  load_p10=_r(x["load_p10"]), load_p50=_r(x["load_p50"]), load_p90=_r(x["load_p90"]),
                  import_today_schedule=_r(imp_cf), import_plan=_r(imp_plan), import_actual=_r(imp_act),
                  export_actual=_r(exp_act),
                  battery=_r(sum((np.asarray(a) for d, a in zip(flex, actual) if d["kind"] == "battery"),
                                 np.zeros(BLOCKS))))
    return dict(status="ok", controls=c, segment=segment, site=ctx["site"]["name"], day=str(ctx["day"].date()),
                tariff=dict(id=tariff["id"], settlement=tariff["settlement"]["mode"],
                            export_rate=tariff["settlement"].get("export_rate_rs_kwh"),
                            tod=bool(tariff.get("tod"))),
                notes=x["notes"], steps=steps, series=series,
                strategies={k: dict(name=v["name"], bill_rs=v["bill_rs"], peak_import_kw=v["peak_import_kw"],
                                    comfort_violation_kh=v["comfort_violation_kh"]) for k, v in st.items()},
                kpis=dict(saving_planned_rs=st["A"]["bill_rs"] - st["E"]["bill_rs"], saving_measured_rs=bill_cf - bill_act,
                          evening_reduction_kwh=eve_cut, recommendations=len(recs), executed=len(execd),
                          failed=len(failed)),
                discom_record=record, runtime_s=round(time.time() - t0, 2),
                provenance=dict(history=ctx["data_class"], forecast="FORECAST", plan="MODELLED",
                                execution="SIMULATED", actual_day="SIMULATED", tariff=ctx["tariff"].get("label"),
                                note="No value on this page is live electricity data."))


def _with_fixed(devs, base):
    return np.asarray(base, float) + sum((habitual(d) for d in devs if d["kind"] == "fixed"), np.zeros(BLOCKS))


# ---------------------------------------------------------------------------------------------- DISCOM / SLDC day
DISCOM_CONTROLS = {
    "participation": dict(label="Share of controllable devices enrolled", options=["25", "50", "100"], default="100",
                          help="Selects one of three full engine runs of DT-01 (simulate.run_day, ~100 s each)"),
    "strategy": dict(label="DT-01 strategy", options=["A", "B", "C", "D", "E_ideal", "E_actual", "E_intraday_update"],
                     default="E_actual", help="Stored engine runs on the same day and physics"),
    "feeder_mode": dict(label="Feeder F-2 strategy", options=["baseline", "independent", "coordinated"],
                        default="coordinated", help="Stage 4B feeder engine runs (three DTs, shared head limit)"),
}


def discom_day(summary: dict, controls: dict | None = None) -> dict:
    """The DISCOM's day, assembled ONLY from stored engine runs (they take minutes, so they are not re-run live).
    Every control selects a different real run; nothing is interpolated or typed in."""
    from . import network as NW
    c = {k: v["default"] for k, v in DISCOM_CONTROLS.items()}
    for k, v in (controls or {}).items():
        if k not in DISCOM_CONTROLS or str(v) not in DISCOM_CONTROLS[k]["options"]:
            raise ValueError(f"bad control {k}={v}")
        c[k] = str(v)
    s = summary
    st = s["strategies"][c["strategy"]]
    part = s["participation"][c["participation"]]
    thr = s["transformer"]["threshold_kw"]
    f2 = NW.feeder2()
    steps = [
        dict(n=1, time="Previous evening 18:00", title="DT forecast",
             predicted=dict(peak_p50_pct=s["forecast"]["peak_p50_pct"], peak_p90_pct=s["forecast"]["peak_p90_pct"]),
             explain="LightGBM quantile forecast of DT-01 (P10/P50/P90) from 56 days of history; GRD-1 fires when the "
                     "forecast crosses the 80 % operating threshold."),
        dict(n=2, time="Previous evening 18:30", title="Flexibility inventory",
             predicted=s["flexibility"]["evening_kwh"],
             explain="Theoretical (every flexible device) -> controllable (has a controller) -> approved (customer said "
                     "yes) -> delivered (measured after the day). Only 'approved' is offered to the DISCOM."),
        dict(n=3, time="Previous evening 19:00", title="Customer decisions",
             approved=s["recommendations"], explain="Standing permissions, one-time approvals and rejections across "
                                                     "150 modelled homes (behaviour scripted, not predicted)."),
        dict(n=4, time="11:00 - 22:00", title="Execution status", executed=s["execution"],
             explain="Commands through the eight-step pipeline (SIMULATED): executed, failed, blocked at the "
                     "compatibility step (no suitable controller)."),
        dict(n=5, time="All day", title="Injected events", changed=s.get("script", {}),
             explain="Solar dip, evening surge, a communication outage for 15 homes, overrides and a failed pump."),
        dict(n=6, time="End of day", title=f"DT-01 outcome: strategy {c['strategy']}",
             changed=dict(peak_kw=st["peak_kw"], intervals_above_threshold=st["intervals_above_threshold"],
                          kwh_above_threshold=st["kwh_above_threshold"], new_peak=st["new_peak_created"],
                          ev_short_kwh=st["unmet_service"]["ev_kwh"],
                          ac_band_used_kh=st["unmet_service"]["ac_kelvin_blocks"] / 4),
             explain="Strategy runs share the same households, devices and day; only the control logic differs."),
        dict(n=7, time="End of day", title=f"Participation {c['participation']} %",
             changed=part, explain="Three full engine runs with 25 / 50 / 100 % of controllable devices enrolled."),
    ]
    if f2:
        fv = f2["strategies"][c["feeder_mode"]]
        steps.append(dict(n=8, time="End of day", title=f"Feeder F-2: {c['feeder_mode']}",
                          changed=dict(head_peak_kw=fv["head_peak_kw"], head_limit_kw=f2["feeder"]["head_limit_kw"],
                                       intervals_over_head_limit=fv["head_intervals_above_limit"],
                                       sum_of_dt_peaks_kw=fv["sum_of_dt_peaks_kw"]),
                          explain="Feeder aggregation uses the coincident head load, not the sum of DT peaks."))
    steps.append(dict(n=len(steps) + 1, time="End of day", title="Reports",
                      discom=dict(procurement_change_rs_day=s["discom"]["procurement_change_rs_day"],
                                  npv_base_rs=s["discom"]["cases"]["base"]["npv_rs"],
                                  sldc_delivery_ratio=s["sldc"]["delivery_ratio"]),
                      explain="DISCOM report (estimates kept apart from verified results) and the SLDC's "
                              "INFORMATIONAL report."))
    return dict(status="ok", controls=c, steps=steps, threshold_kw=thr, rating_kw=s["transformer"]["rating_kw"],
                series=dict(unmanaged=s["series"]["unmanaged"], selected=st["net_kw"],
                            forecast_p10=s["forecast"]["total_p10"], forecast_p50=s["forecast"]["total_p50"],
                            forecast_p90=s["forecast"]["total_p90"],
                            feeder_head=f2["strategies"][c["feeder_mode"]]["head_kw"] if f2 else None,
                            feeder_head_baseline=f2["strategies"]["baseline"]["head_kw"] if f2 else None,
                            feeder_limit_kw=f2["feeder"]["head_limit_kw"] if f2 else None),
                provenance=dict(dt01="MODELLED / SIMULATED (platform demonstration)",
                                feeder="SIMULATED (Stage 4B feeder engine)", note="Stored engine runs; no live data."))
