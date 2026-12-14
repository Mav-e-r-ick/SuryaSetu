"""
Investment appraisal maths (NPV, BCR, payback, CRF, residual value, break-even) and the gate that refuses to
apply them to one scenario day.

On the Stage 11B/11C data the gate returns NOT_COMPUTED with reasons: there are no representative-year cash
flows, no capacity plan, and programme costs are ASSUMED. Break-even thresholds are allowed and are labelled as
conditions, not forecasts.
"""
from __future__ import annotations

NOT_COMPUTED = "NOT_COMPUTED"


class AnnualisationError(ValueError):
    """A scenario-day value was scaled to a year."""


def discount_factor(r, t):
    return 1.0 / (1.0 + r) ** t


def npv(cashflows, r):
    """cashflows[t] at the END of year t (t = 0 is today, undiscounted)."""
    return sum(cf * discount_factor(r, t) for t, cf in enumerate(cashflows))


def crf(r, n):
    if n <= 0:
        raise ValueError("life must be positive")
    if r == 0:
        return 1.0 / n
    return r * (1 + r) ** n / ((1 + r) ** n - 1)


def pv_residual(value, r, n):
    return value * discount_factor(r, n)


def bcr(pv_benefits, pv_costs):
    if pv_costs <= 0:
        raise ValueError("BCR needs positive costs")
    return pv_benefits / pv_costs


def simple_payback(capex, annual_net):
    return None if annual_net <= 0 else capex / annual_net


def annualise_capex(capex, r, n, residual_frac=0.0, mid_life_frac=0.0):
    """Equivalent annual cost of capex with an optional mid-life augmentation and an end-of-life residual value."""
    pv = capex + capex * mid_life_frac * discount_factor(r, round(n / 2)) - pv_residual(capex * residual_frac, r, n)
    return pv * crf(r, n)


def annualise_scenario_day(value, days=None, basis="SCENARIO_DAY"):
    """Refuses: a scenario-day value is never multiplied up to a year."""
    raise AnnualisationError(f"{basis} value cannot be annualised (x{days}); representative-year evidence required")


def gate(evidence):
    """evidence: dict(representative_year_flows=bool, capacity_plan=bool, programme_costs_sourced=bool)."""
    reasons = []
    if not evidence.get("representative_year_flows"):
        reasons.append("only scenario-day (2020-06-20) flows exist; no representative-year cash flows (D9 deferred)")
    if not evidence.get("capacity_plan"):
        reasons.append("no reinforcement plan: capacity deferral NOT_ASSESSED, so no avoided-investment stream")
    if not evidence.get("programme_costs_sourced"):
        reasons.append("programme costs are ASSUMED ranges (no Indian DR programme cost source)")
    return dict(status=NOT_COMPUTED if reasons else "COMPUTABLE", reasons=reasons,
                metrics=["NPV", "BCR", "payback"])


# ------------------------------------------------------------------ break-even (thresholds, not forecasts)
def breakeven_days(annual_cost, day_net_benefit):
    """Equivalent scenario-days per year at which the day's net benefit pays the annual cost."""
    if day_net_benefit <= 0:
        return dict(value=None, status="NO_FINITE_BREAKEVEN",
                    note="the scenario day produces no net benefit, so no number of such days recovers the cost")
    d = annual_cost / day_net_benefit
    return dict(value=d, status="FEASIBLE_WITHIN_YEAR" if d <= 365 else "EXCEEDS_365_DAYS",
                note="threshold, not a forecast of how often such days occur")


def max_affordable_per_unit(day_net_benefit, units, days_per_year_assumed):
    """Maximum annual cost per unit IF a stated number of equivalent days occurred (table over assumptions)."""
    if units <= 0:
        return None
    return {str(d): (day_net_benefit * d / units if day_net_benefit > 0 else 0.0) for d in days_per_year_assumed}


def linear_root(f0, f1, x0=0.0, x1=1.0):
    """x where a quantity that is linear in x crosses zero, from two evaluations."""
    if abs(f1 - f0) < 1e-12:
        return None
    return x0 - f0 * (x1 - x0) / (f1 - f0)
