# Stage 11: feasibility rules (Stage 11C, corrected revision)

`suryasetu/feasibility.py`. Each option of each customer asset is assessed twice:
1. **At the offer**, with consent state OFFERED (the participation gate then says the decision is outstanding).
2. **At the 00:00 planning point**, with the consent state actually in force then, the decision status and, for a pre-authorisation, the full `PreAuthorisation.check()`.

Only the second result decides whether the option may enter a plan.

## Gate outcomes

Each gate is PASS, FAIL, UNKNOWN or CONDITIONAL. Each records:
- passed, failed and unknown conditions;
- **conditions**, each typed:
  - *outstanding*: must be satisfied before the action may enter a plan;
  - *operating*: attached to an action that is permitted;
- informational notes, binding constraints and evidence.

| Gate | What it checks (only what the model supports) |
|---|---|
| electrical | **Mapping:** connection mapped (UNKNOWN if not). **Ratings:** every rated element on the path has a declared limit (transformer = rating × pf × capacity_limit_pu; FDR-01 head limit; PF-1/2/3; SS-1; site DTs). A missing limit is UNKNOWN; branches with no declared rating are noted, not assessed. **Headroom:** planner-forecast (expected, unmanaged) loading and minimum headroom per element. **Network relevance:** is any element on the path expected within 3 % of its limit? If none, "no network benefit is credited". **Supply:** an unsupplied element during the option's active window is a FAIL (C1–C4 have no outage). **Uncontrolled shift (EV delay):** FAIL if the destination period is above the limit at a rated element and more loaded than the source. **Not assessed:** voltage, reactive power, phase balance, protection, power quality (no power flow is run). |
| operational | Metered AC band ≤ 1 K (FAIL above). A modelled AC gets an operating condition: soft target, not clamped. EV delay: usual-pattern energy by 07:30. Pump pre-shift: ahead of use only. Site stores: the **theoretical single-store reduction potential** (see below). A scenario requirement on a bounded copy is recorded as binding. |
| safety_critical | PROTECTED and UNCLASSIFIED stores FAIL. An action that relies on backup or islanding FAILs unless the asset declares `grid_forming` and `islanding_switch` (none does). Hospital discretionary loads carry the operating condition that clinical staff may override. |
| participation | The actual consent state (table below). CONTINUE_NORMAL needs no consent. The utility battery passes as a utility resource. |
| economic | Existing tariffs only. An invented incentive FAILs. If the customer declares a maximum bill increase it is enforced (FAIL above; UNKNOWN if no indicative bill change is available). Otherwise PASS with a note: the indicative bill impact is reported ex post, and full economic viability is Stage 11D. |
| data_confidence | Provenance class of the customer's data: MEASURED, OFFICIAL_STATISTICS, INDUSTRY_BENCHMARK or MODELLED_FROM_REAL_INPUTS → PASS; SYNTHETIC_ASSUMED → PASS with the operating condition "validate before any real-world use"; MISSING → UNKNOWN. A store with no explicit envelope → UNKNOWN. Households are MODELLED_FROM_REAL_INPUTS; sites and the battery are SYNTHETIC_ASSUMED. |

**Participation by consent state** (assessed, never changed; the lifecycle belongs to `consent.py`):

| State | Gate |
|---|---|
| NOT_ENROLLED, REJECTED, WITHDRAWN, EXPIRED, INFEASIBLE | FAIL |
| ELIGIBLE, OFFERED | CONDITIONAL (outstanding: customer decision) |
| ACCEPTED, OVERRIDDEN with an actionable decision | PASS (the override is honoured in its window) |
| ACCEPTED with a PENDING / EXPIRED decision | CONDITIONAL (outstanding: not actionable at this planning point) |
| PRE_AUTHORISED / ACCEPTED on a pre-authorisation | PASS only if `check()` covers the offer; otherwise FAIL. A PRE_AUTHORISED state without a check fails closed. |

## Status: exactly one of four

| Status | Meaning |
|---|---|
| **FEASIBLE** | Every supported hard requirement passes and nothing is outstanding or attached. It does **not** mean the customer saves money, that the action is economically beneficial, or that it is validated in the field. |
| **FEASIBLE_WITH_CONDITIONS** | Permissible, with explicit conditions. If any condition is *outstanding*, the option may not enter a plan until it is met. |
| **INFEASIBLE** | A gate fails; the reason names the binding constraint. |
| **INSUFFICIENT_DATA** | No gate fails, but essential information is missing. It is never replaced by an assumption. |

`executable` = FEASIBLE, or FEASIBLE_WITH_CONDITIONS with no outstanding condition. A store is controllable, and a household device is enrolled or given its standing setting, **only if executable**.

All four statuses occur through the real assessment path (`test_all_four_statuses_reachable_through_real_flow`):
- **FEASIBLE**: households at the planning point, e.g. an accepted pump pre-shift;
- **FEASIBLE_WITH_CONDITIONS**: synthetic site envelopes, hospital clinical override, late joiners (outstanding);
- **INFEASIBLE**: protected stores, C3, rejected / withdrawn consent, EV delays into a more loaded period;
- **INSUFFICIENT_DATA**: an unmapped connection, or a required element without a declared limit.

`engineering_validation_required = True` on every result.

## Site screening calculation

`reduction_potential` measures **theoretical single-store reduction potential under the store's own operating limits**. It is the kWh by which the store's consumption in the ASSUMED 18:00–22:00 window could fall below its expected unmanaged schedule, keeping its inventory bounds (with the 5 % planning reserve), quotas, recovery and ramps.

It is **not**:
- a network-feasible schedule;
- an accepted customer action;
- an executed response;
- a guaranteed saving.

Each store is assessed alone, so constraints that stores share are not represented there. The city LP decides the actual schedule.
