# Backtest BT-36436E429477: SITE-035, 2025-04-01..2026-03-31

**SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION**

- site: SYNTHETIC: Surya300 home attributes and equipment; load = Surya300 one-year volume set (S300-365-balanced), package days drawn by season and day type (A-BT-15)
- weather: REAL_PUBLIC: NASA POWER hourly, Mumbai (equal mix of two grid cells, A-MALL-15): solar output, forecaster and M&V
- tariff: REAL: official tariff order (reference in tariff.source)
- execution: SIMULATED_EXECUTION: no real equipment was controlled
- job: SYNTHETIC: the package's flexible job runs at its baseline hour on the days the package scheduled it (A-BT-16)
- tariff: MH_TPC-D_LT-I-B-Residential_FY2025-26, Maharashtra Electricity Regulatory Commission (MERC) Case No. 210 of 2024 (Annexure 6, pages 298-301 (LT I (B)) and 330 (discounts); PDF pages 3-6 and 35)

## Result

| | P10 | P50 | P90 |
|---|---|---|---|
| Verified bill saving, year (M&V) | ₹-4,668 | ₹-2,487 | ₹-223 |
| as % of the baseline bill (₹77,862) | -5.99 % | -3.19 % | -0.29 % |

Simulated true saving (twin; a pilot never sees this): **₹924** (1.19 % of the bill), OUTSIDE the verified P10-P90 range.

Verified saving (IPMVP Option C style, P10-P50-P90) on a SYNTHETIC home with the REAL tariff and SIMULATED execution. It is not a measured saving of a real home.

How the range is made: a per-block regression of the meter on weather, fitted on the baseline year, gives the adjusted baseline; each replicate refits it on resampled baseline days, adds a day of residual noise and is billed with the tariff engine; the same estimator run on the baseline year itself (the placebo, where nothing was done) gives its own error, and each reporting replicate subtracts a placebo replicate of the same calendar month. Without that calibration the estimate would be ₹-4,392 / ₹-2,528 / ₹-964.

**Whole-meter warnings** (raised from data a pilot also has):

- measure below whole-meter resolution: the device-meter estimate (924 Rs) is smaller than half the annual placebo range (1,393 Rs); whole-meter M&V cannot verify it here

## Device-meter verification (IPMVP Option B)

| | P10 | P50 | P90 |
|---|---|---|---|
| Bill saving, year, on the device's own meter | ₹916 | ₹924 | ₹931 |

- Method: IPMVP Option B (retrofit isolation): the device's own meter, usual start from the baseline-year device log. EV charger (3.3 kW) ran on 280 reporting days (1,848 kWh on its meter); usual start from 262 baseline-year days: 18.00 h x 262; meter accuracy +-1 % (A-BT-19); 200 replicates.
- Simulated truth inside this range.
- Assumption: nothing else at the site changes because the device moved (no interactive effect); true by construction in this simulation, to be checked in a pilot.
- In the simulation Option B recovers the simulated truth by construction: the two twins share the rest of the load, so the range shows only the spread of the device's usual start and its meter error. It shows the verification a pilot would run on the charger's or line's own meter; it is not independent evidence.

## Saving by bill line

| Line | Simulated true | Verified P10 / P50 / P90 | Placebo bias (P50, removed) |
|---|---|---|---|
| energy | ₹0 | ₹-4,522 / ₹-2,778 / ₹-945 | ₹-71 |
| tod | ₹924 | ₹928 / ₹937 / ₹948 | ₹1 |
| wheeling | ₹0 | ₹-1,075 / ₹-646 / ₹-218 | ₹-27 |

The energy and wheeling lines scale with kWh. The kWh effect here is a fraction of a per cent of the home's consumption, below what a whole-meter model can resolve from one baseline year (the model's error from one year to the next is of the same size), so those lines carry most of the width of the range. The ToD and demand lines come from the load shape and are verified much more tightly.

## Month by month

| Month | Baseline bill | True saving | Verified P10 / P50 / P90 | MD avoided (kW, true) | Avoided kWh | Rebound kWh | Shifted kWh | Flags |
|---|---|---|---|---|---|---|---|---|
| 2025-04 | ₹6,807 | ₹73 | ₹-1,281 / ₹-770 / ₹-212 | 0 | 0 | 0 | 145 | NOT VERIFIED: the M&V range includes zero |
| 2025-05 | ₹8,065 | ₹86 | ₹-779 / ₹-112 / ₹519 | 0 | 0 | 0 | 172 | NOT VERIFIED: the M&V range includes zero |
| 2025-06 | ₹8,292 | ₹86 | ₹-356 / ₹86 / ₹607 | 0 | 0 | 0 | 172 | NOT VERIFIED: the M&V range includes zero |
| 2025-07 | ₹8,184 | ₹79 | ₹-49 / ₹538 / ₹1,067 | 0 | 0 | 0 | 158 | NOT VERIFIED: the M&V range includes zero |
| 2025-08 | ₹7,436 | ₹73 | ₹-494 / ₹63 / ₹615 | 0 | 0 | 0 | 145 | NOT VERIFIED: the M&V range includes zero |
| 2025-09 | ₹6,300 | ₹76 | ₹-776 / ₹-182 / ₹429 | 0 | 0 | 0 | 152 | NOT VERIFIED: the M&V range includes zero |
| 2025-10 | ₹6,038 | ₹79 | ₹-2,017 / ₹-1,483 / ₹-955 | 0 | 0 | 0 | 158 | NOT VERIFIED: the M&V range includes zero |
| 2025-11 | ₹4,817 | ₹63 | ₹-247 / ₹303 / ₹911 | 0 | 0 | 0 | 125 | NOT VERIFIED: the M&V range includes zero |
| 2025-12 | ₹5,066 | ₹73 | ₹-1,371 / ₹-838 / ₹-330 | 0 | 0 | 0 | 145 | NOT VERIFIED: the M&V range includes zero |
| 2026-01 | ₹5,219 | ₹76 | ₹-606 / ₹-62 / ₹546 | 0 | 0 | 0 | 152 | NOT VERIFIED: the M&V range includes zero |
| 2026-02 | ₹5,398 | ₹82 | ₹-584 / ₹-37 / ₹492 | 0 | 0 | 0 | 165 | NOT VERIFIED: the M&V range includes zero |
| 2026-03 | ₹6,239 | ₹79 | ₹-676 / ₹-38 / ₹653 | 0 | 0 | 0 | 158 | NOT VERIFIED: the M&V range includes zero |

Bad months are shown as they came out: a month whose managed bill is higher, or whose verified range includes zero, is flagged and kept in every total.

## Energy

- Net grid import avoided over the year: **-0 kWh** (verified P10 / P50 / P90: -390 / -234 / -79 kWh).
- Avoided 0 kWh, rebound 0 kWh (daily, managed vs baseline twin).
- Shifted 1,848 kWh: energy moved in time. It is not a saving and carries no CO₂ claim.

## CO₂

- Grid: -0 kWh × 0.71 tCO₂/MWh (CEA v21 weighted average (attributional)) = **-0.0 tCO₂** (BM -0.0, OM -0.0).
- Diesel: 0 L avoided × 2.65 kg/L = 0.0 tCO₂ (no outages simulated).
- CO2 is counted only on energy not drawn from the grid over the year (avoided minus rebound), at the CEA v21 weighted-average factor (BM / OM as low / high). Shifted energy carries no CO2 claim. No diesel: the backtest simulates no outages. The managed year drew MORE energy than the baseline: this is extra CO2, not a saving.

## Placebo test (non-event days)

- Non-event days: the baseline year, when SuryaSetu took no action; each month is predicted by a model fitted without it and billed exactly as the reporting year is. With P10-P90 (80 %) ranges, about 10 of 12 monthly ranges should contain zero if the intervals are honest.
- Annual placebo "saving": P10 ₹-1,557, P50 ₹-102, P90 ₹1,229; rule: passes when the annual placebo P10-P90 range contains zero. **PASSED.**
- Monthly placebo ranges containing zero: 8 of 12.
- Baseline model: 1, Tmax, Tmin, mean specific humidity, daily irradiation, weekend, fitted on 2024-04-01..2025-03-31; out-of-sample daily CV(RMSE) 20.4 %, NMBE +0.43 %.

## The flexible job

- EV charger (3.3 kW for 2 h, usual start 18:00): scheduled by the package on 280 of 365 days; planned on 280 of them.
- Planned start times: 10:00; energy moved 1,848 kWh (shifted, not saved).
- Operating cost of moving it (the package's shift cost, 0.15 Rs/kWh, ASSUMED by the package): ₹277; simulated true bill saving net of it: ₹647. The bill saving above is before this cost.
- Locked devices: locked by the package (no dispatch), kept in the metered base load: AC, Refrigerator, Geyser, Lighting and sockets, Washer, Water pump.

## Plans and forecast

- 280 of 365 days planned (FEASIBLE), 0 on usual control (no feasible plan), 85 with no job to plan; re-plans 560 succeeded, 0 kept the previous plan.
- Day-ahead load forecast: MAE 0.14 kW, P10-P90 coverage 81.2 %.

## Ledger

- 12 transfer flows customer → DISCOM (suryasetu/econ/flows.py). 1 transfer conservation (sum over parties of transfers = 0): ok; customer ledger = minus the bill saving: ok; DISCOM ledger = the bill saving (revenue not collected): ok.

## DISCOM procurement view (separate; not a saving to the home)

- DISCOM procurement view (IEX DAM prices, REAL_PUBLIC) - not a saving to the home: 184 of 365 days (2025-04-01..2025-10-01), value ₹-4,475.
- Values the change in the home's grid import at the day-ahead market price of the same block, on days the IEX dataset covers (it ends in September 2025). A DISCOM buys mostly under long-term contracts, so this is an indicator of the timing value, not its procurement saving; losses are not included. Negative = the DISCOM would buy less or cheaper. Never added to the home's saving.

## Limits

- The home is SYNTHETIC: Surya300 attributes and equipment, and a load drawn from the package's one-year volume set (package days of the same season and day type, A-BT-15). No real site was measured; the saving does not predict any real home's saving.
- Execution is SIMULATED: the job runs exactly where the plan puts it. Only the job is planned; every device the package locks stays in the base load (A-BT-17).
- Weather is REAL_PUBLIC (NASA POWER grid cells); it drives solar output, the forecaster and the M&V model, but the package load itself was generated on the package's own synthetic weather.
- The forecaster learns from the baseline twin's load; in the field this baseline must be reconstructed from the meter and the asset logs.
- Bills exclude the fuel adjustment charge and electricity duty (published separately; not in the order).
- The home's only lever is the solar-hours rebate (Rs 0.50/kWh, p.301): LT I (B) has no peak surcharge and no demand charge, and the rebate needs a smart meter (A-TAR-12). Homes with rooftop solar are not backtested because export settlement is outside the tariff schedule (A-TAR-04).
- No outages are simulated, so no diesel is avoided. IEX prices cover only part of the year and appear only in the separate DISCOM procurement view.

## Charts

![charts\monthly_saving.png](charts\monthly_saving.png)
![charts\peak_demand.png](charts\peak_demand.png)
![charts\energy_split.png](charts\energy_split.png)
![charts\placebo.png](charts\placebo.png)
![charts\sample_week.png](charts\sample_week.png)

## Reproduce

```
python tools/backtest_year.py --site SITE-035 --tariff MH_TPC-D_LT-I-B-Residential_FY2025-26.json --year 2025 --n-boot 400
```

The run id is a hash of the configuration, the tariff file, the weather, the package calibration and the code versions: the same inputs give the same id and the same numbers.
