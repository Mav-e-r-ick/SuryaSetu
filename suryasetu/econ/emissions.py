"""
Grid and diesel CO2 (physical tCO2 only; no carbon price is authorised - owner decision Q6).

One grid emission factor per run (CEA v21, FY2024-25). The weighted average (0.710) is the attributional base; OM
(0.961) and BM (0.512) bound a marginal reading. A flat factor values timing shifts at zero: only the net energy
change moves grid CO2. The prototype's 0.92 factor is rejected.
"""
from __future__ import annotations

from .params import LEGACY_EMISSION_FACTOR

METHODS = {"low": "CEA v21 build margin (BM)", "base": "CEA v21 weighted average (attributional)",
           "high": "CEA v21 operating margin (OM, marginal upper bound)"}


class EmissionFactorError(ValueError):
    pass


class GridEmissions:
    """Locks one factor per run; asking for a different factor in the same run raises."""

    def __init__(self, P, case="base"):
        self.ef = P.with_overrides(P_EF_GRID=case).get("P_EF_GRID", "EMISSION_FACTOR")
        if abs(self.ef - LEGACY_EMISSION_FACTOR) < 1e-9:
            raise EmissionFactorError("legacy 0.92 tCO2/MWh factor rejected")
        self.case, self.method = case, METHODS[case]

    def tco2(self, kwh, ef=None):
        if ef is not None and abs(ef - self.ef) > 1e-12:
            raise EmissionFactorError(f"one grid emission factor per run ({self.ef}); got {ef}")
        return kwh / 1000.0 * self.ef


def dg_tco2(P, litres):
    return litres * P.get("P_EF_DG", "EMISSION_FACTOR") / 1000.0
