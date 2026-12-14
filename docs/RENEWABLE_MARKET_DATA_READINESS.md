# Renewable, market and adoption layer — data-readiness audit (Stage 12, step 1)

Date: 2026-12-06. Branch `feature/suryasetu-product-experience`, starting HEAD `b92bcac` (Studio code `93f9318`), 557 tests passing at start.

This audit was written **before** any modelling. It records what renewable, curtailment, market, contract, storage, customer and network data exist, and how each gap is treated. Nothing here is an observation the repository does not contain.

## 1. Level A — national curtailment benchmark (verified)

> Approximately 23.6 MU/day of solar curtailment on average during July–August 2026, based on the reported two-month total.

Labels shown with it everywhere: India-wide; July–August 2026; daily figure calculated from the period total; not specific to the synthetic network; not an hourly curtailment series.

| Quantity | Value | Basis |
|---|---|---|
| Solar curtailed, Jul–Aug 2026 | 1,462 MU | CREA, period total |
| Wind curtailed, Jul–Aug 2026 | 373 MU | CREA, period total |
| Combined | 1,835 MU | CREA (1,462 + 373 reconciles) |
| Solar, daily average | 23.58 MU/day | 1,462 ÷ 62 days (SuryaSetu arithmetic) |
| Wind, daily average | 6.02 MU/day | 373 ÷ 62 |
| Combined, daily average | 29.6 MU/day | 1,835 ÷ 62 |
| All-India delivered solar, Jul–Aug 2026 | 32,627 MU | Grid-India 15-min PSP archive, 5952 intervals (complete) |
| Derived: curtailed share of available solar | 4.29 % | CREA ÷ (Grid-India + CREA); two sources combined, not published by CREA |

Source: CREA, *Quarterly energy snapshot for India: Q2 2026-27*, published 12 Oct 2026, data from GRID-INDIA, CEA and NPP (checked against the web page and PDF on 6 Dec 2026). The snapshot gives no definition or measurement method for curtailment, no state split and no interval profile; its text calls the period “Q2 FY2026”. Licence: not stated (© CREA 2026); figures are cited, nothing is redistributed.

**Interval curtailment profile: NOT AVAILABLE.** The national figure is never inserted into the city simulation.

## 2. Data-readiness matrix

| Area | Item | Status | What exists | Consequence |
|---|---|---|---|---|
| Renewable | National solar / wind curtailment (period total) | REAL — OFFICIAL STATISTICS | CREA Q2 FY2026-27: 1,462 MU solar, 373 MU wind, Jul–Aug 2026 | Shown as level-A context only |
| Renewable | Interval curtailment profile (national, state, plant) | NOT AVAILABLE | — | No curtailment timing; 'avoided curtailment' cannot be evidenced |
| Renewable | All-India delivered generation by source, 15 min | REAL — MEASURED | Grid-India PSP archive, Oct 2025–Oct 2026 | Availability context; time-specific carbon intensity |
| Renewable | Contracted RE schedule of the DISCOM | NOT AVAILABLE | — | Level B uses an ASSUMED SCENARIO contracted portfolio (configurable) |
| Renewable | Local rooftop PV output | MODELLED FROM REAL INPUTS | NASA POWER irradiance x synthetic capacities | Level C absorption computed per interval |
| Market | DAM / G-DAM / RTM clearing prices, 15 min | REAL — MEASURED | IEX 2023–2025 (2025-06-20 used; curves internal) | Position costing at market prices of a replay day (non-contemporaneous) |
| Market | Exchange-wide cleared volumes (MCV), bids | REAL — MEASURED | IEX MCV, purchase / sell bids | Liquidity context only |
| Market | G-DAM category split (solar / non-solar / hydro) | NOT AVAILABLE | — | G-DAM position categorised by time of day as an ASSUMED SCENARIO |
| Market | DISCOM's own bids, clearing, settlement, fees, deviation charges | NOT AVAILABLE | — | Trading profit and realised procurement saving NOT COMPUTED |
| Market | Price ceilings (Rs 10/kWh DAM and RTM) | REAL — OFFICIAL STATISTICS | CERC order (via Power Line) | Price-stress cap |
| Supply portfolio | PPAs, must-run, take-or-pay, compensation | NOT AVAILABLE | — | Contracted energy treated as unavoidable by default; avoidability is a scenario parameter |
| Supply portfolio | Contracted cost (Rs/kWh) by source | NOT AVAILABLE | — | Contracted cost cancels between cases; never counted as a saving |
| Customer | Household appliance inventory, availability | SYNTHETIC / ASSUMED | Stage 11C synthetic city (408 homes, 480 devices) | Participation scenarios |
| Customer | Observed DR response, opt-in, opt-out, complaints | NOT AVAILABLE | — | Non-delivery shown as explicit scenarios; no response probabilities |
| Customer | Incentive levels and programme costs | REAL — INDUSTRY BENCHMARK / SYNTHETIC / ASSUMED | TPDDL BDR benchmark (Rs 5/kWh, not re-verified); device and programme costs assumed | Configurable budget rule |
| Storage | BESS capex, O&M, life, cycles | REAL — INDUSTRY BENCHMARK | IEEFA-JMK USD 115/kWh, 1.5 % O&M, 6,300 EFC, 12 y | Daily-equivalent cost bands; NPV / IRR / payback NOT COMPUTED |
| Storage | Distribution premium, augmentation | SYNTHETIC / ASSUMED | x1.3–2.2 premium, 0–20 % augmentation | Kept visible |
| Storage | BESS sizing optimisation | NOT MODELLED | Fixed 600 kWh / 250 kW | Remaining storage requirement NOT COMPUTED |
| Network | Full-site topology and ratings | SYNTHETIC / ASSUMED | Stage 11E synthetic network (not TPDDL) | Feasibility checks |
| Network | Reinforcement costs | NOT AVAILABLE | — | Capacity deferral NOT COMPUTED |

## 3. Source register

| ID | Level | Status | Publisher | Title | Period | Resolution | Limitations |
|---|---|---|---|---|---|---|---|
| SRC-CREA-Q2FY27 | A | USED (display only) | Centre for Research on Energy and Clean Air (CREA) | Quarterly energy snapshot for India: Q2 2026-27 | July-August 2026 (two months of Q2 FY2026-27; 62 days) | Two-month period total (no daily, hourly, state or plant breakdown published) | Period total only; no interval profile; curtailment definition and measurement method not described in the snapshot; page text labels the period 'Q2 FY2026' while the report is Q2 FY2026-27; national, not specific to any DISCOM, state or to the synthetic network. |
| SRC-GRIDINDIA-PSP15 | A | USED (generation context only) | Grid Controller of India (GRID-INDIA) daily PSP, archived by the Indian Energy Generation Observatory (github.com/krish-exe) | All-India 15-minute generation by source (grid_15min.parquet) | 2025-10-13 to 2026-10-12 | 15 minutes | Delivered generation only; no curtailment, schedule or availability columns; storage columns sparse |
| SRC-IEX-MCPMCV | B | USED (2025-06-20 prices and cleared volumes; internal curves) | Indian Energy Exchange (IEX), compiled by the iexinsider repository | IEX DAM, G-DAM, RTM 15-min MCP, MCV, purchase and sell bids (IEX_Market_Data.csv) | 2023-01-01 to 2025-10-01 | 15 minutes | G-DAM is not split into solar / non-solar / hydro; no area-clearing prices; exchange-wide volumes, not a DISCOM's own cleared quantity |
| SRC-NASA-POWER | C | USED (local PV shape) | NASA POWER | Hourly irradiance (Bareilly / Mathura 2020) driving synthetic rooftop PV | 2020 | hourly -> 15 min | Reanalysis, not a metered PV output; local, not grid-scale renewables |
| SRC-IEX-PRODUCTS | B | USED (market rule documentation) | IEX | Products: DAM, G-DAM, RTM | current rules | - | Process timelines partly published as images; rules can change |
| SRC-CERC-CEILING | B | USED (price-stress ceiling) | CERC order (reported by Power Line, 2026-02-08) | Price ceiling Rs 10/kWh in DAM and RTM from 4 April 2023 (HP-DAM Rs 20/kWh) | from 2023-04-04 | - | Secondary report of the order; to be re-checked against the CERC order |
| GAP-CURT-INTERVAL | A/B | NOT AVAILABLE | - | Interval (15-min / hourly) curtailment by state, plant or pooling station |  |  | Needed to say WHEN curtailment happens and whether a DISCOM could absorb it |
| GAP-RE-SCHEDULE | A/B | NOT AVAILABLE | - | Scheduled vs. available vs. actual RE generation for contracted plants |  |  | Needed to separate curtailment from forecast error |
| GAP-PPA | A/B | NOT AVAILABLE | - | DISCOM PPA / contract portfolio, must-run status, take-or-pay and compensation clauses |  |  | Needed for avoidability of contracted cost |
| GAP-CLEARED | A/B | NOT AVAILABLE | - | The DISCOM's own DAM / G-DAM / RTM bids, cleared volumes, settlement and fees |  |  | Needed for any realised procurement or trading result |

## 4. Market rules used

| Market | Rule | Source |
|---|---|---|
| DAM | Bidding 10:00–12:00 on day T for delivery on T+1; 96 fifteen-minute blocks; NLDC corridor availability by 14:00 | https://www.iexindia.com/products/ |
| G-DAM | Part of the Integrated Day-Ahead Market; separate categories for solar, non-solar and hydro sellers; uncleared G-DAM bids may be carried forward to DAM (Order Carry Forward) | https://www.iexindia.com/products/green-day-ahead-market |
| RTM | 48 bidding sessions per day; bids can be revised until gate closure; delivery on T and T+1; 15-minute blocks | https://www.iexindia.com/products/ |
| All | Price ceiling Rs 10/kWh in DAM and RTM (from 4 April 2023); HP-DAM Rs 20/kWh | https://powerline.net.in/2026/02/08/electricity-price-volatility-strategies-to-stabilise-prices-in-indias-spot-electricity-market/ |

## 5. What this means for the build

- **Renewable absorption** can be computed per interval for level C (local rooftop PV, modelled) and for level B only under an ASSUMED SCENARIO contracted portfolio. *Avoided curtailment* is NOT COMPUTED as evidence: no interval curtailment or contracted-RE schedule exists.
- **DAM / G-DAM / RTM**: positions can be planned and costed at real 2025-06-20 IEX prices (non-contemporaneous replay). The DISCOM's own cleared quantities, settlement, fees and deviation charges are NOT AVAILABLE, so trading profit stays NOT COMPUTED and the result is called *modelled procurement and market-position benefit*.
- **Contracts**: no PPA data. Contracted energy is treated as must-take and its cost as unavoidable unless the user sets an avoidability scenario.
- **BESS**: benchmark cost data exist (IEEFA-JMK, DERC), so daily-equivalent cost bands can be shown; no sizing optimisation, so remaining storage requirement and NPV / IRR / payback are NOT COMPUTED.
- **Customers**: no observed response data. Non-delivery is shown through explicit scenarios (100 / 75 / 50 / 25 / 0 % and behavioural cases), never as probabilities. Incentive amounts are configurable ASSUMED SCENARIO parameters.
