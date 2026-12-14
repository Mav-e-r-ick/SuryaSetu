# Data provenance (as of Stage 4C)

This file is the single list of inputs, their evidence labels, and the derived data that must not be published. Labels follow handbook section 11:
- REAL — HISTORICAL;
- REFERENCE MODEL;
- SYNTHETIC / SIMULATED;
- MODELLED / ESTIMATED;
- ASSUMPTION;
- FIELD-VALIDATED (none so far).

## Source data

| Input | Label | Source | Notes / restrictions |
|---|---|---|---|
| Household 15-min load, 84 meters | REAL — HISTORICAL | CEEW smart-meter data, Mathura and Bareilly, 2020 | Licence **unverified**. Raw and derived per-home data are never committed (`data/external`, `results/lake`, cache dirs). Homes beyond 84 reuse a meter on an earlier day, so they are not independent households |
| Dead meter-days (< 0.2 kWh) | REAL, imputed | same meter, nearest **earlier** live day within 14 days; **otherwise the nearest later live day** | 32 % of meter-days are dead or imputed; **2.99 % are replaced from a later day**. The README says "nearest earlier live day", which omits the later-day fallback; flagged in Stage 4C, README not edited without approval |
| AC and pump/geyser components | REAL-derived | CEEW decomposition | — |
| Weather (temperature, GHI), 2020 | REAL — HISTORICAL | NASA POWER | — |
| Exchange prices | REAL — HISTORICAL | IEX DAM 2023 – Sep 2025 (+ May 2026 snapshot), joined to 2020 loads | Raw README: "Internal POC – Not for public distribution" |
| Transformer DT #4417 profile | REAL — HISTORICAL | `results/dt4417_profiles.csv` | Never committed |
| Feeder topology, ratings, branch capacities | SYNTHETIC / REFERENCE MODEL | `feeders/*.json`, `tools/feeder_catalogue.py` | Not a utility feeder |
| Rooftop PV | MODELLED | `derate × kWp × GHI` | — |
| EV sessions | SIMULATED | seeded generator (`realdt`) | No real EV behaviour; no EV forecast is validated |
| Power factor 0.8, lossless aggregation | ASSUMPTION (A18, A19) | handbook | kVA = kW / 0.8 |

## Stage 4C additions

| Item | Label | Detail |
|---|---|---|
| Day-ahead weather forecast | ASSUMPTION W1 (SYNTHETIC error on REAL weather) | temperature + N(0, 1.0 °C) daily + N(0, 0.5 °C) per block; GHI × (1 + N(0, 15 %)) daily, clipped. Seed `[4242, day]`. Used because no archived NWP forecast exists offline and no external API is approved |
| PV forecast | MODELLED | `derate × kWp × forecast GHI`; PV forecast skill reflects only the assumed GHI error |
| Forecast datasets and forecasts | derived from CEEW | `results/forecast4c_cache/` (git-ignored) |
| Forecast and operational metrics | SYNTHETIC / SIMULATED | `results/forecast4c/*.json` (aggregates only, committed) |
| Planner temperature | changed for Stage 4C runs only | the day-ahead forecast replaces the realised temperature used in Stages 2–4B; Stage 4B results are not altered |

## Never commit, zip or publish

`data/external/`, `results/lake/`, `results/dt4417_profiles.csv`, `dashboard/index.html`, and the cache directories:
- `results/mv_cache/`
- `results/scenario_cache/`
- `results/mv_heavy_cache/`
- `results/feeder_cache/`
- `results/feeder_opt_cache/`
- `results/fallback_exp_cache/`
- `results/forecast4c_cache/`
