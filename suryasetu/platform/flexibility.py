"""
Flexibility inventory for one facility: three tiers, never mixed.

  theoretical     every non-critical device whose energy could move in time within its own physical limits
  controllable    ... and that has a compatible controller (relay / smart plug / OCPP charger / inverter-BMS / BMS)
                  whose connector is reachable
  approved        ... and that the customer has approved (an active standing permission, or an approved
                  recommendation for the day)

Per asset: rated power, energy requirement, duration, earliest start, latest completion, window, interruptibility,
minimum on / off, customer constraints, controller availability, response basis and confidence. No response
probability is invented: the expected response of an approved, controllable asset is 100 % of its plan and is
re-measured afterwards by M&V; 'confidence' only grades the data behind the asset parameters.
"""
from __future__ import annotations

import numpy as np

from .scheduler import BLOCKS, DT_H, _mask, habitual

CONF = {"MEASURED": "high", "USER_ENTERED": "medium", "ESTIMATED": "low", "MODELLED": "medium"}
EVENING = (72, 92)        # 18:00-23:00


def _hh(b):
    b = int(b) % BLOCKS
    return f"{b // 4:02d}:{(b % 4) * 15:02d}"


def asset_flex(dev: dict, data_class: str = "USER_ENTERED", controller_online: bool = False,
               approved: bool = False, temp_c=None) -> dict:
    k, p = dev["kind"], dev["params"]
    row = dict(asset=dev.get("id"), name=dev.get("name"), model=k, critical=bool(dev.get("critical")),
               controller=dev.get("controller"), controller_online=controller_online, approved=approved,
               confidence=CONF.get(data_class, "low"), data_class=data_class)
    if k == "fixed" or dev.get("critical"):
        return dict(row, theoretical=False, controllable=False, approved_tier=False, rated_kw=0.0,
                    reason="safety-critical or non-flexible: never scheduled" if dev.get("critical") else "fixed load")
    base = habitual(dev, temp_c if temp_c is not None else np.full(BLOCKS, 32.0))
    eve = float(np.clip(base, 0, None)[EVENING[0]:EVENING[1]].sum() * DT_H)
    if k == "run":
        win = p.get("window")
        row.update(rated_kw=p["power_kw"], energy_kwh=p["power_kw"] * p["n_blocks"] * DT_H,
                   duration_min=p["n_blocks"] * 15, earliest_start=_hh(win[0]) if win else "00:00",
                   latest_completion=_hh(win[1]) if win else "24:00", interruptible=bool(p.get("interruptible", True)),
                   min_on_min=p["n_blocks"] * 15 if not p.get("interruptible", True) else p.get("min_run", 1) * 15)
    elif k == "store":
        win = p.get("window")
        row.update(rated_kw=p["power_kw"], energy_kwh=float(np.sum(base) * DT_H), interruptible=True,
                   earliest_start=_hh(win[0]) if win else "00:00", latest_completion=_hh(win[1]) if win else "24:00",
                   store_kwh=[p["level_min_kwh"], p["level_max_kwh"]],
                   max_runtime_min=(p.get("max_runtime_blocks") or BLOCKS) * 15)
    elif k == "ev":
        row.update(rated_kw=p["power_kw"], energy_kwh=p["need_kwh"], earliest_start=_hh(p["plugged"][0]),
                   latest_completion=_hh(p["plugged"][1]), interruptible=True,
                   window_hours=float(_mask(p["plugged"]).sum() / 4))
    elif k == "thermal":
        row.update(rated_kw=p["power_kw"], energy_kwh=float(np.sum(base) * DT_H), interruptible=True,
                   constraint=f"temperature {p['comfort_min_c']:.0f}-{p['comfort_max_c']:.0f} degC when occupied",
                   pre_conditioning=True)
    elif k == "battery":
        row.update(rated_kw=p["power_kw"], energy_kwh=p["capacity_kwh"] * (p["soc_max"] - p["soc_min"]),
                   interruptible=True, constraint=f"SoC {p['soc_min']:.0%}-{p['soc_max']:.0%}")
        eve = min(p["power_kw"] * (EVENING[1] - EVENING[0]) * DT_H, row["energy_kwh"])
    row["evening_shiftable_kwh"] = eve
    row["evening_kw_mean"] = eve / ((EVENING[1] - EVENING[0]) * DT_H)
    row["theoretical"] = True
    row["controllable"] = bool(controller_online and dev.get("controller"))
    row["approved_tier"] = bool(row["controllable"] and approved)
    if not row["controllable"]:
        row["reason"] = "no compatible controller reachable: recommendation-only (customer acts manually)"
    elif not approved:
        row["reason"] = "controllable but not approved by the customer"
    return row


def inventory(devices: list[dict], meta: dict | None = None, temp_c=None) -> dict:
    """meta: asset id -> dict(data_class, controller_online, approved)."""
    meta = meta or {}
    rows = [asset_flex(d, **{k: v for k, v in meta.get(d.get("id"), {}).items()
                             if k in ("data_class", "controller_online", "approved")}, temp_c=temp_c)
            for d in devices]
    tot = {}
    for tier, key in (("theoretical", "theoretical"), ("controllable", "controllable"), ("approved", "approved_tier")):
        sel = [r for r in rows if r.get(key)]
        tot[tier] = dict(assets=len(sel), evening_shiftable_kwh=float(sum(r["evening_shiftable_kwh"] for r in sel)),
                         rated_kw=float(sum(r["rated_kw"] for r in sel)))
    return dict(assets=rows, tiers=tot, note="tiers are nested: approved within controllable within theoretical")
