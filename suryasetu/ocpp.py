"""
EV chargers are controlled through OCPP 1.6J smart charging, not by switching a plug: the charger keeps the session,
knows the vehicle is connected and enforces a power limit per period. SuryaSetu turns each EV's 15-minute plan into a
TxDefaultProfile (SetChargingProfile.req) with an absolute schedule in watts.

`profile()` builds the csChargingProfiles object for one 96-slot plan. The hackathon build (WP7) sends it through a real
OCPP 1.6J central system (suryasetu/integrations/ocpp_cs.py) to a local charge-point simulator; no real charger.
"""
from __future__ import annotations

import numpy as np

from .config import BLOCKS


def periods(kw) -> list:
    """15-minute kW plan -> OCPP chargingSchedulePeriod list (watts, 10 W steps; a period only where the limit changes)."""
    out, last = [], None
    for b, k in enumerate(np.asarray(kw, float)[:BLOCKS]):
        w = int(round(float(k) * 1000 / 10) * 10)
        if w != last:
            out.append({"startPeriod": b * 900, "limit": w})
            last = w
    return out


def profile(kw, date: str, profile_id: int, stack_level: int = 1) -> dict:
    """csChargingProfiles for SetChargingProfile.req: a TxDefaultProfile with an absolute day schedule in watts."""
    return {"chargingProfileId": int(profile_id), "stackLevel": int(stack_level),
            "chargingProfilePurpose": "TxDefaultProfile", "chargingProfileKind": "Absolute",
            "chargingSchedule": {"startSchedule": f"{date}T00:00:00+05:30", "duration": BLOCKS * 900,
                                 "chargingRateUnit": "W", "chargingSchedulePeriod": periods(kw), "minChargingRate": 0}}


def limits_kw(schedule_periods, n: int = BLOCKS) -> np.ndarray:
    """chargingSchedulePeriod list (watts) -> 15-minute kW limits (the inverse of periods)."""
    out = np.full(n, np.nan)
    ps = sorted(schedule_periods, key=lambda p: p["startPeriod"])
    for k, p in enumerate(ps):
        a = int(p["startPeriod"] // 900)
        b = int(ps[k + 1]["startPeriod"] // 900) if k + 1 < len(ps) else n
        out[a:b] = float(p["limit"]) / 1000
    return out


def charging_profiles(devs, run, date: str, max_n=None) -> list:
    out = []
    evs = [i for i, d in enumerate(devs) if d.kind == "ev"]
    for n, i in enumerate(evs[: max_n or len(evs)]):
        out.append({"connectorId": 1, "charge_point": f"dt4417-ev-{devs[i].home:03d}",
                    "csChargingProfiles": profile(run.dev_kw[i], date, 4417000 + devs[i].home)})
    return out
