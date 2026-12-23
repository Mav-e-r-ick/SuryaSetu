# Surya300 integration: test report (18 December 2026)

Environment: Linux, Python 3.13, DuckDB 2.0.1, pvlib 0.16.1, Playwright Chromium. Surya300 package version 1.0, run `S300-28-balanced`. The manifest SHA-256 matched for 32 of 32 files.

## 1. Baseline before any change

Measured at recovery tag `recovery/pre-surya300-2026-12-18` (`fdfe56b`) in a separate worktree:

| Suite | Result |
|---|---|
| `pytest tests` | 753 passed, 5 skipped |
| `pytest experiments` | 24 passed |
| **Total** | **777 passed, 5 skipped, 0 failed** (equal to the recorded V3.2 result) |

## 2. Full regression after integration

`SURYASETU_DATA_ROOT=<Surya300> pytest tests experiments` gave **824 passed, 5 skipped, 0 failed** (13 min 48 s).

- That is the baseline 777 plus 47 new Surya300 integration tests.
- No test was removed, weakened or skipped to pass.
- The 5 skips are the same as the baseline: optional external data.

An early run surfaced a real rule: the existing test requiring explicit text encoding failed against two new files. The new code was fixed to pass `encoding="utf-8"`; the test was not changed.

After that run, two Surya300-only changes were made: clearer schedule-outcome text and a propagation chain that shows moved energy. The 47 Surya300 tests and both browser journeys were then re-run, and all passed.

## 3. Surya300 integration tests (`tests/test_s300_integration.py`, 47)

| Area | Tests | Result |
|---|---|---|
| **Data provider** | database path and read-only refusal of writes; version, manifest SHA-256, validation and checks; 300 sites (280/10/9/1); 112 PV installations (18,059.5 kWp); 806,400 intervals over 28 days (2–29 Mar); DuckDB equals Parquet; filtered 96-row day queries; stable IDs and provenance; clear error for a missing or incomplete package; relative `SURYASETU_DATA_ROOT` | all pass |
| **Engine equals stored** | site grid, coordinated and delivered series identical (difference 0); 909 economics rows (net difference < 1e-9); all **36 stored batch rows** reproduced (< 1e-6) with alerts and status equal | all pass |
| **Network** | site › bank › feeder › station › GRID-001 mapping from the package; coincident aggregation and losses equal `node_intervals`; grid = Σ sites + losses; capacity checks; coincident peak below the sum of bank peaks; loss factors equal the package; thermal proxy equals `thermal_screen` | all pass |
| **Solar and demand** | inverter clipping; import/export balance with storage and curtailment; IST interval start; replay labelled as replay; future date labelled as a scenario (offline weather path); a past date outside the period is rejected | all pass |
| **Industrial** | 1,224 t NH₃ and 2,160 t urea per day; NH₃, CO₂ and water balances; gas, steam and heat balance; only the 400 kW packing job moves, with critical circuits locked; buffers 0–1,000 t, closing at 500 t, dispatch met, equal to the stored `process_balance` | all pass |
| **Flexibility** | funnel order, never summed; delivered 44,111.1 kWh and scheduled 44,694.9 kWh; daily recovery equals deferral; virtual-battery metrics equal the stored `virtual_battery` view; a site opt-out propagates to bank, feeder, station and grid while an unrelated bank is unchanged; with the plant opted out, 28,911.1 kWh and 261.55 kW | all pass |
| **Financial** | DISCOM −₹45,711.42 reproduced, and its bridge reconciles; break-even ₹660,979.21; changing the incentive moves the result (not hard-coded); incentive and fee transfers balance (residual 0); aggregator ₹34,132 fees and ₹15,932 net; avoided procurement ₹211,151.32; negative NPV with undefined IRR and payback | all pass |
| **Batch** | stored results labelled STORED (18 rows); a live batch completes and its CSV is labelled LIVE; the standard case equals the stored one; the override case delivers 0; bad specifications rejected; annual set: 27 parts, 10,512,000 rows, labelled as a volume test only | all pass |
| **Application** | every view shares one run ID after a change; SLDC carries no site detail and no connectivity claim; portfolio of 300 with full network path and provenance; unknown IDs give 404 and bad inputs 422; legacy routes still served; the status endpoint never falls back to legacy (it returns 503 with the reason) | all pass |

The 7-day development build (`SURYASETU_S300_RUN=S300-7-balanced`) also reproduces its stored run exactly (shifted 10,501.5 kWh).

## 4. Browser acceptance

**Surya Nagar 300** (`tools/s300_journeys.js`): **46 passed, 0 failed.** Screenshots are in [`screenshots/`](screenshots/). The checks cover:

- Surya Nagar 300 is the default network, and the header shows package status and run ID.
- Explorer drill: SS-002 › FDR-003 › BANK-011 › SITE-281 › the site's energy plan.
- Home journey labelled as replay. A customer opt-out creates a new run with the propagation chain, and Transformer, Feeder, DISCOM, SLDC and Stakeholder accounts all show that run ID. Undoing the change restores the reference run.
- Mall journey.
- Fertiliser journey (production, protection). Disabling plant participation recalculates the chain, and DISCOM shows −₹53,311.
- Tomorrow in replay and day-ahead scenario modes (inverter, reserves, safety net).
- All-sites search and filter.
- Run Batch: stored label, live batch and CSV link.
- Stakeholder accounts: −₹45,711 and ₹6,60,979.
- Data page: reproduction is "identical".
- Eight further pages render.
- The network selector switches to the earlier network (with its navigation) and back.
- Phone width: no horizontal scroll.
- No page errors and no failing Surya300 API calls.

**Earlier V3.2 network** (`tools/v32_journeys.js`, server started with `SURYASETU_PROVIDER=legacy`): **ALL PASSED** (24 checks), including the household change updating DT-01, one run across DISCOM and SLDC, the guided proof, the cloud-cover twin, simulated never called verified, and phone width.

**Final and V2 servers:** `tools/fullsite_serve.py` (8095) serves `/` and `/api/datasets` with 200, and `suryasetu.platform.app` (8096) serves `/` and `/api/health` with 200.

## 5. Performance (this workspace, 2 vCPU)

| Operation | Time |
|---|---|
| Status | 0.17 s, then about 0.02 s cached |
| Manifest SHA-256 of 293 MB | about 1 s, in the background and cached |
| First live run (loads 8 arrays, about 52 MB) | 1.8 s |
| Further runs | 1.5–1.8 s each |
| Site or node day query | 0.02 s |
| Portfolio | 0.06 s |
| Live batch | about 1.5 s per combination (4 combinations in 5.8 s) |
| Annual set count (10.5 M rows, Parquet metadata) | 0.02 s |

The package is never loaded whole.

## 6. Not tested here

- `run_surya300.bat` could not be executed: this workspace has no Windows `cmd`. The `.sh` launcher and `python -m suryasetu.v3` were tested.
- Open-Meteo is blocked from this workspace, so the live-forecast path of the day-ahead scenario was not exercised; the offline scenario path was.
