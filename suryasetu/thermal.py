"""
Transformer hot-spot and insulation ageing, IEC 60076-7 (2018) difference-equation method.

Inputs per 15-minute block: load factor K (apparent power / rating) and ambient temperature.
The equations are integrated with a 1-minute step (the standard requires Dt <= tau_w / 2).

Outputs: top-oil temperature, hot-spot temperature, relative ageing rate V and loss of life.
Ageing uses the non-thermally-upgraded paper law V = 2 ** ((theta_h - 98) / 6).
"""
from __future__ import annotations

import numpy as np

from .config import BLOCKS, TransformerCfg


def relative_ageing(theta_h):
    return 2.0 ** ((np.asarray(theta_h) - 98.0) / 6.0)


def steady_hotspot(K, theta_a, c: TransformerCfg):
    K = np.asarray(K)
    d_oil = c.theta_or * ((1 + c.R * K ** 2) / (1 + c.R)) ** c.x
    return theta_a + d_oil + c.hgr * K ** c.y


def simulate(K_blocks, amb_blocks, c: TransformerCfg, init=None, step_min=1.0):
    """Integrate IEC 60076-7 Annex-style difference equations.

    Returns dict with per-block arrays (value at end of block) and final state for chaining days.
    """
    K_blocks = np.asarray(K_blocks, float)
    amb_blocks = np.asarray(amb_blocks, float)
    n = len(K_blocks)
    if init is None:
        th_o = steady_hotspot(K_blocks[0], amb_blocks[0], c) - c.hgr * K_blocks[0] ** c.y
        d1 = c.k21 * c.hgr * K_blocks[0] ** c.y
        d2 = (c.k21 - 1) * c.hgr * K_blocks[0] ** c.y
    else:
        th_o, d1, d2 = init
    sub = int(round(15 / step_min))
    out_o = np.zeros(n)
    out_h = np.zeros(n)
    out_hmax = np.zeros(n)
    out_v = np.zeros(n)
    for b in range(n):
        K, ta = K_blocks[b], amb_blocks[b]
        vsum = 0.0
        hmax = -1e9
        for _ in range(sub):
            dt = step_min
            th_o += dt / (c.k11 * c.tau_o_min) * (
                ((1 + K ** 2 * c.R) / (1 + c.R)) ** c.x * c.theta_or - (th_o - ta))
            d1 += dt / (c.k22 * c.tau_w_min) * (c.k21 * c.hgr * K ** c.y - d1)
            d2 += dt / ((1 / c.k22) * c.tau_o_min) * ((c.k21 - 1) * c.hgr * K ** c.y - d2)
            th_h = th_o + d1 - d2
            hmax = max(hmax, th_h)
            vsum += relative_ageing(th_h) * dt
        out_o[b], out_h[b], out_hmax[b] = th_o, th_h, hmax
        out_v[b] = vsum / 15.0
    return dict(top_oil=out_o, hotspot=out_h, hotspot_max=out_hmax, V=out_v,
                loss_of_life_h=float(out_v.sum() * 0.25), state=(th_o, d1, d2))


def day_cycle(K_blocks, amb_blocks, c: TransformerCfg):
    """Run the same day twice so the oil starts from its own overnight state (periodic steady state)."""
    first = simulate(K_blocks, amb_blocks, c)
    return simulate(K_blocks, amb_blocks, c, init=first["state"])


def ageing_cost_segments(amb, c: TransformerCfg, breaks=(0.0, 0.6, 0.7, 0.8, 0.9, 1.0, 1.2)):
    """Convex piecewise-linear cost (Rs per kVA-hour) of loading above each breakpoint, per block.

    Uses steady-state hot spot at the block's ambient and values insulation life at
    replacement_cost / normal_life (Rs per hour of life at V = 1). Returns (widths_kva, slopes[b, seg]).
    """
    life_rs_per_h = c.replacement_cost_rs / c.normal_life_h
    Ks = np.array(breaks)
    widths = np.diff(Ks) * c.rating_kva
    slopes = np.zeros((len(amb), len(widths)))
    for b, ta in enumerate(amb):
        V = relative_ageing(steady_hotspot(Ks, ta, c))
        cost_h = life_rs_per_h * V                 # Rs per hour of operation at loading K
        slopes[b] = np.maximum(np.diff(cost_h) / widths, 0)
    slopes = np.maximum.accumulate(slopes, axis=1)  # enforce convexity
    return widths, slopes
