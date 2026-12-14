"""
The original deck's abstract flexible block (PPT_BASELINE) and participation subsets of the engine's devices.

PPT block: homes x kW/home flexible power held for a window of hours inside the evening, moved without losses to a
receiving window - the deck's arithmetic (45 kW x 2.45 h = 110.25 kWh). It is a HYPOTHESIS, not a device model.
"""
from __future__ import annotations

import numpy as np

PPT = dict(homes=150, kw_per_home=0.3, window_h=2.45, peak_before_kw=180.0, peak_after_kw=135.0, days=300,
           spread_rs=5.0, capex_rs=120000.0, software_rs_yr=12000.0, transformers=100000, ef_legacy=0.92)


def ppt_arithmetic(p=PPT):
    kw = p["homes"] * p["kw_per_home"]
    kwh = kw * p["window_h"]
    annual = kwh * p["days"]
    gross = annual * p["spread_rs"]
    net = gross - p["software_rs_yr"]
    return dict(flexible_kw=kw, shifted_kwh_day=kwh, shifted_kwh_year=annual, gross_rs_year=gross,
                net_rs_year=net, payback_months=p["capex_rs"] / net * 12,
                peak_reduction=(p["peak_before_kw"] - p["peak_after_kw"]) / p["peak_before_kw"],
                national=dict(flex_gw=kw * p["transformers"] / 1e6, shifted_twh=annual * p["transformers"] / 1e9,
                              value_crore=gross * p["transformers"] / 1e7,
                              co2_mt_legacy=annual * p["transformers"] / 1e3 * p["ef_legacy"] / 1e6))


def ppt_block_profile(kw, window_h, source_start_block, receive_start_block):
    """kW change profile: -kw over the source window, +kw over an equal receiving window (lossless, deck)."""
    n = int(round(window_h * 4))
    d = np.zeros(96)
    for k in range(n):
        d[(source_start_block + k) % 96] -= kw
        d[(receive_start_block + k) % 96] += kw
    frac = window_h * 4 - n
    return d, n, frac


def enrolled_subset(devices, share, seed=4417):
    """Deterministic participation subset: whole homes in a fixed random order (seed), share of homes enrolled."""
    homes = sorted({d["home"] for d in devices})
    order = np.random.default_rng(seed).permutation(homes)
    keep = set(order[:int(round(share * len(homes)))].tolist())
    return {i for i, d in enumerate(devices) if d["home"] in keep}, keep
