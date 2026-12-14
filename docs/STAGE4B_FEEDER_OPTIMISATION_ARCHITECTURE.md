# Stage 4B — Feeder-wide optimisation: architecture and formulation

**Status:** implemented; results and validation are in [STAGE4B_VALIDATION_REPORT.md](STAGE4B_VALIDATION_REPORT.md). OpenDSS, frontend and hardware are **not started**.

**Labels.** SIMULATED. The synthetic feeder runs on REAL CEEW meters (repeated); EVs, PV and devices are MODELLED. **Active-power accounting only.**

**Electrical boundary.** This model does not calculate bus voltage, voltage rise or drop, phase imbalance, reactive power, current limits, losses, branch thermal limits or protection.
- **kW and kVA:** every configured limit is an apparent-power capacity (kVA). The model enforces it as an active-power limit L = kVA × configured power factor. The two are never mixed.
- **Branch "capacity"** is an accounting limit on the summed active power below a branch, not a conductor rating.

## 1. Architecture

Mermaid source: `docs/diagrams/stage4b_architecture.mmd`; rendered: `docs/diagrams/stage4b_architecture.svg`.

```mermaid
flowchart TB
    subgraph IN["Identical inputs per transformer (stored feeder config + fixed seeds)"]
        FC1["DT-01: households, devices, enrolment,<br/>persistence forecast, IEX price, weather"]
        FC2["DT-02: …"]
        FC3["DT-03: …"]
    end
    subgraph A["A · Independent (existing SuryaSetu)"]
        LP1["LP DT-01<br/>own objective + local caps"]
        LP2["LP DT-02<br/>own objective + local caps"]
        LP3["LP DT-03<br/>own objective + local caps"]
    end
    subgraph B["B · Coordinated (one feeder LP)"]
        BIG["Σ_t objective_t (unchanged terms)<br/>+ every local constraint of every DT<br/>+ HARD feeder-head limit |Σ net_t| ≤ L_head<br/>+ HARD branch limits |Σ_{t∈b} net_t| ≤ L_b<br/>→ if infeasible: minimise violation, then objective"]
    end
    FC1 --> LP1
    FC2 --> LP2
    FC3 --> LP3
    FC1 & FC2 & FC3 --> BIG
    LP1 & LP2 & LP3 --> SIM["Lockstep plant simulation (simulate.physics)<br/>actual loads, re-plan hourly, execute first block"]
    BIG --> SIM
    SIM --> ACC["Feeder accounting on REALISED loads<br/>transformer · branch · head (kW and kVA)"]
    ACC --> CHK["Independent limit checks + infeasibility / reinforcement warnings"]
```

The Stage 4A hierarchy (Feeder → Branch → Transformer → Phase → Household → Device) is unchanged. Every device stays on its own transformer and phase.

## 2. Mathematical formulation

### 2.1 Sets and data

| Symbol | Meaning |
|---|---|
| $\mathcal{T}$ | transformers (DT-01, DT-02, DT-03) |
| $\mathcal{D}_t$ | enrolled (controllable) devices of transformer $t$; non-participants are folded into its forecast base load |
| $\mathcal{B}^{cap}$ | branches with a configured capacity; $\mathcal{T}_b$ = transformers in branch $b$'s subtree |
| $k = 0..H-1$ | horizon blocks ($H = 96$, $\Delta = 0.25$ h), re-planned every hour; only block 0 is executed |
| $\hat B_{t,k}$, $\hat S_{t,k}$ | forecast uncontrolled load and PV of transformer $t$ (persistence forecast, as in Stages 2–3) |
| $\pi_k$ | IEX day-ahead price |
| $S_t$, $\phi_t$ | transformer rating (kVA) and power factor |
| $L_{head} = S_{head}\,\phi_{head}$ | head active-power limit (kW) from the configured kVA |
| $L_b = S_b\,\phi_b$ | branch active-power limit (kW) from the configured kVA |

### 2.2 Decision variables

| Variable | Meaning |
|---|---|
| $p_{d,k} \in [0, \bar p_{d,k}]$ | power of device $d$ in block $k$; the bound carries EV availability, AC permission and pre-run caps |
| $x_{d,k}$ | device state: EV energy, tank, comfort store, room temperature |
| $n_{t,k}$ | net active power of transformer $t$ (kW, import > 0) |

The rest are the existing auxiliaries: ageing segments, soft- and hard-cap slack, reverse-flow, ramp and comfort slack.

### 2.3 Per-transformer block (unchanged; `optimiser.build_plan`)

For every $t \in \mathcal{T}$, exactly as in the accepted single-transformer optimiser:

**Balance:**

$$n_{t,k} = \hat B_{t,k} - \hat S_{t,k} + \sum_{d \in \mathcal{D}_t} p_{d,k}$$

Each device appears **only** in its own transformer's balance; a test checks the coefficient matrix. That is how "spare capacity at another transformer is never available to a household not connected to it" is enforced.

**Device dynamics and deadlines:**

$$x_{d,k+1} = (1-\lambda_d)\,x_{d,k} + \eta_d\,p_{d,k}\,\Delta - w_{d,k}$$

- **EV:** the energy needed at the departure block is a soft constraint priced at ₹200 per unit, so in practice it is enforced.
- **Pump and geyser:** pre-runs happen only *before* household use, never later; tanks are full by their deadline.
- **AC:** room temperature ≤ comfort limit (soft, ₹200) and ≥ the 23 °C pre-cool floor. Real-meter ACs have a priced 1 K comfort band.
- **No borrowing from tomorrow:** terminal-state penalty.

**Local limits:**

$$|n_{t,k}|/\phi_t \le 0.70\,S_t + o_{t,k} \quad \text{(soft, ₹25/kWh)}$$

$$|n_{t,k}|/\phi_t \le 1.00\,S_t + o'_{t,k} \quad \text{(hard cap, ₹1000/kWh penalty)}$$

Ageing uses convex IEC 60076-7 segments of $|n_{t,k}|/\phi_t$.

**Objective of transformer $t$:**

$$J_t = \sum_k \Big[\pi_k n_{t,k}\Delta + \text{ageing}_{t,k} + 25\,o_{t,k}\phi_t\Delta + 1000\,o'_{t,k}\Delta + 1.0\,\max(0,-n_{t,k})\Delta + 0.6\,|n_{t,k}-n_{t,k-1}| + \sum_{d}\text{ToD}_k\,p_{d,k}\Delta\Big] + \text{comfort and terminal slack}$$

### 2.4 A · Independent optimisation

$$\min J_t \quad \text{s.t. the block of transformer } t \qquad \text{for each } t \text{ separately}$$

This is `optimiser.plan`, the existing SuryaSetu optimiser, unchanged.

### 2.5 B · Coordinated (feeder-wide) optimisation

$$\min \sum_{t\in\mathcal{T}} J_t$$

subject to every transformer block, and **hard shared limits**:

$$-L_{head} \le \sum_{t \in \mathcal{T}} n_{t,k} \le L_{head} \qquad \forall k \qquad \text{(feeder head)}$$

$$-L_b \le \sum_{t \in \mathcal{T}_b} n_{t,k} \le L_b \qquad \forall k,\ b \in \mathcal{B}^{cap} \qquad \text{(branch)}$$

The head and branch flows are lossless sums: the Stage 4A accounting identity. The limits apply in both directions, so reverse flow is limited too.

**Objective unchanged.** No term is added. The coordinated objective is the sum of the unchanged per-transformer objectives. Two consequences follow:
1. **When no shared limit binds, the problem separates.** The coordinated LP then reaches the same optimum as the three independent LPs; tests check this on synthetic and real feeders. Coordination cannot improve purchase cost, ageing or local peaks unless a shared limit is active.
2. **Shared stress is not re-weighted.** A feeder-level preference, such as lowering the head peak below its limit, would need a new objective term. That is a change to the objective and has **not** been made. See section 5.

### 2.6 Infeasibility handling (lexicographic, objective preserved)

Slack variables $v^{+}_{c,k}, v^{-}_{c,k} \ge 0$ are attached to each shared limit $c$, with an upper bound of 0, so the limits are hard.

The solve is lexicographic, with three levels: household service first, then network violation, then the original objective.

0. **Household service.** Let $u_j$ be the household-service slack columns of every transformer block: EV energy at departure, pump/geyser/inverter readiness and reserve, and AC comfort (the existing ₹200 comfort slacks, exposed by `build_plan` as the `service` handle). Solve once **without** the shared limits; this is the separable, independent optimum. Record the reference $U^0 = \sum_j u^0_j$ and add one aggregate row
   $$\sum_j u_j \le U^0 + \tau, \qquad \tau = 10^{-4}\ \text{(kWh-equivalent slack units)}$$
   to every later solve at this re-plan. If a later level is numerically infeasible with this row, $\tau$ is widened along the ladder $10^{-3}, 10^{-2}$, and only as a last resort is the row dropped ($\tau = \infty$). The $\tau$ used is recorded per re-plan (`service_tol`) and its maximum over each run is reported (`service_tol_max`), together with the largest planned excess $\sum u - U^0$ (`service_slack_excess_max`).
   *Why an aggregate row and not per-column caps.* The first implementation fixed $u_j \le u^0_j + 10^{-7}$ for each column. That tolerance sits inside HiGHS's own primal feasibility tolerance (about $10^{-7}$), and the violation pass on one 0.55× unit was then reported infeasible even though it was feasible. One row with a small explicit tolerance holds the same guarantee (total household service is not worse than the independent optimum) and solves reliably.
1. **Solve.** If the solve succeeds and no transformer's plan uses its 100% hard-cap slack $o^{(2)}_{t,k}$ (the existing `ov2` variable), the plan is `optimal`.
2. **Relax** (network violation). This step runs if the shared limits are infeasible (status 2), **or** if the plan meets them by pushing a transformer past its nameplate ($o^{(2)}_{t,k} > 0$). Release the shared slack bounds and minimise the total violation in kWh, with transformer nameplate breaches counted on the same footing:
   $$V^* = \min \Big[\sum_{c,k} (v^+_{c,k} + v^-_{c,k}) + \sum_{t,k} pf_t\, o^{(2)}_{t,k}\Big]\Delta$$
   subject to every device and transformer constraint.
3. **Re-solve** (objective) the original objective $\sum_t J_t$ with the added constraint
   $$\Big[\sum (v^+ + v^-) + \sum pf\, o^{(2)}\Big]\Delta \le V^*(1+10^{-7}) + 10^{-6}$$
   The plan is flagged `relaxed`, with the violation per constraint and block.

**Why nameplate breaches enter step 2 (handbook Step 4B).** The handbook says "a schedule cannot satisfy feeder total while violating an individual DT or branch limit". Without this rule, the BIG = 1000 penalty on $o^{(2)}$ could, in principle, be the cheapest way to meet a hard head limit, so the head would look compliant while one transformer was overloaded. With the rule, the minimum total violation decides, and no transformer breach is traded for head compliance. The objective $\sum_t J_t$ is unchanged; only the order in which the solver resolves an infeasibility is fixed. The test `test_local_nameplate_breach_triggers_minimum_violation_and_is_not_traded_for_the_head` checks this.

**Why household service comes first (handbook Step 2 and Step 3).** The handbook says "no strategy obtains a better peak by leaving EVs short" and that an EV is only flexible "if its required energy can still be delivered before departure". Without level 0, the hard shared limit and the violation pass would both treat the ₹200 comfort slack as one more way to reduce network stress. The first full run (COORD_VERSION 2) did exactly that under the 0.55× head limit: 14 of 366 EV sessions were left short to cut the head exceedance. With level 0, network relief can only come from genuine flexibility. Where that is not enough, the remaining violation is reported. The objective $\sum_t J_t$ is still unchanged, and when no shared limit binds, level 0 returns the same optimum, so the separability result stands. The cost is one extra LP solve per re-plan. The test `test_household_service_is_never_traded_for_network_relief` checks this.

**Reporting rule.** Nothing is reported as a successful intervention while any configured limit is violated in the *realised* (simulated) loads. The report gives:
- the remaining exceedance (kW and kVA) and its duration;
- the binding constraint;
- a model estimate of the additional capacity, labelled as covering the sampled days only;
- the statement that reinforcement or another engineering intervention may be needed.

### 2.7 What the coordinated optimiser knows and can do that the independent one cannot

| | Independent (A) | Coordinated (B) |
|---|---|---|
| Information | its own transformer's forecast, device states, enrolment, price and local limits | **all** transformers' forecasts and device states; the **feeder-head** and **branch** limits; the **topology** (which transformers each branch carries) |
| Decisions | re-time its own devices against its own limits | re-time devices on **every** transformer **jointly**, so that the **sum** stays within the head and branch limits. Example: DT-02's pump pre-runs are delayed by an hour because DT-01's EVs must charge then, keeping the head under its limit |
| Cannot do | see or respect a shared limit | move a device to another transformer, use another transformer's spare capacity, or change any household requirement |
| Objective | $J_t$ | $\sum_t J_t$ (identical terms) |

### 2.8 Rolling horizon and simulation (`feeder_opt.run_feeder_day`, `chain_feeder`)

**Lockstep simulation:**
- All transformers advance block by block together.
- At each re-plan (every 4 blocks; every 12 during the 4 warm-up days), each transformer's EV availability and need are updated exactly as in `simulate.run_day`.
- The plan's first block is applied to the devices through the unchanged `simulate.physics` against **actual** loads.
- Non-participants keep their baseline behaviour.

**Equivalence check.** In `independent` mode the loop reproduces `run_prototype.chain(..., "suryasetu")` **bit for bit**, per transformer, on the real reference feeder. So the coordinated runs differ from the independent runs only in the planner.

### 2.9 Perfect-foresight diagnostic (not deployable)

`chain_feeder(..., forecast="oracle")` replaces the persistence forecast with the actual base load and solar for the day being planned, and (`oracle_devices`) gives the planner the actual metered AC/pump use and the actual EV sessions (arrival availability and energy need). With this, planned and realised flows match block for block (checked on one stress day). It is run only on stress days, for Independent and Coordinated SuryaSetu, and it is labelled **DIAGNOSTIC — not deployable** everywhere it appears. It answers one question: when a realised limit is exceeded, is that because coordination cannot do better, or because the forecast was wrong? It is never used as a strategy result or a claim.

### 2.10 Recommendation logic (handbook Scenario 4, A34)

For each scenario, `feeder_compare.summarise_scenario` checks the strategies on stress days in order of simplicity: Unmanaged → Tariff diverse → Static guarded → Independent SuryaSetu → Feeder-wide SuryaSetu. It recommends the first one whose **realised** loads keep every configured limit (transformer 100%, head, branches) with 100% EV readiness. If none does, it reports that flexibility is insufficient on those days, gives the remaining exceedance and binding constraint, and states that reinforcement or another engineering intervention may be needed. The 80/90/100% thresholds are screening indicators (A21), not statutory limits.

## 3. Module inventory

| Module | Change | Note |
|---|---|---|
| `suryasetu/optimiser.py` | **refactor, no arithmetic change** | `plan()` = `build_plan()` + solve + `extract()`; one SuryaSetu demo day is bit-identical before and after; `build_plan` also returns the household-service slack columns (`service` handle) |
| `suryasetu/feeder.py` | **additive** | `BranchSpec.capacity_kva`, `power_factor`, `limit_kw()`; `FeederConfig.head_limit_kw()`; unused fields omitted from JSON (4A files unchanged) |
| `suryasetu/feeder_opt.py` | **new** | `SharedLimit`, `shared_limits`, `feeder_plan` (coordinated LP + lexicographic relaxation), `run_feeder_day`, `chain_feeder` |
| `tools/feeder_catalogue.py` | **additive** | five `s4b_*` scenarios |
| `tools/feeder_compare.py` | **new** | five strategies × scenarios × days; realised-load limit checks; summaries |
| `feeders/s4b_*.json` | **new** | stress configurations |
| `tests/test_feeder_opt.py` | **new** | 17 tests |
| `results/feeder_opt/*.json` | **new** | per-scenario results and summary |
| `docs/diagrams/stage4b_architecture.*` | **new** | |

**Unchanged:**
- `simulate.py`, `strategies.py`, `edge.py`, `mv_design.py` (hash-guarded), `mv_policy.py`;
- `scenario.py`, `realdt.py`, `run_prototype.py`;
- `dashboard/`, firmware;
- all earlier results and tags.

## 4. Strategies compared (identical inputs)

| # | Strategy | Implementation |
|---|---|---|
| 1 | Unmanaged | `run_prototype.chain(..., "baseline")` per transformer |
| 2 | Tariff-only, diverse timers | `chain(..., "tariff_diverse")` (Stage 2) |
| 3 | Guarded static rules | `chain(..., "static_guarded")` (Stage 2) |
| 4 | Independent SuryaSetu | `chain(..., "suryasetu")` per transformer |
| 5 | Coordinated SuryaSetu | `feeder_opt.chain_feeder(..., "coordinated", shared_limits(cfg))` |

**Identical inputs.** All five use the same households, devices, EV fleet, PV, enrolment mask, weather, prices, persistence forecast, 4 warm-up days and re-plan cadence. `tools/feeder_compare.py` hashes each strategy's inputs per transformer and day, and refuses to report if any differ.

## 5. Proposed (not implemented) objective change

A feeder-level term would let coordination add value even when no limit is violated: for example, a convex penalty on head loading above a soft share of $L_{head}$, mirroring the transformer's 70% soft cap. That changes the optimiser objective and needs separate approval. Two checks would come first:
- that it does not shift stress onto individual transformers;
- that it does not raise household bills.
