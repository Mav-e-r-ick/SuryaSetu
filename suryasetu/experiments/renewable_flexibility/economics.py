"""
Separate wholesale (DISCOM), retail (customer) and resource (society) economics of one dispatch.

Procurement uses a MARKET price (DAM / G-DAM reference / RTM / P0 flat / P1 assumed ToD). Customer bills use RETAIL
tariffs from the Stage 11D tariff module (ASSUMED ToD base, TPDDL domestic slab) - read-only reuse; the Stage 11D
parameter registry is loaded, never modified.

Exact identity with D, I, S, N:  delta_cost = -S x effective_spread + extra-energy term, where
  p_dec = price-weighted mean of the decreases, p_inc = of the increases, effective_spread = p_dec - p_inc,
  extra-energy term = N x p_inc (N > 0) or N x p_dec (N < 0).
"""
from __future__ import annotations

import numpy as np

from . import DT_H


class PriceTypeError(TypeError):
    pass


def require_market(price):
    if getattr(price, "kind", None) == "RETAIL_TARIFF":
        raise PriceTypeError("a retail tariff cannot value DISCOM procurement")
    return np.asarray(getattr(price, "price", price), float)


def procurement(import_kw, price):
    return float((np.asarray(import_kw, float) * require_market(price)).sum() * DT_H)


def arbitrage(scn, base, price):
    p = require_market(price)
    d = np.asarray(scn, float) - np.asarray(base, float)
    dec, inc = np.clip(-d, 0, None) * DT_H, np.clip(d, 0, None) * DT_H
    D, I = dec.sum(), inc.sum()
    p_dec = float((p * dec).sum() / D) if D > 1e-9 else 0.0
    p_inc = float((p * inc).sum() / I) if I > 1e-9 else 0.0
    S, N = min(D, I), I - D
    delta = float((p * d).sum() * DT_H)
    gross = S * (p_dec - p_inc)
    extra = N * (p_inc if N > 0 else p_dec)
    return dict(delta_procurement=delta, baseline_cost=procurement(base, price), scenario_cost=procurement(scn, price),
                effective_spread=p_dec - p_inc, price_of_decreases=p_dec, price_of_increases=p_inc,
                gross_arbitrage_value=gross, extra_energy_cost=extra, identity_residual=delta - (-gross + extra))


def home_import(own_by_home, res, devices, scale=1.0):
    """Per-home import (IN MEMORY ONLY): own load + device schedules."""
    out = np.asarray(own_by_home, float).copy()
    for i, r in res["devices"].items():
        out[devices[i]["home"]] += r["p_kw"] - r["base_kw"]
    return out


def bill_distribution(base_home, scn_home, tariff, participating=None):
    """Distribution of per-home bill change (positive = pays more); only aggregates are returned."""
    if getattr(tariff, "kind", None) != "RETAIL_TARIFF":
        raise PriceTypeError("customer bills need a retail tariff")
    r = tariff.rate
    d = ((scn_home - base_home) * r).sum(axis=1) * DT_H
    if participating is not None:
        d = d[participating]
    q = lambda p: float(np.percentile(d, p))
    return dict(n=int(d.size), mean=float(d.mean()), median=q(50), p05=q(5), p95=q(95), min=float(d.min()),
                max=float(d.max()), better_off=int((d < -0.01).sum()), worse_off=int((d > 0.01).sum()),
                worse_off_over_rs1=int((d > 1).sum()), total=float(d.sum()), tariff=tariff.name)


def ledgers(arb, bill_total, incentive_total, programme_day, bess_day, wear_day):
    """Scenario-day views. Bills and incentives are transfers; society counts resources only."""
    discom = -arb["delta_procurement"] + bill_total - incentive_total
    customer = -bill_total + incentive_total
    society = -arb["delta_procurement"] - wear_day
    return dict(discom_day_benefit=discom, customers_day_benefit=customer, society_day_benefit_operating=society,
                transfers=dict(bills=bill_total, incentives=incentive_total),
                availability_cost_day_equivalent=dict(programme=programme_day, bess=bess_day),
                reconciliation_residual=(discom + customer) - (-arb["delta_procurement"]))
