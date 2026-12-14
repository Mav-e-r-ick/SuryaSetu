# Stage 14 — transformer evidence report

**Question.** Can SuryaSetu reproduce the historical demand and loading of one real distribution transformer accurately enough to test alternative household schedules?

**Answer.** Not yet. No physical transformer can be identified in any data we hold. No household meter is mapped to a transformer, and no transformer-side measurement exists. The model is therefore classified as a **HISTORICAL-DATA-DRIVEN REPRESENTATIVE TRANSFORMER SIMULATION**, class 3 of 4:

> Historical-data-driven representative distribution transformer simulation. Household consumption profiles are based on real historical meter data, while transformer connections and operating parameters are modelled or assumed. Validation against measured transformer-side loading has not been completed.

It must not be described as a validated or calibrated digital twin of any particular transformer.

**Where the numbers come from.** Every figure below is produced by `python -m suryasetu.experiments.stage14.report` and stored in `results/stage14/transformer_evidence.json`. The figures are in `docs/stage14_figures/`. All outputs are aggregates over 44 or 84 homes, and meters appear only as pseudonyms (MTH-nn, BLY-nn). Per-household series stay in memory, or in the git-ignored `results/stage14_cache/`.

---

## 1. Selected transformer or representative model

There is no physical transformer to select. The representative model, **REP-84**, has:
- **Households:** the 84 distinct CEEW meters of 2020, each used once. This differs from DT #4417, which uses 251 homes made of the same meters repeated.
- **Rating:** an ASSUMED 100 kVA at an ASSUMED power factor of 0.8, giving an 80 kW active-power limit.
- **Rating rule:** the same homes-per-kVA ratio as the accepted DT #4417 (251 homes per 250 kVA) gives 84 kVA for 84 homes, rounded up to the next standard size. The rating was not tuned to create or avoid an overload.
- **Optimiser:** the Stage 13 engine, unchanged. It occupies the slot `DT-01` of the same `CityProblem` formulation; no second optimiser was built.

The existing models are kept separate and unchanged:
- the **DT #4417 replay** (251 homes, 250 kVA from the pitch deck);
- the **synthetic 408-home city** (Stages 11–13).

No calibration claim transfers between any of these models.

## 2. Data sources

| Dataset | Source | Geography | Period | Resolution | Households | Transformer mapping | Transformer data | Licence | Status |
|---|---|---|---|---|---|---|---|---|---|
| CEEW smart meters | CEEW, Harvard Dataverse doi:10.7910/DVN/GOCHJH, via a third-party 15-min resample (IEMS_CC `meters_15min.parquet`). The original 3-min raw files are not in the repository | Mathura and Bareilly districts, Uttar Pradesh | Mathura 2019-05 to 2020-12; Bareilly 2020-01 to 2021-10 | 15 min (resampled from 3 min) | **84 distinct meters in 2020** (Mathura 38, Bareilly 46) | **none** | **none** | **unverified**; per-household data are never committed or published | REAL — MEASURED (household level only) |
| NASA POWER weather | IEMS_CC copy | the two cities | 2019–2021 | hourly → 15 min | — | — | — | NASA open data | REAL (reanalysis) |
| DT #4417 replay | `results/p_demo.json`; `results/dt4417_profiles.csv` (git-ignored) | **none** — meters from *both* districts on one modelled transformer | 2020 | 15 min | 251 modelled homes (84 meters + 167 repeats) | assigned by the model | none: 250 kVA from the pitch deck, pf 0.8 assumed | derived | SYNTHETIC transformer on REAL profiles |
| Full-site network (Stages 11–13) | `cities/`, `feeders/` | synthetic | reference day 2020-06-20 | 15 min | 408 modelled homes | assigned by the model | none | — | SYNTHETIC |
| Thermal model | `suryasetu/thermal.py` (IEC 60076-7, ONAN defaults) | — | — | 15 min | — | — | generic parameters; no test report, no oil or hot-spot readings | — | MODELLED (uncalibrated) |
| Forecasting modules (4C/4D) | `suryasetu/forecast4c.py`, `forecast4d.py` | — | 2020 | 15 min | — | — | trained on the **modelled** DT #4417 load | — | MODELLED |

**Units in the CEEW data:**
- `energy_kwh` per 15-min interval;
- `power_kw` = `energy_kwh` × 4, a derived value that matches exactly (maximum difference 0);
- `voltage_v`, `current_a` and `frequency_hz` per meter.

**Not present:** power factor, reactive power, and any cumulative register.

## 3. Household meter mapping

**What the search covered and found:**
- every column of every tabular file under `data/external`;
- every `feeders/*.json` and `cities/*.json` configuration;
- result: no transformer, feeder, pole, connection or consumer-index field exists anywhere. Every `DT-` identifier sits in a synthetic configuration file.

**Category of the CEEW data: C.** Historical household readings exist, but their transformer association is unknown.

**Category of DT #4417: D** — representative household profiles with assumed transformer parameters:
- it is a model construct;
- the meters come from two districts roughly 200 km apart;
- 167 of its 251 homes are repeats;
- its rating comes from the pitch deck and its power factor is assumed;
- the label "DT #4417" does not identify a physical transformer.

**Indicative voltage evidence (not a mapping).** Homes supplied from the same LV point share voltage fluctuations. I computed the correlation of 15-min voltage changes for every pair of meters (2020, valid readings only):

| Pairs | Count | Median r | 95th percentile r | r > 0.8 |
|---|---|---|---|---|
| within Mathura | 651 | 0.004 | 0.144 | 19 |
| within Bareilly | 990 | 0.005 | 0.366 | 17 |
| across the two cities | 1,669 | 0.001 | 0.021 | 0 |

- Strong links appear only within a city and only in small groups. The largest group linked at r > 0.8 has **6 meters** (BLY-29/30/32/34/35/36), followed by groups of 4 (MTH-23/24/25/26 and MTH-27/28/29/32) and several of 2–3.
- This suggests neighbouring homes on a shared LV supply. It gives **no transformer identity, no rating, and no way to tell a transformer from an LV feeder or phase**.
- It also says nothing about the unmetered customers on the same supply. A distribution transformer typically serves tens to hundreds of connections, so a group of six metered homes cannot reconstruct its loading.
- The finding is labelled **INDICATIVE — NOT A MAPPING**.

## 4. Transformer rating and parameters

| Parameter | Value | Source |
|---|---|---|
| Identity, location | NOT AVAILABLE | — |
| Rating | 100 kVA | ASSUMED (rule in section 1) |
| Power factor | 0.8 | ASSUMED (the project's standing assumption A18) |
| Losses, impedance, thermal constants | NOT AVAILABLE | IEC defaults are used in the thermal model; they are not asset parameters |
| Connected customers | 84 metered homes | REAL meters, but **not** a real transformer's customer list |

**Sensitivity of the 2020 aggregate peak** (57.4 kW at 22:15 on 17 July 2020), as maximum loading and number of intervals above 100 %:

| Rating | pf 0.80 | pf 0.90 | pf 0.95 |
|---|---|---|---|
| 63 kVA | 114 % (91 intervals, 26 days) | 101 % (4 intervals) | 96 % (0) |
| **100 kVA** | **72 %** (0) | 64 % (0) | 60 % (0) |
| 160 kVA | 45 % (0) | 40 % (0) | 38 % (0) |

Whether this group of homes "overloads" depends entirely on the assumed rating and power factor, so no overload claim can be made.

## 5. Data quality (2020, data_year 2020 only)

**Coverage**
- 84 meters × 35,136 intervals: **94.8 %** of meter-intervals are present.
- Two meters cover less than half the year; one covers only 17 days.
- Every 15-min timestamp has at least one meter reporting.

**Format checks**
- 0 duplicate (meter, timestamp) rows.
- 0 timestamps off the 15-min grid.
- No daylight-saving issue: the timestamps are naive and documented as IST.
- 0 negative values and 0 implausible values. The maximum household reading is 5.3 kW.
- Meter resets cannot occur, because the files hold no cumulative register.

**Outages, dead days and voltage**
- **24.9 % of meter-intervals carry an outage flag** and are stored as **0 kWh** by the third-party processing. A genuine zero cannot be told apart from no supply or no reading.
- **28.6 % of meter-days are "dead"** (under 0.2 kWh).
- Voltage is missing in 25.7 % of rows, and 4.8 % of rows sit exactly at the processing's clip bounds (50 V or 350 V).

**Other notes**
- The Mathura 2019 file runs on to 2020-02-07, and the Bareilly 2020 file to 2021-01-11. There are no duplicate pairs; Stage 14 uses data_year 2020 rows inside calendar 2020.
- Original data are untouched: the source parquet still has 4,538,401 rows, which a test checks. Cleaning and quality flags are applied to in-memory copies.

## 6. Baseline demand reconstruction

**Aggregate metered-household demand.** P_agg(t) is the sum of the 84 meters' recorded active power. It is labelled **aggregate metered-household demand — not transformer loading**.
- 2020 total: 168.6 MWh.
- Mean 19.2 kW; peak 57.4 kW.
- On average 79.6 meters report in an interval (minimum 43): 19.8 are outage-flagged and 7.7 are dead.

**SuryaSetu's modelled baseline vs the recorded sum.** The modelled baseline is the Engine 2 replay used by every optimiser run.

*Reconciliation*
- Replaying the data without imputation reproduces the recorded sum **exactly** (maximum difference 1e-5 kW).
- The representative transformer built in Engine 2 reproduces the modelled baseline exactly. Both points are tested.

*What differs:* only the dead meter-day imputation. The model replaces a meter-day under 0.2 kWh with the same meter's nearest live day, which affects **32.3 %** of meter-days. As a result the modelled baseline is higher than the recorded sum:

| Measure | Value |
|---|---|
| Mean | **+121 kWh/day, +26.3 % of recorded energy** |
| 95th percentile | +252 kWh/day |
| Interval MAE | 5.1 kW |
| Worst interval | 58.5 kW |
| Days with no imputation at all | none |

*Implication.* Imputation is defensible when a dead meter means "not reported". It is not defensible when the home really used no power. Without transformer measurements we cannot tell which is true, so the baseline carries an **uncertainty of up to about a quarter of daily energy**. This affects every DT #4417 and full-site result that uses the same replay.

Figures: `01_recorded_vs_modelled_week.png` and `02_daily_energy.png`.

## 7. Calibration methodology

**Transformer calibration: NOT AVAILABLE**, because there are no transformer-side measurements.

What can honestly be calibrated is the **baseline demand model** SuryaSetu would use to plan a day for a group of metered homes.

| Element | Definition |
|---|---|
| Target | sum of a **44-meter scoring panel** (meters with ≥ 90 % of 2020 intervals present and not dead). An interval is scored only when every panel meter reports and the supply is on (582 supply-off intervals excluded). 57.6 % of intervals are scored |
| Model | same-slot mean of the previous 7 days, plus 96 per-slot temperature-anomaly slopes (ridge 1.0). Realised temperature is used, which amounts to a **perfect weather forecast**; this is stated |
| Calibration | 2020-01-01 to 2020-06-30, excluding the stress days (172 days) |
| Stress test (held out) | the 10 hottest days of April–June (21–27 May, 16, 19 and 20 June) |
| Validation (never used for fitting) | 2020-07-01 to 2020-12-31 (184 days) |

A test corrupts the validation data and confirms the fitted slopes do not change. Calibration parameters (the slopes) are kept separate from measured inputs (meter readings and weather).

## 8. Independent validation (unseen July–December)

| Metric | Model | 7-day persistence |
|---|---|---|
| Scored intervals | 10,865 | 10,865 |
| Mean actual | 16.4 kW | — |
| MAE / RMSE | **2.68 / 3.53 kW** | 2.74 / 3.64 kW |
| nMAE / nRMSE | **16.4 % / 21.6 %** | 16.7 % / 22.2 % |
| MAPE (intervals ≥ 10 % of mean) | 18.6 % | 18.9 % |
| Bias | −0.02 kW | +0.24 kW |
| Daily energy error (10 complete days) | MAE 52.5 kWh (9.3 %), bias −18.1 kWh | 55.5 kWh (9.8 %) |
| Daily maximum-demand error | MAE 3.85 kW (10.5 %), bias −1.33 kW | — |
| Peak timing | median 4.5 blocks (≈ 1 h 08 min); 90th percentile 5 blocks | — |
| Evening (18–23) MAE / evening-peak error | 4.10 / 4.13 kW | — |
| Measured transformer loading error | **NOT AVAILABLE** | — |

**Implications:**
- Day-ahead household-group demand is predictable to about **16 % nMAE**.
- The temperature term adds very little over plain persistence.
- Only **10 validation days are complete**, because UP supply cuts remove whole intervals. Daily-energy and peak metrics therefore rest on few days.
- An error of 3–4 kW in a 40-kW evening peak is too large to time a tight 15-min intervention without margin.

Figures: `03_validation_week.png`, `04_error_distribution.png` and `05_peaks.png`.

## 9. Forecast or simulation accuracy

Section 8 measures **demand-model accuracy for a group of metered homes**. It is not the accuracy of a transformer simulation.

Twin accuracy cannot be measured, because nothing on the transformer side exists to compare against. The replay reproduces recorded household data exactly; the only modelling difference is imputation (section 6).

## 10. Stress-test results (10 hottest April–June days, held out)

**Model:** nMAE 15.9 %, MAE 3.51 kW, bias −1.18 kW. **Persistence:** nMAE 17.5 %.
- The model under-predicts on the hottest days.
- No stress day is fully scored, because of supply cuts, so daily-peak metrics are not available for this set.

**Hottest 10 % of validation days:** nMAE 14.1%. Daily peak under-predicted by 3.5 kW on average.

## 11. Demand-flexibility experiments (counterfactual simulations)

The representative transformer was run in Stage 13 feasibility-first mode with a 1 kWh energy allowance. Prices are the same calendar date of IEX DAM 2025, which is not contemporaneous.

The two days tested:
- **2020-06-19**, a heatwave stress day;
- **2020-07-17**, the day of the 2020 aggregate peak.

Every alternative is a **COUNTERFACTUAL SIMULATION**; no intervention took place.

**2020-06-19.** Recorded aggregate 878 kWh with a 53.2 kW peak; modelled baseline 1,087 kWh, the difference being imputation (section 6). Each scenario column shows the baseline value → the scenario value.

| Scenario | Plan | Evening peak kW | Whole-day peak kW | Daytime peak kW | Shifted kWh | Added kWh | Max loading / overload kWh | Procurement ₹ | CO₂ kg (avg / time-specific) |
|---|---|---|---|---|---|---|---|---|---|
| A Historical baseline | FEASIBLE | 55.4 | 63.0 | 63.0 | 0 | 0 | 79 % / 0 | 0 | 0 / 0 |
| B Pump / geyser shifting | FEASIBLE | 55.4 → 55.1 | 63.0 → **80.0** | 63.0 → 80.0 | 11.8 | +0.19 | **100 %** / 0 | −19 | +0.14 / −1.35 |
| C Geyser shifting (separately) | NOT MODELLED | | | | | | | | |
| D AC scheduling | FEASIBLE | 55.4 → **58.3** | 63.0 → 68.5 | 63.0 → 63.5 | 31.1 | +1.00 | 86 % / 0 | −14 | +0.71 / −0.42 |
| E EV schedule (EVs added, modelled) | FEASIBLE | 63.2 → 55.4 | 69.1 → 64.1 | 63.0 → 64.1 | 39.0 | 0 | 80 % / 0 | −65 | 0 / −3.44 |
| F Combined | FEASIBLE | 55.4 → 57.9 | 63.0 → **80.0** | 63.0 → 80.0 | 39.8 | +1.00 | **100 %** / 0 | −33 | +0.71 / −1.85 |
| G Partial (40 %) | FEASIBLE | 55.4 → 55.3 | 63.0 → 64.8 | 63.0 → 64.8 | 18.7 | +1.00 | 81 % / 0 | −14 | +0.71 / −0.57 |
| H Zero response | = baseline | 55.4 | 63.0 | 63.0 | 0 | 0 | 79 % / 0 | 0 | 0 / 0 |
| I Late operation (F accepted, run 23:00–24:00) | **overloaded** | 55.4 → 54.5 | 63.0 → **107.2** | 63.0 → 59.1 | 45.4 | +1.00 | **134 % / 26.5** | +39 | +0.71 / +3.00 |
| J Flexibility with BESS | NOT MODELLED | | | | | | | | |

**2020-07-17** shows the same pattern:
- B and F push the daytime peak to 80.0 and 76.2 kW.
- The evening peak is roughly unchanged (62.2 → 63.0 in F).
- Procurement falls by ₹26–105 (₹192 with EVs).
- Late operation gives **136 %** loading with 27.2 kWh of overload.

**Findings:**
1. **A cost objective fills cheap daytime hours up to the assumed limit.** The plans stay FEASIBLE at exactly 100 % loading, which leaves no headroom. They do **not** reduce the evening peak, because this group of homes peaks at night (21:00–01:00, from AC) and the June 2025 DAM price does not reward a lower evening peak. Reducing the peak would need a peak or headroom objective, or a price that rewards it.
2. **AC scheduling moves 26–31 kWh** at the cost of +1.0 kWh of thermal loss: the full energy allowance.
3. **EV scheduling is the cleanest case.** It moves 32–39 kWh with zero added energy and lowers the evening peak, but the EVs themselves are **modelled**: none exist in the 2020 meters.
4. **Late operation is the main risk.** A schedule that is feasible on paper overloads the transformer at 134–136 % if customers run the moved load late.
5. **Geyser and battery scenarios are NOT MODELLED.** The data cannot separate geysers from pumps, and no storage exists at this transformer.

Figures: `06_schedules_2020-06-19.png` and `06_schedules_2020-07-17.png`.

## 12. Network feasibility

- Only one rated asset is modelled: the representative transformer at its **assumed** 80 kW.
- Scenarios B, D, E, F and G each have zero overload in all 96 intervals.
- Scenario I does not.
- Feasibility here is **only relative to an assumed rating**, with no LV network, voltage or phase model. It is not evidence about any real transformer.

## 13. Procurement impact

- **Basis:** IEX DAM, same calendar date in 2025 (non-contemporaneous); all energy priced at DAM; no contracts.
- **Size:** −₹14 to −₹105 per day for this 84-home group (−₹192 with modelled EVs).
- **Late operation** raises cost by ₹39–140 per day.
- **Not computed:** trading profit.

## 14. Carbon methodology

Two estimates are shown side by side:
- **Average factor (CEA 0.710 t/MWh):** CO₂ follows the net energy change, so +0.71 kg for each 1 kWh of allowance used.
- **Time-specific:** the Grid-India 15-min generation mix for the same calendar date. This is an average-mix intensity, **not marginal**. It gives −0.4 to −3.4 kg per day for shifting into solar hours, and +2.3 to +3.0 kg per day for late operation.

The two methods can disagree in sign. No marginal or avoided-emission claim is made.

## 15. Assumptions and limitations

1. **No physical transformer.** No transformer identity, rating, customer list or measurement exists. Classification 2 (historically calibrated physical transformer model) and classification 1 (live-connected) are both unavailable.
2. **The 84 meters are not one transformer's customers.** They are a purposive sample from two districts. REP-84 is a representative grouping only.
3. **Rating and power factor are assumed.** Every loading figure depends on them (section 4).
4. **Zero readings are ambiguous.** Outage-flagged intervals are stored as zero.
5. **Imputation changes daily energy by about 26 %** (section 6).
6. **The data are a third-party 15-min resample**, not the original 3-min CEEW files. The licence is unverified.
7. **2020 includes the COVID lockdown.** Prices (2025) and the generation mix (2025–26) are joined by calendar date only.
8. **Devices come from a heuristic decomposition** with no appliance-level ground truth. The pump and geyser are inseparable, and EVs are modelled.
9. **The demand model uses realised temperature** (a perfect forecast). Only 10 validation days are complete.
10. **The thermal model is uncalibrated** and has not been applied as transformer evidence.

### What would allow classification 2

To claim a historically calibrated physical transformer model, we would need:
- the identity, rating and nameplate of one DISCOM transformer;
- the consumer-index list of all its connections;
- 15-min AMI data for most of those connections;
- the DT meter's kW, kVA, voltage, current and power factor for at least one year (one season for calibration, a later season for validation);
- ideally, top-oil temperature.

DT meters installed under RDSS could make this obtainable through a pilot DISCOM data-sharing agreement; that is a route to explore, not an arrangement in place.
