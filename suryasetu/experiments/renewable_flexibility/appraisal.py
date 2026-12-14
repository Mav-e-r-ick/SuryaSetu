"""
Payback, break-even and gating. A single scenario day never yields a payback. Allowed outputs:
  ONE_DAY                 the demonstrated day value
  REPLAY_DISTRIBUTION     daily values over historical price days with the SAME 2020 load (non-contemporaneous)
  CONDITIONAL_N_DAY       explicit assumption-flagged illustration (e.g. the deck's 300 days) - not a forecast
  ANNUAL                  NOT_COMPUTED (no representative-year load and operation)
"""
from __future__ import annotations

NOT_COMPUTED = "NOT_COMPUTED"


class AnnualisationError(ValueError):
    pass


def conditional_annual(day_value, days, flag=None):
    if flag != "ASSUMPTION_FLAGGED_ILLUSTRATION":
        raise AnnualisationError("a single day is scaled only as an explicitly flagged illustration")
    return dict(value=day_value * days, days=days, label="CONDITIONAL_N_DAY - illustration, not a forecast")


def simple_payback_months(capex, annual_net):
    if annual_net <= 0:
        return dict(status="NO_PAYBACK", months=None)
    return dict(status="COMPUTED", months=capex / annual_net * 12)


def breakeven_spread(capex, software_yr, kwh_day, days, target_months):
    """Effective spread (INR/kWh) at which `target_months` payback is reached under kwh_day x days shifting."""
    need = capex / (target_months / 12.0) + software_yr
    return need / (kwh_day * days)


def max_affordable_capex(day_value, days, software_yr, target_months):
    return max(0.0, (day_value * days - software_yr) * target_months / 12.0)


def annual_gate():
    return dict(status=NOT_COMPUTED, reasons=["one 2020 load day; no representative-year load and operation (D9 "
                                              "deferred)", "prices replayed from other years (non-contemporaneous)"])
