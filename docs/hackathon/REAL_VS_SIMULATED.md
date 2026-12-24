# Real vs simulated

Every number in the Business workspace carries one of four labels. The same table is in the product, at **Business › Real vs simulated**. Simulated and real data never mix in one series.

| Label | Meaning |
|---|---|
| **REAL_PUBLIC** | Read from a public source: an official tariff order or a public dataset. Its reference is stored with it. |
| **SYNTHETIC** | Made by a model or a data generator: the Surya300 sites, their loads, the forecasts made on them |
| **SIMULATED_EXECUTION** | What equipment "did": the mall twin's response, and the simulators' replies |
| **ASSUMED** | A parameter chosen by us, registered in `data/catalogue/ASSUMPTIONS_REGISTER.csv` ([ASSUMPTIONS.md](ASSUMPTIONS.md)) |

## Inputs

| Input | Label | Source | Licence or terms | Used for |
|---|---|---|---|---|
| Tariff: MERC TPC-D HT II and LT II (C), and since WP11 LT I (B) Residential (pp. 298-301) and HT I Industry (pp. 315-317, bulk rebate p. 330), FY2025-26 | REAL_PUBLIC | MERC Case No. 210 of 2024, Annexure 6 Tariff Schedule (pp. 296-336); the PDF's URL and sha256 are in `data/tariffs/orders/SOURCES.csv` | Public regulatory document. The PDF is downloaded, not committed. | Bill check, plan prices, backtest bills |
| Lines not in the order: fuel adjustment (FAC/ZPPCA), electricity duty, tax on sale | not billed, marked NOT IN ORDER or ASSUMED | Published separately from the order (A-TAR-07) | — | Shown as excluded on the bill |
| Weather, Mumbai (two grid cells) | REAL_PUBLIC | NASA POWER hourly API (MERRA-2 and CERES), 2024-01 to 2026-03, via `tools/fetch_nasa_power.py` | No restrictions on use; cite the NASA POWER Project | Mall model, forecasts, backtest |
| Grid CO₂ factor | REAL_PUBLIC | CEA CO₂ Baseline Database v21, FY2024-25: weighted average 0.710 t/MWh, with build margin and operating margin as the low and high cases | Public | CO₂ on net avoided energy |
| IEX day-ahead prices | REAL_PUBLIC | IEX DAM clearing prices (third-party repository pinned in `data/fetch_data.sh`), to September 2025 | Recorded as internal proof-of-concept use only, not for redistribution | The separate DISCOM procurement view only, never the mall's saving |
| Malls SITE-281 … SITE-290: attributes, 15-min load, solar, assets | SYNTHETIC | Surya300 package, read-only, checksum-tested | SuryaSetu's own | Every Business screen |
| Home SITE-035 and fertiliser plant SITE-300: attributes, equipment, the flexible job and its window | SYNTHETIC | Surya300 package, read-only; the 15-min load is the package's one-year volume set S300-365-balanced, days drawn by season and day type (A-BT-15); only the package's eligible job is planned (A-BT-16, A-BT-17, A-BT-18) | SuryaSetu's own | Home and plant screens and backtests |
| Mall HVAC response: zone temperature, chiller part-load | SYNTHETIC model, with ASSUMED and benchmark parameters | `suryasetu/sites/mall.py`, WP4: ISO 13790, ASHRAE 62.1 and the A-MALL rows | — | Planner, backtest truth |
| Load forecasts P10 / P50 / P90 | SYNTHETIC | Forecasting service (WP3), trained on Surya300 history only | — | Tomorrow's plan |
| The backtest's "true" saving | SIMULATED_EXECUTION | The baseline twin minus the managed twin, in the same model | — | A check on the M&V estimate only. A pilot would never see it. |
| Verified saving P10-P50-P90 | SYNTHETIC meter + REAL_PUBLIC tariff + method | Placebo-calibrated M&V on the simulated meter (WP5) | — | Savings screen |
| Device-meter saving P10-P50-P90 (home and plant) | SIMULATED_EXECUTION device meter + REAL_PUBLIC tariff + method | IPMVP Option B: the device's own meter, its usual start from the baseline-year device log, meter accuracy ±1 % (A-BT-19). In the simulation it recovers the truth by construction, so it shows the pilot method, not independent evidence. | — | Savings screen |
| Device acknowledgements, read-backs, trends | SIMULATED_EXECUTION | `tools/sim/bms_sim.py` (Modbus TCP), `tools/sim/ocpp_cp_sim.py` (OCPP 1.6J), on 127.0.0.1 | — | Approvals, Devices |
| Device protocols | REAL standards | Modbus TCP through pymodbus 3.17 (BSD-3); OCPP 1.6J through `ocpp` 2.x (MIT) over `websockets` (BSD-3) | Open-source libraries | The wire format is real. The equipment is not. |
| Users and roles | SYNTHETIC | Demo personas `mall281` … `mall290`, `home035` (residential), `plant300` (industrial) and `admin` | — | WP9 roles; a household opens only for its own householder |

## What is not used

- **No data from another hackathon's dataset.** No file under a folder named `Odisha_Energy_Hackathon` was opened, listed or read.
- **No real customer, meter or bill.**
- **No national or state scale-up.** Every figure is for one synthetic site.
- **The CEEW residential meters** in `data/fetch_data.sh` belong to the earlier Home and network demonstrations. They are not used anywhere in the Business real-proof screens.
