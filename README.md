# SuryaSetu

**Every distribution transformer as a neighbourhood battery: SuryaSetu moves flexible demand (pumps, geysers, AC
pre-cooling, EV charging, plant processes) into solar hours, transformer by transformer, within network limits.**

Yuva Yodha Energy Tech Hackathon 2026 (Schneider Electric) · Challenge 03, Grid reliability · Team Aura, IIT Mandi

> **Prototype.** Everything below is what the prototype shows. It runs on real public data (CEEW smart meters, NASA POWER
> weather, IEX prices, the MERC tariff order) and on a hypothetical town, **Surya Nagar 300**, with synthetic sites and
> **simulated execution**: no utility, SLDC or device is connected. A real deployment will give different numbers.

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
| **SuryaSetu Home** | households | Live use and solar, tomorrow's plan ("charge your EV 10:00–14:00"), approve / modify / keep my schedule, devices, savings, reports | **Future modules → SuryaSetu Home** (`#home/today`) |
| **SuryaSetu Business** | malls, offices, hotels, cold stores, plants (commercial & industrial) | Portfolio of sites, bill check on the real MERC tariff, tomorrow's plan, approvals, 12-month savings with M&V, real vs simulated, devices (Modbus, OCPP) | **SuryaSetu Business** (`#biz/overview`) |
| **Consumer Portal: Residential, Commercial, Industrial** | one site of each kind in the town | Each site's workspace: energy flow, building systems or plant process, tomorrow's plan, recommendations with approval, an Energy Assistant that answers only from the site's own plan | **Consumer Portal** (`#customer/home`, `#customer/commercial`, `#customer/industrial`) |
| **SuryaSetu Grid** | DISCOM engineer, lineman, household | DISCOM console (heat-map → alert → plan → dispatch → result → settlement), lineman work orders, DISCOM business case, transformer year, neighbourhood coordinator, EV coordinator, standards and edge, the household view with WhatsApp / IVR | **SuryaSetu Grid** (`#deck/overview`) |
| **DISCOM Operations** | DISCOM planning | City & Grid Explorer, transformer, feeder, flexibility, demand and procurement, customer portfolio | **Future modules → DISCOM Operations** (`#ops/overview`) |
| **SLDC System View** | state load despatch | Aggregated demand, net load and evening ramp, flexibility by portfolio; no household data | **Future modules → SLDC System View** (`#sldc/system`) |
| **Economics** | DISCOM, investors, judges | Who gains: consumers, SuryaSetu, the DISCOM and the whole system, under the SuryaSetu flexibility contract | **Economics** (`#econ/overview`) |
| **Planning & analysis, Live Simulation** | analysts | Scenarios and stress cases, flexible jobs, run batch, impact, renewable and market studies | header menus |

**How SuryaSetu is sold.** The **DISCOM** is the paying customer: it buys delivered evening flexibility under the
SuryaSetu flexibility contract (₹3 for each kWh removed from the 17:00–22:00 peak, settled weekly on the meters) and
SuryaSetu passes 80 % of it to the homes and sites that delivered it. Malls, offices and plants can also subscribe to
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

![SuryaSetu Home](docs/screenshots/04_suryasetu_home.png)

### SuryaSetu Business (commercial and industrial sites)

The portfolio view covers the mall, the office and the fertiliser plant; each site has its bill check, plan and savings.

![SuryaSetu Business](docs/screenshots/05_suryasetu_business.png)

### Consumer Portal: commercial and industrial workspaces

| Commercial: a shopping mall moving its EV chargers into solar hours | Industrial: a fertiliser plant moving its packing line |
|---|---|
| ![Commercial workspace](docs/screenshots/06_commercial_workspace.png) | ![Industrial workspace](docs/screenshots/07_industrial_workspace.png) |

### SuryaSetu Grid (DISCOM, lineman, household)

| Overview: what one transformer gains | DISCOM console: heat-map and day-ahead overload alert |
|---|---|
| ![SuryaSetu Grid](docs/screenshots/09_suryasetu_grid.png) | ![DISCOM console](docs/screenshots/10_discom_console.png) |

| Household view: Meena's plan, consent, one-tap override, WhatsApp / IVR | DISCOM operations overview |
|---|---|
| ![Household view](docs/screenshots/11_household_meena.png) | ![Operations overview](docs/screenshots/08_operations_overview.png) |

### Economics and the SLDC

| Economics: who gains under the SuryaSetu flexibility contract | SLDC System View: aggregated demand and evening ramp |
|---|---|
| ![Economics](docs/screenshots/12_economics.png) | ![SLDC view](docs/screenshots/13_sldc_view.png) |

---

## 3. Architecture

```mermaid
flowchart LR
  subgraph CONSUMER["Consumer side"]
    H["SuryaSetu Home<br/>households"]
    B["SuryaSetu Business<br/>malls, offices, plants"]
    CP["Consumer Portal<br/>residential / commercial / industrial"]
    CH["WhatsApp / IVR<br/>simulated"]
  end
  subgraph CORE["SuryaSetu engine"]
    F["Forecast<br/>P10 / P50 / P90, 96 blocks a day"]
    O["Optimiser<br/>within comfort, process and network limits"]
    C["Transformer coordinator<br/>no new peak on any bank"]
    MV["M&V and settlement<br/>baseline + placebo, no-loss credit"]
    R["Run record<br/>one run ID, evidence labels"]
  end
  subgraph GRID["Grid side"]
    G["SuryaSetu Grid<br/>DISCOM console, lineman, business case"]
    OP["DISCOM Operations<br/>City & Grid Explorer"]
    S["SLDC System View<br/>aggregate only"]
    E["Economics<br/>flexibility contract"]
  end
  subgraph FIELD["Field and standards (simulated locally)"]
    M["Smart meters<br/>DLMS/COSEM, IS 15959 → MDMS"]
    EV["EV chargers<br/>OCPP 1.6J"]
    RL["Relays and edge gateway<br/>MQTT, ESP32 firmware, offline rules"]
    AD["OpenADR 2.0b<br/>VTN → VENs"]
    API["DER-group API<br/>OpenAPI, for ADMS / DERMS"]
  end
  subgraph DATA["Data"]
    D1["Surya300 package<br/>DuckDB / Parquet, read-only"]
    D2["CEEW meters, NASA POWER,<br/>IEX prices, MERC tariff"]
  end
  H -->|approve / modify / override| O
  B -->|approve / modify| O
  CP -->|approve / modify| O
  CH -->|1 run now · 2 keep plan · 3 pause| O
  D1 --> F
  D2 --> F
  F --> O --> C --> R
  R --> G
  R --> OP
  R --> S
  R --> E
  C -->|dispatch| AD
  C -->|dispatch| EV
  C -->|dispatch| RL
  M -->|interval data| MV
  MV --> E
  G <--> API
```

**How one decision travels.** A household or a mall reviews tomorrow's recommendation → approves, modifies or keeps
its schedule → the engine re-plans every site on the network (a new run ID) → transformer, feeder and substation
loading and the economics update → the DISCOM sees the result per transformer, the SLDC sees only the aggregate.

**Backend and frontend.**
- One FastAPI server, `python -m suryasetu.v3` (`suryasetu/v3/server.py`), serves the API and the single-page web app (`web/v3/`).
- API groups: `/api/s300/*` for the Surya Nagar 300 network, sites, plans, recommendations and finance; `/api/deck/*` for SuryaSetu Grid, the household view and the DER-group API; `/api/product/*` for SuryaSetu Home and Business.
- Roles: a household sees only its own home, a site operator only its own site, the DISCOM only its transformers; admin is read-only. Every household override is written to an audit log; consent is stored per purpose.

---

## 4. Set up and run

### What you need

1. **Python 3.11 or newer** (python.org; on Windows tick "Add python.exe to PATH").
2. **This repository**: `git clone https://github.com/Mav-e-r-ick/SuryaSetu` and check out the `hackathon/real-proof` branch.
3. **The Surya300 data folder**: the folder that contains `manifest.json` and `S300-28-balanced/suryasetu.duckdb`. It is
   distributed with the submission, not in this repository. SuryaSetu only reads it.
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
3. **Future modules → SuryaSetu Home**: a household's day and its EV recommendation.
4. **Consumer Portal → Commercial / Industrial**: approve a recommendation and watch the run ID change.
5. **SuryaSetu Grid**: choose *Viewing as → discom4417* for the DISCOM console and work orders, or *meena4417* for the
   household view. These demonstration accounts are created when the server starts.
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
```

Each run gets an ID from a hash of its inputs: the same inputs give the same ID.

## Hackathon real-proof build: SuryaSetu Business on its own

The mall, home and plant workspaces of SuryaSetu Business with their 12-month backtests, the bill check on the MERC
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

| Who | Gain under the SuryaSetu flexibility contract (Surya Nagar 300, 28 days) |
|---|---|
| DISCOM | **₹61,626** (₹8.0 lakh a year, payback 0.5 years) |
| Homes and businesses | ₹78,907 |
| SuryaSetu | ₹26,721 |
| **Whole system** | **₹1,63,895** (₹21.4 lakh a year, 5-year NPV ₹34.7 lakh) |

| Business site (12 months, real MERC tariff) | Simulated saving | Measured range (M&V, P10–P90) |
|---|---|---|
| Shopping mall SITE-281 | ₹6.93 lakh a year | ₹4.92 – ₹15.79 lakh |
| Fertiliser plant SITE-300 | ₹26.8 lakh a year | ₹19.7 – ₹24.8 lakh |

Annual figures from the 28-day replay are conditional (× 365 / 28), not a validated forecast.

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
| `docs/` | Method, results, data provenance, limitations; `docs/deck/` for the SuryaSetu Grid modules; `docs/screenshots/` |
| `tests/`, `experiments/` | The test suite |

---

## 7. Tests

```bash
python -m pytest -q tests experiments -p no:cacheprovider    # full suite: 1,162 passed, 5 skipped (about 35 min)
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

Rules the prototype keeps: shifted energy is not saved energy; a reduction in power-purchase cost is not DISCOM profit;
network checks are active-power screens, not AC power flow. The SuryaSetu flexibility contract is a proposed
arrangement, not a tariff in force. Full list: [`docs/ASSUMPTIONS_AND_LIMITATIONS.md`](docs/ASSUMPTIONS_AND_LIMITATIONS.md).

---

## 9. Documentation

| Document | Content |
|---|---|
| [`docs/integration/STARTUP_GUIDE.md`](docs/integration/STARTUP_GUIDE.md) | Detailed start-up options and the earlier networks |
| [`docs/hackathon/README.md`](docs/hackathon/README.md) | SuryaSetu Business: demo script, real vs simulated, backtests |
| [`docs/deck/`](docs/deck/) | SuryaSetu Grid modules: transformer year, neighbourhood, EV, battery, backfeed, DISCOM, standards, household, ESP32 flashing |
| [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) | Households, network, flexibility, optimisation, procurement, carbon |
| [`docs/DATA_AND_PROVENANCE.md`](docs/DATA_AND_PROVENANCE.md) | Datasets, licences, periods, evidence classes |
| [`docs/API_AND_ARCHITECTURE.md`](docs/API_AND_ARCHITECTURE.md) | Endpoints and data flow |
| [`docs/README_HISTORY.md`](docs/README_HISTORY.md) | The earlier README: build history, earlier networks and demonstrators |
