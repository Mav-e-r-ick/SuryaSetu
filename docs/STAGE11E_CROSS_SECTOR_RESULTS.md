# Stage 11E — cross-sector results and value of coordination

**Status:** IMPLEMENTED — REVIEW CONDITIONS ADDRESSED — READY FOR PROJECT-OWNER ACCEPTANCE

**REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL**

Coordination value = integrated value (simultaneous LP of the same groups) − sum of each group's value optimised alone (others unmanaged). Both sides use the same price, counterfactual, constraints, terminal inventories and topology. The 'independent combined' column applies the separately optimised schedules together and re-checks the network.

| Combination | Integrated ₹/day | Sum of standalone ₹/day | Coordination value ₹/day | Independent combined ₹/day | Independent combined overloads | SS-1 peak independent | SS-1 peak integrated | New peaks (integrated) |
|---|---|---|---|---|---|---|---|---|
| commercial+bess | 1,001 | 1,001 | -0 | 1,001 | FDR-01 | 1,777.9 | 1,777.9 | SS-1, DT-C1, BESS-1-TX |
| industrial+bess | 3,473 | 3,473 | 0 | 3,473 | FDR-01 | 1,731.0 | 1,731.0 | PF-3, IND-1-HT, IND-1-TX1, BESS-1-TX |
| industrial+commercial | 3,156 | 3,156 | 0 | 3,156 | FDR-01 | 1,823.1 | 1,823.1 | SS-1, PF-3, DT-C1, IND-1-HT, IND-1-TX1 |
| industrial+municipal | 3,473 | 3,473 | 0 | 3,473 | FDR-01 | 1,805.0 | 1,805.0 | SS-1, PF-3, IND-1-HT, IND-1-TX1 |
| pv+bess | 659 | 659 (cost-only) | PV local utilisation 74.0 % → 74.0 % | — | — | — | — | — |
| pv+ev_depot | 2,325 | 2,329 (cost-only) | PV local utilisation 74.0 % → 74.0 % | — | — | — | — | — |
| pv+industrial | 2,798 | 2,814 (cost-only) | PV local utilisation 74.0 % → 74.0 % | — | — | — | — | — |
| pv+residential | 644 | 650 (cost-only) | PV local utilisation 74.0 % → 74.0 % | — | — | — | — | — |
| residential+commercial | 992 | 992 | 0 | 992 | none | 1,756.9 | 1,756.9 | PF-1, DT-C1 |
| residential+hospital | 1,011 | 1,011 | 0 | 1,011 | none | 1,754.5 | 1,754.5 | PF-2, DT-H1 |
| residential+industrial | 3,464 | 3,464 | -0 | 3,464 | none | 1,745.0 | 1,745.0 | PF-3, IND-1-HT, IND-1-TX1 |
| residential+municipal | 1,309 | 1,309 | 0 | 1,309 | none | 1,754.7 | 1,754.7 | none |
| residential+transport | 2,979 | 2,979 | 0 | 2,979 | none | 1,825.8 | 1,825.8 | SS-1, PF-2, DT-T1 |
| transport+bess | 2,988 | 2,988 | 0 | 2,988 | FDR-01 | 1,811.8 | 1,811.8 | SS-1, PF-2, DT-T1, BESS-1-TX |
| A_residential+commercial | 992 | 992 | 0 | 992 | none | 1,756.9 | 1,756.9 | PF-1, DT-C1 |
| B_residential+transport | 2,979 | 2,979 | 0 | 2,979 | none | 1,825.8 | 1,825.8 | SS-1, PF-2, DT-T1 |
| C_industrial+municipal | 3,473 | 3,473 | 0 | 3,473 | FDR-01 | 1,805.0 | 1,805.0 | SS-1, PF-3, IND-1-HT, IND-1-TX1 |
| D_industry+commercial+residential | 3,806 | 3,806 | -0 | 3,806 | none | 1,837.1 | 1,837.1 | SS-1, PF-1, PF-3, DT-C1, IND-1-HT, IND-1-TX1 |
| E_renewable+flexible_loads | 6,763 | 6,763 | 0 | 6,763 | none | 1,798.0 | 1,880.7 | SS-1, PF-1, PF-2, PF-3, DT-C1, DT-T1, IND-1-HT, IND-1-TX1 |
| F_renewable+bess+flexible_loads | 7,423 | 7,422 | 1 | 7,422 | none | 1,985.6 | 1,964.7 | SS-1, PF-1, PF-2, PF-3, DT-C1, DT-T1, IND-1-HT, IND-1-TX1, BESS-1-TX |
| G_critical_service_aware_city | 7,815 | 7,815 | -0 | 7,815 | none | 2,059.7 | 2,059.7 | SS-1, PF-1, PF-2, PF-3, DT-C1, DT-H1, DT-T1, IND-1-HT, IND-1-TX1, BESS-1-TX |

PV pairs use the renewable-aware objective (minimise PV export from its own bus within 0.1 % of the price-optimal cost). Local utilisation only changes where flexible load shares a bus with the PV (COM-1, WTR-1, the DT LV buses); IND-1, DEP-1 and BESS-1 do not share a bus with any PV, and the city never exports at SS-1, so all PV is consumed inside the city in every case.


## Attribution (Shapley)

exact Shapley value over the 7 groups (2^7 = 128 coalition LPs, cost objective, P-DAM; groups not in a coalition keep today's control). Full-city value ₹7,815/day; efficiency residual -0.00e+00. Zero interaction on the default network is genuine (no shared limit binds). A Shapley share is mathematical attribution under the chosen coalition game (cost objective, others unmanaged), not financial ownership or commercial entitlement.

| Group | Standalone ₹/day | Shapley share ₹/day | Interaction (Shapley − standalone) |
|---|---|---|---|
| industrial | 2,814 | 2,814 | -0 |
| transport | 2,329 | 2,329 | 0 |
| bess | 659 | 659 | 0 |
| municipal | 659 | 659 | 0 |
| residential | 650 | 650 | -0 |
| institutional | 361 | 361 | 0 |
| commercial | 342 | 342 | 0 |

## Coordination under network congestion (scenario S1_head: SS-1 1,850 kVA, PF-1 680 kVA)

> **The robust finding is physical: independently optimised sector schedules are not jointly network-feasible under the congested scenario, while integrated optimisation produces a feasible combined schedule. The reported Rs 443/day coordination value is convention-dependent because network-aware standalone optimisations each bear part of the shared pre-existing overload.**

Unmanaged overload 279.9 kWh (FDR-01, PF-1, SS-1). Each standalone run minimises network violation first, so each bears part of the same pre-existing overload and individually still retains some residual overload — the standalone schedules do **not** each respect every limit.

| Convention | Sum of standalone ₹/day | Integrated ₹/day | Coordination value ₹/day | Independent combined overload kWh | Integrated overload kWh |
|---|---|---|---|---|---|
| network-aware standalone (reported) | 7,254.67 | 7,698.04 | 443.37 | 798.8 | 0.0 |
| network-blind standalone (alternative) | 8,128.29 | 7,698.04 | -430.26 | 1,299.8 | 0.0 |

Overloads of the network-aware independent schedules: PF-1, SS-1. The ₹443/day figure is kept, qualified as convention-dependent; the robust result is feasibility.


## Integrated city vs independent optimisation (default capacities)

Integrated (S6) ₹7,815/day; sum of standalone ₹7,815; independent schedules applied together ₹7,815 with overloads: none; integrated overloads: none.
