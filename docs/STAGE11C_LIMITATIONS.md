# Stage 11C: limitations (final-fix revision, closeout 5 Dec 2026)

> Terminology: **original submission** `d2e9e73`; **corrected revision** `6a4f32d`; **final-fix revision** `1dec8f4` (branch `stage11c-final-fixes`); **final independent review** of `1dec8f4`, verdict B (`docs/STAGE11C_ACCEPTANCE_AND_LIMITATIONS_RECORD.md`). Residual limitations accepted at the review are listed there by category.
>
> First written for the corrected revision (`stage11c-corrections`). The defects found in the closure review are corrected and listed in `docs/STAGE11C_CORRECTIONS_CHANGELOG.md`; the items below remain.

## Customer behaviour

- **No behavioural validation.** Personas, persona shares, participation levels and the withdrawal, pending and override events are SYNTHETIC COHORT ASSUMPTIONS (A11-31..A11-33). Nothing here is survey, field or customer-feedback evidence.
- **Indian demand-response evidence is context only.** Sources S11-C01..C07 include:
  - the 62 % survey *intent* in the BRPL pilot;
  - the 930-household Delhi/Mumbai smart-switch RCT, with overrides during events and reward level having little effect;
  - TPDDL's C&I-led AutoDR.
  None of these calibrates the personas.
- **One representative day** (2020-06-20, S1_head). There are no learning, fatigue, seasonal or repeated-event effects.
- **Decisions are made once**, day-ahead. There is no re-offer or bargaining within the day, and no event-driven re-planning (that is 11E).

## Engineering and model

- **Daily comfort (K·h) is not enforced.** Only the instantaneous individual band is. Per-home "more than 1 K·h warmer than unmanaged" is a reporting threshold, not a standard.
- **Modelled (non-svc) ACs.** There are none on FDR-01. Their band (`tmax`) is only a soft planner target: the optimiser penalises exceedance and the room physics does not clamp it. One synthetic fixture test shows both behaviours. **Individual comfort enforcement is claimed for metered (svc) ACs only.**
- **Withdrawn ACs.** Comfort debt carried from the enrolled warm-up days is recovered physically on the measured day at up to the AC's rating. Where the household's own use is already near the rating, recovery is slow and some K·h is reported. A withdrawal after the planning point uses the existing one-tap override, which can run the AC at its rating within its store limit (pre-cooling up to the store cap); it is exercised in tests only.
- **EV delays are standing settings without planner control.** The electrical gate refuses a delay that would move load into a more loaded period at a rated element above its limit (planner forecast). Otherwise the delay is not network-controlled.
- **EV delay screening uses the usual pattern.** Realised arrivals and energy vary (realdt `ev_day`), and a delay can then leave a shortfall at 07:30. That shortfall is computed by Engine 2 physics and reported, not prevented. A delay of up to 4 blocks never pushes charging past the 07:30 departure on the usual pattern for any FDR-01 EV.
- **Feasibility screening for sites uses an ASSUMED 18:00–22:00 window** and a 1 kWh threshold. It measures theoretical single-store reduction potential under the store's own limits: not a network-feasible schedule, an accepted action, an executed response or a guaranteed saving. The coordinated LP plans the whole day.
- **Electrical gate depth.** It checks mapping, declared limits, planner-forecast headroom, network relevance, supply masks and the uncontrolled-shift rule. It does not check voltage, reactive power, phase balance, protection or power quality. Branches without a declared rating are not assessed.
- **Timeline.** The standing cohort enrolment is a SYNTHETIC assumption placed at D-5 so that warm-up days run under a valid permission. Engine 2 cannot change enrolment within a day, so a withdrawal after the planning point is represented by the one-tap override.
- **C3** demonstrates feasibility and consent handling only: the factory auxiliary store is not re-planned in C1 either, so C3 shows no network difference.
- **Customer benefit is not demonstrated.** At the existing (ASSUMED) household ToD tariff, more participating homes see a higher bill than a lower one, and some homes carry substantial daily comfort use (see the corrected scenario report).
- **Site models are SYNTHETIC aggregated operating models**, not process twins. The allowlist, the C3 process constraint and the C4 reservoir requirement are assumptions. **No site engineering validation** has been done, and every feasibility result carries `engineering_validation_required = True`.
- **Single-site facilities.** Tenant and account structure is not represented. A site is one connection entity with population weight 1.
- **Active power only.** There is no voltage, reactive power or protection modelling, and no voltage or switching feasibility is claimed.
- **Network decision for households** is delegated to Engine 2's coordinated planner. Its parent limit comes from the city LP's planned site loads (City PoC `coordinated_parent`).
- **Economic gate: existing tariffs only.** No incentive, compensation or payment is modelled. Bill changes use Engine 1's household ToD bill definition (ASSUMED tariff).

## Final-fix notes (4 Dec 2026, `stage11c-final-fixes`)

- **K·h convention:** comfort K·h sums end-of-block states only (blocks 1..96). A debt carried at 00:00 and repaid within the first block shows 0 K·h; the start-of-day debt is reported separately (`start_debt_k`).
- **Withdrawn AC stored cooling:** Engine 2's metered-AC physics has fixed per-day parameters and the household hook cannot see the 00:00 state. The mode is therefore chosen from the actual start state: comfort debt → own thermostat with recovery; stored cooling → kept and decaying at the device's loss rate while the AC draws its own use (a second Engine 2 pass only when a withdrawn AC starts with stored cooling). The stored cooling is not used to reduce the AC's draw (the household's thermostat would, in reality, run less); it decays instead. Nothing is erased.
- **EV-shift electrical rule:** it uses the planner forecast before site coordination at city nodes, so it is conservative at SS-1.
- **Test environment** (corrected at closeout): 355 tests pass only with the external source datasets (`data/external`, via `data/fetch_data.sh`) **and** the git-ignored historical result caches present. With `data/external` but without the caches there is 1 failure and 4 skips (tests predating Stage 11C). A completely clean clone without `data/external` has 4 failures and 99 errors. See `docs/STAGE11C_FINAL_FIXES_NOTE.md` §7.
- **Result labels:** the JSON files in `results/stage11c_final/` carry `labels.revision = "Stage 11C corrected revision (stage11c-corrections)"`. That label was not updated when the final-fix revision generated them. The files are the final-fix results (generated at code commit `14a19c7`, committed in `ac91715`), and they are kept unedited so their hashes stay valid.

## Data and governance

- The CEEW meter licence is unverified. Outputs carry no per-home metered kWh and no meter identifiers.
- IEX data is not used.
- Stage 11B is **closure-audited, submitted for acceptance, not formally accepted**. Stage 4D is for review; Stage 4E is deferred.
- Stage 11C: the original submission (`d2e9e73`) was reviewed NOT READY; the corrected revision (`6a4f32d`) was reviewed B with conditions. The final-fix revision (`1dec8f4`) was independently reviewed **B (accept with conditions)**; its documentation conditions are closed on `stage11c-closeout`. Status: **READY FOR FORMAL PROJECT-OWNER ACCEPTANCE — ACCEPT WITH CONDITIONS**. It is not formally accepted until the project owner records that decision.
- The 2020 reference day is a representative synthetic study day, not a typical present-day Indian city day.
