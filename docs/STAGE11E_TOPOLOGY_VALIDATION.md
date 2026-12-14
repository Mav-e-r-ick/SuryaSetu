# Stage 11E — topology validation (Phase F stop gate)

**Status:** IMPLEMENTED — REVIEW CONDITIONS ADDRESSED — READY FOR PROJECT-OWNER ACCEPTANCE

**REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL**

Structural checks: **61**, all passed: **True**. Stop gate: **PASSED**.

Tests: `tests/test_stage11e_topology.py` (30 tests including planted faults) — every brief item 1–23 and every Phase F mutation is covered (see the implementation status for the mapping).

**Coverage limits (independent review F03, F05).** `CityNetwork.validate()` does not detect: residential loads bypassing their DT; homes connected directly to the busbar; rooftop PV bypassing its DT; a facility load attached under another facility's transformer; BESS-1 bypassing BESS-1-TX; removal of a facility tag; an incorrect feeder attachment; a configured power-factor mismatch; a removed transformer rating. The independent review found 9 of 13 planted topology faults undetected and 3 code mutants (reverse-flow limit ignored; tie transfer ignoring healthy-feeder/SS-1 limits; rooftop PV leaves dropped) passing all 53 Stage 11E tests. The built network passed the independent reconstruction; these checks are future engineering work. Not every topology fault is detected.

| Check | Result | Detail |
|---|---|---|
| exactly one external grid root | PASS | ['GRID-33'] |
| every parent exists | PASS | [] |
| every asset type known | PASS | [] |
| every evidence class known | PASS | [] |
| no cycles | PASS |  |
| one primary substation transformer | PASS | ['SS-1'] |
| SS-1: valid parent node or substation | PASS | GRID-33 |
| DT-01: valid parent node or substation | PASS | BR-01 |
| DT-02: valid parent node or substation | PASS | BR-02 |
| DT-03: valid parent node or substation | PASS | BR-03 |
| DT-C1: valid parent node or substation | PASS | PF-1 |
| DT-H1: valid parent node or substation | PASS | PF-2 |
| DT-W1: valid parent node or substation | PASS | PF-1 |
| DT-T1: valid parent node or substation | PASS | PF-2 |
| IND-1-TX1: valid parent node or substation | PASS | IND-1-SS |
| BESS-1-TX: valid parent node or substation | PASS | PF-1 |
| DT-01: path to SS-1 through a primary feeder | PASS | DT-01 -> BR-01 -> FDR-01 -> PF-1 -> SS-1-BUS -> SS-1 -> GRID-33 |
| DT-02: path to SS-1 through a primary feeder | PASS | DT-02 -> BR-02 -> FDR-01 -> PF-1 -> SS-1-BUS -> SS-1 -> GRID-33 |
| DT-03: path to SS-1 through a primary feeder | PASS | DT-03 -> BR-03 -> BR-02 -> FDR-01 -> PF-1 -> SS-1-BUS -> SS-1 -> GRID-33 |
| DT-C1: path to SS-1 through a primary feeder | PASS | DT-C1 -> PF-1 -> SS-1-BUS -> SS-1 -> GRID-33 |
| DT-H1: path to SS-1 through a primary feeder | PASS | DT-H1 -> PF-2 -> SS-1-BUS -> SS-1 -> GRID-33 |
| DT-W1: path to SS-1 through a primary feeder | PASS | DT-W1 -> PF-1 -> SS-1-BUS -> SS-1 -> GRID-33 |
| DT-T1: path to SS-1 through a primary feeder | PASS | DT-T1 -> PF-2 -> SS-1-BUS -> SS-1 -> GRID-33 |
| IND-1-TX1: path to SS-1 through a primary feeder | PASS | IND-1-TX1 -> IND-1-SS -> IND-1-HT -> PF-3 -> SS-1-BUS -> SS-1 -> GRID-33 |
| BESS-1-TX: path to SS-1 through a primary feeder | PASS | BESS-1-TX -> PF-1 -> SS-1-BUS -> SS-1 -> GRID-33 |
| PF-1: parent is the primary busbar | PASS |  |
| PF-2: parent is the primary busbar | PASS |  |
| PF-3: parent is the primary busbar | PASS |  |
| IND-1: has load entities | PASS | 5 |
| IND-1/IND-1-L-CRIT: downstream transformer and feeder path | PASS | tx=IND-1-TX1 |
| IND-1/IND-1-L-PUMP: downstream transformer and feeder path | PASS | tx=IND-1-TX1 |
| IND-1/IND-1-L-COMP: downstream transformer and feeder path | PASS | tx=IND-1-TX1 |
| IND-1/IND-1-L-MOTOR: downstream transformer and feeder path | PASS | tx=IND-1-TX1 |
| IND-1/IND-1-L-AUX: downstream transformer and feeder path | PASS | tx=IND-1-TX1 |
| IND-1: no load connected directly to SS-1/busbar/feeder (bypassing a transformer) | PASS | [] |
| COM-1: has load entities | PASS | 3 |
| COM-1/COM-1-L-BASE: downstream transformer and feeder path | PASS | tx=DT-C1 |
| COM-1/COM-1-L-HVAC: downstream transformer and feeder path | PASS | tx=DT-C1 |
| COM-1/COM-1-L-REFR: downstream transformer and feeder path | PASS | tx=DT-C1 |
| COM-1: no load connected directly to SS-1/busbar/feeder (bypassing a transformer) | PASS | [] |
| HOS-1: has load entities | PASS | 5 |
| HOS-1/HOS-1-L-CRIT: downstream transformer and feeder path | PASS | tx=DT-H1 |
| HOS-1/HOS-1-L-CHVAC: downstream transformer and feeder path | PASS | tx=DT-H1 |
| HOS-1/HOS-1-L-HVAC: downstream transformer and feeder path | PASS | tx=DT-H1 |
| HOS-1/HOS-1-L-LAUN: downstream transformer and feeder path | PASS | tx=DT-H1 |
| HOS-1/HOS-1-L-HW: downstream transformer and feeder path | PASS | tx=DT-H1 |
| HOS-1: no load connected directly to SS-1/busbar/feeder (bypassing a transformer) | PASS | [] |
| WTR-1: has load entities | PASS | 2 |
| WTR-1/WTR-1-L-PUMP: downstream transformer and feeder path | PASS | tx=DT-W1 |
| WTR-1/WTR-1-L-AUX: downstream transformer and feeder path | PASS | tx=DT-W1 |
| WTR-1: no load connected directly to SS-1/busbar/feeder (bypassing a transformer) | PASS | [] |
| DEP-1: has load entities | PASS | 2 |
| DEP-1/DEP-1-L-CHG: downstream transformer and feeder path | PASS | tx=DT-T1 |
| DEP-1/DEP-1-L-AUX: downstream transformer and feeder path | PASS | tx=DT-T1 |
| DEP-1: no load connected directly to SS-1/busbar/feeder (bypassing a transformer) | PASS | [] |
| three residential DTs | PASS | ['DT-01', 'DT-02', 'DT-03'] |
| residential households reconcile to 408 | PASS | {'DT-01': 200, 'DT-02': 128, 'DT-03': 80} |
| no duplicate switching relationships | PASS | [('PF-2', 'DT-H1'), ('PF-1', 'DT-H1')] |
| SEC-PF2: switching endpoints exist | PASS | PF-2 -> DT-H1 |
| TIE-12: switching endpoints exist | PASS | PF-1 -> DT-H1 |
| no disconnected asset | PASS | [] |

## Unmanaged loading (reference day 2020-06-20, default capacities)

| Asset | Status | Peak kW | Limit kW (proxy) | Loading proxy | Overload kWh |
|---|---|---|---|---|---|
| BESS-1-TX | WITHIN_LIMIT | 0.0 | 283.5 | 0.0 % | 0.00 |
| BR-01 | NOT_ASSESSABLE | 145.0 | — | — | — |
| BR-02 | NOT_ASSESSABLE | 183.6 | — | — | — |
| BR-03 | NOT_ASSESSABLE | 60.8 | — | — | — |
| DT-01 | WITHIN_LIMIT | 145.0 | 200.0 | 72.5 % | 0.00 |
| DT-02 | WITHIN_LIMIT | 126.2 | 128.0 | 98.6 % | 0.00 |
| DT-03 | WITHIN_LIMIT | 60.8 | 80.0 | 76.0 % | 0.00 |
| DT-C1 | WITHIN_LIMIT | 256.9 | 450.0 | 57.1 % | 0.00 |
| DT-H1 | WITHIN_LIMIT | 318.1 | 450.0 | 70.7 % | 0.00 |
| DT-T1 | WITHIN_LIMIT | 429.7 | 567.0 | 75.8 % | 0.00 |
| DT-W1 | WITHIN_LIMIT | 158.0 | 360.0 | 43.9 % | 0.00 |
| FDR-01 | OVERLOAD | 315.4 | 265.2 | 118.9 % | 93.31 |
| IND-1-HT | WITHIN_LIMIT | 790.0 | 900.0 | 87.8 % | 0.00 |
| IND-1-SS | NOT_ASSESSABLE | 790.0 | — | — | — |
| IND-1-TX1 | WITHIN_LIMIT | 790.0 | 1,125.0 | 70.2 % | 0.00 |
| PF-1 | WITHIN_LIMIT | 645.7 | 990.0 | 65.2 % | 0.00 |
| PF-2 | WITHIN_LIMIT | 674.8 | 990.0 | 68.2 % | 0.00 |
| PF-3 | WITHIN_LIMIT | 790.0 | 1,080.0 | 73.1 % | 0.00 |
| SS-1 | WITHIN_LIMIT | 1,776.4 | 2,250.0 | 79.0 % | 0.00 |
| SS-1-BUS | NOT_ASSESSABLE | 1,776.4 | — | — | — |

## Power-factor sensitivity of the capacity proxy

| Case | pf at city nodes | Overloaded (unmanaged) |
|---|---|---|
| base | 0.9 | FDR-01 |
| high | 0.95 | FDR-01 |
| low | 0.8 | FDR-01 |

Engine 2 reconciliation: DT baselines vs `Network.day()` max |Δ| 0.0e+00 kW; head vs DT sum 0.0e+00 kW.
