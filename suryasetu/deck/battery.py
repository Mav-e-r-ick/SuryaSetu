"""A4 · Shared battery at the mall banks, added to the A2 neighbourhood plan (optional work package).

    py -3 -m suryasetu.deck.battery        # needs a finished A2 run (py -3 -m suryasetu.deck.coordinator)

Each mall bank whose own peak the A2 alone plans would raise gets one shared battery (owned by the DISCOM or a
neighbourhood aggregator, ASSUMED). It discharges exactly the kW the plans add above the bank's usual peak and
recharges in the bank's lowest blocks (valley filling, `ev_coordinator.water_fill`), never above the usual peak.
Sized to cover every package day (A-DK-BS-01). Then the A2 hold-back rule runs again with the batteries in place
(`coordinator.hold_back`, imported), so any remaining feeder or station problem still holds sites back.

Money, all ASSUMED (A-DK-BS-02..05): capex per kWh (low / central / high), O&M, degradation per kWh discharged,
28 package days scaled to a year. Shown beside the no-battery result; a payback longer than the battery's life is
reported as such.
"""
from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd

from . import common as C

VERSION = "deck-battery/1"
ETA_RT = 0.88                                      # A-DK-BS-01 round-trip efficiency
DOD = 0.90
CAPEX_INR_KWH = dict(low=12_000, central=18_000, high=25_000)   # A-DK-BS-02, installed LFP incl. PCS
OM_PCT_YR = 0.02                                   # A-DK-BS-03
CYCLES, LIFE_YR = 6000, 12                          # A-DK-BS-04
YEAR_FACTOR = 365 / 28                              # A-DK-BS-05
DT = 0.25


def dispatch(bank_plan: np.ndarray, usual_peak: float, p_kw: float | None = None) -> np.ndarray:
    """Battery kW at the bank (+ = charging, - = discharging) keeping the bank at or below its usual peak."""
    from .ev_coordinator import water_fill
    dis = np.clip(bank_plan - usual_peak, 0, None)
    if p_kw is not None:
        dis = np.minimum(dis, p_kw)
    e = dis.sum() * DT / ETA_RT
    free = np.where(dis <= 0)[0]
    head = np.clip(usual_peak - 1.0 - bank_plan[free], 0, None)
    cap = min(p_kw if p_kw is not None else dis.max(initial=0.0), float(head.max(initial=0.0))) if len(free) else 0.0
    ch = water_fill(bank_plan, free, e, max(cap, 1e-6)) if e > 0 else np.zeros(96)
    return ch - dis


def energy_needed(b: np.ndarray) -> float:
    """Usable kWh a periodic daily cycle needs (charging at sqrt(eta) in, discharging at sqrt(eta) out)."""
    eta = np.sqrt(ETA_RT)
    flow = np.where(b > 0, b * eta, b / eta) * DT
    cum = np.cumsum(np.r_[flow, flow])                 # two days: the cycle wraps over midnight
    return float(cum.max() - cum.min()) if len(cum) else 0.0


def run(nb_run: str | None = None, force: bool = False, progress=print) -> dict:
    from . import coordinator as CO
    folder_nb = C.RESULTS / nb_run if nb_run else C.latest("NB")
    if folder_nb is None:
        raise FileNotFoundError("no A2 run: py -3 -m suryasetu.deck.coordinator")
    nb = C.jload(folder_nb / "statement.json")
    out = C.jload(folder_nb / "days.json")
    pl = pd.DataFrame(nb["placement"])
    nodes = CO.nodes_for(pl)
    inputs = dict(version=VERSION, nb=nb["run_id"], eta=ETA_RT, dod=DOD, capex=CAPEX_INR_KWH, om=OM_PCT_YR, cycles=CYCLES,
                  life=LIFE_YR, year_factor=YEAR_FACTOR)
    rid = C.run_id("BS", inputs)
    folder = C.RESULTS / rid
    if (folder / "statement.json").exists() and not force:
        return C.jload(folder / "statement.json")
    from ..s300 import provider as PR
    prov = PR.get()
    malls = pl[pl.kind == "Mall"]
    # 1. size: per bank, the largest kW and kWh any package day needs
    need = {b: dict(p=0.0, e=0.0) for b in malls.bank_id}
    plans_by_day = []
    for d in out:
        u = {k: np.asarray(v) for k, v in d["series"]["usual"].items()}
        a = {k: np.asarray(v) for k, v in d["series"]["alone"].items()}
        for _, r in malls.iterrows():
            base = prov.node_day_stored(r.bank_id, d["date"])["baseline_kw"].to_numpy(float)
            bp = base + (a[r.site_id] - u[r.site_id])
            bt = dispatch(bp, base.max())
            need[r.bank_id]["p"] = max(need[r.bank_id]["p"], float(-bt.min(initial=0.0)), float(bt.max(initial=0.0)))
            need[r.bank_id]["e"] = max(need[r.bank_id]["e"], energy_needed(bt))
        plans_by_day.append((d, u, a))
    size = {b: dict(power_kw=round(v["p"], 1), usable_kwh=round(v["e"], 1), nameplate_kwh=round(v["e"] / DOD, 1)) for b, v in need.items()}
    # 2. re-coordinate with the batteries in place
    nodes_b = {n: dict(v, sites=list(v["sites"])) for n, v in nodes.items()}
    for _, r in malls.iterrows():
        for col in ("bank_id", "feeder_id", "station_id"):
            nodes_b[r[col]]["sites"].append(f"BESS@{r.bank_id}")
    rows, cyc = [], {b: 0.0 for b in size}
    for d, u, a in plans_by_day:
        fixed = {}
        for _, r in malls.iterrows():
            base = prov.node_day_stored(r.bank_id, d["date"])["baseline_kw"].to_numpy(float)
            bt = dispatch(base + (a[r.site_id] - u[r.site_id]), base.max(), size[r.bank_id]["power_kw"])
            fixed[f"BESS@{r.bank_id}"] = bt
            cyc[r.bank_id] += float(np.clip(-bt, 0, None).sum() * DT)
        coord, held, actions, net = CO.hold_back(d["date"], u, a, nodes_b, fixed=fixed)
        sav_alone = {s["site_id"]: s["alone_saving_inr"] for s in d["sites"]}
        sav_nb = {s["site_id"]: s["coordinated_saving_inr"] for s in d["sites"]}
        rows.append(dict(date=d["date"], held_without_battery=len(d["actions"]), held_with_battery=len(held),
                         saving_alone_inr=sum(sav_alone.values()), saving_no_battery_inr=sum(sav_nb.values()),
                         saving_with_battery_inr=sum(v for k, v in sav_alone.items() if k not in held),
                         new_peaks_with_battery=int(sum(v["new_peak"] for v in net.values())),
                         limits_hold=bool(all(v["limit_holds"] for v in net.values()))))
    days = pd.DataFrame(rows)
    restored = float(days.saving_with_battery_inr.sum() - days.saving_no_battery_inr.sum())
    kwh = sum(v["nameplate_kwh"] for v in size.values())
    thr = sum(cyc.values())
    money = {}
    for case, c in CAPEX_INR_KWH.items():
        capex = kwh * c
        degr_per_kwh = c / (CYCLES * DOD)
        annual_value = restored * YEAR_FACTOR
        annual_cost = capex * OM_PCT_YR + thr * YEAR_FACTOR * degr_per_kwh
        net_yr = annual_value - annual_cost
        pb = capex / net_yr if net_yr > 0 else None
        money[case] = dict(capex_inr=capex, capex_inr_per_kwh=c, degradation_inr_per_kwh=degr_per_kwh,
                           annual_restored_saving_inr=annual_value, annual_om_inr=capex * OM_PCT_YR,
                           annual_degradation_inr=thr * YEAR_FACTOR * degr_per_kwh, annual_net_inr=net_yr,
                           payback_years=pb, pays_back_within_life=bool(pb is not None and pb <= LIFE_YR))
    st = dict(run_id=rid, version=VERSION, generated=time.strftime("%Y-%m-%d %H:%M"), inputs=inputs,
              banner="SYNTHETIC SITES · ASSUMED BATTERY COSTS · SIMULATED EXECUTION",
              labels=dict(plans="SIMULATED_EXECUTION (A2 run " + nb["run_id"] + ")", battery="SIMULATED_EXECUTION",
                          costs="ASSUMED (A-DK-BS-02..05)", annualised="ASSUMED: 28 March days x 365/28"),
              size=size, total_nameplate_kwh=kwh, throughput_kwh_28d=thr,
              side_by_side=dict(sites_held_no_battery=int(days.held_without_battery.sum()), sites_held_with_battery=int(days.held_with_battery.sum()),
                                saving_alone_inr=float(days.saving_alone_inr.sum()), saving_no_battery_inr=float(days.saving_no_battery_inr.sum()),
                                saving_with_battery_inr=float(days.saving_with_battery_inr.sum()), restored_inr_28d=restored,
                                new_peaks_with_battery=int(days.new_peaks_with_battery.sum()), limits_hold=bool(days.limits_hold.all())),
              money=money, days=days.to_dict(orient="records"), command="py -3 -m suryasetu.deck.battery")
    C.jdump(folder / "statement.json", st)
    from . import reports
    reports.battery(st)
    progress(f"[deck A4] {rid}: restored Rs {restored:,.0f} over 28 days with {kwh:,.0f} kWh")
    return st


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--nb-run", default=None)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    st = run(a.nb_run, a.force)
    m = st["money"]["central"]
    print(f"{st['run_id']}: {st['total_nameplate_kwh']:,.0f} kWh; payback (central) "
          f"{'never' if m['payback_years'] is None else f'{m['payback_years']:.1f} years'}")


if __name__ == "__main__":
    main()
