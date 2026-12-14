# Stage 11E — independent baseline review (Phase A, read-only)

**Status:** NEW EXPERIMENT — NOT A FORMALLY ACCEPTED PROJECT STAGE.
**Label:** REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL.

Reviewed 5 Dec 2026 on branch `review/stage11e-citywide`. No code was changed and no expensive simulation was re-run
during this phase.

## 1. Baseline verification

| Check | Result |
|---|---|
| `experiment/renewable-price-flexibility` exists | yes, HEAD `829e96b` (full `829e96bee410…`) |
| Working tree | clean, no untracked files, no stashes |
| `11a7237` (Stage 11D) is an ancestor of `829e96b` | yes |
| `ac26780` is an ancestor of `11a7237` | yes |
| **Discrepancy** | The brief calls `ac26780` the "Stage 11D documentation closeout parent". In the repository, `ac26780` is the **Stage 11C closeout** commit; the direct parent of `11a7237` is `387dbf6` (Stage 11D docs) and seven Stage 11D commits lie between `ac26780` and `11a7237`. The baseline itself is as expected, so nothing was substituted. |
| Tags | 15 (stage1 … stage4d review/accepted tags, city-poc-for-review, stage11b-*); unchanged |
| Branches | city-poc, main, stage11, stage11c, stage11c-closeout, stage11c-corrections, stage11c-final-fixes, stage11d, stage4e, experiment/renewable-price-flexibility; unchanged |
| Hashes recorded | 438 tracked files under results/, suryasetu/, tests/, tools/, cities/, docs/ (scratch record `hashes_before_11e.txt`) and 25 refs |
| Baseline tests | 442 passed (`python -m pytest -q tests`, 723.8 s) at `829e96b` (run on 5 Dec 2026, recorded in the PPT-BCE-01 handoff) |

`review/stage11e-citywide` was created at `829e96b`.

## 2. What already exists (verified in code and configuration)

### 2.1 City network (`cities/reference_city.json`, `suryasetu/city.py`)
- **11 configured nodes**: `GRID-33` (grid), `SS-1` (33/11 kV substation, 2,500 kVA, pf 0.9), `PF-1` (1,100 kVA), `PF-2`
  (1,100 kVA), `PF-3` (1,200 kVA), `DT-C1` (mall/office, 500 kVA, on PF-1), `DT-W1` (water works, 400 kVA, PF-1),
  `BESS-1-TX` (battery connection transformer, 315 kVA, PF-1), `DT-H1` (hospital, 500 kVA, PF-2), `DT-T1` (fleet depot,
  630 kVA, PF-2), `IND-1-HT` (industrial **HT connection**, 1,000 kVA contract, PF-3). `City.load` adds a 12th node,
  `FDR-01` (residential feeder, under PF-1), so "twelve network nodes" in the brief matches the loaded city.
- Every capacity and power factor is labelled SYNTHETIC / ASSUMED in the configuration.
- Limits are active-power accounting limits (`capacity_kva × power_factor`), checked in both flow directions.
- `City.validate` checks single grid root, parent existence, no cycles, assets on valid nodes, no assets inside FDR-01.
- `FlexRegistry.eligible(node)` restricts relief of a node to flexibility connected below it.

### 2.2 Residential feeder FDR-01 (Engine 2, `feeders/s4b_head_tight.json`, `suryasetu/feeder.py`)
- Head 331.5 kVA × 0.8 = 265.2 kW; branches BR-01, BR-02, BR-03 (lateral under BR-02); DT-01 250 kVA (BR-01),
  DT-02 160 kVA (BR-02), DT-03 100 kVA (BR-03), each pf 0.8, `homes_per_kva` 0.8 → **200 / 128 / 80 = 408 homes**.
- Households from the 84 CEEW 2020 meters (Mathura/Bareilly, UP), repeated; EV 15 %, PV 15 %, enrolment 1.0 in the
  scenario; devices EV, AC, pump (controllable) and PV.
- `Network.check()` verifies one transformer per household, phase partitions, device ownership.
- Engine 2's coordinated optimiser (`feeder_opt.chain_feeder`) is a receding-horizon planner that enforces
  shared transformer/branch/head limits; its objective is limit compliance and customer impact, **not wholesale
  procurement cost**.

### 2.3 Facilities (`suryasetu/sectors.py`)
| Asset | Node | Model content (all SYNTHETIC / ASSUMED) |
|---|---|---|
| IND-1 | IND-1-HT (PF-3) | protected process-critical 420 kW; process pumps + intermediate tank; compressors + air receiver; granulation motors with daily quota inside 06–22 h and a 14:00 recovery requirement; auxiliary quota; contract 900 kW |
| COM-1 | DT-C1 (PF-1) | lighting/plug base by opening hours; HVAC thermal store with comfort band; refrigeration store; PV 150 kWp |
| HOS-1 | DT-H1 (PF-2) | protected critical 150 kW + critical HVAC 60 kW; discretionary HVAC; laundry batch; water-heating tank |
| WTR-1 | DT-W1 (PF-1) | pumps to a 1,500 m³ reservoir, 30 % minimum, terminal level, no pumping 13–14 h; aux 8 kW; PV 200 kWp |
| DEP-1 | DT-T1 (PF-2) | 6 e-buses (60 kW chargers) + 10 e-vans (7.4 kW) with arrival/departure/energy sessions; aux 10 kW |
| BESS-1 | BESS-1-TX (PF-1) | 600 kWh, ±250 kW, η 0.95/0.95, SoC 10–90 %, start = end 50 % |

All service constraints are hard in `city_opt` (no slack); only network limits may be violated, and violations
are reported.

### 2.4 Reliability (`cities/reference_city_reliability.json`, `suryasetu/grid_reliability.py`)
- Isolation at every supply end; sectionaliser `SEC-PF2` (normally closed) with DT-H1 and DT-T1 downstream.
- `TIE-12`: normally open, PF-1 → SEC-PF2 section, 400 kVA, pf 0.9, 45 min manual switching, whole-node transfer,
  isolation and no-parallel conditions.
- Backup: `DG-H1` diesel 320 kVA at DT-H1 serving critical load; BESS-1 grid-following (cannot island);
  hypothetical `BESS-H1`.
- `GridModel.trace()` and `restoration()` already propagate outages downstream only.

### 2.5 Existing optimisation and economics
- `city_orch.CityRun` (City PoC) runs five methods on identical inputs; `multi_sector` = city LP (violation first,
  then minimum deviation, tariff as tie-break) + Engine 2 coordinated with the parent-node headroom.
- Stage 11D (`suryasetu/econ/`) separates procurement, retail, ledgers, BESS lifecycle, programme cost, emissions;
  P-IEX internal only.
- PPT-BCE-01 (`suryasetu/experiments/renewable_flexibility/`) has a separate price-aware LP for one 150-home
  benchmark built from `realdt.build` (not FDR-01), IEX DAM/G-DAM/RTM loaders, data-defined windows and accounting.

### 2.6 Thermal model
- `suryasetu/thermal.py`: IEC 60076-7 difference equations with ONAN distribution-transformer parameters
  (`config.TransformerCfg`). Used by Engine 1's single-DT optimiser and MV code. It takes a load factor K and ambient
  temperature, so it can be applied to any distribution transformer with an explicit K; it is **not** parameterised
  for the 33/11 kV substation transformer.

## 3. Missing functionality (against the Stage 11E brief)

1. **No explicit primary busbar object** (SS-1 transformer feeds the feeders directly in the graph).
2. **No customer/facility bus objects**; PV, BESS and generator connection points are attributes, not graph nodes.
3. **IND-1 has no transformer**: it is an HT consumer connection (`IND-1-HT`). The consumer's own 11/0.433 kV step-down
   transformer(s) are not modelled. This is the one facility without a downstream transformer.
4. **Hospital essential / non-essential bus split** exists only as protected flags on loads, not as network objects.
5. **No price-aware city optimiser**: the city LP minimises violations then deviation from today's schedule; Engine 2
   minimises limit breaches. Neither minimises wholesale procurement cost across the whole city.
6. **No single LP enforcing FDR-01's DT/branch/head limits and the city node limits simultaneously**: the City PoC
   couples them sequentially (sectors first, then residential with the remaining headroom).
7. **No per-sector / pairwise / group optimisation framework** and no coordination-value or Shapley attribution.
8. **Thermal ageing** is not computed for FDR-01 DTs or facility transformers in the city pipeline.
9. **No transformer inventory with evidence classes**; no engineering-assumptions register for network ratings.

## 4. Material defects and risks found

| # | Finding | Severity | Treatment in Stage 11E |
|---|---|---|---|
| D1 | Brief/repo discrepancy on `ac26780` (see §1) | low (documentation) | recorded; baseline unchanged |
| D2 | IND-1 has no transformer object; brief requires an explicit downstream path | material for Part A | add a documented SYNTHETIC consumer substation + transformer behind `IND-1-HT` (no duplication of `IND-1-HT`) |
| D3 | City limits use kW = kVA × pf (assumed 0.9 / 0.8); no reactive power exists | material for wording | keep the proxy, label it, run pf sensitivity |
| D4 | The coordinated City PoC plans sectors before residential; coupling is sequential, so joint optimality is not guaranteed | material for coordination value | Stage 11E builds a simultaneous LP and compares it with the sequential/independent results |
| D5 | Engine 2 residential optimiser is a receding-horizon simulation with realised draws; a day-ahead city LP is a perfect-forecast plan | material for comparability | Stage 11E reports planning-level (expected-condition) results and labels them; it does not claim realised execution |
| D6 | PPT-BCE-01 benchmark used `realdt.build` (Engine 1 DT), not FDR-01's 408 homes | low (scope) | kept only as a historical comparison |
| D7 | PPT-BCE-01 replay covered May–July only (high-spread season) | low (already disclosed) | not used for annualisation |
| D8 | Facility models are aggregated operating models; industrial "flexibility" depends on assumed tank/buffer/quota parameters | material for interpretation | IND-1 flexibility reported only within those declared parameters; protected loads never shifted |

No defect was found that blocks Stage 11E. No historical output needs to change.

## 5. Potential conflicts
- Running the City PoC `CityRun` changes nothing on disk unless its tools write results; Stage 11E will call
  library code only and write to `results/stage11e/`.
- `City.load(scenario)` mutates node capacities for stress scenarios; Stage 11E records which scenario is used.
- The Engine 2 feeder build is deterministic (seeds in the feeder JSON); Stage 11E reuses it unchanged.

## 6. Data licensing and confidentiality
- CEEW meters: licence unverified → no per-home meter arrays, bills or meter IDs in outputs; aggregates and
  distributions only.
- IEX market data: internal only → no 15-minute price curves in public outputs; P-IEX results internal.
- Grid-India mix copy: no licence file → aggregates only.
- NASA POWER weather: already used by Engine 2 (public).

## 7. Existing assumptions carried into Stage 11E
Every network rating and pf; all facility parameters; household device shares; tariffs (ASSUMED household ToD,
ASSUMED C&I ToD); BESS costs (Stage 11D registry); emission factor CEA v21 0.710 tCO₂/MWh.

## 8. Unresolved engineering questions
1. IND-1 internal supply: one or several consumer transformers? Repository is silent → one SYNTHETIC transformer,
   sensitivity on its rating; marked unresolved.
2. Voltage at the facility buses and losses: not modelled (active power only).
3. Phase balance on FDR-01: phase allocation exists in Engine 2 but no phase limits are enforced; not claimed.
4. Primary busbar rating: not configured → the busbar is a zero-impedance node without its own limit (SS-1 limit
   applies).
5. Distribution substations as enclosures (RMU / plinth) are not configured; transformers are counted as
   transformers, not as substations.
6. Thermal parameters of facility transformers: ONAN defaults ASSUMED.

## 9. Plan (next phases)
Implementation branch `experiment/stage11e-citywide-optimisation` from `829e96b`; additive package
`suryasetu/experiments/stage11e/`; topology build and tests first (stop gate); then the simultaneous city LP reusing
`sectors` stores and the Engine 2 household devices; individual → sector → pairwise → group → full city; coordination
value with Shapley attribution; economics via Stage 11D/PPT-BCE-01 modules (read-only).
