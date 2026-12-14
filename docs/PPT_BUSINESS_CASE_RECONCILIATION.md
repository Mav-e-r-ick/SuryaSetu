# Original deck business case: reconstruction and reconciliation (PPT-BCE-01)

**Status:** IMPLEMENTED — EXPERIMENTAL RESULTS GENERATED — NOT A VALIDATED COMMERCIAL DEPLOYMENT

## PPT_BASELINE (deck arithmetic, reproduced exactly; all values are hypotheses)

| Item | Deck value | Recomputed |
|---|---|---|
| Flexible power | 150 homes × 0.3 kW = 45 kW | 45.00 kW |
| Shifted per day | 45 kW × 2.45 h = 110.25 kWh | 110.25 kWh |
| Shifted per year | × 300 days = 33,075 kWh | 33,075 kWh |
| Gross value | × ₹5 = ₹1,65,375 | ₹165,375 |
| Net value | − ₹12,000 software = ₹1,53,375 | ₹153,375 |
| Payback | ₹1,20,000 capex ≈ 9.4 months | 9.39 months |
| Evening peak | 180 → 135 kW (25 %) | 25.0 % |
| National flexibility | 100,000 DTs → 4.5 GW | 4.50 GW |
| National energy | 3.31 TWh | 3.3075 TWh |
| National value | ₹1,650 crore | ₹1,653.8 crore |
| National CO₂ | ~3 Mt at 0.92 | 3.04 Mt (0.92 is legacy; rejected) |

## Reconciliation

| Deck claim | Deck assumption | Experiment result | Status | Note |
|---|---|---|---|---|
| 150 homes per 250 kVA DT | deck config | engine DT built with 150 homes / 250 kVA (config [DECK]) | **VERIFIED** | model input, not field data |
| 0.3 kW flexible per home (45 kW) | deck assumption | device inventory supports 25.9 kW evening-peak reduction (0.173 kW/home) | **NOT VERIFIED** | devices define flexibility |
| shift 2.45 h -> 110.25 kWh/day | deck assumption | max evening energy removable 67.9 kWh with +18.2 kWh net extra energy | **PARTIAL** | terminal inventories restored |
| evening peak 180 -> 135 kW (25 %) | deck assumption | normalised benchmark 180 kW -> 154.1 kW (14.4%) | **NOT VERIFIED** | 180 kW is a SYNTHETIC normalisation |
| energy 'saved' | deck implies saving | case D net energy +20.4 kWh (TIMING SHIFT WITH LOSSES) | **NOT VERIFIED** | shifting moves energy; losses add energy |
| INR 5/kWh spread | deck assumption | case D effective spread 2.33 INR/kWh (DAM 2025-06-20); replay mean 4.26 | **CONDITIONAL** | see market analysis for frequency |
| 300 days/year | deck assumption | annual NOT_COMPUTED (one load day) | **NOT VERIFIED** | conditional illustration only |
| INR 1,65,375/yr gross | 110.25 x 300 x 5 | one day 209 INR; replay mean 365 INR/day; x300 = 109,532 (CONDITIONAL) | **NOT VERIFIED** |  |
| INR 12,000/yr software, INR 1,20,000 capex | deck assumption | not evidenced; used as given | **NOT VERIFIED** | ASSUMED |
| payback ~9.4 months | deck arithmetic | CONDITIONAL replay-mean 300-day payback: 14.8 months (COMPUTED) | **NOT VERIFIED** |  |
| national 4.5 GW / 3.31 TWh / INR 1,650 crore | 100,000 DTs x deck | base derated physical: 0.38 GW coincident, 0.312 TWh moved, 73 crore (CONDITIONAL) | **NOT VERIFIED** | all derating factors ASSUMED |
| ~3 Mt CO2 (0.92) | legacy factor | 0.92 rejected; average factor gives CO2 change with net energy (+14.5 kgCO2/DT-day, an increase if positive); marginal NOT_COMPUTED | **NOT VERIFIED** |  |
| solar hours are cheap | deck premise | IEX DAM solar-window mean below evening mean on most days (see price_profiles.json) | **VERIFIED** | REAL market records 2023-25 |

Status key: VERIFIED = reproduced by evidence or the model; PARTIAL = part of the claim holds; NOT VERIFIED = the experiment does not support it; CONDITIONAL = holds only under stated conditions.

## Payback views (never a single-day annualisation)

| View | Value | Status |
|---|---|---|
| Deck model | ₹153,375/yr net, 9.4 months | DECK ARITHMETIC |
| Deck block valued at DAM 2025-06-20 | ₹537/day (lossless, abstract) | HYPOTHESIS |
| One modelled day (case D, DAM 2025-06-20) | ₹209/day | ONE_DAY |
| Replay distribution (May–Jul 2023-25 DAM, same 2020 load) | mean ₹365, median ₹396, P10–P90 ₹185–465 (276 days) | REPLAY_DISTRIBUTION |
| 300-day illustration of the one day | ₹62,668/yr → 28.4 months | CONDITIONAL (flagged) |
| 300-day illustration of the replay mean | ₹109,532/yr → 14.8 months | CONDITIONAL (flagged) |
| Annual | — | NOT_COMPUTED |

The replay covers May–July only, when evening-to-solar spreads are wide; winter spreads are narrower (see the market analysis), so a 300-day scaling of the replay mean is optimistic as well as conditional.


**Break-even spread** (300 days, ₹1.2 lakh capex, ₹12,000/yr software): deck volume at 9.4 months needs ₹5.00/kWh; the physically shiftable volume needs ₹5.58/kWh for 9.4 months and ₹1.48/kWh for 60 months, against an observed effective spread of ₹2.33/kWh on the primary day.

**Maximum affordable capex** (300 days): ₹39,643 for a 9.4-month payback on the one-day value; ₹253,342 for 60 months; ₹487,661 for 60 months on the replay mean.

**Break-even participation:** a 9.4-month payback needs ₹551/day — not reached at 100 % participation; a 60-month payback needs ₹120/day — about 63 % of the device-owning homes (primary day, DAM 2025-06-20).

## Deterministic sensitivity (tornado, payback months, CONDITIONAL 300-day basis)

**Deck inputs** — base 9.4 months; optimistic 8.6; pessimistic 19.5.

| Rank | Parameter | Low input | High input | Payback (low) | Payback (high) | Swing | Risk bearer | Evidence |
|---|---|---|---|---|---|---|---|---|
| 1 | day_value | 275.6 | 826.9 | 20.4 | 6.1 | 14.3 | DISCOM/vendor | ASSUMED kW/home 0.15-0.45 |
| 2 | capex | 200,000.0 | 80,000.0 | 15.6 | 6.3 | 9.4 | vendor/DISCOM | ASSUMED |
| 3 | days | 200.0 | 365.0 | 14.7 | 7.6 | 7.0 | DISCOM | ASSUMED |
| 4 | software | 24,000.0 | 6,000.0 | 10.2 | 9.0 | 1.2 | vendor | ASSUMED |

**Physical replay value** — base 14.8 months; optimistic 16.5; pessimistic 30.9.

| Rank | Parameter | Low input | High input | Payback (low) | Payback (high) | Swing | Risk bearer | Evidence |
|---|---|---|---|---|---|---|---|---|
| 1 | day_value | 185.2 | 465.1 | 33.1 | 11.3 | 21.8 | DISCOM (market) | replay p10/p90 (REAL prices, 2020 load) |
| 2 | capex | 200,000.0 | 80,000.0 | 24.6 | 9.8 | 14.8 | vendor/DISCOM | ASSUMED |
| 3 | days | 200.0 | 365.0 | 23.6 | 11.9 | 11.7 | DISCOM | ASSUMED |
| 4 | software | 24,000.0 | 6,000.0 | 16.8 | 13.9 | 2.9 | vendor | ASSUMED |

Deck spread sensitivity (110.25 kWh × 300 days): ₹2.0 → 26.6 months; ₹3.0 → 16.5 months; ₹4.0 → 12.0 months; ₹5.0 → 9.4 months; ₹6.0 → 7.7 months.

