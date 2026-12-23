"""
Stage 11E Phases B-G outputs: city / network / transformer / facility-substation inventories, engineering assumptions,
topology validation (stop gate) and the sector inventory. Writes results/stage11e/.

    python tools/s11e_inventory.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from suryasetu import sectors as S                                            # noqa: E402
from suryasetu.experiments.stage11e import DT_H, LABEL, STATUS_PROVISIONAL    # noqa: E402
from suryasetu.experiments.stage11e import accounting as AC                  # noqa: E402
from suryasetu.experiments.stage11e import assumptions as AS                 # noqa: E402
from suryasetu.experiments.stage11e import cityopt as CX                     # noqa: E402
from suryasetu.experiments.stage11e import inputs as IN                      # noqa: E402
from suryasetu.experiments.stage11e import network as NW                     # noqa: E402
from suryasetu.experiments.stage11e import schema as SC                      # noqa: E402

OUT = ROOT / "results" / "stage11e"
INPUT_FILES = ("cities/reference_city.json", "cities/reference_city_reliability.json", "feeders/s4b_head_tight.json")


def hashes():
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in INPUT_FILES}


def env(scn, what, **k):
    base = dict(scenario_id=scn, asset_or_sector=what, counterfactual="n/a (inventory)",
                optimisation_strategy="none", price_basis="none", input_hashes=hashes(),
                temporal_basis="2020-06-20 reference day (loads); configuration static",
                physical_energy_balance="n/a", service_requirements="n/a",
                network_topology_reference="results/stage11e/network_inventory.json",
                capacity_constraints="active-power proxy kVA x pf (A11E-07)", procurement_cost="n/a",
                financial_ledger="n/a", evidence_class="see per-asset evidence_class",
                limitations=["active power only: no voltage, reactive power, losses, impedance, phase balance or "
                             "protection", "every rating SYNTHETIC / ASSUMED (configuration label)", LABEL])
    base.update(k)
    return SC.envelope(STATUS_PROVISIONAL, **base)


def dump(name, doc):
    doc = SC.round_floats(doc)
    SC.scan_public(doc)
    p = OUT / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, indent=1, sort_keys=True, default=str), encoding="utf-8")


def sector_inventory(inp):
    out = {"residential": {}}
    tot = dict(homes=0, devices={}, available={}, pv_systems=0)
    for t, r in inp.res.items():
        kinds, av, kw = {}, {}, {}
        e18 = {}
        for d in r.devices:
            kinds[d["kind"]] = kinds.get(d["kind"], 0) + 1
            av[d["kind"]] = av.get(d["kind"], 0) + int(d["available"])
            kw[d["kind"]] = kw.get(d["kind"], 0.0) + float(d["p_max"])
            e18[d["kind"]] = e18.get(d["kind"], 0.0) + float(d["base_kw"][72:92].sum() * DT_H)
        evs = [d for d in r.devices if d["kind"] == "ev"]
        sol = np.mean([np.asarray(d["params"]["avail"], float)[36:68].mean() for d in evs]) if evs else 0.0
        out["residential"][t] = dict(homes=r.n_homes, devices=kinds, available_enrolled=av, rated_kw=kw,
                                     baseline_kwh_18_23=e18, pv_systems=r.n_pv, pv_kwh_day=float(r.pv_kw.sum() * DT_H),
                                     ev_share_available_09_17=float(sol),
                                     baseline_kwh_day=float((r.base_kw + sum(d["base_kw"] for d in r.devices)).sum() * DT_H),
                                     participation="Engine 2 scenario enrolment 1.0: every controllable device enrolled "
                                                   "(ASSUMED); comfort: AC 1 K borrow band, store decay; no consent "
                                                   "model in this experiment")
        tot["homes"] += r.n_homes
        tot["pv_systems"] += r.n_pv
        for k, v in kinds.items():
            tot["devices"][k] = tot["devices"].get(k, 0) + v
        for k, v in av.items():
            tot["available"][k] = tot["available"].get(k, 0) + v
    tot["homes_with_flexible_devices"] = int(sum(len({d["home"] for d in r.devices}) for r in inp.res.values()))
    out["residential"]["all_408"] = tot
    for a in inp.assets:
        rows = []
        for f in a.fixed:
            rows.append(dict(component=f.name, type="fixed", protected=bool(f.protected), category=f.category,
                             kwh_day=float(f.kw_fc.sum() * DT_H), peak_kw=float(f.kw_fc.max()),
                             load_entity=IN.component_leaf(a, f.name)))
        for s in a.stores:
            p, inv, br = S.default_schedule(s, realised=False)
            r = dict(component=s.name, type=s.kind, flexible=bool(s.flexible), service=s.service, unit=s.unit,
                     p_min_kw=float(np.min(s.p_min)), p_max_kw=float(np.max(s.p_max)), s0=float(s.s0),
                     s_min=float(np.min(s.s_min)), s_max=float(np.max(s.s_max)), terminal_min=s.s_end_min,
                     unmanaged_kwh_day=float(p.sum() * DT_H), unmanaged_end_inventory=float(inv[-1]),
                     load_entity=IN.component_leaf(a, s.name, s.kind), ramp_kw=s.ramp_kw)
            if s.kind == "ev":
                r.update(arrive_block=s.meta["arrive_block"], depart_block=s.meta["depart_block"],
                         need_kwh=float(s.req[0][1]), charger_kw=s.meta["charger_kw"],
                         present_09_17=bool(np.isin(np.arange(36, 68), s.order).any()))
            if s.kind == "battery":
                r.update(p_dis_max_kw=float(np.max(s.p_dis_max)), eff_charge=s.eff, eff_discharge=s.eff_dis)
            rows.append(r)
        pv = None if a.pv_kw_fc is None else dict(kwh_day=float(a.pv_kw_fc.sum() * DT_H), peak_kw=float(a.pv_kw_fc.max()))
        out[a.id] = dict(sector=a.sector, node=a.node, description=a.description, components=rows, pv=pv,
                         infeasible=a.infeasible, contract_kw=a.meta.get("contract_kw"))
    dep = out["DEP-1"]["components"]
    out["DEP-1"]["vehicles_present_in_solar_window_09_17"] = sum(1 for c in dep if c.get("present_09_17"))
    return out


def main():
    inp = IN.build()
    net = inp.net
    lims = NW.limits_kw(net)
    chk = net.validate(n_homes_expected=408)
    base = CX.CityProblem(inp, []).solve("unmanaged")[0]
    ul = NW.check_limits(net, base["flows"], lims)
    pf_sens = {}
    for case in ("low", "base", "high"):
        pf = AS.value("FACILITY_PF", case)
        L = {k: (v if net.assets[k].sector == "residential" else net.assets[k].rated_capacity_kva * pf)
             for k, v in lims.items()}
        c = NW.check_limits(net, base["flows"], L)
        pf_sens[case] = dict(pf=pf, overloaded=sorted(k for k, v in c.items() if v["status"] == "OVERLOAD"),
                             max_loading_proxy_pct={k: v.get("loading_proxy_pct") for k, v in c.items()
                                                    if v["status"] != "NOT_ASSESSABLE"})
    counts = net.counts()
    sw = net.switching
    exact = dict(external_grid_connections=counts["total"]["external_grid"],
                 primary_substations=1, primary_substation_transformers=counts["total"]["primary_substation_transformer"],
                 primary_busbars=counts["total"]["primary_busbar"], primary_feeders=counts["total"]["primary_feeder"],
                 residential_feeders=counts["total"]["residential_feeder"],
                 feeder_branch_nodes=counts["total"]["branch_node"],
                 switching_devices=len(sw), switching_device_ids=sorted(sw),
                 distribution_substations=0,
                 distribution_substations_note="no RMU / plinth substation enclosures are configured; DTs are counted "
                                               "as transformers, never as substations",
                 residential_distribution_transformers=counts["total"]["residential_dt"],
                 facility_consumer_substations=counts["total"]["consumer_substation"],
                 ht_consumer_connections=counts["total"]["ht_connection"],
                 facility_transformers=counts["total"]["facility_transformer"],
                 resource_connection_transformers=counts["total"]["resource_transformer"],
                 customer_and_facility_buses=counts["total"]["bus"],
                 pv_connection_points=counts["total"]["pv_connection"],
                 bess_connection_points=counts["total"]["bess_connection"],
                 generator_connection_points=counts["total"]["generator_connection"],
                 connected_load_entities=counts["total"]["load_entity"],
                 transformers_total=sum(counts["total"][t] for t in NW.TRANSFORMER_TYPES),
                 existing_vs_synthetic=dict(existing=counts["existing"], synthetic=counts["synthetic"]))
    rows = net.inventory_rows()
    for r in rows:
        a = r["asset_id"]
        if a in base["flows"] and r["asset_type"] not in ("load_entity", "pv_connection", "bess_connection",
                                                           "generator_connection"):
            r["connected_load_kw"] = float(base["flows"][a].max())
    dump("network_inventory.json", env("INVENTORY", "network", assets=rows, switching=sw, exact_counts=exact))
    th = AC.thermal(base["flows"], inp)
    txs = []
    for t in net.of_type(*NW.TRANSFORMER_TYPES):
        a = net.assets[t]
        f = base["flows"][t]
        c = ul.get(t, {})
        row = dict(transformer_id=t, type=a.asset_type, parent=a.parent_asset_id, upstream_asset_id=a.parent_asset_id,
                   downstream_bus_ids=[x for x in net.children(t) if net.assets[x].asset_type in ("bus",
                                                                                                  "consumer_substation")]
                   or net.children(t), feeder=net.feeder_of(t), rated_kva=a.rated_capacity_kva,
                   rated_voltage=a.rated_voltage_kv, rated_primary_kv=(a.rated_voltage_kv or "/").split("/")[0],
                   rated_secondary_kv=(a.rated_voltage_kv or "/").split("/")[-1], impedance="NOT_MODELLED",
                   power_factor=a.power_factor, rated_active_power_equivalent_kw=a.rated_kw_equivalent,
                   loading_basis="ACTIVE-POWER PROXY: kW / (kVA x pf); not apparent-power validation",
                   connected_load_unmanaged_peak_kw=float(f.max()), max_permitted_loading_pu=a.meta.get(
                       "capacity_limit_pu", 1.0), unmanaged_loading_proxy_pct=c.get("loading_proxy_pct"),
                   unmanaged_overload_blocks=c.get("overload_blocks"), thermal=th.get(t),
                   initial_thermal_state="steady state at the first block's load and ambient (IEC 60076-7 engine)",
                   loss_model="NOT_MODELLED", ownership=a.ownership, evidence_class=a.evidence_class,
                   assumption_reference=a.assumption_reference, facility=a.facility, sector=a.sector)
        if t not in SC.INTERNAL_SERIES:
            row["unmanaged_loading_series_kw"] = f
        else:
            row["unmanaged_loading_series_kw"] = "INTERNAL (contains household meter-derived load)"
        txs.append(row)
    dump("transformer_inventory.json", env("INVENTORY", "transformers", transformers=txs,
                                           counts=dict(total=len(txs), existing=sum(
                                               1 for x in txs if x["evidence_class"] != "SYNTHETIC_ASSUMED"),
                                               synthetic=[x["transformer_id"] for x in txs
                                                          if x["evidence_class"] == "SYNTHETIC_ASSUMED"])))
    fac = {}
    for f in NW.FACILITY_LOADS:
        loads = [x for x in net.order if net.assets[x].facility == f and net.assets[x].asset_type == "load_entity"]
        fac[f] = dict(sector=NW.SECTOR[f], supply_path=net.path_to_root(loads[0])[::-1],
                      transformers=sorted({net.transformer_of(l_) for l_ in loads}),
                      consumer_substations=[x for x in net.order if net.assets[x].facility == f and
                                            net.assets[x].asset_type in ("consumer_substation", "ht_connection")],
                      buses=[x for x in net.order if net.assets[x].facility == f and net.assets[x].asset_type == "bus"],
                      loads={l_: dict(bus=net.assets[l_].parent_asset_id, description=net.assets[l_].connection_type,
                                      components=net.assets[l_].meta.get("components")) for l_ in loads},
                      der=[x for x in net.order if net.assets[x].facility == f and net.assets[x].asset_type in
                           ("pv_connection", "bess_connection", "generator_connection")],
                      transformer_count_basis={"IND-1": "one SYNTHETIC consumer transformer behind the existing HT "
                                                         "connection (A11E-03/04): one aggregated process bus, no "
                                                         "separately supplied process groups in the model",
                                               "HOS-1": "existing DT-H1; essential / non-essential buses are "
                                                        "SYNTHETIC (A11E-06); generator and hypothetical battery "
                                                        "on the essential bus, kept separate from grid supply"}.get(
                          f, "existing configured facility transformer; LV bus SYNTHETIC (A11E-05)"),
                      unresolved=["internal LV distribution, cable ratings and protection not modelled"] +
                      (["number and rating of IND-1 consumer transformers unknown (A11E-04 range 1,000-1,600 kVA)"]
                       if f == "IND-1" else []))
    fac["BESS-1"] = dict(sector="resource", supply_path=net.path_to_root("BESS-1")[::-1], transformers=["BESS-1-TX"],
                         buses=["BESS-1-LV"], der=["BESS-1"])
    dump("facility_substation_inventory.json", env("INVENTORY", "facilities", facilities=fac))
    dump("engineering_assumptions.json", env("INVENTORY", "assumptions", register=AS.REGISTER))
    gate = all(c["ok"] for c in chk)
    dump("topology_validation.json", env("TOPOLOGY", "network", checks=chk, all_passed=gate, n_checks=len(chk),
                                         unmanaged_limit_checks=ul, pf_sensitivity=pf_sens,
                                         engine2_reconciliation=inp.reconciliation,
                                         stop_gate="PASSED" if gate else "FAILED - optimisation blocked"))
    city = dict(households=408, residential_dts={k: v.n_homes for k, v in inp.res.items()},
                facilities=[a.id for a in inp.assets if a.sector != "resource"],
                resources=dict(pv=["COM-1-PV (150 kWp)", "WTR-1-PV (200 kWp)",
                                   f"residential rooftop PV ({sum(r.n_pv for r in inp.res.values())} systems)"],
                               bess=["BESS-1 (600 kWh / 250 kW)"],
                               standby=["DG-H1 320 kVA (backup only)", "BESS-H1 (HYPOTHETICAL, R6b only)"]),
                exact_counts=exact, sectors=sector_inventory(inp))
    dump("city_inventory.json", env("INVENTORY", "city", **city))
    for k, v in city["sectors"].items():
        dump(f"city_inventory/{k}.json", env("INVENTORY", k, inventory=v))
    print(json.dumps(dict(gate=gate, checks=len(chk), counts=exact["transformers_total"],
                          unmanaged_overloads=[k for k, v in ul.items() if v["status"] == "OVERLOAD"])))
    if not gate:
        raise SystemExit("TOPOLOGY STOP GATE FAILED")


if __name__ == "__main__":
    main()
