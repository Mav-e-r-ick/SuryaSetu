# Economic validation (V2)

V2 adds no new economic model; it exposes the V1 models in more places and checks that they agree.

## Consistency checks run on 17 Dec 2026
| Quantity | V1 stored result | V2 surface | Match |
|---|---|---|---|
| Meena day bill A → E | ₹148.43 → ₹115.71 | Tomorrow view strategy table | yes (saving ₹32.72) |
| Meena saving (studio planned) | – | Demo Studio residential | ₹32.72, same plan |
| DT-01 managed peak | 105.3 kW (102.7 ideal) | studio DISCOM KPI | yes |
| Intervals above threshold | 7 → 2 | studio DISCOM KPI | yes (2) |
| Flexibility funnel | 161 / 137 / 25.9 / 14.3 kWh | studio DISCOM KPI | yes |
| DISCOM NPV | −1.7 / −3.25 / −5.9 lakh | studio DISCOM KPI (base) | yes (−3.25) |
| Procurement change | −₹47/day | studio DISCOM KPI | yes |

## Measured vs planned in the studio
Measured saving bills the same simulated "actual" day twice: with today's habits (counterfactual) and with what really
ran. Residential default: planned ₹32.72, measured ₹33.97. Solar and base demand were identical in this run; the gap comes from what is compared. The planned figure is the whole optimised schedule E against A, and E's objective also carries comfort and rebound penalties; the measured figure applies only the recommended and executed devices' schedules, leaving sub-threshold devices on their habit. The two therefore need not match, and the product shows both.
Stress case: planned ₹21.50, measured −₹1.25, because a degraded link and an override left the AC pre-cooled but the
evening relief undelivered. Reported as a loss.

## Accounting rules (unchanged, tested)
- Shifted kWh are never priced at a spread; procurement value is the change in DT import × marginal purchase price
  (IEX DAM hourly mean).
- Capacity deferral is NOT_COMPUTED without a DISCOM augmentation plan.
- Estimates and verified results are separate lines.
- No CO₂ claimed for a pure time shift.
- Export given up is shown inside the saving, not added to it (`export_opportunity_cost_rs`).

## Not validated
Real bills; real tariffs beyond the REPORTED UP figures; willingness to pay; programme costs (ASSUMED).
