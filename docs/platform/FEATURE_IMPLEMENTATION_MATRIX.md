# Feature implementation matrix

Legend:

- **Real**: runs on real data.
- **Modelled**: computed by the engine.
- **Simulated**: control with no physical device.
- **Mock**: an adapter with the same contract as the real integration but synthetic responses.
- **Not built**: not implemented.

"Test" names the test function or demonstration step that checks the feature.

| Feature | State | Data | Test / evidence |
|---|---|---|---|
| Register a site (residential, commercial, industrial) | Working | User-entered | UI flow `register`; `t_api.py` new-site plan |
| Equipment register from templates (19 types) | Working | User-entered or estimated | UI flow `add asset` |
| Mark equipment unavailable or reactivate | Working | — | UI flow |
| CSV meter import with 11 quality checks | Working | Real if the user's | `test_quality_*`; UI import (8 rejected, 4 estimated) |
| Dashboard: today, tomorrow forecast, bill | Working | Modelled / estimated | UI screenshots 01, 11, 14 |
| Tomorrow's plan, strategies A–E | Working | Modelled | `test_suryasetu_strategy_*`; UI plan |
| Recommendations (what, why, window, alternative, saving, confidence) | Working | Modelled | demo step 12; UI |
| Approve once / reject / approve with a standing permission | Working | — | UI flow; `test_execution_requires_*` |
| Standing permission boundaries (window, runtime, expiry, conditions) | Working | — | `test_standing_permission_boundaries_and_expiry` |
| Assisted automation mode | Working (flag on the rule) | — | API `/rules` with `assisted` |
| Eight-step execution | Working | Simulated | UI execute shows 8 steps |
| Retries, failure, fail-safe release | Working | Simulated | `test_retry_limit_failure_and_override` |
| One-tap override | Working | Simulated | UI flow |
| Emergency stop | Working | Simulated | `test_emergency_stop_and_consent_withdrawal` |
| Critical equipment never automated | Working | — | `test_critical_equipment_never_automated` |
| Purpose-based consent; withdrawal revokes rules | Working | — | test + UI consent |
| Scenario engine (42) | Working | Modelled | UI scenarios (43 rows incl. header) |
| Investment appraisal (seven options, NPV/IRR/payback, CFA, sensitivity, comfort) | Working | Modelled + assumed costs | `test_npv_*`, `test_pm_surya_ghar_cfa`; UI |
| DT forecast P10/P50/P90 | Working | Real meters + model | demo step 6–9 |
| Household forecast validation vs baselines | Working | Real meters | `forecast_validation.json` |
| Solar forecast validation | Working | Modelled truth | same file |
| Transformer view: peak, rebound, hot-spot, loss of life | Working | Modelled | `test_rebound_and_transformer_view` |
| DISCOM flexibility event + OpenADR message | Working | Simulated / encoder | UI events |
| DISCOM programme economics low/base/high | Working | Assumed | `test_discom_case_keeps_value_lines_separate` |
| Participation, pseudonymous | Working | Modelled | UI participation |
| SLDC informational report + OpenADR report | Working | Simulated | UI SLDC |
| Admin: users, connectors, triggers, audit, faults | Working | — | UI admin |
| Roles and isolation | Working | — | `test_api_roles_isolation_and_validation` |
| DLMS meter adapter | Mock | Synthetic | `integrations.DLMSMeterAdapter` |
| OCPP smart-charging profile | Protocol encoder | — | `integrations.OCPPAdapter` |
| Inverter, BMS, Modbus | Mock | Synthetic | `integrations.py` |
| Weather | Real file (NASA POWER) | Real | `WeatherAdapter` |
| Hardware-in-the-loop execution | Refused unless enabled; no live adapter | — | `automation.hil_enabled` |
| Real device control | Not built (by design) | — | — |
| Multi-DT feeder in the platform UI | Not built (engine exists) | — | — |
| Production scheduling for industry | Not built (energy and cost per unit only) | — | — |
| Notifications by SMS / WhatsApp | Not built (in-app record only; `messages.py` encoder exists) | — | — |
