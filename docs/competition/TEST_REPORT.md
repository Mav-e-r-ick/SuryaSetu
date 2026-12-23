# Competition-readiness test report (18 Dec 2026)

Environment:
- Linux workspace with Playwright Chromium.
- `SURYASETU_DATA_ROOT` set to the Surya300 package, opened read-only.

## Results

| Suite | Result |
|---|---|
| `pytest tests experiments` | **871 passed, 5 skipped** (773 s). Before this round: 857 passed, 5 skipped. |
| ↳ new `tests/test_s300_evaluator.py` | 14 passed (part of the 871) |
| `node tools/competition_journeys.js` (new) | **40 passed, 0 failed** |
| `node tools/redesign_journeys.js` | **91 passed, 0 failed** |
| `node tools/s300_journeys.js` | **46 passed, 0 failed** |
| `tools/v32_journeys.js`, legacy provider | **ALL PASSED** (24 checks) |
| Surya300 package checksum | unchanged (`fac23dc4…`, checked by test) |

No existing test was removed, skipped or weakened. After the full browser run, only CSS changed, and the competition journey was run again (40/40).

## What the new tests prove

**Live Simulation**
- The constraint scan never invents an overload.
- BANK-003 is selected with its 28 homes.
- Every recommendation carries why, effect, constraints, uncertainty and failure conditions.
- Nine staged approvals plus one rejection become **one** engine run with one new run ID, and five portals report that run.
- The bank's moved energy rises against the reference.
- Bad input returns 422. Non-planner roles get 403.

**Energy-flow ledger**
- Removed energy equals put-back energy for GRID-001, BANK-003 and FDR-001 (moved, not saved).
- The whole-period total equals the run's delivered kWh.

**Economics**
- The DISCOM is −₹45,711 per 28 days, with no IRR or payback shown.
- The DISCOM bridge sums to the net figure.
- The system annual net is the sum of the parties.
- The five-year NPV is recomputed independently.
- Values are ordered low < base < high.
- Network deferral is NOT SUPPORTED, with a value of 0.

**Original case**
- Read from `results/renewable_flexibility_experiment`: 45 kW, 9.4 months.
- The annual view is NOT COMPUTED.
- The 9.4-month break-even is not reached.
- Reconciliation step 4 is NEGATIVE.

**Sensitivity**
- Every cell is an engine run.
- The 100 % / 100 % cell is the reference run.
- System value rises with the delivering share.

**Red team**
- Communication loss gives zero delivery.
- No bank goes above 100 % in any case.
- The infeasible probe is reported as Infeasible.
- M&V is NOT HANDLED, and voltage/protection is NOT MODELLED.

**Security**
- Eight live probes in the browser, all enforced.
- The API test covers economics, constraints, flow and hero scoping.

**Width**
- Tablet (820 px): no horizontal scroll on the landing, Live Simulation, both economics pages and the red team.

## Known exclusions

The workspace has no internet access. The journeys therefore ignore blocked OpenStreetMap tiles and the Open-Meteo feed; the Integration Centre reports the feed as UNREACHABLE.

The security page's probes deliberately receive 403 responses. They are tagged `probe=1` and excluded from the "no failing API calls" check.
