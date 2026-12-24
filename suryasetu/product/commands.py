"""
Device command service — deliberately separate from forecasting and optimisation.

Sequence for every approved, scheduled action:
  1 recommendation generated → 2 feasibility validated → 3 permission checked → 4 customer approval obtained
  → 5 command prepared → 6 device compatibility checked → 7 command transmitted → 8 acknowledgement received
  → 9 actual device response observed → 10 energy impact measured → 11 financial impact reconciled

No device is connected in this build. Transport runs in SIMULATION mode: a transmission is simulated and an
acknowledgement is simulated and labelled as such. Steps 9–11 need telemetry and metering; they are reported as not
observed / not measured, never as done. Every command carries a timeout, retry policy, expiry, safe fallback (the
customer's usual operation), manual override and emergency stop, and every step is written to the audit trail.
"""
from __future__ import annotations

import time

from . import store as ST

ADAPTERS = {
    "ocpp": ("OCPP 1.6J SetChargingProfile", "SANDBOX ENCODER"),
    "sunspec": ("SunSpec Modbus storage control (model 124)", "MOCK ENCODER"),
    "modbus": ("Modbus holding-register write", "MOCK ENCODER"),
    "smart_plug": ("Smart-plug on/off schedule (OEM API)", "DESIGN ONLY"),
    "oem_api": ("Manufacturer cloud API schedule", "DESIGN ONLY"),
    "ir": ("Wi-Fi / IR AC controller setpoint", "DESIGN ONLY"),
    "bacnet": ("BACnet/IP write-property via BMS", "DESIGN ONLY"),
    "plc": ("Plant PLC / DCS (operator approval required)", "NOT PERMITTED"),
}
# WP7: the protocol adapters that carry these interfaces over a real protocol to local simulators
# (suryasetu/integrations; the Business workspace dispatches through them via platform/automation.py).
PROTOCOL_ADAPTERS = {
    "ocpp": "suryasetu/integrations/ocpp_cs.py: OCPP 1.6J central system, SetChargingProfile + GetCompositeSchedule",
    "modbus": "suryasetu/integrations/modbus_bms.py: Modbus TCP schedule write, acknowledgement and read-back",
    "bacnet": "suryasetu/integrations/modbus_bms.py: the building controller is reached over Modbus TCP in this build",
}
POLICY = dict(timeout_s=30, retries=2, expiry="the start of the scheduled slot", fallback="the customer's usual operation continues",
              override="the customer can override at the device or in the app at any time", emergency_stop="cancels every pending command for the site")


def _log(cmd, event):
    cmd["log"].append(dict(at=ST.NOW(), event=event))


def dispatch(acc: dict, site: dict, asset: dict, rec: dict, mode: str = "simulation") -> dict:
    """Steps 3 and 5–11 for one approved, scheduled action. Returns the command record (also stored on the site)."""
    cmd = dict(command_id=f"CMD-{len(site['commands']) + 1:05d}", asset_id=asset["asset_id"], asset=asset["name"], date=rec["date"],
               start=rec.get("start"), end=rec.get("end"), state="Prepared", transport=mode, log=[], policy=POLICY,
               steps={k: "pending" for k in ("generated", "validated", "permission", "approval", "prepared", "compatibility", "transmitted", "acknowledged", "observed", "measured", "reconciled")})
    cmd["steps"]["generated"] = f"recommendation {rec.get('rec_id', '')} for {rec['date']}"
    cmd["steps"]["validated"] = "feasible within the asset's constraints (site planner)"
    _log(cmd, "recommendation generated and feasibility validated by the planner")
    cmd["steps"]["approval"] = "obtained" if rec.get("decision") in ("approve", "modify") else "missing"
    if cmd["steps"]["approval"] != "obtained":
        return _fail(acc, site, cmd, "Rejected", "no customer approval")
    if acc.get("automation_paused"):
        return _fail(acc, site, cmd, "Manually overridden", "automation is paused by the customer")
    if not acc["consent"]["send_commands"]["granted"]:
        cmd["steps"]["permission"] = "not granted"
        for k in ("prepared", "compatibility", "transmitted", "acknowledged", "observed", "measured", "reconciled"):
            cmd["steps"][k] = "not sent — device-command permission not granted"
        cmd["state"] = "Scheduled"
        _log(cmd, "device-command permission not granted: the schedule is shown to the customer only; no command is sent")
        site["commands"].append(cmd)
        return cmd
    cmd["steps"]["permission"] = "granted"
    cmd["steps"]["prepared"] = "done"
    ad = ADAPTERS.get(asset["control_interface"])
    if not ad or ad[1] in ("DESIGN ONLY", "NOT PERMITTED"):
        cmd["steps"]["compatibility"] = "no compatible adapter" if not ad else ad[1].lower()
        return _fail(acc, site, cmd, "Failed safely", f"{asset['control_interface']}: {ad[1] if ad else 'no adapter'} — usual operation retained")
    cmd["steps"]["compatibility"] = f"{ad[0]} ({ad[1]})"
    if asset["control_interface"] in PROTOCOL_ADAPTERS:
        cmd["protocol_adapter"] = PROTOCOL_ADAPTERS[asset["control_interface"]]
    cmd["payload"] = _payload(asset, rec)
    _log(cmd, f"prepared {ad[0]} payload ({ad[1]})")
    if mode == "comm_failure":
        for k in range(POLICY["retries"] + 1):
            _log(cmd, ("first transmit attempt" if k == 0 else f"retry {k} of {POLICY['retries']}") + f": no response within {POLICY['timeout_s']} s (simulated communication failure)")
        cmd["steps"]["transmitted"] = "failed"
        return _fail(acc, site, cmd, "Failed safely", "communication failure after retries — the device keeps its usual operation")
    cmd["steps"]["transmitted"] = "SIMULATED (no device connected)"
    cmd["state"] = "Command sent"
    _log(cmd, "transmitted in SIMULATION mode — no device is connected")
    cmd["steps"]["acknowledged"] = "SIMULATED acknowledgement"
    cmd["state"] = "Command acknowledged"
    _log(cmd, "acknowledgement SIMULATED — a real acknowledgement needs a connected device")
    cmd["steps"]["observed"] = "not observed — no device telemetry"
    cmd["steps"]["measured"] = "not measured — no metered verification"
    cmd["steps"]["reconciled"] = "estimated only — not verified"
    _log(cmd, "physical response not observed; energy and money remain ESTIMATED")
    site["commands"].append(cmd)
    ST.metric(acc, "commands_acknowledged_simulated")
    ST.audit(acc, "command service", "command", f"{cmd['command_id']} {asset['name']}: {cmd['state']} (simulated)", site["site_id"])
    return cmd


def _fail(acc, site, cmd, state, why):
    for k, v in cmd["steps"].items():
        if v == "pending":
            cmd["steps"][k] = {"observed": "not observed — no command executed", "measured": "not measured — no command executed",
                               "reconciled": "not reconciled — no command executed"}.get(k, f"not reached — {why}")
    cmd["state"] = state
    _log(cmd, why)
    site["commands"].append(cmd)
    ST.metric(acc, "commands_failed_safely" if state == "Failed safely" else "commands_not_sent")
    ST.audit(acc, "command service", "command", f"{cmd['command_id']} {cmd['asset']}: {state} — {why}", site["site_id"])
    return cmd


def _payload(asset, rec):
    if asset["control_interface"] == "ocpp":
        try:
            from ..platform.integrations import OCPPAdapter
            prof = [dict(startPeriod=int((h - rec["start"]) * 3600), limit=round(kw * 1000)) for h, kw in rec.get("profile", [])][:48]
            return OCPPAdapter().encode_profile(asset["asset_id"], prof) if hasattr(OCPPAdapter, "encode_profile") else dict(
                action="SetChargingProfile", connectorId=1, csChargingProfiles=dict(chargingProfilePurpose="TxDefaultProfile", chargingProfileKind="Absolute",
                                                                                   chargingSchedule=dict(chargingRateUnit="W", chargingSchedulePeriod=prof)))
        except Exception:
            return dict(action="SetChargingProfile", note="encoder unavailable")
    return dict(register="schedule", start=rec.get("start"), end=rec.get("end"), kw=rec.get("plan_kw_max"))


def emergency_stop(acc, site):
    n = 0
    for c in site["commands"]:
        if c["state"] in ("Prepared", "Command sent", "Command acknowledged", "Scheduled"):
            c["state"] = "Manually overridden"
            _log(c, "emergency stop: cancelled; usual operation")
            n += 1
    acc["automation_paused"] = True
    ST.audit(acc, "customer", "emergency stop", f"{n} command(s) cancelled; automation paused", site["site_id"])
    return n
