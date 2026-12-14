> Verbatim copy of the final independent review report (5 Dec 2026), added to the repository at the Stage 11C closeout. The temporary work-area paths it mentions were outside the repository and are not preserved.

# SuryaSetu Stage 11C: final independent acceptance review

| | |
|---|---|
| Review date | 4–5 Dec 2026 |
| Repository | the project repository (read-only; never modified) |
| Branch / commit reviewed | `stage11c-final-fixes` @ `1dec8f4dda222ca29878846e62653c44a00f91fd` |
| Work area | a separate temporary review folder (clones `clone`, `runclone`, `clean`, `clean_ext`; scripts in `scripts/`), not part of the repository |
| Reviewer role | Independent review board. The reviewer did not take part in implementing Stage 11C. |
| Verdict | **B: accept with conditions.** No blocking defect was found. The non-blocking items are listed in §14 and §16. |

The project owner makes the formal acceptance decision. This report does not declare acceptance.

---

## 1. Repository, branch and final commit

| Question | Finding |
|---|---|
| Does `1dec8f4` exist? | Yes: `1dec8f4dda222ca29878846e62653c44a00f91fd`, "docs: stage11c final-fix note …; status for review (not accepted)". |
| Is it the actual branch HEAD? | Yes. `git branch --show-current` returns `stage11c-final-fixes` and `git rev-parse HEAD` returns `1dec8f4…`. |
| Working tree clean? | Yes. `git status --short --branch` printed only `## stage11c-final-fixes`, both before and after the review. Ignored caches are present (see §9). |
| Commits on top of `6a4f32d` | **9** (`git rev-list --count 6a4f32d..1dec8f4`): `0657c6c`, `86ff5a4`, `ff30baa`, `5351a05`, `2e290d7`, `14a19c7` (6 code/test/tool commits), then `ac91715` (results), `33fbd2a` (generated report) and `1dec8f4` (docs). |
| Corrective branch count | `d2e9e73..6a4f32d` is also **9** commits. This matches the corrected changelog note ("9, not 10"). |

## 2. Test commit vs final commit

- `14a19c7` is an ancestor of `1dec8f4`: `git merge-base 14a19c7 1dec8f4` returns `14a19c7`.
- `git diff --name-status 14a19c7..1dec8f4` lists only these files:
  - 7 docs: `STAGE11C_CORRECTIONS_CHANGELOG.md`, `STAGE11C_FINAL_FIXES_NOTE.md` (A), `STAGE11C_FINAL_SCENARIO_REPORT.md` (A), `STAGE11C_IMPLEMENTATION_STATUS.md`, `STAGE11C_LIMITATIONS.md`, `STAGE11_CUSTOMER_SAFEGUARDS.md`, `STAGE11_IMPLEMENTATION_STATUS.md`;
  - the 12 new `results/stage11c_final/*` files.
- **No file under `suryasetu/`, `tests/` or `tools/` changed after `14a19c7`.** The 355-test result at `14a19c7` therefore applies to the same code as `1dec8f4`. I also re-ran the suite at `1dec8f4` (§9).
- The results were generated at the final code state:
  - the file mtimes are 23:16–23:30, after the `14a19c7` commit at 23:14:48;
  - more decisively, my fresh run of `tools/choice_run.py` at `1dec8f4` reproduced every deterministic result file **byte for byte** (§10).
- Source, tests and results therefore correspond to one identifiable revision. The code tree of `14a19c7` equals that of `1dec8f4`.

## 3. Historical preservation

| Item | Evidence | Result |
|---|---|---|
| `stage11c` branch | `refs/heads/stage11c` = `d2e9e737821c76aa103cefbb698d67c63ba4ea68`. Reflog: last entry is the 18:52 commit; nothing since. | Unchanged |
| `stage11c-corrections` branch | `refs/heads/stage11c-corrections` = `6a4f32d5b943348281d0ed200afba4e0d7be36a1`. Reflog: last entry is the 21:39 commit. | Unchanged |
| `results/stage11c/` | `git diff --stat d2e9e73 1dec8f4 -- results/stage11c` is empty. The tree id is `496704bc…` at `d2e9e73`, `6a4f32d` and `1dec8f4`. Combined sha256 (sha256 of the sha256sum listing) is `78bdc43d97ff8b41…`, as the status doc states. | Unchanged |
| `results/stage11c_corrected/` | `git diff 6a4f32d 1dec8f4 -- results/stage11c_corrected` is empty. The tree id is `fedc4555…` at both commits. | Unchanged |
| Saved pre-patch hashes (`rev2/orig_hashes.txt`) | `sha256sum -c` gives 24/24 OK, and covers all 24 tracked files of both directories. | Unchanged |
| Historical tags | 15 tags. None points at a Stage 11C commit. All `for-each-ref` targets were recorded before and after the review and are identical. There is no tag reflog, so "unchanged since creation" rests on the targets being pre-11C commits. | Unchanged (during review) |
| New results | `results/stage11c_final/` (tree `847a43da…`) is a separate directory. `choice_run.py` asserts that it never writes into the two protected directories. | Separate |

## 4. EV electrical gate verification

**Code** (`feasibility._electrical`, shift branch):
- For each rated element on the path, the rule fails when two conditions both hold:
  - some destination block has `expected + kW > limit`;
  - the destination's peak expected load is above the source's.
- On a violation it records:
  - `shift_violations` with `node`, `first_block`, `time` (HH:MM), the list of `blocks` and `limit_kw`;
  - a failed condition naming the element and the first block;
  - the binding constraint `"<node> limit"`.

**Forecast basis** (`ChoiceRun.network_context`):
- DTs: persistence forecast plus device forecasts (unmanaged).
- Feeder head: `adapter.forecast_head` (unmanaged).
- City nodes: fixed forecast − PV + `CO._ref` of every store (load before site coordination), plus the FDR-01 forecast.

This is conservative at SS-1. It is documented in `STAGE11C_LIMITATIONS.md` and in the final-fix note. The gate is active-power only, and the notes say so.

**Test `test_ev_shift_rule_rejects_congested_destination`** (I inspected it line by line):
- It picks a real ACCEPTED `EV_DELAY_k` from `residential_decisions(…, 0.9)`. My probe shows the fixture device is DT-01 home 24, delay 1, 0.6 kW, source block 74, destination blocks 88–89.
- It asserts that the original session and the shift are non-empty (`src.any() and dst.any() and kw > 0`).
- Light-load context (every rated node at 20 % of its limit): FEASIBLE and executable.
- Congested context (DT destination blocks set to `limit − 0.5·kW`):
  - INFEASIBLE and not executable;
  - binding is exactly `["DT-01 limit"]`;
  - evidence node, first block and HH:MM match;
  - the failure text contains `at DT-01 from block 88`.
- Through the real `ChoiceRun.residential_decisions` flow, the congested context gives:
  - row state INFEASIBLE;
  - key not in `policy.standing`;
  - trace `in_day_ahead_plan` and `standing_setting` both False;
  - action class `INFEASIBLE_FLEXIBLE`.
- The light-load context gives state ACCEPTED, with the key in `standing`.
- Through the real `HouseholdPolicy` hook on a fresh Engine 2 day:
  - in the bad case the EV is not enrolled, and its `baseline_kw` and `avail` are bit-identical to the original;
  - in the good case `avail` changes, so the delay is applied.
- Energy: the delayed session's `base` energy equals the original within 1e-12. In my probe both are 11.023427893 kWh.

**Independent probe** (`scripts/ev_probe.py`, on the clone with caches):
- Evidence: `{'node': 'DT-01', 'first_block': 88, 'time': '22:00', 'blocks': [88, 89], 'limit_kw': 200.0}`. The test itself does not assert the `blocks` and `limit_kw` fields; I verified them here.
- A destination exactly at the limit after the shift is FEASIBLE (strict `>`).
- Congestion placed at the feeder head instead gives INFEASIBLE with binding `FDR-01 limit`.
- If source and destination are equally loaded above the limit, the rule does not fire. This matches the documented design ("into a *more loaded* period").

**Real data.** The rule fires in the scenarios, at FDR-01 and SS-1:
- C1_p30 at Feasibility: 2 delays, e.g. "FDR-01 from block 2 (00:30)" and "SS-1 from block 87 (21:45)";
- the 90 % decision flow: 8 infeasible delays.

**Deliberate breaks (my own mutations, §9):**
- rule disabled: both the new test and `test_electrical_gate_depth` fail;
- the DT element skipped: the new test fails;
- the decision flow ignoring a technical FAIL: detected.

**Limitations (non-blocking):**
- Active-power screening against a forecast only; it is not a power-flow proof.
- The test does not assert the `blocks` and `limit_kw` evidence fields, and does not run Engine 2 to show the measured-day EV power of the rejected device equals unmanaged. The hook-level demand check is adequate.

## 5. Stored-cooling withdrawal verification

**Code.** `options.withdrawn_ac_own_control(dev, mode)`:
- `recover`: `cap = 0`, `baseline = max(b, p_max)`, borrow band kept.
- `decay`: `borrow = 0`, `baseline = b`, cap unchanged.
- Any other mode raises `ValueError`.

`ChoiceRun.run_case` handles the second pass:
- after the first Engine 2 pass, `_positive_withdrawn` lists withdrawn svc ACs in `recover` mode whose measured-day start state is > 1e-12;
- if there are any, it re-runs with those ACs in `decay` and asserts convergence;
- the policy signature includes the mode, so the cache cannot reuse the wrong run.

**Recompute** (`scripts/decay_probe.py` drives the real `simulate.physics`, which `withdrawn_ac_own_control` configures).
- The svc physics is:
  - `keep = (1−loss)·s` for `s > 0`;
  - `need = max(b − (keep+borrow)/Δt, 0)`;
  - `room = max((cap−keep)/Δt + b, 0)`;
  - `p = min(max(p, need), room, max(p_max, b))`;
  - `s' = clip(keep + (p−b)Δt, −borrow, cap)`.
- In decay mode with `p = b = 0.1` kW, `Δt = 0.25` h and `loss = 0.02`, this gives `s_n = 0.30 · 0.98^n`:
  - 0.300000, 0.294000, 0.288120, 0.282358, 0.276710 (1 h), …, 0.043134 at 24:00;
  - maximum deviation from the closed form: 5.6e-17;
  - maximum state-balance residual `|Δs − ((p−b)Δt − loss·s)|`: 2.9e-17;
  - power is exactly 0.1 kW in every block; energy above own use is 0.
- The 0.2569 kWh that disappears over the day is physical loss at the declared rate, not erasure.
- Recover mode from +0.30 kWh instead gives `s1 = 0` and `p = 0`: 0.294 kWh is erased. This is why the mode must be selected.
- Recover mode from −0.15 kWh debt: `p = 0.70` kW for one block (= b + 0.15/0.25), then `s = 0` and the AC returns to b. The debt is repaid physically within the rating, with no pre-cooling (cap 0).

**Tests:**
- `test_withdrawn_stored_cooling_preserved` asserts, over 8 blocks:
  - p = 0.1;
  - `s' = 0.98 s`;
  - the balance equation;
  - s > 0;
  - no unmet.
  It also asserts that recover mode erases, and that an invalid mode raises.
- `test_stored_cooling_mode_selected_from_start_state` checks the selection with stub run objects: +0.30 → selected; −0.10 → not; already in decay → not; signature changes.
- Deliberate breaks, all detected: decay with cap 0 (erasure), decay at rating (pre-cooling), inverted selection.

**Scenarios.**
- In all 7 cases, every withdrawn svc AC has `start_stored_cooling_kwh = 0` and `withdrawn_mode = recover`, and `withdrawn_stored_cooling_second_pass = []`. Withdrawn ACs: 3 at C1_p30, 5 at C1_p60/C2–C4, 7 at C1_p90.
- `state_balance_error_kwh` is at most 2.8e-17.
- Debt at 24:00 is 0, debt-increase blocks are 0, and recovery energy is reported (C1_p60: 0.2632 kWh across 5 ACs).
- The results are consistent with the applicable (recover) mode. **Decay mode is therefore exercised only by unit tests, not by any scenario.** This is disclosed ("no second pass was needed").

**Simplification.** In decay mode the stored cooling does not reduce the AC's draw. It is disclosed accurately in `STAGE11C_LIMITATIONS.md` (final-fix notes) and in the final-fix note §2 and §8. It is conservative: it slightly over-states consumption and cannot create flexibility. I consider it acceptable for a Stage 11C research simulation. This is not a full thermal HVAC model, and none is claimed.

## 6. Pre-authorisation validation

**Code** (`consent.py`):
- `ACTION_METRIC` and `IMPACT_METRIC` define one metric per category.
- `METRIC_DOMAIN` gives each metric a unit and an integrality flag.
- `_valid` rejects:
  - booleans;
  - non-numeric values, NaN and ±inf (via `_num`);
  - negatives;
  - non-whole block counts (tolerance 1e-9).
- `check()` fails closed in each of these cases:
  - a missing bound, or an invalid bound;
  - a missing proposal, or an invalid proposal;
  - any extra metric in the proposal ("incompatible with … (unit)");
  - `v > L + 1e-9`;
  - plus the existing customer, asset, scope, scenario, date, withdrawal and whole-window checks.

**Independent probe** (`scripts/preauth_probe.py`, 45 cases, 0 unexpected):

| Input | Result |
|---|---|
| −0.01, −inf, "-inf", "nan", NaN, +inf, True, False, None, `{}`, `[5]`, "abc" | rejected |
| 0, exactly 180 (= limit), 180 + 1e-10 | accepted |
| 180.01 | rejected ("exceeds the maximum") |
| impact 0.01 over a 0 bound; impact in K instead of kWh | rejected |
| extra metric `foo` or `band_k` in the proposal | rejected |
| bounds −1, −inf, NaN, True, missing | rejected |
| delay_blocks 4.5; 5 > 4; NaN | rejected |
| delay_blocks 4, 4.0, 0, "3" | accepted |
| fractional bound 4.5; thermal breach 0.5 blocks; unknown category | rejected |

- `_valid` is used only inside `PreAuthorisation.check`. No signed variable elsewhere (battery power, state of charge, bill deltas) goes through it, so legitimate signed variables are not rejected.
- Ordering: `preauth_check` runs ex ante in `sector_decisions` before planning. `audit_choice.py` re-checks the realised shift and shortfall ex post against `max_action` and `max_impact`, and records a breach as an audit *finding* (failed audit), not as a valid permission.
- Deliberate breaks, all detected:
  - negatives allowed: 4 failures, as claimed;
  - fractional blocks allowed: 1 failure;
  - the extra-metric check removed: 2 failures.

**Limitations (non-blocking):**
1. Extra metrics in the *bound* dicts are silently ignored. For example, `max_action={"shifted_energy_kwh":180,"band_k":-5}` is covered. Only the category metric is ever used, so this is not unsafe, but it is not validated.
2. Numeric strings such as "5" are accepted as numbers. This is a documented design choice.
3. The ex-post audit check hard-codes the depot EV metrics (`shifted_energy_kwh`, `departure_shortfall_kwh`). For any other pre-authorised category it would report "bound missing", which fails closed. No test injects a realised breach to show the finding is raised.

## 7. Feasibility and action-class verification (C1_p60)

I recomputed from the 446 trace records in `results/stage11c_final/C1_p60.json` (`scripts/counts.py`, `scripts/classes.py`). The records are 419 household devices (173 AC + 61 EV + 185 pump) and 27 site stores.

Status at the planning point (the Eligibility step):

| Kind | FEASIBLE | FEASIBLE_WITH_CONDITIONS | INFEASIBLE |
|---|---:|---:|---:|
| CONTINUE_NORMAL | **201** | **0** | **4** |
| Flexible options | **194** | **30** | **17** |

These match the report exactly. The 4 INFEASIBLE CONTINUE_NORMAL rows are the protected site stores: COM-1 refrigeration, and IND-1 compressors, motors and process pumps (failure `safety_critical: protected …`).

At the earlier Feasibility (offer) step, the flexible split is different: 237 FEASIBLE_WITH_CONDITIONS and 4 INFEASIBLE. The participation gate is still CONDITIONAL there, and the published table is correctly the planning-point table.

Action classes at the planning point:

| Class | Count | Status / consent at planning point |
|---|---:|---|
| CONTINUE_NORMAL | 205 | 201 FEASIBLE/REJECTED + 4 INFEASIBLE/protected |
| ACCEPTED_FLEXIBLE | 200 | 194 FEASIBLE + 6 FWC, ACCEPTED |
| PREAUTHORISED_FLEXIBLE | 16 | FWC, depot vehicles |
| UTILITY_FLEXIBLE | 1 | FWC, BESS-1, consent `null` |
| NOT_AUTHORISED_FLEXIBLE | 13 | INFEASIBLE (participation only), WITHDRAWN |
| NOT_YET_AUTHORISED_FLEXIBLE | 7 | FWC with an outstanding decision, OFFERED (late joiners) |
| INFEASIBLE_FLEXIBLE | 4 | INFEASIBLE, a technical gate fails |

- All values match the brief and the note.
- The classes are disjoint and share one denominator: 446 = 205 + 241, and the flexible 241 = 200 + 16 + 1 + 13 + 7 + 4.
- The flexible INFEASIBLE 17 = 13 NOT_AUTHORISED + 4 INFEASIBLE_FLEXIBLE.
- The FWC 30 = 6 + 16 + 1 + 7.
- The four statuses are meaningful:
  - FEASIBLE, FWC and INFEASIBLE occur in the scenarios;
  - INSUFFICIENT_DATA is reachable and tested (`test_stage11c_choice.py:71`, `test_stage11c_corrections.py:302,309,354,357`) but does not occur in C1–C4.

## 8. Audit-trace consistency

All 7 cases (`scripts/` checks over every trace):
- Feasibility vs Eligibility option mismatches: **0**.
- Every CONTINUE_NORMAL option has class CONTINUE_NORMAL, and vice versa.
- No non-permitted class is in the plan, standing or controllable.
- No non-permitted class moves energy, except WITHDRAWN devices. In C1_p60 these are:
  - 2 withdrawn ACs repaying inherited debt (0.0352 and 0.0963 kWh moved);
  - 1 withdrawn EV whose previous-day delayed tail is still charged (0.15 kWh).
  Both are documented physical carry-overs.
- Pending (NOT_YET_AUTHORISED) options, rejected options and accepted-but-infeasible options all have energy moved = 0 and are not in the plan.
- BESS-1 is the only UTILITY_FLEXIBLE item in each case, with consent `null` and basis `UTILITY_RESOURCE`. It is distinct from customer participation.
- Non-participants: the Feasibility step assesses CONTINUE_NORMAL, with the note "continuing normal operation; no flexible action is authorised".
- `tools/audit_choice.py` adds checks for: the same option at both steps; class/option consistency; no non-permitted class in the plan; withdrawn AC state balance; stored cooling only in decay mode.

**Deliberate breaks:**
- **M4** (the original defect: Feasibility assesses a flexible option for non-participants) is **detected** by `test_trace_assesses_one_option_and_classes` at line 216, `assert tr[1]["option"] == tr[3]["option"]`.
- **M4b** (the same, plus the Feasibility label hard-coded to the chosen option) is **not detected**: the test passes. This is the variant the implementer reports was first missed.
  - Commit `14a19c7` closed it by deriving the label from `fr0.option_kind`. A regression now needs two simultaneous code changes.
  - The test could be strengthened by asserting that a CONTINUE_NORMAL Feasibility step is FEASIBLE with no outstanding condition.
  - Non-blocking.

**Minor trace wording issue (non-blocking).** For WITHDRAWN households, the Eligibility step's `reason` reads "controllable within the accepted option's limits". It is taken from the earlier ACCEPTED decision record (`rec.resulting_availability`), although the class (NOT_AUTHORISED_FLEXIBLE), status and plan flags are correct. The Decision step also records `decision: ACCEPTED` with `final_state: WITHDRAWN`.

## 9. Test and mutation quality

### Commands and results (all in clones at `1dec8f4`; `python -m pytest … tests`; no packages installed)

| Command / environment | Result | Time |
|---|---|---|
| `pytest -q tests/test_stage11c_final_fixes.py` (clone with caches) | **26 passed** | 7.2 s |
| `pytest -q tests/test_stage11c_choice.py tests/test_stage11c_corrections.py tests/test_stage11c_final_fixes.py` | **98 passed** (16 + 56 + 26) | 118 s |
| `pytest -q tests` (clone + copied git-ignored data/caches: `data/external`, `results/*cache*`, `results/lake`, `results/dt4417_profiles.csv`) | **355 passed**, 0 failed, 0 skipped | 577 s (run alongside the scenario runner on 2 cores) |
| `pytest -q tests`, clean clone **with `data/external` only** (no results caches, lake or dt4417 CSV) | **1 failed, 350 passed, 4 skipped** | 404 s |
| `pytest -q tests`, completely clean clone (no `data/external` either) | 4 failed, 235 passed, 17 skipped, 99 errors (missing `data/external/MYTH-09_IEMS_CC/…/meters_15min.parquet`) | 79 s |
| `python tools/audit_choice.py` (on freshly regenerated results) | clean, 0 findings; `audit_report.json` byte-identical to committed | 0.15 s |

**Clean-clone claim** ("1 failure and 4 skips; predates Stage 11C"):
- Reproduced exactly for a clean clone that has the fetched `data/external` datasets.
- The failure is `tests/test_asof.py::test_default_path_reproduces_accepted_stage4b_unit`, with `FileNotFoundError: results/feeder_cache/three_dt_reference.npz`.
- The skips are `tests/test_city_adapter.py:32` (×3) and `:47` ("Stage 4B cache not present").
- Both files were last changed in `afc9c41` (Stage 4D, 30 Nov) and `847dbeb` (City PoC B, 3 Dec). Both commits are ancestors of `60bd3fb`, the base of Stage 11C. `git diff 60bd3fb 1dec8f4` on these files and on `asof.py` is empty. The attribution is accurate.
- The note does not say that `data/external` (fetched by `data/fetch_data.sh`) must also be present. Without it, 4 tests fail outright: `test_ev_delay_mechanism` and `test_ev_withdrawal_day_energy_accounting` (both Stage 11C), plus one test each in test_feeder_opt and test_forecast4c. The other real-data tests error or skip. This is a dataset dependency, not a code defect, but the note's description is incomplete (non-blocking documentation item).

### Deliberate-break testing (introduced by me in `clone/`, targeted tests run, then restored with `git checkout`; `git status` clean after each)

Runner: `scripts/mutate.py`. Logs: `mut_M1.log`, `mut_M2.log`, `mut_M4.log`.

| # | Mutation | Tests run | Outcome | Failing assertion |
|---|---|---|---|---|
| M1 | `feasibility.py`: `d_over = dst & False` (EV-shift rule off) | new EV test + `test_electrical_gate_depth` | **DETECTED, 2 failed** | `test_stage11c_final_fixes.py:57` `assert ('FEASIBLE' == 'INFEASIBLE'`; `test_stage11c_corrections.py:316` `assert []` (the new non-empty assertion) |
| M1b | shift loop skips the first rated element (the DT) | same | **DETECTED by the new test** (1 failed; depth test passes, as its real violations are at FDR-01/SS-1) | line 57 |
| M1c | `elif technical_fail:` → `elif False and …` (infeasible delay accepted) | new EV test | **DETECTED** | `RuntimeError: …standing setting without an executable assessment` (internal guard, `choice_sim.py:363`) |
| M2 | decay mode also sets `cap = 0` (stored cooling erased) | `test_withdrawn_stored_cooling_preserved` | **DETECTED** | line 116 `assert 0.1 < 1e-12` (the AC drew 0 from the erased store) |
| M2b | decay mode draws at rating (pre-cooling) | same | **DETECTED** | line 116 `assert 1.464 < 1e-12` |
| M2c | mode selection inverted (`< -1e-12`) | `test_stored_cooling_mode_selected_from_start_state` | **DETECTED** | line 148 `assert [] == [('DT-03', 7, 'ac')]` |
| M3 | `consent._valid`: `if v < 0` → `if v < -1e9` (negatives allowed) | the 4 new validation tests + `test_preauthorisation_limits` | **DETECTED, 4 failed** (action −5, action −1e-9, impact −0.5, delay −1) | lines 184, 194, 206 |
| M3b | integrality check off | delay-blocks test | **DETECTED** (2.5 blocks) | line 206 |
| M3c | extra-metric check off | action and impact validation | **DETECTED** (2 failed) | lines 184, 186 |
| M4 | Feasibility assesses a flexible option for non-participants | `test_trace_assesses_one_option_and_classes` | **DETECTED** | line 216 `AssertionError: TR:RES-DT-01-002:ac` |
| M4b | M4 plus the label hard-coded to the chosen option | same | **NOT DETECTED** (passed) | see §8; a double fault; non-blocking |

- All five deliberate breaks the implementer claims are confirmed with my own mutations: EV rule (new test), EV rule (depth test), stored-cooling erasure, negatives allowed, trace mismatch. Each fails at the intended assertion.
- The implementer's script `/tmp/…/scratchpad/mut3.py` was inspected only as a record. Its mutations are equivalent to M1, M2b, M3 and M4.
- `test_preauthorisation_bound_validation` with a −1 bound is not sensitive to M3: the proposal 10 > −1 fails anyway. This is harmless because it still fails closed.

## 10. Reproducibility

- `python tools/choice_run.py` in `runclone` at `1dec8f4`, with copied caches:
  - exit 0, 837 s wall;
  - its internal second pass (a fresh `ChoiceRun` in the same process) gives `all_identical: true` for all 7 cases.
- Comparison of my fresh separate-process run with the committed files: **11 of 12 files are byte-identical**:
  - C1_p00–C1_p90, C2–C4;
  - `comparison.json`, `profiles.json`, `reproducibility.json` (the same first-run and second-run canonical hashes);
  - `audit_report.json`, after re-running `audit_choice.py`.
- The only difference is `runtime.json` (run times), which is documented as volatile and excluded from the hashes.
- Byte identity covers consent membership, offers, decisions, feasibility outcomes, customer, network and audit results.
- Two independent comparisons were therefore made: committed vs internal second pass (the committed `reproducibility.json`, reproduced), and committed vs my fresh process. Both are identical.
- The canonical-hash scrub removes only `runtime_s`, `residential_run_reused` and a non-existent trace key `kwh`, so it hides nothing material. I compared whole files byte for byte anyway.

## 11. Customer and network results

All values were recomputed from the result JSON.

**FDR-01 head overload.** Recomputed from `head_series` against the 265.2 kW limit, as Σ max(P − 265.2, 0)·0.25 h:

| Participation | Recomputed | Reported |
|---|---:|---:|
| 0 % | 93.32 | 93.31 |
| 30 % | 89.83 | 89.83 |
| 60 % | 80.25 | 80.24 |
| 90 % | 72.87 | 72.87 |

The small differences come from the 2-decimal rounding of `head_series`. The node-metric values are 93.3149, 89.8256, 80.2441 and 72.8712.

**Other results:**
- 0 % participation: `bit_identical_to_unmanaged` is `{DT-01: true, DT-02: true, DT-03: true}`. This is `np.array_equal` of `net_kw` and `dev_kw` per transformer.
- Non-participant devices are identical to unmanaged in every case.
- Canonical assets are unchanged in every case.
- EVs: 61/61 ready with 0.0 kWh shortfall in all 7 cases, recounted from the trace Outcome records.
- Pumps: 185/185 never empty; 0 water unmet.
- Withdrawn households are included: `households_assessed = 234` = homes with devices; all 173 ACs are audited.
- Protected stores (COM-1 refrigeration; IND-1 compressors, motors, process pumps) are on own control and in `registry_excluded`, and never controllable.
- The C2–C4 household results equal C1_p60's.
- C3 is described as a "feasibility and consent demonstration" with no network difference. Its network numbers equal C1_p60's.

**Customer trade-offs.** Comfort was recomputed per home from the trace; bills were checked against the histogram:

| Case | Higher / lower bill | > Rs 1 | Mean / median Rs/day | Max increase | Mean ΔK·h | Max K·h | > 1 K·h | > 10 K·h | Warmer than unmanaged |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|
| C1_p30 | 45 / 12 | 6 | 0.0672 / 0.0 | 4.8065 | 0.6773 | 23.0244 | 19 | 6 | 25 |
| C1_p60 | 90 / 24 | 6 | 0.0476 / 0.0 | 4.8267 | 0.9696 | 22.0468 | 34 | 9 | 43 |
| C1_p90 | 125 / 42 | 9 | 0.0813 / 0.0304 | 4.8449 | 1.167 | 21.5856 | 43 | 9 | 70 |

- All values match the report, the status doc and the audit.
- The bill counts reconcile with the histogram (n = 234). The per-home bill values come from the pre-existing Engine 1 bill definition. I verified them by re-execution (byte-identical) and internal consistency, not with an independent tariff model.
- The sentence **"Customer economic benefit has not been demonstrated."** appears in the final scenario report, every case's `bill.statement`, the audit summaries and the status doc.

**Attribution** (`comparison.json`):

| Overload (kWh) | PF-1 | SS-1 |
|---|---:|---:|
| Sites unmanaged | 28.69 | 140.91 |
| Sites coordinated, without battery | 0 | 19.28 |
| Sites coordinated, with battery | 0 | 0.76 |
| Residential participation 30 / 60 / 90 % | 0 | 0.84 / 0.56 / 0.12 |

- FDR-01 head is unaffected by the sites: 93.31 in all three site rows.
- The report attributes the PF-1 and SS-1 reductions to site coordination and the utility battery, not to households. This is correct.
- Residential participation makes SS-1 slightly *worse* at 30 % (+0.08 kWh), and C2 is 1.28 kWh. The numbers are shown, but this is not commented on (cosmetic).

## 12. Energy accounting

- The trace covers every device: 419 household devices plus 27 site stores = 446 records per case. No household is skipped.
- Uncontrolled demand is kept by `_plan_controllable` background and `own_control`. This is covered by the demand-preservation tests in the passing 355.
- The ΣK·h of the AC trace records equals `ac_warm_k_hours` (e.g. 226.883 vs 226.884 at C1_p60; rounding).
- EV delay session energy is conserved (test, plus my probe: 11.0234279 = 11.0234279 kWh).
- Withdrawn-AC recovery energy is reported (0.09 / 0.2632 / 0.2338 kWh at 30 / 60 / 90 %) and included in the network results.
- Withdrawn-AC state balance residual is at most 2.8e-17 kWh.
- Measured-day EV group energies differ from unmanaged because sessions shift across midnight. This is explained in the report and the session energy is tested.

No dropped or double-counted demand was found. I did not perform an exhaustive independent energy balance of the Engine 2 internals, which predate Stage 11C.

## 13. Remaining limitations

All of these are disclosed, mainly in `docs/STAGE11C_LIMITATIONS.md`, the final-fix note §8 and the final scenario report:

| Limitation | Disclosure |
|---|---|
| No behavioural validation | Stated |
| Synthetic personas and events | Stated |
| Active power only | Stated |
| No voltage, reactive-power, phase-balance or protection validation | Stated |
| Comfort enforcement for metered (svc) ACs only | Stated |
| Modelled-AC band is soft | Stated |
| Daily K·h is reported, not enforced | Stated |
| Decay mode does not use stored cooling to reduce the AC's draw | Stated |
| Late withdrawal uses the one-tap override and is exercised in tests only | Stated |
| Customer economic benefit not demonstrated | Stated |
| Synthetic site models without engineering validation (`engineering_validation_required = True`) | Stated |
| ASSUMED 18:00–22:00 screening window | Stated |
| One 2020 reference day, "not a typical present-day Indian city day" | Stated |
| Stage 4E | Deferred |
| 11D–11H | "Not authorised, not started" |
| Live utility or device integration | None claimed |

Additional limitations the reviewer observed (none is blocking):

1. Decay mode is never exercised by a scenario (no withdrawn AC starts with stored cooling). It is verified only by unit tests.
2. The EV-shift rule only fires when the destination is more loaded than the source; it is a screening rule.
3. Extra metrics in pre-authorisation *bound* dicts are ignored. The ex-post breach check is EV-specific and untested with an injected breach.
4. The trace test does not catch the double fault M4b.
5. The withdrawn Eligibility `reason` text is stale.

## 14. Acceptance matrix

| Area | Rating | Evidence note | Blocks? |
|---|---|---|---|
| Git identity | **PASS** | HEAD = `1dec8f4dda22…` on `stage11c-final-fixes`, clean tree, 9 commits on `6a4f32d` | – |
| Code/test/result alignment | **PASS** | No code, test or tool change after `14a19c7`. Results byte-reproduced at `1dec8f4`. | – |
| Historical preservation | **PASS** | `stage11c` = `d2e9e73`, `stage11c-corrections` = `6a4f32d`, empty diffs, identical tree ids, 24/24 saved hashes OK, tags unchanged | – |
| EV electrical gate | **PASS WITH LIMITATION** | Real congested-destination test through `residential_decisions` and the `HouseholdPolicy` hook. Evidence node, time, blocks and limit verified by probe. Active-power screening only; the test does not assert the `blocks`/`limit_kw` fields. | No |
| EV deliberate break | **PASS** | M1: both tests fail at the intended assertions. M1b and M1c are also detected. | – |
| Stored cooling | **PASS WITH LIMITATION** | 0.30·0.98ⁿ recomputed exactly; balance residual ≤ 3e-17; erasure, pre-cooling and selection breaks detected. Decay mode is not exercised in any scenario; draw is not reduced (disclosed). | No |
| Withdrawal recovery | **PASS** | Recover mode repays debt within the rating with no pre-cooling. Debt never increases and ends at 0. Recovery kWh reported and included in the network. | – |
| Pre-authorisation | **PASS WITH LIMITATION** | 45-case probe, 0 unexpected; ex-ante check before planning; ex-post audit finding. Extra bound-dict metrics ignored; ex-post check EV-specific and untested with a breach. | No |
| Negative input validation | **PASS** | Negatives, NaN, ±inf, bool and non-numeric values rejected for bounds and proposals. M3 detected (4 failures). | – |
| Feasibility status | **PASS** | 201/0/4 and 194/30/17 recomputed. Four statuses reachable (INSUFFICIENT_DATA in tests only). | – |
| Audit trace | **PASS WITH LIMITATION** | 0 option mismatches in 7 cases; classes consistent; M4 detected. M4b double fault undetected; stale withdrawn `reason` text. | No |
| Customer accounting | **PASS** | 446 records per case; no non-permitted energy movement except documented withdrawn carry-overs; protected stores excluded. | – |
| Comfort audit | **PASS** | 234 homes assessed incl. withdrawn; per-home recompute matches all comfort figures. | – |
| EV session | **PASS** | Session energy conserved (test and probe); 61/61 ready, 0 shortfall, all cases. | – |
| Reproducibility | **PASS** | Internal 7/7 identical; my separate-process run byte-identical on 11/11 deterministic files (only `runtime.json` differs, documented volatile). | – |
| Tests | **PASS** | 355 passed at `1dec8f4` (with caches); 26 and 98 Stage 11C counts confirmed. Clean-clone "1 failure, 4 skips" reproduced with `data/external` present; pre-existing tests. | – |
| Customer trade-offs | **PASS** | Bill and comfort figures recomputed and consistent; the benefit-not-demonstrated statement is present; PF-1 and SS-1 attributed to sites and battery. | – |
| Documentation | **PASS WITH LIMITATION** | No material false claim. Minor inaccuracies are listed in §16 (note's "before" rationale, boundary values listed, clean-clone environment, stale labels, report glitches). | No |
| Limitations | **PASS** | Every required limitation is explicit (§13). | – |
| Scope | **PASS** | `feeder_opt.py`, `simulate.py`, `optimiser.py`, `realdt.py` unchanged since `60bd3fb` (last change `93577d2`, Stage 11B). Final patch touches only `choice_sim`, `consent`, `feasibility`, `options`, two tests and three tools. `cities/`, `data/`, `requirements.txt` unchanged in the patch. No power-flow dependency, no 11D–11G code, no new archetypes, no `hh_…` identifiers or meter fields in `results/stage11c_final`. | – |

There is no FAIL, PARTIAL or NOT TESTED row.

## 15. Final verdict

**B — ACCEPT WITH CONDITIONS.**

The previous review's critical condition, the EV-shift electrical gate without a test that could fail, is resolved by a real, deterministic, mutation-sensitive test. My own deliberate breaks confirm it. The other acceptance conditions are also resolved and independently verified:
- stored cooling;
- pre-authorisation validation;
- the CONTINUE_NORMAL vs flexible split;
- one-option audit traces.

The suite passes (355), results reproduce byte for byte, history is preserved and scope is respected.

Verdict A is not chosen for two reasons. First, a handful of non-blocking documentation inaccuracies remain. Second, some safeguards are verified only at unit level (decay mode, the ex-post pre-authorisation breach) or have a residual test gap (M4b). No blocking defect was found.

## 16. Conditions before formal user acceptance

None of these is blocking. All are recommended corrections or explicit acknowledgements, and none requires re-running scenarios.

1. **Final-fix note, §1 "Before".** It says the depth test's list "was empty in the real data". It was not: the corrected C1_p30 trace has 8 electrically infeasible EV delays (FDR-01/SS-1), and the final one has 2. The real weakness was that the test passed vacuously when the rule was *disabled*. The statement should be corrected.
2. **Final-fix note, §3.** It claims boundary tests for "−0.01" and "±inf". The tests use −5, −1e-9 and +inf; −0.01 and −inf are not tested. The behaviour is correct (my probe), but the claim should match the tests.
3. **Clean-clone statement** (note §7, limitations). It should say the "1 failure, 4 skips" result assumes `data/external` has been fetched (`data/fetch_data.sh`). Without it, the suite gives 4 failed / 99 errors / 17 skipped, including two Stage 11C tests that hard-require real data.
4. **Stale labels.**
   - `labels.revision` in every `results/stage11c_final/C*.json` says "Stage 11C corrected revision (stage11c-corrections)".
   - The header of `STAGE11C_LIMITATIONS.md` still says "(corrected revision)".
   - The final report's §9 first table labels the final values "(corrected)".
   - The report's §8 prints "at least None kW" for C2.
   These should be acknowledged or fixed in a docs-only commit. Regenerating results is not necessary, because a label change would alter the hashes.
5. **Acknowledge the residual safeguard limits as accepted for Stage 11C:**
   - decay mode is exercised only by unit tests;
   - the ex-post pre-authorisation breach check is EV-specific and has no injected-breach test;
   - extra metrics in pre-authorisation bound dicts are ignored;
   - the trace test does not catch the M4b double fault;
   - the stale `reason` text for withdrawn households in the Eligibility step.
6. The project owner decides formal acceptance. Stage 11C remains "for review, not accepted" until then.

---

### Submitted repository unchanged by this review

- Before and after the review I recorded `git status --short --branch`, `git rev-parse HEAD`, `git for-each-ref` (all branches and tags), and sha256 of all 135 tracked files under `results/stage11c`, `results/stage11c_corrected`, `results/stage11c_final`, `suryasetu/`, `tests/` and `tools/`. I also hashed all 3,176 git-ignored data and cache files I copied (`data/external`, `results/*cache*`, `results/lake`, `results/dt4417_profiles.csv`).
- All five comparisons are **UNCHANGED**:
  - `pre_status.txt` = `post_status.txt` (`## stage11c-final-fixes`, clean);
  - HEAD `1dec8f4…` both times;
  - refs identical;
  - tracked-file hash lists identical (sha256 of the list `0d7e5bddf922…` both times);
  - cache hash lists identical.
- All execution, result writing and mutation was done in clones under the work area. Caches were copied (`cp -a`), never moved or linked.
