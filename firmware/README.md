# Live relay: bench test for the Prototype Round

The deck's MVP (slide 9) promises "a live relay on a real load". This is the procedure. It takes about two hours
once the parts are on the bench.

## Parts (about ₹1,500)
| Part | Notes |
|---|---|
| ESP32 DevKit v1 | any ESP32-WROOM board |
| 5 V single-channel relay module, opto-isolated, 10 A | or a 25 A SSR for a pump / geyser |
| Push button + 10 kΩ resistor | the one-tap override (GPIO 0 / BOOT also works) |
| A real load on a test board: table fan or 1 HP pump | **keep under 10 A for the relay module** |
| Optional: PZEM-004T v3 energy meter | to report real kW instead of the rated value |

**Safety:** have mains wiring done by an electrician. Use an MCB-protected test board, an insulated enclosure,
and never touch the relay contacts while powered.

## Wiring
| ESP32 | to |
|---|---|
| GPIO 26 | relay IN |
| 5V (VIN) | relay VCC |
| GND | relay GND, button |
| GPIO 0 | button (other leg to GND) |
| GPIO 2 | on-board LED (mirrors the relay) |

Mains: phase → relay COM → relay NO → load → neutral.

## Flash
1. Arduino IDE 2.x → Boards Manager → install *esp32 by Espressif*. Library Manager → install *PubSubClient* and *ArduinoJson 7*.
2. Open `relay_esp32/relay_esp32.ino`. Set `WIFI_SSID`, `WIFI_PASS`, `MQTT_HOST` (your laptop's IP) and `RELAY_ID = "meena-pump"`. Upload.
3. On the laptop, start a broker. Either:
   - `mosquitto -v`, or
   - `pip install amqtt && amqtt` with anonymous access allowed.

## Run the stage demo
```bash
python run_prototype.py --stage demo   # makes results/relay_schedules_meena.json from the real demo day
python tools/hil_demo.py --relay meena-pump --block-seconds 2 --start 05:30
```
One 15-minute block plays every 2 seconds. The whole day takes about 3 minutes.

## Pass criteria (record a video of each)
1. The load switches **on at Meena's planned blocks** (`relay_schedules_meena.json`): her pump/geyser runs ahead of her own use, mostly in solar hours, and never later than she used it on her real meter.
2. **One-tap override:** press the button, or hit Enter in `hil_demo.py`. The load runs immediately for 30 minutes, and the state topic shows `"mode":"override"`.
3. **Offline fallback:** switch off the laptop's Wi-Fi or the broker. After 30 minutes of real time (or immediately in demo mode once the schedule stops), the relay follows the local solar-hour rule (its own 30-minute slot, `LOCAL_SLOT`, between 10:30 and 15:00) and shows `"mode":"local"`.
4. **Reboot keeps the plan:** power-cycle the ESP32. It reloads the stored 96-block schedule from flash.

## Why it is not compiled in this repo's CI
The build environment used to write this code could not reach the ESP32 toolchain download servers. The sketch
uses only the standard Arduino-ESP32 core, PubSubClient and ArduinoJson 7 APIs, and the same logic is exercised in
software by `tools/hil_demo.py --sim`, which has been tested against a local MQTT broker.
