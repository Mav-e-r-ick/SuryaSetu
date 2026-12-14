"""
Programme cost model (DISCOM-funded devices base case; customer-funded devices sensitivity).

Only incremental costs: smart meters are excluded (RDSS; S11-D07). Costs scale with the Stage 11C counts. Every
value is an ASSUMED range (no Indian DR programme cost source was found). Incentives are TRANSFERS and are not in
this module's resource costs.
"""
from __future__ import annotations

from . import appraisal as AP

INSTALLED = ("ACCEPTED", "OVERRIDDEN", "WITHDRAWN", "WITHDRAWN_AFTER_PLANNING")
DEVICE_PARAM = {"ev": "P_DEV_EV", "ac": "P_DEV_AC", "pump": "P_DEV_PUMP", "geyser": "P_DEV_PUMP"}


def installed_devices(counts):
    out = {}
    for key, n in counts["devices_by_kind_state"].items():
        kind, state = key.split("|")
        if state in INSTALLED:
            out[kind] = out.get(kind, 0) + n
    return out


def enrolled_households(counts):
    hs = counts["households_by_state"]
    return sum(v for k, v in hs.items() if k in INSTALLED or k == "PENDING_EXPIRED")


def costs(P, counts, n_dt, rate_param="P_DISC_DISCOM"):
    """Annualised programme resource costs by component, low/base/high (all components in their cost direction)."""
    dev = installed_devices(counts)
    n_hh = enrolled_households(counts)
    n_dev = sum(dev.values())
    out = {}
    for c in ("low", "base", "high"):
        inv = {"low": "high", "base": "base", "high": "low"}[c]
        q = P.with_overrides(**{p: c for p in ("P_DEV_EV", "P_DEV_AC", "P_DEV_PUMP", "P_INSTALL", "P_ENROL",
                                               "P_GATEWAY", "P_PLATFORM_FIXED", "P_MV_SETTLE", "P_COMMS",
                                               rate_param)}, P_DEV_LIFE=inv)
        r, life = q.get(rate_param, "DISCOUNT_RATE"), int(q.get("P_DEV_LIFE", "LIFETIME"))
        f = AP.crf(r, life)
        device_capex = sum(n * q.get(DEVICE_PARAM.get(k, "P_DEV_PUMP"), "CAPEX") for k, n in dev.items())
        capex = dict(device_capex=device_capex, installation=n_dev * q.get("P_INSTALL", "CAPEX"),
                     enrolment=n_hh * q.get("P_ENROL", "CAPEX"), gateways=n_dt * q.get("P_GATEWAY", "CAPEX"))
        annual = {k: v * f for k, v in capex.items()}
        annual.update(platform=q.get("P_PLATFORM_FIXED", "OPEX"), mv_settlement=n_hh * q.get("P_MV_SETTLE", "OPEX"),
                      communications=n_dev * q.get("P_COMMS", "OPEX"))
        out[c] = dict(one_off_capex_inr=capex, annualised_inr=annual, annual_total_inr=sum(annual.values()),
                      daily_equivalent_inr=sum(annual.values()) / 365.0, crf=f, rate=r, device_life_y=life)
    return dict(devices_installed=dev, devices_total=n_dev, households_enrolled=n_hh, dts=n_dt, cases=out,
                note="ASSUMED ranges; smart meters excluded as not attributable (RDSS)")
