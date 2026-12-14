# Stage 4C — Forecasting for feeder-wide coordination: validation report

**Project:** SuryaSetu · Team Aura, IIT Mandi · Challenge 03
**Stage:** 4C · **Status:** for review, not accepted
**Architecture:** `docs/STAGE4C_FORECAST_ARCHITECTURE.md`
**Provenance:** `docs/DATA_PROVENANCE.md`

**Results:**
- `results/forecast4c/forecast_metrics.json`
- `results/forecast4c/constraint_detection.json`
- `results/forecast4c/operational_<scenario>.json`
- `results/forecast4c/operational_summary.json`

**Evidence labels.** Everything here is **SYNTHETIC / SIMULATED** on the Stage 4A/4B synthetic feeder.
- Household load: REAL — HISTORICAL (CEEW 2020).
- Weather: REAL, with a **SYNTHETIC** day-ahead error (ASSUMPTION W1).
- PV: MODELLED.
- EVs: SIMULATED.

No EV forecast is validated on real behaviour. Nothing is FIELD-VALIDATED. **Perfect foresight appears only as a labelled upper-bound diagnostic.**

---

## 1. Answer

> *Does improved forecasting produce a real operational advantage for feeder-wide coordination under realistic information constraints?*

**Yes for network limits, but only through one part of the forecast, and at a consumer-comfort cost that is not acceptable as it stands.**

1. **The hypothesis is confirmed, but the bottleneck is not where it was assumed.** The planner misses approaching shared limits because its **AC device forecast** (a deliberately conservative 30th percentile of the last 7 days) understates aggregate AC use by about 40–50 % on hot days. The base-load forecast is not the main cause.
   - Persistence's *unmanaged-load* forecast detects the tight head limit day-ahead on 83 % of exceedance days.
   - Yet the coordinated planner using it saw that limit coming on **0 of 6** stress days.
2. **Better base-load forecasting alone gives almost nothing operationally.** The ablation `regression_no_ac` uses the regression load forecast with Stage 4B device forecasts. In s4b_head_tight it cuts coordinated head overload by only 5 % against persistence (75.5 vs 79.2 kWh), and the planner still sees the limit on 0 of 6 days. The existing LightGBM forecaster behaves the same: 69.7 kWh, 0 of 6.
3. **Correcting the AC forecast level (regression, feeder-aware) changes the picture.** The coordinated planner then sees the head limit before it is reached on **6 of 6** stress days in every head scenario, and branch BR-02 on 2 of 2 days (regression).

   Realised stress-day overload energy against persistence-coordinated:

   | Scenario | Persistence coordinated | Regression coordinated | Feeder-aware coordinated | Same forecast, independent |
   |---|---|---|---|---|
   | s4b_head_tight | 79.2 kWh, 9.00 h | **39.9 kWh (−50 %)**, 6.75 h | 40.3 kWh (−49 %), 6.25 h | 55.9 kWh (regression) |
   | s4b_head_insufficient | 1393 kWh | **1286 (−8 %)** | 1281 (−8 %) | 1452 |
   | s4b_low_enrolment | 403 kWh | **381 (−5 %)** | 383 (−5 %) | 396 |
   | s4b_branch_limit | 0.61 kWh, 0.25 h | **0 (limit met)** | 0 (limit met) | 0.24 |
   | s4b_local_binding (transformer limits) | 248 kWh | 224 (−10 %) | 222 (−11 %) | 220 |

4. **Coordination now adds value over independent scheduling with the same forecast.** This was not the case under persistence. With regression forecasts, coordinated beats independent on the head by **−29 %** (tight), **−11 %** (insufficient), **−4 %** (low enrolment), and meets the branch limit that independent misses. On transformer-only limits (local_binding) coordination still adds nothing (+2 %), as in Stage 4B.
5. **It also now beats the simple guarded rules on network limits**, which persistence-based SuryaSetu did not. In s4b_head_tight static rules give 66.4 kWh, persistence-SuryaSetu 79.2 kWh and regression-coordinated 39.9 kWh.
6. **The cost: realised AC comfort deficit roughly doubles to 2.6×**, kelvin-hours above each household's own setting per AC home per day:

   | Scenario | Persistence coordinated | Regression coordinated | Regression independent |
   |---|---|---|---|
   | head_tight | 2.5 | 6.4 | 3.8 |
   | head_insufficient | 4.4 | 7.6 | 3.8 |
   | local_binding | 3.0 | 5.9 | 6.0 |

   The ablation shows this comes from the **AC rescaling**: `regression_no_ac` stays at 2.5–3.1. The handbook puts household service first. **These forecast changes are not recommended for deployment as built** (§6).
7. **The worst single overload does not improve with better forecasts** under the production L1 fallback. In s4b_head_tight, regression-coordinated reaches 8.2 % over the limit against 7.0 % for regression-independent, because the fallback now runs on 122 of 144 re-plans. This is exactly the case the objective study's `lex` variant addresses. The fallback choice becomes consequential once forecasts improve.
8. **Perfect foresight remains far ahead** (diagnostic): 0.0 kWh in head_tight, 916 kWh in head_insufficient, with a comfort deficit of only 0.45 K·h. Roughly half of the remaining gap in head_tight (40 → 0 kWh) is still forecast error.

## 2. Forecast accuracy (test period 1 Jun – 31 Dec 2020, 214 days, rolling origin)

### 2.1 Unmanaged transformer load TX

TX is the target for constraint detection. Three-DT reference loads; "stress" = top 20 % of test days by unmanaged head peak (≥ 288.5 kW).

| Node | Metric | Persistence | Regression | LightGBM (existing) | Feeder-aware |
|---|---|---|---|---|---|
| Head | MAE all / stress (kW) | 11.39 / 13.16 | 8.63 / 9.23 | 8.98 / 11.41 | **8.47 / 9.15** |
| Head | nMAE | 9.6 % | 7.3 % | 7.6 % | **7.1 %** |
| Head | stress-day peak bias (kW) | −12.7 | −3.1 | **−16.6** | −3.7 |
| BR-02 (DT-02 + DT-03) | MAE all / stress | 6.51 / 7.90 | 5.16 / 5.90 | 5.53 / 7.54 | **5.09 / 5.96** |
| DT-01 (= BR-01) | MAE all / stress, P10–P90 coverage | 6.32 / 7.26, 77 % | **5.09 / 5.56**, 78 % | 5.33 / 6.19, 78 % | 5.22 / 5.78, 79 % |
| DT-02 | MAE all / stress, coverage | 4.87 / 6.18, 77 % | **3.90 / 4.70**, 78 % | 4.09 / 5.53, 78 % | 3.94 / 4.98, 78 % |
| DT-03 (= BR-03) | MAE all / stress, coverage | 2.79 / 3.27, 77 % | 2.47 / 2.87, 79 % | 2.69 / 3.53, 76 % | **2.43 / 2.84**, 79 % |

**By horizon (head TX MAE, kW):**

| Hours | Persistence | Regression | LightGBM | Feeder-aware |
|---|---|---|---|---|
| 00–06 | 11.0 | 7.0 | 6.5 | 6.9 |
| 06–12 | 11.3 | 9.6 | 9.8 | 9.4 |
| 12–18 | 12.6 | 10.1 | 12.2 | 9.9 |
| 18–24 | 10.7 | 7.9 | 7.4 | 7.6 |

The high-density loads (uc_density_mix) show the same ranking. Head nMAE is 9.4 % (persistence), 6.5 % (regression), 6.9 % (LightGBM) and **6.2 %** (feeder-aware). The stress-peak bias is −17.4, −1.7, −18.3 and −1.2 kW respectively.

### 2.2 Uncontrolled load, AC and PV

- **Uncontrolled net load U** (the planner's base input), head MAE: 7.05 (persistence), 5.59 (regression), 6.27 (LightGBM), 5.60 (feeder-aware) kW.
- **AC aggregate.** The persistence device forecast has MAE 6.0 / 4.1 / 2.3 kW (DT-01/02/03) with **bias −5.6 / −3.9 / −2.1 kW** (the 30th-percentile design). Regression has MAE 2.6 / 1.9 / 1.3 kW with bias within +1 kW.
- **PV (MODELLED)** is identical across models (MAE 0.6–1.5 kW per DT). It reflects only the assumed GHI forecast error.
- **Uncertainty.** Empirical P10–P90 bands cover 76–80 % (nominal 80 %), on stress days too. LightGBM's own quantile bands cover 76–78 %.
- **Fitting notes.** The ridge strength chosen on validation was 0.3 for regression on both feeders, the **lowest value in the grid**, so a smaller value might score slightly better. Feeder-aware chose 3.0 (reference) and 0.3 (density).
- **Feeder-aware vs regression.** The hierarchy improves head and branch accuracy slightly, by 2–5 %. Operationally the two are indistinguishable.

## 3. Day-ahead constraint detection (test period, forecast of unmanaged load vs each configured limit)

| Constraint | Days exceeded | Persistence P / R (FA, miss) | Regression | LightGBM | Feeder-aware |
|---|---|---|---|---|---|
| head 0.75× (306 kW) | 12 | — / 0.00 (0, 12) | 0.57 / 0.33 (3, 8) | — / 0.00 (0, 12) | 0.67 / 0.33 (2, 8) |
| head 0.65× (265 kW) | 84 | 0.83 / 0.83 (14, 14) | **0.87 / 0.98** (12, 2) | 0.95 / 0.85 (4, 13) | 0.87 / 0.98 (12, 2) |
| head 0.55× (224 kW) | 130 | 0.97 / 1.00 (4, 0) | 0.98 / 1.00 (3, 0) | 0.99 / 0.95 (1, 6) | 0.98 / 1.00 (3, 0) |
| BR-02 (166 kW) | 4 | 0.00 / 0.00 (4, 4) | **0.50 / 0.50** (2, 2) | — / 0.00 (0, 4) | 0.00 / 0.00 (1, 4) |
| DT-01, high density (200 kW) | 126 | 0.95 / 1.00 (7, 0) | 0.96 / 1.00 (5, 0) | 0.97 / 0.91 (4, 11) | 0.96 / 1.00 (5, 0) |
| DT-02, high density (128 kW) | 22 | 0.76 / 0.59 (4, 9) | **0.86 / 0.82** (3, 4) | 0.82 / 0.41 (2, 13) | 0.86 / 0.82 (3, 4) |

P = precision, R = recall. Missed exceedance energy on the 0.65× head: 157 kWh (persistence), **3** (regression and feeder-aware), 317 (LightGBM).

- **Upper quantile.** Using P90 instead of P50 raises recall to 0.96–0.99 on the 0.65× head for every model, at 18–36 false-alarm days.
- **Lead time.** Measured from the 00:00 issue time to the first exceedance, the median is 21 h for the evening-peak head limit. It is 0 h where exceedances start at midnight (0.55× head, DT-02), a consequence of the 00:00 issue convention. The forecast first-exceedance block matched the actual one (median timing error 0 h).
- **In operation** (coordinated planner, stress days, plan showed the limit binding or violated before the unmanaged load first exceeded it):

  | Scenario | Persistence | regression_no_ac | LightGBM | Regression | Feeder-aware |
  |---|---|---|---|---|---|
  | head_tight | 0/6 | 0/6 | 0/6 | **6/6** | **6/6** |
  | low_enrolment | 3/6 | 4/6 | 2/6 | 6/6 | 6/6 |
  | head_insufficient | 5/6 | 6/6 | 6/6 | 6/6 | 6/6 |
  | BR-02 | 0/2 | 0/2 | 0/2 | 2/2 | 1/2 |

  On ordinary days, regression and feeder-aware raised one flag without an exceedance in low_enrolment, and none elsewhere.

## 4. Operational impact (stress days; realised loads, independent evaluator)

Columns:
- **max %** = worst violation as % of the constraint's own limit;
- **kWh** = total exceedance;
- **h** = hours above;
- **comfort** = AC deficit, K·h per AC home per day;
- **₹/d** = feeder cost per day.

**s4b_head_tight** (head 265.2 kW)

| Strategy / forecast | max % | kWh | h | EV | comfort | ₹/d | Relaxed / solve s per day |
|---|---|---|---|---|---|---|---|
| unmanaged | 20.2 | 570 | 23.25 | 100 % | — | 29 905 | |
| static guarded | 8.0 | 66.4 | 10.25 | 100 % | — | 28 935 | |
| Stage 4B persistence, coordinated (accepted) | 9.5 | 77.4 | 9.25 | 100 % | 2.5 | 28 973 | |
| persistence (4C boundary) — indep / coord | 9.6 / 9.5 | 79.6 / 79.2 | 9.25 / 9.00 | 100 % | 2.4 / 2.5 | 28 974 / 28 973 | 0 / 64 |
| regression_no_ac — indep / coord | 9.0 / 9.1 | 74.5 / 75.5 | 8.25 / 8.00 | 100 % | 2.6 / 2.6 | | 0 |
| LightGBM — indep / coord | 9.1 / 9.2 | 70.1 / 69.7 | 8.25 / 8.50 | 100 % | 2.2 / 2.3 | 28 974 / 28 974 | 0 / 69 |
| regression — indep / coord | **7.0** / 8.2 | 55.9 / **39.9** | 7.75 / 6.75 | 100 % | 3.8 / **6.4** | 29 018 / 29 076 | 122 / 130 |
| feeder-aware — indep / coord | 8.6 / 8.8 | 55.3 / 40.3 | 7.50 / **6.25** | 100 % | 3.8 / 6.4 | 29 012 / 29 076 | 122 / 134 |
| *perfect foresight — indep / coord (diag.)* | 4.8 / 0.0 | 40.5 / 0.0 | 6.50 / 1.50¹ | 100 % | 0.36 / 0.45 | 28 826 / 28 809 | |

¹ At 0.0001 kW, i.e. LP tolerance (Stage 4B §3).

**s4b_head_insufficient** (224.4 kW; flexibility insufficient for every strategy)

| | max % | kWh | h | comfort |
|---|---|---|---|---|
| static guarded | 27.6 | 1449 | 52.00 | — |
| persistence indep / coord | 29.5 / 31.8 | 1484 / 1393 | 51.75 / 53.00 | 2.4 / 4.4 |
| regression_no_ac indep / coord | 28.9 / 27.7 | 1485 / 1381 | 51.75 / 52.75 | 2.6 / 5.1 |
| regression indep / coord | 26.5 / 28.1 | 1452 / **1286** | 52.50 / 53.75 | 3.8 / 7.6 |
| feeder-aware indep / coord | 28.4 / 28.6 | 1451 / 1281 | 52.25 / 53.25 | 3.8 / 7.8 |
| *perfect foresight coord (diag.)* | 26.4 | 916 | 37.75 | — |

**s4b_low_enrolment** (25 % enrolled):
- persistence coordinated: 403 kWh;
- regression coordinated: 381 kWh;
- static: 392 kWh.

The comfort-deficit total rises from 5 155 to 8 818 K-blocks (+71 %).

**s4b_branch_limit:**
- regression and feeder-aware coordinated meet BR-02 on all stress days;
- persistence, LightGBM and the independent runs exceed it by 0.2–0.9 kWh;
- `regression_no_ac` also meets it, both independent and coordinated.

**s4b_local_binding** (DT-01 and DT-02 overloaded under every strategy):
- the ridge forecasts lower transformer overload energy by about 10 %, independent and coordinated alike;
- the worst overload stays at 18.4 % of rating;
- the perfect-foresight diagnostic reaches 26 kWh / 8.8 %.

**Coordinated minus independent with the same forecast** (head kWh, stress):

| Scenario | Persistence | Regression | Feeder-aware |
|---|---|---|---|
| head_tight | −0.4 | **−16.0** | −15.0 |
| head_insufficient | −91 | −165 | −170 |
| low_enrolment | −9 | −14 | −13 |

Coordination's incremental value grows with forecast quality, as the hypothesis predicted.

**Feeder cost.** The ridge forecasts raise feeder cost by ₹40–100 per day (+0.1–0.4 %).

**Solver.**
- Statuses were only optimal or relaxed, with no failure.
- Coordinated solve time per day rises with relaxed re-plans: head_tight 64 s (persistence) → 130 s (regression); local_binding 99 → 205 s. The largest single re-plan took 12.7 s.
- Level-0 service-slack excess ≤ 1e-4.

## 5. Consumer service

**EV readiness:**
- **100 %** in every head and branch scenario, for every model.
- **One session short in s4b_local_binding.** On 23 Sep at DT-01, one session (1 of 49) ends 0.13–0.58 kWh short with every non-persistence forecast, including `regression_no_ac` and LightGBM, in both independent and coordinated runs. Readiness = 99.8 %; persistence and perfect foresight are 100 %.
- **Mechanism, from the objective structure, not tuned.** The existing production objective prices a transformer hard-cap breach at ₹1 000 per unit and EV/comfort slack at ₹200 per unit. When a forecast lets the planner anticipate a nameplate breach, the LP prefers a small EV shortfall to the breach. EV need is forecast at the nominal session value, while actual sessions vary (SIMULATED).
- This breaks handbook Step 2 ("no strategy obtains a better peak by leaving EVs short") in one session. **It is reported, not fixed**: a fix changes the objective and needs approval.

**AC comfort** (§1.6).
- **Cause:** the regression and feeder-aware models rescale every home's AC forecast to the DT-level forecast. Physics then executes `actual use + (plan − forecast)`, so a home whose AC is over-forecast that day is curtailed more than intended, and coordination draws harder on AC flexibility to relieve the head.
- **Evidence:** LightGBM and `regression_no_ac` keep the persistence device forecasts and do not raise the deficit.
- **Severity in physical terms:** the deficit is modelled, not measured. 6.4 K·h per AC home per day corresponds to, for example, about 1 K above setting for 6.4 hours.

## 6. What this means

- **For the hypothesis:** confirmed, with a sharper diagnosis. Coordination is starved by the planner's own expectation of appliance load, not by the household base-load forecast. Fix that and the coordinated planner anticipates shared limits, beats independent scheduling and beats static rules on network limits.
- **For deployment: not ready.** The way the AC expectation was corrected here (uniform per-DT rescaling) buys network relief with household comfort, against the handbook's service-first priority. A deployable version needs one of two things:
  - a per-home AC forecast that is unbiased **and** home-specific, so no uniform rescale (forecast work, no objective change);
  - and/or an explicit comfort guard on realised comfort in the planner (an objective/constraint change needing approval).
- **The fallback objective matters more now.** With good forecasts the fallback runs on most stress re-plans, and the L1 fallback lets the worst overload drift up. The objective study's `lex` candidate should be evaluated **with** the improved forecast before any promotion decision.
- **Weather-forecast dependence.** All ridge gains depend on ASSUMPTION W1 (1 °C daily temperature error). With real NWP errors the advantage could be smaller or larger. A sensitivity sweep is a natural next step.

## 7. Validation

| Check | Result |
|---|---|
| No leakage (perturb issue day and later; forecast unchanged) | `test_no_future_information_leaks_into_a_forecast` for persistence, regression and feeder-aware: pass |
| Weather forecast, not realised weather, drives the forecast | test: pass |
| Persistence model = accepted Stage 2–4B forecast | equal to 1e-13 (test, real data) |
| Provider changes only AC forecast fields (availability, EVs, actual use untouched) | test: pass |
| Hierarchy and summing matrix | test: pass |
| Identical inputs to Stage 4B in every operational run | baseline signature asserted per DT per day |
| Constraint evaluation independent of the optimiser | realised loads only (objective-study evaluator) |
| Stage 1–4B tests and benchmark | all pass |
| **Full suite** | **165 passed** (`pytest tests`, 95 s): test_core 7, test_fallback_experiment 5, test_feeder 35, test_feeder_opt 17, test_forecast4c 9, test_integrations 8, test_mv_design 10, test_mv_heavy 10, test_mv_policy 12, test_realdata 8, test_reliability_messages 5, test_scenario 30, test_strategies 9 |

**Stage 4B results unchanged.** The accepted Stage 4B persistence results are quoted beside the Stage 4C persistence re-run.

**Effect of the information-boundary correction** (planner temperature = forecast instead of realised, all else equal):
- head_tight: 77.4 → 79.2 kWh;
- head_insufficient: 1392 → 1393 kWh;
- low_enrolment: 403 → 403 kWh.

The leak was small, but it is now closed for Stage 4C runs.

## 8. Issues found (disclosed, not silently fixed)

1. **Forward-filled dead meter-days.** 2.99 % of meter-days are replaced from a *later* day. 1.84 % of the 7-day history used by forecasts draws on the issue day or later. The README says "nearest earlier live day", which omits the later-day fallback. This is a pre-existing data-layer issue affecting every model equally, including the accepted persistence forecast. The proposed fix is an as-of data layer; the README is not edited without approval.
2. **AC device forecast design** (30th percentile, about 45 % low in aggregate on hot days). This is the dominant cause of the planner missing constraints (§1.1–1.2).
3. **Objective pricing:** transformer hard-cap breach (₹1 000) vs EV/comfort slack (₹200), see §5. A change needs approval.
4. **Ridge strength at the edge of the grid** (0.3).
5. Engineering defects fixed during the stage:
   - a `summarise` key error;
   - a run launched detached (it would have been stopped), relaunched as a tracked task;
   - a `Provider` date-parsing error.

## 9. Limitations

- Same network limits as Stage 4B: synthetic feeder, active power, lossless, pf 0.8, no voltage/thermal/protection.
- Operational sample: 6 stress and 2 ordinary test-period days per scenario. Detection statistics use 214 test days.
- Weather forecast is synthetic (W1). PV skill reflects only that assumption.
- EV sessions are simulated, and no EV forecast is attempted or validated.
- Comfort is a modelled thermal deficit, not occupant feedback.
- Decision time is fixed at 00:00 with all of day *d*−1 known. Earlier issue times and intraday updating (which would need live DT telemetry, not guaranteed per the handbook) were not studied.
- 96 + 24 operational units took about 9 hours of compute on 2 cores. Feeder-wide coordination at larger scale needs a faster solver set-up.

## 10. Decisions for review

1. Whether to pursue a **home-specific, unbiased AC forecast** (forecast work only) as the route to the network benefit without the comfort cost.
2. Whether to approve an **objective change**: a realised-comfort guard, and/or re-pricing EV/comfort against transformer hard-cap slack.
3. Whether to re-run the **`lex` fallback with the regression forecast** before deciding on promotion.
4. Whether to fix the **forward-fill** data layer (as-of history) and correct the README.
5. Whether to run a **weather-error sensitivity** (W1 at 0.5, 1.0 and 2.0 °C).

## 11. Changed modules and commits

| File | Change |
|---|---|
| `suryasetu/forecast4c.py` | **new** (models, dataset, hierarchy, reconciliation, bands, Provider, ablation) |
| `suryasetu/feeder_opt.py` | forecast-provider hook in `chain_feeder` (string modes unchanged) |
| `tools/forecast4c.py` | **new** (forecast, detection, operational runs, summary) |
| `tests/test_forecast4c.py` | **new**: 9 tests |
| `docs/STAGE4C_FORECAST_ARCHITECTURE.md`, `docs/STAGE4C_FORECAST_VALIDATION_REPORT.md`, `docs/DATA_PROVENANCE.md` | **new** |
| `.gitignore` | `results/forecast4c_cache/` |
| `results/forecast4c/*.json` | **new** |

**Commits in this review cycle:**
- `c724d0e`: handbook v1.1;
- `0a8ee2f`: experimental objective study, tag `objective-study-fallback-experiment`;
- the Stage 4C commit, tag `stage4c-forecast-for-review`.

**Unchanged:**
- the production objective and fallback (`l1`);
- Stage 1 M&V and the policy;
- all earlier results and tags;
- household loads and EV requirements;
- the frontend.

No OpenDSS, hardware or new packages were added, and no external API was used.
