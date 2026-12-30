# SuryaSetu documentation

Start with the repository [README](../README.md): what SuryaSetu does, how to run it and the headline results.
Then read the documents below in this order.

## For reviewers

| Document | What it answers |
|---|---|
| [`competition/CHALLENGE_03_EVIDENCE.md`](competition/CHALLENGE_03_EVIDENCE.md) | Challenge 03 in its own terms: outage minutes against a baseline, low-income homes, who owns and pays for the kit, payback per buyer, sustainability ledger |
| [`competition/GRID_AND_ECONOMICS_CHECKS.md`](competition/GRID_AND_ECONOMICS_CHECKS.md) | The checks on the weak points: voltage drop, phase imbalance, rebound, plan vs plant, baselines, reliability ranges, price risk, storage, losses, carbon |
| [`competition/IMPACT_AND_SUSTAINABILITY.md`](competition/IMPACT_AND_SUSTAINABILITY.md) | How comparable products measure impact; hourly marginal CO₂, water, reliability indices, what a pilot can detect |
| [`hackathon/README.md`](hackathon/README.md) | SuryaSetu Business on its own: demo script, what is real and what is simulated, 12-month backtests |
| [`ASSUMPTIONS_AND_LIMITATIONS.md`](ASSUMPTIONS_AND_LIMITATIONS.md) | Every assumption and limitation in one place |
| [`DATA_AND_PROVENANCE.md`](DATA_AND_PROVENANCE.md) | Datasets, licences, periods and evidence classes |
| [`SYNTHETIC_DATA_METHOD.md`](SYNTHETIC_DATA_METHOD.md) | How the synthetic town and DT #4417 are generated: every equation, and the 36 checks that prove the stored data follows them |

## Methods

| Document | Topic |
|---|---|
| [`platform/FORECASTING_METHODOLOGY.md`](platform/FORECASTING_METHODOLOGY.md) | P10 / P50 / P90 forecasts and how they are tested |
| [`platform/OPTIMISATION_METHODOLOGY.md`](platform/OPTIMISATION_METHODOLOGY.md) | The optimiser: comfort, process and network limits |
| [`finance/FINANCIAL_MODEL_METHODOLOGY.md`](finance/FINANCIAL_MODEL_METHODOLOGY.md) | The financial engine behind Economics |
| [`API_AND_ARCHITECTURE.md`](API_AND_ARCHITECTURE.md) | Endpoints and data flow |
| [`integration/STARTUP_GUIDE.md`](integration/STARTUP_GUIDE.md) | Start-up options in detail |
| [`deck/`](deck/) | SuryaSetu Grid modules: transformer year, neighbourhood, EV, battery, backfeed, DISCOM console, standards, household, ESP32 flashing |

## Engineering record

The remaining files record how each engine was built and validated. The test suite, the claims ledger
(`claims.py`, `RESULTS.md`) and the web app read several of them, so they are kept as they were written; dates
and run identifiers in them refer to that stage of the build.

| Files | Content |
|---|---|
| `STAGE*.md`, `IMPLEMENTATION_STATUS.md`, `RESULTS_AND_FINDINGS.md` | Stage reports: measurement and verification, strategies, feeders, forecasting, reliability, the city model and economics |
| `platform/`, `product/`, `redesign/`, `integration/`, `finance/`, `judge/` | Design and test reports of the platform, the product screens and the Surya300 integration |
| `screenshots/` | The screenshots used in the README and the submission |
| `product_screenshots/`, `fullsite_screenshots/`, `stage14_figures/`, `diagrams/` | Figures referenced by the reports above |
