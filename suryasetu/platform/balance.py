"""
Energy balance, settlement and bills.

Energy balance per 15-minute interval (kW, power-averaged; kWh = kW x 0.25)

  without storage
      solar_direct = min(pv, load)                 solar used on site
      export       = pv - solar_direct
      import       = load - solar_direct
      identities:  pv = solar_direct + export ;  load = solar_direct + import

  with storage (charge c >= 0 and discharge d >= 0 at the AC terminals, round-trip losses inside the battery)
      net    = load + c - d - pv ;  import = max(net, 0) ;  export = max(-net, 0)
      soc[t+1] = soc[t] + (c * eta_c - d / eta_d) * dt
      losses   = sum(c - d) * dt - (soc[end] - soc[0])
      solar is never counted twice: solar_to_load + solar_to_battery + export = pv

Settlement (configured per tariff; see config/tariffs.json)
  net_metering    exports offset imports within the billing period at the retail energy rate of the same ToD zone;
                  any surplus is credited at export_rate (period-end settlement)
  net_billing     imports billed at the retail ToD rate, every exported kWh credited at export_rate
  gross_metering  all PV sold at export_rate; all consumption bought at the retail ToD rate

Daily figures are "day-equivalent" values: fixed and demand charges are pro-rated (1/30 of the month) and energy is
priced at the marginal slab for the stated monthly consumption. `monthly_bill` applies the full slab structure.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

BLOCKS = 96
DT_H = 0.25
CFG = Path(__file__).resolve().parent / "config" / "tariffs.json"


@lru_cache(maxsize=1)
def _tariffs() -> dict:
    return {t["id"]: t for t in json.loads(CFG.read_text(encoding="utf-8"))["tariffs"]}


def tariff(tid: str) -> dict:
    t = _tariffs().get(tid)
    if t is None:
        raise KeyError(f"unknown tariff {tid}")
    return t


def tariffs_for(state: str | None = None, category: str | None = None) -> list[dict]:
    return [t for t in _tariffs().values() if (state is None or t["state"] == state) and
            (category is None or t["category"] == category)]


def _block(h):
    return int(round(h * 4))


def _zone_mask(hours) -> np.ndarray:
    """Blocks of a ToD window [from, to); from > to wraps past midnight (e.g. 19:00-02:00)."""
    a, b = _block(hours[0]), _block(hours[1])
    m = np.zeros(BLOCKS, bool)
    if a < b:
        m[a:b] = True
    else:
        m[a:] = True
        m[:b] = True
    return m


def tod_multiplier(t: dict) -> np.ndarray:
    m = np.ones(BLOCKS)
    for zone in ("solar", "peak"):
        z = t.get("tod", {}).get(zone)
        if z:
            m[_zone_mask(z["hours"])] = z["multiplier"]
    return m


def tod_zone(t: dict) -> np.ndarray:
    z = np.array(["normal"] * BLOCKS, dtype=object)
    for zone in ("solar", "peak"):
        q = t.get("tod", {}).get(zone)
        if q:
            z[_zone_mask(q["hours"])] = zone
    return z


def marginal_energy_rate(t: dict, monthly_kwh: float) -> float:
    lo = 0.0
    for upto, rate in t["energy_slabs"]:
        if upto is None or monthly_kwh <= upto:
            return float(rate)
        lo = upto
    return float(t["energy_slabs"][-1][1])


def import_price(t: dict, monthly_kwh: float) -> np.ndarray:
    """Rs/kWh for each interval: marginal slab rate x ToD multiplier."""
    return marginal_energy_rate(t, monthly_kwh) * tod_multiplier(t)


# ---------------------------------------------------------------------------------------------- balance
def balance(load_kw, pv_kw=None, charge_kw=None, discharge_kw=None, eta_c=0.95, eta_d=0.95, soc0_kwh=0.0) -> dict:
    load = np.asarray(load_kw, float)
    n = len(load)
    pv = np.zeros(n) if pv_kw is None else np.asarray(pv_kw, float)
    c = np.zeros(n) if charge_kw is None else np.asarray(charge_kw, float)
    d = np.zeros(n) if discharge_kw is None else np.asarray(discharge_kw, float)
    for name, x in (("load", load), ("pv", pv), ("charge", c), ("discharge", d)):
        if (x < -1e-9).any():
            raise ValueError(f"{name} must be non-negative")
    net = load + c - d - pv
    imp, exp_ = np.clip(net, 0, None), np.clip(-net, 0, None)
    solar_to_load = np.minimum(pv, load)
    solar_to_batt = np.minimum(pv - solar_to_load, c)
    soc = soc0_kwh + np.concatenate([[0.0], np.cumsum((c * eta_c - d / eta_d) * DT_H)])
    e = lambda x: float(np.sum(x) * DT_H)
    losses = e(c - d) - float(soc[-1] - soc[0])
    tot = dict(load_kwh=e(load), pv_kwh=e(pv), import_kwh=e(imp), export_kwh=e(exp_),
               solar_to_load_kwh=e(solar_to_load), solar_to_battery_kwh=e(solar_to_batt),
               charge_kwh=e(c), discharge_kwh=e(d), battery_losses_kwh=losses,
               peak_import_kw=float(imp.max()) if n else 0.0)
    tot["self_consumption_kwh"] = tot["pv_kwh"] - tot["export_kwh"]
    tot["self_consumption_ratio"] = tot["self_consumption_kwh"] / tot["pv_kwh"] if tot["pv_kwh"] > 0 else None
    tot["solar_fraction_of_load"] = tot["solar_to_load_kwh"] / tot["load_kwh"] if tot["load_kwh"] > 0 else None
    solar_export = pv - solar_to_load - solar_to_batt          # what is left of the PV after load and battery
    tot["solar_export_kwh"] = e(solar_export)
    tot["battery_export_kwh"] = tot["export_kwh"] - tot["solar_export_kwh"]
    checks = dict(
        site=abs((tot["import_kwh"] - tot["export_kwh"]) - (tot["load_kwh"] - tot["pv_kwh"] + tot["charge_kwh"]
                                                            - tot["discharge_kwh"])),
        # PV = to load + to battery + exported, interval by interval; the export can never be less than the PV left
        solar_split=float(np.max(solar_export - exp_, initial=0.0)),
        no_double_count=float(np.max(solar_to_load + solar_to_batt - pv, initial=0.0)),
    )
    if (np.minimum(imp, exp_) > 1e-9).any():
        raise AssertionError("import and export in the same interval")
    return dict(series=dict(import_kw=imp, export_kw=exp_, solar_to_load_kw=solar_to_load, soc_kwh=soc),
                totals=tot, checks=checks, balanced=all(v < 1e-6 for v in checks.values()))


# ---------------------------------------------------------------------------------------------- settlement
def settle_day(import_kw, export_kw, t: dict, monthly_kwh: float = 200.0, connected_kw: float = 3.0,
               max_demand_kva: float | None = None, pv_kw=None, load_kw=None) -> dict:
    """Day-equivalent bill (Rs) under the tariff's settlement mode."""
    imp, exp_ = np.asarray(import_kw, float), np.asarray(export_kw, float)
    price = import_price(t, monthly_kwh)
    s = t["settlement"]
    mode, xr = s["mode"], float(s["export_rate_rs_kwh"])
    fixed = t.get("fixed_rs_per_kw_month", 0.0) * connected_kw / 30.0
    md = float(max_demand_kva if max_demand_kva is not None else imp.max() / 0.9)
    demand = t.get("demand_charge_rs_per_kva_month", 0.0) * md / 30.0
    zone = tod_zone(t)
    if mode == "net_metering":
        energy, credit = 0.0, 0.0
        for z in ("solar", "normal", "peak"):
            m = zone == z
            if not m.any():
                continue
            ei, ee = imp[m].sum() * DT_H, exp_[m].sum() * DT_H
            net = ei - ee
            rate = float(price[m].mean())
            energy += max(net, 0.0) * rate
            credit += max(-net, 0.0) * xr          # surplus in a zone credited at the export rate
        energy_cost = energy - credit
    elif mode == "net_billing":
        energy_cost = float((imp * price).sum() * DT_H - (exp_ * xr).sum() * DT_H)
    elif mode == "gross_metering":
        if pv_kw is None or load_kw is None:
            raise ValueError("gross metering needs pv_kw and load_kw")
        energy_cost = float((np.asarray(load_kw) * price).sum() * DT_H - (np.asarray(pv_kw) * xr).sum() * DT_H)
    else:
        raise ValueError(mode)
    return dict(mode=mode, energy_rs=float(energy_cost), fixed_rs=float(fixed), demand_rs=float(demand),
                total_rs=float(energy_cost + fixed + demand), max_demand_kva=md, label=t.get("label", "ASSUMED"),
                basis="day-equivalent (fixed and demand charges pro-rated 1/30)")


def monthly_bill(t: dict, import_kwh: float, export_kwh: float = 0.0, connected_kw: float = 3.0,
                 max_demand_kva: float = 0.0) -> dict:
    """Full slab bill for one month, energy netted under net metering (no ToD split at monthly resolution)."""
    s = t["settlement"]
    billed = import_kwh - export_kwh if s["mode"] == "net_metering" else import_kwh
    surplus = max(-billed, 0.0)
    billed = max(billed, 0.0)
    energy, lo, rows = 0.0, 0.0, []
    for upto, rate in t["energy_slabs"]:
        top = billed if upto is None else min(billed, upto)
        q = max(top - lo, 0.0)
        if q > 0:
            energy += q * rate
            rows.append(dict(kwh=q, rate=rate))
        if upto is None or billed <= upto:
            break
        lo = upto
    credit = (surplus if s["mode"] == "net_metering" else export_kwh) * s["export_rate_rs_kwh"]
    fixed = t.get("fixed_rs_per_kw_month", 0.0) * connected_kw
    demand = t.get("demand_charge_rs_per_kva_month", 0.0) * max_demand_kva
    return dict(energy_rs=energy, slabs=rows, export_credit_rs=credit, fixed_rs=fixed, demand_rs=demand,
                total_rs=energy - credit + fixed + demand, billed_kwh=billed)
