"""Write docs/competition/CHALLENGE_03_EVIDENCE.md from runs that already exist on disk.

Challenge 03 (Grid reliability) asks for five things this file answers in one place:
  1. a measurable reliability improvement against a defined baseline (outage minutes and interruptions per home),
  2. affordability for low-income households,
  3. an ownership, operations and maintenance model with unit economics,
  4. the sustainability ledger (energy, CO2, assets),
  5. the figures that appear in more than one form, reconciled.

Nothing is re-simulated and nothing is tuned. Inputs:
  outputs/deck/BT-DT4417-*      the DT #4417 year backtest (every day of 2020, acts on 87 alert days)
  outputs/deck/EV-DT4417-*      the EV hosting study (5 / 15 / 30 % EVs, OCPP 1.6J)
  results/p_annual.json         the annual replay (52 sampled days, acts every day) and its unit economics
  Surya300 (read-only)          the 28-day town replay, for the modelled homes
  docs/hackathon/BACKTEST_*.md  are not read; the mall and plant figures are quoted from their run statements
Reliability rules are the ones in suryasetu/reliability.py (ASSUMED, unchanged).

    py -3 tools/challenge03_evidence.py            write the file
    py -3 tools/challenge03_evidence.py --check    exit 1 if the file is out of date
"""
from __future__ import annotations

import glob
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs" / "competition" / "CHALLENGE_03_EVIDENCE.md"

from suryasetu import reliability as RL  # noqa: E402
from suryasetu.economics import KIT, OPEX, PRICING, kit_cost  # noqa: E402


def _one(pattern: str) -> Path:
    hits = sorted(glob.glob(str(ROOT / "outputs" / "deck" / pattern)))
    if not hits:
        raise SystemExit(f"missing run {pattern}: create it first (see README, 'Public data and the transformer studies')")
    return Path(hits[-1])


def rs(x: float) -> str:
    x = float(x)
    sign, x = ("−" if x < 0 else ""), abs(x)
    if x >= 1e5:
        return f"{sign}₹{x / 1e5:.2f} lakh"
    return f"{sign}₹{x:,.0f}"


def reliability() -> dict:
    bt = _one("BT-DT4417-*")
    st = json.loads((bt / "statement.json").read_text(encoding="utf-8"))
    z = np.load(bt / "series.npz")
    kva, pf, homes = st["transformer"]["rating_kva"], st["transformer"]["pf"], st["transformer"]["homes"]
    lol_u, lol_m = st["ageing"]["loss_of_life_usual_h"], st["ageing"]["loss_of_life_managed_h"]
    s = RL.summarise(z["usual"].ravel(), z["metered"].ravel(), kva, lol_u, lol_m, pf=pf)
    ev = json.loads((_one("EV-DT4417-*") / "statement.json").read_text(encoding="utf-8"))
    days = pd.read_csv(_one("EV-DT4417-*") / "days.csv")
    ref = next(x for x in ev["shares"] if x["share_pct"] == 0)["lol_base_h"]
    evrows = []
    for x in ev["shares"]:
        if x["share_pct"] not in (15, 30):
            continue
        d = days[np.isclose(days.share, x["share_pct"] / 100)]
        evrows.append(dict(share=x["share_pct"], vehicles=x["vehicles"],
                           fail_unc=RL.failure_minutes(x["lol_unc_h"], ref), fail_coord=RL.failure_minutes(x["lol_coord_h"], ref),
                           h100_unc=x["hours100_unc"], h100_coord=x["hours100_coord"],
                           days_trip_unc=int((d.hours100_unc >= RL.SUSTAIN_BLOCKS * 0.25).sum()),
                           days_trip_coord=int((d.hours100_coord >= RL.SUSTAIN_BLOCKS * 0.25).sum()),
                           peak_unc=x["year_peak_unc_kw"], peak_coord=x["year_peak_coord_kw"],
                           missed_pct=x["missed_kwh_coord"] / x["need_kwh"] * 100 if x["need_kwh"] else 0.0))
    return dict(run=st["run_id"], ev_run=ev["run_id"], homes=homes, s=s, lol_u=lol_u, lol_m=lol_m, ev=evrows, ev_ref=ref,
                bt_saving=st["purchase"]["true_reduction_inr"],
                h80=(st["loading"]["hours_above_80_usual"], st["loading"]["hours_above_80_managed"]),
                h100=(st["loading"]["hours_above_100_usual"], st["loading"]["hours_above_100_managed"]))


def households() -> dict:
    bt = _one("BT-DT4417-*")
    st = json.loads((bt / "statement.json").read_text(encoding="utf-8"))
    h = pd.read_csv(bt / "households.csv")
    h["q"] = pd.qcut(h.bill_usual_inr, 4, labels=["lowest quarter", "second", "third", "highest quarter"])
    g = h.groupby("q", observed=True)
    quart = [dict(q=str(k), n=len(v), bill=float(v.bill_usual_inr.median()), unchanged=int((v.change_inr == 0).sum()),
                  better=int((v.change_inr < 0).sum()), worse=int((v.change_inr > 0).sum()),
                  change=float(v.change_inr.mean()), credit=float(v.no_loss_credit_inr.mean())) for k, v in g]
    return dict(run=st["run_id"], quart=quart, credit_total=st["households"]["no_loss_credit_inr"],
                credited=st["households"]["homes_with_credit"])


def town_homes() -> dict | None:
    root = os.environ.get("SURYASETU_DATA_ROOT")
    f = ROOT / "surya300_path.txt"
    if not root and f.exists():
        root = f.read_text(encoding="utf-8").strip().strip('"')
    if not root or not (Path(root) / "manifest.json").exists():
        return None
    os.environ["SURYASETU_DATA_ROOT"] = root
    from suryasetu.s300 import api as A, service as SV
    run = A._run("")
    rows = []
    for i in range(1, 281):
        d = SV.site_detail(run, f"SITE-{i:03d}")
        j = d.get("flexible_job") or {}
        eco = {e["scenario"]: e for e in d["economics"] if e["party"] == d["site"]["site_id"]}
        rows.append(dict(job=j.get("name"), kw=j.get("kw"), pv=bool(d["pv"]["installed"]), demand=d["totals"]["demand_kwh"],
                         shifted=d["totals"]["shifted_kwh"], days=d["totals"]["days_delivered"],
                         net=eco["base"]["net"], capital=eco["base"]["capital"]))
    df = pd.DataFrame(rows)
    pump = df[(df.job == "Water pump") & (~df.pv)].sort_values("demand")
    low = pump.head(len(pump) // 4)
    return dict(run=run.run_id if hasattr(run, "run_id") else "S300R-reference", n_homes=len(df), n_pump=len(pump), n_low=len(low),
                demand=float(low.demand.median()), kw=float(low.kw.median()), shifted=float(low.shifted.median()),
                days=float(low.days.median()), net=float(low.net.median()), capital=float(low.capital.median()),
                mix=df.groupby(["job", "pv"]).size().to_dict())


def economics() -> dict:
    a = json.loads((ROOT / "results" / "p_annual.json").read_text(encoding="utf-8"))
    pv = json.loads((_one("BT-DT4417-*") / "statement.json").read_text(encoding="utf-8"))["transformer"]["provenance"]
    from suryasetu.experiments.fullsite import impact as IM
    day = IM.dt4417("suryasetu", public_safe=True)["carbon"]["time_specific"]["change_kg"]
    return dict(full=a["economics"]["full_kit"], ev=a["economics"]["ev_only_kit"], annual=a["annual"],
                full_owned=a["economics"]["full_kit_owned"], ev_owned=a["economics"]["ev_only_kit_owned"],
                kit_full=kit_cost(pv["ev_homes"], pv["ac_controllers"], pv["pump_relays"]), kit_ev=kit_cost(pv["ev_homes"], 0, 0),
                pump_installed=KIT["pump_relay_rs"] + KIT["install_rs_visit"], co2_day_kg=day,
                pilot=json.loads((ROOT / "results" / "p_pilot.json").read_text(encoding="utf-8"))["total"])


def build() -> str:
    R, H, T, E = reliability(), households(), town_homes(), economics()
    s = R["s"]
    fb, fs = s["failure_minutes_base"], s["failure_minutes_ss"]
    ob, os_ = s["overload_minutes_base"], s["overload_minutes_ss"]
    L = []
    w = L.append
    w("# Challenge 03 evidence: reliability, affordability, ownership and sustainability\n")
    w("Generated by `tools/challenge03_evidence.py` from runs already on disk; nothing here is re-simulated or tuned. "
      "Every figure is SIMULATED_EXECUTION on real public data, with the ASSUMED rules named beside it. A pilot replaces "
      "each one with a measurement.\n")
    w("## 1. Reliability against a defined baseline\n")
    w("**Baseline:** the same transformer, the same homes and the same year with every device run as usual (no SuryaSetu). "
      "**Metric:** the challenge's own terms, outage minutes and interruptions per home a year, computed with the rules in "
      "`suryasetu/reliability.py` (ASSUMED, unchanged): an overload of 100 % of rating for 30 minutes or more costs a "
      f"{RL.RELIEF_BLOCKS * 15}-minute load-relief interruption for every home; a DT failure costs {RL.REPLACE_H:.0f} hours, and the "
      f"failure risk ({RL.P_FAIL_REF:.0%} a year at today's ageing) rises and falls with insulation ageing (IEC 60076-7).\n")
    w(f"### DT #4417 today (250 kVA, {R['homes']} homes, every day of 2020, run `{R['run']}`)\n")
    w("| Per home, per year | Without SuryaSetu | With SuryaSetu | Change |")
    w("|---|---|---|---|")
    w(f"| Overload interruptions (SAIFI-like) | {s['overload_interruptions_base']:.0f} | {s['overload_interruptions_ss']:.0f} | {s['overload_interruptions_ss'] - s['overload_interruptions_base']:+.0f} |")
    w(f"| Overload outage minutes | {ob:.0f} | {os_:.0f} | {os_ - ob:+.0f} |")
    w(f"| Expected failure outage minutes | {fb:.0f} | {fs:.0f} | {fs - fb:+.0f} ({(fs / fb - 1) * 100:+.0f} %) |")
    w(f"| **Outage minutes, total (SAIDI-like)** | **{s['saidi_base']:.0f}** | **{s['saidi_ss']:.0f}** | **{s['saidi_ss'] - s['saidi_base']:+.0f}** |")
    w(f"| Customer-hours of outage avoided on the transformer | | | **{(s['saidi_base'] - s['saidi_ss']) * R['homes'] / 60:.0f} h a year** |")
    w(f"| Hours above 80 % of rating (screening) | {R['h80'][0]:.0f} | {R['h80'][1]:.0f} | {R['h80'][1] - R['h80'][0]:+.0f} |")
    w(f"| Hours above 100 % of rating | {R['h100'][0]:.2f} | {R['h100'][1]:.2f} | |\n")
    w("Today DT #4417 is above its rating for only a quarter of an hour a year, so the gain comes almost entirely from "
      "slower ageing (lower failure risk), not from avoided overload trips.\n")
    w(f"### The same transformer as EVs arrive (run `{R['ev_run']}`, coordinated through OCPP 1.6J)\n")
    w("| EV share | Year peak without / with | Hours above rating without / with | Days with an overload interruption without / with | Expected failure outage minutes per home without / with | Charging energy not delivered by departure |")
    w("|---|---|---|---|---|---|")
    for e in R["ev"]:
        w(f"| {e['share']} % ({e['vehicles']} EVs) | {e['peak_unc']:.0f} / {e['peak_coord']:.0f} kW | {e['h100_unc']:.2f} / {e['h100_coord']:.2f} | "
          f"{e['days_trip_unc']} / {e['days_trip_coord']} | {e['fail_unc']:.0f} / {e['fail_coord']:.0f} | {e['missed_pct']:.1f} % |")
    w(f"\nFailure minutes in this table use the study's own no-EV year as the {RL.P_FAIL_REF:.0%} reference (ageing {R['ev_ref']:.0f} h). "
      "A day counts as having an overload interruption when it spends 30 minutes or more above rating.\n")
    w("### What the town shows, and what it does not\n")
    w("Surya Nagar 300's transformers have wide margins: in the reference run no bank goes above 80 % of rating. The town "
      "therefore shows that coordination is safe (0 new transformer peaks against 359 when each business optimises alone), "
      "not a reliability gain. The reliability evidence is DT #4417 above.\n")
    w("### How the pilot measures it\n")
    w("DISCOM interruption logs (fuse operations, load relief, DT failures) for the pilot transformers and for a randomised "
      "holdout group of similar transformers, reported as SAIFI and SAIDI per home, with the transformer's own meter for loading.\n")
    w("## 2. Affordability for low-income households\n")
    w(f"Bills by quarter of the year's usual bill on DT #4417 (run `{H['run']}`, ASSUMED ToD tariff, every day of 2020):\n")
    w("| Homes by usual bill | Homes | Median usual bill a year | Unchanged | Lower bill | Higher bill before credit | Mean change | Mean no-loss credit |")
    w("|---|---|---|---|---|---|---|---|")
    for q in H["quart"]:
        w(f"| {q['q']} | {q['n']} | {rs(q['bill'])} | {q['unchanged']} | {q['better']} | {q['worse']} | {rs(q['change'])} | {rs(q['credit'])} |")
    w(f"\nThe lowest-bill quarter has no enrolled device, so its bill does not change: SuryaSetu never costs a home that "
      f"cannot move load. Every home that ends a month worse off is topped up by the no-loss credit ({H['credited']} homes, "
      f"{rs(H['credit_total'])} in the year).\n")
    if T:
        w(f"**A modelled low-income home in the town** (Surya300 28-day replay, run `{T['run']}`): the lowest-demand quarter of "
          f"the {T['n_pump']} homes whose only flexible load is a water pump and that have no rooftop solar ({T['n_low']} homes). "
          f"Median: {T['demand']:.0f} kWh in 28 days, a {T['kw']:.1f} kW pump, {T['shifted']:.1f} kWh moved on {T['days']:.0f} days, "
          f"net gain {rs(T['net'])} in 28 days on the package's assumed tariff and {rs(T['capital'])} of home hardware. "
          f"At ₹3/kWh with 80 % passed on, the flexibility contract would add at most {rs(T['shifted'] * 3 * 0.8)} in 28 days "
          f"(if every moved kWh left the 17:00–22:00 window).\n")
        w("This is small. A low-income home gains reliability (section 1) and loses nothing (no-loss credit), but it does not "
          "earn much; the money is in EVs, AC pre-cooling and businesses. So the low-income home never pays for any hardware: "
          "see section 3.\n")
    w("## 3. What SuryaSetu sells, who owns what, and unit economics\n")
    w("SuryaSetu is software: SuryaSetu Grid for the DISCOM, SuryaSetu Business for malls and plants, and SuryaSetu Home "
      "with WhatsApp and IVR for households. Forecasting, planning, transformer coordination, approvals, measurement and "
      "settlement all run in software. The only hardware is a small **data gateway** at each transformer or business site "
      f"(₹{KIT['edge_gateway_rs']:,}, ASSUMED: a 4G router with a single-board computer). It collects the meter and device "
      "data, and keeps the day's plan running if the cloud link drops. SuryaSetu supplies no devices. Every buyer is shown "
      "in two cases:\n")
    w("- **Case 1, devices already connected** (the headline): smart meters under RDSS, EV chargers with OCPP or app "
      "control, Wi-Fi ACs, building management systems. The buyer pays for the software and one gateway.")
    w("- **Case 2, devices need connecting:** the buyer also buys standard connection hardware from a vendor, to "
      "SuryaSetu's specification (smart plug, IR AC controller, relay; ASSUMED prices), and has it installed. The saving is "
      "the same in both cases, because the same loads are controlled. That a maker's app or charger accepts a schedule "
      "is ASSUMED and checked device by device in the pilot.\n")
    w("| Asset or service | Owner | Who pays | Operated and maintained by |")
    w("|---|---|---|---|")
    w("| Smart meter (RDSS) | DISCOM, through its AMISP | already installed under RDSS | AMISP, under its service-level agreement |")
    w(f"| Data gateway at the transformer | DISCOM (a network asset) | DISCOM, one-off ₹{KIT['edge_gateway_rs']:,} | DISCOM lineman; SuryaSetu remote monitoring |")
    w(f"| Data gateway at a business site | the business | the business, one-off ₹{KIT['edge_gateway_rs']:,} | site staff; SuryaSetu remote monitoring |")
    w("| Home devices: EV charger, AC, pump | the household | Case 1: already owned. Case 2: the DISCOM buys the connection hardware from a vendor; the home pays nothing | the owner; vendor warranty |")
    w("| Building systems and plant processes | the business | Case 1: already in place. Case 2: the business pays its own integration | the business, with SuryaSetu Business |")
    w("| Software, forecasting, coordination, settlement, WhatsApp / IVR | SuryaSetu | DISCOM (₹3/kWh contract) and business subscriptions | SuryaSetu |\n")
    w("Operations: the lineman works from SuryaSetu Grid work orders (pre-peak checks, meter gaps, backfeed checks); "
      "households and sites are supported over WhatsApp and IVR in Hindi and English; every override is logged and "
      "settled weekly on the meters. This table is the proposed model (ASSUMED), not a contract in force.\n")
    f, v, a = E["full"], E["ev"], E["annual"]
    vo, fo, P = E["ev_owned"], E["full_owned"], E["pilot"]

    def pbm(m):
        if m is None:
            return "does not pay back"
        return "under 1 month" if m < 1 else f"{m:.1f} months" if m < 3 else f"{m:.0f} months"

    w("**Unit economics per transformer** (DT #4417, annual replay acting every sampled day, 52 days × 365/52, IEX 2024 prices; "
      "`results/p_annual.json`; prices in `suryasetu/economics.py`). EV charging first, the load that moves most:\n")
    w("| DT #4417, EV homes enrolled | Case 1: devices already connected | Case 2: connection hardware bought |")
    w("|---|---|---|")
    w(f"| Bought up front | data gateway {rs(vo['kit']['capex_rs'])} | gateway + {E['kit_ev']['n_ev']} smart plugs, self-installed: {rs(E['kit_ev']['capex_rs'])} |")
    w(f"| Incentives and operations a year | {rs(vo['opex_rs_yr'])} | {rs(v['opex_rs_yr'])} |")
    w(f"| DISCOM purchase saving a year | {rs(vo['value_purchase_rs_yr'])} | {rs(v['value_purchase_rs_yr'])} |")
    w(f"| DISCOM net a year, before SuryaSetu's fee | {rs(vo['discom_net_before_fee_rs_yr'])} | {rs(v['discom_net_before_fee_rs_yr'])} |")
    w(f"| DISCOM net a year, after SuryaSetu's fee | **{rs(vo['discom_net_rs_yr'])}** | **{rs(v['discom_net_rs_yr'])}** |")
    w(f"| DISCOM payback (SuryaSetu's fee starts once the outlay is repaid) | **{pbm(vo['payback_months_headline'])}** | **{pbm(v['payback_months_headline'])}** ({pbm(v['payback_months_after_fee'])} if the fee ran from day one) |\n")
    w(f"Case 2 prices (ASSUMED, `suryasetu/economics.py`): smart plug ₹{KIT['ev_controller_rs']:,}, self-installed with a video "
      f"guide for ₹{KIT['install_rs_per_device']:,}; IR AC controller ₹{KIT['ac_controller_rs']:,}; pump or geyser relay "
      f"₹{KIT['pump_relay_rs']:,} plus a ₹{KIT['install_rs_visit']:,} electrician visit. The simulated savings are unchanged by "
      "these prices (`tools/reprice_kit.py` redoes only the cost arithmetic).\n")
    w("**Adding AC and pumps** (all 260 flexible loads: "
      f"{E['kit_full']['n_ev']} EV, {E['kit_full']['n_ac']} AC, {E['kit_full']['n_pump']} pump or geyser):\n")
    w("| DT #4417, all flexible loads enrolled | Case 1: devices already connected | Case 2: connection hardware bought |")
    w("|---|---|---|")
    w(f"| Bought up front | {rs(fo['kit']['capex_rs'])} | {rs(E['kit_full']['capex_rs'])} |")
    w(f"| Incentives and operations a year | {rs(fo['opex_rs_yr'])} | {rs(f['opex_rs_yr'])} |")
    w(f"| DISCOM net a year, before SuryaSetu's fee | {rs(fo['discom_net_before_fee_rs_yr'])} | {rs(f['discom_net_before_fee_rs_yr'])} |")
    w(f"| DISCOM payback | {pbm(fo['payback_months_headline'])} | {pbm(f['payback_months_headline'])} |\n")
    w(f"AC and pumps do not pay on this transformer in either case: their yearly incentives "
      f"({rs(12 * OPEX['ac_incentive_rs_month'] * E['kit_full']['n_ac'])} for {E['kit_full']['n_ac']} AC homes) cost more than the "
      f"{rs(f['value_purchase_rs_yr'] - v['value_purchase_rs_yr'])} a year of purchase saving they add on top of the EVs, "
      "because pre-cooling and short pump runs move little evening energy. So enrolment starts with EV owners and adds AC "
      "and pumps only where a transformer's own figures show they pay. The town's package assumes "
      f"{rs(T['capital']) if T else '₹2,200'} of hardware per home; that is a different assumption, shown for completeness.\n")
    hh_yr = v["tod_loss_rs_yr"] / E["kit_ev"]["n_ev"] + 12 * OPEX["ev_incentive_rs_month"]
    from suryasetu.s300.finance import REG
    mall_fee, plant_fee = REG["fee_mall_day"][0] * 365, REG["fee_plant_day"][0] * 365
    gw = KIT["edge_gateway_rs"]
    mall_net, plant_net = 692_914 - mall_fee, 2_220_000 - plant_fee
    w("**Who pays, what comes back, and when** (simulated savings; gateway, devices and site hardware ASSUMED):\n")
    w("| Buyer | Gets back a year | Case 1: up front, payback | Case 2: up front, payback |")
    w("|---|---|---|---|")
    w(f"| Household with an EV | {rs(hh_yr)} on DT #4417 (ToD saving + ₹{OPEX['ev_incentive_rs_month']} a month); ₹6,281 for Meena under the flexibility contract | ₹0: uses its own charger; gains from the first month | ₹0: the DISCOM buys the plug; gains from the first month |")
    w(f"| DISCOM, one transformer (DT #4417) | {rs(vo['discom_net_before_fee_rs_yr'])} until repaid, then {rs(vo['discom_net_rs_yr'])} after SuryaSetu's fee | {rs(vo['kit']['capex_rs'])} gateway, **{pbm(vo['payback_months_headline'])}** | {rs(E['kit_ev']['capex_rs'])}, **{pbm(v['payback_months_headline'])}** |")
    w(f"| DISCOM, 10-transformer pilot ({P['evs']} EVs) | {rs(P['saving_rs_yr'])} purchase saving, before ToD revenue given up, incentives and fee | {rs(P['ev_kit_owned_rs'])}, {pbm(P['ev_kit_owned_rs'] / P['saving_rs_yr'] * 12)} on the gross saving | {rs(P['ev_kit_rs'])}, {pbm(P['ev_kit_rs'] / P['saving_rs_yr'] * 12)} on the gross saving |")
    w(f"| Shopping mall SITE-281 | ₹6.93 lakh bill saving, less a {rs(mall_fee)} a year subscription | {rs(gw)} gateway, **{pbm(gw / mall_net * 12)}** | ₹1.8 lakh site hardware, **{pbm(180_000 / mall_net * 12)}** ({pbm(180_000 / (492_000 - mall_fee) * 12)} at the low end of the M&V range) |")
    w(f"| Fertiliser plant SITE-300 | ₹22.2 lakh bill saving (verified P50), less a {rs(plant_fee)} a year subscription | {rs(gw)} gateway, **{pbm(gw / plant_net * 12)}** | ₹8 lakh site hardware, **{pbm(800_000 / plant_net * 12)}** |\n")
    w("Case 2 site hardware and the subscriptions are the Surya300 package's assumptions (`docs/finance/FINANCIAL_MODEL_METHODOLOGY.md`, "
      "`suryasetu/s300/finance.py`). Every buyer recovers its outlay within a year in both cases.\n")
    w("## 4. Sustainability ledger\n")
    w("| Item | Result | Basis |")
    w("|---|---|---|")
    w(f"| Energy moved into solar hours, DT #4417 | {a['into_solar_kwh_day_mean']:.0f} kWh a day | annual replay; alignment with solar hours is not avoided curtailment |")
    w(f"| Extra energy used (pre-cooling, storage losses) | {a['extra_kwh_pct']:.2f} % | annual replay; shifting is not saving |")
    w(f"| CO₂ from shifting, DT #4417 | no saving claimed | at the average generation-mix intensity the annual replay shows {a['co2_t_yr_grid_mix']:.1f} t a year avoided, but at the hourly **marginal** factor the shift adds CO₂ in the short run, because coal follows midday load and hydro and gas follow evening load. Full method and ranges: `IMPACT_AND_SUSTAINABILITY.md` |")
    w("| CO₂, mall SITE-281 | 10.0 t a year avoided (7.2–13.6) | energy not drawn from the grid only, CEA v21 factor; shifted energy carries no claim |")
    w("| CO₂, fertiliser plant SITE-300 | none claimed | net grid import avoided is 0 kWh; the plant only shifts |")
    w(f"| Transformer insulation ageing | {R['lol_u']:.0f} → {R['lol_m']:.0f} h a year today; halves at 30 % EVs | a longer life defers a replacement: copper, steel and transformer oil not used |")
    w("| Avoided curtailment | not computed | needs Grid-India curtailment data; marginal CO₂ and water are in `IMPACT_AND_SUSTAINABILITY.md`, losses, diesel and embodied carbon in `GRID_AND_ECONOMICS_CHECKS.md` |\n")
    w("## 5. Figures that appear in more than one form\n")
    w("| Figure | Values | Why they differ |")
    w("|---|---|---|")
    w(f"| Up front per transformer | {rs(KIT['edge_gateway_rs'])}, {rs(E['kit_ev']['capex_rs'])} and {rs(E['kit_full']['capex_rs'])} | the data gateway alone (devices already connected); gateway + {E['kit_ev']['devices']} smart plugs (EV homes, connection hardware bought); gateway + {E['kit_full']['devices']} connection devices (all flexible loads) |")
    w(f"| DT #4417 purchase saving a year | {rs(a['saving_iex_rs_yr'])} and {rs(R['bt_saving'])} | annual replay acting every sampled day, and the year backtest acting only on the 87 alert days |")
    w("| A household's gain | ₹523 a month and about ₹230 a month | Meena (real meter, e-car, paid under the flexibility contract) and the modelled solar-and-EV home in the SuryaSetu Home walkthrough (town tariff) |")
    w("| Fertiliser plant saving a year | ₹22.2 lakh (verified P50, range ₹19.7–24.8 lakh) and ₹26.8 lakh | the whole-meter M&V estimate, and the simulation's true value, which lies above that range (a device-meter check, the pilot's method, reads ₹26.6–27.0 lakh but recovers the truth by construction in a simulation). The headline is ₹22.2 lakh |")
    w("| Mall saving a year | ₹6.93 lakh (range ₹4.92–15.79 lakh) and ₹3.57 lakh | the main run, and the sensitivity run with a better-run baseline (controller on 1 h before opening) |")
    w("| DISCOM gain | +₹61,626 and −₹45,711 in 28 days | under the proposed flexibility contract, and under the town package's current ToD tariff |")
    w("\nThe mall and plant figures are quoted from `docs/hackathon/BACKTEST_RESULTS.md` and `BACKTEST_INDUSTRY.md`; Meena's from "
      "run `HHEV-*` (`suryasetu/deck/household_ev.py`); the DISCOM gains from the Economics page (Surya300 package, contract scenario C).")
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    text = build()
    if "--check" in argv:
        ok = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("up to date" if ok else f"out of date: run py -3 {Path(__file__).relative_to(ROOT)}")
        return 0 if ok else 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
