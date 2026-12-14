# Stage 4A — Validation report

**Status:** complete, awaiting review. **Results commit:** `1cd4be4` (clean tree). **Labels:** SIMULATED; synthetic feeder; real meters (repeated); modelled EVs, PV and devices.

> **Active-power accounting only.** Every number here is a lossless sum of household meter loads. Nothing here is a voltage, loss, reactive-power, unbalance or power-flow result, and none may be presented as one. The runs are **unmanaged**: no strategy or optimiser was run.

## 1. Summary

- **Hierarchy built and validated:** Feeder → Branch → Transformer → Phase → Household → Device. The reference feeder has 1 feeder, 3 branches (one nested), 3 transformers, 9 phases, 408 households and 480 devices, with no structural problem.
- **Lossless accounting holds:** the largest balance residual across 9 cases × 366 days × 96 blocks is **3.4 × 10⁻¹³ kW**. Transformer sums match the existing engine within **3.7 × 10⁻¹³ kW**.
- **The single-transformer benchmark reproduces the accepted DT #4417 exactly:** 251 households; 100.3% max loading; 235 / 34.5 / 0.25 h above 80 / 90 / 100%.
- **Deterministic:** rebuilding and re-running give identical households, devices, meters and array hashes.
- **Each use case shows its intended effect, with loading calculated, not set:**
  - different loading on each transformer;
  - a feeder-head constraint that binds while every transformer is within its rating;
  - local overloads while the head is within capacity.
- **Main limitation: 84 meters.** The meter policy changes transformer-level results. With disjoint meters each transformer sees only 17–41 real meters, so two transformers at the same density reach 87% and 99%. Shared meters overstate cross-transformer coincidence (0.97 against 0.87). Results are illustrative of the model's behaviour, not of a real feeder.

## 2. Tests

`pytest tests -p no:cacheprovider`: **134 passed**.

| Group | Count |
|---|---|
| Existing tests | 87 |
| M&V policy (`test_mv_policy.py`) | 12 |
| Feeder (`test_feeder.py`) | 35 |

The approval's checklist maps to feeder tests as follows:

| Required test | Test(s) |
|---|---|
| Aggregation of transformer and branch loads | `test_lossless_active_power_aggregation`: phase = Σ households; transformer = Σ phases; BR-02 = DT-02 + DT-03; BR-03 = DT-03; head = BR-01 + BR-02 |
| Consistent import and export signs | `test_loading_and_capacity_formulas_and_signs`, `test_sign_convention_import_positive_export_negative`: PV ≤ 0, base ≥ 0, a 40%-PV transformer exports at midday, PV homes export |
| Lossless active-power balance | `test_lossless_active_power_aggregation`: residual < 1e-9 kW; components close (base + PV + EV + AC + pump = transformer); the transformer equals `run_day` net |
| Transformer capacity calculations | `test_loading_and_capacity_formulas_and_signs` (export loads the transformer as much as import; hours above limit; per-phase share) |
| Feeder-head capacity constraints | `test_loading_and_capacity_formulas_and_signs`, `test_head_capacity_constraint_changes_utilisation_not_load` (same load, utilisation × 510/382.5) |
| Household assignment consistency | `test_network_structure_is_consistent`: each household on one transformer and phase; device ↔ household agreement; availability = controllable ∧ enrolled; phase counts 51/45/32 |
| No duplicate device or transformer identifiers | `test_duplicate_ids_rejected`, `test_network_structure_is_consistent`, `test_check_detects_corruption` |
| Missing, invalid or disconnected nodes | `test_missing_parent_and_missing_branch_rejected`, `test_cycles_and_disconnected_branches_rejected`, `test_dangling_branch_rejected`, 14 parametrised invalid-input cases, `test_unknown_and_missing_fields_rejected` |
| Different loading across transformers | `test_different_loading_across_transformers` (`uc_heavy_light`: DT-01 above DT-02 and DT-03) |
| Original single-transformer regression | `test_single_transformer_benchmark_reproduces_the_original` |
| Deterministic generation | `test_deterministic_rebuild`, `test_phase_allocation`, `test_meter_partition_is_disjoint_complete_and_proportional`, `test_catalogue_files_validate_and_match_the_generator` |
| Participation differences | `test_participation_differences` |

Existing behaviour is protected by two guards:
- `realdt.build` with no `meter_subset` gives identical picks, PV and EVs to the code before the change, and the Stage 3 unmanaged year is identical (checked before commit).
- `mv_design.py` is hash-guarded.

## 3. Accounting checks on every run (366 days × 96 blocks)

| Case | Max balance residual (kW) | Max difference from `run_day` (kW) | Commit | Clean tree |
|---|---|---|---|---|
| three_dt_reference | 1.7e-13 | 5.7e-14 | 1cd4be4 | yes |
| uc_heavy_light | 2.3e-13 | 8.5e-14 | 1cd4be4 | yes |
| uc_ev_mix | 2.8e-13 | 1.1e-13 | 1cd4be4 | yes |
| uc_pv_mix | 2.8e-13 | 3.7e-13 | 1cd4be4 | yes |
| uc_density_mix | 3.4e-13 | 1.6e-13 | 1cd4be4 | yes |
| uc_participation_mix | 1.7e-13 | 5.7e-14 | 1cd4be4 | yes |
| uc_head_constraint | 1.7e-13 | 5.7e-14 | 1cd4be4 | yes |
| uc_shared_meters | 1.7e-13 | 5.7e-14 | 1cd4be4 | yes |
| single_dt_benchmark | 1.7e-13 | 8.5e-14 | 1cd4be4 | yes |

These residuals are floating-point summation order; the accounting is exact by construction.

## 4. Results by transformer (unmanaged full year 2020)

Column key:
- **Meters (repeats):** distinct real meters used, and households that repeat one.
- **Max / Mean %:** transformer loading over the year.
- **h > 80/90/100:** hours per year above 80%, 90% and 100% of rating.
- **Reverse h:** hours per year with net export.
- **Phase max % (A/B/C):** per-phase active-power share against rating/3. Accounting only, not unbalance.

| Case | DT | kVA | Homes (/kVA) | Meters (repeats) | EV / PV / enrolled homes | Max % | Mean % | h > 80 | h > 90 | h > 100 | Reverse h | Phase max % A/B/C |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| three_dt_reference | DT-01 | 250 | 200 (0.80) | 41 (159) | 30 / 30 / 115 | 87.0 | 26.4 | 6 | 0.0 | 0 | 557 | 86/101/85 |
| | DT-02 | 160 | 128 (0.80) | 26 (102) | 19 / 19 / 77 | 98.6 | 25.2 | 12 | 1.5 | 0 | 566 | 118/105/78 |
| | DT-03 | 100 | 80 (0.80) | 17 (63) | 12 / 12 / 42 | 84.3 | 19.5 | 1 | 0.0 | 0 | 1052 | 94/109/92 |
| uc_heavy_light | DT-01 | 250 | 250 (1.00) | 54 (196) | 38 / 38 / 152 | **101.3** | 33.3 | 342 | 61.0 | 0.75 | 536 | 113/100/117 |
| | DT-02 | 160 | 80 (0.50) | 18 (62) | 12 / 12 / 49 | 70.4 | 15.5 | 0 | 0 | 0 | 547 | 89/73/60 |
| | DT-03 | 100 | 50 (0.50) | 12 (38) | 8 / 8 / 21 | 48.1 | 11.2 | 0 | 0 | 0 | 1772 | 38/70/63 |
| uc_ev_mix | DT-01 (EV 30%) | 250 | 200 | 41 (159) | 60 / 30 / 137 | 95.2 | 27.9 | 70 | 1.2 | 0 | 557 | 93/109/94 |
| | DT-02 (EV 15%) | 160 | 128 | 26 (102) | 19 / 19 / 77 | 98.6 | 25.2 | 12 | 1.5 | 0 | 566 | 118/105/78 |
| | DT-03 (EV 5%) | 100 | 80 | 17 (63) | 4 / 12 / 34 | 80.5 | 18.5 | 0 | 0 | 0 | 1052 | 92/95/92 |
| uc_pv_mix | DT-01 (PV 40%) | 250 | 200 | 41 (159) | 30 / 80 / 115 | 87.0 | 28.4 | 6 | 0 | 0 | **2549** | 86/101/85 |
| | DT-02 (PV 15%) | 160 | 128 | 26 (102) | 19 / 19 / 77 | 98.6 | 25.2 | 12 | 1.5 | 0 | 566 | 118/105/78 |
| | DT-03 (PV 5%) | 100 | 80 | 17 (63) | 12 / 4 / 42 | 84.3 | 22.8 | 1 | 0 | 0 | 1 | 94/109/92 |
| uc_density_mix | DT-01 (1.3/kVA) | 250 | 325 | 49 (276) | 49 / 49 / 181 | **134.7** | 41.6 | 1235 | 812 | **381** | 615 | 140/123/149 |
| | DT-02 (1.0/kVA) | 160 | 160 | 25 (135) | 24 / 24 / 101 | **125.7** | 31.8 | 350 | 135 | 50 | 430 | 174/136/110 |
| | DT-03 (0.6/kVA) | 100 | 60 | 10 (50) | 9 / 9 / 29 | 63.9 | 14.6 | 0 | 0 | 0 | 1361 | 52/88/77 |
| uc_participation_mix | DT-01 (100%) | 250 | 200 | 41 (159) | 30 / 30 / **115** | 87.0 | 26.4 | 6 | 0 | 0 | 557 | 86/101/85 |
| | DT-02 (50%) | 160 | 128 | 26 (102) | 19 / 19 / **38** | 98.6 | 25.2 | 12 | 1.5 | 0 | 566 | 118/105/78 |
| | DT-03 (25%) | 100 | 80 | 17 (63) | 12 / 12 / **10** | 84.3 | 19.5 | 1 | 0 | 0 | 1052 | 94/109/92 |
| uc_shared_meters | DT-01 | 250 | 200 | 84 (116) | 30 / 30 / 116 | 81.0 | 24.8 | 0 | 0 | 0 | 558 | 92/91/84 |
| | DT-02 | 160 | 128 | 84 (44) | 19 / 19 / 70 | 83.0 | 25.6 | 3 | 0 | 0 | 557 | 122/96/67 |
| | DT-03 | 100 | 80 | 80 (0) | 12 / 12 / 46 | 81.6 | 24.5 | 2 | 0 | 0 | 598 | 89/117/110 |
| single_dt_benchmark | DT-4417 | 250 | 251 (1.00) | 84 (167) | 38 / 38 / 142 | **100.3** | 30.9 | 235 | 34.5 | 0.25 | 610 | 106/101/111 |

`uc_head_constraint` has the same transformer loads as `three_dt_reference`: only the head capacity differs.

Unmanaged load does not depend on enrolment, so `uc_participation_mix` changes only the enrolled households and available devices; its loads equal the reference. Participation will matter in Stage 4B.

## 5. Feeder-head and branch results

| Case | Head peak kW (kVA) | Head capacity kVA | Max utilisation | h > capacity | Head over while every DT within | Some DT over while head within | Coincidence: annual / daily mean | Reverse h | Import / export MWh/yr |
|---|---|---|---|---|---|---|---|---|---|
| three_dt_reference | 319 (398) | 510 | 78.1% | 0 | 0 | 0 | 0.867 / 0.966 | 602 | 868 / 11 |
| uc_heavy_light | 299 (373) | 510 | 73.2% | 0 | 0 | **0.75** | 0.901 / 0.970 | 613 | 818 / 11 |
| uc_ev_mix | 329 (412) | 510 | 80.7% | 0 | 0 | 0 | 0.865 / 0.966 | 602 | 888 / 11 |
| uc_pv_mix | 319 (398) | 510 | 78.1% | 0 | 0 | 0 | 0.867 / 0.965 | **1724** | 773 / **86** |
| uc_density_mix | 429 (536) | 510 | **105.1%** | 4.0 | 0 | **401.75** | 0.891 / 0.970 | 596 | 1169 / 15 |
| uc_participation_mix | 319 (398) | 510 | 78.1% | 0 | 0 | 0 | 0.867 / 0.966 | 602 | 868 / 11 |
| uc_head_constraint | 319 (398) | **382.5** | **104.2%** | **5.5** | **5.5** | 0 | 0.867 / 0.966 | 602 | 868 / 11 |
| uc_shared_meters | 324 (405) | 510 | 79.5% | 0 | 0 | 0 | **0.972** / 0.989 | 562 | 885 / 11 |
| single_dt_benchmark | 201 (251) | 250 | 100.3% | 0.25 | 0 | 0 | 1.000 / 1.000 | 610 | 535 / 7 |

Reference branches:
- BR-01 (DT-01) peaks at 174 kW;
- BR-02 (DT-02 + DT-03) at 184 kW;
- BR-03 (DT-03) at 67 kW.

All branch peaks fall at a median 21:30–21:45.

**What the use cases show** (accounting, unmanaged):
- **Heavy and light transformers on one feeder:** DT-01 reaches 101% while DT-02 and DT-03 stay at 70% and 48%. The head is at 73%: a purely local constraint.
- **Shared head constraint:** with head capacity set at 0.75 × Σ ratings by a rule fixed before any run, the head exceeds capacity for 5.5 h/yr while every transformer is within rating. That is a constraint no single-transformer controller can see, and it is the case Stage 4B's shared constraint is for.
- **Local and shared together:** at mixed density, DT-01 and DT-02 exceed rating for 402 h/yr while the head is within capacity, and the head itself exceeds capacity for 4 h/yr.
- **EV mix:** each transformer's peak moves with its own EV share (DT-01 87% → 95% at 30% EVs; DT-03 84% → 80.5% at 5%).
- **PV mix:** evening peaks are unchanged, but DT-01 at 40% PV exports 125 MWh/yr over 2,549 h. The head is in reverse flow for 1,724 h/yr. Export loads the transformer in this accounting; its voltage effect is not modelled.
- **Coincidence:** the three transformers peak at almost the same time (daily coincidence 0.97), since they share the same households' behaviour pattern. Across the year the head peak is 0.87 × the sum of transformer peaks with disjoint meters, and 0.97 with shared meters.

## 6. Limitations

**Data**
- **84 real meters for 408+ households.** Results depend on the meter policy: with disjoint meters each transformer has 10–54 meters and 38–276 repeats, so equal density gives unequal loading (DT-01 87% against DT-02 98.6% in the reference). With shared meters the same household appears on several transformers on the same day, which inflates coincidence. Neither represents independent households.
- **Synthetic and illustrative inputs.** The topology, ratings, head capacity and power factors are illustrative, not a utility feeder. No external feeder data was used.
- **Single year and weather series:** 2020 meters (COVID year), 32% of meter-days imputed, one weather series for all transformers.

**Model**
- **Accounting only:** no impedance, voltage, losses, reactive power or phase physics. Fixed power factors.
- **"Phase loading" is a share of active power against rating/3**, not unbalance current or voltage.
- **Reverse flow** counts as loading by magnitude; its voltage-rise consequences are not modelled.
- **All loads are single-phase;** there are no three-phase pumps or chargers.

**Scope and dependencies**
- **Unmanaged only.** The four strategies are retained, but no strategy has been run on the feeder (Stage 4B).
- **Inherited assumptions:** the EV, PV and device assumptions are those of Stages 1–3.

## 7. Exact changed files (since tag `stage35-mv-accepted`)

**Part A (M&V policy), commit `135eafb`:**

| File | Change |
|---|---|
| `suryasetu/mv_policy.py` | new: event record, eligibility and labelling |
| `tests/test_mv_policy.py` | new: 12 tests |
| `docs/MV_OPERATING_POLICY.md`, `docs/CLAIMS_REVISION_LOG.md` | new |
| `claims.py` | M&V row rewritten from result files; old text kept as `superseded` |
| `tools/results_md.py` | prints "previously reported" lines |
| `results/claims.json`, `RESULTS.md` | regenerated; only the M&V row changed, verified by regenerating before the edit |
| `README.md` | "Not proven yet" M&V bullet |
| `docs/STAGE1_MV_REPORT.md`, `docs/REPORTING_UPDATE_PROPOSAL.md` | revision note at the top; content otherwise unchanged |

**Part B (Stage 4A), commit `1cd4be4` and the final commit:**

| File | Change |
|---|---|
| `suryasetu/feeder.py` | new |
| `suryasetu/realdt.py` | `build(meter_subset=None)`; default path identical |
| `suryasetu/scenario.py` | `build(rd, meter_subset=None)` pass-through |
| `tools/feeder_catalogue.py`, `tools/feeder_run.py` | new |
| `feeders/*.json` | 9 new configurations |
| `tests/test_feeder.py` | new: 35 tests |
| `results/feeder/*.json` | 9 result summaries, with array hashes |
| `docs/STAGE4A_FEEDER_ARCHITECTURE.md`, `docs/FEEDER_DATA_MODEL.md`, `docs/FEEDER_CONFIGURATION.md`, `docs/STAGE4A_VALIDATION_REPORT.md` | new |
| `docs/diagrams/feeder_network.mmd/.svg`, `docs/diagrams/stage4a_modules.mmd/.svg` | new |
| `.gitignore` | adds `results/feeder_cache/` |

**Not changed:**
- `optimiser.py`, `strategies.py`, `simulate.py`, `edge.py`, `mv_design.py`;
- `run_prototype.py`, `dashboard/`, firmware;
- every earlier result file and tag.

No packages installed, no OpenDSS, no external datasets, no remote, no push.

## 8. Stop point

Stage 4A is complete. Not started, pending your approval:
- Stage 4B (feeder-wide coordination);
- OpenDSS;
- React or frontend work;
- hardware integration.
