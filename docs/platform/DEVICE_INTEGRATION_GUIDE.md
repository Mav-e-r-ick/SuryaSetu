# Device integration guide

**Status in this build:** every device integration is a **MOCK** adapter or a **PROTOCOL ENCODER**. No physical device,
gateway or OEM cloud is connected, and none has been tested. Commands go to a simulated device bus
(`automation.SimulatedDevice`).

## Contracts (from `platform/integrations.py`)

| Type | Standard | Direction | Payload | Fallback if unavailable | Adapter in this build |
|---|---|---|---|---|---|
| Smart meter | IS 15959 / IS 16444 DLMS/COSEM block load profile (OBIS 1.0.99.1.0.255) | read | 96 × (clock, import kWh, export kWh, voltage) per day | Estimated profile from the meter's history, flagged ESTIMATED | `DLMSMeterAdapter` wraps the `dlms.py` simulator (MOCK) |
| Inverter | Vendor REST or SunSpec Modbus models, to be confirmed per OEM | read/write | AC power, daily yield, status; battery mode where supported | PV treated as the irradiance model; no inverter commands | `InverterMock` |
| BMS | BACnet/IP or Modbus TCP via the building's BMS | read/write | Zone temperatures, set-points, equipment status | Recommendation only | MOCK (controller type `bms`) |
| EV charger | OCPP 1.6J smart charging | write | `SetChargingProfile.req` (TxDefaultProfile, absolute schedule, W) | Charger default (charge on plug-in) | `OCPPAdapter` builds the real JSON message (PROTOCOL ENCODER) |
| Relay | MQTT to the ESP32 relay firmware (`firmware/relay_esp32`) | write | On/off window per 15-minute block; override reply | Local safe rules | Simulated device bus |
| Modbus devices | Modbus RTU/TCP | read/write | Holding and input registers per the device map | Recommendation only | `ModbusMock` |
| OpenADR | OpenADR 2.0b, VEN role | read/write | `oadrDistributeEvent`, `oadrUpdateReport`, `oadrRegisterReport` | Event declined with the reason reported | `OpenADRAdapter` wraps `openadr.py` (PROTOCOL ENCODER) |
| Weather | NASA POWER archive | read | Hourly GHI and temperature | Persistence of yesterday's weather | `WeatherAdapter` reads the real file |
| CSV upload | CSV / Excel | read | `ts,value` | Reject the file with the quality report | Working |
| Manual | Web form | read | Typed readings or bills | — | Working |

## Controller → command compatibility

| Controller | Commands it can carry |
|---|---|
| relay, smart_plug | switch_window |
| smart_appliance | start_at |
| ocpp_charger | charging_profile |
| inverter_bms | battery_schedule |
| ac_controller | setpoint_schedule |
| bms, plc_gateway | setpoint_schedule, switch_window |

Device kind → command: run → start_at; store → switch_window; ev → charging_profile; battery → battery_schedule;
thermal → setpoint_schedule. A mismatch blocks the command at step 5 (`blocked_compatibility`). In the DT-01
demonstration, 16 commands were blocked this way; for example, an AC with no controller cannot take a set-point schedule.

## Connector health

Every site connector has a status (online / offline) and a mode (mock / live). The admin page can toggle the status.
An offline connector blocks commands at step 5. In the trigger engine, a communication failure fires GRD-4, and the
edge falls back to local safe rules.

## Path to hardware-in-the-loop (HIL), not taken in this build

1. Set `SURYASETU_HIL=1`.
2. List the asset in the HIL allow-list.
3. Record a safety confirmation for the asset.

Only when all three hold does `hil_enabled` return true. Even then, `execute` raises `Gate("execute", "HIL adapter not
attached in this process")`, because no HIL adapter exists in this code. Executing on real equipment would need:

- a written authorisation from the device owner and the DISCOM;
- a bench rig with an isolated load;
- an electrician's sign-off;
- a live adapter reviewed against the device's safety manual.

None of these exist yet.

## Adding a new device type

1. Add a template to `assets.CATALOGUE`: segment, model kind, fields with defaults and units, critical flag.
2. Map it in `assets.device_model` to one of the six kinds.
3. If it needs a new command type, add it to `automation.SUPPORTED` and `COMMAND_FOR`.
4. Add an adapter with a `CONTRACTS` entry. Label it MOCK until it is tested on real equipment.
5. Add tests: the device schedules inside its window, respects its limits, and is refused if critical.
