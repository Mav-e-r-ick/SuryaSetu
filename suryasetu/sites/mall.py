"""
Mall HVAC and flexibility model (WP4).

One conditioned zone, first-order RC, exact over each 15-minute step for constant inputs:

    T[t+1] = a_t T[t] + (1 - a_t) (Tout_t + R_t Qint_t - R_t Qs_t),     a_t = exp(-dt / (R_t C)),  R_t = 1 / UA_t

  C        effective heat capacity: 165 kJ/(m2 K) x floor area (EN ISO 13790 Table 12, class Medium)      A-MALL-03
  UA_t     envelope conductance (calibrated, A-MALL-13) + outdoor-air conductance while open: ASHRAE 62.1 mall
           common areas, 3.8 L/s per person + 0.3 L/s per m2 (A-MALL-05)
  Qint_t   sensible gains: occupants 73 W each (A-MALL-04) x the opening-hours occupancy profile (A-MALL-08),
           80 % of the non-HVAC electric load (A-MALL-09), solar through an effective aperture (A-MALL-10)
  Qs_t     sensible cooling = plant cooling - latent load served - thermal-storage charging + discharging

The chiller plant (chiller + chilled-water pumps + cooling-tower fans, ratings from Surya300) turns cooling into
electric power with a rated COP (A-MALL-06) and a part-load curve (A-MALL-07): a convex piecewise-linear electric
power for each cooling level, so the same curve is exact in the optimiser (P >= every segment line) and here.
Latent load (occupants 59 W each and outdoor-air moisture above 24 C / 55 % RH, A-MALL-11) is removed whenever the
mall is open; it is not flexible. Optional chilled-water thermal storage. The non-HVAC electric load (lighting,
escalators, lifts, IT, refrigeration, tenants) is a fixed profile: not flexible here.

Comfort: 23.0-25.5 C while open (A-MALL-01); the usual controller holds 24 C (A-MALL-02) from opening to closing.

Flexibility envelope: for a reduction of plant power from a given time, how long until the comfort band binds
(with and without pre-cooling). The optimiser uses the model's own constraints; the envelope explains them.

Provenance: the zone and plant are a MODEL. For the Surya300 malls the envelope conductance and the non-HVAC profile
are calibrated to the package's synthetic load (SYNTHETIC); other parameters come from the cited benchmarks or are
ASSUMED (data/catalogue/ASSUMPTIONS_REGISTER.csv, A-MALL-*).
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, replace
from functools import lru_cache

import numpy as np

N, DT = 96, 0.25
H = np.arange(N) * DT
MODEL = "mall-rc/1"

COMFORT_C = (23.0, 25.5)                    # A-MALL-01
SETPOINT_C = 24.0                           # A-MALL-02
CM_J_PER_M2K = 165_000.0                    # A-MALL-03
OCC_SENSIBLE_W, OCC_LATENT_W = 73.0, 59.0   # A-MALL-04
RP_LS_PERSON, RA_LS_M2 = 3.8, 0.3           # A-MALL-05
COP_RATED = 5.4                             # A-MALL-06
PART_LOAD = ((0.25, 1.20), (0.50, 1.18), (0.75, 1.10), (1.00, 1.00))   # A-MALL-07: (load fraction, COP / rated COP)
OCCUPANCY_POINTS = ((0.0, 0.30), (2.0, 0.60), (5.0, 0.70), (7.0, 1.00), (9.0, 1.00), (11.0, 0.50))  # A-MALL-08: (h after opening, share)
HEAT_TO_ZONE = 0.80                         # A-MALL-09
SOLAR_APERTURE_M2_PER_M2 = 0.01             # A-MALL-10
INDOOR_RH = 0.55                            # A-MALL-11
PRECOOL_H = 3.0                             # A-MALL-12
TES_LOSS_PER_H = 0.005                      # A-MALL-14
RHO_AIR, CP_AIR, H_FG, P_ATM = 1.2, 1.006, 2501.0, 101.325     # kg/m3, kJ/(kg K), kJ/kg, kPa (physical constants)
MUMBAI = (19.076, 72.878)


def humidity_ratio(t_c, rh):
    """kg water / kg dry air at temperature t_c and relative humidity rh (0-1); Magnus saturation pressure."""
    pws = 0.61094 * np.exp(17.625 * np.asarray(t_c, float) / (np.asarray(t_c, float) + 243.04))
    pw = rh * pws
    return 0.622 * pw / (P_ATM - pw)


W_IN = float(humidity_ratio(SETPOINT_C, INDOOR_RH))


@dataclass(frozen=True)
class Mall:
    site_id: str
    area_m2: float
    occupants: float                 # design (peak) occupancy
    open_h: float
    close_h: float
    chiller_kw: float                # rated electric input of the chillers
    aux_kw: float                    # chilled-water pumps + cooling-tower fans (rated), scale with the chiller
    ua_env_kw_c: float               # envelope and infiltration conductance (kW/K)
    base_kw: tuple = tuple([0.0] * N)    # non-HVAC electric load profile (kW), not flexible
    cop_rated: float = COP_RATED
    comfort_c: tuple = COMFORT_C
    setpoint_c: float = SETPOINT_C
    tes_kwh_th: float = 0.0
    tes_kw_th: float = 0.0
    pv_kwp: float = 0.0
    inverter_kw: float = 0.0
    lat: float = MUMBAI[0]
    lon: float = MUMBAI[1]
    sources: dict = field(default_factory=dict, compare=False, hash=False)

    @property
    def c_kwh_c(self) -> float:
        return CM_J_PER_M2K * self.area_m2 / 3.6e6

    @property
    def qc_rated_kw(self) -> float:
        return self.chiller_kw * self.cop_rated

    @property
    def plant_rated_kw(self) -> float:
        return self.chiller_kw + self.aux_kw

    def open_mask(self) -> np.ndarray:
        return (H >= self.open_h) & (H < self.close_h)

    def occupancy(self) -> np.ndarray:
        x, y = zip(*OCCUPANCY_POINTS)
        span = self.close_h - self.open_h
        k = np.asarray(x) * span / x[-1]
        return np.where(self.open_mask(), np.interp(H - self.open_h, k, y), 0.0)

    def to_params(self) -> dict:
        d = asdict(self)
        d.pop("sources")
        d["base_kw"] = [round(float(v), 3) for v in self.base_kw]
        d["comfort_c"] = list(self.comfort_c)
        d["model"] = MODEL
        return d


def planner_params(m: Mall, policy: str = "comfort_neutral", **extra) -> dict:
    """Parameters of the planner's chiller-plant asset (suryasetu/product/planner.py routes on model == MODEL).
    policy: comfort_neutral (default: on average no warmer than usual while open) or comfort_band (anywhere in the
    band: running warmer is a set-point change and its energy is reported as avoided). The generic chiller keys
    are kept for the other product views."""
    p = m.to_params()
    p.update(open_from=int(m.open_h), open_to=int(m.close_h), precool_h=PRECOOL_H, setpoint_c=m.setpoint_c,
             min_c=m.comfort_c[0], max_c=m.comfort_c[1], cop=m.cop_rated, policy=policy, **extra)
    return p


def from_params(p: dict) -> Mall:
    keep = {k: p[k] for k in Mall.__dataclass_fields__ if k in p and k != "sources"}
    keep["base_kw"] = tuple(float(v) for v in keep.get("base_kw", [0.0] * N))
    keep["comfort_c"] = tuple(keep.get("comfort_c", COMFORT_C))
    return Mall(**keep)


# ---------------------------------------------------------------------------------------------- plant curve
def plant_points(m: Mall):
    """(cooling kW_th, plant electric kW) breakpoints, starting at (0, 0). Convex: COP falls as load rises."""
    q = [0.0] + [f * m.qc_rated_kw for f, _ in PART_LOAD]
    p = [0.0] + [m.plant_rated_kw * f / mult for f, mult in PART_LOAD]
    return np.array(q), np.array(p)


def plant_kw(m: Mall, qc) -> np.ndarray:
    q, p = plant_points(m)
    return np.interp(np.clip(np.asarray(qc, float), 0, q[-1]), q, p)


def cooling_kw(m: Mall, plant) -> np.ndarray:
    q, p = plant_points(m)
    return np.interp(np.clip(np.asarray(plant, float), 0, p[-1]), p, q)


def plant_segments(m: Mall):
    """Lines (slope, intercept) with plant >= slope * cooling + intercept for every segment: exact for a convex curve."""
    q, p = plant_points(m)
    s = np.diff(p) / np.diff(q)
    return [(float(s[k]), float(p[k] - s[k] * q[k])) for k in range(len(s))]


# ---------------------------------------------------------------------------------------------- zone drive
def drive(m: Mall, temp_c, ghi_wm2=None, qv_g_kg=None) -> dict:
    """Per-step coefficients for T[t+1] = a T[t] + c - d Qs, and the gains, latent load and conductance behind them."""
    tout = np.asarray(temp_c, float)
    op = m.open_mask()
    people = m.occupants * m.occupancy()
    vent_m3s = np.where(op, RP_LS_PERSON * people + RA_LS_M2 * m.area_m2, 0.0) / 1000.0
    mdot = RHO_AIR * vent_m3s
    ua = m.ua_env_kw_c + mdot * CP_AIR
    ghi = np.zeros(N) if ghi_wm2 is None else np.clip(np.asarray(ghi_wm2, float), 0, None)
    gains = people * OCC_SENSIBLE_W / 1000 + HEAT_TO_ZONE * np.asarray(m.base_kw, float) + SOLAR_APERTURE_M2_PER_M2 * m.area_m2 * ghi / 1000
    lat = people * OCC_LATENT_W / 1000
    if qv_g_kg is not None:
        q = np.asarray(qv_g_kg, float) / 1000
        w_out = q / (1 - q)
        lat = lat + mdot * H_FG * np.clip(w_out - W_IN, 0, None)
    lat_served = np.minimum(lat, m.qc_rated_kw)
    a = np.exp(-DT * ua / m.c_kwh_c)
    d = (1 - a) / ua
    c = (1 - a) * (tout + gains / ua)
    return dict(tout=tout, open=op, people=people, ua=ua, gains=gains, latent=lat, latent_served=lat_served, a=a, c=c, d=d,
                humidity="NASA POWER specific humidity" if qv_g_kg is not None else "not given: outdoor-air latent load not modelled")


def usual(m: Mall, drv: dict, t0: float, early_start_h: float = 0.0) -> dict:
    """Usual control: from opening to closing hold the setpoint (capacity permitting); off while closed.
    early_start_h > 0: the thermostat is switched on that many hours before opening (a better-run baseline, used as a
    sensitivity; the Surya300 package load has no early start)."""
    T = np.empty(N + 1)
    T[0] = t0
    qs = np.zeros(N)
    qc = np.zeros(N)
    on = np.asarray(drv["open"], bool)
    if early_start_h > 0:
        on = on | ((H - (m.open_h - early_start_h)) % 24 < early_start_h)
    for i in range(N):
        if on[i]:
            need = (drv["a"][i] * T[i] + drv["c"][i] - m.setpoint_c) / drv["d"][i]
            qs[i] = float(np.clip(need, 0.0, m.qc_rated_kw - drv["latent_served"][i]))
            qc[i] = qs[i] + drv["latent_served"][i]
        T[i + 1] = drv["a"][i] * T[i] + drv["c"][i] - drv["d"][i] * qs[i]
    return dict(temp_c=T, qs=qs, qc=qc, plant_kw=plant_kw(m, qc))


def periodic_t0(m: Mall, drv: dict, t0: float | None = None, cycles: int = 4, early_start_h: float = 0.0) -> float:
    """Start-of-day zone temperature that repeats itself under usual control (a warm-up over the same day)."""
    t = m.setpoint_c if t0 is None else t0
    for _ in range(cycles):
        t = float(usual(m, drv, t, early_start_h)["temp_c"][-1])
    return t


def simulate(m: Mall, drv: dict, t0: float, qc, tes_ch=None, tes_dis=None, soc0: float = 0.0) -> dict:
    """Zone, plant and storage for given plant cooling and storage flows. Returns temperatures, plant power and the
    heat balance (each term in kWh over the day; residual ~ 0)."""
    qc = np.asarray(qc, float)
    ch = np.zeros(N) if tes_ch is None else np.asarray(tes_ch, float)
    dis = np.zeros(N) if tes_dis is None else np.asarray(tes_dis, float)
    lat = np.where(qc > 0, np.minimum(drv["latent_served"], qc), 0.0)
    qs = qc - lat - ch + dis
    T = np.empty(N + 1)
    T[0] = t0
    soc = np.empty(N + 1)
    soc[0] = soc0
    for i in range(N):
        T[i + 1] = drv["a"][i] * T[i] + drv["c"][i] - drv["d"][i] * qs[i]
        soc[i + 1] = soc[i] * (1 - TES_LOSS_PER_H * DT) + (ch[i] - dis[i]) * DT
    return dict(temp_c=T, qs=qs, qc=qc, latent=lat, plant_kw=plant_kw(m, qc), soc_kwh=soc,
                heat_balance=heat_balance(m, drv, T, qs))


def heat_balance(m: Mall, drv: dict, T, qs) -> dict:
    """Zone heat balance over the day, integrating the exact exponential response within each step."""
    T = np.asarray(T, float)
    teq = drv["tout"] + (drv["gains"] - qs) / drv["ua"]
    tau = m.c_kwh_c / drv["ua"]
    tbar = teq + (T[:-1] - teq) * (1 - drv["a"]) * tau / DT           # mean zone temperature within each step
    env = float(np.sum(drv["ua"] * (drv["tout"] - tbar)) * DT)
    gains = float(np.sum(drv["gains"]) * DT)
    cool = float(np.sum(qs) * DT)
    stored = m.c_kwh_c * float(T[-1] - T[0])
    return dict(envelope_and_air_kwh=env, gains_kwh=gains, sensible_cooling_kwh=cool, stored_kwh=stored,
                residual_kwh=env + gains - cool - stored)


# ---------------------------------------------------------------------------------------------- flexibility envelope
def envelope(m: Mall, drv: dict, t0: float, start_h: float, fractions=(0.1, 0.25, 0.5, 0.75, 1.0), precool: bool = False) -> list:
    """For each reduction (a share of the usual plant power at start_h, held as fixed kW), minutes until the zone
    leaves the comfort band (or until closing), and the plant energy reduced. precool: the zone starts the window at
    the bottom of the band (if the plant could get it there before start_h)."""
    base = usual(m, drv, t0)
    k = int(round(start_h * 4))
    if not (0 <= k < N) or not drv["open"][k]:
        raise ValueError(f"start {start_h} h is outside opening hours")
    out = []
    for f in fractions:
        dp = f * float(base["plant_kw"][k])
        T = float(m.comfort_c[0]) if precool else float(base["temp_c"][k])
        kwh, steps = 0.0, 0
        for i in range(k, N):
            if not drv["open"][i]:
                break
            p_min = float(plant_kw(m, drv["latent_served"][i]))
            p = max(p_min, float(base["plant_kw"][i]) - dp)
            qs = float(cooling_kw(m, p)) - drv["latent_served"][i]
            t1 = drv["a"][i] * T + drv["c"][i] - drv["d"][i] * qs
            if t1 > m.comfort_c[1] + 1e-9:
                break
            kwh += (float(base["plant_kw"][i]) - p) * DT
            T, steps = t1, steps + 1
        out.append(dict(reduction_share=f, reduction_kw=round(dp, 1), minutes=steps * 15, plant_kwh_reduced=round(kwh, 1),
                        precooled=precool, binds="comfort band" if (k + steps < N and drv["open"][min(k + steps, N - 1)]) else "closing"))
    return out


def envelope_start(m: Mall, drv: dict, base: dict) -> int:
    """Slot to quote the envelope from: the usual plant's highest power once the zone has settled at the setpoint
    (the start-up pull-down, when the zone is still above the band, is no flexibility)."""
    settled = drv["open"] & (base["temp_c"][:-1] <= m.setpoint_c + 0.05)
    if not settled.any():
        settled = drv["open"]
    return int(np.argmax(np.where(settled, base["plant_kw"], -1.0)))


# ---------------------------------------------------------------------------------------------- PV
def pv_kw(m: Mall, ghi_wm2, temp_c, day_of_year: int) -> np.ndarray:
    from ..platform.solar import pv_ac_kw
    return np.minimum(pv_ac_kw(np.asarray(ghi_wm2, float), np.asarray(temp_c, float), day_of_year, m.pv_kwp, m.lat, m.lon),
                      m.inverter_kw or np.inf)


# ---------------------------------------------------------------------------------------------- Surya300 malls
def _slope(x, y):
    A = np.c_[np.ones_like(x), x]
    return float(np.linalg.lstsq(A, y, rcond=None)[0][1])


@lru_cache(maxsize=16)
def from_surya300(sid: str) -> Mall:
    """A Surya300 mall (SYNTHETIC attributes and equipment ratings). Calibrated to the package's own load
    (A-MALL-13): the envelope conductance so that the usual plant power responds to outdoor temperature during
    opening hours as the package load does, and the non-HVAC profile as the package load minus the usual plant."""
    from ..s300 import service as SV
    run = SV.compute({})
    sd = SV.site_detail(run, sid)
    s = sd["site"]
    if s["category"] != "Mall":
        raise ValueError(f"{sid} is a {s['category']}, not a mall")
    eq = {e["equipment"]: float(e["rated_kw"]) for e in sd["equipment"]}
    days = list(run.model.dates)
    L, T, G = [], [], []
    for d in days:
        x = SV.site_day(run, sid, d)
        L.append(np.asarray(x["load_kw"], float))
        T.append(np.asarray(x["weather"]["temp_c"], float))
        G.append(np.asarray(x["weather"]["ghi_wm2"], float))
    L, T, G = np.array(L), np.array(T), np.array(G)
    m = Mall(site_id=sid, area_m2=float(s["area_m2"]), occupants=float(s["occupants"]), open_h=float(s["opening"]),
             close_h=float(s["closing"]), chiller_kw=eq["Chiller"], aux_kw=eq.get("Pumps", 0.0) + eq.get("Tower fans", 0.0),
             ua_env_kw_c=100.0, base_kw=tuple(np.full(N, float(L.mean()))), pv_kwp=float(s.get("dc_kwp") or 0.0),
             inverter_kw=float(s.get("ac_kw") or 0.0))
    op = m.open_mask()
    target = _slope(T[:, op].ravel(), L[:, op].ravel())

    def plants(mm):
        out = []
        for j in range(len(days)):
            drv = drive(mm, T[j], G[j])
            out.append(usual(mm, drv, periodic_t0(mm, drv, cycles=2))["plant_kw"])
        return np.array(out)

    lo, hi = 5.0, 2000.0
    for _ in range(4):                                       # base <-> plant fixed point; UA by bisection inside
        for _ in range(18):
            mid = 0.5 * (lo + hi)
            P = plants(replace(m, ua_env_kw_c=mid))
            if _slope(T[:, op].ravel(), P[:, op].ravel()) < target:
                lo = mid
            else:
                hi = mid
        m = replace(m, ua_env_kw_c=0.5 * (lo + hi))
        base = np.clip((L - plants(m)).mean(axis=0), 0.0, None)
        m = replace(m, base_kw=tuple(float(v) for v in base))
        lo, hi = 0.5 * m.ua_env_kw_c, 2.0 * m.ua_env_kw_c
    P = plants(m)
    fit = dict(package_days=f"{days[0]}..{days[-1]}", target_slope_kw_per_c=round(target, 2),
               model_slope_kw_per_c=round(_slope(T[:, op].ravel(), P[:, op].ravel()), 2),
               residual_mean_kw=round(float((L - P - np.asarray(m.base_kw)).mean()), 2),
               residual_rmse_kw=round(float(np.sqrt(((L - P - np.asarray(m.base_kw)) ** 2).mean())), 1),
               base_min_kw=round(float(min(m.base_kw)), 1))
    src = dict(attributes="SYNTHETIC: Surya300 site and equipment ratings", calibration="SYNTHETIC: fitted to the package load (A-MALL-13)",
               fit=fit, benchmarks="A-MALL-01..12, 14 (data/catalogue/ASSUMPTIONS_REGISTER.csv)")
    return replace(m, sources=src)


def summary(m: Mall) -> dict:
    """Headline parameters, as displayed and logged."""
    return dict(model=MODEL, site_id=m.site_id, area_m2=m.area_m2, occupants=m.occupants, opening=[m.open_h, m.close_h],
                heat_capacity_kwh_per_c=round(m.c_kwh_c, 1), envelope_ua_kw_per_c=round(m.ua_env_kw_c, 1),
                time_constant_closed_h=round(m.c_kwh_c / m.ua_env_kw_c, 2), plant_rated_kw=round(m.plant_rated_kw, 1),
                cooling_rated_kw_th=round(m.qc_rated_kw, 1), cop_rated=m.cop_rated, comfort_c=list(m.comfort_c),
                setpoint_c=m.setpoint_c, tes_kwh_th=m.tes_kwh_th, pv_kwp=m.pv_kwp, sources=m.sources)
