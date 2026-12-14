# Stage 11C: acceptance and limitations record

**Status: READY FOR FORMAL PROJECT-OWNER ACCEPTANCE — ACCEPT WITH CONDITIONS**

Stage 11C is **not** formally accepted by this record. Only the project owner can declare acceptance, and has not done so at the time of writing (5 Dec 2026). This was a Grade B review ("accept with conditions"), not a Grade A one.

| | |
|---|---|
| Reviewed commit | `1dec8f4dda222ca29878846e62653c44a00f91fd` (branch `stage11c-final-fixes`, final-fix revision) |
| Documentation closeout | branch `stage11c-closeout`, from `1dec8f4`. Documentation only: no source, test, configuration or result file changed. |
| Final independent review | `docs/STAGE11C_FINAL_INDEPENDENT_REVIEW.md` (verbatim copy). Verdict **B — accept with conditions**. No FAIL, PARTIAL or NOT TESTED item in its 20-area matrix. |
| Earlier records (unchanged) | Original submission `d2e9e73` (`stage11c`; review verdict C). Corrected revision `6a4f32d` (`stage11c-corrections`; review verdict B with a critical condition). |
| Results | `results/stage11c/` (original), `results/stage11c_corrected/` (corrected), `results/stage11c_final/` (final-fix). All kept unedited. |
| Related stages | Stage 11B: closure-audited, **not** formally accepted. Stage 4D: for review. Stage 4E: deferred. |

## Terminology

- **Original submission:** `d2e9e73`.
- **Corrected revision:** `6a4f32d`.
- **Final-fix revision:** `1dec8f4`. Code last changed at `14a19c7`; the later commits change only results and documentation.
- **Final independent review:** the review of `1dec8f4` whose verdict was B.

## Evidence verified by the final independent review

The reviewer did all of this in its own clones and did not change the submitted repository.

| Check | Result |
|---|---|
| Git identity | HEAD `1dec8f4`, clean tree, 9 commits on `6a4f32d`. There is no code, test or tool change after `14a19c7`. |
| Full suite (`data/external` and historical caches present) | **355 passed**, 577 s |
| Stage 11C test files | 98 passed (16 + 56 + 26); final-fix file 26 passed |
| Seven scenarios (`tools/choice_run.py`) | Internal second pass identical on 7 of 7 cases. A separate-process run is byte-identical to the committed files on 11 of 11 deterministic files; only `runtime.json` differs, and it is documented as volatile. |
| Audit (`tools/audit_choice.py`) | Clean, 0 findings; byte-identical to the committed audit report |
| Deliberate breaks | 10 of 11 detected: EV-shift rule ×3, stored cooling ×3, pre-authorisation validation ×3, trace M4. M4b (a double fault) was not detected. |
| Historical preservation | `stage11c` = `d2e9e73`; `stage11c-corrections` = `6a4f32d`; empty diffs and identical tree IDs for the historical result directories; 24 of 24 saved hashes match; all 15 tags unchanged |
| Recomputed figures | C1_p60 status split 201/0/4 (continue-normal) and 194/30/17 (flexible); action classes as reported (446 records); FDR-01 head overload 93.31 / 89.83 / 80.24 / 72.87 kWh at 0 / 30 / 60 / 90 %; 0 % participation bit-identical on DT-01..03; EVs ready 61 of 61 in every case; all 234 homes in the comfort audit |
| Customer trade-off | "Customer economic benefit has not been demonstrated." The PF-1 and SS-1 gains are attributed to site coordination and the utility battery. |

## Acceptance matrix summary

| Rating | Areas |
|---|---|
| PASS (15) | Git identity; code/test/result alignment; historical preservation; EV deliberate break; withdrawal recovery; negative-input validation; feasibility status; customer accounting; comfort audit; EV session; reproducibility; tests; customer trade-offs; limitations; scope |
| PASS WITH LIMITATION (5, none blocking) | EV electrical gate; stored cooling; pre-authorisation; audit trace; documentation |
| PARTIAL / FAIL / NOT TESTED | none |

## Documentation conditions and how they were resolved (`stage11c-closeout`)

| # | Condition from the review | Resolution |
|---|---|---|
| 1 | The final-fix note said the old depth test's list "was empty in the real data". | Corrected in `docs/STAGE11C_FINAL_FIXES_NOTE.md` §1. The real weakness was that the test passed vacuously with the rule disabled. The scenarios do contain real electrically infeasible EV delays, at FDR-01 and SS-1:<br>• corrected traces: 8 per case, because every household was assessed on a flexible option;<br>• final-fix traces: 0 / 2 / 4 / 8 at 0 / 30 / 60 / 90 % and 4 in each of C2–C4.<br>The deterministic test now detects a disabled rule. |
| 2 | Boundary values were overstated (`−0.01`, `±inf`). | §3 now lists the parametrised cases exactly. Proposed action: −5, −1e-9, NaN, +inf, `True`, `"5"` (accepted), `"five"`, incompatible metric. Proposed impact: −0.5, NaN, wrong unit. Bounds: −1, +inf, 0, at-limit 10. Delay blocks: 2.5, −1. Just beyond a limit: 180.01 > 180 and 0.01 > 0 in the corrections tests. The reviewer's 45-case probe, which covers −0.01, −inf and None, is listed separately. |
| 3 | The clean-clone statement was incomplete. | §7 of the note and the limitations now state three environments:<br>• `data/external` (via `data/fetch_data.sh`) plus the historical caches: 355 passed;<br>• `data/external` only: 1 failure (`test_asof`) and 4 skips (`test_city_adapter`), all predating Stage 11C;<br>• completely clean: 4 failed and 99 errors from missing meter data, including two Stage 11C real-data tests.<br>Every full-suite count must state its environment. The meter data and caches stay uncommitted. |
| 4 | Stale labels. | • `STAGE11C_LIMITATIONS.md` header now reads "final-fix revision".<br>• In the final scenario report, the §9 first table is relabelled "original vs final-fix", and C2's "at least None kW" now reads **not applicable**: C2's parent limit equals C1_p60's in all 96 blocks, verified from `results/stage11c_final/C2.json` and `C1_p60.json`.<br>• The `labels.revision` field inside `results/stage11c_final/*.json` ("corrected revision") is **not edited**, because that would change the result hashes. The limitations document explains that it is the generating label and that these files are the final-fix results (code `14a19c7`, committed in `ac91715`). |
| 5 | Record the residual limitations. | The categorised list below. |

The hand edits to the generated scenario report are marked in the report itself. The generator (`tools/choice_report.py`) is source code and was not changed. If the report is regenerated, it will reproduce the two display errors until the tool is fixed in a later, separately reviewed change.

## Residual limitations (accepted at the review as non-blocking)

### Verified implemented behaviour

- The EV-shift electrical rule refuses a delay that moves charging into a more loaded period above a rated element's limit. The deterministic test fails when the rule is disabled, and the refused delay is never applied.
- Withdrawn metered ACs in **recover** mode repay inherited debt within their rating, with no pre-cooling and no erasure. Recovery energy is counted.
- Pre-authorisation is checked **before planning** and fails closed on negative, NaN, infinite, boolean, non-numeric, fractional-block, missing or incompatible values.
- Every audit trace assesses one option at both Feasibility and Eligibility, and records an action class.

### Tested limitations (behaviour known, tested, and limited by design)

1. **Decay mode does not use stored cooling to reduce AC draw.** It is conservative: the stored cooling decays at the loss rate while the AC draws its own use. A real thermostat would run less.
2. **Electrical feasibility is active-power forecast screening, not a power-flow proof.** There is no voltage, reactive-power, phase-balance or protection check. The EV-shift rule fires only when the destination is more loaded than the source. It uses the pre-coordination forecast at city nodes, so it is conservative at SS-1.
3. **Numeric strings such as `"5"` are accepted as numbers** by pre-authorisation validation. The test asserts this behaviour.

### Untested but bounded behaviour

4. **Stored-cooling decay mode is verified by unit tests only.** None of the seven scenarios exercises it, because no withdrawn AC starts the measured day with positive stored cooling, so the second pass never ran. Bound: the mode is selected from the actual start state, and the audit fails on any positive stored cooling outside decay mode or any state-balance error above 1e-9 kWh.
5. **The ex-post pre-authorisation breach check is EV-specific and has no injected-breach test.** `tools/audit_choice.py` checks realised shift and shortfall only for the depot EV metrics. For any other pre-authorised category it reports the bound as missing, which fails closed. No test injects a realised breach to show the finding is raised. Bound: only the depot (DEP-1) is pre-authorised in C1–C4.
6. **Extra metrics inside pre-authorisation *bound* dictionaries are ignored.** Extra metrics in *proposed* values are rejected. Bound: each category's required metric must still be present and valid.

### Known documentation or trace limitations

7. **The audit-trace test does not detect the M4b double fault:** assessing a different option at Feasibility *and* hard-coding that step's option label. The single fault M4 is detected, and the audit checks option equality in every case.
8. **The Eligibility `reason` text for withdrawn households is inconsistent.** It reads "controllable within the accepted option's limits", copied from the earlier ACCEPTED decision record. The class (NOT_AUTHORISED_FLEXIBLE), status and plan flags are correct.
9. **The EV electrical test asserts node, first block and time, but not the `blocks` and `limit_kw` evidence fields.** The reviewer verified them by probe: blocks [88, 89], limit 200.0 kW.
10. **The `labels.revision` field in `results/stage11c_final/*.json` reads "corrected revision".** It is kept unedited to preserve the hashes (see above).

### Future improvements (not authorised in this closeout)

- Use stored cooling to reduce the AC's draw in decay mode, and add a scenario where a withdrawn AC starts with stored cooling.
- Generalise the ex-post breach check across categories, and add an injected-breach test.
- Reject extra metrics in bound dictionaries; decide whether numeric strings should be rejected.
- Make the trace test independent of the label (for example, compare the assessed option object), so that it catches M4b.
- Correct the withdrawn Eligibility `reason` text, and assert `blocks` and `limit_kw` in the EV test.
- Fix the `choice_report.py` display labels and the `None` margin, and the results' `labels.revision`. These would need a new, separately reviewed results generation.

## Other limitations carried forward

These are listed in `docs/STAGE11C_LIMITATIONS.md`:
- No behavioural validation; the personas and events are SYNTHETIC.
- Individual comfort is enforced for metered ACs only; the band for modelled ACs is soft.
- Daily K·h is reported, not enforced.
- Late withdrawal uses the existing one-tap override and is exercised in tests only.
- Customer economic benefit is not demonstrated.
- Site models are SYNTHETIC and have no engineering validation.
- The 18:00–22:00 site screening window is ASSUMED.
- There is one reference day (2020-06-20), which does not represent all Indian city conditions.

## Decision required

The project owner decides whether to formally accept Stage 11C with the conditions above. Until that decision is recorded, Stage 11C status is **READY FOR FORMAL PROJECT-OWNER ACCEPTANCE — ACCEPT WITH CONDITIONS**.
