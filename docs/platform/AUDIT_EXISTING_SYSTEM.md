# Audit of the existing SuryaSetu system (before the platform build)

Audit date: 17 Dec 2026. Branch audited: `platform/demonstrator`, created from `e40e0d3`. The baseline regression on the
unmodified tree was **613 passed, 5 skipped** in 550.8 s. The 5 skips need the git-ignored Stage 4B cache.

## 1. What the repository already was

SuryaSetu was a **research-grade transformer-flexibility engine** with a product website, a city-scale simulator and an
economics layer. It was not an operable product: it had no user accounts, no customer onboarding, no asset register, no
approvals, no automation pipeline and no database. Every result came from batch runs that wrote JSON into `results/`.

| Area | Existing modules | Maturity |
|---|---|---|
| Real data | `realdata.py`, `realdt.py` (84 CEEW smart meters: Mathura 38, Bareilly 46, 2020; NASA POWER weather; IEX DAM prices) | Solid, tested |
| Transformer twin | `twin.py` (Device / Home / DayInputs), `config.py` (TransformerCfg), `thermal.py` (IEC 60076-7 hot-spot and ageing) | Solid |
| Forecasting | `forecast.py` (DTForecaster, LightGBM quantile P10/P50/P90), `forecast4c.py`, `forecast4d.py` (as-of, experimental), `backtest.py` | Solid at DT level |
| Optimisation | `optimiser.py` (rolling-horizon DT optimiser), `simulate.py` (six control modes), `strategies.py` (four-way comparison), `feeder_opt.py` (multi-DT) | Solid, single-DT and feeder |
| Measurement and verification | `mv.py`, `mv_design.py`, `mv_policy.py`, `mv_heavy.py` | Solid, policy-approved |
| Scenarios | `scenario.py` + `scenarios/*.json` (10 DT scenarios), `feeders/*.json` (14 feeder cases) | Solid |
| City model | `city.py`, `city_adapter.py`, `city_opt.py`, `city_orch.py`, `sectors.py`, `grid_reliability.py`, `reliability_*.py` | Synthetic reference city |
| Customer choice | `customers.py`, `options.py`, `feasibility.py`, `consent.py`, `choice_sim.py` | Simulation of choices, not a user interface |
| Economics | `economics.py` (DT unit economics), `econ/*` (17 modules: appraisal, BESS, capacity, emissions with CEA v21, ledgers, reconciliation) | Solid |
| Protocols | `dlms.py` (DLMS/COSEM profile reading, simulated meter), `openadr.py` (2.0b messages), `ocpp.py` (1.6J profiles), `edge.py`, `lake.py`, `messages.py`, `fleet.py`, `gridfeeds.py` | Message encoders and simulators. No live connection. |
| API | `api.py` (FastAPI DER API for an ADMS/DERMS, read-mostly, one token) | Prototype |
| Web | `web/suryasetu` (product site), `web/fullsite` (full-site demonstrator), `dashboard/` (static builds), `deploy/huggingface` | Presentation, not operation |
| Firmware | `firmware/relay_esp32` (relay sketch, never deployed) | Concept |
| Tests | 40 test files, 538 test functions, 613 collected test cases | Good coverage of the engine |
| Docs | about 100 stage reports, the operating model and build handbook, submission and judge packs | Extensive |

## 2. Findings

1. **The engine is good and must be preserved.** `simulate.run_day` with modes `baseline`, `tariff`, `tariff_diverse`,
   `offline`, `static_guarded` and `suryasetu` already compares strategies on one physical day. The thermal model is
   standards-based, and the M&V policy has been approved. The platform reuses all of these unchanged.
2. **There is no product layer.** No persistence, no authentication and no role separation (`api.py` has one shared
   token). There is no customer data model, no tariff or settlement engine, and no per-site schedule for commercial or
   industrial assets.
3. **Residential only, at the device level.** Commercial and industrial sectors exist only as bounded operating models
   in the synthetic city (`sectors.py`). A building owner cannot register a site.
4. **Settlement is simplified.** Bills used ToD energy prices. Net metering, net billing and gross metering were not
   modelled separately, and fixed and demand charges were absent at site level.
5. **No automation safety chain.** `consent.py` models consent states for the city simulation. There was no recommendation
   → approval → permission → compatibility → execution → verification → audit chain, no emergency stop and no override
   path.
6. **Household forecast validation was missing.** The DT forecaster had been validated (Stage 4C). There was no
   per-household or per-site validation against naive baselines on chronological splits.
7. **Restricted data rules were already in force and are kept.** IEX 15-minute curves stay internal (hourly means are
   published). Household-level CEEW-derived arrays stay in git-ignored locations.

## 3. Constraints carried into the build

- The judge run `2bdbb2a7df23e367` and every stored result file stay unchanged. New outputs go to `results/platform/`.
- The original pitch deck is not touched.
- Production-engine changes need approval. The platform therefore wraps the engine; it does not edit it. The proposed
  two-tier network fix remains unapplied.
- Commits are local checkpoints under the owner's identity. Nothing is pushed.

## 4. Verdict

Keep the engine. Build a product layer around it: a data model, security, site-level scheduling for every segment,
automation safety, institutional views and a persona interface. Wire one vertical slice end to end:
residential → transformer → DISCOM. See `REUSE_MODIFY_BUILD_DECISIONS.md` for the decision on each component.
