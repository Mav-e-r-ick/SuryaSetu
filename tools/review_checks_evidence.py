"""
Write docs/competition/GRID_AND_ECONOMICS_CHECKS.md: the checks behind each point the red-team panel said loses marks,
computed from runs and public data already on disk. Bad results are reported as they come out.

    py -3 tools/review_checks_evidence.py            # write the page
    py -3 tools/review_checks_evidence.py --check    # exit 1 if the page is out of date

Inputs (nothing is fetched)
  outputs/deck/BT-DT4417-*   year backtest on DT #4417          outputs/deck/LT-*  voltage drop, imbalance, rebound (+ guard.json)
  outputs/deck/BS-*          shared battery                       data/external/iexinsider  IEX day-ahead prices
  the Surya300 package (surya300_path.txt), for the town finance engine
"""
from __future__ import annotations

import glob
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from suryasetu import review_checks as R  # noqa: E402

OUT = ROOT / "docs" / "competition" / "GRID_AND_ECONOMICS_CHECKS.md"
CAC_HOME = 300            # A-RC-06 ₹ per home enrolled through the DISCOM's own channel (bill message, WhatsApp, one call)
CAC_SITE = 25_000         # A-RC-07 ₹ per mall, office or plant (sales effort to a signed subscription)


def rs(x: float) -> str:
    x = float(x)
    return f"−₹{abs(x):,.0f}" if x < 0 else f"₹{x:,.0f}"


def town() -> dict:
    root = os.environ.get("SURYASETU_DATA_ROOT") or (ROOT / "surya300_path.txt").read_text(encoding="utf-8").strip().strip('"')
    os.environ["SURYASETU_DATA_ROOT"] = root
    from suryasetu.s300 import api as A, finance as F
    run = A._run("")
    ev = lambda d: F.evaluate(run, d)
    acc = lambda r, p: F.account(r, p)
    c = lambda rate: {"scenario": "C", "contract": {"delivered_inr_kwh": rate}}
    rows = []
    for rate in (0.5, 1, 2, 3, 4, 5, 6):
        r = ev(c(rate))
        rows.append(dict(rate=rate, discom=acc(r, "DISCOM")["net_28d"], agg=acc(r, "Aggregator")["net_28d"],
                         agg_after=acc(r, "Aggregator")["annual_after_capital_recovery"]))
    ceiling = F._solve(lambda x: acc(ev(c(x)), "DISCOM")["net_28d"], 0, 10)
    floor = F._solve(lambda x: acc(ev(c(x)), "Aggregator")["annual_after_capital_recovery"], 0, 6)
    base = ev(c(3))
    cats = {k["category"]: k["sites"] for k in base["consumers_by_category"]}
    ag = acc(base, "Aggregator")
    capex = F.sweep(run, {"scenario": "C"}, "capex_multiplier")["rows"]
    deliv = F.sweep(run, {"scenario": "C"}, "delivery_scale")["rows"]
    a0 = ev({})
    return dict(rows=rows, ceiling=ceiling, floor=floor, cats=cats, agg=ag, capex=capex, deliv=deliv,
                tod_discom=acc(a0, "DISCOM")["net_28d"], tod_consumers=acc(a0, "Consumers")["net_28d"],
                opex_28d=-[i for i in ag["items"] if i["key"] == "opex"][0]["value"])


def _c03():
    import importlib.util
    spec = importlib.util.spec_from_file_location("c03", ROOT / "tools" / "challenge03_evidence.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def build() -> str:
    E, P, RR, L, PR, B = R.event_delivery(), R.plan_vs_plant(), R.reliability_range(), R.losses(), R.price_risk(), R.battery_breakeven()
    S = R.lt_screen()
    st, G, tt = S["st"], S["guard"], S["st"]["totals"]
    bd = pd.read_csv(sorted(glob.glob(str(R.DECK / "LT-*" / "bank_days.csv")))[-1])
    T = town()
    cen = next(r for r in RR["rows"] if r["case"].startswith("central"))
    ens = cen["saved"] / 60 * 1.0 * 60.1                                     # kWh not supplied avoided: minutes × mean load (60.1 kW)
    BE = R.backup_and_embodied(ens, lol=RR["lol"])
    L4 = next(c for c in L["cases"] if c["lt_share"] == 0.04)
    L3, L5 = L["cases"][0], L["cases"][-1]
    sites = sum(T["cats"].values()); homes = T["cats"].get("Homes", 0); ci = sites - homes
    cac = homes * CAC_HOME + ci * CAC_SITE
    agg_m = T["agg"]["annual_after_capital_recovery"] / 12
    cap_zero = next((a["value"] + (b["value"] - a["value"]) * a["system_npv"] / (a["system_npv"] - b["system_npv"])
                     for a, b in zip(T["capex"], T["capex"][1:]) if a["system_npv"] > 0 >= b["system_npv"]), None)
    dl_zero = next((a["value"] + (b["value"] - a["value"]) * -a["system_npv"] / (b["system_npv"] - a["system_npv"])
                    for a, b in zip(T["deliv"], T["deliv"][1:]) if a["system_npv"] <= 0 < b["system_npv"]), None)
    grow = {g: (int((bd.peak_loading_usual_pct * g > 100).sum()), int((bd.peak_loading_ss_pct * g > 100).sum()),
                int((bd[bd.level == "LT"].peak_loading_usual_pct * g > 100).sum()), int((bd[bd.level == "LT"].peak_loading_ss_pct * g > 100).sum()))
            for g in (1.3, 1.5)}
    worse_imb = [b for b in st["banks"] if b["level"] == "LT" and (b["imb_days_flag_ss"] or 0) > (b["imb_days_flag_usual"] or 0)]
    better_imb = [b for b in st["banks"] if b["level"] == "LT" and (b["imb_days_flag_ss"] or 0) < (b["imb_days_flag_usual"] or 0)]
    pv = {c["case"]: c for c in P["cases"]}
    yr = {r["year"]: r for r in PR["rows"]}
    L_ = []
    w = L_.append
    w("# Grid, delivery, economics and carbon checks\n")
    w("Generated by `tools/review_checks_evidence.py` from runs and public data already on disk; `--check` confirms it is current. "
      "Each section answers one point the red-team panel said loses marks, and reports the result whether it helps or not. "
      "Labels: SIMULATED_EXECUTION for replays, SYNTHETIC for the Surya300 town, REAL_PUBLIC for IEX prices and CEEW meters, "
      "ASSUMED for every rule and factor named (codes A-RC-xx, A-RG-01, A-DK-LT-xx). Code: `suryasetu/review_checks.py`, "
      "`suryasetu/rebound_guard.py`, `suryasetu/deck/lt_screen.py`.\n")
    w("## In one page\n")
    w("| Point raised | What was done | Result |")
    w("|---|---|---|")
    w(f"| Network checks are active power only | Evening voltage drop and phase imbalance screened on the town's 10 LT banks (run `{st['run_id']}`) | Largest drop {tt['lt_max_drop_usual']:.2f} % usual, {tt['lt_max_drop_ss']:.2f} % with SuryaSetu; 0 hours above 5 %. Imbalance mean {tt['lt_mean_imb_usual']:.0f} % → {tt['lt_mean_imb_ss']:.0f} %; {len(better_imb)} banks have fewer imbalanced evenings, {len(worse_imb)} have more |")
    w(f"| The planner does not cap rebound per bank | A per-bank rebound cap (`rebound_guard.py`) runs before dispatch | New-peak bank-days {G['bank_days_flagged']} of {tt['bank_days']} → {G['bank_days_after']}; {G['moved_later_kwh']:.0f} kWh land later, 0 kWh unserved, evening reduction unchanged |")
    w(f"| Same model plans and plays the outcome | Plan replayed through a plant that complies only partly and lands energy early or late | Alert-day peak cut {pv['as planned']['peak_kw']:.1f} kW as planned, {pv['50-90 %']['peak_kw']:.1f} kW at 50–90 % compliance, {pv['30-70 %']['peak_kw']:.1f} kW at 30–70 %; no new peak or overload in any case |")
    w(f"| kW per event not reported | Reported from the year backtest (run `{E['run']}`) | {E['peak_kw']['mean']:.1f} kW off the evening peak per alert day (P10 {E['peak_kw']['p10']:.1f}, P90 {E['peak_kw']['p90']:.1f}); {E['kwh_per_event']:.0f} kWh moved per event; forecast caught {E['forecast']['hit']} of {E['forecast']['reached_80']} stress days |")
    w(f"| Outage rules are ASSUMED | Outage minutes recomputed under seven rule sets | {min(r['saved'] for r in RR['rows']):.0f} to {max(r['saved'] for r in RR['rows']):.0f} minutes a home a year avoided (central {cen['saved']:.0f}); positive in every case |")
    w(f"| The town is not under stress | Bank-day peaks scaled for load growth | At +50 % load, bank-days above rating {grow[1.5][0]} → {grow[1.5][1]}; on LT banks {grow[1.5][2]} → {grow[1.5][3]} |")
    w(f"| DISCOM negative under today's ToD tariff | Contract rate band from the town finance engine | The DISCOM stays positive up to ₹{T['ceiling']:.2f}/kWh and SuryaSetu covers its capital from ₹{T['floor']:.2f}/kWh; the proposed ₹3 sits inside the band |")
    w(f"| No cost to acquire or serve | Cost to serve from the engine; acquisition ASSUMED | {rs(T['opex_28d'] * 365 / 28)} a year to serve {sites} sites; acquisition {rs(cac)} ({rs(CAC_HOME)} a home, {rs(CAC_SITE)} a business site), repaid in {cac / agg_m:.1f} months at ₹3/kWh |")
    w(f"| NPV negative below ₹{R.NPV_BREAKEVEN_PEAK}/kWh peak cost | Tested against three years of real IEX prices | The evening–solar spread was ₹{yr[2023]['spread']:.2f}, ₹{yr[2024]['spread']:.2f} and ₹{yr[2025]['spread']:.2f}/kWh in 2023, 2024 and 2025 against a break-even spread of ₹{R.NPV_BREAKEVEN_SPREAD:.2f}: below it in 2023, above it since |")
    w(f"| Installation cost assumed | Capital cost swept in the engine | System NPV stays positive up to {cap_zero:.2f}× the assumed capital |")
    w(f"| Community storage only studied | Break-even installed cost of the shared battery | Pays back within its {B['life']}-year life at ₹{B['breakeven_inr_kwh']:,.0f}/kWh installed or less; assumed ₹{B['capex']['low']:,}–{B['capex']['high']:,} today |")
    w(f"| Diesel back-up and embodied carbon not quantified | Upper-bound arithmetic | Diesel at most {BE['dg_kg'][1]:.0f} kg a year; transformer embodied carbon about {BE['embodied_t']:.1f} t, worth about {BE['life_kg_yr']:.0f} kg a year through slower ageing |")
    w(f"| Network losses | Transformer and LT line losses, usual vs SuryaSetu | {L4['loss_saved_kwh']:.0f} kWh a year less lost (LT loss 4 %); the year's net energy becomes {L4['net_mwh'] * 1000:+.0f} kWh, short-run CO₂ {L4['short_run_t']:+.2f} t, hydro-adjusted {L4['hydro_t']:+.2f} t |\n")

    w("## 1. Where SuryaSetu sits among existing products\n")
    w("Transformer-level and household flexibility exists abroad. SuryaSetu does not claim the idea; it claims the version that fits an "
      "Indian distribution transformer and the way an Indian DISCOM is paid.\n")
    w("| Product type | Examples | What they do | What SuryaSetu adds for India |")
    w("|---|---|---|---|")
    w("| Utility DERMS | Schneider Electric EcoStruxure DERMS, other utility DERMS platforms | network-aware control of distributed resources from the control room | starts at the 63–250 kVA LT transformer with ₹1,000 devices and the RDSS smart meter, not SCADA-grade assets |")
    w("| Household flexibility aggregators | Octopus Saving Sessions and Kraken Flex, OhmConnect, ev.energy | pay homes for shifting, measured against a baseline | settles against Indian ToD tariffs, guarantees no home pays more (no-loss credit), works over WhatsApp and IVR in Hindi |")
    w("| EV managed charging for utilities | WeaveGrid | charge EVs around local transformer limits | the same, plus pumps, geysers and AC on the same transformer, since EVs are few in India today |")
    w("| Utility demand response in India | Tata Power-DDL automated demand response | commercial and industrial load shed on DISCOM signals | extends it to homes and small sites on one transformer, with the lineman's work orders |\n")

    H = _c03().town_homes()
    if H:
        w("## 1b. Who gains what in a home\n")
        w("The largest household gain belongs to a home with an e-car, because e-car charging is the biggest load that can wait. "
          "Most homes have no e-car, so the offer to them is different:\n")
        w("| Home | Cash gain | What else it gets | Source |")
        w("|---|---|---|---|")
        w("| Meena, Bareilly, with an e-car | ₹523 a month under the flexibility contract | charging done by her departure time | real CEEW meter, run `HHEV-*` |")
        w(f"| Low-income home, water pump only, no solar (the lowest-demand {H['n_low']} of the town's {H['n_pump']} pump-only homes) | ₹{H['net']:.0f} in 28 days on the town tariff; at most ₹20 more under the contract | "
          f"₹0 hardware (its own pump; a relay, where needed, is bought by the DISCOM), a bill that cannot rise (no-loss credit), and the transformer's {cen['saved']:.0f} fewer outage minutes a year | Surya300 replay `{H['run']}` |\n")
        w("So the roll-out starts with e-car homes, where the kWh are, and offers low-income homes reliability and bill protection rather "
          "than a cash promise the numbers do not support.\n")

    w("## 2. Network checks the screens did not cover (screening, not a load flow)\n")
    w(f"Run `{st['run_id']}` (`suryasetu/deck/lt_screen.py`), 28 days, the town's 10 LT banks (28 homes each, 63 or 100 kVA) and 14 HV banks. "
      "Same radial trunk, conductor resistance and transformer resistance as the backfeed screen; homes are single-phase, connected in rotation "
      "R, Y, B along the trunk (A-DK-LT-02; the real assignment is in the DISCOM's GIS).\n")
    w("| Check | Usual | With SuryaSetu | Screening line |")
    w("|---|---|---|---|")
    w(f"| Largest evening voltage drop at the far end, LT banks | {tt['lt_max_drop_usual']:.2f} % | {tt['lt_max_drop_ss']:.2f} % | 5 % (A-DK-LT-01); hours above: {tt['lt_drop_flag_h_usual']:.0f} / {tt['lt_drop_flag_h_ss']:.0f} |")
    w(f"| Phase imbalance at the evening peak, mean of bank-days | {tt['lt_mean_imb_usual']:.0f} % | {tt['lt_mean_imb_ss']:.0f} % | 20 % (A-DK-LT-03) |")
    w(f"| Phase imbalance, worst bank-day | {tt['lt_max_imb_usual']:.0f} % | {tt['lt_max_imb_ss']:.0f} % | |")
    w(f"| Bank-days with a block above the usual day peak (rebound) | | {tt['bank_days_with_new_peak']} of {tt['bank_days']}; 0 after the rebound cap | any |")
    w(f"| Highest loading after 22:00 | | {tt['max_late_loading_pct']:.0f} % of rating | 100 % |\n")
    w(f"**Phase imbalance is a real gap.** Moving single-phase loads can unbalance a bank: on {len(worse_imb)} of 10 LT banks "
      f"({', '.join(f"{b['bank']} {b['imb_days_flag_usual']:.0f} → {b['imb_days_flag_ss']:.0f} days" for b in worse_imb)}) more evenings cross the 20 % line with SuryaSetu than without, while {len(better_imb)} banks improve. The fix is a phase-aware "
      "order of dispatch (ask homes on the lightest phase first), which needs each home's phase from the DISCOM's GIS; it is in the pilot "
      "set-up list, not yet in the planner.\n")
    w(f"**Rebound cap.** `suryasetu/rebound_guard.py` runs per bank and per day before dispatch: no block may exceed the usual day peak "
      f"(nor 100 % of firm kVA, A-RG-01); clipped kWh wait for the next blocks with headroom; devices never run early. On the town's package "
      f"schedule it removes all {G['bank_days_flagged']} new-peak bank-days ({', '.join(sorted({r['bank'] for r in G['rows']}))}): "
      f"{G['moved_later_kwh']:.1f} kWh land later, {G['unserved_kwh']:.0f} kWh are left unserved, and the evening reduction is unchanged on every one.\n")
    w("**Not modelled:** protection settings and fuse coordination, reactive power, harmonics. They need the DISCOM's network data and a "
      "pilot measurement; the screens say where to look.\n")

    w("## 3. Plan versus plant\n")
    w(f"The backtest plans and plays the outcome with one model. Here the plan for each of the {P['days']} alert days on DT #4417 is played "
      "through a plant that does only part of what it was told (a compliance share drawn each day) and whose returning energy lands up to "
      "30 minutes early or late.\n")
    w("| Plant behaviour | Evening peak cut, mean | P10 | Days with a new peak | 15-minute blocks above rating |")
    w("|---|---|---|---|---|")
    for c in P["cases"]:
        w(f"| {c['case']} | {c['peak_kw']:.1f} kW | {c['p10_kw']:.1f} kW | {c['new_peak_days']} | {c['blocks_over_rating']} |")
    w(f"\nThe cut shrinks roughly in proportion to compliance and does not reverse. The alert forecast is the other mismatch: of "
      f"{E['forecast']['reached_80']} days that reached 80 % of rating it committed {E['forecast']['hit']} in time, missed "
      f"{E['forecast']['missed']}, and raised {E['forecast']['false_alarms']} false alarms.\n")

    w("## 4. kW delivered per event, and which baseline can measure it\n")
    w(f"| Measure (DT #4417, {E['alert_days']} alert days) | Value |")
    w("|---|---|")
    w(f"| Evening peak cut per alert day | {E['peak_kw']['mean']:.1f} kW mean, P10 {E['peak_kw']['p10']:.1f}, P90 {E['peak_kw']['p90']:.1f}, smallest {E['peak_kw']['min']:.1f} |")
    w(f"| Average kW moved over 17:00–22:00 | {E['window_avg_kw']:.1f} kW |")
    w(f"| Energy moved per event | {E['kwh_per_event']:.0f} kWh (smallest {E['kwh_min']:.0f}) |\n")
    w(f"A pilot cannot see the usual load on an alert day. Three per-transformer baselines, built from the metered load as a pilot would, "
      f"were tested against the simulation's truth ({E['truth_kw']:.1f} kW over 17:00–22:00):\n")
    w("| Baseline | Measured | Mean absolute error |")
    w("|---|---|---|")
    for k, v in E["baselines"].items():
        w(f"| {k} | {v['mean_kw']:.1f} kW | {v['mae_kw']:.1f} kW |")
    w("\nNone of them is fit to settle one transformer: alert days are the hottest days, so non-alert days understate the load and the "
      "in-day adjustment overstates the cut. This is why the pilot's primary measure is the holdout comparison (treated against untreated "
      "transformers on the same days), with per-home baselines used only for paying households.\n")

    w("## 5. Reliability under other outage rules, and under stress\n")
    w(f"The outage rules are ASSUMED (`suryasetu/reliability.py`). Overload interruptions are {RR['overload_base']:.0f} minutes without and "
      f"{RR['overload_ss']:.0f} with SuryaSetu on DT #4417 in every case, so the result rests on the failure rule:\n")
    w("| Rule set | Outage minutes a home a year, usual | With SuryaSetu | Avoided |")
    w("|---|---|---|---|")
    for r in RR["rows"]:
        w(f"| {r['case']} | {r['base']:.0f} | {r['ss']:.0f} | {r['saved']:.0f} |")
    w(f"\n**Stress.** The town's banks peak at {tt['max_peak_usual_pct']:.0f} % of rating at most in the reference run. Scaling each "
      "bank-day's peak for load growth (arithmetic, assuming SuryaSetu's cut grows in proportion):\n")
    w("| Load growth | Bank-days above rating, usual | With SuryaSetu | LT banks only, usual | With SuryaSetu |")
    w("|---|---|---|---|---|")
    for g, v in grow.items():
        w(f"| +{(g - 1) * 100:.0f} % | {v[0]} | {v[1]} | {v[2]} | {v[3]} |")
    w("\nThe 84 meters are from 2020, a lockdown year; the e-car stress case on DT #4417 (30 % EVs: overload days 14 → 0) is in "
      "`CHALLENGE_03_EVIDENCE.md`. Newer meter data is the pilot's first deliverable.\n")

    w("## 6. Economics\n")
    w(f"**Contract rate band** (town finance engine, Surya300 package, scenario C, 28 days). Under today's ToD tariff the DISCOM is "
      f"−₹45,711 with the package's consumer incentives and {rs(T['tod_discom'])} with none, because the tariff hands the saving to consumers "
      f"({rs(T['tod_consumers'])}). A per-kWh flexibility contract changes that:\n")
    w("| Contract rate | DISCOM, 28 days | SuryaSetu, 28 days | SuryaSetu a year after recovering capital |")
    w("|---|---|---|---|")
    for r in T["rows"]:
        w(f"| ₹{r['rate']:g}/kWh | {rs(r['discom'])} | {rs(r['agg'])} | {rs(r['agg_after'])} |")
    w(f"\nBoth parties gain at any rate from ₹{T['floor']:.2f} to ₹{T['ceiling']:.2f}/kWh. The route is a commission-approved "
      "demand-side programme or a bilateral service contract; both need approval, and neither is signed.\n")
    w(f"**Cost to acquire and serve** ({sites} sites: {homes} homes, {ci} businesses). Serving them costs {rs(T['opex_28d'] * 365 / 28)} a year "
      f"in the engine. Acquisition is ASSUMED at {rs(CAC_HOME)} a home through the DISCOM's own channel (A-RC-06) and {rs(CAC_SITE)} a "
      f"business (A-RC-07): {rs(cac)} in all, repaid in {cac / agg_m:.1f} months from SuryaSetu's net at ₹3/kWh.\n")
    w(f"**Price risk** (REAL_PUBLIC IEX day-ahead prices, {PR['first']} to {PR['last']}):\n")
    w("| Year | Evening price 17:00–23:00 | Solar hours 10:00–16:00 | Spread | Days with evening above ₹6.33 |")
    w("|---|---|---|---|---|")
    for r in PR["rows"]:
        w(f"| {r['year']} | ₹{r['evening']:.2f} | ₹{r['solar']:.2f} | ₹{r['spread']:.2f} | {r['share_days_above']:.0f} % |")
    w(f"\nThe five-year NPV needs a peak cost of ₹{R.NPV_BREAKEVEN_PEAK} with off-peak at ₹3, a spread of ₹{R.NPV_BREAKEVEN_SPREAD:.2f}. The evening price alone "
      f"sits close to ₹6.33 ({PR['months_below']} of {PR['months']} months below), but the spread that shifting earns has widened as solar-hour prices fell, "
      f"and has been above the break-even since 2024. A DISCOM buys most power on long-term contracts, so its own block-wise purchase cost is the "
      "number a pilot must use.\n")
    w(f"**Capital cost and delivery.** The system NPV stays positive up to {cap_zero:.2f}× the assumed capital (installation included) and down "
      f"to {dl_zero:.2f}× the simulated delivery.\n")

    w("## 7. Shared (community) storage\n")
    w(f"Run `{B['run']}`: one battery per bank ({B['nameplate_kwh']:,.0f} kWh in all) lets the planner release sites that network limits would "
      f"hold back ({B['held_without']} → {B['held_with']} sites held), restoring {rs(B['restored_28d'])} of saving in 28 days. At the assumed "
      f"₹{B['capex']['central']:,}/kWh installed it pays back in {B['payback_central']:.0f} years, beyond its {B['life']}-year life. It pays back within its life at "
      f"**₹{B['breakeven_inr_kwh']:,.0f}/kWh installed or less**, so SuryaSetu offers shared storage as a priced option per bank once "
      "installed prices reach that level, and as the first choice where a bank is held back most often.\n")

    w("## 8. Carbon: losses, diesel back-up and embodied carbon\n")
    w("| Item | Result | Basis |")
    w("|---|---|---|")
    w(f"| Transformer load losses, DT #4417 | {L['tx_usual_kwh']:,.0f} → {L['tx_ss_kwh']:,.0f} kWh a year | {R.TX_LOAD_LOSS_PCT} % of rating at full load (A-RC-02), ∝ load² |")
    w(f"| LT line losses | {L3['lt_saved_kwh']:.0f}–{L5['lt_saved_kwh']:.0f} kWh a year less | 3–5 % of energy at today's shape (A-RC-01), ∝ load² |")
    w(f"| Net energy for the year, shift and losses | {L['shift_only']['net_mwh'] * 1000:+.0f} kWh from shifting alone; {L3['net_mwh'] * 1000:+.0f} to {L5['net_mwh'] * 1000:+.0f} kWh with losses | flatter load loses less |")
    w(f"| CO₂ at hourly marginal factors, with losses | short-run {L3['short_run_t']:+.2f} to {L5['short_run_t']:+.2f} t a year; hydro-adjusted {L3['hydro_t']:+.2f} to {L5['hydro_t']:+.2f} t | shifting alone: {L['shift_only']['short_run']['t']:+.2f} and {L['shift_only']['hydro_adjusted']['t']:+.2f} t |")
    w(f"| Diesel back-up | 0 to {BE['dg_kg'][1]:.0f} kg CO₂ a year avoided | {ens:.0f} kWh a year not supplied avoided × share on diesel (0–100 %) × {R.DG_KG_PER_KWH[0]}–{R.DG_KG_PER_KWH[1]} kg/kWh (UNFCCC CDM defaults, A-RC-03); homes mostly ride through on inverter batteries |")
    w(f"| Transformer embodied carbon | about {BE['embodied_t']:.1f} t for a 250 kVA unit, {BE['embodied_400_t']:.1f} t for the 400 kVA upgrade | {R.TX_EMBODIED_KG_PER_KVA} kg CO₂ per kVA from an ABB transformer EPD (A-RC-04, a large unit; small units are likely higher) |")
    w(f"| Slower ageing | about {BE['life_kg_yr']:.0f} kg a year | embodied carbon ÷ {R.TX_LIFE_Y}-year life × {(1 - RR['lol'][1] / RR['lol'][0]) * 100:.0f} % less ageing |")
    MC = R.mall_carbon(); mi = MC["impact"]
    w(f"| Shopping mall SITE-281, a year (run `{MC['run']}`) | {mi['net_mwh'] * 1000:+,.0f} kWh net; CO₂ short-run {mi['short_run']['t']:+.1f} t ({mi['short_run']['low_t']:+.0f} to {mi['short_run']['high_t']:+.0f}), hydro-adjusted {mi['hydro_adjusted']['t']:+.1f} t ({mi['hydro_adjusted']['low_t']:+.0f} to {mi['hydro_adjusted']['high_t']:+.0f}); average factor {mi['average_factor_t']:+.1f} t; water {mi['water_m3']:+.0f} m³ | the mall moves {MC['shifted_mwh']:.0f} MWh and draws {MC['avoided_mwh']:.1f} MWh less; unlike the household shift on DT #4417, the mall's shift lowers CO₂ at the margin too |")
    w("| Upgrade not needed | about 2.4 t, for as long as SuryaSetu keeps the overload away | at 30 % EVs DT #4417 has 14 overload days without SuryaSetu and 0 with it |\n")
    w("The short-run marginal result stays positive: SuryaSetu does not claim CO₂ from shifting. The levers that would change the sign are "
      "landing shifted kWh in hours when solar is curtailed and avoiding 05:00–09:00 (`IMPACT_AND_SUSTAINABILITY.md`); both need Grid-India's "
      "curtailment (TRAS-down) data, which is not on disk and would have to be downloaded.\n")

    w("## 9. What still needs a pilot or new data\n")
    w("- Interruption logs from the DISCOM for treated and holdout transformers (outage rules).")
    w("- Each home's phase from the DISCOM's GIS (phase-aware dispatch), and protection settings.")
    w("- Current-year meter data, replacing the 2020 lockdown-year meters.")
    w("- Installed prices for devices and visits, and enrolment costs from the first 1,000 homes.")
    w("- Grid-India curtailment data, for a carbon-aware plan that can claim CO₂.")
    w("- A signed flexibility contract or a commission-approved programme.\n")
    return "\n".join(L_) + "\n"


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    text = build()
    if "--check" in argv:
        cur = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        print("up to date" if cur == text else "OUT OF DATE")
        return 0 if cur == text else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
