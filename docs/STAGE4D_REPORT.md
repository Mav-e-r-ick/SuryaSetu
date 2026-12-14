# Stage 4D — Service-safe forecasting and robust feeder-wide coordination: report

**Project:** SuryaSetu · Team Aura, IIT Mandi · Challenge 03
**Stage:** 4D (approved 30 Nov 2026, reduced set) · **Status:** for review. **Nothing is promoted to production.**

**Sources:**
- Approval: `docs/STAGE4D_APPROVAL_2026-11-30.md`
- Audit and plan (preserved): `docs/STAGE4D_AUDIT_AND_PLAN.md`
- Manifest: `experiments/stage4d_manifest.json` (v2, sha256 in `experiments/stage4d_manifest.sha256`)
- Results:
  - `results/stage4d/{summary, s4b_head_tight, s4b_head_insufficient, s4b_local_binding}.json`
  - `results/stage4d/{forecast_metrics, ac_forecast_evaluation, integrity}.json`

**Evidence labels.** Everything below is **SYNTHETIC / SIMULATED** on the Stage 4A/4B synthetic three-transformer feeder.
- Household and AC load: **REAL — HISTORICAL** (CEEW 2020 meters, resampled).
- Weather: real, with a **SYNTHETIC** day-ahead error (ASSUMPTION W1).
- PV: **MODELLED**.
- EV sessions: **SIMULATED**.
- Comfort: a **modelled** thermal state.

Nothing is FIELD-VALIDATED. The 2, 4 and 8 K·h/day caps and the +10 % rule are **experimental thresholds, not comfort standards.**

---

## 1. Summary and recommendations

| # | Experimental change | Result | Recommendation |
|---|---|---|---|
| 1 | **As-of data layer** (flag OFF by default) | Closes the forward-fill future-data path (L1) and the start-of-year later-day path (L2). Default path bit-identical to accepted Stage 4B (tested). Forecast error once corrected: persistence 12.0 kW head MAE (11.4 before), regression 8.9 (8.6): skill was slightly flattered by the leak | **Accept** as the data layer for all future forecasting experiments. Production flag stays OFF pending your decision |
| 2 | README, docstring wording and Stage 4C addendum | Done | **Accept** |
| 3 | **Home-specific AC forecast** (two-part, pooled, grouped by original meter) | Nearly unbiased (hot-day daily bias −0.09 kWh vs −3.60 for the 30th percentile); well-calibrated use probability (Brier 0.097 vs 0.243). But **worse per-home block error** (hot-day MAE 0.253 vs 0.214 kW). At DT aggregate on original homes it matches the Stage 4C ratio method (MAE 18.1 vs 18.0 kWh/day) | **Revise.** Usable only as an **aggregate expectation**, not as a per-home flexibility estimate. No home-level accuracy claim beyond §3 |
| 4 | **ACDC** (aggregate-correct, device-conservative) planning, arm R5 | Keeps AC band use within +10 % of persistence where flexibility suffices (head_tight 2.43 vs 2.26 K·h/zone-day, +7.8 %; local_binding 3.42 vs 3.22), but recovers **only about a third** of the Stage 4C network gain (head_tight −16 % vs −44 % for R2). **Fails the band rule with insufficient flexibility** (6.03 vs 3.73) | **Revise** |
| 5 | Stage 4C uniform AC rescaling on corrected data (R2) | Network −44 % (head_tight), but band use 2.7× and one EV short (0.58 kWh) | **Reject** for deployment (confirms Stage 4C) |
| 6 | **Execution safety net** (EV departure guarantee within network headroom), R6 | No EV shortfall where headroom exists. The remaining shortfalls (local_binding 0.23–0.36 kWh) are **network-blocked**, and the blocked energy is logged (7.3–7.5 kWh). Band and network neutral or better | **Accept for further testing**, but it **cannot protect non-acknowledging devices** (item 10) |
| 7 | **Per-zone band caps** 2/4/8 K·h/day (on R6) | Band use −35 % to −68 % **and** head overload −17 to −19 kWh vs R1 (head_tight). Caps are **not hard**: 13.8 % of zone-days exceed 2 K·h under the 2 K·h cap, because repayment is rate-limited and network-gated | **Revise**: test where band use rises (insufficient flexibility, high density) before choosing a value |
| 8 | **Planner hard constraints** (G1) / **service-first objective** (G2), network-gated | head_tight: no network/service conflict arose (network-forced service 0), results ≈ R5 | **Revise / inconclusive**: the amended set did not test them where conflicts occur (local_binding) |
| 9 | **Lexicographic fallback** vs L1 (on R2) | Worst violation −0.5 (head_tight) and −0.9 points (insufficient), but +1.5 % overload energy, +1.25 h above and +13 % band use in the insufficient case; solve time +30 % | **Keep L1** (do not promote) |
| 10 | **Overrides and non-acknowledgement in the feeder path** | Ported; bit-identical to `simulate.run_day` (tested). With 10 % non-acknowledgement and 5 % EV overrides: **EV readiness 93.4 % (39–40 kWh short)** and head overload +7 to +13 kWh vs R1 | **Accept** the simulation port. The finding needs a **fail-safe** design (charger-side "resume charging on loss of control") before any field trial |
| 11 | Weather-error sensitivity (σ = 0.5 / 1.0 / 2.0 °C) | Head-load MAE 8.86 / 8.87 / 8.97 kW; coordinated head overload 44.3 / 44.5 / 43.9 kWh. Conclusions **insensitive** in this range | Note only |

**Main finding.** Two root causes now explain the network-comfort trade-off of Stage 4C.
1. The planner's per-home AC expectation is deliberately low. Correcting it in aggregate (R2) lets the coordinated planner see shared limits.
2. The accepted objective prices use of the comfort band at only about ₹1 per kWh-block. Once the planner sees a constraint, it borrows band freely. Even persistence-based control leaves **about 10 % of AC zone-days 1 K warm all day** (R1: 108 of 1 038 zone-days above 8 K·h; 24 K·h maximum). Unmanaged operation uses no band at all.

Keeping per-home flexibility conservative (ACDC) removes most of the band increase, and most of the network benefit with it. The **band caps** are the first mechanism in this project that improved **both** comfort and network outcomes, though only in one scenario and without being strictly hard.

**Deployment status.** Not ready. None of the experimental changes should enter production without the follow-up tests in §9.

## 2. Data integrity (Workstream 1)

| Issue | Type | Treatment | Test (`tests/test_asof.py`) |
|---|---|---|---|
| **L1** forward fill: 2.99 % of meter-days are imputed from a later day (≤ 14 days); 1.84 % of 7-day history meter-days (2.03 % in the test period) come from the issue day or later | **Future-data leakage** | As-of history keeps the dead reading itself for exactly those meter-days; every other meter-day is identical to the accepted layer | exhaustive source-index check (366 × 84); exhaustive per-home history check (366 days × 408 homes × 7); perturb-the-future test with a **negative control** (the accepted path *does* change) |
| **L2** start-of-year copy path uses a later day | Future-data leakage (latent: days 0–13) | History returns MISSING | test asserts the accepted path exists and the as-of path never reaches the issue day |
| **L3** copy-home replay: 324 of 408 homes (79 %), 80 % of base energy, are a real meter replayed 1–7 days earlier | **Contamination, not future data** | Home-level claims use original meters only (grouped validation); copies are never training series; a copy's forecast uses a model whose cut-off ≤ its own timeline day | replay share measured; home-model perturbation test (test 6); grouped-fold partition test |
| **L4** enrolment (AC/pump ownership) is decided on the full-year mean | Static-attribute leakage | The accepted enrolment is kept for every arm, so inputs stay identical to Stage 4B. A pre-test-period rule (data before 1 Jun) enrols 32 AC meters instead of 36 (**8 of 84 classified differently**) and 44 pump meters instead of 38 (**12 differ**). L4 is material, and it is recorded for a decision | as-of rule invariant to post-cut-off data; negative control shows the accepted rule is not |

**Default path preserved.**
- With the flag OFF, an accepted Stage 4B unit is reproduced bit for bit (`test_default_path_reproduces_accepted_stage4b_unit`).
- With the flag ON, realised inputs are unchanged (base, PV, every device's use, EV sessions, price, temperature) on three dates and every DT. Only forecast fields change.

**Correction made before any experiment run (disclosed).** The first as-of rule used unlimited backward-only imputation. Its forecasts showed about double the head-load error (23 vs 11 kW). The cause: it also re-imputed long dead stretches with stale data, which disagreed with the realised layer (which keeps the dead reading). It was replaced by the minimal rule above (commit `afc9c41`) after the code and manifest were frozen, but **before any experiment unit ran**. One smoke-test unit was discarded with all caches.

## 3. Home-specific AC forecasting (Workstream 2)

**Setup.**
- Grouped validation: **36 original AC meters**, 6 folds by meter, monthly rolling cut-offs.
- Test period Jun–Dec, live meter-days only: 6 230 meter-days, 6 144 usable, 86 with insufficient history, 1 197 hot.
- No copies anywhere in training or scoring.

**Per-meter accuracy:**

| Forecast | Daily bias (kWh), all / hot | Block MAE (kW), all / hot | Per-meter bias p10…p90 (kWh) | Over-forecast (kWh per meter-day) |
|---|---|---|---|---|
| A: 30th percentile (accepted) | −1.79 / −3.60 | **0.123 / 0.214** | −3.67 … −0.49 | 0.58 |
| A: median, 7 days | −0.69 / −1.80 | 0.123 / 0.200 | −1.49 … −0.20 | 1.13 |
| A: mean, 7 days | +0.06 / −0.89 | 0.147 / 0.230 | −0.09 … +0.22 | 1.79 |
| B: Stage 4C DT ratio × A | −0.14 / −0.39 | 0.165 / 0.293 | −1.55 … +1.66 | 1.91 |
| **C: home-specific two-part** | **+0.15 / −0.09** | 0.157 / 0.253 | **−0.33 … +0.42** | 1.96 |

P(use) calibration: Brier 0.097 against 0.243 for climatology. The deciles track the diagonal (`ac_forecast_evaluation.json`).

**DT aggregate** (sum over controllable AC homes, test period, kWh/day; reference feeder):

| DT | Accepted q30, all homes: bias / MAE | B (Stage 4C) all / originals MAE | Home-specific all / originals MAE |
|---|---|---|---|
| DT-01 (397.6 kWh/day) | −142.6 / 143.7 | 35.4 / **18.0** | 75.8 / **18.1** |
| DT-02 (209.8) | −103.8 / 104.9 | 36.3 / 14.2 | 57.0 / 14.2 |
| DT-03 (121.4) | −50.1 / 50.1 | 19.0 / 8.1 | 31.7 / 8.2 |

**Interpretation.**
- On original homes, the two aggregate methods are equally accurate.
- With copies included, the DT-level ratio looks twice as good because it learns the copy-replay pattern (L3), which a real feeder does not have.
- The home-specific model cannot use replay: it uses the issue day's weather while a copy replays an earlier day.
- This is the clearest demonstration in the project that copy contamination inflates DT-level forecast skill.

## 4. Experimental design actually run

- **Scenarios:** s4b_head_tight (head binds, flexibility can suffice), s4b_head_insufficient (insufficient flexibility), s4b_local_binding (DT-01 and DT-02 over their ratings).
- **Days:** every Stage 4B day in the test period: 6 stress plus 15 Aug and 15 Nov per family.
- **Arms:** 13. 118 units in total, all with the as-of layer ON and inputs checked against Stage 4B per DT per day.
- **Amendment v2 (before the long runs; recorded in the manifest).** The smoke test measured coordinated local_binding at about 450 s per scenario-day; the v1 set projected to about 25 CPU-h. The change:
  - G1/G2 coordinated-only on head_tight;
  - caps on head_tight;
  - lexicographic fallback on the two head scenarios;
  - home-specific weather arms dropped.
- **Compute used:** about 6.7 h wall time on 2 cores for the runs, plus about 0.5 h for preparation (about 14 CPU-h).

## 5. Scenario results (stress days; realised loads; independent evaluator)

Columns:
- kWh = total overload energy across all limits;
- h = hours above;
- worst = worst violation as % of its own limit;
- EV = readiness;
- band = AC band use per controlled zone-day (K·h above the household's setting, within the 1 K band): mean / p95 / max.

No arm breached the 1 K band (asserted per zone-block: 0 breaches).

### 5.1 s4b_head_tight (head 265.2 kW)

| Arm (coordinated unless noted) | kWh | h | worst | EV | band mean / p95 / max | ₹/day | vs R1: days better/worse |
|---|---|---|---|---|---|---|---|
| unmanaged | 569.7 | 23.25 | 20.2 % | 100 % | 0 | 29 905 | |
| static guarded | 66.4 | 10.25 | 7.9 % | 100 % | 0 | 28 935 | |
| R0 accepted Stage 4B persistence | 77.4 | 9.25 | 9.5 % | 100 % | n/r | 28 973 | |
| **R1** persistence (as-of) | 79.4 | 8.75 | 9.0 % | 100 % | 2.26 / 13.0 / 24.0 | 28 994 | — |
| R2 Stage 4C regression (as-of) | **44.5** | 7.00 | 7.7 % | 100 % | **6.03** / 23.4 / 24.0 | 29 097 | 6 / 0 |
| R5 ACDC | 66.6 | 9.50 | 7.7 % | 100 % | 2.43 / 13.7 / 24.0 | 28 979 | 4 / 2 |
| R6 ACDC + safety net | 64.5 | 8.50 | 7.3 % | 100 % | 2.48 / 14.3 / 24.0 | 28 984 | 4 / 2 |
| G1 hard per-household guard | 67.8 | 9.50 | 7.5 % | 100 % | 2.47 / 14.1 / 24.0 | 28 983 | 4 / 2 |
| G2 service-first objective | 67.4 | 9.50 | 7.5 % | 100 % | 2.44 / 13.9 / 24.0 | 28 984 | 4 / 2 |
| **C2** R6 + 2 K·h cap | **60.2** | 8.25 | **6.9 %** | 100 % | **0.72 / 2.76 / 9.35** | 28 961 | 5 / 1 |
| C4 R6 + 4 K·h cap | 61.4 | 7.75 | 7.3 % | 100 % | 1.08 / 4.32 / 8.73 | 28 969 | 5 / 1 |
| C8 R6 + 8 K·h cap | 62.7 | 8.50 | 7.5 % | 100 % | 1.47 / 8.06 / 11.35 | 28 975 | 4 / 2 |
| L8 R2 + lexicographic | 41.5 | 7.50 | 7.2 % | 100 % | 6.81 / 23.9 / 24.0 | 29 088 | 5 / 1 |
| W05R2 / W20R2 (σ 0.5 / 2.0 °C) | 44.3 / 43.9 | 7.75 / 7.25 | 7.6 / 8.4 % | 100 % | 6.10 / 6.15 | | 6 / 0 |
| **O6** R6 + 10 % non-ack + 5 % EV overrides | 86.8 | 9.25 | 8.1 % | **93.4 %** (40.1 kWh short) | 2.52 | 29 026 | 1 / 5 |

n/r = not recorded in Stage 4B.

**Coordinated − independent, same arm:** R1 +0.5, R2 −24.4, R5 −5.2, R6 −5.6 kWh. Coordination's value still scales with how well the planner foresees the constraint.

**Band rule** (+10 % vs R1, same mode):

| Arm | Result |
|---|---|
| R5 | pass (+7.8 %) |
| R6 | narrowly fails (+10.1 %) |
| G1 | pass |
| G2 | pass |
| C2 / C4 / C8 | pass (well under) |
| R2 | fail (2.7×) |
| L8 | fail |
| W | fail |

**Zero-baseline zone-days** (R1 uses no band): 504 of 1 038. On those, R2 averages 2.43 K·h, R5 0.33, R6 0.27 and C2 0.10.

**Cap compliance** (zone-days above the cap):

| Arm | Share above its cap |
|---|---|
| C2 | 13.8 % above 2 K·h |
| C4 | 10.1 % above 4 K·h |
| C8 | 5.4 % above 8 K·h |
| R6 (no cap) | 25.2 % above 2 K·h; 11.1 % above 8 K·h |

### 5.2 s4b_head_insufficient (head 224.4 kW; flexibility cannot meet it)

| Arm (coordinated) | kWh | h | worst | band mean | Relaxed re-plans |
|---|---|---|---|---|---|
| static guarded | 1 449 | 52.00 | 27.6 % | — | |
| R1 | 1 415 | 52.25 | 27.0 % | 3.73 | 29 |
| R2 | **1 347** | 54.50 | 27.8 % | 7.00 | 144 |
| R5 | 1 409 | 53.00 | **30.4 %** | 6.03 | 101 |
| R6 | 1 403 | 53.00 | 29.9 % | 6.19 | 101 |
| L8 (lexicographic on R2) | 1 367 | 55.75 | 26.9 % | 7.90 | 144 |

With insufficient flexibility, ACDC does **not** hold band use (6.03 vs 3.73; fails the rule). Its worst violation also rises by 3.4 points against R1, so the worst overload grows here.

The safety net could not grant 12.8 kWh of EV forcing because of head headroom. **EVs still finished, at 100 %.**

On ordinary days, R5 and R6 coordinated show slightly more overload than R1 (+4.4 kWh, worst +1.8 to +2.9 points).

### 5.3 s4b_local_binding (DT-01 and DT-02 over their ratings)

| Arm (coordinated) | kWh | h | worst | EV | band mean |
|---|---|---|---|---|---|
| R1 | 248.0 | 20.00 | 19.5 % (DT-02) | 100 % | 3.22 |
| R2 | 226.2 | 20.00 | 18.4 % | 99.8 % (0.58 kWh short) | 5.59 |
| R5 | 230.0 | 23.50 | 16.5 % | 99.8 % (0.58) | 3.42 |
| R6 | 226.5 | 22.25 | 17.1 % | 99.8 % (0.36; **7.5 kWh of forcing blocked by DT headroom**) | 3.30 |

**Stress transfer.** No constraint became newly violated in any arm or scenario. On local_binding, every forecast arm lowers DT-01/DT-02 overload energy (−18 to −20 kWh on DT-01) and the worst overload (−4 to −10 kW). It **spreads** the residual over more hours: DT-01 +1.75 to +3.0 h, DT-02 +0.5 h. The evaluator flags these as "worse"; they are the same already-violated transformers, not a transfer elsewhere. The head and branches are unaffected.

**Solver.**
- Statuses were only optimal or relaxed, with no failure in 118 units.
- Coordinated solve time per day: R1 69 s; R2 135 s; ACDC 73–111 s; lexicographic 175–199 s.
- G1/G2 took 67–69 s, but there were no conflicts in head_tight, so the gating solve was cheap.

## 6. Household service (Workstream 3): what the guards did

- **AC band breaches: 0** in every arm. Physics enforces the agreed band.
- **EV.** Where network headroom existed, the safety net turned every forecast-driven shortfall into on-time charging: 50–83 kWh of forced charging per arm over 6 days. Where headroom did not exist, it did **not** force charging, as approval condition 7 requires.
  - The blocked energy is logged: 0.03 kWh in head_tight, 12.8 kWh in head_insufficient, 7.3–7.5 kWh in local_binding.
  - Remaining shortfalls (local_binding, 0.23–0.36 kWh, one session) are **network-infeasible service** and are reported as such.
- **Planner guards (G1, G2).** Implemented and tested, network-gated, with infeasibility explained as physical vs network-forced. In head_tight, network-forced service was 0 and the service minimum was always attainable, so both behaved like R5. **Constraint vs objective:**
  - G1 bounds each household's service slack at its network-gated minimum, a **constraint change** with objective coefficients unchanged.
  - G2 reorders priorities (network ≫ total service ≫ cost), an **objective/procedure change**.
- **Overrides and non-acknowledgement** (O6) reveal a gap no planner guard can close. A deferred EV whose charger then stops acknowledging falls back to the household's normal profile, which does not make up the energy. **The safety net cannot command it.** 6.6 % of sessions were short. Any field trial needs a charger-side fail-safe.

## 7. Failed tests and unmet acceptance criteria

- **Automated tests: none failing.** 196 tests pass at the time of the final commit:
  - the 165 tests from before Stage 4D;
  - 12 as-of, 15 guard and override, and 4 Stage 4D forecast tests.
- **Acceptance criteria (manifest) not met:**
  1. **EV readiness 100 %** is not met in local_binding (R2, R5, R6: one session, 0.23–0.58 kWh) or in O6 (93.4 %). The R6 local_binding shortfall is network-blocked and reported, which satisfies "except sessions reported as network-infeasible". The R2/R5 shortfalls and O6 are not.
  2. **Band rule (+10 %)** fails for R2, L8 and W everywhere, for R5 and R6 in head_insufficient (stress and ordinary), and marginally for R6 in head_tight (+10.1 %).
  3. **Caps are not hard** (§5.1 cap compliance).
  4. **"Improvement only if service criteria hold and overload below R1":**
     - met for R5 and C2/C4/C8 in head_tight, and R5/R6 in local_binding on band (but not EV);
     - **not met** in head_insufficient for any ACDC arm.
- **Not tested in the reduced set:** G1/G2 and the caps on head_insufficient or local_binding; branch-limit and low-enrolment scenarios; LightGBM; detection metrics on the as-of layer.

## 8. Limitations

- **Simulated feeder:** synthetic topology, active-power only, lossless, pf 0.8; no voltage, thermal or protection modelling.
- **Small samples:** 6 stress plus 2 ordinary days per family; no significance claims.
- **Copy-home replay (L3)** remains in every DT-level forecast result and makes it optimistic. Home-level claims rest on 36 original meters only.
- **Weather forecast** is synthetic (W1). Its sensitivity is low here because the ridge models lean on lag features.
- **EV sessions are simulated.** The non-acknowledgement model resamples each device's acknowledgement daily, which is harsher than a persistent outage.
- **The band metric is modelled** thermal state, not occupant feedback. The 2/4/8 K·h caps and the +10 % rule are experimental.
- **Process disclosures:**
  - The manifest was amended once, before the long runs (v1 sha `238a6aa…`, v2 `5d77a35…`).
  - The as-of rule was corrected after the freeze but before any run.

## 9. Proposed next steps (for decision)

1. **Band caps.** Test C2/C4/C8 on head_insufficient and local_binding before choosing a value. Consider making repayment unconditional within headroom; a hard cap needs pre-emptive repayment.
2. **Objective review** (needs approval): price band use above ₹1 per kWh-block, or cap it in the planner. This is the second root cause.
3. **Charger-side fail-safe** for non-acknowledgement after deferral (design, then test with O6).
4. **G1/G2** on local_binding, where service and network actually conflict.
5. **Production decision on the as-of layer** (flag), the AC forecast design and the fallback: none changed.

## 10. Changed modules and commits

| Commit | Content |
|---|---|
| `353e1e3` | audit and plan (preserved), approval record, Stage 4C addendum, README/docstring corrections |
| `b01254f` | `suryasetu/asof.py`, `RealDT.asof` flag (OFF), `tests/test_asof.py` |
| `6c527bf` | `suryasetu/forecast4d.py`, `suryasetu/service_guard.py`, feeder override/ack/guard options (default OFF), `tools/stage4d.py`, tests, manifest v1 |
| `59293be` | manifest amendment v2 (before runs) |
| `afc9c41` | as-of rule correction (before runs) |
| final | results, this report; tag `stage4d-for-review` |

**Unchanged:**
- production planner, objective and `l1` fallback;
- accepted Stage 2–4B results and Stage 4C results;
- the handbook;
- Git history and tags.

Caches (`results/stage4d_cache/`) are git-ignored and hold derived household-level data. Only aggregate results are committed. No OpenDSS, packages, external APIs, frontend or hardware work.
