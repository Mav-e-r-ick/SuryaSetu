# Stage 4C — Forecasting for feeder-wide coordination: architecture

**Project:** SuryaSetu · Team Aura, IIT Mandi · Schneider Electric Yuva Yodha Energy Tech Hackathon 2026, Challenge 03
**Stage:** 4C (approved in the Stage 4B review decision) · **Status:** for review
**Companion documents:**
- `docs/STAGE4C_FORECAST_VALIDATION_REPORT.md` — results;
- `docs/DATA_PROVENANCE.md` — inputs and labels.

**Hypothesis under test (from the Stage 4B review).** Persistence forecasting limits feeder-wide coordination, because the optimiser often fails to anticipate an approaching shared constraint.

**Evidence labels.**
- Every result is **SYNTHETIC / SIMULATED**.
- Household load is **REAL — HISTORICAL** (CEEW 2020, resampled onto a synthetic feeder).
- Weather is **REAL** (NASA POWER 2020), with a **SYNTHETIC** forecast error (ASSUMPTION W1).
- PV is **MODELLED**.
- EV sessions are **SIMULATED**.

Nothing is FIELD-VALIDATED.

---

## 1. What the optimiser actually forecasts

At every re-plan, the SuryaSetu planner (independent or coordinated, unchanged) needs, per transformer:

| Planner input | What it is | Stage 2–4B source | Stage 4C |
|---|---|---|---|
| `forecast.base` | uncontrolled net load = household base − rooftop PV (kW, 96 blocks) | persistence: mean of the previous 7 days | **forecast target U**, one series per model |
| `forecast.temp` | temperature for the AC thermal model | **realised** temperature of the day | **day-ahead forecast** (W1) for every model; see §4 |
| each AC/pump device `b_fc` | the home's expected uncontrolled appliance use | per-home 30th percentile of the previous 7 days (AC); 7-day mean (pump) | AC level rescaled by the model's DT-level AC forecast (§3.3); per-home pattern and availability unchanged; pumps unchanged |
| each EV `avail_fc`, `need_fc` | expected plug-in window and energy | nominal session specification | **unchanged**: sessions are simulated, so no forecast can be validated |
| `forecast.price` | IEX day-ahead price | day-ahead market (known day-ahead) | unchanged |

Forecast targets reported:
- **U** — the planner's input;
- **TX** — the unmanaged transformer load: U plus every device's uncontrolled use, including simulated EVs. TX is what the network limits see if nothing is controlled, so it is the target for **constraint detection**;
- **PV**;
- **AC**.

Feeder-head and branch forecasts are sums of the DT forecasts (bottom-up), except in the feeder-aware model, which reconciles them (§3.4).

## 2. Information boundary

A forecast for day *d* is **issued at 00:00 on day *d***. It may use only:
1. realised meter data up to the end of day *d*−1 (the same assumption the accepted persistence forecast makes);
2. configuration: PV sizes and the feeder topology;
3. a **day-ahead weather forecast** for day *d*.

No archived numerical weather forecasts are available offline, and no external API may be connected. The forecast is therefore realised NASA POWER weather plus a seeded synthetic error. This is **ASSUMPTION W1**:
- temperature: a daily bias N(0, 1.0 °C) plus a per-block error N(0, 0.5 °C);
- GHI: a daily multiplicative error N(0, 15 %), clipped to [0.3, 1.7] and then to [0, 1].

The error is seeded by date, so every model sees the **same** weather forecast. The realised weather of day *d* never enters a forecast for day *d*.

**Model fitting.** All models are refitted on an **expanding window that ends before the issue day** (rolling origin):
- ridge models every 7 days;
- LightGBM every 14 days, because of cost.

Every forecast is therefore out of sample. Training targets use realised weather, since those days are in the past.

**Periods (chronological):**
- training from 15 Jan 2020;
- **validation** 1 Mar – 31 May 2020: ridge strength selection only;
- **test** 1 Jun – 31 Dec 2020: every reported metric and every operational run.

The four Stage 4B ordinary days in February and May fall in the training/validation era and are excluded from Stage 4C operational runs.

**Tested leakage guards (`tests/test_forecast4c.py`).** Perturbing every realised quantity on the issue day and later must not change that day's forecast. The quantities are load, PV, AC, unmanaged load and realised weather. The test runs for the persistence, regression and feeder-aware models.

**Known pre-existing leak, disclosed and not fixed.** The data layer replaces a dead meter-day with the same meter's nearest **earlier** live day. If there is none within 14 days, it uses the nearest **later** one. 2.99 % of meter-days are replaced from a later day. In the 7-day history windows that forecasts use, 1.84 % of meter-days (2.03 % in the test period) draw on the issue day or later. Each such replacement is one meter's own load from up to 14 days later, and it affects every model equally, including the accepted Stage 2–4B persistence forecast. A strict fix needs an "as-of" version of the data layer. That fix is proposed in the report, not made silently.

## 3. Models

All four models feed the **same** planner. The optimiser objective is unchanged (production `l1` fallback).

### 3.1 Persistence (baseline)

- U and TX: mean of the previous 7 days. This reproduces `realdt.persistence_forecast` to 1e-13 (tested).
- Device forecasts: as in Stage 4B.

### 3.2 Calendar/weather regression (ridge ARX)

A ridge regression is fitted **per DT and per 15-minute block** for three targets:
- BASE (household load without PV);
- AC (aggregate metered AC);
- DEV (unmanaged device use = TX − U).

Features, using the weather forecast on the issue day:
- intercept;
- block temperature;
- heat term max(T − 30 °C, 0);
- daily maximum temperature;
- GHI;
- weekend flag;
- season sin/cos;
- the target's 7-day mean at that block;
- the target's value yesterday at that block.

Features are standardised on the training window. The ridge strength is chosen on validation from {0.3, 3, 30, 300}.

Outputs:
- U = BASE − PV forecast, where PV forecast = derate × kWp × forecast GHI;
- TX = U + DEV;
- AC is used in §3.3.

### 3.3 Existing machine-learning forecaster (LightGBM)

`suryasetu.forecast.DTForecaster` is used **unchanged**: quantile LightGBM P10/P50/P90 with conformal widening for U and TX, using its own features (temperature, irradiance, daily max, weekend, yesterday's U and TX). It is fed the same weather forecast and refitted on the same rolling origin. It has no device target, so its device forecasts stay as in Stage 4B. **It is tested here; nothing is replaced.**

### 3.4 Feeder-aware model

This is the §3.2 regression fitted at **every node of the Stage 4A/4B hierarchy**:
- feeder head;
- branch BR-02 (DT-02 + DT-03);
- DT-01, DT-02 and DT-03. BR-01 = DT-01 and BR-03 = DT-03 are de-duplicated.

Each node has two extra feeder-level features: the head's 7-day mean and the head's value yesterday at that block. The node forecasts are then **reconciled** by OLS structural projection:

  ŷ_DT = (SᵀS)⁻¹ Sᵀ ŷ_nodes, where S is the node-by-DT summing matrix.

DT forecasts therefore add up exactly to coherent branch and head forecasts, and head-level information enters every DT forecast.

### 3.5 AC device-forecast rescaling (regression and feeder-aware only)

The accepted per-home AC forecast is the 30th percentile of the previous 7 days. It is deliberately conservative, so the planner pre-cools only where AC was used on most recent days. Its DT aggregate runs about 1.7–2.1× below realised AC use in summer.

For the two ridge models, each home's `b_fc` is multiplied by the DT-level ratio (model AC forecast / persistence AC aggregate), clipped to [0.5, 2.5]. Zeros stay zero, so device **availability is unchanged**. Only the planner's expectation changes; physics serves the same realised use. Persistence and LightGBM keep a ratio of 1.

### 3.6 Uncertainty

- P10/P90 bands come from the model's own past 28 days of out-of-sample residuals (same block ± 1 h). LightGBM uses its own quantiles.
- Coverage and width are reported per DT.
- The planner uses the P50/mean only. Planning against an upper quantile would be a decision-rule change and is not made.

## 4. Operational evaluation design

For every model, **independent and coordinated SuryaSetu** are re-run with that model's forecast:
- on the Stage 4B units in the **test period**: 6 stress days plus 15 Aug and 15 Nov;
- for the five scenarios with a binding shared or local limit: s4b_head_tight, s4b_head_insufficient, s4b_branch_limit, s4b_low_enrolment, s4b_local_binding.

Protocol:
- Same 4 warm-up days and re-plan cadence as Stage 4B. Inputs are checked against the accepted Stage 4B baseline signature (identical loads, PV, EVs, enrolment).
- **Persistence is re-run** under the Stage 4C boundary. The planner's temperature is the forecast, not the realised value used in Stage 4B. The accepted Stage 4B persistence result is quoted beside it, so the effect of that boundary correction is visible.
- Unmanaged, tariff-only and static strategies use no forecast. Their Stage 4B results are quoted unchanged.
- **Perfect foresight** (the Stage 4B oracle) is quoted only as an **upper-bound DIAGNOSTIC**.

Measures, all computed from **realised** simulated loads by the Stage 4B / objective-study evaluator, independent of the optimiser:
- overload energy, worst overload (kW, kVA, % of the constraint's own limit), hours above, number of violated constraints;
- EV readiness and unmet comfort;
- cost;
- solve time and solver status;
- coordinated − independent difference per model;
- **operational detection**: whether the coordinated plan showed each shared limit binding or violated before the unmanaged load first exceeded it that day, plus lead time and false flags.

Day-ahead **constraint detection** (forecast of unmanaged load vs each configured limit, at P50 and P90) is scored over the whole test period (214 days): precision, recall, false-alarm and missed days, block recall, missed exceedance energy, time from issue to first exceedance, and first-exceedance timing error.

## 5. Reproduction

```
python tools/forecast4c.py forecast    # ~80 min (LightGBM dominates); results/forecast4c/forecast_metrics.json, constraint_detection.json
python tools/forecast4c.py run         # operational units (resumable); cache results/forecast4c_cache/ (git-ignored)
python tools/forecast4c.py summarise   # results/forecast4c/operational_*.json
pytest tests
```

Configuration lives in the code:
- `suryasetu/forecast4c.py` (`WEATHER_ERR`, periods, refit cadence, ridge grid, AC ratio bounds);
- `tools/forecast4c.py` (scenario set).

Seeds:
- weather error: `[4242, day index]`;
- feeder and scenario seeds: unchanged from Stage 4A/4B.

## 6. Modules

| File | Change |
|---|---|
| `suryasetu/forecast4c.py` | **new**: dataset, weather-forecast assumption, four models, hierarchy and reconciliation, bands, `Provider` |
| `suryasetu/feeder_opt.py` | `chain_feeder` accepts a forecast provider (base, temperature, device-forecast adjustment); the string modes `persistence` and `oracle` are unchanged; `FeederRun.warm_relaxed` |
| `tools/forecast4c.py` | **new**: forecasts, metrics, detection, operational runs, summary |
| `tests/test_forecast4c.py` | **new**: leakage, weather-forecast use, provider scope, hierarchy, persistence equivalence |
| `docs/DATA_PROVENANCE.md` | **new**: inputs, labels and the Stage 4C additions |
