# Reuse / modify / build decisions

Classes: **KEEP** (reused unchanged), **MODIFY** (changed), **EXTEND** (wrapped or built on), **BUILD** (new),
**SEPARATE** (kept apart from the platform on purpose), **DEPRECATE** (not to be used for new work).

No production-engine file was modified. Every change lives in the new package `suryasetu/platform/`, in
`web/platform/` and in `tests/test_platform.py`. The only existing files touched are `.gitignore` (adds `var/`) and the
experiment's own isolation test.

| Component | Decision | Reason |
|---|---|---|
| `realdata.py`, `realdt.py` | KEEP | Real-data loaders and the 84-meter DT. The demo loads them unchanged. |
| `scenario.py` (`original_dt4417`) | EXTEND | Loaded, then set to 150 homes on a 160 kVA DT for DT-01. The scenario file is unchanged. |
| `twin.py`, `simulate.py` | KEEP | The demo runs `run_day` for strategies A (baseline), B (tariff), C (offline), D (static_guarded) and E (suryasetu). |
| `forecast.py` DTForecaster | KEEP | DT forecast P10/P50/P90 in the demo. |
| `thermal.py` | KEEP | Hot-spot and loss of life in `aggregation.transformer_view`. |
| `mv.py`, `mv_policy.py` | KEEP | `mv.verify` gives the demo's verified results. |
| `dlms.py`, `openadr.py`, `ocpp.py` | EXTEND | Wrapped by the adapters in `platform/integrations.py`. |
| `econ/*` emission factors | KEEP | CEA v21 factors read from `data/catalogue/ECONOMIC_PARAMETERS.csv`. |
| `gridfeeds.intensity_for` | KEEP | Time-varying emission estimate. |
| `consent.py` (city choice model) | SEPARATE | Models consent in simulation. Platform consent is purpose-based and stored in the database (`security.py`). |
| `optimiser.py` | SEPARATE | DT-level rolling optimiser for households. Site-level C&I scheduling needed a new MILP (`platform/scheduler.py`). |
| `feeder.py`, `feeder_opt.py` | KEEP, not yet wired | Multi-DT coordination exists and is tested. Wiring it into the platform UI is a remaining task. |
| City modules (`city*`, `sectors`, `grid_reliability`, `choice_sim`) | SEPARATE | Synthetic reference city for research. Not presented as customer data. |
| `api.py` (DER API) | KEEP | Still the ADMS/DERMS-shaped read API. The platform API is separate and has proper auth. |
| `web/suryasetu`, `web/fullsite`, `dashboard/` | KEEP | Presentation sites. The platform UI is a new app. |
| Single-token auth in `api.py` | DEPRECATE for new work | Replaced in the platform by per-user sessions and RBAC. |
| Data model (`platform/db.py`) | BUILD | SQLite with 26 tables. It can be swapped for Postgres. |
| Data quality (`platform/quality.py`) | BUILD | No ingestion quality checks existed. |
| Energy balance and settlement (`platform/balance.py`) | BUILD | Net metering, net billing, gross metering, demand charges. |
| Site PV model (`platform/solar.py`) | BUILD | Per-site tilt, azimuth and kWp. The engine assumed a fixed PV shape. |
| Site forecasting and validation (`platform/forecasting.py`) | BUILD | Household and site validation against baselines. |
| Site MILP scheduler (`platform/scheduler.py`) | BUILD | Covers every segment, with exact net-metering settlement. |
| Asset templates (`platform/assets.py`) | BUILD | 19 templates across three segments. |
| Recommendations, triggers, automation | BUILD | New product functions. |
| Aggregation, SLDC report | BUILD | Reuses `thermal.py`. |
| Consumer and DISCOM appraisal (`platform/economics.py`) | BUILD | NPV, IRR and payback for a site. The DISCOM case keeps its value lines separate. |
| Scenario engine (`platform/scenarios.py`) | BUILD | 42 site scenarios with the required fields. |
| Two-tier network fix (from the reliability experiment) | NOT APPLIED | Needs the owner's approval. Proposed as an opt-in flag. |
