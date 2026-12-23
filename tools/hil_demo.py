"""
Hardware-in-loop stage demo.

Replays Meena's optimised pump (or any relay) schedule from results/relay_schedules_meena.json to the
ESP32 relay over MQTT, compressing the day so one 15-minute block lasts `--block-seconds` seconds,
prints what the relay reports back, and lets you fire a one-tap override from the keyboard.

    # 1. start a broker on the laptop:   mosquitto -v      (or: docker run -p 1883:1883 eclipse-mosquitto)
    # 2. flash firmware/relay_esp32 with MQTT_HOST = laptop IP
    # 3. run:
    python tools/hil_demo.py --relay meena-pump --block-seconds 2 --start 10:00

Without hardware, add --sim to run a software relay in the same process.
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", default="localhost")
    ap.add_argument("--relay", default="meena-pump")
    ap.add_argument("--dt", default="dt4417")
    ap.add_argument("--block-seconds", type=float, default=2.0)
    ap.add_argument("--start", default="10:00")
    ap.add_argument("--sim", action="store_true", help="run a software relay instead of the ESP32")
    a = ap.parse_args()

    sched = json.loads((ROOT / "results" / "relay_schedules_meena.json").read_text(encoding="utf-8"))[a.relay]
    hh, mm = map(int, a.start.split(":"))
    start_block = (hh * 60 + mm) // 15
    base = f"suryasetu/{a.dt}/relay/{a.relay}"

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="suryasetu-hil")

    def on_msg(cl, ud, msg):
        print(f"  <- {msg.topic.split('/')[-1]}: {msg.payload.decode()}")

    c.on_message = on_msg
    c.connect(a.broker, 1883, 60)
    c.subscribe(base + "/state")
    c.loop_start()
    payload = dict(sched, demo_block_ms=int(a.block_seconds * 1000), start_block=start_block)
    c.publish(base + "/schedule", json.dumps(payload), qos=1, retain=True)
    print(f"-> schedule sent to {a.relay}; replaying from {a.start}, 1 block = {a.block_seconds}s")
    print("   press Enter to send a one-tap override (30 min), Ctrl-C to stop")

    if a.sim:
        threading.Thread(target=software_relay, args=(a, sched, start_block), daemon=True).start()

    def keys():
        while True:
            try:
                input()
            except EOFError:
                return
            c.publish(base + "/override", json.dumps({"minutes": 30}), qos=1)
            print("-> override sent")

    threading.Thread(target=keys, daemon=True).start()
    try:
        b = start_block
        while True:
            d = sched["duty"][b % 96]
            print(f"{(b % 96) * 15 // 60:02d}:{(b % 96) * 15 % 60:02d}  planned duty {d:4.2f}  {'#' * int(d * 20)}")
            c.publish(f"suryasetu/{a.dt}/heartbeat", json.dumps({"ts": time.time()}))
            time.sleep(a.block_seconds)
            b += 1
    except KeyboardInterrupt:
        pass


def software_relay(a, sched, start_block):
    """Same decision logic as the firmware, for rehearsing the demo without an ESP32."""
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="sim-relay")
    base = f"suryasetu/{a.dt}/relay/{a.relay}"
    override_until = [0.0]
    c.on_message = lambda cl, ud, m: override_until.__setitem__(0, time.time() + 30 * 60 / 900 * a.block_seconds)
    c.connect(a.broker, 1883, 60)
    c.subscribe(base + "/override")
    c.loop_start()
    t0 = time.time()
    while True:
        el = time.time() - t0
        b = (start_block + int(el / a.block_seconds)) % 96
        frac = (el % a.block_seconds) / a.block_seconds
        on = time.time() < override_until[0] or frac < sched["duty"][b]
        mode = "override" if time.time() < override_until[0] else "cloud"
        c.publish(base + "/state", json.dumps({"relay": a.relay, "block": b, "on": on, "mode": mode}))
        time.sleep(a.block_seconds / 2)


if __name__ == "__main__":
    main()
