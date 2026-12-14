# Stage 11: reliability and resilience model (Stage 11B)

| | |
|---|---|
| Code | `suryasetu/grid_reliability.py`, `suryasetu/reliability_metrics.py`, `suryasetu/reliability_sim.py` |
| Engine 2 hook | `supply=` in `feeder_opt` / `simulate` / `run_prototype.chain` / `city_adapter` |
| Configuration | `cities/reference_city_reliability.json` |
| Runs | `tools/reliability_run.py` → `results/stage11/reliability/` |
| Audit | `tools/audit_reliability.py` → `results/stage11/audit/` |
| Tests | `tests/test_grid_reliability.py`, `tests/test_supply_availability.py` |

Everything here is a **synthetic, active-power-only** model of a synthetic network. It is not a protection, fault-current, voltage or switching-feasibility study, and its metrics are **scenario metrics for one simulated day**, not annual reliability indices.

## 1. Two separate record types

| | Congestion | Supply interruption |
|---|---|---|
| Meaning | Energised network; a modelled limit is exceeded | A customer has no supply |
| Record | `congestion`: component, overload kWh, hours, max kW over, loading % | `records`: interruption records (§4) |
| Computed by | `city_orch.node_metrics` on realised loads | `GridModel.restoration` → supply masks → `reliability_metrics` |
| Feeds | Overload metrics only | SAIDI / SAIFI / CAIDI / ENS only |

The two record types never feed each other's metrics. A realised overload during a tie transfer is reported as congestion, not as an interruption.

## 2. City network and connectivity

```mermaid
graph TD
  GRID[GRID-33 33 kV supply] --> SS1[SS-1 33/11 kV 2500 kVA]
  SS1 --> PF1[PF-1 11 kV 1100 kVA]
  SS1 --> PF2[PF-2 11 kV 1100 kVA]
  SS1 --> PF3[PF-3 11 kV express 1200 kVA]
  PF1 --> FDR[FDR-01 Engine 2 head 331.5 kVA]
  FDR --> BR1[BR-01] --> DT1[DT-01 250 kVA]
  FDR --> BR2[BR-02] --> DT2[DT-02 160 kVA]
  BR2 --> BR3[BR-03 lateral] --> DT3[DT-03 100 kVA]
  PF1 --> DTC1[DT-C1 500 kVA: mall COM-1, PV 150 kWp]
  PF1 --> DTW1[DT-W1 400 kVA: water works WTR-1, PV 200 kWp]
  PF1 --> BTX[BESS-1-TX 315 kVA: BESS-1 grid-following]
  PF2 --> SEC{{SEC-PF2 sectionaliser, NC}}
  SEC --> DTH1[DT-H1 500 kVA: hospital HOS-1 + DG-H1]
  SEC --> DTT1[DT-T1 630 kVA: depot DEP-1]
  PF3 --> IND[IND-1-HT 1000 kVA: industry IND-1]
  PF1 -. TIE-12 normally open 400 kVA .- SEC
```

**Component-to-customer connectivity** (N_T = 413 customers):

| Component | Customers below it | Count |
|---|---|---|
| SS-1 | everyone | 413 |
| PF-1 | FDR-01 homes (DT-01, DT-02, DT-03), COM-1, WTR-1 | 408 + 2 |
| PF-2 (via SEC-PF2) | HOS-1, DEP-1 | 2 |
| PF-3 / IND-1-HT | IND-1 (dedicated 11 kV express feeder, HT consumer) | 1 |
| FDR-01/BR-02 | DT-02 and DT-03 homes | per Engine 2 configuration |
| FDR-01/BR-03 (lateral) | DT-03 homes | 80 |
| Each DT | its own customers only | |

The per-DT home counts come from Engine 2 (`ReliabilitySim.counts()`); the three DTs add up to 408. BESS-1 and the PV plants are resources, not customers.

**Tie-switch schematic:**

```
SS-1 bus ──[PF-1 breaker]── PF-1 ─────────── ... ──(PF-1 far end)──┐
                                                                    TIE-12 (N.O., 400 kVA, ASSUMED)
SS-1 bus ──[PF-2 breaker]── PF-2 trunk ──[SEC-PF2, N.C.]──┬── DT-H1 (hospital)
            (fault R2 here)                               └── DT-T1 (depot)
```

## 3. Component states and the restoration sequence

The allowed state transitions are:
- AVAILABLE → FAILED → ISOLATED → RESTORATION_PENDING → RESTORED → AVAILABLE.
- AVAILABLE → UNAVAILABLE → AVAILABLE, for upstream loss or out of service.

Any other transition raises `TransitionError`. Every transition is written to the component's history.

`GridModel.restoration(scenario, expected_kw)` runs these steps:
1. **Fault.** The component becomes FAILED, or UNAVAILABLE for an upstream loss.
2. **Isolation.** The nearest upstream isolating device opens; ISOLATED is instantaneous at 15-minute resolution (ASSUMED). Every node below loses supply.
3. **Repair.** The component goes to RESTORATION_PENDING, using the scenario's repair time.
4. **Declared restoration paths.** A tie applies only to a fault on the trunk of the tie's feeder. It never applies when:
   - the failed component is inside the transferable section, because a failed transformer cannot be back-fed; or
   - the alternate source is itself de-energised, as in R4.
5. **Transfer-capacity check.** Whole transformer nodes are tried in priority order (critical, essential/process, fleet, normal). Each is checked against expected (planned) loads in every block of the transfer window, for the tie rating, the receiving feeder and the substation. The post-fault flow is the expected flow minus the de-energised section, plus the transfer. Each result is FEASIBLE (≤ 90 %), FEASIBLE WITH CONDITIONS (90–100 %), INFEASIBLE (with reason) or INSUFFICIENT DATA.
6. **Switching.** The sectionaliser opens, then TIE-12 closes after the manual switching time (45 min, ASSUMED). The receiving section is de-energised and isolated before closing, so there is no parallel operation.
7. **Repair complete.** The component goes RESTORED → AVAILABLE, the remaining customers are re-energised, and the tie reopens.

If repair does not finish within the simulated day, the record ends at 24:00 with restoration method "not restored within the simulated day".

The planner is not warned of the fault. Engine 2 re-plans at the first supplied block. Sector plans are not re-optimised after a fault; they are executed with service protection, because event-driven re-planning is Stage 11E.

## 4. Interruption records

There is one record per customer group and per contiguous unsupplied interval. Each record carries:
- `event_id`, `record_id`, `component_id`, `customer_group`, `sector`, `customers`, `node`;
- `start`, `end` (block and time), `duration_min`, `type` (sustained or momentary), `cause`;
- `unserved_kwh`, `criticality`, `restoration_method`, `assumptions`.

**Unserved energy (ENS)** is the gross consumption the same method would have drawn without the fault in the unsupplied blocks, excluding PV and battery, minus energy served by backup. For residential groups this comes from the Engine 2 no-fault run (base load plus device power). For facilities it is fixed loads plus store power.

**Sustained vs momentary:** a duration over 5 min is sustained (MERC SoP 2014 S11-R02; IEEE 1366 S11-R12; Haryana uses 3 min, S11-R09). Grid interruptions are resolved in 15-min blocks and are therefore always sustained. The generator changeover (15 s, IS/ISO 8528-12, S11-R22) is recorded as a separate momentary critical-load event. Momentary events are excluded from SAIDI/SAIFI, and no MAIFI is reported.

## 5. Metric formulas (scenario level)

N_T is 413 connection entities: 408 modelled households (Engine 2 homes, a synthetic population built from 84 real CEEW meters: DT-01 200, DT-02 128, DT-03 80) plus 5 facility sites, each modelled as ONE connection entity (IND-1, COM-1, HOS-1, WTR-1, DEP-1). The configuration does not represent tenant or account structure, and no weights are invented. **The metrics are modelled connection-entity-weighted scenario indices**, not population-weighted city indices (see `docs/STAGE11B_CLOSURE_AUDIT.md` §1). The sums run over sustained records *i*, with N_i customers and duration D_i minutes:

| Metric | Formula |
|---|---|
| SAIDI_scen | Σ N_i · D_i / N_T, in minutes per customer for the simulated day |
| SAIFI_scen | Σ N_i / N_T |
| CAIDI_scen | SAIDI / SAIFI |
| CI | Σ N_i |
| CN | distinct customers interrupted |
| CHI | Σ N_i · D_i / 60, in customer-hours |
| ENS | Σ unserved_kwh |
| Critical-load availability | (critical demand served by grid or backup) / critical demand, over the day and over the unsupplied window; plus unserved critical kWh and blocks |
| Restoration duration | per record (`duration_min`) and maximum per scenario |

**EENS is not computed.** It needs an event-frequency and repair-time model over a study horizon, and Stage 11B has neither, so a single representative day cannot give annual SAIDI, SAIFI or EENS. State-level statistics (S11-R06..R08) are context only and are not reference-city results.

**Independent audit:** `reliability_metrics.audit()` (separate code) and `tools/audit_reliability.py` (plain arithmetic on the saved JSON, not importing `suryasetu`) recompute every metric. They also check that:
- every record's interval is in the node's supply-off list;
- the set of interrupted groups equals the set of groups under unsupplied nodes;
- the tie closes only after isolation.

## 6. Backup resources

**Hospital generator DG-H1** (authorised D3; rating and tank ASSUMED):

| Parameter | Value | Source |
|---|---|---|
| Rating | 320 kVA × 0.8 = 256 kW | ASSUMED |
| Start | 15 s | IS/ISO 8528-12 class 3 (S11-R22) |
| Tank | 600 L, about 9 h at critical load | ASSUMED; ISO guidance is 8–24 h |
| Fuel curve | 0.0333 L/h per rated kW + 0.2728 L/h per output kW | HOMER worked example (S11-R26) |
| Diesel | ₹95.20/L | S11-R28; recorded only |
| CO₂ | 2.65 kg/L | IPCC 2006 (S11-R27) × ASSUMED density 0.832 kg/L |

How it runs:
- The generator serves only the hospital's declared critical loads (essential-bus design, ASSUMED), never more than its rating. A capacity shortfall is reported, and the proposal is classified INFEASIBLE.
- When fuel runs out, the remaining critical load is unserved and the proposal is FEASIBLE WITH CONDITIONS (refuelling required).
- Discretionary hospital loads (ward HVAC, laundry, hot water) are not on the generator. Their service consequences are reported.

**Batteries:**
- Island operation is allowed only if `grid_forming` **and** `islanding_switch` are declared, with inverter power, energy, start SOC and reserve.
- BESS-1 (shared, grid-following) cannot island. It stops whenever its connection is unsupplied, and this is reported as INFEASIBLE.
- BESS-H1 is a **hypothetical** grid-forming hospital battery, enabled only in R6b.

## 7. Engine 2 supply availability (authorised D1)

The `supply` input is an optional boolean array of 96 blocks per transformer. With it absent, `None` or all-True, every code path is the accepted one: bit-identity is tested in coordinated, baseline and static modes, and the 217 existing tests pass.

In an unsupplied block:
- no base load is served and PV does not export (anti-islanding);
- every device advances with zero input (`simulate.physics_unsupplied`):
  - metered service draws on banked energy and the 1 K borrow band, and the rest is recorded as unserved service;
  - tanks and geysers drain;
  - EVs do not charge;
  - rooms warm.

The deficit carries into later blocks (comfort debt, EV energy). The coordinated planner re-plans at restoration.

Limitations: there is no cold-load pickup model, and post-restoration demand follows device physics only.

## 8. Approved scenarios (11B)

R1, R2a/R2b, R3, R4, R6a/R6b are defined in `cities/reference_city_reliability.json`, each with its expected outcome and the source of its repair time. R5 and R7–R10 are catalogued for 11E, and C1–C4 for 11C. R7 (communication loss) is **not** a charger fail-safe; Stage 4E remains deferred.
