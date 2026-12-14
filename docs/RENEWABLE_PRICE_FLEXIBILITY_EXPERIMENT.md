# Renewable-price-aware flexibility experiment (PPT-BCE-01)

**Status:** IMPLEMENTED — EXPERIMENTAL RESULTS GENERATED — NOT A VALIDATED COMMERCIAL DEPLOYMENT

Branch `experiment/renewable-price-flexibility`, built on `stage11d` @ `11a7237` (parent `ac26780`). The experiment lives in `suryasetu/experiments/renewable_flexibility/`, `tools/rf_*.py`, `tests/test_rf_experiment.py`, `results/renewable_flexibility_experiment/` and four docs; deleting those removes it. No Stage 11B/11C/11D code, result, parameter or tag is changed; Engine 2 is used read-only.

## Question

Can SuryaSetu economically move electricity from low-price, renewable-rich hours into the expensive evening peak while keeping every physical requirement of the distribution transformer?

## Short answer

- **The price signal is real.** On IEX DAM 2023-25 the solar window averages ₹3.33/kWh and the data-defined evening window ₹7.76/kWh. The deck-style capturable spread (10 highest evening blocks − 10 lowest solar blocks) is ≥ ₹5 on 73 % of days; the mean window-to-window spread is ≥ ₹5 on only 42 %.
- **The physical flexibility is much smaller than the deck assumes.** On the 150-home benchmark the devices can cut the 18:00–23:00 peak by 14.4 % (25.9 kW, deck 45 kW / 25 %) and remove at most 67.9 kWh from the evening (deck 110.25 kWh), which costs +18.2 kWh of extra energy. EVs are away during solar hours; AC pre-cooling decays; pumps carry little evening energy.
- **Shifting moves energy; it does not save it.** Every price-aware case buys more energy than unmanaged (case D +20.4 kWh, TIMING SHIFT WITH LOSSES).
- **The procurement saving is positive but small.** Primary day (normalised benchmark, DAM 2025-06-20): price-aware shifting C ₹222/day; with the evening-peak cap D ₹209/day; with a 100 kWh DT battery G ₹333/day net of wear. Over 276 May–Jul DAM days, case D averages ₹365/day (P10 ₹185, P90 ₹465).
- **The deck payback is not reproduced.** The deck's 9.4 months needs ₹551/day for 300 days. The replay-mean CONDITIONAL 300-day payback is 14.8 months; annual results are NOT_COMPUTED.
- **Verdict:** a price-aware transformer can earn a positive procurement margin on most summer days, but the deck's volumes, peak cut, savings and payback are not supported by the device physics. It is economically plausible only at modest capex and only as a timing/arbitrage service, not an energy saving.

## Benchmarks

| Benchmark | Homes | Rating | Evening peak (18-23) | Day peak | kWh/day | Evidence |
|---|---|---|---|---|---|---|
| EXISTING_ENGINE_RESULT | 150 | 200 kW | 102.3 | 111.6 | 1,710 | EXISTING_ENGINE_RESULT |
| NORMALISED_150_HOME_BENCHMARK | 150 | 200 kW | 180.0 | 199.2 | 3,229 | NORMALISED_150_HOME_BENCHMARK |

The engine's DT peaks at night and only reaches 102 kW in the evening, so a NORMALISED benchmark scales each home's non-flexible own load by 2.461 to give a 180 kW evening peak (SYNTHETIC; flexible devices unchanged). Results for both are kept apart.

**Flexible asset inventory (normalised benchmark, aggregate):**

| Class | Count | P max kW | kWh/day | kWh 18-23 | kW at evening peak | Notes |
|---|---|---|---|---|---|---|
| ac | 63 | 100.8 | 586.6 | 113.6 | 40.3 | store 41.6 kWh, loss 0.0543/15 min |
| ev | 22 | 15.0 | 56.5 | 43.6 | 13.2 | available 09-17: 13.6 %; departs 07:30 |
| pump | 66 | 132.0 | 27.9 | 5.9 | 4.6 | store 66.0 kWh, loss 0.001/15 min |

The deck's 0.3 kW/home is **not imposed** on the model; the devices define what can move.

## Cases A–H (primary: normalised benchmark, DAM 2025-06-20)

| Case | Evening peak kW | Cut | Day peak kW | Shifted kWh | Net kWh | Eff. spread | Saving ₹/day | Label |
|---|---|---|---|---|---|---|---|---|
| A unmanaged | 180.0 | — | 199.2 | — | — | — | — | — |
| B evening peak | 154.1 | 14.4 % | 200.0 | 69.3 | 15.4 | 1.83 | 83 | TIMING SHIFT WITH LOSSES |
| C solar shifting (cost) | 170.6 | 5.2 % | 200.0 | 110.8 | 12.2 | 2.20 | 222 | TIMING SHIFT WITH LOSSES |
| D combined (cost + peak cap) | 154.2 | 14.4 % | 200.0 | 105.4 | 20.4 | 2.33 | 209 | TIMING SHIFT WITH LOSSES |
| G with battery | 154.2 | 14.4 % | 200.0 | 149.0 | 16.1 | 3.18 | 333 | TIMING SHIFT WITH LOSSES |
| H price-blind | 178.7 | 0.7 % | 178.7 | 67.2 | 0.0 | 0.94 | 63 | TIMING SHIFT (ENERGY NEUTRAL) |

E (deck assumptions): the abstract lossless 110.25 kWh block valued at this day's prices is worth ₹537/day (spread ₹4.88); physically only 62 % of it is available. F (battery-free) = D. Cases B, C, D and G push the day peak to the 200 kW rating (rebound outside the evening; unmanaged 199 kW): the rating constraint binds, so the schedules use the transformer's remaining headroom fully. D uses an evening cap of 154.2 kW (25 % target feasible: False).

## Price matrix P0–P5 (day saving ₹, both benchmarks)

| Bench | Scenario | B | C | D | G | H | Max cut | D net kWh |
|---|---|---|---|---|---|---|---|---|
| EXISTING | P0_FLAT | -89 | -0 | -40 | -26 | -4 | 25.6 % | 9.5 |
| EXISTING | P1_ASSUMED_TOD | -12 | 103 | 58 | 91 | 27 | 25.6 % | 11.6 |
| EXISTING | P2_DAM_2023 | 152 | 475 | 420 | 779 | 220 | 25.6 % | 14.7 |
| EXISTING | P2_DAM_2024 | 49 | 385 | 328 | 719 | 114 | 25.6 % | 17.0 |
| EXISTING | P2_DAM_2025 | 103 | 222 | 210 | 332 | 73 | 25.6 % | 19.2 |
| EXISTING | P3_GDAM_2025 | 8 | 169 | 135 | 194 | 45 | 25.6 % | 16.0 |
| EXISTING | P4_RTM_2025 | 26 | 164 | 132 | 162 | 29 | 25.6 % | 16.6 |
| EXISTING | P5_DAM_JUNE_WEEKEND_MEAN | 142 | 365 | 346 | 648 | 184 | 25.6 % | 11.8 |
| NORMALISED | P0_FLAT | -65 | -0 | -49 | -24 | -0 | 14.4 % | 11.5 |
| NORMALISED | P1_ASSUMED_TOD | -4 | 103 | 56 | 91 | 37 | 14.4 % | 13.5 |
| NORMALISED | P2_DAM_2023 | 133 | 475 | 421 | 779 | 253 | 14.4 % | 15.9 |
| NORMALISED | P2_DAM_2024 | -24 | 383 | 328 | 715 | 79 | 14.4 % | 17.4 |
| NORMALISED | P2_DAM_2025 | 83 | 222 | 209 | 333 | 63 | 14.4 % | 20.4 |
| NORMALISED | P3_GDAM_2025 | -11 | 169 | 134 | 194 | 39 | 14.4 % | 17.5 |
| NORMALISED | P4_RTM_2025 | 21 | 163 | 129 | 161 | 38 | 14.4 % | 17.5 |
| NORMALISED | P5_DAM_JUNE_WEEKEND_MEAN | 111 | 365 | 343 | 648 | 172 | 14.4 % | 14.9 |

P0 flat values shifting at zero or less (losses cost money). P1 is an ASSUMED shape. P2 uses the same calendar date in three years. P3 G-DAM is a green reference, not DISCOM cost. P5 averages June weekend days. All IEX prices are non-contemporaneous with the 2020 load.

## Replay over matched-season days (same 2020 load)

| Market | Case | Days | Mean ₹ | Median | P10 | P90 | Min | ≤ 0 | Eff. spread | By year |
|---|---|---|---|---|---|---|---|---|---|---|
| DAM | C | 276 | 406 | 444 | 205 | 507 | 89 | 0.0 % | 4.14 | 2023: 369, 2024: 453, 2025: 396 |
| DAM | D | 276 | 365 | 396 | 185 | 465 | 59 | 0.0 % | 4.26 | 2023: 325, 2024: 409, 2025: 362 |
| DAM | G | 276 | 652 | 701 | 257 | 877 | 75 | 0.0 % | 5.17 | 2023: 566, 2024: 767, 2025: 624 |
| GDAM | C | 276 | 382 | 410 | 202 | 489 | 97 | 0.0 % | 3.82 | 2023: 339, 2024: 437, 2025: 370 |
| RTM | C | 273 | 374 | 408 | 184 | 518 | 121 | 0.0 % | 3.33 | 2023: 377, 2024: 412, 2025: 334 |

Battery increment G − D over the replay: mean ₹287/day (P10 ₹72, P90 ₹416), net of throughput wear.

## Participation sweep (DAM 2025-06-20, normalised benchmark)

Shares are of the 88 homes that own at least one flexible device (the other 62 have none); whole homes are enrolled in a fixed random order (seed 4417).

| Homes enrolled | Devices | C ₹/day | D ₹/day | Max evening cut | D shifted kWh | Participants ToD bill Δ mean ₹ | worse off | Flat-tariff bill Δ mean ₹ |
|---|---|---|---|---|---|---|---|---|
| 26 (30 %) | 43 | 57 | 56 | 4.3 % | 33.2 | -0.16 | 9 | 0.49 |
| 53 (60 %) | 89 | 118 | 113 | 8.6 % | 62.4 | -0.07 | 19 | 0.59 |
| 79 (90 %) | 135 | 191 | 179 | 12.9 % | 91.6 | -0.10 | 32 | 0.69 |
| 88 (100 %) | 151 | 222 | 209 | 14.4 % | 105.4 | -0.12 | 37 | 0.71 |

## Pareto: procurement saving vs evening peak (primary day)

| Peak cap kW | Evening peak kW | Cut | Saving ₹/day | Net kWh |
|---|---|---|---|---|
| 154.1 | 154.1 | 14.4 % | 207 | 21.3 |
| 157.3 | 157.3 | 12.6 % | 216 | 13.0 |
| 160.6 | 160.6 | 10.8 % | 219 | 13.3 |
| 163.8 | 163.8 | 9.0 % | 221 | 12.7 |
| 167.1 | 167.1 | 7.2 % | 222 | 12.6 |
| 170.3 | 170.3 | 5.4 % | 222 | 12.2 |
| 173.5 | 170.6 | 5.2 % | 222 | 12.2 |
| 176.8 | 170.6 | 5.2 % | 222 | 12.2 |
| 180.0 | 170.6 | 5.2 % | 222 | 12.2 |

Deeper peak cuts cost procurement value: the cheapest schedule (C) is not the peak-minimising one.

## Wholesale, retail and society (primary day)

| Case | Wholesale saving ₹ | Bills Δ ToD ₹ (all homes) | Worse/better off (ToD) | Bills Δ flat TPDDL ₹ | DISCOM ₹ | Society (operating) ₹ | Battery annualised ₹/day |
|---|---|---|---|---|---|---|---|
| C | 222 | -10.8 | 37/40 | 62.1 | 211 | 222 | 0 |
| D | 209 | 34.0 | 42/34 | 103.7 | 243 | 209 | 0 |
| G | 450 | -12.0 | 37/40 | 61.2 | 438 | 333 | 750 |

Battery vs battery-free: the battery adds ₹124/day on the primary day net of wear, against an annualised availability cost of ₹750/day (Stage 11D route A, base). The battery does not pay for itself on these prices.

## National scaling (100,000 DTs; all factors ASSUMED)

| Case | Derate | Theoretical GW | Deliverable coincident GW | TWh moved (not saved) | Value ₹ crore (conditional) | Investment ₹ crore | CO₂ Mt (avg factor) |
|---|---|---|---|---|---|---|---|
| deck (no derating) | 1.0 | 4.50 | 4.50 | 3.308 | 1,654 | 1,200 | 3.04 at 0.92 (rejected) |
| physical base | 0.148 | 2.59 | 0.385 | 0.312 | 73 | 1,200 | +0.043 |
| physical high | 0.571 | 2.59 | 1.482 | 1.805 | 420 | 1,200 | +0.248 |
| physical low | 0.018 | 2.59 | 0.047 | 0.023 | 5 | 1,200 | +0.003 |

## Emissions

CEA v21 weighted average 0.710 tCO2/MWh (low 0.512 / high 0.961); 0.92 REJECTED. With an average factor, CO₂ moves with net energy only: case D adds +14.5 kgCO₂ per DT-day (low +10.4, high +19.6). Marginal emissions: NOT_COMPUTED (no defensible time-varying marginal emission factor; Grid-India gives an average generation mix, not the marginal unit). Descriptive only: the June thermal share of all-India generation is 55.1 % in 10:00–16:00 and 74.8 % in 18:00–23:00, so a marginal-emission benefit of shifting is plausible but not quantified.

## Answers to the analysis questions

_Note: the brief's exact wording of questions 1–18 was not available after a context reset; the 18 answers follow the topics the brief set (price evidence, the six targets, physical delivery, battery, price awareness, participation, payback, national scale and what would change the result)._

1. **Are solar hours cheaper than the evening?** Yes, on IEX DAM 2023-25: solar window mean ₹3.33 vs evening ₹7.76/kWh; the window spread is ≤ 0 on only 1.0 % of days. Weakest in winter.
2. **Is the ₹5/kWh spread realistic?** Only as a block-to-block spread: the 10-best/10-worst spread averages ₹6.02 and is ≥ ₹5 on 73 % of days. The effective spread the devices actually capture is lower (₹2.33 on the primary day; replay mean ₹4.26) because the energy cannot be moved exactly from the dearest to the cheapest blocks.
3. **Do DAM, G-DAM and RTM tell the same story?** Same shape, different levels: G-DAM is ₹+0.29 vs DAM in solar hours and RTM evening prices are lower. Primary-day C saving: DAM ₹222, G-DAM and RTM lower (see price matrix). G-DAM is a green reference, not DISCOM cost.
4. **Is the cheapness caused by solar?** Not established. Prices track net load (Spearman 0.83, non-contemporaneous climatology) and fall with sell-bid volume; CERC reports the same pattern qualitatively. Correlation is not causation.
5. **Is the night a cheap alternative?** Usually cheaper than the evening (95 % of days) but dearer than solar hours, by ≥ ₹3 on 17 % of days.
6. **Target 1 — can the evening peak fall 25 %?** Not on the normalised benchmark: maximum 14.4 % (25.9 kW). The engine's own DT reaches the 25 % cap only because its evening peak is small (102 kW against a 112 kW day peak).
7. **Target 2 — can 110.25 kWh/day be shifted?** No: at most 67.9 kWh leaves the evening, with +18.2 kWh extra energy.
8. **Target 3 — is energy conserved?** Yes in accounting (per-block balance, terminal stores restored, EV energy delivered); net energy rises (+20.4 kWh in D). No energy is saved.
9. **Can 0.3 kW/home be delivered?** No: the inventory delivers about 0.17 kW/home of coincident evening reduction. EVs are away in solar hours (13.6 % available 09:00–17:00).
10. **Target 4 — customer bills?** On the ASSUMED household ToD, bill changes are small (case C all-homes total ₹-10.8/day); on the flat TPDDL domestic slab participants pay more on average (case C: +₹0.71 per participating home per day at 100 % enrolment) because losses add energy. Customers need an incentive to participate.
11. **Target 5 — DISCOM?** Procurement falls (₹209/day in D) and, under the ToD tariff, the DISCOM ledger is ₹243/day before programme costs.
12. **Target 6 — society?** Operating resource benefit ₹209/day (D) before programme cost; emissions rise slightly with an average factor; marginal emissions not computed.
13. **Does the battery help?** It raises the day value (G ₹333 net of wear) but the increment is far below its annualised cost (₹750/day).
14. **Does price awareness matter?** Yes: price-blind peak shaving (H) earns ₹63/day vs ₹222 for price-aware shifting (C).
15. **Does participation matter?** Value scales roughly with participation (D: ₹56 at 30 % to ₹209 at 100 %). A 60-month payback needs ≈ 63 % of homes; 9.4 months is not reached.
16. **Does the deck payback hold?** No. The deck's 9.4 months needs ₹551/day for 300 days. Conditional 300-day paybacks: one day 28.4 months, replay mean 14.8 months. Annual: NOT_COMPUTED.
17. **Does the national claim hold?** No. Base-case deliverable coincident flexibility is 0.38 GW (deck 4.5 GW) and 0.31 TWh is moved, not saved. All derating factors are ASSUMED.
18. **What would change the conclusion?** Field-measured flexible load per home (especially daytime-available EVs, water heating or storage), a representative-year load, contemporaneous prices, a defensible marginal emission factor, verified device costs and a tariff that pays customers for shifting.

## Accounting and reproducibility

- 628 accounting checks across all scenarios: all pass (procurement identity, per-block energy balance, terminal inventories, EV departure energy, no saving claimed unless net import falls, ledger transfers cancel).
- Inputs: IEX sha256 `e27d6f291bf8d774…`, Grid-India sha256 `6a16b0d3a7b835aa…`. Runtime 586.6 s.
- Independent audit: `python tools/rf_audit.py` (recomputes from the outputs and the raw CSV).
- See `docs/PPT_BUSINESS_CASE_RECONCILIATION.md`, `docs/RENEWABLE_MARKET_PRICE_ANALYSIS.md`, `docs/EXPERIMENT_LIMITATIONS.md`.

