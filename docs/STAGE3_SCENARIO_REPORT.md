# Stage 3 — Explicit scenario inputs and transformer-loading sensitivity

**Status:** complete, awaiting review. The full-feeder extension (Stage 4) has not been started.
**Repository:** `suryasetu_c03`, branch `main`.

| Commit | What it contains |
|---|---|
| `42b42c8` | Scenario schema, catalogue, engine inputs, tests |
| `0b81e46` | Resumable sweep. This is the commit that produced the results; the working tree was clean. |
| `245ecb7` | Sweep results and the M&V diagnostic |
| This report | Commit hash in the review message |

**Labels.** Every number below is **SIMULATED**. The simulation uses three kinds of input:
- REAL CEEW 2020 household meter data (84 meters);
- REAL NASA POWER 2020 weather;
- REAL IEX 2024 day-ahead prices.

The EV fleet, PV systems, device controllers, enrolment and the transformer itself are **MODELLED**. Money values are **ESTIMATED** before programme costs. Nothing here comes from a field trial or a customer.

---

## 1. What changed

**No sizing rule.** The old `setup()` called `realdt.size_homes`, which picked the number of homes that pushed the worst block to 98% of 250 kVA. That call has been removed. The number of homes is now an input, set either as `n_homes` or as `homes_per_kva × rating_kva`. Transformer loading is an output:

> loading = |net kW| / power factor / rating kVA

It is calculated for every 15-minute block of the simulated load. A test confirms that a scenario file containing a `target_loading` field is rejected. `size_homes` is kept only to document how 251 was first chosen.

**Documented schema.** `suryasetu/scenario.py` defines the `Scenario` dataclass. Its docstring describes the schema, and `validate()` checks the ranges. Inputs are grouped as follows.

| Group | Inputs |
|---|---|
| Transformer | `rating_kva`, `power_factor` |
| Households | `n_homes` or `homes_per_kva`, `assignment` (cycle or resample), `shift_max_days`, `scale_bound`, `jitter_blocks` |
| EV | `ev_share`, `ev_e3w_share`, charger kW (e-2W, e-3W), energy need ranges (kWh), arrival window, `ev_depart_h` |
| PV | `pv_share`, `pv_kwp`, `pv_derate` |
| Flexible appliances | `flex_ac`, `flex_pump`, `burst_share` |
| Participation | `enrolment` |
| Operating assumptions | `temp_offset_c`, `price_year` |
| Seeds | assignment, EV fleet, enrolment, diversity |

Each scenario is stored as JSON in `scenarios/`. Loading a file rejects unknown fields. The simulation functions contain no scenario selection: `run_prototype.setup()` loads whichever scenario `SURYASETU_SCENARIO` names, and defaults to `original_dt4417`.

**Non-participants keep today's behaviour under every strategy.** In Stage 2 this applied only under SuryaSetu. It now also applies under tariff-only and static rules, so enrolment is compared fairly. A test checks this.

**Engine inputs.** Constants in `realdt.py` that used to be fixed are now `RealDT` and `build()` parameters. They include PV kWp and derate, departure time, EV specification, flexible-device flags, burst share, temperature offset, and per-home scale and roll. Every default equals the old constant.

## 2. The original configuration is reproducible

`scenarios/original_dt4417.json` sets 250 kVA, power factor 0.8, 251 homes (1.004 homes/kVA), cycle assignment, EV 15%, PV 15%, full enrolment and the original seeds. It was checked against the accepted results in three ways:

- **Build and unmanaged year:** compared with the Stage 2 commit (`58db721`). Household-to-meter picks, PV homes, EV fleet, and the unmanaged net load on all 366 days are **bit-for-bit identical**. The SuryaSetu demo day and a static-rules day are also identical.
- **Accepted results file:** compared with `results/strategy_comparison.json`. All 32 sampled days × 4 strategies (128 strategy-days) give **identical peak kW**, with a maximum difference of 0.
- **Headline numbers:** on the 26-day sample, SuryaSetu cuts the daily peak by 19.5 kW, against 19.2 kW in the accepted 366-day Stage 2 run. Static (guarded) gives 15.9 against 16.0. SuryaSetu's lead over static is +3.6 kW [1.6, 5.7], against +3.2 kW [1.6, 4.8] accepted.

The calculated worst block over the full year is **100.3%**. The old sizing rule targeted 98% on the 40 heaviest days. One block in the full year goes just over 100%.

## 3. The 84 meters behind 251 households

There are 251 households but only 84 real meters. Under `cycle` assignment, each meter is used once, and then 167 further homes reuse a meter shifted 1–7 days earlier. **The 251 homes are therefore not 251 independent measured households.** A repeated home has the same appliance mix and the same habits as its source meter on a nearby day. This probably overstates how often peaks coincide.

Every result records this through `provenance` (homes, real_meters, repeats). 32.3% of meter-days in the source data are dead or imputed.

`diversity_resample` is a sensitivity test, not evidence that the homes are independent. It draws the 84 meters with replacement, scales each home's load by a bounded factor in [0.85, 1.15], and shifts it in time by up to ±30 minutes. With that extra diversity:
- the unmanaged worst block falls from 100.3% to 97.6%;
- hours above 80% fall from 235 to 173 per year.

Peak coincidence is therefore somewhat sensitive to how repeats are built. The direction of the strategy results does not change: SuryaSetu leads static rules by +4.1 kW [1.5, 7.1].

## 4. Unmanaged transformer loading by scenario (full calculated year, 366 days)

Each scenario changes one factor from the original. Nothing forces an overload; these loadings are what the inputs produce.

| Scenario | Homes | Homes/kVA | EV homes | PV homes | Enrolled | Max % | Mean % | Mean daily max % | h>80 | h>90 | h>100 | Days peak>100% | Peak 18–22 share |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| original_dt4417 | 251 | 1.00 | 38 | 38 | 142 | 100.3 | 30.9 | 59.1 | 234.8 | 34.5 | 0.25 | 1 | 63% |
| density_low | 150 | 0.60 | 22 | 22 | 88 | 58.1 | 18.1 | 33.9 | 0.0 | 0.0 | 0.00 | 0 | 58% |
| density_high | 325 | 1.30 | 49 | 49 | 183 | 126.8 | 39.6 | 75.0 | 1057.8 | 673.8 | 291.50 | 103 | 62% |
| ev_low | 251 | 1.00 | 13 | 38 | 129 | 91.9 | 29.3 | 52.2 | 97.2 | 1.5 | 0.00 | 0 | 57% |
| ev_high | 251 | 1.00 | 75 | 38 | 164 | 111.5 | 33.0 | 69.2 | 479.0 | 186.2 | 24.00 | 26 | 73% |
| pv_low | 251 | 1.00 | 38 | 13 | 142 | 100.3 | 35.8 | 59.1 | 234.8 | 34.5 | 0.25 | 1 | 63% |
| pv_high | 251 | 1.00 | 38 | 100 | 142 | 100.3 | 34.1 | 67.7 | 262.5 | 34.8 | 0.25 | 1 | 24% |
| enrol_25 | 251 | 1.00 | 38 | 38 | 36 | 100.3 | 30.9 | 59.1 | 234.8 | 34.5 | 0.25 | 1 | 63% |
| enrol_50 | 251 | 1.00 | 38 | 38 | 71 | 100.3 | 30.9 | 59.1 | 234.8 | 34.5 | 0.25 | 1 | 63% |
| diversity_resample | 251 | 1.00 | 38 | 38 | 145 | 97.6 | 29.6 | 57.2 | 172.5 | 14.5 | 0.00 | 0 | 67% |

How to read the loading table:
- **Homes per kVA moves loading the most:** 0.6 → 58%, 1.0 → 100%, 1.3 → 127%. At 1.3 homes/kVA the transformer is above rating for 292 h/yr, on 103 days.
- **EV share** at 5%, 15% and 30% gives 92%, 100% and 112%. At 30% EVs, the evening share of daily peaks rises from 63% to 73%.
- **Rooftop PV leaves the evening maximum unchanged** (100.3%), because the evening peak comes after sunset. At 40% PV, midday reverse flow reaches −181 kW, about 90% of rating. Reverse flow is the day's largest loading on 156 days, and hours above 80% rise from 235 to 263. Only 24% of daily maxima still fall between 18:00 and 22:00. This is a different stress from the evening peak (see limitations).
- **Enrolment does not change the unmanaged load**, as expected. It changes only the number of controllable homes: 142 at 100% enrolment, 71 at 50%, 36 at 25%.

## 5. Four strategies on identical inputs

**Method.** Within each scenario, all four strategies run on exactly the same inputs: homes, weather, EV arrivals and needs, prices, seeds and enrolment mask. The engine settings match Stage 2: replanning every hour, 4 warm-up days, and a persistence forecast.

**Sample.** There are 32 days per scenario:
- 26 fortnightly days of 2020, scaled up to annual hours by 366/26;
- the 6 heaviest days of the original scenario, from `p_ev.json`, reported separately.

**Definitions.**
- *Daily peak cut*: the unmanaged daily maximum minus the strategy's daily maximum, averaged over the 26 days. Brackets give a 95% bootstrap CI.
- *New peak*: the strategy's maximum outside the 18:00–24:00 window exceeds the unmanaged evening peak.
- *Rebound* and *solar added*: Stage 1 signed energy metrics.

**Readiness.** EV readiness is the share of EVs holding their required energy at departure. It is 100% for every strategy in every scenario, so the Stage 2 readiness guard holds under all inputs.

### 5.1 Per-scenario results


#### original_dt4417
| Strategy | Max % | h>80/yr | h>90/yr | h>100/yr | Daily peak cut kW [95% CI] | Heavy-6 cut | New-peak days /32 | New peak kW (when present) | Median new-peak hour | EV ready % | Window cut kW | Rebound kWh/d | Solar added kWh/d |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Unmanaged | 100.3 | 242 | 60 | 0.0 | 0.0 [0.0, 0.0] | 0.0 | 0 | 0.0 | – | 100.0 | 0.0 | 0 | 0 |
| Tariff (diverse) | 100.7 | 214 | 49 | 3.5 | 6.7 [2.5, 11.2] | 11.3 | 24 | 10.9 | 0.00 | 100.0 | 15.1 | 100 | 63 |
| Static (guarded) | 88.7 | 109 | 0 | 0.0 | 15.9 [14.0, 17.6] | 23.6 | 13 | 11.3 | 6.00 | 100.0 | 17.5 | 115 | 63 |
| SuryaSetu | 86.9 | 95 | 0 | 0.0 | 19.5 [17.8, 21.2] | 26.0 | 5 | 3.7 | 2.75 | 100.0 | 15.6 | 95 | 43 |

#### density_low
| Strategy | Max % | h>80/yr | h>90/yr | h>100/yr | Daily peak cut kW [95% CI] | Heavy-6 cut | New-peak days /32 | New peak kW (when present) | Median new-peak hour | EV ready % | Window cut kW | Rebound kWh/d | Solar added kWh/d |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Unmanaged | 56.4 | 0 | 0 | 0.0 | 0.0 [0.0, 0.0] | 0.0 | 0 | 0.0 | – | 100.0 | 0.0 | 0 | 0 |
| Tariff (diverse) | 58.3 | 0 | 0 | 0.0 | 3.2 [1.0, 5.5] | 2.1 | 22 | 6.7 | 0.00 | 100.0 | 7.3 | 49 | 28 |
| Static (guarded) | 52.9 | 0 | 0 | 0.0 | 7.3 [5.9, 8.6] | 8.0 | 15 | 5.8 | 5.75 | 100.0 | 8.8 | 57 | 28 |
| SuryaSetu | 52.7 | 0 | 0 | 0.0 | 9.1 [7.8, 10.2] | 9.1 | 8 | 2.1 | 2.75 | 100.0 | 7.8 | 47 | 18 |

#### density_high
| Strategy | Max % | h>80/yr | h>90/yr | h>100/yr | Daily peak cut kW [95% CI] | Heavy-6 cut | New-peak days /32 | New peak kW (when present) | Median new-peak hour | EV ready % | Window cut kW | Rebound kWh/d | Solar added kWh/d |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Unmanaged | 126.8 | 1077 | 688 | 301.8 | 0.0 [0.0, 0.0] | 0.0 | 0 | 0.0 | – | 100.0 | 0.0 | 0 | 0 |
| Tariff (diverse) | 127.2 | 976 | 628 | 287.8 | 8.7 [3.4, 14.2] | 13.8 | 23 | 13.5 | 0.00 | 100.0 | 19.1 | 128 | 81 |
| Static (guarded) | 113.7 | 983 | 488 | 168.5 | 19.2 [16.7, 21.4] | 26.1 | 13 | 13.5 | 6.00 | 100.0 | 22.3 | 146 | 81 |
| SuryaSetu | 114.2 | 912 | 442 | 112.3 | 24.0 [21.8, 26.1] | 26.2 | 7 | 4.5 | 2.50 | 100.0 | 19.1 | 118 | 56 |

#### ev_low
| Strategy | Max % | h>80/yr | h>90/yr | h>100/yr | Daily peak cut kW [95% CI] | Heavy-6 cut | New-peak days /32 | New peak kW (when present) | Median new-peak hour | EV ready % | Window cut kW | Rebound kWh/d | Solar added kWh/d |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Unmanaged | 91.9 | 116 | 7 | 0.0 | 0.0 [0.0, 0.0] | 0.0 | 0 | 0.0 | – | 100.0 | 0.0 | 0 | 0 |
| Tariff (diverse) | 93.2 | 112 | 7 | 0.0 | 4.7 [2.6, 6.7] | 7.7 | 17 | 4.3 | 0.00 | 100.0 | 6.3 | 45 | 40 |
| Static (guarded) | 88.7 | 84 | 0 | 0.0 | 7.3 [6.2, 8.3] | 9.0 | 6 | 4.0 | 5.62 | 100.0 | 7.2 | 50 | 40 |
| SuryaSetu | 86.9 | 84 | 0 | 0.0 | 7.0 [6.0, 8.0] | 10.7 | 1 | 2.9 | 3.00 | 100.0 | 5.9 | 39 | 21 |

#### ev_high
| Strategy | Max % | h>80/yr | h>90/yr | h>100/yr | Daily peak cut kW [95% CI] | Heavy-6 cut | New-peak days /32 | New peak kW (when present) | Median new-peak hour | EV ready % | Window cut kW | Rebound kWh/d | Solar added kWh/d |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Unmanaged | 111.5 | 460 | 204 | 21.1 | 0.0 [0.0, 0.0] | 0.0 | 0 | 0.0 | – | 100.0 | 0.0 | 0 | 0 |
| Tariff (diverse) | 109.4 | 407 | 144 | 38.6 | 8.4 [3.0, 14.1] | 13.1 | 26 | 22.0 | 0.00 | 100.0 | 27.5 | 178 | 94 |
| Static (guarded) | 92.6 | 211 | 4 | 0.0 | 22.0 [18.7, 25.1] | 36.7 | 20 | 18.3 | 5.62 | 100.0 | 32.0 | 206 | 94 |
| SuryaSetu | 90.9 | 172 | 0 | 0.0 | 32.2 [29.1, 35.4] | 44.1 | 13 | 9.4 | 2.75 | 100.0 | 28.9 | 172 | 74 |

#### pv_low
| Strategy | Max % | h>80/yr | h>90/yr | h>100/yr | Daily peak cut kW [95% CI] | Heavy-6 cut | New-peak days /32 | New peak kW (when present) | Median new-peak hour | EV ready % | Window cut kW | Rebound kWh/d | Solar added kWh/d |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Unmanaged | 100.3 | 242 | 60 | 0.0 | 0.0 [0.0, 0.0] | 0.0 | 0 | 0.0 | – | 100.0 | 0.0 | 0 | 0 |
| Tariff (diverse) | 100.7 | 214 | 49 | 3.5 | 5.6 [1.8, 9.6] | 11.3 | 21 | 11.0 | 0.50 | 100.0 | 15.1 | 100 | 63 |
| Static (guarded) | 88.7 | 109 | 0 | 0.0 | 14.8 [12.6, 16.8] | 23.6 | 12 | 7.1 | 6.62 | 100.0 | 17.5 | 115 | 63 |
| SuryaSetu | 86.8 | 98 | 0 | 0.0 | 18.1 [16.2, 19.8] | 25.6 | 3 | 4.6 | 3.00 | 100.0 | 15.6 | 96 | 41 |

#### pv_high
| Strategy | Max % | h>80/yr | h>90/yr | h>100/yr | Daily peak cut kW [95% CI] | Heavy-6 cut | New-peak days /32 | New peak kW (when present) | Median new-peak hour | EV ready % | Window cut kW | Rebound kWh/d | Solar added kWh/d |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Unmanaged | 100.3 | 253 | 60 | 0.0 | 0.0 [0.0, 0.0] | 0.0 | 0 | 0.0 | – | 100.0 | 0.0 | 0 | 0 |
| Tariff (diverse) | 100.7 | 214 | 49 | 3.5 | 6.8 [2.5, 11.3] | 11.3 | 25 | 11.3 | 0.00 | 100.0 | 15.1 | 100 | 63 |
| Static (guarded) | 88.7 | 109 | 0 | 0.0 | 16.3 [14.5, 17.9] | 23.6 | 13 | 12.8 | 6.00 | 100.0 | 17.5 | 115 | 63 |
| SuryaSetu | 86.9 | 91 | 0 | 0.0 | 19.7 [18.0, 21.5] | 25.1 | 5 | 2.7 | 2.75 | 100.0 | 15.7 | 96 | 45 |

#### enrol_25
| Strategy | Max % | h>80/yr | h>90/yr | h>100/yr | Daily peak cut kW [95% CI] | Heavy-6 cut | New-peak days /32 | New peak kW (when present) | Median new-peak hour | EV ready % | Window cut kW | Rebound kWh/d | Solar added kWh/d |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Unmanaged | 100.3 | 242 | 60 | 0.0 | 0.0 [0.0, 0.0] | 0.0 | 0 | 0.0 | – | 100.0 | 0.0 | 0 | 0 |
| Tariff (diverse) | 96.7 | 225 | 35 | 0.0 | 5.7 [3.8, 7.3] | 8.0 | 21 | 5.3 | 0.00 | 100.0 | 5.4 | 34 | 16 |
| Static (guarded) | 95.3 | 175 | 21 | 0.0 | 7.4 [6.5, 8.2] | 8.0 | 5 | 5.9 | 6.50 | 100.0 | 6.2 | 39 | 16 |
| SuryaSetu | 94.5 | 186 | 21 | 0.0 | 7.4 [6.6, 8.1] | 7.7 | 0 | 0.0 | – | 100.0 | 5.7 | 34 | 11 |

#### enrol_50
| Strategy | Max % | h>80/yr | h>90/yr | h>100/yr | Daily peak cut kW [95% CI] | Heavy-6 cut | New-peak days /32 | New peak kW (when present) | Median new-peak hour | EV ready % | Window cut kW | Rebound kWh/d | Solar added kWh/d |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Unmanaged | 100.3 | 242 | 60 | 0.0 | 0.0 [0.0, 0.0] | 0.0 | 0 | 0.0 | – | 100.0 | 0.0 | 0 | 0 |
| Tariff (diverse) | 98.1 | 197 | 32 | 0.0 | 7.3 [4.8, 9.5] | 12.2 | 20 | 5.5 | 0.00 | 100.0 | 7.6 | 52 | 32 |
| Static (guarded) | 92.1 | 140 | 7 | 0.0 | 11.2 [10.3, 12.1] | 13.2 | 7 | 7.5 | 6.50 | 100.0 | 9.0 | 60 | 32 |
| SuryaSetu | 91.6 | 137 | 7 | 0.0 | 11.0 [10.1, 11.8] | 12.7 | 0 | 0.0 | – | 100.0 | 8.2 | 51 | 22 |

#### diversity_resample
| Strategy | Max % | h>80/yr | h>90/yr | h>100/yr | Daily peak cut kW [95% CI] | Heavy-6 cut | New-peak days /32 | New peak kW (when present) | Median new-peak hour | EV ready % | Window cut kW | Rebound kWh/d | Solar added kWh/d |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Unmanaged | 93.8 | 225 | 14 | 0.0 | 0.0 [0.0, 0.0] | 0.0 | 0 | 0.0 | – | 100.0 | 0.0 | 0 | 0 |
| Tariff (diverse) | 93.4 | 144 | 28 | 0.0 | 9.2 [5.4, 12.9] | 6.2 | 24 | 10.1 | 0.00 | 100.0 | 15.0 | 99 | 62 |
| Static (guarded) | 83.2 | 35 | 0 | 0.0 | 15.2 [12.6, 17.5] | 21.6 | 14 | 12.1 | 6.12 | 100.0 | 17.4 | 114 | 62 |
| SuryaSetu | 83.6 | 42 | 0 | 0.0 | 19.3 [17.8, 20.6] | 21.3 | 6 | 3.5 | 3.62 | 100.0 | 15.5 | 94 | 44 |

### 5.2 Sensitivity: when does optimisation beat simple rules?

The table below gives paired differences in daily peak cut on the 26 fortnightly days, with 95% bootstrap CIs. DISCOM value is purchase-cost value before programme costs (ESTIMATED), listed for SuryaSetu / Static (guarded) / Tariff (diverse).

| Scenario | SuryaSetu − Static (guarded) kW [95% CI] | SuryaSetu − Tariff (diverse) kW [95% CI] | Heavy-6: SuryaSetu − Static | DISCOM value Rs/yr S/St/T |
|---|---|---|---|---|
| original_dt4417 | 3.6 [1.6, 5.7] | 12.8 [9.6, 15.8] | 2.5 | 101k / 92k / 63k |
| density_low | 1.8 [0.6, 3.0] | 5.9 [4.3, 7.4] | 1.1 | 53k / 50k / 33k |
| density_high | 4.8 [2.7, 7.3] | 15.3 [11.3, 19.2] | 0.1 | 124k / 119k / 81k |
| ev_low | -0.2 [-1.0, 0.6] | 2.4 [0.8, 4.0] | 1.7 | 39k / 45k / 36k |
| ev_high | 10.2 [5.8, 14.6] | 23.8 [19.6, 28.2] | 7.4 | 190k / 162k / 109k |
| pv_low | 3.3 [1.6, 5.2] | 12.5 [9.0, 15.9] | 2.1 | 100k / 92k / 63k |
| pv_high | 3.5 [1.7, 5.3] | 12.9 [9.6, 16.1] | 1.6 | 100k / 92k / 63k |
| enrol_25 | 0.0 [-0.3, 0.4] | 1.7 [0.5, 3.0] | -0.3 | 35k / 32k / 22k |
| enrol_50 | -0.2 [-0.7, 0.3] | 3.7 [1.7, 5.9] | -0.5 | 51k / 46k / 30k |
| diversity_resample | 4.1 [1.5, 7.1] | 10.2 [7.6, 12.7] | -0.3 | 100k / 91k / 63k |

What the sensitivity shows:

1. **SuryaSetu's lead over simple rules grows with stress.** The lead over guarded static rules is:

   | Condition | SuryaSetu lead over static rules |
   |---|---|
   | 0.6 homes/kVA | +1.8 kW |
   | Original | +3.6 kW |
   | 1.3 homes/kVA | +4.8 kW |
   | 30% EVs | +10.2 kW [5.8, 14.6] |

   SuryaSetu's main advantage is fewer new peaks outside the evening window. With 30% EVs, static rules create a new peak on 20 of 32 days, averaging 18.3 kW when it happens. SuryaSetu does so on 13 days, averaging 9.4 kW. Only SuryaSetu keeps the 30%-EV transformer below 90% loading on the sample days.

2. **Sometimes there is no advantage.** At 5% EVs (−0.2 kW [−1.0, 0.6]), and at 25% or 50% enrolment (0.0 and −0.2 kW), SuryaSetu and static rules are statistically the same. When few devices can move, both strategies use all the flexibility there is. At low EV penetration or partial enrolment, a simple rule set is the honest recommendation.

3. **Tariff-only makes overloads worse.** Even with diverse timers, a tariff-only approach clusters EV charging after 23:00. It creates a new peak (median hour 00:00) on 17–26 of 32 days. In the original scenario, hours above 100% rise from 0 to 3.5 per year. At 30% EVs they rise from 21 to 39. Its evening-window cut is real (15 kW), but its daily peak cut is the smallest of the three, at 6.7 kW.

4. **Flexibility alone cannot fix 1.3 homes/kVA.** SuryaSetu cuts hours above 100% from 302 to 112 per year. The best result is still 114% of rating: SuryaSetu 114.2%, static rules 113.7%. At that density the transformer needs reinforcement or load transfer. Demand flexibility can only defer it.

5. **Rooftop PV barely changes the strategy comparison** (+3.3 to +3.5 kW lead). The optimiser objective was not changed, as instructed, and it does not target midday reverse flow. At 40% PV, the hours above 80% that remain under SuryaSetu (91 h/yr) are partly midday export.

6. **Solar shifting is lower under SuryaSetu:** 43 kWh/day, against 63 kWh/day for static and tariff, because SuryaSetu pre-runs pumps only when the plan needs it. Rebound is also lower: 95 kWh/day, against 115 for static.

## 6. M&V estimates and their uncertainty

The Stage 1 event-day method was applied without change, treating every one of the 32 sampled days as an event day. It reports the evening-window average reduction (kW).

| Scenario | Strategy | Campaign est kW | 90% CI | Truth | Covered | Per-day cov % | Per-day width |
|---|---|---|---|---|---|---|---|
| original_dt4417 | Tariff (diverse) | 13.2 | [10.3, 13.9] | 15.2 | no | 75 | 25.5 |
| original_dt4417 | Static (guarded) | 15.7 | [12.8, 16.4] | 17.6 | no | 75 | 25.5 |
| original_dt4417 | SuryaSetu | 13.9 | [11.1, 14.7] | 15.9 | no | 75 | 25.5 |
| density_low | Tariff (diverse) | 6.8 | [5.2, 7.2] | 7.4 | no | 81 | 14.9 |
| density_low | Static (guarded) | 8.3 | [6.7, 8.7] | 8.9 | no | 81 | 14.9 |
| density_low | SuryaSetu | 7.3 | [5.7, 7.7] | 7.9 | no | 81 | 14.9 |
| density_high | Tariff (diverse) | 17.0 | [13.2, 18.2] | 19.3 | no | 84 | 33.5 |
| density_high | Static (guarded) | 20.1 | [16.3, 21.3] | 22.4 | no | 84 | 33.5 |
| density_high | SuryaSetu | 16.9 | [13.1, 18.1] | 19.2 | no | 84 | 33.5 |
| ev_low | Tariff (diverse) | 4.4 | [1.7, 5.1] | 6.4 | no | 81 | 25.6 |
| ev_low | Static (guarded) | 5.3 | [2.6, 6.0] | 7.3 | no | 81 | 25.6 |
| ev_low | SuryaSetu | 4.1 | [1.4, 4.8] | 6.1 | no | 81 | 25.6 |
| ev_high | Tariff (diverse) | 25.8 | [22.9, 26.6] | 27.6 | no | 78 | 26.0 |
| ev_high | Static (guarded) | 30.3 | [27.4, 31.1] | 32.1 | no | 78 | 26.0 |
| ev_high | SuryaSetu | 27.4 | [24.5, 28.2] | 29.3 | no | 78 | 26.0 |
| pv_low | Tariff (diverse) | 13.2 | [10.3, 13.9] | 15.2 | no | 75 | 25.5 |
| pv_low | Static (guarded) | 15.7 | [12.8, 16.4] | 17.6 | no | 75 | 25.5 |
| pv_low | SuryaSetu | 13.9 | [11.1, 14.7] | 15.9 | no | 75 | 25.5 |
| pv_high | Tariff (diverse) | 13.2 | [10.3, 13.9] | 15.2 | no | 75 | 25.4 |
| pv_high | Static (guarded) | 15.7 | [12.8, 16.4] | 17.6 | no | 75 | 25.4 |
| pv_high | SuryaSetu | 14.0 | [11.1, 14.7] | 15.9 | no | 75 | 25.4 |
| enrol_25 | Tariff (diverse) | 3.4 | [0.6, 4.2] | 5.4 | no | 75 | 25.5 |
| enrol_25 | Static (guarded) | 4.2 | [1.4, 5.0] | 6.2 | no | 75 | 25.5 |
| enrol_25 | SuryaSetu | 3.8 | [0.9, 4.5] | 5.7 | no | 75 | 25.5 |
| enrol_50 | Tariff (diverse) | 5.7 | [2.8, 6.4] | 7.7 | no | 75 | 25.5 |
| enrol_50 | Static (guarded) | 7.1 | [4.2, 7.8] | 9.0 | no | 75 | 25.5 |
| enrol_50 | SuryaSetu | 6.3 | [3.4, 7.0] | 8.3 | no | 75 | 25.5 |
| diversity_resample | Tariff (diverse) | 13.6 | [10.7, 14.9] | 15.1 | no | 88 | 27.9 |
| diversity_resample | Static (guarded) | 16.1 | [13.1, 17.4] | 17.6 | no | 88 | 27.9 |
| diversity_resample | SuryaSetu | 14.2 | [11.3, 15.5] | 15.7 | no | 88 | 27.9 |

**Finding: the campaign interval misses the true effect in every scenario.** It always falls about 2 kW below the truth.

`tools/scenario_mv_check.py` (results in `results/scenario_mv_check.json`) explains why:

| Day type | Mean error | Days inside their 90% interval |
|---|---|---|
| 26 fortnightly days | −0.3 to +0.7 kW | 85–92% |
| 6 heavy days | −5 to −15 kW | 33–67% |

On the fortnightly days, the campaign interval computed on those days alone contains the truth in **all 10 scenarios**. The heavy days were chosen because they are the year's most loaded days. The weather-regression baseline under-predicts such days (regression to the mean), so it **under-credits** the effect.

This error is conservative for a DISCOM, since it pays out less than was delivered. But it is unfair to the aggregator on exactly the days that matter most. A DISCOM calls events on its hottest, heaviest days, so the Stage 1 coverage figure (90.7%) does not carry over to an event calendar weighted towards heavy days.

As instructed, the M&V method has **not** been modified. A fix would need its own review: for example, a same-day adjustment from pre-event hours, or a baseline that accounts for how event days are selected. It is listed as an open item.

## 7. Tests

`pytest tests -p no:cacheprovider`: **77 passed** (47 existing + 30 new in `tests/test_scenario.py`).

The new tests cover:
- **Default scenario:** the default equals the stored `original_dt4417.json`.
- **Validation:** 17 invalid inputs are rejected, including a bad rating, power factor, home count, both or neither home-count inputs, shares outside [0, 1], an unknown assignment, out-of-range diversity settings, inverted ranges, arrival and departure windows, and an unsupported price year.
- **Scenario files:** JSON round trip; unknown fields rejected, including `target_loading`. Every catalogue file changes at most 3 fields from the original, and none sets a loading.
- **Loading formula:** worked example; doubling the rating halves the loading.
- **Non-participants:** they keep baseline device behaviour under tariff (diverse), static (guarded) and original static rules.
- **Real-data tests:**
  - the original scenario reproduces the original build, including picks, PV, EVs and net load on 3 dates;
  - homes per kVA of 0.6 < 1.0 < 1.3 gives strictly increasing peak loading with everything else fixed;
  - changing the rating changes loading but not homes or net load;
  - diversity stays within its bounds and repeats are recorded in provenance;
  - the enrolment share is respected and only eligible homes are enrolled.

Running pytest from the repository root also picks up a third-party test inside the git-ignored `data/external/` download. That is not project code; the project suite is `tests/`.

## 8. Changed files (since tag `stage2-strategies-accepted`)

| File | Change |
|---|---|
| `suryasetu/scenario.py` | **new**: schema, validation, persistence, build, enrolment mask, loading functions |
| `suryasetu/realdt.py` | former constants become parameters with identical defaults; cycle/resample assignment; bounded diversity |
| `suryasetu/simulate.py` | non-participants keep baseline behaviour in every strategy (3 lines) |
| `run_prototype.py` | `setup()` loads a stored scenario; loading reported as calculated; sizing rule no longer called |
| `scenarios/*.json` | **new**: 10 stored configurations |
| `tools/scenario_catalogue.py` | **new**: writes the catalogue |
| `tools/scenario_sweep.py` | **new**: resumable sweep (per-case cache in ignored `results/scenario_cache/`) |
| `tools/scenario_mv_check.py` | **new**: M&V heavy-day diagnostic |
| `tests/test_scenario.py` | **new**: 30 tests |
| `results/scenario_sweep.json`, `results/scenario_sweep_config.json`, `results/scenario_mv_check.json` | **new** results and configs, with git commit recorded |
| `.gitignore` | adds `results/mv_cache/` and `results/scenario_cache/` |
| `docs/STAGE3_SCENARIO_REPORT.md` | **new**: this report |

**Not changed:**
- the optimiser objective;
- `suryasetu/mv_design.py` (the M&V method);
- the frontend;
- all Stage 1/2 results and the historical outputs (none deleted).

No packages were installed. OpenDSS was not installed and no feeder model was built. No remote was added and nothing was pushed.

**Reproduce:**
```
python tools/scenario_catalogue.py
python tools/scenario_sweep.py
python tools/scenario_mv_check.py
```
The sweep takes about 2 h and resumes from its cache. Requires `bash data/fetch_data.sh`.

## 9. Known limitations

**Model scope**
- **One transformer, no feeder.** There is no voltage, phase imbalance or line loading, and no reactive-power model. Power factor is fixed at 0.8, and reverse flow counts the same as forward flow.
- **The households are not independent** (section 3). The 2020 meter data falls in a COVID year, and 32% of meter-days are dead or imputed.
- **Assumed parameters.** EV, PV and flexible-device parameters are assumptions, not measurements. EV and PV homes are a fixed seeded draw; other seeds were not explored.

**Coverage of the sweep**
- **Some inputs were not swept:** `flex_ac`, `flex_pump`, `burst_share`, EV charger power, arrival and departure windows, `temp_offset_c`. They are validated and tested inputs, but this catalogue holds one factor at a time and does not vary them. Only 2024 IEX prices are joined, so `price_year` is fixed.
- **Annual hours are estimated from 26 days.** That estimate is coarse. For the unmanaged case, the full-year figures (section 4) and the 26-day estimates (section 5.1) differ: hours above 90% are 34.5 and 60. Use section 4 for unmanaged loading.
- **The heavy days come from the original scenario.** The same 6 days are used for every scenario rather than re-selected per scenario.
- **Simulation idealisations.** Device acknowledgement is 100% (the Stage 1 ledger model was not applied), the forecast is persistence, and weather comes from one year.

**Strategy and M&V caveats**
- **Midday reverse flow is not managed** (section 5, point 5). Handling it would need an objective change, which this stage excluded.
- **M&V under-credits heavy days** (section 6).

## 10. Stop point

Stage 3 is complete. I have **not** started the full-feeder extension or OpenDSS. I have also not applied `docs/REPORTING_UPDATE_PROPOSAL.md`. Decisions for review:
1. Accept Stage 3 with these limitations.
2. Decide whether the heavy-day M&V bias should be addressed before Stage 4, as a separately reviewed M&V change.
3. Confirm the scope for Stage 4.
