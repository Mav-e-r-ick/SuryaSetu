# SuryaSetu Home & Business — test report (19 Dec 2026)

Environment: the `SURYASETU_DATA_ROOT` Surya300 package, opened read-only. The checksum of
`S300-28-balanced/suryasetu.duckdb` is `fac23dc470bc2d05…`, unchanged.

| Suite | Command | Result |
|---|---|---|
| Full pytest (tests + experiments) | `python -m pytest -q tests experiments` | **967 passed, 5 skipped**; was 898 before this layer |
| Product engine (no dataset) | `tests/test_product_engine.py` | 42 passed |
| Product API (demo and new accounts) | `tests/test_product_api.py` | 27 passed |
| Product browser journeys | `node tools/product_journeys.js` | **57/57**; 0 page errors, 0 API errors |
| Finance journeys | `node tools/finance_journeys.js` | 32/32 |
| Competition journeys | `node tools/competition_journeys.js` | 40/40 |
| Redesign journeys | `node tools/redesign_journeys.js` | 91/91 |
| Surya300 journeys | `node tools/s300_journeys.js` | 46/46 |
| V3.2 journeys (legacy provider) | `SURYASETU_PROVIDER=legacy` + `node tools/v32_journeys.js` | ALL PASSED |

No existing test was changed, skipped or weakened.

## Coverage against the master prompt's test list
- **Equipment schema:** 47 types × 32 common fields.
- **Classes A–F; 15 states.**
- **Essential loads:**
  - Locked whatever their size.
  - A class F asset cannot be made flexible; the customer can lock any asset as essential.
- **EV:**
  - Departure energy is met exactly, within min/max power and the plug-in window.
  - An infeasible window keeps the usual charging and explains why.
  - Bidirectional use is rejected.
- **Water tank:** stays within minimum and capacity; the end level is at least the usual end level.
- **Thermal:**
  - AC under pre-cool only is never warmer than setpoint + 0.25 °C (or the usual trajectory) and is not switched off.
  - Invalid comfort bands are rejected.
- **Cold chain:** cold room stays within 1–4 °C.
- **Battery:** reserve, capacity and end state of charge hold, with no export.
- **EV group:** stays within the group limit; every session is served.
- **Appliances:** run once, inside the window and outside quiet hours. The geyser is never later than ready-by.
- **Multi-equipment:** six assets together respect the site limit, and the plan never costs more than usual.
- **Energy accounting:**
  - Shifted energy is not counted as saved.
  - Curtailment rebound is reported.
  - kW and kWh are kept distinct.
- **Uncertainty:** the stressed q90/q10 case is reported.
- **Site isolation and access:** 401, 403 and 404 cases; cross-account access is blocked in the API and the browser.
- **Consent:**
  - Recommendations need permission.
  - Withdrawing device-command permission cancels pending commands and is recorded in the history.
- **Commands:**
  - Without permission: Scheduled, nothing sent.
  - Full 11-step trace, simulated acknowledgement, never "observed".
  - Communication failure: retries, then Failed safely.
  - Emergency stop and pause lead to Manually overridden.
- **Workflow:**
  - Approve, modify (feasible hours only; others give 422), reject, undo, approve all safe (only safe items).
  - Acted-on items stay visible.
- **Data quality:**
  - CSV import counts missing intervals and never fills them.
  - A bad CSV gives 422.
  - Bills are labelled manual entry.
  - Demo data is SIMULATED; the smart meter is NOT CONNECTED.
- **Finance (product layer):**
  - Savings split shifted from avoided energy and estimated from verified savings.
  - The demand-charge share of each recommendation is flagged as conditional.
  - The metered bill is not available.
- **Assistant:** answers from the site plan and does not execute actions.
- **Reports:** four CSV exports and print-to-PDF; metrics with the primary metric "not available" until verified.
- **Screen sizes:** 1440, 1024 and 390 px with no horizontal scroll on the Home and Business screens. Phone navigation is at the bottom.

## Known gaps (not covered)
- No real device, meter or BMS integration test.
- The forecasts for uploaded data are statistical and have not been validated.
- No accessibility audit with a screen reader.
