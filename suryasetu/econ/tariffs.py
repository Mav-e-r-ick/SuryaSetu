"""
Retail tariffs (customer bills / DISCOM revenue) and procurement price bases (DISCOM purchase cost), kept as two
different types. A retail tariff can never be used as a procurement price and vice versa.

Procurement bases:
  P-FLAT  public flat benchmark (CERC FY2024-25 IEX DAM average), low/high from the monthly range
  P-TOD   ASSUMED ToD shape scaled to the P-FLAT daily mean (labelled scenario assumption)
  P-IEX   IEX DAM 15-min prices for the matching calendar date - INTERNAL ONLY (never written to public outputs)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..tariff import engine as TE

BLOCKS = 96
DT_H = 0.25


def block(h):
    return int(round(h * 4))


def window(h0, h1):
    """Boolean mask of blocks in [h0, h1) hours; wraps past midnight when h1 <= h0."""
    m = np.zeros(BLOCKS, bool)
    a, b = block(h0) % BLOCKS, block(h1) % BLOCKS
    if a < b:
        m[a:b] = True
    else:
        m[a:] = True
        m[:b] = True
    return m


@dataclass(frozen=True)
class RetailTariff:
    name: str
    rate: np.ndarray                   # INR per kWh of active energy, 96 blocks
    normal_rs_kwh: float               # rate at which stored energy is credited (bill banking convention)
    source_ids: str
    classification: str
    notes: str = ""
    kind: str = field(default="RETAIL_TARIFF")

    def bill(self, kw):
        """Energy bill of a 96-block load (kW) at this tariff, by the one bill engine (suryasetu/tariff/engine.py)."""
        kw = np.asarray(kw, float)
        return TE.settle_energy(kw * DT_H, np.zeros_like(kw), self.rate, "none", 0.0)[0]


@dataclass(frozen=True)
class ProcurementPrice:
    name: str
    price: np.ndarray                  # INR/kWh, 96 blocks
    source_ids: str
    classification: str
    internal_only: bool = False
    notes: str = ""
    kind: str = field(default="PROCUREMENT_PRICE")

    def public_view(self):
        """What may be written to a public output: never the curve of an internal basis."""
        d = dict(name=self.name, source_ids=self.source_ids, classification=self.classification,
                 internal_only=self.internal_only, notes=self.notes)
        if not self.internal_only:
            d.update(mean=round(float(self.price.mean()), 4), min=round(float(self.price.min()), 4),
                     max=round(float(self.price.max()), 4))
        return d


def require_procurement(x):
    if getattr(x, "kind", None) != "PROCUREMENT_PRICE":
        from .params import TypeMismatch
        raise TypeMismatch(f"{getattr(x, 'name', x)!r} is not a procurement price (retail tariffs cannot value "
                           "DISCOM purchases)")
    return x


def require_retail(x):
    if getattr(x, "kind", None) != "RETAIL_TARIFF":
        from .params import TypeMismatch
        raise TypeMismatch(f"{getattr(x, 'name', x)!r} is not a retail tariff")
    return x


# ------------------------------------------------------------------ retail
def tod_tariff(name, normal, solar_disc, peak_prem, solar=(9, 17), peak=(18, 23), src="", cls="SYNTHETIC / ASSUMED",
               notes=""):
    r = np.full(BLOCKS, float(normal))
    r[window(*solar)] *= 1 - solar_disc
    r[window(*peak)] *= 1 + peak_prem
    return RetailTariff(name, r, float(normal), src, cls, notes)


def household_cases(P):
    """ASSUMED household ToD tariff low/base/high (base = Engine 1) and the sourced TPDDL domestic slab case."""
    out = {}
    for c in ("low", "base", "high"):
        q = P.with_overrides(P_RES_NORMAL=c, P_RES_SOLAR_DISC=c, P_RES_PEAK_PREM=c)
        out[f"ASSUMED_{c}"] = tod_tariff(f"ASSUMED household ToD ({c})", q.get("P_RES_NORMAL", "RETAIL_TARIFF"),
                                         q.get("P_RES_SOLAR_DISC"), q.get("P_RES_PEAK_PREM"), src="ASSUMED;S11-C01")
        s = P.get("P_TPDDL_SURCHARGES")
        rate = P.with_overrides(P_TPDDL_DOM_RATE=c).get("P_TPDDL_DOM_RATE", "RETAIL_TARIFF") * (1 + s)
        out[f"TPDDL_DOM_{c}"] = RetailTariff(
            f"TPDDL domestic slab {c} (DERC FY2020-21) + 13 % surcharges", np.full(BLOCKS, rate), rate,
            "S11-D11", "REAL - OFFICIAL STATISTICS",
            "No domestic ToD (optional for three-phase only); monthly slab unknown from one day; currency of the "
            "FY2020-21 schedule in 2025-26 not verified")
    return out


def ci_cases(P, month):
    """ASSUMED C&I ToD (base = reference_city.json) and the sourced TPDDL non-domestic / industrial cases."""
    out = {}
    for c in ("low", "base", "high"):
        q = P.with_overrides(P_CI_BASE=c, P_CI_SOLAR_DISC=c, P_CI_PEAK_PREM=c)
        out[f"ASSUMED_{c}"] = tod_tariff(f"ASSUMED C&I ToD ({c})", q.get("P_CI_BASE", "RETAIL_TARIFF"),
                                         q.get("P_CI_SOLAR_DISC"), q.get("P_CI_PEAK_PREM"), peak=(18, 22),
                                         src="ASSUMED")
    for c in ("low", "base", "high"):
        pf = P.with_overrides(P_KVAH_PF=c).get("P_KVAH_PF")
        for cat, pid in (("NONDOM", "P_TPDDL_NONDOM_RATE"), ("IND", "P_TPDDL_IND_RATE")):
            base = P.get(pid, "RETAIL_TARIFF") / pf * (1 + P.get("P_TPDDL_SURCHARGES") + P.get("P_TPDDL_PPAC"))
            r = np.full(BLOCKS, base)
            if 5 <= month <= 9:                     # DERC ToD applies May-September
                t = P.get("P_TPDDL_TOD")
                r[window(14, 17) | window(22, 1)] *= 1 + t
                r[window(4, 10)] *= 1 - t
            out[f"TPDDL_{cat}_{c}"] = RetailTariff(
                f"TPDDL {cat.lower()} (DERC FY2020-21) pf {pf}", r, base, "S11-D11;A11-56", "REAL - OFFICIAL STATISTICS",
                "kVAh tariff converted with an ASSUMED power factor; fixed/demand charges unchanged by shifting")
    return out


# ------------------------------------------------------------------ procurement
def p_flat(P):
    v = P.get("P_PROC_FLAT", "PROCUREMENT_PRICE")
    return ProcurementPrice(f"P-FLAT ({P.case_of('P_PROC_FLAT')})", np.full(BLOCKS, v), "S11-D03",
                            "REAL - OFFICIAL STATISTICS", notes="flat: values shifting at zero")


def p_tod(P):
    mean = P.get("P_PROC_FLAT", "PROCUREMENT_PRICE")
    s = P.get("P_PROC_TOD_SPREAD", "PROCUREMENT_SHAPE")
    raw = np.ones(BLOCKS)
    raw[window(18, 23)] = 1 + s
    raw[window(9, 17)] = 1 - s
    return ProcurementPrice(f"P-TOD (spread {s})", mean * raw / raw.mean(), "S11-D03;A11-50", "SYNTHETIC / ASSUMED",
                            notes="ASSUMED shape, mean-preserving; scenario assumption")


def p_iex(date, path_hint=None):
    """IEX DAM 15-min for the same calendar date (2025 curve, as Engine 1's demo convention). INTERNAL ONLY."""
    from .. import realdata as RD
    import pandas as pd
    d = pd.Timestamp(date)
    P = RD.iex_dam()
    for yr in (2025, 2024):
        k = pd.Timestamp(yr, d.month, d.day)
        if k in P.index:
            return ProcurementPrice(f"P-IEX ({yr}-{d.month:02d}-{d.day:02d})", P.loc[k].to_numpy(float), "EX-IEX",
                                    "REAL - MEASURED", internal_only=True,
                                    notes=f"IEX DAM {yr} same calendar date as the 2020 load day; INTERNAL ONLY")
    raise KeyError("no IEX price for the date")
