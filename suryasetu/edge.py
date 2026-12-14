"""
Edge gateway logic at the transformer.

1. `local_rule_power`: the fallback the deck promises ("local rules if offline"). When the cloud
   optimiser is unreachable the gateway (and each relay) keeps shifting load into solar hours with
   fixed, safe rules. The same rules are mirrored in firmware/relay_esp32/relay_esp32.ino.
2. `EdgeGateway`: publishes each relay's 96-block schedule over MQTT, listens for one-tap
   overrides and meter reads, and falls back to local rules if no plan arrives for 30 minutes.
"""
from __future__ import annotations

import json
import time

import numpy as np

from .config import BLOCKS, DT_H, block_of

SOLAR_START, SOLAR_END = block_of(10, 30), block_of(15)


def local_rule_power(d, s, b, temp_b):
    """Rule-based command (kW) for one device, given its state s at block b."""
    pr = d.params
    solar = SOLAR_START <= b < SOLAR_END
    if pr.get("svc"):
        # real-meter load: run ahead of the household's use inside a fixed pre-run window, store permitting.
        # The household's own use is always served (physics), so this rule can only add earlier running.
        win = pr.get("pre")
        if win is None:
            return float(pr["b"][b])              # AC: no offline pre-cooling; it runs exactly as the household uses it
        return d.p_max if (win[0] <= b < win[1] and s < 0.95 * pr["cap"]) else 0.0
    if d.kind == "pump":
        if "full_by_block" in pr and block_of(5, 30) <= b < pr["full_by_block"] and s < 0.95 * pr["cap_kwh"]:
            return d.p_max
        if solar and s < 0.98 * pr["cap_kwh"]:
            return d.p_max
        return d.p_max if s < pr["min_frac"] * pr["cap_kwh"] + pr["draw"][b] else 0.0
    if d.kind == "geyser":
        if block_of(14) <= b < block_of(16, 30) and s < 0.98 * pr["cap_kwh"]:
            return d.p_max
        if block_of(5, 45) <= b < block_of(7) and s < pr["draw"][block_of(7):block_of(8)].sum() * 1.1:
            return d.p_max
        return d.p_max if s < pr["draw"][b] else 0.0
    if d.kind == "inverter":
        if solar and s < pr["cap_kwh"]:
            return d.p_max
        return d.p_max if s < 0.25 * pr["cap_kwh"] else 0.0
    if d.kind == "ev":
        if not pr["avail"][b]:
            return 0.0
        left = pr["need_kwh"] - s
        if left <= 0:
            return 0.0
        if solar or block_of(12) <= b < block_of(16):
            return d.p_max
        if pr.get("alap"):
            # as late as possible: finish 30 min before departure, after the DT's late-night peak has passed
            to_dep = (pr["depart_block"] - 2 - b) % BLOCKS
            return d.p_max if left > d.p_max * DT_H * (to_dep - 1) else 0.0
        # outside the solar window, wait until 22:30 then charge; but never miss departure
        to_dep = (pr["depart_block"] - b) % BLOCKS
        if b >= block_of(22, 30) or b < pr["depart_block"]:
            return d.p_max
        if left > d.p_max * DT_H * max(to_dep - 1, 0):
            return d.p_max
        return 0.0
    if d.kind == "ac":
        if not pr["allow"][b]:
            return 0.0
        if block_of(17) <= b < block_of(18, 30):
            target = 24.0                                         # pre-cool before the peak
        elif block_of(18, 30) <= b < block_of(22):
            target = pr["tmax"]                                   # ride the household's own limit
        elif pr["occ"][b]:
            target = pr["tset"]
        else:
            return 0.0
        gain = pr["ua"] * (temp_b - s)
        need = (s - target) * pr["c"] / DT_H + gain
        return float(np.clip(need / pr["cop"], 0, d.p_max))
    raise ValueError(d.kind)


class EdgeGateway:
    """MQTT bridge between the SuryaSetu cloud optimiser and the relays on one DT.

    Topics (DT id without spaces/hash, e.g. 'dt4417'):
      suryasetu/<dt>/relay/<relay_id>/schedule   cloud -> relay   {"date":..., "duty":[96 floats 0..1]}
      suryasetu/<dt>/relay/<relay_id>/override   app   -> relay   {"minutes": 30}
      suryasetu/<dt>/relay/<relay_id>/state      relay -> edge    {"on":bool,"kw":float,"mode":...}
      suryasetu/<dt>/heartbeat                   cloud -> edge    {"ts":...}
      suryasetu/<dt>/meter                       edge  -> cloud   DLMS/COSEM 15-min reads (IS 16444)
    """

    OFFLINE_AFTER_S = 30 * 60

    def __init__(self, dt_id="dt4417", broker="localhost", port=1883, client=None, connect=True):
        self.dt = dt_id
        self.last_heartbeat = time.time()
        self.schedules = {}
        self.client = client
        if client is None and connect:
            try:
                import paho.mqtt.client as mqtt
                self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"edge-{dt_id}")
                self.client.on_message = self._on_message
                self.client.connect(broker, port, 60)
                self.client.subscribe(f"suryasetu/{dt_id}/#")
            except Exception as e:  # broker not reachable: gateway still works in local-rule mode
                print(f"[edge] MQTT unavailable ({e}); running local rules only")
                self.client = None

    @property
    def offline(self):
        return time.time() - self.last_heartbeat > self.OFFLINE_AFTER_S

    def _on_message(self, client, userdata, msg):
        if msg.topic.endswith("/heartbeat"):
            self.last_heartbeat = time.time()

    def publish_schedule(self, relay_id: str, date: str, kw: np.ndarray, p_max: float):
        duty = np.clip(np.asarray(kw) / p_max, 0, 1).round(3).tolist()
        payload = json.dumps({"date": date, "duty": duty, "p_max_kw": p_max})
        self.schedules[relay_id] = payload
        if self.client:
            self.client.publish(f"suryasetu/{self.dt}/relay/{relay_id}/schedule", payload, qos=1, retain=True)
        return payload

    def publish_override(self, relay_id: str, minutes: int = 30):
        payload = json.dumps({"minutes": int(minutes)})
        if self.client:
            self.client.publish(f"suryasetu/{self.dt}/relay/{relay_id}/override", payload, qos=1)
        return payload
