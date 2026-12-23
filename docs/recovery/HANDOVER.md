# SuryaSetu Final + V2 + V3: recovery and consolidation handover

## What was broken and why
See [INITIAL_AUDIT.md](INITIAL_AUDIT.md). In short: (1) the public data is not inside the ZIPs and nothing downloaded it on Windows; Final only works where `fetch_data.sh` has run (Codespaces). (2) Text files were read and written with the Windows default code page. (3) Python was not installed. (4) V3 refused to start without the network data. There was no "Run Batch" feature in the code: the failing batch was the `.bat` launcher.

## What was repaired
| Area | Repair | Evidence |
|---|---|---|
| Windows start-up | `run_v3.bat`, `run_v2.bat`, `run_platform.bat`: find Python (py launcher), explain installation, UTF-8 mode, pip retries, download data with `data\fetch_data.ps1` on first run | `test_launchers_fetch_data_and_force_utf8` |
| Encoding | explicit UTF-8 on all text I/O | `test_no_text_io_without_explicit_encoding`, `test_server_routes_work_with_a_non_utf8_locale` |
| Missing data | V3 starts, clear 503 + limited UI mode, facility weather fallback | `test_missing_public_data_gives_a_clear_503`; clean-checkout start test |
| Final | untouched on `main`; its backend is also served inside V3 | started from a `main` worktree with data: `/`, `/api/datasets`, `/api/registry`, `/api/run` all 200 |

## Startup
| Version | Windows | Linux / macOS | URL |
|---|---|---|---|
| V3 (consolidated product) | double-click `run_v3.bat` | `python -m suryasetu.v3` | http://127.0.0.1:8097 |
| V2 platform | double-click `run_v2.bat` | `python -m suryasetu.platform.app` | http://127.0.0.1:8096 (Demo Studio `/demo-studio`) |
| Final (reference) | from `main`: `python tools/fullsite_serve.py` after the data download | same | http://127.0.0.1:8095 |
Data: first run of a launcher downloads ~380 MB from four pinned public GitHub repositories (CEEW meters + NASA POWER weather, IEX prices ×2, Grid-India). Without it, V3 still runs Tomorrow's Energy Plan, facility models and Run batch.

## Tomorrow's Energy Plan (Customer & Plan → first page)
Three sites from one interface: residential home (3 kWp / 3 kW), shopping mall (500 kWp / 450 kW, chillers, AHUs, EV), cement grinding unit (1.5 MWp / 1.25 MW, 3 MW finish mill, 4,000 t silo, 1,600 t/day despatch).
- **Weather**: Open-Meteo forecast for tomorrow when online (provider, retrieval time recorded, cached in `var/weather_cache`); otherwise the reference day (NASA POWER, 19 Jun 2020), always labelled historical.
- **Solar**: pvlib (solar position, Erbs, Hay-Davies POA, Faiman cell temperature, PVWatts DC with temperature coefficient, losses, PVWatts inverter with clipping), 15-min; q10/q50/q90 from day-ahead persistence errors of 2020 Mathura PV (calibrated; conservative for an NWP forecast). Not calibrated against inverter output: labelled MODELLED.
- **Demand**: q10/q50/q90; household bands calibrated on 84 real meters (daily energy vs previous-7-day mean, March–June 2020, outage days excluded); mall ±8 % and cement ±3 % ASSUMED and labelled.
- **Risk modes**: cost-optimised (q50/q50), balanced (midpoints), conservative (q10 solar, q90 demand). Each plan is evaluated on the central and the stress day; the fallback re-optimises on the stress day.
- **Reserves** reported separately: solar uncertainty, demand uncertainty, uncommitted flexible load, battery, grid-import headroom.
- **Scenario studio**: solar, cloud cover (Kasten–Czeplak), temperature, demand, occupancy (mall), equipment unavailable, scenario battery, EV arrival/departure/energy (home), production target, dispatch deadline, mill maintenance (cement). Every change re-runs the optimiser; the page shows original vs revised plan.
- **Cement**: silo inventory, grinding windows, production compliance; an impossible target returns "no feasible plan" with the reason, never a partial schedule.

## Run batch (Simulation Studio → Run batch)
Sites × scenarios (normal, low solar −40 %, cloud 80 %, demand +20 %, +3 °C, main equipment unavailable, cement target 2,600 t, dispatch 18:00) × risk modes, reference or forecast weather. Background worker thread; job files in `var/batches/`; deterministic batch id (duplicate submissions return the running batch); per-scenario QUEUED/RUNNING/COMPLETED/FAILED/CANCELLED and batch QUEUED/RUNNING/COMPLETED/PARTIALLY_COMPLETED/FAILED/CANCELLED; a scenario is COMPLETED only if feasible and validated (energy balance, contract demand, essential loads untouched, production compliance, finite numbers); successful results kept when others fail; retry re-runs only failures; cancel stops between scenarios; Markdown report download; a server restart marks unfinished scenarios as interrupted rather than lost.

## Validated calculations (tests)
Solar energy and units (kW × 0.25 h), clipping, cloud response, night zero; demand band ordering and essential + flexible = total; reserves separate; energy balance; contract demand on central and stress days; comfort (home, mall) no worse than unmanaged; cement silo bounds, production ≥ despatch, maintenance window, infeasible target; EV departure and delivered energy; unavailable equipment; invalid inputs; reproducibility; batch partial failure, retry, duplicate, persistence, report, cancel, API.

## Test results (actual, this working copy)
Full suite `pytest tests experiments` **736 passed, 5 skipped, 0 failed** (10 min 41 s; V3 handover had 715, +21 recovery tests), and, after the last two commits, the four V2/V3 test files again: **99 passed**. UI end-to-end (`tools/v3_final_journeys.js`): three journeys with scenario changes and a 10-scenario batch (9 completed, 1 deliberately infeasible), no page errors, no API errors, 400 px phone width.

## Remaining material limitations
- Live weather was not exercised from this build environment (outbound access to Open-Meteo is blocked here); the parser is tested on a fixture and the app falls back to the labelled reference day.
- The three sites are modelled; no metered site, inverter data or plant data exists. Mall and cement demand bands are assumptions.
- `fetch_data.ps1` could not be executed here (no PowerShell, GitHub archive downloads blocked); it mirrors `fetch_data.sh` with the same pinned commits. If Windows reports a path that is too long, move the folder to `C:\SuryaSetu`.
- Batch scenarios cannot be interrupted mid-solve (a solve takes 0.1–15 s); cancellation acts between scenarios.
- Not researched further in this round: CII and NCCBM cement benchmarks, Indian mall interval data, EV charging patterns.
- Nothing pushed, published or deployed.
