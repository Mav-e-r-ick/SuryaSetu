# Flashing the relay firmware onto an ESP32 that switches a lamp (D3, not done here)

This page says how a person would put `firmware/relay_esp32/relay_esp32.ino` onto an ESP32 and let it switch a **desk lamp**,
so the schedule, the one-tap override and the 30-minute offline fallback can be watched on a bench. **Nothing in this build
was flashed, wired or switched.** The software stand-in is `suryasetu/deck/relay_sim.py` (same topics, same modes), run by
`tests/test_deck_relay_sim.py` and shown on *SuryaSetu Grid → Standards & edge*.

## Safety first

* Use a **low-voltage lamp** (a 5 V or 12 V LED lamp with its own adapter) for the bench. Do not wire mains, a pump or a geyser.
  Mains work needs a qualified electrician, an enclosed and rated relay module, a fuse and an RCD.
* The firmware is designed to be wired **in parallel** with the household switch, so it can only add a run, never stop one the
  household started. Keep that on the bench too: the lamp's own switch still works.

## What you need

* An ESP32 DevKit (ESP32-WROOM-32), a USB data cable.
* A 1-channel 3.3 V-logic relay module (or a logic-level MOSFET module for a DC lamp), a push-button, jumper wires.
* A computer on the same Wi-Fi as an MQTT broker (Mosquitto) or the SuryaSetu edge gateway.

| ESP32 pin | Connects to | In the firmware |
|---|---|---|
| GPIO 26 | relay module IN | `PIN_RELAY` |
| GPIO 4 | push-button to GND (internal pull-up) | `PIN_BTN` (one-tap override) |
| GPIO 2 | on-board LED | `PIN_LED` (mirrors the relay) |
| 3V3 / GND | relay module VCC / GND | |

The lamp's low-voltage supply runs through the relay's COM and NO contacts.

## Build and flash (Arduino IDE 2 or arduino-cli)

1. Add the board package *esp32 by Espressif Systems* (Boards Manager), board **ESP32 Dev Module**.
2. Install the libraries the sketch includes: **PubSubClient** (Nick O'Leary) and **ArduinoJson** (Benoît Blanchon, v7).
   `Preferences`, `WiFi` and `time` come with the board package. `RTClib` only if you enable `USE_DS3231`.
3. Edit the *configure* block at the top of the sketch: `WIFI_SSID`, `WIFI_PASS`, `MQTT_HOST`, `MQTT_USER`, `MQTT_PASS`.
   Keep `DT_ID = "dt4417"` and `RELAY_ID = "meena-pump"` to match the simulator and the edge gateway. Never commit real passwords.
4. Bench: leave `USE_TLS` off (port 1883). Field: turn it on (port 8883) and paste the broker CA into `CA_CERT`.
5. Flash: Arduino IDE *Upload*, or

       arduino-cli compile --fqbn esp32:esp32:esp32 firmware/relay_esp32
       arduino-cli upload  --fqbn esp32:esp32:esp32 -p COM5 firmware/relay_esp32

## Watch it work (same steps as the simulator)

| Step | Send | Expect on `suryasetu/dt4417/relay/meena-pump/state` |
|---|---|---|
| Schedule | retained JSON on `…/schedule`: `{"date": "2020-09-18", "duty": [96 values 0..1], "p_max_kw": 2.0}` (add `"demo_block_ms": 2000` to run a day in ~3 min) | `mode: cloud`; the lamp is on for duty × 15 min of each block |
| Heartbeat | `{"ts": …}` on `suryasetu/dt4417/heartbeat` every few minutes | stays `cloud` |
| Cut the cloud | stop the heartbeats and schedules for 30 min | `mode: local`; the lamp runs only in its own slot (blocks 42-43, 10:30-11:00) |
| One tap | press the button, or `{"minutes": 30}` on `…/override` | `mode: override`; the lamp is on for 30 min; `{"minutes": 0}` cancels |
| No clock | boot without NTP or RTC | `mode: noclock`; the relay never pre-runs blind |

From Python, the existing `suryasetu.edge.EdgeGateway("dt4417")` publishes the schedule and the override on these topics.
