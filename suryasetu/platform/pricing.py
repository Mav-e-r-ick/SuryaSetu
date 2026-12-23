"""Configurable unit-economics calculator.

No price, cost or churn figure is built in: every input must be supplied by the user, and the output is labelled
with the inputs it came from. This is a planning tool, not a price list (SuryaSetu has no published prices)."""
from __future__ import annotations

FIELDS = {
    "segment": ("text", "Segment the assumptions describe (residential, commercial, industrial, DISCOM programme)"),
    "sites": ("int", "Sites (or DTs for a DISCOM programme) under contract"),
    "price_per_site_month_rs": ("num", "Recurring fee per site per month, ₹ (your assumption)"),
    "onboarding_fee_rs": ("num", "One-time onboarding fee per site, ₹ (0 if none)"),
    "hardware_cost_per_site_rs": ("num", "Gateway / meter / relay cost per site borne by SuryaSetu, ₹ (0 if customer-owned)"),
    "cost_to_serve_per_site_month_rs": ("num", "Cloud, data, support and connectivity per site per month, ₹"),
    "acquisition_cost_per_site_rs": ("num", "Sales and marketing cost to win one site, ₹ (CAC)"),
    "monthly_churn_pct": ("num", "Share of sites lost per month, % (> 0)"),
    "customer_annual_saving_rs": ("num", "Customer's modelled or measured annual saving per site, ₹ (value ceiling)"),
}


class PricingError(ValueError):
    pass


def _read(inp: dict) -> dict:
    out, missing = {}, []
    for k, (kind, _) in FIELDS.items():
        v = inp.get(k)
        if v is None or v == "":
            missing.append(k)
            continue
        if kind == "text":
            out[k] = str(v)[:40]
            continue
        try:
            x = float(v)
        except (TypeError, ValueError):
            raise PricingError(f"{k} must be a number")
        if x < 0:
            raise PricingError(f"{k} must be zero or positive")
        out[k] = int(x) if kind == "int" else x
    if missing:
        raise PricingError("every input is required; nothing is assumed for you. Missing: " + ", ".join(missing))
    if out["monthly_churn_pct"] <= 0 or out["monthly_churn_pct"] >= 100:
        raise PricingError("monthly_churn_pct must be between 0 and 100 (exclusive)")
    if out["sites"] < 1:
        raise PricingError("sites must be at least 1")
    return out


def _core(x: dict) -> dict:
    p, c = x["price_per_site_month_rs"], x["cost_to_serve_per_site_month_rs"]
    gm_month = p - c
    churn = x["monthly_churn_pct"] / 100.0
    life_m = 1.0 / churn
    upfront = x["acquisition_cost_per_site_rs"] + x["hardware_cost_per_site_rs"] - x["onboarding_fee_rs"]
    ltv = gm_month * life_m
    return dict(
        arr_rs=12 * p * x["sites"],
        gross_margin_pct=None if p == 0 else 100 * gm_month / p,
        gross_margin_per_site_month_rs=gm_month,
        expected_lifetime_months=life_m,
        lifetime_value_rs=ltv,
        upfront_cost_per_site_rs=upfront,
        ltv_to_cac=None if upfront <= 0 else ltv / upfront,
        payback_months=None if gm_month <= 0 else max(0.0, upfront) / gm_month,
        customer_fee_share_of_saving_pct=None if x["customer_annual_saving_rs"] == 0 else
        100 * (12 * p) / x["customer_annual_saving_rs"],
        customer_net_benefit_year_rs=x["customer_annual_saving_rs"] - 12 * p,
    )


def calculate(inp: dict) -> dict:
    x = _read(inp)
    base = _core(x)
    sens = {}
    for k in ("price_per_site_month_rs", "cost_to_serve_per_site_month_rs", "acquisition_cost_per_site_rs",
              "monthly_churn_pct"):
        row = {}
        for f in (0.8, 1.2):
            y = dict(x)
            y[k] = x[k] * f
            if k == "monthly_churn_pct" and y[k] >= 100:
                continue
            r = _core(y)
            row[f"x{f:g}"] = dict(lifetime_value_rs=r["lifetime_value_rs"], payback_months=r["payback_months"],
                                  ltv_to_cac=r["ltv_to_cac"])
        sens[k] = row
    warnings = []
    if base["gross_margin_per_site_month_rs"] <= 0:
        warnings.append("the fee does not cover the cost to serve: every site loses money")
    if base["customer_net_benefit_year_rs"] < 0:
        warnings.append("the annual fee exceeds the customer's annual saving: the customer would be worse off")
    elif base["customer_fee_share_of_saving_pct"] is not None and base["customer_fee_share_of_saving_pct"] > 50:
        warnings.append("the fee takes more than half of the customer's saving")
    if base["payback_months"] is not None and base["payback_months"] > base["expected_lifetime_months"]:
        warnings.append("payback is longer than the expected customer lifetime")
    return dict(inputs=x, results=base, sensitivity_20pct=sens, warnings=warnings,
                label="CALCULATED FROM USER ASSUMPTIONS - not a SuryaSetu price, quote or forecast",
                method="LTV = (fee - cost to serve) x 1/churn; payback = (CAC + hardware - onboarding fee) / monthly "
                       "gross margin; ARR = 12 x fee x sites. No discounting, no expansion revenue.")


def fields() -> dict:
    return {k: dict(kind=v[0], help=v[1]) for k, v in FIELDS.items()}
