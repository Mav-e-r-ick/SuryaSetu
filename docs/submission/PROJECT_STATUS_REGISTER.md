# SuryaSetu — authoritative project status register

**Reference state:** branch `feature/suryasetu-product-experience`, HEAD `394f44d`, verified 8 December 2026. This register
supersedes earlier status statements where they differ. Release-preparation changes made after `394f44d` are not yet
committed; they are listed in `RELEASE_NOTES.md`.

**Overall classification:** historical-data-driven representative distribution-network simulation. The network is a
synthetic, representative system. It is not a real Indian city and not an actual DISCOM network. The 84 CEEW meter
profiles are not shown to be connected to any one physical transformer.

## Classification key

| Label | Meaning |
|---|---|
| IMPLEMENTED AND TESTED | The code exists, runs in the product and has automated tests that pass. |
| IMPLEMENTED — MODELLED | The code exists and is tested, but its outputs are model results built on assumed parameters. |
| HISTORICAL REPLAY | Recorded historical data are replayed. Interventions applied to them are simulated. |
| SYNTHETIC / ASSUMED | The input itself is constructed or assumed. |
| PARTIALLY IMPLEMENTED | Some of the capability exists. The gap is stated. |
| NOT AVAILABLE | The data needed do not exist in the project. |
| NOT COMPUTED | The data could exist, but the calculation has not been done and no figure is reported. |
| FUTURE DEPLOYMENT REQUIREMENT | Needed for real-world operation. Outside the prototype. |

## Register

| # | Capability | Status | Evidence in the repository | What is not claimed |
|---|---|---|---|---|
| 1 | Transformer and city representation | **SYNTHETIC / ASSUMED**, implemented and tested | `cities/reference_city.json`; one primary substation transformer SS-1, three primary feeders, the residential feeder FDR-01, nine further transformers and an HT connection: 15 rated assets; `tests/test_stage11e_topology.py`, `test_stage11e_city.py` | No real network topology, impedance, voltage, protection or power flow. Limits are kVA × an assumed power factor. |
| 2 | Historical smart-meter data | **HISTORICAL REPLAY** | 84 CEEW household meters, Mathura (38) and Bareilly (46), 2020, 15-minute; `suryasetu/realdt.py`; Stage 14 audit `docs/STAGE14_TRANSFORMER_EVIDENCE.md` | The meters are not shown to share a transformer. The dataset is CC0 1.0 (verified 14 Dec 2026); single-household views are withheld in public-safe mode as a privacy courtesy. 24.9 % of rows are outage-flagged zeros and 28.6 % of meter-days are dead. |
| 3 | Appliance models | **IMPLEMENTED — MODELLED** | Engine 2 device models for household AC (1 K comfort band), water pump (tank buffer), EV (same energy within its window); facility stores; `suryasetu/feeder.py` | No appliance-level measurement. Appliance ownership, ratings and timing are assumed. Geysers are NOT MODELLED in the full-site network. |
| 4 | Customer application | **IMPLEMENTED AND TESTED** (simulated customer) | Customer & plan → Customer app; `/api/household`; `tests/test_stage13.py` (desktop 1,360 px and mobile 390 px browser journeys) | It is a modelled household (DT-02, home 48), not a real customer. There is no mobile app, notification channel or field user. |
| 5 | Customer acceptance and refusal | **IMPLEMENTED AND TESTED** | `customer_decisions` (accept, decline, no response, another permitted window) applied by `engine.apply_decisions` and re-optimised | Decisions are entered in the demonstration. No observed customer behaviour. |
| 6 | Demand flexibility optimisation | **IMPLEMENTED AND TESTED** | Stage 11E joint LP (`stage11e/cityopt.py`) and the Stage 13 feasibility-first subclass (`stage13/feasible.py`) | Planning model with perfect foresight within the day. No receding-horizon re-planning in the full-site network. |
| 7 | Network feasibility | **IMPLEMENTED AND TESTED** (active-power proxy) | 10-check plan status, 15 assets × 96 intervals, tolerance 0.001 kW; `stage13/plan.py` | No AC power flow, voltage, losses or protection. Restoration is checked only for the recorded TIE-12 transfers. |
| 8 | Renewable energy utilisation | **IMPLEMENTED — MODELLED** | Rooftop PV from NASA POWER irradiance (1,928 kWh/day); absorption ledger (`remarket/ledger.py`) | Avoided curtailment is NOT COMPUTED. The national curtailment figure is context only and is never inserted into the city model. |
| 9 | DAM procurement | **IMPLEMENTED — MODELLED** | Market position from IEX DAM prices of 20 June 2025 | Prices are real but not contemporaneous with the 2020 load. No bids or clearing. |
| 10 | G-DAM procurement | **IMPLEMENTED — MODELLED** | Green-target gap placed in 09:00–17:00 | The G-DAM category split is ASSUMED. G-DAM purchases are accounting, not additional generation. |
| 11 | RTM adjustments | **IMPLEMENTED — MODELLED** | Real-time deviation in the 11 non-delivery scenarios | RTM volume at the historical price is ASSUMED available. Deviation-settlement cost is NOT COMPUTED. |
| 12 | BESS | **IMPLEMENTED — MODELLED** | BESS-1, 600 kWh / 250 kW, at PF-1; power and state-of-charge limits; throughput wear | Size and position are ASSUMED. Sizing, NPV and market revenue are NOT COMPUTED. BESS-1 cannot relieve FDR-01 in this topology. |
| 13 | Customer incentives | **IMPLEMENTED — MODELLED** | Reward = verified evening kWh × ₹2/kWh (assumed) × pro-rata budget factor; `remarket/adoption.py` | No payment system. Flex Credits are bill-credit points, not carbon credits or RECs. |
| 14 | Non-delivery scenarios | **IMPLEMENTED AND TESTED** | 11 scenarios with network re-checks (R100…R0, decline, accept-but-fail, later, twice, unavailable, meter failure) | Scenario shares are explicit assumptions, not probabilities. |
| 15 | Economic calculations | **IMPLEMENTED — MODELLED** | Gross procurement-cost reduction, market-position benefit, battery wear, programme cost, rewards, society and DISCOM upper bounds | Trading profit, NPV, IRR and annual payback are NOT COMPUTED. Facility programme costs are NOT COMPUTED. One reference day. |
| 16 | Carbon estimation | **IMPLEMENTED — MODELLED** (two methods) | CEA average factor 0.710 tCO₂/MWh; Grid-India 15-minute generation-mix intensity with assumed per-source factors | Marginal emissions are NOT COMPUTED. Measured emissions are NOT AVAILABLE. Avoided curtailment is NOT COMPUTED. |
| 17 | Digital-twin evidence | **PARTIALLY IMPLEMENTED** — class 3, "historical-data-driven representative transformer simulation" | Stage 14 audit and reconstruction (uncommitted work in the working tree); CEEW data category C, DT #4417 category D | No physical transformer identification, no verified household-to-transformer mapping, no transformer-side measurement, no live connection. |
| 18 | Hardware and physical integration | **PARTIALLY IMPLEMENTED** (code only); **FUTURE DEPLOYMENT REQUIREMENT** for field use | ESP32 relay firmware host-compiled against stubs (`firmware/relay_esp32/`); OCPP 1.6J profiles and OpenADR 2.0b messages generated (`suryasetu/ocpp.py`, `tools/openadr_live.py`) | No flashed device, bench test, mains wiring, DLMS meter, utility head-end or live relay. |

## Two datasets that must never be merged

| | DT #4417 recorded replay (Operations area) | Full-site planning network (all other areas) |
|---|---|---|
| Homes | 251 (84 CEEW meters and 167 repeats) | 408 (84 CEEW profiles repeated; 234 eligible) |
| Load day | 19 June 2020 | 20 June 2020 |
| Prices | IEX DAM, 19 June 2025 | IEX DAM / G-DAM / RTM, 20 June 2025 |
| Customer | "Meena" of DT #4417: one recorded CEEW meter, withheld in public-safe mode | "Meena — modelled household", DT-02 home 48: modelled appliances only |
| Nature | Recorded prototype run | Live backend optimisation per configuration |

## Stage history (verified against `git log`)

| Stage | State | Commit(s) |
|---|---|---|
| 11B reliability, 11C customer choice, 11D economics, 11E complete-city optimisation | Committed on their own branches and merged into the product line | 11E reviewed `b0ef67c`, conditions `998d83f` |
| Full-site demonstrator and product website | Committed | `34ed5fc` … `b92bcac` |
| Stage 12 renewable and market layer | Committed | `0510fb3`, `8f3b37f` |
| Stage 13 customer feasibility | Committed (not pushed) | `3c0a0d4`, `394f44d` |
| Stage 14 historical transformer evidence | **Uncommitted** in the working tree; suite passed (614) at the time | — |
| Stage 14B appliance data acquisition | **Paused** at metadata stage; no data downloaded; one public survey extract in `research/stage14b/` | — |
| Submission readiness (this task) | **Uncommitted**; awaiting review | — |
