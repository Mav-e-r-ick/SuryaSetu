"""B1-B3 · The DISCOM product: console, lineman work orders and the DISCOM business case, built from the deck runs.

Nothing here computes a new simulation; every figure is read from a outputs/deck run (A1-A5, C1, C2) or from the
existing Surya300 evaluator (imported), and carries its run id and label.

    console()        B1: heat-map -> "overload predicted at HH:MM" alert -> plan -> simulated dispatch -> verified
                     result -> settlement report with no-loss credits
    work_orders()    B2: pre-peak checks, transformers still loaded, meter communication gaps, backfeed flags
    business_case()  B3: deferred reinforcement, avoided failures, MERC DF/DSM credit (each ASSUMED, with a range),
                     beside the purchase spread and the Surya300 base-case DISCOM result
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import common as C

EVENING = slice(68, 96)
DT_ID = "DT #4417"
ALERT_MARGIN = 0.80                          # the same planning margin as the commit rule (A-DK-BT-01)


def _need(prefix: str):
    f = C.latest(prefix)
    if f is None:
        raise FileNotFoundError(f"no {prefix} run in outputs/deck; run its module first")
    return f, C.jload(f / "statement.json")


def hhmm(b: int) -> str:
    return f"{b // 4:02d}:{(b % 4) * 15:02d}"


def event_day(a1_folder, date: str | None = None) -> int:
    daily = pd.read_csv(a1_folder / "daily.csv")
    if date:
        return int(daily.index[daily.date == date][0])
    ev = daily[daily.event]
    return int(ev.evening_peak_usual_kw.idxmax())


# ---------------------------------------------------------------------------------------------- B1
def console(date: str | None = None) -> dict:
    f1, a1 = _need("BT-DT4417")
    _, bf = _need("BF")
    _, nb = _need("NB")
    _, ev = _need("EV-DT4417")
    oadr = C.latest("OADR")
    daily = pd.read_csv(f1 / "daily.csv")
    se = np.load(f1 / "series.npz")
    i = event_day(f1, date)
    kw = a1["transformer"]["rating_kva"] * a1["transformer"]["pf"]
    fc = se["usual"][max(0, i - 7):i].mean(axis=0)
    over = np.where(fc >= ALERT_MARGIN * kw)[0]
    alert = dict(transformer=DT_ID, date=str(daily.date[i]), committed=bool(daily.event[i]),
                 first_block=int(over[0]) if len(over) else None, time=hhmm(int(over[0])) if len(over) else None,
                 forecast_peak_pct=float(fc.max() / kw * 100), forecast_peak_time=hhmm(int(fc.argmax())),
                 text=(f"Overload predicted at {hhmm(int(over[0]))}: forecast {fc.max() / kw * 100:.0f} % of rating at "
                       f"{hhmm(int(fc.argmax()))} (day-ahead, 7-day mean)") if len(over) else "no overload predicted",
                 label="SIMULATED_EXECUTION · forecast from REAL meter history (A-DK-BT-01)")
    usual, plan = se["usual"][i], se["metered"][i]
    # heat-map: DT #4417 hourly forecast + the Surya300 banks on a package day (loading %, reverse flow marked)
    from ..s300 import provider as PR
    prov = PR.get()
    pday = nb["inputs"]["days"][0] if not date else nb["inputs"]["days"][0]
    rows = [dict(node=DT_ID, kind="DT (2020 replay)", firm_kva=a1["transformer"]["rating_kva"],
                 loading_pct=(fc.reshape(24, 4).max(axis=1) / kw * 100).round(1).tolist(), reverse_kw=[0.0] * 24)]
    netw = prov.network().set_index("node_id")
    for b in bf["lt_banks"] + bf["hv_banks"]:
        st = prov.node_day_stored(b, pday)
        rows.append(dict(node=b, kind="LT bank" if b in bf["lt_banks"] else "HV bank", firm_kva=float(netw.loc[b, "firm_kva"]),
                         loading_pct=(st["loading"].to_numpy(float).reshape(24, 4).max(axis=1) * 100).round(1).tolist(),
                         reverse_kw=bf["heat"]["reverse_kw"].get(b, {}).get("usual", [0.0] * 24)))
    disp = dict(openadr=None, ocpp=[dict(share_pct=o["share_pct"], charge_points=o["charge_points"], accepted=o["accepted"],
                                         failed=len(o["failed"]), date=o["date"]) for o in ev["ocpp"]])
    verified = None
    if oadr:
        o = C.jload(oadr / "statement.json")
        disp["openadr"] = dict(run_id=o["run_id"], vtn=o["vtn"], events=[{k: e[k] for k in ("ven", "resource", "day", "opt", "intervals",
                                                                                           "telemetry_received", "planned_kwh", "reported_kwh")}
                                                                          for e in o["events"]])
        h = next((e for e in o["events"] if e["ven"] == "VEN-DT4417-HOMES"), None)
        if h:
            verified = dict(day=h["day"], **h["mv"])
    hh = pd.read_csv(f1 / "households.csv")
    settle = dict(run_id=a1["run_id"], period="2020 (A1 backtest year)", homes=int(len(hh)),
                  bill_usual_inr=float(hh.bill_usual_inr.sum()), bill_suryasetu_inr=float(hh.bill_suryasetu_inr.sum()),
                  credits_inr=float(hh.no_loss_credit_inr.sum()), homes_credited=int((hh.no_loss_credit_inr > 0.01).sum()),
                  lines=[dict(home=f"H{int(r.home):03d}", usual=round(r.bill_usual_inr, 2), suryasetu=round(r.bill_suryasetu_inr, 2),
                              credit=round(r.no_loss_credit_inr, 2), final=round(r.bill_after_credit_inr, 2))
                         for r in hh.sort_values("no_loss_credit_inr", ascending=False).itertuples()],
                  verified_purchase_reduction=a1["purchase"]["verified_inr"], simulated_purchase_reduction=a1["purchase"]["true_reduction_inr"],
                  note="Home ids are pseudonymous; the DISCOM sees bills and credits, not appliances. Purchase-cost reduction is not DISCOM profit.",
                  label="SIMULATED_EXECUTION · ASSUMED tariff (A-DK-BT-05)")
    return dict(banner=a1["banner"], alert=alert, heatmap=dict(rows=rows, package_day=pday,
                                                                 label="DT #4417: REAL meters, forecast · banks: SYNTHETIC (Surya300) · reverse flow: SCREENING ONLY"),
                plan=dict(date=str(daily.date[i]), usual_kw=usual.round(1).tolist(), plan_kw=plan.round(1).tolist(), forecast_kw=fc.round(1).tolist(),
                          rating_kw=kw, usual_peak_kw=float(usual[EVENING].max()), plan_peak_kw=float(plan[EVENING].max()),
                          label="SIMULATED_EXECUTION"),
                dispatch=disp, verified=verified, settlement=settle,
                runs=dict(a1=a1["run_id"], a2=nb["run_id"], a3=ev["run_id"], a5=bf["run_id"], c2=oadr.name if oadr else None))


# ---------------------------------------------------------------------------------------------- B2
def work_orders(date: str | None = None) -> dict:
    f1, a1 = _need("BT-DT4417")
    _, bf = _need("BF")
    md = C.latest("MDMS")
    daily = pd.read_csv(f1 / "daily.csv")
    i = event_day(f1, date)
    c = console(date)
    wo = []
    a = c["alert"]
    if a["first_block"] is not None:
        t = hhmm(max(a["first_block"] - 8, 0))
        wo.append(dict(id=f"WO-PRE-{a['date']}", kind="pre-peak check", asset=DT_ID, due=f"{a['date']} {t}", priority="high",
                       text=f"Before {a['time']}: check {DT_ID} oil level and temperature gauge, LT fuses, edge gateway online "
                            f"(forecast {a['forecast_peak_pct']:.0f} % at {a['forecast_peak_time']})", source=a1["run_id"]))
    kw = a1["transformer"]["rating_kva"] * a1["transformer"]["pf"]
    m = daily[daily.evening_peak_metered_kw >= 0.9 * kw]
    for r in m.sort_values("evening_peak_metered_kw", ascending=False).head(10).itertuples():
        why = "with SuryaSetu acting" if r.event else "NOT committed the day before (a missed event)"
        wo.append(dict(id=f"WO-LOAD-{r.date}", kind="still heavily loaded", asset=DT_ID, due=r.date, priority="medium",
                       text=f"Evening peak {r.evening_peak_metered_kw:.0f} kW ({r.evening_peak_metered_kw / kw * 100:.0f} % of rating), "
                            f"{why}: thermal inspection, check for unmetered load", source=a1["run_id"]))
    if md:
        s = C.jload(md / "statement.json")
        for o in s["fleet_outage_days"]:
            wo.append(dict(id=f"WO-HES-{o['date']}", kind="meter data outage", asset="head-end / MDMS", due=o["date"], priority="high",
                           text=f"{o['meters_bad']} of {o['meters']} meters failed together: check the head-end and data platform, "
                                "not the meters (A-DK-MD-02)", source=s["run_id"]))
        faults = pd.DataFrame(s["meter_faults"])
        if len(faults):
            for mid, g in faults.groupby("meter_id"):
                wo.append(dict(id=f"WO-MTR-{mid}", kind="meter communication gap", asset=f"meter {mid}", due=g.date.max(),
                               priority="medium" if len(g) >= 3 else "low",
                               text=f"{len(g)} day(s) {', '.join(sorted(set(g.status)))}: {g.reason.iloc[0]}", source=s["run_id"]))
    for fl in bf["flags"]:
        if fl["severity"] == "check":
            wo.append(dict(id=f"WO-BF-{fl['bank']}-{fl['kind'].split()[0]}", kind=f"backfeed: {fl['kind']}", asset=fl["bank"], due="next visit",
                           priority="low", text=fl["text"] + " · SCREENING ONLY: measure LT voltage at the far end at midday", source=bf["run_id"]))
    order = {"high": 0, "medium": 1, "low": 2}
    wo.sort(key=lambda w: (order[w["priority"]], w["kind"]))
    return dict(transformer=DT_ID, date=str(daily.date[i]), work_orders=wo,
                counts={k: sum(1 for w in wo if w["kind"] == k) for k in sorted({w["kind"] for w in wo})},
                label="SIMULATED_EXECUTION · work orders generated from the deck runs; no crew was dispatched")


# ---------------------------------------------------------------------------------------------- B3
GROWTH = dict(low=0.03, central=0.05, high=0.07)          # A-DK-BC-01
FAIL_RATE = dict(low=0.03, central=0.06, high=0.10)       # A-DK-BC-02
FAIL_EXTRA = dict(low=50_000, central=1_00_000, high=2_00_000)
DF_RS_KW = dict(low=1_000, central=2_000, high=3_000)     # A-DK-BC-03


def business_case() -> dict:
    from .. import economics as EC
    _, a1 = _need("BT-DT4417")
    kw = a1["transformer"]["rating_kva"] * a1["transformer"]["pf"]
    capex, rate = EC.VALUE["dt_upgrade_capex_rs"], EC.VALUE["deferral_rate"]
    pk_u, pk_m = a1["peak"]["year_evening_peak_usual_kw"], a1["peak"]["year_evening_peak_managed_kw"]
    lol_u, lol_m = a1["ageing"]["loss_of_life_usual_h"], a1["ageing"]["loss_of_life_managed_h"]
    relief = a1["peak"]["event_day_mean_evening_peak_usual_kw"] - a1["peak"]["event_day_mean_evening_peak_managed_kw"]
    rule = a1["loading"]["hours_above_100_usual"] >= 2 and a1["loading"]["max_loading_managed_pct"] <= 100
    items = []
    # 1. deferred reinforcement
    def deferral(g):
        n_u = max(np.log(kw / pk_u) / np.log(1 + g), 0.0)
        n_m = max(np.log(kw / pk_m) / np.log(1 + g), 0.0)
        years = n_m - n_u
        return years, capex * (1 / (1 + rate) ** n_u - 1 / (1 + rate) ** n_m)
    d = {k: deferral(g) for k, g in GROWTH.items()}
    items.append(dict(item="Deferred reinforcement (250 → next size)", label="ASSUMED (A-DK-BC-01) · peaks SIMULATED_EXECUTION",
                      value_inr=dict(low=d["low"][1], central=d["central"][1], high=d["high"][1]), unit="one-off present value",
                      detail=f"Usual evening peak {pk_u:.0f} kW ({pk_u / kw * 100:.0f} % of rating), managed {pk_m:.0f} kW. With load growth "
                             f"{GROWTH['low']:.0%}/{GROWTH['central']:.0%}/{GROWTH['high']:.0%} a year the upgrade moves "
                             f"{d['low'][0]:.1f}/{d['central'][0]:.1f}/{d['high'][0]:.1f} years later; ₹{capex:,.0f} capex at {rate:.0%}.",
                      existing_rule=dict(counts=bool(rule), text="economics.dt_economics counts deferral only with ≥ 2 h a year above nameplate: "
                                                                 f"{a1['loading']['hours_above_100_usual']:.2f} h here, so ₹0 by that rule")))
    # 2. avoided failures
    red = 1 - lol_m / lol_u if lol_u > 0 else 0.0
    repl = 4_00_000
    v = {k: FAIL_RATE[k] * red * (repl + FAIL_EXTRA[k]) for k in FAIL_RATE}
    items.append(dict(item="Avoided transformer failures", label="ASSUMED (A-DK-BC-02) · ageing SIMULATED_EXECUTION (IEC 60076-7)",
                      value_inr=v, unit="per year",
                      detail=f"Loss of life {lol_u:.0f} → {lol_m:.0f} h a year ({red:.0%} less); failure rate "
                             f"{FAIL_RATE['low']:.0%}/{FAIL_RATE['central']:.0%}/{FAIL_RATE['high']:.0%} a year taken to scale with it; "
                             f"₹{repl:,.0f} replacement + ₹{FAIL_EXTRA['low']:,}/{FAIL_EXTRA['central']:,}/{FAIL_EXTRA['high']:,} outage and works."))
    # 3. MERC DF / DSM credit
    verified_ok = a1["purchase"]["verified_inr"]["p10"] > 0
    items.append(dict(item="MERC demand-flexibility / DSM credit", label="ASSUMED (A-DK-BC-03; economics.VALUE dfpo is a MERC draft figure)",
                      value_inr={k: relief * r for k, r in DF_RS_KW.items()}, unit="per year",
                      detail=f"Event-day evening peak relief {relief:.1f} kW (simulation) × ₹{DF_RS_KW['low']:,}/{DF_RS_KW['central']:,}/"
                             f"{DF_RS_KW['high']:,} per kW-year.",
                      claimable=bool(verified_ok),
                      caveat=None if verified_ok else "Not claimable as it stands: the A1 M&V does not verify the reduction."))
    spread = dict(item="Purchase spread at IEX (A1)", label="REAL_PUBLIC prices · SIMULATED_EXECUTION",
                  simulated_inr=a1["purchase"]["true_reduction_inr"], verified_inr=a1["purchase"]["verified_inr"],
                  discom_net_simulated_inr=a1["discom_net_inr"]["net"],
                  note="Purchase-cost reduction is not DISCOM profit: ToD revenue given up and no-loss credits are subtracted in the net.")
    s300 = None
    try:
        from ..s300 import evaluator as EVL, service as SV
        e = EVL.economics(SV.active())
        s300 = dict(run_id=e["run_id"], days=e["days"], discom_net_inr=e["discom_net_28d"], bridge=e["discom_bridge"],
                    label="SYNTHETIC sites · REAL tariff · ASSUMED procurement prices (Surya300 evaluator, unchanged)",
                    note="The Surya300 base case: the DISCOM loses money over 28 days once retail and demand-charge revenue passed "
                         "to consumers is counted.")
    except Exception as ex:  # the package may be absent in a test environment
        s300 = dict(error=str(ex))
    pv = a1["transformer"]["provenance"]
    kit = EC.kit_cost(pv["ev_homes"], 0, 0, owned=True)   # software + the data gateway: devices already connected
    kit_bought = EC.kit_cost(pv["ev_homes"], 0, 0)
    import json
    ann = C.ROOT / "results" / "p_annual.json"
    eco = json.loads(ann.read_text(encoding="utf-8")).get("economics", {}) if ann.exists() else {}
    kit_cases = []
    for name, devices, key, n_ac, n_pump in (("EV homes", f"{pv['ev_homes']} EV", "ev_only_kit", 0, 0),
                                             ("All flexible loads", f"{pv['ev_homes']} EV + {pv['ac_controllers']} AC + {pv['pump_relays']} pump",
                                              "full_kit", pv["ac_controllers"], pv["pump_relays"])):
        for owned, case in ((True, "devices already connected: software + data gateway"),
                            (False, "connection hardware bought")):
            k = EC.kit_cost(pv["ev_homes"], n_ac, n_pump, owned=owned)
            e = eco.get(key + ("_owned" if owned else ""), {})
            kit_cases.append(dict(kit=name, case=case, devices=devices, capex_inr=k["capex_rs"],
                                  incentives_inr_yr=k["incentives_rs_yr"], net_before_fee_inr_yr=e.get("discom_net_before_fee_rs_yr"),
                                  payback_months=e.get("payback_months_headline")))
    yearly = [it for it in items if it["unit"] == "per year"]
    total = {k: sum(it["value_inr"][k] for it in yearly if it.get("claimable", True)) for k in ("low", "central", "high")}
    if_verified = {k: sum(it["value_inr"][k] for it in yearly) for k in ("low", "central", "high")}
    return dict(transformer=DT_ID, run_id=a1["run_id"], items=items, purchase_spread=spread, surya300_base_case=s300,
                recurring_assumed_value_inr=total, recurring_if_verified_inr=if_verified, kit=dict(capex_inr=kit["capex_rs"], incentives_inr_yr=kit["incentives_rs_yr"], bought_capex_inr=kit_bought["capex_rs"],
                         cases=kit_cases,
                         note="SuryaSetu is software; the only hardware is a data gateway at the transformer (ASSUMED ₹6,000), "
                              "which collects meter and device data and keeps the plan running if the cloud link drops. Where "
                              "homes already have connected devices (EV charger with OCPP or app control, Wi-Fi AC), nothing "
                              "else is bought; otherwise the DISCOM buys standard connection hardware from a vendor (ASSUMED "
                              "prices, suryasetu/economics.py). The saving is the same in both cases; that a maker's app "
                              "accepts a schedule is checked in the pilot."),
                per="one transformer (DT #4417), one year", label="ASSUMED values with ranges, beside simulated and verified figures")
