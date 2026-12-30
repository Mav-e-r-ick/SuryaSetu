"""
Impact & Performance: one canonical backend view of energy, network, economic, customer and carbon impact for each
of the two (separate) demonstrator contexts.

Nothing here optimises anything. Full-site figures are read from a stored backend run (engine.run, public form);
DT #4417 figures are read from the recorded replay (replay4417). Derived numbers are simple, documented accounting on
those values (window splits of a change series, cumulative waterfall positions, emission-factor products), computed
here once so that no page computes its own version.

Carbon method labels: MEASURED_SETTLED (never available here), TIME_SPECIFIC_GRID_FACTOR (Grid-India 15-min
generation-mix average intensity, same calendar date in the Grid-India year; NOT marginal), AVERAGE_FACTOR (CEA v21
0.710 tCO2/MWh, indicative only), NOT_COMPUTED.
"""
from __future__ import annotations

import numpy as np

from . import replay4417 as R4

DT_H = 0.25
EF_AVG = 0.710                     # tCO2/MWh = kg/kWh, CEA v21 weighted average (Stage 11D / 11E convention)
FS_WIN = dict(evening=(72, 92, "18:00–23:00"), daytime=(36, 68, "09:00–17:00"))
DT_WIN = dict(evening=(72, 92, "18:00–23:00"), daytime=(36, 68, "09:00–17:00"))   # original M&V energy windows (mv.PEAK, mv.SOLAR)
SEG_LABEL = dict(residential="Residential", hospital="Hospital HOS-1", industrial="Industrial IND-1",
                 commercial="Commercial COM-1", water="Water pumping WTR-1", ev_depot="EV depot DEP-1", bess="BESS-1",
                 ac="Household AC", pump="Household pumps / geysers", ev="Household EVs")
SHIFT_RULE = ("LOAD SHIFTING (energy-neutral)", "LOAD SHIFTING WITH ADDITIONAL CONSUMPTION",
              "LOAD SHIFTING WITH NET ENERGY REDUCTION")


def classify(shifted, net):
    if shifted <= 1e-6:
        return "NO SHIFT"
    if abs(net) <= 0.005 * shifted:
        return SHIFT_RULE[0]
    return SHIFT_RULE[1] if net > 0 else SHIFT_RULE[2]


def window_flows(delta, win):
    """Gross in/out energy of one change series (kW) by window; identity: net = sum(in - out) over windows."""
    d = np.asarray(delta, float)
    mask = np.zeros(96, bool)
    out = {}
    for k, (a, b, _) in win.items():
        mask[a:b] = True
        out[k] = dict(out_kwh=float(np.clip(-d[a:b], 0, None).sum() * DT_H), in_kwh=float(np.clip(d[a:b], 0, None).sum() * DT_H))
    o = d[~mask]
    out["other"] = dict(out_kwh=float(np.clip(-o, 0, None).sum() * DT_H), in_kwh=float(np.clip(o, 0, None).sum() * DT_H))
    net = float(d.sum() * DT_H)
    out["net_kwh"] = net
    out["identity_residual"] = net - sum(v["in_kwh"] - v["out_kwh"] for k, v in out.items() if isinstance(v, dict))
    return out


def flow_diagram(by_segment, win):
    """Nodes and links for a Sankey-style view: sources (energy taken out of a window, or additional energy) ->
    segment -> sinks (energy put into a window, or net reduction). Balanced per segment by construction."""
    links = []
    for seg, f in by_segment.items():
        for w in list(win) + ["other"]:
            if f[w]["out_kwh"] > 0.05:
                links.append(dict(src=f"out:{w}", dst=f"seg:{seg}", kwh=f[w]["out_kwh"]))
            if f[w]["in_kwh"] > 0.05:
                links.append(dict(src=f"seg:{seg}", dst=f"in:{w}", kwh=f[w]["in_kwh"]))
        if f["net_kwh"] > 0.05:
            links.append(dict(src="out:additional", dst=f"seg:{seg}", kwh=f["net_kwh"]))
        elif f["net_kwh"] < -0.05:
            links.append(dict(src=f"seg:{seg}", dst="in:reduction", kwh=-f["net_kwh"]))
    return links


def _pct(b, a):
    return (a - b) / b * 100 if b else None


def _emissions(base, opt, ef, method, source, resolution):
    b = float((np.asarray(base) * DT_H * ef).sum())          # kW x h x kg/kWh = kg
    o = float((np.asarray(opt) * DT_H * ef).sum())
    return dict(method=method, source=source, resolution=resolution, baseline_kg=b, optimised_kg=o, change_kg=o - b,
                direction="INCREASE" if o - b > 0.05 else "DECREASE" if o - b < -0.05 else "NO CHANGE")


def _marginal(base, opt):
    """Marginal CO2 and water of the load change, from hourly factors estimated on Grid-India's real 15-minute mix
    (suryasetu.carbon_marginal). Two variants, because the evening margin is partly energy-limited hydro."""
    try:
        from ... import carbon_marginal as CM
        r = CM.shift_impact((np.asarray(opt) - np.asarray(base)) * DT_H)
    except Exception as e:                                   # factors file missing and no Grid-India data
        return f"NOT_COMPUTED: {e}"
    sr, ha = r["short_run"], r["hydro_adjusted"]
    return dict(method="MARGINAL_ESTIMATE", change_kg=sr["t"] * 1000, range_kg=[sr["low_t"] * 1000, sr["high_t"] * 1000],
                hydro_adjusted_kg=ha["t"] * 1000, hydro_adjusted_range_kg=[ha["low_t"] * 1000, ha["high_t"] * 1000],
                water_m3=r["water_m3"], direction="INCREASE" if sr["t"] > 5e-5 else "DECREASE" if sr["t"] < -5e-5 else "NO CHANGE",
                source="Hourly marginal factors estimated from Grid-India 15-min generation by source, Oct 2025 – Oct 2026 "
                       "(regression on demand, solar and wind held fixed; bootstrap 5–95 %); ASSUMED coal 0.95, gas 0.45 tCO₂/MWh",
                resolution="hour of day (marginal, not average)",
                note="Short-run: hydro that follows the evening load counts as zero-carbon. Hydro-adjusted: water not used "
                     "in the evening is used later and displaces coal then. Water: 3.5 m³/MWh of coal (MoEF&CC limit, ASSUMED).")


def waterfall(steps):
    """steps: list of (label, kind, value) with kind in total | delta | subtotal | not_computed. Returns floating-bar
    positions so the chart only draws them."""
    out, level = [], 0.0
    for label, kind, v, note in steps:
        if kind in ("total", "subtotal"):
            out.append(dict(label=label, kind=kind, value=v, start=0.0, end=v, note=note)); level = v
        elif kind == "delta":
            out.append(dict(label=label, kind=kind, value=v, start=level, end=level + v, note=note)); level += v
        else:
            out.append(dict(label=label, kind=kind, value=None, start=level, end=level, note=note))
    return out


# ================================================================================================= full-site
def fullsite(o, intensity=None, intensity_source=None):
    """o: a public engine.run result (lists). intensity: optional 96-block tCO2/MWh series (Grid-India)."""
    s = o["series"]
    b, x = np.asarray(s["site_import_unmanaged_kw"]), np.asarray(s["site_import_optimised_kw"])
    e, ec, q, n, seg = o["energy"], o["economics"], o["economics"]["perspectives"], o["network"], o["segments"]
    segflows = {k: window_flows(v, FS_WIN) for k, v in s["segment_change_kw"].items()}
    site = window_flows(x - b, FS_WIN)
    losses = {k: v["net_change_kwh"] for k, v in seg.items() if v["net_change_kwh"] > 0.05}
    energy = dict(
        import_unmanaged_kwh=float(b.sum() * DT_H), import_optimised_kwh=float(x.sum() * DT_H),
        shifted_kwh=e["shifted_kwh"], evening_removed_kwh=e["evening_energy_removed_kwh"],
        daytime_added_kwh=e["afternoon_energy_added_kwh"], net_change_kwh=e["net_daily_change_kwh"],
        storage_device_losses_kwh=float(sum(losses.values())), losses_by_segment=losses,
        classification=classify(e["shifted_kwh"], e["net_daily_change_kwh"]),
        by_segment={k: dict(label=SEG_LABEL[k], shifted_kwh=v["shifted_kwh"], net_change_kwh=v["net_change_kwh"],
                            evening_removed_kwh=v["evening_removed_kwh"], daytime_added_kwh=v["afternoon_added_kwh"],
                            dispatched=v["dispatched"]) for k, v in seg.items()},
        windows={k: v[2] for k, v in FS_WIN.items()}, site_window_flows=site, segment_window_flows=segflows,
        flow_links=flow_diagram(segflows, FS_WIN),
        reconciliation=dict(
            segment_net_sum_minus_site_net=float(sum(v["net_kwh"] for v in segflows.values()) - site["net_kwh"]),
            segment_series_sum_minus_site_delta_max_kw=float(np.abs(sum(np.asarray(v) for v in s["segment_change_kw"].values()) - (x - b)).max()),
            segment_evening_net_minus_site=float(sum(v["evening"]["in_kwh"] - v["evening"]["out_kwh"] for v in segflows.values())
                                                 - (site["evening"]["in_kwh"] - site["evening"]["out_kwh"]))),
        note="Energy shifted is not energy saved. Segment gross flows are per segment; the site nets segments against "
             "each other in each block, so the site's removed/added totals are smaller than the sum of segment flows.")
    ss = n["assets"]["SS-1"]
    peaks = dict(evening=[e["evening_peak_unmanaged_kw"], e["evening_peak_optimised_kw"]],
                 whole_day=[e["day_peak_unmanaged_kw"], e["day_peak_optimised_kw"]],
                 daytime=[e["daytime_peak_unmanaged_kw"], e["daytime_peak_optimised_kw"]])
    rose = sorted([dict(asset=a, before=v["base_peak_kw"], after=v["peak_kw"], loading=v["loading_pct"])
                   for a, v in n["assets"].items() if v["peak_kw"] > v["base_peak_kw"] + 0.5], key=lambda r: -(r["after"] - r["before"]))
    network = dict(
        focus="SS-1", peaks={k: dict(before=v[0], after=v[1], change_kw=v[1] - v[0], change_pct=_pct(*v)) for k, v in peaks.items()},
        loading_pct=[ss["base_loading_pct"], ss["loading_pct"]], overload_kwh=[sum(v["base_overload_kwh"] for v in n["assets"].values()),
                                                                         n["total_overload_kwh"]],
        overloaded=n["overloaded"], zero_margin=n["zero_margin"], assets_with_higher_peak=rose,
        thresholds={a: dict(b95=v["blocks_ge_95"], b99=v["blocks_ge_99"], b100=v["blocks_ge_100"]) for a, v in n["assets"].items()},
        thermal="NOT_MODELLED", forecast="NOT_MODELLED",
        explanation=([f"The whole-day SS-1 peak rises {peaks['whole_day'][0]:.0f} → {peaks['whole_day'][1]:.0f} kW: load "
                      "moved out of the evening creates a new daytime peak."] if peaks["whole_day"][1] > peaks["whole_day"][0] + 0.5 else []) +
                    ([f"{len(rose)} rated assets carry a higher peak than unmanaged (largest: {rose[0]['asset']} "
                      f"{rose[0]['before']:.0f} → {rose[0]['after']:.0f} kW): local flexibility can move stress upstream or "
                      "into the daytime."] if rose else []) +
                    ["Reinforcement avoidance is not claimed: no reinforcement costs or ratings exist in this model."])
    wf = waterfall([
        ("Gross modelled procurement-cost reduction", "total", ec["modelled_procurement_cost_reduction_rs"], "unmanaged − optimised procurement"),
        ("Residential programme cost", "delta", -ec["residential_programme_rs_day_eq"], "Stage 11D registry, daily equivalent (ASSUMED)"),
        ("Facility programme cost", "not_computed", None, "NOT COMPUTED: society and DISCOM results are upper bounds"),
        ("BESS annualised cost", "delta", -ec["bess_annualised_rs_day_eq"], "daily equivalent (ASSUMED); includes wear, so wear is not deducted twice"),
        ("Society result (upper bound)", "subtotal", q["society_resource_upper_bound_rs_day_eq"], ""),
        ("Customer bill transfers", "delta", ec["bill_changes_total_rs"], "− = customers pay less; a transfer, not a resource cost"),
        ("DISCOM result (upper bound)", "subtotal", q["discom_position_upper_bound_rs_day_eq"], "")])
    proc = waterfall([
        ("Unmanaged procurement cost", "total", ec["procurement_cost_unmanaged_rs"], ""),
        ("Value of removed energy", "delta", -ec["value_of_removed_energy_rs"], "energy no longer bought in its original blocks"),
        ("Cost of added energy", "delta", ec["cost_of_added_energy_rs"], "energy bought in its new blocks"),
        ("Optimised procurement cost", "subtotal", ec["procurement_cost_optimised_rs"], "")])
    op = waterfall([("Gross modelled procurement-cost reduction", "total", ec["modelled_procurement_cost_reduction_rs"], ""),
                    ("Battery throughput wear", "delta", -ec["bess_throughput_wear_rs"], ""),
                    ("Operating benefit after wear", "subtotal", q["operating_benefit_net_of_wear_rs"], "")])
    economics = dict(price=o["config"]["price"], price_basis=o["price_basis"],
                     procurement=dict(unmanaged=ec["procurement_cost_unmanaged_rs"], optimised=ec["procurement_cost_optimised_rs"],
                                      gross_reduction=ec["modelled_procurement_cost_reduction_rs"],
                                      added_cost=ec["cost_of_added_energy_rs"], removed_value=ec["value_of_removed_energy_rs"],
                                      wear=ec["bess_throughput_wear_rs"], operating=q["operating_benefit_net_of_wear_rs"]),
                     procurement_waterfall=proc, operating_waterfall=op, society_discom_waterfall=wf,
                     upper_bound=True, annual="NOT_COMPUTED: one reference day; not multiplied by 365",
                     wording=ec["wording"])
    hb = o["customers"]["household_bills"]
    customers = dict(households=hb if isinstance(hb, dict) else None, note=None if isinstance(hb, dict) else hb,
                     credit="NOT_MODELLED in the full-site network (no no-loss credit)",
                     facility_bills=o["customers"]["facility_bills"], comfort=o["customers"]["residential_comfort"],
                     ev_departure_energy_met=o["customers"]["ev_departure_energy_met"])
    avg = _emissions(b, x, EF_AVG, "AVERAGE_FACTOR", "CEA CO2 baseline database v21, weighted average 0.710 tCO2/MWh",
                     "annual average (one value)")
    carbon = dict(average=avg, engine_change_kg=o["emissions"]["tco2_change"] * 1000,
                  statement=(f"Estimated emissions {'increase' if avg['change_kg'] > 0 else 'decrease'}: "
                             f"{avg['change_kg']:+.1f} kg CO₂/day using an average emissions factor. Marginal emissions "
                             "impact: see the marginal estimate."),
                  marginal=_marginal(b, x), curtailment="NOT_COMPUTED: no curtailment data; solar-hour alignment is not avoided curtailment",
                  measured="NOT_AVAILABLE")
    if intensity is not None:
        carbon["time_specific"] = _emissions(b, x, np.asarray(intensity), "TIME_SPECIFIC_GRID_FACTOR", intensity_source,
                                             "15-min average generation-mix intensity (not marginal)")
    else:
        carbon["time_specific"] = "NOT_COMPUTED: Grid-India intensity data not available on this machine"
    pv = o["pv_bess"]["pv"]
    carbon["renewable_alignment"] = dict(
        daytime_share_of_import=[float(b[36:68].sum() / b.sum()), float(x[36:68].sum() / x.sum())],
        pv_generation_kwh=pv["generation_kwh"], pv_local_utilisation=[pv["base_local_utilisation"], pv["local_utilisation"]],
        reverse_flow_at_ss1_kwh=pv["city_reverse_flow_at_ss1_kwh"],
        note="Alignment = more of the site's import falls in 09:00–17:00 and more local PV is used on site. It is not "
             "avoided curtailment.")
    return dict(dataset="fullsite", run_id=o.get("run_id"), run_name=o["config"]["name"], energy=energy, network=network,
                economics=economics, customers=customers, carbon=carbon,
                labels=dict(evidence="MODELLED_FROM_REAL_INPUTS", scenario="ASSUMED_SCENARIO",
                            network="SYNTHETIC_ASSUMED (representative network; not an actual utility network)"))


# ================================================================================================= DT #4417
def dt4417(scen="suryasetu", public_safe=False):
    v = R4.load(public_safe=public_safe)
    raw = R4._raw()
    B, S = v["scenarios"]["baseline"], v["scenarios"][scen]
    b, x = np.asarray(B["net_kw"]), np.asarray(S["net_kw"])
    if scen == "suryasetu":
        bk = raw["by_kind"]
        kinds = {k: np.asarray(bk["suryasetu"][k]) - np.asarray(bk["baseline"][k]) for k in ("ac", "pump", "ev")}
        segflows = {k: window_flows(d, DT_WIN) for k, d in kinds.items()}
        split = "recorded by device class (sum of classes = transformer change, residual < 1e-9 kW)"
    elif scen == "battery":
        segflows = None
        split = "device split not recorded for this strategy (battery output recorded only in aggregate)"
    else:
        segflows = None
        split = "device split not recorded for this strategy"
    site = window_flows(x - b, DT_WIN)
    energy = dict(import_unmanaged_kwh=B["energy_kwh"], import_optimised_kwh=S["energy_kwh"],
                  shifted_kwh=S["evening_kwh_shifted"], evening_removed_kwh=S["evening_kwh_shifted"],
                  daytime_added_kwh=S["solar_hours_kwh_added"], net_change_kwh=S["extra_energy_kwh"],
                  storage_device_losses_kwh=S["extra_energy_kwh"] if S["extra_energy_kwh"] > 0 else 0.0,
                  losses_note="recorded net increase (store decay, battery round trip); not split further in the recording",
                  classification=classify(S["evening_kwh_shifted"], S["extra_energy_kwh"]),
                  by_segment={k: dict(label=SEG_LABEL[k], shifted_kwh=f["evening"]["out_kwh"] + f["other"]["out_kwh"] + f["daytime"]["out_kwh"],
                                      net_change_kwh=f["net_kwh"], evening_removed_kwh=f["evening"]["out_kwh"],
                                      daytime_added_kwh=f["daytime"]["in_kwh"], dispatched=True) for k, f in (segflows or {}).items()},
                  device_split=split, windows={k: w[2] for k, w in DT_WIN.items()}, site_window_flows=site,
                  segment_window_flows=segflows, flow_links=flow_diagram(segflows, DT_WIN) if segflows else [],
                  metric_note="Shifted / removed / added are the recorded M&V metrics of the original prototype.",
                  note="Energy shifted is not energy saved.")
    peaks = dict(evening=[B["evening_peak_kw"], S["evening_peak_kw"]], whole_day=[B["peak_kw"], S["peak_kw"]],
                 daytime=[B["daytime_peak_kw"], S["daytime_peak_kw"]])
    network = dict(focus=v["meta"]["dt"], peaks={k: dict(before=p[0], after=p[1], change_kw=p[1] - p[0], change_pct=_pct(*p)) for k, p in peaks.items()},
                   loading_pct=[B["peak_loading_pct"], S["peak_loading_pct"]], overload_kwh=[B["overload_kwh"], S["overload_kwh"]],
                   blocks=dict(b80=[B["blocks_above_80pct"], S["blocks_above_80pct"]], b90=[B["blocks_above_90pct"], S["blocks_above_90pct"]],
                               b100=[B["blocks_ge_100"], S["blocks_ge_100"]]),
                   thermal=dict(hotspot_max_c=[B["hotspot_max_c"], S["hotspot_max_c"]], loss_of_life_h=[B["loss_of_life_h"], S["loss_of_life_h"]],
                                label="MODELLED (IEC 60076-7), not measured"),
                   explanation=["A single transformer: no upstream network is modelled in the replay."] +
                               ([] if peaks["whole_day"][1] <= peaks["whole_day"][0] + 0.5 else ["The whole-day peak rises."]))
    sc = S
    wf = waterfall([
        ("Gross modelled procurement-cost reduction", "total", sc["discom_purchase_saving_rs_day"], "recorded"),
        ("Household ToD revenue given up", "delta", -sc["household_tod_saving_rs_day_total"], "customers' ToD bill savings (transfer)"),
        ("No-loss credit to worse-off homes", "delta", -sc["no_loss_credit_rs_day"], "programme rule of the original prototype"),
        ("DISCOM net after ToD and credit", "subtotal", sc["discom_purchase_saving_rs_day"] - sc["household_tod_saving_rs_day_total"] - sc["no_loss_credit_rs_day"], "before hardware and software costs"),
        ("Hardware, software and programme costs", "not_computed", None, "NOT COMPUTED as a daily figure (no representative year)")])
    proc = waterfall([("Unmanaged procurement cost", "total", B["purchase_cost_rs"], ""),
                      ("Change in procurement", "delta", S["purchase_cost_rs"] - B["purchase_cost_rs"], "recorded"),
                      ("Optimised procurement cost", "subtotal", S["purchase_cost_rs"], "")])
    economics = dict(price="IEX DAM 19 Jun 2025", price_basis=v["meta"]["price_source"],
                     procurement=dict(unmanaged=B["purchase_cost_rs"], optimised=S["purchase_cost_rs"],
                                      gross_reduction=B["purchase_cost_rs"] - S["purchase_cost_rs"], added_cost=None,
                                      removed_value=None, wear=None, operating=None),
                     procurement_waterfall=proc, operating_waterfall=None, society_discom_waterfall=wf, upper_bound=True,
                     annual="NOT_COMPUTED: one recorded day; not multiplied by 300 or 365",
                     wording="modelled procurement-cost reduction; not profit or realised savings")
    customers = dict(households=dict(homes_with_devices=sc["households_with_devices"], better_off=sc["households_better_off"],
                                     worse_off=sc["households_worse_off"],
                                     unchanged=sc["households_with_devices"] - sc["households_better_off"] - sc["households_worse_off"],
                                     worse_off_material=sc["households_worse_off_material"], total_change_rs=-sc["household_tod_saving_rs_day_total"],
                                     tariff="ASSUMED household ToD tariff (original prototype)"),
                     distribution="NOT_RECORDED: the replay stores counts only, no per-home distribution",
                     max_loss_rs=raw[MV_KEY(scen)]["worst_household_shortfall_rs_day"] if scen != "baseline" else None,
                     credit=dict(modelled=True, total_rs=sc["no_loss_credit_rs_day"],
                                 note="no-loss credit refunds every home whose ToD bill rises"))
    g = raw["grid"]
    ts = _emissions(b, x, np.asarray(g["intensity"]), "TIME_SPECIFIC_GRID_FACTOR", g["source"] + " (Grid-India 15-min generation mix × ASSUMED per-source factors)",
                    "15-min average generation-mix intensity (not marginal)")
    avg = _emissions(b, x, EF_AVG, "AVERAGE_FACTOR", "CEA CO2 baseline database v21, 0.710 tCO2/MWh", "annual average")
    carbon = dict(time_specific=ts, average=avg, recorded_check_kg=-g["co2_avoided_t"] * 1000,
                  statement=(f"Time-specific estimate: {ts['change_kg']:+.1f} kg CO₂/day (average generation-mix intensity by "
                             f"15-min block). Average-factor indicative estimate: {avg['change_kg']:+.1f} kg CO₂/day. "
                             "Marginal estimate: see below."),
                  marginal=_marginal(b, x), curtailment="NOT_COMPUTED: no curtailment data", measured="NOT_AVAILABLE",
                  renewable_alignment=dict(daytime_share_of_import=[float(b[36:68].sum() / b.sum()), float(x[36:68].sum() / x.sum())],
                                           note="Alignment is not avoided curtailment."))
    fl = np.asarray(v["series"]["flexibility_kw"])
    return dict(dataset="dt4417", scenario=scen, scenario_name=v["scenario_names"][scen], energy=energy, network=network,
                flex_offered_evening_max_kw=float(fl[68:96].max()),
                economics=economics, customers=customers, carbon=carbon,
                labels=dict(evidence="MODELLED_FROM_REAL_INPUTS", kind="RECORDED PROTOTYPE RUN (simulated intervention)"))


def MV_KEY(scen):
    return R4.MV_KEY.get(scen, "mv")
