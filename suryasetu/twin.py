"""
Digital twin of one distribution transformer (DT #4417, 250 kVA) and the 150 homes behind it.

The twin generates:
  * weather (ambient temperature, irradiance) for a run of summer days
  * an IEX-shaped day-ahead price curve, 96 blocks
  * per-home non-flexible base load and rooftop-solar output
  * per-home flexible devices (water pump, geyser, inverter-battery charger, EV, AC) with
    their physical state models and their *baseline* (today's) behaviour

Real data can replace the synthetic inputs: see `load_price_csv` and `load_weather_csv`.
All synthetic parameters are [ASSUME] in config.py terms.
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .config import BLOCKS, DT_H, Config, block_of

T = np.arange(BLOCKS)
HOUR = T * DT_H  # block start, hours


# ----------------------------------------------------------------------------- weather & price
def weather_day(rng: np.random.Generator, tmax: float, tmin: float, cloud: float):
    """Ambient temperature (deg C) and clear-sky-scaled irradiance factor (0..1), 96 blocks."""
    # temperature: min at 05:30, max at 15:00 (Jaipur summer shape)
    h = HOUR + 0.125
    phase = np.where((h >= 5.5) & (h < 15.0), (h - 5.5) / 9.5, np.nan)
    rise = 0.5 - 0.5 * np.cos(np.pi * np.nan_to_num(phase))
    after = np.where(h >= 15.0, (h - 15.0) / 14.5, np.where(h < 5.5, (h + 9.0) / 14.5, 0))
    fall = 0.5 + 0.5 * np.cos(np.pi * after)
    shape = np.where((h >= 5.5) & (h < 15.0), rise, fall)
    temp = tmin + (tmax - tmin) * shape + rng.normal(0, 0.3, BLOCKS)
    # irradiance factor: sunrise 05:45, sunset 19:15, peak ~12:30
    sun = np.clip(np.sin(np.pi * (h - 5.75) / 13.5), 0, None) ** 1.25
    irr = sun * (1 - cloud) * rng.uniform(0.95, 1.0, BLOCKS)
    return temp, irr


def price_day(rng: np.random.Generator, evening_level: float = 9.8, midday_level: float = 2.3):
    """IEX DAM-shaped price curve (Rs/kWh). Midday solar trough, evening/late-night peak.
    Shape follows the deck: noon surplus (Rs 0-1.85 on extreme days), >Rs 9 after sunset."""
    h = HOUR + 0.125
    p = np.empty(BLOCKS)
    for i, x in enumerate(h):
        if x < 5.5:
            v = 7.8 - 0.4 * x / 5.5
        elif x < 9.0:
            v = 7.4 - (7.4 - midday_level - 0.6) * (x - 5.5) / 3.5
        elif x < 16.0:
            v = midday_level + 0.6 * math.cos(np.pi * (x - 9.0) / 7.0) ** 2 * (x < 10 or x > 15)
        elif x < 18.5:
            v = midday_level + (evening_level - midday_level) * (x - 16.0) / 2.5
        elif x < 23.0:
            v = evening_level
        else:
            v = evening_level - 1.5 * (x - 23.0)
        p[i] = v
    p = p + rng.normal(0, 0.12, BLOCKS)
    return np.clip(p, 0.0, 10.0)  # exchange price ceiling Rs 10/kWh


def load_price_csv(path: str | Path) -> np.ndarray:
    """Load a real 96-block IEX price file: columns `block,price_rs_kwh` (Rs/kWh, or Rs/MWh if >100)."""
    vals = []
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            vals.append(float(row["price_rs_kwh"]))
    arr = np.array(vals[:BLOCKS])
    return arr / 1000 if arr.max() > 100 else arr


def load_weather_csv(path: str | Path):
    """Load hourly or 15-min weather: columns `temp_c,irr_frac` (irr_frac = GHI / 1000)."""
    t, g = [], []
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            t.append(float(row["temp_c"]))
            g.append(float(row["irr_frac"]))
    t, g = np.array(t), np.array(g)
    if len(t) == 24:
        t, g = np.repeat(t, 4), np.repeat(g, 4)
    return t[:BLOCKS], g[:BLOCKS]


# ----------------------------------------------------------------------------- devices
@dataclass
class Device:
    kind: str                    # pump | geyser | inverter | ev | ac
    home: int
    p_max: float                 # kW electrical
    params: dict = field(default_factory=dict)
    baseline_kw: np.ndarray = None   # today's behaviour, 96 blocks


@dataclass
class Home:
    idx: int
    name: str
    base_scale: float
    rooftop_kwp: float
    rules: dict
    devices: list = field(default_factory=list)


def _base_shape():
    """Non-flexible household load shape, kW per home (fans, lights, fridge, TV, cooking, coolers)."""
    h = HOUR + 0.125
    s = np.interp(
        h,
        [0, 4, 5.5, 7, 9, 12, 15, 17, 18.25, 19.0, 20.0, 22, 23, 24],
        [0.40, 0.35, 0.36, 0.46, 0.42, 0.37, 0.36, 0.42, 0.60, 0.70, 0.72, 0.62, 0.50, 0.42],
    )
    return s


BASE_SHAPE = _base_shape()


def _window(start_h: float, end_h: float) -> np.ndarray:
    a, b = int(round(start_h * 4)), int(round(end_h * 4))
    m = np.zeros(BLOCKS, bool)
    if a <= b:
        m[a:b] = True
    else:
        m[a:] = True
        m[:b] = True
    return m


def _spread(total: float, start_h: float, end_h: float) -> np.ndarray:
    m = _window(start_h, end_h).astype(float)
    return total * m / m.sum()


def _run_at(p: float, energy: float, start_h: float) -> np.ndarray:
    """Baseline appliance run: full power from start until `energy` is delivered."""
    out = np.zeros(BLOCKS)
    k = int(round(start_h * 4)) % BLOCKS
    left = energy
    while left > 1e-9:
        e = min(p * DT_H, left)
        out[k] += e / DT_H
        left -= e
        k = (k + 1) % BLOCKS
    return out


def build_fleet(cfg: Config, rng: np.random.Generator | None = None):
    """Create the 150 homes and their devices. Deterministic for a given seed."""
    f = cfg.fleet
    rng = rng or np.random.default_rng(f.seed)
    homes: list[Home] = []
    names = ["Meena"] + [f"Home {i:03d}" for i in range(1, f.homes)]
    for i in range(f.homes):
        h = Home(
            idx=i,
            name=names[i],
            base_scale=float(np.clip(rng.lognormal(0.0, 0.32), 0.45, 2.4)),
            rooftop_kwp=f.rooftop_kwp if rng.random() < f.p_rooftop else 0.0,
            rules={},
        )
        own = {
            "pump": rng.random() < f.p_pump,
            "geyser": rng.random() < f.p_geyser,
            "inverter": rng.random() < f.p_inverter,
            "ev": rng.random() < f.p_ev,
            "ac": rng.random() < f.p_ac,
        }
        if i == 0:  # Meena, Jaipur [DECK slide 6]: pump, geyser, AC; "tank full by 7 AM, AC <= 27 C"
            own = {"pump": True, "geyser": True, "inverter": True, "ev": False, "ac": True}
            h.rooftop_kwp = 0.0

        if own["pump"]:
            e = rng.uniform(0.35, 0.80)                       # kWh pumping per day
            draw = (_spread(0.48 * e, 6.0, 9.0) + _spread(0.12 * e, 12.0, 14.0)
                    + _spread(0.40 * e, 18.0, 22.0)) * 1.0
            start_m = rng.uniform(5.75, 6.5)
            start_e = rng.uniform(17.5, 21.0)                # water arrives / habit
            base = _run_at(0.75, 0.45 * e, start_m) + _run_at(0.75, 0.55 * e, start_e)
            lvl0 = 0.55 * e
            lvl = lvl0 + np.cumsum(base * DT_H - draw)
            cap = max(1.15 * (lvl.max() - min(lvl.min(), 0)), 1.25 * e)
            lvl0 = lvl0 - min(lvl.min(), 0) + 0.05 * cap
            rules = {"min_frac": 0.10}
            if i == 0:
                rules["full_by_block"] = block_of(7)          # "tank full by 7 AM"
            h.devices.append(Device("pump", i, 0.75, dict(
                cap_kwh=cap, l0=lvl0, draw=draw, **rules), base))
        if own["geyser"]:
            cap = rng.uniform(0.9, 1.4)                       # stored heat above mains, kWh
            use = rng.uniform(0.35, 0.75) if (rng.random() < 0.5 or i == 0) else 0.15
            draw = _spread(0.4 * use, 7.0, 8.0) + _spread(0.6 * use, 19.5, 21.0)
            base = _run_at(2.0, 0.4 * use + 0.08, 6.5) + _run_at(2.0, 0.6 * use + 0.10,
                                                                  rng.uniform(18.5, 20.0))
            h.devices.append(Device("geyser", i, 2.0, dict(
                cap_kwh=cap, e0=0.25 * cap, loss=0.006, draw=draw, ready_block=block_of(19, 30)), base))
        if own["inverter"]:
            cap = rng.uniform(1.4, 2.0)                       # usable battery kWh
            drain = rng.uniform(0.6, 1.1)                     # night backup + standby, kWh/day
            dr = _spread(0.75 * drain, 0.0, 5.0) + _spread(0.25 * drain, 9.0, 17.0)
            base = _run_at(0.30, 0.45 * drain / 0.85, rng.uniform(5.0, 6.0)) + \
                _run_at(0.30, 0.55 * drain / 0.85, rng.uniform(17.0, 21.0))
            h.devices.append(Device("inverter", i, 0.30, dict(
                cap_kwh=cap, soc0=0.70 * cap, drain=dr, eta=0.85, ready_block=block_of(18),
                ready_frac=0.60), base))   # at least as ready as today's habit
        if own["ev"]:
            three_w = rng.random() < 0.5
            p = 1.2 if three_w else 0.6
            need = rng.uniform(4.5, 6.5) if three_w else rng.uniform(1.2, 2.2)
            arrive = rng.uniform(18.0, 21.5)
            midday = rng.random() < (0.6 if three_w else 0.4)  # parked at home at midday
            avail = _window(arrive, 7.5)
            if midday:
                avail |= _window(12.0, 16.0)
            base = _run_at(p, need, arrive)
            h.devices.append(Device("ev", i, p, dict(
                need_kwh=need, avail=avail, depart_block=block_of(7, 30),
                three_wheeler=three_w), base))
        if own["ac"]:
            tset = 25.0 if i != 0 else 25.5
            comfort = 27.0 if i == 0 else tset + rng.choice([1.0, 1.5])
            h.devices.append(Device("ac", i, 1.6, dict(
                ua=rng.uniform(0.10, 0.14), c=rng.uniform(0.55, 0.75), cop=3.0,
                tset=tset, tmax=comfort, occ=_window(18.0, 8.0), allow=_window(15.5, 8.0)),
                None))
        homes.append(h)
    return homes


# ----------------------------------------------------------------------------- baseline physics
def ac_baseline(dev: Device, temp_out: np.ndarray, t0: float | None = None):
    """Today's AC: thermostat holds tset whenever the room is occupied (18:00-08:00)."""
    pr = dev.params
    T_in = t0 if t0 is not None else 30.0
    p = np.zeros(BLOCKS)
    tin = np.zeros(BLOCKS)
    for k in range(BLOCKS):
        gain = pr["ua"] * (temp_out[k] - T_in)                   # kW thermal
        if pr["occ"][k]:
            need = (T_in - pr["tset"]) * pr["c"] / DT_H + gain   # thermal kW to hit setpoint
            p[k] = float(np.clip(need / pr["cop"], 0, dev.p_max))
        T_in = T_in + DT_H / pr["c"] * (gain - pr["cop"] * p[k])
        tin[k] = T_in
    return p, tin


def ac_warm_start(dev: Device, temp_out: np.ndarray):
    """Room temperature at 00:00 after a baseline night (two passes to settle)."""
    _, tin = ac_baseline(dev, temp_out, 30.0)
    _, tin = ac_baseline(dev, temp_out, tin[-1])
    return float(tin[-1])


@dataclass
class DayInputs:
    temp: np.ndarray
    irr: np.ndarray
    price: np.ndarray
    base_kw: np.ndarray        # per home non-flex load, shape (homes, 96)
    solar_kw: np.ndarray       # per home PV output, shape (homes, 96)


def day_inputs(cfg: Config, homes, rng, tmax, tmin, cloud, price=None, temp=None, irr=None,
               weekend=False, noise=0.10):
    if temp is None or irr is None:
        temp, irr = weather_day(rng, tmax, tmin, cloud)
    price = price if price is not None else price_day(rng)
    n = len(homes)
    cool = 0.018 * np.clip(temp - 30.0, 0, None)                 # coolers / fans with heat
    wk = 1.06 if weekend else 1.0
    base = np.zeros((n, BLOCKS))
    sol = np.zeros((n, BLOCKS))
    for h in homes:
        eps = rng.normal(0, noise, BLOCKS)
        base[h.idx] = np.clip(cfg.fleet.base_mult * h.base_scale * (BASE_SHAPE * wk + cool) * (1 + eps), 0.05, None)
        sol[h.idx] = 0.78 * h.rooftop_kwp * irr
    return DayInputs(temp, irr, price, base, sol)


def baseline_profiles(homes, d: DayInputs):
    """Per-device baseline kW (today's behaviour) for this day."""
    prof = {}
    for h in homes:
        for j, dev in enumerate(h.devices):
            if dev.kind == "ac":
                p, _ = ac_baseline(dev, d.temp, ac_warm_start(dev, d.temp))
                prof[(h.idx, j)] = p
            else:
                prof[(h.idx, j)] = dev.baseline_kw.copy()
    return prof


def dt_net_kw(homes, d: DayInputs, dev_kw: dict) -> np.ndarray:
    net = d.base_kw.sum(0) - d.solar_kw.sum(0)
    for v in dev_kw.values():
        net = net + v
    return net
