# Trigger and automation catalogue

Source: `platform/triggers.py` (24 triggers) and `platform/automation.py`. Diagram: `diagrams/automation_state.svg`.

## Trigger semantics

- **Threshold / clear.** A trigger fires when the signal crosses the threshold. It stays active until the signal
  crosses the clear level (hysteresis).
- **Minimum duration.** The condition must hold for `min_blocks` consecutive 15-minute blocks.
- **Cooldown.** The trigger cannot fire again for `cooldown_blocks` after firing.
- **Priority.** 1 is highest. Within a block, triggers run in priority order.
- **Permission.** `none` means informational or safe, `standing` needs a standing permission, `utility_authorised`
  needs a DISCOM-authorised event. Without the permission, the **fallback** runs instead and the outcome is
  `permission_missing`.
- Every firing records the block, the signal value, the action, the outcome and the fallback, and is written to the
  audit log.

## Catalogue

| ID | Name | Condition (clear) | Min / cooldown blocks | Priority | Action | Permission | Fallback |
|---|---|---|---|---|---|---|---|
| SOL-1 | Forecast solar surplus | forecast_surplus_kw > 0.5 (0.3) | 4 / 16 | 3 | propose_recommendation | none | show the surplus window only |
| SOL-2 | Actual surplus available | actual_surplus_kw > 0.8 (0.4) | 2 / 8 | 3 | schedule_device | standing | notify customer to start manually |
| SOL-3 | Solar below forecast | pv actual/forecast < 0.7 (0.85) | 3 / 8 | 2 | replan | none | keep the plan; flag forecast error |
| SOL-4 | Inverter offline | inverter_online < 0.5 | 2 / 16 | 2 | notify | none | treat PV as zero |
| SOL-5 | Solar under-performance | daily PV ratio < 0.8 (0.9) | 1 / 96 | 4 | notify | none | — |
| DEM-1 | Forecast demand above baseline | > 115 % (105 %) | 4 / 16 | 3 | notify | none | — |
| DEM-2 | Demand peak approaching | ≤ 60 min to forecast peak (90) | 1 / 96 | 3 | propose_recommendation | none | — |
| DEM-3 | Unexpected load increase | actual − forecast > 3.0 kW (1.5) | 2 / 8 | 2 | replan | none | keep plan; widen margin |
| DEM-4 | Grid import above threshold | import > 4.0 kW (3.5) | 2 / 8 | 3 | notify | none | — |
| EQP-1 | EV connected | ev_connected ≥ 1 | 1 / 96 | 3 | schedule_device | standing | charge immediately |
| EQP-2 | Battery SoC below target | SoC < 0.3 (0.4) | 2 / 8 | 3 | schedule_device | standing | inverter keeps its own reserve |
| EQP-3 | Tank requires pumping | tank < 0.3 (0.6) | 1 / 16 | 3 | schedule_device | standing | customer pumps manually |
| EQP-4 | Geyser needs heating | deficit > 0.5 kWh (0.2) | 1 / 16 | 3 | schedule_device | standing | heat at the usual time |
| EQP-5 | AC approaching comfort limit | margin < 0.5 °C (1.0) | 1 / 4 | 1 | release_device | none | return AC to the household thermostat |
| EQP-6 | Equipment not responding | device_ack < 0.5 | 1 / 8 | 2 | retry_then_fallback | none | after 2 retries: failed, plan without it |
| GRD-1 | DT loading above operating threshold | forecast loading > 80 % (75 %) | 2 / 16 | 2 | coordinate_flexibility | standing | alert the DISCOM; no automatic action |
| GRD-2 | DT thermal-risk alert | hot-spot > 98 °C (95) | 1 / 8 | 1 | coordinate_flexibility | standing | alert the DISCOM lineman |
| GRD-3 | Flexibility event requested | utility_event ≥ 1 | 1 / 96 | 2 | dispatch_event | utility_authorised | decline and report why |
| GRD-4 | Grid communication failure | comms_ok < 0.5 | 2 / 8 | 1 | fallback_local_rules | none | edge gateway runs local safe rules |
| BEH-1 | Customer rejects a recommendation | rejected ≥ 1 | 1 / 96 | 4 | learn_preference | none | — |
| BEH-2 | Customer overrides a schedule | override ≥ 1 | 1 / 1 | 1 | release_device | none | device returns to manual |
| BEH-3 | Permission expires | days left ≤ 0 | 1 / 96 | 2 | suspend_automation | none | recommendation-only mode |
| BEH-4 | Device fails to execute | execution_failed ≥ 1 | 1 / 8 | 2 | retry_then_fallback | none | plan without it; notify |
| BEH-5 | Customer withdraws participation | consent_withdrawn ≥ 1 | 1 / 96 | 1 | revoke_all | none | all automation stops |

Firings on the DT-01 demonstration day: BEH-5 00:30, BEH-1 01:00, EQP-6 10:00, DEM-3 12:15, SOL-3 12:30, GRD-4 18:15,
GRD-3 19:00, BEH-2 20:00, DEM-3 20:00, BEH-2 21:00, GRD-1 23:15. All ended `action_executed`.

## Control modes

| Mode | Meaning |
|---|---|
| manual | The customer runs devices; SuryaSetu only measures |
| recommendation_only | Recommendations shown; nothing executes |
| one_time | The customer approves one recommendation |
| standing | A rule covers future recommendations within its window, runtime, validity and conditions |
| assisted | Like standing, but the customer is notified each run and can veto (flag on the rule) |
| emergency_override | Emergency stop: every command is blocked and the devices are released |

## Eight-step execution pipeline

| Step | Check | Blocked status |
|---|---|---|
| 1 Recommendation | The recommendation exists and belongs to the site | — |
| 2 Approval | One-time approval, or a covering standing rule (window, runtime, expiry, conditions); not rejected | blocked_approval |
| 3 Prepare | Command type for the device kind (start_at, switch_window, charging_profile, battery_schedule, setpoint_schedule) | — |
| 4 Permission | No emergency stop; automation consent granted; asset not critical; power ≤ the permitted maximum | blocked_permission |
| 5 Compatibility | The controller supports the command; the connector is online | blocked_compatibility |
| 6 Execute | SIMULATED device bus; up to 2 retries; fail-safe release if no acknowledgement. HIL only if `SURYASETU_HIL=1`, the asset is on the allow-list **and** safety is confirmed; no live adapter exists | blocked_execute |
| 7 Verify | Measured change within 20 % (min 0.05 kW) of the expected change, otherwise failed and released | failed |
| 8 Notify and audit | In-app notification record (SIMULATED message) and audit entry, always | — |

Critical equipment cannot receive a standing permission (`create_standing` refuses it). It also cannot pass step 4
even with a one-time approval.
