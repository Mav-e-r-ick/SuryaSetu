"""
Operations around one transformer-day: the flexibility inventory a DERMS sees, the meter-to-lake data path, and the
lineman's work orders. Everything is computed from the same run as the console.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import BLOCKS, DT_H, hhmm
from .dlms import MeterSim, quality, read_profile
from .lake import Lake
from .simulate import flatten


def flexibility(homes) -> dict:
    """kW SuryaSetu can take off the transformer in each block without breaking a household rule (upper bound):
    EV charging the household would be doing then (can wait until before departure), pump/geyser use (can be served
    from a store filled earlier), and AC down to the 1 °C comfort band."""
    by = {"ev": np.zeros(BLOCKS), "pump": np.zeros(BLOCKS), "ac": np.zeros(BLOCKS)}
    store = {"ac_comfort_kwh": 0.0, "pump_store_kwh": 0.0}
    for d in flatten(homes):
        if d.kind == "ev":
            by["ev"] += _ev_nominal(d)
        elif d.params.get("svc") and d.kind == "pump":
            by["pump"] += d.params.get("b_fc", d.params["b"])
            store["pump_store_kwh"] += 0.5 * d.params["cap"]            # assume the tank/geyser is half full ahead
        elif d.params.get("svc") and d.kind == "ac":
            by["ac"] += np.minimum(d.params.get("b_fc", d.params["b"]), d.params.get("borrow", 0.0) / DT_H)
            store["ac_comfort_kwh"] += d.params.get("borrow", 0.0)      # once per event, then it must be repaid
    tot = sum(by.values())
    return dict(total=tot.round(1).tolist(), by_class={k: v.round(1).tolist() for k, v in by.items()},
                ev_kw=by["ev"].round(1).tolist(), store_kwh=store,
                note="Per-block upper bound from FORECAST use (the API never sees a household's actual use). EV charging can "
                     "be deferred block by block; AC comfort and pump stores are energy-limited (store_kwh), used once per event.")


def _ev_nominal(d):
    """Nominal EV charging profile the planner expects (charge on arrival)."""
    av, need, p = d.params.get("avail_fc", d.params["avail"]), d.params.get("need_fc", d.params["need_kwh"]), d.p_max
    arr = int(np.argmax(av[64:])) + 64 if av[64:].any() else 0
    out, left, k = np.zeros(BLOCKS), need, arr
    while left > 1e-9:
        x = min(p * DT_H, left)
        out[k % BLOCKS] += x / DT_H
        left -= x
        k += 1
    return out


def firm_offer(flex: dict, b0: int, b1: int, req_kw: float) -> dict:
    """What SuryaSetu can promise a DERMS for a window: EV deferral block by block, plus the energy-limited stores spread
    over the window. 'firm' is what it commits to; 'best_effort' is the per-block upper bound."""
    n = b1 - b0 + 1
    h = n * DT_H
    ev = np.array(flex["ev_kw"])[b0:b1 + 1]
    st = (flex["store_kwh"]["ac_comfort_kwh"] + flex["store_kwh"]["pump_store_kwh"]) / h
    upper = np.array(flex["total"])[b0:b1 + 1]
    firm = np.minimum(ev + st, upper)
    commit = float(min(req_kw, firm.min()))
    return dict(firm_kw=commit, offered_kw=[round(min(req_kw, x), 1) for x in firm], best_effort_kw=[round(min(req_kw, x), 1) for x in upper],
                status="accepted" if commit >= req_kw - 1e-6 else ("partial" if commit > 0 else "rejected"),
                energy_limited_kw=round(st, 1))


def meter_to_lake(dt, homes, actual, date: str, root, meena_idx: int, ss_dev_kw=None, devs=None, seed=7) -> dict:
    """Every home's meter is read over DLMS/COSEM (simulated meters serving the real readings), quality-checked and
    stored in the consent-tagged lake. Comms gaps on ~2% of meters are SIMULATED to exercise the checks."""
    rng = np.random.default_rng(seed)
    lake = Lake(root)
    ev_by_home = {}
    for d in flatten(homes):
        if d.kind == "ev":
            ev_by_home[d.home] = d.baseline_kw
    summary = dict(read=0, usable=0, gaps=0, pdu_bytes=0)
    keys = {}
    for i, h in enumerate(homes):
        m, sh = dt.picks[i]
        mid = h.rules.get("uid", f"{h.rules['meter']}#{i:03d}")             # unique per home on the DT
        own = actual.base_kw[i] + sum(x.params["b"] for x in h.devices if x.params.get("svc")) + ev_by_home.get(i, 0) \
            - actual.solar_kw[i]
        drop = tuple(rng.choice(BLOCKS, rng.integers(2, 6), replace=False)) if rng.random() < 0.02 else ()
        sim = MeterSim(mid, pd.Timestamp(date), np.clip(own, 0, None), drop_blocks=drop)
        pdu = sim.read(invoke_id=i % 16)
        df = read_profile(pdu, pd.Timestamp(date))
        qc = quality(df)
        purposes = ["grid_operations", "settlement"] + (["research"] if rng.random() < 0.3 else [])
        keys[i] = lake.enrol(mid, purposes)
        lake.write("DT4417", date, mid, df, qc)
        summary["read"] += 1
        summary["usable"] += int(qc["usable_for_mv"])
        summary["gaps"] += int(qc["missing"] > 0)
        summary["pdu_bytes"] += len(pdu)
    # one household withdraws research consent, as the app allows
    lake.withdraw(homes[meena_idx].rules.get("uid", homes[meena_idx].rules["meter"]), "research")
    ops = lake.query("grid_operations", "DT4417", date)
    res = lake.query("research", "DT4417", date, who="university-partner")
    lake.save_registry()
    plans = {}
    if ss_dev_kw is not None and devs is not None:
        for i in (meena_idx,):
            plans[keys[i]] = {d.kind: [round(float(x), 3) for x in ss_dev_kw[j]] for j, d in enumerate(devs) if d.home == i}
    sample = MeterSim("BR24", pd.Timestamp(date), np.clip(actual.base_kw[meena_idx], 0, None)).read()[:64].hex()
    return dict(summary=summary, households_grid_ops=int(ops.household.nunique()) if len(ops) else 0,
                households_research=int(res.household.nunique()) if len(res) else 0,
                access_log=lake.log, meena_key=keys[meena_idx],
                consent={k: sorted(v) for k, v in lake.consent.items() if k in (keys[meena_idx],)} |
                        {keys[i]: sorted(lake.consent[keys[i]]) for i in list(keys)[:3]},
                plans=plans, pdu_sample_hex=sample,
                obis="1.0.99.1.0.255 block load profile: {clock 0.0.1.0.0.255, block energy 1.0.1.29.0.255, voltage 1.0.12.27.0.255}")


def lineman_orders(dt_id, risk_pct, risk_time, base_net, ss_net, kva_kw, lake_summary, overrides, pilot=None) -> list:
    """Work orders for the field crew, generated from the run. Priority 1 = before tonight's peak."""
    wos = []
    n = 1

    def add(pri, kind, dt, where, what, source, due):
        nonlocal n
        wos.append(dict(id=f"WO-{n:03d}", priority=pri, kind=kind, dt=dt, where=where, what=what, source=source, due=due))
        n += 1

    after = float(np.max(ss_net) / kva_kw * 100)
    add(2, "Pre-peak check", dt_id, "Feeder F-3, pole 17", f"Forecast {risk_pct:.0f}% at {risk_time}; SuryaSetu plan holds {after:.0f}%. "
        "Check LT fuse rating and oil level before 21:00; no load shedding planned.", "DT forecast", "today 20:30")
    if pilot:
        for d in pilot:
            if d["ss_max_pct"] >= 100:
                add(1, "Overload even with SuryaSetu", d["mRID"], d["feeder"], f"{d['base_max_pct']:.0f}% → {d['ss_max_pct']:.0f}% on its worst day. "
                    "Plan an upgrade or a shared battery; stand by on peak nights.", "pilot cluster run", "this week")
            elif d["base_max_pct"] >= 100:
                add(3, "Upgrade deferred", d["mRID"], d["feeder"], f"Would reach {d['base_max_pct']:.0f}% without SuryaSetu, {d['ss_max_pct']:.0f}% with it. "
                    "Keep on the watch list; no upgrade needed this season.", "pilot cluster run", "this month")
    if lake_summary["gaps"]:
        add(3, "Meter comms", dt_id, "AMI head-end", f"{lake_summary['gaps']} meters returned gaps in today's DLMS load profile. "
            "Check modem signal; savings for these homes use the regression baseline.", "DLMS quality check (simulated gaps)", "48 h")
    exp = float(-np.min(base_net))
    if exp > 0:
        add(3, "Reverse power flow", dt_id, "DT LT side", f"Rooftop PV back-feeds up to {exp:.0f} kW around noon. "
            "Confirm protection settings allow reverse flow; SuryaSetu soaks part of it with pumps and EVs.", "DT net load", "next visit")
    add(3, "Relay offline", dt_id, "House 112, lane 4", "Pump relay silent for 30 min: running on local rules. Power-cycle; check Wi-Fi/LoRa.",
        "edge heartbeat (SIMULATED event)", "48 h")
    for o in overrides[:1]:
        add(4, "Household asked", dt_id, f"Home {o['home']:03d}", f"Pressed one-tap override ({o['kind']}, {o['start']}–{o['end']}). "
            "No action needed; logged for the monthly comfort report.", "household app", "—")
    return sorted(wos, key=lambda w: w["priority"])
