# Stage 11C: implementation status

## Closeout (5 Dec 2026)

The final independent review of `1dec8f4` gave **verdict B: accept with conditions** (`docs/STAGE11C_FINAL_INDEPENDENT_REVIEW.md`). Its documentation conditions are closed on branch `stage11c-closeout`, which changes documentation only. The acceptance record, with every residual limitation, is `docs/STAGE11C_ACCEPTANCE_AND_LIMITATIONS_RECORD.md`.

**Status: READY FOR FORMAL PROJECT-OWNER ACCEPTANCE — ACCEPT WITH CONDITIONS.** Not formally accepted until the project owner records that decision.

**Full-suite environment.** 355 passed requires both `data/external` and the historical result caches; see the final-fix note §7.

---

## Final acceptance-condition patch (4 Dec 2026, current)

| | |
|---|---|
| Branch | `stage11c-final-fixes`, from `6a4f32d` (corrected revision, unchanged) |
| Note | `docs/STAGE11C_FINAL_FIXES_NOTE.md` |
| Results | `results/stage11c_final/` (`results/stage11c/` and `results/stage11c_corrected/` unchanged) |
| Report | `docs/STAGE11C_FINAL_SCENARIO_REPORT.md` (generated) |
| Status | Reviewed B (accept with conditions); see the closeout section above. Not formally accepted. |

| Check | Result |
|---|---|
| `python -m pytest -q tests/test_stage11c_final_fixes.py` | 26 passed |
| Stage 11C tests (choice + corrections + final fixes) | 98 passed |
| `python -m pytest -q tests` | **355 passed**, 603 s, at code commit `14a19c7` |
| `python tools/choice_run.py` | 7/7 canonical hashes identical on a fresh re-run; 880 s wall |
| `python tools/audit_choice.py` | clean, 0 findings |
| Outcomes vs corrected revision | identical (no withdrawn AC starts with stored cooling, so no decay pass) |

Fixes:
- an EV-shift electrical-gate regression test that fails when the rule is disabled;
- stored cooling preserved on withdrawal (decay mode chosen from the start state);
- pre-authorisation magnitude validation;
- CONTINUE_NORMAL reported separately from flexible options (action classes);
- one option assessed per audit trace.

---

## Corrected revision (`6a4f32d`): historical record

| | |
|---|---|
| Original submission | `d2e9e73` on `stage11c` (unchanged). Closure review: **C, not ready for acceptance** |
| Corrective branch | `stage11c-corrections`, from `d2e9e73` |
| Changelog | `docs/STAGE11C_CORRECTIONS_CHANGELOG.md` |
| Results | `results/stage11c_corrected/` (the original `results/stage11c/` is unchanged) |
| Report | `docs/STAGE11C_CORRECTED_SCENARIO_REPORT.md` (generated) |
| Status | **For a fresh independent closure review. Not accepted.** Stage 11B: closure-audited, not formally accepted. Stage 4D for review; Stage 4E deferred. |

| Check | Result |
|---|---|
| `python -m pytest -q tests/test_stage11c_choice.py tests/test_stage11c_corrections.py` | 72 passed (16 + 56) |
| `python -m pytest -q tests` | **329 passed** (257 earlier + 16 revised + 56 new), 635.6 s, at code commit `5122b4c` (later commits change only docs, results and the report generator) |
| `python tools/choice_run.py` (7 cases, then a fresh full re-run) | 7/7 canonical hashes identical; 888.7 s wall, 877.6 s process CPU |
| `python tools/audit_choice.py` | clean, 0 findings; every household audited; nested participation true |
| Original results | `results/stage11c/` byte-identical to `d2e9e73` (combined sha256 `78bdc43d…`) |

**Corrected C1 (S1_head, 2020-06-20; SYNTHETIC):**

| | Unmanaged | 0 % | 30 % | 60 % | 90 % |
|---|---|---|---|---|---|
| FDR-01 head overload (kWh) | 93.31 | 93.31 | 89.83 | 80.24 | 72.87 |
| PF-1 / SS-1 overload (kWh) | 28.69 / 140.91 | 0 / 0.76 | 0 / 0.84 | 0 / 0.56 | 0 / 0.12 |
| Devices enrolled | 0 | 0 | 98 | 183 | 284 |
| Mean ΔK·h per home / max K·h per home | 0 / 0 | 0 / 0 | 0.68 / 23.02 | 0.97 / 22.05 | 1.17 / 21.59 |
| Homes > 1 K·h / > 10 K·h warmer | 0 / 0 | 0 / 0 | 19 / 6 | 34 / 9 | 43 / 9 |
| Homes with higher / lower bill | — | 0 / 0 | 45 / 12 | 90 / 24 | 125 / 42 |
| Mean / median bill change (Rs/day) | — | 0 / 0 | +0.067 / 0 | +0.048 / 0 | +0.081 / +0.030 |
| EVs ready | 61/61 | 61/61 | 61/61 | 61/61 | 61/61 |

**Customer economic benefit has not been demonstrated.** The PF-1 and SS-1 gains come from site coordination and the utility battery (attribution in the report).

---

## Original submission (`d2e9e73`): historical record below

The text below describes the original submission as it was submitted. Where it conflicts with the corrected revision above, the corrected revision applies. In particular, the original sentence about C2–C4 parent limits was incorrect: C2's limit is identical to C1_p60's.


**Branch:** `stage11c`, from verified `60bd3fb`, the Stage 11B closure audit. Stage 11B is closure-audited and submitted for acceptance; it has **not been formally accepted**. Historical tags are unchanged. Stage 4D is for review; Stage 4E is deferred.

**Stage 11C is implemented for independent closure review. It is not accepted.**

## Approved decisions and how they are met

| ID | Decision | Implementation |
|---|---|---|
| D1 | Consistent household policy across warm-up and measured days | `HouseholdPolicy` is passed through `city_adapter.run(household_policy=...)` to Engine 2's existing `household_fn`, which `chain_feeder` calls on all 4 warm-up days and the measured day. No Engine 2 change. Omitted: unchanged. |
| D2 | Individual instantaneous AC limit ≤ 1 K | svc `borrow` (planner and physics); modelled `tmax`. K·h reported only. |
| D3 | Synthetic personas; participation 0/30/60/90 % | `customers.assign_personas` and `nested_participants` (seeded, nested) |
| D4 | Protected process loads and cold rooms; explicit allowlist | `reference_city_customers.json` allowlist; unlisted, protected, missing-envelope and unconsented stores are not eligible |
| D5 | BESS-1 utility resource | UTILITY_DISPATCH; no consent; constraints bind; not outage backup |
| D6 | Absent archetypes NOT_MODELLED | configuration `not_modelled` (7 archetypes) |
| D7 | S1_head, 2020-06-20 | `choice_scenarios.json` base |
| D8 | EV delay by 1, 2 or 4 blocks via availability and physics | `options.apply_ev_delay`: `avail` mask plus the delayed session rebuilt with realdt's own functions; Engine 2 physics decides delivery |
| D9 | C1 sweep; C2 hospital refuses; C3 process constraint; C4 water requirement | `choice_scenarios.json`; results below |

## Definition of done

| Item | Status | Evidence |
|---|---|---|
| Profiles with every required field; unmapped → INSUFFICIENT_DATA | DONE | `test_profiles_counts_and_fields`, `test_unmapped_connection_insufficient_data` |
| Consent state machine, decision records, pre-authorisation, 7-stage trace | DONE | consent tests; audit re-checks every history and trace |
| Options only for existing assets, with CONTINUE_NORMAL; no household battery | DONE | `test_options_existing_assets_only` |
| Six-gate feasibility with four statuses | DONE | `test_feasibility_statuses_by_sector`, `test_residential_feasibility` |
| Optimiser integration with defaults unchanged | DONE | `controllable=None` and `own_control=None` default paths; all-controllable bit-identical; demand preservation test; full suite |
| Canonical assets never mutated | DONE | asset hash in every case: `canonical_assets_unchanged = True` |
| FlexRegistry reflects consent | DONE | `test_bounded_copy_and_registry`; `registry_excluded` in outputs |
| 0 % participation bit-identical to unmanaged on DT-01, DT-02, DT-03 | DONE | C1_p00; `test_zero_participation_bit_identical_and_warmup_policy` |
| C1–C4 executed, audited, reproducible | DONE | audit clean (7 cases); fresh re-run identical (7/7 canonical hashes) |
| Docs, registers, traceability | DONE | 7 docs + generated report; 7 sources (S11-C01..C07), 13 assumptions (A11-31..A11-43); matrix in `STAGE11_CUSTOMER_SAFEGUARDS.md` |

## Headline results (SYNTHETIC; see `docs/STAGE11C_CHOICE_SCENARIO_REPORT.md`)

- **C1 sweep: unmanaged / 0 / 30 / 60 / 90 %.**
  - FDR-01 head overload: 93.3, 93.3, 90.1, 80.8 and 74.5 kWh.
  - Devices enrolled: 0, 0, 98, 183 and 284.
  - AC band use: 0, 0, 168, 249 and 316 K·h. Homes more than 1 K·h warmer than unmanaged: 0, 0, 20, 36 and 51.
  - Every accepted AC stayed within its own 0.5 K or 1 K band.
  - EVs ready: 61/61 in every case.
  - Site coordination removes the unmanaged PF-1 overload (28.7 kWh → 0) and almost all of the SS-1 overload (140.9 → 0.3–0.8 kWh) at every participation level.
- **C2 (hospital refuses).** Three hospital stores leave the controllable set and keep today's control. SS-1 overload rises from 0.47 to 1.20 kWh. Hospital services are met.
- **C3 (process constraint binds).** The factory accepts, but the auxiliary's reduction potential in 18:00–22:00 drops to 0. It is INFEASIBLE, recorded as an operational constraint with the customer's decision ACCEPTED, and the store stays on its own control. Network results match C1 at 60 %: the auxiliary was not re-planned at 60 % either (0 kWh moved).
- **C4 (water requirement binds).** The reduction potential falls from 187.5 to 48.3 kWh. The store is FEASIBLE_WITH_CONDITIONS and is planned on a bounded copy with the requirement; network results match C1 at 60 %.
- **Residential outcomes in C2–C4** equal C1 at 60 %. Their parent limits differ, but the FDR-01 head limit was the binding one.

**Defect found and fixed during the run.** When a household withdrew an EV delay on the measured day, the tail of yesterday's *delayed* session was dropped, giving one EV a 0.3 kWh shortfall. `apply_ev_delay(..., k_yesterday=)` now keeps yesterday's delayed tail on the withdrawal day. After the fix all 61 EVs are ready in every case, and a regression test covers it.

## Tests and runs

| Command | Result |
|---|---|
| `python -m pytest -q tests/test_stage11c_choice.py` | 17 passed, 16 s |
| `python -m pytest -q tests` | **274 passed** (257 existing + 17 new), 558.7 s, at the final code |
| `python tools/choice_run.py` | 7 cases + fresh re-run: 924 s wall, ~0.26 CPU-h; reproducibility 7/7 identical |
| `python tools/audit_choice.py` | clean: 0 findings, nested participation true |
| `python tools/choice_report.py` | `docs/STAGE11C_CHOICE_SCENARIO_REPORT.md` |

## Interface notes

- `city_opt.plan(..., controllable=None)`. The brief's `store_overrides` was adapted: bounded copies (`options.bounded_copy`) are passed as the assets instead, so `plan` needs no override argument.
- `city_opt.execute(..., own_control=None)`.
- `FlexRegistry.add_asset(..., controllable=None, reasons=None)`.
- `ResidentialFeederAdapter.run(..., household_policy=None)`, for coordinated modes only.

## Documents

`docs/STAGE11_CUSTOMER_CHOICE_MODEL.md`, `docs/STAGE11_CUSTOMER_PARTICIPATION_MODEL.md`, `docs/STAGE11_OPTION_GENERATION_MODEL.md`, `docs/STAGE11_FEASIBILITY_RULES.md`, `docs/STAGE11_CUSTOMER_SAFEGUARDS.md` (including the traceability matrix), `docs/STAGE11C_LIMITATIONS.md`, `docs/STAGE11C_CHOICE_SCENARIO_REPORT.md` (generated).
