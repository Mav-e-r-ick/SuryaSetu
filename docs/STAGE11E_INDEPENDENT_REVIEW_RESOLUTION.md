# Stage 11E — independent review resolution

**Status:** IMPLEMENTED — REVIEW CONDITIONS ADDRESSED — READY FOR PROJECT-OWNER ACCEPTANCE

**REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL**

Independent review S11E-D10 of `experiment/stage11e-citywide-optimisation` @ `b0ef67c` (`docs/STAGE11E_INDEPENDENT_REVIEW.md`): **verdict B — ACCEPT WITH CONDITIONS** (CRITICAL 0, MAJOR 1, MODERATE 7, MINOR 4, OBSERVATION 6). This record is preserved unchanged. The corrections below are on `fix/stage11e-review-conditions` (parent `b0ef67c`); they have **not** been independently re-reviewed, and Stage 11E is **not formally accepted** — only the project owner can accept it.

| Finding | Review severity | Issue | Resolution | Evidence | Status |
|---|---|---|---|---|---|
| F01 | MAJOR | No restoration-reserve constraint: S6/S8 make the hospital-first TIE-12 transfer infeasible | Prominent restoration warning in the full-city, limitations and status docs; affected blocks, tie excess and prerequisite (Option A pre-outage reserve / Option B post-fault recourse) documented; no resilience claim | results/stage11e_corrected/restoration_reserve.json; docs/STAGE11E_FULL_CITY_OPTIMISATION.md (Restoration warning) | DOCUMENTED; constraint NOT_IMPLEMENTED — FUTURE PREREQUISITE |
| F02 | MODERATE | Hospital transfer also breaks the healthy PF-1 limit; whole-day vs outage-window basis | PF-1 excess (4 blocks 12:30–13:15, max 159.7 kW, 129.6 kWh, BESS-1 charging 250 kW) reported beside the tie excess for S0/S6/S8; Stage 11E whole-day envelope vs Stage 11B outage-window check explained | restoration_reserve.json (pf1_* fields); limitations item 15 | DOCUMENTED |
| F03 | MODERATE | validate() stop gate misses several bypass/attachment/pf/rating faults | Coverage limits listed in topology validation, limitations and status docs; no claim that all faults are detected | docs/STAGE11E_TOPOLOGY_VALIDATION.md; limitations item 16 | DOCUMENTED; checks NOT_IMPLEMENTED — FUTURE PREREQUISITE |
| F04 | MODERATE | AC.verify network item hard-coded pass; '318 re-verified incl. network' overstated | Wording corrected: verify re-checks stores/terminal/EV/SoC/protected loads; network computed and reported by metrics; independent review checked network for all 318 | docs/STAGE11E_IMPLEMENTATION_STATUS.md; full-city verification section | CORRECTED (wording) |
| F05 | MODERATE | Three code mutants survive all 53 Stage 11E tests | Mutants recorded (reverse flow ignored; tie ignoring PF-1/SS-1; PV leaves dropped) as future test work | limitations item 16; topology validation doc | DOCUMENTED; tests NOT_IMPLEMENTED — FUTURE PREREQUISITE |
| F06 | MODERATE | Net commercial line double-counts BESS capital (wear + annualised) | commercial.perspectives(): wear only in the operating view; s11e_run.commercial corrected for future runs; corrected society upper bound S6 ₹2,361.1/day-eq. in a separate versioned output; test added | suryasetu/experiments/stage11e/commercial.py; results/stage11e_corrected/commercial_reconciliation.json; tests/test_stage11e_review_conditions.py | CORRECTED |
| F07 | MODERATE | 'Net commercial' is a society figure; DISCOM bridge missing | Society and DISCOM bridges side by side; S6 DISCOM position −₹743.7/day-eq. upper bound; no profit claim | commercial_reconciliation.json (s6_discom_bridge); docs/STAGE11E_COMMERCIAL_RESULTS.md | CORRECTED |
| F08 | MODERATE | ₹443 congestion value convention-dependent; standalone feasibility statement inaccurate | Physical result stated first; network-aware ₹443.37 kept and qualified; network-blind alternative ≈ −₹430 with 1,299.8 kWh overload reproduced; standalone-feasibility sentence corrected | results/stage11e_corrected/coordination_conventions.json; docs/STAGE11E_CROSS_SECTOR_RESULTS.md | CORRECTED |
| F09 | MINOR | Two assets at exactly 100 %; docs named only FDR-01 | FDR-01 (24 blocks ≥ 99.9 %) and IND-1-HT (38 blocks) named with zero modelled margin | results/stage11e_corrected/loading_margin.json; full-city doc | CORRECTED |
| F10 | MINOR | cost_pv stage lacks a cost tie-break | Recorded as a non-blocking implementation limitation; objective and results unchanged | limitations item 18 | ACCEPTED LIMITATION |
| F11 | MINOR | National table omits investment/software; per-DT kW reflects head-overload removal | Investment ₹1,200 crore, software ₹120 crore/yr, days, derating and scope shown beside conditional values | results/stage11e_corrected/national_costs.json; docs/STAGE11E_COMMERCIAL_RESULTS.md | CORRECTED |
| F12 | MINOR | test_23 covers only listed directories / working tree | Scope documented; independent git comparison cited for full integrity | limitations item 19; status doc | DOCUMENTED |
| F13 | OBSERVATION | Facility stores lossless by construction; +52.7 kWh = residential decay + BESS losses | Decomposition (27.20 + 0.88 + 24.63; facility 0, EV 0) beside the energy result | energy_decomposition.json | ACCEPTED LIMITATION |
| F14 | OBSERVATION | Household EV cyclic same-day energy; 19 EVs with two windows | Documented | energy_decomposition.json (household_ev); limitations item 21 | ACCEPTED LIMITATION |
| F15 | OBSERVATION | Non-contemporaneous price/load; reference day at 12.7th percentile | Disclosure retained (load 2020-06-20, IEX DAM 2025-06-20); replay and 8-day sample are not a multi-day physical simulation | limitations item 5; full-city price replay section | ACCEPTED LIMITATION |
| F16 | OBSERVATION | EXISTING_CONFIGURED tags could be misread | Meaning clarified (configured in the synthetic repository; parameters ASSUMED) | architecture doc; limitations item 22 | DOCUMENTED |
| F17 | OBSERVATION | Zero Shapley interaction genuine; Shapley is not commercial attribution | Stated in cross-sector doc | docs/STAGE11E_CROSS_SECTOR_RESULTS.md (Attribution) | DOCUMENTED |
| F18 | OBSERVATION | Stage 11E tie check stricter in time coverage than Stage 11B | Basis difference explained; neither validates switching or restoration | restoration_reserve.json (check_basis); limitations item 15 | DOCUMENTED |

## Review acceptance conditions

| Condition | Addressed by |
|---|---|
| 1 Restoration (F01/F02) | F01, F02 above |
| 2 Verification claims (F03–F05) | F03, F04, F05 |
| 3 Commercial presentation (F06/F07) | F06, F07 |
| 4 Coordination (F08) | F08 |
| 5 Minor items (F09–F12) | F09–F12 |
| Observations (F13–F18) | kept visible as limitations / observations |

Remaining future prerequisites: an emergency transferable-load reserve or demonstrated post-fault recourse (restoration); stop-gate and mutation coverage for the listed topology and code faults; facility programme cost data; a representative-year multi-day simulation for any annual figure.
