# Gap analysis: master brief vs the existing system

Status after this build: **CLOSED** means implemented and tested in this build. **PARTIAL** means implemented with a
stated limit. **OPEN** means not done. No item is marked closed without running code and a test or a demonstration
step.

| # | Brief requirement | Before | After | Where |
|---|---|---|---|---|
| 1 | Residential onboarding, asset registry, dashboard | none | CLOSED | `platform/app.py` `/api/sites`, `assets.py`, UI Overview/Equipment |
| 2 | Recommendations with reason, window, alternative, saving, confidence | engine plan only | CLOSED | `recommend.py` |
| 3 | Six control modes and standing approvals with boundaries | none | CLOSED (overnight windows not supported) | `automation.py` |
| 4 | Commercial building types, hospital as safety-constrained case | city sector models only | CLOSED | `assets.py` commercial templates, Sunrise Clinic persona |
| 5 | Demand charges | absent | CLOSED | `balance.settle_day`, tariffs UP-IL-COM/IND |
| 6 | Industrial production-aware view | none | PARTIAL (energy and cost per unit; no production scheduling) | Ganga Foods persona |
| 7 | Unified data model with quality flags | JSON files | CLOSED | `db.py` (26 tables), `quality.py` |
| 8 | Energy balance with net metering / net billing / gross metering | ToD energy only | CLOSED | `balance.py` |
| 9 | Integrations DLMS, inverter, BMS, OCPP, Modbus, OpenADR 2.0b, weather, CSV | encoders | CLOSED as MOCK / PROTOCOL ENCODER (no live link) | `integrations.py` |
| 10 | Forecasting with baselines, MAE/RMSE/MAPE/WAPE/bias, chronological splits, uncertainty | DT only | CLOSED | `forecasting.py`, `results/platform/forecast_validation.json` |
| 11 | Flexibility: theoretical vs controllable vs approved | partial | CLOSED | `flexibility.py`, demo funnel |
| 12 | Scenario engine 8 + 8 + 8 + 8 + 10 | 10 DT scenarios | CLOSED (42 scenarios; GRD-V NOT_COMPUTED, needs network data) | `scenarios.py` |
| 13 | MILP comparing strategies A–E, rebound penalty, hard vs soft, infeasibility explanation | DT optimiser | CLOSED | `scheduler.py` |
| 14 | Trigger engine: hysteresis, priority, permission, notification, fallback, audit | none | CLOSED (24 triggers) | `triggers.py` |
| 15 | Eight-step automation pipeline, emergency stop, override, simulation vs HIL | none | CLOSED (HIL refused unless explicitly enabled; no live adapter) | `automation.py` |
| 16 | DISCOM dashboard: hierarchy, transformer, forecast, events, financials | static site | CLOSED for one DT | UI DISCOM views |
| 17 | SLDC interface, informational only | none | CLOSED | `/api/sldc/report` |
| 18 | Consumer economics: bills, NPV, IRR, payback, sensitivity, affordability, seven options | DT economics | CLOSED | `economics.py`, `service.investments` |
| 19 | DISCOM low/base/high, no double counting | econ layer | CLOSED | `economics.discom_case` |
| 20 | Auth, RBAC, isolation, consent, audit, secrets, revocation | single token | CLOSED for the demonstrator (no external identity provider, no TLS termination) | `security.py` |
| 21 | Six personas, persona switcher, labelled demo, working buttons | none | CLOSED | `web/platform` |
| 22 | End-to-end demonstration, 1 DT, 150 modelled households, 22 steps + failures | partial | CLOSED | `demo.py` |
| 23 | Tests across all listed areas | engine only | CLOSED (36 platform tests) | `tests/test_platform.py` |
| 24 | 25 documentation files + diagrams | stage docs | CLOSED | `docs/platform/` |
| 25 | Real device control | none | OPEN by design: never attempted | — |
| 26 | Real utility / SLDC connection | none | OPEN: needs a utility partner | — |
| 27 | Multi-DT DISCOM operations in the platform UI | feeder engine exists | OPEN: the platform shows one DT; the feeder engine is not yet wired in | — |
