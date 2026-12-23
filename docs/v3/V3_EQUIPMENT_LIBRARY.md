# Equipment and process flexibility library (V3)

54 entries; source: `suryasetu/v3/library.py` (also served at `/api/v3/library`). Values are engineering ranges for typical Indian installations unless a source is cited: design-stage parameters, not plant measurements.

## Flexibility classes

- **SHIFTABLE**: energy can move in time; total energy unchanged (batch, timer, charging)
- **CURTAILABLE**: power can be reduced for a short period and not recovered (lighting dimming, non-essential loads)
- **MODULATING**: power can be trimmed continuously within limits for minutes to an hour (VFD fans, pumps)
- **THERMAL**: a temperature band stores energy in a building, room or product (pre-cooling, set-point bands)
- **STORAGE**: an explicit store decouples consumption from use (battery, ice bank, hot-water tank, chilled-water tank)
- **PRODUCTION_BUFFER**: an intermediate-product store (silo, tank, stockyard) lets a process step run at other times
- **NON_FLEXIBLE**: critical for safety, health, product quality or continuous production: never scheduled

## Residential

| Entry | Sector | Class | Rated kW | Flexible window | Limits | Control | Confidence | Why |
|---|---|---|---|---|---|---|---|---|
| Room air conditioner (split, 1.5 TR) | household | THERMAL | 1.2–1.8 | pre-cool 15:00-18:00 within comfort band | comfort band typically 23-27 °C; compressor minimum off ~3 min | Wi-Fi AC API, IR blaster, smart plug (on/off only) | medium | A room's thermal mass stores a few kWh of 'coolth'; pre-cooling in solar hours trims the evening peak but costs extra energy (losses through the envelope). |
| Electric water heater (storage, 15-25 l) | household | STORAGE | 1.5–3.0 | any time after the previous use; ready by 07:00 | tank standing loss ~0.1-0.2 kWh/day | smart relay / smart plug with timer | medium | Insulated tank: heating can move to solar hours the previous day, losing a little heat overnight. |
| Overhead-tank water pump (0.5-1 hp) | household | SHIFTABLE | 0.4–0.75 | any time water supply pressure allows (often 10:00-16:00) | municipal supply hours limit pumping | smart relay with dry-run protection | medium | The overhead tank is a store: pumping time is free within supply hours. |
| Refrigerator / freezer (critical) | household | NON_FLEXIBLE | 0.08–0.2 | none | food-safety temperature | not controlled | high | Food safety: never switched by SuryaSetu. |
| Washing machine | household | SHIFTABLE | 0.4–2.0 | 08:00-21:00 | cycle not interruptible | delay-start or smart plug | medium | Whole cycle moves; never interrupted. |
| Dishwasher | household | SHIFTABLE | 1.0–2.0 | 21:00-07:00 or solar hours | not interruptible | delay-start | low | Rare in Indian homes; included for completeness. |
| Electric / induction cooking (critical) | household | NON_FLEXIBLE | 1.2–2.0 | none | - | not controlled | high | Meal times are not shifted. |
| EV charger (2-wheeler 0.5-1 kW; car 3.3-7.4 kW AC) | household | SHIFTABLE | 0.5–7.4 | plug-in to departure (or solar hours if parked) | charger and battery limits | OCPP 1.6/2.0.1 charge profile; vehicle API | medium | Charging energy is fixed, its timing is flexible inside the plugged-in window. |
| Home battery (5-10 kWh) | household | STORAGE | 2.5–5.0 | 24 h | SoC 10-95 %; round-trip ~90 % | hybrid inverter API | medium | Explicit store; wear cost per kWh discharged is charged in the optimiser. |
| Rooftop PV + inverter (1-10 kWp) | household | CURTAILABLE | 1.0–10.0 | export limit only | inverter export limit | inverter API | high | Generation, not load: SuryaSetu shifts demand to use it; it never curtails PV to create savings. |
| Fans and lighting | household | NON_FLEXIBLE | 0.1–0.6 | none | - | not controlled | medium | Small and comfort-critical: left alone. |

## Commercial

| Entry | Sector | Class | Rated kW | Flexible window | Limits | Control | Confidence | Why |
|---|---|---|---|---|---|---|---|---|
| Water-cooled chiller plant (incl. CHW and condenser pumps) | building | THERMAL | 150–1,500 | pre-cool 1-3 h before the peak window; widen set-point band by 1 °C | chiller min load ~20-30 %; min run/stop times; condenser approach | BMS (BACnet/Modbus) set-point and sequencing | medium | HVAC is typically the largest end use in air-conditioned Indian commercial buildings; the building fabric and chilled-water loop store cooling for 1-3 hours. |
| VRF / packaged DX units | building | THERMAL | 20–300 | pre-cool and set-point band | per-zone limits | VRF central controller API | medium | Same physics as the chiller case at zone level. |
| Chilled-water / ice thermal storage | building | STORAGE | 100–800 | charge any time outside occupancy | tank capacity and charge rate | BMS | medium | Only where installed; many buildings have none. |
| Air-handling units and ventilation fans (VFD) | building | MODULATING | 10–200 | speed trim 10-20 % for up to 30 min | IAQ / CO2 limits | BMS | low | Kept fixed in schedules; shown as a short curtailment resource for events only. |
| Lighting | building | CURTAILABLE | 10–400 | dimming 10-20 % in daylit zones during events | - | DALI / BMS | low | Event-only curtailment; not used for daily schedule savings. |
| Domestic water transfer pumps | building | SHIFTABLE | 5–30 | any time; tank holds 1 day | tank capacity | BMS / relay | medium | Overhead/underground tanks are stores. |
| Lifts, escalators, fire and life-safety systems (critical) | building | NON_FLEXIBLE | 10–150 | none | - | not controlled | high | Safety-critical: never controlled. |
| ICU, OT, imaging, medical gas, critical HVAC (critical) | hospital | NON_FLEXIBLE | 100–1,000 | none | - | not controlled | high | Patient safety: never controlled. |
| Laundry (washer-extractors, dryers) | hotel/hospital | SHIFTABLE | 20–120 | solar hours / off-peak within the day | staff shift; batch not interruptible | scheduling with the housekeeping team | medium | Batches move within the staffed shift. |
| Heat-pump hot water with storage | hotel/hospital | STORAGE | 10–80 | solar hours; tank holds the evening demand | tank size | BMS | medium | Tank decouples heating from use. |
| EV charging (staff, fleet, visitors) | building | SHIFTABLE | 7.4–60 | parking window | charger limits | OCPP CSMS | medium | Day-time workplace charging is a good match for rooftop PV. |
| Data-centre IT load (critical) | data centre | NON_FLEXIBLE | 100–5,000 | none (batch workloads only with operator agreement) | - | not controlled | medium | IT load is SLA-bound; only deferrable batch jobs could move, by agreement. |
| Data-centre cooling | data centre | THERMAL | 50–2,000 | small supply-air band only | thermal margin minutes | DCIM/BMS | low | Kept fixed: margins are thin. |
| UPS systems (critical) | building | NON_FLEXIBLE | 10–500 | none | - | not used for flexibility | high | UPS batteries are reserved for ride-through, not arbitrage. |

## Industrial

| Entry | Sector | Class | Rated kW | Flexible window | Limits | Control | Confidence | Why |
|---|---|---|---|---|---|---|---|---|
| Induction furnace melting (secondary steel, 6-15 t crucibles) | steel | SHIFTABLE | 1,500–12,000 | heats can be re-sequenced around the evening peak if casting/moulds and crew allow | a heat is not interrupted once melting starts; holding wastes energy | melt-shop planner; furnace PLC interlocks stay with the plant | medium | Batch melting: the start time of each heat is a production decision, so heats can be moved but never interrupted; casting, crane and labour schedules bound the move. |
| Induction furnace holding / superheating (critical) | steel | NON_FLEXIBLE | 200–1,500 | none | freezing risk | not controlled | high | Holding protects liquid metal: never curtailed. |
| Scrap shearing / baling / material preparation | steel | PRODUCTION_BUFFER | 100–600 | any staffed hours; scrap yard buffers 1-2 days | stockyard size, crane availability | shift plan | low | Prepared scrap is a buffer for the furnace. |
| Rolling-mill auxiliaries (pumps, cooling, fans) | steel | MODULATING | 100–1,000 | limited trims | - | PLC | low | Follows the mill: kept fixed. |
| Electric arc furnace | steel | CURTAILABLE | 20,000–100,000 | interruptible tariffs only, with plant agreement | - | plant control room only | medium | Very large and interruptible by contract in some markets; not modelled at distribution level. |
| Cement (finish) grinding mill | cement | PRODUCTION_BUFFER | 1,500–8,000 | grind at night / solar hours when cement silos have room (‘grind-at-night, burn-by-day’) | silo capacity; mill start/stop limits (min run ~2-4 h) | plant DCS (operator executes) | medium | Finish grinding is decoupled from despatch by cement silos, the best-documented cement flexibility. |
| Raw-material grinding (raw mill / VRM) | cement | PRODUCTION_BUFFER | 1,500–6,000 | while the raw-meal silo has room | raw-meal silo hours | DCS | medium | Raw-meal homogenising silo buffers kiln feed for hours. |
| Kiln, cooler, ID fans (pyro-processing) (critical) | cement | NON_FLEXIBLE | 2,000–8,000 | none | - | not controlled | high | Continuous process: never scheduled. |
| Crusher and conveyors (limestone) | cement | PRODUCTION_BUFFER | 300–1,500 | any staffed hours; stockpile buffers days | stockpile size | DCS | medium | Stockpile is a large buffer. |
| Packing plant and despatch | cement | NON_FLEXIBLE | 200–800 | none | - | - | medium | Follows despatch. |
| Ammonia synthesis loop, syngas and urea compressors (critical) | fertiliser | NON_FLEXIBLE | 5,000–30,000 | none | - | not controlled | high | High-pressure continuous synthesis: never switched or rescheduled by SuryaSetu. |
| Cooling-water pumps (process) (critical) | fertiliser | NON_FLEXIBLE | 500–5,000 | none | - | not controlled | high | Process heat removal is safety-related. |
| Raw-water and DM-water treatment (with storage tanks) | fertiliser/chemicals | PRODUCTION_BUFFER | 100–800 | fill treated-water tanks in solar hours | tank capacity | DCS | medium | Treated-water storage tanks decouple treatment from use. |
| Air compressors with receivers | all | STORAGE | 50–600 | pre-charge receivers; sequence compressors | receiver volume (minutes) | compressor master controller | medium | Receivers store minutes, not hours. |
| Effluent treatment (aeration blowers, transfer pumps) | textile/paper/chemicals | PRODUCTION_BUFFER | 50–500 | transfer pumping and part of aeration shifted using the equalisation tank | equalisation tank volume; DO minimum | PLC | low | Equalisation tank gives hours of buffer; aeration has DO limits. |
| Membrane cell electrolysers | chlor-alkali | MODULATING | 10,000–100,000 | load modulation by agreement only | - | plant only | medium | Large modulating loads exist but are outside distribution-level scope. |
| Ring frames / spinning | textile | NON_FLEXIBLE | 500–5,000 | none | - | - | medium | Continuous three-shift production: kept fixed. |
| Humidification plant (spinning/weaving) | textile | THERMAL | 100–800 | small RH band only | - | plant controls | low | Quality-bound: kept fixed. |
| Batch dyeing machines (jiggers, jet dyeing) electrical drives | textile | SHIFTABLE | 50–400 | within staffed shifts | recipe duration; not interruptible | production planning | low | Batch start times can move within shifts. |
| Stenter (electrical drives and fans) | textile | NON_FLEXIBLE | 100–400 | none | - | - | low | Runs with the finishing line. |
| Mechanical / recycled pulping with pulp storage chests | paper | PRODUCTION_BUFFER | 1,000–10,000 | within pulp-chest capacity | chest capacity (hours) | DCS | medium | Pulp chests decouple pulping from the paper machine. |
| Paper machine (critical) | paper | NON_FLEXIBLE | 2,000–15,000 | none | - | - | high | Continuous. |
| Milk chilling with ice-bank (IBT) storage | dairy | STORAGE | 50–600 | build ice in solar hours; discharge at milk reception | ice-bank capacity | PLC | medium | Ice banks are purpose-built thermal stores. |
| Pasteuriser / homogeniser (critical) | dairy | NON_FLEXIBLE | 50–400 | none | - | - | high | Food safety: not scheduled. |
| Clean-in-place (CIP) cycles | dairy/food | SHIFTABLE | 20–150 | between production runs | not interruptible | PLC | low | Cycle timing moves between runs. |
| Cold room / cold store refrigeration (bulk, e.g. potato 2-4 °C) | cold storage | THERMAL | 50–1,000 | pre-cool product mass in solar hours within the safe band | 2-4 °C band (commodity specific); compressor minimum run/stop | refrigeration controller / PLC | medium | Large product thermal mass makes cold stores one of the most flexible loads; the food-safety band is a hard limit in operation. |
| Movable batch process (mixing, grinding, machining) | food/engineering | SHIFTABLE | 30–300 | within the shift | crew; batch length | production planning | low | Within-shift re-sequencing only. |
| Main production line (critical) | all | NON_FLEXIBLE | 100–5,000 | none | - | not controlled | high | Production is never sacrificed by SuryaSetu. |
| Behind-the-meter battery (C&I) | all | STORAGE | 100–2,000 | 24 h | SoC and C-rate | EMS / inverter | medium | Explicit store. |
