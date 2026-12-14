"""
EV chargers are controlled through OCPP 1.6J smart charging, not by switching a plug: the charger keeps the session,
knows the vehicle is connected and enforces a power limit per period. SuryaSetu turns each EV's 15-minute plan into a
TxDefaultProfile (SetChargingProfile.req) with an absolute schedule in watts.

Output only: no OCPP central system is run here; tested against the OCPP 1.6 JSON schema shape, not a real charger.
"""
from __future__ import annotations

import numpy as np

from .config import BLOCKS


def charging_profiles(devs, run, date: str, max_n=None) -> list:
    out = []
    evs = [i for i, d in enumerate(devs) if d.kind == "ev"]
    for n, i in enumerate(evs[: max_n or len(evs)]):
        kw = np.asarray(run.dev_kw[i])
        periods, last = [], None
        for b in range(BLOCKS):
            w = int(round(kw[b] * 1000 / 10) * 10)
            if w != last:
                periods.append({"startPeriod": b * 900, "limit": w})
                last = w
        out.append({
            "connectorId": 1, "charge_point": f"dt4417-ev-{devs[i].home:03d}",
            "csChargingProfiles": {
                "chargingProfileId": 4417000 + devs[i].home, "stackLevel": 1,
                "chargingProfilePurpose": "TxDefaultProfile", "chargingProfileKind": "Absolute",
                "chargingSchedule": {"startSchedule": f"{date}T00:00:00+05:30", "duration": BLOCKS * 900,
                                     "chargingRateUnit": "W", "chargingSchedulePeriod": periods,
                                     "minChargingRate": 0}}})
    return out
