# Stage 11: customer participation model (Stage 11C, corrected revision)

> Corrected revision (`stage11c-corrections`). Changes from the original submission (`d2e9e73`): the decision timeline, the pending lifecycle, the withdrawal semantics and full pre-authorisation enforcement. See `docs/STAGE11C_CORRECTIONS_CHANGELOG.md`.

## 1. Who the customers are

| Group | Count | Representation | Population weight |
|---|---|---|---|
| FDR-01 households | 408 (DT-01 200, DT-02 128, DT-03 80) | Engine 2 homes: a **synthetic population built from 84 real CEEW meters** (copies; about 80 % of energy from copies) | 1 connection entity each; no scaling invented |
| Households with an existing flexible device | 234 (173 ACs, 185 pumps, 61 EVs; all ACs are metered-service "svc" ACs) | as above | |
| Sites | IND-1, COM-1, HOS-1, WTR-1, DEP-1 | single representative site each | 1 |
| BESS-1 | 1 | utility resource, **not a customer** | n/a |

Every profile carries the fields in the Stage 11C brief, from `customer_id` through `model_fidelity`, plus `mapping_status`, `network_path` and `persona` (`customers.CustomerProfile`). Network mapping is resolved from the city and the Engine 2 feeder configuration:
- households: transformer → branch → FDR-01 → PF-1 → SS-1;
- sites: their node's path to the grid.

**A connection that cannot be resolved is `INSUFFICIENT_DATA`** and is never guessed. The fixture `COM-X-UNMAPPED` tests this.

**Not modelled** (listed in the configuration; no offers are generated for them):
- batch manufacturing;
- steel / induction furnace;
- a separate office building;
- a school;
- public EV charging;
- a data centre / critical IT;
- a household battery.

## 2. Participation (SYNTHETIC COHORT ASSUMPTION)

- **Eligibility:** a household is eligible if it has at least one existing AC, pump or EV.
- **Participation level:** the share of the 234 eligible households that take part: 0, 30, 60 or 90 % (D3).
- **Nested and seeded:** participants come from one seeded ranking (seed 11003), so the 30 % set ⊂ the 60 % set ⊂ the 90 % set.

**Personas** are seeded (11004), with largest-remainder shares. A participant's persona sets its answer for each device:

| Persona | Share | AC | Pump | EV |
|---|---|---|---|---|
| comfort_first | 0.35 | 0.5 K band | pre-shift | delay 15 min |
| savings_first | 0.30 | 1.0 K band | pre-shift | coordinated (departure guarantee) |
| ev_dependent | 0.20 | 0.5 K band | pre-shift | continue normal |
| minimal_change | 0.15 | continue normal | pre-shift | delay 30 min |

Non-participants answer CONTINUE_NORMAL, recorded as REJECTED.

**Events** are deterministic and SYNTHETIC, applied along the participant ranking:
- every 20th accepting household **withdraws** at D-1 23:00; the withdrawal takes effect at the D 00:00 planning point;
- one in 25 participants is a **late joiner**: offered at D-1 17:00 an offer valid for day D only, it accepts at D 07:00, after the planning point. The acceptance can never enter a plan, so it is closed as EXPIRED (decision status EXPIRED; consent ACCEPTED at D 07:00, then EXPIRED at D+1 00:00). Late joiners are never enrolled on any day;
- one in 20 **overrides** its AC from 18:00 to 20:00 on the measured day (consent OVERRIDDEN at 18:00, back to ACCEPTED at 20:00).

The rates are not calibrated. S11-C04 (an RCT in Delhi and Mumbai) shows that overrides happen in practice, but not at what rate for these offers.

## 3. Consent state machine

| From | Allowed to |
|---|---|
| NOT_ENROLLED | ELIGIBLE, INFEASIBLE |
| ELIGIBLE | OFFERED, PRE_AUTHORISED, INFEASIBLE, NOT_ENROLLED |
| OFFERED | ACCEPTED, REJECTED, EXPIRED, INFEASIBLE |
| PRE_AUTHORISED | ACCEPTED, OFFERED, WITHDRAWN, EXPIRED, INFEASIBLE |
| ACCEPTED | WITHDRAWN, OVERRIDDEN, EXPIRED |
| OVERRIDDEN | ACCEPTED, EXPIRED, WITHDRAWN |
| REJECTED, WITHDRAWN, EXPIRED, INFEASIBLE | ELIGIBLE (new cycle) |

Any other transition raises `ConsentError`. It is never applied, and the state and history are unchanged. Every transition carries its simulation time, and a transition earlier than the last one is refused (`Consent.to(..., at=)`). `Consent.state_at(t)` gives the state in force at time t; the feasibility gate is evaluated with the state in force at the 00:00 planning point.

**Decision records** (`consent.DecisionRecord`) hold:
- decision id, customer, offer id, asset, scenario, planning window;
- the customer's decision and its consent basis: EXPLICIT_OFFER, STANDING_ENROLMENT (SYNTHETIC cohort), PRE_AUTHORISATION, UTILITY_RESOURCE or NONE;
- simulated time, reason, restrictions and resulting availability;
- **decision status** (DECIDED, ACTIONABLE, PENDING or EXPIRED), effective from, effective until, and closure reason.

**Three separate things.** Consent state (`Consent`, the customer's permission), decision status (processing: can this decision act at this planning point?) and planning eligibility (the Eligibility step: is the assessed option executable?) are recorded separately.

## 4. Simulation timeline

Times are (day offset from the measured day D, 15-minute block), simulation-local (IST); D-1 20:00 is (-1, 80).

| Time | Event |
|---|---|
| D-5 00:00 | programme opens: eligible households → ELIGIBLE |
| D-5 09:00 | standing programme offer → OFFERED |
| D-5 12:00 | SYNTHETIC cohort decisions (ACCEPTED with basis STANDING_ENROLMENT, or REJECTED) |
| D-4 00:00 | standing enrolment effective: first warm-up day; warm-up days run under a permission valid at that time |
| D-4 … D-1 | four warm-up days; the household hook applies only standing settings already effective |
| D-1 17:00 | site offers; offers to late joiners (valid for day D only) |
| D-1 18:00 | site decisions (effective at D 00:00) |
| D-1 23:00 | withdrawals (households and the WITHDRAW site option); effective at D 00:00 |
| **D 00:00** | **day-ahead planning point** of the measured day |
| D 07:00 | late acceptances: decision status EXPIRED (no valid planning point left) |
| D 18:00-20:00 | household overrides |
| D+1 00:00 | end of horizon; late joiners' consent → EXPIRED |

**Pending lifecycle** (`consent.resolve_pending`):
- an acceptance at or before a planning point is ACTIONABLE there;
- one after it is PENDING and is carried to the next planning point while its offer is valid, where it becomes ACTIONABLE;
- otherwise it is EXPIRED with a recorded reason (`Ledger.close`).

An offer still valid for a future planning point is never closed as expired. No PENDING decision is left open at the end of a scenario run (audited).

**Withdrawal** (`consent.withdrawal_effect`):
- **At or before the planning point:** the asset is excluded from that plan; no new flexible action on the day. A metered AC goes back to the household's own thermostat and physically repays any comfort debt carried from the enrolled days (recovery energy reported), and nothing is erased.
- **After the planning point:** Engine 2 cannot change enrolment within a day, so the household takes control from the withdrawal time through the existing one-tap override (the AC runs at its rating within its store limits), and the asset is excluded from the next plan.

**Pre-authorisation** (`consent.PreAuthorisation.check`). It covers an offer only when **every** condition holds; any missing or uninterpretable field fails closed:

| Condition | Rule |
|---|---|
| customer | the same customer |
| asset | selector `name:<store>` or `kind:<kind>` matches |
| scope | option kind listed |
| scenario | listed |
| effective / expiry | effective_from ≤ date ≤ expiry (ISO dates, inclusive) |
| withdrawn | not withdrawn |
| window | the offer's **whole** active window lies inside the permission window (overlap is not enough) |
| maximum action | metric by asset category (`ACTION_METRIC`: shifted energy kWh for EV/thermal/tank/buffer/production stores, band K for household ACs, delay blocks for household EV delays); proposed ≤ limit (exactly at the limit passes) |
| maximum impact | metric by category (`IMPACT_METRIC`: departure shortfall kWh for EVs, service-bound breach blocks for thermal/tank/buffer, quota shortfall for production, comfort deviation K for ACs); proposed ≤ limit |

The depot (DEP-1) pre-authorisation:
- **Scope:** `kind:ev` stores, COORDINATED_SCHEDULE, window 0-24 h, scenario S1_head, effective 2020-06-01 to 2020-12-31 (before the warm-up days).
- **Maximum action:** 180 kWh shifted per vehicle per day (above the largest expected need, 166.8 kWh).
- **Maximum impact:** 0 kWh departure shortfall.
- **Ex ante:** the proposed action is the vehicle's expected requirement.
- **Ex post:** the audit checks each vehicle's realised shift and shortfall against the same limits.

`covers()` (the old partial check) now raises.

**BESS-1** is utility-owned. It needs no consent, but its operating constraints still bind in the LP (D5).

## 5. Site decisions (SYNTHETIC)

Scenario values: ACCEPT, REJECT, PRE_AUTHORISED, WITHDRAW (accepted D-1 18:00, withdrawn D-1 23:00), EXPIRE (no answer by the planning point; consent EXPIRED) and LATE (accepted D 07:00; decision EXPIRED). WITHDRAW, EXPIRE and LATE are exercised in the tests (`test_consent_states_through_planner`), not in C1–C4.

| Case | Decisions |
|---|---|
| C1 | IND-1, COM-1, HOS-1 and WTR-1 accept; DEP-1 pre-authorised |
| C2 | As C1 at 60 %, but **HOS-1 refuses** every discretionary offer |
| C3 | As C1 at 60 %. IND-1 accepts, but a **process constraint binds**: effluent treatment must run at its normal rate 17:00–23:00. The result is technically INFEASIBLE, recorded as an operational constraint, with the customer's decision kept as ACCEPTED; it is not a refusal. C3 is a feasibility and consent demonstration only: the auxiliary store was not re-planned in C1 either, so it shows no network difference. |
| C4 | As C1 at 60 %. WTR-1 accepts, but a **service requirement binds**: reservoir at least 85 % full 16:00–23:00. It is planned on a bounded copy. |
