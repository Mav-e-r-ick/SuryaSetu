# SuryaSetu × Surya300: handover (18 December 2026)

**Result.**

- The product now opens on **Surya Nagar 300**: 300 hypothetical sites on one fictional network, from the Surya300 data foundation.
- Any site can be opened.
- The three guided journeys show solar, demand, uncertainty, flexible loads and money. They cover a home, a mall and the ammonia–urea facility.
- Any change (policy, stress case, plant participation, a site opting out, equipment unavailable, a day override, a financial assumption) becomes a new run. That run flows through bank, feeder, substation, DISCOM, SLDC and stakeholder accounts under one run ID.
- The earlier networks (Final city, V3.2 SS-A, the cement case) are unchanged and remain in the header's Network selector.

**Status.**

- Local only: not pushed and not deployed. `main` is untouched.
- Branch `platform/demonstrator`.
- Recovery tag `recovery/pre-surya300-2026-12-18`.

## Deliverables

| # | Deliverable | Where |
|---|---|---|
| 1 | Integration audit (committed before any code) | [`SURYA300_INTEGRATION_AUDIT.md`](SURYA300_INTEGRATION_AUDIT.md) |
| 2 | Architecture and component diagram | [`ARCHITECTURE.md`](ARCHITECTURE.md) |
| 3 | Data-provider implementation | `suryasetu/s300/provider.py`: read-only DuckDB, a cursor per thread, cached masters, `SURYASETU_DATA_ROOT`, SHA-256 manifest check, legacy/surya300 switch |
| 4 | Data-schema mapping | [`DATA_SCHEMA_MAPPING.md`](DATA_SCHEMA_MAPPING.md) |
| 5 | Updated application | `suryasetu/s300/*`, `suryasetu/v3/server.py` (mount), `web/v3/s300.js`, `web/v3/index.html` |
| 6 | All-site portfolio browser | Customer & Plan › All 300 sites |
| 7 | City & Grid Explorer on the Surya300 plane | Operations › City & Grid Explorer (substation › feeder › bank › site › plan, time slider, zoom/pan) |
| 8 | Home, mall and fertiliser journeys | Customer & Plan › Residential / Commercial / Industrial |
| 9 | Transformer virtual-battery dashboard | Operations › Transformer |
| 10 | DISCOM dashboard | Operations › DISCOM |
| 11 | SLDC dashboard | Operations › SLDC (and Renewable & Market › SLDC) |
| 12 | Financial analysis (seven accounts, transfers kept apart, assumption inspector) | Impact & Performance › Stakeholder accounts |
| 13 | Run Batch: stored and live kept separate, progress, failures, CSV report | Run Batch |
| 14 | Automated integration tests | `tests/test_s300_integration.py` (47 tests) |
| 15 | Browser walkthrough and screenshots | `tools/s300_journeys.js` (46 checks), [`screenshots/`](screenshots/) |
| 16 | Complete test report | [`SURYA300_TEST_REPORT.md`](SURYA300_TEST_REPORT.md) |
| 17 | Startup guide | [`STARTUP_GUIDE.md`](STARTUP_GUIDE.md), `run_surya300.bat` / `.sh` |
| 18 | Known limitations | [`KNOWN_LIMITATIONS.md`](KNOWN_LIMITATIONS.md) |
| 19 | Recovery and rollback | [`RECOVERY_AND_ROLLBACK.md`](RECOVERY_AND_ROLLBACK.md) |
| 20 | Final ZIP package | `SuryaSetu_Surya300_18Dec.zip` (code at the release commit, docs, screenshots, launchers; the Surya300 data stays in its own folder) |

## Findings that shaped the build

- **The repository was newer than the brief said.** HEAD was V3.2 (`fdfe56b`), not `30bb2e2`.
  - Baseline at that commit: **777 passed, 5 skipped, 0 failed** (753 + 5 skipped in `tests`, 24 in `experiments`).
- **The application reproduces the package exactly.**
  - The package's adapter is a 30-line read helper. Its documented method lives in `scripts/build.py` / `scripts/batch.py`.
  - I ported it to take every input from the database. With default inputs it reproduces the persisted run exactly: site series, node series, 909 economics rows, thermal proxy.
  - It also reproduces all **36 stored batch rows** (to about 1e-11).
  - So live runs in the app use the documented method, and stored results are never presented as live.
- **The DISCOM loss is computed, not copied.** −₹45,711.42 for 28 days in the base case:
  - avoided procurement ₹211,151 does not cover lost energy revenue ₹174,274;
  - lost demand revenue ₹54,373, incentives ₹22,056 and programme expenses ₹6,160 add to the shortfall;
  - break-even needs about ₹660,979 a year of additional value.
  - A test changes the incentive assumption and shows the figure moves.
- **Plant participation matters disproportionately.** Without it the same policy shifts 28,911 kWh instead of 44,111 kWh, and the grid peak benefit falls from 674.9 to 261.6 kW. Stored and live runs agree.
- **Dates are labelled.** March 2026 is shown as historical replay with its date. Future dates get a day-ahead scenario that says where its weather came from:
  - an Open-Meteo forecast when online;
  - otherwise a labelled scenario from the package's simulated cloud distribution.

## How to demonstrate (5 minutes)

1. **Operations › Overview:** 300 sites, run `S300R-reference`, the funnel, and the DISCOM net cash shown negative.
2. **City & Grid Explorer:** click SS-002, then FDR-003, then BANK-011, then SITE-281, then "Open this site's energy plan".
3. **Residential:** tick "Customer declines participation". A new run ID appears, with the propagation chain from bank to SLDC. Open Transformer, DISCOM and SLDC: they show the same run ID. Untick to return.
4. **Industrial:** see production, process circuits, packing schedule, inventory and dispatch compliance. Untick plant participation and the DISCOM net cash changes.
5. **Tomorrow's Energy Plan:** compare historical replay with the day-ahead scenario. The scenario shows the safety net and the conservative money.
6. **Run Batch:** the stored 3 × 6 comparison, then a live batch with a CSV report.
7. **Stakeholder accounts:** the seven accounts, the DISCOM bridge, and the assumption inspector.
8. **Verification & Evidence › Data source:** integrity check and engine reproduction proof.
