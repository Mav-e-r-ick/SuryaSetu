# SuryaSetu — Stage 4D: audit and experiment plan (for approval)

**Status:** audit and plan only. **No repository file has been modified and no long experiment has been run.** The read-only checks quoted below were run against HEAD `c16faa9`; each took under a minute.

**Evidence labels:**
- every number is SYNTHETIC / SIMULATED or computed from the REAL — HISTORICAL CEEW 2020 meters as stated;
- nothing is FIELD-VALIDATED.

---

## 1. Repository and baseline audit

| Item | State |
|---|---|
| Branch / HEAD | `main` @ `c16faa9`; working tree clean; no remote |
| Tags | stage1-mv-accepted, stage2-strategies-accepted, stage3-scenarios-accepted, stage35-mv-accepted, stage4a-feeder-for-review (accepted), stage4b-feeder-opt-for-review, **stage4b-feeder-opt-accepted (8727dc9)**, objective-study-fallback-experiment (0a8ee2f), stage4c-forecast-for-review (c16faa9) |
| Tests | **165 pass** (`pytest tests`, about 95 s); the 134 tests from before Stage 4B are unchanged |
| Accepted Stage 4B baseline | `results/feeder_opt/*.json`, COORD_VERSION 3, persistence forecast, production `l1` fallback. Reproducible from `tools/feeder_compare.py` with the git-ignored cache. **Stage 4B planner temperature = realised** (closed only in Stage 4C runs) |
| Stage 4C | 4 models plus 1 ablation; forecast, detection and operational results in `results/forecast4c/`; the provider hook in `chain_feeder` leaves the string modes unchanged |
| Objective study | `minimax` / `lex` behind `feeder_plan(..., fallback=)`; production default `l1` |
| Handbook | v1.1 (c724d0e); not to be edited without a reviewed proposal |
| Feeder path vs single-DT path | `simulate.run_day` supports **household overrides** (`Override`) and **non-acknowledgement** (`ack`). **`feeder_opt.run_feeder_day` supports neither** (its docstring: "no overrides, no battery"). Every Stage 4B/4C feeder result therefore assumes 100 % acknowledgement and no overrides. This is a gap for Workstream 3 |

### 1.1 Correction to my Stage 4C report: comfort

**The AC "comfort deficit" in Stage 4C never breaches the household's comfort band.**

In `simulate.physics` the metered-AC store is clamped to `s ≥ −AC_BORROW_KWH` (1 K above the household's own setting). Actual AC power is raised to whatever keeps the room inside that band. The reported `ac_kelvin_blocks` is therefore **use of the agreed 1 K band**, accumulated over blocks. It is a breach count only in the sense of being above the household's *setting*, never above its *limit*. The extra kelvin-hours are also repaid later: comfort debt is not forgiven and the AC runs harder afterwards.

Stage 4C's statement that comfort deficit "roughly doubles" is numerically correct but over-reads it. What doubles is **band utilisation**: the room sits warmer, within the agreed 1 K, for longer. This is still a consumer-experience cost and still worth guarding against, but it is not a service breach.

I propose a dated **addendum** file to the Stage 4C report. I will not edit the report in place without approval.

The EV shortfall in Stage 4C (one session, 0.13–0.58 kWh, s4b_local_binding, 23 Sep) **is** a genuine service breach.

### 1.2 Other documentation inaccuracies found

| Location | Says | Code does |
|---|---|---|
| `README.md:23` | "Dead meter-days (< 0.2 kWh, 32% of them) replaced by the same meter's **nearest earlier live day**" | nearest earlier live day within 14 days, **otherwise the nearest later live day within 14 days** (2.99 % of meter-days) |
| `suryasetu/realdt.py:7–9` (module docstring) | "nearest earlier live day (<= 14 days back). Copies of a home are the same home 1-7 days EARLIER (**past only**)" | same later-day fallback; and "past only" hides the replay channel (§2, L3) |
| `suryasetu/realdt.py:172` (`RealDT.day` docstring) | AC `b_fc` = "the same home's **mean** over the previous 7 days" | AC `b_fc` is the **30th percentile** (`AC_FC_Q = 0.3`); only the pump forecast is a mean |

Proposed correction (after approval): edit the wording only, with a revision note. The code is unchanged.

## 2. Exact data-leakage paths

The test: can any observation from day *d* or later reach a forecast issued at 00:00 on day *d*?

| # | Path | Code | Reaches | Exposure | Severity |
|---|---|---|---|---|---|
| **L1** | **Dead-day forward fill.** A dead meter-day *k* is replaced by the nearest *later* live day (≤ 14 days ahead) when no earlier live day exists within 14 days | `realdt.load_real` (`src[d,m] = fwd[0]`), consumed by `RealDT._day_idx` | every history window: `persistence_forecast` (7 days), per-home AC `b_fc` and pump `bs_fc` (7 days), Stage 4C datasets (U, BASE, AC, ACF, TX) used as **training targets and lag features**, LightGBM history, empirical-band residuals; the Stage 4A year cache inherits it | 2.99 % of meter-days are forward-filled (max 14 days ahead); **1.84 % of meter-days in 7-day history windows (2.03 % in the test period) come from the issue day or later** | **Real future leak**, small; affects every model, including the accepted Stage 4B persistence forecast |
| **L2** | **Start-of-year copy path.** For a copy with shift −s, if d − s < 0 the code uses d + s (a later day) | `RealDT._day_idx` (`if k < 0: k = d - shift`) | realised and history days for issue days ≤ 13 | days 0–13 only; outside every current training, validation, test and warm-up window (training starts at day 14) | Latent; must be blocked and tested |
| **L3** | **Replay channel (resampling artefact).** 79 % of homes (324 of 408) are copies of a real meter on a day 1–7 days *earlier* (shift histogram −1…−7: 42, 41, 45, 56, 54, 40, 46). On day *d* a copy's load is meter *m*'s day *d − s*, which the original home (and other copies) already put into the DT history | `realdt.build` picks + `_day_idx` | **80 % of base energy** on each DT is a profile already present in that DT's own 7-day history. Not future data, but a predictability no real feeder has. Any **home-level** model keyed by meter could read a copy's "future" directly from its sibling | every DT-level forecast (persistence included) | **Material optimism** in forecast skill; **blocking** for home-specific forecasting unless evaluated at meter level |
| **L4** | **Enrolment from the full year.** `has_ac` / `has_burst` use each meter's 2020 annual mean (≥ 0.3 kWh/day AC; ≥ 0.1 kWh/day spikes); `acl` also comes from the full year | `RealDT.has_ac`, `load_real` | which homes have a controllable AC/pump on every day | 36 of 84 meters AC-enrolled | Static-attribute leak; low (an enrolment survey would know ownership), but the annual-mean rule uses future consumption |
| L5 | Planner temperature = realised (Stages 2–4B) | `chain_feeder` (string modes), `simulate` | AC thermal model in the planner | all accepted Stage 2–4B runs | Known; closed in Stage 4C runs; accepted results preserved as they are |
| L6 | Stage 4C TX target from the 4A year cache | `results/feeder_cache/*.npz` | detection targets, DEV training | inherits L1 | as L1 |
| — | EV need after plug-in = actual (user entry at plug-in); nominal before | `run_feeder_day` (`need_plan`) | planner | — | Information-time assumption, not a leak; to be labelled |
| — | Weather forecast = realised + seeded error (W1) | `forecast4c.weather_forecast` | all ridge models | — | Synthetic by design, labelled |
| — | Prices: IEX DAM joined by month/day | `load_real` | planner | — | day-ahead; fine |

### 2.1 As-of data layer (design)

`suryasetu/asof.py` (new), used only by Stage 4D code paths.

- `AsOfData(rd, issue_day)` exposes, for any meter *m* and history day *k < issue_day*, the reading **only if `live[k,m]` and the source index `src_asof[k,m] < issue_day`**:
  - `src_asof` re-runs the imputation with the search limited to days `< issue_day`: earlier live day within 14 days, otherwise **missing (NaN)**, never a later day;
  - start-of-year copies with no earlier day become missing, not a later day.
- History consumers take NaN-aware aggregates: persistence mean and quantiles, Stage 4C datasets, AC/pump `b_fc`. A home with fewer than *n* valid history days falls back to a declared conservative default (§3, option D).
- **Realised physics is untouched.** What each home actually draws on day *d* (`b`, base, PV, EV) is still produced by the existing `RealDT.day`, so Stage 4B inputs, signatures and results are bit-identical. The as-of layer changes only what forecasts may see.
- A switch `asof=False` (default) keeps every existing code path byte-identical.
- **L3 (replay)** cannot be fixed by an as-of filter, because the replayed data is genuinely in the past. Proposed handling:
  1. evaluate every forecast's skill on a **de-duplicated meter-level set** (84 meters, observed live days only), and on a "unique-meter feeder" with originals only;
  2. run an operational sensitivity on a **no-replay-in-window feeder variant** (new configs: copies shifted −8…−21 days, outside every 7-day feature window), labelled as a sensitivity, not a replacement;
  3. report the replay share in every Stage 4D table.
- **L4:** the Stage 4D option enrols on data before the first test day only (training-period mean); the accepted rule is kept for every comparison arm.

### 2.2 Proposed leakage tests

1. `test_asof_never_returns_index_at_or_after_issue`: for every issue day and every meter, every `src_asof` index used is `< issue_day` (exhaustive over 366 × 84).
2. `test_asof_perturb_future_meter_days`: perturb all meter readings on days ≥ *d*; every Stage 4D forecast for *d* is unchanged. Extends the Stage 4C test from DT arrays down to raw meter arrays, which is what catches L1.
3. `test_asof_off_is_bit_identical`: with `asof=False`, the Stage 4B persistence forecast, `b_fc` and the realised inputs equal HEAD.
4. `test_stage4b_inputs_unchanged`: baseline signatures for all Stage 4B units are unchanged.
5. `test_no_start_of_year_forward_path`: `_day_idx`'s later-day branch is never used by an as-of history.
6. `test_home_model_never_reads_sibling_copy`: a home-specific model for meter *m* on issue day *d* reads only meter *m*'s own as-of history. Copies are not separate training series, and evaluation uses meters, not homes.
7. `test_replay_share_reported`: every Stage 4D summary carries the L3 replay share.

## 3. Home-specific AC forecasting: options and feasibility

**Data available.**
- 36 AC-enrolled meters.
- Test period (Jun–Dec): 82 % of AC-meter days are live, giving **6 144 usable meter-days, of which 1 197 are hot days** (top 20 % by daily maximum temperature).
- **42 % of AC-meter test days have essentially no AC use**, so usage is intermittent and day-level on/off matters.

**Read-only feasibility check.** Meter level, observed live days only, history restricted to earlier live days (as-of style), test period. Mean actual AC use is 4.11 kWh/day overall and 7.71 on hot days.

| Forecast (per meter) | Daily kWh bias, all / hot | Block MAE kW, all / hot |
|---|---|---|
| A. current persistence AC (30th percentile, 7 days) | **−1.79 / −3.60** | 0.123 / 0.214 |
| A′. median of 7 days | −0.69 / −1.80 | 0.123 / 0.200 |
| A″. mean of 7 days | +0.06 / −0.89 | 0.147 / 0.230 |
| B. Stage 4C uniform rescale, **even with a perfect daily aggregate ratio** (upper bound) | 0 aggregate by construction | **0.171 / 0.307**; per home-day over-forecast 2.03 kWh and under-forecast 2.07 kWh |

Per-meter mean daily under-forecast by A: p10 0.49, p50 1.70, p90 3.67, max 5.46 kWh.

**What this shows.** Uniform DT-level rescaling cannot fix home-level error. Even a perfect aggregate ratio makes per-home error worse than the persistence quantile (hot-day MAE 0.307 vs 0.214) and over-forecasts about 2 kWh/day in the homes that do not use AC that day. Those are the homes the planner then "curtails", which is the Stage 4C band-utilisation mechanism.

**Options to compare** (all trained per meter, chronological, rolling origin, as-of history, evaluated **at meter level on live days only**):

| Option | Idea | Feasibility | Risk |
|---|---|---|---|
| A | current 30th percentile (baseline) | — | known low bias |
| B | Stage 4C DT ratio × A | as built | home-level error ↑ (above) |
| C | **two-part per-meter model**: P(AC on today) from the home's recent on-days, forecast Tmax, weekend (pooled logistic with per-meter intercept); then expected on-day profile = the home's recent on-day shape × a temperature-elasticity term (pooled ridge with per-meter level) | numpy only; about 180 live days per meter; pooled coefficients reduce variance | thin data for some meters (min live share); per-meter overfit (mitigated by pooling) |
| D | **"aggregate-correct, device-conservative" (ACDC)** plumbing, used with C or with the Stage 4C aggregate model. The planner's **expected AC load** (what the network sees) enters the DT uncontrolled base forecast at the model's mean. Each **device's flexible amount** (`b_fc`, what the controller may pre-cool or defer) stays at a conservative per-home lower quantile (A, or C's P30) | plumbing in `Provider` only; no objective change | the planner may under-use flexibility; must check no double counting (base + device = model mean) |
| E | C with a shrinkage fallback to A when a meter has fewer than *n* valid days in its window | as C | — |

**Proposed Stage 4D model: C + D (+ E).** Network expectation from the best aggregate (unbiased) forecast; per-home flexibility from a conservative home-specific lower quantile. D addresses the Stage 4C trade-off at its root: the aggregate correction enters the uncontrolled base, so no home's device forecast is inflated.

**Required reporting** (no home-specific claim without this independent meter-level evaluation):
- bias, MAE, RMSE (all and hot days);
- per-meter error distribution (p10/p50/p90/max);
- P(on) calibration (reliability, Brier);
- P30/P70 coverage;
- DT-aggregate error after summing per-home forecasts;
- all on the de-duplicated meter set **and** on DT aggregates, with the replay share stated.

## 4. Household-service protection: design options and consequences

**Current behaviour.**
- The planner prices EV, deadline and comfort slack at ₹200 per unit (`w_comfort_rs`) and a transformer hard-cap breach at ₹1 000 per unit (`BIG`), so the LP may trade a little EV energy for transformer relief.
- Coordinated mode adds Level 0: total service slack ≤ the independent optimum. That optimum already contains that trade.
- Physics hard-limits AC to the 1 K band and serves metered use.
- The planner sees nominal EV need until plug-in.
- The feeder path has no overrides and no acknowledgement.

| Option | Mechanism | Constraint or objective? | Consequence |
|---|---|---|---|
| **G0** current | soft slacks, ₹200 vs ₹1 000 | — | EV can be traded (seen once in Stage 4C) |
| **G1** hard planner service constraints | EV energy by departure, pump/geyser/inverter deadlines with slack upper bound 0 when physically deliverable. A per-device feasibility pre-check (plug-in window × p_max × availability) caps the requirement at the deliverable maximum and logs `service_infeasible(device, kWh, reason)` | **Constraint change** to the optimiser's feasible set; objective coefficients unchanged. Changes optimal decisions, so **experimental flag only** | Always feasible on the network side (local `ov2` and the shared fallback absorb), so a network violation is reported instead of a service breach. The worst network overload may rise |
| **G2** lexicographic service-first | Level 0′ = maximise service with network slack free (not "the independent optimum"); then the network fallback within that | **Objective/procedure change** (both independent and coordinated) | Same direction as G1 but softer; touches the fallback the reviewers have not approved |
| **G3** execution-layer guard (dispatch safety net) | **EV:** at each block, if remaining need > (blocks to departure − margin) × p_max × availability, charge at maximum (a departure guarantee). **Deadlines:** the same for pumps and geysers. **AC:** optional daily band-time budget (e.g., ≤ X K·h/day); once used, `cmd ≥ b` (no further borrowing) | **Control-rule change downstream of the optimiser**; objective and LP unchanged | Robust to forecast error, including EV need differing from the nominal. Network impact is visible and reported. Needs a reviewed X (proposed values 2, 4, 8 K·h/day as a sweep) |
| **G4** override and rejection in the feeder path | Port `Override` and `ack` from `simulate.run_day` into `run_feeder_day`, line for line | Simulation-fidelity change; default off and bit-identical | Lets every arm be tested with, for example, 5 % and 10 % non-acknowledgement and a seeded override schedule |

**Proposal.** Evaluate **G1 + G3 + G4** against **G0** (current) as experimental arms. G2 only if you want an objective variant.

- G3 is the only option that guards **realised** service against forecast error, which is where the Stage 4C EV shortfall came from.
- G1 makes the planner plan for it.
- Infeasibility is reported per device and per constraint (`service_infeasible`, `network_residual`), never hidden.
- **Production objective unchanged.**

## 5. Experimental matrix and evaluation metrics

**Pre-registration (anti-cherry-picking).**
- Fixed before any run: scenario list, day list, seeds, metrics, acceptance thresholds.
- Days: every Stage 4B day in the test period: 6 stress plus 15 Aug and 15 Nov per load family. Feb and May are excluded (training/validation era), the same rule as Stage 4C.
- Scenarios: **all 11 Stage 4B scenarios** for the main arms; the five binding scenarios for secondary arms.

**Arms** (all on the as-of layer unless marked; independent **and** coordinated each):

| Arm | Forecast | Device forecast | Service | Fallback | Scenarios |
|---|---|---|---|---|---|
| R0 | Stage 4B accepted persistence (quoted, not re-run) | — | G0 | l1 | 11 |
| R1 | persistence (as-of) | A | G0 | l1 | 11 |
| R2 | Stage 4C regression (as-of) | B | G0 | l1 | 11 |
| R3 | Stage 4C feeder-aware (as-of) | B | G0 | l1 | 5 binding |
| R4 | regression without AC rescaling (as-of) | A | G0 | l1 | 5 binding |
| **R5** | **Stage 4D**: regression aggregate + home-specific C + ACDC D | C/D | G0 | l1 | 11 |
| **R6** | **Stage 4D service-safe**: R5 + G1 + G3 | C/D | G1 + G3 | l1 | 11 |
| R7 | R6 with `lex` fallback (Workstream 4) | C/D | G1 + G3 | lex | 5 binding |
| R8 | R2 with `lex` fallback (Workstream 4, as specified) | B | G0 | lex | 5 binding |
| W | R2 and R5 at weather σ_T,daily = 0.5 and 2.0 °C (1.0 = R2/R5) | | G0 | l1 | 5 binding |
| N | R1, R2, R5 on the no-replay-in-window feeder variant (sensitivity) | | G0 | l1 | 2 (head_tight, local_binding) |
| O | R6 with 10 % non-acknowledgement plus a seeded override schedule (G4) | | G1 + G3 | l1 | 2 |
| — | unmanaged, tariff-only, static guarded (forecast-free; quoted, signature-checked) | | | | 11 |
| — | perfect foresight (Stage 4B oracle; upper-bound DIAGNOSTIC only) | | | | 6 |

R2 at the Stage 4C weather setting answers Workstream 6's "Stage 4C regression". With the as-of layer it is a **corrected** Stage 4C run, and the original Stage 4C results stay untouched.

**Metrics.** One evaluator: `fallback_experiment.evaluate` extended. All are computed on realised loads, independently of the optimiser.

- **Network:** worst normalised violation (% of its own limit; kW and kVA kept separate); overload energy; hours above each limit; number of violated constraints; per-DT and per-branch peak utilisation and hours above 80/90/100 % (screening, A21); stress transfer versus R1 and versus independent with the same forecast.
- **Service:** EV readiness and unmet EV energy (kWh); `service_infeasible` count and kWh with reason; AC band utilisation (K·h per AC home per day, mean and p95 across homes); band-limit breaches (must be 0 by physics; asserted); appliance deadline misses; override and non-acknowledgement effects (arm O).
- **Forecast:**
  - Stage 4C tables re-run on the as-of layer: by location, horizon and load condition; bands and coverage;
  - day-ahead detection precision and recall, false-alarm and missed days, lead time;
  - in-operation detection (plan saw the limit before the first unmanaged exceedance);
  - home-level AC metrics (§3);
  - all reported both raw and de-duplicated (L3).
- **Economics and solver:** feeder cost; solver statuses; relaxed re-plans; solve time per day and maximum per re-plan; service-tolerance ladder use.

## 6. Proposed file changes and risks

| File | Change | Accepted behaviour affected? |
|---|---|---|
| `suryasetu/asof.py` (new) | as-of imputation and history accessor | no (new) |
| `suryasetu/realdt.py` | optional `asof` hook in `RealDT.day` for history only (`b_fc`, `bs_fc`), default off; docstring corrections | no: default off, bit-identity test |
| `suryasetu/forecast4d.py` (new) | home-specific AC model (C/E), ACDC provider (D), as-of datasets | no |
| `suryasetu/feeder_opt.py` | `service_guard=` options (G1, G3) and `overrides=` / `ack=` (G4) in `run_feeder_day` / `chain_feeder`, all default off | no: default off, Stage 4B bit-identity tests |
| `suryasetu/optimiser.py` | G1 only: optional per-device hard-service flag (slack upper bound 0 after feasibility cap), default off | no: default off; `test_build_plan_plus_extract_equals_plan` must still pass |
| `tools/stage4d.py` (new) | pre-registered matrix runner, resumable, version-guarded, summary | no |
| `feeders/s4d_noreplay_*.json` (new) | no-replay-in-window sensitivity configs | no (new scenarios) |
| `tests/test_asof.py`, `tests/test_forecast4d.py`, `tests/test_service_guard.py` (new) | §2.2 tests plus guard and override tests | — |
| `docs/STAGE4D_*.md` (new), `docs/STAGE4C_ADDENDUM_COMFORT.md` (new) | reports; Stage 4C comfort clarification | — |
| `README.md`, `realdt.py` docstrings | wording corrections (§1.2), only after approval | text only |
| Handbook | **not touched**; a v1.2 proposal is submitted separately if you want one | — |

**Risks:**
1. **Compute.** About 25 h of wall time on this 2-vCPU container (§8).
2. **L3 cannot be removed** from the accepted feeder construction. All DT-level forecast skill, including Stage 4C's, is optimistic. The no-replay variant changes copy seasonality (copies replay days 8–21 earlier, so slightly different weather) and is a sensitivity only.
3. **Home-specific data is thin.** 36 AC meters with about 170 live test days each: model C may not beat simple quantiles. If so, it is reported as such and D is still evaluated with A.
4. **G1 hard constraints** may raise worst-case network overload or LP time; a feasibility pre-check is needed to avoid infeasible LPs.
5. **G3 band budget X** is a policy parameter. Choosing it after seeing results would be tuning, so it must be fixed before the runs (sweep reported in full).
6. **As-of NaN handling** changes history on about 2 % of meter-days. Fallback rules must be declared up front.

## 7. Stage 4D acceptance criteria (proposed)

1. **Integrity.**
   - Every §2.2 test passes.
   - With the as-of switch off, Stage 4B outputs, signatures and the 165 existing tests are bit-identical.
   - No Stage 4D forecast reads any observation with index ≥ the issue day (exhaustive test).
   - The L3 replay share is reported in every table.
2. **Home-specific claims:** only from the independent meter-level, live-day, rolling-origin evaluation, with every §3 metric.
3. **Service** (all Stage 4D arms with G1 + G3):
   - EV readiness 100 % and unmet EV energy 0 kWh, except sessions flagged `service_infeasible` with a physical reason;
   - 0 deadline misses;
   - 0 AC band-limit breaches (asserted);
   - AC band utilisation no higher than R1 (persistence, same mode) by more than a tolerance **you fix in advance** (proposed +10 %).
4. **Network:** an improvement may be claimed only if criterion 3 holds **and** overload energy is lower than R1 on the pre-registered set. The worst normalised violation must be reported, and if it is worse than independent with the same forecast, the reason must be stated.
5. **No stress transfer:** no new violated constraint, and no transformer or branch with more exceedance than in R1, without explicit disclosure.
6. **Fallback:** `l1` stays the default. `lex` results are reported, not promoted.
7. **Weather:** conclusions are stated for all three σ. A conclusion that flips at 2.0 °C is labelled fragile.
8. **No cherry-picking:** every pre-registered scenario and day is reported, including null and negative results.
9. **Controls honoured:** no change to accepted Stage 4B behaviour; no promotion; no overwritten results; no handbook edit; no new packages, external APIs, downloads, OpenDSS, frontend or hardware.

## 8. Estimated computational requirements

Basis: measured in this container (2 vCPU) during Stages 4B/4C.
- Coordinated about 170–200 CPU-seconds per scenario-day; independent about 80 per family-day.
- Forecast generation 78 min (LightGBM about 60 min of it).
- Stage 4C: 120 operational units in about 6.8 h wall time.
- Objective study: about 4.5 h with the exactness shortcut.

| Block | CPU-hours | Wall time (2 cores) |
|---|---|---|
| As-of datasets plus forecasts (no LightGBM refit; LightGBM re-scored on as-of history only if requested, +1 h) | 1.5 | 1 h |
| Meter-level AC model evaluation (C/D/E; numpy) | 0.5 | 0.5 h |
| R1, R2, R5, R6 × 11 scenarios × 8 days | 21 | 10.5 h |
| R3, R4 × 5 binding | 5 | 2.5 h |
| R7, R8 (lex; exactness shortcut where nothing relaxes) | 4 | 2 h |
| W: 2 σ × {R2, R5} × 5 binding | 10 | 5 h |
| N (no-replay feeder) + O (override/ack) | 5 | 2.5 h |
| Tests, summary, reports | — | 1 h |
| **Total** | **about 47** | **about 25 h** (about 13 relaunches across the 2 h background limit) |

**Options to reduce:**
- Drop W's operational runs and keep weather forecast-accuracy only: −5 h.
- Run R1/R2 on the 5 binding scenarios only, with the 6 non-binding scenarios for R5/R6 alone: −4 h.
- Drop N: −1.5 h.
- The minimum credible set (integrity, meter-level AC evaluation, R1/R2/R5/R6 on 11 scenarios, R8) is about 14 h.

---

**Awaiting explicit approval** of:
- (a) the arms and scenario set (or a reduced tier);
- (b) the G3 band-budget values and the +10 % band-utilisation tolerance;
- (c) the README, docstring and Stage 4C-addendum wording corrections;
- (d) whether G2 (objective variant) should be included.
