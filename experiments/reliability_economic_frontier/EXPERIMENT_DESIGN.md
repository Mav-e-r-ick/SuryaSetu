# Experiment design: reliability-constrained economic optimisation

Branch: `experiment/reliability-economic-frontier`. This is an isolated experiment. No file under `suryasetu/`, `results/`, `docs/` or `tools/` is changed. The judge run `2bdbb2a7df23e367` is re-solved at the start and at the end of every experiment run, and must stay identical: same run ID, same flows, ₹4,073.20.

## 1. Question

What is the best operating strategy for the full-site synthetic network? "Best" means the strategy that maximises net economic value while every rated asset stays within an explicit reliability margin and every customer service constraint is met. The experiment also tests the result under demand error and under partial customer delivery.

A strategy that only looks better financially is not an answer. Network limits are never relaxed to get a solution, essential loads are never removed, and relevant costs are never left out.

## 2. Formulation

### 2.1 Decision levels

| Level | Decision | How it is chosen |
|---|---|---|
| Outer (programme design) | Residential participation *p* (% of 234 eligible homes) | Bisection on *p*: the smallest *p* with zero exceedance of the margin target (`diagnose.threshold`). |
| | Enrolment order σ | Five orders compared (§5D). |
| | BESS-1 availability | 0 % or 100 %. |
| | Facility shares | As in the judge run, or 0 %. |
| | Network margin μ | ASSUMED: 100, 99.75, 99.5, 99.25, 99.1, 99, 98, 95 or 90 %. |
| Inner (day-ahead schedule) | 15-minute set-points of every enrolled device, facility store and BESS-1 | Production Stage 13 feasibility-first LP (unchanged). |

### 2.2 Inner problem (production engine, unchanged)

For every rated asset *a* and interval *t*, the active-power flow P_{a,t}(x) is built from the leaf loads the schedule x produces.

1. **Network stage.** Minimise Σ_{a,t} (s⁺_{a,t} + s⁻_{a,t}) subject to −μ·L_a − s⁻ ≤ P_{a,t}(x) ≤ μ·L_a + s⁺. The optimum is v\*.
2. **Energy stage.** Keep the network violation at v\*. Minimise site import energy, allowing +1 kWh (judge setting).
3. **Cost stage.** Minimise Σ_t P_{SS-1,t} · π_DAM,t · Δt plus BESS throughput wear.

These service constraints hold at every stage:
- Stores end no lower than unmanaged.
- EV departure energy is met.
- Air conditioners stay inside the 1 K comfort band.
- Protected and critical loads are unchanged.
- BESS state of charge stays between 10 and 90 % and ends at or above its starting level.

**Plan status.** The plan is FEASIBLE if v\* ≤ 0.001 kWh. Otherwise it is **NO FEASIBLE PLAN**. The margin is never relaxed automatically.

**Margin implementation.** The margin μ uses the engine's existing configuration field `network.limit_scale_pct`, with scope `all`. The constraint P[a,t] ≤ μ·L_a therefore applies to all 15 rated assets. The same scaled limits feed the LP, the verifier and the network check. The true ratings in `ctx.lims` are never changed; this is asserted on every solve.

### 2.3 Evaluation (this experiment)

Every schedule is judged against the true ratings L_a. Exceedance of the margin target μ·L_a is reported separately.

### 2.4 Economic objective

Net value is evaluated outside the LP, on two separate bases that are never added:

```
NV = V_basis − Rewards − Programme_O&M − BESS_ownership − Transaction − Losses − NonDelivery + CapacityValue
```

| Term | Definition | Label |
|---|---|---|
| V_A | Procurement-cost reduction: Σ (unmanaged − optimised SS-1 import) × P-DAM × 0.25 h. Every kWh is valued at the run price, so A does not rely on take-or-pay. | MODELLED |
| V_B | Market-position benefit from `remarket.ledger.procurement` under the assumed contracted portfolio: take-or-pay conventional block, contracted solar, DAM / G-DAM / RTM. | MODELLED on an ASSUMED portfolio |
| Rewards | ₹2 per verified evening kWh, capped at 60 % of (V − BESS-only value − programme − transaction). This is the repository rule `adoption.budget`, applied to each basis. Only verified delivery is rewarded. | ASSUMED parameters |
| Programme O&M | Residential programme, annualised daily equivalent, from `commercial.programme_daily`. It scales with enrolled homes and devices. | ASSUMED cost registry |
| Facility programme | Not computed (no data), so every net value is an **upper bound**. | NOT COMPUTED |
| BESS ownership | BESS-1, 600 kWh, repository route A (utility-owned, 11 %, 12 years). Charged when BESS-1 participates. | ASSUMED |
| Transaction | ₹0.30 per verified kWh. | ASSUMED |
| Losses | Inside the energy accounting (BESS round trip, AC decay); not deducted a second time. | MODELLED |
| Non-delivery | Reported as explicit scenarios (R100, R75, R50, DECLINE, ACCEPT_FAIL), never as an expected value. No probabilities are invented. | MODELLED scenarios |
| Capacity value | No defensible mechanism exists in the repository. | NOT COMPUTED (0) |
| Conventional energy | Under basis B, conventional energy is sunk (take-or-pay). If it is not sunk, basis A is the appropriate view. | Stated |
| Retail bill changes | Transfers. Excluded from net value, shown separately in the DISCOM view. | MODELLED |

Neither basis is turned into an annual figure. There is no NPV or IRR, because there is one reference day and no cash-flow model.

### 2.5 Why the LP objective is not changed to "maximise net value"

Programme and reward costs are driven by *which* homes enrol, which is an integer choice per home. They are not driven by the 15-minute set-points. The repository's LP already does the right thing inside a fixed enrolment: network first, then service, then energy, then cost. Maximising net value subject to reliability is therefore solved as an outer search over (p, σ, BESS, μ) with the production LP inside. That needs no engine change.

### 2.6 Production-engine change identified (not applied, approval needed)

When the margin target is unreachable, the network stage minimises total exceedance of μ·L. That can leave **true** overload, above L itself, that the 100 % plan did not have. This was verified: at μ = 95 %, the best-effort schedule has 10 to 12 kWh above 265.2 kW, against 0 kWh at μ = 100 %. The engine labels such a schedule NO FEASIBLE PLAN, so it is never approved.

A safe "best-effort margin" would need a two-tier network stage: first minimise violation of L (hard rating), then minimise violation of μ·L. That changes `stage13/feasible.py`, so it is proposed only. The experiment never relies on it.

## 3. Separation of evidence

| Label | Items |
|---|---|
| MEASURED (inputs) | CEEW household meters (repeated over 234 homes); NASA POWER weather; IEX DAM / G-DAM / RTM prices (internal at 15 minutes, hourly in public outputs). |
| MODELLED | The synthetic full-site network and ratings; device models; every schedule, flow, overload and procurement figure. |
| ASSUMED | Participation, enrolment order, margin, portfolio, reward and transaction rates, programme and BESS cost registry, reinforcement asset life (break-even only), demand-error multipliers. |
| HYPOTHETICAL | A battery below FDR-01. No validated location exists. |
| NOT COMPUTED | Reinforcement cost, facility programme cost, capacity value, co-optimised downstream battery power, historical error distributions at FDR-01. |

## 4. Topology fact that drives the results

FDR-01 (265.2 kW) feeds only BR-01 and BR-02, and through them DT-01, DT-02 and DT-03: the 234 eligible homes and their PV. COM-1, WTR-1 and BESS-1 hang directly off PF-1. HOS-1 and DEP-1 are on PF-2 and IND-1 is on PF-3.

**Only household flexibility can change the FDR-01 flow.** Commercial and industrial flexibility, and BESS-1, change procurement value but cannot relieve FDR-01. Every run tests this numerically, using the per-segment FDR-01 flow change and `electrically_upstream`.

## 5. Experiments

### A. Network margin

- Margins: 100, 95 and 90 %, applied to all rated assets.
- Intermediate margins for the frontier: 99.75, 99.5, 99.25, 99.1, 99 and 98 %.
- The tightest feasible margin is found by bisection at 100 % households.

For each margin the experiment reports:
- whether a feasible plan exists, and the participation threshold;
- the flexibility still required (residual kWh and kW at 100 % households);
- which segments provide the FDR-01 relief, and any new bottlenecks (assets that reach the target only after optimisation);
- energy shifted, procurement value on bases A and B, programme and reward cost, and net value;
- true-rating overload of the best-effort schedule, and remaining headroom.

The participation threshold is also mapped against the FDR-01 rating, scaled from 90 to 110 % with the other assets at their ratings.

### B. Forecast robustness (deterministic stress tests)

Historical forecast-error series at FDR-01 resolution, with their time structure, are not stored in the repository. Every multiplier is therefore a **deterministic stress test, not a forecast or a probability**.

Error e ∈ {−10, −5, −2, −1, +1, +2, +5, +10} %. A positive e means demand above forecast (the forecast under-predicted). A negative e means demand below forecast.

There are two definitions of the stressed demand:
- **total**: the whole FDR-01 net flow × (1+e). This is the red-team definition, reproduced first: +1 → 15.4, +2 → 31.4, +5 → 85.5, +10 → 182.7 kWh.
- **base**: only the non-controllable household base load of DT-01/02/03 × (1+e).

Three modes are compared:
1. **Fixed schedule**: the judge schedule held fixed while demand differs by e.
2. **Margin-hedged plan**: a schedule optimised on the central forecast at margin μ, so the margin is the hedge, and then exposed to e. Plans that are not FEASIBLE are labelled not approvable.
3. **Re-optimisation**: the LP is re-run with the realised demand known. This represents a perfect intraday update. The experiment records the threshold participation and the largest demand rise that 100 % households can absorb.

### C. Resource portfolio (per margin)

| Strategy | Configuration |
|---|---|
| FLEX | Households (threshold, or 100 %) plus C&I at judge shares; BESS-1 off. |
| HYBRID | FLEX plus BESS-1. |
| BESS1_ONLY | No customers; BESS-1 at its existing PF-1 location. |
| HOUSEHOLDS_ONLY | Households only. |
| C&I_ONLY | C&I only. |
| FLEX(100 %) + hypothetical battery below FDR-01 | Sequential sizing on the residual, with the same technical parameters and C-rate as BESS-1. Cost from repository route A (ownership) and route B (capacity contract). Recharge only inside headroom below the target. |
| REINFORCEMENT | FDR-01 rating raised to (peak ÷ μ), with and without flexibility. No quotation is used. The break-even annual cost, and the capex per added kW at the repository 11 % rate and assumed 15, 25 and 35-year lives, are computed against the cheapest alternative. |

Contributions are recomputed from backend deltas for every segment and every rated asset.

### D. Household selection (100 % margin, flexibility without BESS-1)

All orders are ex-ante, built from recorded device profiles. No response probability is used.

| Order | Basis |
|---|---|
| random | Engine seed 4417 (baseline), plus 5 further seeds. |
| max flexible kW | Sum of device kW. |
| network contribution | Device kWh inside the 16 unmanaged FDR-01 overload intervals. |
| economic value | Evening device kWh × (price − daytime mean). |
| combined | Mean of the network and economic ranks. |

For each order the experiment records:
- the threshold participation and enrolled homes;
- programme cost and net value;
- non-delivery scenarios.

The residential viability test computes the programme-cost reduction needed for the household segment to cover its own costs:

```
value − rewards − transaction ≥ programme
```

The opt-in-once, automatic-scheduling and override model is described as a proposal only. Rewards follow verified delivery only.

### E. Economics and KPI table

One row per strategy × margin, with the unmanaged baseline alongside. `comparison.csv` holds every row; `scenario_results.json` holds every detail.

Columns:
- feasibility;
- overload against the true rating, and exceedance of the margin;
- FDR-01 utilisation and headroom; system utilisation and headroom;
- energy shifted and net energy;
- evening peak reduction (kW and %);
- A, B, rewards, programme cost, BESS cost;
- net value A and net value B.

### F. Pareto frontier

The frontier plots FDR-01 headroom against the true rating, versus net value (A and B separately). Only FEASIBLE plans count as frontier points; others are shown as infeasible markers. Reinforcement and the hypothetical battery are shown at their break-even or base costs and labelled conditional.

## 6. Validation (Phase 5)

`test_reliability_economic_frontier.py` covers:
- **Baseline reproduction**: run ID and every headline figure.
- **Network constraint**: margin rows (a) are FEASIBLE with zero target exceedance; (b) never carry a FEASIBLE label with target exceedance; (c) true ratings are unchanged.
- **Energy conservation**: flows equal the sum of leaves, and the shifted / net figures reconcile.
- **Service constraint**: the engine's 10-item checklist passes on FEASIBLE plans.
- **BESS state of charge**: within limits for every plan, and for the hypothetical battery.
- **Uncertainty**: the reproduction values, monotonicity in e, and mode ordering.
- **Enrolment order**: orders are permutations of the 234 homes; nested enrolment is monotone.
- **Segment economic reconciliation**: the sum over segments equals A.
- **Procurement ledger reconciliation**: supply equals drawal in every interval.
- **Benefits never added.**
- **Judge run unchanged.**

The full relevant regression suite (`tests/`) is run as well, and failures are reported, not skipped.
