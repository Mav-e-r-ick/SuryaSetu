"""D1 · Meena with an EV: her e-car charged by the transformer EV coordinator, paid under the SuryaSetu flexibility contract.

    py -3 -m suryasetu.deck.household_ev          # every day of 2020 (about 5 min)

Meena (the replay's demonstration home on DT #4417, a real CEEW meter) is given one home e-car with the A3 car
assumptions (`ev_sessions.CAR`, A-DK-EV-01: 3.3 kW home charger, 4-10 kWh a day, plugged in 17:30-21:00, leaving
07:00-09:00). Every day she charges alongside the transformer's other EVs at the 15 % share (38 homes):

  * usual: her car charges at full power from plug-in until full (`ev_coordinator.uncoordinated`);
  * SuryaSetu: the car is planned with the other EVs by the A3 coordinator (`ev_coordinator.coordinated`), on the
    7-day forecast of the transformer load, finished by the departure she declared.

Her money, per day, from the two charging profiles (nothing else changes):

  * ToD bill change on the replay's household tariff (`mv.tod_rate`, A-DK-BT-05);
  * flexibility payment: the kWh her car moves out of 17:00-22:00, at the contract's Rs 3/kWh x 80 % customer share
    (the default SuryaSetu flexibility contract of the Economics screen, `s300.finance`);
  * a day on which the plan would cost her more is credited back (no-loss guarantee).

Her AC and pump result from the A1 run is added unchanged. Labels: REAL_PUBLIC meter, SYNTHETIC car (ASSUMED
A-DK-EV-01..04), SIMULATED_EXECUTION charging and settlement. Every figure is what the run gives.
"""
from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd

from . import common as C
from . import ev_coordinator as EVC
from . import ev_sessions as EV

VERSION = "deck-household-ev/1"
SHARE = 0.15                                   # the transformer's EV homes alongside Meena (38 of 251)
CONTRACT = dict(delivered_inr_kwh=3.0, customer_share=0.8, window_from=17, window_to=22)
DT = 0.25


def meena_car(home: int, seed: int = 4417) -> dict:
    """Meena's usual car pattern, drawn as `ev_sessions.fleet` draws a car (same ranges, her own seed)."""
    r = np.random.default_rng(seed * 7919 + home + 1)
    return dict(home=home, kind="car", p_kw=float(EV.CAR["p"]), need_kwh=float(r.uniform(*EV.CAR["need"])),
                arrive=int(r.uniform(*EV.ARRIVE_H["car"]) * 4), depart=int(r.uniform(*EV.DEPART_H["car"]) * 4))


def day_money(x_usual: np.ndarray, x_ss: np.ndarray, rate: np.ndarray) -> dict:
    w = slice(CONTRACT["window_from"] * 4, CONTRACT["window_to"] * 4)
    d = x_usual - x_ss
    bill_saving = float((d * rate).sum() * DT)
    moved = float(np.clip(d[w], 0, None).sum() * DT)
    pay = moved * CONTRACT["delivered_inr_kwh"] * CONTRACT["customer_share"]
    credit = max(-(bill_saving + pay), 0.0)
    return dict(moved_out_of_peak_kwh=moved, bill_saving_inr=bill_saving, payment_inr=pay, credit_inr=credit,
                total_inr=bill_saving + pay + credit)


def run(force: bool = False, progress=print) -> dict:
    from . import transformer_backtest as TB
    from ..mv import tod_rate
    f1, fh = C.latest("BT-DT4417"), C.latest("HH")
    if f1 is None or fh is None:
        raise FileNotFoundError("needs the A1 run (transformer_backtest) and the household run (household)")
    a1, hh = C.jload(f1 / "statement.json"), C.jload(fh / "statement.json")
    m = int(TB._setup()["dt"].meena)
    car = meena_car(m)
    inputs = dict(version=VERSION, a1=a1["run_id"], household=hh["run_id"], home=m, share=SHARE, car=car,
                  contract=CONTRACT, ev=dict(car=EV.CAR, arrive=EV.ARRIVE_H["car"], depart=EV.DEPART_H["car"]))
    rid = C.run_id("HHEV", inputs)
    folder = C.RESULTS / rid
    if (folder / "statement.json").exists() and not force:
        return C.jload(folder / "statement.json")
    t = time.time()
    RP = EVC._rp()
    progress("[deck D1-EV] transformer load for every day of 2020 (EVs removed)")
    dates, base, _ = EVC.base_year(RP)
    rate = np.asarray(tod_rate(RP.G["cfg"]), float)
    fl = EV.fleet(RP.G["n"], SHARE)
    fl.pop(m, None)
    fl[m] = car
    rows = []
    for i in range(EVC.START, len(dates)):
        ss = EV.day_sessions(fl, i)
        s = next((x for x in ss if x["home"] == m), None)
        if s is None:
            rows.append(dict(date=dates[i], charged=False, need_kwh=0.0, delivered_kwh=0.0, peak_share_usual=0.0,
                             **day_money(np.zeros(96), np.zeros(96), rate)))
            continue
        plans = EVC.coordinated(ss, base[i - 7:i].mean(axis=0))
        xu, xc = EVC.uncoordinated(s), plans[s["cp_id"]]
        rows.append(dict(date=dates[i], charged=True, need_kwh=s["need_kwh"], delivered_kwh=EVC.delivered(s, xc),
                         usual_in_peak_kwh=float(xu[68:88].sum() * DT), **day_money(xu, xc, rate)))
    days = pd.DataFrame(rows)
    n = len(days)
    ac_pump_year = float(-hh["money"]["year_after_credit_inr"] + hh["money"]["year_usual_inr"])
    ev_year = float(days.total_inr.sum()) * 365 / n
    ex = days[days.charged].iloc[int(np.argmax(days[days.charged].moved_out_of_peak_kwh.to_numpy()))]
    xs = EV.day_sessions(fl, int(dates.index(ex.date)))
    s = next(x for x in xs if x["home"] == m)
    xu = EVC.uncoordinated(s)
    xc = EVC.coordinated(xs, base[dates.index(ex.date) - 7:dates.index(ex.date)].mean(axis=0))[s["cp_id"]]
    st = dict(run_id=rid, version=VERSION, generated=time.strftime("%Y-%m-%d %H:%M"), inputs=inputs,
              banner="REAL METER · SYNTHETIC EV · SIMULATED EXECUTION",
              labels=dict(meter="REAL_PUBLIC (CEEW, 2020)", car="SYNTHETIC (ASSUMED A-DK-EV-01..04)",
                          charging="SIMULATED_EXECUTION (A3 coordinator, A-DK-EV-05)",
                          money="SIMULATED_EXECUTION · ASSUMED tariff (A-DK-BT-05) · SuryaSetu flexibility contract (PROPOSED)"),
              car=dict(kind="e-car", charger_kw=car["p_kw"], usual_need_kwh=car["need_kwh"],
                       plug_in=f"{car['arrive'] // 4:02d}:{car['arrive'] % 4 * 15:02d}",
                       leaves=f"{car['depart'] // 4:02d}:{car['depart'] % 4 * 15:02d}"),
              days=n, charged_days=int(days.charged.sum()),
              money=dict(per_day_inr=(ev_year + ac_pump_year) / 365, per_month_inr=(ev_year + ac_pump_year) / 12,
                         year_inr=ev_year + ac_pump_year, ev_year_inr=ev_year, ac_pump_year_inr=ac_pump_year,
                         bill_saving_year_inr=float(days.bill_saving_inr.sum()) * 365 / n,
                         payment_year_inr=float(days.payment_inr.sum()) * 365 / n,
                         credit_year_inr=float(days.credit_inr.sum()) * 365 / n,
                         moved_out_of_peak_kwh_day=float(days.moved_out_of_peak_kwh.sum()) / n,
                         best_day_inr=float(days.total_inr.max()), note=f"{n} days of 2020 replayed (day 8 onward); "
                         "year figures are the replayed days scaled to 365"),
              delivery=dict(need_kwh=float(days.need_kwh.sum()), delivered_kwh=float(days.delivered_kwh.sum()),
                            short_days=int((days.charged & (days.need_kwh - days.delivered_kwh > 0.01)).sum())),
              example=dict(date=ex.date, usual_kw=xu.round(3).tolist(), suryasetu_kw=xc.round(3).tolist(),
                           money={k: float(ex[k]) for k in ("moved_out_of_peak_kwh", "bill_saving_inr", "payment_inr", "total_inr")}),
              command="py -3 -m suryasetu.deck.household_ev", seconds=round(time.time() - t, 1))
    folder.mkdir(parents=True, exist_ok=True)
    days.to_csv(folder / "days.csv", index=False)
    C.jdump(folder / "statement.json", st)
    progress(f"[deck D1-EV] {rid}: Rs {st['money']['per_day_inr']:.2f}/day")
    return st


def latest() -> dict | None:
    f = C.latest("HHEV")
    return None if f is None else C.jload(f / "statement.json")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true")
    st = run(ap.parse_args(argv).force)
    mo = st["money"]
    print(f"{st['run_id']}: Meena with an e-car Rs {mo['per_day_inr']:.2f}/day (Rs {mo['per_month_inr']:.0f}/month): "
          f"bill {mo['bill_saving_year_inr']:.0f} + payment {mo['payment_year_inr']:.0f} + credit {mo['credit_year_inr']:.0f} "
          f"+ AC/pump {mo['ac_pump_year_inr']:.0f} a year; {mo['moved_out_of_peak_kwh_day']:.2f} kWh/day out of 17-22; "
          f"delivery {st['delivery']['delivered_kwh']:.0f}/{st['delivery']['need_kwh']:.0f} kWh")


if __name__ == "__main__":
    main()
