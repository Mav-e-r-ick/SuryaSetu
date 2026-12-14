# Stage 4E — Audit and experiment plan (for approval)

**Stage:** 4E, customer-service-constrained robustness and fail-safe validation
**Status:** PLAN ONLY. No implementation and no experiments have been run.
**Starting point:** branch `main` @ `92ba98b`, tag `stage4d-for-review`. This plan is committed on the new branch `stage4e`.

**Evidence labels.** Everything that follows is SYNTHETIC / SIMULATED:
- the Stage 4A/4B synthetic three-transformer feeder;
- active power only, lossless, pf 0.8;
- household and AC load REAL — HISTORICAL (CEEW 2020, resampled);
- EV sessions SIMULATED;
- PV MODELLED;
- weather forecast error SYNTHETIC (W1);
- comfort is a MODELLED thermal state.

Nothing is field-validated.

---

## 1. Repository and baseline verification (Phase 1)

| Item | Finding |
|---|---|
| Branch / HEAD | `main` @ `92ba98b` ("Stage 4D: results (118 units, manifest v2) …"); working tree clean; no remote. Branching convention so far: everything on `main`. Stage 4E work goes on branch `stage4e` |
| Tags | `stage4d-for-review` → `92ba98b` exists. Earlier tags intact: stage1…stage4b-feeder-opt-accepted, objective-study-fallback-experiment, stage4c-forecast-for-review. **There is no Stage 4D acceptance tag**: the prompt calls Stage 4D "accepted"; the repository records it as "for review" |
| Stage 4D manifest | `experiments/stage4d_manifest.json` (v2); sha256 `5d77a35d…94b3` matches `experiments/stage4d_manifest.sha256` |
| Stage 4D report | `docs/STAGE4D_REPORT.md` (+ `STAGE4D_AUDIT_AND_PLAN.md`, `STAGE4D_APPROVAL_2026-11-30.md`) |
| Claims log | `docs/CLAIMS_REVISION_LOG.md` (M&V revisions 1–2). Stage 4D/4E make no claims-ledger change |
| Baseline figures in the prompt | Checked against `results/stage4d/s4b_head_tight.json`; all **match** (R1 79.4 kWh / 2.26 K·h; R2 44.5 / 6.03; R5 66.6 / 2.43; R6 64.5 / 2.48; C2 60.2 / 0.72; C4 61.4 / 1.08; C8 62.7 / 1.47) |
| Tests | baseline run on `92ba98b`: see §1.1 |
| Resources | 2 vCPU, 7 GB RAM, 29 GB free disk. Stage 4D cache 27 MB; the Stage 4E cache is estimated at < 150 MB |

### 1.1 Test baseline

`pytest tests` on `92ba98b`: **196 passed in 161 s** (3 Dec 2026). This is the baseline Stage 4E must preserve.

## 2. Technical audit: what exists, what is missing (Phase 2)

### 2.1 Module map

| Workstream | Exists (Stage 4D) | Missing / to modify |
|---|---|---|
| **A** caps and planner guards | `feeder_opt._exec_guard`: EV departure guarantee and per-zone **band-cap target** (repay comfort debt once projected use > cap, granted only within network headroom). `service_guard.guarded_plan`: G1 hard per-household service bounds and G2 service-first, both network-gated, reporting `network_forced_service`. `tools/stage4d.py` evaluator: band mean/p95/max per zone-day, cap compliance computed ad hoc | (1) a **hard** per-zone daily band limit in the planner (LP: Σ band use over the remaining day ≤ cap − already used), with explicit infeasibility when it conflicts with a network gate; (2) cap-exceedance counts per cap in the evaluator; (3) violation **duration and location** table (per constraint: first/last block, longest run); (4) runner support for scenarios uc_density_mix, s4b_low_enrolment, s4b_branch_limit (configs exist and are validated: `feeders/*.json`, from `tools/feeder_catalogue.py`) |
| **B** charger fail-safe | `simulate`/`feeder_opt`: one-tap overrides, non-acknowledgement (device falls back to the household baseline profile). `edge.py`: gateway-level offline rule (solar-window shifting; not EV-session-aware). `ocpp.py`: generates TxDefaultProfile messages only, **not connected to chargers** | A charger-side **state machine** (NORMAL, DEFERRAL_ACCEPTED, DEFERRED, CONTROL_TIMEOUT, LOCAL_RECOVERY, RECOVERY_COMPLETE, INFEASIBLE) with a control lease, sequence numbers (duplicate/stale commands), and recovery policies A/B/C/D. A seeded communication-failure model. Per-charger transition logs. New module `suryasetu/charger_failsafe.py`, wired into `run_feeder_day` behind a flag |
| **C** as-of enrolment, data | `asof.py` (history view, `enrolment_asof()` diagnostic), `RealDT.asof`, tests L1–L4 (L4 is a negative control only) | `RealDT` enrolment **mode** (`LEGACY_ENROLMENT` default / `AS_OF_ENROLMENT` with a decision date) so devices themselves follow the as-of rule; provenance labels in outputs; original-meter vs copy-population reporting split in every forecast/service table |
| **D** comfort-objective sensitivity | coefficient `OptConfig.w_warm_rs_per_kwh_block = 1.0` (config field; docstring "≈ ₹0.9 per K-hour"). Incentives: flat `[ASSUME]` ₹50/month per enrolled AC home and ₹75/month per EV (`economics.py`); **not usage-linked** | A per-experiment override of that one field (production default untouched); trade-off curve output; a reporting split of optimisation penalty vs incentive vs disutility proxy vs utility cost |

### 2.2 Key design facts found in the audit

1. **Band use is control-induced.** Unmanaged operation uses 0 K·h. Persistence control (R1) already leaves about 10 % of AC zone-days 1 K warm all day (Stage 4D). The planner prices band use at ₹1 per kWh-block, which caps nothing.
2. **Stage 4D caps are execution-layer targets, not limits.** Repayment is rate-limited by AC power and blocked when the network has no headroom, so 13.8 % of zone-days exceeded 2 K·h under C2.
3. **The incentive in the model does not respond to behaviour.** A comfort-coefficient sweep cannot change "incentive expenditure"; it can only change the optimisation penalty and the band-use proxy. This must be stated, not hidden.
4. **Non-acknowledgement today = household baseline profile.** A deferred EV whose charger stops acknowledging runs its fixed baseline profile, which does not catch up. This is the Stage 4D O6 shortfall (93.4 % readiness).
5. **Network-first gating (Stage 4D condition 7) and a hard customer limit can conflict.** When they do, one must yield, and the prompt's governing principle ("the grid's problem must not be silently transferred to the customer") makes this a decision for the reviewers (§6, decision D1).

## 3. Proposed experiment matrix (Phase 3)

### 3.1 Scenarios

All six already exist as validated configurations. **No new scenario parameters.**

| Code | Scenario | Family (load set) | Role |
|---|---|---|---|
| HT | s4b_head_tight | three-DT reference | head binds; flexibility can suffice |
| HI | s4b_head_insufficient | three-DT reference | head binds beyond available flexibility |
| BR | s4b_branch_limit | three-DT reference | branch BR-02 limit |
| LB | s4b_local_binding | high density | DT-01/DT-02 over rating, head has headroom |
| HD | uc_density_mix | high density | the Stage 4A high-density use case (same loads as LB, standard limits) |
| LE | s4b_low_enrolment | 25 % enrolment | low participation |

**Days:** identical to Stage 4D. Every Stage 4B day of each family inside the test period (1 Jun – 31 Dec 2020): 6 stress days plus 15 Aug and 15 Nov. Paired across arms; seeds as in Stage 4D.

**Data layer:** as-of history ON for every Stage 4E arm. Enrolment is LEGACY except in Workstream C.

### 3.2 Arms

**Workstream A: caps and guards** (coordinated unless stated; S = 6 stress days, A = all 8 days)

| Arm | Definition | Scenarios × days | New runs |
|---|---|---|---|
| R1, R5, R6 | Stage 4D baselines | all 6 × A, both modes | HT/HI/LB **reused from Stage 4D** after a bit-identity recheck (D5); new: BR, HD, LE |
| CT2, CT4, CT8 | Stage 4D cap as **target** (execution repayment) on R6 | 5 × S (HT reused) | HI, BR, LB, HD, LE |
| CH2 | **hard** cap 2 K·h/zone-day: planner constraint plus execution enforcement, network-first; explicit `CAP_INFEASIBLE(zone, kh, binding network constraint)` when the network gate prevents it | 6 × S | all |
| G1, G2 | planner guards (network-gated) | HI, LB, HD × S, coordinated; LB/HD also independent | HT reused |

**Workstream B: charger fail-safe** (on R6, coordinated, S)

| Arm | Policy |
|---|---|
| FA | A: no fail-safe (charger falls back to the household profile; the Stage 4D behaviour) |
| FB | B: immediate local recovery at rated power on lease expiry |
| FC | C: staggered recovery (seeded random start within a window, ramp limit) |
| FD | D: network-gated recovery (the DT edge gateway grants headroom; the head limit is known locally only as last received) |

- Each policy runs on HT, LB and HI (head headroom).
- A **mixed failure population** is seeded per scenario-day. Every charger has exactly one condition:
  - 5 % temporary comms loss (2 h);
  - 5 % lost acknowledgement after a deferral (persistent for the rest of the day);
  - 2 % offline throughout;
  - 2 % customer override during deferral;
  - the rest healthy.
- Outcomes are attributed per failure type.
- **Unit-level tests cover the 11 required cases** (§5); the feeder runs cover realistic mixes and rebound.

**Workstream C: as-of enrolment**

| Arm | Definition | Scenarios × days |
|---|---|---|
| R1-AO, R6-AO | R1/R6 with `AS_OF_ENROLMENT` (decision date 1 Jun 2020, live days before it) | HT, LB × A, both modes |
| — | forecast and AC-model evaluation re-run under as-of enrolment; original-meter vs copy-population tables | offline (no feeder runs) |
| — | copy-home diversity: desk evaluation plus one diagnostic (no new synthetic population generated without approval) | offline |

**Workstream D: comfort-objective sensitivity**

| Arm | Definition | Scenarios × days |
|---|---|---|
| W0, W0.25, W4, W16, W64 | R6 with `w_warm_rs_per_kwh_block` ∈ {0, 0.25, 4, 16, 64} (R6 itself is the 1.0 point) | HT, HI × S, coordinated |

**Basis for the range:**
- geometric ×4 steps around the existing 1.0 (≈ ₹0.9 per K·h);
- 0 = band use is free;
- 64 ≈ ₹58 per K·h, which exceeds a whole month's assumed AC incentive (₹50) per kelvin-hour and so brackets any plausible incentive-based valuation;
- every value stays below the comfort-breach weight (₹200) and the transformer hard-cap weight (₹1 000), so the existing priority order is unchanged.

**No coefficient is declared optimal.** The output is a trade-off curve.

### 3.3 Metrics (all scenarios, all arms)

All metrics come from realised loads, independently of the optimiser.

- **Network:**
  - total overload energy;
  - hours above each limit;
  - worst violation (% of its own limit; kW and kVA kept separate);
  - **duration and location** per constraint (first/last block, longest run);
  - number of violated constraints;
  - stress transfer vs R1 and vs independent.
- **Comfort:**
  - band use per controlled zone-day: mean, p95, max;
  - number and share of zone-days above 2/4/8 K·h;
  - zero-baseline zone-days;
  - band-limit breaches (must be 0);
  - **cap outcome per zone-day: within / target missed / hard-limit infeasible (with cause)**.
- **EV:**
  - departure readiness and shortfall (kWh);
  - each shortfall **classified**: physically infeasible (time × power), network-blocked, communication failure, customer override, non-acknowledgement, planner choice.
- **Household:** overrides honoured; non-acknowledged devices; fail-safe transitions and reasons.
- **Fail-safe:** recovery start delay, time to recovery complete, rebound (peak added within 1 h of recovery) on DT and head, recovery energy blocked by headroom.
- **Solver:** relaxed re-plans, statuses, solve time per day and maximum per re-plan, solves per re-plan.
- **Cost and incentive:**
  - feeder purchase cost (₹/day);
  - **optimisation penalty** (band term, ₹, internal only);
  - **incentive expenditure** (flat `[ASSUME]` ₹/month; unchanged by any arm);
  - **customer disutility proxy** (K·h above setting);
  - all reported separately and never summed.

### 3.4 Comparison methods (to be frozen in the manifest)

- Pairing:
  - every arm vs R1 on the same scenario, days and mode;
  - caps and guards also vs R6;
  - FB/FC/FD vs FA.
- Totals and per-day sign counts. No significance claims on 6–8 days.
- The **+10 % matched-persistence** band rule as in Stage 4D, with zero-baseline zones reported in absolute terms.
- **Independent result audit (Phase 7):** recompute overload, band and EV metrics from the raw per-unit outputs with a separate script, not the summary JSON.

## 4. Compute estimate

**Basis:** measured Stage 4D per-scenario-day wall time on one core (2 runs in parallel). Coordinated: HT 165 s, BR 150, LE ≈ 160, LB 250, HD ≈ 250, HI 290. Independent: 70–100 s per family-day. Guard overhead is assumed at ×1.5 under conflicts (×1.0 measured without) and hard cap ×1.3. **Both will be re-measured in smoke tests before freezing.**

| Block | CPU-h | Minimum set? |
|---|---|---|
| Phase 4–5 smoke tests plus Stage 4D bit-identity recheck (2 units) | 1.0 | yes |
| A: R1/R5/R6 on BR, HD, LE (both modes, 8 days) | 4.3 | yes |
| A: CT2/CT4/CT8 on HI, LB, HD, LE (S) | 4.8 | yes |
| A: CT2/CT4/CT8 on BR (S) | 0.8 | optional |
| A: CH2 hard cap, 6 scenarios (S) | 2.6 | yes |
| A: G1/G2 on HI, LB, HD (S) + independent on the high-density family | 4.5 | yes |
| A: G1/G2 on BR, LE | 2.4 | optional |
| A: CH4, CH8 hard caps | 5.2 | optional |
| A: CH2c customer-first variant (decision D1) | 2.6 | recommended optional |
| B: FA–FD × HT, LB, HI (S) | 4.7 | yes |
| C: R1-AO, R6-AO × HT, LB (A, both modes) + offline evaluations | 3.3 | yes |
| C: R5-AO | 1.3 | optional |
| D: 5 coefficients × HT, HI (S) | 3.8 | yes |
| D: 5 coefficients × LB | 2.1 | optional |
| Summary, independent audit, report | 0.5 | yes |
| **Minimum credible set** | **≈ 29.5 CPU-h ≈ 15 h wall** (2 cores; about 8 relaunches across the 2 h background limit) | |
| **Full set (all optional rows)** | **≈ 46 CPU-h ≈ 23 h wall** | |

**Memory:** < 1 GB per worker. **Disk:** < 150 MB of cache. Only aggregates are committed (household-level cache git-ignored).

If smoke tests show the minimum set will exceed **33 CPU-h** (+10 %), I stop and ask before running.

### 4.1 What the minimum set cannot support

- No hard-cap conclusion at 4 or 8 K·h (only 2 K·h).
- No customer-first vs network-first comparison unless CH2c is approved.
- No guard conclusions for low-enrolment or branch scenarios.
- No comfort-coefficient conclusion for transformer-local binding.
- No as-of-enrolment result for R5 (ACDC without safety net).

## 5. Tests to be added (Phase 5)

| Area | Tests |
|---|---|
| Caps | target vs hard behaviour; a hard cap is never exceeded by planner choice; `CAP_INFEASIBLE` emitted (never silent) when a network gate prevents it; comfort band never breached (physics) |
| EV | departure guarantee; network-gated recovery never exceeds DT or shared headroom; shortfall classification |
| Fail-safe state machine (11 required cases) | temporary interruption; persistent failure; lost acknowledgement after deferral; repeated (duplicate) command; stale command (old sequence/expired lease); recovery near departure → INFEASIBLE with shortfall; multiple chargers recovering (stagger bounds rebound); insufficient local transformer headroom; insufficient feeder-head headroom; customer override during deferral; charger offline throughout; also: never exceeds the charger rating, never commits without acknowledgement, every transition logged |
| Household | overrides and non-acknowledgement with the fail-safe enabled; defaults bit-identical when disabled |
| Enrolment | `AS_OF_ENROLMENT` invariant to post-decision-date readings; negative control showing `LEGACY_ENROLMENT` depends on them; default = legacy |
| Data | future-data perturbation on raw meter arrays; copy-home leakage control (home model never reads a sibling); original vs copy reporting split |
| Reproducibility | manifest hash enforced; seeds fixed; rerun of one unit reproduces bit for bit |
| Production equivalence | the existing Stage 4B bit-identity test, plus a new check that every Stage 4E flag OFF reproduces Stage 4D units |

## 6. Risks and unresolved design decisions (need your answer)

| # | Decision | Options | My recommendation |
|---|---|---|---|
| **D1** | When a **hard** customer comfort limit and a network limit conflict, which yields? | (a) network-first (Stage 4D condition 7): the network gate holds and the cap is reported `CAP_INFEASIBLE`; (b) customer-first: the cap holds and the network violation is reported; (c) run both | **(c)**: CH2 network-first in the minimum set plus CH2c customer-first (+2.6 CPU-h). This directly tests the governing principle; neither result is promoted |
| **D2** | Fail-safe parameters | lease 30 min (2 blocks); stagger window 30 min, uniform seeded; ramp ≤ 25 % rated per block; declared flexibility window = plug-in → departure − (energy / rated power) − 30 min margin; failure mix as in §3.2 | as listed. All are ASSUMPTIONS, recorded in the manifest |
| **D3** | Comfort coefficient range | {0, 0.25, 1, 4, 16, 64} ₹ per kWh-block | as listed (basis §3.2) |
| **D4** | As-of enrolment decision date | fixed 1 Jun 2020 (Jan–May data; a winter/spring sample under-observes AC) vs monthly rolling enrolment | fixed date in the minimum set, with the seasonal caveat; rolling optional |
| **D5** | Reuse Stage 4D unit outputs for overlapping arms (R1/R5/R6, CT on HT, G on HT) | reuse after a bit-identity recheck of 2 units under Stage 4E code / rerun all | reuse (saves ≈ 9 CPU-h). If the recheck fails, rerun and report |
| **D6** | Network-gated recovery (FD) information | the charger knows its DT headroom through the edge gateway (local link survives cloud loss) / charger-only information | edge-gateway assumption, labelled ASSUMPTION; FC is the charger-only policy |
| **D7** | Copy-home diversity | desk evaluation plus diagnostic only / generate a new synthetic population | desk evaluation only. Any new population would change the benchmark and must be approved separately |
| **D8** | Budget | minimum ≈ 29.5 CPU-h / full ≈ 46 / custom | your choice |

**Other risks:**
- Hard-cap LP constraints may raise relaxation frequency and solve time; a smoke test will measure it.
- The fail-safe adds per-block logic for every charger; the overhead is expected to be small.
- Small samples (6 days): descriptive results only.
- **L3 replay** remains in every DT-level result.
- The model has no occupant response or comfort perception; K·h is a proxy.
