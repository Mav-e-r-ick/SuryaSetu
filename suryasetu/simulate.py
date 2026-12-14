"""
Plant simulator: runs one day of the transformer under three control modes.

  baseline   today's behaviour (no SuryaSetu)
  suryasetu  rolling-horizon optimiser, re-planned every 15 minutes, executing block 0 each time
  offline    edge gateway has lost the cloud: local rules only (deck: "local rules if offline")

The optimiser only ever sees the *forecast*; the plant evolves with the *actual* load, solar and
weather, and with user overrides, so forecast error and overrides are handled honestly.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np

from .config import BLOCKS, DT_H, Config, block_of
from .edge import local_rule_power
from .strategies import static_guarded_power, tariff_power
from .optimiser import Forecast, plan
from .twin import ac_warm_start


@dataclass
class Override:
    """One-tap override from the household app: run this device now, for these blocks."""
    home: int
    kind: str
    start: int
    end: int


@dataclass
class RunResult:
    mode: str
    dev_kw: np.ndarray                 # (n_dev, 96)
    dev_state: np.ndarray              # (n_dev, 97)
    net_kw: np.ndarray                 # (96,)
    unmet: dict = field(default_factory=dict)
    battery_kw: np.ndarray | None = None
    plans: list = field(default_factory=list)   # (block, planned net over horizon) snapshots
    solve_s: float = 0.0
    # Stage 1 (M&V): dispatch record, kept separate from what the device actually drew (dev_kw).
    cmd_kw: np.ndarray | None = None            # (n_dev, 96) command issued by the controller/rules, before ack and overrides
    ack: np.ndarray | None = None               # (n_dev,) device acknowledged its schedule (None = all acknowledged)
    forced: np.ndarray | None = None            # (n_dev, 96) household override active


def flatten(homes):
    devs = []
    for h in homes:
        for d in h.devices:
            devs.append(d)
    return devs


def initial_states(devs, temp):
    s = []
    for d in devs:
        pr = d.params
        if pr.get("svc"):
            s.append(0.0)                                      # nothing delivered ahead of use at midnight
        elif d.kind == "pump":
            s.append(pr["l0"])
        elif d.kind == "geyser":
            s.append(pr["e0"])
        elif d.kind == "inverter":
            s.append(pr["soc0"])
        elif d.kind == "ev":
            # at midnight the battery holds what yesterday evening's session has charged so far: the energy due at
            # this morning's departure minus what the baseline still charges before then
            due = pr.get("need_due", pr["need_kwh"])
            s.append(max(due - float(d.baseline_kw[: pr["depart_block"] + 1].sum() * DT_H), 0.0))
        elif d.kind == "ac":
            s.append(ac_warm_start(d, temp))
    return np.array(s, float)


def physics_unsupplied(d, s, b, temp_b):
    """Stage 11B: advance one block WITHOUT electricity supply (the device's connection is interrupted).
    Returns (new_state, actual_power = 0, unmet_amount, unserved_service_kwh).
    Metered service devices (svc): the household's use is met from energy already banked in the store and from the
    1 K borrow band; use beyond that is NOT served (returned as unserved_service_kwh) and the store stays at the
    band limit. Other devices follow physics() with zero power (tanks and geysers drain, EVs do not charge, a modelled
    AC room warms). Used only when a supply-availability input is given; physics() itself is unchanged."""
    pr = d.params
    if pr.get("svc"):
        bw = pr.get("borrow", 0.0)
        keep = (1 - pr["loss"]) * s if s > 0 else s
        s2 = keep - pr["b"][b] * DT_H
        lost = max(-bw - s2, 0.0)
        s2 = max(s2, -bw)
        return s2, 0.0, max(-s2, 0.0) * pr.get("k_per_kwh", 0.0), lost
    s2, p, um = physics(d, s, 0.0, b, temp_b)
    assert p == 0.0, (d.kind, p)
    return s2, 0.0, um, 0.0


def physics(d, s, p, b, temp_b):
    """Advance one block. Returns (new_state, actual_power, unmet_amount)."""
    pr = d.params
    unmet = 0.0
    if pr.get("svc"):
        # real-meter load: the household's use this block is always served (from the store first, then the grid);
        # the device can run ahead of use only up to the store's capacity
        # s > 0: delivered ahead of use (decays at `loss`); s < 0: comfort debt (red-team M5) - cooling borrowed in
        # the 1 K band is NOT forgiven by decay, it must be paid back by running the AC harder later.
        # Power never exceeds the appliance rating (or the household's own measured use, if higher) (red-team H2).
        bw = pr.get("borrow", 0.0)
        keep = (1 - pr["loss"]) * s if s > 0 else s
        need = max(pr["b"][b] - (keep + bw) / DT_H, 0.0)
        room = max((pr["cap"] - keep) / DT_H + pr["b"][b], 0.0)
        p = min(max(p, need), room, max(d.p_max, pr["b"][b]))
        s2 = min(max(keep + (p - pr["b"][b]) * DT_H, -bw), pr["cap"])
        return s2, p, max(-s2, 0.0) * pr.get("k_per_kwh", 0.0)        # kelvin above the household's own setting
    if d.kind == "pump":
        room = max(pr["cap_kwh"] - s + pr["draw"][b], 0.0)
        p = min(p, room / DT_H)                                # float switch stops a full tank
        s2 = s + p * DT_H - pr["draw"][b]
        if s2 < 0:
            unmet, s2 = -s2, 0.0
    elif d.kind == "geyser":
        room = max(pr["cap_kwh"] - (1 - pr["loss"]) * s + pr["draw"][b], 0.0)
        p = min(p, room / DT_H)                                # thermostat cut-off
        s2 = (1 - pr["loss"]) * s + p * DT_H - pr["draw"][b]
        if s2 < 0:
            unmet, s2 = -s2, 0.0
    elif d.kind == "inverter":
        room = max(pr["cap_kwh"] - s + pr["drain"][b], 0.0)
        p = min(p, room / (pr["eta"] * DT_H))
        s2 = s + pr["eta"] * p * DT_H - pr["drain"][b]
        if s2 < 0:
            unmet, s2 = -s2, 0.0
    elif d.kind == "ev":
        if not pr["avail"][b]:
            p = 0.0
        due = pr.get("need_due", pr["need_kwh"])
        p = min(p, max(max(pr["need_kwh"], due) * 1.3 - s, 0) / DT_H)
        s2 = s + p * DT_H
        if b == pr["depart_block"]:                         # this morning's trip uses yesterday's refill
            unmet = max(0.0, due - s2)
            s2 = max(0.0, s2 - due)
    elif d.kind == "ac":
        a = 1 - DT_H * pr["ua"] / pr["c"]
        g = DT_H * pr["cop"] / pr["c"]
        s2 = a * s + (1 - a) * temp_b - g * p
        if pr["occ"][(b + 1) % BLOCKS]:
            unmet = max(0.0, s2 - pr["tmax"])                 # K above the household's limit
    else:
        raise ValueError(d.kind)
    return s2, max(p, 0.0), unmet


def thermostat_kw(d, s, temp_b, target):
    pr = d.params
    gain = pr["ua"] * (temp_b - s)
    need = (s - target) * pr["c"] / DT_H + gain
    return float(np.clip(need / pr["cop"], 0, d.p_max))


def _baseline_cmd(d, s, b, temp_b):
    """Today's behaviour of one device at block b (no SuryaSetu)."""
    if d.kind == "ac" and not d.params.get("svc"):
        return thermostat_kw(d, s, temp_b, d.params["tset"]) if d.params["occ"][b] else 0.0
    return float(d.baseline_kw[b])


def end_states(homes, r):
    """{(home, kind): state at 24:00}, to start the next day where this one ended."""
    return {(d.home, d.kind): float(r.dev_state[i, -1]) for i, d in enumerate(flatten(homes))}


def run_day(cfg: Config, homes, actual, mode: str, forecast=None, overrides=(), plan_every=None,
            snapshot_blocks=(), verbose=False, enrolled=None, init=None, ack=None, supply=None):
    """actual: DayInputs (what really happens). forecast: dict base/solar/temp/price, 96 blocks each.
    supply: Stage 11B, optional boolean (96,) supply availability of this transformer's homes (None = always
    supplied, exactly the original behaviour). Unsupplied blocks: no draw, no PV export, devices advance with
    physics_unsupplied; 'suryasetu' re-plans at the first supplied block after an interruption.
    enrolled: optional boolean mask over devices; non-enrolled devices keep their baseline behaviour.
    ack: optional boolean mask over devices (Stage 1 M&V). The controller still plans and commands every enrolled
    device, but a device that did not acknowledge keeps its household (baseline) behaviour. None = all acknowledged,
    which is exactly the original behaviour."""
    devs = flatten(homes)
    n = len(devs)
    sup = None if supply is None else np.asarray(supply, bool)
    if sup is not None and (sup.shape != (BLOCKS,) or cfg.battery.enabled):
        raise ValueError("supply must be 96 booleans; not supported with the DT battery")
    svc_unserved = np.zeros(n)
    enrolled = np.ones(n, bool) if enrolled is None else np.asarray(enrolled, bool)
    ctrl = [i for i in range(n) if enrolled[i]]
    if mode == "suryasetu" and not enrolled.all():
        # the optimiser forecasts non-enrolled devices as part of the uncontrolled load
        from .twin import ac_baseline, ac_warm_start
        extra = np.zeros(BLOCKS)
        for i in range(n):
            if not enrolled[i]:
                d = devs[i]
                extra += ac_baseline(d, forecast["temp"], ac_warm_start(d, forecast["temp"]))[0] \
                    if (d.kind == "ac" and not d.params.get("svc")) else d.params.get("b_fc", d.baseline_kw)
        forecast = dict(forecast, base=forecast["base"] + extra)
    temp = actual.temp
    s = initial_states(devs, temp)
    if init:                                     # continue from the previous day's end state (chained days)
        for i, d in enumerate(devs):
            if (d.home, d.kind) in init:
                s[i] = init[(d.home, d.kind)]
    P = np.zeros((n, BLOCKS))
    C = np.zeros((n, BLOCKS))                   # commanded (Stage 1 dispatch record)
    FM = np.zeros((n, BLOCKS), bool)            # override active
    ackm = None if ack is None else np.asarray(ack, bool)
    S = np.zeros((n, BLOCKS + 1))
    S[:, 0] = s
    unmet = {"water_kwh": 0.0, "hot_water_kwh": 0.0, "inverter_kwh": 0.0, "ev_kwh": 0.0, "ac_kelvin_blocks": 0.0}
    key = {"pump": "water_kwh", "geyser": "hot_water_kwh", "inverter": "inverter_kwh", "ev": "ev_kwh",
           "ac": "ac_kelvin_blocks"}
    home_of = [d.home for d in devs]
    ov_map = {}
    for o in overrides:
        for di, d in enumerate(devs):
            if d.home == o.home and d.kind == o.kind:
                for b in range(o.start, o.end):
                    ov_map.setdefault(b, set()).add(di)
    plan_every = plan_every or cfg.opt.replan_every_blocks
    batt_soc = cfg.battery.soc0 * cfg.battery.kwh if cfg.battery.enabled else None
    batt = np.zeros(BLOCKS)
    current = None
    plans = []
    t_solve = 0.0
    for b in range(BLOCKS):
        forced = {}
        for di in ov_map.get(b, ()):
            d = devs[di]
            if d.kind == "ac" and not d.params.get("svc"):
                forced[di] = thermostat_kw(d, s[di], temp[b], d.params["tset"])
            else:
                forced[di] = d.p_max
            forced[di] = physics(d, s[di], forced[di], b, temp[b])[1]   # what the device can physically take
        if mode == "baseline":
            cmd = np.array([_baseline_cmd(d, s[i], b, temp[b]) for i, d in enumerate(devs)])
        elif mode == "offline":
            cmd = np.array([local_rule_power(d, s[i], b, temp[b]) for i, d in enumerate(devs)])
        elif mode == "tariff":                      # Stage 2: tariff-only (no transformer information)
            cmd = np.array([tariff_power(d, s[i], b, temp[b], cfg.tariff, _baseline_cmd) for i, d in enumerate(devs)])
        elif mode == "tariff_diverse":              # Stage 2: tariff-only with timers that differ between homes
            cmd = np.array([tariff_power(d, s[i], b, temp[b], cfg.tariff, _baseline_cmd, diverse=True)
                            for i, d in enumerate(devs)])
        elif mode == "static_guarded":              # Stage 2: static rules, corrected EV target + readiness guard
            cmd = np.array([static_guarded_power(d, s[i], b, temp[b]) for i, d in enumerate(devs)])
        elif mode == "suryasetu":
            if current is None or (b % plan_every == 0) or forced or \
                    (sup is not None and b > 0 and sup[b] and not sup[b - 1]):
                roll = (b + np.arange(BLOCKS)) % BLOCKS
                fc = Forecast(base_kw=forecast["base"][roll], solar_kw=forecast["solar"][roll],
                              temp=forecast["temp"][roll], price=forecast["price"][roll])
                # EVs (red-team C2): the planner sees each vehicle's usual pattern until it is actually plugged in
                for i in ctrl:
                    pr = devs[i].params
                    if devs[i].kind == "ev" and "avail_fc" in pr:
                        plugged = bool(pr["avail"][b])
                        av = pr["avail_fc"].copy()
                        if plugged:
                            av[b:] = pr["avail"][b:]
                        av[:b] = pr["avail"][:b]
                        pr["avail_plan"] = av
                        # after this morning's departure, tonight's need is known only once the vehicle is back
                        pr["need_plan"] = pr["need_kwh"] if (plugged and b > pr["depart_block"]) else pr["need_fc"]
                t1 = time.time()
                fx = {ctrl.index(i): v for i, v in forced.items() if i in ctrl}
                sub = plan(cfg, [devs[i] for i in ctrl], s[ctrl], b, fc, fixed=fx, battery_soc=batt_soc)
                current = dict(sub)
                current["p"] = np.zeros((n, BLOCKS))
                current["p"][ctrl] = sub["p"]
                t_solve += time.time() - t1
                current["t0"] = b
                if b in snapshot_blocks:
                    plans.append((b, current["net"].copy(), current["kva"].copy()))
            k = b - current["t0"]
            cmd = current["p"][:, k].copy()
            for i in ctrl:
                pr = devs[i].params
                if pr.get("svc") and "b_fc" in pr:
                    # the plan is an offset from the household's expected use (pre-run, or relax inside the comfort
                    # band); the relay/thermostat applies that offset to what the household actually uses now
                    cmd[i] = pr["b"][b] + cmd[i] - pr["b_fc"][b]
                    if pr.get("only_when_on") and pr["b"][b] <= 0:
                        cmd[i] = 0.0                     # never switch on an AC the household has not switched on
            for i in range(n):
                if not enrolled[i]:
                    cmd[i] = _baseline_cmd(devs[i], s[i], b, temp[b])
            if cfg.battery.enabled:
                batt[b] = current["battery"][k]
        else:
            raise ValueError(mode)
        if mode in ("offline", "tariff", "tariff_diverse", "static_guarded") and not enrolled.all():
            for i in np.where(~enrolled)[0]:         # Stage 3: non-participants keep today's behaviour in every strategy
                cmd[i] = _baseline_cmd(devs[i], s[i], b, temp[b])
        C[:, b] = cmd                                # what was commanded this block
        if ackm is not None and mode != "baseline":
            for i in np.where(~ackm)[0]:             # no acknowledgement: the device runs as the household runs it
                cmd[i] = _baseline_cmd(devs[i], s[i], b, temp[b])
        for di, val in forced.items():
            cmd[di] = val
            FM[di, b] = True
        off = sup is not None and not sup[b]
        for i, d in enumerate(devs):
            if off:                                  # Stage 11B: no supply in this block
                s2, pa, um, lost = physics_unsupplied(d, s[i], b, temp[b])
                svc_unserved[i] += lost
            else:
                s2, pa, um = physics(d, s[i], float(cmd[i]), b, temp[b])
            s[i] = s2
            P[i, b] = pa
            unmet[key[d.kind]] += um
        S[:, b + 1] = s
        if cfg.battery.enabled and mode == "suryasetu":
            bt = cfg.battery
            if batt[b] >= 0:
                batt_soc += bt.eta * batt[b] * DT_H
            else:
                batt_soc += batt[b] * DT_H / bt.eta
        if verbose and b % 8 == 0:
            print(mode, b, round(t_solve, 1))
    net = actual.base_kw.sum(0) - actual.solar_kw.sum(0) + P.sum(0) + batt
    if sup is None:
        return RunResult(mode, P, S, net, unmet, batt if cfg.battery.enabled else None, plans, t_solve,
                         cmd_kw=C, ack=ackm, forced=FM)
    off = ~sup
    r = RunResult(mode, P, S, np.where(sup, net, 0.0), unmet, None, plans, t_solve, cmd_kw=C, ack=ackm, forced=FM)
    r.supply = sup.copy()
    r.outage = dict(blocks=int(off.sum()), base_unserved_kwh=float(actual.base_kw[:, off].sum() * DT_H),
                    base_unserved_kwh_per_home=(actual.base_kw[:, off].sum(1) * DT_H).tolist(),
                    pv_not_generated_kwh=float(actual.solar_kw[:, off].sum() * DT_H),
                    svc_unserved_kwh=float(svc_unserved.sum()), svc_unserved_kwh_per_device=svc_unserved.tolist())
    return r
