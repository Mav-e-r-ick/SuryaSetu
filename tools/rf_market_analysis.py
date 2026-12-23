"""
PPT-BCE-01 market and renewable analysis: period statistics by market and season, data-defined windows, DAM vs
G-DAM vs RTM, daily evening-to-solar spread distributions, bid-volume and generation-mix relationships.

Public outputs: period-level aggregates only. Internal (gitignored): hourly mean profiles.

    python tools/rf_market_analysis.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from suryasetu.experiments.renewable_flexibility import market_data as MD        # noqa: E402
from suryasetu.experiments.renewable_flexibility import price_profiles as PP      # noqa: E402
from suryasetu.experiments.renewable_flexibility import renewable_profiles as RP  # noqa: E402
from suryasetu.experiments.renewable_flexibility import schemas as SC             # noqa: E402

OUT = ROOT / "results" / "renewable_flexibility_experiment"


def analyse(M=None, g=None):
    if M is None:
        M, _ = MD.load_markets()
    if g is None:
        g, _, _ = RP.load()
    dam = M["DAM"]
    solar = {m: RP.solar_window(g, m)[0] for m in range(1, 13)}
    win = PP.windows_for(dam.price, solar)
    hhmm = lambda b: f"{b // 4:02d}:{b % 4 * 15:02d}"
    windows = {m: dict(solar=f"{hhmm(int(np.where(w['solar'])[0].min()))}-{hhmm(int(np.where(w['solar'])[0].max()) + 1)}",
                       evening=f"{hhmm(w['evening_start_block'])}-{hhmm((w['evening_start_block'] + 20) % 96)}",
                       solar_blocks=int(w["solar"].sum()))
               for m, w in win.items()}
    periods = {}
    for mk, s in M.items():
        periods[mk] = dict(all=PP.period_table(s, win))
        for sn, months in PP.SEASONS.items():
            periods[mk][sn] = PP.period_table(s, win, months)
    # DAM vs G-DAM vs RTM on common days, by period
    common = dam.price.index.intersection(M["GDAM"].price.index).intersection(M["RTM"].price.index)
    diff = {}
    for per in ("solar", "evening", "night", "morning"):
        vals = {mk: [] for mk in M}
        for d in common:
            w = win[d.month][per]
            for mk in M:
                vals[mk].append(M[mk].price.loc[d].to_numpy()[w].mean())
        diff[per] = dict(dam=float(np.mean(vals["DAM"])), gdam=float(np.mean(vals["GDAM"])),
                         rtm=float(np.mean(vals["RTM"])), gdam_minus_dam=float(np.mean(vals["GDAM"]) - np.mean(vals["DAM"])),
                         rtm_minus_dam=float(np.mean(vals["RTM"]) - np.mean(vals["DAM"])), days=int(len(common)))
    # daily spreads
    spreads = {}
    for mk, s in M.items():
        df = PP.daily_spreads(s, win)
        spreads[mk] = dict(all={c: PP.spread_summary(df, c) for c in df.columns})
        for sn, months in PP.SEASONS.items():
            sub = df[df.index.month.isin(months)]
            spreads[mk][sn] = {c: PP.spread_summary(sub, c) for c in df.columns}
        mon = df.groupby(df.index.month).mean()
        spreads[mk]["monthly_mean"] = {int(k): {c: float(v[c]) for c in df.columns} for k, v in mon.iterrows()}
    # evening vs night: is the night cheaper after the evening peak?
    dfd = PP.daily_spreads(dam, win)
    night_vs_evening = dict(share_days_night_cheaper_than_evening=float((dfd.evening_minus_night > 0).mean()),
                            share_days_night_above_solar_by_rs3=float((dfd.night_minus_solar >= 3).mean()))
    # bid volumes (contemporaneous, inside IEX) vs price
    rel = {}
    for mk, s in M.items():
        p, sb = s.price.to_numpy().ravel(), s.sell_bid_gw.to_numpy().ravel()
        ok = ~np.isnan(sb)
        rel[mk] = dict(spearman_price_vs_sell_bids=float(pd.Series(p[ok]).corr(pd.Series(sb[ok]), method="spearman")),
                       note="contemporaneous within the market; correlation is not causation")
    # generation mix climatology (2025-26) vs DAM month-hour mean (2023-25): NON-CONTEMPORANEOUS
    mh = RP.month_hour(g)
    dm = dam.price.copy()
    dm["month"] = dm.index.month
    ph = dm.groupby("month").mean()
    rows = []
    for (mo, hr), r in mh.iterrows():
        if mo in ph.index:
            tot = r[["solar_mw", "wind_mw", "thermal_mw", "hydro_mw", "gas_mw", "nuclear_mw"]].sum()
            rows.append(dict(month=mo, hour=hr, price=float(ph.loc[mo, list(range(hr * 4, hr * 4 + 4))].mean()),
                             solar_share=r.solar_mw / tot, thermal_share=r.thermal_mw / tot,
                             net_load=r.demand_met_mw - r.solar_mw - r.wind_mw, demand=r.demand_met_mw))
    x = pd.DataFrame(rows)
    corr = {c: float(x.price.corr(x[c], method="spearman")) for c in ("solar_share", "thermal_share", "net_load",
                                                                      "demand")}
    X = np.c_[np.ones(len(x)), x.solar_share, x.demand / 1e5]
    beta, *_ = np.linalg.lstsq(X, x.price, rcond=None)
    r2_solar = 1 - ((x.price - X @ beta) ** 2).sum() / ((x.price - x.price.mean()) ** 2).sum()
    X2 = np.c_[np.ones(len(x)), x.demand / 1e5]
    b2, *_ = np.linalg.lstsq(X2, x.price, rcond=None)
    r2_dem = 1 - ((x.price - X2 @ b2) ** 2).sum() / ((x.price - x.price.mean()) ** 2).sum()
    gen = dict(method="month x hour climatology: Grid-India 2025-26 mix vs IEX DAM 2023-25 prices - "
                      "NON-CONTEMPORANEOUS; association only, no causal claim",
               spearman_with_price=corr, r2_demand_only=float(r2_dem), r2_demand_plus_solar_share=float(r2_solar),
               n_cells=int(len(x)))
    hourly = {mk: {sn: PP.hourly_profile(s, months).tolist() for sn, months in PP.SEASONS.items()} for mk, s in M.items()}
    return dict(windows=windows, periods=periods, market_differences=diff, spreads=spreads,
                night_vs_evening=night_vs_evening, bid_volume_relationship=rel, generation_mix_relationship=gen,
                coverage={mk: s.coverage for mk, s in M.items()}), hourly, win


def main():
    pub, hourly, _ = analyse()
    env = SC.envelope(
        data_provenance="IEX DAM/G-DAM/RTM 15-min (third-party copy, internal licence) + Grid-India PSP 15-min mix "
                        "(third-party copy) + CERC MMC 2023-24 (qualitative)",
        reference_period="prices 2023-01-01..2025-10-01; generation 2025-10-13..2026-10-12", source_year="2023-2026",
        price_market_type="DAM; G-DAM (GREEN_MARKET_PRICE_REFERENCE - NOT TOTAL_DISCOM_PROCUREMENT_COST); RTM",
        geographic_scope="all-India exchange (IEX) and all-India generation", assumptions=[
            "solar window = blocks with all-India solar >= 50 % of the month's mean daily peak (Grid-India 2025-26)",
            "evening window = 5-h contiguous window with the highest monthly mean DAM price starting 14:00-23:00",
            "night = 23:00-05:00 excluding the other windows; morning = the remainder",
            "seasons: summer Mar-Jun, monsoon Jul-Sep, winter Oct-Feb"],
        temporal_resolution="15 min (aggregated to periods)", energy_balance="n/a (market analysis)",
        physical_constraints="n/a", evidence_class="REAL - MEASURED market records (aggregated); generation-mix "
                                                    "relationship NON-CONTEMPORANEOUS",
        uncertainty="period statistics over 1,003-1,005 days; climatology relationship indicative only",
        limitations=["third-party data copy; IEX terms -> no raw curves published",
                     "generation mix does not overlap the price period", "exchange prices are not DISCOM average cost"],
        **pub)
    SC.scan_public(env)
    (OUT / "market_profiles").mkdir(parents=True, exist_ok=True)
    (OUT / "renewable_profiles").mkdir(parents=True, exist_ok=True)
    (OUT / "internal").mkdir(parents=True, exist_ok=True)
    txt = json.dumps(SC.round_floats(env), indent=1, sort_keys=True, default=str)
    (OUT / "price_profiles.json").write_text(txt, encoding="utf-8")
    (OUT / "market_profiles" / "period_statistics.json").write_text(json.dumps(SC.round_floats(
        dict(periods=pub["periods"], market_differences=pub["market_differences"], windows=pub["windows"])), indent=1,
        sort_keys=True), encoding="utf-8")
    (OUT / "renewable_profiles" / "generation_mix_relationship.json").write_text(json.dumps(SC.round_floats(
        dict(generation_mix_relationship=pub["generation_mix_relationship"],
             bid_volume_relationship=pub["bid_volume_relationship"])), indent=1, sort_keys=True), encoding="utf-8")
    (OUT / "internal" / "hourly_price_profiles_INTERNAL.json").write_text(json.dumps(SC.round_floats(hourly), indent=1), encoding="utf-8")
    d = pub["market_differences"]
    print(json.dumps({k: (round(v["dam"], 2), round(v["gdam"], 2), round(v["rtm"], 2)) for k, v in d.items()}))


if __name__ == "__main__":
    main()
