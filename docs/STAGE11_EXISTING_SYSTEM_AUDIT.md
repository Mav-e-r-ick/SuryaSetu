# Stage 11A: existing system audit and proposed architecture

**Date:** 3 December 2026
**Type:** read-only audit. No source code was modified.
**Baseline audited:** branch `city-poc` @ `b9cf91e`, tag `city-poc-for-review`.
**Status:** this was the plan for review.

**Update (Stage 11B, 3 Dec 2026):** decisions D1–D4 were authorised and 11B is implemented. See `docs/STAGE11_IMPLEMENTATION_STATUS.md`. Stages 11C–11H are not authorised.

Classification labels used throughout:

| Label | Meaning |
|---|---|
| **IMPL** | Already implemented and in the city simulation |
| **PART** | Partially implemented |
| **NEW** | New implementation required |
| **EXT** | Requires external data |
| **ENG** | Requires engineering validation |
| **NOCLAIM** | Not feasible to claim yet |

## 1. Verified repository status

| Item | Reported | Verified |
|---|---|---|
| Branch / HEAD | `city-poc` / `b9cf91e` | ✔ same; working tree clean |
| Tag | `city-poc-for-review` → `b9cf91e` | ✔ |
| Historical tags | stage1 … stage4d | ✔ 14 tags present, including `stage4b-feeder-opt-accepted` → `8727dc9` and `stage4d-for-review` → `92ba98b` |
| Tests | 217 passed | ✔ 217 collected; full re-run result recorded in §11 |
| Network | 1 substation, 3 primary feeders, 12 nodes | ✔ `cities/reference_city.json`: GRID-33, SS-1, PF-1/2/3, DT-C1, DT-W1, BESS-1-TX, DT-H1, DT-T1, IND-1-HT, plus FDR-01 (Engine 2: head, 3 branches, DT-01/02/03) |
| Residential | FDR-01, 408 homes, 3 DTs | ✔ through `city_adapter`. The s4b_* configurations have 408 homes from 84 CEEW meters; copies carry about 80 % of the energy |
| Sectors | 6 + PV + BESS | ✔ `suryasetu/sectors.py` (industrial, commercial, institutional, municipal, transport, battery, PV); residential is Engine 2 |
| Results | 3 scenarios × 5 methods | ✔ `results/city/S1_head`, `S2_local`, `S3_insufficient`, `summary`, `adapter_check` (PASS), `repeatability_check`, `engine1_household_impact` |
| Stage 4D / 4E | for review / deferred | ✔ no acceptance tag for 4D; 4E is plan-only (`docs/STAGE4E_DEFERRED_ITEMS.md`) |

## 2. Existing city PoC architecture

The data flow is:

`cities/reference_city.json` → `city.City` (topology, validation, path-to-root) + `FlexRegistry` → `sectors.build` (assets: Fixed / Store / PV) → `city_opt.plan` (unmanaged / tariff / static / coordinated LP) → `city_opt.execute` (realised deviations, service protection) → `city_orch.CityRun` (forecast, constraint identification, eligibility, 5 methods, measurement, residuals) → `results/city/*.json` → `dashboard/build_city.py` → `city.html` (static, generated).

The residential part runs as Engine 2 via `city_adapter` (bit-identical to Stage 4B), with an optional time-varying parent limit (`SharedLimit.limit_kw_t`).

Engine 1 (`run_prototype.py`, DT #4417, 251 homes, API, console) is a separate historical application. It is **not** part of the city product, and the Stage 11 brief keeps it that way.

**Structural facts that shape Stage 11:**

1. **One time base.** 96 × 15-minute blocks, one periodic representative day (2020-06-20) per scenario. There is no multi-day chaining in the city layer; Engine 2 chains 4 warm-up days internally.
2. **Planning is once-per-day plus execution.** The city sector LP plans once at 00:00, then execution follows the plan with service protection. Engine 2 re-plans every hour inside the day. There is **no event loop**: nothing can change mid-day in the city layer.
3. **The network graph is a radial tree** (`parent` pointer only). There are no switches, ties, alternate paths or component states.
4. **Engine 2 has no notion of supply availability.** Every home is always energised. An outage cannot currently be fed into Engine 2.
5. **Cost of a run.** Sector planning takes 0.1–0.4 s. Engine 2 coordinated takes 160–430 s per scenario-day on this machine (2 cores). Engine 2 dominates every compute estimate.

## 3. Component matrix

The *Simulated* column means the capability is included in an actual city simulation run.

| Capability | Existing implementation | Connected | Tested | Simulated | Missing functionality |
|---|---|---|---|---|---|
| City topology (radial) | `city.py`, `cities/reference_city.json` | ✔ | ✔ (validation, paths) | ✔ | Switches, normally-open ties, alternate paths, component states, customer connection objects |
| Residential network and homes | Engine 2 via `city_adapter` | ✔ | ✔ bit-identity | ✔ | Supply-availability (outage) input; per-home choice input beyond enrolment/overrides/ack |
| Sector models | `sectors.py` (Fixed / Store / PV) | ✔ | ✔ 11 tests | ✔ | Hotels, universities, government, sewage; backup generation (DG); per-customer granularity (one asset = one site) |
| PV | sectors PV (kWp × NASA irradiance × PR) | ✔ | ✔ | ✔ | PV forecast (planner sees realised irradiance); curtailment; inverter type (grid-following vs grid-forming) |
| BESS | `sectors.battery` | ✔ | ✔ | ✔ | Degradation cost, availability state, backup/islanding mode, reserve for outages |
| Forecasting | Engine 2 persistence (+ device forecasts); 4C LightGBM and 4D MeterAC experimental | Persistence only | ✔ (4C/4D tests) | Persistence only | Sector forecasts (planner uses expected profiles), PV forecast, error scenarios |
| Constraint identification | `city_orch` (forecast vs limits) | ✔ | Indirect | ✔ | Probabilistic congestion risk; intraday re-identification |
| Flexibility registry and eligibility | `FlexRegistry.eligible` (path to root) | ✔ | ✔ | ✔ | Eligibility under altered topology (after switching) |
| Coordination | `city_opt` LP + Engine 2 parent limit | ✔ | ✔ | ✔ | Intraday re-planning in the city layer; joint residential-sector optimum; fault-aware re-planning |
| Execution / M&V | `city_opt.execute` (protection log), Engine 2 RunResult; `mv_design` (Engine 1 / single DT) | Partly | Partly | ✔ (execution) | City-level M&V baseline/settlement; `mv_design` not connected to the city |
| Overload accounting (congestion) | `city_orch.node_metrics` | ✔ | ✔ | ✔ | Kept separate from outages (good); add thermal duration and ageing per node |
| Outage / failure | `reliability.py` (Engine 1 only: overload-trip rule, ageing-based failure expectation, SAIDI/SAIFI-like) | **✘** | Engine 1 only | **✘** | Fault injection, tracing, isolation, restoration, interruption records, scenario SAIDI/SAIFI/CAIDI/ENS (**NEW**) |
| Communication failure | Engine 1 `edge.local_rule_power` ("offline" mode); Engine 2 `ack` mask (Stage 4D O6) | Engine 2 ack only | ✔ | Not in the city | City-level comms-loss scenario; charger fail-safe **NOT IMPLEMENTED** (Stage 4E item 1) |
| Customer participation | Engine 2 enrolment share, overrides, ack; lake consent purposes (Engine 1) | Enrolment/overrides only | ✔ | Enrolment fixed per config | Customer profiles, options, feasibility check, accept/reject/withdraw, incentives (**NEW**) |
| Customer economics | Household ToD bills (`mv.household_bills`), bill-change distribution (city); sector bills at an ASSUMED C&I tariff | ✔ | Partly | ✔ | Incentives, demand charges, production loss, backup cost, ledger reconciliation |
| Utility economics | `economics.py` (Engine 1, DT #4417 kit/opex/deferral, tagged) | **✘** | Engine 1 | ✘ | Procurement cost, programme cost, avoided restoration, upgrade-deferral scenarios, NPV/BCR (**NEW**) |
| Societal / emissions | `config.grid_ef_t_per_mwh = 0.92` (DECK, "upper bound"); `gridfeeds` real all-India mix → CO₂ intensity (Engine 1) | ✘ | ✘ | ✘ | City emissions accounting; outage damage (VoLL); transfer-aware societal ledger (**NEW**, **EXT**) |
| Dashboard | `dashboard/city_template.html` (static, generated) | ✔ to results | Visual check | n/a | Interactive control surface that re-runs the engine (**NEW**); fault and choice views |
| Event log / timeline | None (city layer) | ✘ | ✘ | ✘ | Common event-driven simulator with event records (**NEW**) |
| Power-flow validity | Active power only | n/a | n/a | n/a | Voltage, reactive power, losses, protection, fault current: **ENG** / **NOCLAIM** |

## 4. What reliability modelling already exists

- **City:** **none for outages.** City results measure **congestion only** (overload kWh / hours / max kW on realised loads). That is correct, and it must not be relabelled as reliability.
- **Engine 1** (`suryasetu/reliability.py`, DT #4417 only):
  - **Deterministic overload-trip rule (ASSUMED):** ≥ 100 % for 30 min means a 60-min interruption; ≥ 120 % means a 120-min interruption.
  - **Ageing-scaled failure expectation:** anchored on "~10 % annual DT failure" (a news source) with a 24 h replacement (ASSUMED).
  - **"SAIDI-like / SAIFI-like" per home.**
  - These are useful as a precedent but are not connected to the city, and are single-DT.
- **Engine 2:** none.

**Classification:** congestion metrics **IMPL**. Outage engine and reliability metrics **NEW**. Real failure rates **EXT**. Protection behaviour **ENG** / **NOCLAIM**.

## 5. What customer choice and participation already exists

**Engine 2:**
- **Enrolment share** per transformer: seeded which homes take part; non-participants keep their behaviour.
- **One-tap overrides** (Override: home, kind, start, end), ported into the feeder path in Stage 4D and tested.
- **Device non-acknowledgement mask** (`ack`).
- **Level-0 household service-first rule:** EV energy, AC comfort and pump readiness are capped at the independent optimum.

These are *mechanisms*, not *choices*: nothing generates options, prices them, checks feasibility per offer or lets a customer accept or reject.

**Sectors:**
- Every flexible store is always available to the city controller.
- There is no consent, no offer and no refusal. Infeasible *requirements* are capped and reported (EV), but options are not.

**Engine 1:**
- Consent purposes in the data lake (settlement / research / grid_operations) and API purpose checks.
- Household messages (Hindi/English, `messages.py`).

These are not connected to the city.

**Classification:** participation mechanics **PART** (residential), customer-choice engine **NEW**, behavioural parameters **EXT** (no behavioural data; personas must be labelled SYNTHETIC).

## 6. What economic modelling already exists

**City:**
- Sector bill under an ASSUMED C&I ToD tariff (energy only, export not credited).
- Household ToD bill change per home (Engine 1/2 `household_bills`, with stored-energy credit).
- Worse-off counts and histogram.
- No incentives, no utility ledger, no outage cost, no NPV.

**Engine 1** (`economics.py`, tagged [PRICE]/[ASSUME]/[REG]/[DECK]):
- Device kit cost, gateway, install, cloud opex.
- EV/AC incentives (₹75 / ₹50 per month, ASSUMED).
- DT upgrade capex ₹3.5 lakh with 10 % deferral rate.
- DFPO ₹/kW-yr (REG, "upside only").
- SaaS price, payback.
- DT #4417 only; not connected to the city.

**Prices:**
- The residential engine uses its own price inputs; IEX is internal POC only.
- `grid_ef_t_per_mwh = 0.92` ([DECK], "upper bound").
- `gridfeeds` has a real all-India generation-mix series (Engine 1), which could give a 15-min CO₂ intensity, but the IEX/Grid-India rights need checking.

**Classification:** household and sector bills **PART**. Ledgers, NPV, BCR and sensitivity **NEW**. Procurement price, VoLL, network cost, failure cost **EXT**. Avoided-upgrade cash value **NOCLAIM** without an investment comparison.

## 7. Missing functionality by engine

| Engine | Missing (classification) |
|---|---|
| **A. Physical network and reliability** | Component registry with state (available / failed / isolated / restored) **NEW**. Switch / tie objects (normally-open points, sectionalisers, ASSUMED placements) **NEW**. Alternate-path search with capacity check (active power) **NEW**. Fault tracing → interrupted customer set **NEW**. Isolation / restoration sequence with switching and repair times **NEW** (times **EXT**). Backup resources: hospital DG (**NEW**, ASSUMED), BESS backup mode only with a declared grid-forming inverter and islanding switch (**NEW**, **ENG**). Engine 2 supply-availability input (**NEW**, default off, bit-identity preserved). Cold-load pickup after restoration (**NEW**, simplified, **ENG**). Protection / fault current **NOCLAIM**. |
| **B. Customer and behaviour** | Customer profile objects for every site and home group **NEW**. Option generator per sector **NEW**. Feasibility checker (headroom, relevance, constraints, consent, safety) **NEW**, reusing the registry and LP. Accept / reject / pre-authorise / withdraw **NEW**. Willingness parameters SYNTHETIC **NEW** / **EXT**. New sector sub-types: hotel, university, government, sewage **NEW** (SYNTHETIC). |
| **C. SuryaSetu intelligence** | Sector and PV forecasts with error scenarios **PART** / **NEW**. Intraday city re-planning on events **NEW**. Fault-aware coordination (re-plan with the reduced topology) **NEW**. City M&V baseline and settlement **PART** (`mv_design` is single-DT). |
| **D. Economics** | Three ledgers (DISCOM / customer-sector / society) with transfer tagging **NEW**. Outage damage functions, low/base/high **NEW** / **EXT**. Programme cost and BESS degradation **NEW** (ASSUMED). NPV / BCR / payback only when inputs exist **NEW**. Sensitivity runner **NEW**. |
| **E. Timeline / events** | Event-driven simulator on 15-min blocks with an event log (timestamp, component/customer, type, trigger, state before/after, action, result, ₹) **NEW**. Deterministic seeds **PART** (sector seeds exist; Engine 2 is deterministic). |
| **F. Comparison** | Methods 6 (customer choice) and 7 (reliability resources) **NEW**. Fault scenarios held identical across methods **NEW**. |
| **G. Dashboard** | Interactive control surface that re-runs the engine **NEW**. Network view with states **NEW**. Choice, fault and economics views **NEW**. |

## 8. Recommended shared simulation architecture

**One configuration, one clock, one event log, seven engines behind small interfaces.** Engine 2 stays canonical for homes and FDR-01. Nothing is rewritten.

```
cities/<city>.json  (+ scenarios/<id>.json: faults, choices, economics, seeds)
        │
   CityState  ── topology graph (nodes, branches, SWITCHES/ties, component state)
        │      ── customers (profiles, consent, options)   ── assets (sectors.py)
        ▼
   Clock (96 × 15 min, periodic day; optional N-day horizon later)
        │  each block: events in → engines step → event log + ledgers
        ├─ forecast      (existing persistence + sector/PV expectations)
        ├─ network       (congestion: existing node_metrics; outage: NEW topology states)
        ├─ reliability   (NEW: fault → trace → isolate → switch → backup → repair → restore;
        │                 interruption records → metrics)
        ├─ choice        (NEW: option generation → feasibility → accept/reject → constraints/plan update)
        ├─ coordination  (existing city LP; re-solve on events over the remaining horizon)
        ├─ residential   (Engine 2 via city_adapter; NEW optional supply-availability mask)
        └─ economics     (NEW ledgers fed only by the event log and the realised series)
        ▼
   results/stage11/<scenario>/<method>.json + events.jsonl + ledgers.json
        ▼
   dashboard (generated) + optional local interactive server (existing FastAPI, no new dependency)
```

**Key design decisions proposed for review:**

1. **Congestion and outage are separate record types.**
   - `OverloadRecord`: node, kWh, hours, max.
   - `InterruptionRecord`: customer, component, start, end, cause, momentary or sustained.
   - The metrics read only their own type.
2. **Two-pass integration with Engine 2 for outages.** Engine 2 runs the day as today. Interruptions are then applied as a supply-availability mask: a NEW optional input, `None` by default, so bit-identity holds.
   - During an interruption the homes draw 0, and their unmet service is recorded (EV energy not delivered, AC comfort, pump).
   - After restoration, Engine 2 continues from the stored states (re-plan from that block).
   - The first implementation post-processes an interruption only on non-coordinated modes if this proves too invasive. Any such shortcut is reported as a limitation, not hidden.
3. **Restoration is a rule-based, auditable sequence, not an optimiser:** fault → protection isolates the faulted section (ASSUMED device at a declared location) → manual or automatic switching closes a declared tie *if* the alternate path has active-power headroom after the event (checked block by block) → repair restores the faulted section after the repair time.
   - There is no automatic rerouting without a declared switch.
   - There is no islanding without a declared capable inverter, switch and resource.
4. **Customer choice changes the same objects the controller uses.**
   - An accepted option tightens or relaxes a Store's bounds or availability, or a residential device's enrolment or override.
   - A rejection removes that flexibility from the registry for the event window.
   - The LP re-solves.
   - No UI-only state.
5. **Ledgers are derived only from the event log and realised series.** Incentives are posted twice, as a DISCOM cost and a customer receipt, and **net to zero** in the societal ledger. A reconciliation test asserts this.
6. **Interactive dashboard.** The published, static page holds only the scenario variants that were actually simulated, with "precomputed" labels. A local interactive mode (`uvicorn`, existing FastAPI) recomputes sector, fault and choice changes in seconds.
   - Residential Engine 2 re-runs take minutes, so they are queued, shown as "recomputing", or limited to precomputed variants.
   - A JavaScript re-implementation of the engine is ruled out (it would duplicate the engine).

## 9. Data requirements and missing evidence

| Need | Status | Proposed handling |
|---|---|---|
| Component failure rates, repair and switching times (DT, 11 kV feeder, 33/11 kV transformer) | **EXT**. Not in the repo. Engine 1 cites "~10 % annual DT failure" (news). | Deterministic scenarios first (no rates needed). Annual / expected metrics only after sourcing CEA / DISCOM reliability data or published literature, with citations; otherwise label "synthetic frequency model" |
| Indian SAIDI/SAIFI benchmarks | **EXT** | Context only (CEA / RDSS reports); never used as model outputs |
| Network switching configuration (ties, sectionalisers, NOPs) | **EXT** (synthetic city) | Declared ASSUMED tie points in the city JSON, with capacity |
| Hospital backup (DG size, start time, fuel) | **EXT** | ASSUMED DG with start delay; diesel cost and emissions ASSUMED |
| VoLL / customer damage functions (India) | **EXT** | Low/base/high scenario values from cited literature where found; else explicit placeholders labelled ASSUMED; **no single authoritative value** |
| Procurement cost curve | IEX in repo is internal POC | Use an ASSUMED tariff / price curve for anything shareable; IEX internal sensitivity only |
| Network capex (DT, feeder augmentation) | Engine 1 has a DT price ([PRICE] IndiaMART) | Reuse with tag; feeder / substation capex **EXT** |
| Emission factor | 0.92 t/MWh [DECK upper bound]; CEA CO₂ baseline database is the proper source | Cite CEA if retrieved; otherwise ASSUMED low/base/high |
| Customer willingness to participate | **EXT** (no behavioural data) | SYNTHETIC personas, parameter sweeps, no validation claims |
| Sector sub-types (hotel, university, government, sewage) | **EXT** | SYNTHETIC parameters, as for the existing sectors |
| Grid-forming inverter / islanding capability | **ENG** | Declared per asset; default **not capable** |

## 10. Recommended scenario catalogue (Stage 11 v1, one representative day)

| ID | Event | Where | Tests | Expected honest outcome |
|---|---|---|---|---|
| R1 | DT failure | DT-T1 (depot) | Tracing, no tie, repair | Depot interrupted for the repair time; fleet readiness loss reported |
| R2 | Primary feeder failure | PF-2 (hospital + depot) | Tie to PF-1 *if declared*; headroom check | Partial transfer only within PF-1 headroom; hospital on DG if declared; residual ENS |
| R3 | Lateral fault | FDR-01 BR-03 (DT-03) | Engine 2 supply mask; sectionalising | DT-03 homes interrupted; others unaffected; EV / AC service loss |
| R4 | Substation interruption | SS-1 | Whole city; only declared backups serve | All customers interrupted; critical-load availability = DG / BESS-backed share only |
| R5 | Multiple failure | DT-H1 + PF-1 tie unavailable | N-2 logic | Run only if R2's tie model holds |
| R6 | Extended outage | R2 with 8 h repair | Backup energy exhaustion | DG fuel / BESS SOC limits bind; ENS grows |
| R7 | Communication failure | City controller → sites, 18:00–23:00 | Engine 2 ack mask; sectors fall back to local rules | Congestion returns; no false readiness claims; charger fail-safe NOT IMPLEMENTED |
| R8 | Solar unavailable | Overcast irradiance profile | PV forecast error | Planned vs realised gap; congestion change |
| R9 | Battery unavailable | BESS-1 offline at the event | Plan relies on BESS | Residual congestion rises; reported |
| R10 | Stress + outage | S1 loads + DT-W1 failure | Combined | Both record types reported, separately |
| C1–C4 | Customer choice | Residential acceptance 30/60/90 %; hospital refuses; factory cannot shift; water requirement binds | Choice engine | Participation and refusals visible; infeasible options rejected and logged |

Each reliability scenario runs under the seven methods. Methods 1–5 reuse existing code. Method 6 adds choice. Method 7 adds declared resilience resources (tie switch, DG, grid-forming BESS).

## 11. Compute and implementation complexity

**Compute.** Engine 2 coordinated takes ~160–430 s per scenario-day; sector LPs < 1 s; tracing and metrics are milliseconds.
- **Full matrix:** 10 reliability + 4 choice scenarios × 7 methods ≈ 98 runs. If every run re-ran Engine 2 coordinated, that is about 6–10 CPU-h.
- **With reuse:** Engine 2 results reused where its inputs are unchanged (most methods and every non-FDR-01 fault), and only R3, R4, R7, C1–C3 and the FDR-01-affecting events re-running it, the estimate is **about 1.5–3 CPU-h**.
- Smoke-test timings come before any batch; the plan stops if a run exceeds +10 % of the approved figure.

**Implementation effort** (rough, sequential):

| Stage | Effort | Risk |
|---|---|---|
| 11B reliability (topology states, ties, tracing, restoration, records, metrics, Engine 2 availability mask) | High | Engine 2 change must keep bit-identity |
| 11C customer choice (profiles, options, feasibility, decisions, registry hooks) | Medium–high | |
| 11D economics (ledgers, damage functions, sensitivity, reconciliation) | Medium | Mostly data-assumption risk |
| 11E event timeline (clock, events, intraday re-plan) | High | Integrates everything |
| 11F comparisons | Low code, medium compute | |
| 11G interactive dashboard (static + local server) | Medium–high | |
| 11H red-team | Medium | |

**Full test suite:** 217 tests. The re-run during this audit gave **217 passed in 382 s**.

## 12. Proposed development sequence (each stage stops for review)

0. **11A (this document).** Create branch `stage11` from `city-poc-for-review` (`b9cf91e`), leaving the tag untouched. Commit this audit only.
1. **11B Reliability.** Topology state and ties in the city JSON, with a backward-compatible schema. Fault tracer. Restoration rules. Interruption records. Scenario metrics (SAIDI/SAIFI/CAIDI/ENS; customer-hours; critical availability). Engine 2 supply mask (default off; bit-identity test). Scenarios R1–R4 and R6. Negative tests: no alternate feeder, isolation creates an unserved section, restoration infeasible, battery unavailable.
2. **11C Customer choice.** Profiles, options, feasibility, decisions; registry/LP hooks; C1–C4. Negative tests: refusal, hospital critical, factory cannot reduce, water requirement, EV readiness unmet.
3. **11D Economics.** Three ledgers, transfers, outage damage low/base/high, NPV/BCR gated on inputs, sensitivity. Reconciliation tests.
4. **11E Event timeline.** Clock and event log; intraday re-plan on events; R7–R10.
5. **11F Comparisons.** Seven methods on identical scenarios, with an input-signature check per method.
6. **11G Dashboard.** Static generated page plus local interactive server.
7. **11H Red team.** Claims, reproducibility, adverse scenarios.

The nine Stage 11 documents (architecture, reliability, choice, economics, scenarios, validation, status, limitations) are created at 11B/11C/11D as their content becomes real; this audit carries the plan until then.

## 13. Risks, blockers and feasibility

| Risk / blocker | Severity | Mitigation |
|---|---|---|
| **Engine 2 has no outage input.** Adding one touches the accepted engine. | High | Optional input, default `None`; bit-identity tests (as done for `limit_kw_t`). If too invasive, use post-processing with a declared limitation. |
| **Radial synthetic network has no real switching data.** Restoration results depend entirely on ASSUMED ties. | High (credibility) | Make ties explicit and optional. Show results with and without the tie (method 7 vs 5). Never auto-reroute. |
| **Annual SAIDI/SAIFI/EENS from one day is not valid.** | High (claims) | Scenario metrics only. Annual metrics only with a sourced frequency/repair model; otherwise label "synthetic frequency model". |
| **VoLL / damage values unavailable for India sectors.** | Medium | Low/base/high with citations or explicit ASSUMED labels; no single headline value. |
| **Customer behaviour has no data.** | Medium | SYNTHETIC personas, sweeps; no validation claims. |
| **An interactive UI cannot run Engine 2 in the browser.** Engine 2 re-runs take minutes. | Medium | Local server for sector, fault and choice recompute; precomputed residential variants; label which panels are live. |
| **Scope: the brief describes a full digital city; one sprint budget.** | High | Strict staging with reviews; scenario count limited; reuse Engine 2 runs. |
| **Power-flow validity** (voltage, losses, protection, fault current, islanding). | **NOCLAIM** | Identify the steps (§14). OpenDSS only after a separate approval. |
| **Data rights** (CEEW unverified, IEX internal). | Medium | Shareable outputs use aggregates and synthetic data only. |
| **Comms-loss fail-safe** (Stage 4E item 1). | Known gap | R7 reports the gap; it does not implement the 4E programme. |

**Feasibility verdict:**
- **Feasible as a staged, synthetic research simulation:** deterministic fault scenarios with explicit switching assumptions, auditable interruption records, scenario-level reliability metrics, customer-choice mechanics with synthetic personas, transfer-aware ledgers with sensitivity, and a generated dashboard plus local interactive mode.
- **Not feasible to claim:** real annual reliability of any city, protection or switching validity, voltage feasibility, behavioural validity, or authoritative outage costs.

## 14. Power-system validation steps (for later approval; nothing added now)

| Topic | What it would take |
|---|---|
| Voltage, reactive power, power factor and losses | A 3-phase unbalanced power flow (OpenDSS is the usual choice: a COM/DLL or the `opendssdirect.py` package, a new dependency) plus line impedances, conductor and transformer data for the synthetic network. About 1–2 days to integrate on a time-series basis; compute is small for this size. |
| Thermal constraints | Conductor ampacity; transformer IEC 60076-7 ageing (`thermal.py` exists for one DT). |
| Protection coordination and fault current | Source impedance, relay/fuse curves. A study tool. **NOCLAIM** without it. |
| Switching feasibility | Load-flow check after reconfiguration (voltage, thermal). |
| Islanding and DER restrictions | Grid-forming inverter capability, anti-islanding settings (CEA connectivity regulations), sync and reclose. **ENG**. |

## 15. Request for review

Please confirm or amend:
1. The architecture in §8, especially the **Engine 2 supply-availability input** (default off, bit-identity tested) versus post-processing outages.
2. The **declared-tie** approach and which ties to declare (proposed: PF-1 ↔ PF-2 normally-open tie, ASSUMED capacity).
3. The **backup resources** to model (proposed: hospital DG; BESS backup only if declared grid-forming).
4. The **scenario catalogue** in §10 and the compute budget (≈1.5–3 CPU-h for the full 11F matrix).
5. **Economic sources:** may I search for cited Indian VoLL / customer-damage and CEA emission-factor references, or should I use labelled ASSUMED low/base/high values only?
6. The **dashboard** approach: static generated page plus local FastAPI interactive mode (no new dependency).
7. Starting **11B** next and stopping for review after it.
