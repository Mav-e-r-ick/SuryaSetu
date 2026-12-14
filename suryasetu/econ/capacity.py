"""
Capacity deferral. NOT_ASSESSED unless a reinforcement plan is supplied (none exists for the reference city).

With a plan (constrained element, firm rating, project cost, counterfactual need year, load growth g, firmness):
    t = ln(rating / peak) / ln(1 + g)          years until the peak reaches the firm rating
    deferral = t_scn - t_cf (>= 0, capped at the horizon), using the FIRM peak reduction
    value = PV(capex at t_cf) - PV(capex at t_scn)          [CONDITIONAL]
A single scenario-day peak is not a planning peak: results built on it are at most HYPOTHETICAL.
"""
from __future__ import annotations

import math

NOT_ASSESSED = "NOT_ASSESSED"
REQUIRED = ("element", "firm_rating_kw", "project_cost_inr", "load_growth", "firmness", "horizon_y",
            "discount_rate", "planning_peak")


def assess(plan=None, peak_cf_kw=None, peak_reduction_kw=None):
    if plan is None:
        return dict(status=NOT_ASSESSED, reason="no reinforcement plan exists for the reference city "
                                                "(cities/reinforcement_plan.json absent)", value_inr=None)
    missing = [k for k in REQUIRED if k not in plan]
    if missing:
        return dict(status=NOT_ASSESSED, reason=f"plan incomplete: {missing}", value_inr=None)
    return deferral(plan, peak_cf_kw, peak_reduction_kw)


def years_to_need(rating, peak, g):
    if peak >= rating:
        return 0.0
    if g <= 0:
        return math.inf
    return math.log(rating / peak) / math.log(1 + g)


def deferral(plan, peak_cf_kw, peak_reduction_kw):
    firm = peak_reduction_kw * plan["firmness"]
    t_cf = years_to_need(plan["firm_rating_kw"], peak_cf_kw, plan["load_growth"])
    if t_cf > plan["horizon_y"]:
        return dict(status="NO_NEED_IN_HORIZON", value_inr=0.0, t_cf=t_cf,
                    reason="counterfactual peak stays below the firm rating within the horizon")
    t_s = years_to_need(plan["firm_rating_kw"], peak_cf_kw - firm, plan["load_growth"])
    t_s = min(t_s, plan["horizon_y"])
    r, C = plan["discount_rate"], plan["project_cost_inr"]
    v = C / (1 + r) ** t_cf - C / (1 + r) ** t_s
    return dict(status="CONDITIONAL" if plan["planning_peak"] else "HYPOTHETICAL", value_inr=v, t_cf=t_cf,
                t_scn=t_s, deferral_y=t_s - t_cf, firm_reduction_kw=firm)
