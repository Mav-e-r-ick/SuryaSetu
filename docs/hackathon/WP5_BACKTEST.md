# WP5 — 12-month backtest with measurement and verification

**SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION**

- Site: SYNTHETIC. Surya300 mall SITE-281, with the WP4 model calibrated to the package load.
- Tariff: REAL. MERC Case No. 210 of 2024, TPC-D HT II Commercial, FY2025-26.
- Weather: REAL_PUBLIC. NASA POWER, two Mumbai grid cells.
- Execution: SIMULATED_EXECUTION.
- IEX prices: REAL_PUBLIC, used only in the separate DISCOM procurement view.

No real mall was measured. The saving below is what SuryaSetu's planner earns against the same synthetic mall run the usual way. It does not predict any real mall's saving.

## One command

```
python tools/backtest_year.py --site SITE-281 --tariff MH_TPC-D_HT-II-Commercial_FY2025-26.json --year 2025 --sensitivity
```

`--year 2025` is the financial year April 2025 to March 2026. The 12 months before it are the baseline year. The command writes `results/hackathon/backtest/<run_id>/`:

| File | What |
|---|---|
| `savings_statement.json` | Labels, configuration, inputs (tariff order and page reference, sha256), verified P10/P50/P90, simulated truth, bill lines, energy split, demand, CO₂, comfort, placebo, baseline model, plans, forecast, bad months, ledger, DISCOM view, limits |
| `mv_report.md` | The M&V report, with charts |
| `monthly.csv` | Per month: both bills by line, true saving, verified range, demand, shifted / avoided / rebound kWh, comfort, flags |
| `daily.parquet`, `intervals.parquet` | Daily records; 15-min series of both twins |
| `ledger.json`, `plans.json` | Typed flows and their checks; the plan run ids of each day |
| `charts/*.png` | Monthly saving with its verified range, peak demand, energy split, placebo, sample week |

The run id is a hash of everything the numbers depend on:
- the configuration, including the seed and the replicate count;
- the tariff file;
- the weather and the package calibration;
- the code versions of the model, forecaster, optimiser and M&V.

The same id always gives the same numbers.

## What changed

| Piece | Where |
|---|---|
| `suryasetu/backtest.py` became a package. The feeder backtest moved, and `from suryasetu.backtest import backtest` still works | `suryasetu/backtest/__init__.py`, `feeder_forecast.py` |
| Daily loop: truth, two twins, forecast, plan, re-plans, execution, bills | `suryasetu/backtest/runner.py` |
| M&V, CO₂, ledger, DISCOM view | `suryasetu/backtest/mv.py` |
| Run folder, statement, report, charts | `suryasetu/backtest/report.py` |
| One command | `tools/backtest_year.py` |
| Re-plan from the measured zone temperature (`actual["zone_c"]`) | `suryasetu/core/site_optimiser.py`: `replan`; `suryasetu/product/planner.py`: `_mall_plant` |
| Usual control that starts cooling early (sensitivity) | `suryasetu/sites/mall.py`: `usual`, `periodic_t0`; planner `mall_drive` / `mall_usual` |
| Assumptions A-BT-01 … 14 | `data/catalogue/ASSUMPTIONS_REGISTER.csv` |
| Tests | `tests/test_backtest_year.py` |

## The loop

Two twins of the same mall share every random draw: the weather, the non-HVAC load noise and the forecast errors. One random generator per calendar day keeps a day's draws the same whatever period is simulated.

- **Baseline twin.** The usual controller, WP4 `usual`: cooling from opening to closing at the set point.
- **Managed twin.** SuryaSetu plans each day:

1. **Forecast** as of 00:00 IST. The WP3 load service is refitted every 7 days on all earlier days (A-BT-04). The weather forecast is the actual weather plus a daily error (A-BT-03).
2. **Optimise** the day with `core/site_optimiser.optimise`, using:
   - the official tariff, under the month's demand state;
   - the P90 demand guard;
   - the WP4 chiller model, under the comfort-neutral policy.
3. **Execute.** A local controller tracks the planned zone temperature, with cooling between the latent load and rated capacity. Other assets run their plan (A-BT-06).
4. **Re-plan** at 12:00 and 17:00 (A-BT-05) from measured load, solar, asset power and the zone temperature. Weather already past is replaced by the actuals. A failed re-plan keeps the plan in force.
5. **Fall back.** A day without a feasible plan runs on usual control (A-BT-07).
6. **Bill** both twins with the one tariff engine (`TE.day_cost`, then `TE.bill_months`):
   - contract demand is sized on the baseline year (A-OPT-02);
   - the 11-month history floor uses the baseline year's demand (A-BT-08);
   - the fuel adjustment charge and electricity duty are excluded (A-BT-11).

## M&V (IPMVP Option C style)

A pilot has only the meter. So the verified saving uses only the meter and weather, and never the twin:

- **Baseline model.**
  - A per-15-min-block ridge regression of import on [1, Tmax, Tmin, mean specific humidity, daily irradiation, weekend], fitted on the baseline year.
  - It extends the event-day model of `suryasetu/mv_design.py`.
  - Other feature sets did no better on baseline-year leave-one-month-out CV(RMSE). These were quadratic, hinge (change-point), enthalpy and lagged (A-BT-09).
- **Replicates (400).** Each replicate:
  - refits the model on baseline days resampled within each month;
  - adds a residual day of the fit, of the same day type, from within ±45 days;
  - bills the result month by month with the tariff engine.

  Savings are bill differences by line, so the demand charge sees a realistic peak.
- **Placebo test on non-event days.**
  - The same estimator runs on the baseline year, when SuryaSetu did nothing. A model that never saw a month predicts that month.
  - The test passes when the annual placebo P10–P90 range contains zero (A-BT-10).
- **Placebo calibration.** Each reporting replicate subtracts a placebo replicate of the same calendar month, by bill line, demand and kWh. The placebo replicates are the estimator's own out-of-sample error where nothing was done. Subtracting them:
  - removes a bias in the demand charge: a noisy replicate sets a higher monthly peak than the meter does;
  - widens the range by the year-to-year model error, which the day-level bootstrap leaves out.

  The uncalibrated estimate stays in every statement.
- **Simulation only.** The true saving (twin bills) and the shifted / avoided / rebound energy. The statement says whether the true saving falls inside the verified range.

### How the estimator was checked

Generated data, with no dataset, in `tests/test_backtest_year.py`:
- **Zero effect.** The placebo passes and the verified range contains zero.
- **Known effect** (200 kW off every evening). The saving is recovered within 3 %.

### What the first full-year run showed, and the fix

The first version used only the day-level bootstrap. On SITE-281 it put the simulated true saving (₹6.93 lakh) **below** its P10 (₹8.7 lakh). The placebo test passed, but its median was +₹1.34 lakh, almost all of it in the demand charge. Two causes:

1. **Demand-charge bias.** The noisy baseline replicate's monthly peak sits higher than the meter's.
2. **Year-to-year model error larger than the effect.** The reporting year was cooler. The model, fitted on the hotter baseline year, over-predicted its import by about 53 MWh, or 0.7 %. The true net import avoided was about 14 MWh, or 0.2 %.

The calibration above uses only baseline-year information and was not tuned to the truth. With it, the true saving falls inside the range. The kWh lines remain the widest part of the range, as they should: an effect of 0.2 % of consumption is below what one baseline year can resolve.

## CO₂, ledger, DISCOM view

- **Grid CO₂.** Counted on the net import avoided over the year (avoided minus rebound). The factor is the CEA v21 weighted average, 0.710 tCO₂/MWh (`P_EF_GRID`), with the build margin (BM) and operating margin (OM) as low and high.
- **Shifted energy** carries no CO₂ claim.
- **Diesel:** 0. No outages are simulated (A-BT-12).
- **Ledger.** One TRANSFER flow per month and bill line, CUSTOMER_SITES → DISCOM, `retail_bill`, in `suryasetu/econ/flows.py`.
- **Ledger checks:**
  - transfer conservation;
  - customer = −saving;
  - DISCOM = +saving.
- **DISCOM procurement view.** The import change at the IEX DAM price of each block, in its own FlowBook (A-BT-13). It is never added to the mall's saving. The IEX file ends in September 2025.

## Results: SITE-281, FY2025-26

Run `BT-BF08EAB8BEB8`. The sensitivity run is `BT-22E9F97E7E2D`. Both are in `results/hackathon/backtest/`.

| | P10 | P50 | P90 |
|---|---|---|---|
| **Verified bill saving, year** (M&V, placebo-calibrated) | ₹4.92 lakh | ₹10.44 lakh | ₹15.79 lakh |
| Placebo "saving" on the baseline year, uncalibrated estimator | −₹1.44 lakh | +₹2.01 lakh | +₹5.31 lakh |

**Simulated true saving: ₹6.93 lakh.** That is 1.18 % of the ₹5.89 crore baseline bill, and it falls inside the verified range. The placebo test passes.

**By bill line (simulated truth):**

| Line | Saving | What drives it |
|---|---|---|
| Energy | ₹0.90 lakh | |
| ToD | ₹2.39 lakh | |
| Wheeling | ₹0.11 lakh | |
| Demand | ₹3.53 lakh | Peak kVA avoided: up to 330 kVA a month in the monsoon, from pre-cooling under the P90 demand guard |
| Contract excess | 0 | |

ToD and demand, which come from the load shape, make up 85 % of the saving.

**Energy (managed twin against baseline twin):**

| Measure | Amount | How it is treated |
|---|---|---|
| Shifted | 417,564 kWh | Moved in time; **not saved**, no CO₂ claim |
| Avoided | 23,458 kWh | |
| Rebound | 17,158 kWh | |
| Net grid import avoided | 14,111 kWh | 0.2 % of consumption |

**CO₂:** 10.0 tCO₂ at 0.710 tCO₂/MWh, on net avoided energy only. The range across factors is 7.2–13.6 t. Diesel: none.

**Comfort:** degree-hours above 25.5 °C while open fell from 555 under usual operation to 137 when managed. Pre-cooling also removes most of the post-opening pull-down. Hours below the band: 1.5.

**Plans:** 365 of 365 days had a feasible plan. 706 re-plans succeeded and 24 kept the plan in force. The forecast had an MAE of 83 kW and 80 % P10–P90 coverage.

**Bad months, shown as they came out:**
- 7 months are **NOT VERIFIED**, because their monthly verified range includes zero. The year as a whole is verified.
- **PEAK UP** in April, December, February and March: the managed peak was above the baseline's. In April pre-cooling raised it by 188 kVA; in the other three months by 4–36 kVA. No month has a higher managed bill.

**Ledger:** 45 transfer flows reconcile to zero. The mall pays ₹6.93 lakh less and the DISCOM collects ₹6.93 lakh less.

**DISCOM procurement view (separate):** −₹52,636 over 184 days with IEX prices. It is not a saving to the mall.

### Sensitivity: a baseline that starts cooling 1 h before opening

| | Main run | Early-start baseline |
|---|---|---|
| Simulated true saving | ₹6.93 lakh (1.18 %) | **₹3.57 lakh (0.61 %)** |
| Verified range (P10 / P50 / P90) | ₹4.92 / 10.44 / 15.79 lakh | ₹1.03 / 6.28 / 11.13 lakh |
| Placebo | passes | passes |
| Demand line | +₹3.53 lakh | **−₹0.26 lakh** |

- **About half of the main saving** is the value of pre-cooling against a usual controller that starts cold at opening.
- **The demand saving vanishes** against a baseline that already pre-cools. The demand line turns slightly negative: SuryaSetu's own pre-cooling sometimes sets the month's peak.
- **The ToD saving (₹2.37 lakh) is unchanged.** It is the robust part.
- Two months are bad: August and November cost more when managed. Two months (June and July) have more degree-hours above the band.

A pilot must first measure how the mall's real controller starts the day.

## Tests

`tests/test_backtest_year.py`, 14 tests:
- The feeder backtest import still works.
- The early-start usual control behaves as specified.
- The estimator's bootstrap fit is the house regression.
- Placebo with a zero effect, recovery of a known effect, CO₂ only on net avoided energy, and ledger reconciliation. These four use generated data.
- Short simulation:
  - reproducibility and no leakage from later days;
  - twin energy identities;
  - bills from the one engine;
  - comfort;
  - a re-plan from the measured zone temperature.
- The committed full-year result: files, placebo, ledger, banner, CO₂, flags, wording.
- The assumptions register entries.
