# SuryaSetu: reliability-constrained economic optimisation (red-team improvement)

**Experiment branch:** `experiment/reliability-economic-frontier`. This is an isolated experiment and nothing is committed.

**Inputs:** the full-site synthetic network, one reference day (20 June), the production engine unchanged, and the judge run `2bdbb2a7df23e367`, reproduced. Every number below is read from `baseline_reproduction.json` and `scenario_results.json` by `write_report.py`. No number is typed by hand.

**Evidence labels:**
- MEASURED inputs: CEEW meters, NASA POWER, IEX prices.
- MODELLED: engine results on the synthetic network.
- ASSUMED: participation, margins, portfolio, reward rate, cost registry.
- HYPOTHETICAL: a battery below FDR-01.
- NOT COMPUTED: no defensible input exists.

Two value bases are reported and **never added**:
- **A**: procurement-cost reduction, with every kWh valued at the P-DAM price.
- **B**: market-position benefit under the ASSUMED contracted portfolio.

All net values are ₹ per day-equivalent on one reference day. Facility programme costs are NOT COMPUTED, so every net value is an **upper bound**. No annual figure, NPV or IRR is derived.

## 1. Executive decision table

| Question | Answer |
|---|---|
| Best reliability configuration (existing resources) | **99.1 % margin on every rated asset, targeted enrolment (network contribution), 65 % of homes, BESS-1 not used.** It is FEASIBLE with 2.39 kW of FDR-01 headroom and net ₹1,009 (A) / ₹1,559 (B). Existing resources cannot go tighter than 99.06 % (2.49 kW). |
| Best economic configuration | **100 % rating, targeted enrolment at 48 % of homes, C&I flexibility, no BESS-1.** Net ₹1,156 (A) / ₹1,703 (B), with 0 kWh overload but 0 kW headroom. |
| Best trade-off | **99.25 % margin, targeted enrolment, 56 % of homes.** Headroom 1.99 kW. A +1 % demand rise on the fixed schedule gives 0.00 kWh (the best economic plan gives 8.81 kWh). Net ₹1,069 (A) / ₹1,617 (B). It gives up ₹87 a day-eq (A) compared with the best economic plan. |
| Minimum household participation | **48 % (112 of 234 homes)** with targeted enrolment, against 88 % for the engine's random order and 87 to 93 % across six random orders. |
| Most valuable C&I segment | **Industrial**: ₹1,525/day value (A), net upper bound ₹872. No C&I segment can relieve FDR-01: they are not electrically upstream of it. |
| Is BESS justified? | **BESS-1 at PF-1: no.** It adds ₹15 (A) / ₹18 (B) a day against ₹4,501/day-eq ownership, and has exactly 0 kW effect on FDR-01. Even if its capital is sunk, operating it nets about ₹6 after wear. A battery below FDR-01 is the only battery that helps; it is HYPOTHETICAL and NOT VALIDATED, and it is worth considering only if a ≤95 % margin is mandated (see C). |
| Is a 95 % margin robust? | **A 95 % margin is not achievable with existing resources.** At 100 % of homes the plan is still 22.4 kWh short of the target. Its best-effort schedule has 10.1 kWh above the **true** rating, where the 100 % plan has 0. With demand known in advance, 100 % of homes can absorb at most a +1.6 % rise in household base load. |
| Does net value beat the baseline? | **Yes on the programme basis.** The judge run is −₹3,557 (A) / −₹3,155 (B) including BESS-1 ownership, or ₹944 / ₹1,346 with BESS-1 sunk. The best economic plan reaches ₹1,156 / ₹1,703. **For the DISCOM's own cash position, no.** After customers' retail bill reductions (−₹1,981) it is −₹825 (A) / −₹279 (B). |
| What remains unproven | See the list below the verdict. |

What remains unproven:
- Facility (C&I) programme costs.
- Delivery by real customers, and whether enrolment by network contribution is achievable in the field.
- Historical demand-error distributions at FDR-01.
- The cost of reinforcement.
- A site, connection and protection study for any battery below FDR-01.
- A representative year.
- Capacity or reliability value.

### Verdict: **CONDITIONALLY RECOMMENDED**

**Recommended operating strategy:**
- Enrol households by their contribution to the feeder constraint (about 56 % of homes).
- Schedule them together with C&I flexibility against a small 99.25 % margin.
- Re-optimise intraday when demand updates.
- Do not justify BESS-1 on this network.

**Conditions:**
1. Facility programme costs must stay below the remaining upper-bound value (₹1,069 a day on basis A).
2. The DISCOM needs a tariff, regulatory or reliability-value mechanism, because its own cash position is negative after the bill transfers.
3. A second resource is needed below FDR-01 (reinforcement, or a validated battery) for demand errors above about +1.6 % and for any margin tighter than 99.06 %.
4. Field evidence of delivery is needed.

**Separately, a 95 % or 90 % reliability margin is NOT achievable with existing resources.** The extra resource that would make it feasible has **INSUFFICIENT EVIDENCE**: no validated battery location and no reinforcement quotation.

## 2. Baseline reproduction (Phase 1)

| Figure | Claimed | Recomputed independently | Engine | Reproduced |
|---|---|---|---|---|
| fdr01 limit kw | 265.2 | 265.200 | 265.200 | yes |
| unmanaged overload kwh | 93.3 | 93.315 | 93.315 | yes |
| optimised overload kwh | 0.0 | 0.000 | 0.000 | yes |
| participation pct | 88.0 | 88 | 88 | yes |
| intervals at limit | 23 | 23 | 23 | yes |
| ss1 evening peak unmanaged kw | 1,776.0 | 1,776.388 | 1,776.388 | yes |
| ss1 evening peak optimised kw | 1,629.0 | 1,629.143 | 1,629.143 | yes |
| shifted kwh | 1,610.0 | 1,609.900 | 1,609.900 | yes |
| evening removed kwh | 808.0 | 807.959 | 807.959 | yes |
| daytime added kwh | 977.0 | 977.253 | 977.253 | yes |
| net change kwh | 1.71 | 1.709 | 1.709 | yes |
| procurement reduction rs | 4,073.0 | 4,073.197 | 4,073.197 | yes |
| market position benefit rs | 4,632.0 | 4,631.858 | 4,631.858 | yes |
| stress +1 / +2 / +5 / +10 % (whole FDR-01 flow) | 15.4 / 31.4 / 85.5 / 182.7 | 15.40 / 31.37 / 85.51 / 182.73 | n/a | yes |

**Why B is higher than A (₹559).** A values every kWh moved at the DAM price. B prices only the market purchases that change: the +331 kWh of extra conventional energy taken inside the take-or-pay block costs nothing at the margin, and contracted solar that was spilled is used instead of bought. B is therefore higher than A only because of the ASSUMED portfolio; it is not trading profit. Two views of the same physical change. They are never added.

Segment values reconcile exactly to A: the segment sum is ₹4,073, against a total of ₹4,073. Repository state: branch `experiment/reliability-economic-frontier` from `7dfc77f`, and stored results are unchanged.

## 3. The topology fact that decides most answers

FDR-01 (265.2 kW) supplies only DT-01, DT-02 and DT-03: the 234 eligible homes and their PV. The other loads are elsewhere:
- COM-1, WTR-1 and BESS-1 hang directly off PF-1, not off FDR-01.
- HOS-1 and DEP-1 are on PF-2.
- IND-1 is on PF-3.

**Only household flexibility can change FDR-01 loading.** Every run checks this numerically. In the judge run, households remove 146.2 kWh from FDR-01 in its stressed intervals. Every other segment, BESS-1 included, removes 0.0 kWh.

## 4. Experiment A: network margin

![FDR-01 loading](charts/1_fdr01_loading_before_after.png)

![Margins](charts/2_margin_100_95_90_comparison.png)

| Output | 100 % (265.2 kW) | 95 % (251.94 kW) | 90 % (238.68 kW) |
|---|---|---|---|
| Feasible with existing resources? | **FEASIBLE** | **NO FEASIBLE PLAN** | **NO FEASIBLE PLAN** |
| Household participation required (random order) | 88 % | none (not reachable) | none (not reachable) |
| Flexibility still required at 100 % of homes | 0.0 kWh, 0.0 kW | 22.4 kWh, 45.2 kW | 92.0 kWh, 60.2 kW |
| Who provides FDR-01 relief | households only | households only (insufficient) | households only (insufficient) |
| New bottlenecks (reach the target only after optimisation) | none | IND-1-HT | IND-1-HT |
| Overload above the TRUE rating (best effort) | 0.0 kWh | 10.1 kWh | 29.5 kWh |
| Energy shifted (FLEX) | 1,607 kWh | 1,591 kWh | 1,549 kWh |
| A / B procurement impact (FLEX) | ₹4,058 / ₹4,614 | ₹4,019 / ₹4,596 | ₹3,328 / ₹3,685 |
| Programme + rewards (A) + transaction | ₹3,132 | ₹3,165 | ₹2,742 |
| Net value A / B (FLEX) | ₹926 / ₹1,329 | ₹854 / ₹1,226 *(not an operable plan)* | ₹585 / ₹728 *(not an operable plan)* |
| Remaining FDR-01 headroom (negative = above the rating) | 0.00 kW | -31.94 kW | -33.70 kW |

**Notes on the table:**
- The tightest feasible margin is **99.06 %**: target 262.71 kW, headroom 2.49 kW. At 99.05 % there is no feasible plan.
- The new bottleneck IND-1-HT appears because industrial flexibility moves load into its own HT feeder up to the target. That is a valid plan, but it leaves no headroom there.
- **Important.** When the target is unreachable, the network stage minimises total exceedance of the *target*. That can leave overload above the *true* rating that the 100 % plan did not have. The engine labels such a schedule NO FEASIBLE PLAN, so it is never approved, but it means that demanding an unreachable margin makes the best-effort schedule worse. §13 proposes the engine fix.

![Participation vs rating](charts/3_participation_vs_feeder_rating.png)

| FDR-01 rating | 238.7 kW | 251.9 kW | 258.6 kW | 265.2 kW | 271.8 kW | 278.5 kW | 285.1 kW | 291.7 kW |
|---|---|---|---|---|---|---|---|---|
| Participation, random order | none (not reachable) | none (not reachable) | none (not reachable) | 88 % | 66 % | 47 % | 40 % | 28 % |
| Participation, targeted (network contribution) | none (not reachable) | none (not reachable) | none (not reachable) | 48 % | 34 % | 24 % | 20 % | 12 % |

## 5. Experiment B: forecast robustness (deterministic stress tests)

DETERMINISTIC STRESS TESTS (not a forecast-error distribution): historical forecast-error series at FDR-01 resolution with their time structure are not stored in the repository, so no probability is attached to any multiplier.

Two ways of applying the demand error are used:
- **total**: whole FDR-01 net flow x (1+e) (red-team definition, reproduced; scales PV and shifted loads too).
- **base**: non-controllable household base load of DT-01/02/03 x (1+e); devices, PV, facilities unchanged.

A positive *e* means demand above the forecast (the forecast under-predicted). A negative *e* means demand below the forecast.

![Uncertainty](charts/4_uncertainty_vs_residual_overload.png)

| Mode | e = -10 % | e = -5 % | e = -2 % | e = -1 % | e = +1 % | e = +2 % | e = +5 % | e = +10 % |
|---|---|---|---|---|---|---|---|---|
| (1) fixed judge schedule, total definition | 0.0 | 0.0 | 0.0 | 0.0 | 15.4 | 31.4 | 85.5 | 182.7 |
| (1) fixed judge schedule, base definition | 0.0 | 0.0 | 0.0 | 0.0 | 8.6 | 17.5 | 45.5 | 98.2 |
| (2) plan hedged by a 99.25 % margin, random order (96 % of homes) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 6.5 | 36.7 | 91.5 |
| (2) plan hedged by a 99.25 % margin, targeted (56 % of homes) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5.9 | 35.0 | 88.1 |
| (2) plan hedged by a 99.1 % margin, random order (99 % of homes) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 4.1 | 35.1 | 91.1 |
| (2) plan hedged by a 99.1 % margin, targeted (65 % of homes) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 3.9 | 34.7 | 88.8 |
| (2) best effort at 95 % (NO FEASIBLE PLAN) | 4.1 | 6.0 | 8.1 | 9.0 | 11.3 | 12.4 | 16.2 | 37.1 |
| (3) re-optimised with demand known, 88 % of homes | 0.0 | 0.0 | 0.0 | 0.0 | 2.0 | 4.7 | 12.8 | 32.5 |
| (3) re-optimised with demand known, 100 % of homes | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 1.1 | 9.2 | 28.6 |
| (3) participation needed after re-optimisation | 42 % | 63 % | 77 % | 87 % | 93 % | none (not reachable) | none (not reachable) | none (not reachable) |

All values are kWh above the true 265.2 kW rating, except the last row.

**Findings:**
- The 88 % plan has **no robustness margin**. A +1 % household base-load error with the schedule held fixed gives 8.6 kWh over the rating.
- A margin hedge of 0.75 % absorbs +1 % but not +2 % (5.9 kWh at 99.25 %, targeted).
- Re-optimisation with the new demand helps, but even 100 % of homes cannot absorb more than +1.6 %.
- A demand **below** forecast causes no overload. It only means that more flexibility was bought than was needed.
- The NO FEASIBLE PLAN 95 % schedule is worse than the 100 % plan even when demand is *lower* than forecast (6.0 kWh at −5 %). This confirms the issue described in §4.
- **95 % is not universally sufficient. It is not even reachable here.**

## 6. Experiment C: resource portfolio

![Strategies](charts/6_flexibility_vs_bess_vs_hybrid.png)

| Strategy (100 % rating) | Status | Overload (true rating) | A | B | Programme | BESS-1 | Net A | Net B |
|---|---|---|---|---|---|---|---|---|
| FLEX | FEASIBLE | 0.0 kWh | ₹4,058 | ₹4,614 | ₹1,512 | ₹0 | ₹926 | ₹1,329 |
| HYBRID | FEASIBLE | 0.0 kWh | ₹4,073 | ₹4,632 | ₹1,512 | ₹4,501 | −₹3,557 | −₹3,155 |
| HOUSEHOLDS ONLY | FEASIBLE | 0.0 kWh | ₹549 | ₹624 | ₹1,512 | ₹0 | −₹1,001 | −₹926 |
| C&I ONLY | NO FEASIBLE PLAN | 93.3 kWh | ₹3,509 | ₹4,002 | ₹0 | ₹0 | ₹2,025 | ₹2,519 |
| BESS1 ONLY | NO FEASIBLE PLAN | 93.3 kWh | ₹60 | ₹65 | ₹0 | ₹4,501 | −₹4,441 | −₹4,436 |

**Battery placement.**
- BESS-1 (600 kWh / 250 kW at PF-1) is not upstream of FDR-01. Its effect on FDR-01 is 0.0 kW, so BESS-only leaves the full 93.3 kWh overload.
- No validated location below FDR-01 exists in the repository. A **HYPOTHETICAL** battery below FDR-01, sized sequentially on the residual after flexibility (BESS-1's efficiency, state-of-charge window and C-rate), would need:

| Margin | Power | Discharge | Nominal | Recharge fits in headroom | Value A | Ownership, route A (low / base / high) | Capacity contract, route B (base) | Net A with battery (base) |
|---|---|---|---|---|---|---|---|---|
| 95 % | 45.2 kW | 22.4 kWh | 108.5 kWh | yes | ₹57 | ₹493 / ₹814 / ₹1,466 | ₹342 | ₹98 |
| 90 % | 60.2 kW | 92.0 kWh | 144.5 kWh | yes | ₹234 | ₹657 / ₹1,084 / ₹1,953 | ₹455 | −₹265 |

sequential sizing: flexibility first minimises the exceedance (production LP); the battery covers the residual. Discharge energy is the minimum any resource below FDR-01 must supply given that schedule; power may be reducible by co-optimisation (NOT COMPUTED - needs an engine change).

**Network reinforcement.** No quotation exists, so only break-evens are given. These are the costs at which reinforcement equals the alternative, not estimates of what reinforcement costs.

| Case | Added FDR-01 capacity | Break-even annual cost | Break-even capex per added kW (15 / 25 / 35 y ASSUMED life, 11 %) |
|---|---|---|---|
| 100 % rating: C&I + reinforcement instead of household flexibility (vs targeted, A) | 50.2 kW (18.9 %) | ₹317,368 | ₹45,436 / ₹53,213 / ₹55,952 |
| 100 % rating: same, against the random-order plan (A) | 50.2 kW (18.9 %) | ₹401,411 | ₹57,468 / ₹67,305 / ₹70,769 |
| 95 % margin: reinforcement on top of 100 % household flexibility, vs the hypothetical battery (base) | 47.6 kW (17.9 %) | ₹297,039 | ₹44,889 / ₹52,573 / ₹55,279 |
| 90 % margin: same | 66.9 kW (25.2 %) | ₹395,724 | ₹42,527 / ₹49,806 / ₹52,370 |

If the DISCOM's real cost of uprating FDR-01 is below these figures, reinforcement is the cheaper route. It also buys robustness to demand error, which flexibility cannot. The figures are not a claim about actual reinforcement costs.

**Contribution to every constrained asset.** This is recomputed from backend deltas and stored per segment and asset in `scenario_results.json` → `A_margins.*.who_provides_fdr01_relief` and the per-run `segments`. FDR-01 is relieved only by households. Industrial flexibility raises IND-1-HT loading to its target at the tighter margins.

## 7. Experiment D: household selection

Enrolment orders are ex-ante, built from recorded device profiles. **No response probability is used.**

| Enrolment order | Definition | Participation for zero overload | Homes | Devices (AC / pump / EV) | Programme | Net A | Net B | Overload at 75 % delivery | at 50 % |
|---|---|---|---|---|---|---|---|---|---|
| default | engine's seeded random permutation (seed 4417) - the baseline | 88 % | 207 | 149 / 163 / 55 | ₹1,512 | ₹926 | ₹1,329 | 21.0 kWh | 43.2 kWh |
| random seed1001 | random permutation, numpy default_rng(1001) | 93 % | 218 | 159 / 173 / 59 | ₹1,579 | ₹910 | ₹1,262 | 20.9 kWh | 42.1 kWh |
| random seed1002 | random permutation, numpy default_rng(1002) | 90 % | 211 | 157 / 168 / 54 | ₹1,545 | ₹908 | ₹1,288 | 21.1 kWh | 43.2 kWh |
| random seed1003 | random permutation, numpy default_rng(1003) | 90 % | 211 | 154 / 167 / 53 | ₹1,533 | ₹921 | ₹1,318 | 21.0 kWh | 42.7 kWh |
| random seed1004 | random permutation, numpy default_rng(1004) | 89 % | 208 | 153 / 164 / 56 | ₹1,528 | ₹920 | ₹1,294 | 20.3 kWh | 42.1 kWh |
| random seed1005 | random permutation, numpy default_rng(1005) | 87 % | 204 | 150 / 161 / 54 | ₹1,505 | ₹911 | ₹1,300 | 21.9 kWh | 43.7 kWh |
| max flexible kw | sum of rated kW of the home's available devices, high first | 89 % | 208 | 173 / 185 / 35 | ₹1,578 | ₹866 | ₹1,244 | 21.6 kWh | 44.9 kWh |
| economic value | evening device energy x (interval P-DAM price - mean 09:00-17:00 P-DAM price), high first (value of moving it to the solar window) | 64 % | 150 | 116 / 109 / 61 | ₹1,267 | ₹1,031 | ₹1,569 | 21.6 kWh | 43.5 kWh |
| combined | mean of the network and economic ranks | 55 % | 129 | 108 / 102 / 43 | ₹1,172 | ₹1,104 | ₹1,661 | 21.2 kWh | 43.3 kWh |
| network contribution | device energy (kWh) inside the 16 intervals where the UNMANAGED FDR-01 flow exceeds 265.2 kW, high first | 48 % | 112 | 102 / 95 / 30 | ₹1,096 | ₹1,156 | ₹1,703 | 22.3 kWh | 45.8 kWh |

**Targeting cuts cost.** Network-contribution targeting halves the homes needed: 112 instead of 207. Programme cost falls by ₹416/day-eq and net value rises by ₹230 (A) / ₹374 (B). Partial delivery hurts both orders about equally, because both sit exactly at the threshold. The participation needed to stay at zero overload with 75 % delivery is NOT COMPUTED.

**Residential viability.** For households to pay for themselves (value − rewards − transaction ≥ programme cost), the programme cost would need to fall by:

| Order | Households-only value A | Rewards requested | Programme | Reduction needed (A) | (B) | With zero rewards (A) |
|---|---|---|---|---|---|---|
| default (88 %) | ₹549 | ₹252 | ₹1,512 | 83 % | 78 % | 66 % |
| network contribution (48 %) | ₹406 | ₹156 | ₹1,096 | 79 % | 74 % | 65 % |
| economic value (64 %) | ₹570 | ₹277 | ₹1,267 | 80 % | 74 % | 58 % |
| combined (55 %) | ₹507 | ₹223 | ₹1,172 | 79 % | 72 % | 60 % |
| max flexible kw (89 %) | ₹453 | ₹175 | ₹1,578 | 84 % | 80 % | 73 % |

**Proposal (not implemented): opt in once, automatic scheduling, override any time.** It would work like this:
- A household opts in once.
- Its devices are scheduled automatically inside their service bands: comfort band, tank levels, EV departure energy.
- An override is always possible and is never penalised.
- Rewards are paid only on meter-verified evening reduction. An override is simply unrewarded non-delivery.
- Enrolment is offered first to the homes that contribute most to the feeder constraint.

No uptake rate is claimed for this design.

## 8. Experiment E: economics

![Segments](charts/5_segment_economics.png)

| Segment | Value A | Evening reduction | Rewards + transaction | Programme / ownership | Net A | Relieves FDR-01 |
|---|---|---|---|---|---|---|
| industrial | ₹1,525 | 311.0 kWh | ₹652 | NOT COMPUTED | ₹872 (upper bound) | no |
| ev depot | ₹936 | 236.0 kWh | ₹495 | NOT COMPUTED | ₹441 (upper bound) | no |
| residential | ₹545 | 126.4 kWh | ₹265 | ₹1,512 | −₹1,232 | yes |
| water | ₹542 | 26.4 kWh | ₹55 | NOT COMPUTED | ₹487 (upper bound) | no |
| commercial | ₹291 | 44.8 kWh | ₹94 | NOT COMPUTED | ₹197 (upper bound) | no |
| hospital | ₹215 | 26.6 kWh | ₹56 | NOT COMPUTED | ₹159 (upper bound) | no |
| bess | ₹19 | 0.0 kWh | ₹0 | ₹4,501 | −₹4,481 | no |

The segments sum to ₹4,073, which is A exactly.

**Main KPI table.** Every strategy and margin is in `comparison.csv`. These rows are the decision-relevant ones:

| Strategy | Margin | status | overload kWh | max util % | headroom kW | shifted kWh | net energy kWh | eve peak −kW | eve peak −% | A ₹ | B ₹ | rewards A ₹ | programme ₹ | BESS ₹ | net A ₹ | net B ₹ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BASELINE unmanaged (no SuryaSetu) | 100 % | REFERENCE | 93.3 | 118.9 | -50.2 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| judge run (HYBRID, 88 %) | 100 % | FEASIBLE | 0.0 | 100.0 | 0.0 | 1,609.9 | 1.7 | 147.2 | 8.3 | 4,073.2 | 4,631.9 | 1,386.1 | 1,512.3 | 4,500.7 | -3,557.2 | -3,155.0 |
| FLEX | 100 % | FEASIBLE | 0.0 | 100.0 | 0.0 | 1,606.5 | 1.7 | 147.2 | 8.3 | 4,057.8 | 4,614.3 | 1,388.5 | 1,512.3 | 0.0 | 925.7 | 1,328.9 |
| FLEX order=network_contribution | 100 % | FEASIBLE | 0.0 | 100.0 | 0.0 | 1,552.5 | 3.2 | 150.8 | 8.5 | 3,914.6 | 4,461.3 | 1,445.8 | 1,096.0 | 0.0 | 1,155.9 | 1,702.6 |
| FLEX order=network_contribution | 99.75 % | FEASIBLE | 0.0 | 99.8 | 0.7 | 1,556.8 | 2.9 | 150.8 | 8.5 | 3,932.1 | 4,481.4 | 1,453.8 | 1,112.7 | 0.0 | 1,147.5 | 1,696.8 |
| FLEX order=network_contribution | 99.25 % | FEASIBLE | 0.0 | 99.3 | 2.0 | 1,565.1 | 3.2 | 150.0 | 8.4 | 3,949.2 | 4,497.6 | 1,460.3 | 1,201.0 | 0.0 | 1,068.9 | 1,617.4 |
| FLEX order=network_contribution | 99.1 % | FEASIBLE | 0.0 | 99.1 | 2.4 | 1,595.0 | 1.9 | 148.2 | 8.3 | 4,049.1 | 4,605.7 | 1,512.9 | 1,299.7 | 0.0 | 1,008.6 | 1,559.3 |
| FLEX | 95 % | NO FEASIBLE PLAN | 10.1 | 112.0 | -31.9 | 1,591.0 | 8.9 | 145.2 | 8.2 | 4,019.4 | 4,596.0 | 1,281.5 | 1,660.6 | 0.0 | 854.3 | 1,226.2 |
| FLEX(100%)+HYPOTHETICAL BESS below FDR-01 | 95 % | CONDITIONAL (hypothetical battery) | 0.0 | 95.0 | 13.3 | 1,591.0 | 11.3 | 145.2 | 8.2 | 4,076.8 | n/a | 1,281.5 | 1,660.6 | 0.0 | 97.9 | n/a |
| FLEX | 90 % | NO FEASIBLE PLAN | 29.5 | 112.7 | -33.7 | 1,549.3 | 58.0 | 93.9 | 5.3 | 3,327.8 | 3,684.6 | 878.1 | 1,660.6 | 0.0 | 585.4 | 728.1 |
| FLEX(100%)+HYPOTHETICAL BESS below FDR-01 | 90 % | CONDITIONAL (hypothetical battery) | 0.0 | 90.0 | 26.5 | 1,549.3 | 67.9 | 93.9 | 5.3 | 3,561.8 | n/a | 878.1 | 1,660.6 | 0.0 | -264.7 | n/a |
| HOUSEHOLDS_ONLY | 100 % | FEASIBLE | 0.0 | 100.0 | 0.0 | 240.1 | 1.7 | 35.7 | 2.0 | 549.1 | 624.2 | 0.0 | 1,512.3 | 0.0 | -1,001.0 | -925.9 |
| C&I_ONLY | 100 % | NO FEASIBLE PLAN | 93.3 | 118.9 | -50.2 | 1,389.2 | 0.0 | 151.4 | 8.5 | 3,508.7 | 4,002.2 | 1,289.8 | 0.0 | 0.0 | 2,025.5 | 2,519.0 |
| BESS1_ONLY | 100 % | NO FEASIBLE PLAN | 93.3 | 118.9 | -50.2 | 9.3 | 1.0 | 0.0 | 0.0 | 59.7 | 64.8 | 0.0 | 0.0 | 4,500.7 | -4,441.1 | -4,435.9 |

Rules applied:
- Capacity value is NOT COMPUTED (no mechanism).
- Losses sit inside the energy accounting.
- Non-delivery is reported as scenarios.
- Under basis B, conventional energy is take-or-pay. Basis A is the view to use if that energy is not sunk.
- Market-position benefit is not trading profit.

**Perspectives** (best economic configuration / random-order FLEX):

| Lens | Definition | Targeted, A | Targeted, B | Random, A | Random, B |
|---|---|---|---|---|---|
| system | Society: value − programme − transaction − BESS. Rewards and bills are transfers. | ₹2,602 | ₹3,148 | ₹2,314 | ₹2,871 |
| programme | Programme net value (brief formula): society − rewards | ₹1,156 | ₹1,703 | ₹926 | ₹1,329 |
| discom | DISCOM cash: programme net + retail bill change (lost revenue) | −₹825 | −₹279 | −₹1,122 | −₹719 |
| customers | Customers: bill reduction + rewards | ₹3,427 | ₹3,427 | ₹3,436 | ₹3,590 |

## 9. Experiment F: Pareto frontier and the seven questions

![Net value vs headroom](charts/7_net_value_vs_headroom.png)

![Pareto](charts/8_pareto_frontier.png)

Every point on the frontier is a targeted-enrolment flexibility plan without BESS-1. Moving from 0 to 2.39 kW of headroom costs about ₹62 per kW per day-eq (basis A). Beyond 2.49 kW, the only points are conditional: the hypothetical battery, or reinforcement, which cannot be placed because it has no cost.

1. **Can 95 % be achieved without losing value?** No. It cannot be achieved with existing resources at all. With a hypothetical 108 kWh battery below FDR-01, net A falls from ₹926 (100 % rating, random) or ₹1,156 (targeted) to ₹98. The range is ₹418 to −₹554 across the battery cost cases.
2. **What is the minimum cost of reliability?** At the 100 % rating, zero overload costs the gap between C&I-only (infeasible, ₹2,025) and the cheapest feasible plan (₹1,156): ₹870 a day-eq on basis A, with targeted enrolment. Headroom up to 2.39 kW costs about ₹62 per kW per day-eq more. Anything beyond needs a new resource below FDR-01.
3. **What is the best resource mix?** Targeted household flexibility for FDR-01, with C&I flexibility for procurement value and no BESS-1. For margins tighter than 99.06 %, or demand errors above +1.6 %, add reinforcement or a validated battery below FDR-01. Which is cheaper depends on a reinforcement cost that does not exist in the repository.
4. **Does targeting reduce cost?** Yes. It needs 48 % instead of 88 % of homes, saves ₹416 of programme cost, and adds ₹230 of net value (A) per day-eq.
5. **Does C&I subsidise residential flexibility?** Yes. Households alone are −₹1,001 (A) a day-eq. C&I value carries the portfolio, and the residential programme would need to cost 83 % less (79 % less with targeting) to stand alone. But households are the only resource that keeps FDR-01 within its rating. Their reliability value is real, and it is NOT COMPUTED in money.
6. **Is BESS worth it?** Not BESS-1 at PF-1: ₹15 a day of value, against ₹4,501/day-eq, and no effect on FDR-01. A battery below FDR-01 makes 95 % feasible at ₹814/day-eq (base case), but its own value is only ₹57 a day. It is a reliability asset, not an economic one, and it is unvalidated.
7. **Does the plan stay feasible under uncertainty and lower delivery?** Only barely. +1 % demand error gives 8.6 kWh of overload on the fixed 88 % plan. 75 % delivery gives 21.0 kWh. If customers accept and then fail, the full 93.3 kWh returns. A 99.25 % margin plus re-optimisation covers about +1 %; nothing household-only covers more than +1.6 %.

## 10. What each party should take from this

- **DISCOM.**
  - Use targeted enrolment and a small margin with intraday re-optimisation to keep FDR-01 within its rating.
  - Do not count on flexibility for errors above about +1.6 %.
  - Its own cash position is −₹825 (A) a day-eq after retail bill reductions. The case therefore depends on tariff design or a recognised reliability value.
  - Compare the reinforcement break-evens above with real uprating costs.
- **Households.**
  - Customers collectively gain ₹3,427 a day: bill reductions plus rewards (rewards paid on verified delivery only).
  - Only about 48 % of homes need to take part if enrolment is targeted.
  - The residential programme is not self-funding at the assumed costs.
- **C&I.**
  - The largest procurement value comes from industrial (₹1,525), the EV depot and water pumping.
  - Their facility programme costs are unknown, so their net figures are upper bounds.
  - They cannot relieve FDR-01.
- **Investor.**
  - There is no merchant case for BESS-1 at PF-1.
  - A battery below FDR-01 is a regulated reliability asset at best, with a small energy value of its own.
  - There is no annual revenue, NPV or IRR, because there is one reference day and no cash-flow model.
- **Regulator.**
  - A reliability margin should be set together with the resources able to meet it. Here, 99.06 % is the limit without new assets.
  - Demanding more than that, with no other change, produces worse best-effort schedules.
  - Rewards should follow verified delivery only.
  - Capacity or reliability value needs a defined mechanism before anyone can count it.

## 11. Limitations

- There is one synthetic reference day. Results are not a representative year, and no annual figure is derived.
- Delivery is 100 % unless a non-delivery scenario says otherwise. No response probability is used.
- Demand-error multipliers are deterministic stress tests. Time-structured historical forecast errors at FDR-01 are not stored in the repository.
- Facility programme costs are NOT COMPUTED, so every net value is an upper bound.
- The hypothetical battery uses sequential sizing. Its power may be reducible by co-optimisation, which is NOT COMPUTED.
- Reinforcement has no cost. Only break-evens are given.
- The network model uses active-power flow only: no voltage, reactive power or protection.

## 12. Integrity checks

- The judge run was re-solved after all experiments: `2bdbb2a7df23e367`, FEASIBLE, maximum flow difference 0.0 kW, A = ₹4,073.
- Nothing outside `experiments/reliability_economic_frontier/` was changed. No stored result, pitch deck or production file was touched.
- Margins were never relaxed. Every infeasible margin is reported as NO FEASIBLE PLAN.
- The two value bases appear side by side and are never summed.

## 13. Production-engine change identified (NOT applied; needs approval)

`stage13/feasible.py` network stage: when the margin target μ·L is unreachable, it minimises exceedance of μ·L only. That can create overload above the true rating L: 10.1 kWh at 95 %, where the 100 % plan has 0.

**Proposed:** a two-tier network stage:
1. Minimise violation of L (the hard rating).
2. Lock that.
3. Minimise violation of μ·L.

Plans that meet μ·L are unchanged by this. Only infeasible-margin schedules change, and they can only improve against L. The change would add one LP solve. It is described here and has **not** been made.

## 14. Reproduce

```
python experiments/reliability_economic_frontier/phase1_baseline.py        # baseline_reproduction.json (~15 s)
python experiments/reliability_economic_frontier/run_experiments.py        # scenario_results.json, comparison.csv (~19 min)
python experiments/reliability_economic_frontier/run_experiments.py --supplement   # adds SUPPLEMENT (~1 min)
python experiments/reliability_economic_frontier/make_charts.py            # charts/ (~30 s)
python -m pytest experiments/reliability_economic_frontier/test_reliability_economic_frontier.py -q
python experiments/reliability_economic_frontier/write_report.py           # this report + TEST_RESULTS.md
```
