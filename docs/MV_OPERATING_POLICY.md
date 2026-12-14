# M&V operating policy

**Approved 29 Nov 2026, after Stage 3.5.** **Implemented in:** `suryasetu/mv_policy.py` (eligibility and labelling), `claims.py` (ledger row), `README.md`.

**What this policy does and does not change.** It does **not** change the calculation. The accepted Stage 1 event-day estimator (`suryasetu/mv_design.py`) is byte-identical to tag `stage1-mv-accepted`, enforced by `tests/test_mv_heavy.py`. The policy governs only **which events may be presented as certified transformer-level reductions**, and what must be recorded for that.

**Status of the evidence.** Every validation figure behind this policy is **SIMULATED**: real 2020 CEEW meters and NASA POWER weather, with modelled EVs, PV, devices and transformer. Nothing here is field-validated.

## Rules

| # | Rule | Evidence (SIMULATED) |
|---|---|---|
| 1 | Transformer-level M&V eligibility is restricted to events **committed day-ahead using a documented forecast**. | Stage 3.5 placebo campaigns, held-out days: Stage 1 bias +1.4 kW, 96% of campaigns covered by the 90% interval, with selected days averaging 88% loading. |
| 2 | Each event records the **forecast** (model, version, issue time, target date, forecast peak), the **event-selection timestamp**, the **event window** and the **selection rule**. | Rule 1 cannot be checked without these records. |
| 3 | **Intraday-triggered** and **realised-peak-selected** events are **not presented as certified** transformer-level reductions. | Stage 3.5: intraday trigger −3.2 kW bias, 50% coverage; realised-peak selection −9.7 kW bias, 0% coverage. |
| 4 | **Same-day pre-event adjustments are not used for settlement.** | Stage 3.5: they over-credit by +3.1 to +3.6 kW on managed heavy days, and by up to +9 kW at 30% EVs, because the controlled strategies shift load into the adjustment window. |
| 5 | **Household randomised holdout** is a **proposed pilot method**, not a validated commercial settlement method. | Stage 3.5: unbiased on held-out heavy days in simulation (−0.1 / +0.5 kW). It was tested after the fact for one strategy, and needs household interval meters and a withheld control group. |
| 6 | All reported validation results are labelled **SIMULATED**. | – |
| 7 | Every historical result is preserved, and each revision is explained. | `docs/CLAIMS_REVISION_LOG.md` |

Two consequences:
- **A single event day cannot be certified at transformer level.** The per-day 90% interval is about 27 kW wide against a reduction of about 16 kW. Certification is per campaign of event days.
- **The 96% day-ahead coverage is a simulation result.** It must not be described as field validation.

## Eligibility logic (`mv_policy.classify`)

```
record incomplete or malformed                          -> NOT_CERTIFIABLE_TRANSFORMER_MV
settlement_method == same_day_adjusted                  -> NOT_FOR_SETTLEMENT
settlement_method == household_holdout                  -> PROPOSED_PILOT_METHOD
selection_rule != day_ahead_forecast                    -> NOT_CERTIFIABLE_TRANSFORMER_MV
no forecast, forecast for another date, forecast issued
  after selection, or model/version missing             -> NOT_CERTIFIABLE_TRANSFORMER_MV
selected_at not before 00:00 IST of the event day       -> NOT_CERTIFIABLE_TRANSFORMER_MV
event window outside 18:00-24:00 (the validated window) -> NOT_CERTIFIABLE_TRANSFORMER_MV
otherwise                                               -> ELIGIBLE_TRANSFORMER_MV
```

Every label carries `SIMULATED`, or, for field data, `FIELD DATA, METHOD VALIDATED IN SIMULATION ONLY`. An eligible label also states that **eligibility is not field validation**.

`random` selection is not eligible on its own: the policy requires a documented day-ahead forecast. A randomised design can be run as a day-ahead commitment that records its forecast.

## Event record (required fields)

| Field | Meaning |
|---|---|
| `event_id`, `transformer_id` | identifiers |
| `event_date` | local date (IST) |
| `window_start`, `window_end` | local HH:MM; must lie within 18:00–24:00 |
| `selection_rule` | `day_ahead_forecast`, `intraday_trigger`, `realised_peak`, `random` or `manual` |
| `selected_at` | ISO 8601 timestamp with offset, when the event was committed |
| `forecast` | `model`, `version`, `issued_at`, `target_date`, `forecast_peak_kw`, `forecast_peak_time`, `inputs` |
| `settlement_method` | `transformer_event_day`, `household_holdout` or `same_day_adjusted` |
| `data_source` | `SIMULATED` or `FIELD` |

## Not yet applied

The approval also said: "Do not make changes to the frontend yet." The console's Verification-tab text (`dashboard/template.html`, rows B1–B5 of `docs/REPORTING_UPDATE_PROPOSAL.md`) still shows the withdrawn P50-baseline figures. It will be updated when frontend work is approved. The claims ledger the console reads (`results/claims.json`) already carries the revised row.
