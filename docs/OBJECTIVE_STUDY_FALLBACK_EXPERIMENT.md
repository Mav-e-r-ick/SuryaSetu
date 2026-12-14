# Experimental objective study — infeasibility fallback (L1 vs minimax vs lexicographic)

**Project:** SuryaSetu · Team Aura, IIT Mandi · Challenge 03
**Authorised by:** Stage 4B review decisions, Task 2
**Status:** **EXPERIMENTAL, for review.** The production objective is unchanged and nothing is promoted.

**Evidence label.** Everything here is **SYNTHETIC / SIMULATED**: the Stage 4B synthetic three-transformer feeder with real CEEW 2020 household load and modelled PV and EVs. Accounting is active-power only, with kVA = kW / 0.8 (A18).

**Results:** `results/fallback_experiment/<scenario>.json`, `summary.json`
**Code:**
- `suryasetu/feeder_opt.py` (`feeder_plan(..., fallback=)`, `_minimax_fallback`);
- `tools/fallback_experiment.py`;
- `tests/test_fallback_experiment.py`.

---

## 1. Question

The production fallback (Stage 4B) minimises **total overload energy** (L1, kWh) whenever no schedule meets every limit. In the insufficient-flexibility case it reduced violation energy but raised the **worst** overload and the hours above the limit.

The review asked for a lexicographic alternative, compared on identical inputs:

| Variant | Level 0 | Level 1 | Level 2 | Level 3 |
|---|---|---|---|---|
| **l1** (production) | household service held at the independent optimum | minimise total violation energy (kWh) | — | original objective |
| **minimax** | same | minimise **z**, the largest violation of any limit **as a fraction of that limit** | — | original objective, z ≤ z\* |
| **lex** | same | minimise z | among plans with z ≤ z\*(1 + 10⁻⁴) + 10⁻⁵, minimise total violation energy (kWh) | original objective within both caps |

**Normalisation.** Each limit is normalised in its own unit, and the three interpretations are kept separate:
- feeder head and branches: kW slack / configured kW limit, both flow directions;
- transformers: kVA above the hard cap / hard-cap kVA, i.e. percentage of the transformer's own rating.

The evaluator reports every violation in kW, kVA and % of the constraint's own limit.

The optimiser objective terms (cost, ageing, soft caps, comfort, terminal) are not touched. Only the infeasibility pass differs.

## 2. Design

- **All 11 Stage 4B scenarios, all 10 days** (6 stress, 4 ordinary), with the coordinated architecture: 60 units.
- Inputs are checked against the accepted Stage 4B baseline signature, and the l1 results are the accepted Stage 4B COORD_VERSION 3 runs.
- **Exactness shortcut, verified.** A variant can differ from production only on a re-plan that relaxes. `lex` was run for every scenario-day, with relaxations counted on warm-up days too. Where nothing relaxed, the run was checked to **reproduce the production l1 net load bit for bit**; it did in every case, and `minimax` is then identical by construction. Where anything relaxed, `minimax` was solved in full.
- **Perfect-foresight DIAGNOSTIC (not deployable).** Run on the stress days of the three scenarios that relax under it: head_insufficient, low_enrolment and local_binding.
- Every limit is evaluated on **realised** simulated loads, independently of the optimiser.

## 3. Results

### 3.1 Where the fallback is exercised at all

With the deployable (persistence) forecast, only **s4b_head_insufficient** (47–49 relaxed re-plans on 3 of 6 stress days) and **s4b_low_enrolment** (26) ever relax. In the other nine scenarios all three variants are **identical**, verified as above:
- three_dt_reference, uc_head_constraint, uc_heavy_light, uc_ev_mix, uc_pv_mix, uc_density_mix;
- s4b_head_tight, s4b_branch_limit, s4b_local_binding.

In s4b_local_binding and uc_density_mix, DT-01 and DT-02 do exceed their ratings in reality. The persistence forecast never showed the planner a local breach, so the fallback never ran.

### 3.2 Stress days, persistence forecast (deployable)

| Scenario | Variant | Worst violation (% of limit) | Worst kW | Exceedance kWh | Hours above | Violated constraints | EV ready | Relaxed re-plans |
|---|---|---|---|---|---|---|---|---|
| head_insufficient | independent (ref.) | 29.5 % | 66.1 | 1483 | 51.50 | 1 (head) | 100 % | — |
| | **l1** | 30.6 % | 68.6 | **1392** | 52.75 | 1 | 100 % | 47 |
| | **minimax** | **26.0 %** | **58.4** | 1399 | **52.50** | 1 | 100 % | 48 |
| | **lex** | 26.5 % | 59.5 | 1395 | 52.75 | 1 | 100 % | 49 |
| low_enrolment | independent | 17.0 % | 45.0 | 412 | 21.50 | 1 | 100 % | — |
| | l1 | 15.8 % | 41.8 | **403** | 21.75 | 1 | 100 % | 26 |
| | minimax | **15.1 %** | **40.0** | 405 | 21.75 | 1 | 100 % | 26 |
| | lex | 15.2 % | 40.2 | 405 | 21.75 | 1 | 100 % | 26 |

Head limits: 224.4 kW (head_insufficient) and 265.2 kW (low_enrolment). The kW column is % × limit.

Under the deployable forecast, minimax and lex lower the worst head overload by about 10 kW (head_insufficient) and about 2 kW (low_enrolment), at a cost of under 1 % more exceedance energy. The hours above the limit barely change, because forecast error, not the fallback, dominates the realised outcome.

### 3.3 Stress days, perfect-foresight DIAGNOSTIC (not deployable)

Here the fallback runs on every re-plan, so the objective's effect is undiluted.

| Scenario | Variant | Worst (% of limit) | Exceedance kWh | Hours above | Violated constraints |
|---|---|---|---|---|---|
| head_insufficient | l1 | 26.4 % | **916** | **37.75** | 1 |
| | minimax | **14.5 %** | 1172 (+28 %) | 57.50 | 1 |
| | lex | **14.5 %** | 1011 (+10 %) | 50.25 | 1 |
| low_enrolment | l1 | 14.2 % | **304** | **16.50** | 1 |
| | minimax | **10.2 %** | 344 (+13 %) | 22.25 | 1 |
| | lex | **10.3 %** | 314 (+3 %) | 20.25 | 1 |
| local_binding | l1 | 8.8 % (DT-01) | **26.2** | **3.00** | 2 (DT-01, DT-02) |
| | minimax | **2.8 %** | 31.3 | 7.00 | 2 |
| | lex | **2.8 %** | 31.2 | 7.00 | 2 |

### 3.4 Does minimax move violation onto a transformer or branch?

**No, in every run.**
- **Head-binding scenarios:** no transformer or branch has more exceedance energy, more hours above, or a larger worst violation under minimax or lex than under l1. No constraint becomes newly violated. In the perfect-foresight runs, transformer peak utilisation actually **falls**: DT-02 by 9–10 points and DT-03 by 6 points in head_insufficient.
- **s4b_local_binding (oracle):** the violation is already on DT-01 and DT-02. Minimax lowers DT-01's worst overload by 12.1 kW and DT-02's by 2.9 kW. It **spreads** the residual: DT-01 has +3.0 h above and +5.1 kWh, DT-02 +1.0 h and +0.01 kWh. The head is unaffected and no new constraint is violated. This is flattening on the same transformers, not transfer.

### 3.5 Household service, solver

- **EV readiness: 100 %** in every variant, scenario and period. EV shortfall is 0 kWh.
- Level 0 service slack: excess ≤ 9.1e-5 for lex and l1, 0 for minimax. Unmet comfort (AC kelvin-blocks) differs by up to ±7 % between variants in head_insufficient. This is within the same level-0 service cap, so the level-3 original objective trades comfort, cost and ageing differently once the violation pattern changes.
- **Solver statuses:** only `optimal` / `relaxed`; no failure. The `lex` z-cap and `minimax` loosening rungs were never needed beyond the first tolerance.
- **Solve time:** minimax adds one LP and lex adds two per relaxed re-plan. In head_insufficient (persistence) the coordinated solve time per day was 95 s (l1, from the Stage 4B run), 161 s (minimax) and 200 s (lex). The largest single re-plan took 8.1, 16.7 and 22.3 s. The variant runs were made under different machine load from the Stage 4B run, so non-relaxing scenarios also show 5–40 % timing differences. Treat timing as indicative only.

## 4. Interpretation

1. **The trade-off is real and directional.** L1 minimises total overload energy and hours. Minimax minimises the worst overload but spreads violation over more hours and energy. **Lex keeps minimax's worst case and recovers most of the energy**: oracle head_insufficient 1011 vs 1172 kWh, against 916 for l1.
2. **No hidden stress transfer.** Normalising every limit by its own rating stops the minimax from relieving the head by loading a transformer. No transformer or branch got worse in any head-binding run.
3. **With today's forecast, the choice matters only in one scenario.** Under persistence the fallback rarely runs. If better forecasting (Stage 4C) lets the planner see more constraints, the fallback runs more often and this choice becomes more consequential.
4. **Which measure matters is an engineering decision, not a modelling one.** Thermal stress and protection respond to the worst excursion. Energy-based ageing and customer-minutes respond more to duration. This study cannot settle which is right without the electrical and thermal modelling that is out of scope (no OpenDSS, no thermal model).

## 5. Recommendation (for review; nothing changed)

- **Keep `l1` in production for now** (accepted Stage 4B behaviour).
- If the reviewers prefer limiting the worst excursion, **`lex` is the candidate**, not pure minimax. It matches minimax's worst case at much lower energy and hour cost, and costs one or two extra LPs per relaxed re-plan.
- A promotion decision should wait for the Stage 4C forecast results (which change how often the fallback runs). Ideally it should also wait for an engineering view on worst-case versus duration.

## 6. Limitations

- Same as Stage 4B: synthetic feeder, active power only, lossless, small sample (6 stress days), no voltage/thermal/protection modelling.
- "Hours above" counts 15-minute blocks above the limit by more than 1e-6 kW.
- The minimax tolerance (10⁻⁴ relative, 10⁻⁵ absolute in normalised units) was not tuned.
- Solve-time comparison is confounded by machine load (§3.5).

## 7. Changed modules (experiment commit)

| File | Change |
|---|---|
| `suryasetu/feeder_opt.py` | `FALLBACKS`, `ZTOL_*`; `feeder_plan(..., fallback="l1")` with the production branch unchanged; `_minimax_fallback`; `fallback` passed through `run_feeder_day` / `chain_feeder`; `FeederRun.warm_relaxed` |
| `tools/fallback_experiment.py` | **new**: runner, realised-load evaluator, transfer test, summary |
| `tests/test_fallback_experiment.py` | **new**: 5 tests (production default unchanged and bit-identical; minimax ≤ l1 worst case; lex keeps the minimax worst case and has energy ≤ minimax; service held; transformer breach counted on its own rating) |
| `.gitignore` | `results/fallback_exp_cache/` |
| `results/fallback_experiment/*.json` | **new**: results |
