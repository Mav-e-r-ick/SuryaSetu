"""
Per-transformer experiment: operational cases A-H for one benchmark and one price scenario.

  A unmanaged baseline
  B minimise the evening (18-23, the deck's peak window) peak, price-neutral (tie-break: least energy)
  C minimise procurement cost (price-aware solar-hour shifting), battery-free
  D minimise procurement cost subject to the evening peak cap achieved by B (or the 25 % target if reachable)
  E the deck's assumptions: (i) abstract lossless 45 kW x 2.45 h block valued at the price; (ii) physical test -
    largest evening energy the devices can remove (terminal inventory restored) and largest evening peak reduction
  F battery-free coordination (= D without a battery)
  G D with a DT-scale utility battery (ASSUMED 100 kWh / 50 kW) including throughput wear in the objective
  H price-blind: minimise the all-day peak without seeing prices (tie-break: least energy)
"""
from __future__ import annotations

import numpy as np

from . import DT_H
from . import economics as EC
from . import flexible_loads as FX
from . import inventory as INV
from . import optimiser as OP

PPT_EVENING = np.r_[np.zeros(72, bool), np.ones(20, bool), np.zeros(4, bool)]     # 18:00-23:00


def summarise(name, res, base, price, B, tariffs, enrolled_homes, wear_rs_kwh=0.0):
    acc = INV.check(res, base, B.devices)
    dec = INV.decompose(res["import_kw"], base)
    arb = EC.arbitrage(res["import_kw"], base, price)
    bh = B.own_by_home
    scn_home = EC.home_import(bh, res, B.devices)
    part = np.array(sorted(enrolled_homes)) if enrolled_homes is not None else None
    bills = {k: EC.bill_distribution(bh, scn_home, t, part) for k, t in tariffs.items()}
    bills_all = {k: EC.bill_distribution(bh, scn_home, t) for k, t in tariffs.items()}
    imp = res["import_kw"]
    wear = float(res["battery"]["dis"].sum() * DT_H * wear_rs_kwh) if "battery" in res else 0.0
    return dict(case=name, evening_peak_kw=float(imp[PPT_EVENING].max()),
                evening_peak_reduction=float(1 - imp[PPT_EVENING].max() / base[PPT_EVENING].max()),
                day_peak_kw=float(imp.max()), daytime_peak_kw=float(imp[36:68].max()),
                max_loading_of_rating=float(imp.max() / B.rating_kw),
                evening_kwh_removed=float((base[PPT_EVENING].sum() - imp[PPT_EVENING].sum()) * DT_H),
                energy=dec, terminal=acc["terminal"], block_balance_max_abs_kw=acc["block_balance_max_abs_kw"],
                procurement=arb, bills_participants=bills, bills_all_homes=bills_all, battery_wear_rs=wear,
                energy_saved=INV.saved_energy_claim(dec))


def run_cases(B, price, tariffs, battery=None, peak_target=0.25, enrolled=None, enrolled_homes=None):
    base = B.baseline_import()
    T = {}
    T["A"] = dict(case="A", evening_peak_kw=float(base[PPT_EVENING].max()), day_peak_kw=float(base.max()),
                  energy_kwh=float(base.sum() * DT_H), procurement_cost=EC.procurement(base, price),
                  max_loading_of_rating=float(base.max() / B.rating_kw))
    rb = OP.solve(B.fixed_kw, B.devices, B.rating_kw, "evening_peak", window=PPT_EVENING, enrolled=enrolled)
    T["B"] = summarise("B", rb, base, price, B, tariffs, enrolled_homes)
    rc = OP.solve(B.fixed_kw, B.devices, B.rating_kw, "cost", price=price, enrolled=enrolled)
    T["C"] = summarise("C", rc, base, price, B, tariffs, enrolled_homes)
    target = base[PPT_EVENING].max() * (1 - peak_target)
    cap = max(target, T["B"]["evening_peak_kw"] + 0.1)
    rd = OP.solve(B.fixed_kw, B.devices, B.rating_kw, "cost_with_peak_cap", price=price, window=PPT_EVENING,
                  peak_cap=cap, enrolled=enrolled)
    T["D"] = summarise("D", rd, base, price, B, tariffs, enrolled_homes)
    T["D"]["peak_cap_kw"] = cap
    T["D"]["target_25pct_feasible"] = bool(T["B"]["evening_peak_kw"] <= target + 1e-6)
    T["F"] = dict(T["D"], case="F", note="battery-free coordination = D")
    if battery is not None:
        rg = OP.solve(B.fixed_kw, B.devices, B.rating_kw, "cost_with_peak_cap", price=price, window=PPT_EVENING,
                      peak_cap=cap, battery=battery, enrolled=enrolled)
        T["G"] = summarise("G", rg, base, price, B, tariffs, enrolled_homes, battery.wear_rs_per_kwh)
        T["G"]["battery_increment_vs_F_rs"] = -(T["G"]["procurement"]["delta_procurement"] -
                                                T["F"]["procurement"]["delta_procurement"]) - T["G"]["battery_wear_rs"]
    rh = OP.solve(B.fixed_kw, B.devices, B.rating_kw, "day_peak", enrolled=enrolled)
    T["H"] = summarise("H", rh, base, price, B, tariffs, enrolled_homes)
    re_ = OP.solve(B.fixed_kw, B.devices, B.rating_kw, "min_evening_energy", window=PPT_EVENING, enrolled=enrolled)
    T["E"] = case_e(B, base, price, re_, T["B"])
    return T


def case_e(B, base, price, r_max, rb):
    p = FX.PPT
    kw = p["homes"] * p["kw_per_home"]
    pr = EC.require_market(price)
    ev = np.argsort(-pr[PPT_EVENING])          # highest-price evening blocks
    sol = np.argsort(pr[36:68])                # lowest-price 09-17 blocks
    n = int(round(p["window_h"] * 4))
    e_idx = np.where(PPT_EVENING)[0][ev[:n]]
    s_idx = 36 + sol[:n]
    kwh = kw * p["window_h"]
    value = kwh * (pr[e_idx].mean() - pr[s_idx].mean())
    phys_max = float((base[PPT_EVENING].sum() - r_max["import_kw"][PPT_EVENING].sum()) * DT_H)
    net = float((r_max["import_kw"].sum() - base.sum()) * DT_H)
    return dict(case="E", ppt_abstract=dict(flexible_kw=kw, shifted_kwh=kwh, lossless=True,
                                            value_rs_at_price=float(value),
                                            spread_captured=float(pr[e_idx].mean() - pr[s_idx].mean()),
                                            label="DECK ASSUMPTION (hypothesis), valued at this price"),
                physical=dict(max_evening_kwh_removable=phys_max, net_energy_change_at_max_kwh=net,
                              ppt_target_kwh=kwh, kwh_share_of_target=phys_max / kwh,
                              max_evening_peak_reduction=rb["evening_peak_reduction"],
                              max_evening_kw_reduction=float(base[PPT_EVENING].max() - rb["evening_peak_kw"]),
                              ppt_target_kw=kw, feasible_110kwh=phys_max >= kwh - 1e-6,
                              feasible_25pct=rb["evening_peak_reduction"] >= 0.25 - 1e-6))
