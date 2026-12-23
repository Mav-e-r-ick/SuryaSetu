"""
PPT-BCE-01 experiment runner: both benchmarks x price scenarios P0-P5 x cases A-H, matched-season replay,
participation sweep, Pareto curve, deck reconstruction, payback variants, break-evens, tornado, national scaling,
emissions, accounting reconciliation. Writes results/renewable_flexibility_experiment/ (internal/ is gitignored).

    python tools/rf_run.py            # full run (~6 min)
    python tools/rf_run.py --quick    # replay limited to 20 days (tests)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from suryasetu.econ import bess as BS                                              # noqa: E402
from suryasetu.econ import tariffs as TF                                           # noqa: E402
from suryasetu.econ.params import ParamSet                                         # noqa: E402
from suryasetu.experiments.renewable_flexibility import DT_H, STATUS               # noqa: E402
from suryasetu.experiments.renewable_flexibility import appraisal as AP           # noqa: E402
from suryasetu.experiments.renewable_flexibility import economics as EC           # noqa: E402
from suryasetu.experiments.renewable_flexibility import emissions as EM           # noqa: E402
from suryasetu.experiments.renewable_flexibility import flexible_loads as FX      # noqa: E402
from suryasetu.experiments.renewable_flexibility import inventory as INV          # noqa: E402
from suryasetu.experiments.renewable_flexibility import load_adapter as LA        # noqa: E402
from suryasetu.experiments.renewable_flexibility import market_data as MD         # noqa: E402
from suryasetu.experiments.renewable_flexibility import optimiser as OP           # noqa: E402
from suryasetu.experiments.renewable_flexibility import reconciliation as RC      # noqa: E402
from suryasetu.experiments.renewable_flexibility import renewable_profiles as RP  # noqa: E402
from suryasetu.experiments.renewable_flexibility import scaling as SCL            # noqa: E402
from suryasetu.experiments.renewable_flexibility import schemas as SC             # noqa: E402
from suryasetu.experiments.renewable_flexibility import sensitivity as SE         # noqa: E402
from suryasetu.experiments.renewable_flexibility import transformer as TR         # noqa: E402

OUT = ROOT / "results" / "renewable_flexibility_experiment"
INT = OUT / "internal"
REF_DATE = "06-20"                      # the load day's calendar date (load: 2020-06-20)


@dataclass(frozen=True)
class Price:
    name: str
    price: np.ndarray
    market: str
    label: str
    reference: str
    internal_only: bool
    classification: str
    kind: str = field(default="MARKET_PRICE")

    def public(self):
        d = dict(name=self.name, market=self.market, label=self.label, reference=self.reference,
                 classification=self.classification, internal_only=self.internal_only,
                 daily_mean_rs_kwh=float(self.price.mean()))
        if not self.internal_only:
            d.update(min=float(self.price.min()), max=float(self.price.max()))
        return d


def price_scenarios(M, P):
    out = {}
    out["P0_FLAT"] = Price("P0 flat 4.25 INR/kWh (CERC MMC FY2024-25 IEX DAM annual mean)", np.full(96, 4.25), "FLAT",
                           "flat benchmark - values shifting at zero", "FY2024-25 annual mean", False,
                           "REAL - OFFICIAL STATISTICS (annual mean)")
    pt = TF.p_tod(P)
    out["P1_ASSUMED_TOD"] = Price("P1 assumed wholesale ToD (Stage 11D P-TOD shape, mean 4.25)", pt.price, "ASSUMED",
                                  "SYNTHETIC / ASSUMED wholesale shape", "n/a", False, "SYNTHETIC / ASSUMED")
    for yr in (2025, 2024, 2023):
        out[f"P2_DAM_{yr}"] = Price(f"P2 IEX DAM {yr}-{REF_DATE}", M["DAM"].day(f"{yr}-{REF_DATE}"), "DAM",
                                    M["DAM"].label, f"{yr}-{REF_DATE} (non-contemporaneous with the 2020 load)", True,
                                    "REAL - MEASURED")
    out["P3_GDAM_2025"] = Price(f"P3 IEX G-DAM 2025-{REF_DATE}", M["GDAM"].day(f"2025-{REF_DATE}"), "GDAM",
                                M["GDAM"].label, f"2025-{REF_DATE}", True, "REAL - MEASURED")
    out["P4_RTM_2025"] = Price(f"P4 IEX RTM 2025-{REF_DATE}", M["RTM"].day(f"2025-{REF_DATE}"), "RTM", M["RTM"].label,
                               f"2025-{REF_DATE}", True, "REAL - MEASURED")
    dam = M["DAM"].price
    sel = dam[(dam.index.month == 6) & (dam.index.dayofweek >= 5)]
    out["P5_DAM_JUNE_WEEKEND_MEAN"] = Price(
        f"P5 seasonal replay: mean of {len(sel)} June weekend DAM days 2023-25 (load day is a Saturday)",
        sel.mean().to_numpy(float), "DAM", M["DAM"].label, "June 2023-2025, Sat/Sun", True,
        "REAL - MEASURED (averaged)")
    return out


def battery(P):
    per_kwh = BS.capex_inr(P, 1.0)[1]
    cyc = P.get("P_BESS_CYCLES")
    wear = per_kwh / (cyc * 0.8)
    return OP.Battery(100.0, 50.0, wear_rs_per_kwh=wear), dict(
        energy_kwh=100, power_kw=50, eta="0.95 / 0.95", soc_window="10-90 %", capex_inr_per_kwh=per_kwh,
        cycle_life=cyc, wear_rs_per_kwh_discharged=wear, classification="ASSUMED (Stage 11D BESS registry, read-only)",
        annualised=BS.route_a(P, 100.0))


def case_checks(T):
    out = []
    for k, c in T.items():
        for r in RC.run(c):
            out.append(dict(case=k, **r))
    return out


def ledger_for(case, bess_day=0.0, programme_day=0.0):
    bill = case["bills_all_homes"]["ASSUMED_base"]["total"]
    led = EC.ledgers(case["procurement"], bill, 0.0, programme_day, bess_day, case.get("battery_wear_rs", 0.0))
    return led, RC.ledger_check(led)


def day_value(case):
    """Procurement saving net of battery wear (INR/day)."""
    return -case["procurement"]["delta_procurement"] - case.get("battery_wear_rs", 0.0)


def run(quick=False):
    t0 = time.time()
    M, iex_sha = MD.load_markets()
    g, gcov, g_sha = RP.load()
    P = ParamSet.load()
    tariffs = {k: v for k, v in TF.household_cases(P).items() if k in ("ASSUMED_base", "TPDDL_DOM_base")}
    bat, bat_meta = battery(P)
    E, _ = LA.build_existing()
    N = LA.normalise(E)
    benches = {"EXISTING_ENGINE_RESULT": E, "NORMALISED_150_HOME_BENCHMARK": N}
    prices = price_scenarios(M, P)
    internal_curves = [p.price for p in prices.values() if p.internal_only]

    # ---------------- P0-P5 x benchmarks x A-H
    matrix, checks, cases_pub = {}, [], {}
    for bn, B in benches.items():
        for pn, pr in prices.items():
            T = TR.run_cases(B, pr, tariffs, battery=bat)
            ck = case_checks(T)
            for c in ("C", "D", "G"):
                led, lc = ledger_for(T[c])
                T[c]["ledgers"] = led
                ck.append(dict(case=c, **lc))
            checks += [dict(benchmark=bn, scenario=pn, **x) for x in ck]
            cases_pub[(bn, pn)] = T
            matrix.setdefault(bn, {})[pn] = {c: dict(
                day_value_rs=day_value(T[c]), evening_peak_kw=T[c]["evening_peak_kw"],
                evening_peak_reduction=T[c]["evening_peak_reduction"], shifted_kwh=T[c]["energy"]["shifted_kwh"],
                net_change_kwh=T[c]["energy"]["net_change_kwh"], effective_spread=T[c]["procurement"]["effective_spread"],
                label=T[c]["energy"]["label"]) for c in ("B", "C", "D", "G", "H")}
    PRIMARY = ("NORMALISED_150_HOME_BENCHMARK", "P2_DAM_2025")
    TP = cases_pub[PRIMARY]
    B = N
    base = B.baseline_import()

    # ---------------- matched-season replay (DAM, GDAM, RTM), same 2020 load
    rb = OP.solve(B.fixed_kw, B.devices, B.rating_kw, "evening_peak", window=TR.PPT_EVENING)
    cap = max(base[TR.PPT_EVENING].max() * 0.75, float(rb["import_kw"][TR.PPT_EVENING].max()) + 0.1)
    replay = {}
    for mk in ("DAM", "GDAM", "RTM"):
        df = M[mk].price
        days = df[df.index.month.isin([5, 6, 7])].index
        if quick:
            days = days[:: max(1, len(days) // 20)][:20]
        rows = []
        for d in days:
            p = Price(mk, df.loc[d].to_numpy(float), mk, M[mk].label, str(d.date()), True, "REAL - MEASURED")
            r = {}
            for cname, kw in (("C", dict(objective="cost")),
                              ("D", dict(objective="cost_with_peak_cap", window=TR.PPT_EVENING, peak_cap=cap)),
                              ("G", dict(objective="cost_with_peak_cap", window=TR.PPT_EVENING, peak_cap=cap,
                                         battery=bat))):
                if mk != "DAM" and cname != "C":
                    continue
                res = OP.solve(B.fixed_kw, B.devices, B.rating_kw, price=p, **kw)
                arb = EC.arbitrage(res["import_kw"], base, p)
                wear = float(res["battery"]["dis"].sum() * DT_H * bat.wear_rs_per_kwh) if "battery" in res else 0.0
                r[cname] = -arb["delta_procurement"] - wear
                r[cname + "_S"] = INV.decompose(res["import_kw"], base)["shifted_kwh"]
                r[cname + "_spread"] = arb["effective_spread"]
                INV.check(res, base, B.devices)
            rows.append(dict(date=str(d.date()), year=d.year, **r))
        rdf = pd.DataFrame(rows)
        summ = {}
        for c in ("C", "D", "G"):
            if c in rdf:
                v = rdf[c]
                summ[c] = dict(n_days=int(len(v)), mean=float(v.mean()), median=float(v.median()),
                               p10=float(v.quantile(.1)), p90=float(v.quantile(.9)), min=float(v.min()),
                               max=float(v.max()), share_le_0=float((v <= 0.01).mean()),
                               mean_effective_spread=float(rdf[c + "_spread"].mean()),
                               by_year={int(y): float(s.mean()) for y, s in rdf.groupby("year")[c]})
        replay[mk] = dict(summary=summ, n_days=int(len(rdf)))
        rdf.to_csv(INT / f"replay_daily_{mk}_INTERNAL.csv", index=False)
    if "G" in replay["DAM"]["summary"]:
        rd_ = pd.read_csv(INT / "replay_daily_DAM_INTERNAL.csv")
        replay["DAM"]["battery_increment_G_minus_D"] = dict(mean=float((rd_.G - rd_.D).mean()),
                                                            p10=float((rd_.G - rd_.D).quantile(.1)),
                                                            p90=float((rd_.G - rd_.D).quantile(.9)))

    # ---------------- participation sweep (primary scenario)
    pr = prices["P2_DAM_2025"]
    part = []
    for share in (0.3, 0.6, 0.9, 1.0):
        en, homes = FX.enrolled_subset(B.devices, share)
        T = TR.run_cases(B, pr, tariffs, battery=None, enrolled=en, enrolled_homes=homes)
        for x in case_checks(T):
            checks.append(dict(benchmark=PRIMARY[0], scenario=f"participation_{share}", **x))
        part.append(dict(share=share, homes=len(homes), devices=len(en), C_day_value=day_value(T["C"]),
                         D_day_value=day_value(T["D"]), B_evening_peak_reduction=T["B"]["evening_peak_reduction"],
                         D_shifted_kwh=T["D"]["energy"]["shifted_kwh"],
                         participants_bill_ToD=T["C"]["bills_participants"]["ASSUMED_base"],
                         participants_bill_flat=T["C"]["bills_participants"]["TPDDL_DOM_base"]))

    # ---------------- Pareto: procurement cost vs evening peak cap
    pk0, pkmin = float(base[TR.PPT_EVENING].max()), float(rb["import_kw"][TR.PPT_EVENING].max())
    pareto = []
    for cap_ in np.linspace(pkmin + 0.05, pk0, 9):
        res = OP.solve(B.fixed_kw, B.devices, B.rating_kw, "cost_with_peak_cap", price=pr, window=TR.PPT_EVENING,
                       peak_cap=float(cap_))
        arb = EC.arbitrage(res["import_kw"], base, pr)
        dec = INV.decompose(res["import_kw"], base)
        pareto.append(dict(evening_peak_cap_kw=float(cap_), evening_peak_kw=float(res["import_kw"][TR.PPT_EVENING].max()),
                           peak_reduction=1 - float(res["import_kw"][TR.PPT_EVENING].max()) / pk0,
                           day_value_rs=-arb["delta_procurement"], net_change_kwh=dec["net_change_kwh"]))

    # ---------------- deck reconstruction and payback variants
    deck = FX.ppt_arithmetic()
    E_ = TP["E"]
    D_ = TP["D"]
    dv = day_value(D_)
    rep = replay["DAM"]["summary"]["D"]
    payback = dict(
        deck_model=dict(net_rs_year=deck["net_rs_year"], payback_months=deck["payback_months"],
                        status="DECK ARITHMETIC (hypothesis)"),
        deck_block_valued_at_P2=dict(day_value=E_["ppt_abstract"]["value_rs_at_price"],
                                     note="abstract lossless 110.25 kWh block at this day's top/bottom blocks"),
        one_day=dict(day_value_rs=dv, status="ONE_DAY", source="case D, normalised benchmark, DAM 2025-06-20"),
        replay_distribution=dict(rep, status="REPLAY_DISTRIBUTION",
                                 note="same 2020 load replayed over May-Jul 2023-25 DAM days; non-contemporaneous"),
        conditional_300_day=dict(
            one_day=dict(AP.conditional_annual(dv, 300, "ASSUMPTION_FLAGGED_ILLUSTRATION"),
                         payback=AP.simple_payback_months(120000, dv * 300 - 12000)),
            replay_mean=dict(AP.conditional_annual(rep["mean"], 300, "ASSUMPTION_FLAGGED_ILLUSTRATION"),
                             payback=AP.simple_payback_months(120000, rep["mean"] * 300 - 12000))),
        annual=AP.annual_gate(),
        breakeven_spread=dict(
            deck_kwh_9_4_months=AP.breakeven_spread(120000, 12000, 110.25, 300, deck["payback_months"]),
            physical_9_4_months=SE.breakeven_spread_physical(D_["energy"]["shifted_kwh"],
                                                             D_["energy"]["net_change_kwh"],
                                                             D_["procurement"]["price_of_increases"], 120000, 12000,
                                                             300, deck["payback_months"]),
            physical_60_months=SE.breakeven_spread_physical(D_["energy"]["shifted_kwh"],
                                                            D_["energy"]["net_change_kwh"],
                                                            D_["procurement"]["price_of_increases"], 120000, 12000,
                                                            300, 60),
            observed_effective_spread=D_["procurement"]["effective_spread"],
            label="CONDITIONAL on 300 days"),
        max_affordable_capex=dict(
            one_day_9_4_months=AP.max_affordable_capex(dv, 300, 12000, deck["payback_months"]),
            one_day_60_months=AP.max_affordable_capex(dv, 300, 12000, 60),
            replay_mean_60_months=AP.max_affordable_capex(rep["mean"], 300, 12000, 60),
            label="CONDITIONAL on 300 days; software 12,000/yr"))
    need = lambda months: (120000 / (months / 12) + 12000) / 300
    payback["breakeven_participation"] = dict(
        need_day_rs_9_4_months=need(deck["payback_months"]), need_day_rs_60_months=need(60),
        share_9_4_months=SE.breakeven_participation([(r["share"], r["D_day_value"]) for r in part],
                                                    need(deck["payback_months"])),
        share_60_months=SE.breakeven_participation([(r["share"], r["D_day_value"]) for r in part], need(60)),
        note="None = not reached even at 100 % participation")

    # ---------------- deterministic sensitivity
    deck_rng = dict(
        day_value=(150 * 0.15 * 2.45 * 5.0, 150 * 0.45 * 2.45 * 5.0, "DISCOM/vendor", "ASSUMED kW/home 0.15-0.45"),
        days=(200, 365, "DISCOM", "ASSUMED"), capex=(200000.0, 80000.0, "vendor/DISCOM", "ASSUMED"),
        software=(24000.0, 6000.0, "vendor", "ASSUMED"))
    deck_tornado = SE.tornado(dict(day_value=deck["shifted_kwh_day"] * 5.0, days=300, capex=120000.0,
                                   software=12000.0), {k: v for k, v in deck_rng.items()})
    phys_rng = dict(day_value=(rep["p10"], rep["p90"], "DISCOM (market)", "replay p10/p90 (REAL prices, 2020 load)"),
                    days=(200, 365, "DISCOM", "ASSUMED"), capex=(200000.0, 80000.0, "vendor/DISCOM", "ASSUMED"),
                    software=(24000.0, 6000.0, "vendor", "ASSUMED"))
    phys_tornado = SE.tornado(dict(day_value=rep["mean"], days=300, capex=120000.0, software=12000.0), phys_rng)
    deck_spread_sens = {f"spread_{s}": AP.simple_payback_months(120000, 110.25 * 300 * s - 12000)
                        for s in (2.0, 3.0, 4.0, 5.0, 6.0)}

    # ---------------- national scaling
    Bn = TP["B"]
    per_kw = float(base[TR.PPT_EVENING].max() - Bn["evening_peak_kw"])
    nat = dict(deck_theoretical=deck["national"],
               deck_value_check=dict(note="deck: 3.31 TWh x 5 INR = 1,654 crore; CO2 at 0.92 (legacy, rejected)"),
               physical={c: SCL.national(per_kw, D_["energy"]["shifted_kwh"], max(0.0, D_["procurement"]["effective_spread"]),
                                         case=c, net_energy_kwh_day=D_["energy"]["net_change_kwh"])
                         for c in ("low", "base", "high")},
               deck_inputs_derated={c: SCL.national(45.0, 110.25, 5.0, case=c) for c in ("low", "base", "high")})

    # ---------------- emissions
    mh = RP.month_hour(g)
    jun = mh.loc[6]
    tot = jun[["solar_mw", "wind_mw", "thermal_mw", "hydro_mw", "gas_mw", "nuclear_mw"]].sum(axis=1)
    th = jun.thermal_mw / tot
    emis = dict(factor_used="CEA v21 weighted average 0.710 tCO2/MWh (low 0.512 / high 0.961)",
                legacy_0_92="REJECTED",
                per_dt_day_tco2={c: EM.grid_tco2(D_["energy"]["net_change_kwh"], EM.EF[c]) for c in EM.EF},
                per_dt_day_battery_case_tco2=EM.grid_tco2(TP["G"]["energy"]["net_change_kwh"]),
                interpretation="average factor moves CO2 with NET energy only; shifting with losses adds CO2",
                marginal=EM.marginal(),
                diagnostic_thermal_share_june=dict(solar_hours_10_16=float(th.loc[10:15].mean()),
                                                   evening_18_23=float(th.loc[18:22].mean()),
                                                   source="Grid-India 2025-26 average mix (descriptive only)"))

    # ---------------- economics views (primary)
    views = {}
    for c in ("C", "D", "G"):
        x = TP[c]
        bess_day = bat_meta["annualised"]["base"]["daily_equivalent_inr"] if c == "G" else 0.0
        led, _ = ledger_for(x, bess_day=bess_day, programme_day=(120000 / 10 + 12000) / 365)
        views[c] = dict(wholesale=x["procurement"], retail_bills_all=x["bills_all_homes"],
                        retail_bills_participants=x["bills_participants"], ledgers=led,
                        battery_wear_rs=x.get("battery_wear_rs", 0.0),
                        battery_annualised_daily_equivalent_rs=bess_day)
    views["battery_vs_battery_free"] = dict(
        increment_day_rs_net_of_wear=TP["G"]["battery_increment_vs_F_rs"],
        battery_annualised_daily_equivalent_rs=bat_meta["annualised"]["base"]["daily_equivalent_inr"],
        replay=replay["DAM"].get("battery_increment_G_minus_D"),
        verdict_basis="operating increment vs annualised availability cost (never multiplied from one day)")

    acc_ok = all(c["ok"] for c in checks)
    return dict(M=M, iex_sha=iex_sha, g_sha=g_sha, gcov=gcov, benches=benches, prices=prices, matrix=matrix,
                checks=checks, acc_ok=acc_ok, cases=cases_pub, primary=PRIMARY, replay=replay, participation=part,
                pareto=pareto, deck=deck, payback=payback, deck_tornado=deck_tornado, phys_tornado=phys_tornado,
                deck_spread_sens=deck_spread_sens, national=nat, emissions=emis, views=views, bat_meta=bat_meta,
                internal_curves=internal_curves, runtime_s=time.time() - t0, peak_cap=cap)


ENV_COMMON = dict(
    data_provenance="Engine 2 residential model (84 CEEW UP meters, 2020-06-20; read-only) + IEX DAM/G-DAM/RTM 15-min "
                    "(third-party copy, INTERNAL) + Grid-India PSP mix 2025-26 + Stage 11D parameter registry "
                    "(read-only)",
    reference_period="load 2020-06-20; prices 2023-2025 replayed by calendar date / season (NON-CONTEMPORANEOUS)",
    source_year="load 2020; prices 2023-2025; generation 2025-26; tariffs DERC FY2020-21 / ASSUMED",
    geographic_scope="one modelled 150-home 250 kVA residential DT (not a deployed TPDDL transformer); all-India "
                     "exchange prices",
    temporal_resolution="15 min, one day",
    energy_balance="per-block balance <= 1e-5 kW; D, I, S, N decomposition; terminal inventories restored",
    physical_constraints="import <= 200 kW (250 kVA x 0.8 pf ASSUMED); AC comfort debt / decay; pump run-ahead only; "
                         "EV energy by 07:30 departure; battery SoC 10-90 %, eta 0.95/0.95, terminal SoC >= start",
    uncertainty="single load day; replay distribution over May-Jul 2023-25 price days; deterministic low/base/high",
    limitations=["one 2020 load day (Uttar Pradesh meters) used for a Delhi/TPDDL framing",
                 "prices non-contemporaneous with the load", "normalised benchmark is SYNTHETIC (own load scaled)",
                 "no network (voltage/phase) model; no OpenDSS", "no live device control; no customer behaviour data",
                 "annual results NOT_COMPUTED"])


def write(R):
    for sub in ("transformer_cases", "price_scenarios", "national_sensitivity", "reconciliation", "reports",
                "data_audit", "internal"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)
    IC = R["internal_curves"]

    def dump(path, obj, **env):
        doc = SC.round_floats(SC.envelope(**dict(ENV_COMMON, **env), **obj) if env is not None else obj)
        SC.scan_public(doc, IC)
        Path(path).write_text(json.dumps(doc, indent=1, sort_keys=True, default=str), encoding="utf-8")

    pm = "P0 flat; P1 ASSUMED ToD; P2 IEX DAM; P3 IEX G-DAM (GREEN_MARKET_PRICE_REFERENCE - NOT " \
         "TOTAL_DISCOM_PROCUREMENT_COST); P4 IEX RTM; P5 DAM seasonal mean"
    for (bn, pn), T in R["cases"].items():
        dump(OUT / "transformer_cases" / f"{bn}__{pn}.json", dict(benchmark=bn, scenario=pn,
                                                                    price=R["prices"][pn].public(), cases=T),
             price_market_type=R["prices"][pn].market + " - " + R["prices"][pn].label,
             assumptions=["cases A-H per transformer.py", "retail tariffs only for bills"],
             evidence_class=f"MODELLED dispatch; {R['benches'][bn].meta['evidence']}; price "
                            f"{R['prices'][pn].classification}")
    dump(OUT / "price_scenarios" / "price_matrix.json",
         dict(scenarios={k: p.public() for k, p in R["prices"].items()}, matrix=R["matrix"]),
         price_market_type=pm, assumptions=["day value = procurement saving net of battery wear"],
         evidence_class="MODELLED dispatch x REAL / ASSUMED prices")
    inv = {bn: dict(meta=b.meta, inventory=LA.inventory_summary(b), baseline_evening_peak_kw=float(
        b.baseline_import()[TR.PPT_EVENING].max()), baseline_day_peak_kw=float(b.baseline_import().max()),
        baseline_kwh_day=float(b.baseline_import().sum() * DT_H)) for bn, b in R["benches"].items()}
    dump(OUT / "transformer_results.json", dict(
        benchmarks=inv, primary=dict(benchmark=R["primary"][0], scenario=R["primary"][1],
                                     cases=R["cases"][R["primary"]]),
        replay=R["replay"], participation=R["participation"], pareto=R["pareto"], economics_views=R["views"],
        battery=R["bat_meta"], peak_cap_used_kw=R["peak_cap"]),
         price_market_type=pm, assumptions=["0.3 kW/home deck base is NOT imposed on the device model; the devices "
                                            "define what can move", "participation subsets whole homes, seed 4417"],
         evidence_class="MODELLED dispatch on EXISTING_ENGINE_RESULT and NORMALISED_150_HOME_BENCHMARK (SYNTHETIC)")
    dump(OUT / "national_sensitivity" / "national_scaling.json", dict(national=R["national"], emissions=R["emissions"]),
         price_market_type="effective spread of case D (DAM 2025-06-20) / deck 5 INR",
         assumptions=["all derating factors ASSUMED (no national evidence)", "100,000 DTs from the deck"],
         evidence_class="ASSUMPTION-DRIVEN SENSITIVITY - not a forecast")
    dump(OUT / "national_sensitivity" / "sensitivity.json", dict(
        deck_tornado=R["deck_tornado"], physical_tornado=R["phys_tornado"], deck_spread_sensitivity=R["deck_spread_sens"],
        payback=R["payback"]), price_market_type="DAM replay / deck 5 INR",
         assumptions=["paybacks are CONDITIONAL N-day illustrations", "ranges ASSUMED unless noted"],
         evidence_class="DETERMINISTIC SENSITIVITY")
    dump(OUT / "reconciliation" / "accounting_checks.json", dict(checks=R["checks"], all_ok=R["acc_ok"],
                                                                  n_checks=len(R["checks"])),
         price_market_type=pm, assumptions=[], evidence_class="ACCOUNTING CHECKS")
    bcr = reconciliation_table(R)
    dump(OUT / "business_case_reconciliation.json", dict(table=bcr, deck=R["deck"]),
         price_market_type="DAM primary; G-DAM reference; RTM sensitivity; retail separate",
         assumptions=["deck values are hypotheses"], evidence_class="RECONCILIATION")
    files = sorted(p for p in OUT.rglob("*") if p.is_file() and "internal" not in p.parts and "reports" not in p.parts
                   and p.name != "manifest.json")
    man = dict(experiment="PPT-BCE-01", status=STATUS, branch="experiment/renewable-price-flexibility",
               base_commit="11a7237 (stage11d)", inputs=dict(iex_sha256=R["iex_sha"], grid_sha256=R["g_sha"]),
               accounting_all_ok=R["acc_ok"], n_checks=len(R["checks"]), runtime_s=round(R["runtime_s"], 1),
               files={str(p.relative_to(OUT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
               internal_dir="internal/ (gitignored: IEX-derived curves, replay day series)")
    (OUT / "manifest.json").write_text(json.dumps(man, indent=1, sort_keys=True), encoding="utf-8")
    return man


def reconciliation_table(R):
    TP = R["cases"][R["primary"]]
    D_, E_, B_ = TP["D"], TP["E"], TP["B"]
    deck, pb, rep = R["deck"], R["payback"], R["replay"]["DAM"]["summary"]
    pk0 = R["benches"][R["primary"][0]].baseline_import()[TR.PPT_EVENING].max()
    rows = [
        ("150 homes per 250 kVA DT", "deck config", "engine DT built with 150 homes / 250 kVA (config [DECK])",
         "VERIFIED", "model input, not field data"),
        ("0.3 kW flexible per home (45 kW)", "deck assumption",
         f"device inventory supports {E_['physical']['max_evening_kw_reduction']:.1f} kW evening-peak reduction "
         f"({E_['physical']['max_evening_kw_reduction'] / 150:.3f} kW/home)", "NOT VERIFIED", "devices define flexibility"),
        ("shift 2.45 h -> 110.25 kWh/day", "deck assumption",
         f"max evening energy removable {E_['physical']['max_evening_kwh_removable']:.1f} kWh with "
         f"{E_['physical']['net_energy_change_at_max_kwh']:+.1f} kWh net extra energy", "PARTIAL" if
         E_['physical']['max_evening_kwh_removable'] > 30 else "NOT VERIFIED", "terminal inventories restored"),
        ("evening peak 180 -> 135 kW (25 %)", "deck assumption",
         f"normalised benchmark 180 kW -> {B_['evening_peak_kw']:.1f} kW ({B_['evening_peak_reduction']:.1%})",
         "NOT VERIFIED" if not E_['physical']['feasible_25pct'] else "VERIFIED", "180 kW is a SYNTHETIC normalisation"),
        ("energy 'saved'", "deck implies saving", f"case D net energy {D_['energy']['net_change_kwh']:+.1f} kWh "
         f"({D_['energy']['label']})", "NOT VERIFIED", "shifting moves energy; losses add energy"),
        ("INR 5/kWh spread", "deck assumption",
         f"case D effective spread {D_['procurement']['effective_spread']:.2f} INR/kWh (DAM 2025-06-20); "
         f"replay mean {rep['D']['mean_effective_spread']:.2f}", "CONDITIONAL", "see market analysis for frequency"),
        ("300 days/year", "deck assumption", "annual NOT_COMPUTED (one load day)", "NOT VERIFIED",
         "conditional illustration only"),
        ("INR 1,65,375/yr gross", "110.25 x 300 x 5",
         f"one day {pb['one_day']['day_value_rs']:.0f} INR; replay mean {rep['D']['mean']:.0f} INR/day; x300 = "
         f"{rep['D']['mean'] * 300:,.0f} (CONDITIONAL)", "NOT VERIFIED", ""),
        ("INR 12,000/yr software, INR 1,20,000 capex", "deck assumption", "not evidenced; used as given",
         "NOT VERIFIED", "ASSUMED"),
        ("payback ~9.4 months", "deck arithmetic",
         f"CONDITIONAL replay-mean 300-day payback: "
         f"{pb['conditional_300_day']['replay_mean']['payback']['months'] or 0:.1f} months "
         f"({pb['conditional_300_day']['replay_mean']['payback']['status']})", "NOT VERIFIED", ""),
        ("national 4.5 GW / 3.31 TWh / INR 1,650 crore", "100,000 DTs x deck",
         f"base derated physical: {R['national']['physical']['base']['deliverable_coincident_gw']:.2f} GW coincident, "
         f"{R['national']['physical']['base']['shifted_twh_moved_not_saved']:.3f} TWh moved, "
         f"{R['national']['physical']['base']['procurement_value_crore_conditional']:.0f} crore (CONDITIONAL)",
         "NOT VERIFIED", "all derating factors ASSUMED"),
        ("~3 Mt CO2 (0.92)", "legacy factor", "0.92 rejected; average factor gives CO2 change with net energy "
         f"({R['emissions']['per_dt_day_tco2']['base'] * 1000:+.1f} kgCO2/DT-day, an increase if positive); marginal "
         "NOT_COMPUTED", "NOT VERIFIED", ""),
        ("solar hours are cheap", "deck premise",
         "IEX DAM solar-window mean below evening mean on most days (see price_profiles.json)", "VERIFIED",
         "REAL market records 2023-25"),
    ]
    return [dict(claim=a, deck_assumption=b, experiment_result=c, status=d, note=e) for a, b, c, d, e in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    R = run(quick=a.quick)
    man = write(R)
    TP = R["cases"][R["primary"]]
    print(json.dumps(dict(accounting_ok=R["acc_ok"], checks=len(R["checks"]), runtime=round(R["runtime_s"], 1),
                          D=day_value(TP["D"]), C=day_value(TP["C"]), G=day_value(TP["G"]),
                          B_red=TP["B"]["evening_peak_reduction"], replay=R["replay"]["DAM"]["summary"]["D"]["mean"]),
                     default=float))
    if not R["acc_ok"]:
        bad = [c for c in R["checks"] if not c["ok"]][:5]
        raise SystemExit(f"ACCOUNTING FAILED {bad}")
    return man


if __name__ == "__main__":
    main()
