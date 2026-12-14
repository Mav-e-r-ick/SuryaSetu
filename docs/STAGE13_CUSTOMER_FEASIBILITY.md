# Stage 13 — customer-led flexibility, feasible grid operation and verified benefits

The product now shows one connected process:

**understand consumption → recommend a schedule → customer accepts or declines → backend optimisation → network feasibility check → energy and market impact → customer benefit from verified (simulated) delivery.**

Everything runs on the full-site *synthetic* network. The recorded DT #4417 replay and its measured Meena are unchanged, sit on Operations, and are never merged with this network.

## 1. Step A — feasibility diagnosis (before any UI work)

Source: `python -m suryasetu.experiments.stage13.diagnose`, which writes `results/stage13/feasibility_diagnostic.json`. The diagnosis uses the actual topology and limits. No rating was raised, no demand was removed and no constraint was relaxed.

| Question | Finding |
|---|---|
| Which asset overloads? | Only **FDR-01**, the residential feeder rated 265.2 kW. In the unmanaged case it peaks at 315 kW and overloads by 93.3 kWh. |
| When? | 16 intervals, **21:45–01:45**: the late-evening tail and after midnight. |
| What is below it? | DT-01, DT-02 and DT-03, which together are all 408 homes. The schedulable devices are household AC, pumps and EVs. |
| Which resources can reduce it? | Household AC and EV charging. Pumps make no difference: without pumps, 100 % participation still reaches zero overload. |
| Does daytime shifting create another overload? | No. In the feasible plan, all 15 rated assets are within limits in all 96 intervals. |
| Is BESS-1 positioned to help? | **No.** It connects at PF-1 through BESS-1-TX, alongside FDR-01 rather than below it. Even with the battery fully available, the minimum overload is unchanged. |
| Hospital restoration (TIE-12)? | This is a separate check. In the feasibility-first runs the hospital-first transfer is feasible. In the standard-mode 40 % run it was not (healthy feeder +13 kW). |
| Can any supported configuration satisfy all limits? | Yes. Minimum overload by household participation: 0 % → 93.3 kWh, 40 % → 29.3, 80 % → 4.8, 87 % → 0.25, **88 % → 0**. Without AC, 100 % participation still leaves 20.7 kWh; without EV, 33.7 kWh. |

**Classification: B — solvable only with additional confirmed resources.** It needs 88 % of eligible households to enrol their AC and EV; pumps don't matter here.

> **88 % is an ASSUMED SCENARIO on the synthetic network.** It is the smallest modelled participation at which the optimiser finds zero overload. It is not observed, forecast or expected customer adoption, and it says nothing about uptake on any real network.

The alternative is **D**: an *assumed* FDR-01 upgrade to 107 % of its rating at the default 40 % participation, or 119 % with no flexibility. Any such run is labelled as an upgrade scenario, never as the existing network.

It is not A, because the optimiser's own minimum is 29.3 kWh at 40 %. It is not C, because the battery is on another branch.

## 2. Feasibility-first operating mode

This is a new, separately tested class: `stage13.feasible.FeasibleProblem`, a subclass of the reviewed `stage11e.cityopt.CityProblem`, which is itself untouched. It is used only when a configuration sets `mode: "feasibility_first"`. Default runs and every earlier run ID are unchanged; for example, `482bb8275807a2ff` is still base mixed with 29.35 kWh overload.

Each stage is solved and then locked before the next:

1. **Network:** minimise total overload above every rated asset limit.
2. **Service:** the device and store models' hard constraints. These cover AC comfort band, pump tank, EV same-energy-in-window, facility inventories and process limits, protected clinical and process loads, and BESS power and state of charge.
3. **Energy:** minimise total site energy, then allow at most `energy_allowance_kwh` above that minimum. The demo uses 1 kWh (0.003 % of daily energy). With 0 kWh no pump moves, because tanks have a small standing loss.
4. **Cost:** minimise procurement cost.

`stage13.plan.plan_block` sets the plan status. A plan is **FEASIBLE** only if all ten hard checks pass:

1. Essential and non-scheduled loads are unchanged.
2. Stores end no lower than they start.
3. Pumps and EVs are not below their unmanaged daily energy.
4. AC stays inside its comfort band.
5. Facility inventories and process limits hold.
6. EV departure energy is met.
7. BESS power and state of charge stay within limits.
8. Every rated asset is within its limit in all 96 intervals (tolerance 0.001 kW).
9. No duplicate operation: no device exceeds its unmanaged energy by more than its store size plus standing loss.
10. Energy accounting reconciles.

Otherwise the status is **NO FEASIBLE PLAN** and the result is a `DIAGNOSTIC — NOT AN APPROVED OPERATING SCHEDULE`. The diagnostic lists:
- the overloaded assets, with their intervals and remaining overload;
- the resources below each overloaded asset;
- the battery's position;
- the options: more confirmed participation, an assumed upgrade, or storage below the overloaded asset.

## 3. Customer app (Meena — modelled household)

**Customer & plan → Customer app.** The persona is DT-02 home 48, labelled as a *modelled* household. She is the first home outside the 88 % enrolment cohort that has both an AC and a pump, so her decisions add flexibility rather than replace it.

**Screens:**
- **Home:** today's modelled appliance energy, eligible equipment, recommended schedule, potential benefit and participation status.
- **Equipment:** for each appliance, rated power, energy, normal time, required duration, permitted window, classification and constraints.
- **Advice:** for each appliance, original vs recommended time, daily energy, evening energy, local DT-02 solar, DAM price, bill effect on the assumed ToD tariff, expected reward, and the network reason: unmanaged FDR-01 and DT-02 loading in the blocks the advice moves energy away from and to. Each has Accept, Decline, Leave unanswered, and choose another permitted time.
- **Rewards:** verified kWh and kW, her reward, and the programme's budget, cost and net value for the selected delivery scenario.

**How decisions reach the model:**
- The recommendation is a **backend preview run** of the active configuration with her devices accepted.
- Accept, decline, no response and another window become `customer_decisions` in the run configuration. `engine.apply_decisions` applies them, and the backend re-optimises the whole site to produce a new run ID.
- Decline and no response leave the device on its normal schedule. An unanswered recommendation is never counted.
- Another window limits added operation to that window, intersected with the device's own permitted window. `FeasibleProblem` adds rows p[t] ≤ base[t] outside the window, so the device can only run as normal there. This choice is accepted only in feasibility-first mode.

**What is withheld:** whole-home series and bills. The rest of the home's load comes from a real CEEW meter whose licence is unverified, so every household figure is computed from the modelled appliances only.

Example: accepting the pump moves 0.46 kWh out of 19:00–21:15 into 13:00–14:00 and 14:30–14:45, for +0.016 kWh of tank standing loss, a bill change of −₹0.81/day on the assumed ToD tariff, and a reward of ₹0.92 at R100.

## 4. One run drives every page

The judge run is the Stage 13 plan with Meena's pump accepted, run `b371e4a5f1e5377d` when created through the API. The browser journey creates an equivalent run named "+ Meena's decisions". These pages all read the active run's ID:
- Studio
- Feasibility & plan
- Renewable & market A–E
- Impact (including carbon)
- DISCOM view
- the customer app

Each page's cache is keyed by run, so no earlier scenario's figures stay on screen.

| Quantity (judge run) | Value |
|---|---|
| Plan status | FEASIBLE, 10/10 checks; 0 overload on all 15 assets × 96 intervals |
| Evening peak (SS-1) | 1,776 → 1,629 kW; whole-day peak 1,776 → 1,673 kW |
| Energy | shifted 1,610 kWh; removed 18–23: 808 kWh; added 09–17: 977 kWh; additional consumption 1.38 kWh; BESS loss 0.33 kWh; **net +1.71 kWh** (labelled "shift with added energy") |
| Procurement-cost reduction (engine, all at DAM) | ₹93,455 → ₹89,382, a reduction of **₹4,073/day** |
| Market-position benefit (Stage 12 ledger, assumed contracts) | **₹4,632/day**. DAM 10,856 → 10,053 kWh; G-DAM 363 → 324 kWh; RTM 0. Trading profit NOT COMPUTED |
| Carbon | Average factor (CEA 0.710): +1.2 kg/day. Time-specific Grid-India mix: −147 kg/day. Neither is marginal; both are shown |
| Programme (R100) | 771 verified kWh; programme cost ₹1,512; net system value ₹2,867; budget cap ₹1,720; paid ₹1,542 |
| Hospital restoration (TIE-12, hospital first) | feasible |

**Low response, from the DISCOM view of the same run.** The plan is feasible only if customers deliver what they confirmed.

| Scenario | FDR-01 overload | Market-position benefit | RTM purchases |
|---|---|---|---|
| R25 | **65.6 kWh** | ₹1,182 | — |
| Accept but fail | **93.3 kWh** | **−₹395** | 1,607 kWh |

The page says so and invents no reserve.

### Two cost figures, two definitions (never added together)

| Figure | Definition | Source |
|---|---|---|
| **Procurement-cost reduction**, ₹4,073/day | Σ over 96 intervals of (unmanaged site import − optimised site import) × price × 0.25 h. Every kWh drawn at SS-1 is valued at the run's price series (P-DAM, IEX 2025-06-20). There are no contracts. | `engine.economics_block` → `modelled_procurement_cost_reduction_rs` |
| **Market-position benefit**, ₹4,632/day | (unmanaged − optimised) cost of the market position only: DAM + G-DAM + RTM purchases minus sales, each at its own clearing price. An ASSUMED contracted portfolio (conventional block, contracted solar, green target) covers part of demand first, and its cost is identical in both cases, so it is excluded. | `remarket.ledger.procurement` → `benefit.rs` |

The two figures differ because the market-position figure:
- removes contracted energy;
- prices the green-target share at G-DAM;
- counts the extra 331 kWh of contracted conventional energy taken within its take-or-pay block at zero marginal cost (this is the `benefit.conventional_change_kwh` figure that the API reports beside the benefit).

Neither figure is trading profit, which is NOT COMPUTED.

## 5. Rewards

- **What earns a reward:** verified evening kWh × the delivery reward (₹2/kWh, assumed and configurable) × the programme's pro-rata factor (the budget cap).
- **What earns nothing:** enrolment, notification and pressing Accept. Her reward is ₹0 when she declines, in accept-but-fail, and in meter failure (unverified).
- **What Flex Credits are:** bill-credit points. They are not carbon credits or RECs.

## 6. Tests

`tests/test_stage13.py` has **18 test functions**. Five of them are parametrised, so pytest collects **23 test cases**: three window cases, three network-scaling cases and two browser widths. Before Stage 13 the full suite had 577 tests; with these 23 cases it has **600**. The test functions cover:
- earlier run IDs and the standard mode are unchanged, and no historical result has changed;
- the feasible plan has zero overload and passes all checks;
- infeasible runs are reported honestly, with FDR-01, the battery position and the diagnostic label;
- the 88 % threshold, from the optimiser's own network stage;
- no demand is shed, energy is reconciled, and BESS net = losses + change in state of charge;
- zero participation reproduces the unmanaged case;
- accept changes the backend scenario; decline keeps the normal schedule; no response is not counted; another window restricts operation;
- decision validation;
- non-delivery restores demand, late operation lands in 23:00–24:00, and double operation adds exactly the energy that wasn't removed;
- one run ID drives household, market, carbon and DISCOM, and positions update between runs;
- the household reward follows verified delivery;
- the browser journey at desktop (1,360 px) and mobile (390 px) widths.

## 7. Limitations

- The network, devices and participation are synthetic or assumed: this is not TPDDL topology. Delivery is simulated, never measured.
- The 88 % participation is an assumed scenario, not observed uptake.
- No AC power flow, so network I²R losses are NOT MODELLED.
- The rest of each home's load is a real CEEW profile, so per-home bills are withheld.
- Market prices are IEX 2025-06-20 replayed against a 2020 load day, so they are not contemporaneous.
- The contracted portfolio is assumed.
- Facility programme costs, battery sizing and reinforcement costs are NOT COMPUTED.
- Restoration feasibility covers only the recorded TIE-12 transfers.

## 8. Independent check and fixes

A separate reviewer checked every claim with their own scripts. Five claim areas passed:
- default behaviour unchanged;
- the diagnosis, including the 87 % / 88 % threshold and the 107 % upgrade;
- energy accounting;
- rewards and withheld data;
- low-response overloads, which are computed rather than hard-coded.

Two failed, and both are fixed:
1. **Network-limit scaling was applied twice in the plan check.** A run with an FDR-01 upgrade at 105 % could be labelled FEASIBLE while it still overloaded. The plan now uses the run's own limits and also requires the optimiser's minimum overload to be ≤ 0.001 kWh. A new test covers 95 %, 105 % and 107 %.
2. **"Another window" was not enforced**, because normal operating blocks stayed open up to rated power. It is now enforced by the extra rows described in section 3, with tests for three windows.

Smaller items also fixed:
- the network reason now refers to the moved blocks;
- the "moved from → to" times are computed by the backend;
- the expected reward includes the pro-rata factor;
- the demo note wording;
- the Studio mode label;
- the Stage 12 ledger's overload tolerance is aligned to the network check's 0.001 kW.

The check-9 bound for AC (store capacity plus standing losses, about 4 kWh) is loose but documented. The largest actual device increase is 0.04 kWh.
