# Stage 11: customer safeguards and engineering-constraint traceability (Stage 11C, final acceptance-condition patch)

## Safeguards

| # | Safeguard | Where it is enforced | Evidence |
|---|---|---|---|
| S1 | CONTINUE_NORMAL is always available and needs no consent | `options.residential_options`, `sector_options`; participation gate | `test_options_existing_assets_only` |
| S2 | No offer for a non-existent asset; no household battery | `options.options_for` raises `NoSuchAsset` | same test (the battery case is vacuous: no household battery exists in Engine 2) |
| S3 | Protected process, clinical and cold-chain loads are never offered or planned | allowlist + safety gate; LP controllable set | `test_feasibility_statuses_by_sector`; audit |
| S4 | Unclassified, missing-envelope or unconsented stores are not eligible | `classify_store`, `has_envelope`, executability | `test_unclassified_store_excluded_but_accounted`; `test_consent_states_through_planner` |
| S5 | Individual instantaneous AC limit ≤ 1 K (0.5 K for comfort-first), **metered (svc) ACs** | `borrow` in the planner and the physics clamp | `test_comfort_band_limits`, `test_svc_ac_planner_and_physics_use_the_same_band`; audit checks every AC |
| S5b | Modelled-AC band is a **soft** planner target only | `tmax`; operating condition in the feasibility result | `test_modelled_ac_tmax_path_planner_and_physics` (one synthetic fixture) |
| S6 | Daily K·h is never claimed as enforced | reports and docs | report notes |
| S7 | Consent transitions are valid and time-ordered | `consent.TRANSITIONS`; `Consent.to(at=)`; `ConsentError` | consent and timeline tests; audit re-checks every history |
| S8 | Decisions after 00:00 never enter the day-ahead plan; pending decisions are closed | `resolve_pending`, `Ledger.close`; participation gate CONDITIONAL (outstanding) | `test_decision_timeline_and_pending_lifecycle`; audit |
| S9 | Withdrawal stops flexible action. **Households:** the device is excluded from the household hook's enrolment and standing settings from the effective time (before the planning point: no enrolment; after it: one-tap override from that block); a metered AC returns to its own thermostat and repays carried debt physically. **Sites:** the store is excluded from the planner's controllable set and listed in `FlexRegistry` with the reason. | `HouseholdPolicy.measured_off` / `late`; `withdrawn_ac_own_control`; `sector_decisions` | `test_withdrawn_ac_recovers_debt_physically`, `test_scenario_withdrawn_households_audited`, `test_late_withdrawal_and_cache_identity`, `test_bounded_copy_and_registry` |
| S10 | Household override is honoured | Engine 2 `Override` (forced) | C1–C4 OVERRIDDEN devices |
| S11 | Uncontrolled demand is never dropped or counted twice | `_plan_controllable` background + `own_control` | demand-preservation and unclassified-store tests (independent recomputation of the planner's node violation) |
| S12 | Canonical assets are never mutated | `bounded_copy`, `_requirement_copy`; asset hash per case | `canonical_assets_unchanged` |
| S13 | Default paths are unchanged | `controllable=None`, `own_control=None`, `household_policy=None`, `FlexRegistry` defaults | full regression |
| S14 | 0 % participation = unmanaged, bit for bit; non-participants identical to unmanaged at every level | `HouseholdPolicy` | C1_p00; `non_participant_devices_identical_to_unmanaged` in every case |
| S15 | Existing tariffs only; no invented incentive; a declared customer cost limit is enforced | economic gate | `test_residential_feasibility`, `test_data_and_economic_gates` |
| S16 | No raw meter data or meter identifiers in outputs | `tools/choice_run.py` | `profiles.json` note |
| S17 | Pre-authorisation covers an offer only within **every** limit (customer, asset, scope, scenario, effective dates, withdrawal, whole window, maximum action, maximum impact); fails closed | `PreAuthorisation.check` | boundary tests (`test_preauthorisation_*`); audit checks realised shift and shortfall ex post |
| S18 | Consent is assessed with its actual state at the planning point | `Consent.state_at`; second assessment | `test_participation_gate_states`, `test_consent_states_through_planner` |
| S20 | An uncontrolled EV delay into a more loaded period above a limit is refused | electrical gate (`ev_delay_shift`); violation names the element and first block | `test_ev_shift_rule_rejects_congested_destination` (deterministic fixture; fails if the rule is disabled) |
| S21 | Pre-authorisation magnitudes are validated: non-negative, finite, whole blocks where counted, one compatible metric per category | `consent.METRIC_DOMAIN`, `_valid` | `test_preauthorisation_*_validation` |
| S22 | A withdrawn AC's stored cooling is never erased | `withdrawn_ac_own_control(mode=...)`, mode chosen from the start state | `test_withdrawn_stored_cooling_preserved`, `test_stored_cooling_mode_selected_from_start_state`; audit state-balance check |
| S19 | A cached household run is reused only for an identical policy | `HouseholdPolicy.signature` in the cache key | `test_policy_signature`, `test_late_withdrawal_and_cache_identity` |

## Engineering-constraint traceability matrix

| Constraint | Source / basis | Representation | Gate / mechanism | Test / audit | Status |
|---|---|---|---|---|---|
| Household AC comfort band ≤ 1 K (metered svc ACs) | D2; Engine 2 band (`AC_KWH_PER_K` 0.22) | svc `borrow` | operational gate; planner + physics | comfort tests; audit | ENFORCED (instantaneous) |
| Modelled-AC band | D2 | `tmax` | planner soft penalty only | fixture test | SOFT, NOT ENFORCED (no such AC on FDR-01) |
| Withdrawn AC comfort | closure review | own thermostat with recovery | household hook | withdrawal tests; audit | DEBT NEVER INCREASES; recovered physically |
| AC daily comfort use | Stage 4D soft caps | reported K·h | none (reported) | report | REPORTED ONLY |
| EV energy by 07:30 | Engine 2 EV model | `need_due`, `depart_block`, `avail` | operational screening; physics; coordinated guarantee | EV delay test; per-device outcome | ENFORCED for coordinated; delay screened, realised reported |
| Pump water readiness | Engine 2 pump (`borrow` 0) | store ahead of use | operational gate | engine tests | ENFORCED |
| IND-1 process flow, air pressure, production quota | city configuration (SYNTHETIC) | PROTECTED stores on own control | safety gate | audit | PROTECTED |
| IND-1 effluent treatment quota | city configuration | production store | LP hard constraint | sector outcomes | ENFORCED |
| C3 continuous treatment 17:00–23:00 | A11-41 (SYNTHETIC) | `p_min` = reference on a bounded copy | operational gate (LP potential 0) → INFEASIBLE | `test_feasibility_statuses_by_sector`; audit C3 | BINDS → own control |
| COM-1 cold-room band | city configuration | PROTECTED store | safety gate | audit | PROTECTED |
| COM-1 HVAC comfort band | city configuration | thermal store bounds | LP hard constraint | sector outcomes | ENFORCED |
| HOS-1 critical loads (ICU, OT, imaging, life safety, critical-zone HVAC) | city configuration | protected Fixed loads | never a store; never offered | `test_hospital_critical_never_offered` | PROTECTED |
| HOS-1 discretionary loads | city configuration | stores; clinical-override condition | safety gate condition | C2 | ENFORCED / refusable |
| WTR-1 reservoir minimum (30 %), maintenance hours | city configuration | store bounds; `p_max` 0 13:00–14:00 | LP hard constraint | sector outcomes | ENFORCED |
| C4 reservoir ≥ 85 % 16:00–23:00 | A11-42 (SYNTHETIC) | `s_min` on a bounded copy | operational gate (potential reduced; binding) | test; audit C4 | BINDS (planned with it) |
| DEP-1 vehicle energy at departure | city configuration | EV store requirement | LP hard constraint; pre-authorisation max impact 0 kWh, max action 180 kWh, window | preauth tests; audit ex post | ENFORCED |
| BESS-1 power, energy, end-of-day state of charge | city configuration | battery store | LP hard constraint; not outage backup | sector outcomes | ENFORCED |
| Network node limits (SS-1, PF-1..3, DTs) | city configuration | LP soft (violation minimised first) | city LP | network table | MINIMISED, REPORTED |
| FDR-01 shared and transformer limits | Engine 2 configuration | Engine 2 limits + parent limit | Engine 2 L1 lexicographic; electrical gate (headroom, uncontrolled-shift rule) | network table; electrical tests | MINIMISED, REPORTED |
| Supply availability | Stage 11B | supply masks (none in C1–C4) | electrical gate | `test_electrical_gate_depth` | CHECKED WHEN GIVEN |
| Voltage, reactive power, protection | n/a | not modelled | none | n/a | NOT MODELLED |
