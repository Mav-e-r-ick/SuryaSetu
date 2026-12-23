"""
SuryaSetu: the whole prototype, one engine, real data.

    bash data/fetch_data.sh                 # once: the public data, into data/external/ (not redistributed)
    python run_prototype.py                 # everything, ~1.5 h on 2 cores
    python run_prototype.py --stage demo    # one stage: data | demo | annual | ev   (results/p_<stage>.json)
    python run_prototype.py --quick         # hourly re-plans and fewer days, for development
    python run_prototype.py --stage demo --out /tmp/demo_out   # write to another folder (keeps tracked results/ intact)
    python tools/openadr_live.py            # live OpenADR 2.0b exchange from the demo-day result
    python claims.py                        # every number in the deck vs this run
    python dashboard/build.py               # the console

DT #4417 keeps the deck's 250 kVA rating. Every home on it is a real home: its 15-minute smart-meter reading
(CEEW, Mathura and Bareilly, 2020) is used unscaled. Weather is real (NASA POWER) and so are prices (IEX DAM).
Modelled: EV charging (no EVs in the 2020 meters) and rooftop PV output (from the real irradiance).

Stages
  data    what the real data says: homes, shiftable load, prices, forecast backtest on this DT
  demo    the demo day (a real heatwave evening) every 15 min: forecast, baseline / SuryaSetu / local rules /
          + shared battery, overrides, M&V, reliability, load growth, real-day scenarios, Meena, OpenADR, relays
  annual  52 real days across 2020 (one a week): peak, energy, money, ageing, outages, households, EV-only kit
  ev      EV hosting: how many EV homes the same transformer carries with and without SuryaSetu
"""
from __future__ import annotations

import argparse
import csv
import json
import multiprocessing as mp
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from suryasetu import realdt as R
from suryasetu.scenario import Scenario
from suryasetu.config import BLOCKS, DT_H, Config, block_of, hhmm
from suryasetu.mv import EVENING, PEAK, SOLAR, household_bills, loading, tod_rate, verify
from suryasetu.reliability import failure_minutes, overload_interruptions
from suryasetu.simulate import Override, end_states, flatten, run_day
from suryasetu.thermal import day_cycle

OUT = Path(__file__).parent / "results"
G: dict = {}
WARM_DAYS = 4                      # red-team H5: chain this many real days before each measured day
T0 = time.time()


def log(msg):
    print(f"[{time.time() - T0:6.0f}s] {msg}", flush=True)


def jdump(path, obj):
    path.write_text(json.dumps(obj, default=lambda o: o.tolist() if hasattr(o, "tolist") else float(o)), encoding="utf-8")


# ----------------------------------------------------------------------------------------------- setup
def setup():
    if G:
        return G
    rd = R.load_real(verbose=False)
    # Stage 3: the scenario is a stored configuration (scenarios/original_dt4417.json: 250 kVA, 251 households).
    # The household count is an input; loading is calculated from it. (R.size_homes picked 251 originally.)
    sc = Scenario.load(os.environ.get("SURYASETU_SCENARIO", "original_dt4417"))
    dt, cfg = sc.build(rd)
    n = dt.n
    kva = cfg.dt.rating_kva * cfg.dt.power_factor
    heavy = np.argsort(rd.total.sum(axis=2).max(axis=1))[-40:]
    worst = max(float(R.baseline_net(dt, rd.dates[i]).max()) for i in heavy) / kva     # calculated, not targeted
    G.update(rd=rd, cfg=cfg, dt=dt, n=n, worst=worst, scenario=sc)
    log(f"{sc.name}: {n} real-meter households on {cfg.dt.rating_kva:.0f} kVA; worst block on the 40 heaviest days "
        f"{worst * 100:.0f}% of rating (calculated) {dt.provenance()}")
    return G


def ev_mask(homes):
    return np.array([d.kind == "ev" for d in flatten(homes)])


def chain(date, mode, every=4, warm_every=12, scale=1.0, ev_share=None, price=None, fc_base=None, overrides=(),
          enrol=None, snapshot=(), cfg=None, dtx=None, warm_days=None, ack=None, supply=None):
    """Run `date` in `mode`, starting from where WARM_DAYS previous real days (same mode, chained) ended, so stores,
    comfort debt and EV charge carried across midnight are in a steady state when the measured day starts.
    Returns (homes, inputs, result); result.state_drift_kwh = energy held in device stores at the end minus start."""
    dt = dtx or G["dt"]
    cfg = cfg or (dtx.cfg if dtx is not None else G["cfg"])
    d = pd.Timestamp(date)
    h, a = dt.day(d, price=price, scale=scale, ev_share=ev_share)
    if mode == "baseline":
        r = run_day(cfg, h, a, "baseline", supply=supply)        # supply: Stage 11B, measured day only (None = original)
        r.state_drift_kwh = 0.0
        return h, a, r
    init = None
    for k in range(warm_days if warm_days is not None else WARM_DAYS, 0, -1):
        p = d - pd.Timedelta(days=k)
        hp, ap = dt.day(p, scale=scale, ev_share=ev_share)
        fcp = dict(base=R.persistence_forecast(dt, p, scale, ev_share), solar=np.zeros(BLOCKS), temp=ap.temp, price=ap.price)
        rp = run_day(cfg, hp, ap, mode, fcp, plan_every=warm_every, enrolled=enrol(hp) if enrol else None, init=init)
        init = end_states(hp, rp)
    fb = fc_base if fc_base is not None else R.persistence_forecast(dt, d, scale, ev_share)
    fc = dict(base=fb, solar=np.zeros(BLOCKS), temp=a.temp, price=a.price)
    r = run_day(cfg, h, a, mode, fc, plan_every=every, overrides=overrides, enrolled=enrol(h) if enrol else None,
                init=init, snapshot_blocks=snapshot, ack=ack(h) if callable(ack) else ack, supply=supply)   # ack: Stage 1 M&V, None = original
    r.state_drift_kwh = float(sum(r.dev_state[i, -1] - r.dev_state[i, 0] for i, dv in enumerate(flatten(h))
                                  if dv.params.get("svc") or dv.kind == "ev"))
    return h, a, r


def day_metrics(cfg, homes, act, r, base=None):
    pf, rk = cfg.dt.power_factor, cfg.dt.rating_kva
    K = np.abs(r.net_kw) / pf / rk
    th = day_cycle(K, act.temp, cfg.dt)
    oi = overload_interruptions(r.net_kw, rk, pf)
    devs = flatten(homes)
    bills = household_bills(cfg, homes, act, devs, r, ref=base)
    return dict(
        peak_kw=float(r.net_kw.max()), peak_time=hhmm(int(r.net_kw.argmax())), kmax=float(K.max()),
        ev_peak_kw=float(r.net_kw[EVENING].max()),
        peak_kwh=float(r.net_kw[PEAK].sum() * DT_H), solar_kwh=float(r.net_kw[SOLAR].sum() * DT_H),
        night_kwh=float(r.net_kw[block_of(22):].sum() * DT_H + r.net_kw[:block_of(1)].sum() * DT_H),
        kwh=float(r.net_kw.sum() * DT_H), cost=float((r.net_kw * act.price).sum() * DT_H),
        hotspot=float(th["hotspot_max"].max()), lol=float(th["loss_of_life_h"]),
        blocks80=int((K > 0.8).sum()), blocks100=int((K > 1.0).sum()),
        interruptions=oi["interruptions"], outage_min=oi["minutes"],
        warm_k_hours=float(r.unmet["ac_kelvin_blocks"] * DT_H), unmet_ev_kwh=float(r.unmet["ev_kwh"]),
        state_drift_kwh=float(getattr(r, "state_drift_kwh", 0.0)),
        bills=bills,
    )


def compare(cfg, homes, act, base, runs: dict):
    """Per-day comparison of each controlled run against the baseline."""
    mb = day_metrics(cfg, homes, act, base)
    out = dict(base={k: v for k, v in mb.items() if k != "bills"})
    flex = [h.idx for h in homes if h.devices]
    rate = tod_rate(cfg)
    for name, r in runs.items():
        m = day_metrics(cfg, homes, act, r, base=base)
        hb, hs = mb["bills"], m["bills"]
        sv = float(sum((np.clip(base.dev_kw[i] - r.dev_kw[i], 0, None) * rate).sum() * DT_H for i in range(len(base.dev_kw))))
        m.update(hh_saving_rs=float((hb - hs).sum()), hh_worse_off=int((hs[flex] > hb[flex] + 0.01).sum()),
                 hh_worse_off_material=int((hs[flex] > hb[flex] + 1.0).sum()),
                 hh_max_shortfall_rs=float(max((hs[flex] - hb[flex]).max(), 0.0)),
                 no_loss_credit_rs=float(np.clip(hs - hb, 0, None).sum()), shifted_value_rs=sv,
                 hh_with_devices=len(flex))
        m.pop("bills")
        out[name] = m
    return out


# ----------------------------------------------------------------------------------------------- data
def stage_data():
    from suryasetu.backtest import backtest
    from suryasetu.realdata import iex_dam, iex_snapshot
    g = setup()
    rd, dt, cfg = g["rd"], g["dt"], g["cfg"]
    P = iex_dam()
    ev, so = P.loc[:, 72:91].mean(axis=1), P.loc[:, 40:63].mean(axis=1)
    sp = ev - so
    yrs = {int(y): dict(days=int((P.index.year == y).sum()), evening=float(ev[P.index.year == y].mean()),
                        solar=float(so[P.index.year == y].mean()), spread_mean=float(sp[P.index.year == y].mean()),
                        days_spread_ge5_pct=float((sp[P.index.year == y] >= 5).mean() * 100),
                        hourly=[float(P[P.index.year == y].mean().iloc[h * 4:h * 4 + 4].mean()) for h in range(24)])
           for y in sorted(set(P.index.year))}
    sd, snap = iex_snapshot()
    # the DT's own year, as an RDSS DT meter would have recorded it (no SuryaSetu)
    year = np.array([R.baseline_net(dt, d) for d in rd.dates])
    kva = cfg.dt.rating_kva * cfg.dt.power_factor
    s = pd.Series(year.reshape(-1), index=pd.date_range("2020-01-01", periods=year.size, freq="15min"))
    w = pd.DataFrame(dict(temp_air=rd.temp.reshape(-1), ghi=rd.irr.reshape(-1) * 1000), index=s.index)
    bt = backtest(s, w)
    log(f"forecast backtest on DT #4417: WAPE {bt['wape_pct']:.1f}%, P10-P90 coverage {bt['p10_p90_coverage_pct']:.0f}%")
    month = rd.dates.month
    prof_s = year[(month >= 4) & (month <= 9)].mean(0)
    prof_w = year[(month <= 2) | (month >= 11)].mean(0)
    pk = year.max(1)
    out = dict(
        provenance=dt.provenance(), homes_on_dt=g["n"], worst_block_pct=g["worst"] * 100,
        cities=rd.summaries, iex=dict(years=yrs, snapshot=dict(date=sd, mcp=snap.tolist(),
                                                               spread=float(snap[72:92].mean() - snap[40:64].mean()))),
        dt_year=dict(daily_peak_kw=pk.tolist(), daily_peak_time=[hhmm(int(x)) for x in year.argmax(1)],
                     dates=[str(d.date()) for d in rd.dates], tmax=rd.temp.max(1).tolist(),
                     summer_profile_kw=prof_s.tolist(), winter_profile_kw=prof_w.tolist(),
                     days_above_80=int((pk > 0.8 * kva).sum()), days_above_90=int((pk > 0.9 * kva).sum()),
                     days_above_100=int((pk > kva).sum()), max_pct=float(pk.max() / kva * 100),
                     peak_hour_hist={int(h): int(c) for h, c in pd.Series(year.argmax(1) // 4).value_counts().sort_index().items()}),
        forecast_backtest=bt,
        knobs=dict(burst_shiftable=R.BURST_SHIFTABLE, ac_store_kwh=R.AC_STORE_KWH, ac_borrow_kwh=R.AC_BORROW_KWH,
                   ac_loss_per_h=0.20, ev_share=R.EV_SHARE, pv_share=R.PV_SHARE, ac_forecast_quantile=R.AC_FC_Q,
                   enrol_ac_kwh_day=R.ENROL_AC_KWH_DAY, enrol_pump_kwh_day=R.ENROL_PUMP_KWH_DAY),
    )
    from suryasetu import gridfeeds as GF
    if GF.available():
        out["grid_india"] = GF.national_summary()
        out["site_priority"] = GF.site_priority()
        out["surya_ghar"] = GF.SURYA_GHAR
    jdump(OUT / "p_data.json", out)
    log("data stage written")
    return out


# ----------------------------------------------------------------------------------------------- demo
def scenario_days(rd):
    """Real days for the stress cases, chosen by rule from the 2020 data."""
    t = pd.Series(rd.temp.max(1), index=rd.dates)
    g = pd.Series(rd.irr.sum(1), index=rd.dates)
    shoulder = t[(t.index.month.isin([3, 4, 10]))]
    mild = (shoulder - 36).abs().idxmin()
    monsoon = g[(g.index.month.isin([7, 8]))].idxmin()
    sun = t[(t.index.month == 6) & (t.index.dayofweek == 6)].idxmax()
    winter = t[t.index.month == 1].idxmin()
    return dict(mild=mild, monsoon=monsoon, weekend=sun, winter=winter)


def stage_demo(quick=False):
    from suryasetu.edge import EdgeGateway
    from suryasetu.fleet import scale_up, subdivision
    from suryasetu.forecast import DTForecaster, pinball
    from suryasetu.messages import household_thread
    g = setup()
    rd, dt, cfg = g["rd"], g["dt"], g["cfg"]
    every = 4 if quick else 1
    day = pd.Timestamp(R.DEMO_DAY)
    price = rd.prices_latest[day.date()]
    homes, actual = dt.day(day, price=price)
    devs = flatten(homes)

    # 1. forecaster on the DT's own 56 real days before the demo day
    hist = R.real_history(dt, day, 56)
    fcst = DTForecaster().fit(hist)
    rs = np.random.default_rng(21)
    temp_fc = actual.temp + rs.normal(0, 0.8, BLOCKS)            # day-ahead weather forecast error
    irr_fc = np.clip(actual.irr * rs.normal(1, 0.05, BLOCKS), 0, 1)
    pred = fcst.predict(temp_fc, irr_fc, float(actual.temp.max()) + 0.5, day.dayofweek >= 5, hist[-1])
    kva = cfg.dt.rating_kva * cfg.dt.power_factor
    risk = {k: v / kva * 100 for k, v in pred["total"].items()}
    rb = int(np.argmax(risk["p50"]))
    log(f"forecast: P50 {risk['p50'][rb]:.0f}% at {hhmm(rb)} (P10 {risk['p10'][rb]:.0f}%, P90 {risk['p90'][rb]:.0f}%)")

    # 2. the day: baseline / SuryaSetu every 15 min / local rules / + shared battery
    pick = lambda kind: [d.home for d in devs if d.kind == kind and d.home != dt.meena]
    meena_kinds = [d.kind for d in devs if d.home == dt.meena]
    overrides = [Override(h, "ac", block_of(22), block_of(23, 15)) for h in pick("ac")[2:6]] + \
                [Override(h, "pump", block_of(21, 30), block_of(22)) for h in pick("pump")[3:5]]
    if "ac" in meena_kinds:
        overrides.append(Override(dt.meena, "ac", block_of(22, 15), block_of(22, 45)))
    fc_base = pred["uncontrolled"]["p50"]
    _, _, base = chain(day, "baseline", price=price)
    _, _, ss = chain(day, "suryasetu", every=every, warm_every=4, price=price, fc_base=fc_base, overrides=overrides,
                     snapshot={0, block_of(12), block_of(21, 30), block_of(22, 15)})
    log(f"demo day SuryaSetu: {BLOCKS // every} re-plans, {ss.solve_s:.0f}s solver")
    _, _, off = chain(day, "offline", price=price, overrides=overrides)
    cfg_b = Config()
    cfg_b.battery.enabled = True
    _, _, ssb = chain(day, "suryasetu", every=max(every, 4), price=price, fc_base=fc_base, overrides=overrides, cfg=cfg_b)
    log("demo runs done")

    # 3. M&V
    mv = verify(cfg, homes, actual, base, ss, devs, deployable_baseline=pred["total"]["p50"])
    mv_off = verify(cfg, homes, actual, base, off, devs)
    mv_bat = verify(cfg_b, homes, actual, base, ssb, devs)
    for m in (mv, mv_off, mv_bat):          # headline on the whole day: the real peak crosses into late night
        m["day_peak_cut_kw"] = m["baseline"]["peak_kw"] - m["suryasetu"]["peak_kw"]
        m["day_peak_cut_pct"] = m["day_peak_cut_kw"] / m["baseline"]["peak_kw"] * 100
    cmp_ = compare(cfg, homes, actual, base, dict(ss=ss, off=off))
    acc = {q: pinball(base.net_kw, pred["total"][q], float(q[1:]) / 100) for q in ("p10", "p50", "p90")}
    cover = float(((base.net_kw >= pred["total"]["p10"]) & (base.net_kw <= pred["total"]["p90"])).mean() * 100)
    wape = float(np.abs(base.net_kw - pred["total"]["p50"]).sum() / base.net_kw.sum() * 100)
    rel_today = {k: overload_interruptions(r.net_kw, cfg.dt.rating_kva, cfg.dt.power_factor)
                 for k, r in (("baseline", base), ("suryasetu", ss), ("offline", off), ("battery", ssb))}

    # 4. load growth on the same real day (every reading x g)
    growth = []
    for gr in ((1.10, 1.20, 1.30) if not quick else (1.20,)):
        hg, ag, bg = chain(day, "baseline", price=price, scale=gr)
        _, _, sg = chain(day, "suryasetu", price=price, scale=gr)
        _, _, og = chain(day, "offline", price=price, scale=gr)
        row = dict(growth_pct=round((gr - 1) * 100), years_at_10pct=round(np.log(gr) / np.log(1.10), 1))
        for name, r in (("baseline", bg), ("suryasetu", sg), ("offline", og)):
            oi = overload_interruptions(r.net_kw, cfg.dt.rating_kva, cfg.dt.power_factor)
            row[name] = dict(peak_kw=float(r.net_kw.max()), loading_pct=float(r.net_kw.max() / kva * 100),
                             interruptions=oi["interruptions"], minutes=oi["minutes"],
                             customer_minutes=oi["minutes"] * len(hg), events=oi["events"],
                             net=[round(x, 1) for x in r.net_kw.tolist()] if abs(gr - 1.2) < 1e-9 else None)
        growth.append(row)
        log(f"growth +{row['growth_pct']}%: {row['baseline']['loading_pct']:.0f}% -> {row['suryasetu']['loading_pct']:.0f}%, "
            f"outage min/home {row['baseline']['minutes']} -> {row['suryasetu']['minutes']}")

    # 5. real-day scenarios
    sd = scenario_days(rd)
    scen = []
    rng9 = np.random.default_rng(9)
    m60 = rng9.random(len(devs)) < 0.6
    for name, date, kw in (("Only 60% of devices enrolled", day, dict(enrol=lambda h: m60, price=price, fc_base=fc_base)),
                           (f"Milder real day ({sd['mild'].strftime('%d %b')})", sd["mild"], {}),
                           (f"Monsoon, least sun ({sd['monsoon'].strftime('%d %b')})", sd["monsoon"], {}),
                           (f"Hottest June Sunday ({sd['weekend'].strftime('%d %b')})", sd["weekend"], {}),
                           (f"Coldest January day ({sd['winter'].strftime('%d %b')})", sd["winter"], {})):
        if quick and "60%" not in name:
            continue
        hs_, as_, bs_ = chain(date, "baseline", price=kw.get("price"))
        _, _, ss_ = chain(date, "suryasetu", **kw)
        c = compare(cfg, hs_, as_, bs_, dict(ss=ss_))
        scen.append(dict(name=name, date=str(pd.Timestamp(date).date()), tmax=float(as_.temp.max()),
                         sun_kwh_m2=float(as_.irr.sum() * DT_H), enrolled_pct=float(m60.mean() * 100) if "60%" in name else 100.0,
                         baseline_peak_kw=c["base"]["peak_kw"], baseline_loading_pct=c["base"]["kmax"] * 100,
                         suryasetu_peak_kw=c["ss"]["peak_kw"], peak_cut_kw=c["base"]["peak_kw"] - c["ss"]["peak_kw"],
                         peak_cut_pct=(1 - c["ss"]["peak_kw"] / c["base"]["peak_kw"]) * 100,
                         evening_kwh_shifted=max(c["base"]["peak_kwh"] - c["ss"]["peak_kwh"], 0),
                         warm_k_hours=c["ss"]["warm_k_hours"], hh_worse_off=c["ss"]["hh_worse_off"],
                         lol_cut_pct=(1 - c["ss"]["lol"] / max(c["base"]["lol"], 1e-9)) * 100))
        log(f"scenario {name}: {scen[-1]['baseline_peak_kw']:.0f} -> {scen[-1]['suryasetu_peak_kw']:.0f} kW")

    # 6. device classes, Meena, fleet, OpenADR, relays
    kinds = ["ac", "pump", "ev"]
    by_kind = lambda r: {k: r.dev_kw[[i for i, d in enumerate(devs) if d.kind == k]].sum(0).tolist() for k in kinds}
    m_idx = [i for i, d in enumerate(devs) if d.home == dt.meena]
    mh = homes[dt.meena]
    meena_dev = []
    for i in m_idx:
        d = devs[i]
        meena_dev.append(dict(
            kind=d.kind, name_key=("svc_" + d.kind) if d.params.get("svc") else d.kind, p_max=d.p_max,
            real_kw=d.params.get("b", d.baseline_kw).tolist(), baseline_kw=base.dev_kw[i].tolist(),
            suryasetu_kw=ss.dev_kw[i].tolist(), ahead_kw=np.clip(ss.dev_kw[i] - base.dev_kw[i], 0, None).tolist(),
            store_kwh=ss.dev_state[i].tolist(), cap=d.params.get("cap"), borrow=d.params.get("borrow", 0.0),
            k_per_kwh=d.params.get("k_per_kwh", 0.0)))
    meter_kw = (actual.base_kw[dt.meena] + sum(np.asarray(x["real_kw"]) for x in meena_dev)).tolist()
    ss_kw = (actual.base_kw[dt.meena] + sum(np.asarray(x["suryasetu_kw"]) for x in meena_dev)).tolist()
    rules = ["AC never more than 1 °C warmer than you set it", "SuryaSetu never switches your AC on",
             "pump / geyser runs earlier, never later"]
    meena = dict(name="Meena", meter=mh.rules["meter"], city=mh.rules["city"], rules=rules, devices=meena_dev,
                 meter_kw=meter_kw, suryasetu_kw=ss_kw, other_kw=actual.base_kw[dt.meena].tolist(),
                 bill_baseline=mv["bills_baseline"][dt.meena], bill_suryasetu=mv["bills_suryasetu"][dt.meena])
    msg_devs = [dict(kind=x["kind"], name_key=x["name_key"], p_max=x["p_max"], suryasetu_kw=np.asarray(x["ahead_kw"]))
                for x in meena_dev if np.asarray(x["ahead_kw"]).sum() > 0.01] or \
               [dict(kind=x["kind"], name_key=x["name_key"], p_max=x["p_max"], suryasetu_kw=np.asarray(x["suryasetu_kw"]))
                for x in meena_dev]
    meena["messages"] = household_thread("Meena", msg_devs, meena["bill_baseline"] - meena["bill_suryasetu"],
                                         ["AC at most 1 °C warmer than set", "pump/geyser never later"],
                                         override_at="22:15")
    fl = subdivision(40, risk["p50"], loading(cfg, ss.net_kw) * 100)
    import shutil
    from suryasetu import gridfeeds as GF
    from suryasetu import ops
    flex = ops.flexibility(homes)
    shutil.rmtree(OUT / "lake", ignore_errors=True)
    lake = ops.meter_to_lake(dt, homes, actual, str(day.date()), OUT / "lake", dt.meena, ss.dev_kw, devs)
    grid = {}
    if GF.available():
        grid = dict(stress_event=GF.is_stress_date(day.month, day.day),
                    co2_avoided_t=GF.co2_avoided_t(base.net_kw, ss.net_kw, day.month, day.day),
                    intensity=GF.intensity_for(day.month, day.day).round(4).tolist(),
                    source="Grid-India generation mix, same calendar date 2026")
    lineman = ops.lineman_orders(cfg.dt.dt_id, float(risk["p50"][rb]), hhmm(rb), base.net_kw, ss.net_kw, kva,
                                 lake["summary"], [dict(home=o.home, kind=o.kind, start=hhmm(o.start), end=hhmm(o.end)) for o in overrides])
    log(f"ops: {lake['summary']['read']} meters read over DLMS, {lake['summary']['usable']} usable; {len(lineman)} work orders")
    gw = EdgeGateway("dt4417", connect=False)
    # relays are wired in parallel with the household's own switch, so a schedule only carries the PRE-RUN share
    sched = {f"meena-{devs[i].kind}": json.loads(gw.publish_schedule(
        f"meena-{devs[i].kind}", str(day.date()), np.clip(ss.dev_kw[i] - base.dev_kw[i], 0, None), devs[i].p_max)) for i in m_idx}
    (OUT / "relay_schedules_meena.json").write_text(json.dumps(sched, indent=1), encoding="utf-8")
    from suryasetu.ocpp import charging_profiles
    (OUT / "ocpp_profiles.json").write_text(json.dumps(charging_profiles(devs, ss, str(day.date())), indent=1), encoding="utf-8")
    with open(OUT / "dt4417_profiles.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["block", "time", "price_rs_kwh", "ambient_c", "forecast_p10_kw", "forecast_p50_kw", "forecast_p90_kw",
                    "baseline_kw", "suryasetu_kw", "offline_rules_kw", "suryasetu_battery_kw"])
        for b in range(BLOCKS):
            w.writerow([b, hhmm(b), round(actual.price[b], 2), round(actual.temp[b], 1),
                        *(round(pred["total"][q][b], 1) for q in ("p10", "p50", "p90")),
                        round(base.net_kw[b], 1), round(ss.net_kw[b], 1), round(off.net_kw[b], 1), round(ssb.net_kw[b], 1)])

    def strip(m):
        return {k: v for k, v in m.items() if k not in ("bills_baseline", "bills_suryasetu")}

    per_dt = dict(peak_reduction_kw=mv["day_peak_cut_kw"], evening_kwh_shifted=mv["evening_kwh_shifted"])
    counts = {k: sum(1 for d in devs if d.kind == k) for k in kinds}
    res = dict(
        meta=dict(dt=cfg.dt.dt_id, rating_kva=cfg.dt.rating_kva, pf=cfg.dt.power_factor, homes=len(homes),
                  devices=counts, date=day.strftime("%d %b %Y"), date_iso=str(day.date()),
                  weather=dict(tmax=float(actual.temp.max()), tmin=float(actual.temp.min())),
                  price_source=f"IEX DAM {R.PRICE_YEAR_DEMO}, {day.strftime('%d %b')} (real)",
                  inputs=f"Real: {len(homes)} homes' smart meters (CEEW, {day.strftime('%d %b %Y')}), NASA POWER weather, "
                         f"IEX DAM {R.PRICE_YEAR_DEMO} prices. Modelled: EV charging ({counts['ev']} homes), rooftop PV.",
                  real_inputs=True, replan_minutes=15 * every, generated=time.strftime("%Y-%m-%d %H:%M"),
                  rooftop_homes=sum(1 for h in homes if h.rooftop_kwp > 0), provenance=dt.provenance()),
        time=[hhmm(b) for b in range(BLOCKS)], price=actual.price.tolist(), temp=actual.temp.tolist(),
        forecast=dict(total={k: v.tolist() for k, v in pred["total"].items()}, risk_block=rb, risk_time=hhmm(rb),
                      risk_pct=float(risk["p50"][rb]), risk_p10=float(risk["p10"][rb]), risk_p90=float(risk["p90"][rb]),
                      pinball=acc, p10_p90_coverage_pct=cover, wape_pct=wape, trained_days=len(hist),
                      trained_on=f"DT #4417's own real history, {hist[0]['date']} to {hist[-1]['date']}"),
        net=dict(baseline=base.net_kw.tolist(), suryasetu=ss.net_kw.tolist(), offline=off.net_kw.tolist(),
                 battery=ssb.net_kw.tolist()),
        battery_kw=ssb.battery_kw.tolist() if ssb.battery_kw is not None else None,
        by_kind=dict(baseline=by_kind(base), suryasetu=by_kind(ss)),
        uncontrolled_kw=(actual.base_kw.sum(0) - actual.solar_kw.sum(0)).tolist(),
        plans=[dict(block=b, time=hhmm(b), net=n.tolist()) for b, n, _ in ss.plans],
        overrides=[dict(home=o.home, kind=o.kind, start=hhmm(o.start), end=hhmm(o.end)) for o in overrides],
        mv=strip(mv), mv_offline=strip(mv_off), mv_battery=strip(mv_bat), day=cmp_,
        scale=scale_up(per_dt, ef=cfg.grid_ef_t_per_mwh, spread=cfg.tariff.conservative_spread_rs),
        meena=meena, fleet=fl, fleet_flex_mw=sum(r["relief_kw"] for r in fl) / 1000,
        scenarios=scen, reliability=dict(today=rel_today, growth=growth),
        economics=dict(hardware_rs=cfg.hardware_rs, software_rs_yr=cfg.software_rs_yr, days=cfg.days_per_year),
        flexibility=flex, lake=lake, grid=grid, lineman=lineman,
    )
    jdump(OUT / "p_demo.json", res)
    from suryasetu.api import write_openapi
    write_openapi(OUT / "openapi.json")
    write_openadr(res)
    b_, s_ = mv["baseline"], mv["suryasetu"]
    log(f"DEMO {day.date()}: peak {b_['peak_kw']:.0f} kW ({b_['peak_loading_pct']:.0f}%) at {b_['peak_time']} -> "
        f"{s_['peak_kw']:.0f} kW ({s_['peak_loading_pct']:.0f}%) = -{mv['day_peak_cut_kw']:.0f} kW; offline -{mv_off['day_peak_cut_kw']:.0f}; "
        f"battery -{mv_bat['day_peak_cut_kw']:.0f}; hh worse off {mv['households_worse_off']}; LoL -{mv['loss_of_life_reduction_pct']:.0f}%")
    return res


def write_openadr(res=None):
    """OpenADR 2.0b messages for the demo night: the DISCOM's LOAD_DISPATCH event over the late-night peak
    (22:00-24:00), SuryaSetu's delivered-kW report, and the sub-division's flexibility registration."""
    from suryasetu.openadr import distribute_event, register_flex, update_report
    res = res or json.loads((OUT / "p_demo.json").read_text(encoding="utf-8"))
    base, ss = np.array(res["net"]["baseline"]), np.array(res["net"]["suryasetu"])
    d = pd.Timestamp(res["meta"]["date_iso"])
    start = d.to_pydatetime().replace(year=2026, hour=22, minute=0)
    win = slice(block_of(22), BLOCKS)
    target = np.full(win.stop - win.start, res["mv"]["day_peak_cut_kw"])
    (OUT / "openadr_distribute_event.xml").write_text(distribute_event("SURYASETU-VEN-01", "DT4417", start, -target), encoding="utf-8")
    (OUT / "openadr_update_report.xml").write_text(update_report("SURYASETU-VEN-01", "DT4417", start, (base - ss)[win]), encoding="utf-8")
    reg = [("DT4417", float(np.max(base - ss)))]
    pp = OUT / "p_pilot.json"
    if pp.exists():                                    # only transformers that were really run (red-team M8)
        for x in json.loads(pp.read_text(encoding="utf-8"))["dts"]:
            reg.append((x["mRID"], float(np.max(np.array(x["demo_base_net"]) - np.array(x["demo_ss_net"])))))
    (OUT / "openadr_register_flex.xml").write_text(register_flex("SURYASETU-VEN-01", reg, start), encoding="utf-8")


# ----------------------------------------------------------------------------------------------- annual
def _annual_day(date):
    cfg = G["cfg"]
    h, a, base = chain(date, "baseline")
    _, _, ss = chain(date, "suryasetu", every=G["every"])
    _, _, off = chain(date, "offline")
    _, _, evo = chain(date, "suryasetu", every=G["every"], enrol=ev_mask)
    out = compare(cfg, h, a, base, dict(ss=ss, off=off, evonly=evo))
    d = pd.Timestamp(date)
    from suryasetu import gridfeeds as GF
    if GF.available():
        out["co2_t"] = GF.co2_avoided_t(base.net_kw, ss.net_kw, d.month, d.day)
        out["stress_event"] = GF.is_stress_date(d.month, d.day, G.get("stress"))
        out["event_relief_kw"] = float((base.net_kw - ss.net_kw)[72:96].mean())
    out.update(date=str(d.date()), tmax=float(a.temp.max()), weekend=bool(d.dayofweek >= 5),
               series=dict(base=base.net_kw.round(2).tolist(), ss=ss.net_kw.round(2).tolist()))
    return out


def _bootstrap_ci(x, n=2000, seed=1):
    r = np.random.default_rng(seed)
    v = np.asarray(x, float)
    bs = [r.choice(v, len(v)).mean() for _ in range(n)]
    return float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def aggregate(rows, cfg: Config):
    df = pd.DataFrame([{"date": r["date"], "tmax": r["tmax"],
                        **{f"{k}_{m}": v for k in ("base", "ss", "off", "evonly") for m, v in r[k].items()
                           if not isinstance(v, (list, dict, str))}} for r in rows])
    n, yr = len(df), 365 / len(df)
    cut = df.base_peak_kw - df.ss_peak_kw
    shifted = (df.base_peak_kwh - df.ss_peak_kwh).clip(lower=0)
    into_solar = (df.ss_solar_kwh - df.base_solar_kwh).clip(lower=0)
    saving = df.base_cost - df.ss_cost
    summer = pd.to_datetime(df.date).dt.month.between(4, 9)
    top = df.base_peak_kw >= df.base_peak_kw.quantile(0.8)
    agg = dict(
        days=n, months_covered=int(pd.to_datetime(df.date).dt.month.nunique()),
        peak_cut_kw_mean=float(cut.mean()), peak_cut_pct_mean=float((cut / df.base_peak_kw).mean() * 100),
        peak_cut_kw_summer=float(cut[summer].mean()), peak_cut_pct_summer=float((cut / df.base_peak_kw)[summer].mean() * 100),
        peak_cut_kw_winter=float(cut[~summer].mean()),
        peak_cut_kw_top20=float(cut[top].mean()), peak_cut_pct_top20=float((cut / df.base_peak_kw)[top].mean() * 100),
        evening_peak_cut_kw_mean=float((df.base_ev_peak_kw - df.ss_ev_peak_kw).mean()),
        shifted_kwh_day_mean=float(shifted.mean()), into_solar_kwh_day_mean=float(into_solar.mean()),
        saving_iex_rs_yr=float(saving.mean() * 365), saving_iex_rs_300d=float(saving.mean() * 300),
        saving_5spread_rs_yr=float(shifted.mean() * cfg.tariff.conservative_spread_rs * 365),
        saving_5spread_rs_300d=float(shifted.mean() * cfg.tariff.conservative_spread_rs * 300),
        household_saving_rs_yr_total=float(df.ss_hh_saving_rs.mean() * 365),
        household_saving_pct_of_shifted=float(df.ss_hh_saving_rs.sum() / max(df.ss_shifted_value_rs.sum(), 1e-9) * 100),
        hh_worse_off_mean=float(df.ss_hh_worse_off.mean()), hh_worse_off_max=int(df.ss_hh_worse_off.max()),
        hh_worse_off_material_mean=float(df.ss_hh_worse_off_material.mean()),
        hh_max_shortfall_rs=float(df.ss_hh_max_shortfall_rs.max()),
        evonly_hh_saving_rs_yr=float(df.evonly_hh_saving_rs.mean() * 365),
        evonly_no_loss_credit_rs_yr=float(df.evonly_no_loss_credit_rs.mean() * 365),
        peak_cut_pct_ratio_of_means=float(cut.mean() / df.base_peak_kw.mean() * 100),
        heavy_days=int((df.base_peak_kw >= 150).sum()),
        peak_cut_pct_heavy_days=float((cut / df.base_peak_kw)[df.base_peak_kw >= 150].mean() * 100) if (df.base_peak_kw >= 150).any() else None,
        saving_iex_rs_yr_ci95=[float(v * 365) for v in _bootstrap_ci(saving)],
        state_drift_kwh_day_mean=float(df.ss_state_drift_kwh.mean()),
        evonly_hh_worse_off_material_mean=float(df.evonly_hh_worse_off_material.mean()),
        hh_with_devices=int(df.ss_hh_with_devices.iloc[0]), no_loss_credit_rs_yr=float(df.ss_no_loss_credit_rs.mean() * 365),
        discom_net_after_tod_rs_yr=float((saving - df.ss_hh_saving_rs - df.ss_no_loss_credit_rs).mean() * 365),
        extra_kwh_pct=float((df.ss_kwh.sum() / df.base_kwh.sum() - 1) * 100),
        lol_base_h_yr=float(df.base_lol.sum() * yr), lol_ss_h_yr=float(df.ss_lol.sum() * yr),
        hotspot_max_base=float(df.base_hotspot.max()), hotspot_max_ss=float(df.ss_hotspot.max()),
        hours80_base_yr=float(df.base_blocks80.sum() * yr / 4), hours80_ss_yr=float(df.ss_blocks80.sum() * yr / 4),
        hours100_base_yr=float(df.base_blocks100.sum() * yr / 4), hours100_ss_yr=float(df.ss_blocks100.sum() * yr / 4),
        interruptions_base_yr=float(df.base_interruptions.sum() * yr), interruptions_ss_yr=float(df.ss_interruptions.sum() * yr),
        outage_min_base_yr=float(df.base_outage_min.sum() * yr), outage_min_ss_yr=float(df.ss_outage_min.sum() * yr),
        outage_min_off_yr=float(df.off_outage_min.sum() * yr),
        max_loading_base_pct=float(df.base_kmax.max() * 100), max_loading_ss_pct=float(df.ss_kmax.max() * 100),
        max_loading_off_pct=float(df.off_kmax.max() * 100), max_loading_evonly_pct=float(df.evonly_kmax.max() * 100),
        warm_k_hours_all_ac_yr=float(df.ss_warm_k_hours.sum() * yr),          # total over every AC, not per AC
        unmet_ev_kwh=float(df.ss_unmet_ev_kwh.sum()),
        offline_peak_cut_kw_mean=float((df.base_peak_kw - df.off_peak_kw).mean()),
        offline_saving_iex_rs_yr=float((df.base_cost - df.off_cost).mean() * 365),
        evonly_peak_cut_kw_mean=float((df.base_peak_kw - df.evonly_peak_kw).mean()),
        evonly_peak_cut_kw_top20=float((df.base_peak_kw - df.evonly_peak_kw)[top].mean()),
        evonly_saving_iex_rs_yr=float((df.base_cost - df.evonly_cost).mean() * 365),
        evonly_lol_h_yr=float(df.evonly_lol.sum() * yr), evonly_hours80_yr=float(df.evonly_blocks80.sum() * yr / 4),
    )
    agg["failure_min_base_yr"] = failure_minutes(agg["lol_base_h_yr"], agg["lol_base_h_yr"])
    agg["failure_min_ss_yr"] = failure_minutes(agg["lol_ss_h_yr"], agg["lol_base_h_yr"])
    agg["saidi_base"] = agg["outage_min_base_yr"] + agg["failure_min_base_yr"]
    agg["saidi_ss"] = agg["outage_min_ss_yr"] + agg["failure_min_ss_yr"]
    agg["lol_cut_pct"] = (1 - agg["lol_ss_h_yr"] / max(agg["lol_base_h_yr"], 1e-9)) * 100
    hw, sw = cfg.hardware_rs, cfg.software_rs_yr
    agg["payback_months_5spread_300d"] = hw / max(agg["saving_5spread_rs_300d"] - sw, 1) * 12
    agg["payback_months_iex_365d"] = hw / max(agg["saving_iex_rs_yr"] - sw, 1) * 12
    n_dt = 100_000
    agg["scale_1lakh"] = dict(
        evening_flex_gw=agg["peak_cut_kw_mean"] * n_dt / 1e6, evening_flex_gw_summer=agg["peak_cut_kw_summer"] * n_dt / 1e6,
        solar_twh_yr=agg["into_solar_kwh_day_mean"] * 365 * n_dt / 1e9,
        shifted_twh_yr=agg["shifted_kwh_day_mean"] * 365 * n_dt / 1e9,
        discom_saving_cr_yr_5spread=agg["saving_5spread_rs_yr"] * n_dt / 1e7,
        discom_saving_cr_yr_iex=agg["saving_iex_rs_yr"] * n_dt / 1e7,
        co2_mt_yr_upper=agg["shifted_kwh_day_mean"] * 365 * n_dt / 1e3 * cfg.grid_ef_t_per_mwh / 1e6)
    monthly = df.assign(m=pd.to_datetime(df.date).dt.month, cut=cut, shifted=shifted).groupby("m").agg(
        cut_kw=("cut", "mean"), shifted=("shifted", "mean"), base_peak=("base_peak_kw", "mean"),
        ss_peak=("ss_peak_kw", "mean"), tmax=("tmax", "mean")).round(2)
    return agg, {int(k): v for k, v in monthly.to_dict(orient="index").items()}


def stage_annual(quick=False):
    from suryasetu.economics import dt_economics, kit_cost
    g = setup()
    cfg, dt = g["cfg"], g["dt"]
    G["every"] = 8 if quick else 4
    from suryasetu import gridfeeds as GF
    if GF.available():
        G["stress"] = GF.stress_days()
    days = pd.date_range("2020-01-03", "2020-12-31", freq="14D" if quick else "7D")
    rows = []
    with mp.get_context("fork").Pool(2) as pool:
        for r in pool.imap(_annual_day, [str(d.date()) for d in days]):
            rows.append(r)
            log(f"annual {r['date']} Tmax {r['tmax']:.0f}: peak {r['base']['peak_kw']:.0f} -> {r['ss']['peak_kw']:.0f} kW "
                f"(EV-only {r['evonly']['peak_kw']:.0f}, rules {r['off']['peak_kw']:.0f})")
    rows.sort(key=lambda r: r["date"])
    agg, monthly = aggregate(rows, cfg)
    pv = dt.provenance()
    relief = (agg["max_loading_base_pct"] - agg["max_loading_ss_pct"]) / 100 * cfg.dt.rating_kva * cfg.dt.power_factor
    full = kit_cost(pv["ev_homes"], pv["ac_controllers"], pv["pump_relays"])
    evk = kit_cost(pv["ev_homes"], 0, 0)
    econ = dict(
        full_kit=dt_economics(agg["saving_iex_rs_yr"], full, agg["hours100_base_yr"], agg["max_loading_ss_pct"], relief,
                              tod_loss_rs_yr=agg["household_saving_rs_yr_total"], credit_rs_yr=agg["no_loss_credit_rs_yr"]),
        ev_only_kit=dt_economics(agg["evonly_saving_iex_rs_yr"], evk, agg["hours100_base_yr"], agg["max_loading_evonly_pct"],
                                 (agg["max_loading_base_pct"] - agg["max_loading_evonly_pct"]) / 100 * 200,
                                 tod_loss_rs_yr=agg["evonly_hh_saving_rs_yr"], credit_rs_yr=agg["evonly_no_loss_credit_rs_yr"]))
    res = dict(meta=dict(generated=time.strftime("%Y-%m-%d %H:%M"), replan_minutes=15 * G["every"], days_sampled=len(rows),
                         homes=g["n"], provenance=pv,
                         inputs="Real: CEEW smart meters (2020, every day of the sample), NASA POWER weather; IEX DAM "
                                f"{R.PRICE_YEAR_ANNUAL} prices for the same calendar date. Modelled: EVs, rooftop PV. "
                                "Planning forecast: the DT's previous 7 days (no ML)."),
               annual=agg, monthly=monthly, economics=econ,
               days=[{k: v for k, v in r.items() if k != "series"} for r in rows],
               series={r["date"]: r["series"] for r in rows})
    if rows and "co2_t" in rows[0]:
        ev_rows = [r for r in rows if r["stress_event"]]
        res["annual"]["co2_t_yr_grid_mix"] = float(np.mean([r["co2_t"] for r in rows]) * 365)
        res["annual"]["co2_mt_1lakh_grid_mix"] = res["annual"]["co2_t_yr_grid_mix"] * 1e5 / 1e6
        res["annual"]["stress_days_sampled"] = len(ev_rows)
        res["annual"]["stress_day_relief_kw"] = float(np.mean([r["event_relief_kw"] for r in ev_rows])) if ev_rows else None
    jdump(OUT / "p_annual.json", res)
    log(f"ANNUAL: peak cut {agg['peak_cut_kw_mean']:.1f} kW mean ({agg['peak_cut_pct_mean']:.0f}%), top-20% days "
        f"{agg['peak_cut_kw_top20']:.1f} kW; into solar {agg['into_solar_kwh_day_mean']:.0f} kWh/d; IEX saving Rs "
        f"{agg['saving_iex_rs_yr'] / 1e5:.2f} L/yr; LoL -{agg['lol_cut_pct']:.0f}%; EV-only cut {agg['evonly_peak_cut_kw_mean']:.1f} kW")
    return res


# ----------------------------------------------------------------------------------------------- EV hosting
EV_VARIANTS = {  # red-team C1/C2: how much of the result rests on the modelled EVs
    "mixed": dict(stochastic=True, e3w=0.25, label="e-2W + 25% e-rickshaw, day-to-day variation hidden from the planner"),
    "2w_only": dict(stochastic=True, e3w=0.0, label="e-2W only (1.2 kW chargers), variation hidden"),
    "deterministic": dict(stochastic=False, e3w=0.25, label="same mix, every EV identical every day (old model, optimistic)"),
}


def _ev_case(arg):
    date, share, var = arg
    v = EV_VARIANTS[var]
    R.EV_STOCHASTIC, R.EV_E3W_SHARE = v["stochastic"], v["e3w"]
    try:
        cfg = G["cfg"]
        h, a, base = chain(date, "baseline", ev_share=share)
        _, _, ss = chain(date, "suryasetu", ev_share=share, every=G["every"])
        c = compare(cfg, h, a, base, dict(ss=ss))
    finally:
        R.EV_STOCHASTIC, R.EV_E3W_SHARE = True, 0.25
    return dict(date=date, share=share, variant=var, n_ev=int(round(share * G["n"])), base_peak_kw=c["base"]["peak_kw"],
                ss_peak_kw=c["ss"]["peak_kw"], base_kmax=c["base"]["kmax"], ss_kmax=c["ss"]["kmax"],
                base_outage=c["base"]["outage_min"], ss_outage=c["ss"]["outage_min"],
                saving_rs=c["base"]["cost"] - c["ss"]["cost"])


def stage_ev(quick=False):
    g = setup()
    rd, dt, cfg = g["rd"], g["dt"], g["cfg"]
    G["every"] = 8 if quick else 4
    pk = pd.Series([R.baseline_net(dt, d).max() for d in rd.dates], index=rd.dates)
    heavy = [str(d.date()) for d in pk.nlargest(4 if quick else 6).index]
    shares = (0.0, 0.05, 0.15, 0.30, 0.45) if not quick else (0.0, 0.15)
    cases = [(d, s, "mixed") for s in shares for d in heavy] + \
            [(d, 0.15, v) for v in ("2w_only", "deterministic") for d in heavy]
    with mp.get_context("fork").Pool(2) as pool:
        rows = list(pool.imap(_ev_case, cases))
    out = []
    for var, s in [("mixed", s) for s in shares] + [("2w_only", 0.15), ("deterministic", 0.15)]:
        r = [x for x in rows if x["share"] == s and x["variant"] == var]
        out.append(dict(share=s, variant=var, label=EV_VARIANTS[var]["label"], n_ev=r[0]["n_ev"],
                        base_max_pct=max(x["base_kmax"] for x in r) * 100, ss_max_pct=max(x["ss_kmax"] for x in r) * 100,
                        base_peak_kw_mean=float(np.mean([x["base_peak_kw"] for x in r])),
                        ss_peak_kw_mean=float(np.mean([x["ss_peak_kw"] for x in r])),
                        peak_cut_kw_mean=float(np.mean([x["base_peak_kw"] - x["ss_peak_kw"] for x in r])),
                        saving_rs_day_mean=float(np.mean([x["saving_rs"] for x in r])),
                        base_outage_min=float(np.mean([x["base_outage"] for x in r])),
                        ss_outage_min=float(np.mean([x["ss_outage"] for x in r]))))
        log(f"EV {int(s * 100)}% {var} ({out[-1]['n_ev']} EVs): worst {out[-1]['base_max_pct']:.0f}% -> "
            f"{out[-1]['ss_max_pct']:.0f}%, mean cut {out[-1]['peak_cut_kw_mean']:.1f} kW")
    jdump(OUT / "p_ev.json", dict(days=heavy, sweep=[x for x in out if x["variant"] == "mixed"], variants=out, rows=rows,
                                  note="The heaviest real days of 2020; EV homes nested (each share contains the smaller). "
                                       "EVs are MODELLED: the 84 real meters (2020) contain no EV charging."))


# ----------------------------------------------------------------------------------------------- pilot cluster
PILOT = [  # name, rating kVA, EV share, (unused: old target loading), resample seed, feeder
    ("DT #4402", 100, 0.10, 0.92, 11, "Feeder F-3"), ("DT #4405", 160, 0.05, 0.85, 12, "Feeder F-3"),
    ("DT #4409", 160, 0.20, 1.05, 13, "Feeder F-7"), ("DT #4411", 200, 0.15, 0.95, 14, "Feeder F-7"),
    ("DT #4420", 250, 0.25, 1.10, 15, "Feeder F-2"), ("DT #4423", 250, 0.10, 0.90, 16, "Feeder F-2"),
    ("DT #4431", 315, 0.20, 1.00, 17, "Feeder F-5"), ("DT #4436", 315, 0.30, 1.15, 18, "Feeder F-5"),
    ("DT #4440", 400, 0.15, 0.95, 19, "Feeder F-3"), ("DT #4444", 400, 0.10, 0.88, 20, "Feeder F-7"),
]


def _pilot_dt(spec):
    """Red-team C3: each pilot DT carries the SAME homes per kVA as DT #4417 (not sized to hit a target loading),
    so whether it overloads comes from its real homes and its EV share, not from our choice."""
    name, kva, evs, _target, seed, feeder = spec
    cfg = Config()
    cfg.dt.dt_id, cfg.dt.rating_kva = name, float(kva)
    n = int(round(kva * G["n"] / 250.0))
    dt = R.build(G["rd"], cfg, n, seed=seed, ev_share=evs)
    return dt, cfg, n


def _pilot_case(arg):
    k, date, kind = arg
    dt, cfg, n = G["pilot_dts"][k]
    h, a, base = chain(date, "baseline", dtx=dt)
    _, _, ss = chain(date, "suryasetu", every=8, warm_every=8, dtx=dt)
    c = compare(cfg, h, a, base, dict(ss=ss))
    from suryasetu.ops import flexibility
    out = dict(k=k, date=str(pd.Timestamp(date).date()), kind=kind, base_peak=c["base"]["peak_kw"], ss_peak=c["ss"]["peak_kw"],
               base_kmax=c["base"]["kmax"], ss_kmax=c["ss"]["kmax"], saving=c["base"]["cost"] - c["ss"]["cost"],
               base_lol=c["base"]["lol"], ss_lol=c["ss"]["lol"], hh_saving=c["ss"]["hh_saving_rs"],
               base_outage=c["base"]["outage_min"], ss_outage=c["ss"]["outage_min"])
    if kind == "demo":
        out.update(base_net=base.net_kw.round(2).tolist(), ss_net=ss.net_kw.round(2).tolist(), flex=flexibility(h))
    return out


def stage_pilot(quick=False):
    """The deck's pilot: 10 transformers on one sub-division, every home a real meter, different ratings and EV shares.
    Each DT: the demo night, its own heaviest real day, and one real day a month."""
    from suryasetu.economics import KIT, kit_cost
    from suryasetu.ops import lineman_orders
    g = setup()
    specs = PILOT[:4] if quick else PILOT
    G["pilot_dts"] = [_pilot_dt(sp) for sp in specs]
    for (dt, cfg, n), sp in zip(G["pilot_dts"], specs):
        log(f"pilot {sp[0]}: {sp[1]} kVA, {n} real homes, EV {int(sp[2] * 100)}%")
    months = [pd.Timestamp(2020, m, 15) for m in range(1, 13)]
    cases = []
    for k, (dt, cfg, n) in enumerate(G["pilot_dts"]):
        heavy = pd.Series([R.baseline_net(dt, d).max() for d in g["rd"].dates], index=g["rd"].dates).idxmax()
        cases += [(k, R.DEMO_DAY, "demo"), (k, heavy, "worst")] + [(k, m, "month") for m in (months[::3] if quick else months)]
    with mp.get_context("fork").Pool(2) as pool:
        rows = list(pool.imap(_pilot_case, cases))
    dts, agg_b, agg_s = [], np.zeros(BLOCKS), np.zeros(BLOCKS)
    for k, ((dt, cfg, n), sp) in enumerate(zip(G["pilot_dts"], specs)):
        r = [x for x in rows if x["k"] == k]
        demo = next(x for x in r if x["kind"] == "demo")
        worst = next(x for x in r if x["kind"] == "worst")
        mon = [x for x in r if x["kind"] == "month"]
        agg_b += np.array(demo["base_net"])
        agg_s += np.array(demo["ss_net"])
        pv = dt.provenance()
        kit = kit_cost(pv["ev_homes"], 0, 0)
        save_yr = float(np.mean([x["saving"] for x in mon]) * 365)
        dts.append(dict(mRID=sp[0].replace(" ", "").replace("#", ""), name=sp[0], feeder=sp[5], rating_kva=sp[1], ev_share=sp[2],
                        homes=n, devices=dict(ev=pv["ev_homes"], ac=pv["ac_controllers"], pump=pv["pump_relays"]),
                        demo_base_pct=demo["base_kmax"] * 100, demo_ss_pct=demo["ss_kmax"] * 100,
                        base_max_pct=worst["base_kmax"] * 100, ss_max_pct=worst["ss_kmax"] * 100, worst_date=worst["date"],
                        peak_cut_kw=float(np.mean([x["base_peak"] - x["ss_peak"] for x in mon])),
                        saving_rs_yr=save_yr, lol_cut_pct=(1 - sum(x["ss_lol"] for x in mon) / max(sum(x["base_lol"] for x in mon), 1e-9)) * 100,
                        outage_min_worst=[worst["base_outage"], worst["ss_outage"]], ev_kit_rs=kit["capex_rs"],
                        flex=demo["flex"], flex_down_kw=demo["flex"]["total"], demo_base_net=demo["base_net"], demo_ss_net=demo["ss_net"]))
        log(f"pilot {sp[0]}: worst {dts[-1]['base_max_pct']:.0f}% -> {dts[-1]['ss_max_pct']:.0f}%, cut {dts[-1]['peak_cut_kw']:.0f} kW, Rs {save_yr / 1e5:.2f} L/yr")
    tot = dict(dts=len(dts), homes=sum(d["homes"] for d in dts), evs=sum(d["devices"]["ev"] for d in dts),
               rating_mva=sum(d["rating_kva"] for d in dts) / 1000,
               ev_kit_rs=sum(d["ev_kit_rs"] for d in dts), saving_rs_yr=sum(d["saving_rs_yr"] for d in dts),
               peak_cut_kw=sum(d["peak_cut_kw"] for d in dts),
               overloaded_without=sum(d["base_max_pct"] > 100 for d in dts), overloaded_with=sum(d["ss_max_pct"] > 100 for d in dts),
               demo_night_relief_kw=float((agg_b - agg_s)[72:96].max()), demo_night_base_peak_kw=float(agg_b.max()),
               demo_night_ss_peak_kw=float(agg_s.max()), agg_base=agg_b.round(1).tolist(), agg_ss=agg_s.round(1).tolist())
    orders = lineman_orders("DT #4417", 0, "-", np.zeros(1), np.zeros(1), 1, dict(gaps=0), [],
                            pilot=[dict(mRID=d["name"], feeder=d["feeder"], base_max_pct=d["base_max_pct"], ss_max_pct=d["ss_max_pct"]) for d in dts])
    orders = [o for o in orders if o["source"] == "pilot cluster run"]
    jdump(OUT / "p_pilot.json", dict(dts=dts, total=tot, lineman=orders, months=[str(m.date()) for m in months],
                                     note="Every home on every DT is a real CEEW meter reading (resampled with a different seed per DT); "
                                          "EVs and rooftop PV modelled. Savings: real IEX 2024 prices, 12 real days (15th of each month) x 365/12."))
    log(f"PILOT: {tot['dts']} DTs, {tot['homes']} homes, {tot['evs']} EVs; overloaded {tot['overloaded_without']} -> {tot['overloaded_with']}; "
        f"Rs {tot['saving_rs_yr'] / 1e5:.1f} L/yr on Rs {tot['ev_kit_rs'] / 1e5:.1f} L of EV kit")
    write_openadr()


# ----------------------------------------------------------------------------------------------- what-if explorer
def _explore_case(arg):
    share, date, mode = arg
    cfg = G["cfg"]
    h, a, base = chain(date, "baseline", ev_share=share)
    enrol = ev_mask if mode == "evonly" else None
    _, _, ss = chain(date, "suryasetu", every=8, warm_every=8, ev_share=share, enrol=enrol)
    c = compare(cfg, h, a, base, dict(ss=ss))
    return dict(share=share, date=str(pd.Timestamp(date).date()), mode=mode, base_peak=c["base"]["peak_kw"], ss_peak=c["ss"]["peak_kw"],
                saving=c["base"]["cost"] - c["ss"]["cost"], base_kmax=c["base"]["kmax"], ss_kmax=c["ss"]["kmax"],
                base_lol=c["base"]["lol"], ss_lol=c["ss"]["lol"], hh=c["ss"]["hh_saving_rs"])


def stage_explorer(quick=False):
    """Investor what-if on DT #4417: as more of its homes buy EVs, what does each kit save and how fast does it pay back?"""
    from suryasetu.economics import dt_economics, kit_cost
    g = setup()
    shares = (0.0, 0.15, 0.30, 0.45) if not quick else (0.15, 0.30)
    months = [pd.Timestamp(2020, m, 15) for m in range(1, 13)]
    cases = [(s, m, md) for s in shares for m in (months[::3] if quick else months) for md in ("full", "evonly") if not (s == 0 and md == "evonly")]
    with mp.get_context("fork").Pool(2) as pool:
        rows = list(pool.imap(_explore_case, cases))
    pv = g["dt"].provenance()
    out = []
    for s in shares:
        n_ev = int(round(s * g["n"]))
        for md in ("full", "evonly"):
            r = [x for x in rows if x["share"] == s and x["mode"] == md]
            if not r:
                continue
            save = float(np.mean([x["saving"] for x in r]) * 365)
            kit = kit_cost(n_ev, pv["ac_controllers"], pv["pump_relays"]) if md == "full" else kit_cost(n_ev, 0, 0)
            e = dt_economics(save, kit, 0, 0, 0, tod_loss_rs_yr=float(np.mean([x["hh"] for x in r]) * 365))
            out.append(dict(share=s, n_ev=n_ev, mode=md, peak_cut_kw=float(np.mean([x["base_peak"] - x["ss_peak"] for x in r])),
                            saving_rs_yr=save, kit_rs=kit["capex_rs"], payback_months=e["payback_months_bottom_up"],
                            discom_net_rs_yr=e["discom_net_rs_yr"], hh_rs_yr=float(np.mean([x["hh"] for x in r]) * 365),
                            lol_cut_pct=(1 - sum(x["ss_lol"] for x in r) / max(sum(x["base_lol"] for x in r), 1e-9)) * 100))
            log(f"explorer EV {int(s * 100)}% {md}: cut {out[-1]['peak_cut_kw']:.0f} kW, Rs {save / 1e5:.2f} L/yr, payback {out[-1]['payback_months']}")
    jdump(OUT / "p_explorer.json", dict(rows=out, days=[str(m.date()) for m in months],
                                        note="DT #4417, 12 real days (15th of each month), IEX 2024 prices, x 365/12."))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="all", choices=["all", "data", "demo", "annual", "ev", "pilot", "explorer", "openadr"])
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default=None, help="output folder (default: results/). Use another folder for "
                                                  "demonstration runs so tracked historical results are not overwritten.")
    a = ap.parse_args()
    if a.out:
        OUT = Path(a.out).resolve()                   # module global; stage workers use the fork context
    OUT.mkdir(parents=True, exist_ok=True)
    if a.stage == "openadr":
        write_openadr()
        raise SystemExit
    setup()
    if a.stage in ("all", "data"):
        stage_data()
    if a.stage in ("all", "demo"):
        stage_demo(a.quick)
    if a.stage in ("all", "ev"):
        stage_ev(a.quick)
    if a.stage in ("all", "annual"):
        stage_annual(a.quick)
    if a.stage in ("all", "pilot"):
        stage_pilot(a.quick)
    if a.stage in ("all", "explorer"):
        stage_explorer(a.quick)
    log("done")
