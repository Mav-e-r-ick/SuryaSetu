# Claims revision log: measurement and verification

This log keeps every previously reported M&V figure, says when it changed and why, and points to the evidence. No historical result file has been deleted or overwritten.

## Revision 1 — 28 Nov 2026 (Stage 1, accepted)

| | Previously reported | Revised |
|---|---|---|
| Method | Baseline = the forecaster's P50; effect = max(P50, 17–24 h) − max(controlled, 17–24 h); energy verification error −24% vs the replayed counterfactual | Event-day regression baseline on aligned 15-minute blocks, placebo prediction intervals, campaign intervals by spacing-matched bootstrap; household holdout with difference-in-differences as a second design |
| Demo night, 19 Jun 2020 | Peak estimate 0.98 kW against a true 15.35 kW | One event day: the interval is about 27 kW wide, so a single night cannot be certified |
| Campaign (20 random event days) | – | +1.9 kW bias on a 15.6 kW reduction; 90% interval 5.0 kW wide; 90.7% coverage |

**Why revised:** a P50 forecast is not a regression baseline, and comparing the maximum of a forecast with the maximum of a different day's load is biased.

**Evidence:** `docs/STAGE1_MV_REPORT.md`, `results/mv_validation.json`, `results/mv_validation_v1.json` (the first Stage 1 version, kept).

**Ledger effect:** none at the time. The ledger change was proposed (`docs/REPORTING_UPDATE_PROPOSAL.md`, row A1) but not applied.

## Revision 2 — 29 Nov 2026 (Stage 3.5 + approved operating policy)

**What changed in the claims ledger:** the row "DISCOMs pay per verified kW; households pay nothing" (`claims.py` → `results/claims.json` → `RESULTS.md`).

| | Previously reported (kept in the ledger as a "previously reported" line) | Now reported |
|---|---|---|
| Status | PARTIAL | PARTIAL (unchanged) |
| Evidence text | "M&V against a deployable regression baseline (the forecaster's P50): verification error −24% vs the replayed counterfactual" | SIMULATED, not field-validated. Transformer-level M&V is eligible only for day-ahead committed events with a recorded forecast. Random campaign: +1.9 kW bias, 5.0 kW interval, 90.7% coverage. Day-ahead forecast selection: +1.4 kW bias, 96% coverage. Intraday-triggered (−3.2 kW, 50%) and realised-peak-selected events (−9.7 kW, 0%) are not certified. No same-day adjustments for settlement. Household holdout is a proposed pilot method. A single day cannot be certified. |

**Why revised:**
1. **The −24% figure came from a method withdrawn in Stage 1** (Revision 1).
2. **The Stage 1 validation used randomly chosen event days.** Stage 3.5 showed that its coverage does not carry over when events are chosen because the load was high. On realised extreme days the baseline under-credits the reduction by about 10 kW, because those days carry load that weather does not explain.
3. **Choosing events day-ahead from a forecast keeps the method close to unbiased** in simulation (+1.4 kW, 96% coverage). Eligibility is therefore restricted to day-ahead commitments.
4. **Same-day adjustments were tested and rejected for settlement:** on managed days they over-credit by an amount the aggregator controls.

**What did not change:** the Stage 1 calculation, every result file, the optimiser and the strategies. The dashboard text is also unchanged, because frontend changes were not approved; it still shows the withdrawn P50 figures, as noted in `docs/MV_OPERATING_POLICY.md`.

**Evidence:** `docs/STAGE35_MV_HEAVY_REPORT.md`, `results/mv_heavy_investigation.json`, `results/scenario_mv_check.json`; pre-registration commit `ca3f3a6`.

## Rows of the reporting proposal still not applied

These rows of `docs/REPORTING_UPDATE_PROPOSAL.md` are still not applied, because they are not M&V presentation or need frontend approval:
- A2–A6: comparator, static-rule and economics rows;
- B1–B6: console;
- C: README comparator sentence.
