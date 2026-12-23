"""
End-to-end demonstration: one distribution transformer (DT-01, 160 kVA) and 150 MODELLED households.

    python -m suryasetu.platform.demo            # ~2-3 min; writes results/platform/demo_summary.json (aggregates,
                                                 #  safe to publish) and var/demo_households.json (household-level,
                                                 #  CEEW-derived: local only, git-ignored) and builds var/platform.db

The 150 households are the accepted Stage 3 scenario machinery (suryasetu/scenario.py, realdt.py) with n_homes=150:
each household is one of the 84 REAL CEEW smart meters (Mathura 38, Bareilly 46, 2020), assigned in a cycle; a meter
used more than once is the same meter shifted by 1-7 days, so 150 modelled households are NOT 150 independent real
customers (66 of them reuse a meter). Weather is real (NASA POWER), prices are real (IEX DAM 2025, same calendar
day; published only as hourly means). EVs and rooftop PV are MODELLED (no EVs or PV in the 2020 meters).

The sequence follows the brief: register -> load history -> assets -> solar -> weather -> forecasts -> surplus and
peak risk -> flexibility -> recommendations -> acceptance / rejection -> standing permissions -> simulated
execution (with failures) -> measured response -> import / export -> aggregation -> updated transformer forecast ->
DISCOM and SLDC reports -> baseline comparison -> financial and emissions impact.

Every behaviour of a household is a STATED DEMONSTRATION SCRIPT (which homes hold standing permissions, which reject,
where the faults are), never a probability.
"""
from __future__ import annotations

import json
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from . import aggregation as AG
from . import balance as BAL
from . import economics as EC
from . import triggers as TR
from .automation import Automation, SimulatedDevice
from .db import DB, ROOT, new_id
from .security import create_user, pseudonym, set_consent

warnings.filterwarnings("ignore")
OUT = ROOT / "results" / "platform"
LOCAL = ROOT / "var"
BLOCKS, DT_H = 96, 0.25
DT_RATING_KVA, DT_PF, DT_THRESHOLD = 160.0, 0.8, 80.0
TARIFF_ID = "UP-IL-RES"
REWARD_RS_KWH = 2.0                 # ASSUMED programme incentive per verified evening kWh
EVENING = slice(72, 92)             # 18:00-23:00
CEA_EF = dict(low=0.512, base=0.710, high=0.961)   # CEA CO2 baseline database v21 (BM / weighted average / OM)

SCRIPT = dict(   # the demonstration script: who does what (deterministic, stated)
    ac_controller="every home except idx % 5 == 0 (80 %) has a smart AC controller",
    ev_charger="every home except idx % 4 == 0 has an OCPP smart charger",
    pump_relay="every pump has a relay",
    standing="homes with idx % 3 != 0 hold a standing permission set at onboarding",
    one_time="homes with idx % 3 == 0 receive one-time recommendations; idx % 6 == 0 reject, the rest approve",
    consent_withdrawn="home 10 withdraws automation consent the evening before",
    pump_failure="the first pump of a home holding a standing permission does not start (relay acknowledges, no load)",
    comms_outage="homes 120-134: gateway unreachable 18:00-21:00, commands not acknowledged, fail-safe release",
    overrides="three ACs overridden 21:00-22:00 and one pump 20:00-20:30 by one-tap override",
    solar_dip="rooftop PV 35 % below forecast 12:00-15:00 (passing cloud)",
    evening_surge="30 homes (idx % 5 == 2) use 25 % more non-flexible load 19:00-22:00 than forecast",
    meter_gap="home 7's smart meter misses 30 % of its last 14 days",
)


def hourly(x):
    x = np.asarray(x, float)
    return np.repeat(x.reshape(24, 4).mean(1), 4)


def _r(x, d=2):
    return [round(float(v), d) for v in np.asarray(x, float)]


# ---------------------------------------------------------------------------------------------- engine
def engine(n_homes=150):
    from .. import realdt as R
    from ..scenario import Scenario
    rd = R.load_real(verbose=False)
    sc = Scenario.load("original_dt4417")
    sc.name, sc.n_homes, sc.rating_kva = "platform_demo_dt01", n_homes, DT_RATING_KVA
    sc.description = "Platform demonstration DT-01: 160 kVA, 150 households from 84 real meters (cycle assignment)"
    dt, cfg = sc.build(rd)
    return R, rd, dt, cfg, sc


def home_nets(homes, act, r, devs):
    n = len(homes)
    net = np.asarray(act.base_kw, float).copy() - np.asarray(act.solar_kw, float)
    for i, d in enumerate(devs):
        net[d.home] += r.dev_kw[i]
    return net                               # (homes, 96) kW, negative = export


def run(build_db=True, db_path=None, quick=False, verbose=True) -> dict:
    from ..forecast import DTForecaster
    from ..mv import verify
    from ..simulate import Override, end_states, flatten, run_day
    from ..twin import DayInputs
    t0 = time.time()
    log = (lambda m: print(f"[{time.time() - t0:5.1f}s] {m}", flush=True)) if verbose else (lambda m: None)
    R, rd, dt, cfg, sc = engine()
    day = pd.Timestamp(R.DEMO_DAY)
    yday = day - pd.Timedelta(days=1)
    price = np.asarray(rd.prices_latest[day.date()], float)          # IEX DAM, internal 15-min
    homes, act = dt.day(day, price=price)
    devs = flatten(homes)
    n = len(homes)
    cap = DT_RATING_KVA * DT_PF
    tariff = BAL.tariff(TARIFF_ID)
    log(f"1-3 registered DT-01 ({DT_RATING_KVA:.0f} kVA) and {n} households, {len(devs)} flexible devices")

    # ------------------------------------------------------------------ 2 history (+ data quality, meter gap)
    hist_days = 14
    hist = np.zeros((hist_days, n, BLOCKS))
    for k in range(hist_days):
        hd = day - pd.Timedelta(days=hist_days - k)
        hh_, ah = dt.day(hd)
        hb_ = run_day(cfg, hh_, ah, "baseline")
        hist[k] = home_nets(hh_, ah, hb_, flatten(hh_)) + np.asarray(ah.solar_kw)   # consumption (before PV)
    rng = np.random.default_rng(7)
    gap_mask = rng.random((hist_days, BLOCKS)) < 0.30
    hist_meter = hist.copy()
    hist_meter[:, 7][gap_mask] = np.nan
    from .quality import check
    ts = pd.date_range(day - pd.Timedelta(days=hist_days), day, freq="15min", inclusive="left")
    q7 = check(pd.DataFrame(dict(ts=ts, value=hist_meter[:, 7].ravel())), max_kw=15.0)["report"]
    q_ok = check(pd.DataFrame(dict(ts=ts, value=hist_meter[:, 0].ravel())), max_kw=15.0)["report"]
    log(f"2 history loaded: {hist_days} days x {n} meters; home 7 completeness {q7['completeness_pct']:.0f} %")

    # ------------------------------------------------------------------ 5-9 forecasts, surplus, peak risk
    hist56 = R.real_history(dt, day, 56)
    fc_model = DTForecaster().fit(hist56)
    hy, ay = dt.day(yday)
    pred = fc_model.predict(ay.temp, ay.irr, float(ay.temp.max()), day.dayofweek >= 5, hist56[-1])  # weather fc =
    # yesterday's weather (persistence): deployable, no future information
    pv_fc_dt = np.asarray(ay.solar_kw).sum(0)                       # PV forecast: yesterday's irradiance, same arrays
    pv_act_dt = np.asarray(act.solar_kw).sum(0)
    risk_p50 = np.asarray(pred["total"]["p50"]) / cap * 100
    risk_p90 = np.asarray(pred["total"]["p90"]) / cap * 100
    surplus_homes = [h.idx for h in homes if h.rooftop_kwp > 0]
    log(f"6-9 forecast DT peak P50 {risk_p50.max():.0f} % / P90 {risk_p90.max():.0f} % of rating "
        f"(threshold {DT_THRESHOLD:.0f} %); {len(surplus_homes)} PV homes")

    # ------------------------------------------------------------------ 10 flexibility tiers
    ctrl = np.zeros(len(devs), bool)
    controller = []
    for i, d in enumerate(devs):
        c = None
        if d.kind == "ac" and d.home % 5 != 0:
            c = "ac_controller"
        elif d.kind == "pump":
            c = "relay"
        elif d.kind == "ev" and d.home % 4 != 0:
            c = "ocpp_charger"
        controller.append(c)
        ctrl[i] = c is not None
    withdrawn = {10}
    standing_home = np.array([d.home % 3 != 0 and d.home not in withdrawn for d in devs])
    fc = dict(base=np.asarray(pred["uncontrolled"]["p50"]), solar=np.zeros(BLOCKS), temp=ay.temp, price=price)

    # warm start: previous day in each mode so stores begin in a steady state
    def warm(mode, enrolled=None):
        hp, ap = dt.day(yday)
        fcp = dict(base=R.persistence_forecast(dt, yday), solar=np.zeros(BLOCKS), temp=ap.temp, price=ap.price)
        rp = run_day(cfg, hp, ap, mode, fcp if mode == "suryasetu" else None, plan_every=8, enrolled=enrolled)
        return end_states(hp, rp)

    every = 4 if quick else 2
    A0 = run_day(cfg, homes, act, "baseline", init=warm("baseline"))
    # planning run: every controllable device offered (consent withdrawn excluded)
    offer = ctrl & np.array([d.home not in withdrawn for d in devs])
    P = run_day(cfg, homes, act, "suryasetu", fc, plan_every=every, enrolled=offer, init=warm("suryasetu", offer))
    log(f"11 planning run: {int(offer.sum())} devices offered")

    # ------------------------------------------------------------------ 11-12 recommendations and decisions
    recs, decisions = [], {}
    nets_A0 = home_nets(homes, act, A0, devs)
    price_r = BAL.import_price(tariff, 200.0)
    for i, d in enumerate(devs):
        if not offer[i]:
            continue
        delta = A0.dev_kw[i] - P.dev_kw[i]
        moved = float(np.clip(delta, 0, None).sum() * DT_H)
        if moved < 0.05:
            continue
        on = np.where(P.dev_kw[i] > 1e-3)[0]
        eve = float(np.clip(delta, 0, None)[EVENING].sum() * DT_H)
        hn_a = nets_A0[d.home]
        hn_p = hn_a - A0.dev_kw[i] + P.dev_kw[i]
        def bill(x):
            imp, exp_ = np.clip(x, 0, None), np.clip(-x, 0, None)
            return BAL.settle_day(imp, exp_, tariff, 200.0, 3.0)["total_rs"]
        saving = bill(hn_a) - bill(hn_p)
        mode = "standing" if standing_home[i] else "one_time"
        if mode == "standing":
            dec = "approve_standing"
        else:
            dec = "reject" if d.home % 6 == 0 else "approve"
        decisions[i] = dec
        recs.append(dict(device=i, home=d.home, kind=d.kind, controller=controller[i], mode=mode, decision=dec,
                         window=[int(on.min()), int(on.max()) + 1] if len(on) else None, moved_kwh=moved,
                         evening_reduction_kwh=eve, saving_rs=float(saving),
                         confidence="high" if d.kind == "pump" else ("medium" if d.kind == "ac" else "high"),
                         text=f"{d.kind.upper()}: move {moved:.2f} kWh "
                              f"({'into ' + AG.hh(on.min()) + '-' + AG.hh(on.max() + 1) if len(on) else ''}); "
                              f"evening import -{eve:.2f} kWh; bill impact Rs {saving:.2f} (tariff {TARIFF_ID})"))
    # a standing permission covers any plan inside its boundaries, so every offered device of a standing home is
    # enrolled; a one-time device only when its recommendation was approved
    approved = np.array([bool(offer[i] and (standing_home[i] or decisions.get(i) == "approve"))
                         for i in range(len(devs))])
    log(f"12 recommendations {len(recs)}: approved {int(approved.sum())}, rejected "
        f"{sum(1 for v in decisions.values() if v == 'reject')}")

    # ------------------------------------------------------------------ 13-14 automation pipeline (simulated)
    pump_fail = next(i for i, d in enumerate(devs) if d.kind == "pump" and approved[i] and standing_home[i])
    outage_homes = set(range(120, 135))
    ack = approved.copy()
    exec_status = {}
    for i in np.where(approved)[0]:
        d = devs[i]
        if d.home in outage_homes:
            exec_status[i] = "blocked_compatibility (gateway offline 18:00-21:00) -> fail-safe household control"
            ack[i] = False
        elif i == pump_fail:
            exec_status[i] = "failed (no load change after 2 retries) -> released, re-plan without it"
            ack[i] = False
        else:
            exec_status[i] = "executed"
    ov_ac = [d.home for i, d in enumerate(devs) if d.kind == "ac" and approved[i] and d.home not in outage_homes][:3]
    ov_pump = [d.home for i, d in enumerate(devs) if d.kind == "pump" and approved[i] and i != pump_fail
               and d.home not in outage_homes][:1]
    overrides = [Override(h, "ac", 84, 88) for h in ov_ac] + [Override(h, "pump", 80, 82) for h in ov_pump]

    # actual day with injected surprises
    sol = np.asarray(act.solar_kw, float).copy()
    sol[:, 48:60] *= 0.65
    base_mod = np.asarray(act.base_kw, float).copy()
    surge = [h for h in range(n) if h % 5 == 2]
    base_mod[surge, 76:88] *= 1.25
    act_x = DayInputs(act.temp, act.irr, act.price, base_mod, sol)
    A = run_day(cfg, homes, act_x, "baseline", init=warm("baseline"))
    init_ss = warm("suryasetu", approved)
    E_plan = run_day(cfg, homes, act, "suryasetu", fc, plan_every=every, enrolled=approved, init=init_ss)
    E = run_day(cfg, homes, act_x, "suryasetu", fc, plan_every=every, enrolled=approved, ack=ack, overrides=overrides,
                init=init_ss)
    # intraday-correction variant: the forecast corrected by what the triggers reported; earlier plans also see the
    # correction, so this is a variant for comparison, not a guaranteed improvement
    fc_up = dict(fc, base=fc["base"] + (base_mod - np.asarray(act.base_kw)).sum(0) - (sol - np.asarray(
        act.solar_kw)).sum(0))
    E_up = run_day(cfg, homes, act_x, "suryasetu", fc_up, plan_every=every, enrolled=approved, ack=ack,
                   overrides=overrides, init=init_ss)
    log("13-15 executed: planned, actual (with failures) and intraday-update bound")

    # strategy comparison on the same actual day: A-E
    comp = {}
    for key, mode in (("B", "tariff"), ("C", "offline"), ("D", "static_guarded")):
        comp[key] = run_day(cfg, homes, act_x, mode, init=warm(mode), enrolled=ctrl)
    comp["E_ideal"] = run_day(cfg, homes, act_x, "suryasetu", fc, plan_every=every, enrolled=ctrl,
                              init=warm("suryasetu", ctrl))
    # participation sensitivity (deterministic subsets of the controllable devices: every k-th home)
    part_runs = {}
    for share, k in ((25, 4), (50, 2), (100, 1)):
        m = ctrl & np.array([d.home % k == 0 for d in devs])
        r = run_day(cfg, homes, act_x, "suryasetu", fc, plan_every=max(every, 4), enrolled=m, init=warm("suryasetu", m))
        part_runs[share] = dict(devices=int(m.sum()), peak_kw=float(r.net_kw.max()),
                           intervals_above_threshold=int((r.net_kw / cap * 100 > DT_THRESHOLD).sum()),
                           kwh_above_threshold=float(np.clip(r.net_kw - cap * DT_THRESHOLD / 100, 0, None).sum() * DT_H),
                           evening_reduction_kwh=float(np.clip(A.net_kw - r.net_kw, 0, None)[EVENING].sum() * DT_H))
    log("21 strategies A-E and participation 25/50/100 % on the same day done")

    # ------------------------------------------------------------------ 15-17 per-home import / export and bills
    nets_A = home_nets(homes, act_x, A, devs)
    nets_E = home_nets(homes, act_x, E, devs)
    monthly = np.nanmean(hist, axis=(0, 2)) * 24 * 30
    hh_rows = []
    for h in range(n):
        ba = BAL.settle_day(np.clip(nets_A[h], 0, None), np.clip(-nets_A[h], 0, None), tariff, float(monthly[h]), 3.0)
        be = BAL.settle_day(np.clip(nets_E[h], 0, None), np.clip(-nets_E[h], 0, None), tariff, float(monthly[h]), 3.0)
        eve_red = float(np.clip(nets_A[h][EVENING] - nets_E[h][EVENING], 0, None).sum() * DT_H)
        part = any(approved[i] for i, d in enumerate(devs) if d.home == h)
        verifiable = h != 7
        hh_rows.append(dict(home=h, uid=homes[h].rules.get("uid"), meter=homes[h].rules.get("meter"),
                            city=homes[h].rules.get("city"), pv_kwp=homes[h].rooftop_kwp,
                            devices=[d.kind for d in devs if d.home == h], participating=bool(part),
                            bill_A_rs=ba["total_rs"], bill_E_rs=be["total_rs"],
                            import_A_kwh=float(np.clip(nets_A[h], 0, None).sum() * DT_H),
                            import_E_kwh=float(np.clip(nets_E[h], 0, None).sum() * DT_H),
                            export_A_kwh=float(np.clip(-nets_A[h], 0, None).sum() * DT_H),
                            export_E_kwh=float(np.clip(-nets_E[h], 0, None).sum() * DT_H),
                            evening_reduction_kwh=eve_red, verifiable=verifiable,
                            reward_rs=REWARD_RS_KWH * eve_red if (part and verifiable) else 0.0,
                            net_A_kw=_r(nets_A[h], 3), net_E_kw=_r(nets_E[h], 3)))
    verified_kwh = float(sum(r["evening_reduction_kwh"] for r in hh_rows if r["participating"] and r["verifiable"]))
    bills_A = np.array([r["bill_A_rs"] for r in hh_rows])
    bills_E = np.array([r["bill_E_rs"] for r in hh_rows])
    log(f"16-17 bills: total {bills_A.sum():.0f} -> {bills_E.sum():.0f} Rs/day; verified evening {verified_kwh:.1f} kWh")

    # ------------------------------------------------------------------ 18-19 transformer view, M&V, triggers
    amb = act.temp
    series = dict(unmanaged=A.net_kw, forecast_p50=np.asarray(pred["total"]["p50"]),
                  planned=E_plan.net_kw, managed=E.net_kw, managed_intraday_update=E_up.net_kw)
    tv = AG.transformer_view(series, DT_RATING_KVA, DT_PF, DT_THRESHOLD, ambient_c=amb)
    mvr = verify(cfg, homes, act_x, A, E, devs, deployable_baseline=np.asarray(pred["total"]["p50"]))
    hot_fc = AG.transformer_view(dict(f=np.asarray(pred["total"]["p50"])), DT_RATING_KVA, DT_PF, DT_THRESHOLD,
                                 ambient_c=ay.temp)["thermal"]["f"]
    comms = np.ones(BLOCKS)
    comms[72:84] = 0.0
    signals = dict(dt_loading_forecast_pct=risk_p50, dt_hotspot_c=np.full(BLOCKS, hot_fc["max_hotspot_c"]),
                   pv_ratio_actual_to_forecast=np.where(pv_act_dt > 1, sol.sum(0) / np.maximum(pv_act_dt, 1e-6), 1.0),
                   actual_vs_forecast_kw=E.net_kw - E_plan.net_kw, comms_ok=comms,
                   utility_event=np.r_[np.zeros(76), np.ones(20)],
                   device_ack=np.r_[np.ones(40), [0.0], np.ones(55)],
                   override=np.isin(np.arange(BLOCKS), [80, 84]).astype(float),
                   rejected=np.r_[np.zeros(4), [1.0], np.zeros(91)],
                   consent_withdrawn=np.r_[np.zeros(2), [1.0], np.zeros(93)])
    firings = TR.run(signals, permissions=dict(standing=True, utility_authorised=True))
    log(f"18-19 transformer view and {len(firings)} trigger firings")

    # ------------------------------------------------------------------ 20 SLDC flexibility report
    theo = np.zeros(BLOCKS)
    for i, d in enumerate(devs):
        theo += np.clip(A.dev_kw[i], 0, None)
    controllable_kw = np.zeros(BLOCKS)
    approved_kw = np.zeros(BLOCKS)
    for i, d in enumerate(devs):
        if ctrl[i]:
            controllable_kw += np.clip(A.dev_kw[i], 0, None)
        if approved[i]:
            approved_kw += np.clip(A0.dev_kw[i] - E_plan.dev_kw[i], 0, None)
    delivered = np.clip(A.net_kw - E.net_kw, 0, None)
    sldc = AG.sldc_report(dict(theoretical=theo, controllable=controllable_kw, approved=approved_kw), "DT-01 / Feeder F-1 "
                          "/ Demo sub-division", dict(level="medium", basis="day-ahead plan on P50 forecast; "
                                                      "simulated delivery"), delivered, (72, 96))

    # ------------------------------------------------------------------ 21-22 economics and emissions
    price_h = hourly(price)
    def proc(x):
        return float((np.asarray(x) * price_h).sum() * DT_H)
    strat = {}
    for key, r in (("A", A), ("B", comp["B"]), ("C", comp["C"]), ("D", comp["D"]), ("E_ideal", comp["E_ideal"]),
                   ("E_actual", E), ("E_intraday_update", E_up)):
        rb = AG.rebound(A.net_kw, r.net_kw)
        un = {k: float(v) for k, v in r.unmet.items()}
        strat[key] = dict(peak_kw=float(r.net_kw.max()), peak_at=AG.hh(int(np.argmax(r.net_kw))),
                          peak_loading_pct=float(r.net_kw.max() / cap * 100),
                          evening_peak_kw=float(r.net_kw[EVENING].max()),
                          intervals_above_threshold=int((r.net_kw / cap * 100 > DT_THRESHOLD).sum()),
                          kwh_above_threshold=float(np.clip(r.net_kw - cap * DT_THRESHOLD / 100, 0, None).sum() * DT_H),
                          intervals_above_rating=int((r.net_kw > cap).sum()),
                          energy_kwh=float(r.net_kw.sum() * DT_H), procurement_rs=proc(r.net_kw),
                          new_peak_created=rb["new_peak_created"], rebound_kwh=rb["rebound_kwh"],
                          unmet_service=un, net_kw=_r(r.net_kw, 2))
    names = dict(A="No optimisation (baseline)", B="Tariff-only (ToD timers, no grid information)",
                 C="Solar-hours local rules (edge fallback)", D="Static rule schedule with readiness guard",
                 E_ideal="SuryaSetu, every controllable device, no failures",
                 E_actual="SuryaSetu as executed (rejections, failures, overrides, outage, surprises)",
                 E_intraday_update="SuryaSetu as executed + intraday forecast correction (variant; earlier plans also "
                                   "see the correction)")
    for k in strat:
        strat[k]["name"] = names[k]
    proc_change = strat["E_actual"]["procurement_rs"] - strat["A"]["procurement_rs"]
    bill_change = float(bills_E.sum() - bills_A.sum())
    n_part = sum(1 for r in hh_rows if r["participating"])
    disc = {c: EC.discom_case(dict(procurement_change_rs=proc_change, verified_kwh=verified_kwh,
                                   bill_change_rs=bill_change), n_part, c) for c in ("low", "base", "high")}
    d_energy = strat["E_actual"]["energy_kwh"] - strat["A"]["energy_kwh"]
    emis = dict(net_energy_change_kwh=d_energy, flat_factor_tco2={k: d_energy / 1000 * v for k, v in CEA_EF.items()},
                method="CEA CO2 baseline database v21 (FY2024-25): BM 0.512 / weighted average 0.710 / OM 0.961 "
                       "tCO2/MWh. A flat factor values a pure time shift at zero; only the net energy change counts.")
    try:
        from ..gridfeeds import intensity_for
        ci = intensity_for(day.month, day.day)
        emis["time_varying_tco2"] = float(((E.net_kw - A.net_kw) * ci).sum() * DT_H / 1000)
        emis["time_varying_source"] = "Grid-India hourly generation mix (Indian Energy Generation Observatory), " \
                                      "average intensity by block (not a marginal factor)"
    except Exception as e:                                       # data not fetched
        emis["time_varying_tco2"] = None
        emis["time_varying_source"] = f"NOT_COMPUTED ({type(e).__name__})"
    log(f"22 economics: procurement change Rs {proc_change:.0f}/day; DISCOM base NPV Rs {disc['base']['npv_rs']:.0f}")

    # ------------------------------------------------------------------ assemble
    rec_counts = dict(total=len(recs), standing=sum(1 for r in recs if r["mode"] == "standing"),
                      one_time_approved=sum(1 for r in recs if r["decision"] == "approve"),
                      rejected=sum(1 for r in recs if r["decision"] == "reject"))
    exec_counts = {}
    for v in exec_status.values():
        k = v.split(" ")[0]
        exec_counts[k] = exec_counts.get(k, 0) + 1
    summary = dict(
        generated=time.strftime("%Y-%m-%d %H:%M"), runtime_s=round(time.time() - t0, 1),
        scenario=dict(name=sc.name, description=sc.description, demo_day=str(day.date()), households=n,
                      real_meters=len(rd.meters), meters_reused=n - len(set(h["meter"] for h in hh_rows)),
                      transformer=dict(id="DT-01", rating_kva=DT_RATING_KVA, power_factor=DT_PF,
                                       operating_threshold_pct=DT_THRESHOLD, rating_kw=cap),
                      devices={k: sum(1 for d in devs if d.kind == k) for k in ("ac", "pump", "ev")},
                      pv_homes=len(surplus_homes), pv_kwp_each=float(dt.pv_kwp), tariff=TARIFF_ID,
                      labels=dict(meters="MEASURED (CEEW 2020)", weather="MEASURED (NASA POWER)",
                                  prices="MEASURED (IEX DAM 2025, hourly means published)",
                                  ev="MODELLED", pv="MODELLED", behaviour="DEMONSTRATION SCRIPT (stated)",
                                  execution="SIMULATED")),
        script=SCRIPT,
        data_quality=dict(home_7=q7, typical_home=dict(completeness_pct=q_ok["completeness_pct"],
                                                       issues=q_ok["issues"])),
        forecast=dict(model="DTForecaster (LightGBM quantile, suryasetu/forecast.py) on 56 days of this DT; weather "
                            "forecast = yesterday's weather", total_p10=_r(pred["total"]["p10"]),
                      total_p50=_r(pred["total"]["p50"]), total_p90=_r(pred["total"]["p90"]),
                      peak_p50_pct=float(risk_p50.max()), peak_p90_pct=float(risk_p90.max()),
                      peak_block=int(np.argmax(risk_p50)), pv_forecast_kw=_r(pv_fc_dt), pv_actual_kw=_r(sol.sum(0)),
                      wape_pct_vs_unmanaged=float(np.abs(A0.net_kw - np.asarray(pred["total"]["p50"])).sum()
                                                  / A0.net_kw.sum() * 100)),
        flexibility=dict(devices_theoretical=len(devs), devices_controllable=int(ctrl.sum()),
                         devices_offered=int(offer.sum()), devices_approved=int(approved.sum()),
                         devices_executed=int(sum(1 for v in exec_status.values() if v == "executed")),
                         evening_kwh=dict(theoretical=float(theo[EVENING].sum() * DT_H),
                                          controllable=float(controllable_kw[EVENING].sum() * DT_H),
                                          approved_plan=float(approved_kw[EVENING].sum() * DT_H),
                                          delivered=float(delivered[EVENING].sum() * DT_H))),
        recommendations=rec_counts, execution=exec_counts,
        failures=dict(pump_failure_device=int(pump_fail), outage_homes=sorted(outage_homes),
                      overrides=[dict(home=o.home, kind=o.kind, start=AG.hh(o.start), end=AG.hh(o.end))
                                 for o in overrides], consent_withdrawn=sorted(withdrawn), solar_dip="12:00-15:00 x0.65",
                      evening_surge_homes=len(surge), meter_gap_home=7),
        triggers=firings,
        transformer=dict(tv, profiles=tv["profiles"]),
        series=dict(unmanaged=_r(A.net_kw), planned=_r(E_plan.net_kw), managed=_r(E.net_kw),
                    managed_intraday_update=_r(E_up.net_kw), forecast_p50=_r(pred["total"]["p50"]),
                    price_hourly_rs_kwh=_r(price_h, 3), ambient_c=_r(amb, 1)),
        strategies=strat, participation=part_runs,
        mv=dict(twin_counterfactual=dict(evening_shifted_kwh=mvr.get("shifted_evening_kwh"),
                                         moved_into_solar_kwh=mvr.get("moved_into_solar_kwh")),
                raw={k: v for k, v in mvr.items() if isinstance(v, (int, float))},
                household_verified_evening_kwh=verified_kwh,
                unverifiable_homes=[r["home"] for r in hh_rows if not r["verifiable"]],
                method="simulation: twin counterfactual (same day without SuryaSetu) for households; the DT also "
                       "reports the deployable baseline (forecast P50 trained on pre-programme history)"),
        consumers=dict(participating=n_part, bills_total_A_rs=float(bills_A.sum()), bills_total_E_rs=float(bills_E.sum()),
                       bill_change_rs=bill_change,
                       participant_saving_rs=dict(
                           median=float(np.median([r["bill_A_rs"] - r["bill_E_rs"] for r in hh_rows if r["participating"]])),
                           max=float(max(r["bill_A_rs"] - r["bill_E_rs"] for r in hh_rows if r["participating"])),
                           min=float(min(r["bill_A_rs"] - r["bill_E_rs"] for r in hh_rows if r["participating"]))),
                       non_participant_bill_change_max_rs=float(max(
                           [abs(r["bill_A_rs"] - r["bill_E_rs"]) for r in hh_rows if not r["participating"]] or [0])),
                       rewards_total_rs=float(sum(r["reward_rs"] for r in hh_rows)), reward_rs_per_kwh=REWARD_RS_KWH,
                       tariff_label="ASSUMED illustrative tariff"),
        discom=dict(procurement_change_rs_day=proc_change, procurement_basis="IEX DAM 2025 hourly mean as the "
                    "marginal purchase-cost proxy", cases=disc),
        emissions=emis, sldc=sldc,
        integrity=dict(energy_identity_kwh=float(abs(A.net_kw.sum() - nets_A.sum(0).sum()) * DT_H),
                       recommendations_from_engine=True, behaviour_is_script=True),
    )
    OUT.mkdir(parents=True, exist_ok=True)
    LOCAL.mkdir(parents=True, exist_ok=True)
    (OUT / "demo_summary.json").write_text(json.dumps(summary, indent=1, default=float), encoding="utf-8")
    detail = dict(households=hh_rows, recommendations=recs, exec_status={str(k): v for k, v in exec_status.items()},
                  device_home=[d.home for d in devs], device_kind=[d.kind for d in devs], controller=controller,
                  history_kw=np.round(hist_meter, 3).tolist(), demo_day=str(day.date()))
    (LOCAL / "demo_households.json").write_text(json.dumps(detail, default=float), encoding="utf-8")
    if build_db:
        build_platform_db(summary, detail, db_path)
    log("done")
    return summary


# ---------------------------------------------------------------------------------------------- platform database
DEMO_PASSWORDS_NOTE = "demo accounts use persona switching (demo mode only); no shared password is stored in the repo"


def seed_core(db: DB) -> dict:
    """Organisations, DISCOM hierarchy, feeder, DT-01, tariffs, demo users and the three showcase sites."""
    ids = dict(platform="org_platform", discom="org_demo_discom", sldc="org_demo_sldc")
    db.insert("organisations", dict(id=ids["platform"], name="SuryaSetu platform", kind="platform"), replace=True)
    db.insert("organisations", dict(id=ids["discom"], name="Demo DISCOM (fictional)", kind="discom"), replace=True)
    db.insert("organisations", dict(id=ids["sldc"], name="Demo SLDC (fictional)", kind="sldc"), replace=True)
    for uid, lvl, name, parent in (("nu_circle", "circle", "Demo Circle", None),
                                   ("nu_division", "division", "Demo Division", "nu_circle"),
                                   ("nu_subdiv", "subdivision", "Demo Sub-division 3", "nu_division")):
        db.insert("network_units", dict(id=uid, discom_id=ids["discom"], level=lvl, name=name, parent_id=parent),
                  replace=True)
    db.insert("feeders", dict(id="fd_f1", unit_id="nu_subdiv", name="Feeder F-1 (11 kV)", voltage_kv=11.0,
                              rating_kw=2500.0), replace=True)
    db.insert("transformers", dict(id="dt_01", feeder_id="fd_f1", name="DT-01", rating_kva=DT_RATING_KVA,
                                   power_factor=DT_PF, operating_threshold_pct=DT_THRESHOLD, lat=27.49, lon=77.67,
                                   json=dict(modelled=True, households=150)), replace=True)
    for t in BAL._tariffs().values():
        db.insert("tariffs", dict(id=t["id"], state=t["state"], category=t["category"], name=t["name"], json=t),
                  replace=True)
    return ids


def build_platform_db(summary: dict, detail: dict, db_path=None) -> DB:
    from .seed import seed_showcase
    path = Path(db_path) if db_path else LOCAL / "platform.db"
    if path.exists() and str(path) != ":memory:":
        path.unlink()
    db = DB(path)
    ids = seed_core(db)
    seed_showcase(db, ids)
    day = summary["scenario"]["demo_day"]
    now = time.time()
    # the 150 modelled households: pseudonymous customers, sites on DT-01, meters, assets, history (aggregate-safe)
    cust_rows, site_rows, meter_rows, asset_rows, meas = [], [], [], [], []
    hist = np.asarray(detail["history_kw"], float)            # (days, homes, 96)
    t_index = pd.date_range(pd.Timestamp(day) - pd.Timedelta(days=hist.shape[0]), pd.Timestamp(day),
                            freq="15min", inclusive="left")
    for r in detail["households"]:
        h = r["home"]
        cid, sid = f"cus_h{h:03d}", f"sit_h{h:03d}"
        cust_rows.append(dict(id=cid, org_id=None, discom_id=ids["discom"], segment="residential",
                              display_name=f"Household {h:03d} (modelled)", consumer_category="domestic",
                              tariff_id=TARIFF_ID, created_at=now, demo=1))
        site_rows.append(dict(id=sid, customer_id=cid, name=f"Home {h:03d}", subtype="household", state="UP",
                              discom_area="Demo Sub-division 3", lat=None, lon=None, transformer_id="dt_01",
                              connection_kw=3.0, contract_demand_kva=None, smart_meter=1,
                              solar_status="existing" if r["pv_kwp"] > 0 else "none",
                              json=dict(source_meter_city=r["city"], modelled_from_meter=True)))
        meter_rows.append(dict(id=f"mtr_h{h:03d}", site_id=sid, transformer_id="dt_01", meter_no=f"SM-{h:05d}",
                               kind="consumer", interval_min=15, import_export=int(r["pv_kwp"] > 0),
                               protocol="DLMS/COSEM (simulated)", connector_id=None))
        for j, k in enumerate(r["devices"]):
            asset_rows.append(dict(id=f"ast_h{h:03d}_{k}{j}", site_id=sid, kind={"ac": "ac", "pump": "water_pump",
                                                                                  "ev": "ev_charger"}[k],
                                   name={"ac": "Air conditioner", "pump": "Water pump / geyser", "ev": "EV charger"}[k],
                                   params=dict(modelled=True), critical=0, controllable=1,
                                   controller=None, data_class="MODELLED", status="active"))
        for k in ("grid_operations", "settlement", "aggregated_reporting"):
            pass
    db.insert_many("customers", cust_rows)
    db.insert_many("sites", site_rows)
    db.insert_many("meters", meter_rows)
    db.insert_many("assets", asset_rows)
    # measurements: the DT aggregate history only (household history stays in var/demo_households.json)
    agg = np.nansum(hist, axis=1).ravel()
    for k, tval in enumerate(t_index):
        meas.append(dict(site_id=None, asset_id=None, meter_id="dt_01_meter", ts=tval.isoformat(), tz="Asia/Kolkata",
                         quantity="dt_load_kw", unit="kW", value=float(agg[k]), source="sum of household meters "
                         "(modelled DT meter)", quality="GOOD", data_class="MODELLED"))
    db.insert_many("measurements", meas)
    cons = []
    for r in detail["households"]:
        cid = f"cus_h{r['home']:03d}"
        for purpose in ("grid_operations", "settlement", "aggregated_reporting"):
            cons.append(dict(id=new_id("cns"), customer_id=cid, purpose=purpose, granted=1, at=now, expires=None,
                             actor="onboarding"))
        cons.append(dict(id=new_id("cns"), customer_id=cid, purpose="automation", granted=int(r["home"] != 10),
                         at=now, expires=None, actor="onboarding" if r["home"] != 10 else f"cus_h{r['home']:03d}"))
    db.insert_many("consents", cons)
    # flexibility event, M&V and rewards
    db.insert("flex_events", dict(id="evt_demo_1", transformer_id="dt_01", requested_by="discom.operator",
                                  target_date=day, start_block=76, end_block=96,
                                  target_kw=float(max(summary["transformer"]["profiles"]["unmanaged"]["peak_kw"]
                                                      - summary["transformer"]["threshold_kw"], 0.0)),
                                  status="delivered (simulated)",
                                  json=dict(delivered_mwh=summary["sldc"]["delivered_mwh"],
                                            expected_mwh=summary["sldc"]["expected_mwh"]), created_at=now))
    db.insert("mv_records", dict(id="mv_demo_dt01", scope="transformer", scope_id="dt_01", target_date=day,
                                 method="twin counterfactual + deployable baseline", verified=1,
                                 json=summary["mv"], created_at=now))
    tx = [dict(id=new_id("txn"), customer_id=f"cus_h{r['home']:03d}", target_date=day, kind="reward",
               amount_rs=float(r["reward_rs"]), basis=f"{REWARD_RS_KWH} Rs per verified evening kWh (simulated M&V)",
               verified=1, created_at=now) for r in detail["households"] if r["reward_rs"] > 0]
    db.insert_many("transactions", tx)
    db.set_setting("demo_day", day)
    db.set_setting("demo_built", time.strftime("%Y-%m-%d %H:%M"))
    db.audit("platform", "demo_build", "dt_01", "ok", households=len(detail["households"]))
    return db


if __name__ == "__main__":
    import sys
    run(quick="--quick" in sys.argv)
