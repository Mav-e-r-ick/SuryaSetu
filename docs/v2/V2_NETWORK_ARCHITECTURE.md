# Network architecture (V2)

![physical network](diagrams/v2_physical_network.png)

## Modelled network
| Element | Rating | Loads | Source |
|---|---|---|---|
| Feeder F-1 (11 kV) | head not evaluated (NOT_COMPUTED) | DT-01 only | platform demo |
| DT-01 | 160 kVA, pf from config, 80 % operating threshold | 150 households modelled from 84 real CEEW meters | `results/platform/demo_summary.json` |
| Feeder F-2 (11 kV) | head 331.5 kVA × head pf = 265.2 kW | three DTs | Stage 4A/4B config `s4b_head_tight` |
| F2-DT-01 | 250 kVA | 200 homes | feeder engine |
| F2-DT-02 | 160 kVA | 128 homes | feeder engine |
| F2-DT-03 | 100 kVA | 80 homes | feeder engine |

## Results on 2020-06-19 (feeder engine, unchanged)
| Strategy | Head peak | Sum of DT peaks | Diversity | Intervals over 265.2 kW | Max exceedance |
|---|---|---|---|---|---|
| baseline | 309.0 kW | 320.3 kW | 1.037 | 19 | 43.8 kW |
| independent | 288.8 kW | 302.1 kW | 1.046 | 12 | 23.6 kW |
| coordinated | 288.8 kW | 302.7 kW | 1.048 | 12 | 23.6 kW |

Coordination added nothing over independent DT plans on this day; the head limit is still exceeded. The product
reports this as a reinforcement question. Stored Stage 4B results agree.

## Limits of the network model
Active power only; no voltage, phase imbalance, losses or reactive power; no switching or reconfiguration; LV
networks are not modelled below the DT. See `V2_MULTI_DT_FEEDER_MODEL.md`.

## Communication network (proposed for a pilot, not built)
Meter → DCU/cellular → HES → MDMS (AMISP) → authorised export over VPN/SFTP or REST → SuryaSetu. Customer devices are
reached only through their own controllers (OCPP for chargers, inverter APIs, relays, BMS) and only in a future
hardware-in-the-loop phase.
