"""
Strategy rules for the four-way comparison (Stage 2).

  baseline        households and chargers behave as today (simulate mode "baseline")
  tariff          TARIFF-ONLY: each device follows the household time-of-day tariff windows, with no information about
                  the transformer, the feeder or other homes. EVs charge in the cheap solar window if parked, avoid
                  the peak window, and start as soon as the peak window ends (a charger timer set to "after peak").
                  Pump/geyser pre-runs start when the cheap solar window opens (a timer at the window start, the same
                  for every home). ACs run exactly as the household uses them.
  static_guarded  STATIC LOCAL RULES (edge.local_rule_power) with one correction: an EV charges toward the energy it
                  actually needs at the next departure (this morning's trip before 07:30, tonight's after it). The
                  original rule targeted tonight's energy even before the morning departure, which left vehicles
                  short (9.9 kWh/day in the annual stage). The original stays available as mode "offline".
  suryasetu       forecasting + rolling LP (unchanged)

Both simple strategies carry the same READINESS GUARD: when the energy still needed by departure can only just be
delivered at full power, the charger runs at full power regardless of tariff or rule. So no strategy can buy a lower
peak by leaving vehicles short; any remaining shortfall is physically infeasible and is reported separately.

Information: every strategy sees the same actual EV plug-in window and energy once the vehicle is plugged in (the
driver's stated ready-by time and energy). None sees household use in advance.
"""
from __future__ import annotations

from .config import BLOCKS, DT_H, block_of
from .edge import SOLAR_START as RULE_SOLAR_START, SOLAR_END as RULE_SOLAR_END, local_rule_power


def ev_target(pr, b):
    """Energy the vehicle must hold at its next departure: this morning's trip until 07:30, tonight's after it."""
    return pr.get("need_due", pr["need_kwh"]) if b <= pr["depart_block"] else pr["need_kwh"]


def blocks_to_departure(pr, b):
    """Blocks in which the vehicle can still charge before its next departure (the departure block included)."""
    dep = pr["depart_block"]
    return dep - b + 1 if b <= dep else BLOCKS - b + dep + 1


def readiness_guard(d, s, b, cmd):
    """Full power whenever the remaining need could not be met by charging later."""
    pr = d.params
    if d.kind != "ev" or not pr["avail"][b]:
        return cmd
    left = ev_target(pr, b) - s
    if left <= 1e-9:
        return cmd
    slack = d.p_max * DT_H * (blocks_to_departure(pr, b) - 1)
    return d.p_max if left > slack - 1e-9 else cmd


def tod_windows(tcfg):
    return (block_of(tcfg.solar_hours[0]), block_of(tcfg.solar_hours[1]),
            block_of(tcfg.peak_hours[0]), block_of(tcfg.peak_hours[1]))


def tariff_power(d, s, b, temp_b, tcfg, baseline_cmd, diverse=False):
    """Tariff-only command (kW) for one device. `baseline_cmd(d, s, b, temp)` gives today's behaviour.

    diverse=False: every household timer starts at the tariff boundary (pump pre-runs at the start of the cheap
    window, chargers the moment the peak window ends): the synchronised case.
    diverse=True: timers differ between homes: each pump pre-runs in its own 30-min slot inside the cheap window (the
    same slots the static rules use) and each charger starts within the first hour after the peak window
    (home-specific offset). Still no transformer information. The two bound tariff-only behaviour."""
    s0, s1, p0, p1 = tod_windows(tcfg)
    solar, peak = s0 <= b < s1, p0 <= b < p1
    pr = d.params
    if pr.get("svc"):
        if pr.get("pre") is None:
            return float(pr["b"][b])                  # AC: as the household uses it
        w0 = pr["pre"][0] if diverse else s0
        return d.p_max if (w0 <= b < w0 + 2 and s < 0.95 * pr["cap"]) else 0.0
    if d.kind == "ev":
        if not pr["avail"][b] or ev_target(pr, b) - s <= 1e-9:
            return 0.0
        start = p1 + ((7 * d.home) % 4 if diverse else 0)
        wait = peak or (diverse and p1 <= b < start)
        cmd = 0.0 if wait else d.p_max                # cheap or normal hours: charge now; peak: wait
        return readiness_guard(d, s, b, cmd)
    if d.kind == "pump":
        if solar and s < 0.98 * pr["cap_kwh"]:
            return d.p_max
        return d.p_max if s < pr["min_frac"] * pr["cap_kwh"] + pr["draw"][b] else 0.0
    if d.kind == "geyser":
        if s1 - 8 <= b < s1 and s < 0.98 * pr["cap_kwh"]:
            return d.p_max                            # heat in the last 2 h of the cheap window
        return d.p_max if s < pr["draw"][b] else 0.0
    if d.kind == "inverter":
        if solar and s < pr["cap_kwh"]:
            return d.p_max
        return d.p_max if s < 0.25 * pr["cap_kwh"] else 0.0
    return baseline_cmd(d, s, b, temp_b)               # AC (non-svc): no tariff-driven pre-cooling


def static_guarded_power(d, s, b, temp_b):
    """edge.local_rule_power with the EV target corrected and the readiness guard added."""
    if d.kind != "ev":
        return local_rule_power(d, s, b, temp_b)
    pr = d.params
    if not pr["avail"][b]:
        return 0.0
    left = ev_target(pr, b) - s
    if left <= 1e-9:
        return 0.0
    if RULE_SOLAR_START <= b < RULE_SOLAR_END or block_of(12) <= b < block_of(16):
        cmd = d.p_max
    elif pr.get("alap"):
        to_dep = (pr["depart_block"] - 2 - b) % BLOCKS
        cmd = d.p_max if left > d.p_max * DT_H * (to_dep - 1) else 0.0
    else:
        cmd = d.p_max if (b >= block_of(22, 30) or b < pr["depart_block"]) else 0.0
    return readiness_guard(d, s, b, cmd)
