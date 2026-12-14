"""
Time-of-day price intelligence: data-defined solar, evening, overnight and morning windows; period statistics;
seasonal / monthly comparisons; DAM vs G-DAM vs RTM; and the daily effective evening-to-solar spread distribution.

Public outputs carry only period-level aggregates over many days (owner decision Q2 forbids raw 15-min curves);
hourly profiles are written to the internal (gitignored) directory only.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SEASONS = {"summer": (3, 4, 5, 6), "monsoon": (7, 8, 9), "winter": (10, 11, 12, 1, 2)}
PROVISIONAL_EVENING = (72, 92)          # 18:00-23:00, comparison only
EVENING_LEN = 20                         # 5 h
NIGHT = (92, 20)                         # 23:00-05:00 (wraps)
VERY_HIGH = 9.0                          # INR/kWh: near the INR 10 cap
LOW = 3.0                                # INR/kWh
PPT_SPREAD = 5.0
PPT_WINDOW_BLOCKS = 10                   # 2.45 h ~ 10 blocks (2.5 h); the energy is kept at 110.25 kWh separately


def season_of(month):
    return next(k for k, v in SEASONS.items() if month in v)


def mask_range(a, b):
    m = np.zeros(96, bool)
    if a < b:
        m[a:b] = True
    else:
        m[a:] = True
        m[:b] = True
    return m


def evening_window(mean_profile, search=(56, 96)):
    """Data-defined evening window: the contiguous 5-h window with the highest mean price starting 14:00-23:00."""
    best, start = -np.inf, None
    for s in range(search[0], search[1]):
        idx = [(s + k) % 96 for k in range(EVENING_LEN)]
        v = mean_profile[idx].mean()
        if v > best:
            best, start = v, s
    m = np.zeros(96, bool)
    m[[(start + k) % 96 for k in range(EVENING_LEN)]] = True
    return m, start


def stats(values, volume=None):
    v = np.asarray(values, float).ravel()
    out = dict(mean=float(v.mean()), median=float(np.median(v)), min=float(v.min()), max=float(v.max()),
               p10=float(np.percentile(v, 10)), p90=float(np.percentile(v, 90)),
               volatility_cv=float(v.std() / v.mean()) if v.mean() else None,
               share_very_high=float((v >= VERY_HIGH).mean()), share_low=float((v <= LOW).mean()), n_blocks=int(v.size))
    if volume is not None:
        w = np.asarray(volume, float).ravel()
        out.update(mean_volume_gw=float(w.mean()), energy_gwh=float(w.sum() * 0.25),
                   volume_weighted_mean=float((v * w).sum() / w.sum()) if w.sum() else None)
    return out


def windows_for(price_df, solar_mask_by_month):
    """Per calendar month: data-defined solar mask (Grid-India) and evening mask (from that month's DAM mean)."""
    out = {}
    for m in range(1, 13):
        sub = price_df[price_df.index.month == m]
        if sub.empty:
            continue
        ev, s = evening_window(sub.mean().to_numpy())
        sol = solar_mask_by_month[m]
        night = mask_range(*NIGHT) & ~ev & ~sol
        morning = ~(ev | sol | night)
        out[m] = dict(solar=sol, evening=ev, night=night, morning=morning, evening_start_block=s)
    return out


def period_table(series, win, months=None):
    p, v = series.price, series.mcv_gw
    res = {}
    for per in ("solar", "evening", "night", "morning"):
        vals, vols = [], []
        for m, w in win.items():
            if months and m not in months:
                continue
            sel = p.index.month == m
            vals.append(p.loc[sel].to_numpy()[:, w[per]])
            vols.append(v.loc[sel].to_numpy()[:, w[per]])
        if vals:
            res[per] = stats(np.concatenate([x.ravel() for x in vals]), np.concatenate([x.ravel() for x in vols]))
    return res


def daily_spreads(series, win, k=PPT_WINDOW_BLOCKS):
    """Per day: (a) mean evening - mean solar; (b) capturable spread = mean of the k highest evening blocks minus
    mean of the k lowest solar blocks (a flexible load moving k blocks of energy)."""
    rows = []
    for d, r in series.price.iterrows():
        w = win[d.month]
        x = r.to_numpy(float)
        e, s = np.sort(x[w["evening"]]), np.sort(x[w["solar"]])
        rows.append(dict(date=d, mean_spread=float(x[w["evening"]].mean() - x[w["solar"]].mean()),
                         capturable_spread=float(e[-k:].mean() - s[:k].mean()),
                         night_minus_solar=float(x[w["night"]].mean() - x[w["solar"]].mean()),
                         evening_minus_night=float(x[w["evening"]].mean() - x[w["night"]].mean())))
    return pd.DataFrame(rows).set_index("date")


def spread_summary(df, col):
    v = df[col].to_numpy()
    q = lambda p: float(np.percentile(v, p))
    return dict(mean=float(v.mean()), median=q(50), p10=q(10), p25=q(25), p75=q(75), p90=q(90), min=float(v.min()),
                max=float(v.max()), share_ge_ppt_5=float((v >= PPT_SPREAD).mean()), share_le_0=float((v <= 0).mean()),
                n_days=int(v.size))


def hourly_profile(series, months):
    """24-value mean hourly profile (INTERNAL ONLY)."""
    sub = series.price[series.price.index.month.isin(months)]
    return sub.mean().to_numpy().reshape(24, 4).mean(axis=1)
