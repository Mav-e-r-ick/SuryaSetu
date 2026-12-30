"""Checks behind the red-team panel's "what loses points" lists, computed from runs already on disk.

Nothing here is tuned: each function re-reads a stored run and reports what it shows, good or bad.

    event_delivery()     kW delivered per alert day on DT #4417, the alert forecast's hits and misses, and how far
                         three per-transformer baselines miss the simulated truth (why the pilot uses a holdout)
    plan_vs_plant()      the plan replayed against a plant that does not do what it was told (partial compliance,
                         rebound landing early or late)
    reliability_range()  outage minutes under other failure rates, repair times and ageing-hazard links
    losses()             transformer copper and LT line losses, usual vs SuryaSetu, and their CO2 at marginal factors
    backup_and_embodied()  diesel back-up and transformer embodied carbon, both upper-bound arithmetic
    price_risk()         real IEX evening prices and spreads against the five-year NPV break-even
    battery_breakeven()  installed ₹/kWh at which the shared battery pays back within its life
Labels: SIMULATED_EXECUTION for replays, REAL_PUBLIC for IEX prices, ASSUMED for every rule and factor named below.
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DECK = ROOT / "outputs" / "deck"
EVE = slice(68, 96)          # 17:00-24:00, the backtest's evening-peak window
WIN = slice(68, 88)          # 17:00-22:00, the alert window

# ASSUMED factors (A-RC-01..07)
LT_LINE_LOSS = (0.03, 0.04, 0.05)     # A-RC-01 LT line loss as a share of energy at today's load shape
TX_LOAD_LOSS_PCT = 1.5                # A-RC-02 = A-DK-BF-03, transformer load loss at rating, % of kVA
DG_KG_PER_KWH = (0.8, 2.4)            # A-RC-03 UNFCCC CDM default factors: large sets at good load, small sets (<15 kW)
TX_EMBODIED_KG_PER_KVA = 6.12         # A-RC-04 ABB power-transformer EPD (16-20 MVA, manufacturing); small units likely higher
TX_LIFE_Y = 35                        # A-RC-05 reference service life in distribution-transformer EPDs
NPV_BREAKEVEN_PEAK = 6.33             # town engine bisection, off-peak held at ₹3 (docs/finance/FINANCIAL_MODEL_METHODOLOGY.md)
NPV_BREAKEVEN_SPREAD = NPV_BREAKEVEN_PEAK - 3.0


def _one(pattern: str) -> Path:
    hits = sorted(glob.glob(str(DECK / pattern)))
    if not hits:
        raise FileNotFoundError(pattern)
    return Path(hits[-1])


def _bt():
    bt = _one("BT-DT4417-*")
    st = json.loads((bt / "statement.json").read_text(encoding="utf-8"))
    z = np.load(bt / "series.npz")
    d = pd.read_csv(bt / "daily.csv")
    return st, z["usual"], z["metered"], d


def event_delivery() -> dict:
    st, u, m, d = _bt()
    ev = d.event.to_numpy(bool)
    red = (u[:, EVE].max(1) - m[:, EVE].max(1))[ev]
    avg = (u[:, WIN] - m[:, WIN]).mean(1)[ev]
    kwh = ((u[:, WIN] - m[:, WIN]).sum(1) * 0.25)[ev]
    # per-transformer baselines on metered data: the pilot cannot see "usual" on an alert day
    idx, non, t = np.where(ev)[0], np.where(~ev)[0], d.tmax.to_numpy()
    rows = []
    for i in idx:
        prev = [j for j in non if j < i][-10:]
        if len(prev) < 5:
            continue
        truth = (u[i, WIN] - m[i, WIN]).mean()
        b10 = m[prev][:, WIN].mean(0)
        adj = m[i, 56:64].mean() - m[prev][:, 56:64].mean()                 # 14:00-16:00 in-day adjustment
        sim = non[np.argsort(np.abs(t[non] - t[i]) + 0.02 * np.abs(non - i))][:10]
        bw = m[sim][:, WIN].mean(0)
        rows.append((truth, (b10 - m[i, WIN]).mean(), (b10 + adj - m[i, WIN]).mean(), (bw - m[i, WIN]).mean()))
    r = np.array(rows)
    base = {name: dict(mean_kw=float(r[:, k].mean()), mae_kw=float(np.abs(r[:, k] - r[:, 0]).mean()))
            for k, name in ((1, "10 prior non-alert days"), (2, "10 days + 14:00-16:00 in-day adjustment"), (3, "10 weather-matched days"))}
    e = st["events"]
    return dict(run=st["run_id"], alert_days=int(ev.sum()),
                peak_kw=dict(mean=float(red.mean()), p10=float(np.percentile(red, 10)), p90=float(np.percentile(red, 90)), min=float(red.min())),
                window_avg_kw=float(avg.mean()), kwh_per_event=float(kwh.mean()), kwh_min=float(kwh.min()),
                forecast=dict(reached_80=e["reached_80"], hit=e["hit"], missed=e["missed"], false_alarms=e["false_alarms"], committed=e["committed"]),
                truth_kw=float(r[:, 0].mean()), baselines=base, n=len(r))


def plan_vs_plant(seed: int = 7) -> dict:
    """The planner's result is played back through a plant that does not comply fully: on each alert day a share c of the
    planned change happens (c drawn uniformly), and the energy that returns lands up to 30 minutes early or late."""
    st, u, m, d = _bt()
    ev = np.where(d.event.to_numpy(bool))[0]
    kva, pf = st["transformer"]["rating_kva"], st["transformer"]["pf"]
    rng = np.random.default_rng(seed)
    out = []
    for lo, hi, label in ((1.0, 1.0, "as planned"), (0.7, 1.0, "70-100 % compliance"), (0.5, 0.9, "50-90 %"), (0.3, 0.7, "30-70 %")):
        reds, newpk, over = [], 0, 0
        for i in ev:
            c = rng.uniform(lo, hi)
            x = u[i] + c * (m[i] - u[i])
            add = np.clip(x - u[i], 0, None)
            x = x - add + np.roll(add, int(rng.integers(-2, 3)))
            reds.append(u[i, EVE].max() - x[EVE].max())
            newpk += int(x.max() > u[i].max() + 0.5)
            over += int((x / pf / kva >= 1.0).sum())
        out.append(dict(case=label, peak_kw=float(np.mean(reds)), p10_kw=float(np.percentile(reds, 10)), new_peak_days=newpk, blocks_over_rating=over))
    return dict(run=st["run_id"], cases=out, days=len(ev))


def reliability_range() -> dict:
    from . import reliability as RL
    st, u, m, d = _bt()
    lu, lm = st["ageing"]["loss_of_life_usual_h"], st["ageing"]["loss_of_life_managed_h"]
    s = RL.summarise(u.ravel(), m.ravel(), st["transformer"]["rating_kva"], lu, lm, pf=st["transformer"]["pf"])
    rows = []
    for p, h, k, name in ((0.05, 12, 0.5, "low: 5 % a year, 12 h repair, hazard ∝ √ageing"),
                          (0.05, 24, 1.0, "5 % a year"), (0.10, 24, 0.5, "hazard ∝ √ageing"),
                          (RL.P_FAIL_REF, RL.REPLACE_H, 1.0, "central (the rules used)"),
                          (0.15, 24, 1.0, "15 % a year"), (0.10, 48, 1.0, "48 h repair"),
                          (0.15, 48, 1.0, "high: 15 % a year, 48 h repair")):
        fb, fs = p * h * 60, p * (lm / lu) ** k * h * 60
        ob, os_ = s["overload_minutes_base"], s["overload_minutes_ss"]
        rows.append(dict(case=name, p=p, repair_h=h, k=k, base=fb + ob, ss=fs + os_, saved=fb + ob - fs - os_))
    return dict(run=st["run_id"], rows=rows, overload_base=s["overload_minutes_base"], overload_ss=s["overload_minutes_ss"],
                lol=(lu, lm))


def losses() -> dict:
    from . import carbon_marginal as CM
    st, u, m, d = _bt()
    kva, pf = st["transformer"]["rating_kva"], st["transformer"]["pf"]
    tx = lambda x: TX_LOAD_LOSS_PCT / 100 * kva * (x / pf / kva) ** 2          # kW of load loss in each block
    E = u.sum() * 0.25
    out = dict(run=st["run_id"], energy_mwh=E / 1000, tx_usual_kwh=float(tx(u).sum() * 0.25), tx_ss_kwh=float(tx(m).sum() * 0.25))
    k = (u ** 2).sum()
    f = CM.factors()
    shift = (m - u).sum(0) * 0.25
    out["shift_only"] = CM.shift_impact(shift, f)
    cases = []
    for share in LT_LINE_LOSS:
        a = share * E / k                                                     # kWh per kW² per block, so that usual losses = share × energy
        lt_u, lt_m = a * u ** 2, a * m ** 2
        dl = (tx(m) - tx(u)) * 0.25 + (lt_m - lt_u)
        imp = CM.shift_impact(shift + dl.sum(0), f)
        cases.append(dict(lt_share=share, lt_saved_kwh=float((lt_u - lt_m).sum()), loss_saved_kwh=float(-dl.sum()),
                          net_mwh=imp["net_mwh"], short_run_t=imp["short_run"]["t"], hydro_t=imp["hydro_adjusted"]["t"],
                          loss_short_run_t=CM.shift_impact(dl.sum(0), f)["short_run"]["t"]))
    out["cases"] = cases
    return out


def backup_and_embodied(ens_saved_kwh: float, rating_kva: float = 250.0, lol=(213.2, 166.9)) -> dict:
    emb = TX_EMBODIED_KG_PER_KVA * rating_kva
    return dict(dg_kg=(0.0, ens_saved_kwh * DG_KG_PER_KWH[1]), dg_kg_large=ens_saved_kwh * DG_KG_PER_KWH[0],
                embodied_t=emb / 1000, embodied_400_t=TX_EMBODIED_KG_PER_KVA * 400 / 1000,
                life_kg_yr=emb / TX_LIFE_Y * (1 - lol[1] / lol[0]))


def price_risk() -> dict:
    f = ROOT / "data" / "external" / "iexinsider" / "IEX_Market_Data.csv"
    d = pd.read_csv(f, usecols=["TYPE", "Date", "Time_Block", "MCP (Rs./kWh)"])
    d = d[d.TYPE == "DAM"].copy()
    d["h"] = pd.to_datetime(d.Time_Block, format="%H:%M:%S").dt.hour
    d["Date"] = pd.to_datetime(d.Date)
    p = "MCP (Rs./kWh)"
    ev = d[(d.h >= 17) & (d.h < 23)].groupby("Date")[p].mean()
    so = d[(d.h >= 10) & (d.h < 16)].groupby("Date")[p].mean()
    rows = []
    for y in sorted(set(ev.index.year)):
        e, s_ = ev[ev.index.year == y], so[so.index.year == y]
        rows.append(dict(year=int(y), days=len(e), evening=float(e.mean()), solar=float(s_.mean()), spread=float(e.mean() - s_.mean()),
                         share_days_above=float((e > NPV_BREAKEVEN_PEAK).mean() * 100)))
    mon = ev.groupby(ev.index.to_period("M")).mean()
    return dict(source="IEX day-ahead market clearing prices (data/external/iexinsider), REAL_PUBLIC", first=str(ev.index.min().date()),
                last=str(ev.index.max().date()), rows=rows, months_below=int((mon < NPV_BREAKEVEN_PEAK).sum()), months=len(mon),
                breakeven_peak=NPV_BREAKEVEN_PEAK, breakeven_spread=NPV_BREAKEVEN_SPREAD)


def battery_breakeven() -> dict:
    st = json.loads((_one("BS-*") / "statement.json").read_text(encoding="utf-8"))
    mc, i = st["money"]["central"], st["inputs"]
    kwh = st["total_nameplate_kwh"]
    S = mc["annual_restored_saving_inr"]
    thr = mc["annual_degradation_inr"] / mc["degradation_inr_per_kwh"]       # kWh a year through the batteries
    per_c = kwh * i["om"] + thr / (i["cycles"] * i["dod"])                   # annual O&M + degradation per ₹/kWh of capex
    c = i["life"] * S / (kwh + i["life"] * per_c)                            # payback = life
    return dict(run=st["run_id"], nameplate_kwh=kwh, annual_saving=S, breakeven_inr_kwh=float(c), capex=i["capex"],
                held_without=st["side_by_side"]["sites_held_no_battery"], held_with=st["side_by_side"]["sites_held_with_battery"],
                restored_28d=st["side_by_side"]["restored_inr_28d"], payback_central=mc["payback_years"], life=i["life"])


def mall_carbon() -> dict:
    """The mall's year (SITE-281 backtest) at the hourly marginal factors: managed minus baseline grid import."""
    from . import carbon_marginal as CM
    run = ROOT / "results" / "hackathon" / "backtest" / "BT-BF08EAB8BEB8"
    d = pd.read_parquet(run / "intervals.parquet")
    r = d[d.managed_import_kw.notna()]
    b = (r.ts.dt.hour * 4 + r.ts.dt.minute // 15).to_numpy()
    dk = ((r.managed_import_kw - r.baseline_import_kw) * 0.25).to_numpy()
    v = np.bincount(b, weights=dk, minlength=96)
    m = pd.read_csv(run / "monthly.csv")
    return dict(run=run.name, impact=CM.shift_impact(v), shifted_mwh=float(m.shifted_kwh.sum() / 1000),
                avoided_mwh=float(m.net_import_avoided_kwh.sum() / 1000),
                above_band=(float(m.baseline_above_band_ch.sum()), float(m.managed_above_band_ch.sum())))


def lt_screen() -> dict:
    f = _one("LT-*")
    st = json.loads((f / "statement.json").read_text(encoding="utf-8"))
    g = json.loads((f / "guard.json").read_text(encoding="utf-8")) if (f / "guard.json").exists() else None
    return dict(st=st, guard=g)
