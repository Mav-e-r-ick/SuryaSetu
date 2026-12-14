# Stage 11E — city asset inventory

**Status:** IMPLEMENTED — REVIEW CONDITIONS ADDRESSED — READY FOR PROJECT-OWNER ACCEPTANCE

**REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL**

Source: `results/stage11e/city_inventory.json`, `network_inventory.json`, `transformer_inventory.json`, `facility_substation_inventory.json`. Existing assets come from `cities/reference_city.json`, `feeders/s4b_head_tight.json` and `cities/reference_city_reliability.json`; additions are labelled SYNTHETIC_ASSUMED (register: `docs/STAGE11E_ENGINEERING_ASSUMPTIONS_REGISTER.md`).

## Exact counts

| Asset class | Count | Existing | New synthetic |
|---|---|---|---|
| External grid connections | 1 | 1 | 0 |
| Primary substations | 1 | 1 | 0 |
| Primary substation transformers | 1 | 1 | 0 |
| Primary busbars | 1 | 0 | 1 |
| Primary feeders | 3 | 3 | 0 |
| Residential feeder (FDR-01) and its branch nodes | 1 + 3 | 1 + 3 | 0 |
| Switching devices (SEC-PF2 sectionaliser, TIE-12 normally-open tie) | 2 | 2 | 0 |
| Distribution substations (enclosures) | 0 | 0 | 0 |
| Residential distribution transformers | 3 | 3 | 0 |
| Facility consumer substations | 1 | 0 | 1 |
| HT consumer connections | 1 | 1 | 0 |
| Facility transformers | 5 | 4 | 1 |
| Resource (BESS) connection transformers | 1 | 1 | 0 |
| Customer and facility buses | 11 | 0 | 11 |
| PV connection points | 5 | 5 | 0 |
| BESS connection points | 2 | 2 | 0 |
| Generator connection points | 1 | 1 | 0 |
| Connected load entities | 20 | 20 | 0 |
| **Transformers in total** | **10** |  |  |

no RMU / plinth substation enclosures are configured; DTs are counted as transformers, never as substations. A network node is never counted as a substation, a load never as a transformer, a bus never as a transformer.

## Transformers

| ID | Type | Parent | kVA | Voltage | pf | kW equivalent | Unmanaged loading proxy | Evidence |
|---|---|---|---|---|---|---|---|---|
| SS-1 | primary_substation_transformer | GRID-33 | 2,500 | 33/11 | 0.9 | 2,250.0 | 79.0 % | EXISTING_CONFIGURED |
| DT-01 | residential_dt | BR-01 | 250 | 11/0.433 | 0.8 | 200.0 | 72.5 % | EXISTING_CONFIGURED |
| DT-02 | residential_dt | BR-02 | 160 | 11/0.433 | 0.8 | 128.0 | 98.6 % | EXISTING_CONFIGURED |
| DT-03 | residential_dt | BR-03 | 100 | 11/0.433 | 0.8 | 80.0 | 76.0 % | EXISTING_CONFIGURED |
| DT-C1 | facility_transformer | PF-1 | 500 | 11/0.433 | 0.9 | 450.0 | 57.1 % | EXISTING_CONFIGURED |
| DT-H1 | facility_transformer | PF-2 | 500 | 11/0.433 | 0.9 | 450.0 | 70.7 % | EXISTING_CONFIGURED |
| DT-W1 | facility_transformer | PF-1 | 400 | 11/0.433 | 0.9 | 360.0 | 43.9 % | EXISTING_CONFIGURED |
| DT-T1 | facility_transformer | PF-2 | 630 | 11/0.433 | 0.9 | 567.0 | 75.8 % | EXISTING_CONFIGURED |
| IND-1-TX1 | facility_transformer | IND-1-SS | 1,250 | 11/0.433 | 0.9 | 1,125.0 | 70.2 % | SYNTHETIC_ASSUMED |
| BESS-1-TX | resource_transformer | PF-1 | 315 | 11/0.433 | 0.9 | 283.5 | 0.0 % | EXISTING_CONFIGURED |

## Residential (aggregates only; per-home data internal)

| DT | Homes | AC | Pumps | EVs | Enrolled/available | PV systems | Baseline kWh/day | EV share available 09-17 |
|---|---|---|---|---|---|---|---|---|
| DT-01 | 200 | 87 | 89 | 30 | 206 | 30 | 2,552 | 13.3 % |
| DT-02 | 128 | 59 | 64 | 19 | 142 | 19 | 1,854 | 23.7 % |
| DT-03 | 80 | 27 | 32 | 12 | 71 | 12 | 902 | 8.3 % |

All 408 homes: 173 ACs, 185 pumps, 61 EVs, 61 rooftop PV systems; 234 homes own at least one controllable device. Participation: the Engine 2 scenario enrols every controllable device (ASSUMED); not all 408 homes are flexible.

## Facilities and resources

### IND-1 — Illustrative fertilizer / chemical granulation and blending unit (aggregated operating model, not a process digital twin)

| Component | Type | Flexible / protected | kW range | Unmanaged kWh/day | Service | Load entity |
|---|---|---|---|---|---|---|
| process-critical baseload | fixed | protected | —–420 | 10,080.0 | process-critical | IND-1-L-CRIT |
| process pumps (intermediate tank) | buffer | flexible | 30–110 | 1,680.0 | intermediate tank within limits; minimum process flow; level restored  | IND-1-L-PUMP |
| compressors (air receiver) | buffer | flexible | 60–170 | 2,880.0 | air pressure band held; receiver restored by end of day | IND-1-L-COMP |
| motors (granulation line) | production | flexible | 0–200 | 2,400.0 | daily production quota 2400 kWh within 6-22 h; 40 % done by 14:00 | IND-1-L-MOTOR |
| auxiliary (effluent treatment, fans) | production | flexible | 0–80 | 720.0 | daily treatment 720 kWh; 50 % by 16:00 | IND-1-L-AUX |

### COM-1 — Mall with offices (opening hours 09:00-22:00)

| Component | Type | Flexible / protected | kW range | Unmanaged kWh/day | Service | Load entity |
|---|---|---|---|---|---|---|
| lighting, plug loads, lifts | fixed | fixed | —–140 | 2,150.0 | base | COM-1-L-BASE |
| HVAC (building thermal mass) | thermal | flexible | 0–160 | 1,476.9 | indoor 23.0-25.5 C while occupied, 20.0-31.0 C otherwise | COM-1-L-HVAC |
| refrigeration (cold rooms) | thermal | flexible | 0–50 | 675.5 | cold rooms 1.0-5.0 C at all times | COM-1-L-REFR |

PV: 547.4 kWh/day, peak 72.2 kW.

### HOS-1 — 100-bed hospital (critical loads protected)

| Component | Type | Flexible / protected | kW range | Unmanaged kWh/day | Service | Load entity |
|---|---|---|---|---|---|---|
| critical: ICU, OT, imaging, lifts, life safety | fixed | protected | —–150 | 3,600.0 | clinically critical | HOS-1-L-CRIT |
| critical-zone HVAC (ICU, OT) | fixed | protected | —–60 | 1,440.0 | clinically critical | HOS-1-L-CHVAC |
| discretionary HVAC (wards, admin) | thermal | flexible | 0–110 | 1,078.6 | indoor 23.0-25.5 C while occupied, 23.0-26.0 C otherwise | HOS-1-L-HVAC |
| laundry / CSSD batch | production | flexible | 0–45 | 160.0 | 160 kWh batch within 6-20 h | HOS-1-L-LAUN |
| water heating (insulated tank) | tank | flexible | 0–30 | 58.8 | hot-water reserve never below the clinical minimum | HOS-1-L-HW |

### WTR-1 — Municipal water works pumping to a service reservoir

| Component | Type | Flexible / protected | kW range | Unmanaged kWh/day | Service | Load entity |
|---|---|---|---|---|---|---|
| station auxiliaries | fixed | fixed | —–8 | 192.0 | base | WTR-1-L-AUX |
| pumps -> service reservoir | tank | flexible | 0–150 | 712.5 | reservoir never below 30 % (fire and service reserve); level restored  | WTR-1-L-PUMP |

PV: 729.9 kWh/day, peak 96.3 kW.

### DEP-1 — Municipal fleet depot: e-buses and e-vans

| Component | Type | Flexible / protected | kW range | Unmanaged kWh/day | Service | Load entity |
|---|---|---|---|---|---|---|
| depot auxiliaries | fixed | fixed | —–10 | 240.0 | base | DEP-1-L-AUX |
| e-bus 01 | ev | flexible | 0–60 | 161.6 | 149 kWh by 06:08 | DEP-1-L-CHG |
| e-bus 02 | ev | flexible | 0–60 | 175.7 | 162 kWh by 05:51 | DEP-1-L-CHG |
| e-bus 03 | ev | flexible | 0–60 | 169.7 | 156 kWh by 05:40 | DEP-1-L-CHG |
| e-bus 04 | ev | flexible | 0–60 | 181.3 | 167 kWh by 06:28 | DEP-1-L-CHG |
| e-bus 05 | ev | flexible | 0–60 | 163.7 | 151 kWh by 06:15 | DEP-1-L-CHG |
| e-bus 06 | ev | flexible | 0–60 | 156.0 | 144 kWh by 05:56 | DEP-1-L-CHG |
| e-van 07 | ev | flexible | 0–7 | 33.1 | 30 kWh by 08:13 | DEP-1-L-CHG |
| e-van 08 | ev | flexible | 0–7 | 24.1 | 22 kWh by 08:39 | DEP-1-L-CHG |
| e-van 09 | ev | flexible | 0–7 | 27.3 | 25 kWh by 08:21 | DEP-1-L-CHG |
| e-van 10 | ev | flexible | 0–7 | 29.1 | 27 kWh by 08:26 | DEP-1-L-CHG |
| e-van 11 | ev | flexible | 0–7 | 37.8 | 35 kWh by 08:52 | DEP-1-L-CHG |
| e-van 12 | ev | flexible | 0–7 | 40.4 | 37 kWh by 08:20 | DEP-1-L-CHG |
| e-van 13 | ev | flexible | 0–7 | 39.6 | 36 kWh by 08:25 | DEP-1-L-CHG |
| e-van 14 | ev | flexible | 0–7 | 29.4 | 27 kWh by 08:41 | DEP-1-L-CHG |
| e-van 15 | ev | flexible | 0–7 | 27.9 | 26 kWh by 08:42 | DEP-1-L-CHG |
| e-van 16 | ev | flexible | 0–7 | 27.2 | 25 kWh by 08:34 | DEP-1-L-CHG |

Vehicles present at the depot during 09:00–17:00: **0** of 16 (e-buses arrive 21:30–23:00 and leave 05:30–06:30; e-vans arrive 18:30–20:30 and leave 08:00–09:00).

### BESS-1 — Shared battery at primary feeder 1

| Component | Type | Flexible / protected | kW range | Unmanaged kWh/day | Service | Load entity |
|---|---|---|---|---|---|---|
| battery | battery | flexible | 0–250 | 0.0 | state of charge 10-90 %; returned to 50 % by end of day | BESS-1 |
