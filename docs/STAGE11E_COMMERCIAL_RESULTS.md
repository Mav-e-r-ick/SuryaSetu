# Stage 11E — commercial results

**Status:** IMPLEMENTED — REVIEW CONDITIONS ADDRESSED — READY FOR PROJECT-OWNER ACCEPTANCE

**REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL**

Daily views on the reference day. Bills and incentives are transfers. Programme and BESS costs are annualised (Stage 11D registry, ASSUMED) and shown as daily equivalents beside one day's operating value — never annualised from the day. NPV, BCR, payback and annual benefits: NOT_COMPUTED.

Programme daily equivalents: residential ₹1,661 (low 592, high 4,799) for 234 households / 419 devices; BESS-1 (route A, 600 kWh) ₹4,501; facilities NOT_COMPUTED: no facility control-programme cost data in the Stage 11D registry.

| Case | Gross procurement reduction ₹ | BESS throughput wear ₹ | Household bills Δ ToD ₹ | Homes worse/better (ToD) | Household bills Δ flat ₹ | Facility bills Δ (C&I ToD) ₹ | DISCOM after bills ₹ | Customers ₹ | Operating benefit net of wear ₹ | Programme + BESS annualised ₹/day-eq. | Society UPPER BOUND ₹/day-eq. | DISCOM position UPPER BOUND ₹/day-eq. | Net kWh | ΔCO₂ kg |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S0-P-DAM | 0 | 0 | 0.0 | 0/0 | 0.0 | 0.0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 |
| S2-P-DAM | 650 | 0 | -75.0 | 92/102 | 142.8 | 0.0 | 575 | 75 | 650 | 1,661 | -1,011 | -1,086 | 28.1 | 19.9 |
| S3-P-DAM | 6,506 | 0 | 0.0 | 0/0 | 0.0 | -3,029.8 | 3,476 | 3,030 | 6,506 | 0 | 6,506 | 3,476 | 0.0 | 0.0 |
| S4-P-DAM | 7,156 | 0 | -75.0 | 93/100 | 142.8 | -3,029.8 | 4,051 | 3,105 | 7,156 | 1,661 | 5,495 | 2,390 | 28.1 | 19.9 |
| S5-P-DAM | 8,161 | 708 | -75.0 | 93/99 | 142.8 | -2,925.5 | 5,161 | 3,000 | 7,454 | 6,161 | 2,000 | -1,001 | 52.7 | 37.4 |
| S6-P-DAM | 8,522 | 708 | -75.0 | 92/101 | 142.8 | -3,029.8 | 5,418 | 3,105 | 7,815 | 6,161 | 2,361 | -744 | 52.7 | 37.4 |
| S8-P-DAM | 8,472 | 708 | -78.1 | 93/99 | 138.7 | -3,029.8 | 5,365 | 3,108 | 7,765 | 6,161 | 2,311 | -797 | 51.9 | 36.8 |

The original `net_commercial_benefit_day_equivalent_rs` in `results/stage11e/commercial_results/commercial_results.json` (reviewed, unchanged) subtracted battery throughput wear **and** the annualised BESS cost, counting the battery capital twice (review F06). The corrected figures above and in `results/stage11e_corrected/commercial_reconciliation.json` deduct wear only in the operating view.

## S6 bridges (society and DISCOM side by side)

| Society resource view (no transfers) | ₹/day-eq. |
|---|---|
| Gross procurement reduction | 8,522.5 |
| Residential programme annualised cost | -1,660.6 |
| BESS-1 annualised availability cost | -4,500.7 |
| Society resource-value upper bound | 2,361.1 |
| Facility programme costs | NOT_COMPUTED |

| DISCOM financial view | ₹/day-eq. |
|---|---|
| Gross procurement reduction | 8,522.5 |
| Household and facility retail bill changes (lost DISCOM revenue) | -3,104.8 |
| DISCOM after bill changes | 5,417.7 |
| Residential programme annualised cost | -1,660.6 |
| BESS-1 annualised availability cost | -4,500.7 |
| DISCOM position (upper bound) | -743.7 |
| Facility programme costs | NOT_COMPUTED |

The society view excludes retail bills (transfers). The DISCOM view includes them. In the annualised view the battery wear is not deducted separately (it is the same capital as the annualised BESS cost). Facility programme costs are missing, so both final figures are **upper bounds**; no whole-city commercial profit has been demonstrated, and the ₹7,815/day operating figure is not a profit.


Facility bill changes by facility (S6):

| Facility | Bill before ₹ | Bill after ₹ | Change ₹ |
|---|---|---|---|
| COM-1 | 28,952 | 28,798 | -154 |
| DEP-1 | 12,781 | 12,447 | -335 |
| HOS-1 | 48,621 | 48,517 | -104 |
| IND-1 | 137,024 | 134,846 | -2,178 |
| WTR-1 | 2,114 | 1,855 | -259 |

Retail bills do not automatically fall when procurement cost falls: households on the flat TPDDL slab pay for any added energy, and facility bills follow the ASSUMED C&I ToD shape, not the wholesale price.

## Conditional national scaling (Phase O)

the synthetic city is industry-weighted (~14 % domestic energy vs Delhi ~56 %); only the residential component is scaled, per DT, with ASSUMED derating; facility value is not scaled; PPT 4.5 GW / 3.3 TWh remain historical hypotheses.

Residential component per DT: 8.70 kW evening reduction, 94.7 kWh/day shifted, ₹2.29 per kWh shifted.

| Case | Derate | Operating days | Theoretical GW | Deliverable coincident GW | TWh moved (not saved) | Conditional value ₹ crore/yr | Investment ₹ crore | Software ₹ crore/yr | Value − software ₹ crore/yr |
|---|---|---|---|---|---|---|---|---|---|
| base | 0.148 | 200 | 0.870 | 0.129 | 0.281 | 64.2 | 1,200 | 120 | -55.8 |
| high | 0.571 | 300 | 0.870 | 0.497 | 1.622 | 370.9 | 1,200 | 120 | 250.9 |
| low | 0.018 | 120 | 0.870 | 0.016 | 0.021 | 4.7 | 1,200 | 120 | -115.3 |

Derating factors (all ASSUMED, PPT-BCE-01 scaling module): base: acceptance 0.8, availability 0.7, coincidence 0.7, heterogeneity 0.7, participation 0.6, seasonal_days 200, technical_success 0.9; high: acceptance 0.95, availability 0.9, coincidence 0.85, heterogeneity 0.9, participation 0.9, seasonal_days 300, technical_success 0.97; low: acceptance 0.6, availability 0.5, coincidence 0.5, heterogeneity 0.5, participation 0.3, seasonal_days 120, technical_success 0.8.

Scope: residential component only; no facility scaling; per-DT evening kW partly reflects removal of the synthetic FDR-01 head overload; all factors ASSUMED; CONDITIONAL illustration, not deployable flexibility. Investment ₹1,200 crore = ₹1,20,000 × 100,000 DTs; software ₹120 crore/yr = ₹12,000 × 100,000 DTs (deck figures, unevidenced). Cases whose conditional value does not cover the annual software cost: base, low; no case is shown to recover the investment, and no payback is claimed.
