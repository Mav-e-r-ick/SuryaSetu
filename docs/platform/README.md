# SuryaSetu platform demonstrator

An integrated, working demonstrator of SuryaSetu as a product. Six personas, one transformer, 150 modelled households
and three showcase customer sites, all driven by one API.

> **DEMO ENVIRONMENT.**
> - Personas and organisations are fictional.
> - Household data is modelled from 84 real CEEW smart meters (2020).
> - Device control is **SIMULATED**; utility and OEM integrations are **MOCK** adapters or **PROTOCOL ENCODERS**.
> - Tariffs and costs are **ASSUMED**.
> - No real DISCOM, SLDC or device is connected.

## Run it

```
pip install -r requirements.txt
python -m suryasetu.platform.demo          # end-to-end DT-01 run (~2 min); needs data/external
python -m suryasetu.platform.app           # http://127.0.0.1:8096
```

On Windows, double-click `run_platform.bat`. On Linux or macOS, run `./run_platform.sh`. A checkout without
`data/external` still starts the app: it rebuilds the database from the published aggregates in `results/platform/`.

Pick a persona on the start page: **meena** (household), **orchid.manager** (shopping complex + clinic),
**ganga.energy** (food plant), **discom.operator**, **sldc.analyst** or **platform.admin**.

## Documents

| # | Document | # | Document |
|---|---|---|---|
| 1 | README (this file) | 14 | [DEVICE_INTEGRATION_GUIDE](DEVICE_INTEGRATION_GUIDE.md) |
| 2 | [PRODUCT_SPECIFICATION](PRODUCT_SPECIFICATION.md) | 15 | [DISCOM_INTEGRATION_GUIDE](DISCOM_INTEGRATION_GUIDE.md) |
| 3 | [PROBLEM_STATEMENT](PROBLEM_STATEMENT.md) | 16 | [SLDC_INTEGRATION_GUIDE](SLDC_INTEGRATION_GUIDE.md) |
| 4 | [CUSTOMER_SEGMENTATION](CUSTOMER_SEGMENTATION.md) | 17 | [ECONOMIC_MODEL](ECONOMIC_MODEL.md) |
| 5 | [CUSTOMER_JOURNEYS](CUSTOMER_JOURNEYS.md) | 18 | [BUSINESS_MODEL](BUSINESS_MODEL.md) |
| 6 | [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) | 19 | [COMPETITOR_ANALYSIS](COMPETITOR_ANALYSIS.md) |
| 7 | [DATA_MODEL](DATA_MODEL.md) | 20 | [SECURITY_AND_PRIVACY](SECURITY_AND_PRIVACY.md) |
| 8 | [DATA_DICTIONARY](DATA_DICTIONARY.md) | 21 | [TEST_REPORT](TEST_REPORT.md) |
| 9 | [DATA_INGESTION_GUIDE](DATA_INGESTION_GUIDE.md) | 22 | [MODEL_VALIDATION_REPORT](MODEL_VALIDATION_REPORT.md) |
| 10 | [FORECASTING_METHODOLOGY](FORECASTING_METHODOLOGY.md) | 23 | [IMPLEMENTATION_STATUS](IMPLEMENTATION_STATUS.md) |
| 11 | [OPTIMISATION_METHODOLOGY](OPTIMISATION_METHODOLOGY.md) | 24 | [KNOWN_LIMITATIONS](KNOWN_LIMITATIONS.md) |
| 12 | [SCENARIO_MATRIX](SCENARIO_MATRIX.md) | 25 | [STAGE_2_DEMONSTRATION_GUIDE](STAGE_2_DEMONSTRATION_GUIDE.md) |
| 13 | [TRIGGER_AND_AUTOMATION_CATALOGUE](TRIGGER_AND_AUTOMATION_CATALOGUE.md) | | |

Audit documents:

- [AUDIT_EXISTING_SYSTEM](AUDIT_EXISTING_SYSTEM.md)
- [FEATURE_IMPLEMENTATION_MATRIX](FEATURE_IMPLEMENTATION_MATRIX.md)
- [EXISTING_ARCHITECTURE](EXISTING_ARCHITECTURE.md)
- [GAP_ANALYSIS](GAP_ANALYSIS.md)
- [REUSE_MODIFY_BUILD_DECISIONS](REUSE_MODIFY_BUILD_DECISIONS.md)

Handover: [HANDOVER_REPORT](HANDOVER_REPORT.md).

- Diagrams: `diagrams/` (architecture, ER, data flow, journeys, automation state; Mermaid source and SVG/PNG).
- Figures: `figures/` (regenerate with `python tools/platform_reports.py`).

## Results at a glance (MODELLED / SIMULATED, demo day 19 Jun 2020)

| | Value |
|---|---|
| DT-01 peak, no optimisation → SuryaSetu as executed with failures | 109.1 → 105.3 kW (−3.5 %); intervals above the 80 % threshold 7 → 2; no new peak |
| Evening flexibility: theoretical → controllable → approved → delivered | 161 → 137 → 25.9 → 14.3 kWh |
| Meena's home, bill A → E (day-equivalent) | ₹148.4 → ₹115.7, comfort kept in band |
| Ganga Foods, peak import A → E | 369 → 169 kW (cold room kept in its food-safety band) |
| DISCOM programme NPV, DT-01, 5 y (base) | −₹3.25 lakh: not justified on energy value alone |

## V2

The V2 extension (Demo Studio, multi-DT network, MDMS adapter, admin, pricing) is documented in [`docs/v2/`](../v2/README.md). The V1 documents here remain valid; V2 documents state where they extend them.
