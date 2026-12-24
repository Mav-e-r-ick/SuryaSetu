# Backtest BT-BF08EAB8BEB8: SITE-281, 2025-04-01..2026-03-31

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
| Verified bill saving, year (M&V) | ₹492,184 | ₹1,043,559 | ₹1,579,244 |
| as % of the baseline bill (₹58,885,141) | 0.84 % | 1.77 % | 2.68 % |

Simulated true saving (twin; a pilot never sees this): **₹692,914** (1.18 % of the bill), inside the verified P10-P90 range.

Verified saving (IPMVP Option C style, P10-P50-P90) on a SYNTHETIC mall with the REAL tariff and SIMULATED execution. It is not a measured saving of a real mall.

How the range is made: a per-block regression of the meter on weather, fitted on the baseline year, gives the adjusted baseline; each replicate refits it on resampled baseline days, adds a day of residual noise and is billed with the tariff engine; the same estimator run on the baseline year itself (the placebo, where nothing was done) gives its own error, and each reporting replicate subtracts a placebo replicate of the same calendar month. Without that calibration the estimate would be ₹868,234 / ₹1,251,775 / ₹1,617,767: too high, mainly in the demand charge.

## Saving by bill line

| Line | Simulated true | Verified P10 / P50 / P90 | Placebo bias (P50, removed) |
|---|---|---|---|
| energy | ₹89,706 | ₹7,137 / ₹445,142 / ₹830,388 | ₹39,857 |
| tod | ₹238,816 | ₹208,185 / ₹249,786 / ₹287,065 | ₹-11,211 |
| wheeling | ₹11,231 | ₹894 / ₹55,732 / ₹103,965 | ₹4,990 |
| demand | ₹353,162 | ₹133,188 / ₹312,480 / ₹479,065 | ₹171,494 |

The energy and wheeling lines scale with kWh. The kWh effect here is a fraction of a per cent of the mall's consumption, below what a whole-meter model can resolve from one baseline year (the model's error from one year to the next is of the same size), so those lines carry most of the width of the range. The ToD and demand lines come from the load shape and are verified much more tightly.

## Month by month

| Month | Baseline bill | True saving | Verified P10 / P50 / P90 | MD avoided (kVA, true) | Avoided kWh | Rebound kWh | Shifted kWh | Flags |
|---|---|---|---|---|---|---|---|---|
| 2025-04 | ₹5,191,949 | ₹5,155 | ₹-251,119 / ₹-108,578 / ₹24,528 | -188 | 3,252 | 380 | 49,145 | NOT VERIFIED: the M&V range includes zero; PEAK UP: managed maximum demand 188 kVA above the baseline |
| 2025-05 | ₹5,582,078 | ₹70,681 | ₹-87,975 / ₹41,661 / ₹156,524 | 95 | 3,765 | 429 | 47,292 | NOT VERIFIED: the M&V range includes zero |
| 2025-06 | ₹5,444,041 | ₹131,237 | ₹-128,616 / ₹15,014 / ₹146,354 | 253 | 5,811 | 294 | 40,510 | NOT VERIFIED: the M&V range includes zero |
| 2025-07 | ₹5,319,298 | ₹132,180 | ₹76,292 / ₹200,074 / ₹328,397 | 330 | 3,360 | 802 | 37,579 | - |
| 2025-08 | ₹5,217,802 | ₹79,441 | ₹-12,585 / ₹126,207 / ₹262,593 | 189 | 1,903 | 783 | 36,917 | NOT VERIFIED: the M&V range includes zero |
| 2025-09 | ₹5,034,988 | ₹74,224 | ₹46,095 / ₹172,506 / ₹322,042 | 173 | 1,569 | 510 | 35,017 | - |
| 2025-10 | ₹4,974,745 | ₹102,103 | ₹-96,903 / ₹22,412 / ₹169,418 | 234 | 1,333 | 1,006 | 37,265 | NOT VERIFIED: the M&V range includes zero |
| 2025-11 | ₹4,429,886 | ₹31,496 | ₹6,347 / ₹120,686 / ₹229,737 | 60 | 19 | 2,503 | 24,526 | - |
| 2025-12 | ₹4,269,418 | ₹9,497 | ₹1,131 / ₹130,786 / ₹248,028 | -34 | 0 | 3,953 | 17,247 | PEAK UP: managed maximum demand 34 kVA above the baseline |
| 2026-01 | ₹4,382,311 | ₹16,626 | ₹-75,101 / ₹34,817 / ₹146,466 | 233 | 94 | 2,111 | 22,148 | NOT VERIFIED: the M&V range includes zero |
| 2026-02 | ₹4,144,500 | ₹8,049 | ₹83,232 / ₹192,269 / ₹297,312 | -4 | 157 | 2,608 | 28,228 | PEAK UP: managed maximum demand 4 kVA above the baseline |
| 2026-03 | ₹4,894,126 | ₹32,225 | ₹-60,794 / ₹96,485 / ₹237,213 | -36 | 2,194 | 1,779 | 41,690 | NOT VERIFIED: the M&V range includes zero; PEAK UP: managed maximum demand 36 kVA above the baseline |

Bad months are shown as they came out: a month whose managed bill is higher, or whose verified range includes zero, is flagged and kept in every total.

## Energy

- Net grid import avoided over the year: **14,111 kWh** (verified P10 / P50 / P90: 1,123 / 70,022 / 130,623 kWh).
- Avoided 23,458 kWh, rebound 17,158 kWh (daily, managed vs baseline twin).
- Shifted 417,564 kWh: energy moved in time. It is not a saving and carries no CO₂ claim.

## CO₂

- Grid: 14,111 kWh × 0.71 tCO₂/MWh (CEA v21 weighted average (attributional)) = **10.0 tCO₂** (BM 7.2, OM 13.6).
- Diesel: 0 L avoided × 2.65 kg/L = 0.0 tCO₂ (no outages simulated).
- CO2 is counted only on energy not drawn from the grid over the year (avoided minus rebound), at the CEA v21 weighted-average factor (BM / OM as low / high). Shifted energy carries no CO2 claim. No diesel: the backtest simulates no outages.

## Placebo test (non-event days)

- Non-event days: the baseline year, when SuryaSetu took no action; each month is predicted by a model fitted without it and billed exactly as the reporting year is. With P10-P90 (80 %) ranges, about 10 of 12 monthly ranges should contain zero if the intervals are honest.
- Annual placebo "saving": P10 ₹-143,985, P50 ₹201,024, P90 ₹530,536; rule: passes when the annual placebo P10-P90 range contains zero. **PASSED.**
- Monthly placebo ranges containing zero: 11 of 12.
- Baseline model: 1, Tmax, Tmin, mean specific humidity, daily irradiation, weekend, fitted on 2024-04-01..2025-03-31; out-of-sample daily CV(RMSE) 7.1 %, NMBE +0.03 %.

## Comfort

- Band 23.0-25.5 °C while open. Degree-hours above the band: baseline 555, managed 137; below: 0 / 2.
- Mean open-hours temperature: baseline 24.31 °C, managed 24.00 °C; days with a hotter managed maximum: 61.

## Plans and forecast

- 365 of 365 days planned (FEASIBLE), 0 on usual control (no feasible plan); re-plans 706 succeeded, 24 kept the previous plan.
- Day-ahead load forecast: MAE 83 kW, P10-P90 coverage 80.0 %.

## Ledger

- 45 transfer flows customer → DISCOM (suryasetu/econ/flows.py). 1 transfer conservation (sum over parties of transfers = 0): ok; customer ledger = minus the bill saving: ok; DISCOM ledger = the bill saving (revenue not collected): ok.

## DISCOM procurement view (separate; not a saving to the mall)

- DISCOM procurement view (IEX DAM prices, REAL_PUBLIC) - not a saving to the mall: 184 of 365 days (2025-04-01..2025-10-01), value ₹-52,636.
- Values the change in the mall's grid import at the day-ahead market price of the same block, on days the IEX dataset covers (it ends in September 2025). A DISCOM buys mostly under long-term contracts, so this is an indicator of the timing value, not its procurement saving; losses are not included. Negative = the DISCOM would buy less or cheaper. Never added to the mall's saving.

## Sensitivity: a better-run baseline (cooling starts 1 h before opening)

- Run BT-22E9F97E7E2D: verified P10 / P50 / P90 ₹102,783 / ₹628,008 / ₹1,112,870; simulated true saving ₹357,216; placebo passed.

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
python tools/backtest_year.py --site SITE-281 --tariff MH_TPC-D_HT-II-Commercial_FY2025-26.json --year 2025 --n-boot 400 --sensitivity
```

The run id is a hash of the configuration, the tariff file, the weather, the package calibration and the code versions: the same inputs give the same id and the same numbers.
