# Implementation status (17 Dec 2026)

Branch `platform/demonstrator` in the public working copy. Local checkpoint commits are made under the owner's
identity. **Nothing has been pushed.**

## Delivered and working

| Area | Status | Evidence |
|---|---|---|
| Data model (26 tables), quality checks, CSV import | Working | Tests; UI import run (8 rejected, 4 estimated of 1,344) |
| Auth, sessions, six roles, isolation, consent, pseudonyms, audit | Working | Security tests; API 403 checks |
| Energy balance, three settlement modes, demand and fixed charges | Working | Hand-checked tests |
| Site PV model (NOAA geometry, Erbs, isotropic POA, temperature derate) | Working | 4.16 kWh/kWp-day sanity check |
| Forecasting with validation (household, DT, PV) | Working; the ridge loses to baselines (reported) | `forecast_validation.json` |
| Site MILP, strategies A–E, rebound guard, safety bands, infeasibility explanation | Working | 12 optimisation tests |
| Recommendations with savings, confidence and alternatives | Working | Demo step 12; UI |
| Trigger engine (24) | Working | Hysteresis test; 11 firings on the demo day |
| Automation: eight steps, standing permissions, assisted mode, override, emergency stop, retries, fail-safe | Working (SIMULATED) | Automation tests; UI flow |
| Integrations: DLMS, OCPP, OpenADR encoders; inverter, BMS, Modbus mocks; weather file | MOCK / PROTOCOL ENCODER | `integrations.py` |
| Scenario engine (42) | Working; GRD-V NOT_COMPUTED | `showcase_scenarios.json` |
| Investments (seven options, NPV/IRR/payback, CFA, sensitivity, comfort) | Working | `showcase_investments.json` |
| DT-01 end-to-end demonstration (22 steps, failures) | Working, about 104 s | `demo_summary.json` |
| DISCOM and SLDC views, events with OpenADR preview, programme economics | Working (one DT) | UI flow |
| Persona UI: 6 personas, 21 views plus login and site registration, every button wired | Working | Playwright click-through: 0 page errors, 0 API errors ≥ 400 |
| Documentation: 25 docs + 5 audit docs + handover, 5 diagrams, 7 figures | Done | `docs/platform/` |
| Launch scripts | Done | `run_platform.bat`, `run_platform.sh` |

## Not done (and why)

| Item | Reason |
|---|---|
| Real device control, HIL adapter | Never permitted without device, authorisation and safety verification. None exist. |
| Real DISCOM / SLDC / OEM connection | Needs partners and agreements |
| Multi-DT feeder in the platform UI | Time; the feeder engine exists (Stage 4B) |
| Production scheduling (industry) | Time; reporting per tonne only |
| Overnight standing-permission windows | Data-model change, not done |
| SMS / WhatsApp / IVR notifications | Needs a provider; in-app records only |
| Production security (TLS, OIDC, MFA, rate limits, PII encryption) | Out of demonstrator scope |
| CEA emission factors v22 | v21 retained for consistency with the earlier stages |
| Two-tier network engine fix | Awaiting approval (production-engine change) |
| Push to GitHub | Not authorised |
