# Surya300 integration audit

Date: 18 December 2026. This audit was written and committed before any integration code was changed.

## 0. What I inspected

| Item | Actual state found |
|---|---|
| Repository | `/home/claude/suryasetu_public`, branch `platform/demonstrator`, HEAD `fdfe56b` (V3.2), clean tree. The brief says the latest commit is `30bb2e2`, but two later commits exist: `b0f85a2` (V3.1) and `fdfe56b` (V3.2). `main` is at `7dfc77f` and untouched. Recovery tags: `recovery/pre-consolidation-2026-12-17` and `recovery/pre-v3.2-2026-12-17`. |
| Surya300 package | `…\02_DATA_FOUNDATION\Surya300` on the user's computer (876 MB including the 27-file annual set, the 7-day build and split copies of the database). For this work, the 28-day run, the scripts, the batch folders and the documents (≈293 MB) were copied read-only into the workspace. |
| DuckDB | `S300-28-balanced/suryasetu.duckdb`, 219,164,672 bytes, written by DuckDB 2.0.1 (older 1.x readers cannot open it). It has 26 tables and 15 views and a single `run_id`, `S300-28-balanced`. |
| Adapter | `scripts/adapter.py`, 30 lines: `Surya(path)` opens the database read-only, `.day(entity, date)` returns 96 rows (a `SITE-*` key joins `site_plan`, `day_ahead` and `flexibility`; a node key joins `node_intervals` and `forecast_totals`), `.sldc(date)` returns the GRID-001 view, and `.financial(party)` returns economics rows. It does no authorisation and keeps no thread-safety state, and its one connection is shared. |

## 1. Application architecture (what works and must be kept)

- **Entry points.** These are unchanged by this integration.

  | Launcher | Port | Starts |
  |---|---|---|
  | `run_v3.bat` / `python -m suryasetu.v3` | 8097 | The product |
  | `run_v2.bat` / `run_platform.bat` | 8096 | The platform |
  | `python tools/fullsite_serve.py` | 8095 | The Final full-site demonstrator |
  | `run_suryasetu.bat` | — | The website |

- **Backend.** One FastAPI app, `suryasetu/v3/server.py`, mounts three route sets:
  - the full-site routes (`suryasetu.experiments.fullsite.server`: city network, joint LP planner, impact, renewable and market, reliability, evidence);
  - the platform API (`suryasetu.platform.app`: customers, sites, recommendations, simulated automation, DISCOM/SLDC, MDMS adapter, SQLite `var/platform.db`);
  - the V3 layer `/api/v3/*`: library, facility cases, Tomorrow (`tomorrow.py`, Open-Meteo with a labelled reference-day fallback, pvlib), the facility batch engine (`batch.py`), the forecast benchmark, and the V3.1/V3.2 integrated run (`integrated.py` + `neighbourhood.py`, which store runs in `var/runs/`).
- **Frontend.** `web/v3` is a single page with hash routes `#area/page`.
  - `core.js` holds the routing, evidence labels and the `SS.NAV` table.
  - `v32.js` overrides Operations: Overview, City & Grid Explorer (Leaflet), Transformer, Feeder, DISCOM, SLDC.
  - `v3.js` provides the facility pages (Residential / Commercial / Industrial = cement case), `tomorrow.js` provides Tomorrow and Run Batch, and the other pages come from earlier stages.
  - The design system uses forest green `#126B4F` and solar orange `#E58A2B` on a light background.
- **Engines that exist today.**
  - Final city LP (`city_opt.py`), site MILP (`platform/scheduler.py`) and feeder optimisation.
  - IEC-style thermal (`thermal.py`, `integrated._thermal`) and stakeholder economics (`integrated._economics`, `econ/`).
  - Forecast benchmark (`v3/forecast_bench.py`) and the facility batch engine (`v3/batch.py`).
  - All of them run on the **legacy demonstration network** (84-meter Final city, SS-A/FDR-01..03/DT-01..03, mall HT, cement HT).
- **Tests.** There are 46 test modules. The last recorded result is 777 passed, 5 skipped. A fresh baseline is being taken for this audit (§9).

## 2. Data package architecture

- **Topology.**
  - Upstream chain: `DISCOM-001` › `GRID-001` (132 kV, 2×50 MVA, one firm). Below the grid point sit three stations:
    - `SS-001`: 33/11 kV, 800 kVA, residential.
    - `SS-002`: 33/11 kV, 31.5 MVA, malls and offices.
    - `SS-003`: 33 kV industrial switching point.
  - 11 feeders hang off the stations, with 24 banks below them:
    - `FDR-001/002` serve 10 shared residential banks (28 homes each).
    - `FDR-003…007` serve 10 dedicated mall banks.
    - `FDR-008…010` serve 3 office campus banks, with 3 offices each.
    - `FDR-011` at 33 kV serves `BANK-024`: the fertiliser incomer, 2×20 MVA with one standby.
  - `supply_points` adds the full upstream path: division `DIV-001`, circle `CIRCLE-001`, region "Aruna", city "Surya Nagar".
- **Sites.** There are 300: SITE-001…280 Home, 281…290 Mall, 291…299 Office, and 300 Fertiliser.
  - 112 PV installations, 18,059.5 kWp DC and 15,049.6 kW AC. All counts were checked in the database.
  - Approved (consent) sites: 218 homes, 9 malls, 5 offices and the plant.
- **Time.** Data runs at 15-minute IST interval start, from 2 to 29 March 2026: 2,688 intervals × 300 sites = 806,400 rows.
- **Fact tables.** `meter_intervals`, `day_ahead` (d10/d50/d90, pv10/50/90, reserves), `flexibility` (the funnel stages), `node_intervals` (39 nodes, coincident), `weather` (with forecast issue), `process_balance`, `plant_circuits` (Ammonia 4,233 kW, Urea 6,300 kW, Utility 800 kW, Packing 300–700 kW).
- **Summary tables.** `economics` (low/base/high × 300 sites + Aggregator, DISCOM, SLDC), `cash_flow`, `network`, `stress`, `line_review`, `maintenance`, `thermal_comparison`, `model_trials` (chronological selection/holdout), `performance`, `temporal_statistics`, `fallback_review`, `bills`, `plant_costs`, `plant_transformers`, `asset_register`.
- **Views.** `site_plan`, `customer_plan`, `sldc` (GRID-001 only, no site detail), `virtual_battery`, `forecast_totals`, `thermal_screen`, `operating_envelope`, `equipment_schedule`, `pv_design`, `work_orders`, `grid_metering`.
- **Batch folders.** `batch-all` and `batch-SITE-300` each hold 3 modes × 6 stress cases (standard, low_solar, high_cooling, battery_out, override, surplus). They are summaries produced offline by `scripts/batch.py`, with no interval traces.
- **Annual set.** `S300-365-balanced`: 27 Parquet parts with 10,512,000 meter rows. It resets at each batch boundary, so it is volume-test data only.
- **Provenance.** Every row is HYPOTHETICAL_IDENTITY, HYPOTHETICAL_RELATIONSHIP, SYNTHETIC, MODELLED, ASSUMED or SIMULATED. **No row is measured**, and `verified_kw` is always NULL.

## 3. Key reproducibility finding (decides the architecture)

I ported the package's own `schedule()`, `physical()` and `economics()` functions (from `scripts/build.py`). The port takes all of its parameters from the database tables (`site_master`, `pv_installations`, `equipment`, `flexibility`, `day_ahead` and `meter_intervals`); it does not import `build.py`, which needs pvlib and scikit-learn and draws module-level random numbers. On the stored inputs it reproduces the persisted balanced run **exactly**:

| Check | Result |
|---|---|
| Site coordinated kW | max abs difference 0.0 |
| Grid kW | max abs difference 0.0 |
| Shifted energy | 44,111.1 kWh |
| Economics, all 909 rows | max net difference 0.0 |
| DISCOM base net | **−₹45,711.42**, computed, not read from the table |

Loading the inputs takes ≈0.35 s and the whole 28-day, 300-site recomputation ≈0.25 s. The application can therefore run **live** scenarios with the documented Surya300 method, and it can prove equivalence to the stored run in a test. Stored results do not have to be presented as live.

## 4. Data-to-application mapping

| Application concept (V3.2) | Surya300 source | Note |
|---|---|---|
| Hierarchy SLDC›DISCOM›circle›division›substation›feeder›DT›site | `supply_points` + `network.parent_id` | The upstream receiving point is `GRID-001`. "SLDC" is a system view over GRID-001, not a node |
| Distribution transformer `DT-*` | `BANK-*` | Shared residential banks are the virtual-battery level |
| Site plan, forecast bands, reserves | `site_plan`, `day_ahead` | Power in kW, energy = kW × 0.25 h |
| Flexibility funnel (available › approved › scheduled › delivered › rebound) | `flexibility` (theoretical, technical, approved, selected, scheduled, delivered, rebound, uncommitted) | The stages must never be summed. Verified is NULL → shown as "not available" |
| Virtual battery | `virtual_battery` view + node funnel columns | Recovered energy ≠ discharge |
| Transformer thermal | `thermal_screen` / `thermal_comparison` (an assumed proxy) | Not the IEC model in V3.2; it is labelled as a proxy |
| DISCOM / SLDC economics | `economics` + `cash_flow` | Incentives and fees are transfers. SLDC 0.25 ₹/kWh is an illustrative valuation that may overlap avoided procurement |
| Industrial plant (was cement) | `SITE-300`, `process_balance`, `plant_circuits`, `plant_transformers`, `plant_costs`, `equipment` | Only the 400 kW, 2-hour packing job is eligible. Critical loads are locked |
| Tomorrow's Energy Plan | `day_ahead` (historical replay); a day-ahead scenario built from site history + configured PV | March 2026 is historical and is never called "tomorrow" |
| Forecast benchmark | `model_trials`, `performance` | Home band coverage is 54%, PV bands are assumed and plant zero error is mechanical |
| Run Batch | `batch-*` (stored) and the live engine (new runs) | The two are labelled separately |

## 5. Compatibility, missing fields and conflicts

- **Schema conflicts.** The two models use different identifier schemes (`SITE-001`/`BANK-001` against `DT-01`/`MALL-TX`/`CEM-TX`), different node levels and different units of runs (one 28-day run against V3.2's single-day runs). No table or ID is shared, so a separate provider is needed and no legacy table should be rewritten.
- **Missing in Surya300.**
  - Network: no feeder geometry or line routes (only `route_km` and local x/y km) and no fault level or impedance.
  - Customer side: no measured data, no actual consent records and no device-level submetering for homes.
  - Forecasting: no live weather.
  - Industrial: no inverter capacity per site beyond `ac_kw`; office detailed operating models are outside scope by design.
- **Missing in the app for Surya300.**
  - Data access: a DuckDB provider, a data-root setting and a data-status endpoint.
  - Browsing: a 300-site portfolio and a local-plane map (CRS.Simple, not geographic tiles).
  - Industrial: an ammonia–urea dashboard.
  - Analysis: S300 live scenarios, S300 batch and S300 stakeholder accounts.
- **Industrial direction.** The cement case (`cases.py` CEM, `CEM-TX`) stays in the code for regression and on the legacy network. It leaves the active Surya300 journey, and Industrial now shows SITE-300.
- **Dependency.** The app needs `duckdb>=2.0.1` (file format), which is not in `requirements.txt` today. `numpy-financial` is not needed, because IRR and NPV can be computed with numpy and that is checked against the stored values.
- **Dates.** The current date (18 Dec 2026) is outside 2–29 March 2026. Replay must state its date, and a day-ahead scenario for a real future date must say "scenario, not a field-validated forecast".

## 6. Performance risks

- **Memory.** A live run needs 8 arrays of 806,400 doubles (≈52 MB). They are loaded lazily on the first run, not at startup, and released with the cache. The total package (595–876 MB) is never loaded.
- **Queries.**
  - Interval reads select only the needed columns and filter by `site_id`/`node_id` and `ts` range (a date filter on `ts`, so DuckDB zone maps prune).
  - Masters (site, network, PV, equipment) are cached per run id.
  - The annual Parquet set is only scanned by an opt-in performance test using file pruning.
- **Concurrency.** There is one read-only connection, with a `cursor()` per thread, because DuckDB cursors are safe across threads. Run computation is serialised by a lock (the V3.2 pattern), and runs are cached by parameter hash.
- **Windows.** A read-only open of a file in Downloads is fine. Hashing the 219 MB database for manifest verification takes ≈1 s; it is done once in the background and cached by size and mtime.

## 7. Recommended integration architecture

```
SURYASETU_DATA_ROOT ─► suryasetu/s300/provider.py  (Surya300Provider, read-only DuckDB, thread cursors, cached masters,
                                                   manifest + validation status; LegacyProvider describes V3.2 network)
                       suryasetu/s300/engine.py    (port of the package's documented method: schedule, storage,
                                                   coincident network aggregation with losses, plant process balance,
                                                   stakeholder economics; scenario = mode, stress, plant participation,
                                                   site opt-outs / unavailability; identical to stored run by test)
                       suryasetu/s300/runs.py      (run identity = hash of inputs; one run feeds site→bank→feeder→
                                                   station→DISCOM→SLDC; active run; stored-vs-live labelling)
                       suryasetu/s300/dayahead.py  (historical replay | day-ahead scenario for a future date)
                       suryasetu/s300/batch.py     (stored comparisons + live background batch with progress/report)
                       suryasetu/s300/api.py       (/api/s300/* routes mounted on the V3 server)
web/v3/s300.js        (navigation per brief; S300 pages; legacy pages kept behind the "Network" selector)
```

- **Switch.**
  - `SURYASETU_PROVIDER=surya300|legacy` sets the default network in the UI selector. The default becomes `surya300` once the acceptance tests pass.
  - The legacy network stays fully selectable, and no legacy file or database is altered.
  - If Surya300 is missing or incomplete, the status endpoint and header chip say so. The S300 pages show the error and **never** fall back to legacy numbers.
- **Engine positioning.** Discrete greedy site scheduling with network checks after aggregation, as the package documents. It is not a global optimum. The path to network-aware optimisation is to feed the bank and feeder headroom from the aggregation back as constraints (§10 of the handover).

## 8. Regression protection

1. Tag `recovery/pre-surya300-2026-12-18` at `fdfe56b`, and keep a separate git bundle with all branches outside the working tree.
2. Record a full pytest baseline before any change, and re-run the full suite after each stage. No test is removed or weakened.
3. Use new code paths only (`suryasetu/s300`, `web/v3/s300.js`, new tests). Existing modules are touched only for mounting routes, navigation and the requirements file.
4. Equivalence tests: the engine reproduces the stored balanced run (site, node and economics), and the 36 stored batch rows within numerical tolerance.
5. Browser journeys: the existing V3.2 journey script still passes on the legacy network, and a new S300 journey script runs alongside it.

## 9. Baseline

The full baseline test result is recorded in `docs/integration/SURYA300_TEST_REPORT.md` before code changes are made (Stage 2).
