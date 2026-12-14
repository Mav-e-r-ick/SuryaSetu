# Stage 11E — complete-city optimisation

**Status:** IMPLEMENTED — REVIEW CONDITIONS ADDRESSED — READY FOR PROJECT-OWNER ACCEPTANCE

**REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL**

Primary experiment: the complete city (408 homes on DT-01/02/03, IND-1, COM-1, HOS-1, WTR-1, DEP-1, PV, BESS-1) optimised simultaneously with every transformer, feeder and substation limit enforced. Price basis P-DAM (IEX DAM 2025-06-20, internal; non-contemporaneous with the 2020 load). Planning-level: expected conditions, perfect foresight within the day (A11E-09).

## Restoration warning (review finding F01 MAJOR, F02)

> **The full-city economic schedule is not automatically restoration-feasible. It is feasible under normal-operation limits but can reduce emergency hospital transfer capability. No Stage 11E resilience or restoration claim is justified from the optimised schedule.**

| Schedule | DT-H1 peak kW | TIE-12 limit kW | Blocks above tie | Tie excess kWh | PF-1 + DT-H1 peak kW | PF-1 limit kW | Blocks above PF-1 | PF-1 excess kWh | PF-1 max excess kW | BESS-1 charging in those blocks kW | Hospital-first transfer |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S0 | 318.1 | 360 | 0: — | 0.0 | 902.4 | 990 | 0: — | 0.0 | 0.0 | — | feasible |
| S6 | 395.0 | 360 | 6: 10:00, 10:15, 11:15, 12:45, 13:00, 13:15 | 26.8 | 1,149.7 | 990 | 4: 12:30, 12:45, 13:00, 13:15 | 129.6 | 159.7 | 250, 250, 250, 250 | **INFEASIBLE** |
| S8 | 395.0 | 360 | 8: 10:00, 10:15, 11:15, 12:00, 12:30, 12:45, 13:15, 13:30 | 49.6 | 980.5 | 990 | 0: — | 0.0 | 0.0 | — | **INFEASIBLE** |

Transfer of DT-H1 onto PF-1 through TIE-12 after a PF-2 fault (TIE-12 400 kVA × 0.9 = 360 kW; PF-1 1,100 kVA × 0.9 = 990 kW). The price objective runs the hospital's non-critical loads (discretionary HVAC, laundry, water heating) at their maxima in the cheapest midday blocks, raising DT-H1 above the tie rating in 6 blocks; in 4 of the midday blocks BESS-1 is charging at 250 kW on PF-1, which removes the healthy-feeder headroom the transfer needs (max excess 159.7 kW). A hospital-only constraint would therefore not be enough.

Check basis: Stage 11E: whole-day envelope on expected schedules (more conservative in time coverage). Stage 11B GridModel: outage-window transfer check. Neither validates switching, protection or field restoration.

**Prerequisite for any pilot, operational use or resilience claim (NOT_IMPLEMENTED — FUTURE PREREQUISITE):** (A) pre-outage emergency transferable-load reserve: protect TIE-12 capacity, healthy PF-1 headroom, the critical restoration load and an operating margin in every block; or (B) post-fault recourse feasibility: show non-essential loads can be rescheduled or shed within the switching delay and service limits. A hospital-only constraint is insufficient (PF-1 headroom also binds); the reviewer's post-fault re-dispatch result is not an implemented capability; NOT_IMPLEMENTED - FUTURE PREREQUISITE for any pilot or resilience claim.


## Key findings

1. **Complete-city procurement benefit ₹7,815/day** (P-DAM 2025-06-20, net of battery wear) with every service constraint met and every normal-operation network limit respected (not restoration-feasible: see the warning above); the unmanaged FDR-01 head overload (93.3 kWh) is removed. Net energy rises 52.7 kWh (household store decay and battery losses): the city shifts 3,273 kWh, it does not save energy.
2. **Value is concentrated in facilities with large declared inventories**: IND-1, DEP-1, WTR-1 and BESS-1 (Shapley shares in the cross-sector results). The 408 homes add ₹650/day alone, and to do so the household ACs spend 1,145 K·h inside their 1 K borrow band (allowed by Engine 2's comfort model, but a real comfort cost that is not valued).
3. **Price-optimal dispatch creates a new substation peak**: SS-1 1,776 → 2,060 kW (within its 2,250 kW proxy limit). Capping SS-1 at its unmanaged peak (S8) costs only ₹50/day; the minimum achievable peak is 1,427 kW at ₹2,658/day.
4. **Coordination value is zero on the unstressed network** (independent ₹7,815 = integrated ₹7,815): no shared limit binds and the objective is additive. **Under congestion the robust finding is physical**: independently optimised schedules overload the network by 798.8 kWh together, the integrated schedule by 0. The ₹443.37/day coordination value is convention-dependent (network-aware standalone runs each bear part of the shared pre-existing overload); a network-blind convention gives ≈ ₹-430/day with 1,299.8 kWh combined overload.
5. **Restoration**: the economic schedule is not automatically restoration-feasible — see the restoration warning above (TIE-12 and healthy PF-1 limits both exceeded under S6; tie exceeded under S8). No resilience or restoration claim is made from Stage 11E.
6. **Three perspectives, none of them profit** (S6): operating procurement benefit net of throughput wear ₹7,815/day; society resource-value upper bound after annualised residential programme (₹1,661) and BESS (₹4,501) costs ₹2,361/day-equivalent; DISCOM position after retail bill changes ₹-744/day-equivalent. Facility programme costs are NOT_COMPUTED, so both net figures are upper bounds; no whole-city commercial profit has been demonstrated. BESS-1 adds ₹659/day of operating value against ≈ ₹4,501/day annualised cost (not lifecycle profitability).
7. **The reference day is a low-spread day**: the fixed S6 schedule priced on 276 May–July DAM days averages ₹13,257/day (price-only replay; re-optimising each day adds more). Flat prices give ≈ ₹0.

## Verification scope, margins and energy decomposition (review F03–F05, F09, F13, F14)

- The project verifier (`accounting.verify`) re-simulates stores, terminal inventories, EV energy, BESS SoC and protected loads for all 318 cases. It does **not** assert network limits (its network item only reports overloads); network loading is computed and reported by `metrics`/`check_limits`. The independent review rebuilt the network aggregation and checked all 318 cases including the network (0 issues).
- The topology stop gate does not detect every topology fault (see `docs/STAGE11E_TOPOLOGY_VALIDATION.md`); the built network passed the independent reconstruction.
- **Zero-margin assets in S6:** FDR-01 265.2 / 265.2 kW (24 blocks ≥ 99.9 %); IND-1-HT 900.0 / 900.0 kW (38 blocks ≥ 99.9 %). Both have zero modelled operating margin (15-minute average active-power proxy, perfect foresight); neither has a safe operational reserve.
- **S6 net energy +52.71 kWh** = household AC decay 27.20 + household pump losses 0.88 + BESS losses 24.63 + facility stores 0.00 + EVs 0.00 kWh. facility thermal and tank stores are lossless by model construction (draw independent of stored state); not evidence that real facility storage is lossless.
- Household EVs: cyclic same-day energy within availability windows; no physical SoC or explicit departure-time state is tracked; 19 of 61 have two availability windows.


## Strategy comparison (P-DAM)

| S | Strategy | Procurement ₹ | Benefit net of wear ₹ | SS-1 peak kW | PF-1/2/3 peak kW | DT-01/02/03 peak kW | Overload kWh | Shifted kWh | Net kWh | BESS losses kWh | Max rebound kW | New daytime peaks | Wear ₹ | ΔCO₂ kg | Runtime s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S0 | Unmanaged complete city | 93,455 | 0 | 1,776.4 | 646/675/790 | 145/126/61 | 93.31 | 0 | 0.0 | 0.0 | 0 | none | 0 | 0.0 | 0.0 |
| S1 | Independent local optimisation of each group (applied together) | 84,933 | 7,815 | 2,059.7 | 781/764/900 | 131/113/56 | 0.00 | 3,273 | 52.7 | 24.6 | 704 | BESS-1-TX, DT-01, DT-02, DT-03, DT-C1, DT-H1, FDR-01, IND-1-HT, IND-1-TX1, PF-1, PF-2, PF-3, SS-1 | 708 | 37.4 | — |
| S2 | Residential-only | 92,806 | 650 | 1,756.9 | 624/675/790 | 131/113/56 | 0.00 | 284 | 28.1 | 0.0 | 118 | DT-01, DT-02, DT-03, FDR-01, PF-1, SS-1 | 0 | 19.9 | 3.2 |
| S3 | Facility-only (no BESS) | 86,949 | 6,506 | 1,928.8 | 650/764/900 | 145/126/61 | 93.31 | 2,794 | 0.0 | 0.0 | 586 | DT-C1, DT-H1, IND-1-HT, IND-1-TX1, PF-1, PF-2, PF-3, SS-1 | 0 | 0.0 | 0.2 |
| S4 | Cross-sector, all customer sectors, no BESS | 86,300 | 7,156 | 1,960.8 | 660/764/900 | 131/116/57 | 0.00 | 3,045 | 28.1 | 0.0 | 603 | DT-01, DT-02, DT-03, DT-C1, DT-H1, FDR-01, IND-1-HT, IND-1-TX1, PF-1, PF-2, PF-3, SS-1 | 0 | 19.9 | 4.0 |
| S5 | Cross-sector with PV and BESS (hospital not coordinated; Group F) | 85,294 | 7,454 | 1,964.7 | 781/684/900 | 130/115/56 | 0.00 | 3,025 | 52.7 | 24.6 | 609 | BESS-1-TX, DT-01, DT-02, DT-03, DT-C1, FDR-01, IND-1-HT, IND-1-TX1, PF-1, PF-3, SS-1 | 708 | 37.4 | 4.1 |
| S6 | Complete-city price-aware | 84,933 | 7,815 | 2,059.7 | 781/764/900 | 130/115/56 | 0.00 | 3,273 | 52.7 | 24.6 | 704 | BESS-1-TX, DT-01, DT-02, DT-03, DT-C1, DT-H1, FDR-01, IND-1-HT, IND-1-TX1, PF-1, PF-2, PF-3, SS-1 | 708 | 37.4 | 4.1 |
| S7 | Complete-city renewable-price-aware (min PV export within 0.1 % of optimal cost) | 84,966 | 7,782 | 2,059.7 | 781/764/900 | 130/112/56 | 0.00 | 3,181 | 52.7 | 24.6 | 704 | BESS-1-TX, DT-01, DT-02, DT-03, DT-C1, DT-H1, FDR-01, IND-1-HT, IND-1-TX1, PF-1, PF-2, PF-3, SS-1 | 708 | 37.4 | 7.4 |
| S8 | Complete-city peak and price (cost-min with SS-1 peak ≤ unmanaged peak; Pareto in full_city.json) | 84,983 | 7,765 | 1,776.4 | 660/753/900 | 131/112/56 | 0.00 | 3,229 | 51.9 | 24.6 | 540 | BESS-1-TX, DT-01, DT-02, DT-03, DT-C1, DT-H1, FDR-01, IND-1-HT, IND-1-TX1, PF-1, PF-2, PF-3, SS-1 | 708 | 36.8 | 3.8 |

## Same strategies under the public price bases

**P-TOD (ASSUMED shape, mean ₹4.25):** S1 ₹3,205; S2 ₹294; S3 ₹2,910; S4 ₹3,205; S5 ₹3,076; S6 ₹3,205; S7 ₹3,144; S8 ₹3,205.

**P-FLAT (₹4.25):** S1 ₹-1; S2 ₹-1; S3 ₹-0; S4 ₹-1; S5 ₹-1; S6 ₹-1; S7 ₹-1; S8 ₹-1.

## Congested network (City PoC scenario S1_head: SS-1 1,850 kVA, PF-1 680 kVA)

| S | Strategy | Procurement ₹ | Benefit net of wear ₹ | SS-1 peak kW | PF-1/2/3 peak kW | DT-01/02/03 peak kW | Overload kWh | Shifted kWh | Net kWh | BESS losses kWh | Max rebound kW | New daytime peaks | Wear ₹ | ΔCO₂ kg | Runtime s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S0 | Unmanaged complete city | 93,455 | 0 | 1,776.4 | 646/675/790 | 145/126/61 | 279.94 | 0 | 0.0 | 0.0 | 0 | none | 0 | 0.0 | 0.0 |
| S1 | Independent local optimisation of each group (applied together) | 85,479 | 7,255 | 2,059.7 | 781/757/900 | 131/114/58 | 798.79 | 3,240 | 80.2 | 25.1 | 704 | BESS-1-TX, DT-01, DT-02, DT-03, DT-C1, DT-H1, FDR-01, IND-1-HT, IND-1-TX1, PF-1, PF-2, PF-3, SS-1 | 722 | 56.9 | — |
| S2 | Residential-only | 92,902 | 553 | 1,722.9 | 590/675/790 | 131/114/58 | 45.07 | 272 | 55.1 | 0.0 | 118 | DT-01, DT-02, DT-03, FDR-01, PF-1, SS-1 | 0 | 39.1 | 3.3 |
| S3 | Facility-only (no BESS) | 86,978 | 6,477 | 1,665.0 | 612/706/900 | 145/126/61 | 93.31 | 2,706 | 0.0 | 0.0 | 456 | DT-C1, DT-H1, IND-1-HT, IND-1-TX1, PF-2, PF-3, SS-1 | 0 | 0.0 | 0.1 |
| S4 | Cross-sector, all customer sectors, no BESS | 86,355 | 7,100 | 1,665.0 | 612/715/900 | 131/111/56 | 0.00 | 2,921 | 29.0 | 0.0 | 479 | DT-01, DT-02, DT-03, DT-C1, DT-H1, FDR-01, IND-1-HT, IND-1-TX1, PF-2, PF-3, SS-1 | 0 | 20.6 | 3.4 |
| S5 | Cross-sector with PV and BESS (hospital not coordinated; Group F) | 85,370 | 7,377 | 1,665.0 | 612/677/900 | 130/111/56 | 0.00 | 2,965 | 52.6 | 24.6 | 479 | BESS-1-TX, DT-01, DT-02, DT-03, DT-C1, FDR-01, IND-1-HT, IND-1-TX1, PF-3, SS-1 | 708 | 37.4 | 2.7 |
| S6 | Complete-city price-aware | 85,050 | 7,698 | 1,665.0 | 612/682/900 | 130/109/57 | 0.00 | 3,117 | 52.8 | 24.6 | 479 | BESS-1-TX, DT-01, DT-02, DT-03, DT-C1, DT-H1, FDR-01, IND-1-HT, IND-1-TX1, PF-2, PF-3, SS-1 | 708 | 37.5 | 3.2 |
| S7 | Complete-city renewable-price-aware (min PV export within 0.1 % of optimal cost) | 85,083 | 7,665 | 1,665.0 | 612/702/900 | 131/110/56 | 0.00 | 3,085 | 44.4 | 24.6 | 479 | BESS-1-TX, DT-01, DT-02, DT-03, DT-C1, DT-H1, FDR-01, IND-1-HT, IND-1-TX1, PF-2, PF-3, SS-1 | 708 | 31.5 | 7.5 |
| S8 | Complete-city peak and price (cost-min with SS-1 peak ≤ unmanaged peak; Pareto in full_city.json) | 85,050 | 7,698 | 1,665.0 | 612/687/900 | 131/111/56 | 0.00 | 3,117 | 52.8 | 24.6 | 479 | BESS-1-TX, DT-01, DT-02, DT-03, DT-C1, DT-H1, FDR-01, IND-1-HT, IND-1-TX1, PF-2, PF-3, SS-1 | 708 | 37.5 | 3.3 |

## Peak–price Pareto (P-DAM)

Minimum achievable SS-1 peak 1,427.0 kW (value ₹2,658); cost-optimal schedule peak 2,059.7 kW (₹7,815). epsilon-constraint: minimise cost subject to SS-1 peak <= cap.

| SS-1 cap kW | SS-1 peak kW | Benefit ₹/day | Net kWh |
|---|---|---|---|
| 1,427.5 | 1,427.5 | 2,710 | 0.2 |
| 1,517.8 | 1,517.8 | 6,529 | 23.1 |
| 1,608.1 | 1,608.1 | 7,538 | 41.9 |
| 1,698.5 | 1,698.5 | 7,723 | 52.6 |
| 1,788.8 | 1,788.8 | 7,771 | 51.9 |
| 1,879.1 | 1,879.1 | 7,806 | 52.4 |
| 1,969.4 | 1,969.4 | 7,812 | 52.6 |
| 2,059.7 | 2,059.7 | 7,815 | 52.7 |

## Price replay

- PRICE-ONLY REPLAY (schedule optimised for 2025-06-20 DAM, fixed): 276 May–July DAM days 2023-25; mean ₹13,257, median ₹14,355, P10–P90 ₹6,698–16,836, negative on 0.0 % of days.
- RE-OPTIMISED OPERATING-DAY REPLAY (same 2020 load, each day's DAM): 8 sampled days; mean ₹13,081 re-optimised vs ₹11,463 with the fixed schedule.
- Multi-day simulation: NOT_COMPUTED (no representative-year city simulation; brief Phase R).

## Bounded sensitivity (complete city, cost objective)

| Case | Benefit ₹/day | Notes |
|---|---|---|
| P-DAM-2023 | 17,307 |  |
| P-DAM-2024 | 14,215 |  |
| P-FLAT | -1 | net_kwh=0.2; ss1_peak=1,835.9 |
| P-GDAM | 6,028 | net_kwh=58.6; ss1_peak=2,201.7 |
| P-RTM | 5,072 | net_kwh=27.0; ss1_peak=2,207.2 |
| P-TOD | 3,205 | net_kwh=3.9; ss1_peak=1,974.2 |
| ind1_tx_1000kva | 7,815 | ind1_tx1_loading_pct=100.0; overloads=[] |
| power_factor_0.8 | 6,200 | overloads=[]; ss1_peak=2,000.0 |
| power_factor_0.95 | 8,079 | overloads=[]; ss1_peak=2,109.7 |

## Reliability checks on the completed hierarchy

| Failed asset | Transformers de-energised | Facilities affected | Households |
|---|---|---|---|
| BESS-1-TX | BESS-1-TX | BESS-1 | 0 |
| DT-01 | DT-01 | — | 200 |
| DT-02 | DT-02 | — | 128 |
| DT-03 | DT-03 | — | 80 |
| DT-C1 | DT-C1 | COM-1 | 0 |
| DT-H1 | DT-H1 | HOS-1 | 0 |
| DT-T1 | DT-T1 | DEP-1 | 0 |
| DT-W1 | DT-W1 | WTR-1 | 0 |
| FDR-01 | DT-01, DT-02, DT-03 | — | 408 |
| IND-1-HT | IND-1-TX1 | IND-1 | 0 |
| IND-1-TX1 | IND-1-TX1 | IND-1 | 0 |
| PF-1 | BESS-1-TX, DT-01, DT-02, DT-03, DT-C1, DT-W1 | BESS-1, COM-1, WTR-1 | 408 |
| PF-2 | DT-H1, DT-T1 | DEP-1, HOS-1 | 0 |
| PF-3 | IND-1-TX1 | IND-1 | 0 |
| SS-1 | BESS-1-TX, DT-01, DT-02, DT-03, DT-C1, DT-H1, DT-T1, DT-W1, IND-1-TX1, SS-1 | BESS-1, COM-1, DEP-1, HOS-1, IND-1, WTR-1 | 408 |

- S0-P-DAM: DT-H1 + DT-T1: INFEASIBLE (transferred peak 675 kW vs tie 360 kW; limit exceeded); DT-H1 only (hospital first): feasible (transferred peak 318 kW vs tie 360 kW)
- S6-P-DAM: DT-H1 + DT-T1: INFEASIBLE (transferred peak 764 kW vs tie 360 kW; limit exceeded); DT-H1 only (hospital first): INFEASIBLE (transferred peak 395 kW vs tie 360 kW; limit exceeded)
- S8-P-DAM: DT-H1 + DT-T1: INFEASIBLE (transferred peak 753 kW vs tie 360 kW; limit exceeded); DT-H1 only (hospital first): INFEASIBLE (transferred peak 395 kW vs tie 360 kW; limit exceeded)

topology-level checks only: no relay operation, short-circuit, protection coordination or utility restoration validation. Stage 11B reliability results are unchanged and not re-run.

## Mandatory final comparison table (reference day, P-DAM)

| Metric | Unmanaged city | Independent optimisation | Cross-sector optimisation | Full-city optimisation |
|---|---:|---:|---:|---:|
| Total city peak (SS-1 import, kW) | 1,776.4 | 2,059.7 | 1,960.8 | 2,059.7 |
| Primary substation peak (kW / loading proxy) | 1,776.4 kW / 79.0 % | 2,059.7 kW / 91.5 % | 1,960.8 kW / 87.1 % | 2,059.7 kW / 91.5 % |
| PF-1 peak | 645.7 kW / 65.2 % | 781.1 kW / 78.9 % | 660.5 kW / 66.7 % | 781.1 kW / 78.9 % |
| PF-2 peak | 674.8 kW / 68.2 % | 764.0 kW / 77.2 % | 764.0 kW / 77.2 % | 764.0 kW / 77.2 % |
| PF-3 peak | 790.0 kW / 73.1 % | 900.0 kW / 83.3 % | 900.0 kW / 83.3 % | 900.0 kW / 83.3 % |
| DT-01 peak/loading | 145.0 kW / 72.5 % | 131.0 kW / 65.5 % | 131.0 kW / 65.5 % | 129.9 kW / 64.9 % |
| DT-02 peak/loading | 126.2 kW / 98.6 % | 113.0 kW / 88.2 % | 116.2 kW / 90.8 % | 115.2 kW / 90.0 % |
| DT-03 peak/loading | 60.8 kW / 76.0 % | 56.3 kW / 70.3 % | 56.6 kW / 70.7 % | 55.9 kW / 69.9 % |
| Facility transformer overload (kWh) | 0.00 | 0.00 | 0.00 | 0.00 |
| Residential shifted energy (kWh) | 0 (not optimised) | 284.1 | 284.1 | 284.1 |
| Industrial shifted energy (kWh) | 0 (not optimised) | 1,134.3 | 1,134.3 | 1,134.3 |
| Commercial shifted energy (kWh) | 0 (not optimised) | 525.7 | 525.7 | 525.7 |
| Hospital flexible energy shifted (kWh) | 0 (not optimised) | 372.3 | 372.3 | 372.3 |
| Water pumping shifted energy (kWh) | 0 (not optimised) | 636.8 | 636.8 | 636.8 |
| EV charging shifted energy (kWh) | 0 (not optimised) | 1,306.9 | 1,306.9 | 1,306.9 |
| PV utilisation (local absorption) | 74.0 % | 82.8 % | 82.8 % | 82.8 % |
| BESS losses (kWh) | 0.0 | 24.6 | 0.0 | 24.6 |
| Net city energy change (kWh) | 0.0 | 52.7 | 28.1 | 52.7 |
| Rebound peak (max kW above unmanaged outside 18-23, any level) | 0.0 | 704.2 | 603.4 | 704.2 |
| DISCOM procurement cost (₹/day, P-DAM) | 93,455 | 84,933 | 86,300 | 84,933 |
| Operating procurement benefit net of battery wear (₹/day) | 0 | 7,815 | 7,156 | 7,815 |
| Net benefit — society resource-value UPPER BOUND (₹/day-eq.: gross procurement − annualised residential programme − annualised BESS; wear not deducted twice; facility programme cost NOT_COMPUTED) | 0 | NOT_COMPUTED (combined independent schedules: costs not attributed) | 5,495 | 2,361 |
| DISCOM position UPPER BOUND (₹/day-eq.: after retail bill changes, programme and BESS; facility programme cost NOT_COMPUTED) | 0 | NOT_COMPUTED (combined independent schedules: costs not attributed) | 2,390 | -744 |
| Customer comfort / service | all hard constraints met (verified); household AC uses its 1 K borrow band for 0.0 K·h in total (0.0 K·h per AC) | all hard constraints met (verified); household AC uses its 1 K borrow band for 1,142.5 K·h in total (6.6 K·h per AC) | all hard constraints met (verified); household AC uses its 1 K borrow band for 1,142.5 K·h in total (6.6 K·h per AC) | all hard constraints met (verified); household AC uses its 1 K borrow band for 1,144.5 K·h in total (6.6 K·h per AC) |
| Emissions change (kg CO₂/day, CEA 0.710) | 0.0 | 37.4 | 19.9 | 37.4 |

## Final research questions

1. **Total flexible capacity across all 408 homes.** 173 ACs, 185 pumps and 61 EVs in 234 homes (all enrolled, ASSUMED). Residential alone shifts 284.1 kWh on the day, removing 143.6 kWh from 18:00–23:00, at +28.1 kWh net.
2. **How much DT-01, DT-02 and DT-03 can each shift.** DT-01: 113.2 kWh shifted, net 35.7 kWh; DT-02: 108.5 kWh shifted, net 27.7 kWh; DT-03: 50.1 kWh shifted, net 16.5 kWh (each standalone, price-only).
3. **Industrial flexibility at IND-1.** 1,134.3 kWh shifted at zero net energy within the configured tank, receiver, shift-window and quota limits (ASSUMED process parameters; protected 420 kW never moved); ₹2,814/day.
4. **Commercial flexibility at COM-1.** 525.7 kWh shifted inside the comfort and cold-room bands; ₹342/day.
5. **What HOS-1 can safely shift.** only non-critical loads (discretionary HVAC, laundry, hot water): 372.3 kWh; critical 150 kW and critical HVAC 60 kW unchanged in every case (verified); ₹361/day.
6. **How much pumping WTR-1 can move.** 636.8 kWh with the reservoir above 30 % and ending at least as full as today's control; ₹659/day.
7. **How much EV charging DEP-1 can shift.** 1,306.9 kWh within the overnight sessions; no vehicle is at the depot during 09:00–17:00, so none of it can move into solar hours; ₹2,329/day.
8. **Usable PV and BESS contribution.** PV is fixed generation: local utilisation 74.0 % unmanaged → 82.8 % in S6 (S7 maximises it). BESS-1 alone ₹659/day net of wear, 24.6 kWh losses.
9. **Sector with the highest procurement value.** industrial (standalone).
10. **Sector with the largest peak reduction.** industrial (lowest SS-1 peak when optimised alone for cost; see individual peak-only cases for each asset's own peak).
11. **Sector providing the most flexibility in solar-rich hours.** industrial (largest energy added in 09:00–17:00).
12. **Sector whose constraints most restrict optimisation.** transport and residential: vehicles and household EVs are away in solar hours, and AC pre-cooling is limited to hours when the household's AC is already on (only_when_on) with store decay; the FDR-01 head limit binds for the residential feeder.
13. **Value of each tested combination.** see `docs/STAGE11E_CROSS_SECTOR_RESULTS.md` (table).
14. **Additional value from cross-sector coordination.** with the default (unstressed) capacities: integrated ₹7,815 vs sum of standalone ₹7,815: ₹-0/day — none, because no shared network limit binds and the cost objective is additive. Under congestion (S1_head) the robust result is physical: the independent schedules overload the network by 798.8 kWh together and the integrated schedule does not; the ₹443/day value is convention-dependent (network-blind standalone convention ≈ −₹430/day).
15. **Complete-city result.** S6 ₹7,815/day procurement benefit net of wear; SS-1 peak 1,776.4 → 2,059.7 kW; overloads: none.
16. **Does coordination create a new peak elsewhere.** BESS-1-TX: 0 → 250 kW; DT-C1: 257 → 343 kW; DT-H1: 318 → 395 kW; DT-T1: 430 → 444 kW; IND-1-HT: 790 → 900 kW; IND-1-TX1: 790 → 900 kW; PF-1: 646 → 781 kW; PF-2: 675 → 764 kW; PF-3: 790 → 900 kW; SS-1: 1,776 → 2,060 kW
17. **Net energy change after terminal restoration.** 52.7 kWh (TIMING SHIFT WITH ADDED ENERGY); storage ends at least as full as unmanaged.
18. **Daily DISCOM procurement benefit.** ₹8,522 gross procurement reduction (P-DAM); ₹5,418 after retail bill changes; ₹-744/day-equivalent after programme and BESS annualised costs (upper bound; facility programme NOT_COMPUTED).
19. **Cost of operating the programme.** residential programme ₹1,661/day-equivalent (₹592–4,799); BESS-1 ₹4,501/day; facility programme NOT_COMPUTED: no facility control-programme cost data in the Stage 11D registry.
20. **Does BESS improve complete-city economics.** S6 with BESS ₹7,815 vs S4 without ₹7,156: operating increment ₹659/day against ₹4,501/day annualised availability cost.
21. **Does integrated coordination outperform independent optimisation.** not on the unstressed network (₹-0.0/day difference); on the congested network it produces a feasible schedule where the independent schedules overload PF-1, SS-1; its ₹443/day value margin is convention-dependent.
22. **Candidates for a controlled pilot.** WTR-1 (reservoir), DEP-1 overnight smart charging, BESS-1 and COM-1 HVAC/refrigeration: flexibility rests on simple measurable inventories; IND-1 only after process engineers confirm the tank, receiver and quota parameters; residential via the existing Engine 2 pilot design.
23. **What must still be physically validated.** facility ratings and internal supply (IND-1 transformer count), real process and building parameters, voltage/phase/protection, household participation and comfort acceptance, forecast error and realised execution, contemporaneous prices.
24. **Transformers and substations in the final model.** 10 transformers (1 primary substation, 3 residential, 5 facility, 1 BESS); 1 primary substation; 1 consumer substation; 0 separately configured distribution substations.
25. **Existing vs synthetic.** existing configured: SS-1, DT-01/02/03, DT-C1, DT-H1, DT-W1, DT-T1, BESS-1-TX, IND-1-HT; SYNTHETIC: SS-1-BUS, IND-1-SS, IND-1-TX1 and all 11 buses (A11E-01…06).
26. **Full supply path from SS-1 to each facility.** BESS-1: SS-1 → SS-1-BUS → PF-1 → BESS-1-TX → BESS-1-LV → BESS-1; COM-1: SS-1 → SS-1-BUS → PF-1 → DT-C1 → COM-1-LV → COM-1-L-BASE; DEP-1: SS-1 → SS-1-BUS → PF-2 → DT-T1 → DEP-1-LV → DEP-1-L-CHG; HOS-1: SS-1 → SS-1-BUS → PF-2 → DT-H1 → HOS-1-LV → HOS-1-ESS → HOS-1-L-CRIT; IND-1: SS-1 → SS-1-BUS → PF-3 → IND-1-HT → IND-1-SS → IND-1-TX1 → IND-1-LV → IND-1-L-CRIT; WTR-1: SS-1 → SS-1-BUS → PF-1 → DT-W1 → WTR-1-LV → WTR-1-L-PUMP
27. **Limiting network asset under the best schedule.** FDR-01 and IND-1-HT, both at 100 % loading proxy in S6 (zero modelled margin); under a PF-2 fault, TIE-12 and the healthy PF-1 feeder limit the hospital transfer.
