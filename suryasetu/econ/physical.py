"""
Physical impact ledger and the energy decomposition (readiness plan section 17).

For a scenario S and its counterfactual C (96 blocks, kW): Delta_b = P_S,b - P_C,b
    decrease D = sum max(-Delta, 0) dt      increase I = sum max(Delta, 0) dt
    shifted  S = min(D, I)                    net change N = I - D   (a saving only if N < 0)
N is attributed to parties and device kinds (residential AC / EV / pump..., each site, the utility battery); the
battery's losses are charge - discharge - change in stored energy. Whatever is not attributed is the residual.
"""
from __future__ import annotations

import numpy as np

DT_H = 0.25
TOL_KWH = 0.5            # below this, a net change is reported as energy-neutral (rounding of exported series)

LABEL_LOSSES = "TIMING SHIFT WITH LOSSES"
LABEL_SAVING = "NET ENERGY REDUCTION"
LABEL_NEUTRAL = "TIMING SHIFT (ENERGY NEUTRAL)"
LABEL_NONE = "NO MATERIAL CHANGE"


def decompose(scn_kw, cf_kw, inventory_delta_kwh=0.0):
    """inventory_delta_kwh: difference (scenario - counterfactual) in energy left in stores at the end of the day
    (water reservoirs, thermal mass, EV and household storage, battery). Import that is lower only because a store
    ends the day emptier is deferred consumption, not a saving, so the label uses the inventory-adjusted change."""
    d = np.asarray(scn_kw, float) - np.asarray(cf_kw, float)
    D = float(np.clip(-d, 0, None).sum() * DT_H)
    I = float(np.clip(d, 0, None).sum() * DT_H)
    S = min(D, I)
    N = I - D
    Na = N - inventory_delta_kwh
    return dict(decrease_kwh=D, increase_kwh=I, shifted_kwh=S, net_change_kwh=N,
                end_of_day_inventory_change_kwh=inventory_delta_kwh, inventory_adjusted_net_change_kwh=Na,
                label=label(S, Na, N))


def label(S, Na, N=None):
    """Na: inventory-adjusted net change; N: raw import change. A saving needs BOTH to fall."""
    N = Na if N is None else N
    if Na > TOL_KWH:
        return LABEL_LOSSES
    if Na < -TOL_KWH and N < -TOL_KWH:
        return LABEL_SAVING
    return LABEL_NEUTRAL if S > TOL_KWH else LABEL_NONE


def energy_saved_claim(dec):
    """The only route to an 'energy saved' statement: import AND inventory-adjusted energy both fall."""
    return dec["net_change_kwh"] < -TOL_KWH and dec.get("inventory_adjusted_net_change_kwh",
                                                         dec["net_change_kwh"]) < -TOL_KWH


def site_inventory_kwh(E):
    """Energy equivalent of each site store's end-of-day inventory change (battery excluded: see bess_flows)."""
    out = {}
    for aid, s in E["sites"].items():
        for n, st in s["stores"].items():
            if st.get("s") is None or st.get("kind") == "battery" or not st.get("eff_units_per_kwh"):
                continue
            out[f"{aid}:{n}"] = (float(st["s"][-1]) - float(st["s0"])) / float(st["eff_units_per_kwh"])
    return out


def inventory_delta(S, C, bess_s0):
    si, ci = site_inventory_kwh(S), site_inventory_kwh(C)
    sites = {k: si.get(k, 0.0) - ci.get(k, 0.0) for k in sorted(set(si) | set(ci))}
    rs, rc = S["residential"]["stored_energy_change_kwh_by_kind"], C["residential"]["stored_energy_change_kwh_by_kind"]
    res = {k: rs.get(k, 0.0) - rc.get(k, 0.0) for k in sorted(set(rs) | set(rc))}
    b = (float(S["sites"]["BESS-1"]["stores"]["battery"]["s"][-1]) - float(C["sites"]["BESS-1"]["stores"]["battery"]["s"][-1]))
    total = sum(sites.values()) + sum(res.values()) + b
    return dict(total_kwh=total, sites_kwh={k: round(v, 6) for k, v in sites.items() if abs(v) > 1e-9},
                residential_kwh={k: round(v, 6) for k, v in res.items()}, bess_soc_kwh=b)


def kwh(x):
    return float(np.asarray(x, float).sum() * DT_H)


def bess_flows(site, s0):
    """Charge, discharge and losses of the utility battery from its exported power and end-of-block inventory."""
    st = site["stores"]["battery"]
    p = np.asarray(st["p_kw"], float)
    ch, dis = float(np.clip(p, 0, None).sum() * DT_H), float(np.clip(-p, 0, None).sum() * DT_H)
    ds = float(st["s"][-1]) - float(s0)
    return dict(charge_kwh=ch, discharge_kwh=dis, delta_soc_kwh=ds, losses_kwh=ch - dis - ds)


def components(S, C, bess_s0):
    """Attribute the city import change to parties; returns components, residual and the block balance check."""
    comp = {}
    rs, rc = S["residential"], C["residential"]
    for k in sorted(set(rs["device_kw_by_kind"]) | set(rc["device_kw_by_kind"])):
        comp[f"residential:{k}"] = kwh(rs["device_kw_by_kind"].get(k, np.zeros(96))) - \
            kwh(rc["device_kw_by_kind"].get(k, np.zeros(96)))
    comp["residential:own_load_minus_solar"] = kwh(rs["base_minus_solar_kw"]) - kwh(rc["base_minus_solar_kw"])
    for aid in sorted(S["sites"]):
        comp[f"site:{aid}"] = kwh(S["sites"][aid]["net_kw"]) - kwh(C["sites"][aid]["net_kw"])
    N = kwh(S["nodes"]["GRID-33"]["kw"]) - kwh(C["nodes"]["GRID-33"]["kw"])
    resid = N - sum(comp.values())
    bS, bC = bess_flows(S["sites"]["BESS-1"], bess_s0), bess_flows(C["sites"]["BESS-1"], bess_s0)
    losses = dict(
        bess_losses_kwh=bS["losses_kwh"] - bC["losses_kwh"],
        residential_storage_kwh={k: rs["stored_energy_change_kwh_by_kind"].get(k, 0.0)
                                 - rc["stored_energy_change_kwh_by_kind"].get(k, 0.0)
                                 for k in sorted(set(rs["stored_energy_change_kwh_by_kind"])
                                                 | set(rc["stored_energy_change_kwh_by_kind"]))},
    )
    return dict(by_party_kwh={k: round(v, 6) for k, v in comp.items()}, net_change_kwh=N,
                unexplained_residual_kwh=resid, bess_scenario=bS, bess_counterfactual=bC, losses=losses)


def block_balance(E):
    """Per block: city import = residential head + sum of sites (no network losses are modelled)."""
    imp = np.asarray(E["nodes"]["GRID-33"]["kw"], float)
    tot = np.asarray(E["residential"]["head_kw"], float) + sum(np.asarray(s["net_kw"], float)
                                                                 for s in E["sites"].values())
    return float(np.abs(imp - tot).max())


def network(S, C, nodes=("FDR-01:head", "FDR-01:DT-01", "FDR-01:DT-02", "FDR-01:DT-03", "PF-1", "PF-2", "PF-3",
                         "SS-1", "GRID-33")):
    out = {}
    for n in nodes:
        if n not in S["nodes"]:
            continue
        ms, mc = S["nodes"][n]["metrics"], C["nodes"][n]["metrics"]
        out[n] = dict(peak_kw=round(ms["peak_kw"], 3), peak_kw_counterfactual=round(mc["peak_kw"], 3),
                      overload_kwh=round(ms.get("overload_kwh", 0.0), 3),
                      overload_kwh_counterfactual=round(mc.get("overload_kwh", 0.0), 3),
                      limit_kw=S["nodes"][n]["limit_kw"])
    lol = {t: dict(scenario_h=S["residential"]["dt_loss_of_life_h"][t],
                   counterfactual_h=C["residential"]["dt_loss_of_life_h"][t])
           for t in S["residential"]["dt_loss_of_life_h"]}
    return dict(nodes=out, dt_thermal_loss_of_life_h=lol,
                note="active power only; no network losses, voltage or reactive power modelled; loss-of-life hours "
                     "from the IEC 60076-7 model already in the repository (FDR-01 DTs only)")
