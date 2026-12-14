"""
City PoC (Workstream C): bounded operating models for the non-residential sectors and shared energy resources.

EVERY parameter here comes from the city configuration (cities/*.json) and is SYNTHETIC / ASSUMED: none is measured,
none comes from a real facility. Weather (temperature, irradiance) is the REAL NASA POWER series already used by the
residential engine for the same date. The residential sector is NOT modelled here: it is the accepted Stage 4A-4D
feeder engine (FDR-01), reached through suryasetu.city_adapter.

Each asset is a set of components with one shared interface:
  Fixed  - a profile that the controller never changes. protected=True marks process-critical / clinically critical
           consumption (industrial process baseload, hospital critical loads). It is not dispatchable flexibility.
  Store  - a controllable electrical load (or a battery) that serves an inventory: building cooling, a water tank, a
           compressed-air or intermediate-product buffer, production progress, EV energy, battery charge. The
           inventory bounds, operating limits, ramp limits, recovery (end-of-day) and service requirements are HARD
           customer constraints: the city controller may not relax them (city_opt has no slack on them).
  PV     - generation, a negative load at the asset's node.

Simplifications (also in docs/CITY_POC_LIMITATIONS.md):
  * Linear inventory models; discrete equipment (pump counts, compressor stages) is a continuous relaxation.
  * One periodic (steady-state) day: an EV session that arrives in the evening and departs the next morning is
    represented on the same 24 h clock (same schedule every day).
  * Building cooling demand is linear in outdoor temperature and does not depend on indoor temperature.
  * 'Realised' conditions differ from the planner's expectation only through seeded deviations (water demand,
    building internal gains, hospital load, fleet arrival times and energy needs); weather is the same in both, as in
    the residential engine.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .config import BLOCKS, DT_H

HOURS = np.arange(BLOCKS) * DT_H
LABEL = "SYNTHETIC / ASSUMED"


def window(h0, h1):
    """Blocks whose start hour lies in [h0, h1); wraps past midnight when h0 > h1."""
    return ((HOURS >= h0) & (HOURS < h1)) if h0 <= h1 else ((HOURS >= h0) | (HOURS < h1))


def block(h):
    return int(round(h / DT_H)) % BLOCKS


@dataclass
class Fixed:
    name: str
    kw: np.ndarray            # realised (kW, 96)
    kw_fc: np.ndarray         # planner's expectation
    protected: bool = False   # process- or clinically-critical: never dispatchable
    category: str = "base"


@dataclass
class Store:
    name: str
    kind: str                 # thermal | tank | buffer | production | ev | battery
    p_min: np.ndarray         # kW per block (battery: max discharge as a positive number, see p_dis_max)
    p_max: np.ndarray
    eff: float                # inventory units added per kWh of electricity
    draw: np.ndarray          # realised inventory drawn in each block (units)
    draw_fc: np.ndarray       # planner's expected draw
    s0: float                 # inventory at the start of the session
    s_min: np.ndarray         # bound after each session step (len = len(order))
    s_max: np.ndarray
    s_end_min: float | None   # recovery requirement at the end of the session
    unit: str = "kWh"
    order: np.ndarray | None = None   # session block order (EV across midnight); None = 0..95
    ramp_kw: float | None = None      # |p_t - p_(t-1)| limit (kW per block)
    p_dis_max: np.ndarray | None = None  # battery only: discharge limit (kW)
    eff_dis: float = 1.0               # battery only: discharge efficiency
    req: list = field(default_factory=list)   # [(session step, minimum inventory)] service requirements
    default: str = "track"             # unmanaged control policy (see default_schedule)
    ref: np.ndarray | None = None      # inventory reference for the 'track' policy (per step)
    service: str = ""                  # the protected requirement, in words
    flexible: bool = True              # False: listed for completeness, not offered to the controller
    meta: dict = field(default_factory=dict)

    def steps(self):
        return np.arange(BLOCKS) if self.order is None else np.asarray(self.order)


@dataclass
class Asset:
    id: str
    sector: str
    node: str
    description: str
    fixed: list
    stores: list
    pv_kw: np.ndarray | None = None       # realised generation (kW >= 0), subtracted at the node
    pv_kw_fc: np.ndarray | None = None
    label: str = LABEL
    infeasible: list = field(default_factory=list)   # requirements that cannot be met even in principle (reported)
    meta: dict = field(default_factory=dict)         # e.g. contract_kw (the customer's own contract demand)


# ------------------------------------------------------------------------------------------------ helpers
def _arr(x):
    return np.full(BLOCKS, float(x)) if np.isscalar(x) else np.asarray(x, float)


def _noise(rng, sd, n=BLOCKS, hourly=True):
    """Multiplicative deviation (1 + e), hourly-constant, e ~ N(0, sd)."""
    if sd <= 0:
        return np.ones(n)
    e = rng.normal(0, sd, n // 4 if hourly else n)
    return 1.0 + (np.repeat(e, 4) if hourly else e)


def _thermal_store(name, p, temp, occ, gains_kw, gains_fc_kw, band_occ, band_unocc, flexible=True, default="track",
                   service=""):
    """Building / zone cooling as an inventory of stored cooling S (kWh_th) relative to the setpoint:
    indoor temperature = setpoint - S / C. Cooling demand = UA x max(T_out - setpoint, 0) + internal gains."""
    C = float(p["capacity_kwh_per_k"])
    sp = float(p["setpoint_c"])
    q = lambda g: np.clip(float(p["ua_kw_per_k"]) * (temp - sp), 0, None) + g
    draw, draw_fc = q(gains_kw) * DT_H, q(gains_fc_kw) * DT_H
    lo = np.where(occ, band_occ[1], band_unocc[1])           # warmest allowed temperature
    hi = np.where(occ, band_occ[0], band_unocc[0])           # coolest allowed temperature
    s_min, s_max = (sp - lo) * C, (sp - hi) * C
    # unmanaged thermostat: setpoint while occupied (start 1 h early), float to the warm bound otherwise
    pre = np.roll(occ, -4) | occ
    ref = np.where(pre, 0.0, s_min)
    pmax = float(p["hvac_kw_max"])
    s0 = float(np.clip(ref[0], s_min[0], s_max[0]))          # periodic day: start where today's control is at 00:00
    return Store(name, "thermal", np.zeros(BLOCKS), np.full(BLOCKS, pmax), float(p["cop"]), draw, draw_fc, s0,
                 s_min, s_max, s0, unit="kWh_th", default=default, ref=ref, flexible=flexible,
                 service=service or f"indoor {band_occ[0]}-{band_occ[1]} C while occupied, "
                                    f"{band_unocc[0]}-{band_unocc[1]} C otherwise",
                 meta=dict(capacity_kwh_per_k=C, setpoint_c=sp))


# ------------------------------------------------------------------------------------------------ sectors
def industrial(aid, node, p, temp, irr, rng):
    """Illustrative fertilizer / chemical facility (granulation and blending unit): an aggregated operating model,
    NOT a chemical-process digital twin. Process-critical consumption is a protected fixed load."""
    crit = Fixed("process-critical baseload", _arr(p["critical_kw"]) * _noise(rng, p.get("critical_sd", 0.02)),
                 _arr(p["critical_kw"]), protected=True, category="process-critical")
    st = []
    # process pumps: intermediate-product tank; minimum flow while the plant runs
    pp = p["process_pumps"]
    flow = _arr(pp["draw_units_per_block"])
    st.append(Store("process pumps (intermediate tank)", "buffer", _arr(pp["kw_min"]), _arr(pp["kw_max"]),
                    float(pp["units_per_kwh"]), flow * _noise(rng, pp.get("draw_sd", 0.03)), flow,
                    float(pp["tank_start"]), _arr(pp["tank_min"]), _arr(pp["tank_max"]), float(pp["tank_start"]),
                    unit="m3", ramp_kw=float(pp["ramp_kw"]), ref=_arr(pp["tank_start"]),
                    service="intermediate tank within limits; minimum process flow; level restored by end of day"))
    # compressors: air receiver + allowed pressure band
    cp = p["compressors"]
    air = _arr(cp["draw_units_per_block"])
    st.append(Store("compressors (air receiver)", "buffer", _arr(cp["kw_min"]), _arr(cp["kw_max"]),
                    float(cp["units_per_kwh"]), air * _noise(rng, cp.get("draw_sd", 0.03)), air,
                    float(cp["buffer_start"]), _arr(cp["buffer_min"]), _arr(cp["buffer_max"]), float(cp["buffer_start"]),
                    unit="Nm3", ramp_kw=float(cp["ramp_kw"]), ref=_arr(cp["buffer_start"]),
                    service="air pressure band held; receiver restored by end of day"))
    # motors: granulation / conveyor / bagging line, production quota within the shift window
    mo = p["motors"]
    win = window(*mo["shift_hours"])
    quota = float(mo["quota_kwh"])
    st.append(Store("motors (granulation line)", "production", np.where(win, float(mo["kw_min_in_shift"]), 0.0),
                    np.where(win, float(mo["kw_max"]), 0.0), 1.0, np.zeros(BLOCKS), np.zeros(BLOCKS), 0.0,
                    np.zeros(BLOCKS), np.full(BLOCKS, quota * 1.0001), quota, unit="kWh of production",
                    ramp_kw=float(mo["ramp_kw"]), default="flat",
                    req=[(block(mo["recovery_check_hour"]) - 1, quota * float(mo["recovery_share"]))],
                    service=f"daily production quota {quota:.0f} kWh within {mo['shift_hours'][0]}-{mo['shift_hours'][1]} h;"
                            f" {100 * float(mo['recovery_share']):.0f} % done by {mo['recovery_check_hour']}:00",
                    meta=dict(shift=mo["shift_hours"])))
    # auxiliary flexible loads: cooling-tower fans, effluent treatment
    ax = p["auxiliary"]
    q = float(ax["quota_kwh"])
    st.append(Store("auxiliary (effluent treatment, fans)", "production", np.zeros(BLOCKS), _arr(ax["kw_max"]), 1.0,
                    np.zeros(BLOCKS), np.zeros(BLOCKS), 0.0, np.zeros(BLOCKS), np.full(BLOCKS, q * 1.0001), q,
                    unit="kWh of treatment", default="flat",
                    req=[(block(ax["recovery_check_hour"]) - 1, q * float(ax["recovery_share"]))],
                    service=f"daily treatment {q:.0f} kWh; {100 * float(ax['recovery_share']):.0f} % by "
                            f"{ax['recovery_check_hour']}:00", meta=dict(shift=[0, 24])))
    return Asset(aid, "industrial", node, p.get("description", "Illustrative fertilizer/chemical facility"),
                 [crit], st, meta=dict(contract_kw=p.get("contract_kw")))


def commercial(aid, node, p, temp, irr, rng):
    """Office / mall: base electricity by opening hours, HVAC (building thermal inventory), refrigeration."""
    occ = window(*p["open_hours"])
    base_fc = np.where(occ, float(p["base_kw_open"]), float(p["base_kw_closed"]))
    gains_fc = np.where(occ, float(p["gains_kw_open"]), float(p["gains_kw_closed"]))
    dev = _noise(rng, p.get("occupancy_sd", 0.05))
    fx = [Fixed("lighting, plug loads, lifts", base_fc * dev, base_fc, category="base")]
    hv = _thermal_store("HVAC (building thermal mass)", p["hvac"], temp, occ, gains_fc * dev, gains_fc,
                        p["hvac"]["band_open"], p["hvac"]["band_closed"])
    rf = p["refrigeration"]
    rg = _thermal_store("refrigeration (cold rooms)", dict(rf, ua_kw_per_k=rf["ua_kw_per_k"]), temp,
                        np.ones(BLOCKS, bool), np.full(BLOCKS, float(rf["gains_kw"])),
                        np.full(BLOCKS, float(rf["gains_kw"])), rf["band"], rf["band"],
                        service=f"cold rooms {rf['band'][0]}-{rf['band'][1]} C at all times")
    rg.ref = np.zeros(BLOCKS)
    a = Asset(aid, "commercial", node, p.get("description", "Office / mall"), fx, [hv, rg])
    if p.get("pv_kwp"):
        a.pv_kw = a.pv_kw_fc = float(p["pv_kwp"]) * irr * float(p.get("pv_pr", 0.8))
    return a


def institutional(aid, node, p, temp, irr, rng):
    """Hospital: critical loads (protected) separated from discretionary flexible loads."""
    crit = _arr(p["critical_kw"])
    fx = [Fixed("critical: ICU, OT, imaging, lifts, life safety", crit * _noise(rng, p.get("critical_sd", 0.03)), crit,
                protected=True, category="clinically critical"),
          Fixed("critical-zone HVAC (ICU, OT)", _arr(p["critical_hvac_kw"]), _arr(p["critical_hvac_kw"]),
                protected=True, category="clinically critical")]
    occ = window(*p["ward_hours"])
    gains = np.where(occ, float(p["hvac"]["gains_kw_day"]), float(p["hvac"]["gains_kw_night"]))
    hv = _thermal_store("discretionary HVAC (wards, admin)", p["hvac"], temp, occ,
                        gains * _noise(rng, p.get("gains_sd", 0.05)), gains, p["hvac"]["band_day"],
                        p["hvac"]["band_night"])
    hv.ref = np.zeros(BLOCKS)                     # a hospital thermostat holds setpoint around the clock
    hv.s0 = hv.s_end_min = 0.0
    la = p["laundry"]
    win = window(*la["window_hours"])
    q = float(la["quota_kwh"])
    ld = Store("laundry / CSSD batch", "production", np.zeros(BLOCKS), np.where(win, float(la["kw_max"]), 0.0), 1.0,
               np.zeros(BLOCKS), np.zeros(BLOCKS), 0.0, np.zeros(BLOCKS), np.full(BLOCKS, q * 1.0001), q,
               unit="kWh of batch", default="start", meta=dict(start_hour=la["default_start_hour"],
                                                                shift=la["window_hours"]),
               service=f"{q:.0f} kWh batch within {la['window_hours'][0]}-{la['window_hours'][1]} h")
    hw = p["hot_water"]
    use = _arr(hw["draw_kwh_th_per_block"])
    wh = Store("water heating (insulated tank)", "tank", np.zeros(BLOCKS), _arr(hw["kw_max"]), float(hw["eff"]),
               use * _noise(rng, hw.get("draw_sd", 0.08)), use, float(hw["start_kwh_th"]), _arr(hw["min_kwh_th"]),
               _arr(hw["max_kwh_th"]), float(hw["start_kwh_th"]), unit="kWh_th", ref=_arr(hw["start_kwh_th"]),
               service="hot-water reserve never below the clinical minimum")
    return Asset(aid, "institutional", node, p.get("description", "Hospital"), fx, [hv, ld, wh])


def municipal(aid, node, p, temp, irr, rng):
    """Water pumping to a service reservoir: pumps, reservoir inventory, minimum service level, daily constraints."""
    dem = np.asarray(p["demand_profile"], float)
    dem = np.repeat(dem, 4) if dem.size == 24 else dem
    dem = dem / dem.sum() * float(p["demand_m3_day"])
    cap = float(p["reservoir_m3"])
    pmax = np.full(BLOCKS, float(p["pump_kw_max"]))
    for h0, h1 in p.get("no_pumping_hours", []):
        pmax[window(h0, h1)] = 0.0
    s0 = cap * float(p["start_level"])
    st = Store("pumps -> service reservoir", "tank", np.zeros(BLOCKS), pmax, 1.0 / float(p["kwh_per_m3"]),
               dem * _noise(rng, p.get("demand_sd", 0.08)), dem, s0, np.full(BLOCKS, cap * float(p["min_level"])),
               np.full(BLOCKS, cap * float(p["max_level"])), s0, unit="m3", default="hysteresis",
               service=f"reservoir never below {100 * float(p['min_level']):.0f} % (fire and service reserve); "
                       f"level restored by end of day; no pumping in maintenance hours",
               meta=dict(on_below=cap * float(p["pump_on_level"]), off_above=cap * float(p["pump_off_level"]),
                         reservoir_m3=cap))
    a = Asset(aid, "municipal", node, p.get("description", "Water works"), [Fixed("station auxiliaries",
              _arr(p["aux_kw"]), _arr(p["aux_kw"]))], [st])
    if p.get("pv_kwp"):
        a.pv_kw = a.pv_kw_fc = float(p["pv_kwp"]) * irr * float(p.get("pv_pr", 0.8))
    return a


def transport(aid, node, p, temp, irr, rng):
    """Fleet depot: each vehicle is a session with arrival, departure, charger rating and required energy.
    Distinct from the residential EV model (no household behaviour, depot charger limits, timetabled departures)."""
    st, inf = [], []
    vid = 0
    sched = np.random.default_rng(int(p["schedule_seed"]))     # the timetable (known to the planner)
    for grp in p["groups"]:
        for _ in range(int(grp["count"])):
            vid += 1
            arr_h = sched.uniform(*grp["arrive_hours"])
            dep_h = sched.uniform(*grp["depart_hours"])
            need = sched.uniform(*grp["need_kwh"])
            a_b, d_b = block(arr_h), block(dep_h)
            # realised: late arrivals and energy deviation (seeded)
            late = int(rng.choice(grp.get("late_blocks", [0]), p=grp.get("late_p", None)))
            need_r = need * (1 + rng.normal(0, grp.get("need_sd", 0.0)))
            order = np.r_[np.arange(a_b, BLOCKS), np.arange(0, d_b)] if a_b > d_b else np.arange(a_b, d_b)
            K = len(order)
            kw = float(grp["charger_kw"])
            avail = np.zeros(BLOCKS)
            avail[order] = kw
            maxe = kw * K * DT_H * float(grp.get("eff", 0.92))
            req = need
            if need > maxe:
                inf.append(dict(asset=aid, component=f"{grp['name']} {vid}", required=need, deliverable=maxe,
                                reason="energy need exceeds charger power x plugged-in time"))
                req = maxe
            draw = np.zeros(BLOCKS)
            room = max(need, need_r) * float(grp.get("battery_headroom", 1.5))   # ASSUMED usable battery capacity
            s = Store(f"{grp['name']} {vid:02d}", "ev", np.zeros(BLOCKS), avail, float(grp.get("eff", 0.92)),
                      draw, draw.copy(), 0.0, np.zeros(K), np.full(K, room), None, unit="kWh in battery",
                      order=order, default="asap", req=[(K - 1, req)],
                      service=f"{req:.0f} kWh by {int(dep_h):02d}:{int(dep_h % 1 * 60):02d}",
                      meta=dict(group=grp["name"], arrive_block=a_b, depart_block=d_b, need_kwh=need,
                                realised_need_kwh=need_r, late_blocks=late, charger_kw=kw))
            st.append(s)
    return Asset(aid, "transport", node, p.get("description", "Fleet depot"),
                 [Fixed("depot auxiliaries", _arr(p["aux_kw"]), _arr(p["aux_kw"]))], st, infeasible=inf)


def battery(aid, node, p, temp, irr, rng):
    """Shared battery (BESS). Charge and discharge are separate decisions; state of charge in kWh."""
    E = float(p["energy_kwh"])
    st = Store("battery", "battery", np.zeros(BLOCKS), np.full(BLOCKS, float(p["charge_kw_max"])),
               float(p["eff_charge"]), np.zeros(BLOCKS), np.zeros(BLOCKS), E * float(p["soc_start"]),
               np.full(BLOCKS, E * float(p["soc_min"])), np.full(BLOCKS, E * float(p["soc_max"])),
               E * float(p["soc_start"]), unit="kWh", default="idle",
               p_dis_max=np.full(BLOCKS, float(p["discharge_kw_max"])), eff_dis=float(p["eff_discharge"]),
               service=f"state of charge {100 * float(p['soc_min']):.0f}-{100 * float(p['soc_max']):.0f} %; "
                       f"returned to {100 * float(p['soc_start']):.0f} % by end of day",
               meta=dict(energy_kwh=E))
    return Asset(aid, "resource", node, p.get("description", "Shared battery"), [], [st])


def pv_plant(aid, node, p, temp, irr, rng):
    a = Asset(aid, "resource", node, p.get("description", "PV plant"), [], [])
    a.pv_kw = a.pv_kw_fc = float(p["kwp"]) * irr * float(p.get("pr", 0.8))
    return a


BUILDERS = dict(industrial=industrial, commercial=commercial, institutional=institutional, municipal=municipal,
                transport=transport, battery=battery, pv=pv_plant)


def build(spec, temp, irr, seed):
    """Build one asset from its configuration entry. `seed` drives only the realised deviations."""
    rng = np.random.default_rng(int(seed))
    return BUILDERS[spec["model"]](spec["id"], spec["node"], spec["params"], np.asarray(temp, float),
                                   np.asarray(irr, float), rng)


# ------------------------------------------------------------------------------------------------ unmanaged control
def default_schedule(st: Store, realised=True, supply=None):
    """The unmanaged (today's) control of one store, simulated against realised (or expected) draws.
    Returns (p kW per block, inventory after each session step, list of hard-constraint breaches)."""
    draw = st.draw if realised else st.draw_fc
    order = st.steps()
    K = len(order)
    p = np.zeros(BLOCKS)
    s = np.zeros(K)
    cur = st.s0
    on = False
    breaches = []
    if st.kind == "ev":
        late = st.meta.get("late_blocks", 0) if realised else 0
        need = st.meta.get("realised_need_kwh", st.req[0][1]) if realised else st.req[0][1]
    for k, t in enumerate(order):
        lo, hi = st.p_min[t], st.p_max[t]
        if st.kind == "battery":
            x = 0.0
        elif st.default == "track":
            x = (st.ref[k] - cur + draw[t]) / st.eff / DT_H
        elif st.default == "hysteresis":
            if cur < st.meta["on_below"]:
                on = True
            elif cur >= st.meta["off_above"]:
                on = False
            x = hi if on else lo
            x = min(x, (st.s_max[k] - cur + draw[t]) / st.eff / DT_H)    # level switch stops the pumps at top level
        elif st.default == "flat":
            n_on = int((st.p_max > 0).sum()) if st.meta.get("shift") else BLOCKS
            x = st.s_end_min / st.eff / (n_on * DT_H) if hi > 0 else 0.0
        elif st.default == "start":
            x = hi if (HOURS[t] >= st.meta["start_hour"] and cur < st.s_end_min - 1e-9) else 0.0
            x = min(x, (st.s_end_min - cur) / st.eff / DT_H)
        elif st.default == "asap":
            x = 0.0 if k < late else min(hi, max(need - cur, 0.0) / st.eff / DT_H)
        else:
            x = 0.0
        x = float(np.clip(x, lo, hi))
        if st.kind == "ev" and k < (st.meta.get("late_blocks", 0) if realised else 0):
            x = 0.0
        if supply is not None and not supply[t]:          # Stage 11B: connection without supply, equipment stops
            x = 0.0
        p[t] = x
        cur = cur + st.eff * x * DT_H - draw[t]
        s[k] = cur
        if cur < st.s_min[k] - 1e-6 or cur > st.s_max[k] + 1e-6:
            breaches.append(int(t))
    return p, s, breaches
