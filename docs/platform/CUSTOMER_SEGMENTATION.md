# Customer segmentation

| Segment | Typical flexible assets | Hard constraints | Settlement in the demo tariffs (ASSUMED) | Value driver | Demo persona |
|---|---|---|---|---|---|
| Residential, rooftop solar | Water pump + tank, geyser, washing machine, EV, AC pre-cooling, inverter battery | Tank full, hot water by a set time, EV energy by departure, AC comfort band while occupied | Net metering (UP-IL-RES), net billing (RJ-IL-RES) | Use own solar instead of exporting at ₹2.5; avoid peak ToD | Meena's home (3 kWp) |
| Residential, no solar | Pump, geyser, washing, EV, AC | Same | ToD | Solar-hour ToD discount; DISCOM reward | 150 DT-01 homes (128 without PV) |
| Commercial: retail / office | HVAC zones (thermal mass), cold rooms, EV, battery | Occupancy comfort, cold chain band, contract demand | Net billing + demand charge ₹330/kVA-month (UP-IL-COM) | Demand-charge reduction and solar self-use | Orchid Arcade (PV 120 kWp, battery 100 kWh) |
| Commercial: hospital (safety-constrained) | Non-clinical HVAC zone, pumps, cold room | Critical clinical loads, lifts and emergency systems, backup generator are never controlled; tight bands | Same | Small, safe savings only | Sunrise Clinic |
| Industrial | Air compressor with receiver buffer, cooling-tower pumps, movable batch process, process heating with storage, cold storage, battery | Process lines critical; production volume fixed; contract demand hard | Gross metering + demand charge ₹300/kVA-month (UP-IL-IND) | Demand charge and ToD on movable process loads | Ganga Foods Unit 1 (PV 500 kWp, battery 250 kWh, 700 kVA, 42 t/day) |
| DISCOM | Aggregated consented flexibility per DT | DT rating and operating threshold; programme rules | Programme incentives per verified kWh | Avoided overload, DT ageing, evening purchases; DF obligation compliance | Demo DISCOM (fictional) |
| SLDC | Aggregated flexibility (informational) | Qualification, telemetry, contracts before any dispatch | — | Visibility of the evening ramp | Demo SLDC (fictional) |

## How segments differ in the model

- **Residential**: devices are small. The rebound allowance is 0.25 kW above today's peak. Savings are a few rupees to
  tens of rupees a day. Confidence depends on whether the device's solar-hour energy fits the pessimistic (P10)
  surplus.
- **Commercial**: demand charges make the monthly peak valuable, so the strategy spreads load. Hospital loads tagged
  critical are fixed in the base load.
- **Industrial**: contract demand is a hard constraint (the MILP declares infeasibility rather than breach it).
  Production volume is an input; the view shows energy and cost per tonne.

## Segment evidence used

- AC ownership 13.3 % of Indian households (17 % urban, 4 % rural); cooling ≈ 40 % of household electricity
  [REPORTED: CLASP–BEE 2024 survey of 4,321 households, as recorded in project research].
- ToD required for C&I above 10 kW (2023 Rules); 2026 draft sets 1 Apr 2027 for C&I and 1 Apr 2028 for others [FACT].
- The demo's segment parameters (equipment sizes, hours, production) are ASSUMED and visible on the Equipment page.
