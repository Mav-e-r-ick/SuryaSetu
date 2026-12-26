"""C4 · Edge gateway simulator: local rules when the cloud link is cut, with fault injection.

    py -3 -m suryasetu.deck.edge_sim            # all A1 event days, ~5 min on 6 workers

1. Gateway (the existing `edge.EdgeGateway`, no broker): heartbeats arrive every minute until the link is cut; the
   gateway declares itself offline only after `OFFLINE_AFTER_S` (30 min) without one. The fault-injection timeline
   records when it flips.
2. The day: on every A1 event day the transformer is run three ways with the existing replay
   (`run_prototype.chain`): usual operation, the cloud plan (SuryaSetu, as in A1) and no cloud for the whole day
   (`mode="offline"`: the edge's local rules, `edge.local_rule_power`, the same rules as the relay firmware).
   The no-cloud result is shown beside the cloud result, kept apart: evening peak, hours above 80 %, ageing,
   IEX purchase cost, unmet EV energy.
"""
from __future__ import annotations

import argparse
import multiprocessing as mp
import time

import numpy as np
import pandas as pd

from . import common as C

VERSION = "deck-edge/1"


def fault_timeline(cut_after_min: int = 10, horizon_min: int = 60) -> list:
    """Minute by minute: heartbeat received?, gateway offline? (the existing EdgeGateway timer)."""
    from ..edge import EdgeGateway
    gw = EdgeGateway("dt4417", connect=False)
    t0 = time.time()
    rows = []
    last = t0
    for m in range(horizon_min + 1):
        now = t0 + 60 * m
        hb = m <= cut_after_min
        if hb:
            last = now
        gw.last_heartbeat = last - (now - time.time())          # the gateway reads time.time(); shift the clock instead
        rows.append(dict(minute=m, heartbeat=hb, offline=bool(gw.offline)))
    return rows


def _setup():
    from . import transformer_backtest as TB
    return TB._setup()


def _day(date: str) -> dict:
    from . import transformer_backtest as TB
    RP, g = TB._rp(), _setup()
    cfg = g["cfg"]
    out = dict(date=date)
    h, a, base = RP.chain(date, "baseline")
    for mode in ("baseline", "offline"):
        r = base if mode == "baseline" else RP.chain(date, "offline")[2]
        m = RP.day_metrics(cfg, h, a, r, base=None if mode == "baseline" else base)
        out[mode] = {k: v for k, v in m.items() if k != "bills"}
        out[mode]["net_kw"] = r.net_kw.round(2).tolist()
    return out


def cloud_metrics(a1_folder, dates: list, cfg) -> dict:
    """The A1 cloud plan's day metrics, recomputed from its stored metered series with the same definitions."""
    from ..thermal import day_cycle
    from . import transformer_backtest as TB
    g = _setup()
    daily = pd.read_csv(a1_folder / "daily.csv")
    se = np.load(a1_folder / "series.npz")
    out = {}
    for d in dates:
        i = int(daily.index[daily.date == d][0])
        net = se["metered"][i]
        _, a = g["dt"].day(pd.Timestamp(d))
        K = np.abs(net) / cfg.dt.power_factor / cfg.dt.rating_kva
        th = day_cycle(K, a.temp, cfg.dt)
        out[d] = dict(peak_kw=float(net.max()), ev_peak_kw=float(net[68:].max()), blocks80=int((K > 0.8).sum()),
                      blocks100=int((K > 1).sum()), lol=float(th["loss_of_life_h"]), cost=float((net * a.price).sum() * 0.25),
                      net_kw=net.round(2).tolist())
    return out


def run(workers: int = 6, force: bool = False, progress=print) -> dict:
    f1 = C.latest("BT-DT4417")
    if f1 is None:
        raise FileNotFoundError("needs the A1 run (transformer_backtest)")
    a1 = C.jload(f1 / "statement.json")
    dates = a1["inputs"]["events"]
    inputs = dict(version=VERSION, a1=a1["run_id"], dates=dates)
    rid = C.run_id("EDGE", inputs)
    folder = C.RESULTS / rid
    if (folder / "statement.json").exists() and not force:
        return C.jload(folder / "statement.json")
    g = _setup()
    t = time.time()
    with mp.get_context("spawn").Pool(workers, initializer=_setup) as p:
        days = p.map(_day, dates, chunksize=2)
    cloud = cloud_metrics(f1, dates, g["cfg"])
    progress(f"[deck C4] {len(days)} event days offline, {time.time() - t:.0f} s")
    rows = []
    for d in days:
        c = cloud[d["date"]]
        rows.append(dict(date=d["date"], peak_usual=d["baseline"]["ev_peak_kw"], peak_cloud=c["ev_peak_kw"], peak_nocloud=d["offline"]["ev_peak_kw"],
                         h80_usual=d["baseline"]["blocks80"] / 4, h80_cloud=c["blocks80"] / 4, h80_nocloud=d["offline"]["blocks80"] / 4,
                         lol_usual=d["baseline"]["lol"], lol_cloud=c["lol"], lol_nocloud=d["offline"]["lol"],
                         cost_usual=d["baseline"]["cost"], cost_cloud=c["cost"], cost_nocloud=d["offline"]["cost"],
                         unmet_ev_nocloud=d["offline"].get("unmet_ev_kwh", 0.0)))
    df = pd.DataFrame(rows)
    tot = lambda col: float(df[col].sum())
    worst = df.loc[(df.peak_nocloud - df.peak_cloud).idxmax()]
    st = dict(run_id=rid, version=VERSION, generated=time.strftime("%Y-%m-%d %H:%M"), inputs=dict(inputs, dates=len(dates)),
              banner="REAL METERS · SYNTHETIC DEVICES · SIMULATED EXECUTION · fault injected: cloud link cut",
              gateway=dict(offline_after_s=60 * 30, timeline=fault_timeline(),
                           note="the existing edge.EdgeGateway timer; schedules are retained on the relays (MQTT retain)"),
              side_by_side=dict(event_days=len(df),
                                evening_peak_mean_kw=dict(usual=float(df.peak_usual.mean()), cloud=float(df.peak_cloud.mean()), no_cloud=float(df.peak_nocloud.mean())),
                                evening_peak_max_kw=dict(usual=float(df.peak_usual.max()), cloud=float(df.peak_cloud.max()), no_cloud=float(df.peak_nocloud.max())),
                                hours_above_80=dict(usual=tot("h80_usual"), cloud=tot("h80_cloud"), no_cloud=tot("h80_nocloud")),
                                loss_of_life_h=dict(usual=tot("lol_usual"), cloud=tot("lol_cloud"), no_cloud=tot("lol_nocloud")),
                                purchase_cost_inr=dict(usual=tot("cost_usual"), cloud=tot("cost_cloud"), no_cloud=tot("cost_nocloud")),
                                unmet_ev_kwh_no_cloud=tot("unmet_ev_nocloud"),
                                days_no_cloud_peak_above_usual=int((df.peak_nocloud > df.peak_usual + 0.5).sum()),
                                worst_day=dict(date=worst.date, usual=float(worst.peak_usual), cloud=float(worst.peak_cloud), no_cloud=float(worst.peak_nocloud))),
              labels=dict(all="SIMULATED_EXECUTION", rules="edge.local_rule_power (existing, mirrored in firmware/relay_esp32)"),
              command="py -3 -m suryasetu.deck.edge_sim")
    folder.mkdir(parents=True, exist_ok=True)
    df.to_csv(folder / "days.csv", index=False)
    C.jdump(folder / "statement.json", st)
    return st


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    st = run(a.workers, a.force)
    s = st["side_by_side"]
    print(f"{st['run_id']}: evening peak mean usual {s['evening_peak_mean_kw']['usual']:.0f} / cloud {s['evening_peak_mean_kw']['cloud']:.0f} / "
          f"no cloud {s['evening_peak_mean_kw']['no_cloud']:.0f} kW")


if __name__ == "__main__":
    main()
