"""
Configurable trigger engine.

A trigger watches one signal (a 96-interval series or an event series) and fires an ACTION when its condition has
held for `min_blocks` consecutive intervals. Anti-chattering: once active it stays active until the value crosses the
`clear` threshold (hysteresis) and it cannot fire again before `cooldown_blocks`. Every firing records whether the
action's permission requirement was met, the notification sent, the fallback used if the action could not run, and
an audit entry.

Priorities: 1 safety, 2 grid, 3 cost, 4 information. When several triggers fire in the same interval they are
handled in priority order; a priority-1 trigger can suspend lower-priority automation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np

OPS = {">": np.greater, ">=": np.greater_equal, "<": np.less, "<=": np.less_equal, "==": np.equal}


@dataclass
class Trigger:
    id: str
    name: str
    category: str                     # solar | demand | equipment | grid | behaviour
    signal: str
    op: str
    threshold: float
    clear: float | None = None        # hysteresis release level (None = threshold)
    min_blocks: int = 1               # condition must hold this many consecutive intervals
    cooldown_blocks: int = 4
    window: tuple = (0, 96)           # intervals in which the trigger is armed
    priority: int = 3
    action: str = "notify"
    permission: str = "none"          # none | standing | one_time | utility_authorised
    notify: tuple = ("app",)
    fallback: str = "notify customer; take no automatic action"
    description: str = ""


CATALOGUE = [
    # ---------------------------------------------------------------- solar
    Trigger("SOL-1", "Forecast solar surplus", "solar", "forecast_surplus_kw", ">", 0.5, 0.3, 4, 16, (32, 72), 3,
            "propose_recommendation", "none", ("app",), "show the surplus window only",
            "tomorrow's forecast surplus above 0.5 kW for an hour: propose moving flexible loads into it"),
    Trigger("SOL-2", "Actual surplus available", "solar", "actual_surplus_kw", ">", 0.8, 0.4, 2, 8, (32, 72), 3,
            "schedule_device", "standing", ("app",), "notify customer to start the device manually",
            "measured export above 0.8 kW for 30 min: start a device covered by a standing permission"),
    Trigger("SOL-3", "Solar below forecast", "solar", "pv_ratio_actual_to_forecast", "<", 0.7, 0.85, 3, 8, (36, 64), 2,
            "replan", "none", ("app", "operator"), "keep the plan; flag forecast error",
            "PV under 70 % of forecast for 45 min: re-plan the rest of the day"),
    Trigger("SOL-4", "Inverter offline", "solar", "inverter_online", "<", 0.5, 0.5, 2, 16, (24, 76), 2, "notify",
            "none", ("app", "installer"), "treat PV as zero in the plan", "no inverter telemetry for 30 min"),
    Trigger("SOL-5", "Solar under-performance", "solar", "pv_daily_ratio", "<", 0.8, 0.9, 1, 96, (76, 80), 4,
            "notify", "none", ("app", "installer"), "none",
            "daily yield under 80 % of the irradiance-based expectation: suggest cleaning / inspection"),
    # ---------------------------------------------------------------- demand
    Trigger("DEM-1", "Forecast demand above baseline", "demand", "forecast_vs_baseline_pct", ">", 115, 105, 4, 16,
            (0, 96), 3, "notify", "none", ("app",), "none", "forecast more than 15 % above the usual day"),
    Trigger("DEM-2", "Demand peak approaching", "demand", "minutes_to_forecast_peak", "<=", 60, 90, 1, 96, (60, 92), 3,
            "propose_recommendation", "none", ("app",), "none", "the forecast evening peak is within the next hour"),
    Trigger("DEM-3", "Unexpected load increase", "demand", "actual_vs_forecast_kw", ">", 3.0, 1.5, 2, 8, (0, 96), 2,
            "replan", "none", ("operator",), "keep plan; widen the safety margin",
            "measured load more than 3 kW (transformer level) above forecast for 30 min"),
    Trigger("DEM-4", "Grid import above threshold", "demand", "import_kw", ">", 4.0, 3.5, 2, 8, (0, 96), 3,
            "notify", "none", ("app",), "none", "household import above its contract-safe threshold"),
    # ---------------------------------------------------------------- equipment
    Trigger("EQP-1", "EV connected", "equipment", "ev_connected", ">=", 1, 1, 1, 96, (0, 96), 3, "schedule_device",
            "standing", ("app",), "charge immediately (charger default)", "vehicle plugged in: apply the charging plan"),
    Trigger("EQP-2", "Battery SoC below target", "equipment", "battery_soc", "<", 0.3, 0.4, 2, 8, (0, 96), 3,
            "schedule_device", "standing", ("app",), "inverter keeps its own reserve setting",
            "SoC under 30 %: charge from surplus first"),
    Trigger("EQP-3", "Tank requires pumping", "equipment", "tank_level", "<", 0.3, 0.6, 1, 16, (0, 96), 3,
            "schedule_device", "standing", ("app",), "customer pumps manually",
            "tank below 30 %: pump in the next permitted window"),
    Trigger("EQP-4", "Geyser needs heating", "equipment", "hot_water_deficit_kwh", ">", 0.5, 0.2, 1, 16, (0, 30), 3,
            "schedule_device", "standing", ("app",), "heat at the usual time", "hot water needed before the ready-by time"),
    Trigger("EQP-5", "AC approaching comfort limit", "equipment", "room_temp_margin_c", "<", 0.5, 1.0, 1, 4, (0, 96), 1,
            "release_device", "none", ("app",), "return AC to the household thermostat",
            "room within 0.5 K of the comfort limit: release the AC immediately (comfort before cost)"),
    Trigger("EQP-6", "Equipment not responding", "equipment", "device_ack", "<", 0.5, 0.5, 1, 8, (0, 96), 2,
            "retry_then_fallback", "none", ("app", "operator"), "after 2 retries: mark failed, plan without it",
            "no acknowledgement of a command"),
    # ---------------------------------------------------------------- grid
    Trigger("GRD-1", "Transformer loading above operating threshold", "grid", "dt_loading_forecast_pct", ">", 80, 75, 2,
            16, (0, 96), 2, "coordinate_flexibility", "standing", ("operator",), "alert the DISCOM; no automatic action",
            "forecast DT loading above the DISCOM's operating threshold (default 80 % of rating) for 30 min"),
    Trigger("GRD-2", "Transformer thermal-risk alert", "grid", "dt_hotspot_c", ">", 98, 95, 1, 8, (0, 96), 1,
            "coordinate_flexibility", "standing", ("operator",), "alert the DISCOM lineman",
            "IEC 60076-7 hot-spot above 98 degC (relative ageing above 1)"),
    Trigger("GRD-3", "Flexibility event requested", "grid", "utility_event", ">=", 1, 1, 1, 96, (0, 96), 2,
            "dispatch_event", "utility_authorised", ("operator", "app"), "decline the event and report why",
            "an authorised utility request (OpenADR-style) for a reduction window"),
    Trigger("GRD-4", "Grid communication failure", "grid", "comms_ok", "<", 0.5, 0.5, 2, 8, (0, 96), 1,
            "fallback_local_rules", "none", ("operator",), "edge gateway runs local safe rules",
            "no cloud heartbeat for 30 min"),
    # ---------------------------------------------------------------- behaviour
    Trigger("BEH-1", "Customer rejects a recommendation", "behaviour", "rejected", ">=", 1, 1, 1, 96, (0, 96), 4,
            "learn_preference", "none", (), "none", "record the rejection; do not re-propose the same window today"),
    Trigger("BEH-2", "Customer overrides a schedule", "behaviour", "override", ">=", 1, 1, 1, 1, (0, 96), 1,
            "release_device", "none", ("app",), "device returns to manual control",
            "one-tap override: release the device at once; re-plan the rest"),
    Trigger("BEH-3", "Automation permission expires", "behaviour", "permission_days_left", "<=", 0, 1, 1, 96, (0, 96),
            2, "suspend_automation", "none", ("app",), "recommendation-only mode",
            "a standing permission reached its end date"),
    Trigger("BEH-4", "Device fails to execute", "behaviour", "execution_failed", ">=", 1, 1, 1, 8, (0, 96), 2,
            "retry_then_fallback", "none", ("app", "operator"), "plan without the device; notify customer",
            "commanded but no change in measured power"),
    Trigger("BEH-5", "Customer withdraws participation", "behaviour", "consent_withdrawn", ">=", 1, 1, 1, 96, (0, 96),
            1, "revoke_all", "none", ("app",), "all automation stops; data use limited to billing",
            "consent for automation withdrawn: revoke every standing permission immediately"),
]
BY_ID = {t.id: t for t in CATALOGUE}


@dataclass
class Firing:
    trigger: str
    name: str
    block: int
    value: float
    priority: int
    action: str
    permission: str
    permission_ok: bool
    notify: tuple
    outcome: str
    fallback_used: str | None = None
    detail: dict = field(default_factory=dict)


def run(signals: dict, triggers=None, permissions: dict | None = None, action_ok=None) -> list[dict]:
    """Evaluate every trigger over its signal. permissions: {'standing': bool, 'one_time': bool,
    'utility_authorised': bool}. action_ok(trigger, block) -> bool lets the caller report action failure."""
    triggers = triggers or CATALOGUE
    perm = dict(none=True, standing=False, one_time=False, utility_authorised=False)
    perm.update(permissions or {})
    out = []
    for t in triggers:
        if t.signal not in signals:
            continue
        x = np.asarray(signals[t.signal], float)
        if x.ndim == 0:
            x = np.full(96, float(x))
        op = OPS[t.op]
        cond = op(x, t.threshold)
        clear_lvl = t.threshold if t.clear is None else t.clear
        release = ~op(x, clear_lvl)
        active, run_len, last = False, 0, -10 ** 6
        for b in range(len(x)):
            armed = t.window[0] <= b < t.window[1]
            if active and release[b]:
                active = False
            run_len = run_len + 1 if cond[b] else 0
            if not active and armed and run_len >= t.min_blocks and b - last >= t.cooldown_blocks:
                active, last = True, b
                ok = perm.get(t.permission, False)
                done = ok and (action_ok(t, b) if action_ok else True)
                f = Firing(t.id, t.name, b, float(x[b]), t.priority, t.action, t.permission, ok, t.notify,
                           "action_executed" if done else ("permission_missing" if not ok else "action_failed"),
                           None if done else t.fallback)
                out.append(asdict(f))
    out.sort(key=lambda f: (f["block"], f["priority"]))
    return out


def catalogue() -> list[dict]:
    return [asdict(t) for t in CATALOGUE]
