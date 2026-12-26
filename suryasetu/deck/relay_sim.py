"""D3 · MQTT relay simulator on the firmware/relay_esp32 topics (software only; nothing physical).

A Python mirror of firmware/relay_esp32/relay_esp32.ino's control loop, driven through an in-process MQTT-style bus
(no broker is installed or contacted). The existing `edge.EdgeGateway` publishes into the bus as its MQTT client.

Topics (as in the firmware and edge.py, DT id 'dt4417'):
  suryasetu/dt4417/relay/<relay_id>/schedule   {"date", "duty": [96 x 0..1], "p_max_kw"}   retained
  suryasetu/dt4417/relay/<relay_id>/override   {"minutes": 30}  (0 cancels)
  suryasetu/dt4417/relay/<relay_id>/state      {"relay", "block", "prerun", "kw", "mode"}  published by the relay
  suryasetu/dt4417/heartbeat                   {"ts"}

Modes, as the firmware: OVERRIDE (one tap, 30 min) > NOCLOCK (no valid time: do nothing) > CLOUD (fresh schedule:
on for duty x 15 min of each block) > LOCAL (no schedule or heartbeat for 30 min: this relay's own slot, blocks
LOCAL_SLOT and LOCAL_SLOT + 1). Flashing real hardware: docs/deck/ESP32_FLASHING.md (not done here).
"""
from __future__ import annotations

import json
from collections import defaultdict

import numpy as np

DT_ID = "dt4417"
OFFLINE_AFTER_S = 30 * 60
OVERRIDE_S = 30 * 60
LOCAL_SLOT = 42


class Bus:
    """A minimal in-process publish/subscribe bus with MQTT topic wildcards (+, #) and retained messages."""

    def __init__(self):
        self.subs = defaultdict(list)
        self.retained = {}
        self.log = []

    @staticmethod
    def match(pattern: str, topic: str) -> bool:
        p, t = pattern.split("/"), topic.split("/")
        for i, x in enumerate(p):
            if x == "#":
                return True
            if i >= len(t) or (x != "+" and x != t[i]):
                return False
        return len(p) == len(t)

    def subscribe(self, pattern: str, cb):
        self.subs[pattern].append(cb)
        for t, m in self.retained.items():
            if self.match(pattern, t):
                cb(t, m)

    def publish(self, topic: str, payload, qos: int = 0, retain: bool = False):
        m = payload if isinstance(payload, str) else json.dumps(payload)
        self.log.append(dict(topic=topic, payload=m, retain=retain))
        if retain:
            self.retained[topic] = m
        for pat, cbs in list(self.subs.items()):
            if self.match(pat, topic):
                for cb in cbs:
                    cb(topic, m)


class RelaySim:
    """One relay, stepped on a simulated clock (seconds since midnight)."""

    def __init__(self, bus: Bus, relay_id: str = "meena-pump", local_slot: int = LOCAL_SLOT):
        self.bus, self.id, self.local_slot = bus, relay_id, local_slot
        self.base = f"suryasetu/{DT_ID}/relay/{relay_id}"
        self.duty = np.zeros(96)
        self.p_max = 2.0
        self.have_schedule = False
        self.last_plan = -1e9
        self.override_until = -1.0
        self.on = False
        self.mode = "local"
        self.now = 0.0
        self.clock_ok = True
        bus.subscribe(self.base + "/schedule", self._msg)
        bus.subscribe(self.base + "/override", self._msg)
        bus.subscribe(f"suryasetu/{DT_ID}/heartbeat", self._msg)

    def _msg(self, topic: str, payload: str):
        try:
            doc = json.loads(payload)
        except ValueError:
            return                                           # the firmware drops what it cannot parse
        if topic.endswith("/schedule"):
            a = doc.get("duty") or []
            if len(a) != 96:
                return
            self.duty = np.clip(np.asarray(a, float), 0, 1)
            self.p_max = float(doc.get("p_max_kw", self.p_max))
            self.have_schedule, self.last_plan = True, self.now
        elif topic.endswith("/override"):
            mins = int(doc.get("minutes", 30))
            self.override_until = self.now + mins * 60 if mins else -1.0
        elif topic.endswith("/heartbeat"):
            self.last_plan = self.now

    def button(self):
        """The local push-button: start a 30-min run now, or cancel one."""
        self.override_until = -1.0 if self.override_until > self.now else self.now + OVERRIDE_S
        self.bus.publish(self.base + "/state", {"event": "override"})

    def step(self, now_s: float) -> dict:
        self.now = now_s
        b = int(now_s // 900) % 96 if self.clock_ok else -1
        fresh = self.have_schedule and (now_s - self.last_plan < OFFLINE_AFTER_S)
        if self.override_until > now_s:
            self.mode, on = "override", True
        elif b < 0:
            self.mode, on = "noclock", False
        elif fresh:
            self.mode, on = "cloud", (now_s % 900) < self.duty[b] * 900
        else:
            self.mode, on = "local", self.local_slot <= b < self.local_slot + 2
        self.on = bool(on)
        st = dict(relay=self.id, block=b, prerun=self.on, kw=self.p_max if self.on else 0.0, mode=self.mode)
        self.bus.publish(self.base + "/state", st)
        return st


def scenario(duty=None, p_max: float = 2.0) -> dict:
    """A simulated day for Meena's pump relay: schedule from the edge gateway, heartbeats until 13:00, a one-tap at
    18:00, then the link is gone: cloud -> local fallback (30 min later) -> override -> local."""
    from ..edge import EdgeGateway
    bus = Bus()
    relay = RelaySim(bus)
    gw = EdgeGateway(DT_ID, connect=False, client=bus)
    if duty is None:
        duty = np.zeros(96)
        duty[44:48] = 1.0                                     # 11:00-12:00 pre-run (solar hours)
        duty[60:62] = 0.5
    gw.publish_schedule(relay.id, "2020-09-18", np.asarray(duty) * p_max, p_max)
    rows = []
    for s in range(0, 86400, 300):                            # every 5 minutes
        relay.now = s                                         # the relay's clock, before this minute's messages
        if s <= 13 * 3600 and s % 600 == 0:
            bus.publish(f"suryasetu/{DT_ID}/heartbeat", {"ts": s})
        if s == 18 * 3600:
            gw.publish_override(relay.id, 30)
        rows.append(dict(t=f"{s // 3600:02d}:{s % 3600 // 60:02d}", **relay.step(s)))
    kwh = sum(r["kw"] for r in rows) * 300 / 3600
    modes = {}
    for r in rows:
        modes.setdefault(r["mode"], []).append(r["t"])
    return dict(relay=relay.id, topics=sorted({m["topic"] for m in bus.log}), messages=len(bus.log),
                first_time_in_mode={k: v[0] for k, v in modes.items()}, energy_kwh=round(kwh, 2), timeline=rows,
                label="SIMULATED_EXECUTION · in-process bus, no broker, no hardware")
