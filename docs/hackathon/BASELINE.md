# Hackathon real-proof build: baseline audit

Audit date: 23 Dec 2026. Read-only audit: no product code was changed. This file is the only new file.

## 1. Repository, branch and commit

The original `platform/demonstrator` history was built in a sandbox on top of `main` `7dfc77f` and **was never pushed**. GitHub (`Mav-e-r-ick/SuryaSetu`) has only `main`, at `be01964`. No bundle is on this machine. The branch was therefore reconstructed:

| Ref | Commit | What it is |
|---|---|---|
| `main` | `be01964` | GitHub `main`, untouched |
| `platform/demonstrator` | `f4f58d8` | A single commit on `7dfc77f` that reproduces the `39d29da` tree exactly, from `SuryaSetu_Product_19Dec.zip` (sha256 `6789f2a2319cb648…`, which matches the 19 Dec handover note) |
| tag `snapshot/39d29da` | `f4f58d8` | Marks the import |
| `hackathon/real-proof` | from `f4f58d8` | The work branch |

Other facts about the base:

- Repository folder: `C:\Users\mysti\Downloads\SuryaSetu_RealProof`.
- The import adds 498 files (+53,351 / −299 lines) against `main`. No file from `7dfc77f` is missing in the snapshot.
- The intermediate commits (V3.1 → V3.2 → Surya300 → redesign → competition → finance → product, ending `c78ab9a` → `39d29da`) are **not** individually present. `git show --stat 39d29da` cannot be run. The product layer's own file list is in `docs/product/COMPONENT_INVENTORY.md`.

Files that are local only (ignored by git):

- `surya300_path.txt`;
- `data/external/` (220 MB of public data, copied from the earlier snapshot).

Data boundary:

- The strategy package at `Desktop\SuryaSetu_Strategy\` does not exist, so it was not read.
- A file named `Downloads\SuryaSetu_Strategy_Architecture_and_Model_Book.md` exists. It was **not** opened, because it is not at the path the brief gives.
- No Odisha folder was opened, listed or read. The names appeared only in a top-level listing of `Downloads\` taken while looking for the repository.

## 2. Environment

- **Python: 3.14.6**, through `py -3`. Plain `python` is the Microsoft Store stub, and the run scripts expect 3.11 or 3.12.
- **Node 24.19** and playwright are present, so the browser journeys in `tools/*_journeys.js` can run.
- Installed: numpy 2.5, pandas 2.3, scipy 1.18 (its `milp` includes HiGHS), lightgbm 4.7, pvlib 0.16, pyarrow, matplotlib, scikit-learn, fastapi, uvicorn, httpx, duckdb, paho-mqtt, gurux-dlms and openleadr.
- Not installed, all pure-Python wheels with no C compiler needed:
  - `pymodbus` (WP7);
  - `ocpp` (WP7);
  - `hypothesis` (WP1 property tests; optional).
- Surya300: `C:\Users\mysti\Downloads\Energy Dataset\Suryasetu Master\02_DATA_FOUNDATION\Surya300`, read-only. The checksum test is `tests/test_s300_experience.py::test_package_checksum_unchanged` (expected `fac23dc4…`).

## 3. Test baseline

Command:

```
set PYTHONUTF8=1
set SURYASETU_DATA_ROOT=<surya300_path.txt>
py -3 -m pytest -q -rs tests experiments
```

Result on `hackathon/real-proof` at `f4f58d8`, Python 3.14.6, 23 Dec 2026: **967 passed, 5 skipped, 0 failed**, in 2,553 s (42 min 33 s).

- This is identical to the 19 Dec handover count (967 passed, 5 skipped), so Python 3.14 causes no failures.
- All 5 skips have the same cause, "Stage 4B cache not present (git-ignored)": one in `tests/test_asof.py:172` and four in `tests/test_city_adapter.py:32/47`.
- Warnings: 2,298 deprecation warnings, mostly the NumPy generic `timedelta` unit. None are errors.
- The Surya300 checksum test `test_package_checksum_unchanged` passed.
- Browser journeys (`tools/*_journeys.js`) were not run in this baseline. Node and playwright are available.

## 4. How the Business (mall) workspace gets its plan and numbers

### Data flow (since `39d29da`)

```
web/v3/product.js   SuryaSetu Business: Overview, Energy Performance, Tomorrow's Plan, Equipment & Flexibility,
                    Recommendations, Cost & Savings, Reports, Site Settings
   │   header X-SuryaSetu-Account: ACC-BIZ-DEMO  (SITE-281 mall, SITE-291 office, SITE-300 plant)
   ▼
suryasetu/product/api.py      /api/product/* (≈30 routes), mounted on suryasetu/v3/server.py
   ▼
suryasetu/product/service.py  screens: today, energy, plan, decide/approve-safe, execute, savings, reports, assistant
   ├── store.py      accounts, sites, consent (8 permissions), audit → var/product/accounts/*.json
   ├── catalogue.py  47 equipment types, classes A–F, 15 states
   ├── tariff.py     per-site tariff (flat / tod / slab / custom; fixed, demand kW|kVA, PF, export schemes)
   ├── planner.py    site MILP (HiGHS) — 96 × 15 min, one day
   └── commands.py   11-step command sequence, simulated transport, timeout/retry → "Failed safely"
   ▼
Surya300 package (SIMULATED replay; "today" = 2026-03-26, tomorrow = 2026-03-27)
```

The plant (`SITE-300`) still plans its packing line through `s300/engine.py`. The older Consumer Portal (`web/v3/portal.js` → `/api/s300/*`) is kept, and its commercial workspace still runs on the s300 greedy engine.

### What the numbers are

- **Optimiser.** `product/planner.plan` is a real MILP per site and day.
  - **Objective:** energy cost − export credit + a daily share of the demand charge + wear + small shift penalties + a rebound penalty.
  - **Peak:** a penalised constraint keeps the plan peak at or below the unmanaged peak.
  - **Site limit:** checked on **q90 demand − q10 solar**. This is already a partial demand guard.
  - **Solver:** MIP gap 0.2 %, 10 s time limit. A time-limited solve is labelled honestly.
  - **Infeasible days:** every asset keeps its usual schedule, with a note.
- **Mall assets.** Chiller with a first-order RC building model, pre-cool window and minimum load; AHU and lighting curtailment with recovery (rebound) energy; EV group; battery; tank pumps.
- **Tariff.** The demonstration sites use `store._package_tariff`: a ToD tariff built from the Surya300 package and labelled **"Package ToD tariff (ASSUMED)"**. No official tariff order is present anywhere in the repository. `product/tariff.bill` lacks:
  - **month-to-date** maximum demand (it bills the period's own peak, pro rata);
  - a contract-demand excess penalty;
  - **kVAh** energy billing (kVA is used only for demand, through a fixed PF);
  - electricity duty and taxes;
  - ToD windows finer than one hour.
- **Uncertainty.** The q10/q50/q90 values come from the Surya300 package. They are its uncalibrated bands (the older UI states ±22 % for demand and −40/+35 % for solar). No accuracy claim is made, and none should be, from synthetic data.
- **Savings.** Marginal attribution per asset: the bill with only that asset returned to its usual schedule, minus the plan bill. Each saving is split into an energy part and a demand part, and the demand part is flagged as conditional. Shifted and avoided energy are already kept apart. **Verified savings: not available** (there is no backtest or M&V on this path).
- **Approvals.** approve, approve all safe, modify, keep usual, undo, pause, emergency stop (`service.decide`). This is separate from `s300/recommend.py` and `platform/automation.py`.
- **Commands.** `ocpp` is a SANDBOX ENCODER; `sunspec` and `modbus` are MOCK ENCODERs; `bacnet`, `smart_plug`, `oem_api` and `ir` are DESIGN ONLY (they fail safely); `plc` is NOT PERMITTED. Transport is simulated, and acknowledgements are labelled SIMULATED.
- **Security.** The `X-SuryaSetu-Account` header gives demonstration scoping only (site isolation returns 403). It is not authentication. `platform/security.py` (PBKDF2 users, hashed tokens, roles) is not used.

## 5. Duplicates found (the brief says to route these through one implementation)

| Concern | Implementations | Proposal |
|---|---|---|
| Site optimiser | `product/planner.py` (MILP, used by Business, q90/q10 site check, mall assets); `platform/scheduler.py` (MILP, platform demo, strategies A–E, `diagnose`); `s300/engine.py` greedy (package reference, plant) | **Core = `product/planner.py`** (it is what Business runs). Port `diagnose` and strategy comparison from `platform/scheduler.py`. Keep `s300/engine.py` only for the stored-package reference run, as the brief says. |
| Bill / tariff | `product/tariff.py`; `platform/balance.settle_day` + `platform/config/tariffs.json`; `econ/tariffs.RetailTariff`; the price lambda in `s300/engine.py` | New `suryasetu/tariff/engine.py` subsumes `product/tariff.py` (customer-entered tariffs become one `TariffVersion` source, official orders another). `product/tariff.bill`, `balance.settle_day` and `econ/tariffs` delegate to it. The s300 lambda stays, for reproducibility only. |
| Approvals | `product/service.decide`; `s300/recommend.decide`; `platform/automation.py` | The Business path keeps `product/service` and gains standing permissions from `platform/automation.py`. |
| Commands / devices | `product/commands.py` (11 steps, adapters); `platform/automation.SimulatedDevice`; `s300/integrations.py` (catalogue) | WP7 adapters plug into `product/commands.ADAPTERS`, so modbus/bacnet/ocpp move from encoder or design-only to a live simulator. |
| Forecast | `forecast.py` (LightGBM quantile + CQR, transformer level); `backtest.py`; `platform/forecasting.py` (ridge + baselines) | `core/forecasting.py` is built from `forecast.py` + `asof.py`, with the 7-day baseline from `platform/forecasting.py`. |

## 6. Other modules the build reuses

- `experiments/stage13/plan.py`: a 10-check FEASIBLE / NO FEASIBLE PLAN status with diagnostic schedules. It becomes `core/plan_status.py`.
- `mv_design.py`: aligned-interval deltas, event-day verify, block bootstrap and holdout. `mv_policy.py`: only day-ahead-committed events are certifiable. Both are reused by `backtest/mv.py`.
- `econ/flows.py`, `ledgers.py`, `reconcile.py` and `emissions.py`. Emission factors: CEA v21, weighted 0.710 (OM 0.961, BM 0.512); diesel through `dg_tco2`.
- `platform/solar.py` (Erbs + Liu-Jordan + NOCT) and pvlib (already used in `s300/dayahead.py`).
- `ocpp.py`: SetChargingProfile payload builder only. `openadr.py`, `dlms.py` (MeterSim), `edge.py` (local-rule fallback after 30 min) and `firmware/relay_esp32/`.

## 7. Data

- **Surya300 malls `SITE-281`–`SITE-290`** (SYNTHETIC):
  - floor area 18,000–34,000 m²;
  - 2,600–4,800 occupants;
  - opening hours 09:00–11:00 by site;
  - the package's climate point is 20.3 °N, 85.8 °E.
- **`S300-365-balanced`**: 365 days × 300 sites at 15 min from 2026-03-02. Its own note says "Meter interval stress test only. Each fortnight resets weather residuals, storage and forecast history."
- **Public data (`data/external`)**:
  - CEEW household meters;
  - NASA POWER hourly weather for **Mathura 2019–20 and Bareilly 2020–21 only**;
  - IEX DAM/RTM/GDAM 2023 – Sep 2025;
  - Grid-India 15-min.

## 8. Findings that affect the plan

1. **Module name clash.** `suryasetu/backtest.py` exists and `run_prototype.py` imports it. WP5's package `suryasetu/backtest/` would shadow it. The old module moves to `suryasetu/backtest/feeder_forecast.py` and is re-exported.
2. **Route location.** The Business UI calls `/api/product/*`, not `/api/s300/*`. The new routes fit better as `/api/product/business/*` in `product/api.py`, with `run_id` and `provenance` on each response.
3. **Geography.** The tariff, weather and climate locations must match. Proposal: a MERC (Maharashtra) order, with NASA POWER weather for Mumbai 2025 added to the fetch. The mall is labelled "SYNTHETIC site modelled in Mumbai climate".
4. **Backtest load.** A 12-month real-weather backtest uses `sites/mall.py`, driven by NASA POWER and the Surya300 mall attributes. S300-365 is used only for the shape of the non-HVAC base load, never mixed into a real series.
5. **Python 3.14** is newer than the handover environment; see the test result in section 3.
6. **No official tariff order is present.** WP1 starts by downloading the order PDFs from the SERC or DISCOM sites. If that fails, I stop and ask.
