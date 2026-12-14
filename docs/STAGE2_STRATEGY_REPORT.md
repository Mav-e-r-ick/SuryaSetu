# Stage 2 completion report: four-strategy comparison

**Status:** complete, awaiting review. No later stage has started.

**Commits:**
- Stage 1 preserved as tag `stage1-mv-accepted` (`ac2a6c4`).
- Stage 2 code is in `e97f8e8`, `affac44` and `27d9bb0`.
- Results and this report are in `e8cf90b`.

**Label:** all numbers are **SIMULATED**. Inputs are real 2020 CEEW meters (251 homes built from 84 meters) on one synthetic 250 kVA transformer, with modelled EVs and PV, IEX 2024 prices, and the true counterfactual known.

**Reproduce:** `python tools/strategy_compare.py` writes `results/strategy_comparison.json` and `results/strategy_config.json`. The config file stores the seeds, days, EV shares, tariff, engine settings and git commit.

## 1. Strategies

| Strategy | What it knows | What it does |
|---|---|---|
| **Unmanaged** | – | Households and chargers as today: EVs charge on arrival |
| **Tariff-only (synchronised timers)** | Household ToD windows only (solar 09–17 h cheaper, peak 18–23 h dearer). No transformer, feeder or neighbour information | EVs charge if parked in the solar window, wait out the peak, and start **the moment the peak ends**. Pump pre-runs start when the cheap window opens. ACs as used |
| **Tariff-only (diverse timers)** | Same | Each pump pre-runs in its own 30-min slot inside the cheap window; each charger starts at a home-specific time in the hour after the peak. Added after the first run (§6) so the two variants **bound** tariff-only behaviour |
| **Static rules (guarded)** | Fixed local rules (`edge.local_rule_power`), no loading information | Pumps in staggered solar slots. EVs charge as late as possible before departure. **Corrected**: EVs target the energy actually needed at the next departure |
| **SuryaSetu** | Forecast of transformer load; plans hourly; EV plug-in and energy once plugged in | Rolling LP, **unchanged** |
| *Static rules (original)* | as above | Prior results' rule, kept for old vs new: targets tonight's energy even before the morning trip |

**Readiness guard.** Both simple strategies carry the same guard: if the energy still needed by departure can only just be delivered at full power, the charger runs at full power whatever the tariff or rule says. No strategy can lower its peak by leaving vehicles short.

**Identical inputs.** Every strategy uses the same meters, date, weather, prices, EV fleet and each EV's actual plug-in window and energy, PV, warm-up days (4) and evaluation windows. A test (`test_strategies_share_inputs_and_are_reproducible`) checks that only device power differs between strategies.

## 2. Evaluation sets

| Set | Days | EV share | Purpose |
|---|---|---|---|
| Year | 52 (one a week, same as the annual stage) | 15% (default) | Annual means, economics |
| Heavy | 6 heaviest days (same as the EV stage) | 15% | Stress days |
| Heavy, EV 30% | Same 6 days | 30% | Higher EV adoption |

## 3. Results: year (52 days, EV 15%)

| Metric | Unmanaged | Tariff (sync) | Tariff (diverse) | Static (guarded) | **SuryaSetu** | Static (original) |
|---|---|---|---|---|---|---|
| Daily peak cut vs unmanaged, kW (95% CI) | – | **−55.4** (−66, −45) | 7.4 (4.3, 10.4) | 16.0 (14.5, 17.5) | **19.2** (17.9, 20.4) | 16.3 (14.8, 17.8) |
| Peak cut on the 14 days ≥ 80% loading, kW | – | −10.9 | 0.6 | 18.8 | 18.5 | 18.8 |
| Max loading, % of rating | 100.3 | 103.9 | 100.7 | 88.7 | 86.4 | 88.7 |
| Hours above 100% / yr | 1.75 | 8.8 | 1.75 | 0 | 0 | 0 |
| Hours above 80% / yr | 260 | 298 | 225 | 82 | 79 | 81 |
| Insulation loss of life, h/yr | 237 | 213 | 207 | 165 | 166 | 161 |
| Evening window 18–24 h energy, kWh/day | 577 | 495 | 487 | 472 | 484 | 472 |
| Window average reduction (aligned), kW | – | 13.6 | 15.1 | 17.5 | 15.6 | 17.5 |
| Peak-hour reduction (aligned), kW | – | 19.6 | 21.5 | 23.1 | 22.0 | 23.1 |
| Rebound outside window, kWh/day (signed) | – | 90.9 | 100.2 | 114.9 | 94.5 | 104.7 |
| Days with a **new peak** outside the window | – | 52 | 47 | 26 | 9 | 24 |
| Mean height of that new peak above unmanaged, kW | – | 76.3 | 9.5 | 5.9 | 0.9 | 5.7 |
| Load moved into solar hours, kWh/day | – | 60.5 | 62.7 | 62.7 | 42.2 | 60.9 |
| EV energy delivered, kWh/day | 113.4 | 114.8 | 114.7 | 114.5 | 109.3 | 104.4 |
| **EV readiness** (departures with the trip energy) | 100% | 100% | 100% | 100% | 100% | **62.6%** |
| EV energy short at departure, kWh/day | 0 | 0 | 0 | 0 | 0 | **9.9** |
| AC comfort-band use, K·h/day (all ACs) | 0 | 0 | 0 | 0 | **123.8** | 0 |
| Purchase saving at IEX prices, ₹/yr | – | 70,921 | 103,252 | 135,839 | 138,683 | 148,573 |
| ToD revenue given up, ₹/yr | – | 30,041 | 30,414 | 30,414 | 29,969 | 53,158 |
| No-loss credits, ₹/yr | – | 8,822 | 8,704 | 8,704 | 4,743 | 8,703 |
| **DISCOM net, ₹/yr** (see §4) | – | **+32,059** | **+64,134** | −2,279 | **−38,220** | n/a |

**Reading:**
- **Tariff-only with synchronised timers makes the transformer worse.** Every charger and pump timer starts on the tariff boundary, which raises the daily peak by 55 kW on average and pushes the transformer above nameplate 8.8 h/yr. It still reduces the evening window. The new peak lands just outside it.
- **Tariff-only with diverse timers cuts the daily peak only 7.4 kW**, and almost nothing (0.6 kW) on the heavy days, where it matters. It still sets a new post-peak maximum on 47 of 52 days.
- **The guarded static rules deliver most of the transformer benefit:** 16.0 kW, 0 h above nameplate, the same ageing as SuryaSetu, and every EV ready. They have no forecast and no optimiser.
- **SuryaSetu has the highest daily peak cut (19.2 kW) and the fewest new peaks (9 days).** But it reduces the evening window *less* than the static rules (15.6 against 17.5 kW), moves less load into solar hours, and is the only strategy that uses the AC comfort band.

## 4. Economics (year)

Waterfall assumptions are tagged `[ASSUME]` in `economics.py`.

| Strategy | DISCOM kit and opex model | Capex | DISCOM net, ₹/yr |
|---|---|---|---|
| Tariff-only (sync) | Households' own timers under the existing ToD tariff; no DISCOM kit, fee or incentives | ₹0 | **+32,059** |
| Tariff-only (diverse) | Same | ₹0 | **+64,134** |
| Static (guarded) | Same relays, controllers and gateway as SuryaSetu, same incentives (₹99k/yr), no cloud fee | ₹3.89 L | **−2,279** |
| SuryaSetu | Full kit, incentives, cloud ₹12k/yr, 30% fee | ₹3.89 L | **−38,220** (−7,028 before fee) |

On the year, **the zero-capex tariff options earn the DISCOM more than either controlled option**. The controlled options are dragged down by the ₹99k/yr of assumed incentives (Stage 1 audit, F3). Upgrade-deferral value is zero in every case, because the unmanaged transformer is above nameplate for only 1.75 h/yr, under the 2 h rule.

Heavy-day economics in `strategy_comparison.json` annualise the 6 heaviest days as if every day were like them. They are a stress view, not an annual figure.

## 5. Incremental benefit of SuryaSetu

Paired per-day differences, SuryaSetu minus comparator, with bootstrap 95% CI. Positive means better for SuryaSetu.

| Comparator | Set | Daily peak cut, kW | Window average reduction, kW | Peak-hour reduction, kW | Lower new peak outside window, kW | Purchase saving, ₹/day |
|---|---|---|---|---|---|---|
| **Tariff (diverse)** | Year | **+11.8** (9.6, 14.1), 46/52 days | +0.5 (0.3, 0.7) | +0.5 (−0.5, 1.8) | +8.6 (7.2, 9.9) | +97 (66, 130) |
| Tariff (diverse) | Heavy | +14.7 (10.5, 18.3), 6/6 | +1.4 (0.8, 1.9) | +3.3 (1.4, 5.3) | +10.3 | +186 (82, 280) |
| Tariff (diverse) | Heavy, EV 30% | +31.0 (27.2, 34.6), 6/6 | +2.4 (0.9, 3.6) | +2.5 (−0.2, 5.4) | +17.2 | +343 (227, 455) |
| Tariff (sync) | Year | +74.6 (63.7, 85.9), 52/52 | +2.0 (1.7, 2.2) | +2.5 (0.7, 4.5) | +75.4 | +186 (152, 219) |
| **Static (guarded)** | Year | **+3.2** (1.6, 4.8), 31/52 | **−2.0** (−2.2, −1.8), 0/52 | −1.1 (−1.4, −0.7) | +5.0 (3.0, 6.9) | +8 (−11, 29) |
| Static (guarded) | Heavy | +2.5 (−1.6, 7.2), 3/6 | −1.1 | +2.6 (0.8, 4.7) | +0.5 | −7 (−27, 11) |
| Static (guarded) | Heavy, EV 30% | +7.4 (−1.7, 15.4), 4/6 | −2.0 | +2.1 (−0.3, 4.9) | +0.6 | +11 (−33, 54) |

**What this means:**
- SuryaSetu's advantage over tariff-only comes almost entirely from **not creating the post-peak rebound peak**, not from moving more energy out of the evening (window reduction +0.5 kW). It grows with EV adoption: +11.8 kW at 15%, +31 kW on heavy days at 30%.
- **Against a transformer-unaware set of fixed local rules that also stagger pumps and charge EVs as late as possible, SuryaSetu's increment is small:** +3.2 kW on the year (CI 1.6–4.8). On heavy days it is not statistically distinguishable from zero with 6 days.
- So the defensible claim is about **coordination, not optimisation**: staggering and deferring flexible load avoids the synchronisation that a tariff alone creates. The forecasting and LP add a little peak reduction and fewer rebound peaks, at the cost of AC comfort-band use and a cloud fee.

## 6. Old versus new

| | Old (`results/p_annual.json`, 26 Nov) | New (this run, same 52 days) |
|---|---|---|
| SuryaSetu daily peak cut | 19.197 kW | **19.197 kW** (identical: reproduced) |
| Static rules (original) | 16.283 kW, EV shortfall not reported in the headline | **16.283 kW** (identical), with EV readiness 62.6% and 9.9 kWh/day short reported |
| Static rules (guarded, corrected) | – | 16.04 kW, readiness 100% |
| Tariff-only (sync / diverse) | – (comparator missing) | −55.4 / 7.4 kW |
| SuryaSetu increment over the best transformer-unaware option | Reported as 19.2 − 16.3 = 2.9 kW over rules that left EVs short | **+3.2 kW** over guarded rules that meet every EV need; +11.8 kW over diverse tariff-only |

**First run against final run.** The first comparison (`strategy_comparison_v1.json`) had only the synchronised tariff variant, which made SuryaSetu's increment over tariff-only look like +74.6 kW. That rested on my assumption that every household timer starts on the tariff boundary. The diverse variant was added so that a pessimistic comparator would not inflate the increment. The values shared by both runs are identical.

## 7. Tests

**47 passed.** That is the 38 from Stages 0 and 1, plus 9 new in `tests/test_strategies.py`:
- EV target switches at departure; readiness guard fires only when needed;
- tariff-only waits out the peak and starts when it ends; the diverse variant spreads starts over the hour after the peak;
- the corrected static rule keeps charging where the original stops (the 9.9 kWh/day cause);
- both tariff variants are **independent of transformer rating** (same schedule at 250 or 60 kVA);
- simple strategies never leave more EV energy unmet than unmanaged;
- strategies share inputs and are reproducible run to run.

**Existing modes** (baseline, offline, suryasetu): bit-identical to the Stage 0 baseline commit on a chained demo day, re-checked after the Stage 2 changes.

## 8. Files changed

| File | Change |
|---|---|
| `suryasetu/strategies.py` | **New.** Tariff-only rules (sync and diverse), guarded static rules, EV target, readiness guard |
| `suryasetu/simulate.py` | New modes `tariff`, `tariff_diverse`, `static_guarded`. Existing modes unchanged |
| `tools/strategy_compare.py` | **New.** Harness, summaries, paired increments, economics, stored config |
| `tests/test_strategies.py` | **New.** 9 tests |
| `results/strategy_comparison.json`, `results/strategy_config.json` | **New.** Final results and configuration |
| `results/strategy_comparison_v1.json`, `results/strategy_config_v1.json` | **New.** First run, kept for the audit trail |
| `docs/STAGE2_STRATEGY_REPORT.md`, `docs/REPORTING_UPDATE_PROPOSAL.md` | **New.** This report and the proposed reporting update |

**Not changed:** `optimiser.py`, `edge.local_rule_power` (the original rule), `mv.py`, `mv_design.py`, input data, default scenario parameters, and all earlier results files.

## 9. Limitations

1. **One synthetic transformer and one year** (2020 lockdown loads). The loading level is set by the sizing rule (audit finding). Results do not transfer to a feeder or another DISCOM without re-running.
2. **Tariff-only is modelled, not observed.** Real timer behaviour lies somewhere between the two variants, and actual Indian ToD response is unmeasured (Stage 0 research). The sync/diverse bound is wide (−55 to +7 kW).
3. **The static rules use the same hardware as SuryaSetu.** Their benefit is not free: they need relays and EV controllers. What they lack is the forecast, the optimiser and the cloud.
4. **EV behaviour is modelled.** Sessions are stochastic, but parameters are assumed, not taken from Indian charging data. Readiness is checked against each day's modelled trip energy.
5. **Small heavy-day samples** (6 days): CIs are wide and several increments include zero.
6. **Economics hinge on assumptions:** ₹99k/yr incentives, 30% fee, no deferral value at this loading, and IEX 2024 prices joined to 2020 loads. The tariff-only economics assume households need no incentive to set timers.
7. **AC comfort-band use** is a SuryaSetu-only cost that is not priced. Household acceptance is unvalidated.
8. **Peak metrics.** "Daily peak cut" compares two full simulated profiles of the same day, which is valid in simulation. In the field it needs the Stage 1 M&V designs, which cannot certify a single day at transformer level.
9. **No feeder or network effects:** no voltage, phases or coupling between transformers. That is Stage 4, not yet authorised.
