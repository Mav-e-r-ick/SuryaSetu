"""
National 100,000-transformer sensitivity: theoretical flexibility versus deliverable coincident flexibility.

deliverable = theoretical x participation x availability x evening coincidence x seasonal availability
              x technical success x customer acceptance x heterogeneity factor
All factors are ASSUMED low/base/high (no national evidence). The shifted energy is moved, not saved.
"""
from __future__ import annotations

FACTORS = dict(  # low, base, high - ASSUMED
    participation=(0.3, 0.6, 0.9), availability=(0.5, 0.7, 0.9), coincidence=(0.5, 0.7, 0.85),
    seasonal_days=(120, 200, 300), technical_success=(0.8, 0.9, 0.97), acceptance=(0.6, 0.8, 0.95),
    heterogeneity=(0.5, 0.7, 0.9))


class SimultaneityError(ValueError):
    pass


def national(per_dt_kw, per_dt_kwh_day, spread_rs, transformers=100_000, case="base", capex=120000.0,
             software_yr=12000.0, ef_avg=0.710, net_energy_kwh_day=0.0):
    i = {"low": 0, "base": 1, "high": 2}[case]
    f = {k: v[i] for k, v in FACTORS.items()}
    derate = (f["participation"] * f["availability"] * f["coincidence"] * f["technical_success"] * f["acceptance"]
              * f["heterogeneity"])
    if derate >= 0.999:
        raise SimultaneityError("100 % national simultaneity is not permitted")
    theo_gw = per_dt_kw * transformers / 1e6
    deliv_gw = theo_gw * derate
    days = f["seasonal_days"]
    shifted_twh = per_dt_kwh_day * derate * days * transformers / 1e9
    value_crore = shifted_twh * 1e9 * spread_rs / 1e7
    return dict(case=case, factors=f, derate=derate, theoretical_gw=theo_gw, deliverable_coincident_gw=deliv_gw,
                shifted_twh_moved_not_saved=shifted_twh, spread_rs_per_kwh=spread_rs,
                procurement_value_crore_conditional=value_crore,
                investment_crore=capex * transformers / 1e7, software_crore_yr=software_yr * transformers / 1e7,
                grid_co2_mt_average_factor=net_energy_kwh_day * derate * days * transformers * ef_avg / 1e9,
                marginal_emissions="NOT_COMPUTED (no defensible time-varying marginal factor)")
