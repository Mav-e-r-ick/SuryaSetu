# Renewable market price analysis (PPT-BCE-01)

**Status:** IMPLEMENTED — EXPERIMENTAL RESULTS GENERATED — NOT A VALIDATED COMMERCIAL DEPLOYMENT

Source: IEX DAM, G-DAM and RTM 15-minute clearing prices, DAM 2023-01-01..2025-10-01 (1005 complete days), GDAM 2023-01-01..2025-10-01 (1005 complete days), RTM 2023-01-01..2025-09-29 (990 complete days). Third-party copy; IEX terms apply, so only period aggregates are published. Generation mix: Grid-India PSP 15-minute all-India data, 2025-10-13..2026-10-12, which does **not** overlap the price period.

G-DAM is reported as `GREEN_MARKET_PRICE_REFERENCE — NOT TOTAL_DISCOM_PROCUREMENT_COST`. DAM is the primary benchmark; RTM is a sensitivity. Retail tariffs are never mixed with these wholesale prices.

## Data-defined windows

Solar window: blocks where all-India solar ≥ 50 % of that month's mean daily peak. Evening window: the 5-hour window with the highest monthly mean DAM price starting 14:00–23:00. Night: 23:00–05:00 minus the other windows. The deck window (18:00–23:00) is kept separately for the transformer cases.

| Month | Solar window | Evening window (data) |
|---|---|---|
| 1 | 09:15-16:30 | 16:00-21:00 |
| 2 | 09:00-16:45 | 16:30-21:30 |
| 3 | 08:45-17:00 | 18:15-23:15 |
| 4 | 08:15-17:00 | 19:30-00:30 |
| 5 | 08:15-17:00 | 19:45-00:45 |
| 6 | 08:15-17:00 | 20:00-01:00 |
| 7 | 08:30-17:00 | 19:00-00:00 |
| 8 | 08:30-17:00 | 19:00-00:00 |
| 9 | 08:30-16:45 | 18:30-23:30 |
| 10 | 08:30-16:30 | 17:30-22:30 |
| 11 | 08:45-16:15 | 16:15-21:15 |
| 12 | 09:00-16:15 | 16:00-21:00 |

## Period prices by market (INR/kWh, all days)

| Market | Period | Mean | Median | P10 | P90 | ≥ 9 INR | ≤ 3 INR | CV |
|---|---|---|---|---|---|---|---|---|
| DAM | solar | 3.33 | 3.05 | 1.70 | 5.00 | 4.0 % | 47.4 % | 0.57 |
| DAM | morning | 4.87 | 3.95 | 2.90 | 10.00 | 13.7 % | 13.8 % | 0.50 |
| DAM | evening | 7.76 | 10.00 | 3.99 | 10.00 | 53.5 % | 0.4 % | 0.35 |
| DAM | night | 4.37 | 3.55 | 2.54 | 9.85 | 10.6 % | 27.8 % | 0.51 |
| GDAM | solar | 3.63 | 3.35 | 1.84 | 5.32 | 3.9 % | 39.1 % | 0.52 |
| GDAM | morning | 5.54 | 4.60 | 3.50 | 10.00 | 16.1 % | 3.5 % | 0.42 |
| GDAM | evening | 8.11 | 10.00 | 4.51 | 10.00 | 55.2 % | 0.1 % | 0.29 |
| GDAM | night | 5.00 | 4.20 | 3.40 | 10.00 | 11.9 % | 2.1 % | 0.41 |
| RTM | solar | 3.51 | 3.20 | 1.67 | 5.50 | 4.4 % | 42.7 % | 0.57 |
| RTM | morning | 4.67 | 3.88 | 2.60 | 10.00 | 11.7 % | 18.5 % | 0.52 |
| RTM | evening | 6.90 | 6.00 | 3.50 | 10.00 | 41.4 % | 3.8 % | 0.42 |
| RTM | night | 4.02 | 3.45 | 2.27 | 6.51 | 7.4 % | 30.7 % | 0.51 |

## Seasonal means (INR/kWh)

| Market | Season | Solar | Morning | Evening | Night | Evening − solar |
|---|---|---|---|---|---|---|
| DAM | summer | 2.93 | 4.73 | 7.93 | 5.30 | 5.00 |
| DAM | monsoon | 2.77 | 4.32 | 8.54 | 4.83 | 5.77 |
| DAM | winter | 4.27 | 5.40 | 7.01 | 3.35 | 2.74 |
| GDAM | summer | 3.29 | 5.52 | 8.08 | 5.67 | 4.79 |
| GDAM | monsoon | 3.08 | 4.87 | 8.76 | 5.43 | 5.68 |
| GDAM | winter | 4.48 | 6.04 | 7.64 | 4.21 | 3.15 |
| RTM | summer | 3.13 | 4.40 | 6.89 | 4.66 | 3.76 |
| RTM | monsoon | 2.86 | 4.19 | 7.26 | 4.39 | 4.41 |
| RTM | winter | 4.50 | 5.28 | 6.62 | 3.28 | 2.13 |

## DAM vs G-DAM vs RTM on common days

| Period | DAM | G-DAM | RTM | G-DAM − DAM | RTM − DAM | Days |
|---|---|---|---|---|---|---|
| evening | 7.77 | 8.12 | 6.90 | 0.35 | -0.87 | 990 |
| morning | 4.86 | 5.53 | 4.67 | 0.67 | -0.19 | 990 |
| night | 4.50 | 5.10 | 4.10 | 0.61 | -0.39 | 990 |
| solar | 3.38 | 3.67 | 3.56 | 0.29 | 0.18 | 990 |

G-DAM clears **above** DAM in every period on average (a green premium), so a low G-DAM price is not evidence that DISCOM procurement is cheap, and G-DAM is not used as a DISCOM cost.

## Daily spread distribution (INR/kWh)

`mean_spread` = mean evening-window price − mean solar-window price. `capturable_spread` = mean of the 10 highest evening blocks − mean of the 10 lowest solar blocks (the deck's 2.45-hour block). ₹5 is the deck's assumption.

| Market | Season | Spread | Days | Mean | Median | P10 | P90 | ≥ ₹5 | ≤ 0 |
|---|---|---|---|---|---|---|---|---|---|
| DAM | all | mean_spread | 1005 | 4.38 | 3.91 | 1.62 | 7.33 | 41.8 % | 1.0 % |
| DAM | all | capturable_spread | 1005 | 6.02 | 6.50 | 2.82 | 8.20 | 73.0 % | 0.8 % |
| DAM | summer | mean_spread | 366 | 4.99 | 5.78 | 1.72 | 7.42 | 58.7 % | 0.3 % |
| DAM | summer | capturable_spread | 366 | 6.16 | 6.95 | 2.39 | 8.26 | 71.9 % | 0.0 % |
| DAM | monsoon | mean_spread | 276 | 5.77 | 6.50 | 2.94 | 7.72 | 68.8 % | 1.5 % |
| DAM | monsoon | capturable_spread | 276 | 6.76 | 7.31 | 3.83 | 8.60 | 80.8 % | 1.5 % |
| DAM | winter | mean_spread | 363 | 2.73 | 2.82 | 1.08 | 3.81 | 4.1 % | 1.4 % |
| DAM | winter | capturable_spread | 363 | 5.31 | 5.87 | 2.46 | 7.07 | 68.3 % | 1.1 % |
| GDAM | all | mean_spread | 1005 | 4.44 | 4.17 | 1.83 | 7.18 | 40.8 % | 1.0 % |
| GDAM | all | capturable_spread | 1005 | 5.92 | 6.26 | 3.07 | 8.00 | 74.6 % | 0.8 % |
| GDAM | summer | mean_spread | 366 | 4.78 | 5.37 | 1.39 | 7.23 | 56.6 % | 0.3 % |
| GDAM | summer | capturable_spread | 366 | 5.83 | 6.58 | 2.31 | 7.99 | 69.4 % | 0.0 % |
| GDAM | monsoon | mean_spread | 276 | 5.67 | 6.03 | 3.36 | 7.65 | 68.1 % | 1.1 % |
| GDAM | monsoon | capturable_spread | 276 | 6.56 | 7.03 | 4.12 | 8.36 | 80.8 % | 1.1 % |
| GDAM | winter | mean_spread | 363 | 3.15 | 3.10 | 1.87 | 4.37 | 4.1 % | 1.7 % |
| GDAM | winter | capturable_spread | 363 | 5.53 | 5.90 | 3.33 | 7.03 | 75.2 % | 1.4 % |
| RTM | all | mean_spread | 990 | 3.34 | 2.96 | 0.86 | 6.49 | 24.6 % | 2.8 % |
| RTM | all | capturable_spread | 990 | 5.28 | 5.70 | 2.21 | 7.85 | 57.7 % | 0.8 % |
| RTM | summer | mean_spread | 358 | 3.75 | 3.76 | 1.07 | 6.54 | 34.1 % | 1.4 % |
| RTM | summer | capturable_spread | 358 | 5.45 | 6.15 | 2.34 | 7.99 | 58.1 % | 0.0 % |
| RTM | monsoon | mean_spread | 273 | 4.41 | 4.47 | 1.99 | 7.03 | 42.9 % | 1.5 % |
| RTM | monsoon | capturable_spread | 273 | 5.86 | 6.40 | 3.06 | 8.27 | 63.7 % | 1.5 % |
| RTM | winter | mean_spread | 359 | 2.12 | 2.12 | 0.34 | 3.80 | 1.1 % | 5.3 % |
| RTM | winter | capturable_spread | 359 | 4.66 | 5.13 | 1.79 | 7.03 | 52.6 % | 1.1 % |

The night after the evening peak is cheaper than the evening on 95.4 % of DAM days, but the night is ≥ ₹3 dearer than the solar window on 17.1 % of days. Moving load into the night is not always cheap.

## Is cheapness driven by solar? (association only)

- Within each market, price falls as sell bids rise (Spearman: DAM -0.91, G-DAM -0.72, RTM -0.83). This is contemporaneous inside IEX.
- Month × hour climatology (288 cells; Grid-India 2025-26 mix against IEX 2023-25 prices; **non-contemporaneous**): Spearman with price — solar share -0.45, thermal share 0.38, net load (demand − solar − wind) 0.83, demand 0.08. Demand alone explains R² = 0.06; demand plus solar share R² = 0.51.
- Reading: prices track **net load**, which falls when solar output is high. This is consistent with the CERC Market Monitoring report 2023-24 (G-DAM volume rises in solar hours; high DAM/RTM prices at the morning and evening peaks when RE supply is low). It is an association; this experiment does not establish causation.

## Data audit

| Source | Status | Range | Note |
|---|---|---|---|
| RF-IEX-DAM | ACCESSED_AND_VERIFIED | 2023-01-01..2025-10-01 | repository MIT licence covers code only; IEX data terms apply -> INTERNAL ONLY (Q2) |
| RF-IEX-GDAM | ACCESSED_AND_VERIFIED | 2023-01-01..2025-10-01 | repository MIT licence covers code only; IEX data terms apply -> INTERNAL ONLY (Q2) |
| RF-IEX-RTM | ACCESSED_AND_VERIFIED | 2023-01-01..2025-09-29 | repository MIT licence covers code only; IEX data terms apply -> INTERNAL ONLY (Q2) |
| RF-GRID-15MIN | ACCESSED_AND_VERIFIED | 2025-10-13..2026-10-12 | no licence file in the copy -> internal analysis, aggregates only |
| RF-CERC-MMC-2023-24 | READ_ONLINE_ONLY | FY2023-24 | figures only for block-wise profiles; numbers not read |
| RF-CERC-MMC-2024-25 | READ_ONLINE_ONLY | FY2024-25 |  |
| RF-2020-PRICES | NOT_ACCESSED |  | not in the local copy (starts 2023-01-01); G-DAM began Oct 2021; no 2020 price case is run |
| RF-GRID-2023-25 | NOT_ACCESSED |  | local copy starts 2025-10-13 (no overlap with the IEX price period) |
| RF-SLDC-SOLAR | NOT_ACCESSED |  | no notified Delhi solar-hour window found; DERC FY2020-21 ToD defines off-peak 04-10 and peak 14-17 & 22-01 (M |
