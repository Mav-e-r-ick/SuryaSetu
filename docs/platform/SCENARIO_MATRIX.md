# Scenario matrix

Generated 2026-12-17 01:10 by `python tools/platform_reports.py`. Raw results are in `results/platform/showcase_scenarios.json`.
All values are **MODELLED**. Day-equivalent bills are for 19 Jun 2020 under the ASSUMED tariffs.

## How each scenario is built

- **Inputs.** The perturbation, applied to the site's demo day.
- **Baseline.** Today's habitual schedule (strategy A) on the same perturbed day.
- **Output.** The SuryaSetu schedule (strategy E).
- **Surprises** (SOL-D unexpected solar drop, DEM-S demand spike, BEH-M missing meter data) are evaluated with the plan made **before** the surprise.
- **Failures** (rejection, override, device failure, communication loss, withdrawn consent) keep the affected devices on today's behaviour.
- **GRD-O** (planned outage): nothing draws from the grid in either schedule, and grid-tied PV stops (no islanding).
- **GRD-V** (voltage) is NOT_COMPUTED because there is no network impedance data; nothing is guessed.
- **ECO-B / ECO-S** appraise a battery or extra solar for that site on four quarterly days with the device plan held fixed, on the demo day's base load: a quick estimate that can differ from the 12-day appraisal on the Investments page.
- **ECO-PL / PH / I** read the DT-01 engine runs, so they are the same for every site.

Every scenario returns inputs, assumptions, baseline, outputs, financial impact, constraints (new peak, comfort slack, infeasibility reasons), confidence and a conclusion.

## Results: SuryaSetu saving vs today's schedule (₹/day unless marked /y)

| ID | Group | Scenario | Inputs | Meena's home | Orchid Arcade | Ganga Foods | Confidence (Meena) |
|---|---|---|---|---|---|---|---|
| SOL-H | solar | High solar generation | PV x1.2 (clear sky) | ₹34.47 | ₹1,554.38 | ₹5,084.00 | medium |
| SOL-M | solar | Moderate solar generation | PV as forecast (P50) | ₹32.72 | ₹1,420.87 | ₹5,036.58 | high |
| SOL-L | solar | Low solar generation | PV x0.6 | ₹20.71 | ₹1,264.96 | ₹4,705.56 | medium |
| SOL-C | solar | Cloudy day | PV x0.3 | ₹11.79 | ₹1,246.46 | ₹4,108.05 | medium |
| SOL-D | solar | Unexpected solar drop | plan on forecast; actual PV x0.5 12:00-15:00 | ₹25.10 | ₹990.26 | ₹3,427.61 | low |
| SOL-U | solar | Solar system under-performance | PV x0.8 all day (soiling / inverter) | ₹27.88 | ₹1,296.20 | ₹4,967.75 | medium |
| SOL-S | solar | Solar surplus | PV x1.2, non-flexible load x0.8 | ₹34.47 | ₹1,556.16 | ₹5,061.94 | medium |
| SOL-0 | solar | No solar generation | PV = 0 | ₹11.79 | ₹1,275.63 | ₹3,335.27 | medium |
| DEM-L | demand | Low demand | non-flexible load x0.8 | ₹33.70 | ₹1,422.46 | ₹5,014.30 | medium |
| DEM-N | demand | Normal demand | as forecast | ₹32.72 | ₹1,420.87 | ₹5,036.58 | high |
| DEM-H | demand | High demand | non-flexible load x1.2 | ₹31.57 | ₹1,419.29 | ₹5,058.86 | medium |
| DEM-S | demand | Unexpected demand spike | +20 % of peak load 19:00-20:00, not in the plan | ₹32.72 | ₹1,420.87 | ₹5,036.58 | low |
| DEM-E | demand | Evening peak | non-flexible load +40 % 18:00-23:00 | ₹32.72 | ₹1,420.87 | ₹5,081.94 | medium |
| DEM-X | demand | Equipment unavailable | the first flexible device is out of service | ₹8.80 | ₹1,012.90 | ₹3,797.03 | medium |
| DEM-P | demand | Increased industrial production | fixed / production loads x1.2 | ₹32.44 | ₹1,411.41 | ₹5,036.23 | medium |
| DEM-O | demand | Holiday / reduced occupancy | non-flexible load x0.6 | ₹34.47 | ₹1,424.04 | ₹4,992.01 | medium |
| GRD-N | grid | Normal grid supply | no network signal | ₹32.72 | ₹1,420.87 | ₹5,036.58 | high |
| GRD-H | grid | High transformer loading | congestion signal +Rs 4/kWh 18:00-24:00 from the coordinator | ₹31.81 | ₹1,527.69 | ₹4,942.67 | medium |
| GRD-L | grid | Low transformer loading | no congestion signal | ₹32.72 | ₹1,420.87 | ₹5,036.58 | high |
| GRD-P | grid | High evening peak (import cap) | import cap 60 % of today's peak, 18:00-23:00 | ₹32.72 | ₹1,420.87 | ₹5,036.23 | medium |
| GRD-D | grid | Low daytime demand | signal -Rs 1/kWh 10:00-15:00 (absorb solar) | ₹32.42 | ₹1,412.05 | ₹5,045.10 | medium |
| GRD-V | grid | Voltage constraints | NOT_COMPUTED | NOT_COMPUTED | NOT_COMPUTED | NOT_COMPUTED | none |
| GRD-C | grid | Communication failure | no commands reach devices | ₹0.00 | ₹0.00 | ₹0.00 | medium |
| GRD-O | grid | Transformer outage | no supply 18:00-20:00 (planned) | −₹21.72 | ₹719.98 | ₹1,574.09 | medium |
| BEH-A | behaviour | Customer accepts recommendations | all recommendations approved | ₹32.72 | ₹1,420.87 | ₹5,036.58 | high |
| BEH-R | behaviour | Customer rejects recommendations | all rejected | ₹0.00 | ₹0.00 | ₹0.00 | medium |
| BEH-F | behaviour | Customer forgets manual execution | devices without a controller stay as today | ₹32.72 | ₹1,420.87 | ₹5,036.58 | medium |
| BEH-O | behaviour | Customer overrides automation | the first flexible device runs as today | ₹8.80 | ₹507.93 | ₹3,636.94 | medium |
| BEH-X | behaviour | Device fails to execute | the last flexible device does not respond | ₹28.48 | ₹670.98 | ₹3,194.28 | medium |
| BEH-M | behaviour | Smart-meter data unavailable | forecast falls back to a flat profile | ₹30.46 | ₹1,368.46 | ₹4,874.57 | low |
| BEH-P | behaviour | Customer changes preferences | every flexible window narrowed to 18:00-22:00 | infeasible | ₹1,420.87 | infeasible | medium |
| BEH-W | behaviour | Customer withdraws consent | automation consent withdrawn | ₹0.00 | ₹0.00 | ₹0.00 | medium |
| ECO-L | economic | Low electricity prices | energy charges x0.8 | ₹22.65 | ₹1,234.34 | ₹4,479.73 | medium |
| ECO-H | economic | High peak prices | peak multiplier 1.3 | ₹48.85 | ₹1,644.57 | ₹5,365.48 | medium |
| ECO-T | economic | Different ToD tariff | solar 0.8 / peak 1.2 | ₹40.69 | ₹1,420.87 | ₹5,036.58 | medium |
| ECO-XH | economic | Export credit higher than expected | export rate x1.5 | ₹23.91 | ₹1,420.87 | ₹5,036.58 | medium |
| ECO-XL | economic | Export credit lower than expected | export rate x0.5 | ₹41.53 | ₹1,420.87 | ₹5,036.58 | medium |
| ECO-B | economic | Battery CAPEX changes | battery capex -30 % / +30 % | ₹981/y | ₹16,707/y | ₹110,106/y | medium |
| ECO-S | economic | Solar installation cost changes | solar capex -30 % / +30 % | ₹7,581/y | ₹221,202/y | ₹463,291/y | medium |
| ECO-PL | economic | Low participation | 25 % of controllable devices (transformer level) | see conclusion | see conclusion | see conclusion | medium |
| ECO-PH | economic | High participation | 100 % of controllable devices (transformer level) | see conclusion | see conclusion | see conclusion | medium |
| ECO-I | economic | Incentive costs increase | reward Rs 3 instead of Rs 2 per verified kWh | see conclusion | see conclusion | see conclusion | medium |

## Conclusions for Meena's home (verbatim from the engine)

- **SOL-H**: SuryaSetu saves Rs 34.47 against today's schedule on this day (normal day: Rs 32.72); evening import 14.80 -> 3.10 kWh; peak import 6.20 -> 1.65 kW; no new peak.
- **SOL-M**: SuryaSetu saves Rs 32.72 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 3.50 kWh; peak import 6.20 -> 1.74 kW; no new peak.
- **SOL-L**: SuryaSetu saves Rs 20.71 against today's schedule on this day (normal day: Rs 32.72); evening import 14.86 -> 3.98 kWh; peak import 6.20 -> 1.95 kW; no new peak.
- **SOL-C**: SuryaSetu saves Rs 11.79 against today's schedule on this day (normal day: Rs 32.72); evening import 14.89 -> 3.76 kWh; peak import 6.20 -> 2.30 kW; no new peak.
- **SOL-D**: SuryaSetu saves Rs 25.10 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 3.50 kWh; peak import 6.20 -> 1.74 kW; no new peak. The plan was made before the surprise, so this is the real exposure.
- **SOL-U**: SuryaSetu saves Rs 27.88 against today's schedule on this day (normal day: Rs 32.72); evening import 14.84 -> 4.21 kWh; peak import 6.20 -> 1.82 kW; no new peak.
- **SOL-S**: SuryaSetu saves Rs 34.47 against today's schedule on this day (normal day: Rs 32.72); evening import 14.74 -> 2.51 kWh; peak import 6.19 -> 1.64 kW; no new peak.
- **SOL-0**: SuryaSetu saves Rs 11.79 against today's schedule on this day (normal day: Rs 32.72); evening import 14.92 -> 4.26 kWh; peak import 6.20 -> 2.37 kW; no new peak.
- **DEM-L**: SuryaSetu saves Rs 33.70 against today's schedule on this day (normal day: Rs 32.72); evening import 14.76 -> 3.72 kWh; peak import 6.19 -> 1.73 kW; no new peak.
- **DEM-N**: SuryaSetu saves Rs 32.72 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 3.50 kWh; peak import 6.20 -> 1.74 kW; no new peak.
- **DEM-H**: SuryaSetu saves Rs 31.57 against today's schedule on this day (normal day: Rs 32.72); evening import 14.88 -> 3.70 kWh; peak import 6.21 -> 1.79 kW; no new peak.
- **DEM-S**: SuryaSetu saves Rs 32.72 against today's schedule on this day (normal day: Rs 32.72); evening import 15.12 -> 3.80 kWh; peak import 6.50 -> 1.74 kW; no new peak. The plan was made before the surprise, so this is the real exposure.
- **DEM-E**: SuryaSetu saves Rs 32.72 against today's schedule on this day (normal day: Rs 32.72); evening import 14.94 -> 3.58 kWh; peak import 6.22 -> 1.74 kW; no new peak.
- **DEM-X**: SuryaSetu saves Rs 8.80 against today's schedule on this day (normal day: Rs 32.72); evening import 8.48 -> 1.09 kWh; peak import 4.70 -> 1.74 kW; no new peak.
- **DEM-P**: SuryaSetu saves Rs 32.44 against today's schedule on this day (normal day: Rs 32.72); evening import 14.92 -> 3.41 kWh; peak import 6.22 -> 1.76 kW; no new peak. applies to industrial sites; shown for completeness
- **DEM-O**: SuryaSetu saves Rs 34.47 against today's schedule on this day (normal day: Rs 32.72); evening import 14.70 -> 3.07 kWh; peak import 6.18 -> 1.72 kW; no new peak.
- **GRD-N**: SuryaSetu saves Rs 32.72 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 3.50 kWh; peak import 6.20 -> 1.74 kW; no new peak.
- **GRD-H**: SuryaSetu saves Rs 31.81 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 1.74 kWh; peak import 6.20 -> 1.74 kW; no new peak.
- **GRD-L**: SuryaSetu saves Rs 32.72 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 3.50 kWh; peak import 6.20 -> 1.74 kW; no new peak.
- **GRD-P**: SuryaSetu saves Rs 32.72 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 2.94 kWh; peak import 6.20 -> 1.74 kW; no new peak.
- **GRD-D**: SuryaSetu saves Rs 32.42 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 3.58 kWh; peak import 6.20 -> 2.38 kW; no new peak.
- **GRD-V**: Voltage limits need a network model with impedances and phase data, which this build does not have. No result is shown rather than a guess.
- **GRD-C**: SuryaSetu saves Rs 0.00 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 14.82 kWh; peak import 6.20 -> 6.20 kW; no new peak. 5 device(s) behave as today.
- **GRD-O**: SuryaSetu saves Rs -21.72 against today's schedule on this day (normal day: Rs 32.72); evening import 7.07 -> 2.93 kWh; peak import 4.95 -> 1.74 kW; no new peak. During the outage today's schedule loses 7.55 kWh of device service; SuryaSetu, told of the planned outage, loses 0.00 kWh (no islanding assumed). The bill is higher because SuryaSetu delivers energy that today's schedule simply does not get: the two are not the same service.
- **BEH-A**: SuryaSetu saves Rs 32.72 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 3.50 kWh; peak import 6.20 -> 1.74 kW; no new peak.
- **BEH-R**: SuryaSetu saves Rs 0.00 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 14.82 kWh; peak import 6.20 -> 6.20 kW; no new peak. 5 device(s) behave as today.
- **BEH-F**: SuryaSetu saves Rs 32.72 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 3.50 kWh; peak import 6.20 -> 1.74 kW; no new peak.
- **BEH-O**: SuryaSetu saves Rs 8.80 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 7.90 kWh; peak import 6.20 -> 2.08 kW; no new peak. 1 device(s) behave as today.
- **BEH-X**: SuryaSetu saves Rs 28.48 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 9.17 kWh; peak import 6.20 -> 3.95 kW; no new peak. 1 device(s) behave as today.
- **BEH-M**: SuryaSetu saves Rs 30.46 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 3.22 kWh; peak import 6.20 -> 1.98 kW; no new peak. The plan was made before the surprise, so this is the real exposure.
- **BEH-P**: The hard constraints cannot all hold: Water heater: its window, targets or limits cannot be met together with the rest of the day (the day is feasible without it). The site keeps today's schedule and the operator is told why.
- **BEH-W**: SuryaSetu saves Rs 0.00 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 14.82 kWh; peak import 6.20 -> 6.20 kW; no new peak. 5 device(s) behave as today.
- **ECO-L**: SuryaSetu saves Rs 22.65 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 3.50 kWh; peak import 6.20 -> 1.74 kW; no new peak.
- **ECO-H**: SuryaSetu saves Rs 48.85 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 2.88 kWh; peak import 6.20 -> 1.74 kW; no new peak.
- **ECO-T**: SuryaSetu saves Rs 40.69 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 3.17 kWh; peak import 6.20 -> 1.74 kW; no new peak.
- **ECO-XH**: SuryaSetu saves Rs 23.91 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 3.25 kWh; peak import 6.20 -> 1.74 kW; no new peak.
- **ECO-XL**: SuryaSetu saves Rs 41.53 against today's schedule on this day (normal day: Rs 32.72); evening import 14.82 -> 3.22 kWh; peak import 6.20 -> 1.74 kW; no new peak.
- **ECO-B**: For a 5 kWh battery the saving on top of SuryaSetu scheduling is Rs 981 a year; NPV at -30 % / base / +30 % capex: Rs -73,686 / Rs -106,686 / Rs -139,686 (NOT FINANCIALLY JUSTIFIED at base capex). Quick estimate: four quarterly days, the demo day's base load, device plan held fixed. The Investments page gives the full 12-day appraisal, which can differ.
- **ECO-S**: For +2 kWp of solar (PM Surya Ghar CFA applied, eligibility to be confirmed) the saving on top of SuryaSetu scheduling is Rs 7,581 a year; NPV at -30 % / base / +30 % capex: Rs 55,156 / Rs 22,156 / Rs -10,844 (RECOMMENDED at base capex). Quick estimate: four quarterly days, the demo day's base load, device plan held fixed. The Investments page gives the full 12-day appraisal, which can differ.
- **ECO-PL**: With 25 % of controllable devices the DT peak is 107.9 kW (baseline 109.1 kW) and 7 intervals stay above the operating threshold (baseline 7).
- **ECO-PH**: With 100 % of controllable devices the DT peak is 102.7 kW (baseline 109.1 kW) and 1 intervals stay above the operating threshold (baseline 7).
- **ECO-I**: Raising the reward from Rs 2 to Rs 3 per verified kWh costs the DISCOM a further Rs 2,308 a year on DT-01 (base case days).

## Conclusions for Ganga Foods (verbatim from the engine)

- **SOL-H**: SuryaSetu saves Rs 5084.00 against today's schedule on this day (normal day: Rs 5036.58); evening import 1308.57 -> 744.54 kWh; peak import 368.39 -> 162.53 kW; no new peak.
- **SOL-M**: SuryaSetu saves Rs 5036.58 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 707.49 kWh; peak import 368.63 -> 168.55 kW; no new peak.
- **SOL-L**: SuryaSetu saves Rs 4705.56 against today's schedule on this day (normal day: Rs 5036.58); evening import 1318.75 -> 851.28 kWh; peak import 369.11 -> 201.49 kW; no new peak.
- **SOL-C**: SuryaSetu saves Rs 4108.05 against today's schedule on this day (normal day: Rs 5036.58); evening import 1323.85 -> 952.04 kWh; peak import 369.47 -> 258.25 kW; no new peak.
- **SOL-D**: SuryaSetu saves Rs 3427.61 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 707.49 kWh; peak import 368.63 -> 313.35 kW; no new peak. The plan was made before the surprise, so this is the real exposure.
- **SOL-U**: SuryaSetu saves Rs 4967.75 against today's schedule on this day (normal day: Rs 5036.58); evening import 1315.36 -> 794.60 kWh; peak import 368.87 -> 174.24 kW; no new peak.
- **SOL-S**: SuryaSetu saves Rs 5061.94 against today's schedule on this day (normal day: Rs 5036.58); evening import 1305.80 -> 743.31 kWh; peak import 365.92 -> 162.20 kW; no new peak.
- **SOL-0**: SuryaSetu saves Rs 3335.27 against today's schedule on this day (normal day: Rs 5036.58); evening import 1328.94 -> 965.63 kWh; peak import 369.83 -> 323.37 kW; no new peak.
- **DEM-L**: SuryaSetu saves Rs 5014.30 against today's schedule on this day (normal day: Rs 5036.58); evening import 1309.20 -> 705.37 kWh; peak import 366.16 -> 168.06 kW; no new peak.
- **DEM-N**: SuryaSetu saves Rs 5036.58 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 707.49 kWh; peak import 368.63 -> 168.55 kW; no new peak.
- **DEM-H**: SuryaSetu saves Rs 5058.86 against today's schedule on this day (normal day: Rs 5036.58); evening import 1314.73 -> 709.62 kWh; peak import 371.10 -> 169.04 kW; no new peak.
- **DEM-S**: SuryaSetu saves Rs 5036.58 against today's schedule on this day (normal day: Rs 5036.58); evening import 1315.52 -> 711.05 kWh; peak import 372.19 -> 172.10 kW; no new peak. The plan was made before the surprise, so this is the real exposure.
- **DEM-E**: SuryaSetu saves Rs 5081.94 against today's schedule on this day (normal day: Rs 5036.58); evening import 1317.50 -> 711.47 kWh; peak import 373.57 -> 169.46 kW; no new peak.
- **DEM-X**: SuryaSetu saves Rs 3797.03 against today's schedule on this day (normal day: Rs 5036.58); evening import 1140.09 -> 643.23 kWh; peak import 334.26 -> 154.73 kW; no new peak.
- **DEM-P**: SuryaSetu saves Rs 5036.23 against today's schedule on this day (normal day: Rs 5036.58); evening import 1455.96 -> 894.26 kWh; peak import 404.63 -> 204.55 kW; no new peak.
- **DEM-O**: SuryaSetu saves Rs 4992.01 against today's schedule on this day (normal day: Rs 5036.58); evening import 1306.43 -> 703.25 kWh; peak import 363.69 -> 167.57 kW; no new peak.
- **GRD-N**: SuryaSetu saves Rs 5036.58 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 707.49 kWh; peak import 368.63 -> 168.55 kW; no new peak.
- **GRD-H**: SuryaSetu saves Rs 4942.67 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 699.53 kWh; peak import 368.63 -> 161.12 kW; no new peak.
- **GRD-L**: SuryaSetu saves Rs 5036.58 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 707.49 kWh; peak import 368.63 -> 168.55 kW; no new peak.
- **GRD-P**: SuryaSetu saves Rs 5036.23 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 741.50 kWh; peak import 368.63 -> 168.55 kW; no new peak.
- **GRD-D**: SuryaSetu saves Rs 5045.10 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 697.13 kWh; peak import 368.63 -> 165.95 kW; no new peak.
- **GRD-V**: Voltage limits need a network model with impedances and phase data, which this build does not have. No result is shown rather than a guess.
- **GRD-C**: SuryaSetu saves Rs 0.00 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 1311.96 kWh; peak import 368.63 -> 368.63 kW; no new peak. 6 device(s) behave as today.
- **GRD-O**: SuryaSetu saves Rs 1574.09 against today's schedule on this day (normal day: Rs 5036.58); evening import 608.26 -> 371.90 kWh; peak import 291.03 -> 148.76 kW; no new peak. During the outage today's schedule loses 354.96 kWh of device service; SuryaSetu, told of the planned outage, loses 48.96 kWh (no islanding assumed).
- **BEH-A**: SuryaSetu saves Rs 5036.58 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 707.49 kWh; peak import 368.63 -> 168.55 kW; no new peak.
- **BEH-R**: SuryaSetu saves Rs 0.00 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 1311.96 kWh; peak import 368.63 -> 368.63 kW; no new peak. 6 device(s) behave as today.
- **BEH-F**: SuryaSetu saves Rs 5036.58 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 707.49 kWh; peak import 368.63 -> 168.55 kW; no new peak.
- **BEH-O**: SuryaSetu saves Rs 3636.94 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 787.11 kWh; peak import 368.63 -> 202.92 kW; no new peak. 1 device(s) behave as today.
- **BEH-X**: SuryaSetu saves Rs 3194.28 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 909.13 kWh; peak import 368.63 -> 267.50 kW; no new peak. 1 device(s) behave as today.
- **BEH-M**: SuryaSetu saves Rs 4874.57 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 773.98 kWh; peak import 368.63 -> 182.89 kW; no new peak. The plan was made before the surprise, so this is the real exposure.
- **BEH-P**: The hard constraints cannot all hold: Electric process heating with thermal storage: must deliver 240.0 kWh but the window / runtime limit allows 235.2 kWh. The site keeps today's schedule and the operator is told why.
- **BEH-W**: SuryaSetu saves Rs 0.00 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 1311.96 kWh; peak import 368.63 -> 368.63 kW; no new peak. 6 device(s) behave as today.
- **ECO-L**: SuryaSetu saves Rs 4479.73 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 683.74 kWh; peak import 368.63 -> 162.60 kW; no new peak.
- **ECO-H**: SuryaSetu saves Rs 5365.48 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 678.38 kWh; peak import 368.63 -> 160.22 kW; no new peak.
- **ECO-T**: SuryaSetu saves Rs 5036.58 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 707.49 kWh; peak import 368.63 -> 168.55 kW; no new peak.
- **ECO-XH**: SuryaSetu saves Rs 5036.58 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 707.49 kWh; peak import 368.63 -> 168.55 kW; no new peak.
- **ECO-XL**: SuryaSetu saves Rs 5036.58 against today's schedule on this day (normal day: Rs 5036.58); evening import 1311.96 -> 707.49 kWh; peak import 368.63 -> 168.55 kW; no new peak.
- **ECO-B**: For a 100 kWh battery the saving on top of SuryaSetu scheduling is Rs 110,106 a year; NPV at -30 % / base / +30 % capex: Rs -785,502 / Rs -1,445,502 / Rs -2,105,502 (NOT FINANCIALLY JUSTIFIED at base capex). Quick estimate: four quarterly days, the demo day's base load, device plan held fixed. The Investments page gives the full 12-day appraisal, which can differ.
- **ECO-S**: For +125 kWp of solar the saving on top of SuryaSetu scheduling is Rs 463,291 a year; NPV at -30 % / base / +30 % capex: Rs -418,963 / Rs -2,481,463 / Rs -4,543,963 (NOT FINANCIALLY JUSTIFIED at base capex). Quick estimate: four quarterly days, the demo day's base load, device plan held fixed. The Investments page gives the full 12-day appraisal, which can differ.
- **ECO-PL**: With 25 % of controllable devices the DT peak is 107.9 kW (baseline 109.1 kW) and 7 intervals stay above the operating threshold (baseline 7).
- **ECO-PH**: With 100 % of controllable devices the DT peak is 102.7 kW (baseline 109.1 kW) and 1 intervals stay above the operating threshold (baseline 7).
- **ECO-I**: Raising the reward from Rs 2 to Rs 3 per verified kWh costs the DISCOM a further Rs 2,308 a year on DT-01 (base case days).

## Reading the matrix (numbers from the table above)

- Meena's saving is robust to demand (₹32–34/day). It falls with solar to ₹12/day with no solar, where only ToD timing is left, and rises to ₹49/day under higher peak prices.
- Behaviour matters more than weather. Rejection, withdrawn consent or a communication failure give ₹0, because devices keep today's behaviour. One override cuts Meena's saving to ₹9.
- In the planned outage (GRD-O), SuryaSetu delivers device energy that today's schedule loses. A higher bill there is a different service, not a loss; the conclusion says so.
- BEH-P (every flexible window narrowed to the evening) is infeasible at Meena's home and at Ganga Foods, and the engine names the device that cannot fit.
- At Ganga Foods the saving does not depend on the export credit (ECO-XH/XL): gross metering sells all PV whatever the schedule, so only the absolute bill moves.
