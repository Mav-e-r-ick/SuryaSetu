# Methods: forecasting, flexibility, optimisation, economics and M&V (V3)

## 1. Forecast benchmark

Day-ahead forecast benchmark on real data held locally. Chronological split: train 2020-01-08..2020-06-30, validation 2020-07-01..2020-08-31 (selection), test 2020-09-01..2020-12-31 (reported). Features use only days before the target day; weather input = yesterday's observed temperature (no oracle).

| Series | Selected (validation) | Best baseline | Test WAPE selected | Test WAPE persistence | Test WAPE best ML | 80 % interval coverage |
|---|---|---|---|---|---|---|
| transformer | Ridge | 7-day average | 18.0 % | 18.4 % | Random forest 17.6 % | 86 % |
| dt_mathura | 7-day average | 7-day average | 26.2 % | 26.0 % | Ridge 24.1 % | 84 % |
| dt_bareilly | Ridge | 7-day average | 20.6 % | 21.4 % | Ridge 20.6 % | 86 % |
| household | 7-day average | 7-day average | 62.8 % | 67.7 % | Random forest 62.7 % | — |
| solar | Random forest | 7-day average | 13.3 % | 12.1 % | Random forest 13.3 % | 93 % |

Not evaluated: commercial: no real commercial interval data held (I-BLEND identified as candidate, SR03); industrial: no real industrial interval data held; models use production schedules; feeder: F-2 feeder homes are repeated copies of the same 84 meters: no independent score.

Reading: machine-learning models give at most a few per cent over the best simple baseline on these series, and on the test period persistence is often equal or better. SuryaSetu selects on validation and reports test results unchanged; it does not adopt a complex model for appearance.

## 2. Flexibility funnel

Theoretical → technically available → customer approved → economically selected → scheduled → delivered → verified. Energy (kWh in 18:00-23:00) and power (kW) are separate columns and never added. Theoretical = non-critical equipment operating in the evening window (including curtailable fixed loads); technically available = controllable devices movable within their own limits; approved = not withheld by the site; economically selected = moved by the optimiser because it lowers the bill; scheduled = evening energy moved out by those devices (kW = change in the site's evening peak import); delivered = SIMULATED execution, failed commands stay on the habitual schedule; verified = only with metered data (none yet).

## 3. Optimisation

One site MILP (`suryasetu/platform/scheduler.py`, HiGHS) with device models run / store / ev / thermal / battery / fixed. Hard constraints: device windows, energy needs, store (silo, tank, ice bank, receiver) bounds, contract demand, battery limits; comfort and food-safety bands are soft but priced high (V3 scales the comfort penalty with plant size so it is effectively hard: all cases show no comfort deterioration). Strategies on the same day and bill: A unmanaged, B tariff-only, C solar-only, D static timers, E SuryaSetu; E′ adds a DISCOM evening signal (₹3/kWh 18-23, ASSUMED). Coordinated multi-site optimisation is the feeder engine (F-2) and the full-site joint LP (SS-1); storage-only and reinforcement alternatives are on Renewable & Market → Flexibility vs BESS and Grid reliability.

## 4. Facility results (design day 19 Jun 2020)

| Facility | Day bill A | Saving E | Saving with signal | Evening import A → E → E′ (kWh) | Peak A → E (kW) | NPV (ASSUMED capex) |
|---|---|---|---|---|---|---|
| Household with 3 kWp rooftop PV, EV, AC and water heater | ₹176 | ₹36 | ₹36 | 20 → 6 → 5 | 8 → 2 | ₹24,185 |
| Office building, 20,000 m² (composite climate, >50 % AC) | ₹100,850 | ₹8,536 | ₹8,533 | 1,749 → 1,693 → 1,693 | 1,328 → 958 | ₹13,170,883 |
| Business hotel, 180 rooms, 15,000 m² (above 3-star) | ₹116,290 | ₹10,882 | ₹10,379 | 3,676 → 3,050 → 2,816 | 799 → 700 | ₹17,545,995 |
| Multispecialty hospital, 300 beds, 25,000 m² | ₹222,912 | ₹5,660 | ₹4,913 | 5,856 → 5,575 → 5,190 | 1,511 → 1,321 | ₹8,390,633 |
| Shopping mall, 40,000 m² | ₹319,424 | ₹24,708 | ₹16,860 | 11,297 → 10,874 → 7,791 | 3,600 → 2,708 | ₹40,494,779 |
| Logistics warehouse, 30,000 m², 2 shifts | ₹24,655 | ₹3,265 | ₹3,265 | 1,618 → 1,106 → 1,106 | 479 → 258 | ₹4,606,512 |
| Cold-chain distribution warehouse (multi-temperature) | ₹18,810 | ₹5,672 | ₹5,652 | 777 → 258 → 174 | 190 → 96 | ₹8,917,645 |
| Secondary steel melt shop: 2 × 1,500 kW induction furnaces (6 t), 2 shifts + night | ₹376,365 | ₹5,883 | ₹5,883 | 7,472 → 4,587 → 2,892 | 3,568 → 3,385 | ₹8,806,350 |
| Cement grinding unit: 1 × 3,000 kW finish mill, 4,000 t cement silo capacity | ₹537,637 | ₹3,773 | ₹849 | 7,238 → 9,873 → 4,098 | 4,075 → 3,686 | ₹3,895,695 |
| Urea complex utilities block (process-critical loads fixed; auxiliaries only) | ₹2,078,813 | ₹6,868 | ₹6,135 | 56,723 → 56,187 → 54,853 | 11,670 → 11,445 | ₹9,017,085 |
| Textile processing mill (spinning + dyeing + finishing), 3 shifts | ₹378,924 | ₹10,063 | ₹10,056 | 11,912 → 9,937 → 9,907 | 2,575 → 2,084 | ₹17,369,011 |
| Dairy plant, 200,000 l/day: milk reception, chilling with ice bank, processing | ₹142,350 | ₹8,781 | ₹8,776 | 4,124 → 3,405 → 3,263 | 1,202 → 1,034 | ₹15,406,156 |
| Bulk potato cold store, 10,000 t (2-4 °C), storage season | ₹34,426 | ₹17,608 | ₹17,602 | 1,188 → 418 → 389 | 255 → 114 | ₹32,925,351 |

Readings that matter: (1) a site optimising its own bill can raise its evening import (cement: 7,238 → 9,873 kWh, because the demand charge rewards stopping the mill in a different window); with the DISCOM signal it falls to 4,098 kWh at a cost of ₹2,924/day to the site, which is the incentive the DISCOM would have to pay. (2) Commercial savings are dominated by the demand charge (monthly maximum demand apportioned per day) and by better control than a simple thermostat; neither is load shifting and the facility page shows the split. (3) Static timers (D) often lose money; SuryaSetu is credited only with what it adds beyond them.

## 5. Financial model

Per facility: design-day bill saving × ASSUMED equivalent days (residential 150, commercial 250, industrial 280) → annual saving; ASSUMED controls/integration capex and O&M; NPV and IRR at 10 % over 10 years (8 for homes), 3 % escalation; simple payback. The platform fee is excluded (no published price); the page shows the fee at which the annual net benefit is zero. DISCOM side kept separate: avoided procurement (IEX, non-contemporaneous), deferral NOT COMPUTED without an augmentation plan, transformer stress in physical units, programme costs. Consumer and DISCOM values are never added (no double counting).

## 6. Measurement and verification

Baseline = the same actual day billed with the habitual schedule (counterfactual); reporting period = one day; adjustments none; delivered = simulated execution; rebound reported; comfort and production compliance checked per interval; confidence graded by data class. Planned and measured savings are shown separately; nothing is called field-verified.
