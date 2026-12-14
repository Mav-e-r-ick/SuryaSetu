# API and architecture

This document describes the software as it is: the frontend, the backend, the optimisation core, the endpoints and the
data flow. Component-level history is in `docs/PRODUCT_WEBSITE.md`, `docs/FULL_SITE_DEMONSTRATOR.md` and
`docs/STAGE11_SYSTEM_ARCHITECTURE.md`.

## 1. Components

```
Browser (web/suryasetu/*.js, no build step; Chart.js served locally)
   │  fetch JSON over HTTP, 127.0.0.1 only
   ▼
FastAPI server  suryasetu/experiments/fullsite/server.py      launched by tools/fullsite_serve.py
   │
   ├── engine.py          configuration validation, run hashing, run(), public() output, customer decisions
   │     ├── stage11e/cityopt.py      joint LP, standard mode (reviewed; unchanged)
   │     ├── stage13/feasible.py      feasibility-first subclass
   │     ├── stage13/plan.py          10-check plan status and diagnostic
   │     └── stage11e/network.py      topology, limits, flows, tie transfer
   ├── studio.py          city layout, asset detail, market and reliability views
   ├── impact.py          energy, network, economic, customer, carbon views
   ├── pitch.py           original deck figures and reconciliation
   ├── replay4417.py      read-only adapter for the recorded DT #4417 run
   ├── remarket/          ledger (procurement, absorption, non-delivery), flexbess, adoption, sources
   └── stage13/household.py   modelled customer view, recommendation, reward
   │
   ▼
Data: data/external/ (CEEW meters, NASA weather, IEX prices, Grid-India mix; git-ignored)
      cities/, feeders/ (synthetic network)      results/p_demo.json (recorded replay)
      results/full_site_demo/runs/<run_id>/ (per-run output; git-ignored)
```

The LP is solved with SciPy's HiGHS interface (`suryasetu/optimiser.py`, `feeder_opt._solve`).

## 2. Run identity and data flow

1. The browser builds a configuration: preset, participation by segment, device toggles, price basis, objective, mode,
   energy allowance and customer decisions.
2. `POST /api/run` validates it (HTTP 422 on invalid input) and hashes it. The hash is the **run ID**. An identical
   configuration always gives the same run ID and the cached result.
3. The engine builds the inputs, solves, checks the plan (feasibility-first mode) and assembles the public output:
   - energy, network, economics, PV and BESS;
   - customer segments;
   - reconciliation identities;
   - field alerts;
   - backend stage timings.
4. The result is stored under `results/full_site_demo/runs/<run_id>/` and becomes the **active run** in the browser.
5. Every page requests its view with `?run=<run_id>`, so all pages show the same scenario. Page caches are keyed by run
   ID, so a stale result is never shown for a new run.

The recorded DT #4417 replay is a separate dataset (`/api/dt4417`). It is read-only and never mixed with full-site runs.

## 3. Endpoints

| Method | Path | Returns |
|---|---|---|
| GET | `/` | Product website (`/legacy` keeps the earlier five-step page) |
| GET | `/api/datasets` | The two datasets and the public-safe flag |
| GET | `/api/dt4417` | Recorded DT #4417 replay (household series withheld in public-safe mode) |
| GET | `/api/registry`, `/api/presets` | Full-site registry, presets, objectives, price bases |
| POST | `/api/run` | Full result for one configuration |
| POST | `/api/strategies` | Flexibility alone, BESS alone and both, each a separate joint LP |
| GET | `/api/runs`, `/api/runs/{id}`, `/api/runs/{id}/download/{kind}` | Stored runs; JSON, interval CSV, summary CSV or report |
| GET | `/api/compare`, `/api/compare.csv` | Side-by-side run summaries |
| GET | `/api/evidence`, `/api/limitations`, `/api/protocols` | Evidence manifest, limitations, integration status |
| GET | `/api/impact?dataset=&run=` | Impact & performance view for one dataset |
| GET | `/api/pitch?run=` | Original deck figures, reconciliation and the three separate layers |
| GET | `/api/city/layout`, `/api/asset/{id}?run=` | Schematic network and asset detail |
| GET | `/api/market?run=`, `/api/reliability?run=` | Market & financial value; grid reliability and restoration |
| GET | `/api/explain?run=&q=`, `/api/formulation` | Plain-language explanations; LP formulation |
| GET | `/api/re/national` | National context, source register, readiness matrix, market rules |
| GET | `/api/re/absorption?run=` | Renewable absorption ledger |
| GET | `/api/re/procurement?run=` | DAM / G-DAM / RTM position and benefit |
| GET | `/api/re/risk?run=` | Eleven non-delivery scenarios with network re-checks |
| POST | `/api/re/flexbess` | Reference, flexibility only, BESS only, both, on an identical basis |
| GET | `/api/re/adoption?run=&scen=` | Incentive budget, funnel, adoption content |
| GET | `/api/stage13/diagnostic` | Stored feasibility diagnostic |
| GET | `/api/stage13/demo` | Stage 13 demonstration configuration and the modelled household |
| GET | `/api/household?run=&scen=` | Customer-app view: equipment, recommendation, decisions, reward |
| GET | `/api/discom?run=&scen=` | DISCOM view: demand, participation, flexibility, procurement, headroom, backup |

Portfolio and incentive parameters are passed as query parameters. Values out of range return HTTP 422.

## 4. Earlier interfaces kept in the repository

| Interface | File | Status |
|---|---|---|
| DER API for the DT #4417 prototype (FastAPI, OpenAPI in `results/openapi.json`) | `suryasetu/api.py` | Prototype; demonstration calls in `tools/api_demo.py` |
| OpenADR 2.0b VTN–VEN exchange | `tools/openadr_live.py` | Local message exchange; no utility endpoint |
| OCPP 1.6J smart-charging profiles | `suryasetu/ocpp.py` | Profiles generated; no charger connected |
| ESP32 relay firmware (MQTT, optional TLS, RTC) | `firmware/relay_esp32/` | Host-compiled against stubs; not flashed or bench-tested |
| Offline console | `dashboard/build.py` → `dashboard/index.html` (git-ignored) | Earlier console |

## 5. Security and privacy in the website

- The server binds to 127.0.0.1 by default. Nothing is sent to an external service.
- `--public-safe` withholds the one recorded household's series and bill (DT #4417 "Meena").
- Full-site household views show modelled appliances only. Whole-home series and bills are withheld.
- IEX price curves are not plotted at 15-minute resolution on public views.
- No credentials or keys are needed or stored.

## 6. Tests

`python -m pytest -q tests` runs the full suite. Browser tests use the pre-installed Chromium through Playwright and
start their own server.

| Area | Test files |
|---|---|
| Stage 13 | `tests/test_stage13.py` |
| Renewable and market | `tests/test_remarket.py`, `tests/test_rf_experiment.py` |
| Product website | `tests/test_product_site.py`, `tests/test_studio_site.py`, `tests/test_impact_site.py` |
| Stage 14 | `tests/test_stage14.py` |
