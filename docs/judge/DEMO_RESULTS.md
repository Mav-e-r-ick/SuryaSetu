# Demonstration results (backend-generated)

Generated 2026-12-08 18:33:43 by `python tools/judge_demo.py` from the website's own backend. Every value below is read from `results/submission/demo_results.json`; none is typed by hand.

**Status:** simulation on a representative synthetic distribution network. 88 % household participation is an ASSUMED SCENARIO. Prices are IEX 20 June 2025 replayed against the 20 June 2020 load (non-contemporaneous).

## Run identities

| Step | Run ID | Status |
|---|---|---|
| Stage 13 plan, before the customer's decision | `435bc0ee21aaf4c7` | FEASIBLE |
| After the modelled customer accepts the pump (judge run) | `2bdbb2a7df23e367` | FEASIBLE |
| Standard-mode reference, base preset 40 % | `482bb8275807a2ff` | no plan status (standard mode) |

Pages that returned the judge run ID: household `2bdbb2a7df23e367`, discom `2bdbb2a7df23e367`, procurement `2bdbb2a7df23e367`, impact `2bdbb2a7df23e367`.

## Network feasibility

| Check | Passed | Evidence |
|---|---|---|
| 1 essential and non-scheduled loads served unchanged | yes | max change in any non-scheduled load 1.7e-13 kW; protected-load checks 3 passed |
| 2 household and facility services preserved (stores end no lower than they start / unmanaged) | yes | 351 store and service checks |
| 3 operating-duration / energy requirements met (pumps, EVs) | yes | 0 household pumps or EVs below their unmanaged daily energy |
| 4 customer comfort constraints respected (AC within its 1 K borrow band) | yes | max AC comfort debt 0.220 kWh-thermal (band 0.22) |
| 5 industrial production, inventory and process constraints | yes | 38 inventory checks |
| 6 EV departure energy met | yes | 55 household EVs, 8 depot sessions |
| 7 BESS power and state-of-charge limits | yes | 2 BESS SoC checks |
| 8 every rated asset within its limit in every interval | yes | 15 assets x 96 intervals; max excess 0.0000 kW (tolerance 0.001 kW) |
| 9 no duplicate equipment operation | yes | 0 household devices above their store-loss bound; largest device increase 0.03 kWh |
| 10 energy accounting reconciles | yes | 9 identities; network aggregation error 0.0e+00 kW |

FDR-01: unmanaged overload 93.3 kWh → 0.0 kWh; peak loading 118.9 % → 100.0 % (at its limit in 23 intervals: binding, no overload).

## Energy

| Measure | Value |
|---|---|
| SS-1 evening peak (18:00–23:00) | 1,776 → 1,629 kW |
| SS-1 whole-day peak | 1,776 → 1,673 kW |
| SS-1 daytime peak (09:00–17:00) | 1,621 → 1,664 kW |
| Energy shifted | 1,610 kWh |
| Evening energy removed | 808 kWh |
| Daytime energy added | 977 kWh |
| Net energy change | +1.71 kWh (TIMING SHIFT WITH ADDED ENERGY) |
| Battery losses | 0.33 kWh |

## Money (one reference day; never added together)

| Measure | Value |
|---|---|
| Gross procurement-cost reduction (all energy at DAM) | ₹93,455 → ₹89,382: ₹4,073 |
| Market-position benefit (assumed contracted portfolio) | ₹4,632 |
| DAM / G-DAM / RTM purchases | 10,856 → 10,053 / 363 → 324 / 0 → 0 kWh |
| Contracted conventional energy taken (take-or-pay, sunk) | +331 kWh |
| Battery wear | ₹9 |
| Residential programme cost (daily equivalent) | ₹1,512 |
| Customer rewards paid (R100) | ₹1,542 for 771 verified kWh (cap ₹1,720) |
| Net system value after rewards (market position) | ₹2,867 |
| DISCOM view after programme, BESS and bill changes (upper bound; website figure) | −₹3,990 |
| Procurement reduction minus bill changes only (before programme and BESS costs) | ₹2,023 |
| Society upper bound after programme and BESS costs | −₹1,940 per day-equivalent |
| Trading profit | NOT COMPUTED — no bids, clearing, settlement, exchange fees, transmission charges, deviation treatment or contract costs |

## Modelled customer (DT-02, home 48): water pump

| Measure | Value |
|---|---|
| Normal evening energy | 0.46 kWh |
| Schedule in the judge run | 00:00–00:15, 01:30–02:15, 03:30–03:45, 04:00–04:15, 07:00–07:15, 08:15–08:30, 12:00–12:15, 13:00–14:00, 14:30–14:45 |
| Evening energy after | 0.00 kWh |
| Tank standing loss added | +0.016 kWh |
| Bill effect (ASSUMED ToD tariff) | −₹0.81/day |
| Reward (R100) | ₹0.92 = 0.46 kWh × ₹2.00 × 1.00 |

## Carbon (two methods; neither marginal)

| Method | Change | Basis |
|---|---|---|
| Average factor | +1.2 kg CO₂/day (INCREASE) | CEA CO2 baseline database v21, weighted average 0.710 tCO2/MWh |
| Time-specific grid factor | -147.2 kg CO₂/day (DECREASE) | Grid-India 15-min generation mix, 20 Jun 2026 (same calendar date as the 2020 load day) × ASSUMED per-source factors (suryasetu.gridfeeds) |
| Marginal | NOT_COMPUTED | |
| Avoided curtailment | NOT_COMPUTED: no curtailment data; solar-hour alignment is not avoided curtailment | |

## Non-delivery comparison (explicit assumptions, not probabilities)

| Scenario | Overloaded assets | Overload kWh | Market-position benefit | RTM purchase | Verified kWh | Rewards paid |
|---|---|---|---|---|---|---|
| R100 | none | 0.0 | ₹4,632 | 0 kWh (₹0) | 771 | ₹1,542 |
| R25 | FDR-01 | 65.6 | ₹1,182 | 0 kWh (₹0) | 193 | ₹0 |
| ACCEPT_FAIL | FDR-01 | 93.3 | −₹395 | 1,607 kWh (₹5,027) | 0 | ₹0 |

R25 pays no rewards because its net system value is negative, so the budget cap is zero.
