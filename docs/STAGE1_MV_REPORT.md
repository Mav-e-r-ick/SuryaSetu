# Stage 1 completion report: measurement and verification repair

> **Revision note (29 Nov 2026).** This report is kept unchanged as the Stage 1 record. Stage 3.5 found that the event-day method's validated coverage applies to randomly or day-ahead selected event days, not to days selected on same-day or realised load. Under the approved operating policy, transformer-level M&V is eligible only for day-ahead committed events with a recorded forecast. See `docs/MV_OPERATING_POLICY.md` and `docs/CLAIMS_REVISION_LOG.md`. The calculation described here is unchanged.

**Status:** complete, awaiting review. No later stage has started.
**Baseline commit (Stage 0):** `c47fc52`. **Stage 1 commit:** `d18aa0b`.
**Label:** all validation numbers are **SIMULATED**: real 2020 CEEW meters, with modelled EVs and PV. The true no-intervention counterfactual is known in simulation, which is what makes error and coverage measurable. No field data exists.

## 1. Files changed

| File | Change | Behaviour impact |
|---|---|---|
| `suryasetu/mv_design.py` | **New.** Aligned-interval effect definitions, event-day estimator with placebo intervals, holdout estimator (with difference-in-differences) with cluster bootstrap, dispatch ledger, legacy method kept for comparison | – |
| `suryasetu/simulate.py` | **Additive.** `RunResult` gains `cmd_kw` (commanded), `ack`, `forced` (override). `run_day(..., ack=None)`: a device that does not acknowledge keeps household behaviour | **None when `ack=None`.** Verified bit for bit against the baseline commit on a chained demo day in all three modes (50,276 values each, identical) |
| `run_prototype.py` | `chain(..., ack=None)` passes the mask to the measured day | None by default |
| `tools/mv_validation.py` | **New.** Simulation harness (`--run`) and analysis (`--analyse`) | – |
| `tests/test_mv_design.py` | **New.** 10 regression tests with known effects | – |
| `results/mv_validation.json` | **New.** Final validation results | – |
| `results/mv_validation_v1.json` | **New.** First-version results, kept for the audit trail (see §4) | – |
| `.gitignore` | Adds `results/mv_cache/` (per-home arrays derived from CEEW meters) | – |
| `docs/STAGE1_MV_REPORT.md` | This report | – |

**Not changed:** `optimiser.py` (objective and constraints), `mv.py` (original method kept), input data, default scenario parameters, and every pre-existing results file (`git status` shows them unmodified).

## 2. The original error

`mv.verify(..., deployable_baseline=F)` estimated the peak cut as

  ΔP̂ = max_{17:00–24:00} F_t − max_{17:00–24:00} S_t,

where F is the LightGBM day-ahead **P50** forecast and S the controlled load. On the demo day (19 Jun 2020) it gave **0.98 kW** against a true **15.35 kW**. Three faults combined:

1. **Peak attenuation.** A P50 forecast approximates E[B_t]. Since max_t E[B_t] ≤ E[max_t B_t] (Jensen), its peak is systematically lower than a real day's peak. Here the forecast maximum was 14.38 kW below the real baseline maximum, which is 94% of the effect. Whole-day forecast error was only 5.6% WAPE.
2. **Unaligned comparison.** The forecast peaked at 22:15 and the real baseline at 23:15. The difference of two maxima compares different instants.
3. **No uncertainty.** No interval was reported, so a single-day number looked precise.

Validation also shows that if F is replaced by an unbiased day-specific regression baseline, the old max-to-max formula has little average bias (+0.37 kW over 400 days in S1). But its per-day MAE is 8.2 kW, it is still unaligned, and it has no interval. **The demo-day collapse was specifically the P50 forecast's peak attenuation.** The deeper problem is that one day at one transformer cannot be verified with a forecast baseline at all (see §5).

## 3. New methodology

**Aligned definitions.** With δ_t = B_t − S_t per 15-min block and event window W = 18:00–24:00:

| Metric | Definition | Estimable from meter data? |
|---|---|---|
| `window_avg_kw` | mean_{t∈W} δ_t | Yes (primary) |
| `window_energy_kwh` | Σ_{t∈W} δ_t · 0.25 | Yes (primary) |
| `peak_interval_kw` | mean_{t∈P} δ_t, where P = the 4 blocks of W with the highest **estimated** baseline, chosen ex ante and used for both estimate and truth | Yes (primary) |
| `rebound_kwh` | Σ_{t∉W} (S_t − B_t) · 0.25, signed | Yes (secondary) |
| `solar_added_kwh` | Σ_{09–17h} (S_t − B_t) · 0.25, signed | Yes (secondary) |
| `net_energy_kwh` | Σ_t δ_t · 0.25 | Yes (secondary) |
| `peak_demand_change_kw` | max_W B − max_W S (both real profiles of the same day) | **Simulation only** |
| `rebound_peak_kw`, `rebound_pos_kwh`, `solar_pos_kwh` | New-peak and gross positive-part energies | **Simulation only** |

All estimable metrics are linear in δ, so an unbiased baseline gives unbiased estimates.

**Design A: event days (transformer meter).**
- SuryaSetu dispatches on randomly chosen eligible days. On the other days the transformer runs uncontrolled.
- Baseline: a per-block regression on non-event days within ±28 days, B̂_{d,t} = x_d′β_t with x_d = [1, Tmax_d, Tmin_d, weekend_d].
- **Placebo calibration:** the same model predicts each held-out non-event day (true effect = 0), giving error samples e_j.
- Per-day 90% interval: [est_d − q₀.₉₅(e), est_d − q₀.₀₅(e)].
- Campaign mean: placebo errors are resampled with the **same calendar spacing as the real event days**, which preserves the measured error correlation (0.73 at lag 1, 0.13 at lag 7).

**Design B: household holdout (consumer meters).**
- For each event, participating homes are randomly split into treated and holdout groups.
- Reduction = N_treated × [(mean_holdout − mean_treated) on the event day − (the same on 14 pre-enrolment days)] (difference-in-differences).
- 90% interval: cluster bootstrap over the 84 **real meters**, since copies of one meter move together.

**Dispatch ledger.** Each device-block keeps three values separately, all measured against the device's own no-control run:
- **commanded:** what the controller issued;
- **acknowledged:** the command, for devices that acknowledged it;
- **delivered:** what the device actually drew, after overrides and physics.

## 4. Old versus new

**Demo day, same runs as `results/p_demo.json`:**

| Measure | Old method | New method (single event day, 90% interval) | True (simulation) |
|---|---|---|---|
| Peak cut | max F − max S = **0.98 kW** | `peak_interval_kw` **8.7** [−8.8, 24.9] | 15.35 (max-to-max); **18.96** on the same four peak blocks (22:15, 22:45, 23:00, 23:15) |
| Window average | – | **1.1** [−13.2, 14.2] kW | 12.67 |
| Window energy | – | **6.8** [−79, 85] kWh | 76.0 |
| Rebound outside window | – | 381 [186, 618] kWh (**misses**) | 95.3 |
| Net energy | – | −375 [−674, −111] kWh (**misses**) | −19.3 |

**Reading:**
- The new single-day intervals for the primary metrics **contain the truth**, but they are far too wide to certify a single day.
- 19 Jun is a 43 °C heatwave day, at the edge of the training data. The baseline model under-predicts the whole day, so the whole-day metrics (rebound, net energy) are badly wrong and their intervals miss.
- This is reported as a **failure case**, not hidden.

**First version against final version** (same simulations; `mv_validation_v1.json` against `mv_validation.json`):

| Change | Why | Effect (S1) |
|---|---|---|
| Rebound and solar metrics changed from positive-part sums to **signed** sums | Noise in any estimated baseline inflates positive-part sums, so they are not estimable without bias | Per-day coverage: rebound 61% → 92%, solar 55% → 89% |
| Campaign interval resampling changed from consecutive 7-day blocks to **spacing-matched** placebo days | Event days are a week apart; consecutive blocks over-stated the correlation | Window-average interval width 11.9 → **5.0 kW**; coverage 100% (over-wide) → **90.7%** |

These are corrections to the method's definitions and resampling scheme, made because validation exposed them. **They are not calibration to a target number.** The estimator, the model and the data are unchanged.

## 5. Validation across scenarios

52 weekly days of 2020 (same days as the annual stage); default engine settings (hourly re-plan, 4 warm-up days).

| Scenario | EV share | Simulated controlled days | Used for |
|---|---|---|---|
| S1 | 15% (default) | 52 | Event-day design |
| S2 | 0% (small effect) | 26 | Event-day design |
| S3 | 30% (large effect) | 26 | Event-day design |
| S4 | 15%, half of participating homes treated | 52 + 26 redraws | Holdout design |
| S5 | 15%, 10% of devices fail to acknowledge | 13 | Dispatch ledger |

Event-day design: 300 randomised campaigns of 20 event days each. All other days of 2020 are non-event days.

### Event-day design, campaign mean of 20 days (nominal 90% interval)

| Scenario | Metric | Mean true | Bias | MAE | WAPE | Coverage | Mean width |
|---|---|---|---|---|---|---|---|
| S1 (EV 15%) | window_avg_kw | 15.56 | +1.87 | 1.99 | 12.8% | **90.7%** | 4.99 |
| | window_energy_kwh | 93.4 | +11.2 | 11.9 | 12.8% | **90.3%** | 29.9 |
| | peak_interval_kw | 22.22 | +2.68 | 2.82 | 12.7% | **92.3%** | 6.81 |
| S2 (EV 0%) | window_avg_kw | 0.23 | +0.41 | 0.74 | n/a (true ≈ 0) | 95.7% | 4.34 |
| | peak_interval_kw | 0.72 | +0.96 | 1.20 | n/a | 96.3% | 5.19 |
| S3 (EV 30%) | window_avg_kw | 28.91 | +0.61 | 0.83 | 2.9% | 98.0% | 4.44 |
| | peak_interval_kw | 43.51 | +2.13 | 2.15 | 4.9% | 99.7% | 5.11 |

Secondary whole-day metrics, campaign coverage:

| Metric | S1 | S2 | S3 |
|---|---|---|---|
| rebound_kwh | 92.7% | **61.7%** | **62.7%** |
| solar_added_kwh | 89.3% | 82.7% | 82.7% |
| net_energy_kwh | 94.0% | **72.7%** | **75.7%** |

These metrics are **not yet reliably verifiable at transformer level** with this baseline. Its day-level bias outside the event window is seasonal (net-energy bias about ±22 kWh/day). S2 and S3 draw 20 of only 26 candidate days, so their campaigns overlap heavily and share the same biased days.

### Event-day design, single day (nominal 90% prediction interval)

| Scenario | Metric | Bias | MAE | Coverage | Mean width | Mean true |
|---|---|---|---|---|---|---|
| S1 | window_avg_kw | +1.87 | 5.90 | 87.3% | **27.2** | 15.56 |
| S1 | peak_interval_kw | +2.68 | 7.97 | 92.3% | 34.4 | 22.22 |
| S2 | window_avg_kw | +0.41 | 5.03 | 91.8% | 26.7 | 0.23 |
| S3 | window_avg_kw | +0.61 | 5.17 | 89.4% | 27.4 | 28.91 |

**A single day at a single transformer cannot be verified with a meter-only baseline.** The 90% interval (about 27 kW wide) is wider than the effect itself (about 16 kW).

By loading condition (S1, window average, single day):

| Daily peak loading | Days | Coverage | Bias |
|---|---|---|---|
| < 60% | 3,358 | 86.6% | +4.2 kW |
| 60–80% | 1,042 | 90.0% | +1.8 kW |
| ≥ 80% | 1,600 | 87.1% | −2.9 kW |

S2 at ≥ 80% loading: 74.9% coverage, bias −6.5 kW. The pooled placebo intervals do not adapt to load level. Hot, heavy days are under-covered.

### Holdout design, per event day (S4, 75 days with a 14-day pre-period; nominal 90%)

| Variant | Metric | Mean true | Bias | MAE | WAPE | Coverage | Mean width |
|---|---|---|---|---|---|---|---|
| **With pre-period (DiD)** | window_avg_kw | 8.22 | −0.28 | 1.87 | 22.8% | **97.3%** | 10.6 |
| | peak_interval_kw | 11.07 | +2.09 | 3.42 | 30.9% | **96.0%** | 15.8 |
| | rebound_kwh | 50.5 | +5.2 | 30.2 | 59.9% | 89.3% | 113.7 |
| | solar_added_kwh | 21.1 | +3.6 | 16.7 | 79.3% | 88.0% | 65.3 |
| | net_energy_kwh | −1.1 | −6.8 | 38.0 | – | 86.7% | 134.7 |
| Without pre-period | window_avg_kw | 8.22 | −0.98 | 4.13 | 50.3% | **81.3%** | 14.3 |

With a pre-enrolment period, the holdout design comes much closer to **per-day** verification: window average ±5 kW, unbiased. Without the pre-period it is not acceptable (81% coverage).

### Dispatch ledger (S5, 13 days, 10% acknowledgement failure, window means)

| Commanded | Acknowledged | Delivered | Delivered / commanded | True transformer effect |
|---|---|---|---|---|
| 16.20 kW | 14.97 kW | 14.33 kW | **88.5%** | 14.33 kW |

On average 234 of 260 devices acknowledged. Delivered device response equals the transformer-level true effect exactly, which is a consistency check: uncontrolled loads are identical in both runs. A schedule is never counted as delivered.

## 6. Interval calibration and width (summary)

| Estimator | Primary metrics coverage (nominal 90%) | Width relative to effect |
|---|---|---|
| Event-day, campaign of 20 days | **90.3–99.7%** across S1–S3 | about 0.3× (S1: 5.0 kW for a 15.6 kW effect) |
| Event-day, single day | 87–96% | about 1.7× (too wide to certify a day) |
| Holdout with DiD, single day | 96–97% | about 1.3× (10.6 kW for 8.2 kW) |
| Secondary whole-day metrics, event-day | 62–94% | – |

Widths are reported next to coverage throughout, so wide intervals can't pass for good calibration. The S1 campaign widths are narrow and still reach the 90% target.

## 7. Tests

- `pytest`: **38 passed** (the original 28 plus 10 new).
- **What the new tests check, all with effects known by construction:**
  - exact aligned metrics;
  - shared ex-ante peak blocks;
  - the legacy max-to-max formula biased by more than 5 kW against a smooth forecast while the new definition is exact;
  - event-day estimator unbiased, with ≥ 85% per-day and ≥ 80% campaign coverage at 3 kW and 15 kW effects and a bounded width;
  - placebo errors centred;
  - holdout coverage ≥ 80%, with and without DiD;
  - the ledger separating commanded, acknowledged and delivered;
  - `ack=None` identical to all-acknowledged, and no acknowledgement equal to no intervention while commands are still recorded.
- Simulator regression: bit-for-bit identical to the baseline commit with `ack=None`.

## 8. Remaining limitations

1. **Simulation only.** Validity rests on the simulated world: synthetic aggregation, modelled EVs, a 2020 lockdown year. Real meter noise, communication gaps and behaviour change are not represented.
2. **Positive bias of about +1.9 kW (12%)** in S1 campaigns. It comes from a simple four-feature baseline that over-predicts light days and under-predicts heavy days (+4.2 below 60% loading, −2.9 at 80% or above).
3. **Load-dependent under-coverage on heavy days**, for example 75% in S2 at ≥ 80% loading. Heteroscedastic, load-conditioned intervals are not yet implemented.
4. **Whole-day metrics** (rebound, solar-added, net energy) fail coverage at transformer level in S2 and S3. Treat them as indicative only, or use the holdout design.
5. **Extreme days.** The heatwave demo day sits at the edge of the training data and its whole-day estimates fail.
6. **Design costs are real.** The event-day design withholds control on non-event days, which forgoes benefit. The holdout design needs per-home meters, a pre-enrolment period, and enough participants. Neither cost is priced in the economics yet.
7. **Holdout scaling.** The estimate uses N_treated as the scale. Spill-overs between groups (shared transformer constraints in the optimiser) are not modelled.
8. **Not yet propagated.** The claims ledger, console and `RESULTS.md` still show the old M&V numbers. Updating them needs your approval (it is a reporting change).
9. **Coverage independence.** S2 and S3 campaign coverage uses 300 overlapping draws from 26 candidate days, so the effective sample is smaller than 300.
