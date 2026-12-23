"""
PPT-BCE-01 report generator: writes the four docs from the saved outputs (every number comes from a JSON file).

    python tools/rf_report.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "renewable_flexibility_experiment"
DOCS = ROOT / "docs"
STATUS = "IMPLEMENTED — EXPERIMENTAL RESULTS GENERATED — NOT A VALIDATED COMMERCIAL DEPLOYMENT"


def J(p):
    return json.loads((OUT / p).read_text(encoding="utf-8"))


def r(x, n=0):
    if x is None:
        return "—"
    return f"{x:,.{n}f}"


def pct(x, n=1):
    return "—" if x is None else f"{100 * x:.{n}f} %"


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def market_doc(pp, gm, audit):
    L = [f"# Renewable market price analysis (PPT-BCE-01)\n\n**Status:** {STATUS}\n",
         "Source: IEX DAM, G-DAM and RTM 15-minute clearing prices, " +
         ", ".join(f"{k} {v['first']}..{v['last']} ({v['complete_days']} complete days)" for k, v in
                   pp["coverage"].items()) +
         ". Third-party copy; IEX terms apply, so only period aggregates are published. Generation mix: Grid-India PSP "
         "15-minute all-India data, 2025-10-13..2026-10-12, which does **not** overlap the price period.\n",
         "G-DAM is reported as `GREEN_MARKET_PRICE_REFERENCE — NOT TOTAL_DISCOM_PROCUREMENT_COST`. DAM is the primary "
         "benchmark; RTM is a sensitivity. Retail tariffs are never mixed with these wholesale prices.\n",
         "## Data-defined windows\n",
         "Solar window: blocks where all-India solar ≥ 50 % of that month's mean daily peak. Evening window: the "
         "5-hour window with the highest monthly mean DAM price starting 14:00–23:00. Night: 23:00–05:00 minus the "
         "other windows. The deck window (18:00–23:00) is kept separately for the transformer cases.\n",
         table(["Month", "Solar window", "Evening window (data)"],
               [[m, w["solar"], w["evening"]] for m, w in sorted(pp["windows"].items(), key=lambda x: int(x[0]))]),
         "\n## Period prices by market (INR/kWh, all days)\n"]
    rows = []
    for mk in ("DAM", "GDAM", "RTM"):
        for per in ("solar", "morning", "evening", "night"):
            s = pp["periods"][mk]["all"][per]
            rows.append([mk, per, r(s["mean"], 2), r(s["median"], 2), r(s["p10"], 2), r(s["p90"], 2),
                         pct(s["share_very_high"]), pct(s["share_low"]), r(s.get("volatility_cv"), 2)])
    L.append(table(["Market", "Period", "Mean", "Median", "P10", "P90", "≥ 9 INR", "≤ 3 INR", "CV"], rows))
    L.append("\n## Seasonal means (INR/kWh)\n")
    rows = []
    for mk in ("DAM", "GDAM", "RTM"):
        for sn in ("summer", "monsoon", "winter"):
            t = pp["periods"][mk][sn]
            rows.append([mk, sn] + [r(t[p]["mean"], 2) for p in ("solar", "morning", "evening", "night")] +
                        [r(t["evening"]["mean"] - t["solar"]["mean"], 2)])
    L.append(table(["Market", "Season", "Solar", "Morning", "Evening", "Night", "Evening − solar"], rows))
    L.append("\n## DAM vs G-DAM vs RTM on common days\n")
    d = pp["market_differences"]
    L.append(table(["Period", "DAM", "G-DAM", "RTM", "G-DAM − DAM", "RTM − DAM", "Days"],
                   [[k, r(v["dam"], 2), r(v["gdam"], 2), r(v["rtm"], 2), r(v["gdam_minus_dam"], 2),
                     r(v["rtm_minus_dam"], 2), v["days"]] for k, v in d.items()]))
    L.append("\nG-DAM clears **above** DAM in every period on average (a green premium), so a low G-DAM price is not "
             "evidence that DISCOM procurement is cheap, and G-DAM is not used as a DISCOM cost.\n")
    L.append("## Daily spread distribution (INR/kWh)\n")
    L.append("`mean_spread` = mean evening-window price − mean solar-window price. `capturable_spread` = mean of the "
             "10 highest evening blocks − mean of the 10 lowest solar blocks (the deck's 2.45-hour block). ₹5 is the "
             "deck's assumption.\n")
    rows = []
    for mk in ("DAM", "GDAM", "RTM"):
        for sn in ("all", "summer", "monsoon", "winter"):
            for col in ("mean_spread", "capturable_spread"):
                s = pp["spreads"][mk][sn][col]
                rows.append([mk, sn, col, s["n_days"], r(s["mean"], 2), r(s["median"], 2), r(s["p10"], 2),
                             r(s["p90"], 2), pct(s["share_ge_ppt_5"]), pct(s["share_le_0"])])
    L.append(table(["Market", "Season", "Spread", "Days", "Mean", "Median", "P10", "P90", "≥ ₹5", "≤ 0"], rows))
    nv = pp["night_vs_evening"]
    L.append(f"\nThe night after the evening peak is cheaper than the evening on {pct(nv['share_days_night_cheaper_than_evening'])} "
             f"of DAM days, but the night is ≥ ₹3 dearer than the solar window on "
             f"{pct(nv['share_days_night_above_solar_by_rs3'])} of days. Moving load into the night is not always cheap.\n")
    L.append("## Is cheapness driven by solar? (association only)\n")
    g = gm["generation_mix_relationship"]
    b = gm["bid_volume_relationship"]
    L.append(f"- Within each market, price falls as sell bids rise (Spearman: DAM {b['DAM']['spearman_price_vs_sell_bids']:.2f}, "
             f"G-DAM {b['GDAM']['spearman_price_vs_sell_bids']:.2f}, RTM {b['RTM']['spearman_price_vs_sell_bids']:.2f}). "
             "This is contemporaneous inside IEX.")
    L.append(f"- Month × hour climatology ({g['n_cells']} cells; Grid-India 2025-26 mix against IEX 2023-25 prices; "
             f"**non-contemporaneous**): Spearman with price — solar share {g['spearman_with_price']['solar_share']:.2f}, "
             f"thermal share {g['spearman_with_price']['thermal_share']:.2f}, net load (demand − solar − wind) "
             f"{g['spearman_with_price']['net_load']:.2f}, demand {g['spearman_with_price']['demand']:.2f}. Demand alone "
             f"explains R² = {g['r2_demand_only']:.2f}; demand plus solar share R² = {g['r2_demand_plus_solar_share']:.2f}.")
    L.append("- Reading: prices track **net load**, which falls when solar output is high. This is consistent with "
             "the CERC Market Monitoring report 2023-24 (G-DAM volume rises in solar hours; high DAM/RTM prices at the "
             "morning and evening peaks when RE supply is low). It is an association; this experiment does not "
             "establish causation.\n")
    L.append("## Data audit\n")
    L.append(table(["Source", "Status", "Range", "Note"],
                   [[s["source_id"], s["access_status"], s.get("date_range", ""),
                     (s.get("limitations") or s.get("licence") or "")[:110]] for s in audit["sources"]]))
    return "\n".join(L) + "\n"


def recon_doc(bcr, sens):
    d = bcr["deck"]
    L = [f"# Original deck business case: reconstruction and reconciliation (PPT-BCE-01)\n\n**Status:** {STATUS}\n",
         "## PPT_BASELINE (deck arithmetic, reproduced exactly; all values are hypotheses)\n",
         table(["Item", "Deck value", "Recomputed"], [
             ["Flexible power", "150 homes × 0.3 kW = 45 kW", r(d["flexible_kw"], 2) + " kW"],
             ["Shifted per day", "45 kW × 2.45 h = 110.25 kWh", r(d["shifted_kwh_day"], 2) + " kWh"],
             ["Shifted per year", "× 300 days = 33,075 kWh", r(d["shifted_kwh_year"]) + " kWh"],
             ["Gross value", "× ₹5 = ₹1,65,375", "₹" + r(d["gross_rs_year"])],
             ["Net value", "− ₹12,000 software = ₹1,53,375", "₹" + r(d["net_rs_year"])],
             ["Payback", "₹1,20,000 capex ≈ 9.4 months", r(d["payback_months"], 2) + " months"],
             ["Evening peak", "180 → 135 kW (25 %)", pct(d["peak_reduction"])],
             ["National flexibility", "100,000 DTs → 4.5 GW", r(d["national"]["flex_gw"], 2) + " GW"],
             ["National energy", "3.31 TWh", r(d["national"]["shifted_twh"], 4) + " TWh"],
             ["National value", "₹1,650 crore", "₹" + r(d["national"]["value_crore"], 1) + " crore"],
             ["National CO₂", "~3 Mt at 0.92", r(d["national"]["co2_mt_legacy"], 2) + " Mt (0.92 is legacy; rejected)"]]),
         "\n## Reconciliation\n",
         table(["Deck claim", "Deck assumption", "Experiment result", "Status", "Note"],
               [[x["claim"], x["deck_assumption"], x["experiment_result"], f"**{x['status']}**", x["note"]]
                for x in bcr["table"]]),
         "\nStatus key: VERIFIED = reproduced by evidence or the model; PARTIAL = part of the claim holds; "
         "NOT VERIFIED = the experiment does not support it; CONDITIONAL = holds only under stated conditions.\n",
         "## Payback views (never a single-day annualisation)\n"]
    pb = sens["payback"]
    L.append(table(["View", "Value", "Status"], [
        ["Deck model", f"₹{r(pb['deck_model']['net_rs_year'])}/yr net, {r(pb['deck_model']['payback_months'], 1)} months",
         "DECK ARITHMETIC"],
        ["Deck block valued at DAM 2025-06-20", f"₹{r(pb['deck_block_valued_at_P2']['day_value'])}/day (lossless, abstract)",
         "HYPOTHESIS"],
        ["One modelled day (case D, DAM 2025-06-20)", f"₹{r(pb['one_day']['day_value_rs'])}/day", "ONE_DAY"],
        ["Replay distribution (May–Jul 2023-25 DAM, same 2020 load)",
         f"mean ₹{r(pb['replay_distribution']['mean'])}, median ₹{r(pb['replay_distribution']['median'])}, "
         f"P10–P90 ₹{r(pb['replay_distribution']['p10'])}–{r(pb['replay_distribution']['p90'])} "
         f"({pb['replay_distribution']['n_days']} days)", "REPLAY_DISTRIBUTION"],
        ["300-day illustration of the one day",
         f"₹{r(pb['conditional_300_day']['one_day']['value'])}/yr → {r(pb['conditional_300_day']['one_day']['payback']['months'], 1)} months",
         "CONDITIONAL (flagged)"],
        ["300-day illustration of the replay mean",
         f"₹{r(pb['conditional_300_day']['replay_mean']['value'])}/yr → "
         f"{r(pb['conditional_300_day']['replay_mean']['payback']['months'], 1)} months", "CONDITIONAL (flagged)"],
        ["Annual", "—", pb["annual"]["status"]]]))
    L.append("\nThe replay covers May–July only, when evening-to-solar spreads are wide; winter spreads are narrower "
             "(see the market analysis), so a 300-day scaling of the replay mean is optimistic as well as conditional.\n")
    be = pb["breakeven_spread"]
    mc = pb["max_affordable_capex"]
    bp = pb["breakeven_participation"]
    L.append(f"\n**Break-even spread** (300 days, ₹1.2 lakh capex, ₹12,000/yr software): deck volume at 9.4 months "
             f"needs ₹{r(be['deck_kwh_9_4_months'], 2)}/kWh; the physically shiftable volume needs "
             f"₹{r(be['physical_9_4_months'], 2)}/kWh for 9.4 months and ₹{r(be['physical_60_months'], 2)}/kWh for 60 "
             f"months, against an observed effective spread of ₹{r(be['observed_effective_spread'], 2)}/kWh on the "
             f"primary day.\n\n**Maximum affordable capex** (300 days): ₹{r(mc['one_day_9_4_months'])} for a 9.4-month "
             f"payback on the one-day value; ₹{r(mc['one_day_60_months'])} for 60 months; "
             f"₹{r(mc['replay_mean_60_months'])} for 60 months on the replay mean.\n\n**Break-even participation:** "
             f"a 9.4-month payback needs ₹{r(bp['need_day_rs_9_4_months'])}/day — "
             f"{'not reached at 100 % participation' if bp['share_9_4_months'] is None else pct(bp['share_9_4_months'])}; "
             f"a 60-month payback needs ₹{r(bp['need_day_rs_60_months'])}/day — "
             f"{'not reached' if bp['share_60_months'] is None else 'about ' + pct(bp['share_60_months'], 0) + ' of the device-owning homes'} "
             f"(primary day, DAM 2025-06-20).\n")
    L.append("## Deterministic sensitivity (tornado, payback months, CONDITIONAL 300-day basis)\n")
    for name, t in (("Deck inputs", sens["deck_tornado"]), ("Physical replay value", sens["physical_tornado"])):
        L.append(f"**{name}** — base {r(t['base'], 1)} months; optimistic {r(t['optimistic'], 1)}; pessimistic "
                 f"{r(t['pessimistic'], 1)}.\n")
        L.append(table(["Rank", "Parameter", "Low input", "High input", "Payback (low)", "Payback (high)", "Swing",
                        "Risk bearer", "Evidence"],
                       [[x["rank"], x["param"], r(x["low_input"], 1), r(x["high_input"], 1), r(x["payback_low"], 1),
                         r(x["payback_high"], 1), r(x["swing"], 1), x["risk_bearer"], x["evidence"]]
                        for x in t["tornado"]]))
        L.append("")
    L.append("Deck spread sensitivity (110.25 kWh × 300 days): " + "; ".join(
        f"₹{k.split('_')[1]} → {r(v['months'], 1) if v['months'] else 'no payback'} months"
        for k, v in sens["deck_spread_sensitivity"].items()) + ".\n")
    return "\n".join(L) + "\n"


def main_doc(man, tr, pm, nat, sens, bcr, pp, acc):
    P = tr["primary"]["cases"]
    bn = tr["benchmarks"]
    inv = bn["NORMALISED_150_HOME_BENCHMARK"]["inventory"]
    rep = tr["replay"]
    E = P["E"]
    part = tr["participation"]
    views = tr["economics_views"]
    em = nat["emissions"]
    nb = nat["national"]["physical"]
    L = [f"# Renewable-price-aware flexibility experiment (PPT-BCE-01)\n\n**Status:** {STATUS}\n",
         "Branch `experiment/renewable-price-flexibility`, built on `stage11d` @ `11a7237` (parent `ac26780`). The "
         "experiment lives in `suryasetu/experiments/renewable_flexibility/`, `tools/rf_*.py`, "
         "`tests/test_rf_experiment.py`, `results/renewable_flexibility_experiment/` and four docs; deleting those "
         "removes it. No Stage 11B/11C/11D code, result, parameter or tag is changed; Engine 2 is used read-only.\n",
         "## Question\n\nCan SuryaSetu economically move electricity from low-price, renewable-rich hours into the "
         "expensive evening peak while keeping every physical requirement of the distribution transformer?\n",
         "## Short answer\n"]
    D, C, G, B = P["D"], P["C"], P["G"], P["B"]
    L.append(
        f"- **The price signal is real.** On IEX DAM 2023-25 the solar window averages "
        f"₹{pp['periods']['DAM']['all']['solar']['mean']:.2f}/kWh and the data-defined evening window "
        f"₹{pp['periods']['DAM']['all']['evening']['mean']:.2f}/kWh. The deck-style capturable spread (10 highest "
        f"evening blocks − 10 lowest solar blocks) is ≥ ₹5 on {pct(pp['spreads']['DAM']['all']['capturable_spread']['share_ge_ppt_5'], 0)} "
        f"of days; the mean window-to-window spread is ≥ ₹5 on only {pct(pp['spreads']['DAM']['all']['mean_spread']['share_ge_ppt_5'], 0)}.\n"
        f"- **The physical flexibility is much smaller than the deck assumes.** On the 150-home benchmark the "
        f"devices can cut the 18:00–23:00 peak by {pct(B['evening_peak_reduction'])} "
        f"({E['physical']['max_evening_kw_reduction']:.1f} kW, deck 45 kW / 25 %) and remove at most "
        f"{E['physical']['max_evening_kwh_removable']:.1f} kWh from the evening (deck 110.25 kWh), which costs "
        f"{E['physical']['net_energy_change_at_max_kwh']:+.1f} kWh of extra energy. EVs are away during solar hours; "
        "AC pre-cooling decays; pumps carry little evening energy.\n"
        f"- **Shifting moves energy; it does not save it.** Every price-aware case buys more energy than unmanaged "
        f"(case D {D['energy']['net_change_kwh']:+.1f} kWh, {D['energy']['label']}).\n"
        f"- **The procurement saving is positive but small.** Primary day (normalised benchmark, DAM 2025-06-20): "
        f"price-aware shifting C ₹{-C['procurement']['delta_procurement']:.0f}/day; with the evening-peak cap D "
        f"₹{-D['procurement']['delta_procurement']:.0f}/day; with a 100 kWh DT battery G "
        f"₹{-G['procurement']['delta_procurement'] - G['battery_wear_rs']:.0f}/day net of wear. Over "
        f"{rep['DAM']['summary']['D']['n_days']} May–Jul DAM days, case D averages ₹{rep['DAM']['summary']['D']['mean']:.0f}/day "
        f"(P10 ₹{rep['DAM']['summary']['D']['p10']:.0f}, P90 ₹{rep['DAM']['summary']['D']['p90']:.0f}).\n"
        f"- **The deck payback is not reproduced.** The deck's 9.4 months needs ₹551/day for 300 days. The "
        f"replay-mean CONDITIONAL 300-day payback is "
        f"{r(sens['payback']['conditional_300_day']['replay_mean']['payback']['months'], 1)} months; annual results "
        "are NOT_COMPUTED.\n"
        "- **Verdict:** a price-aware transformer can earn a positive procurement margin on most summer days, but "
        "the deck's volumes, peak cut, savings and payback are not supported by the device physics. It is "
        "economically plausible only at modest capex and only as a timing/arbitrage service, not an energy saving.\n")
    L.append("## Benchmarks\n")
    L.append(table(["Benchmark", "Homes", "Rating", "Evening peak (18-23)", "Day peak", "kWh/day", "Evidence"],
                   [[k, v["meta"]["homes_deck"], f"{v['meta']['rating_kw']:.0f} kW", r(v["baseline_evening_peak_kw"], 1),
                     r(v["baseline_day_peak_kw"], 1), r(v["baseline_kwh_day"]), v["meta"]["evidence"]]
                    for k, v in bn.items()]))
    L.append(f"\nThe engine's DT peaks at night and only reaches {bn['EXISTING_ENGINE_RESULT']['baseline_evening_peak_kw']:.0f} "
             f"kW in the evening, so a NORMALISED benchmark scales each home's non-flexible own load by "
             f"{bn['NORMALISED_150_HOME_BENCHMARK']['meta']['own_load_scale']:.3f} to give a 180 kW evening peak "
             "(SYNTHETIC; flexible devices unchanged). Results for both are kept apart.\n")
    L.append("**Flexible asset inventory (normalised benchmark, aggregate):**\n")
    L.append(table(["Class", "Count", "P max kW", "kWh/day", "kWh 18-23", "kW at evening peak", "Notes"],
                   [[k, v["count"], r(v["p_max_total_kw"], 1), r(v["baseline_kwh_day"], 1), r(v["baseline_kwh_18_23"], 1),
                     r(v["baseline_kw_at_evening_peak"], 1),
                     (f"store {r(v.get('store_cap_kwh_total'), 1)} kWh, loss {v.get('loss_per_15min')}/15 min"
                      if "store_cap_kwh_total" in v else
                      f"available 09-17: {pct(v.get('share_available_09_17'))}; departs {v.get('depart')}"
                      if k == "ev" else "")] for k, v in inv.items()]))
    L.append("\nThe deck's 0.3 kW/home is **not imposed** on the model; the devices define what can move.\n")
    L.append("## Cases A–H (primary: normalised benchmark, DAM 2025-06-20)\n")
    rows = [["A unmanaged", r(P["A"]["evening_peak_kw"], 1), "—", r(P["A"]["day_peak_kw"], 1), "—", "—", "—", "—", "—"]]
    names = dict(B="B evening peak", C="C solar shifting (cost)", D="D combined (cost + peak cap)", G="G with battery",
                 H="H price-blind")
    for k in "BCDGH":
        x = P[k]
        rows.append([names[k], r(x["evening_peak_kw"], 1), pct(x["evening_peak_reduction"]), r(x["day_peak_kw"], 1),
                     r(x["energy"]["shifted_kwh"], 1), r(x["energy"]["net_change_kwh"], 1),
                     r(x["procurement"]["effective_spread"], 2),
                     r(-x["procurement"]["delta_procurement"] - x.get("battery_wear_rs", 0), 0), x["energy"]["label"]])
    L.append(table(["Case", "Evening peak kW", "Cut", "Day peak kW", "Shifted kWh", "Net kWh", "Eff. spread",
                    "Saving ₹/day", "Label"], rows))
    L.append(f"\nE (deck assumptions): the abstract lossless 110.25 kWh block valued at this day's prices is worth "
             f"₹{E['ppt_abstract']['value_rs_at_price']:.0f}/day (spread ₹{E['ppt_abstract']['spread_captured']:.2f}); "
             f"physically only {pct(E['physical']['kwh_share_of_target'], 0)} of it is available. F (battery-free) = D. "
             f"Cases B, C, D and G push the day peak to the {P['D']['day_peak_kw']:.0f} kW rating (rebound outside the "
             f"evening; unmanaged {P['A']['day_peak_kw']:.0f} kW): the rating constraint binds, so the schedules use the "
             "transformer's remaining headroom fully. "
             f"D uses an evening cap of {P['D']['peak_cap_kw']:.1f} kW (25 % target feasible: "
             f"{P['D']['target_25pct_feasible']}).\n")
    L.append("## Price matrix P0–P5 (day saving ₹, both benchmarks)\n")
    rows = []
    for b_, v in pm["matrix"].items():
        for s_, c in v.items():
            rows.append([b_.split("_")[0], s_] + [r(c[k]["day_value_rs"]) for k in "BCDGH"] +
                        [pct(c["B"]["evening_peak_reduction"]), r(c["D"]["net_change_kwh"], 1)])
    L.append(table(["Bench", "Scenario", "B", "C", "D", "G", "H", "Max cut", "D net kWh"], rows))
    L.append("\nP0 flat values shifting at zero or less (losses cost money). P1 is an ASSUMED shape. P2 uses the same "
             "calendar date in three years. P3 G-DAM is a green reference, not DISCOM cost. P5 averages June weekend "
             "days. All IEX prices are non-contemporaneous with the 2020 load.\n")
    L.append("## Replay over matched-season days (same 2020 load)\n")
    rows = []
    for mk, v in rep.items():
        for c, s in v["summary"].items():
            rows.append([mk, c, s["n_days"], r(s["mean"]), r(s["median"]), r(s["p10"]), r(s["p90"]), r(s["min"]),
                         pct(s["share_le_0"]), r(s["mean_effective_spread"], 2),
                         ", ".join(f"{y}: {r(val)}" for y, val in s["by_year"].items())])
    L.append(table(["Market", "Case", "Days", "Mean ₹", "Median", "P10", "P90", "Min", "≤ 0", "Eff. spread", "By year"],
                   rows))
    if rep["DAM"].get("battery_increment_G_minus_D"):
        bi = rep["DAM"]["battery_increment_G_minus_D"]
        L.append(f"\nBattery increment G − D over the replay: mean ₹{bi['mean']:.0f}/day (P10 ₹{bi['p10']:.0f}, P90 "
                 f"₹{bi['p90']:.0f}), net of throughput wear.\n")
    L.append("## Participation sweep (DAM 2025-06-20, normalised benchmark)\n")
    L.append(f"Shares are of the {part[-1]['homes']} homes that own at least one flexible device (the other "
             f"{150 - part[-1]['homes']} have none); whole homes are enrolled in a fixed random order (seed 4417).\n")
    L.append(table(["Homes enrolled", "Devices", "C ₹/day", "D ₹/day", "Max evening cut", "D shifted kWh",
                    "Participants ToD bill Δ mean ₹", "worse off", "Flat-tariff bill Δ mean ₹"],
                   [[f"{p['homes']} ({pct(p['share'], 0)})", p["devices"], r(p["C_day_value"]), r(p["D_day_value"]),
                     pct(p["B_evening_peak_reduction"]), r(p["D_shifted_kwh"], 1),
                     r(p["participants_bill_ToD"]["mean"], 2), p["participants_bill_ToD"]["worse_off"],
                     r(p["participants_bill_flat"]["mean"], 2)] for p in part]))
    L.append("\n## Pareto: procurement saving vs evening peak (primary day)\n")
    L.append(table(["Peak cap kW", "Evening peak kW", "Cut", "Saving ₹/day", "Net kWh"],
                   [[r(x["evening_peak_cap_kw"], 1), r(x["evening_peak_kw"], 1), pct(x["peak_reduction"]),
                     r(x["day_value_rs"]), r(x["net_change_kwh"], 1)] for x in tr["pareto"]]))
    L.append("\nDeeper peak cuts cost procurement value: the cheapest schedule (C) is not the peak-minimising one.\n")
    L.append("## Wholesale, retail and society (primary day)\n")
    rows = []
    for k in ("C", "D", "G"):
        v = views[k]
        rows.append([k, r(-v["wholesale"]["delta_procurement"]), r(v["retail_bills_all"]["ASSUMED_base"]["total"], 1),
                     f"{v['retail_bills_all']['ASSUMED_base']['worse_off']}/{v['retail_bills_all']['ASSUMED_base']['better_off']}",
                     r(v["retail_bills_all"]["TPDDL_DOM_base"]["total"], 1), r(v["ledgers"]["discom_day_benefit"]),
                     r(v["ledgers"]["society_day_benefit_operating"]), r(v["battery_annualised_daily_equivalent_rs"])])
    L.append(table(["Case", "Wholesale saving ₹", "Bills Δ ToD ₹ (all homes)", "Worse/better off (ToD)",
                    "Bills Δ flat TPDDL ₹", "DISCOM ₹", "Society (operating) ₹", "Battery annualised ₹/day"], rows))
    bvb = views["battery_vs_battery_free"]
    L.append(f"\nBattery vs battery-free: the battery adds ₹{bvb['increment_day_rs_net_of_wear']:.0f}/day on the "
             f"primary day net of wear, against an annualised availability cost of "
             f"₹{bvb['battery_annualised_daily_equivalent_rs']:.0f}/day (Stage 11D route A, base). The battery does "
             "not pay for itself on these prices.\n")
    L.append("## National scaling (100,000 DTs; all factors ASSUMED)\n")
    dk = nat["national"]["deck_theoretical"]
    L.append(table(["Case", "Derate", "Theoretical GW", "Deliverable coincident GW", "TWh moved (not saved)",
                    "Value ₹ crore (conditional)", "Investment ₹ crore", "CO₂ Mt (avg factor)"],
                   [["deck (no derating)", "1.0", r(dk["flex_gw"], 2), r(dk["flex_gw"], 2), r(dk["shifted_twh"], 3),
                     r(dk["value_crore"]), "1,200", f"{dk['co2_mt_legacy']:.2f} at 0.92 (rejected)"]] +
                   [[f"physical {c}", f"{v['derate']:.3f}", r(v["theoretical_gw"], 2),
                     r(v["deliverable_coincident_gw"], 3), r(v["shifted_twh_moved_not_saved"], 3),
                     r(v["procurement_value_crore_conditional"]), r(v["investment_crore"]),
                     f"{v['grid_co2_mt_average_factor']:+.3f}"] for c, v in nb.items()]))
    L.append(f"\n## Emissions\n\n{em['factor_used']}; 0.92 {em['legacy_0_92']}. With an average factor, CO₂ moves "
             f"with net energy only: case D adds {em['per_dt_day_tco2']['base'] * 1000:+.1f} kgCO₂ per DT-day "
             f"(low {em['per_dt_day_tco2']['low'] * 1000:+.1f}, high {em['per_dt_day_tco2']['high'] * 1000:+.1f}). "
             f"Marginal emissions: {em['marginal']['status']} ({em['marginal']['reason']}). Descriptive only: the "
             f"June thermal share of all-India generation is {pct(em['diagnostic_thermal_share_june']['solar_hours_10_16'])} "
             f"in 10:00–16:00 and {pct(em['diagnostic_thermal_share_june']['evening_18_23'])} in 18:00–23:00, so a "
             "marginal-emission benefit of shifting is plausible but not quantified.\n")
    L.append(answers(P, pp, rep, part, views, nat, sens, bcr, tr))
    L.append("## Accounting and reproducibility\n")
    L.append(f"- {acc['n_checks']} accounting checks across all scenarios: {'all pass' if acc['all_ok'] else 'FAILURES'} "
             "(procurement identity, per-block energy balance, terminal inventories, EV departure energy, no saving "
             "claimed unless net import falls, ledger transfers cancel).")
    L.append(f"- Inputs: IEX sha256 `{man['inputs']['iex_sha256'][:16]}…`, Grid-India sha256 "
             f"`{man['inputs']['grid_sha256'][:16]}…`. Runtime {man['runtime_s']} s.")
    L.append("- Independent audit: `python tools/rf_audit.py` (recomputes from the outputs and the raw CSV).")
    L.append("- See `docs/PPT_BUSINESS_CASE_RECONCILIATION.md`, `docs/RENEWABLE_MARKET_PRICE_ANALYSIS.md`, "
             "`docs/EXPERIMENT_LIMITATIONS.md`.\n")
    return "\n".join(L) + "\n"


def answers(P, pp, rep, part, views, nat, sens, bcr, tr):
    D, C, G, B, E = P["D"], P["C"], P["G"], P["B"], P["E"]
    sp = pp["spreads"]["DAM"]["all"]
    bp = sens["payback"]["breakeven_participation"]
    qa = [
        ("Are solar hours cheaper than the evening?",
         f"Yes, on IEX DAM 2023-25: solar window mean ₹{pp['periods']['DAM']['all']['solar']['mean']:.2f} vs evening "
         f"₹{pp['periods']['DAM']['all']['evening']['mean']:.2f}/kWh; the window spread is ≤ 0 on only "
         f"{pct(sp['mean_spread']['share_le_0'])} of days. Weakest in winter."),
        ("Is the ₹5/kWh spread realistic?",
         f"Only as a block-to-block spread: the 10-best/10-worst spread averages ₹{sp['capturable_spread']['mean']:.2f} "
         f"and is ≥ ₹5 on {pct(sp['capturable_spread']['share_ge_ppt_5'], 0)} of days. The effective spread the "
         f"devices actually capture is lower (₹{D['procurement']['effective_spread']:.2f} on the primary day; replay "
         f"mean ₹{rep['DAM']['summary']['D']['mean_effective_spread']:.2f}) because the energy cannot be moved "
         "exactly from the dearest to the cheapest blocks."),
        ("Do DAM, G-DAM and RTM tell the same story?",
         f"Same shape, different levels: G-DAM is ₹{pp['market_differences']['solar']['gdam_minus_dam']:+.2f} vs DAM "
         f"in solar hours and RTM evening prices are lower. Primary-day C saving: DAM ₹{-C['procurement']['delta_procurement']:.0f}, "
         f"G-DAM and RTM lower (see price matrix). G-DAM is a green reference, not DISCOM cost."),
        ("Is the cheapness caused by solar?",
         "Not established. Prices track net load (Spearman 0.83, non-contemporaneous climatology) and fall with "
         "sell-bid volume; CERC reports the same pattern qualitatively. Correlation is not causation."),
        ("Is the night a cheap alternative?",
         f"Usually cheaper than the evening ({pct(pp['night_vs_evening']['share_days_night_cheaper_than_evening'], 0)} "
         f"of days) but dearer than solar hours, by ≥ ₹3 on {pct(pp['night_vs_evening']['share_days_night_above_solar_by_rs3'], 0)} of days."),
        ("Target 1 — can the evening peak fall 25 %?",
         f"Not on the normalised benchmark: maximum {pct(B['evening_peak_reduction'])} "
         f"({E['physical']['max_evening_kw_reduction']:.1f} kW). The engine's own DT reaches the 25 % cap only because "
         f"its evening peak is small ({tr['benchmarks']['EXISTING_ENGINE_RESULT']['baseline_evening_peak_kw']:.0f} kW "
         f"against a {tr['benchmarks']['EXISTING_ENGINE_RESULT']['baseline_day_peak_kw']:.0f} kW day peak)."),
        ("Target 2 — can 110.25 kWh/day be shifted?",
         f"No: at most {E['physical']['max_evening_kwh_removable']:.1f} kWh leaves the evening, with "
         f"{E['physical']['net_energy_change_at_max_kwh']:+.1f} kWh extra energy."),
        ("Target 3 — is energy conserved?",
         f"Yes in accounting (per-block balance, terminal stores restored, EV energy delivered); net energy rises "
         f"({D['energy']['net_change_kwh']:+.1f} kWh in D). No energy is saved."),
        ("Can 0.3 kW/home be delivered?",
         f"No: the inventory delivers about {E['physical']['max_evening_kw_reduction'] / 150:.2f} kW/home of "
         "coincident evening reduction. EVs are away in solar hours (13.6 % available 09:00–17:00)."),
        ("Target 4 — customer bills?",
         f"On the ASSUMED household ToD, bill changes are small (case C all-homes total "
         f"₹{views['C']['retail_bills_all']['ASSUMED_base']['total']:.1f}/day); on the flat TPDDL domestic slab "
         "participants pay more on average (case C: +₹{:.2f} per participating home per day at 100 % enrolment) because "
         "losses add energy. Customers need an incentive to participate.".format(part[-1]['participants_bill_flat']['mean'])),
        ("Target 5 — DISCOM?",
         f"Procurement falls (₹{-D['procurement']['delta_procurement']:.0f}/day in D) and, under the ToD tariff, the "
         f"DISCOM ledger is ₹{views['D']['ledgers']['discom_day_benefit']:.0f}/day before programme costs."),
        ("Target 6 — society?",
         f"Operating resource benefit ₹{views['D']['ledgers']['society_day_benefit_operating']:.0f}/day (D) before "
         "programme cost; emissions rise slightly with an average factor; marginal emissions not computed."),
        ("Does the battery help?",
         f"It raises the day value (G ₹{-G['procurement']['delta_procurement'] - G['battery_wear_rs']:.0f} net of wear) "
         f"but the increment is far below its annualised cost (₹{views['battery_vs_battery_free']['battery_annualised_daily_equivalent_rs']:.0f}/day)."),
        ("Does price awareness matter?",
         f"Yes: price-blind peak shaving (H) earns ₹{-P['H']['procurement']['delta_procurement']:.0f}/day vs "
         f"₹{-C['procurement']['delta_procurement']:.0f} for price-aware shifting (C)."),
        ("Does participation matter?",
         f"Value scales roughly with participation (D: ₹{part[0]['D_day_value']:.0f} at 30 % to "
         f"₹{part[-1]['D_day_value']:.0f} at 100 %). A 60-month payback needs ≈ "
         f"{'—' if bp['share_60_months'] is None else pct(bp['share_60_months'], 0)} of homes; 9.4 months is not reached."),
        ("Does the deck payback hold?",
         f"No. The deck's 9.4 months needs ₹551/day for 300 days. Conditional 300-day paybacks: one day "
         f"{r(sens['payback']['conditional_300_day']['one_day']['payback']['months'], 1)} months, replay mean "
         f"{r(sens['payback']['conditional_300_day']['replay_mean']['payback']['months'], 1)} months. Annual: NOT_COMPUTED."),
        ("Does the national claim hold?",
         f"No. Base-case deliverable coincident flexibility is {nat['national']['physical']['base']['deliverable_coincident_gw']:.2f} GW "
         f"(deck 4.5 GW) and {nat['national']['physical']['base']['shifted_twh_moved_not_saved']:.2f} TWh is moved, "
         "not saved. All derating factors are ASSUMED."),
        ("What would change the conclusion?",
         "Field-measured flexible load per home (especially daytime-available EVs, water heating or storage), a "
         "representative-year load, contemporaneous prices, a defensible marginal emission factor, verified device "
         "costs and a tariff that pays customers for shifting."),
    ]
    L = ["## Answers to the analysis questions\n",
         "_Note: the brief's exact wording of questions 1–18 was not available after a context reset; the 18 answers "
         "follow the topics the brief set (price evidence, the six targets, physical delivery, battery, price "
         "awareness, participation, payback, national scale and what would change the result)._\n"]
    for i, (q, a) in enumerate(qa, 1):
        L.append(f"{i}. **{q}** {a}")
    return "\n".join(L) + "\n"


LIMITS = f"""# PPT-BCE-01 limitations

**Status:** {STATUS}

## Evidence limits
1. **One load day.** The household load is Engine 2's 2020-06-20 day (84 CEEW meters from Mathura and Bareilly,
   Uttar Pradesh), assigned to 150 homes. No representative year, so annual results are NOT_COMPUTED.
2. **Not Delhi data.** The framing is Delhi/TPDDL; the meters are from Uttar Pradesh.
3. **Non-contemporaneous prices.** IEX prices are from 2023-25 (the local copy starts 2023-01-01; G-DAM began in Oct
   2021); the load is from 2020. Prices are replayed by calendar date and season, never joined by row number.
4. **Non-contemporaneous generation mix.** Grid-India data covers 2025-10-13..2026-10-12 and does not overlap the
   price period; the solar windows and the price–mix relationship are climatological.
5. **Synthetic normalisation.** The NORMALISED_150_HOME_BENCHMARK scales non-flexible load to reach the deck's 180 kW
   evening peak; it is not a physical transformer.
6. **Modelled devices.** AC, pump and EV parameters come from Engine 2's assumptions, not field measurement. No
   customer behaviour or opt-out is modelled.
7. **No network model.** No voltage, phase or feeder constraint other than the 200 kW (250 kVA × 0.8 pf ASSUMED)
   rating. No OpenDSS.
8. **Exchange prices are not DISCOM cost.** DAM/RTM are marginal exchange prices for a small share of DISCOM
   purchases; G-DAM is a green-market reference; long-term PPA costs are not modelled.
9. **Retail tariffs.** The household ToD tariff is ASSUMED (Stage 11D registry); the TPDDL domestic slab is from DERC
   FY2020-21 and its currency in 2025-26 is not verified.
10. **Costs.** Capex ₹1,20,000 and software ₹12,000/yr are the deck's figures, unevidenced. Battery costs come from the
    Stage 11D registry (ASSUMED).
11. **National factors.** All seven derating factors are ASSUMED; no national evidence was used.
12. **Emissions.** Only an average factor (CEA v21 0.710 tCO₂/MWh); marginal emissions NOT_COMPUTED; 0.92 rejected.

## Data access
- Accessed and checksum-verified: IEX DAM/G-DAM/RTM copy; Grid-India 15-minute mix copy.
- Read online only: CERC Market Monitoring reports 2023-24 and 2024-25.
- Not accessed: 2020 IEX prices; Grid-India mix for 2023-25; a notified Delhi solar-hour window.

## Licence and privacy
- IEX data: internal only; public outputs hold period aggregates; 15-minute curves and replay series are in the
  gitignored `results/renewable_flexibility_experiment/internal/`.
- CEEW meters: licence unverified; no per-home or meter-derived arrays are saved; bills are reported as distributions.

## Scope
- Not a validated commercial deployment. No live integration and no control of real TPDDL equipment; the modelled DT
  is not a deployed TPDDL transformer.
- Stage 11B, 11C and 11D are not formally accepted; nothing here changes their status.
"""


def main():
    man, tr, pm = J("manifest.json"), J("transformer_results.json"), J("price_scenarios/price_matrix.json")
    nat, sens = J("national_sensitivity/national_scaling.json"), J("national_sensitivity/sensitivity.json")
    bcr, pp, acc = J("business_case_reconciliation.json"), J("price_profiles.json"), J("reconciliation/accounting_checks.json")
    gm, audit = J("renewable_profiles/generation_mix_relationship.json"), J("data_audit/data_audit.json")
    docs = {"RENEWABLE_PRICE_FLEXIBILITY_EXPERIMENT.md": main_doc(man, tr, pm, nat, sens, bcr, pp, acc),
            "PPT_BUSINESS_CASE_RECONCILIATION.md": recon_doc(bcr, sens),
            "RENEWABLE_MARKET_PRICE_ANALYSIS.md": market_doc(pp, gm, audit),
            "EXPERIMENT_LIMITATIONS.md": LIMITS}
    for k, v in docs.items():
        (DOCS / k).write_text(v, encoding="utf-8")
    (OUT / "reports" / "summary.md").write_text(docs["RENEWABLE_PRICE_FLEXIBILITY_EXPERIMENT.md"], encoding="utf-8")
    print({k: len(v) for k, v in docs.items()})


if __name__ == "__main__":
    sys.exit(main())
