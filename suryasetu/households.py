"""
What real Indian homes actually have to shift, measured from CEEW 15-minute smart-meter data.

From each home's metered load we extract two "service" profiles that SuryaSetu could re-time:
  * cooling_ac  - AC-like load: blocks where the home draws >= 0.9 kW, above its own cool-season
                  reference for that block plus 0.35 kW for fans/coolers/lights, capped at 1.6 kW
  * bursts      - short spikes (1-3 blocks) >= 0.5 kW above a rolling 2-hour median: pumps, geysers,
                  but also irons, kettles and mixers, so only a share of it is treated as shiftable
Everything else is the home's uncontrolled residual. Baseline = the real meter reading, exactly.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

AC_ON_KW = 0.9
AC_ALLOW_KW = 0.35
AC_CAP_KW = 1.6
BURST_KW = 0.5


def reference_profile(p: pd.DataFrame) -> pd.DataFrame:
    """Each home's median load per 15-min block over the cool months (Nov-Feb), outages excluded."""
    cool = p[p.index.month.isin([11, 12, 1, 2])]
    cool = cool.where(cool > 0)
    ref = cool.groupby(cool.index.hour * 4 + cool.index.minute // 15).median()
    return ref.fillna(p.median())


def decompose(p: pd.DataFrame):
    """Split each home's real load into cooling_ac, bursts and residual (all kW, same shape as p)."""
    blk = p.index.hour * 4 + p.index.minute // 15
    ref = reference_profile(p)
    refb = pd.DataFrame(ref.to_numpy()[blk], index=p.index, columns=p.columns)
    x = p.fillna(0.0)
    ac_on = x >= AC_ON_KW
    # require at least 4 consecutive "on" blocks so a single spike is not counted as AC
    run = ac_on.astype(int).rolling(4, min_periods=1).sum()
    sustained = (run >= 4) | (run.shift(-3) >= 4)
    ac = (x - refb - AC_ALLOW_KW).clip(lower=0, upper=AC_CAP_KW).where(ac_on & sustained, 0.0)
    rest = x - ac
    med = rest.rolling(9, center=True, min_periods=3).median()
    exc = (rest - med).where((rest - med) >= BURST_KW, 0.0)
    # keep only short spikes: blocks whose excess run is <= 3 blocks
    on = (exc > 0).astype(int)
    grp = (on != on.shift()).cumsum()
    runlen = on.groupby(grp, axis=0).transform("sum") if hasattr(on, "groupby") else on
    bursts = exc.where(runlen <= 3, 0.0)
    resid = x - ac - bursts
    return ac, bursts, resid


def _runlen(df: pd.DataFrame) -> pd.DataFrame:
    out = {}
    for c in df.columns:
        s = df[c]
        g = (s != s.shift()).cumsum()
        out[c] = s.groupby(g).transform("sum")
    return pd.DataFrame(out, index=df.index)


def decompose_fast(p: pd.DataFrame):
    """Same as decompose(), column-wise run lengths (pandas-version independent)."""
    blk = p.index.hour * 4 + p.index.minute // 15
    ref = reference_profile(p)
    refb = pd.DataFrame(ref.to_numpy()[blk], index=p.index, columns=p.columns)
    x = p.fillna(0.0)
    ac_on = (x >= AC_ON_KW).astype(int)
    rl = _runlen(ac_on) * ac_on
    ac = (x - refb - AC_ALLOW_KW).clip(lower=0, upper=AC_CAP_KW).where(rl >= 4, 0.0)
    rest = x - ac
    med = rest.rolling(9, center=True, min_periods=3).median()
    exc = (rest - med).where((rest - med) >= BURST_KW, 0.0)
    on = (exc > 0).astype(int)
    rl2 = _runlen(on) * on
    bursts = exc.where((rl2 >= 1) & (rl2 <= 3), 0.0)
    resid = x - ac - bursts
    return ac, bursts, resid


def ac_like_homes(ac: pd.DataFrame, min_share=0.3) -> list[str]:
    """Homes with AC-like load on at least `min_share` of May-Jul days."""
    s = ac[(ac.index.month >= 5) & (ac.index.month <= 7)]
    daily = (s > 0).groupby(s.index.date).any()
    share = daily.mean()
    return share[share >= min_share].index.tolist()


def summary(p, ac, bursts, resid, off):
    """Plain numbers for the evidence report."""
    n = p.shape[1]
    agg = p.fillna(0).sum(axis=1)
    blk = agg.index.hour * 4 + agg.index.minute // 15
    month = agg.index.month
    prof = agg.groupby([month, blk]).mean().unstack() / n
    peak_blk = prof.idxmax(axis=1)
    ev = (agg.index.hour >= 18) & (agg.index.hour < 23)
    late = (agg.index.hour >= 22) | (agg.index.hour < 1)
    summer = (month >= 4) & (month <= 9)
    day_ev = lambda df: df[ev & summer].sum(axis=1).groupby(df[ev & summer].index.date).sum() * 0.25 / n
    acl = ac_like_homes(ac)
    out = dict(
        homes=n, ac_like_homes=len(acl), ac_like_share=len(acl) / n,
        mean_kw_per_home=float(agg.mean() / n),
        monthly_mean_kw_per_home={int(k): float(v) for k, v in (agg.groupby(month).mean() / n).items()},
        monthly_peak_kw_per_home={int(k): float(prof.loc[k].max()) for k in prof.index},
        monthly_peak_time={int(k): f"{int(b) // 4:02d}:{int(b) % 4 * 15:02d}" for k, b in peak_blk.items()},
        summer_profile_kw_per_home=(agg[summer].groupby(blk[summer]).mean() / n).round(4).tolist(),
        winter_profile_kw_per_home=(agg[~summer].groupby(blk[~summer]).mean() / n).round(4).tolist(),
        supply_off_share=float(off.mean()),
        supply_off_by_hour={int(h): float(v) for h, v in off.groupby(off.index.hour).mean().items()},
        summer_evening_kwh_per_home_day=dict(
            total=float(day_ev(p.fillna(0)).mean()), ac=float(day_ev(ac).mean()),
            bursts=float(day_ev(bursts).mean())),
        summer_peak_component_kw_per_home=None,
        home_summer_22h_kw_quantiles=[float(v) for v in p[summer & (p.index.hour == 22)].mean().quantile([.1, .25, .5, .75, .9]).values],
        deck_assumption_kwh_per_home_day=0.3 * 2.45,
    )
    # what is running at the summer evening peak block
    sb = blk[summer]
    pk = int((agg[summer].groupby(sb).mean()).idxmax())
    sel = summer & (blk == pk)
    out["summer_peak_time"] = f"{pk // 4:02d}:{pk % 4 * 15:02d}"
    out["summer_peak_component_kw_per_home"] = dict(
        total=float(p.fillna(0)[sel].sum(axis=1).mean() / n), ac=float(ac[sel].sum(axis=1).mean() / n),
        bursts=float(bursts[sel].sum(axis=1).mean() / n))
    return out
