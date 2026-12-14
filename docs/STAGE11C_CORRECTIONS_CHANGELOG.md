# Stage 11C corrective revision: changelog

> **Final-fix note (4 Dec 2026).** Superseded in part by `docs/STAGE11C_FINAL_FIXES_NOTE.md` (branch `stage11c-final-fixes`). Corrections to this changelog: the corrective branch has **9** commits on top of `d2e9e73`, not 10. The "395 FEASIBLE" at C1_p60 includes **201 CONTINUE_NORMAL assessments** (households keeping normal operation); only 194 FEASIBLE results are flexible options. The text below is kept as written at `6a4f32d`. The final-fix revision `1dec8f4` was independently reviewed B; see `docs/STAGE11C_ACCEPTANCE_AND_LIMITATIONS_RECORD.md`.

| | |
|---|---|
| Original submission | `d2e9e73` (branch `stage11c`, unchanged); closure review verdict **C: not ready for acceptance** |
| Corrective branch | `stage11c-corrections`, started at `d2e9e73` |
| Original results | `results/stage11c/` (unchanged; historical evidence) |
| Corrected results | `results/stage11c_corrected/`; report `docs/STAGE11C_CORRECTED_SCENARIO_REPORT.md` (generated) |
| Status | For a **fresh independent closure review**. Not accepted. |

The corrected results come from a **different simulation policy** (withdrawal recovery, refused EV delays, a coherent timeline). They are not the original simulation with numbers changed.

## Corrections

| # | Original defect (review) | Corrective change | New tests | Before | After |
|---|---|---|---|---|---|
| P0-1 | Withdrawn households kept comfort debt from the enrolled warm-up days; a non-enrolled svc AC never repays debt, so it persisted all day; the audit skipped withdrawn homes | `options.withdrawn_ac_own_control`: on the measured day a withdrawn metered AC runs the household's own thermostat. Measured use b, harder up to its rating while debt remains, store cap 0 (no pre-cooling), accepted band kept (no erasure by the clamp). Recovery energy is real consumption. `HouseholdPolicy` applies it; outcomes record start/end debt, debt increases and recovery kWh; the audit evaluates every household | `test_withdrawn_ac_recovers_debt_physically`, `test_withdrawn_ac_recovery_limited_by_rating_is_not_erased`, `test_scenario_withdrawn_households_audited`, `test_audit_detects_withdrawn_comfort_violation`, `test_late_withdrawal_and_cache_identity` | Withdrawn homes up to **20.75 K·h** on the measured day (C1_p60, original) | C1_p60: 5 withdrawn ACs, 2 with debt at 00:00 (max 0.876 K), **0 blocks of debt increase, 0 debt left at 24:00**, 0.263 kWh recovery, max 2.82 K·h |
| P0-2 | `PreAuthorisation.covers()` ignored window, maximum action and maximum impact | `PreAuthorisation.check()` evaluates customer, asset selector, scope, scenario, effective-from, expiry, withdrawal, **whole-window containment**, maximum action and maximum impact (metric per asset category), and fails closed on any missing or uninterpretable field. `covers()` raises. The audit checks realised shift and shortfall ex post | `test_preauthorisation_limits` (13 cases), `test_preauthorisation_window` (6), `test_preauthorisation_fails_closed` (5), `test_preauthorisation_through_flow`, `test_preauthorisation_effective_before_warmup` | Window, action and impact not enforced | All enforced. Depot: 16/16 vehicles covered; a 6-24 h window makes all 16 non-controllable (participation FAIL) |
| P0-3 | Participation gate never received the consent state | The six gates are re-assessed at the Eligibility step with `Consent.state_at(00:00)`, the decision status and the pre-authorisation check. The gate assesses and never changes state | `test_participation_gate_states` (11 states), `test_consent_states_through_planner` (withdrawn, expired, late, rejected and accepted-but-infeasible stores never enter the optimiser; the battery needs no consent) | Withdrawn/expired branches dead in runs | Exercised in every case (households) and in the planner test (sites) |
| P0-4 | FEASIBLE unreachable (economic gate always added a condition) | Conditions are typed *outstanding* or *operating*; `executable` defined. The economic gate gives PASS with a note unless an incentive is invented (FAIL) or a declared customer cost limit is exceeded (FAIL) or cannot be checked (UNKNOWN). Electrical gate adds ratings, headroom, relevance, supply and the uncontrolled-shift rule. Safety gate refuses unsupported backup or islanding. Data gate uses provenance classes | `test_all_four_statuses_reachable_through_real_flow`, `test_electrical_gate_depth`, `test_safety_gate_rejects_unsupported_backup`, `test_data_and_economic_gates` | 442 FWC, 4 INFEASIBLE, 0 FEASIBLE (C1_p60) | C1_p60: 395 FEASIBLE, 30 FWC, 21 INFEASIBLE; INSUFFICIENT_DATA via unmapped connection or a missing limit |
| P1 | Tautological or weak tests | EV delay test rewritten (exact masks, start, energy, power for k = 1, 2, 4); EV withdrawal energy test; exact warm-up test; independent registry test; svc and modelled AC tests; unclassified-store test | see the test map | Two always-true assertions, a loose inequality, a self-comparison | Mutation check: 6/6 deliberate breaks detected (below) |
| P1 | Decision timestamps inconsistent with application (acceptance stamped D-1 20:00, applied from D-4); PENDING decisions never closed | One simulation timeline (`consent.py`, `choice_scenarios.json`): standing cohort enrolment decided D-5 12:00, effective D-4 00:00; time-ordered transitions; `resolve_pending` / `Ledger.close`; decision status separate from consent state; standing settings carry their effective day | `test_decision_timeline_and_pending_lifecycle`, `test_measured_day_offer_not_applied_to_warmup`, `test_policy_applied_on_warmup_and_measured_days`, `test_decisions_and_timeline_valid_at_every_share` | Inconsistent; 8 PENDING left OFFERED | Coherent; late joiners closed EXPIRED with reason; 0 PENDING open |
| P1 | Household-run cache keyed on share and parent limit only | Key = (sha256 policy signature of every simulation-relevant field, parent-limit hash) | `test_policy_signature`, `test_late_withdrawal_and_cache_identity` | Latent wrong reuse | Different policies never share a run |
| P1 | Modelled-AC and unclassified-store paths untested | Fixture tests; modelled-AC feasibility now carries an operating condition saying the band is soft | `test_modelled_ac_tmax_path_planner_and_physics`, `test_modelled_ac_feasibility_is_conditional`, `test_unclassified_store_excluded_but_accounted` | Untested | Tested. The modelled-AC band is shown to be **soft (not enforced)** |
| P2 | Docs: parent-limit explanation, customer outcomes, attribution, safeguard S9, C3 | Generated corrected report with bill/comfort trade-off, attribution, parent-limit comparison, C3 disclosure; S9 rewritten | report generator | Incorrect statements | Corrected (see below) |
| found during the run | Late joiners who decline a device were timestamped before their offer (seen at 90 %) | Decline timed at the late decision | `test_decisions_and_timeline_valid_at_every_share` | ConsentError at 90 % | Fixed |

**Documentation corrections:**
- C2's parent limit is **identical** to C1_p60's.
- C3's differs in 2 blocks and C4's in 15, and household results are still identical. Where the limits differ, the realised FDR-01 head stays at least 229.4 kW (C3) and 16.4 kW (C4) below the changed limit.
- C1_p60's parent limit is below the 265.2 kW head limit in 13 blocks.
- The PF-1 and SS-1 overload reduction comes from site coordination and the battery (attribution table), not from household participation.
- Residential participation changes SS-1 overload only marginally, and not monotonically: 0.76 / 0.84 / 0.56 / 0.12 kWh at 0 / 30 / 60 / 90 %.

## Test quality map

| Requirement | Test | What it asserts | Failure detected (deliberate break) |
|---|---|---|---|
| Pre-authorisation window | `test_preauthorisation_window` | whole-window containment; before, after and extending windows refused | window check removed → fails |
| Pre-authorisation maximum action | `test_preauthorisation_limits` | exactly at the limit passes; 180.01 > 180 refused | action check removed → fails |
| Pre-authorisation maximum impact | `test_preauthorisation_limits` | 0.01 kWh shortfall > 0 refused | impact check removed → fails |
| Withdrawal comfort | `test_withdrawn_ac_recovers_debt_physically` | no increase, no erasure, recovery energy = debt, no pre-cooling; the old path keeps the debt | own-control disabled → fails |
| Consent-aware participation | `test_participation_gate_states` | outcome per state; executable only on PASS | consent state ignored → fails |
| FEASIBLE reachable | `test_data_and_economic_gates`, `test_all_four_statuses_reachable_through_real_flow` | an accepted pump pre-shift is FEASIBLE | economic gate always conditional again → fails |
| EV withdrawal energy | `test_ev_withdrawal_day_energy_accounting` | yesterday's delayed evening + today's tail = need (5.341 kWh); old code short by p × k × 0.25 (= 5.041 kWh) | (reproduces the old defect inside the test) |
| EV delay mechanics | `test_ev_delay_mechanism` | masks, start, energy and power, k = 1, 2, 4, all DT-03 EVs | — |
| svc AC band | `test_svc_ac_planner_and_physics_use_the_same_band` | every accepted AC within its band; the 0.5 K band is actually reached (> 0.49 K) | — |
| Modelled AC | `test_modelled_ac_tmax_path_planner_and_physics` | planner + physics within tmax when capacity suffices; exceeded and reported when not (soft) | one synthetic configuration only |
| Unclassified store | `test_unclassified_store_excluded_but_accounted` | UNCLASSIFIED, INFEASIBLE, not planned, executed = unmanaged, the planner's node violation reproduced independently | — |
| Registry | `test_bounded_copy_and_registry` | eligible set equals an independently computed set; excluded reasons for rejected, withdrawn and expired | — |
| Timeline | `test_decision_timeline_and_pending_lifecycle`, `test_measured_day_offer_not_applied_to_warmup`, `test_policy_applied_on_warmup_and_measured_days` | lifecycle, time ordering, per-day enrolment and comfort parameter | — |
| Cache identity | `test_policy_signature`, `test_late_withdrawal_and_cache_identity` | same policy → same key; enrolment, band, EV mask, overrides, withdrawals → different; the late-withdrawal case is not reused | — |
| 0 % equivalence | `test_zero_participation_bit_identical_and_warmup_policy` | bit-identical on all 3 DTs; non-participants identical | — |

Mutation check: a temporary script (not committed) applied six deliberate breaks one at a time, ran the targeted tests and restored each file with `git restore`. All six were detected.

**Vacuous or limited tests**, kept but not claimed as validation:
- "no household battery offer": no battery exists in Engine 2;
- data-centre and critical-IT protection: not modelled;
- the modelled-AC tests: one synthetic configuration only.

## Remaining limitations

See `docs/STAGE11C_LIMITATIONS.md`. In particular:
- no behavioural validation;
- the modelled-AC band is soft;
- the late-withdrawal path uses the one-tap override and is exercised in tests only;
- the electrical gate is active power only;
- customer benefit is not demonstrated.
