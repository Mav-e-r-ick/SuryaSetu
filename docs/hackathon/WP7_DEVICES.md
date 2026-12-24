# WP7: real protocols against standard simulators, and the fail-safe

> **SIMULATED EXECUTION.** Every endpoint is a local simulator on 127.0.0.1. No real chiller, AHU, lighting panel or charger is connected, and the adapters refuse any other host.

## What runs

| Asset (Surya300 mall) | Protocol | SuryaSetu side | Simulator |
|---|---|---|---|
| Chiller plant, AHU fans, non-essential lighting | **Modbus TCP** (pymodbus 3.17, BSD) | `suryasetu/integrations/modbus_bms.py`, Modbus client | `tools/sim/bms_sim.py`, building controller (Modbus server) |
| EV-charging fleet | **OCPP 1.6J** (`ocpp` 2.2, MIT, over `websockets`, BSD) | `suryasetu/integrations/ocpp_cs.py`, **central system** (server) | `tools/sim/ocpp_cp_sim.py`, charge point (client) |

**The adapter contract.** Every adapter implements `read`, `write` and `health` (`suryasetu/integrations/base.py`), and runs in one of three modes, which is logged on every command:
- **SIMULATED:** in-process twin, no protocol. This is the default, so the platform and the tests work with no simulator running.
- **READ_ONLY:** reads go through; every write is refused and logged.
- **CONTROLLED:** reads and writes travel over the protocol.

**The bridge.** `suryasetu/integrations/bridge.py` is the device object that `platform/automation.py` (the one approval service) executes through. Business dispatch therefore runs the same eight gated steps as before, and step 6 now crosses a real protocol.

**What is sent and read:**
- **BMS:** SuryaSetu writes a 96-slot kW schedule per asset (plus a CHW setpoint schedule for the chiller) and commits it with a sequence number. It then waits for the BMS to copy that number into its acknowledgement register, and reads the schedule back. Any slot that differs is a malformed reply. Trends (chiller kW and CHW supply per slot) are read back as the simulated day runs. Release clears the asset's bit in the mode register, which puts it back on the BMS's own baseline schedule.
- **Charger:** `SetChargingProfile.req` carries the TxDefaultProfile built by `suryasetu/ocpp.py` (stack level 1, absolute, watts) and must be answered `Accepted`. `GetCompositeSchedule.req` then reads back what the charger will do. Release is `ClearChargingProfile.req`, which leaves the site's own default profile (stack level 0) in force.

**The command log.** Every request, response, timeout, refusal and fail-safe event is one JSON line in `results/hackathon/commands/<run_id>.jsonl`. The Business › Devices tab shows the tail live.

## The fail-safe

There are two layers, so the equipment ends up on its baseline schedule whichever side is lost.

**Device side:**
- **BMS:** if SuryaSetu's supervisor heartbeat (register 8) stops for `WATCHDOG_S` seconds, every asset goes back to the BMS baseline, and the fail-safe counter (register 11) increments.
- **Charge point:** if the websocket drops, or a Heartbeat goes unanswered for `--failsafe-seconds`, it clears SuryaSetu's profile.

**SuryaSetu side:**
- `suryasetu/integrations/failsafe.py` writes the supervisor heartbeat every second and watches each adapter that carries an active schedule.
- An adapter with no heartbeat or acknowledgement for the timeout is declared lost. Its schedules are released (best effort), the event is logged, and `s300/business_actions.failsafe_replan` re-optimises the site-day with those assets held on their usual schedule. The re-plan uses the same site optimiser as the original plan.
- A command that gets no acknowledgement is retried twice by the approval service, then released, and the day is re-planned without it.

## Fault injection and tests

`tests/test_failsafe.py` has 9 tests. They use free localhost ports, and each passed in three repeated runs.

| Fault | How it is injected | What must happen |
|---|---|---|
| Drop connection | BMS server shut down; charge point closes its websocket | timeout; BMS watchdog reverts to baseline; charge point clears the profile on its own; SuryaSetu's watchdog declares the device lost and re-plans |
| Delayed acknowledgement | every BMS reply waits 2 s against a 0.5 s timeout; the charge point answers SetChargingProfile after 3 s | timeout, nothing switches; a late "Accepted" is cleared by the release that follows |
| Malformed reply | invalid Modbus function code on the wire; OCPP result with `{"status": 7}` | detected at once (frame check, or OCPP schema violation), not by waiting for a timeout; nothing switches |
| Heartbeat loss | the charge point stops sending Heartbeats | the central system's watchdog declares it lost and releases it |

The end-to-end test goes through the Business API: sign in as `mall281`, approve the chiller and EV recommendations, then dispatch. The chiller command travels over Modbus TCP and the EV command over OCPP 1.6J, and both are verified by read-back. A delayed acknowledgement on the AHU command then leaves that command `blocked_execute` after three attempts, and the response carries the re-plan with the AHU held on its usual schedule.

**Run the simulators by hand:**

```
py -3 tools/sim/bms_sim.py --port 5020 --site SITE-281 --date 2026-03-20
py -3 tools/sim/ocpp_cp_sim.py --url ws://127.0.0.1:9000 --site SITE-281 --date 2026-03-20
set SURYASETU_DEVICE_MODE=CONTROLLED && py -3 -m suryasetu.v3
```

`tools/hackathon_demo.py` (WP10) does all of this in one command.

## Assumptions

A-DEV-01..05 in `data/catalogue/ASSUMPTIONS_REGISTER.csv`:
- the simulated plant response;
- the CHW setpoint band;
- the timeouts;
- the EV fleet as one charge point with a default profile;
- the simulated clock.

## Limits

- The simulators stand in for equipment. "Verified" means the device holds and reports the schedule that was sent (read-back). It does not mean a meter saw the load change.
- BACnet/IP is not implemented. The building controller is reached over Modbus TCP, the other protocol the work package allows.
- One charge point stands for the whole EV fleet.
- No authentication on the Modbus link (Modbus TCP has none) or on the OCPP link (no Security Profile, which is OCPP 1.6 profile 0). A deployment would need TLS and authentication on both. That is out of scope for a localhost simulator.
