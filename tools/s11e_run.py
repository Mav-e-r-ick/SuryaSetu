"""
Stage 11E Phases H-O: individual, sector, pairwise, group and complete-city optimisation; strategy comparison S0-S8;
coordination value (Shapley); congestion scenario; bounded sensitivity; price-only replay; reliability checks;
commercial results; conditional national scaling. Writes results/stage11e/ (internal/ gitignored).

    python tools/s11e_run.py            # full run (~15-25 min)
    python tools/s11e_run.py --quick    # fewer Shapley / replay / Pareto points (tests)
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from suryasetu import city_opt as CO                                         # noqa: E402
from suryasetu import sectors as S                                           # noqa: E402
from suryasetu.econ import bess as BS                                        # noqa: E402
from suryasetu.econ import tariffs as TF                                     # noqa: E402
from suryasetu.econ.params import ParamSet                                   # noqa: E402
from suryasetu.experiments.renewable_flexibility import market_data as MD   # noqa: E402
from suryasetu.experiments.renewable_flexibility import scaling as SCL      # noqa: E402
from suryasetu.experiments.stage11e import DT_H, LABEL, STATUS_FINAL, STATUS_PROVISIONAL  # noqa: E402
from suryasetu.experiments.stage11e import accounting as AC                 # noqa: E402
from suryasetu.experiments.stage11e import cityopt as CX                    # noqa: E402
from suryasetu.experiments.stage11e import commercial as CM                 # noqa: E402
from suryasetu.experiments.stage11e import inputs as IN                     # noqa: E402
from suryasetu.experiments.stage11e import network as NW                    # noqa: E402
from suryasetu.experiments.stage11e import schema as SC                     # noqa: E402

OUT = ROOT / "results" / "stage11e"
INT = OUT / "internal"
REVIEWED = OUT                 # results/stage11e is the independently reviewed output (b0ef67c): never overwritten
REF = "2025-06-20"
SECTORS = dict(residential=("DT-01", "DT-02", "DT-03"), industrial=("IND-1",), commercial=("COM-1",),
               institutional=("HOS-1",), municipal=("WTR-1",), transport=("DEP-1",), bess=("BESS-1",))
CUSTOMER = ("residential", "industrial", "commercial", "institutional", "municipal", "transport")


def players_of(*secs):
    return tuple(p for s in secs for p in SECTORS[s])


class Ctx:
    pass


def setup(quick=False):
    c = Ctx()
    c.quick = quick
    c.t0 = time.time()
    c.inp = IN.build()
    c.lims = NW.limits_kw(c.inp.net)
    M, c.iex_sha = MD.load_markets()
    c.P = ParamSet.load()
    c.prices = {"P-DAM": M["DAM"].day(REF), "P-GDAM": M["GDAM"].day(REF), "P-RTM": M["RTM"].day(REF),
                "P-TOD": TF.p_tod(c.P).price, "P-FLAT": TF.p_flat(c.P).price}
    c.price_meta = {
        "P-DAM": "IEX DAM 2025-06-20 (REAL, INTERNAL ONLY; non-contemporaneous with the 2020 load) - primary basis",
        "P-GDAM": "IEX G-DAM 2025-06-20: GREEN_MARKET_PRICE_REFERENCE - NOT TOTAL_DISCOM_PROCUREMENT_COST",
        "P-RTM": "IEX RTM 2025-06-20 (REAL, INTERNAL ONLY) - sensitivity",
        "P-TOD": "Stage 11D P-TOD: ASSUMED wholesale ToD shape, mean 4.25 INR/kWh (public)",
        "P-FLAT": "Stage 11D P-FLAT 4.25 INR/kWh (CERC MMC FY2024-25 IEX DAM mean; public)"}
    c.dam_all = M["DAM"].price
    c.internal_curves = [c.prices[k] for k in ("P-DAM", "P-GDAM", "P-RTM")]
    c.wear = BS.capex_inr(c.P, 1.0)[1] / (c.P.get("P_BESS_CYCLES") * 0.8)
    c.base = CX.CityProblem(c.inp, []).solve("unmanaged")[0]
    tar = TF.household_cases(c.P)
    c.hh_tariffs = {k: tar[k] for k in ("ASSUMED_base", "TPDDL_DOM_base")}
    c.ci_rate = CO.tariff_vector(c.inp.net.city.tariff)
    c.cases = {}
    c.checks = []
    c.hashes = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest()
                for f in ("cities/reference_city.json", "cities/reference_city_reliability.json",
                          "feeders/s4b_head_tight.json")}
    c.hashes["iex_csv"] = c.iex_sha
    return c


def run(c, cid, players, objective, price="P-DAM", peak_asset=None, peak_cap=None, limits=None, inp=None, keep=False):
    inp = inp or c.inp
    lims = limits or (c.lims if inp is c.inp else NW.limits_kw(inp.net))
    base = c.base if inp is c.inp else CX.CityProblem(inp, []).solve("unmanaged")[0]
    pr = c.prices[price]
    t = time.time()
    if objective == "unmanaged":
        res, info = base, dict(objective="unmanaged", min_violation_kwh=None, solve_s=0.0)
    else:
        res, info = CX.CityProblem(inp, players, limits=lims, wear_rs_kwh=c.wear).solve(
            objective, price=pr, peak_cap=peak_cap, peak_asset=peak_asset)
    chk = AC.verify(res, inp, lims)
    m = AC.metrics(res, base, inp, pr, lims, c.wear)
    m["comfort"] = AC.comfort(res)
    ac = [x for x in res["comps"] if x["kind"] == "ac"]
    m["residential_comfort"] = dict(ac_scheduled=len(ac), warm_k_hours=float(sum(x.get("warm_k_hours", 0) for x in ac)),
                                    max_comfort_debt_kwh=float(max([x.get("comfort_debt_kwh_max", 0) for x in ac] or [0])))
    evs = [x for x in res["comps"] if x["kind"] == "ev" and x["sector"] == "residential"]
    m["residential_ev"] = dict(ev_scheduled=len(evs), all_energy_delivered=all(
        abs(x["p"].sum() - x["base"].sum()) * DT_H < 1e-3 for x in evs))
    rec = dict(case_id=cid, players=sorted(players), objective=objective, price=price, peak_asset=peak_asset,
               peak_cap=peak_cap, info={k: v for k, v in info.items() if k != "players"}, metrics=m,
               checks_passed=len(chk), runtime_s=time.time() - t)
    c.cases[cid] = rec
    c.checks.append(dict(case=cid, n=len(chk), ok=True))
    if keep:
        rec["_res"] = res
    return rec


def combine(c, recs, cid, price="P-DAM", inp=None):
    """Independent aggregate: every group's separately optimised schedule applied together (leaves are disjoint)."""
    inp = inp or c.inp
    base = c.base if inp is c.inp else CX.CityProblem(inp, []).solve("unmanaged")[0]
    lims = c.lims if inp is c.inp else NW.limits_kw(inp.net)
    leaf = {k: v.copy() for k, v in base["leaf"].items()}
    comps = []
    for r in recs:
        res = r["_res"]
        own = {x["leaf"] for x in res["comps"]}
        for lf in own:
            leaf[lf] = res["leaf"][lf].copy()
        comps += res["comps"]
    res = dict(leaf=leaf, flows=NW.aggregate(inp.net, leaf), comps=comps)
    pr = c.prices[price]
    chk = AC.verify(res, inp, lims)
    m = AC.metrics(res, base, inp, pr, lims, c.wear)
    m["comfort"] = AC.comfort(res)
    c.checks.append(dict(case=cid, n=len(chk), ok=True))
    rec = dict(case_id=cid, players=sorted({p for r in recs for p in r["players"]}), objective="independent sum",
               price=price, metrics=m, checks_passed=len(chk), components_from=[r["case_id"] for r in recs])
    c.cases[cid] = rec
    rec["_res"] = res
    return rec


def val(r):
    return r["metrics"]["net_procurement_benefit_after_wear_rs"]


# ================================================================================================= phases
def phase_h(c):
    """Individual component optimisation."""
    H = {}
    objs = [("price_only", "cost"), ("peak_only", "peak"), ("renewable_price", "cost_pv"), ("joint_price_peak",
                                                                                             "peak_cost")]
    res_units = {"DT-01": ("DT-01",), "DT-02": ("DT-02",), "DT-03": ("DT-03",), "aggregate_408": SECTORS["residential"]}
    peak_of = {"DT-01": "DT-01", "DT-02": "DT-02", "DT-03": "DT-03", "aggregate_408": "FDR-01"}
    from suryasetu.city_adapter import ResidentialFeederAdapter
    from suryasetu import realdt as R
    ad = ResidentialFeederAdapter(c.inp.net.city.residential["feeder"], R.load_real(verbose=False))
    rule = ad.run(c.inp.date, "static_guarded")
    for u, pl in res_units.items():
        rows = {"unmanaged": run(c, f"H1-{u}-unmanaged", pl, "unmanaged")}
        rows["existing_local_rules"] = rule_case(c, f"H1-{u}-existing_rules", rule, pl)
        for name, ob in objs:
            rows[name] = run(c, f"H1-{u}-{name}", pl, ob, peak_asset=peak_of[u], keep=(name == "price_only"))
        H[f"residential/{u}"] = rows
    fac = {"industrial": ("IND-1", "IND-1-HT"), "commercial": ("COM-1", "DT-C1"), "institutional": ("HOS-1", "DT-H1"),
           "municipal": ("WTR-1", "DT-W1")}
    for sec, (a, tx) in fac.items():
        rows = {"unmanaged": run(c, f"H-{sec}-unmanaged", (a,), "unmanaged"),
                "existing_local_rules": fac_rule_case(c, f"H-{sec}-existing_rules", a, "static"),
                "own_bill_tariff": fac_rule_case(c, f"H-{sec}-own_bill_tariff", a, "tariff")}
        for name, ob in objs:
            rows[name] = run(c, f"H-{sec}-{name}", (a,), ob, peak_asset=tx, keep=(name == "price_only"))
        H[sec] = rows
    rows = {"unmanaged": run(c, "H6-transport-unmanaged", ("DEP-1",), "unmanaged"),
            "existing_local_rules": fac_rule_case(c, "H6-transport-existing_rules", "DEP-1", "static"),
            "valley_charging": run(c, "H6-transport-valley", ("DEP-1",), "peak", peak_asset="SS-1"),
            "solar_hour_charging": run(c, "H6-transport-solar_hour", ("DEP-1",), "cost_pv"),
            "price_aware": run(c, "H6-transport-price_aware", ("DEP-1",), "cost", keep=True),
            "peak_constrained_smart": run(c, "H6-transport-peak_constrained", ("DEP-1",), "peak_cost",
                                          peak_asset="DT-T1")}
    H["transport"] = rows
    rows = {"unmanaged_idle": run(c, "H8-bess-unmanaged", ("BESS-1",), "unmanaged"),
            "peak_shaving": run(c, "H8-bess-peak_shaving", ("BESS-1",), "peak", peak_asset="SS-1"),
            "price_arbitrage": run(c, "H8-bess-arbitrage", ("BESS-1",), "cost", keep=True),
            "renewable_surplus": run(c, "H8-bess-renewable_surplus", ("BESS-1",), "cost_pv"),
            "joint_price_peak": run(c, "H8-bess-joint", ("BESS-1",), "peak_cost", peak_asset="SS-1")}
    H["bess"] = rows
    H["pv"] = dict(note="PV is not controllable: generation identical in every case; utilisation = share of PV absorbed "
                        "at its own bus", unmanaged=c.base and AC.metrics(c.base, c.base, c.inp, c.prices["P-DAM"],
                                                                           c.lims)["pv"])
    return H


def rule_case(c, cid, rule, players):
    """Engine 2 'static_guarded' (existing local rules; REALISED Engine 2 execution) applied to the chosen DTs."""
    leaf = {k: v.copy() for k, v in c.base["leaf"].items()}
    nets = rule.tx_net()
    for t in players:
        leaf[f"{t}-HOMES"] = nets[t] + c.inp.res[t].pv_kw
    res = dict(leaf=leaf, flows=NW.aggregate(c.inp.net, leaf), comps=[])
    m = AC.metrics(res, c.base, c.inp, c.prices["P-DAM"], c.lims, c.wear)
    dec = AC.decompose(sum(leaf[f"{t}-HOMES"] for t in players), sum(c.base["leaf"][f"{t}-HOMES"] for t in players))
    m["sector_energy"] = {"residential": dict(dec, procurement_benefit_rs=float(
        ((sum(c.base["leaf"][f"{t}-HOMES"] for t in players) - sum(leaf[f"{t}-HOMES"] for t in players))
         * c.prices["P-DAM"]).sum() * DT_H))}
    rec = dict(case_id=cid, players=list(players), objective="Engine 2 static_guarded (existing rule, realised)",
               price="P-DAM", metrics=m, note="Engine 2 receding-horizon execution of its own rule; not the city LP")
    c.cases[cid] = rec
    return rec


def fac_rule_case(c, cid, aid, mode):
    a = c.inp.asset(aid)
    plans, info = CO.plan([a], mode, c.inp.net.city.tariff)
    leaf = {k: v.copy() for k, v in c.base["leaf"].items()}
    comps = []
    for s in a.stores:
        lf = IN.component_leaf(a, s.name, s.kind)
        base_p = S.default_schedule(s, realised=False)[0]
        p = np.asarray(plans[a.id][s.name], float)
        leaf[lf] = leaf[lf] - base_p + p
        comps.append(dict(player=aid, sector=CX.SECTOR_OF[aid], leaf=lf, name=s.name, kind=s.kind, p=p, base=base_p,
                          store=s, inventory=None if s.kind == "battery" else np.zeros(1)))
    res = dict(leaf=leaf, flows=NW.aggregate(c.inp.net, leaf), comps=[x for x in comps if x["kind"] != "battery"])
    m = AC.metrics(res, c.base, c.inp, c.prices["P-DAM"], c.lims, c.wear)
    rec = dict(case_id=cid, players=[aid], objective=f"city_opt '{mode}' (existing City PoC mode)", price="P-DAM",
               metrics=m, note=dict(static="fixed peak-window rule (18-22 h), network-blind",
                                    tariff="own bill under the ASSUMED C&I ToD tariff, network-blind")[mode],
               rule_relaxed=info.get("rule_relaxed"))
    c.cases[cid] = rec
    return rec


def phase_i(c):
    sec = {s: run(c, f"I1-{s}", players_of(s), "cost", keep=True) for s in SECTORS}
    pairs = {"residential+industrial": ("residential", "industrial"), "residential+commercial": ("residential", "commercial"),
             "residential+hospital": ("residential", "institutional"), "residential+municipal": ("residential", "municipal"),
             "residential+transport": ("residential", "transport"), "industrial+commercial": ("industrial", "commercial"),
             "industrial+municipal": ("industrial", "municipal"), "industrial+bess": ("industrial", "bess"),
             "commercial+bess": ("commercial", "bess"), "transport+bess": ("transport", "bess")}
    pv_pairs = {"pv+residential": ("residential",), "pv+industrial": ("industrial",), "pv+ev_depot": ("transport",),
                "pv+bess": ("bess",)}
    P2 = {}
    for name, ss in pairs.items():
        r = run(c, f"I2-{name}", players_of(*ss), "cost", keep=True)
        P2[name] = coordination(c, r, [sec[s] for s in ss], name)
    for name, ss in pv_pairs.items():
        r = run(c, f"I2-{name}", players_of(*ss), "cost_pv")
        P2[name] = dict(case=r["case_id"], value=val(r), pv_util=r["metrics"]["pv"]["local_utilisation"],
                        pv_util_cost_only=sec[ss[0]]["metrics"]["pv"]["local_utilisation"],
                        value_cost_only=val(sec[ss[0]]),
                        note="renewable-aware: minimise PV export at <= 0.1 % above the price-optimal cost")
    groups = {"A_residential+commercial": (("residential", "commercial"), "cost"),
              "B_residential+transport": (("residential", "transport"), "cost"),
              "C_industrial+municipal": (("industrial", "municipal"), "cost"),
              "D_industry+commercial+residential": (("industrial", "commercial", "residential"), "cost"),
              "E_renewable+flexible_loads": (("residential", "industrial", "commercial", "municipal", "transport"),
                                             "cost_pv"),
              "F_renewable+bess+flexible_loads": (("residential", "industrial", "commercial", "municipal", "transport",
                                                   "bess"), "cost_pv"),
              "G_critical_service_aware_city": (tuple(SECTORS), "cost")}
    G = {}
    sec_pv = {}
    for name, (ss, ob) in groups.items():
        r = run(c, f"I3-{name}", players_of(*ss), ob, keep=True)
        if ob == "cost_pv":                  # same objective on both sides of the coordination comparison
            for s_ in ss:
                if s_ not in sec_pv:
                    sec_pv[s_] = run(c, f"I1pv-{s_}", players_of(s_), "cost_pv", keep=True)
            parts = [sec_pv[s_] for s_ in ss]
        else:
            parts = [sec[s_] for s_ in ss]
        G[name] = coordination(c, r, parts, name)
        G[name]["objective"] = ob
    return sec, P2, G


def coordination(c, joint, parts, name):
    ind = combine(c, parts, f"IND-{name}")
    vj, vi = val(joint), sum(val(p) for p in parts)
    return dict(joint_case=joint["case_id"], independent_case=ind["case_id"], integrated_value_rs=vj,
                independent_sum_rs=vi, coordination_value_rs=vj - vi,
                independent_combined_actual_rs=val(ind),
                independent_combined_overloads=ind["metrics"]["overloaded_assets"],
                independent_combined_overload_kwh=ind["metrics"]["overload_kwh_total"],
                joint_overloads=joint["metrics"]["overloaded_assets"],
                joint_ss1_peak_kw=joint["metrics"]["network"]["SS-1"]["peak_kw"],
                independent_ss1_peak_kw=ind["metrics"]["network"]["SS-1"]["peak_kw"],
                new_peaks_joint=[k for k, v in joint["metrics"]["network"].items() if v["new_peak_above_unmanaged"]],
                new_peaks_independent=[k for k, v in ind["metrics"]["network"].items() if v["new_peak_above_unmanaged"]])


def shapley(c, players=tuple(SECTORS)):
    vals = {}
    for k in range(len(players) + 1):
        for comb in itertools.combinations(players, k):
            if k == 0:
                vals[comb] = 0.0
                continue
            r = run(c, "SH-" + "+".join(comb), players_of(*comb), "cost")
            vals[comb] = val(r)
            c.cases.pop(r["case_id"])                     # values kept in the Shapley table only
    n = len(players)
    phi = {}
    for p in players:
        tot = 0.0
        for comb, v in vals.items():
            if p in comb:
                continue
            w = math.factorial(len(comb)) * math.factorial(n - len(comb) - 1) / math.factorial(n)
            with_p = tuple(x for x in players if x in comb or x == p)
            tot += w * (vals[with_p] - v)
        phi[p] = tot
    full = vals[tuple(players)]
    return dict(method="exact Shapley value over the 7 groups (2^7 = 128 coalition LPs, cost objective, P-DAM; "
                       "groups not in a coalition keep today's control)", value_of_full_city_rs=full,
                shapley_rs=phi, efficiency_residual=sum(phi.values()) - full,
                standalone_rs={p: vals[(p,)] for p in players},
                coalitions={"+".join(k) if k else "none": v for k, v in vals.items()})


def strategies(c, price, inp=None, tag=""):
    rs = {}
    rs["S0"] = run(c, f"S0{tag}-{price}", (), "unmanaged", price=price, inp=inp)
    parts = [run(c, f"S1p{tag}-{price}-{s}", players_of(s), "cost", price=price, inp=inp, keep=True) for s in SECTORS]
    rs["S1"] = combine(c, parts, f"S1{tag}-{price}", price=price, inp=inp)
    rs["S2"] = run(c, f"S2{tag}-{price}", players_of("residential"), "cost", price=price, inp=inp, keep=True)
    rs["S3"] = run(c, f"S3{tag}-{price}", players_of("industrial", "commercial", "institutional", "municipal",
                                                     "transport"), "cost", price=price, inp=inp, keep=True)
    rs["S4"] = run(c, f"S4{tag}-{price}", players_of(*CUSTOMER), "cost", price=price, inp=inp, keep=True)
    rs["S5"] = run(c, f"S5{tag}-{price}", players_of("residential", "industrial", "commercial", "municipal",
                                                     "transport", "bess"), "cost", price=price, inp=inp, keep=True)
    rs["S6"] = run(c, f"S6{tag}-{price}", CX.PLAYERS, "cost", price=price, inp=inp, keep=True)
    rs["S7"] = run(c, f"S7{tag}-{price}", CX.PLAYERS, "cost_pv", price=price, inp=inp)
    pk0 = rs["S0"]["metrics"]["network"]["SS-1"]["peak_kw"]
    rs["S8"] = run(c, f"S8{tag}-{price}", CX.PLAYERS, "cost_peakcap", price=price, peak_asset="SS-1", peak_cap=pk0,
                   inp=inp, keep=True)
    return rs


def pareto(c, n=8):
    lo = run(c, "PARETO-minpeak", CX.PLAYERS, "peak_cost", peak_asset="SS-1")
    hi = c.cases["S6-P-DAM"]
    a, b = lo["metrics"]["network"]["SS-1"]["peak_kw"], hi["metrics"]["network"]["SS-1"]["peak_kw"]
    pts = []
    for i, cap in enumerate(np.linspace(a + 0.5, b, n)):
        r = run(c, f"PARETO-{i}", CX.PLAYERS, "cost_peakcap", peak_asset="SS-1", peak_cap=float(cap))
        pts.append(dict(cap_kw=float(cap), ss1_peak_kw=r["metrics"]["network"]["SS-1"]["peak_kw"], value_rs=val(r),
                        net_kwh=r["metrics"]["city_energy"]["net_change_kwh"]))
    return dict(min_peak_kw=a, min_peak_value_rs=val(lo), cost_optimal_peak_kw=b, cost_optimal_value_rs=val(hi),
                points=pts, method="epsilon-constraint: minimise cost subject to SS-1 peak <= cap")


def replay(c, schedule_case="S6-P-DAM", n_reopt=8):
    """Price-only replay of the fixed S6 schedule over May-Jul DAM days, and re-optimised replay on a sample."""
    r = c.cases[schedule_case]["_res"]
    ss, b = r["flows"]["SS-1"], c.base["flows"]["SS-1"]
    df = c.dam_all
    days = df[df.index.month.isin([5, 6, 7])]
    pv = [float(((b - ss) * row.to_numpy(float)).sum() * DT_H) for _, row in days.iterrows()]
    wear = c.cases[schedule_case]["metrics"]["bess"]["wear_rs"]
    pv = np.asarray(pv) - wear
    sample = days.index[:: max(1, len(days) // n_reopt)][:n_reopt]
    ro = []
    for d in sample:
        key = f"P-DAM-{d.date()}"
        c.prices[key] = days.loc[d].to_numpy(float)
        c.internal_curves.append(c.prices[key])
        x = run(c, f"REOPT-{d.date()}", CX.PLAYERS, "cost", price=key)
        fixed = float(((b - ss) * c.prices[key]).sum() * DT_H) - wear
        ro.append(dict(date=str(d.date()), reoptimised_rs=val(x), fixed_schedule_rs=fixed))
        c.cases.pop(x["case_id"])
    return dict(price_only_replay=dict(kind="PRICE-ONLY REPLAY (schedule optimised for 2025-06-20 DAM, fixed)",
                                       n_days=len(pv), mean=float(pv.mean()), median=float(np.median(pv)),
                                       p10=float(np.percentile(pv, 10)), p90=float(np.percentile(pv, 90)),
                                       min=float(pv.min()), share_negative=float((pv < 0).mean())),
                reoptimised_sample=dict(kind="RE-OPTIMISED OPERATING-DAY REPLAY (same 2020 load, each day's DAM)",
                                        days=ro, mean_reoptimised=float(np.mean([x["reoptimised_rs"] for x in ro])),
                                        mean_fixed=float(np.mean([x["fixed_schedule_rs"] for x in ro]))),
                multi_day_simulation="NOT_COMPUTED (no representative-year city simulation; brief Phase R)")


def sensitivity(c):
    out = {}
    for case in ("low", "high"):
        pf = {"low": 0.8, "high": 0.95}[case]
        L = {k: (v if c.inp.net.assets[k].sector == "residential" else c.inp.net.assets[k].rated_capacity_kva * pf)
             for k, v in c.lims.items()}
        r = run(c, f"SENS-pf-{case}", CX.PLAYERS, "cost", limits=L)
        out[f"power_factor_{pf}"] = dict(value_rs=val(r), overloads=r["metrics"]["overloaded_assets"],
                                         ss1_peak=r["metrics"]["network"]["SS-1"]["peak_kw"])
    inp_lo = IN.build(ind_tx_case="low")
    r = run(c, "SENS-ind_tx_low", CX.PLAYERS, "cost", inp=inp_lo)
    out["ind1_tx_1000kva"] = dict(value_rs=val(r), ind1_tx1_loading_pct=r["metrics"]["network"]["IND-1-TX1"]
                                  ["loading_proxy_pct"], overloads=r["metrics"]["overloaded_assets"])
    for p in ("P-GDAM", "P-RTM", "P-TOD", "P-FLAT"):
        r = run(c, f"SENS-{p}", CX.PLAYERS, "cost", price=p)
        out[p] = dict(value_rs=val(r), net_kwh=r["metrics"]["city_energy"]["net_change_kwh"],
                      ss1_peak=r["metrics"]["network"]["SS-1"]["peak_kw"])
    for yr in (2024, 2023):
        key = f"P-DAM-{yr}"
        c.prices[key] = c.dam_all.loc[f"{yr}-06-20"].to_numpy(float)
        c.internal_curves.append(c.prices[key])
        r = run(c, f"SENS-{key}", CX.PLAYERS, "cost", price=key)
        out[key] = dict(value_rs=val(r))
    return out


def reliability(c):
    net = c.inp.net
    out = dict(outage_scope={}, tie_transfer={})
    for t in net.of_type(*NW.TRANSFORMER_TYPES) + ["PF-1", "PF-2", "PF-3", "FDR-01", "IND-1-HT"]:
        off = net.de_energised_by(t)
        out["outage_scope"][t] = dict(
            transformers=sorted(x for x in off if net.assets[x].asset_type in NW.TRANSFORMER_TYPES),
            facilities=sorted({net.assets[x].facility for x in off if net.assets[x].facility}),
            households=int(sum(net.residential_counts.get(x, 0) for x in off)))
    for case in ("S0-P-DAM", "S6-P-DAM", "S8-P-DAM"):
        F = c.cases[case].get("_res", c.base if case.startswith("S0") else None)
        if F is None:
            continue
        flows = F["flows"]
        out["tie_transfer"][case] = {
            "DT-H1 only (hospital first)": net.tie_transfer("TIE-12", "PF-2", ["DT-H1"], flows, c.lims),
            "DT-H1 + DT-T1": net.tie_transfer("TIE-12", "PF-2", ["DT-H1", "DT-T1"], flows, c.lims)}
    out["note"] = ("topology-level checks only: no relay operation, short-circuit, protection coordination or utility "
                   "restoration validation. Stage 11B reliability results are unchanged and not re-run.")
    return out


def national(c, S6):
    res = S6["metrics"]["sector_energy"]["residential"]
    per_dt_kw = max(0.0, S6["metrics"]["network"]["FDR-01"]["evening_base_peak_kw"] -
                    S6["metrics"]["network"]["FDR-01"]["evening_peak_kw"]) / 3
    spread = res["procurement_benefit_rs"] / res["shifted_kwh"] if res["shifted_kwh"] > 0 else 0.0
    return dict(
        modelled_city_value_rs_day=val(S6),
        residential_component=dict(per_dt_evening_kw=per_dt_kw, per_dt_shifted_kwh_day=res["shifted_kwh"] / 3,
                                   value_per_kwh_shifted=spread),
        conditional_100k_dt={k: SCL.national(per_dt_kw, res["shifted_kwh"] / 3, max(spread, 0.0), case=k,
                                             net_energy_kwh_day=res["net_change_kwh"] / 3) for k in ("low", "base", "high")},
        not_representative="the synthetic city is industry-weighted (~14 % domestic energy vs Delhi ~56 %); only "
                           "the residential component is scaled, per DT, with ASSUMED derating; facility value is "
                           "not scaled; PPT 4.5 GW / 3.3 TWh remain historical hypotheses",
        programme_cost="see commercial_results")


def commercial(c, keys=("S0-P-DAM", "S2-P-DAM", "S3-P-DAM", "S4-P-DAM", "S5-P-DAM", "S6-P-DAM", "S8-P-DAM")):
    prog = CM.programme_daily(c.P, c.inp)
    out = dict(programme_daily_equivalent_rs=prog, cases={})
    for k in keys:
        r = c.cases[k]
        res = r.get("_res")
        if res is None:
            res = CX.CityProblem(c.inp, r["players"], wear_rs_kwh=c.wear).solve(
                r["objective"], price=c.prices[r["price"]], peak_cap=r.get("peak_cap"),
                peak_asset=r.get("peak_asset"))[0] if r["objective"] != "unmanaged" else c.base
        hb = {n: CM.household_bills(c.inp, res, c.base, t) for n, t in c.hh_tariffs.items()}
        fb = CM.facility_bills(res, c.base, c.ci_rate)
        bills = hb["ASSUMED_base"]["total_change_rs"] + sum(v["change_rs"] for v in fb.values())
        m = r["metrics"]
        led = CM.ledgers(m["procurement_benefit_rs"], bills, 0.0, m["bess"]["wear_rs"])
        has_res = any(p in r["players"] for p in SECTORS["residential"])
        has_bess = "BESS-1" in r["players"]
        prog_day = (prog["residential"]["base"] if has_res else 0.0) + (prog["bess_1"]["base"] if has_bess else 0.0)
        out["cases"][k] = dict(procurement_cost_rs=m["procurement_cost_rs"],
                               procurement_benefit_rs=m["procurement_benefit_rs"], battery_wear_rs=m["bess"]["wear_rs"],
                               household_bill_distribution=hb, facility_bills=fb, ledgers=led,
                               programme_and_bess_daily_equivalent_rs=prog_day,
                               perspectives=CM.perspectives(
                                   m["procurement_benefit_rs"], m["bess"]["wear_rs"], bills,
                                   prog["residential"]["base"] if has_res else 0.0,
                                   prog["bess_1"]["base"] if has_bess else 0.0),
                               # review F06: wear is not deducted again when the annualised BESS cost is charged
                               net_commercial_benefit_day_equivalent_rs=m["procurement_benefit_rs"] - prog_day,
                               facility_programme_cost="NOT_COMPUTED",
                               npv_bcr_payback_annual="NOT_COMPUTED: one reference day, no representative-year "
                                                      "operation, facility programme costs unknown",
                               emissions_tco2_change=m["emissions_tco2_change"],
                               net_energy_kwh=m["city_energy"]["net_change_kwh"])
    return out


# ================================================================================================= output
TIMING_KEYS = ("runtime_s", "solve_s")      # wall-clock timings: internal only (keep public outputs reproducible)


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if not str(k).startswith("_") and k not in TIMING_KEYS}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


def public_case(rec):
    """Aggregate metrics only (no time series)."""
    return strip(rec)


def envelope(c, cid, what, strategy, price, payload, status):
    return SC.envelope(
        status, scenario_id=cid, asset_or_sector=what, counterfactual="S0: unmanaged complete city (today's controls, "
        "expected conditions, Engine 2 household baselines), identical in every case", optimisation_strategy=strategy,
        price_basis=c.price_meta.get(price, price), input_hashes=c.hashes,
        temporal_basis="one reference day: load 2020-06-20 (Engine 2, NASA POWER weather); prices 2023-2025 "
                       "replayed (NON-CONTEMPORANEOUS); 15-min, 96 blocks; planning-level perfect foresight (A11E-09)",
        physical_energy_balance="per-block lossless active-power aggregation leaf -> transformer -> feeder -> SS-1; "
                                "D/I/S/N decomposition; every store re-simulated; terminal inventories >= unmanaged",
        service_requirements="hard: protected loads fixed; comfort bands; process quotas, tanks, buffers; reservoir "
                             "minimum and terminal level; EV departure energy; BESS SoC 10-90 % and terminal SoC",
        network_topology_reference="results/stage11e/network_inventory.json",
        capacity_constraints="every rated asset (kVA x pf proxy) in both directions, lexicographic L1 violation first",
        procurement_cost="SS-1 import x price (see metrics.procurement_cost_rs)",
        financial_ledger="results/stage11e/commercial_results/commercial_results.json",
        evidence_class="MODELLED (SYNTHETIC city; Engine 2 households from REAL meters; ASSUMED parameters)",
        limitations=[LABEL, "active power only", "one day; no annual result", "IEX prices internal; aggregates only",
                     "planning-level (no forecast error or realised execution)"], **payload)


def write(c, H, sec, P2, G, SH, ST, ST_TOD, ST_FLAT, CONG, PAR, REP, SENS, REL, COMM, NAT, status):
    def dump(path, doc):
        doc = SC.round_floats(strip(doc))
        SC.scan_public(doc, c.internal_curves)
        p = OUT / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(doc, indent=1, sort_keys=True, default=str), encoding="utf-8")

    for key, rows in H.items():
        if key == "pv":
            dump("individual_optimisation/pv/pv.json", envelope(c, "H7-pv", "PV", "metrics only", "P-DAM", rows, status))
            continue
        for name, r in rows.items():
            dump(f"individual_optimisation/{key}/{name}.json",
                 envelope(c, r["case_id"], key, name, r.get("price", "P-DAM"), dict(case=public_case(r)), status))
    for s, r in sec.items():
        dump(f"sector_optimisation/{s}.json", envelope(c, r["case_id"], s, "cost", "P-DAM", dict(case=public_case(r)),
                                                        status))
    for k, v in {**P2, **G}.items():
        cases = {x: public_case(c.cases[v[x]]) for x in ("joint_case", "independent_case") if x in v}
        if "case" in v:
            cases["case"] = public_case(c.cases[v["case"]])
        dump(f"cross_sector_optimisation/{k}.json", envelope(c, k, k, "joint vs independent", "P-DAM",
                                                             dict(summary=v, cases=cases), status))
    for tag, st in (("P-DAM", ST), ("P-TOD", ST_TOD), ("P-FLAT", ST_FLAT), ("S1_head-P-DAM", CONG)):
        dump(f"strategy_comparison/strategies_{tag}.json", envelope(c, f"STRATEGIES-{tag}", "complete city", "S0-S8",
                                                                     tag.split("-", 1)[-1] if tag.startswith("S1_") else tag,
                                                                     dict(strategies={k: public_case(v) for k, v in st.items()}),
                                                                     status))
    dump("full_city_optimisation/full_city.json", envelope(c, "S6-P-DAM", "complete city", "S6 price-aware", "P-DAM",
                                                          dict(case=public_case(ST["S6"]), pareto=PAR, replay=REP,
                                                               sensitivity=SENS, reliability=REL), status))
    dump("coordination_value/coordination_value.json", envelope(c, "COORDINATION", "complete city", "Shapley", "P-DAM",
                                                                dict(shapley=SH, pairwise={k: v for k, v in P2.items()},
                                                                     groups=G, integrated_vs_independent=dict(
                                                                         integrated_rs=val(ST["S6"]),
                                                                         independent_combined_rs=val(ST["S1"]),
                                                                         independent_sum_rs=sum(
                                                                             val(c.cases[f"S1p-P-DAM-{s}"]) for s in SECTORS),
                                                                         independent_overloads=ST["S1"]["metrics"]["overloaded_assets"],
                                                                         integrated_overloads=ST["S6"]["metrics"]["overloaded_assets"]),
                                                                     congested_S1_head=dict(
                                                                         integrated_rs=val(CONG["S6"]),
                                                                         independent_combined_rs=val(CONG["S1"]),
                                                                         coordination_value_rs=val(CONG["S6"]) - val(CONG["S1"]),
                                                                         independent_overload_kwh=CONG["S1"]["metrics"]["overload_kwh_total"],
                                                                         independent_overloads=CONG["S1"]["metrics"]["overloaded_assets"],
                                                                         integrated_overload_kwh=CONG["S6"]["metrics"]["overload_kwh_total"],
                                                                         unmanaged_overload_kwh=CONG["S0"]["metrics"]["overload_kwh_total"],
                                                                         unmanaged_overloads=CONG["S0"]["metrics"]["overloaded_assets"])),
                                                                status))
    dump("commercial_results/commercial_results.json", envelope(c, "COMMERCIAL", "complete city", "S0-S8", "P-DAM",
                                                                COMM, status))
    dump("national_sensitivity/national_scaling.json", envelope(c, "NATIONAL", "residential component", "conditional",
                                                                "P-DAM", NAT, status))
    dump("audits/accounting_checks.json", envelope(c, "AUDIT", "all cases", "verification", "various",
                                                   dict(cases_verified=c.checks, n_cases=len(c.checks),
                                                        all_passed=all(x["ok"] for x in c.checks)), status))
    INT.mkdir(parents=True, exist_ok=True)
    (INT / "runtimes_INTERNAL.json").write_text(json.dumps(
        {k: dict(runtime_s=v.get("runtime_s"), solve_s=v.get("info", {}).get("solve_s"),
                 n_vars=v.get("info", {}).get("n_vars")) for k, v in c.cases.items()}, indent=1, default=float), encoding="utf-8")
    s6 = ST["S6"]["_res"]["flows"]
    (INT / "s6_flows_INTERNAL.json").write_text(json.dumps({k: np.round(v, 3).tolist() for k, v in s6.items()}), encoding="utf-8")
    (INT / "s0_flows_INTERNAL.json").write_text(json.dumps({k: np.round(v, 3).tolist() for k, v in c.base["flows"].items()}), encoding="utf-8")
    files = sorted(p for p in OUT.rglob("*") if p.is_file() and "internal" not in p.parts and p.name != "manifest.json")
    man = dict(experiment="STAGE11E", status=status, label=LABEL, branch="experiment/stage11e-citywide-optimisation",
               baseline="829e96b (+ review cac5dac)", input_hashes=c.hashes, n_cases=len(c.checks),
               runtime_s=round(time.time() - c.t0, 1),
               files={str(p.relative_to(OUT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
    (OUT / "manifest.json").write_text(json.dumps(man, indent=1, sort_keys=True), encoding="utf-8")
    return man


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default=None, help="output directory (required: results/stage11e is the reviewed, "
                                                "immutable output of b0ef67c)")
    ap.add_argument("--allow-overwrite-reviewed", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    global OUT, INT
    if a.out is None and not a.allow_overwrite_reviewed:
        raise SystemExit("refusing to overwrite the reviewed results/stage11e: pass --out <dir> (e.g. a scratch dir)")
    if a.out is not None:
        OUT = Path(a.out).resolve()
        INT = OUT / "internal"
        if OUT == REVIEWED.resolve():
            raise SystemExit("--out may not be the reviewed results/stage11e")
        OUT.mkdir(parents=True, exist_ok=True)
        import shutil
        shutil.copy(REVIEWED / "topology_validation.json", OUT / "topology_validation.json")
    c = setup(a.quick)
    gate = json.loads((OUT / "topology_validation.json").read_text(encoding="utf-8"))
    if gate.get("stop_gate") != "PASSED":
        raise SystemExit("topology stop gate not passed: run tools/s11e_inventory.py and fix blockers first")
    log = lambda s: print(f"[{time.time() - c.t0:6.0f}s] {s}", flush=True)
    log("H individual")
    H = phase_h(c)
    log("I sector / pairwise / groups")
    sec, P2, G = phase_i(c)
    log("strategies")
    ST = strategies(c, "P-DAM")
    ST_TOD = strategies(c, "P-TOD", tag="")
    ST_FLAT = strategies(c, "P-FLAT", tag="")
    log("congestion scenario S1_head")
    inp_c = IN.build(scenario="S1_head")
    CONG = strategies(c, "P-DAM", inp=inp_c, tag="-S1head")
    log("Shapley")
    SH = shapley(c) if not a.quick else dict(method="skipped in --quick")
    log("Pareto / replay / sensitivity / reliability")
    PAR = pareto(c, 4 if a.quick else 8)
    REP = replay(c, n_reopt=2 if a.quick else 8)
    SENS = sensitivity(c)
    REL = reliability(c)
    log("commercial / national")
    COMM = commercial(c)
    NAT = national(c, ST["S6"])
    ok = all(x["ok"] for x in c.checks)
    status = STATUS_FINAL if ok else STATUS_PROVISIONAL
    man = write(c, H, sec, P2, G, SH, ST, ST_TOD, ST_FLAT, CONG, PAR, REP, SENS, REL, COMM, NAT, status)
    log(f"done: {man['n_cases']} cases, all verified={ok}")
    print(json.dumps(dict(S0=val(ST["S0"]), S1=val(ST["S1"]), S6=val(ST["S6"]),
                          S6_peak=ST["S6"]["metrics"]["network"]["SS-1"]["peak_kw"],
                          shapley=SH.get("shapley_rs")), default=float))


if __name__ == "__main__":
    main()
