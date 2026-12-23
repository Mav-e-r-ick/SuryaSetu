# Multi-DT feeder model (V2)

![multi-DT](diagrams/v2_multi_dt.png)

## Engine
`tools/platform_feeder.py` runs the **unchanged** Stage 4A/4B feeder engine: `feeder.Network(FeederConfig.load(
"s4b_head_tight"), rd)` and `feeder_opt.chain_feeder(net, day, mode, shared_limits(cfg))` for `baseline`,
`independent` and `coordinated`, plus `thermal.day_cycle` for hot-spot. Output: `results/platform/feeder_fdr2.json`
(DT and head aggregates only). Runtime ≈ 4 minutes (coordinated 166 s, 24 re-plans), so the API serves the stored
result.

## Aggregation rule
Head kW at block *t* = Σ DT net kW at *t* (coincident). The sum of each DT's own peak is computed only to show the
diversity factor (sum of peaks ÷ head peak). Tested: `test_network_head_is_coincident_not_sum_of_peaks`.

## Result (2020-06-19, head limit 265.2 kW)
| | baseline | independent | coordinated |
|---|---|---|---|
| head peak | 309.0 kW (at 00:00) | 288.8 kW | 288.8 kW |
| intervals over limit | 19 | 12 | 12 |
| max exceedance | 43.8 kW | 23.6 kW | 23.6 kW |
| rebound | 0 | 202.0 kWh | 200.8 kWh |
| F2-DT-02 intervals > 80 % | 9 | 5 | 5 |

Reading: on this day the head peak sits at midnight, after most shiftable load has run, so coordination cannot remove
it. The honest output is a reinforcement signal, with the what-if showing that 400 kVA would clear every interval
even without SuryaSetu.

## Risk score (screening convention)
0.40 × peak loading + 0.20 × intervals above 80 % + 0.25 × hot-spot above 70 °C + 0.15 × forecast peak loading
(P90 where available, else persistence; `forecast_basis` field says which). Bands: < 40 low, 40–60 medium, ≥ 60 high.

## Limits
Active power only; three DTs; illustrative tight head (config `s4b_head_tight`, 331.5 kVA at pf 0.8); households
repeated from the same 84 meters (SCALED_REAL); one day.
