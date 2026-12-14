# Stage 11C final acceptance-condition patch: note (4 Dec 2026)

> **Closeout correction (5 Dec 2026, branch `stage11c-closeout`).** Sections 1, 3 and 7 below were corrected after the final independent review of `1dec8f4` (verdict B, `docs/STAGE11C_ACCEPTANCE_AND_LIMITATIONS_RECORD.md`). The code, tests and results are unchanged.

| | |
|---|---|
| Starting commit | `6a4f32d` (branch `stage11c-corrections`, unchanged) |
| Patch branch | `stage11c-final-fixes` |
| Earlier records kept unchanged | `d2e9e73` (original), `6a4f32d` (corrected), `results/stage11c/`, `results/stage11c_corrected/`, `docs/STAGE11C_CHOICE_SCENARIO_REPORT.md`, `docs/STAGE11C_CORRECTED_SCENARIO_REPORT.md` |
| New results | `results/stage11c_final/`; report `docs/STAGE11C_FINAL_SCENARIO_REPORT.md` (generated) |
| Status | **For review. Not accepted.** Formal Stage 11C acceptance is not claimed. |

The fresh closure review of `6a4f32d` gave verdict B with one critical condition (the EV-shift electrical gate had no test that could fail) and several further conditions. This note records what changed.

## 1. EV-shift electrical gate: deterministic regression test (critical condition)

**Before.** `test_electrical_gate_depth` collected electrically infeasible EV delays and asserted properties of each. It never asserted that the list was non-empty, so **with the EV-shift rule disabled the list became empty and the test still passed (vacuously)**. That was the weakness: the test could not detect a disabled protection. The violation message named the element but not the time.

*Correction (5 Dec 2026).* An earlier version of this note said the list "was empty in the real data". That was wrong. The scenarios do contain real electrically infeasible EV delays, at FDR-01 (around 00:00–00:30) and SS-1 (from 21:45):
- In the corrected revision's traces (`results/stage11c_corrected/`), the Feasibility step assessed a flexible option for every household. Every case shows 8 such delays.
- In the final-fix traces (`results/stage11c_final/`), the Feasibility step assesses the customer's chosen option. The counts are 0 / 2 / 4 / 8 at 0 / 30 / 60 / 90 %, and 4 in each of C2–C4. At C1_p60 these are the 4 INFEASIBLE_FLEXIBLE assessments.

So the protection did act on real cases. What was missing was a test that fails when it is disabled.

**After.**
- `feasibility.py`: a violation names the network element and the first time block (`at DT-xx from block fb (HH:MM)`). The evidence `shift_violations` lists node, first block, time, number of blocks and limit.
- `test_ev_shift_rule_rejects_congested_destination` uses a deterministic fixture.
  - It picks a real accepted EV delay, a mapped EV on a mapped path with a valid original session.
  - In a *good* context, every rated element's expected load is 20 % of its limit.
  - In a *bad* context, the delay's destination blocks at the transformer are set to `limit − 0.5 × shifted kW`, so the shift crosses the limit.
- The test asserts:
  - good → FEASIBLE and executable (a feasible alternative is distinguishable);
  - bad → INFEASIBLE and not executable;
  - binding constraint exactly `"<DT> limit"`;
  - evidence node, first block and HH:MM match the fixture;
  - through `residential_decisions`, the bad context leaves the device INFEASIBLE, not a standing setting, not in the day-ahead plan, action class INFEASIBLE_FLEXIBLE;
  - the household hook leaves the EV's baseline and availability unchanged (original demand stays);
  - the good context applies the delay;
  - the delayed session carries the same energy as the original (no energy disappears).
- `test_electrical_gate_depth` now asserts that its list is non-empty.

**Forecast and network assumptions.**
- The rule compares the planner forecast at each rated element on the path: Engine 2's unmanaged DT and feeder-head forecast, and, at city nodes, the expected load before site coordination.
- At SS-1 this is conservative, because coordination lowers the evening load.
- Active power only. Elements without a declared rating are not assessed.

**Deliberate break.** With the rule disabled (shift check skipped), the new test fails, and so does the now non-empty depth test.

## 2. Stored cooling on withdrawal

**Before.** A withdrawn metered AC was configured for debt recovery (store cap 0). If it had started the measured day with *positive* stored cooling, the cap clamp would have erased it.

**Engine limitation.** Engine 2's metered-AC physics has fixed parameters per day, and the household hook cannot see the 00:00 state. No single configuration can do all four of these at once:
- recover debt at the AC's rating;
- never erase debt;
- never pre-cool;
- keep positive stored cooling.

**After.** Engine 2 is unchanged. `withdrawn_ac_own_control(dev, mode)` has two modes:
- `recover`: cap 0, draw up to the rating, band kept. Used when the start state is ≤ 0.
- `decay`: borrow 0, draw = own use b. Stored cooling decays at the device's loss rate and is never erased or used for new flexible cooling.

`run_case` reads each withdrawn AC's actual measured-day start state. Only if one is positive does it re-run the residential simulation with `decay` for those devices (and assert the start state is unchanged).
- Outcomes record `start_stored_cooling_kwh`, `withdrawn_mode` and `state_balance_error_kwh`.
- The audit fails on a balance error above 1e-9 kWh, or on positive stored cooling outside decay mode.

**Simplification.** In decay mode the stored cooling is not used to lower the AC's draw (a real thermostat would run less). It decays physically instead.

**Tests.**
- `test_withdrawn_stored_cooling_preserved`: 0.30 kWh at 00:00, b = 0.1 kW, loss 0.02.
  - Each block draws exactly 0.1 kW.
  - The state follows `s' = 0.98 s`, with balance `Δs = (p − b)·Δt − loss·s`.
  - No new debt and no erasure.
  - The `recover` configuration would zero it, which shows why the mode matters.
- `test_stored_cooling_mode_selected_from_start_state` checks the selection logic.

**Deliberate break.** Erasing stored cooling in decay mode is detected.

**Scenario effect.** No withdrawn AC starts positive in C1–C4 (3 / 5 / 7 withdrawn ACs at 30 / 60 / 90 %). No second pass was needed, and every result equals the corrected revision.

## 3. Pre-authorisation input validation

**Before.** A negative maximum action or impact, NaN or infinity, or a non-integral block count could pass `check()`.

**After.** `consent.METRIC_DOMAIN` defines one metric per asset category.
- Every bound and proposed value is a non-negative magnitude:
  - action: kWh shifted;
  - impact: kWh shortfall, K comfort, or blocks delay.
- `delay_blocks` and `service_bound_breach_blocks` must be whole numbers.

`_valid` rejects booleans, non-numeric values, NaN, infinity, negatives and non-integral blocks. `check()` fails closed on any of these, on a missing bound, and on extra metrics ("incompatible with …").

Boundary tests in `tests/test_stage11c_final_fixes.py`, as the parametrised cases actually are (corrected 5 Dec 2026):
- **Proposed action:**
  - `0.0` → pass; `-5.0` and `-1e-9` → reject ("negative");
  - NaN → reject; `+inf` → reject; `True` → reject ("boolean");
  - `"5"` → **accepted as the number 5**; `"five"` → reject;
  - an extra or incompatible metric (`band_k`) → reject.
- **Proposed impact:** `0.0` → pass; `-0.5` → reject; NaN → reject; wrong-unit metric (`comfort_deviation_k` for an EV) → reject.
- **Bounds:** `-1.0` → reject; `+inf` → reject; `0.0` → refuses a 10 kWh proposal; `10.0` → allows exactly 10 kWh (at the limit).
- **Delay blocks:** `2` and `2.0` → pass; `2.5` → reject (fractional); `-1` → reject.
- **Just beyond a limit:** `test_preauthorisation_limits` in `tests/test_stage11c_corrections.py` (180.01 kWh > 180 kWh; 0.01 kWh shortfall > 0).

`-0.01` and `-inf` are **not** explicit test cases (an earlier version of this note said they were).

The final independent reviewer's separate 45-case probe (not part of the test suite) also rejected:
- `-0.01`, `-inf`, `"-inf"`, `"nan"`, `None`, `{}` and `[5]`;
- bounds of `-inf`, NaN, `True` and missing;
- fractional bounds.

**Deliberate break.** Allowing negatives is detected (4 failures).

## 4. Reporting: FEASIBLE vs CONTINUE_NORMAL

**Before.** The changelog's "395 FEASIBLE" at C1_p60 mixed customers who keep normal operation with flexible options.

**After.** Status counts are split by kind, and every assessment has an action class (`feasibility.action_class`). At C1_p60, at the planning point:

| Kind | FEASIBLE | FEASIBLE_WITH_CONDITIONS | INFEASIBLE |
|---|---|---|---|
| CONTINUE_NORMAL | 201 | 0 | 4 |
| Flexible options | 194 | 30 | 17 |

| Action class (C1_p60) | Count |
|---|---|
| CONTINUE_NORMAL (normal operation, no flexible action authorised) | 205 |
| ACCEPTED_FLEXIBLE | 200 |
| PREAUTHORISED_FLEXIBLE (depot) | 16 |
| UTILITY_FLEXIBLE (battery) | 1 |
| NOT_AUTHORISED_FLEXIBLE (only participation failed) | 13 |
| NOT_YET_AUTHORISED_FLEXIBLE | 7 |
| INFEASIBLE_FLEXIBLE (a technical gate failed) | 4 |

The 4 INFEASIBLE CONTINUE_NORMAL assessments are protected site stores on own control.

## 5. Audit-trace consistency

**Before.** For a non-participant, the Feasibility step assessed a flexible option while the Eligibility step assessed CONTINUE_NORMAL.

**After.**
- The Feasibility step assesses the option the customer actually chose, which is CONTINUE_NORMAL for non-participants. Its note reads "continuing normal operation; no flexible action is authorised".
- Both steps record the option kind they evaluated and the action class.
- The audit checks:
  - the same option at both steps;
  - a class consistent with the option;
  - no non-permitted class in the plan.

`test_trace_assesses_one_option_and_classes` covers this.

**Deliberate break.** Assessing a different option at Feasibility is detected. This break was first missed, because the label was hard-coded. Commit `14a19c7` fixed it.

## 6. Documentation corrections

- Changelog: the corrective branch has **9** commits on `d2e9e73`, not 10. "395 FEASIBLE" is qualified as above.
- Limitations, final-fix section:
  - K·h convention: end-of-block states, blocks 1..96; start-of-day debt is reported separately;
  - stored-cooling modes;
  - conservative EV-shift forecast;
  - test-environment cache dependency.
- Safeguards: S20 (EV-shift rule test), S21 (pre-authorisation validation) and S22 (stored cooling).

## 7. Evidence

| Check | Result |
|---|---|
| `pytest -q tests/test_stage11c_final_fixes.py` | 26 passed |
| Stage 11C tests (choice + corrections + final fixes) | 98 passed (16 + 56 + 26) |
| `pytest -q tests` (full suite, at `14a19c7`) | **355 passed** (329 + 26), 603 s |
| `python tools/choice_run.py` (7 cases + fresh re-run) | 7/7 canonical hashes identical, 880 s wall |
| `python tools/audit_choice.py` | clean, 0 findings |
| Network, comfort and EV outcomes vs `results/stage11c_corrected` | identical: head overload 93.31 / 89.83 / 80.24 / 72.87 kWh; SS-1 0.76 / 0.84 / 0.56 / 0.12 (C2 1.28); EVs 61/61 |
| 0 % participation | bit-identical to unmanaged on DT-01, DT-02 and DT-03 |
| Historical results | `results/stage11c/` and `results/stage11c_corrected/` sha256 unchanged |
| Mutation check (temporary script, not committed; all files restored) | 5/5 deliberate breaks detected: EV rule (new test), EV rule (depth test), stored-cooling erasure, negatives allowed, trace mismatch |

**Test environment** (corrected 5 Dec 2026, from the final independent review). Every full-suite count must state its data and cache environment:

| Environment | Full suite |
|---|---|
| External source datasets (`data/external`, fetched with `data/fetch_data.sh`) **and** the git-ignored historical result caches (`results/*cache*`, `results/lake`, `results/dt4417_profiles.csv`) | **355 passed** |
| `data/external` fetched, caches absent | 1 failed, 350 passed, 4 skipped. The failure is `test_asof.py::test_default_path_reproduces_accepted_stage4b_unit` (needs `results/feeder_cache/three_dt_reference.npz`); the skips are 4 tests in `test_city_adapter.py`. Both files predate Stage 11C. |
| Completely clean clone (no `data/external`) | 4 failed, 235 passed, 17 skipped, 99 errors, because the source meter data is missing. Two of the failures are Stage 11C tests that require the real data (`test_ev_delay_mechanism`, `test_ev_withdrawal_day_energy_accounting`). |

The external meter data and the caches are deliberately not committed (licence and size).

## 8. Remaining limitations

- No behavioural validation: personas and events are SYNTHETIC.
- Active power only.
- Modelled-AC band is soft.
- Daily K·h is reported, not enforced.
- Decay mode does not use stored cooling to reduce draw.
- Late withdrawal uses the one-tap override (tested only).
- Customer economic benefit is not demonstrated.
- Site models are SYNTHETIC with no engineering validation.

See `docs/STAGE11C_LIMITATIONS.md`.
