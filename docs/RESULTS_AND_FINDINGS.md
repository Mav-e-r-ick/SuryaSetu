# Results and findings

This document summarises the experiments that matter for the submission, including results that did not support the
original pitch. Every figure is traceable to a stored result file or to the backend run named in the text. Detailed
reports are in `docs/`.

**Reading rule.** All results are simulations. Household loads are recorded CEEW profiles; the network, appliances,
participation, contracts and costs are modelled or assumed. No result is a field measurement or a realised saving.

---

## 1. Current demonstration: Stage 13 feasibility-first plan

**Setup.**
- Full-site synthetic network, load day 20 June 2020, IEX DAM prices of 20 June 2025 (non-contemporaneous).
- Feasibility-first mode, 88 % of eligible households enrolled (ASSUMED SCENARIO), energy allowance 1 kWh.
- The modelled customer (DT-02, home 48) accepts the pump recommendation.
- Run `2bdbb2a7df23e367`, reproduced by `python tools/judge_demo.py` into `results/submission/demo_results.json`.

| Quantity | Value |
|---|---|
| Plan status | FEASIBLE: 10 of 10 hard checks; 15 rated assets × 96 intervals within limits (largest excess 0.0000 kW, tolerance 0.001 kW) |
| FDR-01 overload | 93.3 kWh unmanaged → 0.0 kWh. FDR-01 runs at its limit in 23 intervals: a binding constraint with no margin |
| SS-1 evening peak (18:00–23:00) | 1,776 → 1,629 kW |
| SS-1 whole-day peak | 1,776 → 1,673 kW; a new daytime peak is created (1,621 → 1,664 kW in 09:00–17:00) |
| Energy shifted | 1,610 kWh |
| Evening energy removed (18:00–23:00) | 808 kWh |
| Daytime energy added (09:00–17:00) | 977 kWh |
| Net energy change | **+1.71 kWh**: a timing shift with added energy, not a saving |
| Battery losses | 0.33 kWh (BESS-1 charges 3.34 kWh, discharges 3.02 kWh) |
| Gross procurement-cost reduction (all energy at DAM) | ₹93,455 → ₹89,382: **₹4,073/day** |
| Market-position benefit (assumed contracted portfolio) | **₹4,632/day**. DAM 10,856 → 10,053 kWh; G-DAM 363 → 324 kWh; RTM 0. Contracted conventional energy taken rises 331 kWh at zero marginal cost (take-or-pay, treated as sunk) |
| Battery wear | ₹9/day |
| Residential programme cost (annualised, daily equivalent) | ₹1,512 |
| Customer rewards paid (R100) | ₹1,542 for 771 verified kWh; budget cap ₹1,720 |
| Net system value after rewards (market position only) | ₹2,867 |
| DISCOM view after programme and BESS costs and retail bill changes (upper bound; shown on the website) | −₹3,990/day |
| Procurement-cost reduction minus retail bill changes only (before programme and BESS costs) | ₹2,023/day |
| Society upper bound after programme and BESS annualised costs | −₹1,940/day-equivalent |
| Trading profit | NOT COMPUTED |
| Carbon, average factor (CEA 0.710 tCO₂/MWh) | **+1.2 kg CO₂/day** (increase, because net energy rises) |
| Carbon, time-specific grid mix (Grid-India, 20 June 2026) | **−147 kg CO₂/day** (decrease); not a marginal estimate |
| Local PV used on site | 74.0 % → 87.5 % of 1,928 kWh; avoided curtailment NOT COMPUTED |
| The modelled customer's pump | 0.46 kWh moved from 19:00–21:15 to 13:00–14:00 and 14:30–14:45; +0.016 kWh tank loss; bill −₹0.81/day on the assumed ToD tariff; reward ₹0.92 |

**Interpretation.**
- The plan removes the only network overload while keeping every service constraint.
- The financial benefit is of the order of ₹4,000 per day for the whole synthetic site, before programme costs.
- After annualised BESS and programme costs, the society view is negative on this reference day.
- The reference day is a low-spread day; Stage 11E found the same fixed schedule averages more on 276 May–July days
  (`docs/STAGE11E_FULL_CITY_OPTIMISATION.md`).

## 2. Why 88 % participation is needed

Source: `results/stage13/feasibility_diagnostic.json` (`python -m suryasetu.experiments.stage13.diagnose`).

| Finding | Evidence |
|---|---|
| The constraint | FDR-01, the residential feeder (265.2 kW), overloads by 93.3 kWh in 16 intervals, 21:45–01:45, in the unmanaged case. It supplies all 408 homes on DT-01, DT-02 and DT-03. |
| Minimum overload by household participation | 0 % → 93.3 kWh; 40 % → 29.3; 80 % → 4.8; 87 % → 0.25; **88 % → 0** |
| Which equipment relieves it | Air conditioners and EVs. Without AC, 100 % participation still leaves 20.7 kWh; without EVs, 33.7 kWh. |
| Why pumps do not resolve it | The overload is late evening and after midnight. Pump operation in those hours is small, and pumps can only run earlier. Without pumps, 100 % participation still reaches zero overload. |
| Why BESS-1 cannot help | BESS-1 connects at PF-1 through its own transformer, alongside FDR-01, not below it. Its discharge cannot reduce FDR-01 flow. With the battery fully available the minimum overload is unchanged. |
| Alternative | An ASSUMED upgrade of FDR-01 to 107 % of its rating at 40 % participation, or 119 % with no flexibility |

**88 % is an ASSUMED SCENARIO**, the smallest modelled participation at which a zero-overload schedule exists. It is not
observed, forecast or expected adoption. The project gives no basis for expecting 88 % in practice.

## 3. Non-delivery: what happens when customers do not deliver

The DISCOM view and page E re-check the same run under explicit delivery assumptions. They are assumptions, not
probabilities.

| Scenario (judge run) | FDR-01 overload | Market-position benefit | RTM purchases | Rewards paid |
|---|---|---|---|---|
| R100: all confirmed customers deliver | 0.0 kWh | ₹4,632/day | 0 kWh | ₹1,542 |
| R25: a quarter deliver | **65.6 kWh** | ₹1,182/day | 0 kWh | ₹0 (net value negative, so the budget cap is zero) |
| Accept but fail: all accept, none deliver | **93.3 kWh** (as unmanaged) | **−₹395/day** | 1,607 kWh (₹5,027) | ₹0 |

**Finding.** A plan that is feasible on paper is feasible only if customers deliver. At low delivery the feeder
overloads again and the DISCOM buys the shortfall in the real-time market. The product reports this and does not invent
a reserve.

In the standard-mode base run (40 % participation, Stage 12), running shifted load later in the evening produces the
worst overload of any scenario (298.9 kWh). This is why the network check matters more than the evening kWh.

## 4. Complete-city optimisation (Stage 11E)

Source: `docs/STAGE11E_FULL_CITY_OPTIMISATION.md`; 318 verified cases.

| Finding | Result |
|---|---|
| Procurement benefit, price-optimal schedule (S6) | ₹7,815/day net of battery wear; FDR-01 overload removed; net energy +52.7 kWh |
| Where the value comes from | Facilities with large declared inventories (IND-1, DEP-1, WTR-1) and BESS-1. The 408 homes alone add ₹650/day. |
| Side effect | The price-optimal dispatch raises the SS-1 peak from 1,776 to 2,060 kW (within its 2,250 kW proxy limit) |
| Restoration (negative) | The economic schedule makes the hospital-first transfer through TIE-12 **infeasible**. No resilience claim is made. |
| Coordination value | Zero on the unstressed network. Under congestion the physical result holds: independent schedules overload by 798.8 kWh, the integrated schedule by 0. |
| Commercial result (negative) | After annualised costs, the DISCOM position is −₹744/day-equivalent. No whole-city commercial profit is demonstrated. |

## 5. Renewable and market layer (Stage 12, base run at 40 % participation)

Source: `docs/RENEWABLE_MARKET_LAYER.md`.

- **Market-position benefit:** ₹5,479/day in the standard-mode base run. That run still overloads FDR-01 by 29.3 kWh.
- **Flexibility vs BESS:** no strategy meets every network limit in that configuration. Flexibility only has the lowest
  daily cost (₹38,563). BESS only costs more than doing nothing (₹44,853 vs ₹41,846).
- **Accept but fail:** the benefit falls to ₹849, with 1,489 kWh bought in the RTM.

## 6. DT #4417 prototype replay (October 2026)

Source: `RESULTS.md` (generated) and `results/p_*.json`. The setup is 251 modelled homes built from 84 CEEW meters on an
assumed 250 kVA transformer.

| Pitch claim | Prototype result |
|---|---|
| About 45 kW (25 %) lower evening peak | Year mean −19 kW; on the demonstration night −9 kW (−26 kW with a shared battery) |
| 110 kWh/day into solar hours | 42 kWh/day added in solar hours (year mean) |
| 0.3 kW shiftable per home | Recorded meters show about 0.076 kW. Most of the modelled peak cut comes from modelled EVs (−4 kW with no EVs, −26 kW at 15 % EV homes). |
| ~3 Mt CO₂/yr avoided | Corrected to about 0.25 Mt/yr with time-specific intensity; moving EV load to late night can add CO₂ |

## 7. Measurement and verification (Stages 1, 3.5, 4D)

Source: `docs/MV_OPERATING_POLICY.md`, `docs/CLAIMS_REVISION_LOG.md`.

| Event selection | Bias | Coverage | Status |
|---|---|---|---|
| Random 20-day campaign | +1.9 kW | 90.7 % | Recovers the 15.6 kW evening reduction; transformer-level estimate usable |
| Day-ahead committed events | +1.4 kW | 96 % | **Eligible** |
| Intraday-triggered events | −3.2 kW | 50 % | Not certified |
| Realised-peak-selected events | −9.7 kW | 0 % | Not certified |

A single day cannot be certified at transformer level. An earlier verification claim was withdrawn and the revision is
recorded.

## 8. Historical transformer evidence (Stage 14, uncommitted)

Source: `docs/STAGE14_TRANSFORMER_EVIDENCE.md`.

| Finding | Result |
|---|---|
| Physical transformer in the data | **None**. No meter-to-transformer mapping and no transformer-side measurement exist. |
| Data quality | 24.9 % of rows are outage-flagged zeros; 28.6 % of meter-days are dead. Imputation raises the modelled baseline by 26.3 % of daily energy. |
| Baseline demand model (unseen validation period) | nMAE 16.4 % against 16.7 % for persistence: **barely better than a naive forecast** |
| Classification | Class 3: historical-data-driven representative transformer simulation |

## 9. Negative and limiting results, collected

1. The deck's 0.3 kW per home, 25 % peak cut, ₹5/kWh spread and 9-month payback are not supported at their stated size
   (`docs/BUSINESS_CASE.md`).
2. Shifting adds energy. The average-factor carbon estimate is an increase on the demonstration day.
3. Zero overload needs an assumed 88 % participation; low delivery restores most of the overload.
4. BESS-1 is in the wrong place to relieve the binding feeder.
5. The price-optimal city schedule compromises hospital restoration capability.
6. After annualised costs, the society and DISCOM views are negative or small on the reference day.
7. The historical baseline model is barely better than persistence; transformer calibration is impossible without
   transformer data.
8. Household ToD bills rise for more participating homes than they fall under the assumed tariff (Stage 11C/11D).
