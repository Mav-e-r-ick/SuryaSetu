# Stage 11E — individual and sector results

**Status:** IMPLEMENTED — REVIEW CONDITIONS ADDRESSED — READY FOR PROJECT-OWNER ACCEPTANCE

**REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL**

Every case: same reference day, same P-DAM price (IEX DAM 2025-06-20, internal; aggregates only), same unmanaged counterfactual S0, every network limit enforced (lexicographic: violation first). Groups not optimised keep today's control. Saving = procurement benefit net of battery wear (₹/day).

### bess

| Strategy | Saving ₹/day | Shifted kWh | Net kWh | BESS-1-TX peak before | BESS-1-TX peak after | SS-1 peak | Rebound kW (outside 18-23) | Overloads | Comfort (household AC warm K·h / building max °C) |
|---|---|---|---|---|---|---|---|---|---|
| joint_price_peak | -175 | 328.2 | 35.5 | 0.0 | 250.0 | 1,606.6 | 250.0 | FDR-01 | — |
| peak_shaving | -717 | 328.2 | 35.5 | 0.0 | 250.0 | 1,606.6 | 250.0 | FDR-01 | — |
| price_arbitrage | 659 | 228.0 | 24.6 | 0.0 | 250.0 | 1,776.4 | 250.0 | FDR-01 | — |
| renewable_surplus | 659 | 227.7 | 24.6 | 0.0 | 250.0 | 1,776.4 | 250.0 | FDR-01 | — |
| unmanaged_idle | 0 | — | — | 0.0 | 0.0 | 1,776.4 | 0.0 | FDR-01 | — |

### commercial

| Strategy | Saving ₹/day | Shifted kWh | Net kWh | DT-C1 peak before | DT-C1 peak after | SS-1 peak | Rebound kW (outside 18-23) | Overloads | Comfort (household AC warm K·h / building max °C) |
|---|---|---|---|---|---|---|---|---|---|
| existing_local_rules | -34 | 0.0 | 10.3 | 256.9 | 256.9 | 1,776.4 | 41.2 | FDR-01 | — |
| joint_price_peak | 143 | 338.9 | 0.0 | 256.9 | 225.7 | 1,777.9 | 148.0 | FDR-01 | 30.45 |
| own_bill_tariff | 215 | 104.4 | -25.8 | 256.9 | 305.2 | 1,776.4 | 73.6 | FDR-01 | — |
| peak_only | -170 | 490.4 | 0.0 | 256.9 | 225.7 | 1,795.7 | 152.7 | FDR-01 | 30.45 |
| price_only | 342 | 525.7 | 0.0 | 256.9 | 343.3 | 1,777.9 | 161.2 | FDR-01 | 30.45 |
| renewable_price | 338 | 517.5 | 0.0 | 256.9 | 333.5 | 1,786.3 | 159.2 | FDR-01 | 30.45 |
| unmanaged | 0 | — | — | 256.9 | 256.9 | 1,776.4 | 0.0 | FDR-01 | — |

`existing_local_rules` and `own_bill_tariff` use the existing City PoC planner (network-blind), which restores each store only to its own start level, not to today's end-of-day level; their net-energy figures therefore include terminal-inventory differences and are not comparable with the Stage 11E cases (which never end below today's level). Building temperatures: COM-1 band 23–25.5 °C open / 20–31 °C closed; HOS-1 wards 23–25.5 °C day / 23–26 °C night.

### industrial

| Strategy | Saving ₹/day | Shifted kWh | Net kWh | IND-1-HT peak before | IND-1-HT peak after | SS-1 peak | Rebound kW (outside 18-23) | Overloads | Comfort (household AC warm K·h / building max °C) |
|---|---|---|---|---|---|---|---|---|---|
| existing_local_rules | 1,073 | 510.0 | 0.0 | 790.0 | 873.0 | 1,720.1 | 83.0 | FDR-01 | — |
| joint_price_peak | -943 | 628.8 | 0.0 | 790.0 | 751.9 | 1,786.2 | 111.9 | FDR-01 | — |
| own_bill_tariff | 1,603 | 748.6 | 0.0 | 790.0 | 873.0 | 1,715.0 | 90.0 | FDR-01 | — |
| peak_only | -1,048 | 610.0 | 0.0 | 790.0 | 751.9 | 1,786.2 | 111.9 | FDR-01 | — |
| price_only | 2,814 | 1,134.3 | 0.0 | 790.0 | 900.0 | 1,731.0 | 110.0 | FDR-01 | — |
| renewable_price | 2,798 | 1,106.2 | 0.0 | 790.0 | 900.0 | 1,729.3 | 110.0 | FDR-01 | — |
| unmanaged | 0 | — | — | 790.0 | 790.0 | 1,776.4 | 0.0 | FDR-01 | — |

`existing_local_rules` and `own_bill_tariff` use the existing City PoC planner (network-blind), which restores each store only to its own start level, not to today's end-of-day level; their net-energy figures therefore include terminal-inventory differences and are not comparable with the Stage 11E cases (which never end below today's level). Building temperatures: COM-1 band 23–25.5 °C open / 20–31 °C closed; HOS-1 wards 23–25.5 °C day / 23–26 °C night.

### institutional

| Strategy | Saving ₹/day | Shifted kWh | Net kWh | DT-H1 peak before | DT-H1 peak after | SS-1 peak | Rebound kW (outside 18-23) | Overloads | Comfort (household AC warm K·h / building max °C) |
|---|---|---|---|---|---|---|---|---|---|
| existing_local_rules | -24 | 9.8 | -0.0 | 318.1 | 318.1 | 1,773.9 | 0.0 | FDR-01 | — |
| joint_price_peak | -261 | 251.8 | -0.0 | 318.1 | 273.3 | 1,793.0 | 33.5 | FDR-01 | 25.85 |
| own_bill_tariff | 82 | 92.6 | -0.0 | 318.1 | 367.4 | 1,772.6 | 75.6 | FDR-01 | — |
| peak_only | -357 | 240.6 | -0.0 | 318.1 | 273.3 | 1,793.0 | 33.4 | FDR-01 | 25.375 |
| price_only | 361 | 372.3 | -0.0 | 318.1 | 395.0 | 1,773.9 | 121.4 | FDR-01 | 25.85 |
| renewable_price | 359 | 364.6 | -0.0 | 318.1 | 395.0 | 1,773.9 | 121.5 | FDR-01 | 25.85 |
| unmanaged | 0 | — | — | 318.1 | 318.1 | 1,776.4 | 0.0 | FDR-01 | — |

`existing_local_rules` and `own_bill_tariff` use the existing City PoC planner (network-blind), which restores each store only to its own start level, not to today's end-of-day level; their net-energy figures therefore include terminal-inventory differences and are not comparable with the Stage 11E cases (which never end below today's level). Building temperatures: COM-1 band 23–25.5 °C open / 20–31 °C closed; HOS-1 wards 23–25.5 °C day / 23–26 °C night.

### municipal

| Strategy | Saving ₹/day | Shifted kWh | Net kWh | DT-W1 peak before | DT-W1 peak after | SS-1 peak | Rebound kW (outside 18-23) | Overloads | Comfort (household AC warm K·h / building max °C) |
|---|---|---|---|---|---|---|---|---|---|
| existing_local_rules | 137 | 142.6 | -52.5 | 158.0 | 158.0 | 1,799.6 | 150.0 | FDR-01 | — |
| joint_price_peak | 510 | 598.5 | 0.0 | 158.0 | 32.3 | 1,720.6 | 113.7 | FDR-01 | — |
| own_bill_tariff | 283 | 240.9 | -52.5 | 158.0 | 158.0 | 1,799.6 | 150.0 | FDR-01 | — |
| peak_only | 58 | 571.3 | 0.0 | 158.0 | 32.3 | 1,720.6 | 112.8 | FDR-01 | — |
| price_only | 659 | 636.8 | 0.0 | 158.0 | 158.0 | 1,775.0 | 150.0 | FDR-01 | — |
| renewable_price | 658 | 628.9 | 0.0 | 158.0 | 158.0 | 1,775.0 | 150.0 | FDR-01 | — |
| unmanaged | 0 | — | — | 158.0 | 158.0 | 1,776.4 | 0.0 | FDR-01 | — |

`existing_local_rules` and `own_bill_tariff` use the existing City PoC planner (network-blind), which restores each store only to its own start level, not to today's end-of-day level; their net-energy figures therefore include terminal-inventory differences and are not comparable with the Stage 11E cases (which never end below today's level). Building temperatures: COM-1 band 23–25.5 °C open / 20–31 °C closed; HOS-1 wards 23–25.5 °C day / 23–26 °C night.

### PV (not controllable)

| Bus | Generation kWh | Exported from bus kWh | Local utilisation |
|---|---|---|---|
| COM-1-LV | 547.4 | 0.0 | 100.0 % |
| DT-01-LV | 320.2 | 0.0 | 100.0 % |
| DT-02-LV | 202.8 | 0.0 | 100.0 % |
| DT-03-LV | 128.1 | 0.0 | 100.0 % |
| WTR-1-LV | 729.9 | 501.7 | 31.3 % |

City PV 1,928 kWh/day; local utilisation (unmanaged) 74.0 %; reverse flow at SS-1 0.0 kWh. Curtailment is not modelled; shifting demand does not increase generation.

### residential/DT-01

| Strategy | Saving ₹/day | Shifted kWh | Net kWh | DT-01 peak before | DT-01 peak after | SS-1 peak | Rebound kW (outside 18-23) | Overloads | Comfort (household AC warm K·h / building max °C) |
|---|---|---|---|---|---|---|---|---|---|
| existing_local_rules | 224 | 95.0 | 9.9 | 145.0 | 134.2 | 1,761.0 | 18.9 | FDR-01 | — |
| joint_price_peak | 182 | 111.6 | 35.7 | 145.0 | 125.9 | 1,774.1 | 62.0 | FDR-01 | 383.4 |
| peak_only | 88 | 67.6 | 29.0 | 145.0 | 125.9 | 1,775.5 | 18.6 | FDR-01 | 109.9 |
| price_only | 182 | 113.2 | 35.7 | 145.0 | 141.1 | 1,774.1 | 63.8 | FDR-01 | 382.8 |
| renewable_price | 180 | 108.2 | 31.6 | 145.0 | 141.1 | 1,771.6 | 62.8 | FDR-01 | 392.6 |
| unmanaged | 0 | — | — | 145.0 | 145.0 | 1,776.4 | 0.0 | FDR-01 | 0.0 |

### residential/DT-02

| Strategy | Saving ₹/day | Shifted kWh | Net kWh | DT-02 peak before | DT-02 peak after | SS-1 peak | Rebound kW (outside 18-23) | Overloads | Comfort (household AC warm K·h / building max °C) |
|---|---|---|---|---|---|---|---|---|---|
| existing_local_rules | 238 | 89.4 | 0.2 | 126.2 | 113.7 | 1,762.7 | 18.4 | FDR-01 | — |
| joint_price_peak | 233 | 104.7 | 27.7 | 126.2 | 103.5 | 1,767.6 | 38.8 | FDR-01 | 438.9 |
| peak_only | 121 | 66.6 | 20.7 | 126.2 | 103.5 | 1,770.9 | 14.0 | FDR-01 | 158.5 |
| price_only | 234 | 108.5 | 27.7 | 126.2 | 128.0 | 1,767.6 | 63.2 | FDR-01 | 433.7 |
| renewable_price | 232 | 107.3 | 23.3 | 126.2 | 126.7 | 1,767.6 | 61.9 | FDR-01 | 454.4 |
| unmanaged | 0 | — | — | 126.2 | 126.2 | 1,776.4 | 0.0 | FDR-01 | 0.0 |

### residential/DT-03

| Strategy | Saving ₹/day | Shifted kWh | Net kWh | DT-03 peak before | DT-03 peak after | SS-1 peak | Rebound kW (outside 18-23) | Overloads | Comfort (household AC warm K·h / building max °C) |
|---|---|---|---|---|---|---|---|---|---|
| existing_local_rules | 102 | 43.3 | 0.6 | 60.8 | 57.9 | 1,767.9 | 10.0 | FDR-01 | — |
| joint_price_peak | 96 | 48.9 | 16.5 | 60.8 | 54.7 | 1,770.7 | 31.0 | FDR-01 | 143.2 |
| peak_only | 38 | 32.8 | 15.4 | 60.8 | 54.7 | 1,773.4 | 10.8 | FDR-01 | 19.4 |
| price_only | 100 | 50.1 | 16.5 | 60.8 | 57.8 | 1,770.7 | 31.0 | FDR-01 | 150.5 |
| renewable_price | 98 | 49.5 | 15.6 | 60.8 | 57.8 | 1,770.7 | 30.2 | FDR-01 | 154.1 |
| unmanaged | 0 | — | — | 60.8 | 60.8 | 1,776.4 | 0.0 | FDR-01 | 0.0 |

### residential/aggregate_408

| Strategy | Saving ₹/day | Shifted kWh | Net kWh | FDR-01 peak before | FDR-01 peak after | SS-1 peak | Rebound kW (outside 18-23) | Overloads | Comfort (household AC warm K·h / building max °C) |
|---|---|---|---|---|---|---|---|---|---|
| existing_local_rules | 564 | 227.2 | 10.8 | 315.4 | 286.3 | 1,736.1 | 40.7 | FDR-01 | — |
| joint_price_peak | 638 | 280.4 | 29.0 | 315.4 | 262.7 | 1,756.9 | 115.8 | none | 1,155.6 |
| peak_only | 262 | 146.1 | 0.8 | 315.4 | 262.7 | 1,763.0 | 38.9 | none | 563.6 |
| price_only | 650 | 284.1 | 28.1 | 315.4 | 265.2 | 1,756.9 | 118.3 | none | 1,142.5 |
| renewable_price | 644 | 283.9 | 13.5 | 315.4 | 265.2 | 1,756.9 | 118.3 | none | 1,175.8 |
| unmanaged | 0 | — | — | 315.4 | 315.4 | 1,776.4 | 0.0 | FDR-01 | 0.0 |

### transport

| Strategy | Saving ₹/day | Shifted kWh | Net kWh | DT-T1 peak before | DT-T1 peak after | SS-1 peak | Rebound kW (outside 18-23) | Overloads | Comfort (household AC warm K·h / building max °C) |
|---|---|---|---|---|---|---|---|---|---|
| existing_local_rules | 314 | 209.2 | -0.0 | 429.7 | 444.0 | 1,702.4 | 74.0 | FDR-01 | — |
| peak_constrained_smart | 1,380 | 756.2 | 0.0 | 429.7 | 130.4 | 1,762.9 | 120.4 | FDR-01 | — |
| price_aware | 2,329 | 1,306.9 | 0.0 | 429.7 | 444.0 | 1,811.8 | 434.0 | FDR-01 | — |
| solar_hour_charging | 2,325 | 1,293.6 | 0.0 | 429.7 | 444.0 | 1,811.5 | 434.0 | FDR-01 | — |
| unmanaged | 0 | — | — | 429.7 | 429.7 | 1,776.4 | 0.0 | FDR-01 | — |
| valley_charging | 241 | 505.1 | -0.0 | 429.7 | 444.0 | 1,702.4 | 300.0 | FDR-01 | — |

`existing_local_rules` and `own_bill_tariff` use the existing City PoC planner (network-blind), which restores each store only to its own start level, not to today's end-of-day level; their net-energy figures therefore include terminal-inventory differences and are not comparable with the Stage 11E cases (which never end below today's level). Building temperatures: COM-1 band 23–25.5 °C open / 20–31 °C closed; HOS-1 wards 23–25.5 °C day / 23–26 °C night.

## Sector-level (each sector alone, cost objective)

| Sector | Saving ₹/day | Shifted kWh | Net kWh | Added in 09-17 kWh | Removed in 18-23 kWh | SS-1 peak kW | Overloads |
|---|---|---|---|---|---|---|---|
| bess | 659 | 228.0 | 24.6 | 252.6 | 228.0 | 1,776.4 | FDR-01 |
| commercial | 342 | 525.7 | 0.0 | 261.5 | 68.4 | 1,777.9 | FDR-01 |
| industrial | 2,814 | 1,134.3 | 0.0 | 852.5 | 631.0 | 1,731.0 | FDR-01 |
| institutional | 361 | 372.3 | -0.0 | 217.4 | 45.2 | 1,773.9 | FDR-01 |
| municipal | 659 | 636.8 | 0.0 | 358.6 | 182.7 | 1,775.0 | FDR-01 |
| residential | 650 | 284.1 | 28.1 | 176.6 | 143.6 | 1,756.9 | none |
| transport | 2,329 | 1,306.9 | 0.0 | 0.0 | 517.9 | 1,811.8 | FDR-01 |
