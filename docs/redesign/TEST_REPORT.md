# Redesign test report (18 Dec 2026)

Environment: Linux workspace; Python 3; duckdb 2.0.1; Playwright Chromium; `SURYASETU_DATA_ROOT` points to the Surya300 package (read-only).

## Results (actual counts)

| Suite | Command | Result |
|---|---|---|
| Unit / integration | `pytest tests experiments` | **857 passed, 5 skipped** (938 s) |
| ↳ new | `tests/test_s300_experience.py` | 33 passed |
| Redesign browser journeys | `node tools/redesign_journeys.js` | **91 passed, 0 failed** |
| Surya300 journeys (updated) | `node tools/s300_journeys.js` | **46 passed, 0 failed** |
| Legacy V3.2 journeys | `SURYASETU_PROVIDER=legacy` + `node tools/v32_journeys.js` | **ALL PASSED** (24 checks) |
| Package integrity | sha256 of `S300-28-balanced/suryasetu.duckdb` | `fac23dc4…` = manifest (unchanged) |

Before this work the suite had 824 passed and 5 skipped. No existing pytest test was removed, skipped or weakened.

## Changes to `tools/s300_journeys.js` (documented)

The redesign moved some controls and routes, so the script now uses new selectors and routes. Its assertions are the same.

| Before | After |
|---|---|
| Household opt-out `#jo` | Home › Settings `#stO` (unticked means opted out) |
| Plant toggle `#ip` | Industry › Settings `#stP` |
| `customer/industrial` | `customer/industry` |
| `customer/tomorrow` | Home › Tomorrow's plan tab |
| `ops/sldc` | `sldc/system` |
| `customer/sites` | `ops/portfolio` |
| "Effect of the last change" box | System Impact panel showing the new run ID |

- The home label check now looks for "HISTORICAL REPLAY".
- The script waits for the System Impact panel, which loads after the page.

## Mandatory acceptance mapping

| # | Requirement | Evidence |
|---|---|---|
| 1 | Approval changes the scenario and gives a new run ID | `test_approve_changes_inputs_and_creates_new_run_id`; journey "approval executes a new run" |
| 2 | All views are consistent with the new run | `test_every_portal_reports_the_same_new_run`; journey runs the same check on 5 pages |
| 3 | Modify, reject, undo and infeasible behave correctly | 4 pytest tests and 4 journey checks |
| 4 | No false thermal or dispatch claims | Supply mix labelled ASSUMED, "Scenario, not dispatch" (test and journey) |
| 5 | Delivery is never physical or verified | Recommendation test; journey check on status text |
| 6 | Assistant uses only computed numbers | Parametrised test over 9 intents; unknown questions go to help |
| 7 | DISCOM flexibility stages, negative economics kept | `test_discom_flex_*`; journey shows −₹45,711 |
| 8 | SLDC aggregate only | Role tests; journey finds no SITE- or BANK- identifiers on the SLDC page |
| 9 | Integration statuses are honest | `test_integration_centre_statuses_are_honest`; journey check |
| 10 | Existing graphs, simulations, batch and Explorer still work | s300 journeys (Explorer drill-down, batch live and stored, stakeholders, evidence pages) |
| 11 | Legacy selector works | s300 and v32 journeys; redesign journey hides the new buttons |
| 12 | Surya300 is read-only with checksums intact | `test_package_checksum_unchanged`; read-only connection test |
| 13 | Missing data and failed calculations are handled | Existing missing-package test; invalid decision returns 422; invalid supply input returns 422 |
| 14 | Desktop and tablet widths | Journeys at 1440 px and 820 px; no horizontal page scroll on 7 pages |
| 15 | No dead buttons | Every facility tab is clicked; approve, modify, reject, undo, assistant, supply recalc, tour and reset are exercised |
| 16 | Guided demo runs end to end, with reset | All 12 steps; stored vs new run labelled; reset returns to the reference run |
| 17 | Role scoping | `test_role_scoping`, `test_consumer_cannot_decide_for_another_site` |
| 18 | Preferences | Deadline test; reset clears preferences |
| 19 | Reference run reproduces the stored package | `test_reference_run_still_reproduces_stored_data` |
| 20 | Full regression | Table above |

The redesign journey ignores network errors from blocked hosts (OpenStreetMap tiles, Open-Meteo) because the workspace has no internet. The Integration Centre reports the weather feed as UNREACHABLE.
