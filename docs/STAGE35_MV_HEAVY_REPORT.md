# Stage 3.5 — Heavy-day M&V investigation

**Status:** complete, awaiting review. **No change has been made to the M&V method used for reporting.** The accepted Stage 1 method (`suryasetu/mv_design.py`) is byte-identical to tag `stage1-mv-accepted`, and a test enforces this. Stage 4A has not been started.

**Labels.** Every number here is **SIMULATED**. The inputs are REAL CEEW 2020 meters and REAL NASA POWER 2020 weather, combined with MODELLED devices and transformer. "Truth" means the simulated no-control counterfactual, which a real DISCOM never observes.

**Commits:**

| Commit | Contents |
|---|---|
| `ca3f3a6` | Investigation code, **pre-registered pass criteria**, tests. Committed before any held-out result existed. |
| `d2a1d96` | Results (`results/mv_heavy_investigation.json`), produced by `ca3f3a6` with a clean working tree |
| this report | hash given in the review message |

---

## 1. Answer first

1. **The heavy-day bias comes from how heavy days are chosen.** The Stage 1 baseline uses only weather and calendar. Days picked because their load came out high (the "realised extreme" days) carry about +7.5 kW of load that weather does not explain, so the baseline under-predicts them and under-credits the effect by about 10 kW. On days chosen in advance from a weather forecast, the same method is close to unbiased.

2. **What this means for each way of choosing event days:**

   | How event days are chosen | Stage 1 campaign bias | Covered by Stage 1's 90% interval |
   |---|---|---|
   | Random | +0.9 kW | 89% of campaigns |
   | Day-ahead weather forecast (mean event-day loading 88%) | +1.4 kW | 96% |
   | Intraday trigger on 16:00–18:00 load | −3.2 kW | 50% |
   | Oracle (realised peak) | −9.7 kW | 0% |

   **Stage 1 stays valid when events are committed the day before from a forecast.** It fails when the decision depends on load already observed that day.

3. **No transformer-level baseline passed the pre-registered criteria.** Six candidates were tuned on development weeks and tested on held-out weeks. Same-day pre-event adjustment removes the placebo bias (extreme days: +0.1 kW, 93% coverage). But on managed days the strategies' own pre-event load shifts leak into the adjustment and **over-credit by +3.1 to +3.6 kW**, and by up to +9 kW at 30% EVs. A method that over-pays the aggregator by an amount the aggregator controls is not acceptable for settlement.

4. **The household randomised holdout (Stage 1 design b, unchanged) was unbiased on held-out heavy days:**
   - managed high days: −0.1 kW, 87% coverage;
   - managed extreme days: +0.5 kW, 93% coverage;
   - placebo: bias of 0.8 kW or less.

   This works because the control homes experience the same day. It was not one of the candidates in the pre-registered verdict, so this comparison against the same thresholds was made after the fact. It requires household interval meters and withholding control from part of the fleet on every event.

5. **Verdict:** the current data **cannot support reliable heavy-day measurement with a transformer-level baseline** when event days depend on same-day load. That is reported as it stands, not forced into a pass.

**Options for review are in section 9. None has been applied.**

## 2. Design (fixed in `ca3f3a6` before held-out results)

- **Loading condition** is the realised unmanaged daily peak loading (simulation truth): ordinary below 80%, high 80–90%, extreme 90% or above.
- **Ex-ante condition** comes from a weather-only Stage 1 prediction of the daily peak, using the same stratum sizes. It agrees with the realised condition on only **39% of extreme days and 46% of high days**: weather explains little of which days end up extreme.
- **Split by ISO week:**

  | | Ordinary | High | Extreme |
  |---|---|---|---|
  | Development (even weeks) | 130 | 35 | 17 |
  | Held-out (odd weeks) | 140 | 30 | 14 |

  Every tuning choice used development days only. Two of the six Stage 3 heavy days fall in held-out weeks; all six are realised extreme.
- **Placebo tests:** on uncontrolled days the true effect is 0, so each estimate is pure error. Leave-one-out; a day and its neighbours never set their own interval.
- **Managed tests:** tariff (diverse), static (guarded) and SuryaSetu were run on all 96 high and extreme days of the original scenario (288 runs). Each method sees the controlled day, so pre-event control actions contaminate same-day information. Strategy schedules and the optimiser objective were not changed.
- **Event-selection campaigns:** 10 event days drawn from a random half of the held-out days, 100 repeats per rule. Event days are excluded from training.
- **Household holdout:** 50% of eligible homes treated, difference-in-differences with 14 pre-event days, cluster bootstrap by real meter. Applied on every held-out day as a placebo, and on 44 managed held-out heavy days (SuryaSetu).
- **Robustness:** `density_high`, `ev_high` and `diversity_resample`, using the same selected settings without re-tuning. These use placebo tests plus the Stage 3 sweep's managed days.
- **Pre-registered pass criteria** (held-out days, original scenario, both high and extreme conditions):

  | Criterion | Requirement |
  |---|---|
  | C1 | \|bias\| ≤ 2 kW on placebo days |
  | C2 | placebo coverage of the nominal 90% interval ≥ 80% |
  | C3 | \|bias\| ≤ 2 kW on managed days, for every strategy |
  | C4 | managed coverage ≥ 80% |
  | C5 | C1 holds on extreme days in at least 2 of the 3 robustness scenarios |

**Candidate baselines** (`suryasetu/mv_heavy.py`):

| Candidate | Description | Selected on development days |
|---|---|---|
| Stage 1 | accepted per-block ridge, [1, Tmax, Tmin, weekend], ±28 days | (fixed) |
| Extended weather | standardised ridge on Tmax, Tmin, evening temperature, previous-day Tmax, daily irradiance, weekend | (best of λ 0.3/3/30) |
| Similar day | mean of the k most weather-similar same-type days | (k from 3/5/10) |
| Stage 1 + lag | adds ρ^lag × residual of the most recent non-event day (up to 3 days back) | ρ = 0.7 |
| Stage 1 + same-day adjustment | additive shift by the mean residual in a pre-event window, optionally capped at ±20% | 14:00–18:00, capped |
| Combined | best base + lag + adjustment | extended weather + lag 0.7 + 07:00–10:00 adjustment, capped |

## 3. Residual structure (unmanaged year, Stage 1 baseline)

| Statistic | Value |
|---|---|
| Mean evening residual: ordinary / high / extreme | −3.0 / +1.5 / **+7.5 kW** |
| Correlation of today's evening residual with yesterday's | 0.72 |
| Correlation with same-day 16:00–18:00 residual | 0.73 |
| Correlation with same-day 07:00–10:00 residual | 0.48 |

Extreme days are, by construction, days with large positive unexplained load. That load is partly visible the same afternoon and the day before, which is why the same-day and lag corrections help on placebo days.

Caution on the lag figure: 32% of meter-days are dead and are replaced by the meter's nearest earlier live day. That copying creates some of the day-to-day correlation artificially, so the benefit of the lag correction is probably overstated.

## 4. Held-out placebo results by loading condition

Each cell reads: bias [95% CI] / MAE / coverage of the 90% interval / mean interval width (all kW). Stage 1 interval method.

**By realised condition:**

| Method | Ordinary (n=140) | High (n=30) | Extreme (n=14) |
|---|---|---|---|
| Stage 1 (accepted) | +2.5 [+1.3, +3.7] / 5.8 / 93% / 28 | −1.0 [−3.9, +2.0] / 6.5 / 80% / 27 | **−10.2 [−13.6, −6.3]** / 11.4 / 64% / 27 |
| Extended weather | +2.4 [+1.3, +3.4] / 5.0 / 94% / 24 | −1.3 [−3.7, +1.3] / 5.9 / 87% / 24 | −10.7 [−14.0, −6.7] / 12.0 / 57% / 23 |
| Similar day | +1.2 [−0.0, +2.4] / 5.2 / 93% / 26 | −0.4 [−3.4, +2.6] / 6.7 / 87% / 26 | −12.6 [−16.5, −8.4] / 13.2 / 57% / 26 |
| Stage 1 + lag | +1.0 [+0.1, +1.9] / 3.9 / 90% / 17 | −0.4 [−2.8, +2.0] / 5.6 / 87% / 17 | −4.2 [−8.5, −0.1] / 6.8 / 71% / 17 |
| Stage 1 + same-day adj. | +1.2 [+0.2, +2.2] / 4.3 / 92% / 20 | −0.1 [−2.5, +2.3] / 5.7 / 87% / 20 | +0.1 [−2.9, +2.8] / 4.9 / 93% / 20 |
| Combined | +0.1 [−0.7, +1.0] / 3.6 / 91% / 17 | +0.2 [−1.8, +2.2] / 4.4 / 80% / 17 | −1.1 [−3.9, +1.5] / 4.5 / 79% / 17 |

**By ex-ante condition** (what an operator can know in advance):

| Method | Ordinary | High | Extreme |
|---|---|---|---|
| Stage 1 (accepted) | +1.8 [+0.5, +3.0] / 6.0 / 90% / 27 | −3.6 [−6.9, −0.4] / 8.3 / 77% / 27 | +2.5 [−0.8, +5.9] / 5.2 / 92% / 27 |
| Extended weather | +1.8 / 5.1 / 93% / 24 | −4.1 / 7.8 / 77% / 23 | +1.2 / 6.6 / 85% / 24 |
| Similar day | +0.2 / 5.0 / 94% / 26 | −2.2 / 10.7 / 65% / 26 | +1.0 / 5.6 / 100% / 26 |
| Stage 1 + lag | +0.6 / 3.9 / 90% / 17 | −1.4 / 6.2 / 81% / 17 | +2.0 / 5.5 / 85% / 17 |
| Stage 1 + same-day adj. | +0.6 / 4.0 / 94% / 20 | +1.1 / 6.1 / 87% / 20 | +3.0 / 6.9 / 69% / 20 |
| Combined | −0.0 / 3.4 / 92% / 17 | +0.2 / 4.7 / 84% / 17 | +0.4 / 5.3 / 62% / 17 |

Conditional intervals, which draw placebo errors from the same ex-ante stratum, change coverage by a few points but do not remove bias. Full tables are in the JSON under `conditional_interval`.

Stage 1 also **over-credits ordinary days by +2.5 kW**. That is the mirror image of the extreme-day under-credit; across a random sample of days the two roughly cancel, which is why the Stage 1 validation passed.

## 5. Managed held-out heavy days (contamination test)

Each cell reads: estimate − truth, bias [95% CI] / MAE / coverage / width (kW). The mean true window effect is 15.7–18.2 kW on these days.

For methods that use no same-day load (Stage 1, extended weather, similar day, lag), the managed error equals the placebo error exactly. The estimate is baseline − metered and the truth is counterfactual − metered, so the difference is baseline − counterfactual for every strategy. Their high and extreme rows are the placebo rows above, which is how Stage 1 fails C3 on extreme days at −10.2 kW. The methods that use same-day load:

| Method | Strategy | High | Extreme |
|---|---|---|---|
| Stage 1 + same-day adj. | tariff (diverse) | +3.6 [+1.3, +6.0] / 6.0 / 87% / 20 | +3.4 [+0.3, +6.2] / 5.8 / 93% / 20 |
| | static (guarded) | +3.4 [+1.1, +5.8] / 6.0 / 87% / 20 | +3.2 [+0.1, +6.1] / 5.8 / 100% / 20 |
| | SuryaSetu | +3.3 [+0.9, +5.7] / 6.0 / 87% / 20 | +3.1 [−0.0, +6.0] / 5.7 / 93% / 20 |
| Combined | tariff (diverse) | −1.7 [−3.7, +0.4] / 4.6 / 87% / 17 | −3.1 [−5.8, −0.5] / 5.0 / 86% / 17 |
| | static (guarded) | −1.7 [−3.7, +0.4] / 4.6 / 87% / 17 | −3.1 [−5.8, −0.5] / 5.0 / 86% / 17 |
| | SuryaSetu | +2.9 [+1.0, +4.9] / 5.0 / 83% / 17 | +1.4 [−1.5, +4.0] / 4.8 / 86% / 17 |

**Where the contamination comes from:**
- All three strategies move pump load into 14:00–16:00 (solar pre-runs). The afternoon adjustment reads that extra load as a "hotter day" and raises the baseline.
- SuryaSetu also reshapes the early morning, which moves the combined method's 07:00–10:00 adjustment in the opposite direction from the other strategies.
- The size and sign of the error depend on the strategy. A settlement method should not have that property.

## 6. How event days are chosen (placebo campaigns, held-out days)

Each cell reads: campaign bias (kW) / share of campaigns whose Stage 1 spacing-matched 90% interval contains the truth / mean peak loading of the selected days.

| Method | Random | Day-ahead forecast | Intraday trigger (16:00–18:00 load) | Oracle (realised peak) |
|---|---|---|---|---|
| Stage 1 (accepted) | +0.9 / 89% / 59% | **+1.4 / 96% / 88%** | −3.2 / 50% / 88% | −9.7 / 0% / 92% |
| Extended weather | +0.4 / 79% / 60% | +0.3 / 86% / 88% | −3.5 / 48% / 89% | −9.9 / 1% / 92% |
| Similar day | −0.5 / 86% / 61% | +0.3 / 97% / 88% | −5.3 / 38% / 89% | −11.3 / 1% / 92% |
| Stage 1 + lag | +0.3 / 82% / 60% | +2.2 / 64% / 88% | −2.5 / 52% / 89% | −5.9 / 6% / 92% |
| Stage 1 + same-day adj. | +0.9 / 91% / 59% | +3.0 / 65% / 88% | +4.2 / 50% / 89% | −1.2 / 86% / 92% |
| Combined | −0.0 / 94% / 60% | +1.5 / 66% / 88% | −0.2 / 75% / 89% | −2.4 / 49% / 92% |

- **Day-ahead forecast selection still reaches heavy days:** the selected days average 88% loading, against 92% for the oracle. Stage 1 keeps 96% coverage under it.
- **Intraday triggers are a problem for every method:** baseline-only methods are biased low; same-day adjusted methods are biased high, because the trigger picks days whose afternoon is unusually high.
- **Lag and adjustment methods lose coverage under forecast selection** (64–66%). Their intervals come from all placebo days and are too narrow for clustered heatwave campaigns, in which the previous day is often also an event day.

## 7. Household randomised holdout (Stage 1 design b, unchanged)

Each cell reads: bias [95% CI] / MAE / coverage / width (kW).

| Test (held-out days) | Ordinary | High | Extreme |
|---|---|---|---|
| Placebo (all held-out days) | +0.3 [−0.2, +0.6] / 1.8 / 86% / 7 | +0.8 [−0.5, +2.0] / 2.9 / 83% / 11 | −0.2 [−1.5, +1.0] / 2.0 / 93% / 12 |
| Managed, SuryaSetu, 50% treated | – | −0.1 [−1.2, +1.0] / 2.4 / 87% / 12 (truth 8.2) | +0.5 [−1.6, +2.4] / 3.5 / 93% / 14 (truth 7.9) |

It meets the C1–C4 thresholds on heavy days.

**Caveats:**
- **Narrow test:** it was evaluated after the fact against those thresholds, for one strategy, in one scenario.
- **Wide single-day intervals:** 12–14 kW on an 8 kW effect, so it needs campaigns to be informative.
- **Fewer homes controlled:** half the fleet is withheld from control on every event, which halves delivered flexibility. A smaller holdout share would widen the interval.
- **Metering requirement:** household 15-minute interval meters, such as RDSS smart meters, plus the data agreements to use them.

## 8. Robustness (no re-tuning)

The table gives the placebo bias on held-out **extreme** days (kW).

| Method | `density_high` | `ev_high` | `diversity_resample` |
|---|---|---|---|
| Stage 1 (accepted) | −2.6 | −5.0 | −12.2 |
| Stage 1 + lag | −0.6 | −2.4 | −5.0 |
| Stage 1 + same-day adj. | +1.0 | −0.6 | −4.1 |
| Combined | +0.2 | −0.5 | −0.0 |

- **The size of the bias depends on how repeated meters are built**, so the original-scenario figure is not a universal constant. It is largest with resampled households (−12.2 kW) and smallest at 1.3 homes per kVA.
- **Same-day contamination grows with EV share.** On the Stage 3 sweep's managed days, the same-day adjustment over-credits by +4 to +9 kW in `ev_high`.

## 9. Options for review (none applied)

1. **Keep Stage 1 as the reporting method and narrow what it can be used for.** It is valid for random or day-ahead-forecast-selected event days. Reports must not show transformer-baseline estimates for days selected on their realised load, or triggered intraday, without stating the under-credit: about −10 kW on realised extreme days in the original scenario, and −3 to −12 kW across scenarios.
2. **Adopt an event-calling protocol:** commit events day-ahead from a weather and load forecast, with no intraday triggers, wherever a transformer baseline settles the payment.
3. **Use household randomised holdout for heavy-day settlement** where household interval meters exist. This needs a decision on the holdout share; 50% was tested and smaller shares were not.
4. **Do not use same-day pre-event adjustments for settlement.** Correcting their contamination would require the aggregator's own dispatch ledger, which is a conflict of interest.

Any of these would change the production reporting path, so each needs your approval and a separate tested change.

## 10. Tests

`pytest tests -p no:cacheprovider`: **87 passed** (77 existing + 10 new in `tests/test_mv_heavy.py`).

The new tests:

| Test | What it checks |
|---|---|
| Accepted method unchanged | `mv_design.py` SHA-256 equals tag `stage1-mv-accepted` |
| Stage 1 equivalence | the investigation's Stage 1 candidate is bit-identical to the accepted regression |
| Selection bias | synthetic test: selecting days on the outcome biases a weather baseline by more than 5 kW; random selection does not; a same-day adjustment at least halves the bias |
| Adjustment cap | the cap bounds the shift exactly |
| Lag correction | it recovers a persistent day effect |
| Noise-free data | zero placebo error for the regression baselines |
| Condition logic | thresholds, ex-ante strata sizes, week split |
| Interval pool | excludes the day and its neighbours, and uses the ex-ante stratum |
| Similar day | matches the day type (weekday or weekend) |
| Frozen design | pre-registered criteria and campaign settings |

## 11. Changed files

| File | Change |
|---|---|
| `suryasetu/mv_heavy.py` | **new**: candidate baselines, conditions, intervals, summaries. Research path only. |
| `tools/mv_heavy_investigation.py` | **new**: `simulate` (288 managed runs + 44 holdout runs, cached) and `analyse` |
| `tests/test_mv_heavy.py` | **new**: 10 tests |
| `results/mv_heavy_investigation.json` | **new**: all results, with commit hash and clean-tree flag |
| `.gitignore` | adds `results/mv_heavy_cache/` (derived from CEEW meters) |
| `docs/STAGE35_MV_HEAVY_REPORT.md` | **new**: this report |

**Not changed:**
- `suryasetu/mv_design.py`;
- any reporting or production path;
- the optimiser and strategy schedules;
- all earlier results and tags.

No packages were installed. Tags added: `stage3-scenarios-accepted` (at `a744a7c`).

**Reproduce:**
```
python tools/mv_heavy_investigation.py simulate
python tools/mv_heavy_investigation.py analyse
```
`simulate` takes about 50 min on 2 cores and resumes from its cache.

## 12. Limitations

**Sample and data**
- **Small held-out sample:** 14 extreme and 30 high days, from one year and one weather series.
- **Wide bias intervals:** about ±3 kW on extreme days, so a 2 kW criterion cannot be confirmed tightly even when the estimate is close to 0.
- **Households are not independent:** 84 meters stand in for 251 homes. The robustness section shows the heavy-day bias depends on how repeats are built.
- **Dead meter-days:** 32% are filled by copying earlier days, which inflates day-to-day correlation and therefore flatters the lag correction.
- **Limited weather:** temperature and irradiance only, averaged over two cities; no humidity. Weather in the selection tests is treated as perfectly forecast, so a real day-ahead forecast would select heavy days less well.

**Test coverage**
- **Holdout tested narrowly:** managed holdout covers SuryaSetu only, with a 50% split. Clustered heatwave campaigns, where neighbouring days are also events, were tested only through the placebo campaigns.
- **Truth exists only in simulation.** None of these coverage figures can be checked in the field without a randomised pilot.

## 13. Stop point

Stage 3.5 is complete. **No change has been made to the production M&V path.** Stage 4A has not started.

Decisions for review:
1. Accept Stage 3.5 and its verdict.
2. Choose which of the options in section 9, if any, should become a separate production change.
3. Approve the start of Stage 4A.
