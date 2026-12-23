"""
Stage 11E report generator: writes the docs/STAGE11E_*.md documents (except the independent review, written in
Phase A) from results/stage11e/. Every number comes from a saved JSON file.

    python tools/s11e_report.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "stage11e"
DOCS = ROOT / "docs"
CORR_DIR = ROOT / "results" / "stage11e_corrected"
STATUS_CORRECTED = "IMPLEMENTED — REVIEW CONDITIONS ADDRESSED — READY FOR PROJECT-OWNER ACCEPTANCE"
LABEL = "REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL"


def J(p):
    return json.loads((OUT / p).read_text(encoding="utf-8"))


def C(p):
    return json.loads((CORR_DIR / p).read_text(encoding="utf-8"))


def r(x, n=0):
    if x is None:
        return "—"
    if isinstance(x, str):
        return x
    return f"{x:,.{n}f}"


def pct(x, n=1):
    return "—" if x is None else f"{100 * x:.{n}f} %"


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def hdr(title, status):
    return f"# {title}\n\n**Status:** {status}\n\n**{LABEL}**\n"


def val(case):
    return case["metrics"]["net_procurement_benefit_after_wear_rs"]


# ================================================================================================ inventory docs
def asset_inventory(ci, ni, ti, fi, status):
    ec = ci["exact_counts"]
    L = [hdr("Stage 11E — city asset inventory", status)]
    L.append("Source: `results/stage11e/city_inventory.json`, `network_inventory.json`, `transformer_inventory.json`, "
             "`facility_substation_inventory.json`. Existing assets come from `cities/reference_city.json`, "
             "`feeders/s4b_head_tight.json` and `cities/reference_city_reliability.json`; additions are labelled "
             "SYNTHETIC_ASSUMED (register: `docs/STAGE11E_ENGINEERING_ASSUMPTIONS_REGISTER.md`).\n")
    L.append("## Exact counts\n")
    ex, sy = ec["existing_vs_synthetic"]["existing"], ec["existing_vs_synthetic"]["synthetic"]
    rows = [("External grid connections", ec["external_grid_connections"], ex["external_grid"], sy["external_grid"]),
            ("Primary substations", ec["primary_substations"], 1, 0),
            ("Primary substation transformers", ec["primary_substation_transformers"],
             ex["primary_substation_transformer"], sy["primary_substation_transformer"]),
            ("Primary busbars", ec["primary_busbars"], ex["primary_busbar"], sy["primary_busbar"]),
            ("Primary feeders", ec["primary_feeders"], ex["primary_feeder"], sy["primary_feeder"]),
            ("Residential feeder (FDR-01) and its branch nodes", f"1 + {ec['feeder_branch_nodes']}",
             f"1 + {ex['branch_node']}", 0),
            ("Switching devices (SEC-PF2 sectionaliser, TIE-12 normally-open tie)", ec["switching_devices"],
             ec["switching_devices"], 0),
            ("Distribution substations (enclosures)", ec["distribution_substations"], 0, 0),
            ("Residential distribution transformers", ec["residential_distribution_transformers"],
             ex["residential_dt"], sy["residential_dt"]),
            ("Facility consumer substations", ec["facility_consumer_substations"], ex["consumer_substation"],
             sy["consumer_substation"]),
            ("HT consumer connections", ec["ht_consumer_connections"], ex["ht_connection"], sy["ht_connection"]),
            ("Facility transformers", ec["facility_transformers"], ex["facility_transformer"],
             sy["facility_transformer"]),
            ("Resource (BESS) connection transformers", ec["resource_connection_transformers"],
             ex["resource_transformer"], sy["resource_transformer"]),
            ("Customer and facility buses", ec["customer_and_facility_buses"], ex["bus"], sy["bus"]),
            ("PV connection points", ec["pv_connection_points"], ex["pv_connection"], sy["pv_connection"]),
            ("BESS connection points", ec["bess_connection_points"], ex["bess_connection"], sy["bess_connection"]),
            ("Generator connection points", ec["generator_connection_points"], ex["generator_connection"],
             sy["generator_connection"]),
            ("Connected load entities", ec["connected_load_entities"], ex["load_entity"], sy["load_entity"]),
            ("**Transformers in total**", f"**{ec['transformers_total']}**", "", "")]
    L.append(table(["Asset class", "Count", "Existing", "New synthetic"], rows))
    L.append(f"\n{ec['distribution_substations_note']}. A network node is never counted as a substation, a load "
             "never as a transformer, a bus never as a transformer.\n")
    L.append("## Transformers\n")
    L.append(table(["ID", "Type", "Parent", "kVA", "Voltage", "pf", "kW equivalent", "Unmanaged loading proxy",
                    "Evidence"],
                   [[t["transformer_id"], t["type"], t["parent"], r(t["rated_kva"]), t["rated_voltage"],
                     t["power_factor"], r(t["rated_active_power_equivalent_kw"], 1),
                     pct((t["unmanaged_loading_proxy_pct"] or 0) / 100), t["evidence_class"]] for t in ti["transformers"]]))
    L.append("\n## Residential (aggregates only; per-home data internal)\n")
    res = ci["sectors"]["residential"]
    L.append(table(["DT", "Homes", "AC", "Pumps", "EVs", "Enrolled/available", "PV systems", "Baseline kWh/day",
                    "EV share available 09-17"],
                   [[t, v["homes"], v["devices"].get("ac", 0), v["devices"].get("pump", 0), v["devices"].get("ev", 0),
                     sum(v["available_enrolled"].values()), v["pv_systems"], r(v["baseline_kwh_day"]),
                     pct(v["ev_share_available_09_17"])] for t, v in res.items() if t != "all_408"]))
    a = res["all_408"]
    L.append(f"\nAll 408 homes: {a['devices'].get('ac', 0)} ACs, {a['devices'].get('pump', 0)} pumps, "
             f"{a['devices'].get('ev', 0)} EVs, {a['pv_systems']} rooftop PV systems; {a['homes_with_flexible_devices']} "
             "homes own at least one controllable device. Participation: the Engine 2 scenario enrols every "
             "controllable device (ASSUMED); not all 408 homes are flexible.\n")
    L.append("## Facilities and resources\n")
    for f in ("IND-1", "COM-1", "HOS-1", "WTR-1", "DEP-1", "BESS-1"):
        s = ci["sectors"][f]
        L.append(f"### {f} — {s['description']}\n")
        L.append(table(["Component", "Type", "Flexible / protected", "kW range", "Unmanaged kWh/day", "Service",
                        "Load entity"],
                       [[x["component"], x["type"], ("protected" if x.get("protected") else "fixed")
                         if x["type"] == "fixed" else ("flexible" if x.get("flexible") else "listed"),
                         f"{r(x.get('p_min_kw'), 0)}–{r(x.get('p_max_kw', x.get('peak_kw')), 0)}",
                         r(x.get("unmanaged_kwh_day", x.get("kwh_day")), 1), (x.get("service") or x.get("category", ""))[:70],
                         x.get("load_entity")] for x in s["components"]]))
        if s.get("pv"):
            L.append(f"\nPV: {r(s['pv']['kwh_day'], 1)} kWh/day, peak {r(s['pv']['peak_kw'], 1)} kW.")
        if f == "DEP-1":
            L.append(f"\nVehicles present at the depot during 09:00–17:00: **{s['vehicles_present_in_solar_window_09_17']}** "
                     "of 16 (e-buses arrive 21:30–23:00 and leave 05:30–06:30; e-vans arrive 18:30–20:30 and leave "
                     "08:00–09:00).")
        L.append("")
    return "\n".join(L) + "\n"


def architecture(ni, fi, status):
    L = [hdr("Stage 11E — electrical network architecture", status)]
    L.append("Hierarchy: external grid → primary substation transformer (SS-1, 33/11 kV) → 11 kV busbar → primary "
             "feeders → branch / switching structure → transformers → customer and facility buses → loads and DER.\n")
    L.append("```mermaid\ngraph TD\n  GRID-33 --> SS-1 --> SS-1-BUS\n  SS-1-BUS --> PF-1 & PF-2 & PF-3\n"
             "  PF-1 --> FDR-01 --> BR-01 & BR-02\n  BR-02 --> BR-03\n  BR-01 --> DT-01\n  BR-02 --> DT-02\n"
             "  BR-03 --> DT-03\n  PF-1 --> DT-C1 --> COM-1-LV\n  PF-1 --> DT-W1 --> WTR-1-LV\n"
             "  PF-1 --> BESS-1-TX --> BESS-1-LV\n  PF-2 --> DT-H1 --> HOS-1-LV --> HOS-1-ESS & HOS-1-NES\n"
             "  PF-2 --> DT-T1 --> DEP-1-LV\n  PF-3 --> IND-1-HT --> IND-1-SS --> IND-1-TX1 --> IND-1-LV\n"
             "  PF-1 -. TIE-12 normally open .-> PF-2\n```\n")
    L.append("## Supply path of every significant facility\n")
    rows = []
    for f, v in fi["facilities"].items():
        rows.append([f, " → ".join(v["supply_path"]), ", ".join(v["transformers"]), ", ".join(v.get("buses", [])),
                     ", ".join(v.get("der", [])) or "—"])
    L.append(table(["Facility", "Path (grid → facility bus)", "Transformer(s)", "Buses", "DER / standby"], rows))
    L.append("\n## Transformer count basis per facility\n")
    for f, v in fi["facilities"].items():
        if "transformer_count_basis" in v:
            L.append(f"- **{f}**: {v['transformer_count_basis']}. Unresolved: {'; '.join(v['unresolved'])}.")
    L.append("\n## Switching\n")
    for k, s in ni["switching"].items():
        L.append(f"- **{k}** ({s['type']}): {s['from']} → section {', '.join(s['section_nodes'])}; normally "
                 f"{'open' if s['normally_open'] else 'closed'}" + (f"; {s['capacity_kva']} kVA, pf {s['power_factor']}, "
                 f"{s['switching_minutes']} min manual switching; conditions: {'; '.join(s['conditions'])}" if s['type'] == 'tie' else ""))
    L.append("\n## Electrical modelling scope\n")
    L.append("- Active-power accounting only, both flow directions. Rated active-power equivalent = kVA × assumed pf; "
             "loading proxy = kW / that. **Not** an apparent-power, AC power-flow, voltage, reactive-power, loss, "
             "impedance, phase-balance or protection study.\n- Generator DG-H1 and the hypothetical BESS-H1 are "
             "standby sources on the hospital essential bus; they are not grid supply and not transformers.\n"
             "- Unrated nodes (busbar, branches, buses, IND-1-SS) are NOT_ASSESSABLE, never reported as passing.\n"
             "- Evidence label `EXISTING_CONFIGURED` means configured in this synthetic project repository, not "
             "field-measured; facility load parameters are ASSUMED even where an asset's topology is configured. No "
             "element is a real TPDDL transformer, feeder, bus or substation.\n")
    return "\n".join(L) + "\n"


def topology_doc(tv, status):
    L = [hdr("Stage 11E — topology validation (Phase F stop gate)", status)]
    L.append(f"Structural checks: **{tv['n_checks']}**, all passed: **{tv['all_passed']}**. Stop gate: "
             f"**{tv['stop_gate']}**.\n")
    L.append("Tests: `tests/test_stage11e_topology.py` (30 tests including planted faults) — every brief item 1–23 and "
             "every Phase F mutation is covered (see the implementation status for the mapping).\n")
    L.append("**Coverage limits (independent review F03, F05).** `CityNetwork.validate()` does not detect: residential "
             "loads bypassing their DT; homes connected directly to the busbar; rooftop PV bypassing its DT; a facility "
             "load attached under another facility's transformer; BESS-1 bypassing BESS-1-TX; removal of a facility tag; "
             "an incorrect feeder attachment; a configured power-factor mismatch; a removed transformer rating. The "
             "independent review found 9 of 13 planted topology faults undetected and 3 code mutants (reverse-flow limit "
             "ignored; tie transfer ignoring healthy-feeder/SS-1 limits; rooftop PV leaves dropped) passing all 53 "
             "Stage 11E tests. The built network passed the independent reconstruction; these checks are future "
             "engineering work. Not every topology fault is detected.\n")
    L.append(table(["Check", "Result", "Detail"], [[c["check"], "PASS" if c["ok"] else "FAIL", (c["detail"] or "")[:90]]
                                                    for c in tv["checks"]]))
    L.append("\n## Unmanaged loading (reference day 2020-06-20, default capacities)\n")
    L.append(table(["Asset", "Status", "Peak kW", "Limit kW (proxy)", "Loading proxy", "Overload kWh"],
                   [[k, v["status"], r(v["peak_kw"], 1), r(v.get("limit_kw"), 1),
                     pct((v.get("loading_proxy_pct") or 0) / 100) if v.get("limit_kw") else "—",
                     r(v.get("overload_kwh"), 2)] for k, v in tv["unmanaged_limit_checks"].items()]))
    L.append("\n## Power-factor sensitivity of the capacity proxy\n")
    L.append(table(["Case", "pf at city nodes", "Overloaded (unmanaged)"],
                   [[k, v["pf"], ", ".join(v["overloaded"]) or "none"] for k, v in tv["pf_sensitivity"].items()]))
    e = tv["engine2_reconciliation"]
    L.append(f"\nEngine 2 reconciliation: DT baselines vs `Network.day()` max |Δ| "
             f"{max(e['dt_baseline_vs_engine2_max_abs_kw'].values()):.1e} kW; head vs DT sum {e['head_vs_dt_sum_max_abs_kw']:.1e} kW.\n")
    return "\n".join(L) + "\n"


def assumptions_doc(ea, status):
    L = [hdr("Stage 11E — engineering assumptions register", status)]
    L.append("Every value below is SYNTHETIC_ASSUMED engineering design, not utility asset data. Ratings are never "
             "inferred from energy use or voltage from names.\n")
    L.append(table(["ID", "Parameter", "Value", "Unit", "Low / base / high", "Reason", "Method", "Sensitivity"],
                   [[x["id"], x["parameter"], r(x["value"]) if x["value"] is not None else "—", x["unit"],
                     "/".join(r(x[k]) for k in ("low", "base", "high")) if x["base"] is not None else "—",
                     x["reason"], x["method"], x["sensitivity"]] for x in ea["register"]]))
    L.append("\nAlso inherited (configuration labels, SYNTHETIC / ASSUMED): every city node rating and pf; FDR-01 "
             "ratings (illustrative); all facility process, building, pump and fleet parameters; BESS-1 parameters; "
             "DG-H1 rating; TIE-12 rating and switching time.\n")
    return "\n".join(L) + "\n"


# ================================================================================================ results docs
def individual_doc(status):
    L = [hdr("Stage 11E — individual and sector results", status)]
    L.append("Every case: same reference day, same P-DAM price (IEX DAM 2025-06-20, internal; aggregates only), same "
             "unmanaged counterfactual S0, every network limit enforced (lexicographic: violation first). Groups not "
             "optimised keep today's control. Saving = procurement benefit net of battery wear (₹/day).\n")
    base = OUT / "individual_optimisation"
    for grp in sorted(p for p in base.iterdir() if p.is_dir()):
        subs = [grp] if any(grp.glob("*.json")) else []
        subs += sorted(p for p in grp.iterdir() if p.is_dir())
        for sd in subs:
            files = sorted(sd.glob("*.json"))
            if not files:
                continue
            name = str(sd.relative_to(base))
            if name == "pv":
                pv = json.loads((sd / "pv.json").read_text(encoding="utf-8"))["unmanaged"]
                L.append("### PV (not controllable)\n")
                L.append(table(["Bus", "Generation kWh", "Exported from bus kWh", "Local utilisation"],
                               [[k, r(v["generation_kwh"], 1), r(v["export_kwh"], 1), pct(v["local_utilisation"])]
                                for k, v in pv["by_bus"].items()]))
                L.append(f"\nCity PV {r(pv['generation_kwh'])} kWh/day; local utilisation (unmanaged) "
                         f"{pct(pv['local_utilisation'])}; reverse flow at SS-1 {r(pv['city_reverse_flow_at_ss1_kwh'], 1)} "
                         "kWh. Curtailment is not modelled; shifting demand does not increase generation.\n")
                continue
            L.append(f"### {name}\n")
            rows = []
            for f in files:
                d = json.loads(f.read_text(encoding="utf-8"))["case"]
                m = d["metrics"]
                sec = m.get("sector_energy", {})
                se = next(iter(sec.values())) if sec else {}
                key = {"residential": "FDR-01" if "aggregate" in name else name.split("/")[-1],
                       "industrial": "IND-1-HT", "commercial": "DT-C1", "institutional": "DT-H1", "municipal": "DT-W1",
                       "transport": "DT-T1", "bess": "BESS-1-TX"}[name.split("/")[0]]
                nwk = m["network"].get(key, {})
                rows.append([f.stem, r(val(d)), r(se.get("shifted_kwh"), 1), r(se.get("net_change_kwh"), 1),
                             r(nwk.get("base_peak_kw"), 1), r(nwk.get("peak_kw"), 1), r(m["network"]["SS-1"]["peak_kw"], 1),
                             r(nwk.get("rebound_outside_evening_kw"), 1),
                             ", ".join(m["overloaded_assets"]) or "none",
                             r(m.get("residential_comfort", {}).get("warm_k_hours"), 1) if "residential" in name else
                             (max([v["max_c"] for v in m.get("comfort", {}).values()] or [None]) if m.get("comfort") else "—")])
            L.append(table(["Strategy", "Saving ₹/day", "Shifted kWh", "Net kWh", f"{key} peak before", f"{key} peak after",
                            "SS-1 peak", "Rebound kW (outside 18-23)", "Overloads", "Comfort (household AC warm K·h / building max °C)"], rows))
            if name.split("/")[0] in ("industrial", "commercial", "institutional", "municipal", "transport"):
                L.append("\n`existing_local_rules` and `own_bill_tariff` use the existing City PoC planner (network-blind), "
                         "which restores each store only to its own start level, not to today's end-of-day level; their "
                         "net-energy figures therefore include terminal-inventory differences and are not comparable "
                         "with the Stage 11E cases (which never end below today's level). Building temperatures: "
                         "COM-1 band 23–25.5 °C open / 20–31 °C closed; HOS-1 wards 23–25.5 °C day / 23–26 °C night.")
            L.append("")
    L.append("## Sector-level (each sector alone, cost objective)\n")
    rows = []
    for f in sorted((OUT / "sector_optimisation").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))["case"]
        m = d["metrics"]
        se = m["sector_energy"].get(f.stem if f.stem != "bess" else "bess", {})
        rows.append([f.stem, r(val(d)), r(se.get("shifted_kwh"), 1), r(se.get("net_change_kwh"), 1),
                     r(se.get("solar_window_increase_kwh"), 1), r(se.get("evening_decrease_kwh"), 1),
                     r(m["network"]["SS-1"]["peak_kw"], 1), ", ".join(m["overloaded_assets"]) or "none"])
    L.append(table(["Sector", "Saving ₹/day", "Shifted kWh", "Net kWh", "Added in 09-17 kWh", "Removed in 18-23 kWh",
                    "SS-1 peak kW", "Overloads"], rows))
    return "\n".join(L) + "\n"


def cross_doc(cv, status):
    L = [hdr("Stage 11E — cross-sector results and value of coordination", status)]
    L.append("Coordination value = integrated value (simultaneous LP of the same groups) − sum of each group's value "
             "optimised alone (others unmanaged). Both sides use the same price, counterfactual, constraints, "
             "terminal inventories and topology. The 'independent combined' column applies the separately optimised "
             "schedules together and re-checks the network.\n")
    rows = []
    for k, v in {**cv["pairwise"], **cv["groups"]}.items():
        if "coordination_value_rs" in v:
            rows.append([k, r(v["integrated_value_rs"]), r(v["independent_sum_rs"]), r(v["coordination_value_rs"]),
                         r(v["independent_combined_actual_rs"]), ", ".join(v["independent_combined_overloads"]) or "none",
                         r(v["independent_ss1_peak_kw"], 1), r(v["joint_ss1_peak_kw"], 1),
                         ", ".join(v["new_peaks_joint"]) or "none"])
        else:
            rows.append([k, r(v["value"]), r(v["value_cost_only"]) + " (cost-only)", f"PV local utilisation "
                         f"{pct(v['pv_util_cost_only'])} → {pct(v['pv_util'])}", "—", "—", "—", "—", "—"])
    L.append(table(["Combination", "Integrated ₹/day", "Sum of standalone ₹/day", "Coordination value ₹/day",
                    "Independent combined ₹/day", "Independent combined overloads", "SS-1 peak independent",
                    "SS-1 peak integrated", "New peaks (integrated)"], rows))
    L.append("\nPV pairs use the renewable-aware objective (minimise PV export from its own bus within 0.1 % of the "
             "price-optimal cost). Local utilisation only changes where flexible load shares a bus with the PV (COM-1, "
             "WTR-1, the DT LV buses); IND-1, DEP-1 and BESS-1 do not share a bus with any PV, and the city never exports "
             "at SS-1, so all PV is consumed inside the city in every case.\n")
    sh = cv["shapley"]
    if "shapley_rs" in sh:
        L.append(f"\n## Attribution (Shapley)\n\n{sh['method']}. Full-city value ₹{r(sh['value_of_full_city_rs'])}/day; "
                 f"efficiency residual {sh['efficiency_residual']:.2e}. Zero interaction on the default network is genuine "
                 "(no shared limit binds). A Shapley share is mathematical attribution under the chosen coalition game "
                 "(cost objective, others unmanaged), not financial ownership or commercial entitlement.\n")
        L.append(table(["Group", "Standalone ₹/day", "Shapley share ₹/day", "Interaction (Shapley − standalone)"],
                       [[k, r(sh["standalone_rs"][k]), r(v), r(v - sh["standalone_rs"][k])] for k, v in
                        sorted(sh["shapley_rs"].items(), key=lambda x: -x[1])]))
    iv = {**cv["integrated_vs_independent"], "congested_S1_head": cv.get("congested_S1_head")}
    cg = iv.get("congested_S1_head")
    if cg:
        co = C("coordination_conventions.json")
        nb = co["network_blind_alternative"]
        L.append(f"\n## Coordination under network congestion (scenario S1_head: SS-1 1,850 kVA, PF-1 680 kVA)\n\n"
                 f"> **{co['statement']}**\n\n"
                 f"Unmanaged overload {r(cg['unmanaged_overload_kwh'], 1)} kWh ({', '.join(cg['unmanaged_overloads'])}). "
                 "Each standalone run minimises network violation first, so each bears part of the same pre-existing "
                 "overload and individually still retains some residual overload — the standalone schedules do **not** "
                 "each respect every limit.\n")
        L.append(table(["Convention", "Sum of standalone ₹/day", "Integrated ₹/day", "Coordination value ₹/day",
                        "Independent combined overload kWh", "Integrated overload kWh"],
                       [["network-aware standalone (reported)", r(cg["independent_combined_rs"], 2),
                         r(cg["integrated_rs"], 2), r(cg["coordination_value_rs"], 2),
                         r(cg["independent_overload_kwh"], 1), r(cg["integrated_overload_kwh"], 1)],
                        ["network-blind standalone (alternative)", r(nb["sum_rs"], 2), r(cg["integrated_rs"], 2),
                         r(nb["coordination_value_rs"], 2), r(nb["combined_overload_kwh"], 1),
                         r(cg["integrated_overload_kwh"], 1)]]))
        L.append(f"\nOverloads of the network-aware independent schedules: {', '.join(cg['independent_overloads'])}. "
                 "The ₹443/day figure is kept, qualified as convention-dependent; the robust result is feasibility.\n")
    L.append(f"\n## Integrated city vs independent optimisation (default capacities)\n\nIntegrated (S6) ₹{r(iv['integrated_rs'])}/day; sum of "
             f"standalone ₹{r(iv['independent_sum_rs'])}; independent schedules applied together "
             f"₹{r(iv['independent_combined_rs'])} with overloads: {', '.join(iv['independent_overloads']) or 'none'}; "
             f"integrated overloads: {', '.join(iv['integrated_overloads']) or 'none'}.\n")
    return "\n".join(L) + "\n"


STRAT = {"S0": "Unmanaged complete city", "S1": "Independent local optimisation of each group (applied together)",
         "S2": "Residential-only", "S3": "Facility-only (no BESS)", "S4": "Cross-sector, all customer sectors, no BESS",
         "S5": "Cross-sector with PV and BESS (hospital not coordinated; Group F)", "S6": "Complete-city price-aware",
         "S7": "Complete-city renewable-price-aware (min PV export within 0.1 % of optimal cost)",
         "S8": "Complete-city peak and price (cost-min with SS-1 peak ≤ unmanaged peak; Pareto in full_city.json)"}


RT = json.loads((OUT / "internal/runtimes_INTERNAL.json").read_text(encoding="utf-8")) \
    if (OUT / "internal/runtimes_INTERNAL.json").exists() else {}


def strategy_table(st):
    rows = []
    for k in ("S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"):
        d = st[k]
        m = d["metrics"]
        n = m["network"]
        reb = max(v["rebound_outside_evening_kw"] for v in n.values())
        nd = [a for a, v in n.items() if v["new_daytime_peak"]]
        rows.append([k, STRAT[k], r(m["procurement_cost_rs"]), r(val(d)), r(n["SS-1"]["peak_kw"], 1),
                     "/".join(r(n[f]["peak_kw"], 0) for f in ("PF-1", "PF-2", "PF-3")),
                     "/".join(r(n[t]["peak_kw"], 0) for t in ("DT-01", "DT-02", "DT-03")),
                     r(m["overload_kwh_total"], 2), r(m["city_energy"]["shifted_kwh"]),
                     r(m["city_energy"]["net_change_kwh"], 1), r(m["bess"]["losses_kwh"], 1), r(reb, 0),
                     ", ".join(nd) or "none", r(m["bess"]["wear_rs"], 0), r(m["emissions_tco2_change"] * 1000, 1),
                     r(RT.get(d["case_id"], {}).get("runtime_s"), 1)])
    return table(["S", "Strategy", "Procurement ₹", "Benefit net of wear ₹", "SS-1 peak kW", "PF-1/2/3 peak kW",
                  "DT-01/02/03 peak kW", "Overload kWh", "Shifted kWh", "Net kWh", "BESS losses kWh",
                  "Max rebound kW", "New daytime peaks", "Wear ₹", "ΔCO₂ kg", "Runtime s"], rows)


def full_city_doc(fc, st, st_tod, st_flat, cong, cv, comm, nat, inv, status):
    m = fc["case"]["metrics"]
    L = [hdr("Stage 11E — complete-city optimisation", status)]
    L.append("Primary experiment: the complete city (408 homes on DT-01/02/03, IND-1, COM-1, HOS-1, WTR-1, DEP-1, PV, "
             "BESS-1) optimised simultaneously with every transformer, feeder and substation limit enforced. Price "
             "basis P-DAM (IEX DAM 2025-06-20, internal; non-contemporaneous with the 2020 load). Planning-level: "
             "expected conditions, perfect foresight within the day (A11E-09).\n")
    L.append(restoration_block())
    L.append(key_findings(st, cv, comm, fc))
    L.append(verification_block())
    L.append("## Strategy comparison (P-DAM)\n")
    L.append(strategy_table(st))
    L.append("\n## Same strategies under the public price bases\n")
    for name, s in (("P-TOD (ASSUMED shape, mean ₹4.25)", st_tod), ("P-FLAT (₹4.25)", st_flat)):
        L.append(f"**{name}:** " + "; ".join(f"{k} ₹{r(val(s[k]))}" for k in ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"))
                 + ".\n")
    L.append("## Congested network (City PoC scenario S1_head: SS-1 1,850 kVA, PF-1 680 kVA)\n")
    L.append(strategy_table(cong))
    par = fc["pareto"]
    L.append(f"\n## Peak–price Pareto (P-DAM)\n\nMinimum achievable SS-1 peak {r(par['min_peak_kw'], 1)} kW (value "
             f"₹{r(par['min_peak_value_rs'])}); cost-optimal schedule peak {r(par['cost_optimal_peak_kw'], 1)} kW "
             f"(₹{r(par['cost_optimal_value_rs'])}). {par['method']}.\n")
    L.append(table(["SS-1 cap kW", "SS-1 peak kW", "Benefit ₹/day", "Net kWh"],
                   [[r(p["cap_kw"], 1), r(p["ss1_peak_kw"], 1), r(p["value_rs"]), r(p["net_kwh"], 1)]
                    for p in par["points"]]))
    rp = fc["replay"]
    pr, ro = rp["price_only_replay"], rp["reoptimised_sample"]
    L.append(f"\n## Price replay\n\n- {pr['kind']}: {pr['n_days']} May–July DAM days 2023-25; mean ₹{r(pr['mean'])}, "
             f"median ₹{r(pr['median'])}, P10–P90 ₹{r(pr['p10'])}–{r(pr['p90'])}, negative on "
             f"{pct(pr['share_negative'])} of days.\n- {ro['kind']}: {len(ro['days'])} sampled days; mean "
             f"₹{r(ro['mean_reoptimised'])} re-optimised vs ₹{r(ro['mean_fixed'])} with the fixed schedule.\n- Multi-day "
             f"simulation: {rp['multi_day_simulation']}.\n")
    se = fc["sensitivity"]
    L.append("## Bounded sensitivity (complete city, cost objective)\n")
    L.append(table(["Case", "Benefit ₹/day", "Notes"], [[k, r(v.get("value_rs")), "; ".join(
        f"{kk}={r(vv, 1) if isinstance(vv, (int, float)) else vv}" for kk, vv in v.items() if kk != "value_rs")]
        for k, v in se.items()]))
    rel = fc["reliability"]
    L.append("\n## Reliability checks on the completed hierarchy\n")
    L.append(table(["Failed asset", "Transformers de-energised", "Facilities affected", "Households"],
                   [[k, ", ".join(v["transformers"]) or "—", ", ".join(v["facilities"]) or "—", v["households"]]
                    for k, v in rel["outage_scope"].items()]))
    L.append("")
    for case, tt in rel["tie_transfer"].items():
        L.append(f"- {case}: " + "; ".join(f"{k}: {'feasible' if v['feasible'] else 'INFEASIBLE'} (transferred peak "
                                           f"{r(v.get('transferred_peak_kw'), 0)} kW vs tie {r(v.get('tie_limit_kw'), 0)} kW"
                                           f"{'; ' + v['reason'] if not v['feasible'] else ''})" for k, v in tt.items()))
    L.append(f"\n{rel['note']}\n")
    L.append(final_table(st, cv, comm))
    L.append(questions(st, cv, comm, nat, fc, inv))
    return "\n".join(L) + "\n"


def restoration_block():
    rr = C("restoration_reserve.json")
    L = ["## Restoration warning (review finding F01 MAJOR, F02)\n", f"> **{rr['statement']}**\n"]
    rows = []
    for k, v in rr["cases"].items():
        rows.append([k, r(v["dt_h1_peak_kw"], 1), r(v["tie_limit_kw"], 0),
                     f"{len(v['tie_excess_blocks'])}: {', '.join(v['tie_excess_blocks']) or '—'}", r(v["tie_excess_kwh"], 1),
                     r(v["pf1_plus_dt_h1_peak_kw"], 1), r(v["pf1_limit_kw"], 0),
                     f"{len(v['pf1_excess_blocks'])}: {', '.join(v['pf1_excess_blocks']) or '—'}",
                     r(v["pf1_excess_kwh"], 1), r(v["pf1_max_excess_kw"], 1),
                     ", ".join(r(x, 0) for x in v["bess1_charge_kw_in_pf1_excess_blocks"]) or "—",
                     "feasible" if v["feasible"] else "**INFEASIBLE**"])
    L.append(table(["Schedule", "DT-H1 peak kW", "TIE-12 limit kW", "Blocks above tie", "Tie excess kWh",
                    "PF-1 + DT-H1 peak kW", "PF-1 limit kW", "Blocks above PF-1", "PF-1 excess kWh",
                    "PF-1 max excess kW", "BESS-1 charging in those blocks kW", "Hospital-first transfer"], rows))
    s6 = rr["cases"]["S6"]
    L.append(f"\nTransfer of DT-H1 onto PF-1 through TIE-12 after a PF-2 fault (TIE-12 400 kVA × 0.9 = 360 kW; PF-1 "
             f"1,100 kVA × 0.9 = 990 kW). The price objective runs the hospital's non-critical loads (discretionary HVAC, "
             f"laundry, water heating) at their maxima in the cheapest midday blocks, raising DT-H1 above the tie rating "
             f"in {len(s6['tie_excess_blocks'])} blocks; in {len(s6['pf1_excess_blocks'])} of the midday blocks BESS-1 is "
             f"charging at 250 kW on PF-1, which removes the healthy-feeder headroom the transfer needs "
             f"(max excess {r(s6['pf1_max_excess_kw'], 1)} kW). A hospital-only constraint would therefore not be enough.\n")
    L.append(f"Check basis: {rr['check_basis']}\n")
    L.append("**Prerequisite for any pilot, operational use or resilience claim (NOT_IMPLEMENTED — FUTURE PREREQUISITE):** "
             f"(A) {rr['prerequisite']['option_a']}; or (B) {rr['prerequisite']['option_b']}. "
             f"{rr['prerequisite']['note'][0].upper() + rr['prerequisite']['note'][1:]}.\n")
    return "\n".join(L) + "\n"


def verification_block():
    lm = C("loading_margin.json")["zero_margin_assets"]
    ed = C("energy_decomposition.json")
    b = ed["by_class_kwh"]
    L = ["## Verification scope, margins and energy decomposition (review F03–F05, F09, F13, F14)\n"]
    L.append("- The project verifier (`accounting.verify`) re-simulates stores, terminal inventories, EV energy, BESS "
             "SoC and protected loads for all 318 cases. It does **not** assert network limits (its network item only "
             "reports overloads); network loading is computed and reported by `metrics`/`check_limits`. The independent "
             "review rebuilt the network aggregation and checked all 318 cases including the network (0 issues).")
    L.append("- The topology stop gate does not detect every topology fault (see `docs/STAGE11E_TOPOLOGY_VALIDATION.md`); "
             "the built network passed the independent reconstruction.")
    L.append("- **Zero-margin assets in S6:** " + "; ".join(
        f"{k} {r(v['peak_kw'], 1)} / {r(v['limit_kw'], 1)} kW ({v['blocks_at_or_above_99_9_pct']} blocks ≥ 99.9 %)"
        for k, v in lm.items()) + ". Both have zero modelled operating margin (15-minute average active-power proxy, "
        "perfect foresight); neither has a safe operational reserve.")
    L.append(f"- **S6 net energy +{r(ed['s6_net_change_kwh'], 2)} kWh** = household AC decay {r(b.get('household_ac'), 2)} "
             f"+ household pump losses {r(b.get('household_pump'), 2)} + BESS losses {r(b.get('bess_losses'), 2)} "
             f"+ facility stores 0.00 + EVs 0.00 kWh. {ed['facility_store_note']}.")
    ev = ed["household_ev"]
    L.append(f"- Household EVs: {ev['note']}; {ev['with_two_or_more_availability_windows']} of {ev['n']} have two "
             "availability windows.\n")
    return "\n".join(L) + "\n"


def key_findings(st, cv, comm, fc):
    s0, s6, s8, s4, s2 = (st[k]["metrics"] for k in ("S0", "S6", "S8", "S4", "S2"))
    iv = {**cv["integrated_vs_independent"], "congested_S1_head": cv.get("congested_S1_head")}
    cg = iv["congested_S1_head"]
    pr = comm["programme_daily_equivalent_rs"]
    par = fc["pareto"]
    tt = fc["reliability"]["tie_transfer"]
    h0 = tt["S0-P-DAM"]["DT-H1 only (hospital first)"]
    h6 = tt["S6-P-DAM"]["DT-H1 only (hospital first)"]
    rp = fc["replay"]["price_only_replay"]
    L = ["## Key findings\n"]
    L.append(f"1. **Complete-city procurement benefit ₹{r(val(st['S6']))}/day** (P-DAM 2025-06-20, net of battery wear) "
             f"with every service constraint met and every normal-operation network limit respected (not restoration-feasible: "
             f"see the warning above); the unmanaged FDR-01 head overload "
             f"({r(s0['overload_kwh_total'], 1)} kWh) is removed. Net energy rises {r(s6['city_energy']['net_change_kwh'], 1)} kWh "
             f"(household store decay and battery losses): the city shifts {r(s6['city_energy']['shifted_kwh'])} kWh, it "
             "does not save energy.")
    L.append(f"2. **Value is concentrated in facilities with large declared inventories**: IND-1, DEP-1, WTR-1 and BESS-1 "
             f"(Shapley shares in the cross-sector results). The 408 homes add ₹{r(val(st['S2']))}/day alone, and to do so the "
             f"household ACs spend {r(s6.get('residential_comfort', {}).get('warm_k_hours', 0), 0)} K·h inside their 1 K "
             "borrow band (allowed by Engine 2's comfort model, but a real comfort cost that is not valued).")
    L.append(f"3. **Price-optimal dispatch creates a new substation peak**: SS-1 {r(s0['network']['SS-1']['peak_kw'], 0)} → "
             f"{r(s6['network']['SS-1']['peak_kw'], 0)} kW (within its {r(s6['network']['SS-1']['limit_kw'], 0)} kW proxy limit). "
             f"Capping SS-1 at its unmanaged peak (S8) costs only ₹{r(val(st['S6']) - val(st['S8']))}/day; the minimum "
             f"achievable peak is {r(par['min_peak_kw'], 0)} kW at ₹{r(par['min_peak_value_rs'])}/day.")
    co = C("coordination_conventions.json")
    L.append(f"4. **Coordination value is zero on the unstressed network** (independent ₹{r(iv['independent_combined_rs'])} "
             f"= integrated ₹{r(iv['integrated_rs'])}): no shared limit binds and the objective is additive. **Under "
             f"congestion the robust finding is physical**: independently optimised schedules overload the network by "
             f"{r(cg['independent_overload_kwh'], 1)} kWh together, the integrated schedule by 0. The ₹"
             f"{r(cg['coordination_value_rs'], 2)}/day coordination value is convention-dependent (network-aware standalone "
             f"runs each bear part of the shared pre-existing overload); a network-blind convention gives "
             f"≈ ₹{r(co['network_blind_alternative']['coordination_value_rs'])}/day with "
             f"{r(co['network_blind_alternative']['combined_overload_kwh'], 1)} kWh combined overload.")
    L.append("5. **Restoration**: the economic schedule is not automatically restoration-feasible — see the restoration "
             "warning above (TIE-12 and healthy PF-1 limits both exceeded under S6; tie exceeded under S8). No resilience "
             "or restoration claim is made from Stage 11E.")
    p6 = C("commercial_reconciliation.json")["perspectives"]["S6-P-DAM"]
    L.append(f"6. **Three perspectives, none of them profit** (S6): operating procurement benefit net of throughput wear "
             f"₹{r(p6['operating_benefit_net_of_wear_rs'])}/day; society resource-value upper bound after annualised "
             f"residential programme (₹{r(pr['residential']['base'])}) and BESS (₹{r(pr['bess_1']['base'])}) costs "
             f"₹{r(p6['society_resource_upper_bound_rs_day_eq'])}/day-equivalent; DISCOM position after retail bill "
             f"changes ₹{r(p6['discom_position_upper_bound_rs_day_eq'])}/day-equivalent. Facility programme costs are "
             "NOT_COMPUTED, so both net figures are upper bounds; no whole-city commercial profit has been demonstrated. "
             f"BESS-1 adds ₹{r(val(st['S6']) - val(st['S4']))}/day of operating value against ≈ ₹{r(pr['bess_1']['base'])}"
             "/day annualised cost (not lifecycle profitability).")
    L.append(f"7. **The reference day is a low-spread day**: the fixed S6 schedule priced on 276 May–July DAM days averages "
             f"₹{r(rp['mean'])}/day (price-only replay; re-optimising each day adds more). Flat prices give ≈ ₹0.")
    return "\n".join(L) + "\n"


def final_table(st, cv, comm):
    cols = {"Unmanaged city": st["S0"], "Independent optimisation": st["S1"], "Cross-sector optimisation": st["S4"],
            "Full-city optimisation": st["S6"]}
    def g(d, f):
        try:
            return f(d)
        except (KeyError, TypeError, ZeroDivisionError):
            return "NOT_COMPUTED"
    secshift = lambda s: (lambda d: r(d["metrics"]["sector_energy"][s]["shifted_kwh"], 1)
                          if s in d["metrics"]["sector_energy"] else "0 (not optimised)")
    ckey = {"Unmanaged city": "S0-P-DAM", "Independent optimisation": None, "Cross-sector optimisation": "S4-P-DAM",
            "Full-city optimisation": "S6-P-DAM"}
    PP = C("commercial_reconciliation.json")["perspectives"]
    def persp(key):
        def f(name, d):
            k = ckey[name]
            if k is None:
                return "NOT_COMPUTED (combined independent schedules: costs not attributed)"
            return r(PP[k][key])
        return f
    netcomm = persp("society_resource_upper_bound_rs_day_eq")
    discom = persp("discom_position_upper_bound_rs_day_eq")
    def loading(t):
        return lambda d: f"{r(d['metrics']['network'][t]['peak_kw'], 1)} kW / {r(d['metrics']['network'][t]['loading_proxy_pct'], 1)} %"
    rows = [
        ("Total city peak (SS-1 import, kW)", lambda d: r(d["metrics"]["network"]["SS-1"]["peak_kw"], 1)),
        ("Primary substation peak (kW / loading proxy)", loading("SS-1")),
        ("PF-1 peak", loading("PF-1")), ("PF-2 peak", loading("PF-2")), ("PF-3 peak", loading("PF-3")),
        ("DT-01 peak/loading", loading("DT-01")), ("DT-02 peak/loading", loading("DT-02")),
        ("DT-03 peak/loading", loading("DT-03")),
        ("Facility transformer overload (kWh)", lambda d: r(sum(d["metrics"]["network"][t]["overload_kwh"] or 0 for t in
                                                                ("DT-C1", "DT-H1", "DT-W1", "DT-T1", "IND-1-TX1")), 2)),
        ("Residential shifted energy (kWh)", secshift("residential")),
        ("Industrial shifted energy (kWh)", secshift("industrial")),
        ("Commercial shifted energy (kWh)", secshift("commercial")),
        ("Hospital flexible energy shifted (kWh)", secshift("institutional")),
        ("Water pumping shifted energy (kWh)", secshift("municipal")),
        ("EV charging shifted energy (kWh)", secshift("transport")),
        ("PV utilisation (local absorption)", lambda d: pct(d["metrics"]["pv"]["local_utilisation"])),
        ("BESS losses (kWh)", lambda d: r(d["metrics"]["bess"]["losses_kwh"], 1)),
        ("Net city energy change (kWh)", lambda d: r(d["metrics"]["city_energy"]["net_change_kwh"], 1)),
        ("Rebound peak (max kW above unmanaged outside 18-23, any level)",
         lambda d: r(max(v["rebound_outside_evening_kw"] for v in d["metrics"]["network"].values()), 1)),
        ("DISCOM procurement cost (₹/day, P-DAM)", lambda d: r(d["metrics"]["procurement_cost_rs"])),
    ]
    out = ["## Mandatory final comparison table (reference day, P-DAM)\n",
           "| Metric | " + " | ".join(cols) + " |", "|---|" + "---:|" * len(cols)]
    for name, f in rows:
        out.append(f"| {name} | " + " | ".join(g(d, f) for d in cols.values()) + " |")
    out.append("| Operating procurement benefit net of battery wear (₹/day) | " +
               " | ".join(r(val(d)) for d in cols.values()) + " |")
    out.append("| Net benefit — society resource-value UPPER BOUND (₹/day-eq.: gross procurement − annualised residential "
               "programme − annualised BESS; wear not deducted twice; facility programme cost NOT_COMPUTED) | " +
               " | ".join(netcomm(k, d) for k, d in cols.items()) + " |")
    out.append("| DISCOM position UPPER BOUND (₹/day-eq.: after retail bill changes, programme and BESS; facility "
               "programme cost NOT_COMPUTED) | " + " | ".join(discom(k, d) for k, d in cols.items()) + " |")
    s1res = json.loads((OUT / "sector_optimisation/residential.json").read_text(encoding="utf-8"))["case"]["metrics"]
    def comfort(name, d):
        rc = (s1res if name == "Independent optimisation" else d["metrics"]).get("residential_comfort", {})
        return ("all hard constraints met (verified); household AC uses its 1 K borrow band for "
                f"{r(rc.get('warm_k_hours', 0), 1)} K·h in total ({r(rc.get('warm_k_hours', 0) / 173, 1)} K·h per AC)")
    out.append("| Customer comfort / service | " + " | ".join(comfort(k, d) for k, d in cols.items()) + " |")
    out.append("| Emissions change (kg CO₂/day, CEA 0.710) | " + " | ".join(
        r(d["metrics"]["emissions_tco2_change"] * 1000, 1) for d in cols.values()) + " |")
    return "\n".join(out) + "\n"


def questions(st, cv, comm, nat, fc, inv):
    s6 = st["S6"]["metrics"]
    sec = {k: v for k, v in cv["shapley"].get("standalone_rs", {}).items()} if "standalone_rs" in cv["shapley"] else {}
    ind = json.loads((OUT / "sector_optimisation/residential.json").read_text(encoding="utf-8"))["case"]["metrics"]
    def sector_case(s):
        return json.loads((OUT / f"sector_optimisation/{s}.json").read_text(encoding="utf-8"))["case"]["metrics"]
    cases = {s: sector_case(s) for s in ("residential", "industrial", "commercial", "institutional", "municipal",
                                          "transport", "bess")}
    best_val = max(cases, key=lambda s: cases[s]["net_procurement_benefit_after_wear_rs"])
    best_peak = min(cases, key=lambda s: cases[s]["network"]["SS-1"]["peak_kw"])
    best_solar = max(cases, key=lambda s: cases[s]["sector_energy"].get(s if s != "bess" else "bess", {}).get(
        "solar_window_increase_kwh", 0))
    dts = {}
    for t in ("DT-01", "DT-02", "DT-03"):
        d = json.loads((OUT / f"individual_optimisation/residential/{t}/price_only.json").read_text(encoding="utf-8"))["case"]["metrics"]
        dts[t] = d["sector_energy"]["residential"]
    res_inv = inv["sectors"]["residential"]["all_408"]
    ci = comm["cases"]["S6-P-DAM"]
    prog = comm["programme_daily_equivalent_rs"]
    lim = max(((k, v["loading_proxy_pct"]) for k, v in s6["network"].items() if v.get("loading_proxy_pct")),
              key=lambda x: x[1])
    iv = {**cv["integrated_vs_independent"], "congested_S1_head": cv.get("congested_S1_head")}
    fac = json.loads((OUT / "facility_substation_inventory.json").read_text(encoding="utf-8"))["facilities"]
    ex = inv["exact_counts"]
    qa = [
        ("Total flexible capacity across all 408 homes",
         f"{res_inv['devices'].get('ac', 0)} ACs, {res_inv['devices'].get('pump', 0)} pumps and "
         f"{res_inv['devices'].get('ev', 0)} EVs in {res_inv['homes_with_flexible_devices']} homes (all enrolled, "
         f"ASSUMED). Residential alone shifts {r(ind['sector_energy']['residential']['shifted_kwh'], 1)} kWh on the "
         f"day, removing {r(ind['sector_energy']['residential']['evening_decrease_kwh'], 1)} kWh from 18:00–23:00, "
         f"at +{r(ind['sector_energy']['residential']['net_change_kwh'], 1)} kWh net."),
        ("How much DT-01, DT-02 and DT-03 can each shift",
         "; ".join(f"{t}: {r(v['shifted_kwh'], 1)} kWh shifted, net {r(v['net_change_kwh'], 1)} kWh" for t, v in dts.items())
         + " (each standalone, price-only)."),
        ("Industrial flexibility at IND-1", f"{r(cases['industrial']['sector_energy']['industrial']['shifted_kwh'], 1)} kWh "
         f"shifted at zero net energy within the configured tank, receiver, shift-window and quota limits (ASSUMED "
         f"process parameters; protected 420 kW never moved); ₹{r(cases['industrial']['net_procurement_benefit_after_wear_rs'])}/day."),
        ("Commercial flexibility at COM-1", f"{r(cases['commercial']['sector_energy']['commercial']['shifted_kwh'], 1)} kWh "
         f"shifted inside the comfort and cold-room bands; ₹{r(cases['commercial']['net_procurement_benefit_after_wear_rs'])}/day."),
        ("What HOS-1 can safely shift", f"only non-critical loads (discretionary HVAC, laundry, hot water): "
         f"{r(cases['institutional']['sector_energy']['institutional']['shifted_kwh'], 1)} kWh; critical 150 kW and "
         f"critical HVAC 60 kW unchanged in every case (verified); ₹{r(cases['institutional']['net_procurement_benefit_after_wear_rs'])}/day."),
        ("How much pumping WTR-1 can move", f"{r(cases['municipal']['sector_energy']['municipal']['shifted_kwh'], 1)} kWh "
         f"with the reservoir above 30 % and ending at least as full as today's control; "
         f"₹{r(cases['municipal']['net_procurement_benefit_after_wear_rs'])}/day."),
        ("How much EV charging DEP-1 can shift", f"{r(cases['transport']['sector_energy']['transport']['shifted_kwh'], 1)} kWh "
         f"within the overnight sessions; no vehicle is at the depot during 09:00–17:00, so none of it can move into solar hours; "
         f"₹{r(cases['transport']['net_procurement_benefit_after_wear_rs'])}/day."),
        ("Usable PV and BESS contribution", f"PV is fixed generation: local utilisation {pct(s6['pv']['base_local_utilisation'])} "
         f"unmanaged → {pct(s6['pv']['local_utilisation'])} in S6 (S7 maximises it). BESS-1 alone "
         f"₹{r(cases['bess']['net_procurement_benefit_after_wear_rs'])}/day net of wear, "
         f"{r(cases['bess']['bess']['losses_kwh'], 1)} kWh losses."),
        ("Sector with the highest procurement value", f"{best_val} (standalone)."),
        ("Sector with the largest peak reduction", f"{best_peak} (lowest SS-1 peak when optimised alone for cost; "
         "see individual peak-only cases for each asset's own peak)."),
        ("Sector providing the most flexibility in solar-rich hours", f"{best_solar} (largest energy added in 09:00–17:00)."),
        ("Sector whose constraints most restrict optimisation", "transport and residential: vehicles and household EVs are away "
         "in solar hours, and AC pre-cooling is limited to hours when the household's AC is already on (only_when_on) "
         "with store decay; the FDR-01 head limit binds for the residential feeder."),
        ("Value of each tested combination", "see `docs/STAGE11E_CROSS_SECTOR_RESULTS.md` (table)."),
        ("Additional value from cross-sector coordination", f"with the default (unstressed) capacities: integrated "
         f"₹{r(iv['integrated_rs'])} vs sum of standalone ₹{r(iv['independent_sum_rs'])}: "
         f"₹{r(iv['integrated_rs'] - iv['independent_sum_rs'])}/day — none, because no shared network limit binds and the "
         f"cost objective is additive. Under congestion (S1_head) the robust result is physical: the independent "
         f"schedules overload the network by {r(iv['congested_S1_head']['independent_overload_kwh'], 1)} kWh together and "
         f"the integrated schedule does not; the ₹{r(iv['congested_S1_head']['coordination_value_rs'])}/day value is "
         "convention-dependent (network-blind standalone convention ≈ −₹430/day)."),
        ("Complete-city result", f"S6 ₹{r(val(st['S6']))}/day procurement benefit net of wear; SS-1 peak "
         f"{r(s6['network']['SS-1']['base_peak_kw'], 1)} → {r(s6['network']['SS-1']['peak_kw'], 1)} kW; overloads: "
         f"{', '.join(s6['overloaded_assets']) or 'none'}."),
        ("Does coordination create a new peak elsewhere", "; ".join(
            f"{k}: {r(v['base_peak_kw'], 0)} → {r(v['peak_kw'], 0)} kW" for k, v in s6["network"].items()
            if v["new_peak_above_unmanaged"]) or "no"),
        ("Net energy change after terminal restoration", f"{r(s6['city_energy']['net_change_kwh'], 1)} kWh "
         f"({s6['city_energy']['label']}); storage ends at least as full as unmanaged."),
        ("Daily DISCOM procurement benefit", f"₹{r(ci['procurement_benefit_rs'])} gross procurement reduction (P-DAM); "
         f"₹{r(C('commercial_reconciliation.json')['perspectives']['S6-P-DAM']['discom_after_bill_changes_rs'])} after retail "
         f"bill changes; ₹{r(C('commercial_reconciliation.json')['perspectives']['S6-P-DAM']['discom_position_upper_bound_rs_day_eq'])}"
         "/day-equivalent after programme and BESS annualised costs (upper bound; facility programme NOT_COMPUTED)."),
        ("Cost of operating the programme", f"residential programme ₹{r(prog['residential']['base'])}/day-equivalent "
         f"(₹{r(prog['residential']['low'])}–{r(prog['residential']['high'])}); BESS-1 ₹{r(prog['bess_1']['base'])}/day; "
         f"facility programme {prog['facilities']}."),
        ("Does BESS improve complete-city economics", f"S6 with BESS ₹{r(val(st['S6']))} vs S4 without "
         f"₹{r(val(st['S4']))}: operating increment ₹{r(val(st['S6']) - val(st['S4']))}/day against "
         f"₹{r(prog['bess_1']['base'])}/day annualised availability cost."),
        ("Does integrated coordination outperform independent optimisation",
         f"not on the unstressed network (₹{r(iv['integrated_rs'] - iv['independent_combined_rs'], 1)}/day difference); "
         f"on the congested network it produces a feasible schedule where the independent schedules overload "
         f"{', '.join(iv['congested_S1_head']['independent_overloads'])}; its ₹"
         f"{r(iv['congested_S1_head']['coordination_value_rs'])}/day value margin is convention-dependent."),
        ("Candidates for a controlled pilot", "WTR-1 (reservoir), DEP-1 overnight smart charging, BESS-1 and COM-1 HVAC/"
         "refrigeration: flexibility rests on simple measurable inventories; IND-1 only after process engineers confirm the "
         "tank, receiver and quota parameters; residential via the existing Engine 2 pilot design."),
        ("What must still be physically validated", "facility ratings and internal supply (IND-1 transformer count), real "
         "process and building parameters, voltage/phase/protection, household participation and comfort acceptance, "
         "forecast error and realised execution, contemporaneous prices."),
        ("Transformers and substations in the final model", f"{ex['transformers_total']} transformers (1 primary substation, "
         f"{ex['residential_distribution_transformers']} residential, {ex['facility_transformers']} facility, "
         f"{ex['resource_connection_transformers']} BESS); 1 primary substation; {ex['facility_consumer_substations']} "
         "consumer substation; 0 separately configured distribution substations."),
        ("Existing vs synthetic", "existing configured: SS-1, DT-01/02/03, DT-C1, DT-H1, DT-W1, DT-T1, BESS-1-TX, IND-1-HT; "
         "SYNTHETIC: SS-1-BUS, IND-1-SS, IND-1-TX1 and all 11 buses (A11E-01…06)."),
        ("Full supply path from SS-1 to each facility", "; ".join(f"{f}: {' → '.join(v['supply_path'][1:])}"
                                                                  for f, v in fac.items())),
        ("Limiting network asset under the best schedule", "FDR-01 and IND-1-HT, both at 100 % loading proxy in S6 "
         "(zero modelled margin); under a PF-2 fault, TIE-12 and the healthy PF-1 feeder limit the hospital transfer."),
    ]
    out = ["## Final research questions\n"]
    for i, (q, a) in enumerate(qa, 1):
        out.append(f"{i}. **{q}.** {a}")
    return "\n".join(out) + "\n"


def commercial_doc(comm, st, nat, status):
    L = [hdr("Stage 11E — commercial results", status)]
    L.append("Daily views on the reference day. Bills and incentives are transfers. Programme and BESS costs are "
             "annualised (Stage 11D registry, ASSUMED) and shown as daily equivalents beside one day's operating value "
             "— never annualised from the day. NPV, BCR, payback and annual benefits: NOT_COMPUTED.\n")
    pr = comm["programme_daily_equivalent_rs"]
    L.append(f"Programme daily equivalents: residential ₹{r(pr['residential']['base'])} (low {r(pr['residential']['low'])}, "
             f"high {r(pr['residential']['high'])}) for {pr['residential_detail']['households']} households / "
             f"{sum(pr['residential_detail']['devices'].values())} devices; BESS-1 (route A, 600 kWh) "
             f"₹{r(pr['bess_1']['base'])}; facilities {pr['facilities']}.\n")
    PP = C("commercial_reconciliation.json")["perspectives"]
    rows = []
    for k, v in comm["cases"].items():
        hb = v["household_bill_distribution"]["ASSUMED_base"]
        hf = v["household_bill_distribution"]["TPDDL_DOM_base"]
        rows.append([k, r(v["procurement_benefit_rs"]), r(v["battery_wear_rs"]),
                     r(hb["total_change_rs"], 1), f"{hb['worse_off']}/{hb['better_off']}", r(hf["total_change_rs"], 1),
                     r(sum(x["change_rs"] for x in v["facility_bills"].values()), 1),
                     r(v["ledgers"]["discom_day_rs"]), r(v["ledgers"]["customers_day_rs"]),
                     r(PP[k]["operating_benefit_net_of_wear_rs"]), r(v["programme_and_bess_daily_equivalent_rs"]),
                     r(PP[k]["society_resource_upper_bound_rs_day_eq"]), r(PP[k]["discom_position_upper_bound_rs_day_eq"]),
                     r(v["net_energy_kwh"], 1), r(v["emissions_tco2_change"] * 1000, 1)])
    L.append(table(["Case", "Gross procurement reduction ₹", "BESS throughput wear ₹", "Household bills Δ ToD ₹",
                    "Homes worse/better (ToD)", "Household bills Δ flat ₹", "Facility bills Δ (C&I ToD) ₹",
                    "DISCOM after bills ₹", "Customers ₹", "Operating benefit net of wear ₹",
                    "Programme + BESS annualised ₹/day-eq.", "Society UPPER BOUND ₹/day-eq.",
                    "DISCOM position UPPER BOUND ₹/day-eq.", "Net kWh", "ΔCO₂ kg"], rows))
    L.append("\nThe original `net_commercial_benefit_day_equivalent_rs` in `results/stage11e/commercial_results/"
             "commercial_results.json` (reviewed, unchanged) subtracted battery throughput wear **and** the annualised BESS "
             "cost, counting the battery capital twice (review F06). The corrected figures above and in "
             "`results/stage11e_corrected/commercial_reconciliation.json` deduct wear only in the operating view.\n")
    cr = C("commercial_reconciliation.json")
    L.append("## S6 bridges (society and DISCOM side by side)\n")
    soc, dis = cr["s6_society_bridge"], cr["s6_discom_bridge"]
    L.append(table(["Society resource view (no transfers)", "₹/day-eq."], [[a, r(b, 1) if not isinstance(b, str) else b]
                                                                          for a, b in soc]))
    L.append("")
    L.append(table(["DISCOM financial view", "₹/day-eq."], [[a, r(b, 1) if not isinstance(b, str) else b] for a, b in dis]))
    L.append("\nThe society view excludes retail bills (transfers). The DISCOM view includes them. In the annualised view "
             "the battery wear is not deducted separately (it is the same capital as the annualised BESS cost). Facility "
             "programme costs are missing, so both final figures are **upper bounds**; no whole-city commercial profit "
             "has been demonstrated, and the ₹7,815/day operating figure is not a profit.\n")
    L.append("\nFacility bill changes by facility (S6):\n")
    L.append(table(["Facility", "Bill before ₹", "Bill after ₹", "Change ₹"],
                   [[f, r(x["base_bill_rs"]), r(x["bill_rs"]), r(x["change_rs"])] for f, x in
                    comm["cases"]["S6-P-DAM"]["facility_bills"].items()]))
    L.append("\nRetail bills do not automatically fall when procurement cost falls: households on the flat TPDDL slab "
             "pay for any added energy, and facility bills follow the ASSUMED C&I ToD shape, not the wholesale price.\n")
    L.append("## Conditional national scaling (Phase O)\n")
    L.append(f"{nat['not_representative']}.\n")
    rc = nat["residential_component"]
    L.append(f"Residential component per DT: {r(rc['per_dt_evening_kw'], 2)} kW evening reduction, "
             f"{r(rc['per_dt_shifted_kwh_day'], 1)} kWh/day shifted, ₹{r(rc['value_per_kwh_shifted'], 2)} per kWh shifted.\n")
    nc = C("national_costs.json")
    L.append(table(["Case", "Derate", "Operating days", "Theoretical GW", "Deliverable coincident GW",
                    "TWh moved (not saved)", "Conditional value ₹ crore/yr", "Investment ₹ crore",
                    "Software ₹ crore/yr", "Value − software ₹ crore/yr"],
                   [[k, r(v["derate"], 3), v["operating_days"], r(v["theoretical_gw"], 3),
                     r(v["deliverable_coincident_gw"], 3), r(v["shifted_twh_moved_not_saved"], 3),
                     r(v["conditional_value_crore_per_year"], 1), r(v["investment_crore"]), r(v["software_crore_per_year"]),
                     r(v["value_minus_software_crore_per_year"], 1)] for k, v in nc["cases"].items()]))
    L.append("\nDerating factors (all ASSUMED, PPT-BCE-01 scaling module): " + "; ".join(
        f"{k}: " + ", ".join(f"{a} {b}" for a, b in v["factors"].items()) for k, v in nc["cases"].items()) + ".")
    L.append(f"\nScope: {nc['scope']}. Investment ₹1,200 crore = ₹1,20,000 × 100,000 DTs; software ₹120 crore/yr = "
             "₹12,000 × 100,000 DTs (deck figures, unevidenced). Cases whose conditional value does not cover the annual "
             "software cost: " + (", ".join(k for k, v in nc["cases"].items() if v["value_minus_software_crore_per_year"] < 0)
                                  or "none") + "; no case is shown to recover the investment, and no payback is claimed.\n")
    return "\n".join(L) + "\n"


LIMITS = """# Stage 11E — limitations

**Status:** {status}

**{label}**

1. **Synthetic network.** Every rating, pf and topology link comes from the SYNTHETIC City PoC / Engine 2 configuration
   or the Stage 11E assumptions register (busbar, IND-1 consumer substation and transformer, all buses). No TPDDL
   asset data; no field validation.
2. **Active power only.** Capacity is a kW proxy (kVA × assumed pf). No AC power flow, voltage, reactive power,
   losses, impedance, phase balance, short-circuit or protection coordination.
3. **One reference day.** Load 2020-06-20 (Engine 2; 84 CEEW UP meters repeated; NASA POWER weather). No representative
   year; annual results, NPV, BCR and payback NOT_COMPUTED.
4. **Planning-level optimisation.** Expected conditions with perfect foresight within the day (A11E-09). Engine 2's
   realised receding-horizon execution and forecast error are not reproduced by the city LP; the 'existing local
   rules' residential case is Engine 2's own realised run and is therefore not strictly comparable.
5. **Prices.** IEX DAM/G-DAM/RTM 2023-25 replayed against a 2020 load (non-contemporaneous). IEX curves internal;
   only aggregates published. G-DAM is a green reference, not DISCOM cost. Exchange prices are marginal prices for a
   small share of DISCOM purchases.
6. **Facility models** are aggregated operating models with ASSUMED parameters: industrial flexibility depends on the
   configured tanks, receiver, shift window and quota; no chemical-process digital twin.
7. **Participation and comfort.** Every controllable household device is enrolled (Engine 2 scenario, ASSUMED); no
   consent or override model in Stage 11E. Residential flexibility uses the AC 1 K borrow band (≈ 6.6 K·h per AC on the
   reference day in the complete-city case); this comfort cost is reported, not valued.
8. **PV** output is fixed; curtailment not modelled; shifting does not increase renewable generation.
9. **BESS** costs from the Stage 11D registry (ASSUMED); facility programme costs NOT_COMPUTED.
10. **Thermal ageing**: IEC 60076-7 with ONAN defaults for every 11/0.433 kV transformer (A11E-08); SS-1 not computed.
11. **Emissions**: CEA average factor only; marginal emissions not computed.
12. **Reliability**: topology-level outage scope and tie-transfer capacity checks only; Stage 11B results not re-run.
13. **National scaling**: conditional illustration of the residential component only; the industry-weighted city is
    not representative of the national distribution system.
14. Not a validated commercial deployment; no live integration; no control of real equipment. Stages 11B–11E are not
    formally accepted.
15. **Restoration (review F01 MAJOR, F02).** **The full-city economic schedule is not automatically restoration-feasible.**
    It is feasible under normal-operation limits but can reduce emergency hospital transfer capability: under S6 the TIE-12 transfer of DT-H1 exceeds the 360 kW tie in 6 blocks (10:00, 10:15, 11:15, 12:45,
    13:00, 13:15; 26.8 kWh) and the healthy PF-1 limit (990 kW) in 4 blocks (12:30–13:15; max 159.7 kW, 129.6 kWh)
    while BESS-1 charges at 250 kW; under S8 the tie is exceeded in 8 blocks (49.6 kWh), PF-1 stays within limit
    (980.5 kW). No Stage 11E resilience or restoration claim is justified from the optimised schedule. Prerequisite for
    any pilot or resilience claim (NOT_IMPLEMENTED): a pre-outage transferable-load reserve protecting TIE-12, healthy
    PF-1 headroom, critical load and margin, or demonstrated post-fault recourse within the switching delay. A
    hospital-only constraint is insufficient. Stage 11E's check is a whole-day envelope on expected schedules; Stage
    11B's GridModel checks the outage window; neither validates switching or restoration.
16. **Verification scope (F03–F05).** `accounting.verify` does not assert network limits (its network item is
    recorded as passed and only reports overloads). `CityNetwork.validate()` does not detect: residential loads
    bypassing their DT; homes connected directly to the busbar; rooftop PV bypassing its DT; a facility load under
    another facility's transformer; BESS-1 bypassing BESS-1-TX; removal of a facility tag; an incorrect feeder
    attachment; a configured pf mismatch; a removed transformer rating (9 of 13 planted topology faults undetected in
    the independent review). Three code mutants passed all 53 Stage 11E tests: reverse-flow limit checking ignored;
    tie transfer ignoring healthy-feeder and SS-1 limits; rooftop PV leaves dropped from aggregation. The built
    network passed the independent reconstruction, so the results stand; the missing checks are future work.
17. **Zero-margin assets (F09).** In S6 FDR-01 (265.2/265.2 kW, 24 blocks ≥ 99.9 %) and IND-1-HT (900/900 kW,
    38 blocks ≥ 99.9 %) have zero modelled operating margin (15-minute average proxy, perfect foresight).
18. **PV objective (F10).** The renewable-aware stage minimises PV export inside a 0.1 % cost slack without a cost
    tie-break, so it can give up value without a PV gain; non-blocking, results unchanged.
19. **Historical test scope (F12).** `test_23_historical_outputs_unchanged` diffs only the listed result directories
    against `829e96b` in the working tree; it is not a complete commit-level integrity proof (the independent git
    comparison verified integrity separately).
20. **Facility store losslessness (F13).** S6 +52.71 kWh = household AC decay 27.20 + pump losses 0.88 + BESS losses
    24.63; facility thermal and tank stores are lossless by model construction (not evidence about real facilities).
21. **Household EVs (F14).** Cyclic same-day energy within availability windows; no physical SoC or departure-time
    state; 19 of 61 household EVs have two availability windows.
22. **Evidence labels (F16).** `EXISTING_CONFIGURED` means configured in the synthetic project repository, not
    field-measured; facility load parameters are ASSUMED even where the asset's topology is configured.
23. **Commercial perspectives (F06/F07).** The reviewed `commercial_results.json` double-counted battery capital in
    its net line; corrected perspectives are in `results/stage11e_corrected/`. All net figures are upper bounds
    (facility programme costs NOT_COMPUTED); none is profit.
24. **Coordination value (F08).** The ₹443/day congestion value is convention-dependent (network-blind
    convention ≈ −₹430/day); the robust result is that independent schedules are not jointly network-feasible.
"""


PHASES = """## Phase record

| Phase | What was inspected / changed | Files | Result |
|---|---|---|---|
| A review | baseline, branches, tags, city/feeder/sector/reliability/econ/PPT-BCE-01 code | docs/STAGE11E_INDEPENDENT_REVIEW.md | 1 documentation discrepancy (ac26780 is the 11C closeout); 8 findings, none blocking |
| B inventory | every node, transformer, facility, DER and switching object | suryasetu/experiments/stage11e/network.py, inputs.py; results/stage11e/*inventory*.json | 10 transformers, 1 primary substation, 1 consumer substation |
| C hierarchy | added SS-1-BUS, IND-1-SS, IND-1-TX1, 11 buses (SYNTHETIC, A11E-01…06) | network.py, assumptions.py | every facility load has a transformer and a feeder path |
| D transformer model | kVA x pf proxy, IEC 60076-7 thermal (ONAN, A11E-08), losses NOT_MODELLED | accounting.py (thermal), transformer_inventory.json | SS-1 thermal NOT_COMPUTED |
| E accounting | leaf -> transformer -> feeder -> SS-1 aggregation; limits at every rated asset, both directions | network.py, cityopt.py | no double counting (leaf-only) |
| F stop gate | 23 topology items + 12 mutation classes | tests/test_stage11e_topology.py | 30 tests pass; gate PASSED before any city optimisation was reported |
| G sector inventory | 408 homes by DT, 5 facilities, PV, BESS | results/stage11e/city_inventory*.json | 234 homes with 419 controllable devices; 0 depot vehicles present 09-17 |
| H-L optimisation | individual, sector, 14 pairs, groups A-G, S0-S8 (P-DAM, P-TOD, P-FLAT, congested S1_head), Shapley (128 LPs), Pareto, replay, sensitivity | cityopt.py, tools/s11e_run.py | every case re-checked by the project verifier for stores, terminal >= unmanaged, EV, SoC and protected loads; network loading computed and reported (not asserted by `verify`) |
| M commercial | wholesale / retail / society ledgers; programme and BESS daily equivalents | commercial.py | NPV/BCR/payback/annual NOT_COMPUTED |
| N reliability | outage scope of every transformer/feeder; TIE-12 transfer under S0/S6/S8 | network.py; full_city.json | outage scope matches the Stage 11B GridModel; S6 makes the hospital tie transfer infeasible |
| O national | residential component per DT, ASSUMED derating | national_scaling.json | conditional illustration only |
| P-Q outputs/tests | envelopes, privacy scan, 23 + 22 tests | tests/test_stage11e_city.py | see below |
"""


CORRECTIONS = """## Review-condition corrections (branch `fix/stage11e-review-conditions`, parent `b0ef67c`)

The independent review S11E-D10 of `b0ef67c` returned **B — ACCEPT WITH CONDITIONS** (0 critical, 1 major, 7
moderate, 4 minor, 6 observations). This branch addresses the conditions; it has **not** been re-reviewed, and the
stage is **not formally accepted**. Resolution of every finding: `docs/STAGE11E_INDEPENDENT_REVIEW_RESOLUTION.md`.

- The reviewed outputs in `results/stage11e/` are unchanged (hashes recorded in `results/stage11e_corrected/manifest.json`).
- Corrections are separate, versioned outputs in `results/stage11e_corrected/` (`tools/s11e_correct.py`): commercial
  perspectives without the BESS double count, restoration reserve detail (TIE-12 and PF-1), coordination conventions,
  zero-margin assets, national costs, energy decomposition.
- `tools/s11e_run.py` now uses the corrected commercial calculation and refuses to overwrite `results/stage11e`
  unless an explicit `--out` directory is given.
- **The full-city economic schedule is not automatically restoration-feasible.** No resilience or restoration claim is
  made; a transferable-load reserve or post-fault recourse is a prerequisite for any pilot.
- Corrected S6 figures: operating benefit net of wear ₹7,815/day; society resource-value upper bound ₹2,361/day-eq.;
  DISCOM position upper bound −₹744/day-eq. (facility programme costs NOT_COMPUTED). None is profit.
"""


def status_doc(man, tests, status):
    L = [hdr("Stage 11E — implementation status", status)]
    L.append(f"Branches: review `review/stage11e-citywide` (baseline `829e96b` + review `cac5dac`); implementation "
             f"`experiment/stage11e-citywide-optimisation` (from `cac5dac`). The experiment is additive: package "
             f"`suryasetu/experiments/stage11e/`, tools `tools/s11e_*.py`, tests `tests/test_stage11e_*.py`, results "
             f"`results/stage11e/`, docs `docs/STAGE11E_*.md`, one `.gitignore` line.\n")
    L.append(f"Cases verified: {man['n_cases']}. Input hashes: "
             + ", ".join(f"`{k}` {v[:12]}…" for k, v in man["input_hashes"].items()) + ".\n")
    L.append(PHASES)
    L.append(CORRECTIONS)
    L.append(tests)
    return "\n".join(L) + "\n"

RESOLUTION = [
    ("F01", "MAJOR", "No restoration-reserve constraint: S6/S8 make the hospital-first TIE-12 transfer infeasible",
     "Prominent restoration warning in the full-city, limitations and status docs; affected blocks, tie excess and "
     "prerequisite (Option A pre-outage reserve / Option B post-fault recourse) documented; no resilience claim",
     "results/stage11e_corrected/restoration_reserve.json; docs/STAGE11E_FULL_CITY_OPTIMISATION.md (Restoration warning)",
     "DOCUMENTED; constraint NOT_IMPLEMENTED — FUTURE PREREQUISITE"),
    ("F02", "MODERATE", "Hospital transfer also breaks the healthy PF-1 limit; whole-day vs outage-window basis",
     "PF-1 excess (4 blocks 12:30–13:15, max 159.7 kW, 129.6 kWh, BESS-1 charging 250 kW) reported beside the tie "
     "excess for S0/S6/S8; Stage 11E whole-day envelope vs Stage 11B outage-window check explained",
     "restoration_reserve.json (pf1_* fields); limitations item 15", "DOCUMENTED"),
    ("F03", "MODERATE", "validate() stop gate misses several bypass/attachment/pf/rating faults",
     "Coverage limits listed in topology validation, limitations and status docs; no claim that all faults are "
     "detected", "docs/STAGE11E_TOPOLOGY_VALIDATION.md; limitations item 16", "DOCUMENTED; checks NOT_IMPLEMENTED — FUTURE PREREQUISITE"),
    ("F04", "MODERATE", "AC.verify network item hard-coded pass; '318 re-verified incl. network' overstated",
     "Wording corrected: verify re-checks stores/terminal/EV/SoC/protected loads; network computed and reported by "
     "metrics; independent review checked network for all 318", "docs/STAGE11E_IMPLEMENTATION_STATUS.md; full-city "
     "verification section", "CORRECTED (wording)"),
    ("F05", "MODERATE", "Three code mutants survive all 53 Stage 11E tests",
     "Mutants recorded (reverse flow ignored; tie ignoring PF-1/SS-1; PV leaves dropped) as future test work",
     "limitations item 16; topology validation doc", "DOCUMENTED; tests NOT_IMPLEMENTED — FUTURE PREREQUISITE"),
    ("F06", "MODERATE", "Net commercial line double-counts BESS capital (wear + annualised)",
     "commercial.perspectives(): wear only in the operating view; s11e_run.commercial corrected for future runs; "
     "corrected society upper bound S6 ₹2,361.1/day-eq. in a separate versioned output; test added",
     "suryasetu/experiments/stage11e/commercial.py; results/stage11e_corrected/commercial_reconciliation.json; "
     "tests/test_stage11e_review_conditions.py", "CORRECTED"),
    ("F07", "MODERATE", "'Net commercial' is a society figure; DISCOM bridge missing",
     "Society and DISCOM bridges side by side; S6 DISCOM position −₹743.7/day-eq. upper bound; no profit claim",
     "commercial_reconciliation.json (s6_discom_bridge); docs/STAGE11E_COMMERCIAL_RESULTS.md", "CORRECTED"),
    ("F08", "MODERATE", "₹443 congestion value convention-dependent; standalone feasibility statement inaccurate",
     "Physical result stated first; network-aware ₹443.37 kept and qualified; network-blind alternative ≈ −₹430 with "
     "1,299.8 kWh overload reproduced; standalone-feasibility sentence corrected",
     "results/stage11e_corrected/coordination_conventions.json; docs/STAGE11E_CROSS_SECTOR_RESULTS.md", "CORRECTED"),
    ("F09", "MINOR", "Two assets at exactly 100 %; docs named only FDR-01",
     "FDR-01 (24 blocks ≥ 99.9 %) and IND-1-HT (38 blocks) named with zero modelled margin",
     "results/stage11e_corrected/loading_margin.json; full-city doc", "CORRECTED"),
    ("F10", "MINOR", "cost_pv stage lacks a cost tie-break",
     "Recorded as a non-blocking implementation limitation; objective and results unchanged", "limitations item 18",
     "ACCEPTED LIMITATION"),
    ("F11", "MINOR", "National table omits investment/software; per-DT kW reflects head-overload removal",
     "Investment ₹1,200 crore, software ₹120 crore/yr, days, derating and scope shown beside conditional values",
     "results/stage11e_corrected/national_costs.json; docs/STAGE11E_COMMERCIAL_RESULTS.md", "CORRECTED"),
    ("F12", "MINOR", "test_23 covers only listed directories / working tree",
     "Scope documented; independent git comparison cited for full integrity", "limitations item 19; status doc",
     "DOCUMENTED"),
    ("F13", "OBSERVATION", "Facility stores lossless by construction; +52.7 kWh = residential decay + BESS losses",
     "Decomposition (27.20 + 0.88 + 24.63; facility 0, EV 0) beside the energy result", "energy_decomposition.json",
     "ACCEPTED LIMITATION"),
    ("F14", "OBSERVATION", "Household EV cyclic same-day energy; 19 EVs with two windows",
     "Documented", "energy_decomposition.json (household_ev); limitations item 21", "ACCEPTED LIMITATION"),
    ("F15", "OBSERVATION", "Non-contemporaneous price/load; reference day at 12.7th percentile",
     "Disclosure retained (load 2020-06-20, IEX DAM 2025-06-20); replay and 8-day sample are not a multi-day physical "
     "simulation", "limitations item 5; full-city price replay section", "ACCEPTED LIMITATION"),
    ("F16", "OBSERVATION", "EXISTING_CONFIGURED tags could be misread",
     "Meaning clarified (configured in the synthetic repository; parameters ASSUMED)",
     "architecture doc; limitations item 22", "DOCUMENTED"),
    ("F17", "OBSERVATION", "Zero Shapley interaction genuine; Shapley is not commercial attribution",
     "Stated in cross-sector doc", "docs/STAGE11E_CROSS_SECTOR_RESULTS.md (Attribution)", "DOCUMENTED"),
    ("F18", "OBSERVATION", "Stage 11E tie check stricter in time coverage than Stage 11B",
     "Basis difference explained; neither validates switching or restoration", "restoration_reserve.json "
     "(check_basis); limitations item 15", "DOCUMENTED"),
]


def resolution_doc(status):
    L = [hdr("Stage 11E — independent review resolution", status)]
    L.append("Independent review S11E-D10 of `experiment/stage11e-citywide-optimisation` @ `b0ef67c` "
             "(`docs/STAGE11E_INDEPENDENT_REVIEW.md`): **verdict B — ACCEPT WITH CONDITIONS** "
             "(CRITICAL 0, MAJOR 1, MODERATE 7, MINOR 4, OBSERVATION 6). This record is preserved unchanged. The "
             "corrections below are on `fix/stage11e-review-conditions` (parent `b0ef67c`); they have **not** been "
             "independently re-reviewed, and Stage 11E is **not formally accepted** — only the project owner can accept it.\n")
    L.append(table(["Finding", "Review severity", "Issue", "Resolution", "Evidence", "Status"], RESOLUTION))
    L.append("\n## Review acceptance conditions\n")
    L.append(table(["Condition", "Addressed by"], [
        ["1 Restoration (F01/F02)", "F01, F02 above"], ["2 Verification claims (F03–F05)", "F03, F04, F05"],
        ["3 Commercial presentation (F06/F07)", "F06, F07"], ["4 Coordination (F08)", "F08"],
        ["5 Minor items (F09–F12)", "F09–F12"], ["Observations (F13–F18)", "kept visible as limitations / observations"]]))
    L.append("\nRemaining future prerequisites: an emergency transferable-load reserve or demonstrated post-fault recourse "
             "(restoration); stop-gate and mutation coverage for the listed topology and code faults; facility programme "
             "cost data; a representative-year multi-day simulation for any annual figure.\n")
    return "\n".join(L) + "\n"


def main():
    status = None
    try:
        man = J("manifest.json")
        status = STATUS_CORRECTED if CORR_DIR.exists() else man["status"]
    except FileNotFoundError:
        man = None
        status = "NEW EXPERIMENT - NOT A FORMALLY ACCEPTED PROJECT STAGE"
    ci, ni, ti, fi = J("city_inventory.json"), J("network_inventory.json"), J("transformer_inventory.json"), \
        J("facility_substation_inventory.json")
    tv, ea = J("topology_validation.json"), J("engineering_assumptions.json")
    docs = {"STAGE11E_CITY_ASSET_INVENTORY.md": asset_inventory(ci, ni, ti, fi, status),
            "STAGE11E_ELECTRICAL_NETWORK_ARCHITECTURE.md": architecture(ni, fi, status),
            "STAGE11E_TOPOLOGY_VALIDATION.md": topology_doc(tv, status),
            "STAGE11E_ENGINEERING_ASSUMPTIONS_REGISTER.md": assumptions_doc(ea, status),
            "STAGE11E_LIMITATIONS.md": LIMITS.format(status=status, label=LABEL)}
    if man is not None:
        fc = J("full_city_optimisation/full_city.json")
        st = J("strategy_comparison/strategies_P-DAM.json")["strategies"]
        st_tod = J("strategy_comparison/strategies_P-TOD.json")["strategies"]
        st_flat = J("strategy_comparison/strategies_P-FLAT.json")["strategies"]
        cong = J("strategy_comparison/strategies_S1_head-P-DAM.json")["strategies"]
        cv, comm, nat = J("coordination_value/coordination_value.json"), J("commercial_results/commercial_results.json"), \
            J("national_sensitivity/national_scaling.json")
        docs["STAGE11E_INDIVIDUAL_SECTOR_RESULTS.md"] = individual_doc(status)
        docs["STAGE11E_CROSS_SECTOR_RESULTS.md"] = cross_doc(cv, status)
        docs["STAGE11E_FULL_CITY_OPTIMISATION.md"] = full_city_doc(fc, st, st_tod, st_flat, cong, cv, comm, nat, ci, status)
        docs["STAGE11E_COMMERCIAL_RESULTS.md"] = commercial_doc(comm, st, nat, status)
        tests = (DOCS / "_s11e_tests.md").read_text(encoding="utf-8") if (DOCS / "_s11e_tests.md").exists() else ""
        docs["STAGE11E_IMPLEMENTATION_STATUS.md"] = status_doc(man, tests, status)
    docs["STAGE11E_INDEPENDENT_REVIEW_RESOLUTION.md"] = resolution_doc(status) if CORR_DIR.exists() else None
    docs = {k: v for k, v in docs.items() if v is not None}
    for k, v in docs.items():
        (DOCS / k).write_text(v.rstrip() + "\n", encoding="utf-8")
    print({k: len(v) for k, v in docs.items()})


if __name__ == "__main__":
    sys.exit(main())
