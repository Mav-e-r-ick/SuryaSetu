"""A3 · Transformer EV coordinator: every EV under DT #4417, planned jointly and dispatched over OCPP 1.6J.

    py -3 -m suryasetu.deck.ev_coordinator          # all of 2020 at 0 / 5 / 15 / 30 % EV share, plus OCPP on the peak day

Load: the replay's transformer in usual operation with its own EVs removed (`run_prototype.chain(date, "baseline",
ev_share=0)`: real CEEW meters, modelled AC, pumps and PV), plus the SYNTHETIC sessions of `ev_sessions`.

  * Uncoordinated: each vehicle charges at full power from plug-in until full.
  * Coordinated (online valley filling, A-DK-EV-05): vehicles are planned in plug-in order. Each one's energy is
    poured into its own plugged-in blocks where the FORECAST transformer load plus the vehicles already planned is
    lowest, never above its charger kW, finished by the departure the driver declared. The forecast is the mean
    usual load of the previous 7 days; the result is scored on the real day.
  * A miss is energy not delivered by the vehicle's actual departure (some leave early, A-DK-EV-04). Every miss is
    listed, uncoordinated and coordinated.

OCPP 1.6J (SIMULATED_EXECUTION): on the year's peak day the coordinated plans go out to one local charge-point
simulator per vehicle (`tools/sim/ocpp_cp_sim.py`) through the existing central system and adapter
(`integrations/ocpp_cs.py`): SetChargingProfile, then GetCompositeSchedule read back. Delivered energy and the
transformer peak are recomputed from what the charge points report, not from the plan. 127.0.0.1 only.
"""
from __future__ import annotations

import argparse
import importlib.util
import socket
import sys
import time

import numpy as np
import pandas as pd

from . import common as C
from . import ev_sessions as EV

sys.path.insert(0, str(C.ROOT))

VERSION = "deck-ev-coordinator/1"
YEAR, START = 2020, 7                  # day 7 onward: every day has 7 earlier days for the forecast
EVENING = slice(68, 96)
DT = 0.25


def _rp():
    import run_prototype as RP
    RP.setup()
    return RP


def water_fill(level: np.ndarray, blocks: np.ndarray, need_kwh: float, p_kw: float) -> np.ndarray:
    """kW per block in `blocks`: fill the lowest `level` first, at most p_kw per block, need_kwh in total."""
    x = np.zeros(96)
    cap = p_kw * len(blocks) * DT
    if need_kwh <= 0 or len(blocks) == 0:
        return x
    if need_kwh >= cap:
        x[blocks] = p_kw
        return x
    lv = level[blocks]
    lo, hi = lv.min(), lv.max() + p_kw
    for _ in range(60):
        w = 0.5 * (lo + hi)
        e = np.clip(w - lv, 0, p_kw).sum() * DT
        lo, hi = (w, hi) if e < need_kwh else (lo, w)
    x[blocks] = np.clip(hi - lv, 0, p_kw)
    x[blocks] *= need_kwh / max(x[blocks].sum() * DT, 1e-9)
    return np.minimum(x, p_kw)


def uncoordinated(s: dict) -> np.ndarray:
    x = np.zeros(96)
    left = s["need_kwh"]
    for b in EV.order(s):
        if left <= 1e-9:
            break
        x[b] = min(s["p_kw"], left / DT)
        left -= x[b] * DT
    return x


def coordinated(sessions: list, forecast: np.ndarray) -> dict:
    committed = np.zeros(96)
    out = {}
    for s in sessions:                                     # plug-in order: later cars see the earlier plans
        x = water_fill(forecast + committed, EV.order(s), s["need_kwh"], s["p_kw"])
        out[s["cp_id"]] = x
        committed += x
    return out


def delivered(s: dict, x: np.ndarray) -> float:
    """Energy actually received before the vehicle really leaves."""
    return float(min((x * EV.window(s, s["actual_depart"])).sum() * DT, s["need_kwh"]))


def _metrics(net: np.ndarray, temp: np.ndarray, cfg) -> dict:
    from ..thermal import day_cycle
    K = np.abs(net) / cfg.dt.power_factor / cfg.dt.rating_kva
    th = day_cycle(K, temp, cfg.dt)
    return dict(peak_kw=float(net.max()), evening_peak_kw=float(net[EVENING].max()), kmax=float(K.max()),
                hours80=float((K > 0.8).sum() * DT), hours100=float((K > 1.0).sum() * DT),
                lol_h=float(th["loss_of_life_h"]), hotspot_c=float(th["hotspot_max"].max()))


def base_year(RP) -> tuple[list, np.ndarray, np.ndarray]:
    dates = [str(d.date()) for d in pd.date_range(f"{YEAR}-01-01", f"{YEAR}-12-31")]
    base, temp = [], []
    for d in dates:
        _, a, r = RP.chain(d, "baseline", ev_share=0.0)
        base.append(r.net_kw.copy())
        temp.append(a.temp.copy())
    return dates, np.array(base), np.array(temp)


def year(RP, dates, base, temp, shares=EV.SHARES) -> dict:
    cfg, n = RP.G["cfg"], RP.G["n"]
    rows, misses = [], []
    for sh in shares:
        fl = EV.fleet(n, sh)
        for i in range(START, len(dates)):
            ss = EV.day_sessions(fl, i)
            fc = base[i - 7:i].mean(axis=0)
            unc = {s["cp_id"]: uncoordinated(s) for s in ss}
            co = coordinated(ss, fc)
            ev_u = sum(unc.values(), np.zeros(96))
            ev_c = sum(co.values(), np.zeros(96))
            mu, mc = _metrics(base[i] + ev_u, temp[i], cfg), _metrics(base[i] + ev_c, temp[i], cfg)
            need = sum(s["need_kwh"] for s in ss)
            du = {s["cp_id"]: delivered(s, unc[s["cp_id"]]) for s in ss}
            dc = {s["cp_id"]: delivered(s, co[s["cp_id"]]) for s in ss}
            for s in ss:
                for mode, dd in (("uncoordinated", du), ("coordinated", dc)):
                    short = s["need_kwh"] - dd[s["cp_id"]]
                    if short > 0.01:
                        misses.append(dict(share=sh, date=dates[i], mode=mode, cp_id=s["cp_id"], kind=s["kind"],
                                           need_kwh=round(s["need_kwh"], 2), short_kwh=round(short, 2),
                                           left_early_min=s["early_blocks"] * 15))
            rows.append(dict(share=sh, date=dates[i], sessions=len(ss), need_kwh=need,
                             ev_peak_uncoordinated_kw=float(ev_u[EVENING].max()), ev_peak_coordinated_kw=float(ev_c[EVENING].max()),
                             **{f"{k}_base": v for k, v in _metrics(base[i], temp[i], cfg).items()},
                             **{f"{k}_unc": v for k, v in mu.items()}, **{f"{k}_coord": v for k, v in mc.items()},
                             delivered_unc_kwh=sum(du.values()), delivered_coord_kwh=sum(dc.values())))
    return dict(days=pd.DataFrame(rows), misses=pd.DataFrame(misses))


def summary(days: pd.DataFrame, misses: pd.DataFrame, rating_kw: float) -> list:
    out = []
    for sh, g in days.groupby("share"):
        m = misses[misses.share == sh] if len(misses) else misses
        mm = lambda mode: m[m["mode"] == mode] if len(m) else m
        out.append(dict(
            share_pct=round(sh * 100), vehicles=int(round(sh * 251)), days=int(len(g)), sessions=int(g.sessions.sum()),
            year_peak_base_kw=float(g.peak_kw_base.max()), year_peak_unc_kw=float(g.peak_kw_unc.max()), year_peak_coord_kw=float(g.peak_kw_coord.max()),
            peak_cut_year_kw=float(g.peak_kw_unc.max() - g.peak_kw_coord.max()),
            mean_daily_peak_cut_kw=float((g.peak_kw_unc - g.peak_kw_coord).mean()),
            mean_evening_peak_cut_kw=float((g.evening_peak_kw_unc - g.evening_peak_kw_coord).mean()),
            days_coord_peak_higher=int(((g.peak_kw_coord - g.peak_kw_unc) > 0.5).sum()),
            hours100_base=float(g.hours100_base.sum()), hours100_unc=float(g.hours100_unc.sum()), hours100_coord=float(g.hours100_coord.sum()),
            hours80_unc=float(g.hours80_unc.sum()), hours80_coord=float(g.hours80_coord.sum()),
            lol_base_h=float(g.lol_h_base.sum()), lol_unc_h=float(g.lol_h_unc.sum()), lol_coord_h=float(g.lol_h_coord.sum()),
            need_kwh=float(g.need_kwh.sum()), delivered_unc_kwh=float(g.delivered_unc_kwh.sum()), delivered_coord_kwh=float(g.delivered_coord_kwh.sum()),
            missed_sessions_unc=int(len(mm("uncoordinated"))), missed_sessions_coord=int(len(mm("coordinated"))),
            missed_kwh_unc=float(mm("uncoordinated").short_kwh.sum()) if len(m) else 0.0,
            missed_kwh_coord=float(mm("coordinated").short_kwh.sum()) if len(m) else 0.0,
            ev_hosting_ok_unc=bool(g.peak_kw_unc.max() <= rating_kw), ev_hosting_ok_coord=bool(g.peak_kw_coord.max() <= rating_kw)))
    return out


# ---------------------------------------------------------------------------------------------- OCPP dispatch
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _cp_sim():
    spec = importlib.util.spec_from_file_location("ocpp_cp_sim", C.ROOT / "tools" / "sim" / "ocpp_cp_sim.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("ocpp_cp_sim", m)
    spec.loader.exec_module(m)
    return m


def ocpp_dispatch(sessions: list, plans: dict, date: str, log_path) -> dict:
    """Send each vehicle's plan to its own simulated charge point and read back what it will do."""
    from ..integrations import base as B
    from ..integrations.ocpp_cs import CentralSystem, OCPPChargerAdapter
    sim = _cp_sim()
    log = B.CommandLog(f"DECK-EV-{date}", path=log_path)
    port = _free_port()
    cs = CentralSystem("127.0.0.1", port, log, hb_interval=5, timeout_s=5.0).start()
    cps, res = [], []
    try:
        for s in sessions:
            cps.append(sim.ChargePointSim(f"ws://127.0.0.1:{port}", s["cp_id"], uncoordinated(s), max_kw=s["p_kw"]).start())
        t0 = time.monotonic()
        while time.monotonic() - t0 < 20 and not all(cs.connected(s["cp_id"]) for s in sessions):
            time.sleep(0.05)
        for s in sessions:
            ad = OCPPChargerAdapter(cs, s["cp_id"], B.CONTROLLED, log)
            r = dict(cp_id=s["cp_id"], connected=cs.connected(s["cp_id"]))
            try:
                out = ad.send_schedule("ev_ac_charger", plans[s["cp_id"]], uncoordinated(s), (68, 96), date)
                got = np.minimum(ad.composite_kw(), s["p_kw"])
                r.update(status=out["status"], readback_kw=got)
            except (B.NoAck, B.Malformed, B.Refused) as e:
                r.update(status=f"FAILED: {type(e).__name__}", readback_kw=uncoordinated(s))   # charger keeps its default
            res.append(r)
    finally:
        for cp in cps:
            cp.stop()
        cs.stop()
    return dict(results=res, messages=log.n, log=str(log_path))


def run(force: bool = False, progress=print) -> dict:
    RP = _rp()
    cfg = RP.G["cfg"]
    rating_kw = cfg.dt.rating_kva * cfg.dt.power_factor
    t = time.time()
    dates, base, temp = base_year(RP)
    progress(f"[deck A3] usual load without EVs, {len(dates)} days, {time.time() - t:.0f} s")
    inputs = dict(version=VERSION, shares=EV.SHARES, mix=EV.MIX, car=EV.CAR, arrive=EV.ARRIVE_H, depart=EV.DEPART_H,
                  no_session=EV.NO_SESSION_P, early=(EV.EARLY_P, EV.EARLY_BLOCKS), base_sha=C.sha(np.round(base, 3).tobytes()))
    rid = C.run_id("EV-DT4417", inputs)
    folder = C.RESULTS / rid
    if (folder / "statement.json").exists() and not force:
        return C.jload(folder / "statement.json")
    y = year(RP, dates, base, temp)
    days, misses = y["days"], y["misses"]
    summ = summary(days, misses, rating_kw)
    # OCPP on the day the 30 % uncoordinated peak is highest
    g30 = days[days.share == EV.SHARES[-1]]
    peak_day = str(g30.loc[g30.peak_kw_unc.idxmax(), "date"])
    i = dates.index(peak_day)
    oc = []
    for sh in EV.SHARES[1:]:
        ss = EV.day_sessions(EV.fleet(RP.G["n"], sh), i)
        plans = coordinated(ss, base[i - 7:i].mean(axis=0))
        t = time.time()
        d = ocpp_dispatch(ss, plans, peak_day, folder / f"ocpp_{int(sh * 100)}.jsonl")
        rb = {r["cp_id"]: r["readback_kw"] for r in d["results"]}
        ev_rb = sum(rb.values(), np.zeros(96))
        ev_plan = sum(plans.values(), np.zeros(96))
        ev_unc = sum((uncoordinated(s) for s in ss), np.zeros(96))
        short = [dict(cp_id=s["cp_id"], short_kwh=round(s["need_kwh"] - delivered(s, rb[s["cp_id"]]), 2))
                 for s in ss if s["need_kwh"] - delivered(s, rb[s["cp_id"]]) > 0.01]
        oc.append(dict(share_pct=round(sh * 100), date=peak_day, charge_points=len(ss),
                       accepted=sum(1 for r in d["results"] if str(r.get("status", "")).startswith("Accepted")),
                       failed=[r["cp_id"] for r in d["results"] if str(r.get("status", "")).startswith("FAILED")],
                       messages=d["messages"], seconds=round(time.time() - t, 1),
                       max_readback_minus_plan_kw=float(np.abs(ev_rb - ev_plan).max()),
                       peak_unc_kw=float((base[i] + ev_unc).max()), peak_plan_kw=float((base[i] + ev_plan).max()),
                       peak_readback_kw=float((base[i] + ev_rb).max()), short_sessions=short,
                       series=dict(base=base[i].round(2), unc=(base[i] + ev_unc).round(2), readback=(base[i] + ev_rb).round(2))))
        progress(f"[deck A3] OCPP {round(sh * 100)} %: {oc[-1]['accepted']}/{len(ss)} accepted, {d['messages']} messages")
    st = dict(run_id=rid, version=VERSION, generated=time.strftime("%Y-%m-%d %H:%M"), inputs=inputs,
              banner="REAL METERS · SYNTHETIC EVs · SIMULATED EXECUTION (OCPP 1.6J, local simulators)",
              labels=dict(load="REAL_PUBLIC meters + SYNTHETIC devices (replay, EVs removed)", sessions="SYNTHETIC (A-DK-EV-01..04)",
                          coordination="SIMULATED_EXECUTION (A-DK-EV-05)", ocpp="SIMULATED_EXECUTION (local charge-point simulators)"),
              transformer=dict(id=cfg.dt.dt_id, rating_kw=rating_kw, homes=RP.G["n"]), shares=summ, ocpp=oc,
              misses_listed=int(len(misses)), command="py -3 -m suryasetu.deck.ev_coordinator")
    folder.mkdir(parents=True, exist_ok=True)
    days.to_csv(folder / "days.csv", index=False)
    misses.to_csv(folder / "misses.csv", index=False)
    C.jdump(folder / "statement.json", st)
    from . import reports
    reports.ev_coordinator(st)
    return st


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true")
    st = run(ap.parse_args(argv).force)
    for s in st["shares"]:
        print(f"{s['share_pct']:>3} %: year peak {s['year_peak_unc_kw']:.0f} -> {s['year_peak_coord_kw']:.0f} kW; "
              f"missed sessions {s['missed_sessions_unc']} -> {s['missed_sessions_coord']}")


if __name__ == "__main__":
    main()
