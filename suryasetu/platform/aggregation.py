"""
Utility aggregation: households -> distribution transformer -> feeder, and the two institutional reports.

  transformer_view   loading against rating and the DISCOM operating threshold, peak reduction, rebound analysis
                     (any interval where the managed load exceeds the unmanaged load by more than a tolerance, and
                     whether a NEW peak was created), IEC 60076-7 hot-spot and ageing (suryasetu/thermal.py, reused)
  forecast_band      aggregate P10 / P50 / P90 with two uncertainty-propagation methods (independent summation vs
                     empirical aggregate residuals, from the validation run) and the missing-consumer adjustment
                     (homes with no data are represented by their estimated profile and counted separately)
  discom_report      network overview, transformer intelligence, demand forecast, flexibility event, financial lines;
                     estimates and verified results are separate fields. Household data appears only as pseudonymous,
                     consented aggregates.
  sldc_report        aggregated flexibility per 15-minute time block and area, availability window, confidence,
                     expected vs delivered response. INFORMATIONAL: not a certified dispatchable resource.
"""
from __future__ import annotations

import numpy as np

BLOCKS = 96
DT_H = 0.25


def hh(b):
    b = int(b) % BLOCKS
    return f"{b // 4:02d}:{(b % 4) * 15:02d}"


def rebound(unmanaged_kw, managed_kw, tol_kw=1.0) -> dict:
    u, m = np.asarray(unmanaged_kw, float), np.asarray(managed_kw, float)
    up = m - u
    blocks = np.where(up > tol_kw)[0]
    return dict(rebound_intervals=int(len(blocks)), rebound_kwh=float(np.clip(up, 0, None).sum() * DT_H),
                max_rebound_kw=float(up.max()), rebound_windows=_windows(up > tol_kw),
                new_peak_created=bool(m.max() > u.max() + 1e-6), managed_peak_kw=float(m.max()),
                managed_peak_at=hh(int(np.argmax(m))), unmanaged_peak_kw=float(u.max()),
                unmanaged_peak_at=hh(int(np.argmax(u))))


def _windows(mask):
    out, s = [], None
    for i, v in enumerate(list(mask) + [False]):
        if v and s is None:
            s = i
        if not v and s is not None:
            out.append(f"{hh(s)}-{hh(i)}")
            s = None
    return out


def transformer_view(series: dict, rating_kva: float, pf: float, threshold_pct: float, ambient_c=None) -> dict:
    """series: name -> 96 kW (e.g. unmanaged, forecast_p50, managed, actual)."""
    cap = rating_kva * pf
    out = dict(rating_kva=rating_kva, power_factor=pf, rating_kw=cap, operating_threshold_pct=threshold_pct,
               threshold_kw=cap * threshold_pct / 100.0, profiles={})
    for k, v in series.items():
        v = np.asarray(v, float)
        load = v / cap * 100
        out["profiles"][k] = dict(peak_kw=float(v.max()), peak_at=hh(int(np.argmax(v))),
                                  peak_loading_pct=float(load.max()), energy_kwh=float(v.sum() * DT_H),
                                  evening_peak_kw=float(v[72:92].max()),
                                  intervals_above_threshold=int((load > threshold_pct).sum()),
                                  intervals_above_rating=int((load > 100).sum()),
                                  kwh_above_threshold=float(np.clip(v - cap * threshold_pct / 100, 0, None).sum()
                                                            * DT_H))
    if "unmanaged" in series and "managed" in series:
        u, m = np.asarray(series["unmanaged"]), np.asarray(series["managed"])
        out["peak_reduction_kw"] = float(u.max() - m.max())
        out["peak_reduction_pct"] = float(100 * (u.max() - m.max()) / u.max())
        out["evening_peak_reduction_kw"] = float(u[72:92].max() - m[72:92].max())
        out["rebound"] = rebound(u, m)
    if ambient_c is not None:
        from ..config import TransformerCfg
        from ..thermal import day_cycle
        c = TransformerCfg(rating_kva=rating_kva, power_factor=pf)
        th = {}
        for k, v in series.items():
            K = np.abs(np.asarray(v, float)) / pf / rating_kva
            r = day_cycle(K, np.asarray(ambient_c, float), c)
            th[k] = dict(max_hotspot_c=float(np.max(r["hotspot"])), loss_of_life_h=float(r["loss_of_life_h"]),
                         max_top_oil_c=float(np.max(r["top_oil"])))
        out["thermal"] = th
        out["thermal_method"] = "IEC 60076-7 difference equations (suryasetu/thermal.py), ONAN parameters"
    return out


def forecast_band(p50_homes: np.ndarray, hour_q10, hour_q90, agg_rel_q10=None, agg_rel_q90=None,
                  missing_mask=None) -> dict:
    """p50_homes: (homes, 96). hour_q10/q90: household residual quantiles by hour (kW).
    agg_rel_q10/q90: empirical relative residual quantiles of the AGGREGATE by hour (validation)."""
    P = np.asarray(p50_homes, float)
    hour = np.arange(BLOCKS) // 4
    p50 = P.sum(0)
    lo_i = p50 - np.sqrt(P.shape[0] * np.asarray(hour_q10)[hour] ** 2)
    hi_i = p50 + np.sqrt(P.shape[0] * np.asarray(hour_q90)[hour] ** 2)
    out = dict(p50=p50.tolist(), independent=dict(p10=lo_i.tolist(), p90=hi_i.tolist(),
                                                   note="assumes independent household errors (too narrow)"))
    if agg_rel_q10 is not None:
        out["empirical"] = dict(p10=(p50 * (1 + np.asarray(agg_rel_q10)[hour])).tolist(),
                                p90=(p50 * (1 + np.asarray(agg_rel_q90)[hour])).tolist(),
                                note="aggregate residual quantiles from validation (captures correlation)")
    if missing_mask is not None:
        mm = np.asarray(missing_mask, bool)
        out["homes_without_data"] = int(mm.sum())
        out["share_estimated_pct"] = float(100 * P[mm].sum() / max(P.sum(), 1e-9))
    return out


def sldc_report(blocks_kw: dict, area: str, confidence: dict, delivered_kw=None, window=(72, 92)) -> dict:
    """blocks_kw: tier -> 96 kW of aggregated flexibility (reduction available)."""
    rows = []
    for b in range(BLOCKS):
        if not (window[0] <= b < window[1]):
            continue
        rows.append(dict(block=b + 1, time=f"{hh(b)}-{hh(b + 1)}",
                         **{f"{k}_kw": float(np.asarray(v)[b]) for k, v in blocks_kw.items()},
                         delivered_kw=None if delivered_kw is None else float(np.asarray(delivered_kw)[b])))
    exp_ = np.asarray(blocks_kw.get("approved", np.zeros(BLOCKS)))[window[0]:window[1]]
    dl = None if delivered_kw is None else np.asarray(delivered_kw)[window[0]:window[1]]
    return dict(area=area, window=f"{hh(window[0])}-{hh(window[1])}", time_blocks=rows,
                expected_mwh=float(exp_.sum() * DT_H / 1000), delivered_mwh=None if dl is None else
                float(dl.sum() * DT_H / 1000), delivery_ratio=None if dl is None or exp_.sum() <= 0 else
                float(dl.sum() / exp_.sum()), confidence=confidence,
                status="INFORMATIONAL FORECAST - not a certified, contracted or dispatchable resource. Dispatch needs "
                       "programme qualification, contracts, telemetry and SLDC authorisation.")
