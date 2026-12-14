# Stage 11: customer choice model (Stage 11C, corrected revision)

> Corrected revision on branch `stage11c-corrections` (from the original submission `d2e9e73`). Changes are listed in `docs/STAGE11C_CORRECTIONS_CHANGELOG.md`; corrected results are in `results/stage11c_corrected/`. The original submission's results in `results/stage11c/` are kept unchanged as historical evidence.

| | |
|---|---|
| Code | `suryasetu/customers.py`, `suryasetu/consent.py`, `suryasetu/options.py`, `suryasetu/feasibility.py`, `suryasetu/choice_sim.py` (orchestration) |
| Engine hooks (optional, default off) | `city_opt.plan(..., controllable=None)`, `city_opt.execute(..., own_control=None)`, `FlexRegistry.add_asset(..., controllable=None, reasons=None)`, `ResidentialFeederAdapter.run(..., household_policy=None)` |
| Configuration | `cities/reference_city_customers.json`, `cities/choice_scenarios.json` |
| Runs | `tools/choice_run.py` → `results/stage11c_corrected/` (refuses `results/stage11c/`); audit `tools/audit_choice.py`; report `tools/choice_report.py` → `docs/STAGE11C_CORRECTED_SCENARIO_REPORT.md` |
| Tests | `tests/test_stage11c_choice.py`, `tests/test_stage11c_corrections.py` |

Everything customer-facing here is **SYNTHETIC**: personas, participation, decisions, process and service requirements. The stage tests whether the platform *respects* customer choice and operating constraints. It does not show how real customers behave.

## 1. Pipeline (one case, no parallel event loop)

```
profiles ──► 1 Offer ──► 2 Feasibility ──► 3 Decision ──► 4 Eligibility ──► 5 Plan (00:00) ──► 6 Execution ──► 7 Outcome
 (customers)  (options)   (6 gates, consent   (consent ledger,   (6 gates again with    sites: city LP       sites: execute      per customer,
                          OFFERED)            timed transitions) the ACTUAL consent    homes: Engine 2      homes: Engine 2      per node
                                                                 state at D 00:00;     coordinated_parent   physics
                                                                 executable only)      + HouseholdPolicy
```

Each offer's audit trace in `ledger.trace` runs exactly through Offer → Feasibility → Decision → Eligibility → Plan → Execution → Outcome; `consent.Ledger.step` refuses a stage out of order or recorded twice.

- The **Feasibility** step assesses the offered option with the consent state OFFERED (participation gate CONDITIONAL: decision outstanding).
- The **Eligibility** step re-assesses it with the consent state actually in force at the 00:00 planning point (`Consent.state_at`), the decision status, and, for a pre-authorisation, the full `PreAuthorisation.check()`.
- Only an **executable** result enters a plan: FEASIBLE, or FEASIBLE_WITH_CONDITIONS with no outstanding condition (`docs/STAGE11_FEASIBILITY_RULES.md`). A customer acceptance never overrides a failed electrical, operational or safety gate.

## 2. How choices reach the two engines

**Sites (city LP).** The controllable set is every store that is all of:
- allowlisted;
- FEASIBLE or FEASIBLE_WITH_CONDITIONS;
- ACCEPTED, pre-authorised or a utility resource;
- decided before 00:00.

`city_opt.plan(assets, "coordinated", ..., controllable=set)` plans only those stores. Every other store keeps today's control:
- its expected unmanaged schedule is its plan;
- the same schedule is added as fixed background load at its node, so its demand stays in every node constraint and is counted once (`test_plan_controllable_defaults_and_demand_preservation`).

`execute(..., own_control=names)` runs those stores with `sectors.default_schedule` against realised conditions, exactly as `unmanaged()` does. With `controllable=None` and `own_control=None` the City PoC code path runs unchanged. With every store controllable the result is bit-identical to the default (tested).

Scenario requirements, such as C4's reservoir minimum, act on **bounded copies** (`options.bounded_copy`, `choice_sim._requirement_copy`). The canonical assets are never mutated; each case checks this with a hash of the store arrays.

**Households (Engine 2).** `ResidentialFeederAdapter.run(..., household_policy=policy)` passes a `choice_sim.HouseholdPolicy` to `feeder_opt.chain_feeder` as its existing `household_fn` hook. `chain_feeder` already calls that hook on **every chained day**: the 4 warm-up days and the measured day. So enrolment and standing settings are consistent across the warm-up (D1), with no change to Engine 2. The policy returns:
- `enrolled`: the devices the coordinated planner may control;
- `overrides`: on the measured day only.

It also applies standing settings to that day's freshly built device objects: the AC band through `borrow` or `tmax`, and the EV delay through `avail` and the delayed baseline. With nothing standing, every device is un-enrolled and Engine 2 reproduces the unmanaged run **bit for bit on DT-01, DT-02 and DT-03** (`test_zero_participation_bit_identical_and_warmup_policy`, and case `C1_p00`).

Each standing setting carries the day it became effective; the hook applies it only on chained days at or after that day (`test_measured_day_offer_not_applied_to_warmup`). For a household that **withdrew before the planning point**, the measured day carries no flexible action. A metered AC returns to the household's own thermostat and physically repays any comfort debt carried from the enrolled warm-up days, with the recovery energy counted as consumption (`options.withdrawn_ac_own_control`). A withdrawal **after** the planning point is executed through the existing one-tap override from that block (`consent.withdrawal_effect`), because Engine 2 cannot change enrolment within a day.

**Household-run cache.** A residential run is reused only when both the policy signature (sha256 of every simulation-relevant field: standing settings with their parameters and effective days, withdrawals, overrides, late withdrawals, policy version and date) and the parent limit match (`HouseholdPolicy.signature`, `test_policy_signature`, `test_late_withdrawal_and_cache_identity`).

`FlexRegistry` reflects consent: a non-protected store outside the controllable set is listed with an `excluded` reason and contributes no eligible flexibility.

## 3. Planning point and timeline

The day-ahead plan is made at 00:00 of the measured day. The full timeline (simulation-local time, IST) is in `docs/STAGE11_CUSTOMER_PARTICIPATION_MODEL.md` §3:
- the standing cohort enrolment is decided at D-5 12:00 and is effective from D-4 00:00, before the first warm-up day;
- a late acceptance (D 07:00) of an offer valid for day D only can never enter a plan, so it is closed as EXPIRED with a reason;
- withdrawals carry their own time;
- overrides act within the day through Engine 2's override mechanism.

## 4. Output schema for Stage 11G (`results/stage11c/<case>.json`)

| Key | Content |
|---|---|
| `case`, `date`, `participation_share`, `participation` | case identity; eligible households (234), participants |
| `residential.comfort`, `residential.bill`, `residential.withdrawn`, `residential.ev_groups`, `residential.pump_service` | all-household comfort statistics, bill distribution, withdrawn-household recovery, EV rebound evidence, pump service |
| `residential_cache_key` | policy signature and parent-limit hash used for the household-run cache |
| `residential.device_states` | devices per final outcome (ACCEPTED, REJECTED, WITHDRAWN, WITHDRAWN_AFTER_PLANNING, PENDING_EXPIRED, OVERRIDDEN, INFEASIBLE) |
| `residential.outcomes` | Engine 2 customer outcomes against the unmanaged run (EV readiness, AC K·h, bill-change distribution) |
| `residential.persona_outcomes` | per persona: households, ΔK·h against unmanaged, homes above 1 K·h warmer, EV shortfall |
| `residential.ac_individual_band_respected`, `bit_identical_to_unmanaged`, `household_policy_calls` | safeguard evidence |
| `sectors.decisions[]` | per store: option, scenario choice, decision, consent basis, consent at the planning point, technical status, status at the planning point, executable, binding constraints, evidence, pre-authorisation check, full `feasibility_result` |
| `sectors.outcomes` | per site: net load, services met, components |
| `network.nodes`, `network.unmanaged_nodes` | `node_metrics` per city node and per FDR-01 limit (peak, overload kWh, hours, limit) |
| `registry_excluded` | FlexRegistry entries excluded by consent or feasibility |
| `ledger` | consents (state and history), decision records, per-offer 7-stage trace, state counts |
| `canonical_assets_unchanged` | True if no canonical asset array changed |

Also written:
- `profiles.json`: facility profiles in full; residential mapping fields only, with no per-home metered quantities or meter identifiers;
- `comparison.json` (including the network attribution: sites unmanaged, sites without the battery, sites with it), `reproducibility.json` (canonical hashes), `runtime.json`, `audit_report.json`.

Volatile fields (`runtime_s`, `residential_run_reused`) are excluded from the hashes and from the case files.
