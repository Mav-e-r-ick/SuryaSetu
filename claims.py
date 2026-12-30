"""
Claims check: every number in the submitted ppt and YouNoodle description, against the integrated real-data prototype.

    python claims.py   ->  results/claims.json (the console's "Claims check" view opens on it)

Reads results/p_demo.json, p_annual.json, p_ev.json, p_data.json and openadr_live_log.json from run_prototype.py.

Status vocabulary (after the red-team review: nothing here is called "proven" until a field pilot measures it):
  VERIFIED     checked directly against real data (prices, forecast backtest), no modelled part
  MODELLED     the prototype reaches the number in simulation on real meters, real weather and real prices, but it
               rests on modelled parts (EV charging, device control, settlement) that only a field pilot can confirm
  DIFFERENT    the prototype measures it and the number differs (higher or lower); both are shown
  CORRECTED    the submitted figure used a wrong method; the corrected figure replaces it
  DESIGN RULE  a rule of the scheme (e.g. the no-loss credit), not evidence
  BUILT        the capability exists and runs; there is no number to compare
  PARTIAL      part of it is built; the rest is named
  SOURCED      a context fact taken from a cited source; not something a prototype can prove
  UPDATE       a newer figure exists than the one submitted
  NOT BUILT    not in the prototype
"""
from __future__ import annotations

import json
from pathlib import Path

R = Path(__file__).parent / "results"


def load(name):
    p = R / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def build():
    demo, ann, evh, data, oadr = (load("p_demo.json"), load("p_annual.json"), load("p_ev.json"), load("p_data.json"),
                                  load("openadr_live_log.json"))
    pilot, api = load("p_pilot.json"), load("api_demo.json")
    A = ann["annual"] if ann else None
    E = ann["economics"] if ann else None
    M = demo["mv"]
    B, S = M["baseline"], M["suryasetu"]
    pv = demo["meta"]["provenance"]
    nh = demo["meta"]["homes"]
    sc = A["scale_1lakh"] if A else {}
    rel = demo.get("reliability", {})
    g20 = next((g for g in rel.get("growth", []) if g["growth_pct"] == 20), None)
    iex = data["iex"] if data else None
    date = demo["meta"]["date"]
    c = []

    def add(group, where, claim, deck, proto, status, evidence):
        c.append(dict(group=group, where=where, claim=claim, deck=deck, prototype=proto, status=status, evidence=evidence))

    # ---------------- context (sourced) ----------------
    snap = iex["snapshot"] if iex else None
    add("Problem", "Slide 2 · description", "Midday price fell to ₹1.85/unit on 3 May 2026", "₹1.85",
        f"Real IEX snapshot 24 May 2026: midday {min(snap['mcp'][40:64]):.2f}–{max(snap['mcp'][40:64]):.2f} ₹/kWh" if snap else "—",
        "SOURCED", "Business Standard / Grid-India (deck); consistent with the real 24 May 2026 IEX snapshot")
    add("Problem", "Slide 2 · description", "4.2 GW short at 10:39 PM on 25 Apr 2026", "4.2 GW",
        f"DT #4417's real homes also peak late: {B['peak_time']} on the demo day", "SOURCED", "Business Standard / Grid-India (deck)")
    add("Problem", "Slide 2 · description", "2.3 TWh of solar curtailed", "2.3 TWh (2025)", "—", "SOURCED",
        "Ember via Argus; the source covers May–Dec 2025, so say “May–Dec 2025”")
    if iex:
        y = iex["years"]
        add("Problem", "Slide 3 · description", "Midday–evening price gap tripled since 2019, ₹2.5 → ₹7.5/kWh", "₹2.5 → ₹7.5 (June 2019 → June 2025)",
            f"Real IEX DAM, evening (18–23 h) minus midday (10–16 h), yearly mean: 2023 ₹{y['2023']['spread_mean']:.2f}, "
            f"2024 ₹{y['2024']['spread_mean']:.2f}, 2025 ₹{y['2025']['spread_mean']:.2f}",
            "SOURCED", "Deck chart (Ember). Our real data has no 2019; it confirms the gap widened about 50% from 2023 to 2025")
        add("Problem", "Description", "Evening units bought at ₹9–10", "₹9–10",
            f"Real IEX 24 May 2026: {sum(1 for v in snap['mcp'][72:96] if v >= 9)} of 24 blocks from 18:00 at ≥ ₹9 (cap ₹10). Not every day: "
            f"the 2025 evening average was ₹{y['2025']['evening']:.2f}, and the demo date in 2025 peaked at ₹{max(demo['price']):.2f}",
            "VERIFIED", "IEX DAM (real)")
    add("Problem", "Slide 4 · description", "27.9 GW new coal proposals in 2025; 107 GW in pre-construction", "27.9 / 107 GW", "—",
        "SOURCED", "Global Energy Monitor, Boom and Bust Coal 2026 (deck)")
    add("Problem", "Slide 3 · description", "50 lakh rooftop-solar homes", "50 lakh",
        f"{demo['meta']['rooftop_homes']} of {nh} homes on DT #4417 have modelled 3 kWp rooftop PV (real irradiance)", "SOURCED", "Deck (Aug 2026)")
    add("Problem", "Slide 4 · description", "1.3 million DT failures a year", "1.3 M", "—", "SOURCED",
        "Business Standard, 17 Nov 2025 (government committee)")
    add("Problem", "Description", "DISCOM accumulated losses ₹6.47 lakh crore", "₹6.47 lakh cr", "Newer figure: ₹6.9 lakh crore", "UPDATE",
        "Ministry of Power document cited by Zerodha Daily Brief, 9 Jul 2026")
    add("Problem", "Slide 4 · description", "5.28 crore smart meters installed", "5.28 cr (Dec 2025)", "Newer figure: 7.24 crore (30 Jun 2026)",
        "UPDATE", "Parliament reply via T&D India (from the project research doc)")

    # ---------------- the transformer ----------------
    add("Transformer", "Slide 6, 9", "DT #4417, 250 kVA, about 150 homes", "250 kVA · ~150 homes",
        f"250 kVA kept. Real homes draw less than the deck assumed, so the DT carries {nh} real homes before its worst real block "
        f"of 2020 reaches {data['worst_block_pct']:.0f}% of rating (150 real homes would load it to about 55%)" if data else "—",
        "DIFFERENT", f"{pv['real_meters']} real CEEW meters (Mathura, Bareilly), each used once before any repeats; repeats are the same "
        "home on a day 1–7 days away; no reading is scaled")
    add("Transformer", "Slide 6", "DT #4417 forecast at 92% loading at 19:30", "92% at 19:30",
        f"{date}: P50 {demo['forecast']['risk_pct']:.0f}% at {demo['forecast']['risk_time']} (P10–P90 "
        f"{demo['forecast']['risk_p10']:.0f}–{demo['forecast']['risk_p90']:.0f}%); the real peak came at {B['peak_time']}, {B['peak_loading_pct']:.0f}%",
        "DIFFERENT", "Level matches; the time does not. Real UP homes peak at 22:00–23:30 on late-night cooling, not 19:30. "
        "Forecaster trained on the DT's own 56 real days before the demo day")

    # ---------------- solution ----------------
    lk = demo.get("lake")
    add("Solution", "Slide 5, 7 · description", "Edge node at the DT reads RDSS smart meters (15-min), DLMS/COSEM (IS 16444)", "15-min reads",
        (f"All {lk['summary']['read']} meters on DT #4417 read as a DLMS/COSEM block load profile (OBIS 1.0.99.1.0.255) from simulated meters "
         f"serving the real readings; 96-block alignment and quality checks ({lk['summary']['usable']} usable); PDUs decode in the Gurux DLMS translator" if lk else
         f"The DT is built from {nh} homes' real 15-min smart-meter readings"),
        "PARTIAL", "suryasetu/dlms.py; HDLC/association/security and a physical meter not done")
    if lk:
        add("Solution", "Slide 7", "Secure, consent-tagged data lake", "consent-tagged",
            f"Households stored under keyed pseudonyms; reads filtered by purpose (grid operations / settlement / research) and logged: "
            + "; ".join(f"{x['purpose']}: {x['households']} returned, {x['refused']} refused" for x in lk["access_log"]),
            "BUILT", "suryasetu/lake.py (Parquet, DPDP-style purpose limitation); encryption at rest and key management not done")
    dv = demo["meta"]["devices"]
    add("Solution", "Slide 5 · description", "Smart relays on pumps, geysers, inverter chargers, EV chargers, AC pre-cooling", "5 load types",
        f"Controlled: {dv['ac']} ACs and {dv['pump']} pump/geyser relays, measured inside real meters; {dv['ev']} EV chargers (modelled). "
        "Inverter charging is inside the meters but cannot be separated, so it stays uncontrolled. ESP32 relay firmware; software relay over MQTT",
        "PARTIAL", "firmware/relay_esp32: relay in parallel with the household switch (it can only add a pre-run), default open, "
        "no-clock = hands off, MQTT credentials/TLS; host-compiled against stubs, not yet flashed or bench-tested on a load")
    add("Solution", "Slide 5 · description", "Scheduler moves use into solar hours, away from 6–11 PM, within comfort limits",
        "within comfort limits",
        f"{date}: {M['evening_kwh_shifted']:.0f} kWh out of 6–11 PM, +{M['solar_hours_kwh_added']:.0f} kWh in solar hours. Pumps and geysers "
        f"only run earlier, never later; ACs pre-cool only while the household runs them and may sit at most 1 °C above its own "
        f"setting, and any cooling borrowed that way is paid back afterwards "
        f"({demo['day']['ss']['warm_k_hours'] / max(dv['ac'], 1):.1f} °C·h per AC home that night); EV charge missed {demo['day']['ss']['unmet_ev_kwh']:.1f} kWh",
        "MODELLED", "simulate.py rolling optimiser; one-tap overrides absorbed. AC and pump/geyser loads are split out of whole-home "
        "meters by a heuristic (no appliance-level ground truth)")
    add("Solution", "Slide 7 · description", "Rolling optimiser every 15 minutes", "every 15 min",
        f"{96 // (demo['meta']['replan_minutes'] // 15)} re-plans on the demo day ({demo['meta']['replan_minutes']} min), each a 24-h LP over "
        f"{sum(dv.values())} devices; to keep run time down the year replay re-plans every {ann['meta']['replan_minutes'] if ann and 'meta' in ann else 60} min "
        "and the pilot cluster every 120 min (fewer re-plans = a smaller cut, so those results are conservative on this point)",
        "BUILT", "suryasetu/optimiser.py (HiGHS LP)")
    add("Solution", "Slide 8 · description", "Optimiser balances power-purchase cost, IEC 60076-7 ageing and comfort", "3 objectives",
        f"Objective = IEX cost + IEC 60076-7 ageing + overload guard + households' ToD bills + comfort; hot-spot "
        f"{B['hotspot_max_c']:.0f} → {S['hotspot_max_c']:.0f} °C", "BUILT", "optimiser.py, thermal.py")
    bat, nob = demo["mv_battery"]["day_peak_cut_kw"], M["day_peak_cut_kw"]
    add("Solution", "Description", "Optional shared battery at the DT adds firm backup", "optional",
        f"50 kWh / 25 kW battery in the optimiser: peak −{bat:.0f} kW with it vs −{nob:.0f} kW without on {date}",
        "MODELLED" if bat > nob + 2 else "BUILT", "Simulation only; backup during outages is not modelled")
    if oadr:
        n_rep = sum(1 for m in oadr["messages"] if m["what"].startswith("delivered"))
        add("Solution", "Slide 5, 7 · description", "DISCOM console; dispatchable MW over OpenADR", "OpenADR 2.0b",
            f"Live OpenADR 2.0b VTN↔VEN exchange from the demo-day result: registration, LOAD_DISPATCH event, opt-in, {n_rep} "
            "delivered-kW reports; console with DT heat-map", "PARTIAL",
            "tools/openadr_live.py (openleadr, local); " + (f"heat-map of {pilot['total']['dts'] + 1} transformers all run on real homes" if pilot else
                                                       "39 of 40 heat-map tiles are scaled from DT #4417"))
    add("Solution", "Slide 7", "Household app, WhatsApp and IVR", "app, WhatsApp, IVR",
        f"Meena's view on her real meter ({demo['meena']['meter']}, {demo['meena']['city']}); WhatsApp thread and IVR script generated "
        "in Hindi and English from her plan, reply grammar 1/2/3", "PARTIAL", "suryasetu/messages.py; sending needs a WhatsApp Business API and IVR vendor")
    nwo = len(demo.get("lineman", [])) + (len(pilot["lineman"]) if pilot else 0)
    add("Solution", "Slide 7", "Lineman app", "lineman app",
        f"Field view with {nwo} work orders generated from the run: pre-peak checks from the forecast, transformers still overloaded in the pilot, "
        "meter comms gaps from DLMS checks, rooftop back-feed, relays on local rules", "BUILT" if nwo else "NOT BUILT",
        "Console tab; two of the event types (relay silent, meter gaps) are simulated")
    add("Solution", "Slide 7 · description", "EcoStruxure ADMS / DERMS API", "integration",
        ("DER API (FastAPI, OpenAPI spec) exposing each transformer as a DER group: forecast, per-block flexibility, dispatch, M&V, consent-checked household plan; "
         + "; ".join(f"{c['call'].split(' {')[0]} → {c['summary']}" for c in api["calls"][2:4])) if api else "—",
        "PARTIAL" if api else "NOT BUILT", "suryasetu/api.py; shaped for EcoStruxure ADMS/DERMS, not certified; no sandbox access")
    gi = data.get("grid_india") if data else None
    add("Solution", "Slide 7", "Data from Grid-India schedules, Global Energy Monitor, PM Surya Ghar registry", "sources",
        (f"Grid-India 15-min all-India generation and state supply ({gi['period']}, {gi['days']} days, real) drive SLDC event days ({gi['stress_days']}) "
         f"and the CO₂ of each block; PM Surya Ghar state figures (MNRE, 20 Jul 2026) and RDSS meters rank pilot states. Global Energy Monitor was not "
         "reachable; the real CEA/Grid-India generation mix replaces it for the CO₂ baseline") if gi else "—",
        "PARTIAL" if gi else "NOT BUILT", "suryasetu/gridfeeds.py")

    # ---------------- impact per DT ----------------
    if A:
        add("Impact", "Slide 9 · description", "≈45 kW (≈25%) less evening peak per 250 kVA DT", "45 kW · 25%",
            f"Year on real data: −{A['peak_cut_kw_mean']:.0f} kW mean ({A['peak_cut_pct_mean']:.0f}%), −{A['peak_cut_kw_top20']:.0f} kW "
            f"({A['peak_cut_pct_top20']:.0f}%) on the heaviest fifth of days" + (f", {A['peak_cut_pct_heavy_days']:.0f}% on the "
            f"{A['heavy_days']} days whose uncontrolled peak is ≥ 150 kW" if A.get("heavy_days") else "") +
            f" (ratio of mean peaks {A.get('peak_cut_pct_ratio_of_means', A['peak_cut_pct_mean']):.0f}%); {date}: −{nob:.0f} kW ({M['day_peak_cut_pct']:.0f}%); "
            f"with the shared battery −{bat:.0f} kW",
            "MODELLED" if A["peak_cut_kw_mean"] >= 45 * 0.95 else "DIFFERENT",
            "Peak measured over the whole day: the real peak runs past midnight. EV charging gives most of it; real AC and pump/geyser "
            f"load adds little (EV-only kit: −{A['evonly_peak_cut_kw_mean']:.0f} kW mean)")
        add("Impact", "Slide 9 · description", "110 kWh/day moved into solar hours", "110 kWh/day",
            f"Year mean: {A['into_solar_kwh_day_mean']:.0f} kWh/day added in solar hours; {A['shifted_kwh_day_mean']:.0f} kWh/day out of 6–11 PM",
            "MODELLED" if A["into_solar_kwh_day_mean"] >= 104 else "DIFFERENT", f"{A['days']} real days of 2020, one a week")
        add("Impact", "Slide 9 · description", "₹1.65 lakh/yr DISCOM savings", "₹1.65 L/yr (₹5 spread × 300 days)",
            f"₹5 spread × 300 days: ₹{A['saving_5spread_rs_300d'] / 1e5:.2f} L; real IEX 2024 prices × 365 days: ₹{A['saving_iex_rs_yr'] / 1e5:.2f} L; "
            f"net of the households' ToD discount and no-loss credits: ₹{A['discom_net_after_tod_rs_yr'] / 1e5:.2f} L"
            + (f" (95% interval of the real-price figure ₹{A['saving_iex_rs_yr_ci95'][0] / 1e5:.2f}–{A['saving_iex_rs_yr_ci95'][1] / 1e5:.2f} L)"
               if A.get("saving_iex_rs_yr_ci95") else "") + ". The ₹5 spread × 300 days is the deck's method; the real-price line is the one to quote",
            "MODELLED" if A["saving_iex_rs_yr"] >= 1.65e5 * 0.95 else "DIFFERENT", "real IEX 2024 prices on the year replay")
        fk, ek = E["full_kit"], E["ev_only_kit"]
        pbd = A["payback_months_5spread_300d"]
        _m = lambda v: f"{v:.0f} months" if v else "does not pay back"
        add("Impact", "Slide 9 · description", "Payback ≈9 months on ₹1.2 lakh hardware", "≈9 months",
            f"Deck method (₹1.2 L kit, ₹5 spread × 300 d): {pbd:.1f} months. Real-price waterfall, EV-only kit "
            f"(₹{ek['kit']['capex_rs'] / 1e5:.2f} L): gross ₹{ek['gross_rs_yr'] / 1e3:.0f}k − ToD revenue ₹{ek['tod_loss_rs_yr'] / 1e3:.0f}k − credits "
            f"₹{ek['credit_rs_yr'] / 1e3:.0f}k = verified ₹{ek['verified_saving_rs_yr'] / 1e3:.0f}k − incentives & cloud ₹{ek['opex_rs_yr'] / 1e3:.0f}k → "
            f"payback {_m(ek['payback_months_bottom_up'])}, with SuryaSetu's {ek['fee_share'] * 100:.0f}% fee starting once the kit is repaid "
            f"({_m(ek['payback_months_after_fee'])} if it ran from day one). Full kit ({fk['kit']['devices']} devices, ₹{fk['kit']['capex_rs'] / 1e5:.2f} L): "
            f"{_m(fk['payback_months_bottom_up'])} before fee, {_m(fk['payback_months_after_fee'])} after",
            "MODELLED" if ek["kit"]["capex_rs"] <= 1.2e5 and (ek.get("payback_months_headline", ek["payback_months_after_fee"]) or 99) <= 9.5 else "DIFFERENT",
            "suryasetu/economics.py: device prices tagged PRICE/ASSUME; real IEX 2024 savings. A ₹1.2 L budget buys the EV-first kit, "
            "which delivers most of the peak cut; controlling every AC and pump as well costs far more than it adds")
        add("Impact", "Slide 9 · description", "4.5 GW of evening flexibility at 1 lakh DTs (> 4.2 GW shortfall)", "4.5 GW",
            f"{sc['evening_flex_gw']:.1f} GW (year mean), {sc['evening_flex_gw_summer']:.1f} GW (Apr–Sep)",
            "MODELLED" if sc["evening_flex_gw"] >= 4.3 else "DIFFERENT", "per-DT year mean × 1 lakh")
        add("Impact", "Slide 9 · description", "3.3 TWh/yr absorbed in solar hours (> 2.3 TWh curtailed)", "3.3 TWh/yr",
            f"{sc['solar_twh_yr']:.1f} TWh/yr", "MODELLED" if sc["solar_twh_yr"] >= 3.1 else "DIFFERENT", "into-solar kWh/day × 365 × 1 lakh")
        add("Impact", "Slide 9", "₹1,650 cr/yr DISCOM savings at 1 lakh DTs", "₹1,650 cr",
            f"₹{sc['discom_saving_cr_yr_5spread']:,.0f} cr (₹5 spread, 365 d); ₹{sc['discom_saving_cr_yr_iex']:,.0f} cr (real IEX)",
            "MODELLED" if sc["discom_saving_cr_yr_iex"] >= 1650 * 0.95 else "DIFFERENT", "")
        gm = A.get("co2_mt_1lakh_grid_mix")
        add("Impact", "Slide 9", "~3 Mt CO₂/yr avoided", "~3 Mt (0.92 t/MWh on every shifted kWh)",
            (f"~{gm:.2f} Mt/yr at 1 lakh DTs, using the real Grid-India intensity of each 15-min block (evening ~0.74, midday ~0.53, "
             "night ~0.76 t/MWh). Moving a kWh to midday saves only the difference in intensity; moving it to late night (EVs) can ADD CO₂"
             if gm is not None else "—"),
            "CORRECTED", f"The deck applied 0.92 t/MWh to every shifted kWh (~{sc['co2_mt_yr_upper']:.1f} Mt by that method); that method is withdrawn")
    add("Impact", "Slide 9", "Under 8% of DT meters already installed", "< 8%",
        "CEA reports 42% of distribution transformers metered (T&D India); the deck's < 8% should be restated as communicating smart "
        "DT meters under RDSS, or replaced by the CEA figure. 1 lakh DTs = 1.9% of the 52.5 lakh DT meters sanctioned under RDSS",
        "UPDATE", "CEA via T&D India; sanctioned count from the project research doc. The investor tab uses the CEA 42%")

    # ---------------- beneficiaries ----------------
    if A:
        add("Beneficiaries", "Slide 5 · description", "Households: 10–20% ToD savings on the use they shift", "10–20%",
            f"Year: {A['household_saving_pct_of_shifted']:.0f}% of the value of shifted use; {date}: {M['household_tod_saving_pct_of_shifted']:.0f}%. "
            f"Homes more than ₹1 worse off on a day: {A['hh_worse_off_material_mean']:.1f} of {A['hh_with_devices']} on average (worst ₹{A['hh_max_shortfall_rs']:.2f}); "
            f"a no-loss credit refunds every rupee, ₹{A['no_loss_credit_rs_yr']:,.0f}/yr per DT",
            "MODELLED" if 10 <= A["household_saving_pct_of_shifted"] else "DIFFERENT",
            "MoP ToD rules: solar hours −20%, peak +10% (domestic). Energy stored across midnight is counted in the day it is used")
        add("Feasibility", "Description", "Households pay nothing", "pay nothing",
            f"No-loss settlement: any home whose ToD bill rises is credited the difference; ₹{A['no_loss_credit_rs_yr']:,.0f}/yr per DT out of "
            f"₹{A['saving_iex_rs_yr']:,.0f}/yr purchase savings", "DESIGN RULE", "A settlement rule (mv.py), not evidence; its cost is subtracted in the DISCOM waterfall")
    if rel.get("growth"):
        rows = rel["growth"]
        txt = "; ".join(f"+{r['growth_pct']}% load: {r['baseline']['minutes']} → {r['suryasetu']['minutes']} outage min/home" for r in rows)
        add("Beneficiaries", "Slide 5 · description", "Households: fewer outages", "fewer outages",
            f"{date}: {rel['today']['baseline']['minutes']} → {rel['today']['suryasetu']['minutes']} min. As the same real homes' load grows: {txt}" +
            (f". Year: {A['outage_min_base_yr']:.0f} → {A['outage_min_ss_yr']:.0f} overload outage min/home; expected DT-failure outage "
             f"{A['failure_min_base_yr']:.0f} → {A['failure_min_ss_yr']:.0f} min/home" if A else ""),
            "MODELLED", "SCENARIO, assumption-driven: suryasetu/reliability.py treats ≥100% for 30 min as a 60-min load relief and ≥120% as a "
            "2-h trip, and failure risk as proportional to IEC ageing. At today's real load there are few or no overload outages to avoid")
    if A:
        add("Beneficiaries", "Slide 5 · description", "DISCOMs: longer transformer life", "longer life",
            f"Insulation life used per year {A['lol_base_h_yr']:.0f} → {A['lol_ss_h_yr']:.0f} h (−{A['lol_cut_pct']:.0f}%); hot-spot max "
            f"{A['hotspot_max_base']:.0f} → {A['hotspot_max_ss']:.0f} °C", "MODELLED", "IEC 60076-7, real 2020 temperatures; depends on the home count per DT and pf 0.8")
        host = ""
        if evh:
            sw = evh["sweep"]
            ok_b = max((s["share"] for s in sw if s["base_max_pct"] <= 100), default=0)
            ok_s = max((s["share"] for s in sw if s["ss_max_pct"] <= 100), default=0)
            host = f"; EV hosting on the heaviest real days: within nameplate up to {ok_b * 100:.0f}% EV homes without SuryaSetu, {ok_s * 100:.0f}% with it"
        add("Beneficiaries", "Description", "DISCOMs: deferred upgrades", "deferred upgrades",
            f"Hours above 80% rating per year {A['hours80_base_yr']:.0f} → {A['hours80_ss_yr']:.0f}" +
            (f"; at +20% load the DT peaks at {g20['baseline']['loading_pct']:.0f}% without and {g20['suryasetu']['loading_pct']:.0f}% with SuryaSetu" if g20 else "") + host,
            "MODELLED", "SCENARIO: load-growth test on the demo day and EV hosting sweep (EVs modelled, stochastic and hidden from the planner)")
        add("Feasibility", "Slide 7 · description", "Falls back to local rules when offline", "local rules",
            f"{date}: −{demo['mv_offline']['day_peak_cut_kw']:.0f} kW with no cloud; year mean −{A['offline_peak_cut_kw_mean']:.0f} kW", "MODELLED",
            "edge.py rules (pumps in staggered solar slots, EVs as late as possible before departure), mirrored in the ESP32 firmware")
    dep = M.get("deployable_baseline", {})
    mvv, mvh = load("mv_validation.json"), load("mv_heavy_investigation.json")
    if mvv and mvh:
        # M&V operating policy (approved 29 Nov 2026, suryasetu/mv_policy.py, docs/MV_OPERATING_POLICY.md)
        cm = mvv["event_day"]["S1"]["campaign_mean"]["window_avg_kw"]
        cp = mvh["campaigns"]["stage1"]
        add("Feasibility", "Description", "DISCOMs pay per verified kW; households pay nothing", "business model",
            "SIMULATED, not field-validated. Transformer-level M&V (Stage 1 event-day baseline) is eligible only for "
            "events committed day-ahead with a recorded forecast. In simulation a 20-day random campaign recovers the "
            f"{cm['mean_true']:.1f} kW evening reduction with {cm['bias']:+.1f} kW bias, 90% interval "
            f"{cm['mean_width']:.1f} kW wide, {cm['coverage_pct']:.1f}% coverage; with day-ahead forecast selection "
            f"{cp['forecast']['bias_kw']:+.1f} kW bias, {cp['forecast']['coverage_pct']:.0f}% coverage. "
            f"Intraday-triggered ({cp['intraday']['bias_kw']:+.1f} kW, {cp['intraday']['coverage_pct']:.0f}%) and "
            f"realised-peak-selected events ({cp['oracle']['bias_kw']:+.1f} kW, {cp['oracle']['coverage_pct']:.0f}%) "
            "are not certified. Same-day adjustments are not used for settlement. Household holdout is a proposed pilot "
            "method. A single day cannot be certified at transformer level",
            "PARTIAL", "mv_design.py (unchanged), mv_policy.py; docs/STAGE1_MV_REPORT.md, docs/STAGE35_MV_HEAVY_REPORT.md; "
            "the payment itself needs a DISCOM contract")
        c[-1]["superseded"] = [dict(
            date="2026-11-29",
            old_status="PARTIAL",
            old_prototype=f"M&V against a deployable regression baseline (the forecaster's P50): verification error "
                          f"{dep.get('verification_error_pct', 0):+.0f}% vs the replayed counterfactual",
            reason="Stage 1: a P50 forecast is not a regression baseline and max-to-max comparison is biased. Stage 3.5: "
                   "transformer-level estimates are biased when event days are chosen on same-day or realised load, so "
                   "eligibility is restricted to day-ahead committed events (docs/CLAIMS_REVISION_LOG.md)")]
    else:
        add("Feasibility", "Description", "DISCOMs pay per verified kW; households pay nothing", "business model",
            f"M&V against a deployable regression baseline (the forecaster's P50): verification error {dep.get('verification_error_pct', 0):+.0f}% vs the replayed counterfactual",
            "PARTIAL", "mv.py; the payment itself needs a DISCOM contract")
    if pilot:
        t = pilot["total"]
        add("Feasibility", "Slide 9", "Pilot: 10 DTs, ~1,500 homes, ~₹12 L hardware, ~₹16.5 L/yr savings", "10 DTs · ₹12 L · ₹16.5 L/yr",
            f"10 more transformers (100–400 kVA, 5–30% EV homes), {t['homes']:,} real homes: on their worst real day {t['overloaded_without']} were above nameplate "
            f"without SuryaSetu, {t['overloaded_with']} with it; ₹{t['saving_rs_yr'] / 1e5:.1f} L/yr at real IEX prices on an EV-first kit of ₹{t['ev_kit_rs'] / 1e5:.1f} L",
            "MODELLED" if t["saving_rs_yr"] >= 16.5e5 * 0.95 and t["ev_kit_rs"] <= 12e5 else "DIFFERENT", "run_prototype.py --stage pilot; 12 real days per DT x 365/12")
    add("Feasibility", "Slide 9", "MVP: digital twin of one DT and 150 homes, plus a live relay on a real load", "twin + live relay",
        f"DT #4417 running on {nh} real homes' meters, real weather and real prices; relay firmware and MQTT replay ready", "PARTIAL",
        "Bench test on a real load still to do")
    fb = data["forecast_backtest"] if data else None
    add("Caveat", "Slide 5, 7", "Per-transformer forecast with uncertainty bands", "96 blocks",
        f"{date}: error {demo['forecast']['wape_pct']:.0f}%, P10–P90 covered {demo['forecast']['p10_p90_coverage_pct']:.0f}% of blocks (target 80%)" +
        (f"; backtest on DT #4417, Jun–Dec 2020: {fb['wape_pct']:.0f}% error, {fb['p10_p90_coverage_pct']:.0f}% coverage, peak hour within 1 h on "
         f"{fb['peak_time_within_1h_pct']:.0f}% of days, with forecast (not measured) weather" if fb else ""),
        "DIFFERENT" if not fb or fb["p10_p90_coverage_pct"] < 75 else "VERIFIED",
        "The year replay plans on the previous 7 days' load (no ML) and still holds the DT under its rating")
    if data:
        cm, cb = data["cities"]["Mathura"], data["cities"]["Bareilly"]
        add("Caveat", "Slide 9 assumption", "0.3 kW shiftable evening load per home (0.74 kWh/day)", "0.3 kW/home",
            f"Measured in real UP homes: AC + pump/geyser-type spikes {cm['summer_evening_kwh_per_home_day']['ac'] + cm['summer_evening_kwh_per_home_day']['bursts']:.2f}"
            f"–{cb['summer_evening_kwh_per_home_day']['ac'] + cb['summer_evening_kwh_per_home_day']['bursts']:.2f} kWh/home/day in summer evenings, "
            "and it can move only a little (pre-cooling decays ~20%/h); EV charging closes the gap",
            "DIFFERENT", "suryasetu/households.py on CEEW meters")
    if evh and evh.get("variants"):
        v = {(x["variant"], x["share"]): x for x in evh["variants"]}
        parts = [f"{int(x['share'] * 100)}% EV homes: −{x['peak_cut_kw_mean']:.0f} kW" for x in evh["variants"] if x["variant"] == "mixed"]
        extra = []
        if ("2w_only", 0.15) in v:
            extra.append(f"two-wheelers only (15%): −{v[('2w_only', 0.15)]['peak_cut_kw_mean']:.0f} kW")
        if ("deterministic", 0.15) in v:
            extra.append(f"every EV identical every day (15%): −{v[('deterministic', 0.15)]['peak_cut_kw_mean']:.0f} kW")
        add("Caveat", "All impact numbers", "How much rests on modelled EVs", "—",
            "Mean peak cut on the heaviest real days by EV share: " + "; ".join(parts) + (". " + "; ".join(extra) if extra else ""),
            "MODELLED", "The 2020 meters contain no EV charging. EVs vary day to day (arrival ±45 min, energy ×0.6–1.4) and the planner sees "
            "only each vehicle's usual pattern until it plugs in. Real charge-session data from one RWA or e-rickshaw depot is the next step")
    counts = {}
    for x in c:
        counts[x["status"]] = counts.get(x["status"], 0) + 1
    return dict(claims=c, counts=counts)


if __name__ == "__main__":
    out = build()
    (R / "claims.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    for x in out["claims"]:
        print(f"{x['status']:10s} {x['claim'][:70]:70s} | {x['prototype'][:110]}")
    print(out["counts"])
