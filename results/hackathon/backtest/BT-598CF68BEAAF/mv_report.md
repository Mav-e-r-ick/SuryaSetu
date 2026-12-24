# Backtest BT-598CF68BEAAF: SITE-300, 2025-04-01..2026-03-31

**SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION**

- site: SYNTHETIC: Surya300 plant attributes and equipment; load = Surya300 one-year volume set (S300-365-balanced), package days drawn by season and day type (A-BT-15)
- weather: REAL_PUBLIC: NASA POWER hourly, Mumbai (equal mix of two grid cells, A-MALL-15): solar output, forecaster and M&V
- tariff: REAL: official tariff order (reference in tariff.source)
- execution: SIMULATED_EXECUTION: no real equipment was controlled
- job: SYNTHETIC: the package's flexible job runs at its baseline hour on the days the package scheduled it (A-BT-16)
- tariff: MH_TPC-D_HT-I-Industry_FY2025-26, Maharashtra Electricity Regulatory Commission (MERC) Case No. 210 of 2024 (Annexure 6, pages 315-317 (EHT I and HT I) and 329-334 (conditions); PDF pages 19-21 and 33-38)

## Result

| | P10 | P50 | P90 |
|---|---|---|---|
| Verified bill saving, year (M&V) | ₹1,967,628 | ₹2,222,152 | ₹2,478,677 |
| as % of the baseline bill (₹703,055,519) | 0.28 % | 0.32 % | 0.35 % |

Simulated true saving (twin; a pilot never sees this): **₹2,682,637** (0.38 % of the bill), OUTSIDE the verified P10-P90 range.

Verified saving (IPMVP Option C style, P10-P50-P90) on a SYNTHETIC plant with the REAL tariff and SIMULATED execution. It is not a measured saving of a real plant.

How the range is made: a per-block regression of the meter on weather, fitted on the baseline year, gives the adjusted baseline; each replicate refits it on resampled baseline days, adds a day of residual noise and is billed with the tariff engine; the same estimator run on the baseline year itself (the placebo, where nothing was done) gives its own error, and each reporting replicate subtracts a placebo replicate of the same calendar month. Without that calibration the estimate would be ₹2,198,633 / ₹2,388,575 / ₹2,582,829.

**Whole-meter warnings** (raised from data a pilot also has):

- whole-meter ranges too narrow: only 4 of 12 monthly placebo ranges contain zero (about 10 expected for honest 80 % ranges); do not read the whole-meter range as a guarantee

## Device-meter verification (IPMVP Option B)

| | P10 | P50 | P90 |
|---|---|---|---|
| Bill saving, year, on the device's own meter | ₹2,659,324 | ₹2,683,562 | ₹2,703,391 |

- Method: IPMVP Option B (retrofit isolation): the device's own meter, usual start from the baseline-year device log. Packing (400 kW) ran on 365 reporting days (292,000 kWh on its meter); usual start from 365 baseline-year days: 18.00 h x 365; meter accuracy +-1 % (A-BT-19); 200 replicates.
- Simulated truth inside this range.
- Assumption: nothing else at the site changes because the device moved (no interactive effect); true by construction in this simulation, to be checked in a pilot.
- In the simulation Option B recovers the simulated truth by construction: the two twins share the rest of the load, so the range shows only the spread of the device's usual start and its meter error. It shows the verification a pilot would run on the charger's or line's own meter; it is not independent evidence.

## Saving by bill line

| Line | Simulated true | Verified P10 / P50 / P90 | Placebo bias (P50, removed) |
|---|---|---|---|
| energy | ₹0 | ₹-839,471 / ₹-562,797 / ₹-292,562 | ₹-48,918 |
| tod | ₹743,129 | ₹858,366 / ₹916,017 / ₹980,751 | ₹-23,676 |
| wheeling | ₹0 | ₹-107,166 / ₹-71,846 / ₹-37,348 | ₹-6,245 |
| demand | ₹1,949,550 | ₹1,891,499 / ₹1,946,152 / ₹2,000,860 | ₹230,712 |
| bulk_rebate | ₹-10,042 | ₹-8,794 / ₹-6,794 / ₹-4,671 | ₹742 |

The energy and wheeling lines scale with kWh. The kWh effect here is a fraction of a per cent of the plant's consumption, below what a whole-meter model can resolve from one baseline year (the model's error from one year to the next is of the same size), so those lines carry most of the width of the range. The ToD and demand lines come from the load shape and are verified much more tightly.

## Month by month

| Month | Baseline bill | True saving | Verified P10 / P50 / P90 | MD avoided (kVA, true) | Avoided kWh | Rebound kWh | Shifted kWh | Flags |
|---|---|---|---|---|---|---|---|---|
| 2025-04 | ₹56,939,349 | ₹219,398 | ₹124,886 / ₹191,422 / ₹256,207 | 417 | 0 | 0 | 24,000 | - |
| 2025-05 | ₹60,138,783 | ₹221,168 | ₹371,102 / ₹435,426 / ₹499,939 | 417 | 0 | 0 | 24,800 | - |
| 2025-06 | ₹59,232,540 | ₹219,408 | ₹107,553 / ₹161,098 / ₹214,781 | 417 | 0 | 0 | 24,000 | - |
| 2025-07 | ₹61,777,358 | ₹221,175 | ₹128,544 / ₹174,623 / ₹229,055 | 417 | 0 | 0 | 24,800 | - |
| 2025-08 | ₹61,639,555 | ₹195,144 | ₹60,157 / ₹106,625 / ₹158,358 | 352 | 0 | 0 | 24,800 | - |
| 2025-09 | ₹59,888,917 | ₹194,990 | ₹20,572 / ₹94,069 / ₹168,323 | 356 | 0 | 0 | 24,000 | - |
| 2025-10 | ₹58,716,856 | ₹236,740 | ₹-65,423 / ₹-14,167 / ₹50,033 | 417 | 0 | 0 | 24,800 | NOT VERIFIED: the M&V range includes zero |
| 2025-11 | ₹56,700,315 | ₹234,470 | ₹229,032 / ₹300,898 / ₹381,251 | 417 | 0 | 0 | 24,000 | - |
| 2025-12 | ₹58,440,511 | ₹236,738 | ₹249,362 / ₹331,496 / ₹405,034 | 417 | 0 | 0 | 24,800 | - |
| 2026-01 | ₹59,037,299 | ₹236,741 | ₹85,644 / ₹155,549 / ₹237,617 | 417 | 0 | 0 | 24,800 | - |
| 2026-02 | ₹53,361,578 | ₹229,934 | ₹-44,017 / ₹17,479 / ₹81,777 | 417 | 0 | 0 | 22,400 | NOT VERIFIED: the M&V range includes zero |
| 2026-03 | ₹57,182,459 | ₹236,731 | ₹203,300 / ₹263,534 / ₹317,391 | 417 | 0 | 0 | 24,800 | - |

Bad months are shown as they came out: a month whose managed bill is higher, or whose verified range includes zero, is flagged and kept in every total.

## Energy

- Net grid import avoided over the year: **0 kWh** (verified P10 / P50 / P90: -131,897 / -88,426 / -45,967 kWh).
- Avoided 0 kWh, rebound 0 kWh (daily, managed vs baseline twin).
- Shifted 292,000 kWh: energy moved in time. It is not a saving and carries no CO₂ claim.

## CO₂

- Grid: 0 kWh × 0.71 tCO₂/MWh (CEA v21 weighted average (attributional)) = **0.0 tCO₂** (BM 0.0, OM 0.0).
- Diesel: 0 L avoided × 2.65 kg/L = 0.0 tCO₂ (no outages simulated).
- CO2 is counted only on energy not drawn from the grid over the year (avoided minus rebound), at the CEA v21 weighted-average factor (BM / OM as low / high). Shifted energy carries no CO2 claim. No diesel: the backtest simulates no outages.

## Placebo test (non-event days)

- Non-event days: the baseline year, when SuryaSetu took no action; each month is predicted by a model fitted without it and billed exactly as the reporting year is. With P10-P90 (80 %) ranges, about 10 of 12 monthly ranges should contain zero if the intervals are honest.
- Annual placebo "saving": P10 ₹-31,358, P50 ₹162,299, P90 ₹328,427; rule: passes when the annual placebo P10-P90 range contains zero. **PASSED.**
- Monthly placebo ranges containing zero: 4 of 12.
- Baseline model: 1, Tmax, Tmin, mean specific humidity, daily irradiation, weekend, fitted on 2024-04-01..2025-03-31; out-of-sample daily CV(RMSE) 0.5 %, NMBE +0.02 %.

## The flexible job

- Packing (400 kW for 2 h, usual start 18:00): scheduled by the package on 365 of 365 days; planned on 365 of them.
- Planned start times: 10:00, 10:15, 11:15, 14:00; energy moved 292,000 kWh (shifted, not saved).
- Operating cost of moving it (the package's shift cost, 1 Rs/kWh, ASSUMED by the package): ₹292,000; simulated true bill saving net of it: ₹2,390,637. The bill saving above is before this cost.
- Locked devices: locked by the package (no dispatch), kept in the metered base load: Feed preparation, Reforming, Shift and CO2 removal, Methanation, Syngas compression auxiliaries, Synthesis circulation, NH3 refrigeration, Separation and storage, CO2 compression, Carbamate and synthesis pumps, Stripping and recycle, Evaporation, Granulation, Cooling water, Tower fans, Boiler feed and steam, Instrument air, Water and demineralisation, Effluent, Controls and safety, Auxiliary refrigeration, Continuous packing.

## Plans and forecast

- 365 of 365 days planned (FEASIBLE), 0 on usual control (no feasible plan); re-plans 730 succeeded, 0 kept the previous plan.
- Day-ahead load forecast: MAE 0.00 kW, P10-P90 coverage 91.7 %.

## Ledger

- 36 transfer flows customer → DISCOM (suryasetu/econ/flows.py). 1 transfer conservation (sum over parties of transfers = 0): ok; customer ledger = minus the bill saving: ok; DISCOM ledger = the bill saving (revenue not collected): ok.

## DISCOM procurement view (separate; not a saving to the plant)

- DISCOM procurement view (IEX DAM prices, REAL_PUBLIC) - not a saving to the plant: 184 of 365 days (2025-04-01..2025-10-01), value ₹-656,231.
- Values the change in the plant's grid import at the day-ahead market price of the same block, on days the IEX dataset covers (it ends in September 2025). A DISCOM buys mostly under long-term contracts, so this is an indicator of the timing value, not its procurement saving; losses are not included. Negative = the DISCOM would buy less or cheaper. Never added to the plant's saving.

## Limits

- The plant is SYNTHETIC: Surya300 attributes and equipment, and a load drawn from the package's one-year volume set (package days of the same season and day type, A-BT-15). No real site was measured; the saving does not predict any real plant's saving.
- Execution is SIMULATED: the job runs exactly where the plan puts it. Only the job is planned; every device the package locks stays in the base load (A-BT-17).
- Weather is REAL_PUBLIC (NASA POWER grid cells); it drives solar output, the forecaster and the M&V model, but the package load itself was generated on the package's own synthetic weather.
- The forecaster learns from the baseline twin's load; in the field this baseline must be reconstructed from the meter and the asset logs.
- Bills exclude the fuel adjustment charge and electricity duty (published separately; not in the order).
- Contract demand is sized on the baseline year (A-OPT-02). The packing block is re-timed only within the package's approved window (A-BT-18); the plant's process loads never move.
- No outages are simulated, so no diesel is avoided. IEX prices cover only part of the year and appear only in the separate DISCOM procurement view.

## Charts

![charts\monthly_saving.png](charts\monthly_saving.png)
![charts\peak_demand.png](charts\peak_demand.png)
![charts\energy_split.png](charts\energy_split.png)
![charts\placebo.png](charts\placebo.png)
![charts\sample_week.png](charts\sample_week.png)

## Reproduce

```
python tools/backtest_year.py --site SITE-300 --tariff MH_TPC-D_HT-I-Industry_FY2025-26.json --year 2025 --n-boot 400
```

The run id is a hash of the configuration, the tariff file, the weather, the package calibration and the code versions: the same inputs give the same id and the same numbers.
