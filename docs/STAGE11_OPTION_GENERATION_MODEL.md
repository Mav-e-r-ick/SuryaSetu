# Stage 11: option generation (Stage 11C, corrected revision)

`suryasetu/options.py`. These rules always hold:
- every customer and asset is offered **CONTINUE_NORMAL**;
- options exist **only for assets that exist** in the model, and a request for any other raises `NoSuchAsset`;
- there are **no household battery offers**;
- protected and unclassified stores receive CONTINUE_NORMAL only.

## Residential (Engine 2 devices)

| Device | Options | How an accepted option is applied |
|---|---|---|
| AC (173; all metered-service "svc") | CONTINUE_NORMAL, AC_BAND_0.5K, AC_BAND_1.0K | Enrolled in the coordinated planner. svc AC: `borrow = band × 0.22 kWh/K`, which bounds both the planner's store (`optimiser.py`) and the physics clamp (`simulate.physics`), so the **instantaneous** limit holds whatever the planner commands. Modelled AC: `tmax = tset + band`, which is only a **soft** planner target (the optimiser penalises exceedance; the room physics does not clamp it). None exists on FDR-01; it is covered by one synthetic fixture test only, and its feasibility result carries an operating condition saying so. A band above 1 K raises (D2). **After a withdrawal** (before the planning point): not enrolled; the household's own thermostat (`withdrawn_ac_own_control`) runs its own measured use and, while the room is warmer than its setting, harder up to its rating until any carried debt is repaid. Store cap 0 (no pre-cooling); the accepted band is kept so the physics clamp cannot erase inherited debt; recovery energy is real consumption. |
| Pump (185) | CONTINUE_NORMAL, PUMP_PRESHIFT | Enrolled; pumps have `borrow = 0` in Engine 2, so they can only run ahead of use. |
| EV (61) | CONTINUE_NORMAL, EV_DELAY_1 / _2 / _4, EV_COORDINATED | **Delay (D8):** a standing setting, not enrolled. The charger starts k × 15 min after plug-in. Both today's evening session and the past-midnight tail of yesterday's session are rebuilt with realdt's own session functions (`ev_day`, `_ev_profile`, `ev_session_blocks`), with the arrival moved by k blocks. The first k plugged-in blocks are masked in `avail`. Charging power and energy are unchanged. Engine 2 physics then decides what is delivered by 07:30, including any shortfall. With k = 0 the original device is rebuilt bit for bit (tested). On the day a delay is withdrawn, today's session is normal and yesterday's delayed tail is still charged (`k_yesterday`; energy test). An uncontrolled delay that would move load into a more loaded period at a rated element above its limit is INFEASIBLE (electrical gate, `ev_delay_shift`). **Coordinated:** enrolled, with Engine 2's departure-energy guarantee. |

**Why the delay rebuilds the baseline.** A non-enrolled EV follows its fixed `baseline_kw`. Masking `avail` alone would block charging during the delay without moving it later, and that energy would be lost. Rebuilding the session with a later start keeps the household's charging behaviour, shifted in time.

The planner's forecast of a non-enrolled EV is its baseline, so the coordinated planner sees the delay. That is correct, because the delay is a standing setting known at 00:00.

## Sites

| Allowlist class | Options |
|---|---|
| ELIGIBLE, with an explicit envelope (inventory bounds and a service statement) | CONTINUE_NORMAL, COORDINATED_SCHEDULE: the city LP may re-plan the store within its own hard service constraints |
| UTILITY_RESOURCE (BESS-1) | CONTINUE_NORMAL, UTILITY_DISPATCH |
| PROTECTED or UNCLASSIFIED | CONTINUE_NORMAL only |

Allowlist (D4):

| Asset | PROTECTED | ELIGIBLE |
|---|---|---|
| IND-1 | process pumps, compressors, granulation motors | auxiliary (effluent treatment, fans) |
| COM-1 | refrigeration (cold rooms) | HVAC |
| HOS-1 | critical fixed loads (never offered: they are not stores) | discretionary HVAC, laundry/CSSD, water heating |
| WTR-1 | | pumps → service reservoir |
| DEP-1 | | every vehicle (matched by kind `ev`) |

Any store not listed is UNCLASSIFIED and is not eligible.
