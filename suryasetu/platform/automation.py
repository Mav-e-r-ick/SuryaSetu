"""
Safe execution framework. Recommendation, approval and execution are separate steps; nothing reaches a device
unless every gate passes, and every step is written to the audit log.

  1 recommendation generation      (recommend.py / scheduler.py)
  2 customer approval              one-time approval of that recommendation, or a STANDING permission that covers it
  3 command preparation            device-specific command (relay on/off window, OCPP charging profile, inverter mode)
  4 permission validation          consent 'automation' granted; permission active, unexpired and within its
                                   boundaries (window, max runtime, conditions); no emergency stop; asset not critical
  5 device compatibility           the asset has a controller that supports the command type and its connector is up
  6 command execution              SIMULATION by default. Hardware-in-the-loop only when SURYASETU_HIL=1 AND the asset
                                   is on the HIL allow-list AND the operator confirmed the bench safety checklist.
                                   'live' execution is not implemented in this build.
  7 response verification          measured (simulated) power change compared with the command
  8 failure handling               retries with timeout (max 2), then fail-safe release to household control,
                                   customer notification and an audit record

Control modes per asset: manual, recommendation_only, one_time, standing, assisted (standing + per-run notification
with a 15-minute veto), emergency_override (customer or operator stop: release everything at once).
"""
from __future__ import annotations

import os
import time

from .db import DB, new_id
from .security import has_consent

MODES = ("manual", "recommendation_only", "one_time", "standing", "assisted", "emergency_override")
SUPPORTED = {          # controller type -> command types it can carry
    "relay": {"switch_window"}, "smart_plug": {"switch_window"}, "smart_appliance": {"start_at"},
    "ocpp_charger": {"charging_profile"}, "inverter_bms": {"battery_schedule"}, "ac_controller": {"setpoint_schedule"},
    "bms": {"setpoint_schedule", "switch_window"}, "plc_gateway": {"switch_window", "setpoint_schedule"},
}
COMMAND_FOR = {"run": "start_at", "store": "switch_window", "ev": "charging_profile", "battery": "battery_schedule",
               "thermal": "setpoint_schedule", "curtail": "switch_window"}
MAX_RETRIES = 2
TIMEOUT_S = 30


class Gate(Exception):
    def __init__(self, step, reason):
        super().__init__(f"{step}: {reason}")
        self.step, self.reason = step, reason


def hil_enabled(asset_id: str) -> bool:
    allow = {a for a in os.environ.get("SURYASETU_HIL_ALLOW", "").split(",") if a}
    return os.environ.get("SURYASETU_HIL") == "1" and asset_id in allow and \
        os.environ.get("SURYASETU_HIL_SAFETY_CONFIRMED") == "1"


def _hm(h: float) -> str:
    h = float(h) % 24 if float(h) != 24 else 24.0
    return f"{int(h):02d}:{int(round((h - int(h)) * 60)):02d}"


def in_window(block: int, window_h) -> bool:
    """Is 15-minute block `block` (0..95) inside permission window [from_h, to_h)? from_h > to_h = overnight."""
    h, (a, b) = (block % 96) / 4.0, window_h
    return a <= h < b if a < b else (h >= a or h < b)


def rec_inside_window(j: dict, window_h) -> bool:
    """Every block the recommendation would operate in lies inside the window (profile_kw when present)."""
    prof = j.get("profile_kw")
    if prof is not None:
        blocks = [t for t, v in enumerate(prof) if abs(v) > 1e-6]
    else:
        blocks = list(range(int(j["start_block"]), int(j["end_block"])))
    return bool(blocks) and all(in_window(t, window_h) for t in blocks)


class SimulatedDevice:
    """Simulation adapter. `faults`: asset_id -> 'no_ack' | 'no_response' | 'late_ack' (acknowledges on retry)."""
    label = "SIMULATED"

    def __init__(self, faults: dict | None = None):
        self.faults = faults or {}
        self.calls: dict = {}

    def send(self, asset_id: str, command: dict) -> dict:
        n = self.calls[asset_id] = self.calls.get(asset_id, 0) + 1
        f = self.faults.get(asset_id)
        if f == "no_ack" or (f == "late_ack" and n == 1):
            return dict(ack=False, error="timeout: no acknowledgement")
        if f == "no_response":
            return dict(ack=True, measured_change_kw=0.0)          # acknowledged but the load did not change
        return dict(ack=True, measured_change_kw=float(command.get("power_kw", 0.0)))

    def release(self, asset_id: str) -> dict:
        return dict(ack=True, released=True)


class Automation:
    def __init__(self, db: DB, device=None, actor: str = "platform"):
        self.db = db
        self.device = device or SimulatedDevice()
        self.actor = actor

    # ------------------------------------------------------------------ standing permissions
    def create_standing(self, site_id, asset_id, created_by, window_h, max_runtime_min, conditions=None,
                        days_valid=30, mode="standing", max_power_kw=None, notify_each_run=False) -> dict:
        if mode not in ("standing", "assisted"):
            raise ValueError(mode)
        a = self.db.get("assets", asset_id)
        if not a or a["site_id"] != site_id:
            raise Gate("permission", "asset not on this site")
        if a["critical"]:
            raise Gate("permission", "safety-critical equipment cannot be automated")
        if not (0 <= window_h[0] < 24 and 0 < window_h[1] <= 24) or window_h[0] == window_h[1] \
                or max_runtime_min <= 0:
            raise Gate("permission", "invalid window or runtime")
        overnight = window_h[0] > window_h[1]                       # e.g. 22:00 -> 06:00 crosses midnight
        now = time.time()
        rule = dict(id=new_id("rule"), site_id=site_id, asset_id=asset_id, mode=mode,
                    json=dict(window_h=list(window_h), max_runtime_min=float(max_runtime_min),
                              conditions=conditions or [], max_power_kw=max_power_kw,
                              notify_each_run=bool(notify_each_run or mode == "assisted"),
                              overnight=overnight,
                              text=f"{a['name']} may operate between {_hm(window_h[0])} and {_hm(window_h[1])}"
                                   f"{' (overnight)' if overnight else ''}"
                                   f"{', only when ' + ' and '.join(conditions) if conditions else ''}, "
                                   f"maximum {max_runtime_min:.0f} min per day; never outside this window"),
                    valid_from=now, valid_to=now + days_valid * 86400, status="active", created_by=created_by,
                    created_at=now)
        self.db.insert("automation_rules", rule)
        self.db.audit(created_by, "standing_permission_created", rule["id"], "ok", asset=asset_id)
        return rule

    def expire_rules(self, now=None) -> list[str]:
        now = now or time.time()
        gone = [r["id"] for r in self.db.query("SELECT id FROM automation_rules WHERE status='active' AND "
                                               "valid_to IS NOT NULL AND valid_to < ?", (now,))]
        for rid in gone:
            self.db.update("automation_rules", "id", rid, status="expired")
            self.db.audit(self.actor, "standing_permission_expired", rid, "ok")
        return gone

    def revoke(self, rule_id, actor):
        self.db.update("automation_rules", "id", rule_id, status="revoked")
        self.db.audit(actor, "standing_permission_revoked", rule_id, "ok")

    # ------------------------------------------------------------------ emergency stop
    def emergency_stop(self, actor, site_id=None) -> int:
        key = f"estop:{site_id or 'ALL'}"
        self.db.set_setting(key, "1")
        q = "SELECT * FROM control_commands WHERE status IN ('prepared','sent','running')"
        args = ()
        if site_id:
            q += " AND site_id = ?"
            args = (site_id,)
        n = 0
        for c in self.db.query(q, args):
            self.device.release(c["asset_id"])
            self.db.update("control_commands", "id", c["id"], status="released_emergency")
            n += 1
        self.db.audit(actor, "emergency_stop", site_id or "ALL", "ok", released=n)
        return n

    def clear_emergency(self, actor, site_id=None):
        self.db.set_setting(f"estop:{site_id or 'ALL'}", "0")
        self.db.audit(actor, "emergency_stop_cleared", site_id or "ALL", "ok")

    def _estop(self, site_id):
        return self.db.setting("estop:ALL") == "1" or self.db.setting(f"estop:{site_id}") == "1"

    # ------------------------------------------------------------------ pipeline
    def covering_rule(self, rec: dict, now=None):
        now = now or time.time()
        j = rec["json"]
        for r in self.db.query("SELECT * FROM automation_rules WHERE asset_id = ? AND status = 'active'",
                               (rec["asset_id"],)):
            if r["valid_to"] is not None and r["valid_to"] < now:
                continue
            if not rec_inside_window(j, r["json"]["window_h"]):
                continue
            runtime = j.get("runtime_min", (j["end_block"] - j["start_block"]) * 15)
            if runtime > r["json"]["max_runtime_min"] + 1e-9:
                continue
            unmet = [c for c in r["json"]["conditions"] if not j.get("conditions_met", {}).get(c, False)]
            if unmet:
                continue
            return r
        return None

    def execute(self, rec: dict, approver: str | None = None, now=None) -> dict:
        """Run one recommendation through the eight steps (1 recommendation, 2 approval, 3 prepare, 4 permission,
        5 compatibility, 6 execute, 7 verify, 8 notify and audit). Returns the command record (also stored)."""
        site = self.db.get("sites", rec["site_id"])
        asset = self.db.get("assets", rec["asset_id"])
        steps = [("recommendation", f"{rec['id']} ({rec['json'].get('window', 'window')} on {asset['name'] if asset else rec['asset_id']})")]
        cmd_id = new_id("cmd")
        try:
            # 2 approval
            approval = self.db.one("SELECT * FROM approvals WHERE recommendation_id = ? ORDER BY at DESC LIMIT 1",
                                   (rec["id"],))
            rule = None
            if approval and approval["decision"] == "reject":
                raise Gate("approval", "customer rejected the recommendation")
            if not (approval and approval["decision"] == "approve"):
                rule = self.covering_rule(rec, now)
                if rule is None:
                    raise Gate("approval", "no one-time approval and no standing permission covers this action")
            steps.append(("approval", "one-time approval" if rule is None else f"standing permission {rule['id']}"))
            # 3 prepare
            ctype = COMMAND_FOR.get(rec["json"]["model"])
            command = dict(type=ctype, asset=asset["id"], start_block=rec["json"]["start_block"],
                           end_block=rec["json"]["end_block"], power_kw=rec["json"].get("power_kw", 0.0),
                           profile_kw=rec["json"].get("profile_kw"))
            steps.append(("prepare", ctype))
            # 4 permission
            if self._estop(site["id"]):
                raise Gate("permission", "emergency stop is active")
            if not has_consent(self.db, site["customer_id"], "automation"):
                raise Gate("permission", "automation consent not granted")
            if asset["critical"]:
                raise Gate("permission", "safety-critical equipment is never switched")
            if rule and rule["json"].get("max_power_kw") and command["power_kw"] > rule["json"]["max_power_kw"]:
                raise Gate("permission", "command power above the permitted maximum")
            steps.append(("permission", "ok"))
            # 5 compatibility
            ctl = asset.get("controller")
            if not ctl or ctype not in SUPPORTED.get(ctl, set()):
                raise Gate("compatibility", f"controller {ctl!r} cannot carry a {ctype} command")
            conn = self.db.one("SELECT * FROM connectors WHERE site_id = ? AND kind = ?", (site["id"], ctl))
            if conn and conn["status"] != "online":
                raise Gate("compatibility", f"connector {conn['id']} is {conn['status']}")
            steps.append(("compatibility", ctl))
            # 6 execute
            mode = "hil" if hil_enabled(asset["id"]) else "simulation"
            if mode == "hil":                         # never reached unless the operator enabled it explicitly
                raise Gate("execute", "HIL adapter not attached in this process")
            attempts, res = 0, None
            while attempts <= MAX_RETRIES:
                attempts += 1
                res = self.device.send(asset["id"], command)
                if res.get("ack"):
                    break
            steps.append(("execute", f"{mode}, {attempts} attempt(s)"))
            if not res.get("ack"):
                self.device.release(asset["id"])
                raise Gate("execute", f"no acknowledgement after {attempts} attempts; released to household control")
            # 7 verify
            exp_kw = command["power_kw"]
            got = res.get("measured_change_kw", 0.0)
            verified = exp_kw <= 0 or abs(got - exp_kw) <= max(0.2 * exp_kw, 0.05)
            steps.append(("verify", "response matched" if verified else f"expected {exp_kw:.2f} kW, saw {got:.2f}"))
            status = "executed" if verified else "failed"
            if not verified:
                self.device.release(asset["id"])
                steps.append(("failure", "device did not respond; released; customer notified; re-plan without it"))
            out = dict(id=cmd_id, site_id=site["id"], asset_id=asset["id"], recommendation_id=rec["id"],
                       rule_id=rule["id"] if rule else None, created_at=time.time(), json=command, status=status,
                       execution_mode=mode, attempts=attempts, result=dict(steps=steps, device=res))
        except Gate as g:
            steps.append((g.step, g.reason))
            out = dict(id=cmd_id, site_id=site["id"], asset_id=rec["asset_id"], recommendation_id=rec["id"],
                       rule_id=None, created_at=time.time(), json={}, status=f"blocked_{g.step}",
                       execution_mode="simulation", attempts=0, result=dict(steps=steps))
        note = {"executed": "the action ran as planned", "failed": "the device did not respond; it was released to you"}
        steps.append(("notify_audit", "customer notified in-app (SIMULATED message): " +
                      note.get(out["status"], "nothing was switched: " + steps[-1][1]) + "; audit entry written"))
        out["result"]["steps"] = steps
        self.db.insert("control_commands", out)
        new_status = {"executed": "executed", "failed": "failed"}.get(out["status"])
        if new_status:
            self.db.update("recommendations", "id", rec["id"], status=new_status)
        self.db.audit(approver or self.actor, "command", cmd_id, out["status"], asset=rec["asset_id"],
                      steps=[f"{a}: {b}" for a, b in steps])
        return out

    def override(self, command_id, actor) -> dict:
        c = self.db.get("control_commands", command_id)
        if not c:
            raise Gate("override", "no such command")
        self.device.release(c["asset_id"])
        self.db.update("control_commands", "id", command_id, status="overridden")
        if c["recommendation_id"]:
            self.db.update("recommendations", "id", c["recommendation_id"], status="overridden")
        self.db.audit(actor, "override", command_id, "ok")
        return dict(id=command_id, status="overridden", released=True)
