# WP3 — Forecasting service (P10 / P50 / P90, no future leakage)

**Labels.** Data: SYNTHETIC (Surya300 malls SITE-281 … SITE-290). Method: SuryaSetu forecasting service. Nothing here
is evidence of how the service would do on a real mall.

## What changed

| Piece | Where |
|---|---|
| Forecasting service | `suryasetu/core/forecasting.py` |
| Shared LightGBM quantile fit and split-conformal margin (the house forecaster uses the same functions; its output is unchanged, byte for byte) | `suryasetu/forecast.py`: `fit_quantile_models`, `conformal_margin` |
| Business workspace uses the service instead of the package's fixed ±22 % band | `suryasetu/s300/business_plan.py`: `forecast()`, `history_sites()` |
| Evaluation tool and its record | `tools/forecast_eval.py` → `results/hackathon/forecast_eval/FC-F33A131CCDB3.json` |
| Tests (15) | `tests/test_forecasting_service.py` |
| Assumptions A-FC-01 … 04 | `data/catalogue/ASSUMPTIONS_REGISTER.csv` |

## How a forecast is made

- **Issue time.** A forecast for day *d* is issued at 00:00 IST on *d*. The model is fitted on, and every feature is
  computed from, observations recorded before *d* (`asof`). The only inputs dated on *d* are forecasts issued before
  it: the package's temperature forecast and its solar point forecast (A-FC-01). Missing intervals stay missing.
  Nothing is filled in, and never from later data. A test changes every observation from *d* on by ×3.7 and requires
  the same forecast to the last bit.
- **Load.** One LightGBM quantile model (P10, P50, P90) is pooled over the ten malls, with each site scaled by its own
  mean load of the previous seven days (A-FC-02). The features are:
  - the quarter-hour of the day;
  - weekday and weekend;
  - yesterday's load;
  - the same weekday last week;
  - the 7-day mean, median and spread at the same quarter-hour;
  - the temperature forecast, and its departure from the last seven days.

  The P10–P90 band is then widened by split-conformal calibration on the last four days before the issue.
- **Solar.** P50 is the package's solar point forecast. P10 and P90 are the per-hour empirical error quantiles over
  the previous 14 days of all ten malls, widened by conformal calibration on the four days before the issue, and
  clipped to the inverter rating (A-FC-04).
- **Minimum history.** The service needs 7 training days, each with 7 earlier days of history, so it runs from
  2026-03-16. Earlier package days fall back to the package's own forecast, and the forecast says so:
  `source = "package fallback"`, with the reason given in `provenance` (A-FC-03).

## Evaluation (rolling origin, mandatory 7-day same-hour mean baseline)

- **Set-up.** 14 test days (2026-03-16 … 03-29) × 10 malls = 140 site-days, 13,440 quarter-hours. The model is refitted
  every day as of that day's 00:00.
- **Comparisons.** The 7-day baseline's band is the P10–P90 of the same seven days. "Package" is the Surya300
  package's own forecast with its fixed bands. It was made by the same generator that made the data, so it is a
  reference and not a competitor.
- **Reproduce:** `python tools/forecast_eval.py`.

| Load | MAE kW | WAPE % | P10–P90 coverage | below P10 / above P90 | Daily-peak MAE kW | Peak bias kW |
|---|---|---|---|---|---|---|
| **Service** | **89.0** | **9.47** | **82.8 % (on target)** | 8.2 % / 9.1 % | **136.7** | −12.5 |
| 7-day same-hour mean | 99.4 | 10.58 | 62.0 % (under-covers) | 20.6 % / 17.4 % | 168.7 | −48.6 |
| Package (reference) | 127.1 | 13.52 | 82.0 % | 6.7 % / 11.3 % | 188.5 | −170.9 |

The service beats the baseline by **10.4 % on MAE** and **19.0 % on daily-peak error**. Its coverage is inside the
80 % ± 5 pp target, and it misses about evenly on each side. Its band (289 kW on average) is narrower than the
package's ±22 % band (394 kW).

| Solar (daylight intervals) | MAE kW | P10–P90 coverage | below P10 / above P90 |
|---|---|---|---|
| **Service** | 22.8 | 72.4 % (**under-covers**) | 9.2 % / 18.3 % |
| 7-day same-hour mean | 27.5 | 55.0 % | 24.2 % / 20.8 % |
| Package (0.6 / 1.35 × point) | 22.8 | 78.0 % | 0.0 % / 22.0 % |

**Solar reading.** The service's P10 is calibrated: 9.2 % of outcomes fall below it, against a 10 % target. P10 is the
side the demand guard uses (P90 demand − P10 solar). Its misses are mostly above P90, which means more sun than forecast
and less grid import, the safe side for the guard. The package band reaches 78 % only because its 0.6× floor never
misses, while its upper side misses 22 % of the time. The two P50s are the same point forecast, so their MAE is
identical.

## Limits (state these with any number above)

- **The data is synthetic.** Fourteen test days, and the ten malls share one weather series. The effective sample is
  closer to 14 days than to 140 site-days, so a coverage figure carries several points of sampling error.
- **No real-meter evaluation yet.** The service runs on any `(site_id, ts, load_kw, …)` table, and CEEW meter data is
  allowed (REAL_PUBLIC). It was not run in WP3, so there is no real-data claim.
- **Early package days use the fallback.** Days before 2026-03-16 use the package forecast. Every plan shows which
  forecast it used: `provenance.forecast`, plus `source` on the forecast.
- **Solar under-covers above P90** on this test, as shown above.
