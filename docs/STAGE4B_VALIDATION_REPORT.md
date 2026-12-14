# Stage 4B — Feeder-wide optimisation: validation report

**Project:** SuryaSetu · Team Aura, IIT Mandi · Schneider Electric Yuva Yodha Energy Tech Hackathon 2026, Challenge 03
**Stage:** 4B (feeder-wide coordinated optimisation) · **Status:** for review, not accepted
**Companion document:** `docs/STAGE4B_FEEDER_OPTIMISATION_ARCHITECTURE.md` (formulation, architectures A and B, diagrams)
**Results:** `results/feeder_opt/*.json` (COORD_VERSION 3, one file per scenario plus `summary.json`)

**Evidence labels.** Every number in this report is **SYNTHETIC / SIMULATED**. The model drives a synthetic three-transformer 11 kV feeder with real historical household and appliance data (REAL — HISTORICAL inputs) under stated ASSUMPTIONS (handbook A18 pf 0.8, A19 lossless, A21 screening thresholds). None of it is FIELD-VALIDATED.

---

## 1. Answer to the main question

> *Does coordinating flexible demand across multiple transformers improve distribution-feeder operating outcomes compared with independent local optimisation, without transferring stress to another part of the feeder?*

**Short answer: only in a narrow case. With the forecast SuryaSetu can actually deploy today, the improvement is small.**

1. **When no shared (head or branch) limit binds, coordination adds nothing.** The coordinated LP separates into the independent LPs (this is proven by test, and seen in the results). Across the five scenarios with no binding shared limit (reference, heavy/light, EV mix, PV mix, density mix), coordinated and independent results differ by about 1 kW or less in mean daily head peak and by less than ₹3.5/day in cost. The differences are solver noise in the rolling horizon.
2. **When a shared head limit binds, the deployable (persistence-forecast) coordinated plan helps only slightly:**

   | Scenario | Head exceedance energy, indep → coord (kWh, 6 stress days) | Max exceedance kW | Hours above limit |
   |---|---|---|---|
   | s4b_head_tight (0.65×) | 78.6 → 77.4 (−1.5 %) | 25.3 → 25.2 | 9.25 → 9.25 |
   | s4b_low_enrolment (0.65×, 25 % enrolled) | 411.9 → 402.9 (−2.2 %) | 45.0 → 41.8 | 21.5 → 21.75 |
   | s4b_head_insufficient (0.55×) | 1483 → 1392 (−6.1 %) | 66.1 → **68.6** | 51.5 → **52.75** |

   The reason is the forecast. In s4b_head_tight, the persistence forecast never showed the head limit binding in any re-plan (0 binding re-plans out of 144), so the coordinated planner had nothing to coordinate.
3. **With perfect foresight, coordination clearly beats independent planning on the head.** This is a **DIAGNOSTIC, not deployable**: the planner is given the actual loads, PV, metered AC/pump use and EV sessions.
   - In s4b_head_tight, independent planning still exceeds the head limit for 6.5 h (12.7 kW, 40.5 kWh). Coordinated planning brings it to 0.00015 kWh: 1.5 h at 0.0001 kW, which is the LP's numerical tolerance. Under the conservative reporting rule those hours are still counted as non-compliant.
   - In s4b_low_enrolment, hours above the limit fall from 20.5 to 16.5 and exceedance energy from 363 to 304 kWh.
   - In s4b_head_insufficient, hours fall from 50.75 to 37.75 and exceedance energy from 1386 to 916 kWh (−34 %).

   So **the value of coordination exists, but the forecast currently limits it.**
4. **When transformer (local) limits bind, coordination gives no benefit.** In s4b_local_binding and uc_density_mix, DT-01 and DT-02 exceed 100 % under every strategy:
   - realised hours above 100 % (all DTs, 6 days): independent 20.75, coordinated 20.0–20.25, baseline 36.5;
   - with perfect foresight both fall to 3.0 h, identically.

   Coordination cannot create capacity on an overloaded transformer, and by design (and by the user constraint) it never treats another transformer's spare capacity as available.
5. **Branch limit.** In s4b_branch_limit both A and B exceed the BR-02 limit for 0.25 h by about 2 kW (2.2–2.7 kVA). With perfect foresight both meet it. This is a forecast effect, not a coordination effect.
6. **Stress transfer.** Under the persistence forecast:
   - the largest realised rise in any transformer's peak from coordination is +1.6 kW (DT-02, head_insufficient);
   - no scenario shows any new hour above 100 % or above 80 % on any transformer (hours-above changes are 0 or negative).

   Under the perfect-foresight diagnostic, head_insufficient raises DT-02's peak by 7.8 kW, but it stays below 90 % loading (88.2 %) with no new hours above 80 %. **Coordination therefore did not create a new violation elsewhere on the feeder in any run**, but it does move load between transformers, and this must be watched.
7. **One honest negative result.** In s4b_head_insufficient, coordination lowers total exceedance *energy* but slightly *raises* the maximum exceedance (by 2.5 kW persistence, 5.7 kW oracle) and the hours above the limit (persistence), although the *mean daily* head peak falls by 5.6 kW. This follows from the formulation: the relaxation step minimises **total violation in kWh** (an L1 measure), which can concentrate the residual into fewer, taller blocks. Minimising the peak exceedance instead would be an **objective change** and has not been made (see §8).
8. **Simple rules are sometimes enough** (handbook Scenario 4 and A34). Under uc_head_constraint (0.75×) and uc_heavy_light, `static_guarded` meets every limit, so the recommendation is simple guarded rules. In s4b_head_tight, static guarded (10.25 h, 21.1 kW max) and both SuryaSetu architectures (9.25 h, about 25 kW max) are comparable, and none meets the limit.

**Recommendation per scenario (stress days, generated by the runner, not hand-picked):**

| Scenario | Recommendation |
|---|---|
| three_dt_reference, uc_ev_mix, uc_pv_mix | no event needed |
| uc_head_constraint, uc_heavy_light | simple guarded rules are sufficient |
| s4b_head_tight, s4b_low_enrolment, s4b_head_insufficient, s4b_branch_limit, s4b_local_binding, uc_density_mix | no strategy meets every configured limit; flexibility (with the deployable forecast) is insufficient; reinforcement, authorised load transfer, a better forecast or another engineering intervention may be needed |

---

## 2. What was run

- **Feeder:** synthetic 11 kV feeder FDR-01 with three DTs (DT-01, DT-02, DT-03; 510 kVA total) on branches BR-01, BR-02 and BR-03 (BR-03 is a lateral off BR-02). Head limit in kW = kVA × 0.8 (A18). Lossless aggregation (A19).
- **Scenarios:** 11 in total. Six come from Stage 4A (reference plus five use cases) and five are Stage 4B stress scenarios (`feeders/s4b_*.json`).
- **Days:** six stress days per scenario (the hottest or highest-load days for that load family) and four ordinary days (15 Feb, May, Aug, Nov 2020). Each measured day follows four warm-up days.
- **Strategies on identical inputs:** baseline (unmanaged), tariff_diverse, static_guarded, independent SuryaSetu (A), coordinated SuryaSetu (B). Inputs are shared through load families: scenarios that differ only in limits share the same baseline, tariff, static and independent runs.
- **Diagnostic:** independent_oracle and coordinated_oracle, run on stress days for the six scenarios with a binding shared or local limit.
- **Size:** 60 comparison units and 18 oracle units. Fixed seeds and configuration (`tools/feeder_catalogue.py`). COORD_VERSION 3.

### Stress scenarios required by the authorisation

| Requirement | Scenario | What changes (loads are never altered) |
|---|---|---|
| heavy + 2 light | uc_heavy_light | density DT-01 1.0, DT-02/03 0.5 homes/kVA (Stage 4A) |
| head binding | s4b_head_tight (0.65×), uc_head_constraint (0.75×) | head limit only |
| multiple DTs binding | s4b_local_binding | density 1.3/1.0/0.6, stiff head 1.2× |
| unequal EV | uc_ev_mix | EV 30/15/5 % |
| unequal PV / reverse flow | uc_pv_mix | PV 40/15/5 % |
| low enrolment | s4b_low_enrolment | enrolment 25 % on every DT, head 0.65× |
| insufficient flexibility | s4b_head_insufficient (0.55×) | head limit only |
| branch limit | s4b_branch_limit | BR-02 capacity 0.8 × downstream ratings (208 kVA) |

**Disclosure (handbook Rule 15).** The 0.65× and 0.55× head limits were **added after a trial run** showed that independent optimisation already met the original 0.75× limit, so no head stress remained. They are configured limits, not changes to loads or EV requirements, and they are stated as such in the catalogue code and in each scenario's description. No overload was forced by changing household data.

---

## 3. Results tables (stress days, persistence forecast unless marked)

Columns:
- **pk** = head peak kW;
- **h>L** = hours above head limit;
- **exc** = max head exceedance kW;
- **DT%** = highest transformer loading;
- **h>100** = transformer-hours above 100 %, summed over DTs and days;
- **EV** = EV readiness %;
- **₹/d** = feeder cost per day.

Hours are in 15-minute blocks.

**s4b_head_tight** (head 265 kW / 331.5 kVA)

| Strategy | pk | h>L | exc | DT% | h>100 | EV | ₹/d |
|---|---|---|---|---|---|---|---|
| baseline | 318.7 | 23.25 | 53.5 | 98.6 | 0 | 100 | 29 905 |
| tariff_diverse | 321.1 | 22.75 | 55.9 | 97.3 | 0 | 100 | 29 248 |
| static_guarded | 286.3 | 10.25 | 21.1 | 88.8 | 0 | 100 | 28 935 |
| independent | 290.5 | 9.25 | 25.3 | 90.1 | 0 | 100 | 28 972 |
| coordinated | 290.4 | 9.25 | 25.2 | 90.4 | 0 | 100 | 28 973 |
| *independent_oracle (diag.)* | 277.9 | 6.50 | 12.7 | 82.1 | 0 | 100 | 28 826 |
| *coordinated_oracle (diag.)* | 265.2 | 1.50 | 0.0001 | 80.1 | 0 | 100 | 28 809 |

**s4b_head_insufficient** (head 224 kW / 280.5 kVA)

| Strategy | pk | h>L | exc | DT% | h>100 | EV | ₹/d |
|---|---|---|---|---|---|---|---|
| baseline | 318.7 | 51.00 | 94.3 | 98.6 | 0 | 100 | 29 905 |
| static_guarded | 286.3 | 52.00 | 61.9 | 88.8 | 0 | 100 | 28 935 |
| independent | 290.5 | 51.50 | 66.1 | 90.1 | 0 | 100 | 28 972 |
| coordinated | 293.0 | 52.75 | 68.6 | 91.4 | 0 | 100 | 28 990 |
| *independent_oracle* | 277.9 | 50.75 | 53.5 | 82.1 | 0 | 100 | 28 826 |
| *coordinated_oracle* | 283.6 | 37.75 | 59.2 | 88.2 | 0 | 100 | 29 051 |

Model residual on the sampled days (not a sizing; MODELLED / ESTIMATED): about 86 kVA head exceedance remains with coordination. **Reinforcement or another engineering intervention may be needed.**

**s4b_low_enrolment** (25 % enrolled, head 265 kW)

| Strategy | pk | h>L | exc | flex kWh/d | ₹/d |
|---|---|---|---|---|---|
| baseline | 318.7 | 23.25 | 53.5 | 0 | 29 905 |
| static_guarded | 310.4 | 21.75 | 45.2 | 60.5 | 29 660 |
| independent | 310.2 | 21.50 | 45.0 | 62.2 | 29 681 |
| coordinated | 307.0 | 21.75 | 41.8 | 62.8 | 29 681 |
| *coordinated_oracle* | 302.9 | 16.50 | 37.7 | 105.9 | 29 714 |

With a quarter of homes enrolled, available flexibility is about a quarter of the reference (62 vs 238 kWh/day), and no strategy comes close to the limit.

**s4b_local_binding** (head 490 kW with headroom; DT limits bind)

| Strategy | pk | DT% | h>100 | residual DT-01 / DT-02 |
|---|---|---|---|---|
| baseline | 428.9 | 134.7 | 36.50 | — |
| static_guarded | 379.1 | 116.4 | 24.75 | — |
| independent | 385.5 | 119.4 | 20.75 | 16.5 h, 48 kVA / 4.25 h, 30 kVA |
| coordinated | 384.8 | 119.9 | 20.25 | 16.0 h, 50 kVA / 4.25 h, 28 kVA |
| *both oracles* | 361.4 | 108.8 | 3.00 | 2 h, 22 kVA / 1 h, 6 kVA |

Even with perfect foresight, DT-01 and DT-02 still exceed nameplate on these days. The optimiser reports this as a minimum-violation (relaxed) plan with the binding constraint named, not as success.

**s4b_branch_limit** (BR-02 166 kW): independent and coordinated both exceed for 0.25 h by about 2 kW. Both oracles meet every limit.

**Scenarios without a binding shared limit.** Coordinated equals independent within about 1 kW mean daily head peak, ₹3.5/day and 1.5 kWh/day of flexibility: three_dt_reference, uc_heavy_light, uc_ev_mix, uc_pv_mix, uc_density_mix. Full tables are in the result JSONs.

**Reverse flow (uc_pv_mix).** BR-01 (DT-01, 40 % PV) carries reverse flow for 21.5 h baseline, 19.5 h independent and 19.2 h coordinated over 6 days, with peak export about 70–77 kW. Feeder export falls from 25.4 to about 16.2 kWh/day with either architecture. Branch direction is reported per branch in the JSONs.

**kW vs kVA.** Every limit and residual is reported in both. kVA = kW / pf, with pf 0.8 (A18). No reactive-power, voltage, current, loss, imbalance, thermal or protection quantity is computed or claimed.

---

## 4. Validation checks

| Check | How | Result |
|---|---|---|
| Original one-transformer benchmark preserved | `test_single_transformer_benchmark_reproduces_the_original`; Stage 1–3.5 tests unchanged; `git status` shows no tracked result changed | pass |
| Optimiser refactor is arithmetic-neutral | `test_build_plan_plus_extract_equals_plan` | pass |
| Independent loop = historical single-DT chain, bit for bit | `test_independent_loop_reproduces_run_day` | pass |
| Coordinated LP separates when no shared limit binds | `test_unconstrained_feeder_lp_separates_into_independent_lps` | pass |
| Head and branch limits enforced; branch only on its own DTs | `test_head_limit_enforced`, `test_branch_limit_enforced_only_on_its_transformers` | pass |
| Devices only enter their own transformer's balance (no cross-DT capacity) | `test_devices_only_enter_their_own_transformer_balance` | pass |
| Infeasibility reported, not hidden | `test_infeasible_limit_is_reported_not_hidden` | pass |
| Zero participation: violation = uncontrollable excess; matches baseline | `test_zero_participation_violation_equals_uncontrollable_excess`, `test_zero_enrolment_runs_and_matches_baseline` | pass |
| Head compliance not bought with a DT nameplate breach | `test_local_nameplate_breach_triggers_minimum_violation_and_is_not_traded_for_the_head` | pass |
| Household service (EV energy, readiness, comfort) never traded for network relief | `test_household_service_is_never_traded_for_network_relief`; in runs, `service_slack_excess_max` ≤ 1.0e-4 and `service_tol_max` = 1e-4 (the ladder never widened) | pass |
| EV readiness | 100.0 % for every strategy, scenario and period, including oracles | pass |
| Stress scenarios change only limits or enrolment | `test_stress_scenarios_change_only_limits_or_enrolment` | pass |
| Accounting: head = Σ DT net (lossless), sign convention | `test_lossless_active_power_aggregation`, `test_sign_convention_import_positive_export_negative` | pass |
| Constraint checks independent of the optimiser | `feeder_compare.summarise` recomputes every head, branch and transformer exceedance from the **realised** simulated net load after physics, not from the LP's planned values | used for every table above |
| Oracle changes only forecast fields | `test_oracle_devices_changes_only_forecast_fields` | pass |
| No mixed-version results | `summarise` refuses units whose `coord_version` ≠ 3; stale units are recomputed | all 60 + 18 units at v3 |
| Reproducibility | fixed seeds (`feeder_catalogue.py`); `summary.json` records the git commit and the dirty flag | — |

**Tests:** 151 passed (`pytest tests`, 68 s). Per file:

| File | Tests |
|---|---|
| test_core | 7 |
| test_feeder | 35 |
| test_feeder_opt | 17 (new in 4B) |
| test_integrations | 8 |
| test_mv_design | 10 |
| test_mv_heavy | 10 |
| test_mv_policy | 12 |
| test_realdata | 8 |
| test_reliability_messages | 5 |
| test_scenario | 30 |
| test_strategies | 9 |

The 134 tests that existed before Stage 4B all still pass.

**Solver statistics (coordinated, stress days):**
- LP size about 33 k–167 k variables and 14 k–65 k rows;
- solve time per re-plan up to 8.1 s; mean solve time per day 14–96 s (wall time 32–227 s);
- statuses `optimal` or `relaxed` only. Relaxed re-plans out of 144: head_insufficient 47, low_enrolment 26, all others 0 (oracle: up to 144);
- no solver failure in the final run.

**Independent mode and local limits.** In s4b_local_binding and uc_density_mix, independent mode *does* exceed DT-01 and DT-02 nameplate in the realised loads. The cause is insufficient flexibility combined with forecast error, not a modelling fault: the perfect-foresight run still exceeds them. These exceedances are reported as residual violations with hours and kVA, and the scenarios are not reported as successes.

---

## 5. Defects found and fixed during Stage 4B

1. **Coordinated relaxation left EVs short.** In COORD_VERSION 2, at 0.55×, 14 of 366 EV sessions (96.2 % readiness) were short, because the comfort/readiness slack was treated as one more way to relieve the head. This broke handbook Step 2. **Fix:** a lexicographic level 0 that holds household service at the independent optimum (commit 68370b8). Readiness is now 100 % everywhere.
2. **The perfect-foresight diagnostic was not perfect.** Metered AC/pump devices and EV sessions still used persistence forecasts, so plans ran about 25 kW low. **Fix:** `oracle_devices` (68370b8). Planned and realised flows were verified to match.
3. **Stale results could be mixed in.** The runner skipped units on file existence alone, and two v1 units entered a preview. **Fix:** version-aware staleness, plus a summary guard that refuses mixed versions (12968d7).
4. **Solver-tolerance infeasibility.** Per-column service caps at 1e-7 sat inside HiGHS's tolerance, and one unit failed. **Fix:** one aggregate row with a recorded tolerance ladder (a0a7ded). In the final run the ladder never went beyond 1e-4.

The preview numbers sent earlier (pre-v3) are superseded by this report.

---

## 6. Handbook alignment (Step 4B "Done when")

| Criterion | Status |
|---|---|
| "a schedule cannot satisfy feeder total while violating an individual DT or branch limit" | met: per-DT nameplate breaches enter the minimum-violation pass on the same footing as head and branch breaches (test above) |
| "one DT's improvement does not hide a new violation on another DT" | met in all runs: no new hours above 80 % or 100 % on any DT from coordination; per-DT stress transfer reported |
| "the optimiser can say 'no feasible schedule' and explain why" | met: status `relaxed`, minimum violation in kWh, binding limits and blocks per re-plan; realised residual per constraint in kW, kVA and hours |
| Step 2: same EV readiness requirement; no peak bought with EV shortfall | met (100 % readiness, service level 0) |
| A34: recommend simple rules or no action where sufficient | met (§1 table) |

**Data gaps from Stage 4A, listed and not built:**
- participant records;
- time-series quality flags;
- DT ratio/impedance;
- neutral/phase records;
- feeder source field.

The approval chain is not modelled (A15).

**Handbook status table (§14) is out of date.** It does not reflect the acceptance of Stages 3.5 and 4A or the existence of 4B. It has **not** been edited; updating it needs your approval.

---

## 7. Limitations

- **Synthetic feeder.** Topology, ratings and branch capacities are configured, not taken from a utility.
- **Active power only.** Lossless, fixed pf 0.8. No voltage, current, imbalance, reactive power, losses, thermal state or protection. kVA figures are kW/0.8, not measured apparent power.
- **Small sample.** Six stress and four ordinary days per scenario. Residual kVA figures describe these days only and are **not** reinforcement sizing.
- **Persistence forecast.** This dominates realised performance (§1.3). Forecast improvement is the largest lever identified, and it is not built in this stage.
- **Centralised B assumes communication and authority** to re-time devices on every DT every hour. The approval chain (A15) and the communications are not modelled.
- **Coordination time.** Mean solve time is 14–96 s/day on a 3-DT feeder, with up to 8 s per re-plan. Scaling to tens of DTs is untested.
- **L1 relaxation can raise peak exceedance** (§1.7).
- **80/90/100 % are screening indicators** (A21), not statutory limits.

## 8. Items needing your decision (not done)

1. **Objective change, optional.** Add a peak-exceedance (L∞) term, or a feeder-head preference, to the relaxation step. This would address §1.7. It changes the optimiser objective, so it needs separate approval.
2. **Forecast work.** Better load/PV/EV forecasting is the main route to the coordination benefit seen in the diagnostic.
3. **Handbook §14 status update.**

## 9. Future OpenDSS requirements (not installed)

To turn these screening results into network claims, an OpenDSS (or equivalent) study would need:
- line and cable impedances per branch;
- DT impedance, tap/ratio and vector group;
- the phase connection of each home;
- the 11 kV source impedance and voltage set-point;
- reactive demand or a pf per load class;
- protection settings.

It would then check:
- voltage limits (including PV-driven rise on BR-01);
- phase imbalance and neutral current;
- losses;
- thermal loading against conductor ampacity;
- protection coordination.

That study would replace the A18/A19 assumptions.

---

## 10. Changed-module inventory

| File | Change |
|---|---|
| `suryasetu/optimiser.py` | `build_plan` / `extract` split; new `service` handle. Arithmetic unchanged |
| `suryasetu/feeder_opt.py` | **new**: `SharedLimit`, `shared_limits`, `feeder_plan` (levels 0/1/2), `run_feeder_day`, `chain_feeder`, `oracle_devices` |
| `tools/feeder_compare.py` | **new**: comparison runner (run / oracle / summarise), realised-load validation, recommendations, version guard |
| `tools/feeder_catalogue.py` | `stage4b()` stress scenarios; BR-02 capacity |
| `feeders/s4b_*.json` | **new**: five stress configurations |
| `tests/test_feeder_opt.py` | **new**: 17 tests |
| `docs/STAGE4B_FEEDER_OPTIMISATION_ARCHITECTURE.md` | **new**: formulation, A vs B, solve levels |
| `docs/STAGE4B_VALIDATION_REPORT.md` | **new**: this report |
| `docs/diagrams/stage4b_architecture.*`, `stage4b_solve_levels.*` | **new**: diagrams |
| `results/feeder_opt/*.json` | **new**: results |

**Unchanged:**
- household load profiles and EV requirements;
- the optimiser objective;
- Stage 1 M&V and the Stage 3.5 policy;
- all earlier results and tags;
- the frontend.

**Commits:** 5ceffe0, 5c78243, 9e47049, 1ac17dd, 66cb510, 99d9870, 68370b8, 12968d7, a0a7ded, plus the results commit tagged `stage4b-feeder-opt-for-review`.
