# Model validation report

Date: 17 Dec 2026. Every number comes from a file in `results/platform/` or a test in `tests/test_platform.py`.

## 1. Demand forecasting (real data: 84 CEEW meters, 2020)

Method in `FORECASTING_METHODOLOGY.md`. Test split Oct–Dec 2020; models chosen on the validation split.

| Check | Result | Verdict |
|---|---|---|
| Household MAE: best baseline (median7) vs ridge | 0.102 vs 0.111 kW | **The ridge did not beat the baselines** (skill −9.5 %). The product selects median7. |
| Transformer WAPE: persistence vs ridge | 16.6 % vs 21.7 % | Ridge worse (skill −31 %). The product selects persistence; the engine's LightGBM DTForecaster serves the DT view. |
| Household P10–P90 coverage | 0.81 (nominal 0.80) | Calibrated |
| Transformer coverage: independent sum vs empirical aggregate | 0.52 vs 0.76 | Independent summation is badly over-confident; the empirical method is used |
| Leakage | Features use d−1 or earlier; persistence weather; test read once | `test_features_use_only_past_days`, `test_chronological_splits` |
| Demo day (19 Jun 2020), LightGBM DT forecast vs unmanaged actual | WAPE 6.3 %; peak P50 80 % / P90 86 % of rating | Single day; indicative only |

## 2. Solar

| Check | Result |
|---|---|
| PV model sanity (Mathura, 19 Jun, 3 kWp, 20° tilt, south) | 4.16 kWh/kWp-day, within the expected 4–5 for north Indian summer |
| Daily-energy WAPE, persistence / mean3 / blend | 11.4 / 13.7 / 12.3 % |
| Bias, blend | +0.07 % (least biased) |
| Daylight P10–P90 coverage | 0.89 (slightly wide) |
| Truth | MODELLED: the PV model on actual NASA POWER irradiance (no measured PV series), so this tests weather persistence, not the PV model |

## 3. Site optimiser (MILP)

| Property | Test |
|---|---|
| Energy identities: PV = self-use + export; load = self-use + import; battery losses; no double counting | `test_balance_*`, `test_battery_losses_and_no_double_counting` |
| Settlement hand-checked (net metering, net billing, gross metering, slabs, fixed charge, export credit) | `test_settlement_modes_hand_checked`, `test_monthly_bill_slabs_and_export_credit` |
| Non-interruptible runs stay contiguous and inside the window | `test_non_interruptible_run_inside_window` |
| Pump runtime limit; EV energy by departure; battery SoC bounds and end state | `test_pump_*`, `test_ev_*`, `test_battery_*` |
| Comfort band held when feasible; coolers not blamed for winter cold | `test_thermal_*`, `test_cooler_not_blamed_for_winter_cold` |
| Contract demand is hard; infeasibility explained, naming the conflicting devices | `test_contract_demand_*`, `test_infeasibility_names_the_conflicting_devices` |
| E is never dearer than habit, and creates no new peak beyond the allowance | `test_suryasetu_strategy_no_new_peak_and_not_worse_than_habit` |
| Hardware valued on the same plan (never negative); planned outage like-for-like | `test_hardware_value_*`, `test_outage_scenario_is_like_for_like` |

## 4. Transformer engine (existing, reused)

The DT-01 run uses `simulate.run_day` unchanged; the engine's own tests (Stages 1–4, 613 engine tests) still pass. In
the demonstration:

| Metric | A (none) | E ideal | E actual (with failures) |
|---|---|---|---|
| Peak kW | 109.1 | 102.7 | 105.3 |
| Intervals > 80 % threshold | 7 | 1 | 2 |
| kWh above threshold | 7.0 | 0.07 | 1.15 |
| EV energy not delivered, kWh | 0 | 0 | 2.2 |
| AC comfort band used (engine metric `ac_kelvin_blocks`, K·blocks above the household's own setting) | 0 | 598 | 554 |
| Energy identity (sum check) | — | — | 0.0 kWh error |

**Finding to carry forward.** Part of the engine's peak reduction comes from using the AC comfort band that each
household allows. The twin gives each home a band of 1–1.5 K above its own setting, and the engine never exceeds it:
comfort debt is bounded by the band, and red-team fix M5 makes it be repaid. On the demo day this is 598 K·blocks
≈ 150 K·h across 63 ACs, about 2.4 K·h per AC, so for example 1 K warmer than the setting for about 2.4 hours, inside
the stated limit. The A baseline runs every AC at its own setting. This is a real, disclosed cost to the customer,
inside their limit, and any claim about DT peak reduction should mention it. The site MILP accounts for comfort the same
way: a band, with a penalty outside it.

## 5. Measurement and verification

`mv.verify` (existing, approved policy) reports the twin counterfactual for households and a deployable baseline for
the DT:

- household-verified evening reduction: 19.2 kWh;
- delivered evening reduction against the plan: 14.3 kWh;
- home 7 (30 % meter gap) is **unverifiable** and earns no reward.

Both numbers are SIMULATED: the "actual" day is the engine's twin with injected failures.

## 6. Not validated

- Any field response: approval rates, delivery and override behaviour are scripted.
- Commercial and industrial device parameters (ASSUMED templates).
- Voltage (NOT_COMPUTED).
- Tariffs (illustrative).
- Device integrations (MOCK).
