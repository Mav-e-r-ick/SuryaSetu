"""
DISCOM console view: many transformers in one sub-division, combined into dispatchable megawatts.

The prototype simulates DT #4417 in full. The other transformers in the sub-division are
*scaled* from it (rating, loading and flexible share vary by DT) so the console has a realistic
heat-map. That scaling is labelled as synthetic in the output.
"""
from __future__ import annotations

import numpy as np


def subdivision(n_dts: int, base_forecast_pct: np.ndarray, ss_pct: np.ndarray, rating_kva=250.0, pf=0.8,
                seed=19, feeder_names=("Feeder F-3", "Feeder F-7", "Feeder F-2", "Feeder F-5")):
    rng = np.random.default_rng(seed)
    ratings = rng.choice([100, 160, 200, 250, 315, 400], n_dts, p=[0.12, 0.2, 0.18, 0.25, 0.15, 0.10])
    peak_b = int(np.argmax(base_forecast_pct))
    reduction_share = 1 - ss_pct[peak_b] / base_forecast_pct[peak_b]
    rows = []
    for i in range(n_dts):
        load_factor = float(np.clip(rng.lognormal(np.log(0.80), 0.18), 0.45, 1.35))
        flex = float(np.clip(rng.normal(1.0, 0.25), 0.4, 1.6))
        f_pct = base_forecast_pct * load_factor
        s_pct = f_pct * (1 - reduction_share * flex * np.clip((base_forecast_pct - ss_pct) / max(base_forecast_pct[peak_b] - ss_pct[peak_b], 1e-6), 0, 1.2))
        dt_id = "DT #4417" if i == 0 else f"DT #{4400 + int(rng.integers(1, 99)):04d}-{i:02d}"
        if i == 0:
            f_pct, s_pct, rat = base_forecast_pct, ss_pct, rating_kva
        else:
            rat = float(ratings[i])
        relief_kw = float((f_pct.max() - s_pct.max()) / 100 * rat * pf)
        rows.append(dict(dt=dt_id, feeder=feeder_names[i % len(feeder_names)], rating_kva=rat,
                         forecast_peak_pct=float(f_pct.max()), forecast_peak_block=int(np.argmax(f_pct)),
                         suryasetu_peak_pct=float(s_pct.max()), relief_kw=relief_kw,
                         status="overload risk" if f_pct.max() >= 90 else ("watch" if f_pct.max() >= 80 else "ok"),
                         synthetic=i != 0))
    return rows


def scale_up(per_dt: dict, n_dts=100_000, days=300, ef=0.92, spread=5.0):
    """Deck slide 9 arithmetic, but driven by the measured per-DT results of the twin."""
    kw = per_dt["peak_reduction_kw"]
    kwh = per_dt["evening_kwh_shifted"]
    return dict(
        n_dts=n_dts,
        evening_flex_gw=kw * n_dts / 1e6,
        shifted_twh_yr=kwh * days * n_dts / 1e9,
        discom_saving_cr_yr=kwh * days * spread * n_dts / 1e7,
        co2_mt_yr_upper=kwh * days * n_dts / 1e3 * ef / 1e6,
    )
