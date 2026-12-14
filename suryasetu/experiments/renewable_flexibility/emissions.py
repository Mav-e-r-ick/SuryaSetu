"""
Emissions: Stage 11D convention (CEA v21 weighted average 0.710 tCO2/MWh; one factor per run; legacy 0.92 rejected).
A flat average factor moves CO2 only with net energy. A marginal benefit from shifting into solar hours would need a
defensible time-varying MARGINAL factor; the Grid-India mix gives an AVERAGE generation mix by block, so marginal
emissions are NOT_COMPUTED. The thermal share of generation in the source and receiving windows is reported as a
descriptive diagnostic only.
"""
from __future__ import annotations

LEGACY = 0.92
EF = dict(low=0.512, base=0.710, high=0.961)       # CEA v21 BM / WA / OM (FY2024-25)


class EmissionFactorError(ValueError):
    pass


def grid_tco2(net_kwh, ef=EF["base"]):
    if abs(ef - LEGACY) < 1e-9:
        raise EmissionFactorError("legacy 0.92 tCO2/MWh is not an authoritative factor")
    if ef not in EF.values():
        raise EmissionFactorError("use a CEA v21 factor")
    return net_kwh / 1000.0 * ef


def marginal():
    return dict(status="NOT_COMPUTED", reason="no defensible time-varying marginal emission factor; Grid-India gives an "
                                              "average generation mix, not the marginal unit")
