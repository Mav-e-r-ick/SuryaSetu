# SuryaSetu hackathon real-proof build

**SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION.**

The Business workspace (ten malls and, since WP11, one home and one fertiliser plant) now runs on official tariff rules, public data, a 12-month backtest with placebo-calibrated savings, and two real device protocols driven against local simulators. There are no real customers and no real equipment.

## Run it

```
run_hackathon.bat                      (Windows: double-click)
py -3 tools/hackathon_demo.py          (any OS)
py -3 tools/hackathon_demo.py --check  (start everything, run one end-to-end pass with a live fail-safe, exit)
```

The tool does the following, in order:
1. checks the Surya300 package (read-only) and the tariff order checksums;
2. fetches NASA POWER weather only if it is missing;
3. runs the backtest only if no run exists (about 10 minutes, once);
4. starts the Modbus TCP and OCPP 1.6J simulators and the server, all on 127.0.0.1;
5. opens **Business › Bill check**.

The 5-minute walkthrough is [DEMO_SCRIPT.md](DEMO_SCRIPT.md).

## What is in it

| Package | What it delivers | Where | Notes |
|---|---|---|---|
| WP1 | Tariff engine for MERC TPC-D HT II / LT II (C), FY2025-26: kVAh billing, ToD, billing demand, contract-demand penalty, load-factor rebate. Every rate cites the order, page and table. A worked July 2025 bill (₹41,90,508.40) is reproduced to the paisa. | `suryasetu/tariff/`, `data/tariffs/` | `tests/test_tariff_engine.py` |
| WP2 | One site optimiser (the MILP in `product/planner.py`, HiGHS) with a P90 demand guard, hard contract-demand cap, plan status and a 10-point checklist | `suryasetu/core/site_optimiser.py` | [WP2_SITE_OPTIMISER.md](WP2_SITE_OPTIMISER.md) |
| WP3 | Forecasting service P10/P50/P90 with no future leakage. 82.8 % P10-P90 coverage on 140 site-days, against 62.0 % for the 7-day mean. | `suryasetu/core/forecasting.py` | [WP3_FORECASTING.md](WP3_FORECASTING.md) |
| WP4 | Mall HVAC model: RC zone, part-load chiller curve, comfort band, Mumbai NASA POWER weather | `suryasetu/sites/mall.py` | [WP4_MALL_MODEL.md](WP4_MALL_MODEL.md) |
| WP5 | 12-month backtest with placebo-calibrated M&V. Shifted, avoided, demand, ToD and diesel are kept apart. | `suryasetu/backtest/`, `tools/backtest_year.py` | [WP5_BACKTEST.md](WP5_BACKTEST.md), [BACKTEST_RESULTS.md](BACKTEST_RESULTS.md) |
| WP6 | Business screens: Bill check, Tomorrow's plan, Approvals, Savings, Real vs simulated, Devices. Every number carries a provenance label. Home, DISCOM and SLDC are under *Future modules*. | `web/v3/business.js` | `tests/test_business_screens.py` |
| WP7 | Modbus TCP (building controller) and OCPP 1.6J (EV charging) adapters and simulators, with a two-sided fail-safe | `suryasetu/integrations/`, `tools/sim/` | [WP7_DEVICES.md](WP7_DEVICES.md) |
| WP8 | Physical demo with real hardware: **not done**. It was optional, and real hardware needs the owner's go-ahead. | — | — |
| WP9 | Platform roles on every Business route: the operator sees only its own mall, admin is read-only | `suryasetu/product/api.py`, `platform/security.py` | [WP9_SECURITY.md](WP9_SECURITY.md) |
| WP10 | One-command demo, `run_hackathon.bat`, these documents | `tools/hackathon_demo.py`, `tools/hackathon_docs.py` | `tests/test_hackathon_demo.py` |
| WP11 | The same standard for a home (SITE-035, LT I (B) Residential) and a plant (SITE-300, HT I Industry): both tariffs from the same order with reference bills to the paisa, the eligible job planned, 12-month backtests with whole-meter and device-meter (IPMVP Option B) verification, the screens and roles | `data/tariffs/`, `suryasetu/backtest/`, `s300/business_*.py` | [WP11_HOME_INDUSTRY.md](WP11_HOME_INDUSTRY.md), [BACKTEST_HOME.md](BACKTEST_HOME.md), [BACKTEST_INDUSTRY.md](BACKTEST_INDUSTRY.md) |
| WP12 | Slide 9 of the deck in the prototype: the Economics › "Transformer → national (slide 9)" page shows one transformer (DT #4417 year replay), the 10-transformer pilot and the nationwide view at the deck's 1 lakh transformers, each beside the slide's own figure; CO₂ as a separate hourly-intensity view | `experiments/fullsite/pitch.py` (`slide9`), `/api/impact/slide9`, `web/v3/impact.js` | [WP12_GRID_IMPACT.md](WP12_GRID_IMPACT.md) |

## The headline, and how to read it

Backtest `BT-BF08EAB8BEB8`, SITE-281, April 2025 to March 2026:
- **Verified saving** P10 / P50 / P90: ₹4.92 / ₹10.44 / ₹15.79 lakh.
- **Simulated true saving:** ₹6.93 lakh, 1.18 % of a ₹5.89 crore bill. It falls inside the verified range.
- **Placebo test:** passed. The estimator finds no saving in the baseline year, when nothing was done.
- **Better-run baseline:** with the controller starting 1 h before opening, the true saving drops to ₹3.57 lakh. Part of the saving is pre-cooling a baseline that starts cold.

Home and plant (WP11), April 2025 to March 2026:
- **Home SITE-035:** simulated true saving ₹924 a year, 1.19 % of a ₹77,862 bill, all from the solar-hours rebate. The whole-meter M&V cannot verify an effect this small and says so; the device-meter estimate is ₹916–931.
- **Plant SITE-300:** simulated true saving ₹26.83 lakh, 0.38 % of a ₹70.31 crore bill (₹23.91 lakh after the package's cost of moving the packing run). The whole-meter range of ₹19.68–24.79 lakh is flagged as too narrow; the device-meter estimate is ₹26.59–27.03 lakh.
- In the simulation the device-meter route recovers the truth by construction: it shows the pilot's method, not independent evidence.

Rules for the numbers:
- **Energy:** 417,564 kWh were **shifted**, and shifted energy is never called saved. Net import avoided was 14,111 kWh.
- **CO₂:** 10.0 t (range 7.2–13.6), counted on net avoided energy only. There is no diesel line: the backtest simulates no outages.
- **Scale:** no national scale-up numbers are given anywhere.

## The documents

- [DEMO_SCRIPT.md](DEMO_SCRIPT.md): the 5-minute walkthrough.
- [REAL_VS_SIMULATED.md](REAL_VS_SIMULATED.md): which input is real, which is synthetic or simulated, and the licence of each.
- [BACKTEST_RESULTS.md](BACKTEST_RESULTS.md): the full M&V report (generated).
- [BACKTEST_HOME.md](BACKTEST_HOME.md) and [BACKTEST_INDUSTRY.md](BACKTEST_INDUSTRY.md): the home's and the plant's M&V reports (generated).
- [ASSUMPTIONS.md](ASSUMPTIONS.md): every row of the assumptions register (generated).
- [LIMITATIONS.md](LIMITATIONS.md): what this build does not show.
- [BASELINE.md](BASELINE.md): the audit made before any change.

Regenerate the generated files with `py -3 tools/hackathon_docs.py`. A test fails if they are out of date.

## Rules this build kept

- **Branch:** all work is on `hackathon/real-proof`. Nothing was pushed or deployed, and `main` is untouched.
- **Data:** only Surya300 (read-only, with its checksum test), the public datasets in `data/fetch_data.sh`, and official SERC tariff orders, each with its URL, order number, page and sha256. No other hackathon's data was opened.
- **Engines:** one optimiser, one tariff engine, one approval service. Device commands pass the same gated steps as before.
- **Assumptions:** every one is a row in `data/catalogue/ASSUMPTIONS_REGISTER.csv`.
