"""
Simulation Studio back end: the schematic city map, asset inspection, the price-and-load (market exposure) view,
grid reliability and operations, the Meena explanation layer, and the scenario report.

Nothing here optimises: every run-dependent figure is read from a stored engine.run result (public form) plus
the run's internal 15-min price series, which is used for cost arithmetic but only ever returned as hourly means
(IEX curves stay internal). Topology, ratings, ties and outage scopes come from the Stage 11E network
(suryasetu.experiments.stage11e.network) and cities/reference_city_reliability.json; recorded fault scenarios come
from Stage 11B (results/stage11/reliability/summary.json) and are labelled as such.

The city map is a SCHEMATIC layout computed from the modelled topology: there are no geographic coordinates in
the repository, and the network is a representative synthetic system (not TPDDL or any actual DISCOM).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
DT_H = 0.25
EVE, DAY = (72, 92), (36, 68)
TX_TYPES = ("primary_substation_transformer", "residential_dt", "facility_transformer", "resource_transformer")
HIDDEN = ("bus", "load_entity")                           # drawn as part of their parent on the map
SEG_OF_FAC = {"HOS-1": "hospital", "IND-1": "industrial", "COM-1": "commercial", "WTR-1": "water", "DEP-1": "ev_depot",
              "BESS-1": "bess"}
MAP_LABEL = ("SCHEMATIC SYNTHETIC-CITY MAP — positions are a layout of the modelled topology, not geographic "
             "coordinates; representative network, not an actual DISCOM network")


# ================================================================================================= topology / map
def _tree(net):
    kids = {}
    for a in net.assets.values():
        kids.setdefault(a.parent_asset_id, []).append(a.asset_id)
    for k in kids:
        kids[k].sort()
    return kids


def layout(ctx):
    """Deterministic schematic coordinates (0..1000 x 0..640). Primary feeders get angular sectors around SS-1;
    each asset sits at a radius set by its depth. Zones mark residential areas and facility sites."""
    net, kids = ctx.inp.net, _tree(ctx.inp.net)
    cx, cy = 0.0, 0.0
    pos = {"SS-1": (cx, cy), "SS-1-BUS": (cx, cy)}
    feeders = kids.get("SS-1-BUS", [])
    start = -math.pi / 2 + 0.25            # leave the top of SS-1 for the grid supply point
    span = (2 * math.pi - 0.5) / max(1, len(feeders))
    sectors = {f: (start + i * span, start + (i + 1) * span) for i, f in enumerate(feeders)}

    def leaves(a):
        k = [c for c in kids.get(a, []) if net.assets[c].asset_type not in HIDDEN]
        return max(1, sum(leaves(c) for c in k)) if k else 1

    def place(a, lo, hi, depth):
        ang = (lo + hi) / 2
        r = 110 + depth * 95
        pos[a] = (cx + r * math.cos(ang), cy + r * math.sin(ang))
        k = [c for c in kids.get(a, []) if net.assets[c].asset_type not in HIDDEN]
        tot = sum(leaves(c) for c in k)
        x = lo
        for c in k:
            w = (hi - lo) * leaves(c) / tot
            place(c, x, x + w, depth + 1)
            x += w
    for f, (lo, hi) in sectors.items():
        place(f, lo, hi, 0)
    pos["GRID-33"] = (cx, cy - 120)
    # normalise into the drawing box (keeps the aspect ratio)
    xs, ys = [v[0] for v in pos.values()], [v[1] for v in pos.values()]
    W, H, M = 1000.0, 660.0, 70.0
    k = min((W - 2 * M) / (max(xs) - min(xs)), (H - 2 * M) / (max(ys) - min(ys)))
    ox = (W - k * (max(xs) - min(xs))) / 2 - k * min(xs)
    oy = (H - k * (max(ys) - min(ys))) / 2 - k * min(ys)
    pos = {a: (ox + k * x, oy + k * y) for a, (x, y) in pos.items()}
    # hidden assets (buses, loads, PV, BESS terminals) sit on their visible parent
    for a in net.assets.values():
        if a.asset_id not in pos:
            p = a.parent_asset_id
            while p not in pos:
                p = net.assets[p].parent_asset_id
            pos[a.asset_id] = pos[p]
    res = ctx.registry["segments"]["residential"]
    nodes = []
    for a in net.assets.values():
        t = a.asset_type
        kind = ("substation" if t in ("external_grid", "primary_substation_transformer") else
                "feeder" if t in ("primary_feeder", "residential_feeder") else
                "branch" if t == "branch_node" else
                "residential_area" if t == "residential_dt" else
                "facility" if t in ("facility_transformer", "ht_connection", "consumer_substation") else
                "bess" if t in ("resource_transformer", "bess_connection") else
                "pv" if t == "pv_connection" else
                "generator" if t == "generator_connection" else "internal")
        nodes.append(dict(id=a.asset_id, type=t, kind=kind, parent=a.parent_asset_id, x=round(pos[a.asset_id][0], 1),
                          y=round(pos[a.asset_id][1], 1), facility=a.facility, sector=a.sector,
                          rated_kva=a.rated_capacity_kva, limit_kw=ctx.lims.get(a.asset_id),
                          homes=net.residential_counts.get(a.asset_id), evidence=a.evidence_class,
                          visible=t not in HIDDEN, meta={k: v for k, v in (a.meta or {}).items() if k in ("kwp", "energy_kwh", "power_kw", "inverter_kw", "households")}))
    ties = [dict(id=k, type=v["type"], from_=v["from"], to=v["to"], normally_open=v.get("normally_open", False),
                 capacity_kva=v.get("capacity_kva"), section_nodes=v.get("section_nodes", []))
            for k, v in net.switching.items()]
    zones = [dict(id=f"Z-{d}", label=f"Residential area {d} · {n} homes", around=d, kind="residential", homes=n)
             for d, n in net.residential_counts.items()]
    zones += [dict(id=f"Z-{f}", label=lab, around=tx, kind="facility")
              for f, tx, lab in (("HOS-1", "DT-H1", "Hospital HOS-1"), ("IND-1", "IND-1-HT", "Industrial IND-1"),
                                 ("COM-1", "DT-C1", "Commercial COM-1"), ("WTR-1", "DT-W1", "Water pumping WTR-1"),
                                 ("DEP-1", "DT-T1", "EV depot DEP-1"), ("BESS-1", "BESS-1-TX", "Utility BESS-1"))]
    return dict(label=MAP_LABEL, width=1000, height=660, nodes=nodes, ties=ties, zones=zones,
                rooftop_pv_systems=res["pv_systems"], evidence="SYNTHETIC_ASSUMED",
                note="Every capacity and parameter is ASSUMED (cities/reference_city.json). Voltages are nominal labels; "
                     "no power flow, voltage, reactive power or protection is calculated.")


def asset_detail(ctx, run, aid):
    net = ctx.inp.net
    if aid not in net.assets:
        raise KeyError(aid)
    a, kids = net.assets[aid], _tree(net)
    desc = sorted(net.descendants(aid))
    off = net.de_energised_by(aid)
    homes = int(sum(net.residential_counts.get(x, 0) for x in off))
    facs = sorted({net.assets[x].facility for x in off if net.assets[x].facility})
    rated_below = [x for x in desc if x in ctx.lims]
    out = dict(id=aid, type=a.asset_type, parent=a.parent_asset_id, path=list(reversed([aid] + [p for p in _ancestors(net, aid)])),
               children=kids.get(aid, []), rated_kva=a.rated_capacity_kva, voltage_kv=a.rated_voltage_kv,
               power_factor=a.power_factor, evidence=a.evidence_class, facility=a.facility, sector=a.sector,
               meta=a.meta or {}, downstream_rated_assets=rated_below,
               supplies=dict(households=homes, facilities=facs,
                             transformers=sorted(x for x in off if net.assets[x].asset_type in TX_TYPES)),
               feeder=next((p for p in [aid] + _ancestors(net, aid) if net.assets[p].asset_type in ("primary_feeder", "residential_feeder")), None),
               transformer=next((p for p in [aid] + _ancestors(net, aid) if net.assets[p].asset_type in TX_TYPES), None),
               not_calculated=["voltage", "reactive power", "losses", "phase balance", "protection", "fault current"])
    # flexible resources below this asset
    flex = []
    for t, rr in ctx.inp.res.items():
        if t in off:
            n = {k: sum(1 for d in rr.devices if d["kind"] == k) for k in ("ac", "pump", "ev")}
            flex.append(dict(segment="residential", where=t, homes=net.residential_counts.get(t, 0),
                             eligible_homes=len({d["home"] for d in rr.devices}), devices=n,
                             rooftop_pv_kwh_day=float(np.sum(rr.pv_kw) * DT_H)))
    for f in facs:
        seg = SEG_OF_FAC.get(f)
        if seg:
            p = (run or {}).get("segments", {}).get(seg, {}).get("participation", {}) if run else {}
            flex.append(dict(segment=seg, where=f, participation=p))
    out["flexible_resources"] = flex
    pvs = [x for x in off if net.assets[x].asset_type == "pv_connection"]
    out["pv"] = [dict(id=x, kwp=(net.assets[x].meta or {}).get("kwp")) for x in pvs]
    out["bess"] = [dict(id=x, **{k: v for k, v in (net.assets[x].meta or {}).items()},
                        note="hypothetical, reliability scenario only (Stage 11B R6b)" if x == "BESS-H1" else "utility BESS in the planner")
                   for x in off if net.assets[x].asset_type == "bess_connection"]
    if run and aid in run["network"]["assets"]:
        v = run["network"]["assets"][aid]
        out["loading"] = dict(run_id=run.get("run_id"), limit_kw=v["limit_kw"], base_peak_kw=v["base_peak_kw"], peak_kw=v["peak_kw"],
                              base_loading_pct=v["base_loading_pct"], loading_pct=v["loading_pct"],
                              status=status(v["loading_pct"]), base_status=status(v["base_loading_pct"]),
                              overload_kwh=v["overload_kwh"], base_overload_kwh=v["base_overload_kwh"],
                              blocks_ge_100=v["blocks_ge_100"], headroom_kw=v["limit_kw"] - v["peak_kw"],
                              series=run["series"]["asset_kw"][aid])
    else:
        out["loading"] = None
        out["loading_note"] = "Not a rated asset: no capacity limit is modelled, so loading is not assessable."
    return out


def _ancestors(net, aid):
    out, p = [], net.assets[aid].parent_asset_id
    while p:
        out.append(p)
        p = net.assets[p].parent_asset_id
    return out


AT_LIMIT_PCT = 1e-4      # within 0.0001 % of the limit (the plan check's tolerance is 0.001 kW) = binding, not overloaded


def status(pct):
    """OVERLOAD only above the limit; a binding constraint exactly at the limit is AT LIMIT (zero headroom, no overload)."""
    return ("OVERLOAD" if pct > 100 + AT_LIMIT_PCT else "AT LIMIT" if pct >= 100 - 1e-9 else
            "HIGH" if pct >= 90 else "NORMAL")


# ================================================================================================= market / prices
def _hourly(x):
    return np.asarray(x, float).reshape(24, 4)


def market(ctx, run):
    """Price-weighted procurement for one run. 15-min internal price used for every cost; returned at hourly
    resolution only."""
    cfg = run["config"]
    p = np.asarray(ctx.prices[cfg["price"]], float)
    s = run["series"]
    b, x = np.asarray(s["site_import_unmanaged_kw"], float), np.asarray(s["site_import_optimised_kw"], float)
    bk = np.asarray(s.get("bess_net_charge_kw", np.zeros(96)), float)
    cb, cx = b * p * DT_H, x * p * DT_H
    ph = _hourly(p).mean(1)
    eb, ex = _hourly(b * DT_H).sum(1), _hourly(x * DT_H).sum(1)
    hb, hx = _hourly(cb).sum(1), _hourly(cx).sum(1)
    d = x - b
    removed_value = float((np.clip(-d, 0, None) * p * DT_H).sum())
    added_cost = float((np.clip(d, 0, None) * p * DT_H).sum())
    top = np.argsort(-ph)[:6]
    ec = run["economics"]
    meta = ctx.price_meta[cfg["price"]]
    iex = cfg["price"] in ("P-DAM", "P-GDAM", "P-RTM")
    day, eve = ph[9:17].mean(), ph[18:23].mean()
    return dict(
        run_id=run.get("run_id"), price=cfg["price"], source=meta,
        evidence="REAL_MEASURED" if iex else "SYNTHETIC_ASSUMED",
        resolution="hourly means shown; costs computed at 15-min" if iex else "15-min tariff shown as hourly means",
        non_contemporaneous="load day 2020-06-20; market day 2025-06-20 (joined by calendar date)" if iex else
                            "assumed tariff shape applied to the 2020-06-20 load day",
        hours=[f"{h:02d}:00" for h in range(24)], price_hourly=ph.round(3).tolist(),
        min_hour=int(np.argmin(ph)), max_hour=int(np.argmax(ph)), min_price=float(ph.min()), max_price=float(ph.max()),
        daytime_avg=float(day), evening_avg=float(eve), spread=float(eve - day),
        windows=dict(daytime="09:00–17:00", evening="18:00–23:00"),
        energy_hourly=dict(unmanaged=eb.round(2).tolist(), optimised=ex.round(2).tolist()),
        cost_hourly=dict(unmanaged=hb.round(2).tolist(), optimised=hx.round(2).tolist()),
        totals=dict(unmanaged=float(cb.sum()), optimised=float(cx.sum()), reduction=float(cb.sum() - cx.sum()),
                    removed_value=removed_value, added_cost=added_cost,
                    bess_charge_cost=float((np.clip(bk, 0, None) * p * DT_H).sum()),
                    bess_discharge_value=float((np.clip(-bk, 0, None) * p * DT_H).sum()),
                    bess_wear=ec["bess_throughput_wear_rs"],
                    net_after_wear=float(cb.sum() - cx.sum()) - ec["bess_throughput_wear_rs"]),
        reconciliation=dict(engine_reduction=ec["modelled_procurement_cost_reduction_rs"],
                            residual=float(cb.sum() - cx.sum()) - ec["modelled_procurement_cost_reduction_rs"],
                            note="residual from rounding of the public 15-min series (4 decimals)"),
        exposure=dict(avg_purchase_price=[float(cb.sum() / (b.sum() * DT_H)), float(cx.sum() / (x.sum() * DT_H))],
                      top6_hours=sorted(int(h) for h in top),
                      energy_share_top6=[float(eb[top].sum() / eb.sum()), float(ex[top].sum() / ex.sum())],
                      cost_share_top6=[float(hb[top].sum() / hb.sum()), float(hx[top].sum() / hx.sum())]),
        label="Modelled procurement-cost reduction / price-weighted procurement benefit — not trading profit, "
              "trading revenue or realised DISCOM cash savings",
        trading=TRADING)


TRADING = [
    dict(category="Buying in lower-price periods", modelled=True, how="daytime energy added × that block's price (cost of added energy)"),
    dict(category="Reducing purchases in higher-price periods", modelled=True, how="evening energy removed × that block's price (value of removed energy)"),
    dict(category="Selling electricity", modelled=False, how="no export sales, contracts or settlement are modelled"),
    dict(category="Market arbitrage (BESS)", modelled="partly", how="BESS charging cost and discharge value at the selected price are shown; no bids or clearing"),
    dict(category="Demand-response payments", modelled=False, how="no DR programme, baseline methodology or payment is modelled"),
    dict(category="Actual trading profit", modelled=False, how="NOT COMPUTED: would need bids, market clearing, imbalance settlement, fees and contracts")]
TRADING_NEEDS = ["Bid curves and a market-clearing model (or historical cleared quantities and prices) for DAM/G-DAM/RTM",
                 "Forecast-error and imbalance (deviation settlement) pricing",
                 "Exchange, transmission and scheduling fees; open-access charges",
                 "The DISCOM's existing PPA portfolio and which contracts are displaced at the margin",
                 "Settlement rules for any demand-response or ancillary product",
                 "A representative year of prices and loads (not one reference day)"]


# ================================================================================================= reliability
def reliability(ctx, run):
    net = ctx.inp.net
    N = run["network"]["assets"]
    s = run["series"]["asset_kw"]
    lims = {a: v["limit_kw"] for a, v in N.items()}

    def flows(which):
        return {a: np.asarray(v[which], float) for a, v in s.items()}
    assets = {}
    for a, v in N.items():
        assets[a] = dict(type=v["type"], limit_kw=v["limit_kw"], base_peak_kw=v["base_peak_kw"], peak_kw=v["peak_kw"],
                         base_loading_pct=v["base_loading_pct"], loading_pct=v["loading_pct"],
                         headroom_kw=[v["limit_kw"] - v["base_peak_kw"], v["limit_kw"] - v["peak_kw"]],
                         overload_kwh=[v["base_overload_kwh"], v["overload_kwh"]],
                         overload_blocks=[int((np.asarray(s[a]["unmanaged"]) / v["limit_kw"] >= 1 - 1e-9).sum()), v["blocks_ge_100"]],
                         # blocks above the limit by more than the plan tolerance (0.001 kW); at-limit blocks excluded
                         exceed_blocks=[int((np.asarray(s[a][w]) - v["limit_kw"] > 1e-3).sum()) for w in ("unmanaged", "optimised")],
                         status=[status(v["base_loading_pct"]), status(v["loading_pct"])])
    timeline = {a: dict(unmanaged=(np.asarray(s[a]["unmanaged"]) / N[a]["limit_kw"] >= 1 - 1e-9).astype(int).tolist(),
                        optimised=(np.asarray(s[a]["optimised"]) / N[a]["limit_kw"] >= 1 - 1e-9).astype(int).tolist())
                for a in N if assets[a]["overload_blocks"][0] or assets[a]["overload_blocks"][1]}
    tie = {}
    for lab, nodes in (("DT-H1 only (hospital first)", ["DT-H1"]), ("DT-H1 + DT-T1", ["DT-H1", "DT-T1"])):
        tie[lab] = {w: net.tie_transfer("TIE-12", "PF-2", nodes, flows(w), lims) for w in ("unmanaged", "optimised")}
    scope = {}
    for t in ["PF-1", "PF-2", "PF-3", "FDR-01", "IND-1-HT"] + sorted(x for x in N if net.assets[x].asset_type in ("residential_dt", "facility_transformer")):
        off = net.de_energised_by(t)
        scope[t] = dict(households=int(sum(net.residential_counts.get(x, 0) for x in off)),
                        facilities=sorted({net.assets[x].facility for x in off if net.assets[x].facility}))
    fac = run["series"].get("facility_kw", {})
    crit = {f: dict(transformer=v["transformer"], protected_label=v["protected_label"],
                    protected_peak_kw=float(np.max(v["protected_fixed"])),
                    total_peak_kw=[float(np.max(v["unmanaged"])), float(np.max(v["optimised"]))],
                    protected_energy_kwh=float(np.sum(v["protected_fixed"]) * DT_H),
                    total_energy_kwh=[float(np.sum(v["unmanaged"]) * DT_H), float(np.sum(v["optimised"]) * DT_H)])
            for f, v in fac.items()}
    rec = json.loads((ROOT / "results/stage11/reliability/summary.json").read_text(encoding="utf-8"))
    recorded = [dict(id=k.split("__")[0], method=v["method"], title=v["title"], customers_interrupted=v["customers_interrupted"],
                     customer_hours=v["customer_hours"], saidi_min=v["saidi_min"], saifi=v["saifi"], ens_kwh=v["ens_kwh"],
                     critical={kk: vv.get("availability_window") for kk, vv in (v.get("critical") or {}).items()},
                     transfer=v.get("transfer"), generated=v["provenance"]["generated"], commit=v["provenance"]["commit"][:7])
                for k, v in rec.items() if "__" in k]
    ens = dict(value_kwh=0.0, status="0 BY CONSTRUCTION — normal operation; the planning LP never sheds load: a limit it "
                                     "cannot meet is reported as overload energy (network violation), not as energy not served")
    return dict(
        run_id=run.get("run_id"), assets=assets, overload_timeline=timeline, tie_transfer=tie, outage_scope=scope,
        critical=crit, energy_not_served=ens,
        min_violation_kwh=run["solve"]["min_violation_kwh"],
        bess=dict(utility="BESS-1 has no declared grid-forming inverter or islanding switch: it cannot supply customers "
                          "during an outage in this model; its contribution is normal-operation peak and limit support only.",
                  hospital="BESS-H1 is a hypothetical grid-forming hospital battery used only in recorded Stage 11B "
                           "scenario R6b."),
        recorded_faults=recorded,
        recorded_note="Stage 11B recorded fault scenarios (one representative day, deterministic events): a different "
                      "load-day method (Stage 11B city LP + Engine 2) that is NOT re-run for this website run. Scenario "
                      "indices, not annual SAIDI/SAIFI.",
        not_modelled=["voltage", "frequency", "power quality", "protection coordination", "fault current",
                      "EENS / annual indices"],
        restoration_note="Normal-operation feasibility is not emergency restoration feasibility: the TIE-12 transfer "
                         "check is a topology/capacity check on the planned flows (Stage 11E network.tie_transfer), "
                         "not a switching or protection study.")


# ================================================================================================= Meena (explanations)
QUESTIONS = {
    "why_shift": "Why did the plan move load?",
    "overload": "Why is there (still) an overload?",
    "rebound": "Why did the daytime peak rise?",
    "who_pays": "Who pays more and who pays less?",
    "carbon": "Did this reduce emissions?",
}


def explain(run, q, impact=None, mk=None):
    if q not in QUESTIONS:
        raise KeyError(q)
    e, n, ec = run["energy"], run["network"], run["economics"]
    seg = sorted(run["segments"].items(), key=lambda kv: -kv[1]["shifted_kwh"])
    lines = []
    if q == "why_shift":
        if not run["players"]:
            lines.append("Nothing moved: no segment participates in this run.")
        else:
            lines.append(f"Objective of this run: {run['objective_text']}. Every comfort, process, deadline and "
                         "network limit is a constraint, not a preference.")
            if mk:
                lines.append(f"Under {mk['price']} the evening (18–23) average price is ₹{mk['evening_avg']:.2f}/kWh and the "
                             f"daytime (09–17) average ₹{mk['daytime_avg']:.2f}/kWh, a spread of ₹{mk['spread']:.2f}/kWh.")
            lines.append(f"It moved {e['shifted_kwh']:.0f} kWh in time; the largest movers were "
                         + ", ".join(f"{k} ({v['shifted_kwh']:.0f} kWh)" for k, v in seg[:3] if v["shifted_kwh"] > 0.5) + ".")
    elif q == "overload":
        if n["overloaded"]:
            lines.append(f"{', '.join(n['overloaded'])} remain above their limits ({n['total_overload_kwh']:.1f} kWh).")
            lines.append(f"The LP first minimises network violation; the smallest violation it could reach is "
                         f"{run['solve']['min_violation_kwh']:.1f} kWh, so the enrolled flexibility below that asset is "
                         "not enough. Increasing participation below it, or reinforcement (not modelled), would be needed.")
        else:
            lines.append("No asset is overloaded in this run.")
    elif q == "rebound":
        up = e["day_peak_optimised_kw"] - e["day_peak_unmanaged_kw"]
        lines.append(f"Whole-day SS-1 peak {e['day_peak_unmanaged_kw']:.0f} → {e['day_peak_optimised_kw']:.0f} kW ({up:+.0f} kW).")
        lines.append("Load taken out of the evening is put back where prices are lower; when many resources move to the "
                     "same cheap hours they form a new daytime peak. The 'balanced' objective caps SS-1 at its unmanaged peak.")
    elif q == "who_pays":
        hb = run["customers"]["household_bills"]
        if isinstance(hb, str):
            lines.append(hb)
        else:
            a = hb["ASSUMED_base"]
            lines.append(f"Under the assumed household ToD tariff {a['better_off']} homes pay less, {a['worse_off']} pay more "
                         f"(the most: ₹{a['max']:.2f}/day) and {a['unchanged']} are unchanged.")
            lines.append("Bill changes are transfers between customers and the DISCOM; they are not resource savings.")
    elif q == "carbon":
        if impact:
            c = impact["carbon"]
            lines.append(c["statement"])
            if isinstance(c.get("time_specific"), dict):
                lines.append(f"A time-specific estimate (Grid-India mix, same calendar date 2026) gives "
                             f"{c['time_specific']['change_kg']:+.1f} kg/day. Neither is a marginal estimate.")
    return dict(run_id=run.get("run_id"), question=QUESTIONS[q], answer=lines,
                label="Explanation generated from the stored run's results. Meena does not run simulations or change "
                      "the plan; use Simulation Studio to run one.")


# ================================================================================================= formulation
FORMULATION = dict(
    engine="suryasetu.experiments.stage11e.cityopt.CityProblem (one simultaneous LP for every participating segment)",
    stages=["L1  minimise total network-violation energy (slack on network limits only; service constraints have no slack)",
            "L2  the requested objective: cost = Σ_t import_t · price_t · 0.25 h + battery wear; peak = SS-1 peak; "
            "balanced = cost with SS-1 peak ≤ unmanaged peak",
            "L3  (peak) minimise cost at the optimal peak; every stage carries an energy tie-break against gratuitous losses"],
    constraints=["Household AC: comfort store with 1 K borrow band, never switched on when the household's AC is off",
                 "Household pumps: run earlier, never later; EVs: within availability, same energy",
                 "Facilities: inventories (tanks, receivers, reservoir), production quotas, ramp limits, building comfort bands; "
                 "protected loads (hospital critical, process-critical, lighting) fixed",
                 "EV depot: charging only within each vehicle session; departure energy met",
                 "BESS: SoC 10–90 %, charge/discharge ≤ available power, efficiencies 0.95/0.95, terminal SoC ≥ start",
                 "Every store ends at least as full as unmanaged",
                 "Network: active-power flow through every rated asset ≤ its kVA × pf proxy limit (optionally scaled)"],
    objectives_supported={"cost": "Minimise procurement cost (+ battery wear)", "peak": "Minimise the SS-1 whole-day peak, then cost",
                          "balanced": "Minimise cost with the SS-1 peak capped at its unmanaged level"},
    objectives_not_supported={"energy not served": "NOT MODELLED: the planning model never sheds load",
                              "evening-window-only peak": "NOT MODELLED as a separate objective (peak acts on the whole day)"},
    always_on=["network constraints (stage L1)", "customer comfort and facility operations (hard constraints)"])


# ================================================================================================= scenario report
def scenario_report(run, mk, rel, imp, limitations):
    e, ec, q, n = run["energy"], run["economics"], run["economics"]["perspectives"], run["network"]
    L = [f"# SuryaSetu scenario report — run {run.get('run_id')}", "",
         "_Simulation and decision-support prototype on a REPRESENTATIVE SYNTHETIC network (not an actual DISCOM). One "
         "reference day (load 2020-06-20); market prices 2025 (non-contemporaneous). Figures are model results, not "
         "realised savings or trading profit._", "",
         "## Configuration", "", "```json", json.dumps(run["config"], indent=1, sort_keys=True), "```", "",
         f"- Objective: {run['objective_text']}", f"- Price basis: {run['price_basis']}",
         f"- Participating: {', '.join(run['players']) or 'none'}", f"- Hard-constraint checks passed: {run['verification']['n_checks']}",
         f"- Minimum network violation (LP stage 1): {run['solve']['min_violation_kwh'] or 0:.2f} kWh", "",
         "## Energy", "", f"- Shifted: {e['shifted_kwh']:.0f} kWh (moved, not saved)",
         f"- Evening (18–23) removed: {e['evening_energy_removed_kwh']:.0f} kWh; daytime (09–17) added: {e['afternoon_energy_added_kwh']:.0f} kWh",
         f"- Net daily change: {e['net_daily_change_kwh']:+.1f} kWh ({imp['energy']['classification']})",
         f"- Evening peak {e['evening_peak_unmanaged_kw']:.0f} → {e['evening_peak_optimised_kw']:.0f} kW; whole-day peak "
         f"{e['day_peak_unmanaged_kw']:.0f} → {e['day_peak_optimised_kw']:.0f} kW; daytime peak {e['daytime_peak_unmanaged_kw']:.0f} → {e['daytime_peak_optimised_kw']:.0f} kW", "",
         "## Market and procurement", "", f"- Source: {mk['source']} ({mk['resolution']})",
         f"- Daytime avg ₹{mk['daytime_avg']:.2f}/kWh, evening avg ₹{mk['evening_avg']:.2f}/kWh, spread ₹{mk['spread']:.2f}/kWh",
         f"- Procurement ₹{mk['totals']['unmanaged']:,.0f} → ₹{mk['totals']['optimised']:,.0f}; modelled procurement-cost reduction ₹{ec['modelled_procurement_cost_reduction_rs']:,.0f}/day",
         f"- Average purchase price ₹{mk['exposure']['avg_purchase_price'][0]:.2f} → ₹{mk['exposure']['avg_purchase_price'][1]:.2f}/kWh",
         f"- Operating benefit after BESS wear ₹{q['operating_benefit_net_of_wear_rs']:,.0f}; society (upper bound) ₹{q['society_resource_upper_bound_rs_day_eq']:,.0f}; "
         f"DISCOM (upper bound) ₹{q['discom_position_upper_bound_rs_day_eq']:,.0f} per day-equivalent. Facility programme costs NOT COMPUTED.", "",
         "## Network and reliability", "", f"- Overloaded assets: {', '.join(n['overloaded']) or 'none'} ({n['total_overload_kwh']:.1f} kWh)",
         f"- Zero-margin assets: {', '.join(n['zero_margin']) or 'none'}",
         f"- Energy not served: {rel['energy_not_served']['status']}",
         "- TIE-12 restoration check (planned flows): " + "; ".join(
             f"{k}: unmanaged {'feasible' if v['unmanaged']['feasible'] else 'NOT feasible'}, plan {'feasible' if v['optimised']['feasible'] else 'NOT feasible'}"
             for k, v in rel["tie_transfer"].items()), "",
         "## Carbon", "", f"- {imp['carbon']['statement']}"]
    if isinstance(imp["carbon"].get("time_specific"), dict):
        L.append(f"- Time-specific estimate: {imp['carbon']['time_specific']['change_kg']:+.1f} kg CO₂/day (average generation-mix intensity; not marginal)")
    L += ["", "## Limitations", ""] + [f"- {x}" for x in limitations]
    return "\n".join(L) + "\n"
