"""
Scenario engine: 42 scenarios in five groups (solar 8, demand 8, grid 8, consumer behaviour 8, economic 10).

Every scenario has defined inputs, its assumptions, a baseline (habitual schedule A on the same perturbed day), the
model outputs (SuryaSetu schedule E, re-planned unless the scenario is about a surprise), the financial impact, the
technical constraints that bind, a confidence grade and a plain-language conclusion. Site-level scenarios run the
scheduler for the selected site; transformer-level ones (participation) read the demonstration's engine runs.

Rules: a surprise (unexpected drop, spike, failure) is evaluated with the plan made BEFORE it, so the scenario shows
the real exposure; conditions the platform cannot model (voltage) are reported as NOT_COMPUTED, never guessed.
"""
from __future__ import annotations

import copy

import numpy as np

from . import balance as BAL
from . import economics as EC
from .scheduler import BLOCKS, DT_H, Infeasible, evaluate, habitual, optimise


def _hb(h):
    return int(round(h * 4))


def _ae(ctx, plan_ctx=None, keep_A=None):
    """Bill A (habitual) and E (SuryaSetu) on ctx; E planned on plan_ctx (default ctx). keep_A: device indices that
    behave as today in E (rejection, failure, override, no controller)."""
    pc = plan_ctx or ctx
    flex = [d for d in ctx["devices"] if d["kind"] != "fixed"]
    base = ctx["base"] + sum((np.asarray(d["params"]["profile_kw"]) for d in ctx["devices"] if d["kind"] == "fixed"),
                             np.zeros(BLOCKS))
    pbase = pc["base"] + sum((np.asarray(d["params"]["profile_kw"]) for d in pc["devices"] if d["kind"] == "fixed"),
                             np.zeros(BLOCKS))
    from .scheduler import battery_rule
    hab = [habitual(d, ctx["temp"]) for d in flex]
    oth = sum((h for d, h in zip(flex, hab) if d["kind"] != "battery"), np.zeros(BLOCKS))
    hab = [battery_rule(d, base, ctx["pv"], oth) if d["kind"] == "battery" else h for d, h in zip(flex, hab)]
    lost = {}
    if ctx.get("outage"):                              # nothing runs from the grid during an outage, in A or in E
        a, b = ctx["outage"]
        win = (np.arange(BLOCKS) >= a) & (np.arange(BLOCKS) < b)
        lost["A"] = float(sum(np.clip(np.asarray(h)[win], 0, None).sum() for h in hab) * DT_H)
        hab = [np.where(win, 0.0, np.asarray(h)) for h in hab]
    ev_a = evaluate(flex, hab, base, ctx["pv"], ctx["tariff"], ctx["monthly_kwh"], ctx["connected_kw"])
    err = None
    try:
        o = optimise(flex, pbase, pc["pv"], pc["temp"], pc["tariff"], pc["monthly_kwh"], "E", pc.get("congestion"),
                     pc.get("contract_kw"))
        sched = [hab[i] if keep_A and i in keep_A else np.asarray(x) for i, x in enumerate(o["device_kw"])]
        slack = sum(v.get("comfort_slack_k", 0.0) for v in o["states"].values())
    except Infeasible as e:
        sched, err, slack = hab, e.reasons, 0.0
    if ctx.get("outage"):
        lost["E"] = float(sum(np.clip(np.asarray(x)[win], 0, None).sum() for x in sched) * DT_H)
        sched = [np.where(win, 0.0, np.asarray(x)) for x in sched]
    ev_e = evaluate(flex, sched, base, ctx["pv"], ctx["tariff"], ctx["monthly_kwh"], ctx["connected_kw"])
    pk = lambda ev: float(ev["import_kw"].max())
    return dict(A=dict(bill_rs=ev_a["bill"]["total_rs"], import_kwh=ev_a["totals"]["import_kwh"], peak_kw=pk(ev_a),
                       evening_import_kwh=float(ev_a["import_kw"][72:92].sum() * DT_H)),
                E=dict(bill_rs=ev_e["bill"]["total_rs"], import_kwh=ev_e["totals"]["import_kwh"], peak_kw=pk(ev_e),
                       evening_import_kwh=float(ev_e["import_kw"][72:92].sum() * DT_H),
                       self_consumption_ratio=ev_e["totals"]["self_consumption_ratio"]),
                saving_rs=ev_a["bill"]["total_rs"] - ev_e["bill"]["total_rs"],
                new_peak_kw=max(0.0, pk(ev_e) - pk(ev_a)), comfort_slack_k=slack, infeasible=err,
                outage_lost_kwh=lost or None)


def _scale_pv(c, f, a=0, b=BLOCKS):
    c["pv"] = c["pv"].copy()
    c["pv"][a:b] *= f
    return c


def _tariff(c, **kw):
    t = copy.deepcopy(c["tariff"])
    for k, v in kw.items():
        if k == "energy_scale":
            t["energy_slabs"] = [[u, r * v] for u, r in t["energy_slabs"]]
        elif k == "peak_mult":
            t["tod"]["peak"]["multiplier"] = v
        elif k == "solar_mult":
            t["tod"]["solar"]["multiplier"] = v
        elif k == "export_scale":
            t["settlement"]["export_rate_rs_kwh"] *= v
    c["tariff"] = t
    return c


def catalogue():
    S = []
    add = lambda *a: S.append(dict(zip(("id", "group", "name", "inputs", "assumptions"), a)))
    # solar
    add("SOL-H", "solar", "High solar generation", "PV x1.2 (clear sky)", "capped by inverter")
    add("SOL-M", "solar", "Moderate solar generation", "PV as forecast (P50)", "")
    add("SOL-L", "solar", "Low solar generation", "PV x0.6", "")
    add("SOL-C", "solar", "Cloudy day", "PV x0.3", "")
    add("SOL-D", "solar", "Unexpected solar drop", "plan on forecast; actual PV x0.5 12:00-15:00", "no re-plan")
    add("SOL-U", "solar", "Solar system under-performance", "PV x0.8 all day (soiling / inverter)", "")
    add("SOL-S", "solar", "Solar surplus", "PV x1.2, non-flexible load x0.8", "")
    add("SOL-0", "solar", "No solar generation", "PV = 0", "")
    # demand
    add("DEM-L", "demand", "Low demand", "non-flexible load x0.8", "")
    add("DEM-N", "demand", "Normal demand", "as forecast", "")
    add("DEM-H", "demand", "High demand", "non-flexible load x1.2", "")
    add("DEM-S", "demand", "Unexpected demand spike", "+20 % of peak load 19:00-20:00, not in the plan", "no re-plan")
    add("DEM-E", "demand", "Evening peak", "non-flexible load +40 % 18:00-23:00", "")
    add("DEM-X", "demand", "Equipment unavailable", "the first flexible device is out of service", "")
    add("DEM-P", "demand", "Increased industrial production", "fixed / production loads x1.2", "industrial sites")
    add("DEM-O", "demand", "Holiday / reduced occupancy", "non-flexible load x0.6", "")
    # grid
    add("GRD-N", "grid", "Normal grid supply", "no network signal", "")
    add("GRD-H", "grid", "High transformer loading", "congestion signal +Rs 4/kWh 18:00-24:00 from the coordinator", "")
    add("GRD-L", "grid", "Low transformer loading", "no congestion signal", "")
    add("GRD-P", "grid", "High evening peak (import cap)", "import cap 60 % of today's peak, 18:00-23:00", "hard cap")
    add("GRD-D", "grid", "Low daytime demand", "signal -Rs 1/kWh 10:00-15:00 (absorb solar)", "")
    add("GRD-V", "grid", "Voltage constraints", "NOT_COMPUTED", "no voltage / reactive-power model in this build")
    add("GRD-C", "grid", "Communication failure", "no commands reach devices", "devices keep household behaviour")
    add("GRD-O", "grid", "Transformer outage", "no supply 18:00-20:00 (planned)", "flexible energy re-planned")
    # behaviour
    add("BEH-A", "behaviour", "Customer accepts recommendations", "all recommendations approved", "")
    add("BEH-R", "behaviour", "Customer rejects recommendations", "all rejected", "")
    add("BEH-F", "behaviour", "Customer forgets manual execution", "devices without a controller stay as today", "")
    add("BEH-O", "behaviour", "Customer overrides automation", "the first flexible device runs as today", "")
    add("BEH-X", "behaviour", "Device fails to execute", "the last flexible device does not respond", "")
    add("BEH-M", "behaviour", "Smart-meter data unavailable", "forecast falls back to a flat profile", "plan on estimate")
    add("BEH-P", "behaviour", "Customer changes preferences", "every flexible window narrowed to 18:00-22:00",
        "re-plan")
    add("BEH-W", "behaviour", "Customer withdraws consent", "automation consent withdrawn", "all devices as today")
    # economic
    add("ECO-L", "economic", "Low electricity prices", "energy charges x0.8", "")
    add("ECO-H", "economic", "High peak prices", "peak multiplier 1.3", "")
    add("ECO-T", "economic", "Different ToD tariff", "solar 0.8 / peak 1.2", "")
    add("ECO-XH", "economic", "Export credit higher than expected", "export rate x1.5", "")
    add("ECO-XL", "economic", "Export credit lower than expected", "export rate x0.5", "")
    add("ECO-B", "economic", "Battery CAPEX changes", "battery capex -30 % / +30 %", "investment appraisal")
    add("ECO-S", "economic", "Solar installation cost changes", "solar capex -30 % / +30 %", "investment appraisal")
    add("ECO-PL", "economic", "Low participation", "25 % of controllable devices (transformer level)", "engine run")
    add("ECO-PH", "economic", "High participation", "100 % of controllable devices (transformer level)", "engine run")
    add("ECO-I", "economic", "Incentive costs increase", "reward Rs 3 instead of Rs 2 per verified kWh", "DISCOM case")
    return S


def run_one(sid: str, ctx: dict, demo_summary: dict | None = None) -> dict:
    sc = next(s for s in catalogue() if s["id"] == sid)
    c = copy.deepcopy(ctx)
    flex_idx = [i for i, d in enumerate([d for d in c["devices"] if d["kind"] != "fixed"])]
    plan, keep, res, note = None, None, None, ""
    if sid == "SOL-H":
        _scale_pv(c, 1.2)
    elif sid == "SOL-L":
        _scale_pv(c, 0.6)
    elif sid == "SOL-C":
        _scale_pv(c, 0.3)
    elif sid == "SOL-D":
        plan = copy.deepcopy(c)
        _scale_pv(c, 0.5, _hb(12), _hb(15))
    elif sid == "SOL-U":
        _scale_pv(c, 0.8)
    elif sid == "SOL-S":
        _scale_pv(c, 1.2)
        c["base"] = c["base"] * 0.8
    elif sid == "SOL-0":
        c["pv"] = np.zeros(BLOCKS)
    elif sid == "DEM-L":
        c["base"] = c["base"] * 0.8
    elif sid == "DEM-H":
        c["base"] = c["base"] * 1.2
    elif sid == "DEM-S":
        plan = copy.deepcopy(c)
        c["base"] = c["base"].copy()
        c["base"][_hb(19):_hb(20)] += 0.2 * float(c["base"].max() + 1.0)
    elif sid == "DEM-E":
        c["base"] = c["base"].copy()
        c["base"][72:92] *= 1.4
    elif sid == "DEM-X":
        fl = [d for d in c["devices"] if d["kind"] != "fixed"]
        if fl:
            c["devices"].remove(fl[0])
    elif sid == "DEM-P":
        for d in c["devices"]:
            if d["kind"] == "fixed":
                d["params"]["profile_kw"] = (np.asarray(d["params"]["profile_kw"]) * 1.2).tolist()
        note = "" if c.get("segment") == "industrial" else "applies to industrial sites; shown for completeness"
    elif sid == "DEM-O":
        c["base"] = c["base"] * 0.6
    elif sid == "GRD-H":
        add = np.zeros(BLOCKS)
        add[72:96] = 4.0
        c["congestion"] = dict(adder_rs_kwh=add)
    elif sid == "GRD-P":
        a = _ae(c)["A"]["peak_kw"]
        cap = np.full(BLOCKS, np.inf)
        cap[72:92] = 0.6 * a
        c["congestion"] = dict(cap_kw=cap)
    elif sid == "GRD-D":
        add = np.zeros(BLOCKS)
        add[_hb(10):_hb(15)] = -1.0
        c["congestion"] = dict(adder_rs_kwh=add)
    elif sid == "GRD-V":
        return dict(sc, status="NOT_COMPUTED", conclusion="Voltage limits need a network model with impedances and "
                    "phase data, which this build does not have. No result is shown rather than a guess.",
                    confidence="none")
    elif sid in ("GRD-C", "BEH-R", "BEH-W"):
        keep = set(flex_idx)
    elif sid == "GRD-O":
        a, b = _hb(18), _hb(20)
        c["outage"] = (a, b)
        c["base"] = c["base"].copy()
        c["base"][a:b] = 0.0
        c["pv"] = c["pv"].copy()
        c["pv"][a:b] = 0.0                              # grid-tied inverters stop during an outage (anti-islanding)
        cap = np.full(BLOCKS, np.inf)
        cap[a:b] = 0.0                                  # planned outage: SuryaSetu plans around it
        c["congestion"] = dict(cap_kw=cap)
        for d in c["devices"]:
            if d["kind"] == "fixed":                    # nothing draws from the grid during the outage
                pr = np.asarray(d["params"]["profile_kw"], float).copy()
                pr[a:b] = 0.0
                d["params"]["profile_kw"] = pr.tolist()
    elif sid == "BEH-F":
        fl = [d for d in c["devices"] if d["kind"] != "fixed"]
        keep = {i for i, d in enumerate(fl) if not d.get("controller")}
    elif sid == "BEH-O":
        keep = set(flex_idx[:1])
    elif sid == "BEH-X":
        keep = set(flex_idx[-1:])
    elif sid == "BEH-M":
        plan = copy.deepcopy(c)
        plan["base"] = np.full(BLOCKS, float(np.mean(c["base"])))
    elif sid == "BEH-P":
        for d in c["devices"]:
            p = d["params"]
            if d["kind"] in ("run", "store") and p.get("window") is not None:
                need = p.get("n_blocks", 0) if d["kind"] == "run" else p.get("max_runtime_blocks", 0) or 0
                p["window"] = [72, max(88, 72 + int(need) + 1)]
    elif sid == "ECO-L":
        _tariff(c, energy_scale=0.8)
    elif sid == "ECO-H":
        _tariff(c, peak_mult=1.3)
    elif sid == "ECO-T":
        _tariff(c, solar_mult=0.8, peak_mult=1.2)
    elif sid == "ECO-XH":
        _tariff(c, export_scale=1.5)
    elif sid == "ECO-XL":
        _tariff(c, export_scale=0.5)
    elif sid in ("ECO-B", "ECO-S"):
        return _hardware_sensitivity(sid, sc, ctx)
    elif sid in ("ECO-PL", "ECO-PH", "ECO-I"):
        if not demo_summary:
            return dict(sc, status="NOT_COMPUTED", conclusion="needs the transformer demonstration results")
        if sid == "ECO-I":
            d = demo_summary["discom"]["cases"]["base"]
            extra = demo_summary["mv"]["household_verified_evening_kwh"] * 1.0 * d["assumptions"]["qualifying_days"]
            return dict(sc, status="ok", outputs=dict(net_rs_y_base=d["net_rs_y"], net_rs_y_at_rs3=d["net_rs_y"] - extra,
                                                      extra_incentive_rs_y=extra),
                        conclusion=f"Raising the reward from Rs 2 to Rs 3 per verified kWh costs the DISCOM a further "
                                   f"Rs {extra:,.0f} a year on DT-01 (base case days).", confidence="medium")
        p = demo_summary["participation"]["25" if sid == "ECO-PL" else "100"]
        a = demo_summary["strategies"]["A"]
        return dict(sc, status="ok", outputs=dict(p, baseline_peak_kw=a["peak_kw"],
                                                  baseline_intervals_above_threshold=a["intervals_above_threshold"]),
                    conclusion=f"With {'25' if sid == 'ECO-PL' else '100'} % of controllable devices the DT peak is "
                               f"{p['peak_kw']:.1f} kW (baseline {a['peak_kw']:.1f} kW) and "
                               f"{p['intervals_above_threshold']} intervals stay above the operating threshold "
                               f"(baseline {a['intervals_above_threshold']}).", confidence="medium")
    res = _ae(c, plan, keep)
    base_res = _ae(ctx)
    conf = "high" if sid in ("SOL-M", "DEM-N", "GRD-N", "GRD-L", "BEH-A") else (
        "low" if sid in ("SOL-D", "DEM-S", "BEH-M") else "medium")
    if res["infeasible"]:
        concl = "The hard constraints cannot all hold: " + "; ".join(res["infeasible"]) + \
                ". The site keeps today's schedule and the operator is told why."
    else:
        concl = (f"SuryaSetu saves Rs {res['saving_rs']:.2f} against today's schedule on this day "
                 f"(normal day: Rs {base_res['saving_rs']:.2f}); evening import {res['A']['evening_import_kwh']:.2f}"
                 f" -> {res['E']['evening_import_kwh']:.2f} kWh; peak import {res['A']['peak_kw']:.2f} -> "
                 f"{res['E']['peak_kw']:.2f} kW" + (f"; a new peak of +{res['new_peak_kw']:.2f} kW appears"
                                                    if res["new_peak_kw"] > 0.05 else "; no new peak") + ".")
        if plan is not None:
            concl += " The plan was made before the surprise, so this is the real exposure."
        if res.get("outage_lost_kwh"):
            ol = res["outage_lost_kwh"]
            concl += (f" During the outage today's schedule loses {ol['A']:.2f} kWh of device service; SuryaSetu, "
                      f"told of the planned outage, loses {ol['E']:.2f} kWh (no islanding assumed).")
            if res["saving_rs"] < 0 and ol["A"] > ol["E"]:
                concl += (" The bill is higher because SuryaSetu delivers energy that today's schedule simply does "
                          "not get: the two are not the same service.")
        if keep:
            concl += f" {len(keep)} device(s) behave as today."
    return dict(sc, status="infeasible" if res["infeasible"] else "ok", baseline=res["A"], outputs=res["E"],
                financial_impact=dict(saving_vs_today_rs=res["saving_rs"],
                                      change_vs_normal_day_rs=res["saving_rs"] - base_res["saving_rs"]),
                constraints=dict(new_peak_kw=res["new_peak_kw"], comfort_slack_k=res["comfort_slack_k"],
                                 infeasible=res["infeasible"]), confidence=conf, conclusion=concl + (" " + note if note
                                                                                                      else ""))


def _hardware_sensitivity(sid, sc, ctx):
    """ECO-B / ECO-S: NPV of a battery or extra solar for THIS site at -30 % / base / +30 % capex. The annual saving is
    what the hardware adds on top of SuryaSetu scheduling, from representative days (one per quarter, real weather)."""
    from . import assets as AS
    from . import solar as SO
    days = ctx.get("rep_days")
    if not days:
        return dict(sc, status="NOT_COMPUTED", confidence="none",
                    conclusion="needs a year of weather (data/external) for the representative days")
    seg, P = ctx["segment"], EC.CONSUMER
    pvc = (ctx["site"].get("json") or {}).get("pv") or dict(kwp=0.0, tilt=20, azimuth=180, lat=27.49, lon=77.67)
    kwp0 = pvc.get("kwp", 0.0) if ctx["site"].get("solar_status") == "existing" else 0.0
    base = ctx["base"] + sum((np.asarray(d["params"]["profile_kw"]) for d in ctx["devices"] if d["kind"] == "fixed"),
                             np.zeros(BLOCKS))
    flex = [d for d in ctx["devices"] if d["kind"] != "fixed"]
    if sid == "ECO-B":
        size = 5.0 if seg == "residential" else 100.0
        extra = [AS.device_model("battery", AS.field_values("battery", dict(
            capacity_kwh=size, power_kw=size / 2, grid_charging=0 if seg == "residential" else 1))[0], "Battery", "bat")]
        kwp1, cap0, life = kwp0, P["battery_capex_rs_per_kwh"] * size, P["battery_life_y"]
        kw = dict(om_per_year=P["battery_om_rs_y"], escalation=P["tariff_escalation"])
        what = f"a {size:g} kWh battery"
    else:
        size = 2.0 if seg == "residential" else max(25.0, 0.25 * kwp0)
        extra, kwp1, cap0, life = [], kwp0 + size, P["solar_capex_rs_per_kwp"] * size, P["solar_life_y"]
        cfa = EC.pm_surya_ghar_cfa(size) if seg == "residential" and kwp1 <= 10 else 0.0
        kw = dict(om_per_year=P["solar_om_rs_per_kwp_y"] * size, degradation=P["solar_degradation"],
                  escalation=P["tariff_escalation"], subsidy=cfa)
        what = f"+{size:g} kWp of solar" + (" (PM Surya Ghar CFA applied, eligibility to be confirmed)" if cfa else "")

    def day_saving(g, t, doy):
        """Hardware value with the SAME device schedule (the SuryaSetu plan without the hardware), so a saving can
        never come from giving up comfort or service, nor be lost to a comfort gain."""
        mk = lambda kwp: SO.pv_ac_kw(g, t, doy, kwp, pvc.get("lat", 27.49), pvc.get("lon", 77.67), pvc.get("tilt", 20),
                                     pvc.get("azimuth", 180)) if kwp > 0 else np.zeros(BLOCKS)
        pv0 = mk(kwp0)
        s0 = optimise(flex, base, pv0, t, ctx["tariff"], ctx["monthly_kwh"], "E", None, ctx.get("contract_kw"))["device_kw"]
        b0 = evaluate(flex, s0, base, pv0, ctx["tariff"], ctx["monthly_kwh"], ctx["connected_kw"])["bill"]["total_rs"]
        if extra:                                    # battery scheduled on top of the fixed plan
            base2 = base + sum((np.asarray(x) for x in s0), np.zeros(BLOCKS))
            ob = optimise(extra, base2, pv0, t, ctx["tariff"], ctx["monthly_kwh"], "E", None, ctx.get("contract_kw"))
            b1 = evaluate(extra, ob["device_kw"], base2, pv0, ctx["tariff"], ctx["monthly_kwh"],
                          ctx["connected_kw"])["bill"]["total_rs"]
        else:                                        # extra PV under the same plan
            b1 = evaluate(flex, s0, base, mk(kwp1), ctx["tariff"], ctx["monthly_kwh"],
                          ctx["connected_kw"])["bill"]["total_rs"]
        return b0 - b1
    try:
        saving = sum(day_saving(g, t, d.dayofyear) * nd for d, g, t, nd in days) * 365.0 / sum(nd for *_, nd in days)
    except Infeasible as e:
        return dict(sc, status="infeasible", confidence="none", conclusion="; ".join(e.reasons))
    rows = {tag: EC.appraise(cap0 * f, saving, life, P["discount_rate"], **kw)
            for tag, f in (("low", 0.7), ("base", 1.0), ("high", 1.3))}
    return dict(sc, status="ok", outputs={k: dict(capex_rs=v["capex_rs"], npv_rs=v["npv_rs"],
                                                   payback_years=v["simple_payback_years"], verdict=v["verdict"])
                                          for k, v in rows.items()},
                financial_impact=dict(annual_saving_rs=saving),
                conclusion=(f"For {what} the saving on top of SuryaSetu scheduling is Rs {saving:,.0f} a year; NPV at "
                            "-30 % / base / +30 % capex: " + " / ".join(f"Rs {v['npv_rs']:,.0f}" for v in rows.values())
                            + f" ({rows['base']['verdict']} at base capex). Quick estimate: four quarterly days, the demo day's base "
                            "load, device plan held fixed. The Investments page gives the full 12-day appraisal, which "
                            "can differ."),
                confidence="medium", assumptions_note=f"{len(days)} representative days (15th of Jan, Apr, Jul, Oct; "
                "real 2020 weather) weighted by month length; site base load of the demo day used every day")


def run_all(ctx, demo_summary=None, ids=None):
    return [run_one(s["id"], ctx, demo_summary) for s in catalogue() if ids is None or s["id"] in ids]
