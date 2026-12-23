# Forecasting methodology

Two forecasters serve two scopes.

| Scope | Model | Where | Validated in |
|---|---|---|---|
| Distribution transformer (sum of homes) | `DTForecaster`, LightGBM quantile regression, 96 blocks, P10/P50/P90 (existing engine) | `suryasetu/forecast.py` | Stage 4C report; demo step 6–9 |
| Household / site demand | Candidates: persistence (yesterday), mean of the last 7 days, median of the last 7 days, and a ridge correction to mean7 using lagged deviations and temperature | `platform/forecasting.py` | `results/platform/forecast_validation.json` |
| Rooftop PV | Candidates: persistence, mean of the last 3 days, and a blend (yesterday, mean3, clear-sky × yesterday's clear-sky index). Weights fitted on the validation split. | same | same |

## Rules that prevent leakage

1. **Chronological splits only.** Train 8 Jan – 31 Jul 2020, validation 1 Aug – 30 Sep 2020, test 1 Oct – 31 Dec 2020.
   There is no shuffling. The test split is read once, after model selection.
2. **Features use day d−1 or earlier.** The weather forecast is yesterday's weather (persistence), so no future weather
   enters the model. A unit test checks that changing the target day and any later day leaves the prediction unchanged
   (`test_features_use_only_past_days`).
3. **Model selection happens on the validation split.** The product uses the candidate that won on validation, even if
   it is a naive baseline. The ridge model did **not** win, and the platform reports that plainly.
4. **Missing data stays missing.** Raw meter gaps are NaN. Metrics skip missing actuals. Site forecasts work with
   gaps (`test_site_forecast_with_missing_history`).

## Uncertainty

- **Household bands.** Empirical residual quantiles by hour of day from the validation split (q10, q90), added to the
  P50.
- **Aggregation.** Two methods are computed side by side:
  - *independent summation*: the band grows with √n and ignores correlation between homes;
  - *empirical aggregate residual*: quantiles of the relative error of the summed series.

  Independent summation under-covers badly (see below). The platform therefore uses the empirical method for
  transformer-level bands.

## Metrics

All metrics are computed on the test split:

- MAE and RMSE (kW);
- WAPE = Σ|e| / Σ|y| (%);
- bias (kW and %);
- MAPE (%), shown for completeness only, because it is unstable near zero;
- pinball loss for quantiles;
- coverage of the P10–P90 interval against a nominal 0.8.

## Results (test split, Oct–Dec 2020, 84 real meters)

| Level | Persistence | Mean7 | Median7 | Ridge | Selected on validation |
|---|---|---|---|---|---|
| Household MAE, kW (n = 661,920) | 0.125 | 0.111 | **0.102** | 0.111 | median7 |
| Household WAPE % | 69.1 | 61.5 | 56.3 | 61.6 | |
| Transformer (84-meter sum) WAPE % | 16.6 | **16.5** | 19.6 | 21.7 | persistence |
| Transformer bias % | +0.9 | +4.6 | −10.7 | +1.7 | |

| Interval | Coverage (nominal 0.80) |
|---|---|
| Household P10–P90 | 0.81 |
| Transformer, independent summation | 0.52 |
| Transformer, empirical aggregate | 0.76 |

| PV (MODELLED truth) | Persistence | Mean3 | Blend |
|---|---|---|---|
| Daily-energy WAPE % (92 days) | **11.4** | 13.7 | 12.3 |
| Daily-energy bias % | +0.95 | +1.36 | **+0.07** |
| Daylight P10–P90 coverage | — | — | 0.89 |

**Reading.** Single-household demand is hard to forecast: WAPE is about 56 % even for the best candidate. The ridge
model did not beat simple baselines, which is a negative result, reported as such. At transformer level, errors average
out (WAPE about 16.5 %). On the demo day, the engine's LightGBM DT forecaster reached 6.3 % WAPE against the unmanaged
actual. That is one day and not a validation statistic.

The PV "truth" is the PV model run on actual irradiance, because there is no measured PV series. The PV metrics
therefore test weather persistence, not the PV model itself.

## Re-running

```
python -c "from suryasetu.platform import forecasting as F; F.run_validation()"
```

This needs the CEEW meter data in `data/external` and takes a few minutes.
