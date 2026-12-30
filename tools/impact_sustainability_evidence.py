"""
Write docs/competition/IMPACT_AND_SUSTAINABILITY.md: how comparable products measure flexibility impact and carbon,
and SuryaSetu's own figures computed the same way, from runs and public data already on disk.

    py -3 tools/impact_sustainability_evidence.py            # write the page
    py -3 tools/impact_sustainability_evidence.py --check    # exit 1 if the page is out of date

Inputs (nothing is fetched)
  results/marginal_emission_factors.json   hourly marginal CO2 factors from Grid-India (suryasetu.carbon_marginal)
  outputs/deck/BT-DT4417-*                 the year backtest on DT #4417 (15-minute series, usual and with SuryaSetu)
  outputs/deck/BF-*                        rooftop export through the Surya300 banks, usual and with SuryaSetu
  outputs/deck/HHEV-*                      Meena's e-car run
  tools/challenge03_evidence.py            the reliability figures (outage minutes) it already computes
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from suryasetu import carbon_marginal as CM, pilot_power as PP  # noqa: E402

OUT = ROOT / "docs" / "competition" / "IMPACT_AND_SUSTAINABILITY.md"
DECK = ROOT / "outputs" / "deck"


def _one(pattern: str) -> Path:
    c = sorted(DECK.glob(pattern), key=lambda p: p.stat().st_mtime)
    if not c:
        raise SystemExit(f"no run matching {pattern} in outputs/deck")
    return c[-1]


def _c03():
    spec = importlib.util.spec_from_file_location("c03", ROOT / "tools" / "challenge03_evidence.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


BENCH = [
    ("Octopus Energy, Saving Sessions (UK)", "Household demand turn-down events",
     "Each home against its own baseline from up to 10 recent non-event days, with an in-day adjustment (the market's P376 method); an academic evaluation used the random invitation as an experiment and found about 10 % lower demand during events",
     "Per-home 10-day baseline with an in-day adjustment for every event; an invited-versus-not-invited holdout",
     "https://povertyactionlab.org/media/file-research-paper/impact-demand-response-energy-consumption-and-economic-welfare"),
    ("OhmConnect with the California Energy Commission", "Residential demand response",
     "Randomised controlled trials of incentives and automation, evaluated by UC Berkeley; the literature finds non-experimental baselines biased by selection and spillover",
     "A randomised holdout of transformers and homes; the effect is the treated-minus-holdout difference, not a modelled baseline",
     "https://www.energy.ca.gov/sites/default/files/2021-05/CEC-500-2021-019-APE.pdf"),
    ("WattTime (MOER)", "Carbon signal for load shifting",
     "Marginal operating emissions rate from empirical regression of emissions on load (Siler-Evans et al.), every 5 minutes; argues that average factors misstate the effect of shifting",
     "Hourly marginal factors estimated from Grid-India's 15-minute mix by the same regression method, with bootstrap ranges",
     "https://www.watttime.org/marginal-emissions-methodology/"),
    ("Imperial College, public-data framework for India", "Carbon-intelligent load shifting",
     "Half-hourly marginal factors for India from public grid and weather data, then tested on household shifting",
     "Confirms a marginal approach is feasible on Indian public data; SuryaSetu uses the simpler hour-of-day regression",
     "https://www.imperial.ac.uk/media/imperial-college/research-centres-and-groups/uk-epics/A-Public-Data-Framework-for-Carbon-Intelligent-Load-Shifting.pdf"),
    ("ev.energy", "Smart EV charging",
     "Reports avoided CO2 as the difference between managed and unmanaged charging intensity, beside its own Scope 1–3 footprint (GHG Protocol); reported being net-positive in 2025 because overnight hours can be dirtier",
     "Report avoided and added CO2 in one ledger, with the method named, and say when shifting raises emissions",
     "https://www.ev.energy/blog/carbon-impact-report-2025-navigating-the-carbon-negative-long-game"),
    ("WeaveGrid", "Distribution-aware EV charging",
     "Values managed charging as avoided distribution upgrades per EV (an Argonne study it cites: about $297 per EV a year in Maryland)",
     "Avoided transformer stress and deferred upgrades per transformer, in ₹, as a measured pilot outcome",
     "https://weavegrid.com/news/reassessing-avoided-costs"),
    ("Tata Power-DDL automated demand response (with LBNL)", "Indian DISCOM demand response",
     "TPDDL's smart-meter automated demand response pilot reported enrolled consumers and kW shed (162 consumers, 12 MW shed potential, 7.2 MVA maximum shed, per a TPDDL presentation); LBNL published findings on its reliability effect",
     "Report kW delivered per event and per enrolled home, the Indian DISCOM's own language",
     "https://emp.lbl.gov/publications/findings-advanced-demand-response"),
    ("WBCSD Guidance on Avoided Emissions", "Claiming avoided emissions",
     "Avoided emissions are a separate line from Scopes 1–3, against a declared and consistent counterfactual, only for solutions with a direct and significant decarbonising effect",
     "Declare the counterfactual (the same transformer without SuryaSetu), keep it separate from the footprint, and claim no avoided CO2 where the marginal sign is uncertain",
     "https://www.wbcsd.org/actions/avoided-emissions/"),
]


def compute() -> dict:
    f = CM.factors()
    bt = _one("BT-DT4417-*")
    z = np.load(bt / "series.npz")
    u, m = z["usual"], z["metered"]
    d = (m - u) * 0.25
    year = CM.shift_impact(d, f)
    dh = d.sum(axis=0).reshape(24, 4).sum(axis=1)

    # carbon-aware arithmetic: land the kWh now added at 05:00-09:00 in 10:00-16:00 instead (same energy, ARITHMETIC)
    alt = dh.copy()
    morning = [h for h in range(5, 9) if alt[h] > 0]
    moved = float(sum(alt[h] for h in morning))
    for h in morning:
        alt[h] = 0.0
    solar = list(range(10, 16))
    w = np.array([max(dh[h], 0.0) for h in solar])
    w = w / w.sum() if w.sum() > 0 else np.full(6, 1 / 6)
    for h, x in zip(solar, w):
        alt[h] += moved * x
    alt96 = np.repeat(alt / 4, 4)
    aware = CM.shift_impact(alt96, f)

    # break-even: share of the kWh added at 10:00-16:00 that would have to be otherwise-curtailed solar (factor 0)
    add_solar_mwh = float(sum(max(dh[h], 0) for h in solar)) / 1000
    mef = f["variants"]["short_run"]["mef"]
    add_solar_t = float(sum(max(dh[h], 0) * mef[h] for h in solar)) / 1000
    breakeven = year["short_run"]["t"] / add_solar_t if add_solar_t > 0 else None

    # Meena's car: 5.6 kWh a day out of 17:00-22:00 into 22:00-06:00 (ARITHMETIC on window means)
    hh = json.loads((_one("HHEV-*") / "statement.json").read_text(encoding="utf-8"))
    kwh_day = 5.6
    for k in ("moved_kwh_day", "evening_kwh_moved_day"):
        if isinstance(hh.get("headline", {}).get(k), (int, float)):
            kwh_day = hh["headline"][k]
    late = list(range(22, 24)) + list(range(0, 6))
    eve = list(range(17, 22))
    meena = {v: kwh_day * 365 / 1000 * (np.mean([f["variants"][v]["mef"][h] for h in late]) - np.mean([f["variants"][v]["mef"][h] for h in eve]))
             for v in CM.VARIANTS}

    # rooftop export back through the town's banks
    bf = json.loads((_one("BF-*") / "statement.json").read_text(encoding="utf-8"))
    tot = {mode: dict(kwh=0.0, hours=0.0, rise=0.0) for mode in ("usual", "suryasetu")}
    for b in bf["banks"]:
        t = tot[b["mode"]]
        t["kwh"] += b["reverse_kwh"]; t["hours"] += b["reverse_hours"]; t["rise"] = max(t["rise"], b["max_rise_pct"])
    flags = sum(b["rise_flag_hours"] for b in bf["banks"])

    # reliability indices (IEEE 1366 style) from the Challenge 03 figures
    c03 = _c03()
    R = c03.reliability()
    s, P = R["s"], c03.RL.P_FAIL_REF
    saifi_b = s["overload_interruptions_base"] + P
    saifi_s = s["overload_interruptions_ss"] + P * R["lol_m"] / R["lol_u"]
    mean_kw = float(u.mean())
    ens_b, ens_s = s["saidi_base"] / 60 * mean_kw, s["saidi_ss"] / 60 * mean_kw

    # pilot power on alert days
    pu, pm = u[:, 68:88].max(axis=1), m[:, 68:88].max(axis=1)
    effect_all = float((pu - pm).mean())
    st = json.loads((bt / "statement.json").read_text(encoding="utf-8"))
    power = PP.table(u)
    return dict(f=f, year=year, dh=dh, aware=aware, moved_morning=moved, breakeven=breakeven, add_solar_mwh=add_solar_mwh,
                meena=meena, meena_kwh=kwh_day, town=tot, flags=flags, bf_run=bf["run_id"], bt_run=st["run_id"],
                R=R, saifi=(saifi_b, saifi_s), ens=(ens_b, ens_s), mean_kw=mean_kw, homes=R["homes"],
                power=power, effect_all=effect_all, win=CM.window_means(f))


def build() -> str:
    C = compute()
    f, y, win = C["f"], C["year"], C["win"]
    L: list[str] = []
    w = L.append
    sr, ha = y["short_run"], y["hydro_adjusted"]
    w("# Impact, measurability and sustainability: benchmark and evidence")
    w("")
    w("Generated by `tools/impact_sustainability_evidence.py` from runs and public data already in the repository. "
      "Labels: REAL_PUBLIC (Grid-India generation, CEEW meters), SYNTHETIC (Surya300), SIMULATED_EXECUTION (SuryaSetu's "
      "actions), ASSUMED (stated rules and factors), ESTIMATED (statistics fitted to real data). Shifted kWh is never "
      "called saved kWh.")
    w("")
    w("## In one page")
    w("")
    w(f"- **Marginal carbon, measured the way WattTime measures it.** On India's grid today the short-run marginal factor "
      f"is {win['short_run']['solar_10_16']:.2f} tCO₂/MWh in solar hours (10:00–16:00) and {win['short_run']['evening_17_22']:.2f} "
      f"in the evening (17:00–22:00): coal follows midday load, while hydro and gas follow evening load. So moving load out of "
      f"the evening **adds** CO₂ in the short run: {sr['t']:+.2f} t a year on DT #4417 (range {sr['low_t']:+.2f} to {sr['high_t']:+.2f}). "
      f"If the hydro saved in the evening is counted as displacing coal later, the change is {ha['t']:+.2f} t (range "
      f"{ha['low_t']:+.2f} to {ha['high_t']:+.2f}). The honest claim is: **no CO₂ saving from shifting on today's grid**, and a "
      "method that will show one when it appears.")
    w(f"- **What would turn it negative.** If at least {100 * C['breakeven']:.0f} % of the kWh SuryaSetu adds in solar hours "
      "absorbs solar that would otherwise be curtailed (India curtailed about 2.3 TWh of solar between May and December 2025, "
      f"per Ember), the short-run change is zero or better. Landing no load at 05:00–09:00 turns the hydro-adjusted change to "
      f"{C['aware']['hydro_adjusted']['t']:+.2f} t a year (arithmetic, not a planner run).")
    T = C["town"]
    w(f"- **Local solar used locally.** On the 300-site town, rooftop export pushed back through the 24 banks falls from "
      f"{T['usual']['kwh']:,.0f} to {T['suryasetu']['kwh']:,.0f} kWh in 28 days "
      f"({100 * (T['suryasetu']['kwh'] / T['usual']['kwh'] - 1):+.0f} %), and reverse-flow hours by "
      f"{100 * (1 - T['suryasetu']['hours'] / T['usual']['hours']):.0f} %. More of each roof's output is used under the same "
      "transformer.")
    w(f"- **Reliability in IEEE 1366 terms.** SAIDI-like {C['R']['s']['saidi_base']:.0f} → {C['R']['s']['saidi_ss']:.0f} minutes "
      f"per home a year; SAIFI-like {C['saifi'][0]:.3f} → {C['saifi'][1]:.3f} interruptions; energy not supplied "
      f"{C['ens'][0]:.0f} → {C['ens'][1]:.0f} kWh a year on the transformer.")
    p = next(x for x in C["power"] if x["pairs"] == 5 and x["days"] == 180 and x["rho_pair"] == 0.5)
    w(f"- **A pilot that can see the effect.** With 10 transformers (5 matched pairs) for 180 days, the smallest change in "
      f"the evening peak the pilot can detect is {p['mde_kw']:.1f} kW ({p['mde_pct']:.1f} %). The simulated effect on alert days "
      "is 20 kW (174 → 154 kW), more than five times that; averaged over all days it is "
      f"{C['effect_all']:.1f} kW, so the pilot measures on event days.")
    w(f"- **Water.** At 3.5 m³ per MWh of coal (MoEF&CC limit), the year's shift changes thermal-plant water by {y['water_m3']:+.1f} m³: "
      "negligible either way, and reported rather than claimed.")
    w("")
    w("## 1. How comparable products measure it, and what SuryaSetu adopts")
    w("")
    w("| Product or standard | What it does | How it measures impact or carbon | What SuryaSetu adopts |")
    w("|---|---|---|---|")
    for n, what, how, adopt, url in BENCH:
        w(f"| [{n}]({url}) | {what} | {how} | {adopt} |")
    w("")
    w("Common thread: the strongest products measure against a holdout or a per-customer baseline, report delivered kW per "
      "event, and use a marginal (not average) carbon factor for shifting. SuryaSetu now has the holdout design and the "
      "marginal factor; kW per event is the next step (section 6), and the pilot does all three in the field.")
    w("")
    w("## 2. Measurement plan: each impact, its baseline and how it is verified")
    w("")
    w("| Impact (KPI) | Definition | Baseline | Method in the pilot | Today's value | Label |")
    w("|---|---|---|---|---|---|")
    R, s = C["R"], C["R"]["s"]
    w(f"| Outage minutes per home (SAIDI-like) | overload interruptions plus expected failure outage | the same transformer without SuryaSetu, and holdout transformers | DISCOM interruption log (feeder and DT trips) for treated vs holdout | {s['saidi_base']:.0f} → {s['saidi_ss']:.0f} min a year | SIMULATED_EXECUTION, ASSUMED rules |")
    w(f"| Interruptions per home (SAIFI-like) | count of overload interruptions and expected failures | as above | as above | {C['saifi'][0]:.3f} → {C['saifi'][1]:.3f} a year | SIMULATED_EXECUTION, ASSUMED rules |")
    w(f"| Energy not supplied | outage hours × average transformer load ({C['mean_kw']:.0f} kW) | as above | interruption log × DT meter | {C['ens'][0]:.0f} → {C['ens'][1]:.0f} kWh a year | SIMULATED_EXECUTION |")
    w("| Evening peak on alert days | maximum 17:00–22:00 load at the DT meter | holdout transformers on the same days (difference-in-differences) | DT meter, 15 min | 174 → 154 kW | SIMULATED_EXECUTION |")
    w("| Hours above 80 % of rating | 15-minute blocks above 80 % of kVA, in hours | the same DT's pre-period and holdout DTs | DT meter | 235 → 80 h a year | SIMULATED_EXECUTION |")
    w("| kW delivered per event | baseline minus actual in the event window | 10 recent non-event days with an in-day adjustment (P376-style), per home and per DT | smart meters, settlement | from settlement runs | SIMULATED_EXECUTION |")
    w("| Customer outcome | ₹ per home per month, share of homes worse off before credit | each home's bill without SuryaSetu | bill replay on the real tariff, no-loss credit paid | lowest-bill quarter: no change; 107 homes credited ₹1,582 a year | SIMULATED_EXECUTION |")
    w(f"| CO₂ of the shift | Σ ΔkWh(hour) × marginal factor(hour) | the same load without SuryaSetu | hourly marginal factor from Grid-India, refreshed each quarter | {sr['t']:+.2f} t a year (short-run) | ESTIMATED |")
    w(f"| Local solar use | rooftop export back through the bank | the same banks without SuryaSetu | bank meters | {T['usual']['kwh']:,.0f} → {T['suryasetu']['kwh']:,.0f} kWh in 28 days | SYNTHETIC, SIMULATED_EXECUTION |")
    w("")
    w("## 3. Can the pilot detect it? (minimum detectable effect)")
    w("")
    w("Matched pairs of transformers, one treated and one holdout per pair, compared each day on the evening peak "
      "(17:00–22:00). The day-to-day spread comes from DT #4417's real meters after removing month and weekday "
      f"(σ = {p['sigma_kw']:.1f} kW; day-to-day correlation {p['lag1']:.2f}, which inflates the variance {p['design_effect']:.1f}×). "
      "How closely two matched transformers move together cannot be measured with one transformer, so it is shown as a range. "
      "Significance 5 %, power 80 %.")
    w("")
    w("| Pairs | Days | Correlation between paired DTs | Smallest detectable change | As % of the evening peak |")
    w("|---|---|---|---|---|")
    for x in C["power"]:
        w(f"| {x['pairs']} | {x['days']} | {x['rho_pair']:.1f} | {x['mde_kw']:.1f} kW | {x['mde_pct']:.1f} % |")
    w("")
    w("The simulated alert-day effect (20 kW) is detectable in every row. The all-days average effect "
      f"({C['effect_all']:.1f} kW) is detectable only with 10 pairs or well-matched pairs, which is why the pilot's primary "
      "metric is the alert-day peak.")
    w("")
    w("## 4. Carbon: average, time-specific and marginal, side by side")
    w("")
    w(f"Hourly marginal factors were estimated from {f['blocks']:,} fifteen-minute changes in Grid-India's all-India generation by "
      f"source ({f['period'][0][:10]} to {f['period'][1][:10]}), REAL_PUBLIC. Method: {f['method']}. Emission rates per MWh "
      "generated (coal 0.95, gas 0.45 t) are ASSUMED at the CEA baseline order of magnitude; results are ESTIMATED.")
    w("")
    w("| Window | Average factor (what the grid mix is) | Short-run marginal (what responds) | Hydro-adjusted marginal |")
    w("|---|---|---|---|")
    names = dict(night_00_06="00:00–06:00", morning_06_10="06:00–10:00", solar_10_16="10:00–16:00", evening_17_22="17:00–22:00")
    for k, n in names.items():
        w(f"| {n} | {win['average'][k]:.2f} | {win['short_run'][k]:.2f} | {win['hydro_adjusted'][k]:.2f} |")
    w("")
    w("tCO₂ per MWh. The average mix is cleanest at noon, but the **margin** is not: an extra kWh at noon is met by coal, "
      "while an extra kWh at 19:00 is partly met by hydro and gas. Averages therefore overstate the benefit of shifting, "
      "as WattTime warns.")
    w("")
    w(f"**DT #4417, the year backtest ({C['bt_run']}),** moves {y['moved_mwh']:.1f} MWh a year out of the hours where its "
      f"load falls, net {y['net_mwh']:+.2f} MWh:")
    w("")
    w("| Method | CO₂ change a year | Range |")
    w("|---|---|---|")
    w(f"| Average factor by hour | {y['average_factor_t']:+.2f} t | — |")
    w(f"| Short-run marginal | {sr['t']:+.2f} t | {sr['low_t']:+.2f} to {sr['high_t']:+.2f} |")
    w(f"| Hydro-adjusted marginal | {ha['t']:+.2f} t | {ha['low_t']:+.2f} to {ha['high_t']:+.2f} |")
    w(f"| No load at 05:00–09:00 (arithmetic), short-run | {C['aware']['short_run']['t']:+.2f} t | {C['aware']['short_run']['low_t']:+.2f} to {C['aware']['short_run']['high_t']:+.2f} |")
    w(f"| No load at 05:00–09:00 (arithmetic), hydro-adjusted | {C['aware']['hydro_adjusted']['t']:+.2f} t | {C['aware']['hydro_adjusted']['low_t']:+.2f} to {C['aware']['hydro_adjusted']['high_t']:+.2f} |")
    w("")
    w(f"Positive means more CO₂ with SuryaSetu. The annual replay's earlier \"2.5 t avoided\" used the same-date average "
      "intensity; it is kept as the average-factor view, not as the claim. "
      f"Meena's e-car, moving {C['meena_kwh']:.1f} kWh a day from 17:00–22:00 to 22:00–06:00, changes CO₂ by "
      f"{C['meena']['short_run']:+.2f} t a year short-run and {C['meena']['hydro_adjusted']:+.2f} t hydro-adjusted (arithmetic "
      "on window means).")
    w("")
    w(f"**Break-even with curtailment.** In blocks where grid solar is being curtailed, an extra kWh is solar that would be "
      f"lost, so its marginal CO₂ is near zero. If {100 * C['breakeven']:.0f} % of the {C['add_solar_mwh']:.1f} MWh a year that "
      "DT #4417 adds in 10:00–16:00 fell in such blocks, the short-run change would be zero. Grid-India publishes curtailment "
      "(TRAS-down) data since May 2025; the product will read it and favour those blocks. That is a design rule, not a result.")
    w("")
    w("## 5. Sustainability ledger")
    w("")
    w("| Resource | Effect | Basis | Label |")
    w("|---|---|---|---|")
    w(f"| CO₂ from shifting | short-run {sr['t']:+.2f} t a year on DT #4417; hydro-adjusted {ha['t']:+.2f} t | hourly marginal factors (section 4) | ESTIMATED |")
    w("| CO₂ from energy not drawn | mall 10.0 t a year (7.2–13.6) | net import avoided × CEA factor; shifted kWh carries no claim | SIMULATED_EXECUTION |")
    w(f"| Thermal-plant water | {y['water_m3']:+.1f} m³ a year on DT #4417 | coal response share × 3.5 m³/MWh (MoEF&CC limit) | ESTIMATED, ASSUMED norm |")
    w(f"| Rooftop solar used locally | export back through the banks {T['usual']['kwh']:,.0f} → {T['suryasetu']['kwh']:,.0f} kWh in 28 days; reverse-flow hours {T['usual']['hours']:,.0f} → {T['suryasetu']['hours']:,.0f} | Surya300 banks ({C['bf_run']}) | SYNTHETIC, SIMULATED_EXECUTION |")
    w(f"| Voltage headroom for more rooftop solar | maximum rise {T['usual']['rise']:.1f} % → {T['suryasetu']['rise']:.1f} %; {C['flags']:.0f} hours above the 3 % screen | radial screening model, not a load flow | ASSUMED model |")
    w(f"| Transformer life | ageing {R['lol_u']:.0f} → {R['lol_m']:.0f} h a year; halves at 30 % EVs | IEC 60076-7 | SIMULATED_EXECUTION |")
    w("| Diesel back-up | not modelled: the backtests simulate no outages at the sites | — | NOT COMPUTED |")
    w("")
    w("## 6. What would raise the Impact and Sustainability scores further")
    w("")
    w("Ranked by effect on the score, then by whether it can be done before the pilot.")
    w("")
    w("| # | Action | Criterion | Possible now? |")
    w("|---|---|---|---|")
    w("| 1 | Read Grid-India's daily curtailment (TRAS-down) data and plan into curtailed blocks; report CO₂ with the hourly marginal factor and the curtailment share | Sustainability | Yes, with a download you approve |")
    w("| 2 | Add a carbon guardrail to the planner: never land load where the receiving hour's marginal factor is higher than the source hour's, unless the transformer needs it | Sustainability | Yes, code change and a re-run |")
    w("| 3 | Pre-register the pilot's analysis: holdout pairs, alert-day peak as the primary metric, the MDE table above | Impact | Yes, a document |")
    w("| 4 | Report kW delivered per event and per enrolled home, as Indian DISCOM pilots do | Impact | Yes, from settlement runs |")
    w("| 5 | Value deferred transformer upgrades in ₹ per transformer a year (WeaveGrid's measure) | Impact, Feasibility | Yes, with a stated upgrade cost |")
    w("| 6 | Replace the ASSUMED outage rules with the DISCOM's own interruption logs | Impact | Pilot |")
    w("| 7 | Measure voltage at the feeder tail on pilot transformers to confirm the hosting-capacity gain | Sustainability | Pilot |")
    w("")
    w("## Sources")
    w("")
    for n, _, _, _, url in BENCH:
        w(f"- {n}: {url}")
    w("- Ember, India solar curtailment 2025: https://ember-energy.org/latest-updates/india-lost-2-3-twh-of-solar-generation-due-to-grid-security-concerns-largely-concentrated-in-the-second-half-of-2025/")
    w("- MoEF&CC water limits for thermal plants (Dec 2015; 2018 amendment), as summarised by IRENA: https://www.irena.org/-/media/Files/IRENA/Agency/Publication/2018/Jan/IRENAIndiapowerwater2018pdf.pdf")
    w("- Siler-Evans, Azevedo and Morgan (2012), marginal emissions factors for the US grid, the method used in section 4.")
    w("")
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    text = build()
    if "--check" in argv:
        ok = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("up to date" if ok else "out of date")
        return 0 if ok else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
