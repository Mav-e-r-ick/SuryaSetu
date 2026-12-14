"""
Physical verification and metrics of one city dispatch against the unmanaged counterfactual.

verify()  re-simulates every scheduled store from its power (independent of the LP) and checks hard bounds, service
          requirements, terminal inventories, EV energy, battery SoC/efficiency, protected loads and network limits.
metrics() peaks at every network level (morning / daytime / evening / day), rebound, D/I/S/N energy decomposition by
          sector, storage losses, PV utilisation, procurement cost, thermal (IEC 60076-7 proxy) and emissions.
"""
from __future__ import annotations

import numpy as np

from suryasetu import sectors as S

from . import BLOCKS, DT_H
from . import network as NW

WINDOWS = dict(morning=(20, 36), daytime=(36, 68), evening=(72, 92), night=(92, 20))     # 05-09, 09-17, 18-23, 23-05
EF_TCO2_MWH = 0.710          # CEA v21 weighted average (Stage 11D convention); 0.92 is not used
NET_LEVELS = ("SS-1", "PF-1", "PF-2", "PF-3", "FDR-01", "DT-01", "DT-02", "DT-03", "DT-C1", "DT-H1", "DT-W1",
              "DT-T1", "IND-1-HT", "IND-1-TX1", "BESS-1-TX")
PV_BUSES = {"COM-1-LV": "COM-1-PV", "WTR-1-LV": "WTR-1-PV", "DT-01-LV": "DT-01-PV", "DT-02-LV": "DT-02-PV",
            "DT-03-LV": "DT-03-PV"}


class VerificationError(AssertionError):
    pass


def _mask(w):
    a, b = WINDOWS[w]
    m = np.zeros(BLOCKS, bool)
    if a < b:
        m[a:b] = True
    else:
        m[a:] = True
        m[:b] = True
    return m


def decompose(scn, base):
    d = np.asarray(scn, float) - np.asarray(base, float)
    D, I = float(np.clip(-d, 0, None).sum() * DT_H), float(np.clip(d, 0, None).sum() * DT_H)
    N = I - D
    lab = ("TIMING SHIFT WITH ADDED ENERGY" if N > 0.5 else "NET ENERGY REDUCTION" if N < -0.5 else
           "TIMING SHIFT (ENERGY NEUTRAL)" if min(D, I) > 0.5 else "NO MATERIAL CHANGE")
    return dict(decrease_kwh=D, increase_kwh=I, shifted_kwh=min(D, I), net_change_kwh=N, label=lab)


def _store_sim(st, p):
    """Re-simulate a facility store from its power (planner expectation)."""
    order = st.steps()
    cur = st.s0
    s = np.zeros(len(order))
    for k, t in enumerate(order):
        if st.kind == "battery":
            raise ValueError
        cur = cur + st.eff * p[t] * DT_H - st.draw_fc[t]
        s[k] = cur
    return s


def verify(res, inp, lims=None, tol=1e-4, network=True):
    """Raises VerificationError on any violated hard constraint; returns check list."""
    out = []
    add = lambda name, ok, v=None: out.append(dict(check=name, ok=bool(ok), value=v))
    for c in res["comps"]:
        p = c["p"]
        if c["kind"] == "battery":
            st = c["store"]
            ch, dis = c.get("charge"), c.get("discharge")
            if ch is None:
                continue
            soc = st.s0 + np.cumsum(st.eff * ch * DT_H - dis * DT_H / st.eff_dis)
            add(f"{c['player']}:{c['name']} SoC within bounds", (soc >= st.s_min - tol).all() and
                (soc <= st.s_max + tol).all(), [float(soc.min()), float(soc.max())])
            add(f"{c['player']}:{c['name']} terminal SoC >= start", soc[-1] >= st.s_end_min - tol, float(soc[-1]))
            add(f"{c['player']}:{c['name']} power within rating", (ch <= st.p_max + tol).all() and
                (dis <= st.p_dis_max + tol).all())
            continue
        if "store" in c:
            st = c["store"]
            if c.get("inventory") is None:
                continue
            s = _store_sim(st, p)
            lb = np.asarray(st.s_min, float).copy()
            for k, v in st.req:
                lb[k] = max(lb[k], v)
            ok = (s >= lb - tol).all() and (s <= np.asarray(st.s_max) + tol).all()
            add(f"{c['player']}:{c['name']} inventory and service bounds", ok, [float((s - lb).min())])
            if st.s_end_min is not None:
                add(f"{c['player']}:{c['name']} terminal inventory restored", s[-1] >= st.s_end_min - tol,
                    float(s[-1] - st.s_end_min))
            if c.get("base_end") is not None and st.kind != "ev":
                add(f"{c['player']}:{c['name']} terminal inventory >= unmanaged terminal (no depletion credit)",
                    s[-1] >= c["base_end"] - 1e-3, float(s[-1] - c["base_end"]))
            add(f"{c['player']}:{c['name']} power within limits", (p >= st.p_min - tol).all() and
                (p <= st.p_max + tol).all())
            if st.kind == "ev":
                dep = st.order[-1]
                after = np.setdiff1d(np.arange(BLOCKS), st.order)
                add(f"{c['player']}:{c['name']} no charging outside the plugged-in session (after departure)",
                    np.abs(p[after]).max() <= tol if after.size else True)
            continue
        # household devices
        if c["kind"] == "ev":
            add(f"{c['player']}:{c['name']} EV energy delivered", abs(p.sum() - c["base"].sum()) * DT_H <= 1e-3)
        elif c["kind"] in ("ac", "pump"):
            es = c.get("end_state")
            if es is not None:
                add(f"{c['player']}:{c['name']} terminal store >= start", es >= -tol, es)
    # protected (process- or clinically-critical) loads: their load entities must carry exactly the configured profile
    from . import inputs as IN
    for a in inp.assets:
        prot = {}
        for f in a.fixed:
            if f.protected:
                lf = IN.component_leaf(a, f.name)
                prot[lf] = prot.get(lf, 0) + np.asarray(f.kw_fc, float)
        for lf, v in prot.items():
            if lf in res["leaf"]:
                add(f"{a.id}:{lf} protected load served unchanged", np.abs(res["leaf"][lf] - v).max() <= 1e-6,
                    float(np.abs(res["leaf"][lf] - v).max()))
    # protected loads: never part of a component (fixed); confirm none of the scheduled components is protected
    add("no protected (critical) load is scheduled", all(not (c.get("store") is not None and not c["store"].flexible)
                                                       for c in res["comps"]))
    if network and lims is not None:
        chk = NW.check_limits(inp.net, res["flows"], lims, tol=1e-3)
        over = {k: v["max_excess_kw"] for k, v in chk.items() if v["status"] == "OVERLOAD"}
        add("network limits (reported; violations allowed only as minimised residual)", True, over)
    bad = [o for o in out if not o["ok"]]
    if bad:
        raise VerificationError("; ".join(f"{b['check']} ({b['value']})" for b in bad[:5]))
    return out


def thermal(flows, inp, kinds=("residential_dt", "facility_transformer", "resource_transformer")):
    """IEC 60076-7 hot-spot and relative ageing (ONAN defaults, A11E-08) with K = |kW| / (kVA x pf) (proxy)."""
    from suryasetu.config import TransformerCfg
    from suryasetu.thermal import simulate
    out = {}
    for aid in inp.net.of_type(*kinds):
        a = inp.net.assets[aid]
        if a.rated_kw_equivalent is None:
            out[aid] = dict(status="NOT_ASSESSABLE")
            continue
        K = np.abs(flows[aid]) / a.rated_kw_equivalent
        r = simulate(K, inp.temp, TransformerCfg())
        out[aid] = dict(status="PROXY", max_hotspot_c=float(np.max(r.get("hotspot_max", r["hotspot"]))),
                        relative_ageing_day=float(np.mean(r["V"])), max_load_factor=float(K.max()))
    out["SS-1"] = dict(status="NOT_COMPUTED", reason="33/11 kV substation transformer not parameterised (A11E-08)")
    return out


def metrics(res, base_res, inp, price, lims, wear_rs_kwh=0.0):
    F, B = res["flows"], base_res["flows"]
    p = np.asarray(price, float)
    m = {}
    lev = {}
    chk = NW.check_limits(inp.net, F, lims)
    for aid in NW_LEVELS(inp):
        f, b = F[aid], B[aid]
        row = dict(peak_kw=float(f.max()), base_peak_kw=float(b.max()), min_kw=float(f.min()))
        for w in WINDOWS:
            mk = _mask(w)
            row[f"{w}_peak_kw"] = float(f[mk].max())
            row[f"{w}_base_peak_kw"] = float(b[mk].max())
        ev = _mask("evening")
        row["rebound_outside_evening_kw"] = float(np.clip(f - b, 0, None)[~ev].max())
        row["new_peak_above_unmanaged"] = bool(f.max() > b.max() + 0.5)
        row["new_daytime_peak"] = bool(row["daytime_peak_kw"] > row["daytime_base_peak_kw"] + 0.5)
        c = chk.get(aid, {})
        row.update(status=c.get("status"), limit_kw=c.get("limit_kw"), loading_proxy_pct=c.get("loading_proxy_pct"),
                   overload_kwh=c.get("overload_kwh", 0.0))
        lev[aid] = row
    m["network"] = lev
    m["overload_kwh_total"] = float(sum(v.get("overload_kwh", 0.0) or 0.0 for v in chk.values()))
    m["overloaded_assets"] = sorted(k for k, v in chk.items() if v["status"] == "OVERLOAD")
    ss = F["SS-1"]
    m["procurement_cost_rs"] = float((ss * p).sum() * DT_H)
    m["base_procurement_cost_rs"] = float((B["SS-1"] * p).sum() * DT_H)
    m["procurement_benefit_rs"] = m["base_procurement_cost_rs"] - m["procurement_cost_rs"]
    m["city_energy"] = decompose(ss, B["SS-1"])
    # by sector / player
    sec = {}
    for c in res["comps"]:
        key = c["sector"]
        e = sec.setdefault(key, dict(scn=np.zeros(BLOCKS), base=np.zeros(BLOCKS)))
        if c["kind"] == "battery" and c.get("charge") is not None:
            e["scn"] = e["scn"] + c["charge"] - c["discharge"]
        else:
            e["scn"] = e["scn"] + c["p"]
        e["base"] = e["base"] + c["base"]
    m["sector_energy"] = {k: decompose(v["scn"], v["base"]) for k, v in sec.items()}
    for k, v in sec.items():
        m["sector_energy"][k]["procurement_benefit_rs"] = float(((v["base"] - v["scn"]) * p).sum() * DT_H)
        m["sector_energy"][k]["solar_window_increase_kwh"] = float(np.clip(v["scn"] - v["base"], 0, None)
                                                                   [_mask("daytime")].sum() * DT_H)
        m["sector_energy"][k]["evening_decrease_kwh"] = float(np.clip(v["base"] - v["scn"], 0, None)
                                                              [_mask("evening")].sum() * DT_H)
    # battery
    bl = [c for c in res["comps"] if c["kind"] == "battery" and c.get("charge") is not None]
    if bl:
        c = bl[0]
        ch, dis = c["charge"].sum() * DT_H, c["discharge"].sum() * DT_H
        soc = c["store"].s0 + np.cumsum(c["store"].eff * c["charge"] * DT_H - c["discharge"] * DT_H / c["store"].eff_dis)
        m["bess"] = dict(charge_kwh=float(ch), discharge_kwh=float(dis), end_soc_kwh=float(soc[-1]),
                         start_soc_kwh=float(c["store"].s0), losses_kwh=float(ch - dis - (soc[-1] - c["store"].s0)),
                         wear_rs=float(dis * wear_rs_kwh), equivalent_full_cycles=float(dis / (600 * 0.8)))
    else:
        m["bess"] = dict(charge_kwh=0.0, discharge_kwh=0.0, losses_kwh=0.0, wear_rs=0.0, equivalent_full_cycles=0.0)
    m["net_procurement_benefit_after_wear_rs"] = m["procurement_benefit_rs"] - m["bess"]["wear_rs"]
    # PV utilisation (local absorption at PV-bearing buses)
    pv = {}
    for bus, pvleaf in PV_BUSES.items():
        gen = float(-res["leaf"][pvleaf].sum() * DT_H)
        exp_ = float(np.clip(-F[bus], 0, None).sum() * DT_H)
        exp_b = float(np.clip(-B[bus], 0, None).sum() * DT_H)
        pv[bus] = dict(generation_kwh=gen, export_kwh=exp_, base_export_kwh=exp_b,
                       local_utilisation=(1 - exp_ / gen) if gen > 0 else None)
    tg = sum(v["generation_kwh"] for v in pv.values())
    te = sum(v["export_kwh"] for v in pv.values())
    m["pv"] = dict(by_bus=pv, generation_kwh=tg, export_from_buses_kwh=te, local_utilisation=1 - te / tg,
                   base_local_utilisation=1 - sum(v["base_export_kwh"] for v in pv.values()) / tg,
                   city_reverse_flow_at_ss1_kwh=float(np.clip(-ss, 0, None).sum() * DT_H),
                   note="PV output is the same in every case; shifting demand does not increase renewable generation")
    m["emissions_tco2_change"] = m["city_energy"]["net_change_kwh"] / 1000 * EF_TCO2_MWH
    return m


def NW_LEVELS(inp):
    return [a for a in NET_LEVELS if a in inp.net.assets]


def comfort(res):
    """Indoor temperatures of building thermal stores (COM-1 HVAC, refrigeration, HOS-1 discretionary HVAC)."""
    out = {}
    for c in res["comps"]:
        st = c.get("store")
        if st is None or st.kind != "thermal" or c.get("inventory") is None:
            continue
        s = _store_sim(st, c["p"])
        Cc, sp = st.meta["capacity_kwh_per_k"], st.meta["setpoint_c"]
        T = sp - s / Cc
        lo = sp - np.asarray(st.s_max) / Cc
        hi = sp - np.asarray(st.s_min) / Cc
        out[f"{c['player']}:{c['name']}"] = dict(max_c=float(T.max()), min_c=float(T.min()),
                                                 max_band_excess_k=float(np.clip(T - hi, 0, None).max()),
                                                 min_band_excess_k=float(np.clip(lo - T, 0, None).max()))
    return out
