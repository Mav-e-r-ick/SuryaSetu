# Proposed reporting update (NOT APPLIED)

> **Revision note (29 Nov 2026).** Row A1 (the M&V ledger row) has been applied in a revised form that follows the approved M&V operating policy (`docs/MV_OPERATING_POLICY.md`, `docs/CLAIMS_REVISION_LOG.md`). All other rows remain proposals and are not applied. The text below is kept as originally proposed.

**Status:** proposal only. `claims.py`, `dashboard/template.html`, `dashboard/console.html`, `RESULTS.md` and `README.md` are **unchanged**. Applying it needs your approval.

**Principle.** No historical figure is deleted. Each changed row keeps its old value in a visible "previously reported" field, with the date and the reason, and the status vocabulary records the change. The ledger already has **CORRECTED** ("the submitted method was wrong; the corrected figure replaces it").

**Mechanism (proposed).**
1. Add an optional `superseded` list to each claim in `claims.py`: `[{date, old_evidence, old_status, reason}]`.
2. `tools/results_md.py` prints a "Previously reported" sub-line under any changed row.
3. The console's claims table shows it in a collapsible line.
4. The Verification tab gets one "Previously reported (withdrawn 28 Nov 2026)" row.

## A. Claims ledger (`claims.py`), and therefore `RESULTS.md`

| # | Claim (RESULTS.md line) | Current status / evidence | Proposed status / evidence | Kept as history | Reason |
|---|---|---|---|---|---|
| A1 | "DISCOMs pay per verified kW; households pay nothing" (l. 66) | **PARTIAL**: "M&V against a deployable regression baseline (the forecaster's P50): verification error −24% vs the replayed counterfactual" | **PARTIAL**: "M&V by randomised event days (transformer meter) or household holdout. In simulation a 20-day campaign recovers the 15.6 kW window reduction with +1.9 kW bias (12%), 90% interval 5.0 kW wide, 90.7% coverage. A single day cannot be certified at transformer level (interval ≈ 27 kW). Household holdout with a 14-day pre-period: per-day bias −0.3 kW, interval 10.6 kW, coverage 97%. Payment still needs a DISCOM contract." | "28 Nov 2026: previously reported as −24% energy verification error with the forecaster's P50 as baseline (peak estimate 0.98 of 15.35 kW). Withdrawn: a P50 forecast is not a regression baseline, and max-of-forecast vs max-of-day is biased (docs/STAGE1_MV_REPORT.md)." | Stage 1 |
| A2 | "Falls back to local rules when offline" (l. 65) | **MODELLED**: "19 Jun 2020: −11 kW with no cloud; year mean −16 kW" | **CORRECTED**: "Static rules with the EV target corrected and a readiness guard: year mean −16.0 kW (95% CI 14.5–17.5), every EV ready at departure, 0 h above nameplate. The original rule's −16.3 kW left 37% of EV departures short (9.9 kWh/day)." | "28 Nov 2026: previously reported as year mean −16 kW (original rule), without its EV shortfall." | Stage 2 |
| A3 | "≈45 kW (≈25%) less evening peak per 250 kVA DT" (l. 51) | **DIFFERENT**: "Year on real data: −19 kW mean (19%) …" | **DIFFERENT**, evidence unchanged, plus a new clause: "Against comparators on the same days: tariff-only −7.4 kW (diverse timers) to +55 kW (synchronised timers raise the peak); static local rules −16.0 kW; SuryaSetu's increment over static rules +3.2 kW (CI 1.6–4.8), over diverse tariff-only +11.8 kW (CI 9.6–14.1)." | Existing text kept | Stage 2: without comparators, the 19 kW is read as the value of optimisation, but most of it is coordination that fixed rules also deliver |
| A4 | Demo-night summary (l. 7) and year summary (l. 9) | Plain-text summaries | Add one sentence each: "Verification: certifiable over a campaign of event days, not for a single night (see Verification)." | Existing text kept | Stage 1 |
| A5 | New row: "Tariff-only scheduling as an alternative" | – | **MODELLED**: "Year: tariff-only with diverse timers cuts the daily peak 7.4 kW and 0.6 kW on heavy days, and sets a new post-peak maximum on 47/52 days; with synchronised timers it raises the peak 55 kW and puts the DT above nameplate 8.8 h/yr. DISCOM net +₹32–64k/yr with no capex." | – | Stage 2. The judges' first question is "why not just ToD?" |
| A6 | New row: "Economics against cheaper alternatives" | – | **MODELLED**: "Year, EV 15%: DISCOM net SuryaSetu −₹38k (full kit, after fee); static rules −₹2k (same kit, no cloud); tariff-only +₹32–64k (no kit). The controlled options are dragged down by ₹99k/yr of assumed incentives." | – | Stage 2 |

## B. Console (`dashboard/template.html` → `console.html`)

| # | Location | Current text / value | Proposed text / value |
|---|---|---|---|
| B1 | Verification tab, `#sure` rows (template l. 834–842) | "Shift measured with a deployable baseline: **46 kWh**" · "Replayed counterfactual (real meters): **61 kWh**" · "Verification error: **−24%**" | "20-day campaign estimate (event-day baseline, simulated): window reduction **15.6 kW true / +1.9 kW bias**, 90% interval **±2.5 kW**, coverage **90.7%**" · "One night, this DT (19 Jun): estimate **1.1 kW**, 90% interval **−13 to +14 kW**, true 12.7 kW (a single night cannot be certified)" · "Household holdout, per day: interval **±5.3 kW**, coverage **97%**" · "**Previously reported (withdrawn 28 Nov 2026):** 46 kWh, −24%, peak 0.98 kW, from a P50-forecast baseline" |
| B2 | Verification tab note `#sure-note` (l. 843) | "In the field there is no replay. The deployable baseline is the forecaster's P50 …" | "In the field there is no replay. SuryaSetu dispatches on randomly chosen days and compares each 15-minute block with a weather-based baseline fitted on the other days, or compares participating homes with a holdout group. Intervals are checked on non-dispatch days, where the true effect is zero. All figures here are simulated; no field data exists." |
| B3 | DISCOM view `#rahul-kv` (l. 793) | "Verified against regression baseline: **46 kWh**" | "Verification: **campaign-level** (20 event days, ±2.5 kW); single nights are not certified" |
| B4 | Customer journey step 7 (l. 798) | "Peak 89%, savings verified" | "Peak 89%; savings certified per campaign" |
| B5 | Investor tab, business note (l. 1141) | "M&V is built in (regression baseline a DISCOM can audit)." | "M&V is built in: randomised event days or household holdout, intervals validated in simulation (Stage 1); not yet field-tested." |
| B6 | New panel, Investor or Transformer tab | – | Four-strategy table from `results/strategy_comparison.json` (year): daily peak cut, heavy-day cut, hours > 100%, EV readiness, rebound peak days, DISCOM net. Labelled SIMULATED |

## C. README.md

| Section | Current | Proposed addition |
|---|---|---|
| "Not proven yet" | (Stage 0 text) | "M&V is validated only in simulation (docs/STAGE1_MV_REPORT.md); a single night at one transformer cannot be certified. Most of the modelled peak cut is delivered by coordination that fixed local rules also achieve; the optimiser adds about 3 kW on the year (docs/STAGE2_STRATEGY_REPORT.md)." |

## D. Numbers that do NOT change

The 19 Jun demo-night physics (188 → 179 kW, −32% ageing), the annual SuryaSetu figures (19.2 kW, ₹1.39 L/yr purchase saving), the EV sweep and the pilot results were all reproduced exactly. Only their framing and the verification claims change.
