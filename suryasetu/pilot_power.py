"""
How small an effect can the proposed pilot detect? Minimum detectable effect (MDE) for the evening peak of a
transformer, from the real day-to-day variation of DT #4417 (CEEW meters, 2020).

Design assumed for the pilot [ASSUMED]: matched pairs of transformers, one treated and one holdout per pair, compared
day by day (difference-in-differences on the daily evening peak, 17:00-22:00). Each pair's daily difference has
variance 2 * sigma^2 * (1 - rho_pair), where sigma is the day-to-day spread of one transformer's evening peak after
removing its month and weekday pattern, and rho_pair is the correlation between two matched transformers' daily
residuals (weather and holidays hit both). Serial correlation of the residual inflates the variance by (1 + r1)/(1 - r1).
MDE = (z_{1-a/2} + z_{power}) * SE, with a = 0.05 and power = 0.80.

rho_pair cannot be measured with one transformer, so it is a stated sensitivity, not a fitted value.
"""
from __future__ import annotations

import numpy as np

Z = 1.96 + 0.84          # two-sided 5 %, 80 % power


def evening_peak_residuals(kw_366x96, start_doy: int = 0, weekday0: int = 2) -> np.ndarray:
    """Daily evening-peak kW with month and weekday means removed. 2020 starts on a Wednesday (weekday 2)."""
    a = np.asarray(kw_366x96, dtype=float)
    peak = a[:, 68:88].max(axis=1)                                   # 17:00-22:00
    n = len(peak)
    doy = np.arange(n) + start_doy
    month = np.minimum((doy / 30.5).astype(int), 11)
    wd = (doy + weekday0) % 7
    r = peak.copy()
    for grp in (month, wd):
        for k in np.unique(grp):
            r[grp == k] -= r[grp == k].mean()
    return peak, r


def mde(kw_366x96, pairs: int = 5, days: int = 180, rho_pair: float = 0.5) -> dict:
    peak, r = evening_peak_residuals(kw_366x96)
    sigma = float(r.std(ddof=1))
    r1 = float(np.corrcoef(r[:-1], r[1:])[0, 1])
    deff = (1 + r1) / (1 - r1)
    var_pair_day = 2 * sigma ** 2 * (1 - rho_pair)
    se = np.sqrt(var_pair_day * deff / (pairs * days))
    m = float(Z * se)
    return dict(pairs=pairs, days=days, rho_pair=rho_pair, sigma_kw=round(sigma, 2), lag1=round(r1, 3),
                design_effect=round(deff, 2), mean_peak_kw=round(float(peak.mean()), 1),
                mde_kw=round(m, 2), mde_pct=round(100 * m / float(peak.mean()), 2))


def table(kw_366x96, expected_kw: float | None = None) -> list[dict]:
    rows = []
    for pairs, days in ((5, 90), (5, 180), (10, 180)):
        for rho in (0.0, 0.5, 0.8):
            x = mde(kw_366x96, pairs, days, rho)
            if expected_kw:
                x["expected_over_mde"] = round(expected_kw / x["mde_kw"], 1)
            rows.append(x)
    return rows
