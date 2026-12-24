# Backtest BT-22E9F97E7E2D: SITE-281, 2025-04-01..2026-03-31

**SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION**

- site: SYNTHETIC: Surya300 mall attributes; load = WP4 mall model calibrated to the Surya300 package
- weather: REAL_PUBLIC: NASA POWER hourly, Mumbai (equal mix of two grid cells, A-MALL-15)
- tariff: REAL: official tariff order (reference in tariff.source)
- execution: SIMULATED_EXECUTION: no real equipment was controlled
- noise: SYNTHETIC: non-HVAC load = fitted profile + a Surya300 package residual day of the same day type (A-BT-02)
- tariff: MH_TPC-D_HT-II-Commercial_FY2025-26, Maharashtra Electricity Regulatory Commission (MERC) Case No. 210 of 2024 (Annexure 6, pages 296-334 of 336 (PDF pages 1-39))

## Result

| | P10 | P50 | P90 |
|---|---|---|---|
| Verified bill saving, year (M&V) | ₹102,783 | ₹628,008 | ₹1,112,870 |
| as % of the baseline bill (₹58,472,554) | 0.18 % | 1.07 % | 1.90 % |

Simulated true saving (twin; a pilot never sees this): **₹357,216** (0.61 % of the bill), inside the verified P10-P90 range.

Verified saving (IPMVP Option C style, P10-P50-P90) on a SYNTHETIC mall with the REAL tariff and SIMULATED execution. It is not a measured saving of a real mall.

How the range is made: a per-block regression of the meter on weather, fitted on the baseline year, gives the adjusted baseline; each replicate refits it on resampled baseline days, adds a day of residual noise and is billed with the tariff engine; the same estimator run on the baseline year itself (the placebo, where nothing was done) gives its own error, and each reporting replicate subtracts a placebo replicate of the same calendar month. Without that calibration the estimate would be ₹384,586 / ₹751,259 / ₹1,113,148: too high, mainly in the demand charge.

## Saving by bill line

| Line | Simulated true | Verified P10 / P50 / P90 | Placebo bias (P50, removed) |
|---|---|---|---|
| energy | ₹129,816 | ₹41,528 / ₹476,601 / ₹858,989 | ₹55,840 |
| tod | ₹236,897 | ₹211,713 / ₹250,683 / ₹288,742 | ₹-17,019 |
| wheeling | ₹16,253 | ₹5,199 / ₹59,671 / ₹107,546 | ₹6,991 |
| demand | ₹-25,750 | ₹-269,696 / ₹-147,715 / ₹-37,367 | ₹78,037 |

The energy and wheeling lines scale with kWh. The kWh effect here is a fraction of a per cent of the mall's consumption, below what a whole-meter model can resolve from one baseline year (the model's error from one year to the next is of the same size), so those lines carry most of the width of the range. The ToD and demand lines come from the load shape and are verified much more tightly.

## Month by month

| Month | Baseline bill | True saving | Verified P10 / P50 / P90 | MD avoided (kVA, true) | Avoided kWh | Rebound kWh | Shifted kWh | Flags |
|---|---|---|---|---|---|---|---|---|
| 2025-04 | ₹5,207,750 | ₹673 | ₹-310,056 / ₹-170,350 / ₹-34,312 | -125 | 3,139 | 202 | 35,979 | NOT VERIFIED: the M&V range includes zero; PEAK UP: managed maximum demand 125 kVA above the baseline |
| 2025-05 | ₹5,588,880 | ₹66,515 | ₹-102,936 / ₹35,530 / ₹156,267 | 73 | 4,129 | 121 | 39,849 | NOT VERIFIED: the M&V range includes zero |
| 2025-06 | ₹5,469,788 | ₹163,161 | ₹-61,961 / ₹73,300 / ₹193,644 | 354 | 5,884 | 108 | 36,090 | NOT VERIFIED: the M&V range includes zero; comfort: more degree-hours above the band than usual operation |
| 2025-07 | ₹5,262,533 | ₹66,791 | ₹316 / ₹121,755 / ₹257,683 | 83 | 4,053 | 271 | 33,431 | comfort: more degree-hours above the band than usual operation |
| 2025-08 | ₹5,147,432 | ₹-823 | ₹-71,669 / ₹55,380 / ₹172,354 | -146 | 2,881 | 157 | 33,659 | BAD MONTH: the managed bill is higher than the baseline bill; NOT VERIFIED: the M&V range includes zero; PEAK UP: managed maximum demand 146 kVA above the baseline; comfort: more degree-hours above the band than usual operation |
| 2025-09 | ₹4,967,610 | ₹9,867 | ₹-55,939 / ₹71,810 / ₹195,377 | -129 | 2,857 | 102 | 30,935 | NOT VERIFIED: the M&V range includes zero; PEAK UP: managed maximum demand 129 kVA above the baseline |
| 2025-10 | ₹4,878,718 | ₹18,524 | ₹-161,349 / ₹-37,792 / ₹82,065 | -77 | 2,342 | 562 | 33,463 | NOT VERIFIED: the M&V range includes zero; PEAK UP: managed maximum demand 77 kVA above the baseline |
| 2025-11 | ₹4,366,096 | ₹-19,825 | ₹-33,575 / ₹78,644 / ₹179,317 | -150 | 204 | 2,322 | 23,785 | BAD MONTH: the managed bill is higher than the baseline bill; NOT VERIFIED: the M&V range includes zero; PEAK UP: managed maximum demand 150 kVA above the baseline |
| 2025-12 | ₹4,237,307 | ₹11,388 | ₹5,333 / ₹133,042 / ₹249,386 | -47 | 0 | 4,049 | 17,433 | PEAK UP: managed maximum demand 47 kVA above the baseline |
| 2026-01 | ₹4,352,442 | ₹20,572 | ₹-76,442 / ₹32,230 / ₹143,525 | -64 | 122 | 2,227 | 21,975 | NOT VERIFIED: the M&V range includes zero; PEAK UP: managed maximum demand 64 kVA above the baseline |
| 2026-02 | ₹4,118,301 | ₹3,975 | ₹72,884 / ₹176,066 / ₹277,624 | -137 | 182 | 2,089 | 26,375 | PEAK UP: managed maximum demand 137 kVA above the baseline |
| 2026-03 | ₹4,875,697 | ₹16,397 | ₹-63,446 / ₹64,189 / ₹202,255 | -58 | 2,204 | 1,249 | 35,906 | NOT VERIFIED: the M&V range includes zero; PEAK UP: managed maximum demand 58 kVA above the baseline; comfort: more degree-hours above the band than usual operation |

Bad months are shown as they came out: a month whose managed bill is higher, or whose verified range includes zero, is flagged and kept in every total.

## Energy

- Net grid import avoided over the year: **20,420 kWh** (verified P10 / P50 / P90: 6,533 / 74,971 / 135,122 kWh).
- Avoided 27,998 kWh, rebound 13,460 kWh (daily, managed vs baseline twin).
- Shifted 368,881 kWh: energy moved in time. It is not a saving and carries no CO₂ claim.

## CO₂

- Grid: 20,420 kWh × 0.71 tCO₂/MWh (CEA v21 weighted average (attributional)) = **14.5 tCO₂** (BM 10.5, OM 19.6).
- Diesel: 0 L avoided × 2.65 kg/L = 0.0 tCO₂ (no outages simulated).
- CO2 is counted only on energy not drawn from the grid over the year (avoided minus rebound), at the CEA v21 weighted-average factor (BM / OM as low / high). Shifted energy carries no CO2 claim. No diesel: the backtest simulates no outages.

## Placebo test (non-event days)

- Non-event days: the baseline year, when SuryaSetu took no action; each month is predicted by a model fitted without it and billed exactly as the reporting year is. With P10-P90 (80 %) ranges, about 10 of 12 monthly ranges should contain zero if the intervals are honest.
- Annual placebo "saving": P10 ₹-187,822, P50 ₹130,395, P90 ₹459,042; rule: passes when the annual placebo P10-P90 range contains zero. **PASSED.**
- Monthly placebo ranges containing zero: 10 of 12.
- Baseline model: 1, Tmax, Tmin, mean specific humidity, daily irradiation, weekend, fitted on 2024-04-01..2025-03-31; out-of-sample daily CV(RMSE) 7.1 %, NMBE +0.04 %.

## Comfort

- Band 23.0-25.5 °C while open. Degree-hours above the band: baseline 12, managed 8; below: 0 / 2.
- Mean open-hours temperature: baseline 24.03 °C, managed 23.85 °C; days with a hotter managed maximum: 295.

## Plans and forecast

- 365 of 365 days planned (FEASIBLE), 0 on usual control (no feasible plan); re-plans 719 succeeded, 11 kept the previous plan.
- Day-ahead load forecast: MAE 82 kW, P10-P90 coverage 80.1 %.

## Ledger

- 46 transfer flows customer → DISCOM (suryasetu/econ/flows.py). 1 transfer conservation (sum over parties of transfers = 0): ok; customer ledger = minus the bill saving: ok; DISCOM ledger = the bill saving (revenue not collected): ok.

## DISCOM procurement view (separate; not a saving to the mall)

- DISCOM procurement view (IEX DAM prices, REAL_PUBLIC) - not a saving to the mall: 184 of 365 days (2025-04-01..2025-10-01), value ₹-70,359.
- Values the change in the mall's grid import at the day-ahead market price of the same block, on days the IEX dataset covers (it ends in September 2025). A DISCOM buys mostly under long-term contracts, so this is an indicator of the timing value, not its procurement saving; losses are not included. Negative = the DISCOM would buy less or cheaper. Never added to the mall's saving.

## Limits

- The mall is SYNTHETIC (Surya300 attributes, WP4 model calibrated to the package load). No real mall was measured; the saving does not predict any real mall's saving.
- Execution is SIMULATED: the same mall model generates the outcome and is used by the planner, so the plan meets a building that behaves exactly as modelled. Only load noise and weather-forecast error separate plan and outcome.
- Weather is REAL_PUBLIC (NASA POWER grid cells); the day-ahead weather forecast is the actual weather plus a daily error (A-BT-03), not an archived forecast.
- The forecaster learns from the baseline twin's load; in the field this baseline must be reconstructed from the meter and the asset logs.
- Bills exclude the fuel adjustment charge and electricity duty (published separately; not in the order).
- Contract demand is sized on the baseline year (A-OPT-02), and the order's history floor for the first reporting months uses the FY2025-26 rule on the baseline year's demand.
- The usual controller starts cooling at opening (as the package load does); the early-start sensitivity run shows how much of the saving depends on that.
- No outages are simulated, so no diesel is avoided. IEX prices cover only part of the year and appear only in the separate DISCOM procurement view.

## Charts

![charts\monthly_saving.png](charts\monthly_saving.png)
![charts\peak_demand.png](charts\peak_demand.png)
![charts\energy_split.png](charts\energy_split.png)
![charts\placebo.png](charts\placebo.png)
![charts\sample_week.png](charts\sample_week.png)

## Reproduce

```
python tools/backtest_year.py --site SITE-281 --tariff MH_TPC-D_HT-II-Commercial_FY2025-26.json --year 2025 --n-boot 400 --baseline-early-start 1
```

The run id is a hash of the configuration, the tariff file, the weather, the package calibration and the code versions: the same inputs give the same id and the same numbers.
