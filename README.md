# SuryaSetu

**Every distribution transformer as a neighbourhood battery: SuryaSetu moves flexible demand (pumps, geysers, AC
pre-cooling, EV charging, plant processes) into solar hours, transformer by transformer, within network limits.**

Yuva Yodha Energy Tech Hackathon 2026 (Schneider Electric) · Challenge 03, Grid reliability · Team Aura, IIT Mandi

> **Prototype.** Everything below is what the prototype shows. It runs on real public data (CEEW smart meters, NASA POWER
> weather, IEX prices, the MERC tariff order) and on a hypothetical town, **Surya Nagar 300**, with synthetic sites and
> **simulated execution**: no utility, SLDC or device is connected. A real deployment will give different numbers.

**How it was built.** Team Aura designed SuryaSetu and used AI coding assistants (Claude, by Anthropic) as a
deliberate part of the work, to write and test code and documents under the team's direction. The team set the
problem, the architecture, the rules every number follows and the evidence labels, and reviewed the results. Every
figure comes from a run in this repository that anyone can repeat.

**Where it sits.** Transformer-level flexibility already exists abroad, in utility DERMS (including Schneider
Electric's EcoStruxure DERMS) and in household aggregators such as Octopus and WeaveGrid. SuryaSetu is the version built
for an Indian LT transformer and the way an Indian DISCOM is paid: ₹1,000 devices on the RDSS smart meter, settlement
against ToD tariffs, a bill that cannot rise for any home, and WhatsApp and IVR in Hindi.

![SuryaSetu platform home](docs/screenshots/01_platform_home.png)

---

## Contents

1. [The platforms: who uses what](#1-the-platforms-who-uses-what)
2. [Screenshots](#2-screenshots)
3. [Architecture](#3-architecture)
4. [Set up and run](#4-set-up-and-run)
   - [Hackathon real-proof build: SuryaSetu Business on its own](#hackathon-real-proof-build-suryasetu-business-on-its-own)
5. [What the prototype shows](#5-what-the-prototype-shows)
6. [Repository map](#6-repository-map)
7. [Tests](#7-tests)
8. [Evidence labels and limitations](#8-evidence-labels-and-limitations)
9. [Documentation](#9-documentation)

---

## 1. The platforms: who uses what

SuryaSetu is one product with a consumer side, a grid side and one engine between them. Every screen reads the same
run, so a decision a household or a mall approves shows up on its transformer, feeder, substation, the DISCOM and the SLDC.

| Platform | Who uses it | What it does | Where |
|---|---|---|---|
| **SuryaSetu platform** | everyone: the starting point | The town at a glance: the city network map, the active run, the guided demonstration and the way into every workspace | **Home** |
| **SuryaSetu Home** | households | Meena's home on a real CEEW meter: her e-car charged after the evening peak (₹17 a day), her plan, consent, one-tap override, WhatsApp / IVR; plus an app walkthrough on a modelled home (tomorrow's plan, approve / modify / keep my schedule, devices, savings) | **SuryaSetu Home** (`#home/meena`) |
| **SuryaSetu Business** | malls and the fertiliser plant (commercial & industrial); the record for each site's savings | Portfolio of sites, bill check on the real MERC tariff, tomorrow's plan, approvals, 12-month savings with M&V, real vs simulated, devices (Modbus, OCPP) | **SuryaSetu Business** (`#biz/overview`) |
| **Consumer Portal: Commercial, Industrial, Office** | the mall, the fertiliser plant and an office in the town | Each site's daily workspace: energy flow, building systems or plant process, tomorrow's plan, recommendations with approval, an Energy Assistant that answers only from the site's own plan. Its annual savings are the SuryaSetu Business figures for the same site (real MERC tariff, 12 months) | **Consumer Portal** (`#customer/commercial`, `#customer/industry`, `#customer/office`) |
| **SuryaSetu Grid** | DISCOM engineer, lineman | DISCOM console (heat-map → alert → plan → dispatch → result → settlement), lineman work orders, DISCOM business case, transformer year, neighbourhood coordinator, EV coordinator, standards and edge | **SuryaSetu Grid** (`#deck/overview`) |
| **DISCOM Operations** | DISCOM planning | City & Grid Explorer, transformer, feeder, flexibility, demand and procurement, customer portfolio | **Operations &amp; SLDC → DISCOM Operations** (`#ops/overview`) |
| **SLDC System View** | state load despatch | Aggregated demand, net load and evening ramp, flexibility by portfolio; no household data | **Operations &amp; SLDC → SLDC System View** (`#sldc/system`) |
| **Economics** | DISCOM, investors, judges | Who gains: consumers, SuryaSetu, the DISCOM and the whole system, under the SuryaSetu flexibility contract | **Economics** (`#econ/overview`) |
| **Planning & analysis, Live Simulation** | analysts | Scenarios and stress cases, flexible jobs, run batch, impact, renewable and market studies | header menus |

**How SuryaSetu is sold.** The **DISCOM** is the paying customer: it buys delivered evening flexibility under the
SuryaSetu flexibility contract (₹3 for each kWh removed from the 17:00–22:00 peak, settled weekly on the meters) and
SuryaSetu passes 80 % of it to the homes and sites that delivered it. Malls and plants can also subscribe to
SuryaSetu Business for their own bill savings.

---

## 2. Screenshots

### The city network: Surya Nagar 300

The Home page draws the whole town: the 132 kV grid substation, 3 substations, 11 feeders, 24 transformers and all
300 sites (280 homes in Garden colony, 10 malls and 9 offices in Central, a fertiliser plant in the Industrial area),
with each transformer coloured by its loading, **without and with SuryaSetu**. Hover or tap any element for its figures.

![City network map](docs/screenshots/02_city_network_map.png)

The **City & Grid Explorer** goes one level deeper: layers, a time slider and the details of every node.

![City & Grid Explorer](docs/screenshots/03_city_grid_explorer.png)

### SuryaSetu Home (households)

| Meena's home: real meter, her e-car, consent, one-tap override, WhatsApp / IVR | App walkthrough: tomorrow's plan on a modelled home |
|---|---|
| ![Meena's home](docs/screenshots/11_household_meena.png) | ![SuryaSetu Home](docs/screenshots/04_suryasetu_home.png) |

### SuryaSetu Business (commercial and industrial sites)

The portfolio view covers the 10 malls and the fertiliser plant; each site has its bill check, plan and savings.

![SuryaSetu Business](docs/screenshots/05_suryasetu_business.png)

### Consumer Portal: commercial and industrial workspaces

| Commercial: the mall's daily workspace and its annual saving on the real MERC tariff | Industrial: the fertiliser plant moving its packing line into solar hours |
|---|---|
| ![Commercial workspace](docs/screenshots/06_commercial_workspace.png) | ![Industrial workspace](docs/screenshots/07_industrial_workspace.png) |

### SuryaSetu Grid (DISCOM and lineman)

| Overview: what one transformer gains | DISCOM console: heat-map and day-ahead overload alert |
|---|---|
| ![SuryaSetu Grid](docs/screenshots/09_suryasetu_grid.png) | ![DISCOM console](docs/screenshots/10_discom_console.png) |

DISCOM operations overview:

![Operations overview](docs/screenshots/08_operations_overview.png)

### Economics and the SLDC

| Economics: who gains under the SuryaSetu flexibility contract | SLDC System View: aggregated demand and evening ramp |
|---|---|
| ![Economics](docs/screenshots/12_economics.png) | ![SLDC view](docs/screenshots/13_sldc_view.png) |

---

## 3. Architecture

![SuryaSetu architecture](docs/screenshots/00_architecture.png)

**How one decision travels.** A household or a mall reviews tomorrow's recommendation → approves, modifies or keeps
its schedule → the engine re-plans every site on the network (a new run ID) → transformer, feeder and substation
loading and the economics update → the DISCOM sees the result per transformer, the SLDC sees only the aggregate.

**Backend and frontend.**
- One FastAPI server, `python -m suryasetu.v3` (`suryasetu/v3/server.py`), serves the API and the single-page web app (`web/v3/`).
- API groups: `/api/s300/*` for the Surya Nagar 300 network, sites, plans, recommendations and finance; `/api/deck/*` for SuryaSetu Grid, the DER-group API and Meena's home in SuryaSetu Home; `/api/product/*` for SuryaSetu Home and Business.
- Roles: a household sees only its own home, a site operator only its own site, the DISCOM only its transformers; admin is read-only. Every household override is written to an audit log; consent is stored per purpose.

---

## 4. Set up and run

### What you need

1. **Python 3.11 or newer** (python.org; on Windows tick "Add python.exe to PATH").
2. **This repository**: `git clone https://github.com/Mav-e-r-ick/SuryaSetu` (everything is on `main`).
3. **The Surya300 data folder**: the folder that contains `manifest.json` and `S300-28-balanced/suryasetu.duckdb`
   (the synthetic town, about 880 MB unzipped). It is not in this repository because of its size: download
   [`Surya300_for_judges.zip`](https://drive.google.com/file/d/1oKxiE4DCAiJEveH0XAL47ojOEVBMd3mX/view?usp=sharing) (737 MB, Google Drive) and unzip it anywhere; it creates a `Surya300` folder,
   which `run_surya300.bat` asks for on the first run. SuryaSetu only reads it. Without it, the demo video and the screenshots
   below show every screen.
4. Optional: **the public data** (CEEW meters, NASA POWER, IEX, Grid-India) for the transformer studies and the earlier
   networks. It is fetched by a script, not stored in the repository, for licence reasons.

### Start (Windows)

Double-click **`run_surya300.bat`**. It finds the Surya300 folder (or asks for it), installs the packages on the
first run and opens **http://127.0.0.1:8097**. Or by hand:

```powershell
py -3 -m pip install -r requirements.txt
$env:SURYASETU_DATA_ROOT = "C:\path\to\Surya300"
py -3 -m suryasetu.v3
```

### Start (macOS / Linux)

```bash
python3 -m pip install -r requirements.txt
export SURYASETU_DATA_ROOT=/path/to/Surya300
./run_surya300.sh            # or: python3 -m suryasetu.v3
```

Then open **http://127.0.0.1:8097**. The app opens on **Surya Nagar 300**.

### Where to click first

1. **Home**: the town and the city network map; toggle *Without / With SuryaSetu*.
2. **SuryaSetu Business**: the mall's bill check and 12-month savings; switch the site to the fertiliser plant.
3. **SuryaSetu Home**: Meena's home on a real meter, her e-car and what she earns; then *Today* for the app walkthrough.
4. **Consumer Portal → Commercial / Industrial**: approve a recommendation and watch the run ID change.
5. **SuryaSetu Grid**: choose *Viewing as → discom4417* for the DISCOM console and work orders, or *lineman4417* for the
   field crew. These demonstration accounts are created when the server starts.
6. **Economics**: who gains under the SuryaSetu flexibility contract.

### Public data and the transformer studies (optional)

```bash
bash data/fetch_data.sh                 # Windows: data\fetch_data.ps1   → data/external/ (git-ignored)
```

The SuryaSetu Grid screens read module runs from `outputs/deck/` (git-ignored, because some runs hold per-home results
derived from the CEEW meters). Create them once with the public data in place:

```bash
python -m suryasetu.deck.transformer_backtest   # DT #4417, one year, with M&V
python -m suryasetu.deck.coordinator            # neighbourhood coordinator (Surya300 cluster)
python -m suryasetu.deck.ev_coordinator         # EV hosting at 5 / 15 / 30 % over OCPP 1.6J
python -m suryasetu.deck.battery                # optional shared battery
python -m suryasetu.deck.backfeed               # LT backfeed and voltage screen
python -m suryasetu.deck.dlms_sim               # DLMS/COSEM meters → MDMS
python -m suryasetu.deck.openadr_e2e            # OpenADR 2.0b VTN → VENs
python -m suryasetu.deck.edge_sim               # edge gateway with the cloud cut
python -m suryasetu.deck.household              # the household view
python -m suryasetu.deck.household_ev           # Meena with an e-car, every day of 2020
```

Each run gets an ID from a hash of its inputs: the same inputs give the same ID.

## Hackathon real-proof build: SuryaSetu Business on its own

The mall and plant workspaces of SuryaSetu Business with their 12-month backtests, the bill check on the MERC
tariff order and the device simulators (Modbus TCP, OCPP 1.6J):

```powershell
run_hackathon.bat                       # or: py -3 tools/hackathon_demo.py
py -3 tools/hackathon_demo.py --check   # end-to-end smoke test, including a fail-safe
```

Guide: [`docs/hackathon/README.md`](docs/hackathon/README.md).

---

## 5. What the prototype shows

All figures are simulated execution; the source run is named on each screen.

| Where | Without SuryaSetu | With SuryaSetu |
|---|---|---|
| Transformer DT #4417 (251 homes, one year): hours above 80 % of rating | 235 h | **80 h** |
| DT #4417: insulation ageing (IEC 60076-7) | 213 h | **167 h** |
| DT #4417: evening peak on alert days | 174 kW | **154 kW** |
| DT #4417 with 30 % EVs: yearly peak | 216 kW, above rating for about 15 h | **180 kW, never above rating** |
| Surya Nagar 300: town peak at the grid substation (28 days) | 31,924 kW | **31,249 kW** |
| Surya Nagar 300: transformers whose own peak drops by more than 0.5 kW | — | **16 of 24** (the others unchanged) |
| Each business optimising alone vs coordinated: new transformer peaks in 28 days | 359 | **0** |
| Cloud cut on every alert day: evening peak held by the edge gateway | 174 kW | **155 kW** (154 kW with the cloud) |
| Meena's home with an e-car (DT #4417, every day of 2020) | charges on arrival, in the evening peak | **₹17 a day (₹523 a month)**: 5.6 kWh a day moved out of 17:00–22:00, 98 % of the charge she asked for delivered by departure |

| Who | Gain under the proposed SuryaSetu flexibility contract (Surya Nagar 300, 28 days) |
|---|---|
| DISCOM | **₹61,626** (₹8.0 lakh a year, payback 0.5 years) |
| Homes and businesses | ₹78,907 |
| SuryaSetu | ₹26,721 |
| **Whole system** | **₹1,63,895** (₹21.4 lakh a year, 5-year NPV ₹34.7 lakh) |

| Business site (12 months, real MERC tariff) | Saving a year (headline) | Measured range (M&V, P10–P90) |
|---|---|---|
| Shopping mall SITE-281 | **₹6.93 lakh** (simulated; inside the measured range) | ₹4.92 – ₹15.79 lakh |
| Fertiliser plant SITE-300 | **₹22.2 lakh** (verified P50; the simulated ₹26.8 lakh lies above the range) | ₹19.7 – ₹24.8 lakh |

The headline is the lower of the simulated saving and the whole-meter verified P50, so it never exceeds what an M&V
check of the same data supports. At the plant the effect is 0.38 % of the bill, finer than a whole-meter model can
resolve; a device meter on the packing line (IPMVP Option B, the pilot's method) reads ₹26.6–27.0 lakh, but in a
simulation that route recovers the true value by construction, so it is not used as evidence.

**Reliability in the challenge's terms** (DT #4417, rules in `suryasetu/reliability.py`, ASSUMED):

| Per home, per year | Without SuryaSetu | With SuryaSetu |
|---|---|---|
| Outage minutes, SAIDI-like (overload trips + expected failure outage) | 144 min | **113 min** (131 customer-hours a year on the transformer) |
| With 30 % EVs: days with an overload interruption | 14 | **0** |
| With 30 % EVs: expected failure outage minutes | 451 min | **232 min** |

Low-income homes, the ownership and O&M model, unit economics per transformer, the sustainability ledger and the
figures that appear in two forms are in [`docs/competition/CHALLENGE_03_EVIDENCE.md`](docs/competition/CHALLENGE_03_EVIDENCE.md),
generated from the runs by `tools/challenge03_evidence.py`.

**Carbon, measured at the margin.** Comparable products (WattTime, ev.energy) measure shifting with a *marginal*
factor, because an average factor overstates the benefit. SuryaSetu now estimates hourly marginal factors from
Grid-India's real 15-minute generation mix (`suryasetu/carbon_marginal.py`, ESTIMATED with ranges):

| Window | Average grid mix | Short-run marginal | Hydro-adjusted marginal |
|---|---|---|---|
| Solar hours, 10:00–16:00 | 0.54 tCO₂/MWh | 0.78 | 0.85 |
| Evening, 17:00–22:00 | 0.72 | 0.57 | 0.93 |

Coal follows midday load and hydro follows evening load, so on today's grid shifting alone saves no CO₂ in the short
run (+1.3 t a year on DT #4417), and SuryaSetu claims none there. The mall is different: it draws 14.1 MWh less a
year and its shift lands in lower-carbon hours, so it avoids 10 t of CO₂ at the CEA average factor and 12.6 t at hourly
marginal factors, with 44 m³ less cooling water at thermal plants. Household shifting turns lower-carbon when the shifted
kWh absorbs solar that would otherwise be curtailed. Rooftop export pushed back through the town's transformers falls 18 %, and a 10-transformer
pilot can detect a 3.7 kW change in the evening peak against an expected 20 kW. Benchmark, measurement plan and method:
[`docs/competition/IMPACT_AND_SUSTAINABILITY.md`](docs/competition/IMPACT_AND_SUSTAINABILITY.md).

Annual figures from the 28-day replay are conditional (× 365 / 28), not a validated forecast. Under the town package's
current ToD tariff, without the contract, the DISCOM's 28-day result is −₹45,711: the contract is what makes it positive.

**Checks on the weak points.** Each point a red-team review raised is tested on the stored runs, and the results are
reported whether they help or not:
- About 20 kW comes off DT #4417's evening peak per alert day (P10 15 kW). The cut holds at 10.6 kW even when homes do
  only 30–70 % of what the plan asks.
- Evening voltage drop on the town's LT banks stays under 1.5 %. A per-bank rebound cap removes all 4 new-peak bank-days.
- Phase imbalance worsens on 4 of 10 banks, so the planner needs each home's phase from the DISCOM's GIS.
- Outage minutes avoided range from 4 to 94 a home a year across seven outage rules.
- The DISCOM and SuryaSetu both gain at any contract rate from ₹0.06 to ₹5.28/kWh.
- The real IEX evening-to-solar price spread has been above the NPV break-even since 2024.
- Counting network losses, the year's net energy turns slightly negative, but short-run CO₂ stays +1.1 t.

Full results: [`docs/competition/GRID_AND_ECONOMICS_CHECKS.md`](docs/competition/GRID_AND_ECONOMICS_CHECKS.md).

---

## 6. Repository map

| Folder | What is in it |
|---|---|
| `suryasetu/v3/` | The product server (`python -m suryasetu.v3`), Surya Nagar 300 integration, finance engine |
| `suryasetu/deck/` | SuryaSetu Grid modules: transformer backtest, coordinator, EV, battery, backfeed, DLMS, OpenADR, edge, household, DISCOM console, DER-group API |
| `suryasetu/` (other) | Forecasting, optimisation, M&V, tariffs, security and roles, the earlier engines |
| `web/v3/` | The web app: `core.js`, `s300.js`, `portal.js` (Home, Consumer Portal), `product.js` and `business.js` (SuryaSetu Home and Business), `deck_grid.js` (SuryaSetu Grid), `citymap.js` (city map), `finance.js` (Economics) |
| `firmware/relay_esp32/` | ESP32 relay firmware (MQTT, local rules, override) |
| `tools/` | Demo scripts, device simulators (Modbus BMS, OCPP charger), data tools |
| `data/catalogue/` | Assumption registers and source catalogues |
| `docs/` | Evidence, methods, data provenance and limitations, indexed in [`docs/README.md`](docs/README.md); `docs/deck/` for the SuryaSetu Grid modules; `docs/screenshots/` |
| `tests/`, `experiments/` | The test suite |

---

## 7. Tests

```bash
python -m pytest -q tests experiments -p no:cacheprovider    # full suite: 1,173 passed, 5 skipped (30–60 min)
python -m pytest -q tests/test_deck_*.py                     # SuryaSetu Grid modules
```

The full suite needs the Surya300 folder and the public data; the SuryaSetu Grid tests skip a study whose run is missing. Browser tests need Playwright with
Chromium (`pip install playwright && playwright install chromium`).

---

## 8. Evidence labels and limitations

Every number on screen carries one of four labels:

| Label | Meaning |
|---|---|
| REAL_PUBLIC | from a public source: CEEW meters, NASA POWER, IEX, MERC tariff, CEA emission factor |
| SYNTHETIC | modelled: the Surya300 sites, devices, EVs and the network |
| SIMULATED_EXECUTION | what the plan does when run in simulation |
| ASSUMED | a stated assumption, listed in the assumption registers |

### Which data is real, and how the larger networks were built

The public household dataset has **84 real smart meters** (CEEW, Mathura and Bareilly, 2020, 15-minute). Everything
larger is built in one of three ways, each labelled:

| Network | How it is built | Label |
|---|---|---|
| Transformer **DT #4417**, 251 homes | The 84 real meters, each used once; the other 167 homes reuse those meters on an earlier day (1–7 days back, picked at random), so each real meter appears about three times. Readings are never scaled or edited. EV and rooftop-solar ownership (15 % of homes each) is assigned. | REAL_PUBLIC profiles, SYNTHETIC assignment |
| Town **Surya Nagar 300**, 300 sites on 24 transformers | Generated for the prototype with a fixed seed (1729): fictional sites, meters and network; synthetic demand, solar and weather. It is **not** made from the 84 meters and holds no real customer. It shows coordination across transformers, not measured savings. | SYNTHETIC |
| The **mall** and the **fertiliser plant** | Sites of the synthetic town. The mall's cooling is a physical model (building and chiller) driven by real NASA POWER weather; both are billed for 12 months on the real MERC tariff | SYNTHETIC sites, REAL_PUBLIC inputs |

Reusing a meter on another day keeps each home's real behaviour but correlates the copies, so the diversity of a real
transformer may differ. The 10-transformer pilot measures it on real customers.

How the synthetic town was generated, part by part: [`docs/DATA_AND_PROVENANCE.md`](docs/DATA_AND_PROVENANCE.md#how-the-synthetic-town-surya-nagar-300-was-generated).
Every equation of both constructions, and a proof that the stored data follows them (36 of 36 checks, including a
value-by-value regeneration from the seed): [`docs/SYNTHETIC_DATA_METHOD.md`](docs/SYNTHETIC_DATA_METHOD.md),
run with `py -3 tools/verify_synthetic_data.py --check`.

Rules the prototype keeps: shifted energy is not saved energy; a reduction in power-purchase cost is not DISCOM profit;
network checks are screens (active power, voltage drop, phase imbalance on an assumed phase assignment), not AC
power flow, and protection is not modelled. The SuryaSetu flexibility contract is a proposed
arrangement, not a tariff in force. Full list: [`docs/ASSUMPTIONS_AND_LIMITATIONS.md`](docs/ASSUMPTIONS_AND_LIMITATIONS.md).

---

## 9. Documentation

| Document | Content |
|---|---|
| [`docs/README.md`](docs/README.md) | Index of the documentation: what to read first, methods, and the engineering record |
| [`docs/integration/STARTUP_GUIDE.md`](docs/integration/STARTUP_GUIDE.md) | Detailed start-up options and the earlier networks |
| [`docs/competition/CHALLENGE_03_EVIDENCE.md`](docs/competition/CHALLENGE_03_EVIDENCE.md) | Challenge 03: outage minutes against a baseline, low-income homes, ownership and O&M, unit economics, sustainability ledger |
| [`docs/competition/GRID_AND_ECONOMICS_CHECKS.md`](docs/competition/GRID_AND_ECONOMICS_CHECKS.md) | Voltage drop, phase imbalance, rebound cap, plan vs plant, kW per event and baselines, outage-rule ranges, contract rate band, price risk, shared storage break-even, losses, diesel and embodied carbon |
| [`docs/competition/IMPACT_AND_SUSTAINABILITY.md`](docs/competition/IMPACT_AND_SUSTAINABILITY.md) | How comparable products measure impact and carbon; marginal CO₂, water, local solar, IEEE 1366 indices, pilot power |
| [`docs/hackathon/README.md`](docs/hackathon/README.md) | SuryaSetu Business: demo script, real vs simulated, backtests |
| [`docs/deck/`](docs/deck/) | SuryaSetu Grid modules: transformer year, neighbourhood, EV, battery, backfeed, DISCOM, standards, household, ESP32 flashing |
| [`docs/platform/FORECASTING_METHODOLOGY.md`](docs/platform/FORECASTING_METHODOLOGY.md) | How the P10 / P50 / P90 forecasts are made and tested |
| [`docs/platform/OPTIMISATION_METHODOLOGY.md`](docs/platform/OPTIMISATION_METHODOLOGY.md) | The optimiser: comfort, process and network limits |
| [`docs/finance/FINANCIAL_MODEL_METHODOLOGY.md`](docs/finance/FINANCIAL_MODEL_METHODOLOGY.md) | The financial engine behind Economics |
| [`docs/DATA_AND_PROVENANCE.md`](docs/DATA_AND_PROVENANCE.md) | Datasets, licences, periods, evidence classes |
| [`docs/API_AND_ARCHITECTURE.md`](docs/API_AND_ARCHITECTURE.md) | Endpoints and data flow |
