# SuryaSetu website — every tab, every chart, every number

**Purpose:** to explain each page of the website to a mentor or judge. For each page this guide gives:
- what the page shows and why it exists;
- what each chart and number means and how it is calculated;
- what to say;
- what you may be asked.

**Run used everywhere:** `2bdbb2a7df23e367`. This is the demonstration run in the "Stage 13 feasible plan" configuration
with 88 % of eligible households enrolled, after the modelled customer Meena accepted the pump recommendation. Every
number below was read from the website for this run on 16 December 2026. If you run another scenario, the numbers change
but the meaning does not.

---

## Part 1 — Ideas you need before any page

### 1.1 Two datasets that are never mixed

| | DT #4417 recorded replay | Full-site planning network |
|---|---|---|
| Where | **Operations** area with the site selector on "Original transformer replay — DT #4417" | Every other area (and Operations when the selector says "Full-site") |
| What | One 250 kVA transformer with 251 modelled homes, built from 84 real CEEW meters (167 are repeats) | A representative synthetic city: substation, feeders, 408 homes, 5 facilities, a battery |
| Day | Load 19 June 2020; prices 19 June 2025 | Load 20 June 2020; prices 20 June 2025 |
| How it was made | Recorded run from the October 2026 prototype (re-planned every 15 minutes). The website **replays** it and cannot change it | Each configuration is **optimised live** by the backend when you press Run |

**Why two:** DT #4417 is the original prototype on real meters. The full-site network is the newer, bigger model that can
show facilities, a battery, markets and customer decisions.

### 1.2 Units

| Term | Meaning | Example |
|---|---|---|
| **kW** (power) | How much electricity flows at one moment | The feeder carries 265 kW at 22:00 |
| **kWh** (energy) | Power × time | 1 kW for 1 hour = 1 kWh |
| **15-minute block** | The day is split into 96 blocks of 15 minutes. Every calculation uses them | Energy in a block = kW × 0.25 h |
| **Hourly mean** | The average of four 15-minute blocks, used in some charts | Prices are shown only as hourly means |
| **₹/day** | Money for one reference day | ₹4,073/day |
| **MU** | Million units = million kWh (GWh) | 1,462 MU of solar curtailed |

### 1.3 Network words

| Term | Meaning |
|---|---|
| **Limit** | The most power an asset may carry: rating in kVA × an assumed power factor. Example: FDR-01 is 265.2 kW |
| **Loading %** | Flow ÷ limit × 100 |
| **Overload energy (kWh)** | Energy above the limit, summed over all blocks: Σ max(0, flow − limit) × 0.25 h. It is the main "is the network safe" number |
| **At limit** | Loading exactly 100 %: the plan uses all the room but does not exceed it (a "binding" constraint) |
| **Headroom** | Limit − peak flow: how much room is left |
| **Evening peak** | Highest 15-minute flow between 18:00 and 23:00 |
| **Whole-day peak** | Highest flow in any block of the day |
| **Daytime (rebound) peak** | Highest flow between 09:00 and 17:00. Moving load to the day can raise it |

### 1.4 Energy words: shifted is not saved

| Term | Meaning (demo run value) |
|---|---|
| **Energy shifted** | Energy moved in time: the smaller of "total decreases" and "total increases" over the day. **1,610 kWh** |
| **Evening energy removed** | Reduction in 18:00–23:00. **808 kWh** |
| **Daytime energy added** | Increase in 09:00–17:00. **977 kWh** |
| **Net energy change** | Optimised day total − unmanaged day total. **+1.7 kWh**: a small increase from storage losses |

Removed and added are not the same number because energy also moves to and from other hours (night and early morning).

### 1.5 Market words

| Term | Meaning |
|---|---|
| **IEX** | Indian Energy Exchange, where DISCOMs buy power |
| **DAM** | Day-Ahead Market: power for tomorrow, bought today, price per 15-minute block |
| **G-DAM** | Green Day-Ahead Market: renewable-only power |
| **RTM** | Real-Time Market: bought close to delivery, to cover surprises |
| **Procurement cost** | Grid import (kWh) × market price (₹/kWh), summed over the 96 blocks |
| **Non-contemporaneous** | Prices from 2025 are matched with load from 2020 on the same calendar date. Both are real, but they did not happen together |

### 1.6 Evidence labels (coloured badges on every page)

| Badge | Meaning |
|---|---|
| REAL — MEASURED | Real data: meter readings, IEX prices, Grid-India data, NASA weather |
| REAL — OFFICIAL STATISTICS | Published by government or system operator (CEA, CREA, Grid-India reports) |
| REAL — INDUSTRY BENCHMARK | Taken from an industry example (for example a TPDDL programme rate), not re-checked |
| MODELLED FROM REAL INPUTS | Calculated by our model using real data |
| SYNTHETIC / ASSUMED | Made up for the model (network, ratings, facilities) |
| ASSUMED SCENARIO | A choice you set (participation %, delivery share) |
| NOT MODELLED / NOT COMPUTED / NOT AVAILABLE | Not done, and no number is shown |

### 1.7 The run ID

A run ID (for example `2bdbb2a7df23e367`) is a fingerprint of the full configuration. The same settings always give the
same ID and the same answer. Every page reads the **active run**, which appears in the grey line at the top of each page.
That is how you prove all pages show the same scenario.

### 1.8 How the optimiser works, in five sentences

1. It plans all 96 blocks of the day at once for every flexible device and facility.
2. It is a **linear programme** (a standard mathematical optimisation), solved with the HiGHS solver.
3. In **feasibility-first mode** it works in strict order:
   1. remove network overload;
   2. keep every customer and facility service (comfort, water, EV charge, production);
   3. use as little extra energy as possible (at most 1 kWh above the minimum);
   4. only then make it cheapest.
4. It assumes the day is known in advance (perfect foresight); it does not re-plan during the day.
5. A plan counts as **FEASIBLE** only if all ten hard checks pass afterwards.

---

## Part 2 — Operations area

The Operations area has five pages. The **site selector** (top right) switches them between the DT #4417 replay and the
full-site network.

### 2.1 Operations → Overview (DT #4417 selected)

**What it is:** the landing page of the original prototype: one transformer, one day.

**Top banner:** the project goal and the main question: "before adding another battery or reinforcing the network, how
much of the local evening peak can be managed through coordinated demand flexibility?"

**Fact tiles:**

| Tile | Value | Meaning |
|---|---|---|
| Transformer | DT #4417, 250 kVA, 200 kW limit | 250 kVA × assumed power factor 0.8 = 200 kW |
| Homes | 251 (84 real meters, 167 repeats) | Homes are built from 84 real profiles, so many are copies |
| Devices | 108 AC, 114 pumps, 38 EVs, 38 rooftop-PV homes | Modelled devices |
| Unmanaged evening peak | 185 kW (92 % at 23:15) | Highest evening load without SuryaSetu |
| Forecast peak risk | 85 % (P10–P90: 79–90 %) | Day-ahead forecast of the peak loading, with an uncertainty band |
| Weather | 43.0 °C max | NASA POWER, 19 June 2020 |
| Market context | IEX DAM 19 June 2025 | Prices shown as hourly means only |

**Main chart: "24-hour load at DT #4417"** (x = time of day in 15-minute steps, y = kW)

| Line | Meaning |
|---|---|
| Baseline (meters as recorded) | Sum of the household meters as recorded (32–188 kW) |
| SuryaSetu, re-planned every 15 min | Load with the prototype's plan (33–179 kW) |
| Forecast P10–P90 band and P90 line | Day-ahead forecast range, trained on DT #4417's own history from 24 April to 18 June 2020 |
| Limit 200 kW | Red dashed line |
| Shaded areas | 09:00–17:00 solar hours; 17:00–24:00 evening window used by the prototype |

**Results tiles:**

| Tile | Value | How calculated |
|---|---|---|
| Evening peak | 185 → 169 kW (−15 kW) | Highest load 17:00–24:00, before and after |
| Whole-day peak | 188 → 179 kW (−9 kW) | Highest load at any time |
| Daytime peak (rebound) | 135 → 135 kW | Highest load 09:00–17:00: no new peak here |
| Removed from the evening | 61 kWh | Energy taken out of 17:00–24:00 |
| Added in the daytime | 63 kWh | Energy put into 09:00–17:00 |
| Net daily energy change | **+19.3 kWh** | Energy rises because of AC pre-cooling losses and the battery: **shifted, not saved** |
| Peak loading | 94.1 → 89.5 % | Peak ÷ 200 kW |
| Hot-spot max (modelled) | 98.9 → 93.0 °C; loss of life 5.68 → 3.86 h | IEC 60076-7 transformer thermal equations, using real ambient temperature. 98 °C is the reference temperature at which ageing is "normal" |
| Procurement cost | ₹7,556 → ₹7,420 (−₹136/day) | Load × IEX DAM price for each block |

**"How the plan is built here":** eight steps:
1. read data;
2. forecast;
3. find flexibility;
4. respect rules;
5. re-plan every 15 minutes;
6. send messages;
7. measure against the baseline;
8. calculate value.

**Trust panel:** explains every evidence badge. It also notes that this run was generated before a later data correction
(≈2 % of meter-days), and that the transformer load is the **sum of meters, not a measured transformer meter**.

**What to say:** "This is the original prototype on real meters. It cuts the evening peak by 15 kW and the transformer
runs about 6 °C cooler, but total energy rises by 19 kWh, so we call it shifting, not saving."

### 2.2 Operations → Transformer (DT #4417)

- **Chart 1:** the same 24-hour load chart. **Drag the slider** to any 15-minute block. Example at 19:30:
  unmanaged 128.0 kW (64 %), plan 121.6 kW, change −6.5 kW, forecast 114–129 kW, hot-spot 78.5 → 77.6 °C, ambient
  37.7 °C, price ₹3.39/kWh.
- **Operating boundary:** rating 250 kVA; limit used 200 kW.
- **Table "Measure / Unmanaged / Plan":**
  - evening peak 185 → 169 kW;
  - whole-day maximum 188 → 179 kW;
  - daytime peak 135 → 135 kW;
  - peak loading 94.1 → 89.5 %;
  - overload energy 0 → 0 kWh (this transformer never overloads on this day);
  - blocks ≥ 80 % / ≥ 90 %: 19/6 → 14/0;
  - blocks ≥ 100 %: 0.
- **"Four different things — never interchangeable":** evening peak reduction (−15 kW), whole-day peak change (−9 kW),
  energy shifted (61 kWh) and net energy change (+19.3 kWh). They measure different things and must not be mixed up.
- **Chart 2, "Thermal response" (°C):**
  - hot-spot baseline (58–99 °C) and hot-spot plan (60–93 °C);
  - top-oil temperature;
  - ambient temperature from NASA (30–43 °C);
  - the 98 °C reference line.

  These temperatures are **modelled**, not measured.
- **Forecast risk:** P50 peak 85.4 % at 00:00; P10–P90 79.1–90.0 %; coverage 77 %; WAPE (error) 5.6 %; trained on 56
  days. One day is not a forecast validation.

### 2.3 Operations → Customer (DT #4417)

In public-safe mode this page says **"Household view withheld"**. The recorded Meena's data come from one real meter. The
dataset is public (CC0), but we still do not show one family's series, as a privacy courtesy. The page lists the
rules her devices would follow:
- the AC is never switched on by SuryaSetu;
- the AC is never more than 1 °C warmer than she set it;
- the AC never runs above its rating;
- the pump or geyser runs earlier, never later.

### 2.4 Operations → DISCOM (DT #4417)

- **Chart: "Flexibility offered vs dispatched"** (kW):
  - flexibility offered (upper bound, 5–59 kW);
  - AC change (−8 to +5 kW);
  - pump change (−4 to +12 kW);
  - EV change (−25 to +25 kW).

  This shows which device type moved load: **EVs move the most**.
- **Load-growth table:** what happens if load grows. At +10 %: baseline 103 % (2 relief events), SuryaSetu 99 %, local
  rules only 98 %. At +20 % and +30 %, overload returns even with SuryaSetu (107 % and 116 %). **Flexibility buys time; it
  does not replace reinforcement for large growth.**
- **Fleet table:** 40 transformers, of which 39 are synthetic examples (for example DT #4498-20 at 111 % forecast →
  119 % with the plan, "overload risk"). Only DT #4417 is built from real inputs. It shows how a DISCOM would see many
  transformers.

### 2.5 Operations → Field team (DT #4417)

Four **demonstration work orders** generated by rules:
- WO-001, pre-peak check;
- WO-002, meter communication gap;
- WO-003, pump relay offline;
- WO-004, customer override.

Two come from simulated events, and the locations ("pole 17") are placeholders. **None was issued to a real crew.** It
shows how field staff would receive tasks.

### 2.6 Operations pages with the full-site network selected

- **Overview:**
  - tiles: SS-1 2,500 kVA (2,250 kW limit); 408 homes (234 eligible); 5 facilities; BESS-1 250 kW; unmanaged evening
    peak 1,776 kW; unmanaged overload 93.3 kWh at FDR-01;
  - chart: SS-1 load, unmanaged vs optimised, with the 2,250 kW limit.
- **Transformer:** choose any of the 15 assets from the list. For SS-1: evening 1,776 → 1,629 kW; whole-day
  1,776 → 1,673 kW; daytime 1,621 → **1,664 kW** (a new daytime peak); loading 79.0 → 74.4 %. Thermal model: NOT
  MODELLED here.
- **Customer:** there is no single person here, only distributions. Of 234 eligible homes, 151 are better off, 13 worse
  off and 70 unchanged under the assumed ToD tariff. Under a flat slab tariff: 0 better off, 105 worse off.
- **DISCOM:**
  - chart of kW change by segment (residential, hospital, industry, commercial, water, EV depot, BESS);
  - asset table: FDR-01 119 → 100.0 %, 23 blocks at 100 %, overload 93.3 → 0;
  - segment table: residential 206/234 homes enrolled, 240 kWh shifted, ₹545.
- **Field team:**
  - FDR-01 has zero margin (rule R2): "verify the rating and protection settings";
  - IND-1-HT is at 96.2 % for more than an hour (rule R3).

  These are suggestions, not work orders.

---
## Part 3 — Simulation Studio

### 3.1 City & Grid Explorer

**What it is:** a schematic map of the synthetic city. The orange banner says it plainly: positions are a layout, not
geography, and this is not a DISCOM network.

**Map elements:**

| Element | Meaning |
|---|---|
| GRID-33 → SS-1 | Supply from the grid into the primary substation transformer SS-1 (2,250 kW limit) |
| PF-1, PF-2, PF-3 | Primary feeders (990, 990, 1,080 kW) |
| FDR-01 | The residential feeder (265.2 kW) supplying DT-01, DT-02 and DT-03: **the bottleneck** |
| DT-01 / DT-02 / DT-03 | Residential transformers with 200 / 128 / 80 homes |
| DT-H1 hospital, DT-T1 EV depot, DT-C1 commercial, DT-W1 water pumping, IND-1-HT and IND-1-TX1 industry, BESS-1-TX battery | Facility and resource connections |
| Percentage on each asset | Its peak loading in the active run. Example: SS-1 74 %, FDR-01 100 %, DT-02 88 % |
| Colours | Green under 90 %, yellow 90–100 %, orange-red at the limit (100 %, no overload), red above 100 % |
| Dashed line | The normally open tie TIE-12, for hospital restoration |

**Buttons:**
- **City map / Single-line network:** two drawings of the same network;
- **Unmanaged / Optimised / Change:** colour by the before, after or difference;
- **＋ / － / Reset:** zoom.

**Right panel (click an asset, for example DT-01):**
- path GRID-33 › SS-1 › SS-1-BUS › PF-1 › FDR-01 › BR-01 › DT-01;
- rating 250 kVA, 11/0.433 kV; supplies 200 homes;
- unmanaged peak 145 kW (72.5 %) → optimised 134 kW (67.2 %); headroom 66 kW; overload 0;
- flexible resources: 115 eligible homes, 87 ACs, 89 pumps, 30 EVs, rooftop PV 320 kWh/day;
- a small 24-hour chart of this asset: unmanaged, optimised and limit.

**Footnote:** voltage, reactive power, losses, phase balance, protection and fault current are **not calculated**.

**What to say:** "All 408 homes hang on one feeder, FDR-01. That is where the problem is. The transformers below it are
fine on their own; the feeder above them is not."

### 3.2 Price & Load Explorer ("The economics of moving electricity to the right hour")

**Chart A — Market price over 24 hours** (bars, ₹/kWh, hourly mean of IEX DAM, 20 June 2025):

| Value | Number |
|---|---|
| Cheapest hour | 12:00 at ₹0.53/kWh |
| Most expensive hour | 22:00 at ₹6.50/kWh |
| Daytime average (09–17) | ₹1.16/kWh |
| Evening average (18–23) | ₹4.41/kWh |
| Spread | ₹3.25/kWh |

*Why:* this gap is the whole economic reason for shifting.

**Chart B — Demand before and after (SS-1 import, kW):**

| Line | Meaning |
|---|---|
| Unmanaged import (1,157–1,776 kW) | The site without SuryaSetu |
| Optimised import (1,122–1,673 kW) | The site with the plan |
| PV generation (0–255 kW) | Rooftop solar, from NASA irradiance |
| BESS bars (−12 to +13 kW) | Battery charge (+) and discharge (−) |
| Original evening peak (1,776 kW) and new daytime peak (1,664 kW) | Reference lines |

*Message:* evening 1,776 → 1,629 kW; new daytime peak 1,664 kW (it was 1,621); the whole-day peak did not rise.

**Chart C — Price-weighted procurement, hour by hour** (bars, ₹ per hour, unmanaged vs optimised). Select an hour to read
it. Example 19:00:
- price ₹3.54/kWh;
- import 1,550.5 → 1,462.9 kWh;
- cost ₹5,485 → ₹5,171 (−₹314).

**Totals:**

| Item | ₹ |
|---|---|
| Baseline procurement cost | 93,455 |
| Optimised procurement cost | 89,382 |
| Value of energy removed from expensive blocks | 6,577 |
| Cost of energy added in cheaper blocks | 2,504 |
| BESS charging cost / discharge value | 2 / 21 |
| Battery wear | 9 |
| **Net reduction** | **4,073/day** (4,064 after wear) |

*Check:* 6,577 − 2,504 = 4,073 ✓.

**"How SuryaSetu changes the load curve":**
- evening demand before 8,038 kWh; removed 808; remaining 7,264;
- added in the daytime 977; new daytime demand 12,060;
- shifted 1,610; saved 0.0; lost (losses) 1.7; net +1.7 kWh.

**Reconciliation line:** the net change (+1.7) equals the daytime net (+808.4) minus the evening net (−774.3) plus the
other hours (−32.4). The residual is 0.

**What to say:** "Electricity at 22:00 costs about 12 times more than at noon on this day. Moving 808 kWh out of the
evening saves about ₹4,000 even after paying for the daytime energy."

### 3.3 Simulation Studio (scenario builder)

**What it is:** the control panel. Every setting goes into the run configuration. **Run Simulation** sends it to the
backend, which solves a new joint optimisation.

| Setting group | What you can change |
|---|---|
| Presets | Unmanaged baseline, Residential only, Facilities only, Low / Base / High mixed, Residential-led, Industry-led, Maximum feasible, Custom |
| Network | Scale every asset's limit or any single one |
| Participation (ASSUMED SCENARIO) | Residential % of the 234 eligible homes, plus the AC, pump and EV switches. Hospital: non-critical flexibility only (150 kW critical load fixed). Industry: process flexibility (process-critical load fixed). Commercial: HVAC and refrigeration. Water pumping: reservoir limits kept. EV depot: share of 16 sessions |
| Renewables and storage | Solar availability %; BESS power available % (BESS-1: 600 kWh, 250 kW, efficiency 0.95/0.95, SoC 10–90 %, wear ₹3.10/kWh) |
| Market | P-DAM, P-TOD, P-FLAT, P-GDAM, P-RTM (price series used) |
| Objective | Minimise cost; minimise the SS-1 peak, then cost; or minimise cost with the SS-1 peak capped |
| Mode | Standard (Stage 11E) or Feasibility-first (Stage 13) |
| Energy allowance | kWh allowed above the minimum-energy schedule (1 kWh in the demo) |
| Customer decisions | Shown here when made in the customer app (here: DT-02 home 48, pump accept) |

The funnel line **Eligible → Enrolled → Available → Feasible → Dispatched** is important: enrolling a device does not
mean it will be used.

**Chart:** SS-1 unmanaged vs optimised with the 2,250 kW limit.

**Run table:** the runs made so far, with their ID, preset, price, objective, kWh shifted, procurement ₹ and overload kWh.
Example: unmanaged baseline `8874568ed144e207`, 93.3 kWh overload; base mixed (40 %) `482bb8275807a2ff`, 1,717 kWh
shifted, ₹5,076, **29.3 kWh still overloaded**. "Make active" switches every page to that run.

**Technical panel:** the full objective function and constraints (for experts).

**What to say:** "At 40 % participation the optimiser saves more money (₹5,076) but cannot fix the feeder: 29 kWh of
overload remain. At 88 % the overload is zero."

### 3.4 Market & Financial Value

**A · Procurement economics (₹ per reference day):**

| Line | ₹ | Status |
|---|---|---|
| Baseline grid purchase cost | 93,455 | Modelled |
| Optimised grid purchase cost | 89,382 | Modelled |
| Gross procurement-cost reduction | 4,073 | Modelled |
| BESS charging cost / discharge value | 2 / 21 | Already inside the optimised cost |
| Battery throughput wear | −9 | Modelled |
| Residential programme cost | −1,512 | ASSUMED (app, metering, operations, annualised as a daily equivalent) |
| BESS annualised cost | −4,501 | ASSUMED: purchase cost spread over its life, as a daily equivalent |
| Facility programme costs, software, other | NOT COMPUTED | |
| **Society result (upper bound)** | **−1,940** | 4,073 − 1,512 − 4,501 |

**Three separate views:**

| View | ₹/day | Meaning |
|---|---|---|
| DISCOM financial impact | −3,990 | Society result + retail bill changes. When customers pay less, the DISCOM earns less |
| Customer bill impact | −2,050 | Households −205 + facilities −1,845 (negative = customers pay less). A transfer, not a saving |
| Society / resource cost | −1,940 | Real resource saving minus costs; transfers excluded |

**B · Market price exposure:**
- average purchase price ₹2.73 → ₹2.61/kWh;
- share of energy bought in the six most expensive hours 28.7 → 25.2 %;
- share of cost in those hours 47.2 → 43.3 %;
- value of energy removed from expensive blocks ₹6,577; cost of energy added in cheap blocks ₹2,504.

**Table "What is and is not a trading result":**
- buying in low-price periods: yes;
- reducing purchases in high-price periods: yes;
- selling electricity: no;
- BESS arbitrage: partly;
- demand-response payments: no;
- **actual trading profit: NOT COMPUTED** (it would need bids, clearing and settlement).

**What to say:** "The ₹4,073 is real price arithmetic on real prices. But the BESS costs ₹4,501 a day to own, so on this
low-spread day the society view is negative. We show that instead of hiding it."

**Likely question: "Why is the battery cost so high?"** Because a 600 kWh battery costs about ₹94 lakh (base case,
12-year life). It is used very little on this day.

### 3.5 Grid Reliability & Operations

**Top tiles:**

| Tile | Value | Meaning |
|---|---|---|
| SS-1 loading | 79.0 → 74.4 % | Substation peak ÷ limit |
| Highest feeder loading (FDR-01) | 118.9 → 100.0 % | The overloaded feeder is brought exactly to its limit |
| Highest transformer loading | 98.6 → 96.2 % | Unmanaged the highest is DT-02 (98.6 %); in the plan it is the industrial connection IND-1-HT (96.2 %, up from 87.8 %) |
| Smallest headroom | 0 kW at FDR-01 | No spare room on the feeder |
| Overload energy, all assets | 93.3 → 0.0 kWh | The main safety result |
| Overloaded 15-min intervals | 16 → 0 | Blocks above the limit. A second count, "at or above the limit", goes 16 → 23: FDR-01 sits exactly at its limit for 23 blocks |
| Energy not served | 0 kWh | By construction: the planner never sheds load. If it cannot fit, that shows as overload instead |
| Hospital restoration via TIE-12 | feasible → feasible | The hospital can still be transferred over the tie |

**Charts:**
1. **Network loading heat map:** one row per asset, one column per hour, coloured by loading. Toggle Unmanaged or
   Optimised. FDR-01's late-evening red cells turn orange (at limit).
2. **Transformer loading before/after** (bars, % of limit): every transformer, unmanaged vs optimised, with the 100 % line.
3. **Feeder and substation loading before/after:** SS-1, PF-1/2/3 and FDR-01. FDR-01 is 118.9 → 100.0 %.
4. **Peak demand comparison (SS-1):** evening, whole-day and daytime peaks, unmanaged vs optimised.
5. **Overload interval timeline:** blocks at or above 100 % for FDR-01, unmanaged and optimised.
6. **Energy not served in recorded fault scenarios** (Stage 11B, recorded, not re-run): R1 transformer failure, R2 feeder
   faults and so on. Each scenario is shown unmanaged vs with multi-sector flexibility, with ENS kWh, SAIDI and customers
   interrupted.
7. **Protected vs flexible facility load:** for each facility the fixed critical load (for example 420 kW
   process-critical at IND-1) and the flexible part.

**Restoration table:**
- DT-H1 only (hospital first): feasible / feasible;
- DT-H1 + DT-T1: **NOT feasible** in both, because the tie limit is exceeded by 177.4 kW.

**BESS note:** BESS-1 has no grid-forming inverter, so it cannot supply customers during an outage in this model.

**What to say:** "The feeder goes from 19 % over its limit to exactly its limit. We do not claim more resilience: the
restoration check is only a capacity check, not a protection study."

---
## Part 4 — Flexibility planner (five numbered steps)

The planner is the same engine as Simulation Studio, laid out as a step-by-step workflow.

### 4.1 Step 1 · Site overview

**Tiles:**

| Tile | Value |
|---|---|
| Modelled homes | 408 (DT-01 200, DT-02 128, DT-03 80) |
| With flexible devices | 234 eligible |
| Household devices | 480 (173 AC, 185 pumps, 61 EVs, 61 PV). 480 counts devices, not homes |
| Facilities | 5: HOS-1, IND-1, COM-1, WTR-1, DEP-1 |
| Utility BESS | 250 kW (BESS-1) |
| Rated network assets | 15 |

**Network hierarchy tree** with every limit in kW: SS-1 [2,250] → PF-1 [990], PF-2 [990], PF-3 [1,080] → FDR-01 [265] →
DT-01 [200], DT-02 [128], DT-03 [80], and so on. Items marked *synthetic* are made-up connection nodes.

**Segments and evidence:** what each segment's percentage means.
- **Residential:** share of eligible homes enrolled, in a fixed (seeded) order, so runs are repeatable.
- **Facilities:** share of their eligible flexible capacity.
- **EV depot:** share of its 16 vehicle sessions.

**Chart:** unmanaged SS-1 import for the reference day (1,157–1,776 kW) against the 2,250 kW limit.

### 4.2 Step 2 · Flexibility configuration

Detailed sliders with what each segment can and cannot do.
- **Residential:**
  - eligible 234 of 408 homes: 173 AC, 185 pumps, 61 EVs;
  - rated 277 kW AC, 370 kW pumps, 47 kW EV;
  - only 16 % of EVs are at home in 09:00–17:00, which limits daytime EV charging.
- **Hospital:**
  - flexible: discretionary HVAC 0–110 kW, laundry 0–45 kW, water heating 0–30 kW;
  - **fixed:** critical 150 kW (ICU, OT, imaging, lifts) and critical HVAC 60 kW.
- **Industry:** process pumps 30–110 kW, compressors 60–170 kW, motors 0–200 kW, auxiliaries 0–80 kW; process-critical load
  fixed.
- **Commercial:** HVAC 0–160 kW; refrigeration 0–50 kW; lighting fixed.
- **Water pumping:** pump flexibility within reservoir limits.
- **EV depot:** 16 bus sessions with departure energy guaranteed.

**Presets:** ready-made scenarios. They are labelled ASSUMED SCENARIO because they are choices, not observations.

### 4.3 Step 3 · Run optimisation

- Choose the market basis and the objective, then press **Run optimisation**.
- The page shows the configuration JSON sent to `POST /api/run`.
- **"What the backend does"** lists eight steps with real timings (this run took 3.69 s):
  1. load the dataset;
  2. prepare participation;
  3. read the network constraints;
  4. build the LP;
  5. solve it (network first, then the objective);
  6. recompute network feasibility;
  7. calculate economics and checks;
  8. save the result.

  The page does not animate fake progress.

### 4.4 Step 4 · Results & economics

**Header:** "439 hard-constraint checks passed · accounting identities reconcile". Downloads: JSON, interval CSV,
summary CSV, report.

**"Reading this result" (summary paragraph):**
- 1,610 kWh moved; 808 out of the evening; 977 into the day; net +1.7 kWh;
- evening peak −147 kW;
- new daytime peak 1,664 kW;
- no asset overloaded;
- ₹4,073/day; society −₹1,940; DISCOM −₹3,990.

**Chart 1 — site import before and after** (SS-1, kW).

**Chart 2 — "When and where energy moves"** (stacked bars, kW change vs unmanaged, by segment, every 15 minutes):

| Segment | Range of change |
|---|---|
| Residential | −50 to +118 kW |
| Hospital | −41 to +49 kW |
| Industry | −88 to +76 kW |
| Commercial | −79 to +92 kW |
| Water | −90 to +90 kW |
| EV depot | −157 to +164 kW |
| BESS | −12 to +13 kW |

Bars below zero = less load in that block; above zero = more.

**Accounting bridge (₹/day):**
- procurement: 93,455 → 89,382, reduction 4,073 (6,577 removed value − 2,504 added cost);
- operating view: −9 wear = 4,064;
- society view: −1,512 residential programme (range ₹538–₹4,361) − 4,501 BESS annualised = **−1,940**;
- DISCOM view: −2,050 bill changes = **−3,990**.

**Reconciliation table:** nine identities, each with a residual near zero (1e-12 is just rounding). It proves the numbers
add up. For example:
- reduction = unmanaged cost − optimised cost;
- DISCOM = society + bill changes.

**Segment table:**

| Segment | Participation | Shifted kWh | Added 09–17 | Removed 18–23 | Net | ₹ |
|---|---|---|---|---|---|---|
| Residential | 206/234 homes, 367 devices | 240 | 124 | 127 | +1.4 | 545 |
| Hospital | 40 % | 170 | 106 | 32 | 0 | 215 |
| Industry | 40 % | 594 | 493 | 311 | 0 | 1,525 |
| Commercial | 50 % | 289 | 156 | 57 | 0 | 291 |
| Water pumping | 60 % | 428 | 280 | 113 | 0 | 542 |
| EV depot | 8/16 vehicles | 529 | 0 | 236 | 0 | 936 |
| BESS | 100 % | 3 | 3 | 3 | +0.3 | 19 |

*Message:* **industry, the EV depot and water pumping produce most of the value**; homes produce about ₹545 of ₹4,073.
The EV depot adds nothing in 09–17 because its buses are away during the day; it moves charging into the night.

**Customers and service:**
- households: 151 better off, 13 worse off and 70 unchanged under ToD; mean −₹0.88/day;
- AC comfort: 1,031 K·h inside the 1 K band (149 ACs); EV departure energy met; inventories end at least where they
  started;
- building temperatures stay within their ranges;
- facility bills: IND-1 −₹1,186, COM-1 −₹172 and so on.

**Network asset table** (15 rows): limit, peak before, peak after, loading, blocks ≥ 95 / 99 / 100 %, overload kWh,
maximum excess kW, new daytime peak. Example: FDR-01 265 kW, 315 → 265 kW, 100.0 %, 29 / 24 / 23 blocks, overload 0.

**Environmental indicators:** +1.2 kg CO₂ (average factor); marginal NOT MODELLED; local PV use 74.0 → 87.5 %.

### 4.5 Step 5 · Scenario comparison

- **Strategy comparison button:** runs four separate optimisations (reference, flexibility only, BESS only, both) on the
  same basis.
- **Completed runs:** make any of them active.
- **Side-by-side table:**

| | Base mixed (40 %) | Unmanaged | Stage 13 plan (88 %) | + Meena's decision |
|---|---|---|---|---|
| Shifted kWh | 1,717 | 0 | 1,610 | 1,610 |
| Net kWh | +58.1 | 0 | +1.7 | +1.7 |
| Evening peak kW | 1,627 | 1,776 | 1,629 | 1,629 |
| Whole-day peak kW | **1,879** (new peak) | 1,776 | 1,673 | 1,673 |
| Procurement reduction ₹ | 5,076 | 0 | 4,072 | 4,073 |
| Society ₹ | −379 | 0 | −1,938 | −1,940 |
| Homes worse off (ToD) | 50 | — | 17 | 13 |
| **Overload kWh** | **29** | 93 | **0** | 0 |
| CO₂ kg (average factor) | +41.3 | 0 | +1.2 | +1.2 |

**Key insight:** the cheapest plan (40 %) earns more money but leaves the feeder overloaded, and it creates a new
whole-day peak of 1,879 kW. The feasibility-first plan earns ₹1,000 less but makes the network safe. **Safety costs about
₹1,000 a day here.** Meena's single decision changes ₹4,072 → ₹4,073 and removes 4 homes from "worse off" (17 → 13).

---

## Part 5 — Impact & performance (six tabs for the active run)

### 5.1 Energy impact

- **Headline:** "Energy shifted is not energy saved. 808 removed and 977 added do not mean 1,785 kWh saved. The net change
  is +1.7 kWh."
- **Tiles:**
  - daily import 34,248 → 34,250 kWh;
  - shifted 1,610; removed 808; added 977; net +1.7;
  - losses 1.7 kWh (residential stores 1.4, battery 0.3).
- **Energy shifted by segment:**
  - residential 240 kWh (evening −127, daytime +124);
  - hospital 170;
  - industry 594;
  - commercial 289;
  - water 428;
  - EV depot 528 (evening −236, daytime 0);
  - BESS 3.
- **"Where the energy goes" flow diagram:** energy taken out (evening 879, daytime 352, other hours 1,020) flows through
  each segment and is put back (daytime 1,160, evening 105, other hours 988). Red marks added energy (losses).
  - Segment flows are larger than the site totals because one segment's increase can cancel another's decrease in the
    same block.
- **24-hour chart:** unmanaged vs optimised SS-1 load. A triangle marks the new daytime peak, 1,664 kW.
- **Window accounting table:**

| Window | Taken out kWh | Put back kWh | Net kWh |
|---|---|---|---|
| Evening (18–23) | 808.0 | 33.7 | −774.3 |
| Daytime (09–17) | 168.9 | 977.3 | +808.4 |

### 5.2 Network impact

**Peaks at SS-1:**
- evening 1,776 → 1,629 kW (−147, −8.3 %);
- whole-day 1,776 → 1,673 (−103, −5.8 %);
- daytime 1,621 → **1,664 (+43, +2.7 %)**;
- loading 79.0 → 74.4 %; overload 93.3 → 0 kWh;
- zero-margin asset: FDR-01.

**"What moved where":** six assets now carry a **higher** peak than before. The largest is PF-3, 790 → 866 kW, because
industry was moved into the day. *Message:* flexibility can move stress to another place and time. Reinforcement
avoidance is **not claimed**: the model has no reinforcement costs.

**Heat map** (same as Reliability) and a table of blocks ≥ 95 / 99 / 100 %: FDR-01 29 / 24 / 23; IND-1-HT 15 / 0 / 0.

**Thermal impact:** NOT MODELLED for the full site.

### 5.3 Economic impact

**Two waterfall bar charts:**
1. **Procurement bridge:** 93,455 − 6,577 (energy no longer bought in expensive blocks) + 2,504 (energy bought in cheaper
   blocks) = 89,382.
2. **Society and DISCOM bridge:** 4,073 − 1,512 (programme) − 4,501 (BESS annualised) = **−1,940 society**; − 2,050 (bill
   transfers) = **−3,990 DISCOM**.

Operating view: 4,073 − 9 wear = 4,064.

**Statements at the top:**
- one reference day, **not multiplied by 365**;
- not profit;
- the results are upper bounds, because not every cost is computed.

**Investment comparison button:** the same four-strategy comparison as Renewable & market C (see 6.3).

### 5.4 Customer impact

- **Tiles:** 234 eligible, 174 without a flexible device (unchanged), 151 better off, 13 worse off, 70 unchanged. Mean
  −₹0.88/day; maximum loss ₹0.19/day; largest gain ₹10.23/day.
- **Chart:** a histogram of the daily bill change. x = bands from "< −₹5" to "> +₹5"; y = number of homes; two tariffs.
  - **Assumed ToD tariff** (cheaper in the day): most homes gain a little.
  - **Flat slab tariff:** nobody gains and 105 homes pay slightly more, because the extra energy costs the same at any
    time.

  *Message:* **customers benefit only if their tariff rewards the timing.**
- **Comfort and service:** ACs spend 1,031 K·h inside the 1 K comfort band (149 ACs); EV departure energy is met.
- **Facility bills (assumed commercial and industrial ToD):** IND-1 −₹1,186, COM-1 −₹172, HOS-1 −₹93, WTR-1 −₹202,
  DEP-1 −₹192.

### 5.5 Carbon & renewables

**Headline:** "+1.2 kg CO₂/day using an average emissions factor. Marginal emissions not computed."

**Formula:** ΔCO₂ = Σ import_optimised × Δt × EF_t − Σ import_base × Δt × EF_t, where EF_t is the emission factor in each
block.

| Method | Baseline | Optimised | Change | Factor |
|---|---|---|---|---|
| Average factor | 24,316 kg | 24,317 kg | **+1.2 kg/day** | CEA v21: 0.710 tCO₂/MWh, one number for the whole year |
| Time-specific grid mix | 23,275 kg | 23,128 kg | **−147.2 kg/day** | Grid-India 15-minute generation mix on 20 June 2026 × assumed factors per source |

**Why the signs differ:**
- With one average factor, CO₂ follows net energy only. Net energy rose 1.7 kWh, so CO₂ rose.
- With a factor for every 15 minutes, energy moved into solar hours counts as cleaner, so CO₂ falls.
- Neither method is "marginal" (the plant that actually changes output), so we claim no firm number.

**Renewable alignment:**
- share of import in 09–17: 32.9 → 35.2 %;
- local rooftop PV used on site: 74.0 → 87.5 % of 1,928 kWh;
- PV generation is unchanged.

**This is not avoided curtailment** (NOT COMPUTED: no curtailment timing data).

### 5.6 Original pitch vs evidence

**Three columns that are never combined:**

| Column | Content |
|---|---|
| **A · Original pitch** (slide 9) | 150 homes; 45 kW; 110.25 kWh/day; −25 %; ₹1,65,375/yr; 9.4 months; ~3 Mt CO₂/yr |
| **B · DT #4417 replay** | 251 homes; evening 185 → 169 kW; 61 / 63 kWh; net +19.3 kWh; hot-spot 98.9 → 93.0 °C; ₹136/day; +2.2 kg CO₂ (time-specific) |
| **C · Full-site network** (this run) | 408 homes; 1,610 kWh shifted; 977 / 808; net +1.7; evening 1,776 → 1,629; ₹4,073/day; society −₹1,940; DISCOM −₹3,990; overload 93.3 → 0; +1.2 kg CO₂ |

**Claims reconciliation table:** each pitch claim, its assumption, what B and C found, a status ("DIFFERENT FROM
ORIGINAL", "NOT VERIFIED"…) and an explanation. Examples:
- **45 kW flexibility:** the replay realises 15.4 kW, which is 34 % of 45 kW. *Theoretical availability is not
  dispatchable reduction.*
- **110 kWh/day shifted:** the replay moves 61 kWh (55 %), and net energy rises.

**Other tables:**
- all deck parameters with slide numbers;
- the national arithmetic check (1,00,000 transformers → 4.50 GW);
- the deck's market-context statements with their dates and sources. For example, "₹1.85 per unit at 8 AM on 3 May 2026"
  and "4.2 GW short on 25 Apr 2026" (Business Standard citing Grid-India and IEX).

All 31 quoted figures were found word for word in the deck (SHA-256 verified).

**What to say:** "We kept our pitch numbers unchanged and put the evidence next to them. The idea holds; the size is
smaller."

---
## Part 6 — Renewable & market (pages A to E)

Every page here begins with the same box: **"Decision support, not trading."** SuryaSetu is not an exchange member. It
places no bids and computes no trading profit.

### 6.1 A · Renewable energy utilisation (three levels kept apart)

**Level A · national context** (REAL — OFFICIAL STATISTICS, from CREA's Q2 2026-27 snapshot):

| Item | Jul–Aug 2026 total | Daily average |
|---|---|---|
| Solar curtailed | 1,462 MU | 23.6 MU/day |
| Wind curtailed | 373 MU | 6.0 MU/day |
| Combined | 1,835 MU | 29.6 MU/day |
| Solar delivered (Grid-India) | 32,627 MU | — |
| Curtailed share of available solar | **4.3 %** | derived: 1,462 ÷ (32,627 + 1,462) |

- The daily average is simply the total ÷ 62 days; no daily series exists.
- **Chart:** all-India solar delivered, hourly mean in MW (up to about 63,000 MW at midday). This is generation, not
  curtailment.
- **Rule:** national curtailment is **never** inserted into our city model.

**Level B · contracted renewable energy** (ASSUMED portfolio):
- contracted RE scheduled 10,274 kWh;
- surplus not absorbed 961 → 449 kWh, so **512 kWh absorbed** by the added demand;
- nothing stored in the BESS and nothing sold;
- absorbed only in blocks without network overload.

**Chart (kW, 96 blocks):** contracted RE scheduled, surplus unmanaged, absorbed by added demand, stored in BESS, residual,
and local PV pushed upstream (unmanaged vs coordinated).

**Level C · local rooftop PV** (MODELLED FROM REAL INPUTS):
- generation 1,928 kWh;
- pushed upstream from the PV buses 502 → 242 kWh, so **260 kWh is now used locally**.

This is local use, not avoided curtailment.

**Renewable-aligned demand:** 1,978 kWh was added in blocks where RE is available and 440 kWh elsewhere. It is a timing
metric.

**Readiness matrix (21 rows):** what data exist and what does not. For example, "interval curtailment profile: NOT
AVAILABLE", so avoided curtailment cannot be shown.

### 6.2 B · Market procurement strategy

**Chart 1 — "Day-ahead and real-time position, hourly"** (stacked bars, kW). For each hour it shows how the DISCOM's
demand is covered:
- contracted solar used (up to 1,121 kW at midday);
- contracted conventional block (353–642 kW);
- G-DAM (up to 288 kW);
- DAM (up to 881 kW);
- RTM (0 here).

Lines show drawal (demand) with flexibility (1,163–1,620 kW) and unmanaged (1,215–1,734 kW).

**Chart 2 — clearing prices** (₹/kWh, hourly mean, 20 June 2025): DAM 0.5–6.5, G-DAM 0.9–4.7, RTM 1.1–4.1.

**"The twelve-step sequence":** how the position is built:
1. contracted supply;
2. demand forecast;
3. flexibility;
4. demand after flexibility;
5. renewable forecast;
6. residual requirement;
7. DAM position;
8. G-DAM position;
9. forecast update;
10. deviations;
11. RTM adjustment;
12. reconciliation (supply = demand in all 96 blocks).

**Volumes table (kWh/day):**

| Item | Unmanaged | With flexibility | Change |
|---|---|---|---|
| Contracted solar used | 9,314 | 9,826 | +512 |
| Contracted solar spilled | 961 | 449 | −512 |
| Contracted conventional | 13,716 | 14,047 | +331 |
| DAM purchase | 10,856 | 10,053 | **−803** |
| G-DAM purchase | 363 | 324 | −39 |
| RTM purchase | 0 | 0 | 0 |
| Drawal | 34,248 | 34,250 | +2 |
| **Market cost** | ₹41,846 | ₹37,214 | **−₹4,632** |

**Key rule:** the contracted conventional block is **take-or-pay**, so its energy charge is already paid (sunk).
Taking 331 kWh more of it costs nothing extra here. Contracted solar is must-take.

**Seven value items:**
1. reduced high-price purchases ₹6,480;
2. additional low-price purchases −₹1,848;
3. better use of contracted RE: 512 kWh;
4. sales: not applicable;
5. avoided curtailment: NOT COMPUTED;
6. avoided deviation costs: NOT COMPUTED;
7. contractual compensation: NOT COMPUTED.

**Result:** market-position benefit **₹4,632/day**. For comparison, the engine figure with every kWh at DAM is ₹4,073.
Actual trading profit: NOT COMPUTED.

**Market rules box:** G-DAM is part of the integrated day-ahead market; RTM has 48 sessions a day; the price ceiling is
₹10/kWh.

**Why the two figures differ (₹4,632 vs ₹4,073):**
- ₹4,073 values every kWh of site import at the DAM price.
- ₹4,632 assumes the DISCOM already has contracts, and counts only what it buys on the exchange (DAM, G-DAM, RTM), each
  at its own price.

They answer different questions and are never added together.

### 6.3 C · Flexibility vs BESS

Press **Run the comparison**. Four separate optimisations run with the same network, day, prices, contracts and
objective. Results for the demo configuration:

| Strategy | Market-position benefit ₹/day | FDR-01 overload | Total daily cost ₹ (market + BESS + programme) |
|---|---|---|---|
| Reference (no flexibility) | 0 | 93.3 kWh | 41,846 |
| **A · Demand flexibility only** (88 %) | 4,642 | **0** | **38,712** (lowest) |
| B · Additional BESS only | 1,493 | 93.3 kWh | 44,853 |
| C · Flexibility + BESS | 5,824 | 0 | 42,031 |

**Least-cost feasible portfolio: A, flexibility only.**
- The BESS alone cannot fix FDR-01, because of where it is connected.
- The BESS adds ₹4,501/day of ownership cost.
- "Interaction" −₹312 means flexibility and BESS overlap: together they are worth less than the sum of each alone.
- Not computed: battery sizing, reinforcement deferral.

**What to say:** "In this network, demand flexibility does the job more cheaply than a battery, mainly because the
battery is in the wrong place. This is a modelled comparison, not a sizing study."

### 6.4 D · Customer adoption & incentives

**Incentive budget (scenario R100):**

| Item | Value |
|---|---|
| Delivered evening reduction | 771 kWh |
| Verified (meter-based baseline) | 771 kWh |
| Customer-attributable value | ₹4,611 (₹4,632 minus ₹21 that the BESS would earn alone) |
| − Programme operating cost | −₹1,512 |
| − Transaction costs | −₹231 (₹0.30/kWh) |
| **Net system value** | **₹2,867** |
| Budget cap (60 % of net value) | ₹1,720 |
| Delivery rewards paid (₹2/kWh × 771) | **₹1,542** |
| Net remaining benefit | ₹1,325 |
| Cost per verified kWh / per kW | ₹2.00 / ₹10.0 |

**Settings you can change:** reward per kWh, availability payment (commercial and industrial), repeat bonus, shared
savings, transaction cost, other costs, budget cap.

**Benchmark for context:** the TPDDL behavioural DR programme paid about ₹5/kWh (not re-verified).

**Flex Credits** are bill-credit points. They are not carbon credits, RECs or tradable.

**Participation funnel:**
- eligible 234 homes;
- informed and interested: NOT AVAILABLE (needs field data);
- opted in 206 (assumed);
- accepted 100 % (assumed);
- delivery verified 100 % (assumed).

The funnel is honest about what only a pilot can measure.

**Scenario table:**

| Scenario | Verified kWh | Net value ₹ | Paid ₹ | Remaining ₹ |
|---|---|---|---|---|
| R100 | 771 | 2,867 | 1,542 | 1,325 |
| R75 | 578 | 1,779 | 1,067 | 711 |
| R50 | 386 | 688 | 413 | 275 |
| R25 | 193 | **−409** | 0 | −409 |
| R0 / ACCEPT_FAIL | 0 | −1,512 | 0 | −1,512 |

At low delivery the programme loses money. That is why **rewards are paid only for verified delivery**, and the budget is
capped at 60 % of the net value.

**Programme design tables:**
- segments (households, commercial…), with their flexible loads and positioning;
- the behavioural model: capability, opportunity and motivation;
- **truthful messages** (A financial, B renewable);
- planned A/B tests (for example a bill message vs an environment message).

No household is named or ranked.

### 6.5 E · Demand response & procurement risk

**Main table:** eleven delivery scenarios for the same run. The columns are:
- evening reduction: recommended → confirmed → expected → delivered → verified;
- non-delivery;
- evening peak;
- RTM purchase and cost;
- spilled RE;
- benefit;
- overload (and change vs unmanaged).

| Scenario | Meaning | FDR-01 overload kWh | Benefit ₹/day | RTM kWh |
|---|---|---|---|---|
| R100 | everyone delivers | 0.0 | 4,632 | 0 |
| R75 | 75 % deliver (known day-ahead) | 20.7 | 3,485 | 0 |
| R50 | 50 % | 41.8 | 2,337 | 0 |
| R25 | 25 % | 65.6 | 1,182 | 0 |
| R0 | nobody | 93.3 | 21 | 0 |
| DECLINE | households decline (known day-ahead) | 93.3 | 4,023 | 0 |
| **ACCEPT_FAIL** | everyone accepts, nobody delivers | **93.3** | **−395** | **1,607 (₹5,027)** |
| LATER | shifted load runs at 23:00–24:00 instead | **454.3** (worse than doing nothing) | 3,880 | 299 |
| TWICE | daytime run added but evening run not removed | 123.3 | 3,722 | 300 |
| UNAVAILABLE | industrial equipment unavailable | 0.0 | 2,804 | 594 |
| METER_FAIL | meter or communication failure | 0.0 | 4,632 | 0 |

**Chart 1:** benefit vs RTM cost for each scenario (₹). **Chart 2:** overload kWh for each scenario, with the unmanaged
93.3 kWh line.

**Lessons:**
1. **Known non-delivery** (R75–R0, DECLINE) is cheap: the DISCOM simply buys day-ahead, but the feeder overloads again.
2. **Surprise non-delivery** (ACCEPT_FAIL) is expensive: power is bought in the RTM and the benefit turns negative.
3. **Wrong delivery** (LATER) is the most dangerous: it creates a late overload about five times worse than doing nothing (454 kWh vs 93 kWh).
4. **UNAVAILABLE** (industry) does not affect FDR-01, because only household flexibility can relieve that feeder.

A **price-stress slider** raises RTM prices, capped at ₹10/kWh.

---

## Part 7 — Customer & plan

### 7.1 Customer app (Meena, modelled)

The blue box at the top: Meena is a **modelled** household (DT-02, home 48) on the synthetic network, not the recorded
Meena of DT #4417. Accept, decline and "another time" become run settings, and the whole site is re-optimised.

**Home tab:**
- "Namaste, Meena"; today's modelled appliance consumption 23.8 kWh;
- other household load: withheld (privacy courtesy);
- eligible equipment: AC 21.62 kWh/day (not asked yet); water pump 2.20 kWh/day (accepted);
- recommended schedule: pump 14:15–15:00, 19:00–19:15, 20:15–20:30, 21:00–21:15 → 13:00–14:00;
- potential benefit 0.46 kWh evening energy; bill −₹1/day (assumed ToD); reward only after verified delivery;
- participation status: run `2bdbb2a7df23e367`, FEASIBLE.

**Equipment tab:**

| Device | Rating | Energy/day | Normal time | Permitted window | Class and rules |
|---|---|---|---|---|---|
| Air conditioner | 1.6 kW | 21.62 kWh (13.5 h at rating) | night, morning, afternoon–evening | Same as normal (only while the room is cooled) | Comfort service; thermal store 0.66 kWh; 1 K band (may "borrow" up to 0.22 kWh); pre-cooling decays 5.4 % per 15 min, so it costs extra energy |
| Water pump | 2.0 kW | 2.20 kWh (1.1 h) | 11 short runs incl. 19:00–21:15 | 00:00–24:00 | Water service; tank buffer 1.0 kWh; never runs dry; standing loss 0.1 % per 15 min; can run earlier, never later |

Appliance figures come from device models, not from voltage or a whole-home meter.

**Advice tab (one card per device):**
- **AC:** no beneficial evening move; only small changes inside the comfort band; evening energy 6.28 → 6.28 kWh.
- **Water pump:**

| Measure | Value |
|---|---|
| Original → recommended | 14:15–15:00, 19:00–19:15, 20:15–20:30, 21:00–21:15 → 13:00–14:00 (and 14:30–14:45 kept) |
| Daily energy | 2.20 → 2.22 kWh (+0.016 kWh tank loss) |
| Evening energy | 0.46 → 0.00 kWh |
| Local solar while running | 9.4 → 13.8 kW (DT-02 PV) |
| Average DAM price while running | ₹2.67 → ₹1.66/kWh |
| Bill effect | −₹1/day (assumed ToD) |
| Expected reward | 0.46 kWh × ₹2.00 × 1.00 = ₹0.92 |
| Network reason | moves away from when FDR-01 is at 95 % of its limit, to when it is at 60 % |

Buttons: Accept, Decline, Leave unanswered, or choose another permitted time (09–12, 12–15, 14–17, 07–11).

**Rewards tab:**
- delivery scenario selector (R100 … METER_FAIL);
- her verified flexibility 0.46 kWh (0.092 kW over 5 hours); reward ₹0.92;
- programme for the whole site: verified 771 kWh, budget ₹1,720, paid ₹1,542, programme cost ₹1,512, net system benefit
  ₹2,867.

**Right panel, "What the backend did":** FEASIBLE; mode feasibility-first; energy allowance 1 kWh; her decision "pump:
accept"; every asset within its limit in all 96 blocks; the explanation of 88 %.

**Chart: "FDR-01 loading — unmanaged vs this run"** (hourly mean kW):
- unmanaged up to 298 kW, above the 265.2 kW limit;
- this run at most 265.2 kW.

*Why on the customer page:* it shows the customer why her small change matters to the shared feeder.

**Why the 1 kWh energy allowance:** with 0 kWh, the optimiser could not accept the tiny extra tank loss when the pump runs
earlier, so most pump moves would be blocked. 1 kWh is 0.003 % of the site's daily energy.

### 7.2 Feasibility & plan

**Status:** FEASIBLE: "All ten hard checks pass: this schedule may be presented as an operating plan (simulation)."

**Ten checks:**

| # | Check | Evidence |
|---|---|---|
| 1 | Essential and non-scheduled loads unchanged | Maximum change 1.7e-13 kW (zero) |
| 2 | Services preserved (stores end at least where they started) | 351 checks |
| 3 | Pumps and EVs get their full daily energy | 0 below |
| 4 | AC comfort within the 1 K band | Maximum comfort debt 0.220 (band 0.22) |
| 5 | Industrial production and inventory | 38 checks |
| 6 | EV departure energy | 55 household EVs, 8 depot sessions |
| 7 | BESS power and state-of-charge limits | Passed |
| 8 | Every rated asset within its limit in every block | 15 × 96; maximum excess 0.0000 kW (tolerance 0.001 kW) |
| 9 | No duplicate operation | Largest device increase 0.03 kWh |
| 10 | Energy accounting reconciles | 9 identities; error 0 |

**Energy accounting — "shift with added energy":**
- shifted 1,610; removed 808; added 977;
- additional consumption 1.38 kWh + BESS loss 0.33 kWh = net +1.71 kWh;
- network I²R losses are not modelled.

**Step A — "why the default configuration is infeasible":**
- FDR-01 overloads 93.3 kWh (peak 315 kW vs 265.2 kW) in 16 blocks, 00:00–01:45 and 21:45–24:00;
- **BESS-1 is on PF-1, not below FDR-01, so it cannot help**;
- at 40 % participation the least possible overload is 29.3 kWh, so better scheduling alone is not enough;
- **at 88 %, zero**;
- without AC or EVs, even 100 % leaves 20.7 / 33.7 kWh; pumps are not needed.

The alternative is a network upgrade (FDR-01 to 107 % of its rating).

**Chart:** "least overload (kWh) vs household participation (%)". The line falls from 93.3 kWh at 0 % to 0 at 88 %. Read
points: 40 % → 29.3, 80 % → 4.8, 87 % → 0.25, 88 % → 0.

### 7.3 DISCOM view

**Delivery scenario selector at the top** (an explicit assumption, not a probability).

| Item | R100 value | Meaning |
|---|---|---|
| Total expected demand | 34,250 kWh (unmanaged 34,248) | What the DISCOM must buy |
| Evening peak: unmanaged → plan → scenario | 1,776 → 1,629 → 1,629 kW | The last number changes with the scenario |
| Participation | 206 / 234 homes, 367 devices, 1 explicit decision | |
| Evening flexibility: confirmed → delivered → verified | 771 → 771 → 771 kWh | |
| Revised procurement | DAM 10,053 · G-DAM 324 · RTM 0 kWh | |
| Market adjustment | RTM ₹0; unresolved 0 kWh | |
| BESS support | 3 kWh discharged | Supports PF-1 and SS-1, not FDR-01 |
| Network in this scenario | 0.0 kWh overload | R25: 65.6; ACCEPT_FAIL: 93.3 |

**Headroom table:** every asset's limit, peak and minimum headroom. FDR-01 has 0.0 kW, IND-1-HT 34 kW, DT-02 15.1 kW,
SS-1 576.6 kW and so on.

**Backup and price exposure:** RTM volume is assumed available; no reserve is invented; market-position benefit ₹4,632;
incentives ₹1,542.

**What to show:** switch R100 → R25 → ACCEPT_FAIL and watch the overload and the RTM cost appear.

---

## Part 8 — Verification & evidence

### 8.1 Verification

- **Full-site run:**
  - 439 hard-constraint checks passed;
  - minimum network violation (LP stage 1) 0.00 kWh;
  - 85,726 LP variables;
  - nine accounting identities reconcile (the same list as Results).

  A positive minimum violation would mean that no feasible schedule can remove the overload.
- **DT #4417 recorded run:**
  - source `results/p_demo.json` at commit c47fc52;
  - unmet service 0 for water, hot water, inverter and EV;
  - Meena's four rules "kept".
- **Evidence pack manifest:** the branch, commit, date and random seed used to generate the stored results.

### 8.2 Data & provenance

Two tables, one per dataset. Each row gives the item, its class, source, unit, resolution and reference date. Examples:
- household load: 84 real CEEW meters, 167 repeats; 32.3 % dead meter-days filled (DT #4417);
- weather: NASA POWER;
- prices: IEX DAM, shown hourly only;
- transformer loading: the sum of meters, with no measured transformer meter;
- hot-spot: IEC 60076-7 model;
- carbon: Grid-India mix, same calendar date in 2026.

The two demonstrators share no population, date, transformer or price day.

### 8.3 Assumptions & limitations

The full list for both datasets:
- one reference day; perfect foresight;
- synthetic facilities, network and BESS;
- participation assumed;
- no device control;
- active-power proxy only;
- no restoration study;
- costs are upper bounds;
- no NPV or payback;
- homes repeated from 84 profiles;
- no thermal model on the full site.

**Not modelled:** the hospital diesel generator, the hypothetical hospital battery, household geysers, facility programme
costs, voltage and protection.

*Note:* this page says "customer incentives NOT_MODELLED" for the **engine's** money views (Market & Financial Value,
Results). Rewards **are** modelled separately in Renewable & market D and the customer app, and are not deducted in the
engine's society and DISCOM views.

### 8.4 Protocols & integration

**Rule at the top:** "An API shape or a generated message is not a physical-device integration."

| Interface | Status | What it actually does |
|---|---|---|
| DLMS/COSEM meter profile (IS 15959) | Simulated meter | Serves real CEEW readings as protocol messages; no physical meter read |
| OpenADR 2.0b (DISCOM ↔ SuryaSetu) | Local software exchange | A local VTN and VEN exchanged an event on one machine; no DISCOM connected; not certified |
| OCPP 1.6J EV charging | Messages generated | Charging-profile messages generated from EV plans; no charger used |
| MQTT gateway and ESP32 relay | Code only | Firmware compiled against stubs; not bench-tested |
| DERMS/ADMS REST | API shape | On recorded runs only |

An architecture diagram shows the planned chain: meters → gateway → data lake → forecaster → planner → OpenADR, MQTT
relays, OCPP chargers and ADMS.

---
## Part 9 — "How did you build it?" (the method in plain steps)

1. **Data collection.** I took the CEEW smart-meter data, 84 homes in Mathura and Bareilly in 2020 at 15-minute
   resolution (public, CC0). I also used:
   - NASA POWER weather and solar irradiance;
   - IEX DAM, G-DAM and RTM prices for 2023–2025;
   - Grid-India 15-minute generation mix;
   - the CEA emission factor.

   A script fetches each source at the exact version used (`data/fetch_data.sh`).
2. **Cleaning.** I found that 24.9 % of meter rows are outage zeros and 28.6 % of meter-days are "dead". Dead days are
   replaced by the same meter's nearest good day within 14 days, and the effect is reported.
3. **Network model.** I built a representative synthetic network in a JSON file: substation, feeders, transformers, tie
   line, ratings. Each limit is kVA × an assumed power factor.
4. **Household model.**
   - Each of the 408 homes takes one of the 84 real load profiles.
   - Devices (AC, pump, EV, PV) are added by a seeded model, so the result is the same every time.
   - Each device has physical rules: an AC thermal store with a comfort band, a pump tank, EV energy by departure.
5. **Facilities and battery.**
   - Hospital, industry, commercial building, water pumping and EV depot each have fixed critical loads and flexible parts
     with limits.
   - The battery has power, energy, efficiency and wear limits.
6. **Optimiser.**
   - One linear programme over 96 blocks for everything at once (85,726 variables), solved with HiGHS through Python and
     SciPy.
   - Feasibility-first order: network, then service, then minimum energy, then cost.
7. **Checks.** After every run the backend re-checks ten hard rules (439 individual checks) and nine accounting identities.
   If any check fails, the result is shown as "NO FEASIBLE PLAN", never as a plan.
8. **Economics.**
   - Procurement cost = import × price per block.
   - Market position = an assumed contracted portfolio plus exchange purchases.
   - Rewards and budget come from the verified kWh.
   - Every figure is labelled with its status.
9. **Carbon.** Two methods: the CEA average factor, and the Grid-India time-of-day mix.
10. **Website.**
    - Backend: Python FastAPI, about 30 endpoints.
    - Frontend: plain JavaScript and Chart.js.
    - Each run is cached by its ID, and every page reads the same run.
11. **Testing.** 613 automated tests: unit tests, integration tests and browser tests at desktop and mobile width. They
    check the numbers, the labels and that historical results are unchanged.
12. **Honesty review.** Each claim from the pitch was re-checked against the evidence. The differences are shown on the
    "Original pitch vs evidence" page.

---

## Part 10 — Numbers that look contradictory, and the answer

| You see | And also | Why both are right |
|---|---|---|
| ₹4,073/day | ₹4,632/day | ₹4,073 values all site energy at DAM prices. ₹4,632 is the exchange purchases only, with assumed contracts. Different questions; never add them |
| DISCOM −₹3,990 | ₹2,023 in some documents | −₹3,990 is after programme cost, BESS cost and bill changes (the website's DISCOM view). ₹2,023 is only "procurement reduction minus bill changes", before programme and BESS costs. **Use −₹3,990 when you speak; the website shows it** |
| Society −₹1,940 | Net system value +₹2,867 | Society subtracts the BESS ownership cost (₹4,501). The incentive budget (₹2,867) uses the market position without the BESS ownership cost |
| 808 removed, 977 added | 1,610 shifted | Shifted counts all movements in all hours, not just evening and daytime |
| Net +1.7 kWh | "saving" | It is not a saving. Stores lose energy |
| FDR-01 at 100 % | FEASIBLE | 100 % = exactly at the limit (binding), not over it. 0.0 kWh overload |
| 16 → 0 overloaded intervals | 16 → 23 at-or-above | 23 blocks sit exactly at the limit; none is above it |
| Carbon +1.2 kg | Carbon −147 kg | Average factor vs time-of-day factor; see 5.5 |
| Evening peak −15 kW (DT #4417) | −147 kW (full site) | Different datasets: one transformer vs a whole site with facilities |
| 0.3 kW per home (pitch) | 0.076 kW (meters) | The pitch assumed it; the real meters show less shiftable load |
| 9.4-month payback (pitch) | not computed now | The pitch arithmetic is kept on its page. The city simulation is one day, so it gives no payback |
| BESS discharges only 3 kWh | BESS costs ₹4,501/day | On this day the plan barely needs the battery, and the battery is on the wrong feeder for FDR-01 |
| Meena (DT #4417) | Meena (DT-02 home 48) | Two different households: one recorded, one modelled |

---

## Part 11 — Fifteen numbers to remember

1. **408 homes**, 234 eligible, 5 facilities, 1 battery (600 kWh, 250 kW).
2. **FDR-01 limit 265.2 kW**; unmanaged peak 315 kW; overload **93.3 kWh** in 16 blocks.
3. **88 %** participation is needed for zero overload (assumed scenario).
4. **1,610 kWh** shifted; **808** out of the evening; **977** into the day; net **+1.7 kWh**.
5. SS-1 evening peak **1,776 → 1,629 kW**; new daytime peak **1,664 kW**.
6. Price: **₹0.53** at noon vs **₹6.50** at 22:00; spread **₹3.25/kWh**.
7. Procurement cost **₹93,455 → ₹89,382**: **₹4,073/day**.
8. Market-position benefit **₹4,632/day**; DAM purchases **−803 kWh**.
9. Programme cost **₹1,512/day**; BESS ownership **₹4,501/day**; society **−₹1,940**; DISCOM **−₹3,990**.
10. Rewards **₹2/kWh**; paid **₹1,542**; cap **₹1,720**; net system value **₹2,867**.
11. Meena's pump: **0.46 kWh** moved, bill **−₹0.81/day**, reward **₹0.92**; site gain **+₹1.26/day**.
12. ACCEPT_FAIL: overload back to **93.3 kWh**, RTM **1,607 kWh**, benefit **−₹395**.
13. Carbon: **+1.2 kg** (average) or **−147 kg** (time-specific) per day.
14. Local PV use **74 → 87.5 %** of 1,928 kWh.
15. **613 tests pass**; **10/10** plan checks; **439** constraint checks.
