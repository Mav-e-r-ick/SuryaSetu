"""
Full-site scenario engine: segment registry, participation framework, presets and the integrated run.

Every scenario is RE-OPTIMISED with the Stage 11E simultaneous city LP (suryasetu.experiments.stage11e.cityopt):
all participating segments share one LP, one load day, one price series, one network and one set of hard
constraints. Nothing is scaled from a 100 % result or added across standalone runs.

Participation framework per segment:
  eligible     homes with a controllable device / a facility's flexible components and their power range
  enrolled     homes (residential, seeded order) / vehicles (depot sessions) / share of eligible flexible capacity
  available    device availability masks, charger sessions, shift windows (model inputs, by interval)
  feasible     the LP's hard constraints (inventories, comfort, quotas, departure energy, SoC, network)
  dispatched   what the optimiser actually moves (decomposition D / I / S / N)
Non-enrolled homes, devices, vehicles and capacity keep today's (unmanaged) operation.

Facility capacity share s (0-100 %): each flexible store's power range is narrowed around its unmanaged schedule b:
  p_min' = b - s (b - p_min),  p_max' = b + s (p_max - b)   (BESS: power rating x s)
so s = 0 reproduces the unmanaged schedule exactly and s = 100 % is the full modelled range. The 5 % planning reserve
of city_opt is kept but never tighter than the unmanaged inventory trajectory (otherwise a partial range could be
infeasible only because today's control already uses that band) - a documented demonstrator convention.
"""
from __future__ import annotations

import copy
import hashlib
import json
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

from suryasetu import city_opt as CO
from suryasetu import sectors as S
from suryasetu.experiments.stage11e import DT_H
from suryasetu.experiments.stage11e import accounting as AC
from suryasetu.experiments.stage11e import cityopt as CX
from suryasetu.experiments.stage11e import commercial as CM
from suryasetu.experiments.stage11e import inputs as IN
from suryasetu.experiments.stage11e import network as NW

from . import STATUS

ROOT = Path(__file__).resolve().parents[3]
SEED = 4417
WIN = dict(afternoon=(36, 68, "09:00-17:00 (daytime / solar window)"), evening=(72, 92, "18:00-23:00 (evening peak)"))
SEGMENTS = ("residential", "hospital", "industrial", "commercial", "water", "ev_depot", "bess", "pv")
ASSET_OF = dict(hospital="HOS-1", industrial="IND-1", commercial="COM-1", water="WTR-1", ev_depot="DEP-1",
                bess="BESS-1")
SECTOR_KEY = dict(residential="residential", hospital="institutional", industrial="industrial", commercial="commercial",
                  water="municipal", ev_depot="transport", bess="bess")
PRICES = ("P-DAM", "P-TOD", "P-FLAT", "P-GDAM", "P-RTM")
OBJECTIVES = dict(cost="Minimise modelled procurement cost", peak="Minimise SS-1 peak, then cost",
                  balanced="Minimise cost with SS-1 peak capped at its unmanaged peak (no new substation peak)")
LIMIT_BANDS = (0.95, 0.99, 1.0)


class ConfigError(ValueError):
    pass


# ================================================================================================= presets
def _cfg(name, res=0, devices=("ac", "pump", "ev"), hos=0, ind=0, com=0, wtr=0, ev=0, bess=0, pv=100,
         price="P-DAM", objective="cost", note=""):
    return dict(name=name, price=price, objective=objective, note=note, segments=dict(
        residential=dict(participation_pct=res, devices={d: d in devices for d in ("ac", "pump", "ev")}),
        hospital=dict(capacity_share_pct=hos), industrial=dict(capacity_share_pct=ind),
        commercial=dict(capacity_share_pct=com), water=dict(capacity_share_pct=wtr),
        ev_depot=dict(vehicle_participation_pct=ev), bess=dict(availability_pct=bess), pv=dict(availability_pct=pv)))


PRESETS = {
    "unmanaged": _cfg("Unmanaged baseline", note="no demand-side flexibility; BESS idle"),
    "residential_only": _cfg("Residential only", res=60, note="households participate; facilities unmanaged"),
    "facilities_only": _cfg("Facilities only", hos=50, ind=50, com=50, wtr=50, ev=50,
                            note="eligible facility flexibility; households unmanaged"),
    "low_mixed": _cfg("Low mixed participation", res=20, hos=20, ind=20, com=20, wtr=30, ev=25, bess=50),
    "base_mixed": _cfg("Base mixed participation", res=40, hos=40, ind=40, com=50, wtr=60, ev=50, bess=100),
    "high_mixed": _cfg("High mixed participation", res=70, hos=70, ind=70, com=80, wtr=90, ev=80, bess=100),
    "residential_led": _cfg("Residential-led", res=80, hos=10, ind=10, com=20, wtr=20, ev=20, bess=50),
    "industry_led": _cfg("Industry-led", res=20, hos=10, ind=90, com=20, wtr=30, ev=25, bess=50),
    "maximum_feasible": _cfg("Maximum feasible", res=100, hos=100, ind=100, com=100, wtr=100, ev=100, bess=100,
                             note="all modelled flexibility available, subject to every constraint"),
}
PRESET_LABEL = "ASSUMED_SCENARIO: preset percentages are editable scenario assumptions, not observed participation"


def validate(cfg):
    if not isinstance(cfg, dict) or "segments" not in cfg:
        raise ConfigError("config must have 'segments'")
    if cfg.get("price", "P-DAM") not in PRICES:
        raise ConfigError(f"price must be one of {PRICES}")
    if cfg.get("objective", "cost") not in OBJECTIVES:
        raise ConfigError(f"objective must be one of {list(OBJECTIVES)}")
    seg = cfg["segments"]
    out = copy.deepcopy(_cfg(cfg.get("name", "custom")))
    out.update(name=str(cfg.get("name", "custom"))[:80], price=cfg.get("price", "P-DAM"),
               objective=cfg.get("objective", "cost"), note=str(cfg.get("note", ""))[:200])
    for s, d in seg.items():
        if s not in SEGMENTS:
            raise ConfigError(f"unknown segment {s}")
        for k, v in d.items():
            if k == "devices":
                if not isinstance(v, dict) or set(v) - {"ac", "pump", "ev"}:
                    raise ConfigError("residential devices: {ac, pump, ev} booleans")
                out["segments"][s]["devices"].update({kk: bool(vv) for kk, vv in v.items()})
                continue
            if k not in out["segments"][s]:
                raise ConfigError(f"{s}: unknown setting {k}")
            try:
                v = float(v)
            except (TypeError, ValueError):
                raise ConfigError(f"{s}.{k} must be a number")
            if not 0 <= v <= 100:
                raise ConfigError(f"{s}.{k} must be between 0 and 100")
            out["segments"][s][k] = v
    net = cfg.get("network")
    if net:                                     # optional: only stored when it changes the network (run ids unchanged)
        if not isinstance(net, dict) or set(net) - {"limit_scale_pct", "scope"}:
            raise ConfigError("network: {limit_scale_pct, scope}")
        try:
            sc = float(net.get("limit_scale_pct", 100))
        except (TypeError, ValueError):
            raise ConfigError("network.limit_scale_pct must be a number")
        if not 50 <= sc <= 150:
            raise ConfigError("network.limit_scale_pct must be between 50 and 150")
        scope = str(net.get("scope", "all"))
        if sc != 100:
            out["network"] = dict(limit_scale_pct=sc, scope=scope)
    # Stage 13 (optional; stored only when present, so every earlier run id is unchanged)
    mode = cfg.get("mode", "standard")
    if mode not in MODES:
        raise ConfigError(f"mode must be one of {list(MODES)}")
    if mode != "standard":
        out["mode"] = mode
        try:
            ea = float(cfg.get("energy_allowance_kwh", 0.0))
        except (TypeError, ValueError):
            raise ConfigError("energy_allowance_kwh must be a number")
        if not 0 <= ea <= 500:
            raise ConfigError("energy_allowance_kwh must be between 0 and 500")
        out["energy_allowance_kwh"] = ea
    dec = cfg.get("customer_decisions")
    if dec:
        out["customer_decisions"] = _validate_decisions(dec)
        if any(d["decision"] == "other_window" for d in out["customer_decisions"]) and \
                out.get("mode") != "feasibility_first":
            raise ConfigError("a customer-chosen window is enforced only in mode 'feasibility_first'")
    return out


MODES = dict(standard="Stage 11E lexicographic LP (minimum overload, then the selected objective)",
             feasibility_first="Stage 13: network feasibility, then service, then minimum energy (+ allowance), "
                               "then procurement cost; FEASIBLE only if every hard constraint passes")
DECISIONS = ("accept", "decline", "no_response", "other_window")


def _validate_decisions(dec):
    if not isinstance(dec, list) or len(dec) > 50:
        raise ConfigError("customer_decisions: list of at most 50 decisions")
    out, seen = [], set()
    for d in dec:
        if not isinstance(d, dict) or set(d) - {"dt", "home", "kind", "decision", "window"}:
            raise ConfigError("customer decision: {dt, home, kind, decision, window}")
        dt, kind, choice = str(d.get("dt")), str(d.get("kind")), str(d.get("decision"))
        try:
            home = int(d.get("home"))
        except (TypeError, ValueError):
            raise ConfigError("customer decision: home must be an integer")
        if dt not in ("DT-01", "DT-02", "DT-03") or kind not in ("ac", "pump", "ev") or choice not in DECISIONS:
            raise ConfigError("customer decision: dt DT-01..03, kind ac/pump/ev, decision " + "/".join(DECISIONS))
        if (dt, home, kind) in seen:
            raise ConfigError(f"duplicate decision for {dt} home {home} {kind}")
        seen.add((dt, home, kind))
        row = dict(dt=dt, home=home, kind=kind, decision=choice)
        if choice == "other_window":
            w = d.get("window")
            if kind == "ac":
                raise ConfigError("AC comfort scheduling has no user window; accept or decline")
            if not (isinstance(w, (list, tuple)) and len(w) == 2 and all(isinstance(x, int) for x in w)
                    and 0 <= w[0] < w[1] <= 96):
                raise ConfigError("window: [start_block, end_block] with 0 <= start < end <= 96")
            row["window"] = [int(w[0]), int(w[1])]
        out.append(row)
    return sorted(out, key=lambda r: (r["dt"], r["home"], r["kind"]))


def scaled_limits(ctx, cfg):
    """Network capacity constraint of a scenario: every rated limit (scope 'all') or one rated asset scaled by
    limit_scale_pct. The same limits are used by the LP, the hard-constraint verifier and the network check."""
    net = cfg.get("network")
    if not net:
        return ctx.lims
    if net["scope"] != "all" and net["scope"] not in ctx.lims:
        raise ConfigError(f"network.scope must be 'all' or a rated asset: {sorted(ctx.lims)}")
    f = net["limit_scale_pct"] / 100
    return {a: L * f if net["scope"] in ("all", a) else L for a, L in ctx.lims.items()}


def config_hash(cfg):
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:16]


# ================================================================================================= context
class Context:
    """Built once per process: Stage 11E inputs, prices, limits, costs."""

    def __init__(self):
        from suryasetu.econ import bess as BS
        from suryasetu.econ import tariffs as TF
        from suryasetu.econ.params import ParamSet
        from suryasetu.experiments.renewable_flexibility import market_data as MD
        t0 = time.time()
        self.inp = IN.build()
        self.lims = NW.limits_kw(self.inp.net)
        self.P = ParamSet.load()
        M, self.iex_sha = MD.load_markets()
        self.prices = {"P-DAM": M["DAM"].day("2025-06-20"), "P-GDAM": M["GDAM"].day("2025-06-20"),
                       "P-RTM": M["RTM"].day("2025-06-20"), "P-TOD": TF.p_tod(self.P).price,
                       "P-FLAT": TF.p_flat(self.P).price}
        self.price_meta = {
            "P-DAM": "IEX DAM 2025-06-20 replayed against the 2020-06-20 load (NON-CONTEMPORANEOUS; curve internal)",
            "P-GDAM": "IEX G-DAM 2025-06-20: GREEN_MARKET_PRICE_REFERENCE - NOT TOTAL_DISCOM_PROCUREMENT_COST",
            "P-RTM": "IEX RTM 2025-06-20 (sensitivity; curve internal)",
            "P-TOD": "Stage 11D P-TOD: ASSUMED wholesale ToD shape, mean 4.25 INR/kWh",
            "P-FLAT": "Stage 11D P-FLAT 4.25 INR/kWh (values shifting at zero)"}
        self.public_price = {"P-TOD", "P-FLAT"}
        self.wear = BS.capex_inr(self.P, 1.0)[1] / (self.P.get("P_BESS_CYCLES") * 0.8)
        tar = TF.household_cases(self.P)
        self.hh_tariffs = {k: tar[k] for k in ("ASSUMED_base", "TPDDL_DOM_base")}
        self.ci_rate = CO.tariff_vector(self.inp.net.city.tariff)
        self.base_ref = {a.id: {s.name: S.default_schedule(s, realised=False) for s in a.stores} for a in self.inp.assets}
        self.eligible_homes = sorted((t, d["home"]) for t, r in self.inp.res.items() for d in r.devices
                                     if d["kind"] in ("ac", "pump", "ev"))
        self.eligible_homes = sorted(set(self.eligible_homes))
        order = np.random.default_rng(SEED).permutation(len(self.eligible_homes))
        self.home_order = [self.eligible_homes[i] for i in order]
        dep = self.inp.asset("DEP-1")
        vord = np.random.default_rng(SEED + 1).permutation(len(dep.stores))
        self.vehicle_order = [dep.stores[i].name for i in vord]
        self.build_s = time.time() - t0
        self.registry = registry(self)


# ================================================================================================= registry
def _store_range(s, b):
    if s.kind == "battery":
        return dict(charge_kw=float(np.max(s.p_max)), discharge_kw=float(np.max(s.p_dis_max)))
    return dict(p_min_kw=float(np.min(s.p_min)), p_max_kw=float(np.max(s.p_max)),
                max_up_kw=float(np.max(s.p_max - b)), max_down_kw=float(np.max(b - s.p_min)),
                unmanaged_kwh_day=float(b.sum() * DT_H))


def registry(ctx):
    inp = ctx.inp
    reg = dict(status=STATUS, label=NW.LABEL if hasattr(NW, "LABEL") else "", segments={}, network={}, data_classes={})
    # residential
    by_kind = {}
    for r in inp.res.values():
        for d in r.devices:
            k = by_kind.setdefault(d["kind"], dict(count=0, rated_kw=0.0, baseline_kwh_day=0.0, evening_kwh=0.0))
            k["count"] += 1
            k["rated_kw"] += d["p_max"]
            k["baseline_kwh_day"] += float(d["base_kw"].sum() * DT_H)
            k["evening_kwh"] += float(d["base_kw"][72:92].sum() * DT_H)
    evs = [d for r in inp.res.values() for d in r.devices if d["kind"] == "ev"]
    reg["segments"]["residential"] = dict(
        status="MODELLED", control="percentage of eligible homes enrolled (seeded order) + device categories",
        homes_total=sum(r.n_homes for r in inp.res.values()), homes_by_dt={t: r.n_homes for t, r in inp.res.items()},
        eligible_homes=len(ctx.eligible_homes), devices=by_kind,
        pv_systems=sum(r.n_pv for r in inp.res.values()),
        ev_share_available_09_17=float(np.mean([np.asarray(d["params"]["avail"], float)[36:68].mean() for d in evs])),
        constraints="AC: never switched on when the household's AC is off, store cap, 1 K borrow band, decay; pump: "
                    "run-ahead store, decay; EV: same daily energy within availability windows; terminal store >= start",
        window="any block where the device is available", evidence="MODELLED_FROM_REAL_INPUTS (84 CEEW UP meters, 2020, "
                                                                   "repeated across 408 homes; devices modelled)")
    for seg, aid in ASSET_OF.items():
        a = inp.asset(aid)
        comps = []
        for f in a.fixed:
            comps.append(dict(component=f.name, type="fixed", flexible=False, protected=bool(f.protected),
                              kwh_day=float(f.kw_fc.sum() * DT_H), peak_kw=float(f.kw_fc.max()),
                              reason="protected (never dispatched)" if f.protected else "not dispatchable in the model"))
        flex_up = flex_down = 0.0
        for s in a.stores:
            b, inv, _ = ctx.base_ref[aid][s.name]
            rng = _store_range(s, b)
            comps.append(dict(component=s.name, type=s.kind, flexible=bool(s.flexible), service=s.service, **rng))
            if s.kind != "battery":
                flex_up += rng["max_up_kw"]
                flex_down += rng["max_down_kw"]
        row = dict(asset=aid, node=a.node, description=a.description, components=comps,
                   pv_kwh_day=None if a.pv_kw_fc is None else float(a.pv_kw_fc.sum() * DT_H),
                   evidence="SYNTHETIC_ASSUMED (City PoC configuration; aggregated operating model)",
                   status="MODELLED")
        if seg == "ev_depot":
            row.update(control="percentage of the 16 vehicle sessions enrolled (seeded order)", vehicles=len(a.stores),
                       present_09_17=sum(1 for s in a.stores if np.isin(np.arange(36, 68), s.order).any()),
                       window="each vehicle's plugged-in session (evening arrival to morning departure)")
        elif seg == "bess":
            row.update(control="availability = share of the 250 kW power rating offered to the optimiser",
                       evidence="SYNTHETIC_ASSUMED (City PoC); costs Stage 11D registry (ASSUMED)", window="all day")
        else:
            row.update(control="share of eligible flexible capacity (power range around today's schedule)",
                       eligible_max_up_kw=flex_up, eligible_max_down_kw=flex_down)
        if seg == "hospital":
            row["protected_note"] = "critical 150 kW + critical HVAC 60 kW are fixed and never offered"
        if seg == "industrial":
            row["not_modelled"] = ["chemical process scheduling beyond the configured tank, receiver, shift-window and "
                                   "quota parameters (NOT_MODELLED)"]
        reg["segments"][seg] = row
    pv = {"COM-1": float(inp.asset("COM-1").pv_kw_fc.sum() * DT_H), "WTR-1": float(inp.asset("WTR-1").pv_kw_fc.sum() * DT_H),
          "residential rooftop": float(sum(r.pv_kw.sum() for r in inp.res.values()) * DT_H)}
    reg["segments"]["pv"] = dict(status="MODELLED (generation input, not participation)", kwh_day=pv,
                                 control="availability = share of the modelled output (scenario input)",
                                 evidence="MODELLED_FROM_REAL_INPUTS (NASA POWER irradiance 2020-06-20; capacities "
                                          "SYNTHETIC_ASSUMED)", curtailment="NOT_MODELLED")
    reg["not_modelled"] = ["standby generator DG-H1 dispatch in normal operation (backup only)",
                           "hypothetical hospital battery BESS-H1 (reliability scenario only)",
                           "household geysers and other appliances (no device model)",
                           "customer incentives / payments (transfers; not modelled)",
                           "facility programme costs (NOT_COMPUTED)", "reactive power, voltage, losses, protection"]
    reg["network"] = dict(assets=[dict(id=a, type=inp.net.assets[a].asset_type, parent=inp.net.assets[a].parent_asset_id,
                                       rated_kva=inp.net.assets[a].rated_capacity_kva,
                                       limit_kw=ctx.lims.get(a), evidence=inp.net.assets[a].evidence_class)
                                  for a in inp.net.order if inp.net.assets[a].asset_type not in ("load_entity",)],
                          note="active-power proxy limits (kVA x pf); synthetic topology, not TPDDL")
    reg["population_note"] = ("408 modelled homes (DT-01 200, DT-02 128, DT-03 80). 480 is the number of household "
                              "DEVICES in the same feeder (173 AC + 185 pumps + 61 EVs + 61 rooftop PV = 480; "
                              "docs/STAGE4A_VALIDATION_REPORT.md), not homes. No additional homes exist in any input file.")
    reg["data_classes"] = {
        "household load": "MODELLED_FROM_REAL_INPUTS (84 REAL_MEASURED CEEW meters repeated; not 408 measurements)",
        "weather": "REAL_MEASURED (NASA POWER reanalysis)", "IEX prices": "REAL_MEASURED market records (internal)",
        "tariffs": "SYNTHETIC_ASSUMED / REAL_OFFICIAL_STATISTICS (DERC FY2020-21)",
        "facilities, network, BESS": "SYNTHETIC_ASSUMED", "programme costs": "SYNTHETIC_ASSUMED (Stage 11D registry)",
        "participation presets": "ASSUMED_SCENARIO"}
    return reg


# ================================================================================================= scenario inputs
def _widen_adder(base_inv_by_store):
    def add(lp, st, price, w_dev, cost_on=False):
        h = CO._add_store(lp, st, price, w_dev, cost_on=cost_on)
        bi = base_inv_by_store.get(id(st))
        if bi is not None and st.kind != "battery":
            s0 = int(h["s"][0])
            off = 0
            for k, arr in enumerate(lp.lb):
                if off == s0 and arr.size == len(bi):
                    lp.lb[k] = np.minimum(arr, bi)
                    lp.ub[k] = np.maximum(lp.ub[k], bi)
                    break
                off += arr.size
            else:
                raise RuntimeError("inventory variable block not found")
        return h
    return add


def apply_decisions(res, decisions, dev_counts):
    """Stage 13 customer decisions on individual devices, applied after the participation setting.
    accept       the device is scheduled by the optimiser (enrolled even if the participation share left it out)
    decline      the device keeps its normal (unmanaged) schedule
    no_response  as decline: an unanswered recommendation is never counted as flexibility
    other_window accept, with shifted operation restricted to the customer's window (pump / EV only); the device's
                 normal operating blocks stay allowed, the device model's own window is intersected, never widened"""
    applied = []
    for dc in decisions:
        rr = res[dc["dt"]]
        hit = None
        for i, d in enumerate(rr.devices):
            if d["home"] == dc["home"] and d["kind"] == dc["kind"]:
                hit = i
                break
        if hit is None:
            raise ConfigError(f"{dc['dt']} home {dc['home']} has no {dc['kind']}")
        d = dict(rr.devices[hit])
        was = bool(d["available"])
        on = dc["decision"] in ("accept", "other_window")
        if on:
            d["params"] = dict(d["params"])
            if dc["decision"] == "other_window":
                m = np.zeros(96, bool)
                m[dc["window"][0]:dc["window"][1]] = True
                own = np.asarray(d["params"].get("avail", np.ones(96)), float) > 0
                d["params"]["avail"] = own & m
                d["params"]["user_window"] = list(dc["window"])     # enforced by stage13.FeasibleProblem
        d["available"] = on
        if on != was:
            dev_counts["enrolled_devices"] += 1 if on else -1
            k = dc["kind"]
            dev_counts["enrolled_by_kind"][k] = dev_counts["enrolled_by_kind"].get(k, 0) + (1 if on else -1)
        rr.devices[hit] = d
        applied.append(dict(dc, scheduled_by_optimiser=on, was_enrolled_by_share=was))
    return applied


def scenario_inputs(ctx, cfg):
    """Copy of the Stage 11E inputs with the scenario's participation applied. Returns (inputs, players, funnel)."""
    seg = cfg["segments"]
    inp = copy.copy(ctx.inp)
    pv = seg["pv"]["availability_pct"] / 100
    # residential
    r = seg["residential"]
    n_enrol = int(round(r["participation_pct"] / 100 * len(ctx.home_order)))
    enrolled = set(ctx.home_order[:n_enrol])
    kinds = {k for k, v in r["devices"].items() if v}
    res = {}
    dev_counts = dict(enrolled_devices=0, enrolled_by_kind={})
    for t, rr in ctx.inp.res.items():
        devs = []
        for d in rr.devices:
            on = (t, d["home"]) in enrolled and d["kind"] in kinds and d["available"]
            devs.append(dict(d, available=on))
            if on:
                dev_counts["enrolled_devices"] += 1
                dev_counts["enrolled_by_kind"][d["kind"]] = dev_counts["enrolled_by_kind"].get(d["kind"], 0) + 1
        # own_by_home is used for bills only through scenario-minus-baseline differences, where PV cancels
        res[t] = replace(rr, devices=devs, pv_kw=rr.pv_kw * pv)
    inp.res = res
    decisions = apply_decisions(res, cfg.get("customer_decisions") or [], dev_counts)
    assets = copy.deepcopy(ctx.inp.assets)
    players, funnel, base_inv = [], {}, {}
    any_res = any(d["available"] for rr in res.values() for d in rr.devices)     # == enrolled devices > 0
    if any_res:
        players += [t for t in res if any(d["available"] for d in res[t].devices)]
    funnel["residential"] = dict(eligible_homes=len(ctx.home_order), enrolled_homes=n_enrol,
                                 device_categories=sorted(kinds), **dev_counts)
    if decisions:
        funnel["residential"]["customer_decisions"] = decisions
    for a in assets:
        if a.pv_kw_fc is not None:
            a.pv_kw = a.pv_kw * pv
            a.pv_kw_fc = a.pv_kw_fc * pv
        segname = next(k for k, v in ASSET_OF.items() if v == a.id)
        if segname == "ev_depot":
            share = seg["ev_depot"]["vehicle_participation_pct"] / 100
            n = int(round(share * len(a.stores)))
            chosen = set(ctx.vehicle_order[:n])
            for s in a.stores:
                s.flexible = s.name in chosen
            funnel["ev_depot"] = dict(eligible_vehicles=len(a.stores), enrolled_vehicles=n,
                                      present_09_17=sum(1 for s in a.stores if np.isin(np.arange(36, 68), s.order).any()))
            if n:
                players.append(a.id)
        else:
            key = "availability_pct" if segname == "bess" else "capacity_share_pct"
            share = seg[segname][key] / 100
            up = down = 0.0
            for s in a.stores:
                b, inv, _ = ctx.base_ref[a.id][s.name]
                if share <= 0:
                    s.flexible = False
                    continue
                if s.kind == "battery":
                    s.p_max = s.p_max * share
                    s.p_dis_max = s.p_dis_max * share
                    up += float(np.max(s.p_max))
                    down += float(np.max(s.p_dis_max))
                else:
                    if s.flexible:
                        s.p_min = b - share * (b - s.p_min)
                        s.p_max = b + share * (s.p_max - b)
                        up += float(np.max(s.p_max - b))
                        down += float(np.max(b - s.p_min))
                base_inv[id(s)] = np.asarray(inv, float)
            funnel[segname] = dict(share_pct=share * 100, participating_max_up_kw=up, participating_max_down_kw=down)
            if share > 0 and any(s.flexible for s in a.stores):
                players.append(a.id)
        if a.id != "DEP-1":
            continue
        for s in a.stores:
            base_inv[id(s)] = np.asarray(ctx.base_ref[a.id][s.name][1], float)
    inp.assets = assets
    return inp, players, funnel, base_inv


# ================================================================================================= run
def _window(x, w):
    a, b, _ = WIN[w]
    return float(np.asarray(x)[a:b].sum() * DT_H)


def run(ctx, cfg):
    cfg = validate(cfg)
    if cfg.get("network"):
        ctx = copy.copy(ctx)
        ctx.lims = scaled_limits(ctx, cfg)
    t0 = time.time()
    stages = []

    def stage(name):
        stages.append(dict(stage=name, ended_s=round(time.time() - t0, 3)))
    price = ctx.prices[cfg["price"]]
    inp, players, funnel, base_inv = scenario_inputs(ctx, cfg)
    stage("participation and availability applied to the scenario inputs")
    base = CX.CityProblem(inp, []).solve("unmanaged")[0]
    stage("unmanaged baseline evaluated on the network")
    if players and cfg.get("mode") == "feasibility_first":
        from suryasetu.experiments.stage13 import feasible as FS
        prob = FS.FeasibleProblem(inp, players, limits=ctx.lims, wear_rs_kwh=ctx.wear,
                                  store_adder=_widen_adder(base_inv))
        res, info = prob.solve_feasible(price, cfg.get("energy_allowance_kwh", 0.0))
        stage(f"feasibility-first LP solved (network, then energy, then cost; {info.get('n_vars')} variables)")
    elif players:
        prob = CX.CityProblem(inp, players, limits=ctx.lims, wear_rs_kwh=ctx.wear, store_adder=_widen_adder(base_inv))
        ss_pk = float(base["flows"]["SS-1"].max())
        if cfg["objective"] == "cost":
            res, info = prob.solve("cost", price=price)
        elif cfg["objective"] == "peak":
            res, info = prob.solve("peak_cost", price=price, peak_asset="SS-1")
        else:
            res, info = prob.solve("cost_peakcap", price=price, peak_asset="SS-1", peak_cap=ss_pk)
        stage(f"joint LP built and solved ({info.get('n_vars')} variables, {len(players)} participating players)")
    else:
        res, info = base, dict(min_violation_kwh=None, n_vars=0)
        stage("no participating players: optimiser not invoked")
    checks = AC.verify(res, inp, ctx.lims)
    m = AC.metrics(res, base, inp, price, ctx.lims, ctx.wear)
    stage(f"hard-constraint verification ({len(checks)} checks) and metrics")
    out = dict(status=STATUS, config=cfg, config_hash=config_hash(cfg), players=sorted(players),
               objective_text=OBJECTIVES[cfg["objective"]], price_basis=ctx.price_meta[cfg["price"]],
               solve=dict(min_violation_kwh=info.get("min_violation_kwh"), n_vars=info.get("n_vars")),
               verification=dict(n_checks=len(checks), all_passed=True, verifier="stage11e accounting.verify "
                                 "(stores, terminal >= unmanaged, EV energy, BESS SoC, protected loads)"))
    out["energy"] = energy_block(res, base, m)
    out["segments"] = segment_block(m, funnel)
    out["network"] = network_block(ctx, inp, res, base)
    stage("network feasibility recomputed for every rated asset")
    out["economics"] = economics_block(ctx, inp, res, base, m, players, cfg)
    out["customers"] = customer_block(ctx, inp, res, base, m)
    out["pv_bess"] = dict(pv=m["pv"], bess=m["bess"])
    out["emissions"] = dict(tco2_change=m["emissions_tco2_change"], factor="CEA v21 weighted average 0.710 tCO2/MWh; "
                            "average factor: CO2 follows net energy only; marginal NOT_COMPUTED")
    out["series"] = series_block(ctx, res, base, cfg, inp)
    out["warnings"] = warnings(out)
    out["reconciliation"] = reconciliation(out, price)
    out["field_alerts"] = field_alerts(ctx, out)
    stage("economics, customers, reconciliation and field rules computed")
    if cfg.get("mode") == "feasibility_first" or cfg.get("customer_decisions"):
        from suryasetu.experiments.stage13 import plan as PL
        out["plan"] = PL.plan_block(ctx, inp, res, base, info, out, cfg)
        stage("Stage 13 plan status, hard-constraint checklist and energy accounting")
    out["stages"] = stages
    out["runtime_s"] = time.time() - t0
    return out


def reconciliation(out, price):
    """Residuals of the accounting identities, computed on the backend (all should be ~0)."""
    e, ec, s = out["energy"], out["economics"], out["series"]
    b, x = np.asarray(s["site_import_unmanaged_kw"]), np.asarray(s["site_import_optimised_kw"])
    q = ec["perspectives"]
    seg_net = sum(v["net_change_kwh"] for v in out["segments"].values())
    rows = [
        ("net energy = sum(optimised - unmanaged) x 0.25 h", e["net_daily_change_kwh"] - float((x - b).sum() * DT_H)),
        ("segment net changes sum to the site net change", seg_net - e["net_daily_change_kwh"]),
        ("afternoon window identity", e["reconciliation_residual_kwh"]),
        ("procurement reduction = unmanaged cost - optimised cost",
         ec["modelled_procurement_cost_reduction_rs"] - (ec["procurement_cost_unmanaged_rs"] - ec["procurement_cost_optimised_rs"])),
        ("procurement reduction = value of removed energy - cost of added energy",
         ec["modelled_procurement_cost_reduction_rs"] - (ec["value_of_removed_energy_rs"] - ec["cost_of_added_energy_rs"])),
        ("procurement cost = sum(import x price) x 0.25 h", ec["procurement_cost_unmanaged_rs"] - float((b * price).sum() * DT_H)),
        ("operating benefit = reduction - BESS wear",
         q["operating_benefit_net_of_wear_rs"] - (ec["modelled_procurement_cost_reduction_rs"] - ec["bess_throughput_wear_rs"])),
        ("society = reduction - residential programme - BESS annualised (wear not deducted again)",
         q["society_resource_upper_bound_rs_day_eq"] - (ec["modelled_procurement_cost_reduction_rs"]
                                                        - ec["residential_programme_rs_day_eq"] - ec["bess_annualised_rs_day_eq"])),
        ("DISCOM = society + retail bill changes (transfer)",
         q["discom_position_upper_bound_rs_day_eq"] - (q["society_resource_upper_bound_rs_day_eq"] + ec["bill_changes_total_rs"]))]
    tol = 1e-3
    return dict(identities=[dict(identity=k, residual=float(v), passed=bool(abs(v) < tol)) for k, v in rows],
                all_passed=bool(all(abs(v) < tol for _, v in rows)), tolerance=tol)


# Field-team rules: deterministic, documented, evaluated on the run's recomputed network block only.
FIELD_RULES = {
    "R1": "Overload: modelled flow above the asset's active-power proxy limit in any block",
    "R2": "Zero margin: modelled peak at or above 99.9 % of the proxy limit",
    "R3": "Sustained high loading: at or above 95 % of the limit for 4 or more blocks (1 h)",
    "R4": "Restoration review: the hospital supply transformer carries more peak load than unmanaged (Stage 11E F01)"}


def _path(ctx, aid):
    par = {a: ctx.inp.net.assets[a].parent_asset_id for a in ctx.inp.net.assets}
    chain = [aid]
    while par.get(chain[-1]):
        chain.append(par[chain[-1]])
    return " › ".join(reversed(chain))


def field_alerts(ctx, out):
    alerts = []
    for aid, v in sorted(out["network"]["assets"].items(), key=lambda kv: -kv[1]["loading_pct"]):
        ev = (f"peak {v['peak_kw']:.0f} kW vs limit {v['limit_kw']:.0f} kW ({v['loading_pct']:.1f} %; unmanaged "
              f"{v['base_loading_pct']:.1f} %); blocks >= 95 %: {v['blocks_ge_95']}; overload {v['overload_kwh']:.1f} kWh")
        hit = None
        if v["overload_kwh"] > 1e-3:
            hit = ("R1", "HIGH", "Check loading, oil level / temperature and LT fuse rating before the stress window; "
                                 "review whether flexibility or reinforcement can remove the overload.")
        elif v["zero_margin"]:
            hit = ("R2", "MEDIUM", "No modelled headroom: verify the asset rating and protection settings; any "
                                   "forecast error would overload it.")
        elif v["blocks_ge_95"] >= 4:
            hit = ("R3", "LOW", "Watch list: confirm the rating and inspect at the next scheduled visit.")
        if hit:
            alerts.append(dict(id=f"SI-{aid}-{hit[0]}", asset=aid, asset_type=v["type"], location=_path(ctx, aid),
                               rule=hit[0], rule_text=FIELD_RULES[hit[0]], severity=hit[1], check=hit[2], evidence=ev,
                               new_daytime_peak=v["new_daytime_peak"]))
    h = out["network"]["assets"].get("DT-H1")
    if h and h["peak_kw"] > h["base_peak_kw"] + 0.5:
        alerts.append(dict(id="SI-DT-H1-R4", asset="DT-H1", asset_type=h["type"], location=_path(ctx, "DT-H1"),
                           rule="R4", rule_text=FIELD_RULES["R4"], severity="INFO",
                           check="Desk review: emergency transfer / restoration capacity was not checked for this "
                                 "schedule (normal-operation feasibility only).",
                           evidence=f"peak {h['base_peak_kw']:.0f} -> {h['peak_kw']:.0f} kW", new_daytime_peak=h["new_daytime_peak"]))
    for a in alerts:
        a["label"] = "Suggested inspection (demonstration) — generated by a documented rule; not an issued work order"
        a["geo_location"] = "none in dataset (synthetic network; asset path only)"
    return alerts


def energy_block(res, base, m):
    s, b = res["flows"]["SS-1"], base["flows"]["SS-1"]
    d = s - b
    e = dict(windows={k: v[2] for k, v in WIN.items()},
             afternoon_import_unmanaged_kwh=_window(b, "afternoon"), afternoon_import_optimised_kwh=_window(s, "afternoon"),
             evening_import_unmanaged_kwh=_window(b, "evening"), evening_import_optimised_kwh=_window(s, "evening"),
             afternoon_energy_added_kwh=float(np.clip(d, 0, None)[36:68].sum() * DT_H),
             afternoon_net_change_kwh=_window(d, "afternoon"),
             evening_energy_removed_kwh=float(np.clip(-d, 0, None)[72:92].sum() * DT_H),
             evening_net_change_kwh=_window(d, "evening"),
             net_daily_change_kwh=m["city_energy"]["net_change_kwh"], shifted_kwh=m["city_energy"]["shifted_kwh"],
             label=m["city_energy"]["label"],
             evening_peak_unmanaged_kw=float(b[72:92].max()), evening_peak_optimised_kw=float(s[72:92].max()),
             daytime_peak_unmanaged_kw=float(b[36:68].max()), daytime_peak_optimised_kw=float(s[36:68].max()),
             day_peak_unmanaged_kw=float(b.max()), day_peak_optimised_kw=float(s.max()),
             new_daytime_peak=bool(s[36:68].max() > b[36:68].max() + 0.5),
             rebound_outside_evening_kw=float(np.clip(d, 0, None)[np.r_[0:72, 92:96]].max()),
             note="shifted energy is moved in time, not saved; net change includes storage losses and AC decay")
    e["reconciliation_residual_kwh"] = (e["afternoon_import_optimised_kwh"] - e["afternoon_import_unmanaged_kwh"]) - \
        e["afternoon_net_change_kwh"]
    return e


def segment_block(m, funnel):
    out = {}
    for seg, key in SECTOR_KEY.items():
        se = m["sector_energy"].get(key)
        row = dict(participation=funnel.get(seg, {}), dispatched=bool(se and se["shifted_kwh"] > 0.05))
        if se:
            row.update(shifted_kwh=se["shifted_kwh"], net_change_kwh=se["net_change_kwh"],
                       afternoon_added_kwh=se["solar_window_increase_kwh"], evening_removed_kwh=se["evening_decrease_kwh"],
                       procurement_reduction_rs=se["procurement_benefit_rs"], label=se["label"])
        else:
            row.update(shifted_kwh=0.0, net_change_kwh=0.0, afternoon_added_kwh=0.0, evening_removed_kwh=0.0,
                       procurement_reduction_rs=0.0, label="NOT PARTICIPATING (unmanaged)")
        out[seg] = row
    return out


def network_block(ctx, inp, res, base):
    rows = {}
    for aid, L in ctx.lims.items():
        f, b = np.abs(res["flows"][aid]), np.abs(base["flows"][aid])
        rows[aid] = dict(type=inp.net.assets[aid].asset_type, limit_kw=L, peak_kw=float(f.max()),
                         base_peak_kw=float(b.max()), loading_pct=float(f.max() / L * 100),
                         base_loading_pct=float(b.max() / L * 100),
                         blocks_ge_95=int((f / L >= 0.95).sum()), blocks_ge_99=int((f / L >= 0.99).sum()),
                         blocks_ge_100=int((f / L >= 1.0 - 1e-9).sum()),
                         overload_kwh=float(np.clip(f - L, 0, None).sum() * DT_H),
                         max_overload_kw=float(np.clip(f - L, 0, None).max()),
                         base_overload_kwh=float(np.clip(b - L, 0, None).sum() * DT_H),
                         new_daytime_peak=bool(f[36:68].max() > b[36:68].max() + 0.5),
                         evening_peak_kw=float(f[72:92].max()), base_evening_peak_kw=float(b[72:92].max()),
                         daytime_peak_kw=float(f[36:68].max()), base_daytime_peak_kw=float(b[36:68].max()),
                         evening_removed_kwh=float(np.clip(b - f, 0, None)[72:92].sum() * DT_H),
                         daytime_added_kwh=float(np.clip(f - b, 0, None)[36:68].sum() * DT_H),
                         net_change_kwh=float((f - b).sum() * DT_H),
                         zero_margin=bool(f.max() / L >= 0.999))
    unrated = [a for a in inp.net.order if inp.net.assets[a].asset_type in ("primary_busbar", "branch_node",
                                                                             "consumer_substation", "bus")]
    return dict(assets=rows, overloaded=[k for k, v in rows.items() if v["overload_kwh"] > 1e-3],
                zero_margin=[k for k, v in rows.items() if v["zero_margin"]],
                total_overload_kwh=float(sum(v["overload_kwh"] for v in rows.values())),
                not_assessable=unrated, recomputed=True,
                note="recomputed for this scenario from the dispatched flows (active-power proxy, both directions, "
                     "96 blocks); normal-operation feasibility is NOT emergency restoration feasibility (Stage 11E F01)")


def economics_block(ctx, inp, res, base, m, players, cfg):
    p = ctx.prices[cfg["price"]]
    s, b = res["flows"]["SS-1"], base["flows"]["SS-1"]
    d = s - b
    prog = CM.programme_daily(ctx.P, inp)
    has_res = any(x in players for x in ("DT-01", "DT-02", "DT-03"))
    has_bess = "BESS-1" in players
    hb = {n: CM.household_bills(inp, res, base, t) for n, t in ctx.hh_tariffs.items()} if has_res else None
    fb = CM.facility_bills(res, base, ctx.ci_rate)
    bills = (hb["ASSUMED_base"]["total_change_rs"] if hb else 0.0) + sum(v["change_rs"] for v in fb.values())
    persp = CM.perspectives(m["procurement_benefit_rs"], m["bess"]["wear_rs"], bills,
                            prog["residential"]["base"] if has_res else 0.0, prog["bess_1"]["base"] if has_bess else 0.0)
    return dict(
        price_basis=ctx.price_meta[cfg["price"]],
        procurement_cost_unmanaged_rs=float((b * p).sum() * DT_H), procurement_cost_optimised_rs=float((s * p).sum() * DT_H),
        modelled_procurement_cost_reduction_rs=m["procurement_benefit_rs"],
        cost_of_added_energy_rs=float((np.clip(d, 0, None) * p).sum() * DT_H),
        value_of_removed_energy_rs=float((np.clip(-d, 0, None) * p).sum() * DT_H),
        bess_throughput_wear_rs=m["bess"]["wear_rs"],
        residential_programme_rs_day_eq=prog["residential"]["base"] if has_res else 0.0,
        residential_programme_range=prog["residential"] if has_res else None,
        bess_annualised_rs_day_eq=prog["bess_1"]["base"] if has_bess else 0.0,
        facility_programme_cost="NOT_COMPUTED", customer_incentives="NOT_MODELLED (transfer; zero in this model)",
        bill_changes_total_rs=bills, perspectives=persp,
        annual_npv_irr_bcr_payback="NOT_COMPUTED: one reference day; no representative-year operation; facility "
                                   "programme costs unknown",
        wording="modelled procurement-cost reduction; not profit, not market trading revenue, not realised savings")


def customer_block(ctx, inp, res, base, m):
    players = {c["player"] for c in res["comps"]}
    has_res = any(x in players for x in ("DT-01", "DT-02", "DT-03"))
    out = dict(household_bills={n: CM.household_bills(inp, res, base, t) for n, t in ctx.hh_tariffs.items()}
               if has_res else "households not participating: no bill change",
               facility_bills=CM.facility_bills(res, base, ctx.ci_rate))
    if has_res:
        n_all = sum(rr.n_homes for rr in ctx.inp.res.values())
        for v in out["household_bills"].values():
            v["unchanged"] = v["homes_with_devices"] - v["worse_off"] - v["better_off"]
            v["thresholds"] = "worse off: bill change > +0.01 Rs/day; better off: < -0.01 Rs/day; else unchanged"
            v["homes_without_flexible_devices"] = n_all - v["homes_with_devices"]
        for name, t in ctx.hh_tariffs.items():
            out["household_bills"][name]["distribution"] = bill_histogram(inp, res, base, t)
    ac = [x for x in res["comps"] if x["kind"] == "ac"]
    out["residential_comfort"] = dict(acs_dispatched=len(ac),
                                      warm_k_hours_total=float(sum(x.get("warm_k_hours", 0) for x in ac)),
                                      note="hours inside the AC's 1 K borrow band (Engine 2 comfort model)")
    out["building_comfort"] = AC.comfort(res)
    evs = [x for x in res["comps"] if x["kind"] == "ev"]
    out["ev_departure_energy_met"] = all(abs(x["p"].sum() - x["base"].sum()) * DT_H < 1e-3 for x in evs
                                         if x["sector"] == "residential")
    out["inventories"] = {f"{c['player']}:{c['name']}": dict(end=float(c["inventory"][-1]), unmanaged_end=c["base_end"])
                          for c in res["comps"] if c.get("inventory") is not None and c.get("base_end") is not None
                          and c["kind"] != "ev"}
    return out


BILL_EDGES = [-1e9, -5, -2, -1, -0.5, -0.01, 0.01, 0.5, 1, 2, 5, 1e9]


def bill_histogram(inp, res, base, tariff):
    """Counts of eligible homes by daily bill change (Rs/day). Same per-home definition as
    stage11e.commercial.household_bills (home_import x tariff rate); aggregate counts only, no per-home values."""
    hs, hb = CM.home_import(inp, res), CM.home_import(inp, base)
    d = np.concatenate([((hs[t] - hb[t]) * tariff.rate).sum(1) * DT_H for t in hs])
    flex = np.concatenate([np.isin(np.arange(inp.res[t].n_homes), [x["home"] for x in inp.res[t].devices]) for t in hs])
    dd = d[flex]
    cnt, _ = np.histogram(dd, bins=BILL_EDGES)
    lab = ["< −5", "−5 to −2", "−2 to −1", "−1 to −0.5", "−0.5 to −0.01", "unchanged (±0.01)", "0.01 to 0.5", "0.5 to 1",
           "1 to 2", "2 to 5", "> 5"]
    return dict(bins=lab, counts=[int(c) for c in cnt], unit="Rs/day per home; + = pays more", n=int(dd.size))


FACILITY_TX = {"HOS-1": "DT-H1", "IND-1": "IND-1-HT", "COM-1": "DT-C1", "WTR-1": "DT-W1", "DEP-1": "DT-T1"}


def series_block(ctx, res, base, cfg, inp=None):
    """Aggregated 15-min series for the website (site and segment level only; no DT / per-home series; the IEX price
    curve is never included)."""
    def seg_series(r):
        out = {}
        for seg, key in SECTOR_KEY.items():
            out[seg] = np.zeros(96)
        for c in r["comps"]:
            seg = next(k for k, v in SECTOR_KEY.items() if v == c["sector"])
            if c["kind"] == "battery" and c.get("charge") is not None:
                out[seg] = out[seg] + c["charge"] - c["discharge"]
            else:
                out[seg] = out[seg] + c["p"] - c["base"]
        return out
    seg = seg_series(res)
    s = dict(site_import_unmanaged_kw=base["flows"]["SS-1"], site_import_optimised_kw=res["flows"]["SS-1"],
             segment_change_kw=seg,
             pf2_kw=res["flows"]["PF-2"], pf3_kw=res["flows"]["PF-3"],
             asset_kw={a: dict(unmanaged=np.abs(base["flows"][a]), optimised=np.abs(res["flows"][a]), limit_kw=L)
                       for a, L in ctx.lims.items()},
             label="aggregate site, segment and rated-asset series (residential transformers carry 80-200 modelled "
                   "homes each); no household-level data")
    if inp is not None:
        pv = sum((np.asarray(r.pv_kw, float) for r in inp.res.values()), np.zeros(96))
        pv = pv + sum((np.asarray(a.pv_kw, float) for a in inp.assets if a.pv_kw is not None), np.zeros(96))
        bk = np.zeros(96)
        for c in res["comps"]:
            if c["kind"] == "battery" and c.get("charge") is not None:
                bk = bk + c["charge"] - c["discharge"]
        s["pv_generation_kw"] = pv
        s["bess_net_charge_kw"] = bk
        fac = {}
        for a in inp.assets:
            node = FACILITY_TX.get(a.id)
            if node is None:
                continue
            prot = sum((np.asarray(f.kw_fc, float) for f in a.fixed), np.zeros(96))
            fac[a.id] = dict(transformer=node, unmanaged=np.abs(base["flows"][node]), optimised=np.abs(res["flows"][node]),
                             protected_fixed=prot, protected_label="; ".join(f.name for f in a.fixed))
        s["facility_kw"] = fac
    if cfg["price"] in ctx.public_price:
        s["price_rs_kwh"] = ctx.prices[cfg["price"]]
    return s


def warnings(out):
    w = []
    n = out["network"]
    if n["overloaded"]:
        w.append(f"Network overload remains at {', '.join(n['overloaded'])} ({n['total_overload_kwh']:.1f} kWh).")
    if n["zero_margin"]:
        w.append(f"Zero modelled margin (>= 99.9 % loading) at {', '.join(n['zero_margin'])}.")
    e = out["energy"]
    if e["new_daytime_peak"]:
        w.append(f"New daytime site peak {e['daytime_peak_optimised_kw']:.0f} kW (unmanaged {e['daytime_peak_unmanaged_kw']:.0f} kW).")
    if e["day_peak_optimised_kw"] > e["day_peak_unmanaged_kw"] + 0.5:
        w.append(f"Whole-day SS-1 peak rises {e['day_peak_unmanaged_kw']:.0f} -> {e['day_peak_optimised_kw']:.0f} kW.")
    if e["net_daily_change_kwh"] > 0.5:
        w.append(f"Net energy rises {e['net_daily_change_kwh']:.1f} kWh (losses / AC decay): energy is shifted, not saved.")
    p = out["economics"]["perspectives"]
    if p["discom_position_upper_bound_rs_day_eq"] < 0:
        w.append("DISCOM position after bills, programme and BESS costs is negative (upper bound).")
    w.append("Normal-operation feasibility only: the optimised schedule is not checked for emergency restoration "
             "(Stage 11E finding F01).")
    if out["config"]["price"] in ("P-DAM", "P-GDAM", "P-RTM"):
        w.append("Price year 2025 replayed against a 2020 load day (non-contemporaneous).")
    return w


def public(out):
    """Result without numpy arrays (lists), suitable for JSON."""
    def conv(o):
        if isinstance(o, np.ndarray):
            return [round(float(x), 4) for x in o]
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, np.bool_):
            return bool(o)
        if isinstance(o, dict):
            return {str(k): conv(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [conv(v) for v in o]
        return o
    return conv(out)


# ================================================================================================= summaries / exports
def summary_row(out):
    e, ec, n = out["energy"], out["economics"], out["network"]
    p = ec["perspectives"]
    row = dict(run=out["config_hash"], scenario=out["config"]["name"], price=out["config"]["price"],
               objective=out["config"]["objective"])
    for s, v in out["config"]["segments"].items():
        for k, x in v.items():
            if k != "devices":
                row[f"{s}_{k}"] = x
    row.update(
        shifted_kwh=e["shifted_kwh"], afternoon_added_kwh=e["afternoon_energy_added_kwh"],
        evening_removed_kwh=e["evening_energy_removed_kwh"], net_energy_change_kwh=e["net_daily_change_kwh"],
        evening_peak_before_kw=e["evening_peak_unmanaged_kw"], evening_peak_after_kw=e["evening_peak_optimised_kw"],
        day_peak_before_kw=e["day_peak_unmanaged_kw"], day_peak_after_kw=e["day_peak_optimised_kw"],
        new_daytime_peak=e["new_daytime_peak"],
        procurement_before_rs=ec["procurement_cost_unmanaged_rs"], procurement_after_rs=ec["procurement_cost_optimised_rs"],
        modelled_procurement_cost_reduction_rs=ec["modelled_procurement_cost_reduction_rs"],
        bess_wear_rs=ec["bess_throughput_wear_rs"], operating_benefit_net_of_wear_rs=p["operating_benefit_net_of_wear_rs"],
        residential_programme_rs_day_eq=ec["residential_programme_rs_day_eq"],
        bess_annualised_rs_day_eq=ec["bess_annualised_rs_day_eq"], facility_programme_cost="NOT_COMPUTED",
        society_upper_bound_rs_day_eq=p["society_resource_upper_bound_rs_day_eq"],
        discom_upper_bound_rs_day_eq=p["discom_position_upper_bound_rs_day_eq"],
        overload_kwh=n["total_overload_kwh"], overloaded_assets=";".join(n["overloaded"]),
        zero_margin_assets=";".join(n["zero_margin"]), co2_change_kg=out["emissions"]["tco2_change"] * 1000)
    hb = out["customers"]["household_bills"]
    if isinstance(hb, dict):
        row.update(homes_worse_off_tod=hb["ASSUMED_base"]["worse_off"], homes_better_off_tod=hb["ASSUMED_base"]["better_off"])
    for s, v in out["segments"].items():
        row[f"{s}_shifted_kwh"] = v["shifted_kwh"]
    return row


def intervals_csv(out):
    s = out["series"]
    head = ["block", "time", "site_import_unmanaged_kw", "site_import_optimised_kw"] + \
        [f"{k}_change_kw" for k in s["segment_change_kw"]]
    lines = [",".join(head)]
    for b in range(96):
        vals = [b, f"{b // 4:02d}:{b % 4 * 15:02d}", s["site_import_unmanaged_kw"][b], s["site_import_optimised_kw"][b]] + \
            [s["segment_change_kw"][k][b] for k in s["segment_change_kw"]]
        lines.append(",".join(str(round(v, 4)) if isinstance(v, float) else str(v) for v in vals))
    return "\n".join(lines) + "\n"


def rows_csv(rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    lines = [",".join(keys)]
    for r in rows:
        lines.append(",".join(f'"{r.get(k, "")}"' if isinstance(r.get(k), str) else
                              (str(round(r[k], 4)) if isinstance(r.get(k), float) else str(r.get(k, ""))) for k in keys))
    return "\n".join(lines) + "\n"


def report_md(out):
    e, ec, n, p = out["energy"], out["economics"], out["network"], out["economics"]["perspectives"]
    f = lambda x, d=0: f"{x:,.{d}f}"
    L = [f"# SuryaSetu full-site scenario: {out['config']['name']}", "",
         f"Run `{out['config_hash']}` · price {out['config']['price']} · objective: {out['objective_text']}", "",
         f"_{STATUS}. Simulation on a REPRESENTATIVE SYNTHETIC network (not TPDDL); not deployment or realised savings._", "",
         "## Participation (scenario assumptions)", ""]
    for s, v in out["config"]["segments"].items():
        L.append(f"- **{s}**: " + ", ".join(f"{k} {x}" for k, x in v.items()))
    L += ["", "## Energy", "",
          f"- Shifted {f(e['shifted_kwh'])} kWh; afternoon (09-17) added {f(e['afternoon_energy_added_kwh'])} kWh; "
          f"evening (18-23) removed {f(e['evening_energy_removed_kwh'])} kWh; net {f(e['net_daily_change_kwh'], 1)} kWh "
          f"({e['label']}).",
          f"- Evening peak {f(e['evening_peak_unmanaged_kw'])} → {f(e['evening_peak_optimised_kw'])} kW; whole-day SS-1 peak "
          f"{f(e['day_peak_unmanaged_kw'])} → {f(e['day_peak_optimised_kw'])} kW; daytime peak "
          f"{f(e['daytime_peak_unmanaged_kw'])} → {f(e['daytime_peak_optimised_kw'])} kW.", "",
          "## Segments", "", "| Segment | Shifted kWh | Afternoon added | Evening removed | Net kWh | Procurement reduction ₹ |",
          "|---|---:|---:|---:|---:|---:|"]
    for s, v in out["segments"].items():
        L.append(f"| {s} | {f(v['shifted_kwh'], 1)} | {f(v['afternoon_added_kwh'], 1)} | {f(v['evening_removed_kwh'], 1)} | "
                 f"{f(v['net_change_kwh'], 1)} | {f(v['procurement_reduction_rs'])} |")
    L += ["", "## Cost bridge (₹/day; annualised costs as daily equivalents)", "",
          f"- Procurement {f(ec['procurement_cost_unmanaged_rs'])} → {f(ec['procurement_cost_optimised_rs'])}: modelled "
          f"procurement-cost reduction {f(ec['modelled_procurement_cost_reduction_rs'])}",
          f"- BESS throughput wear {f(ec['bess_throughput_wear_rs'])} → operating benefit {f(p['operating_benefit_net_of_wear_rs'])}",
          f"- Residential programme {f(ec['residential_programme_rs_day_eq'])}; BESS annualised {f(ec['bess_annualised_rs_day_eq'])}; "
          "facility programme NOT_COMPUTED",
          f"- Society resource view (upper bound) {f(p['society_resource_upper_bound_rs_day_eq'])}; DISCOM view after bill "
          f"changes {f(ec['bill_changes_total_rs'])} (upper bound) {f(p['discom_position_upper_bound_rs_day_eq'])}",
          "- None of these is profit, trading revenue or a realised saving.", "", "## Network", "",
          f"Overloads: {', '.join(n['overloaded']) or 'none'} ({f(n['total_overload_kwh'], 1)} kWh); zero-margin: "
          f"{', '.join(n['zero_margin']) or 'none'}.", "", "## Warnings", ""] + [f"- {w}" for w in out["warnings"]]
    return "\n".join(L) + "\n"


# ================================================================================================= investment strategies
STRATEGY_TEXT = {
    "REF": "Reference: unmanaged (no flexibility, no BESS dispatch)",
    "A": "Demand flexibility alone (your segment settings, BESS unavailable)",
    "B": "BESS alone (no demand flexibility)",
    "C": "Demand flexibility + BESS",
    "D": "Network reinforcement"}


def strategy_configs(cfg):
    """The same network, day, price, objective and PV for every strategy; only who may move changes."""
    cfg = validate(cfg)
    bess = cfg["segments"]["bess"]["availability_pct"] or 100
    zero = copy.deepcopy(PRESETS["unmanaged"]["segments"])
    zero["pv"] = copy.deepcopy(cfg["segments"]["pv"])

    def mk(code, segs):
        return dict(name=f"{code} · {STRATEGY_TEXT[code]}", price=cfg["price"], objective=cfg["objective"],
                    note=f"strategy {code} derived from '{cfg['name']}'", segments=segs)
    a = copy.deepcopy(cfg["segments"]); a["bess"]["availability_pct"] = 0
    b = copy.deepcopy(zero); b["bess"]["availability_pct"] = bess
    c = copy.deepcopy(cfg["segments"]); c["bess"]["availability_pct"] = bess
    return {"REF": mk("REF", copy.deepcopy(zero)), "A": mk("A", a), "B": mk("B", b), "C": mk("C", c)}


REINFORCEMENT = dict(code="D", name=STRATEGY_TEXT["D"], status="NOT_COMPUTED",
                     reason="No reinforcement cost, rating-upgrade options or asset-life inputs exist in this model; "
                            "a reinforcement alternative cannot be compared on the same basis.")
