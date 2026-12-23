"""
Rooftop PV physics: solar position, plane-of-array irradiance and DC/AC output, from global horizontal irradiance.

  solar position   NOAA / Spencer approximations (declination, equation of time, hour angle) - accuracy ~0.5 deg,
                   ample for 15-minute energy estimates
  decomposition    Erbs et al. (1982) diffuse fraction from the clearness index
  transposition    isotropic sky (Liu-Jordan) + ground reflection (albedo 0.2)
  temperature      NOCT cell-temperature model, power coefficient -0.40 %/K (crystalline Si, ASSUMED)
  losses           system derate (soiling, wiring, mismatch) and inverter efficiency, both configurable; shading and
                   annual degradation applied as multipliers

All inputs are interval-average values on a 15-minute grid in local standard time (IST, UTC+05:30).
"""
from __future__ import annotations

import numpy as np

IST_MERIDIAN = 82.5
DT_H = 0.25


def solar_geometry(day_of_year: int, lat: float, lon: float, n: int = 96):
    """Cosine of the zenith angle, zenith and azimuth (deg, from north) at each interval midpoint."""
    t = (np.arange(n) + 0.5) * 24.0 / n                      # local standard time, hours
    g = 2 * np.pi / 365 * (day_of_year - 1 + (t - 12) / 24)
    eot = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g) - 0.014615 * np.cos(2 * g)
                    - 0.040849 * np.sin(2 * g))
    decl = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
            + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    solar_time = t + (eot + 4 * (lon - IST_MERIDIAN)) / 60.0
    ha = np.radians(15 * (solar_time - 12))
    phi = np.radians(lat)
    cz = np.sin(phi) * np.sin(decl) + np.cos(phi) * np.cos(decl) * np.cos(ha)
    cz = np.clip(cz, -1, 1)
    zen = np.degrees(np.arccos(cz))
    az = np.degrees(np.arctan2(np.sin(ha), np.cos(ha) * np.sin(phi) - np.tan(decl) * np.cos(phi))) + 180.0
    return cz, zen, az, g


def poa_irradiance(ghi, day_of_year: int, lat: float, lon: float, tilt: float = 20.0, azimuth: float = 180.0,
                   albedo: float = 0.2):
    """Plane-of-array irradiance (W/m2) for a fixed panel (azimuth 180 = facing south)."""
    ghi = np.clip(np.asarray(ghi, float), 0, None)
    cz, zen, az, g = solar_geometry(day_of_year, lat, lon, len(ghi))
    e0 = 1367.0 * (1.00011 + 0.034221 * np.cos(g) + 0.00128 * np.sin(g) + 0.000719 * np.cos(2 * g)
                   + 0.000077 * np.sin(2 * g))
    up = cz > 0.05
    kt = np.zeros_like(ghi)
    kt[up] = np.clip(ghi[up] / (e0[up] * cz[up]), 0, 1.2)
    fd = np.where(kt <= 0.22, 1 - 0.09 * kt,
                  np.where(kt <= 0.8, 0.9511 - 0.1604 * kt + 4.388 * kt ** 2 - 16.638 * kt ** 3 + 12.336 * kt ** 4,
                           0.165))
    dhi = ghi * fd
    dni = np.where(up, (ghi - dhi) / np.maximum(cz, 0.05), 0.0)
    b, ga = np.radians(tilt), np.radians(azimuth)
    z, a = np.radians(zen), np.radians(az)
    cos_inc = np.cos(z) * np.cos(b) + np.sin(z) * np.sin(b) * np.cos(a - ga)
    beam = dni * np.clip(cos_inc, 0, None)
    sky = dhi * (1 + np.cos(b)) / 2
    ground = ghi * albedo * (1 - np.cos(b)) / 2
    return np.where(ghi > 0, beam + sky + ground, 0.0)


def pv_ac_kw(ghi, temp_c, day_of_year: int, kwp: float, lat: float, lon: float, tilt: float = 20.0,
             azimuth: float = 180.0, derate: float = 0.86, inverter_eff: float = 0.96, shading: float = 0.0,
             age_years: float = 0.0, degradation_per_year: float = 0.005, gamma: float = -0.004, noct: float = 45.0):
    """AC output (kW) per interval. derate covers soiling, wiring, mismatch and nameplate tolerance (ASSUMED 0.86)."""
    if kwp <= 0:
        return np.zeros(len(ghi))
    poa = poa_irradiance(ghi, day_of_year, lat, lon, tilt, azimuth)
    tcell = np.asarray(temp_c, float) + poa / 800.0 * (noct - 20.0)
    dc = kwp * poa / 1000.0 * (1 + gamma * (tcell - 25.0)) * derate * (1 - shading) * \
        (1 - degradation_per_year) ** age_years
    return np.clip(dc * inverter_eff, 0, kwp * inverter_eff)
