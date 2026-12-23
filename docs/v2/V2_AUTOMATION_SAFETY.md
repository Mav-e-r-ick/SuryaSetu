# Automation safety (V2)

![control plane](diagrams/v2_control_plane.png)

## Principles
1. **No AI model operates equipment.** Forecasts feed an optimiser; the optimiser produces recommendations; only a
   customer decision or a customer-created standing permission can lead to a command, and the command passes eight
   gates.
2. **Critical equipment is never automated.** Lifts, emergency systems, refrigerators flagged critical, hospital and
   process-safety loads: `create_standing` refuses them and execution refuses them again.
3. **Production and process safety are hard constraints** in the MILP (contract demand, device windows, cold-chain
   limits); comfort and preference are soft and visible.
4. **Simulated, hardware-in-the-loop and live are separate modes.** Every command records `execution_mode`; only
   `simulation` has a code path.

## Eight gates
recommendation → approval → prepare → permission (window, runtime cap, expiry, conditions, consent, emergency stop) →
compatibility (controller present, connector online) → execute → verify (acknowledgement) → notify + audit.

## Failure behaviour
| Fault | Behaviour | Tested by |
|---|---|---|
| no acknowledgement | 2 retries (`MAX_RETRIES = 2`), then the device is released to the household | V1 `test_retry_limit_failure_and_override`; studio degraded comms |
| connector offline / comms outage | blocked at compatibility, nothing executed | studio industrial outage; `test_studio_outage_blocks_every_command` |
| late acknowledgement | recorded; verify step reports it | simulated device fault `late_ack` |
| customer override | one tap; command released; recorded | studio override; V1 tests |
| emergency stop | releases all active commands on the site; blocks new ones until cleared | V1 `test_emergency_stop_and_consent_withdrawal` |
| consent withdrawn | all permissions revoked | same |

## V2 additions
- **Overnight windows**: a standing permission may run from 22:00 to 06:00; a recommendation is covered only if every
  block it would operate in lies inside the window (`rec_inside_window` uses the block profile). Tested both ways.
- **Empty windows refused** (from = to).
- **Modify time**: the customer can move run / store / EV actions only inside the device's own window; the plan is
  re-billed; outside the window returns 422.

## What a hardware pilot still needs
HIL bench with real controllers; fail-safe default state per device class; local override that works without the
cloud; certification of any relay or controller; electrician sign-off for each site; insurance.
