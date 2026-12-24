# SuryaSetu

**Distribution-level flexibility planning: moving flexible household and facility demand into solar hours within
network limits.**

Yuva Yodha Energy Tech Hackathon 2026 (Schneider Electric) · Challenge 03, Grid reliability · Team Aura, IIT Mandi

> **Status.** SuryaSetu is a simulation and decision-support prototype. It runs on a **historical-data-driven
> representative distribution-network simulation**: household loads are recorded CEEW smart-meter profiles, while the
> network, appliances, participation, contracts and costs are modelled or assumed. It is not a real city or a DISCOM
> network, it has no live connection or physical relay, and it has not been deployed. See
> [`docs/submission/PROJECT_STATUS_REGISTER.md`](docs/submission/PROJECT_STATUS_REGISTER.md).

## Hackathon real-proof build (Dec 2026)

**SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION.** The Business (mall) workspace, rebuilt so that every number can
be traced:
- **Tariff:** the official MERC TPC-D tariff order, cited by page and table. A worked bill is reproduced to the paisa.
- **Optimiser:** one optimiser with a P90 demand guard.
- **Forecasts:** P10 / P50 / P90, with coverage reported.
- **Backtest:** 12 months with placebo-calibrated M&V. Shifted, avoided, demand and ToD effects are kept apart.
- **Devices:** Modbus TCP and OCPP 1.6J, driven against local simulators, with a tested fail-safe.
- **Roles:** an operator sees only its own mall; admin is read-only.

```
run_hackathon.bat                       # Windows; or: py -3 tools/hackathon_demo.py
py -3 tools/hackathon_demo.py --check   # end-to-end smoke test, incl. a live fail-safe
```

Start at [`docs/hackathon/README.md`](docs/hackathon/README.md). The other entry points:
- [5-minute demo script](docs/hackathon/DEMO_SCRIPT.md);
- [real vs simulated](docs/hackathon/REAL_VS_SIMULATED.md);
- [backtest results](docs/hackathon/BACKTEST_RESULTS.md) (mall), [home](docs/hackathon/BACKTEST_HOME.md) and [plant](docs/hackathon/BACKTEST_INDUSTRY.md);
- [home and plant (WP11)](docs/hackathon/WP11_HOME_INDUSTRY.md);
- [assumptions](docs/hackathon/ASSUMPTIONS.md);
- [limitations](docs/hackathon/LIMITATIONS.md).

Headline (one synthetic mall, FY2025-26): verified saving ₹4.92 / ₹10.44 / ₹15.79 lakh (P10 / P50 / P90). The
simulated true saving is ₹6.93 lakh (1.18 % of the bill), inside that range, and the placebo test passes. These are
not measured savings of a real mall. Home, DISCOM and SLDC stay available under *Future modules*.

## Surya Nagar 300 (18 Dec 2026): the default demonstration network

The product now opens on **Surya Nagar 300**, a hypothetical network from the Surya300 data foundation:

- 280 homes, 10 malls and 9 offices;
- one integrated ammonia–urea fertiliser facility;
- 112 PV installations (18,059.5 kWp);
- 3 stations, 11 feeders and 24 banks;
- 15-minute data for 2–29 March 2026.

**Windows:** double-click `run_surya300.bat`. It locates the Surya300 folder, or asks for it, then opens http://127.0.0.1:8097. You can also run it directly:

```
set SURYASETU_DATA_ROOT=C:\...\02_DATA_FOUNDATION\Surya300
python -m suryasetu.v3
```

How it works:

- **Read-only data.** The application reads the package read-only (DuckDB/Parquet). It executes new scenarios with the package's own documented method, which reproduces the stored run exactly (DISCOM −₹45,711.42 is computed, not hard-coded).
- **One run end to end.** One run ID carries the result from site to bank, feeder, substation, DISCOM, SLDC and the stakeholder accounts.
- **Earlier networks stay.** The Final city, V3.2 SS-A and the cement case are still available in the header's Network selector.

Docs:

- [`docs/integration/HANDOVER.md`](docs/integration/HANDOVER.md)
- [`docs/integration/STARTUP_GUIDE.md`](docs/integration/STARTUP_GUIDE.md)
- [`docs/integration/SURYA300_INTEGRATION_AUDIT.md`](docs/integration/SURYA300_INTEGRATION_AUDIT.md)

## Platform demonstrator (Dec 2026)

A working product layer built around the engine below:

- six personas: household, commercial, industrial, DISCOM, SLDC, admin;
- site onboarding and equipment registration;
- a settlement-exact MILP scheduler;
- recommendations with approvals and standing permissions;
- an eight-step **simulated** automation pipeline;
- DISCOM and SLDC (informational) views;
- a DT-01 end-to-end run with 150 households modelled from the 84 real meters.

```
python -m suryasetu.platform.demo      # end-to-end DT-01 run
python -m suryasetu.platform.app       # http://127.0.0.1:8096  (or run_platform.bat / run_platform.sh)
```

**Windows: double-click `run_v3.bat`** (finds Python, downloads the public data on first run, opens http://127.0.0.1:8097). Recovery notes: [`docs/recovery/HANDOVER.md`](docs/recovery/HANDOVER.md).

**V3.2 — the original proposition end to end:** every distribution transformer as a neighbourhood virtual battery.
One integrated run coordinates 408 modelled homes plus the reference home on DT-01/02/03 (Final city LP, hard
transformer and feeder limits), adds the mall and cement unit at their HT connections, and carries the result through
feeders, substation, DISCOM, SLDC (informational) and a reconciled stakeholder ledger, with one run ID. Start with
Simulation Studio › ★ Household → grid value. Notes: [`docs/v3_2/HANDOVER.md`](docs/v3_2/HANDOVER.md); audit:
[`docs/v3_2/PRODUCT_INTEGRATION_AUDIT.md`](docs/v3_2/PRODUCT_INTEGRATION_AUDIT.md).

**V3 (17 Dec 2026)**: one product at `python -m suryasetu.v3` (http://127.0.0.1:8097) in the SuryaSetu design system, with residential, 6 commercial and 6 industrial facility models built from a 54-entry equipment and process library, a multi-substation network view, six guided demonstration journeys, a forecast benchmark against simple baselines and a source register of Indian data. Handover: [`docs/v3/README.md`](docs/v3/README.md).

**V2 (17 Dec 2026)** adds a [Demo Studio](docs/v2/V2_DEMONSTRATION_GUIDE.md) at `/demo-studio` (one day, step by
step, with weather, demand, approval, tariff and failure controls driving the real engines), a "Tomorrow" view with
modify-time, a multi-DT DISCOM view on a three-DT feeder computed by the unchanged feeder engine, an MDMS adapter in
demonstration mode, API keys, admin views and a pricing calculator with no built-in prices. V2 docs:
[`docs/v2/README.md`](docs/v2/README.md).

Documentation, limitations and the handover report: [`docs/platform/README.md`](docs/platform/README.md). The engine,
the judge run and the stored results below are unchanged.

## 1. The problem

India increasingly has surplus solar power at midday and a shortage in the evening. On most days in the recorded IEX
data, solar-hour prices are below evening prices. Residential distribution transformers and feeders peak in the evening
and late at night, when air conditioners, pumps and EV chargers coincide. DISCOMs therefore buy expensive evening
power, and local network assets run close to or above their ratings.

## 2. The proposed solution

Some equipment does not need to run at a fixed time: a pump can fill its tank earlier, an air conditioner can pre-cool
within a comfort band, and an EV can charge at any time before departure. SuryaSetu does four things:
- **identifies** this flexibility;
- **recommends** schedules to customers;
- **coordinates** the accepted schedules in one optimisation that respects every network limit;
- **measures** the effect on the network, on procurement, on customers and on emissions.

## 3. System architecture

```
Customers (modelled devices, decisions) ─┐
Network (synthetic hierarchy, limits) ───┼─► Joint LP, feasibility first:  network → service → energy → cost
Markets (IEX prices, assumed contracts) ─┘            │
                                         Plan status (10 checks) · run ID
                                                      │
        FastAPI backend (suryasetu/experiments/fullsite/server.py) ──► website (web/suryasetu/)
```

Details: [`docs/API_AND_ARCHITECTURE.md`](docs/API_AND_ARCHITECTURE.md).

## 4. Main capabilities

| Capability | Where |
|---|---|
| Representative synthetic network: substation, 3 primary feeders, residential feeder, 408 homes, 5 facilities, BESS, restoration tie | Simulation Studio → City & Grid Explorer |
| Joint optimisation of households, facilities and battery, standard or feasibility-first | Flexibility planner; Simulation Studio |
| Ten-check plan status: FEASIBLE or NO FEASIBLE PLAN with a diagnostic | Customer & plan → Feasibility & plan |
| Customer app for a modelled household: equipment, advice, accept / decline / another window, rewards | Customer & plan → Customer app |
| DAM, G-DAM and RTM market position, renewable absorption, flexibility vs BESS | Renewable & market A–E |
| Eleven non-delivery scenarios with network re-checks | Renewable & market E; DISCOM view |
| Energy, network, economic, customer and carbon impact of the active run | Impact & performance |
| Original pitch figures beside the evidence | Impact & performance → Original pitch vs evidence |
| Recorded DT #4417 prototype replay (kept separate) | Operations, with the site selector |

## 5. Data sources

| Data | Source | Class |
|---|---|---|
| Household load, 84 meters, 2020, 15 min | CEEW smart-meter data, Mathura and Bareilly (Harvard Dataverse doi:10.7910/DVN/GOCHJH) | Recorded; CC0 1.0 (public domain), verified on Harvard Dataverse on 14 Dec 2026. As a privacy courtesy the website shows no single-household series in public-safe mode |
| Weather | NASA POWER | Recorded (reanalysis) |
| Market prices | IEX DAM, G-DAM, RTM, 2023–2025 | Recorded; curves kept internal |
| Generation mix | Grid-India 15-minute data, 2025–2026 | Recorded |
| Emission factor | CEA CO₂ baseline database v21, 0.710 tCO₂/MWh | Official statistic |
| Network, appliances, participation, contracts, tariffs, costs | Project configuration | Synthetic or assumed |

Inputs are joined by calendar date and are not contemporaneous. Full register:
[`docs/DATA_AND_PROVENANCE.md`](docs/DATA_AND_PROVENANCE.md).

## 6. Install and run

```bash
python -m pip install -r requirements.txt       # Python 3.10+
bash data/fetch_data.sh                         # fetches the public data into data/external/ (git-ignored)
python tools/fullsite_serve.py --public-safe    # then open http://127.0.0.1:8095
```

The third-party data are not redistributed in this repository, for licence reasons, and must be obtained with
`data/fetch_data.sh`. The CEEW, IEX and Grid-India copies come from public GitHub repositories named in that script.
Check each primary source's terms before publishing any figure derived from them.

### Run it in the browser with GitHub Codespaces (no installation)

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/Mav-e-r-ick/SuryaSetu)

Click the button, then **Create codespace**. The first start installs the packages and fetches the public data (about
5–10 minutes); the website then opens by itself on port 8095. If it does not, open the **Ports** tab and click the globe
icon next to port 8095. Stop the codespace when you finish (GitHub → Codespaces → Stop) to save free hours.

### Online demonstration

The same website can run as a Hugging Face Space (free CPU tier). `deploy/huggingface/` holds the two files the Space
needs; the Space clones this repository and fetches the public data when it builds. Allow a few minutes for the first
build. It runs with `--public-safe`.

## 7. Example demonstration

1. **Customer & plan → Customer app → Start Stage 13 plan.** Runs the feasibility-first plan with 88 % of eligible homes
   enrolled (an ASSUMED SCENARIO). Run `435bc0ee21aaf4c7`, FEASIBLE.
2. **Advice → Water pump → Accept.** The backend re-optimises the whole site. Run `2bdbb2a7df23e367`, FEASIBLE.
3. **Read the result on each page for the same run:**

| Measure | Result |
|---|---|
| FDR-01 overload | 93.3 → 0.0 kWh |
| SS-1 evening peak | 1,776 → 1,629 kW |
| Energy | 1,610 kWh shifted; net +1.7 kWh |
| Procurement-cost reduction | ₹4,073/day |
| Market-position benefit | ₹4,632/day (assumed portfolio) |
| Carbon | +1.2 kg (average factor) or −147 kg CO₂/day (time-specific) |

4. **DISCOM view → R25 or ACCEPT_FAIL.** With low delivery the overload returns: 65.6 kWh at R25, 93.3 kWh with
   accept-but-fail.

Script: [`docs/judge/JUDGE_DEMO_SCRIPT.md`](docs/judge/JUDGE_DEMO_SCRIPT.md). Backend-generated values:
[`docs/judge/DEMO_RESULTS.md`](docs/judge/DEMO_RESULTS.md) (`python tools/judge_demo.py`).

## 8. Tests

```bash
python -m pytest -q tests                        # full suite; needs data/external/
python -m pytest -q tests/test_stage13.py        # customer feasibility
python -m pytest -q tests/test_remarket.py       # renewable and market layer
```

Browser tests need Playwright with Chromium (`pip install playwright && playwright install chromium`). Results of the
release run are in [`RELEASE_NOTES.md`](RELEASE_NOTES.md).

## 9. Known limitations

- The network is synthetic. No physical transformer is identified, and no household is mapped to a transformer.
- The 84 CEEW profiles are repeated across homes. Appliance behaviour is modelled, not metered.
- The demonstration's 88 % participation is an assumed scenario. Below it, FDR-01 still overloads.
- One reference day, with prices from a different year. No annual value, NPV or trading profit is computed.
- No AC power flow, voltage or protection model.
- Carbon estimates are average-factor or time-specific, not marginal. Avoided curtailment is not computed.
- The original pitch's per-transformer and national figures are hypotheses. See
  [`docs/BUSINESS_CASE.md`](docs/BUSINESS_CASE.md).

Full list: [`docs/ASSUMPTIONS_AND_LIMITATIONS.md`](docs/ASSUMPTIONS_AND_LIMITATIONS.md).

## 10. Documentation

| Document | Content |
|---|---|
| [`docs/PROJECT_OVERVIEW.md`](docs/PROJECT_OVERVIEW.md) | Idea, evolution, architecture, current position |
| [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) | Households, network, flexibility, optimisation, procurement, renewables, participation, incentives, carbon |
| [`docs/RESULTS_AND_FINDINGS.md`](docs/RESULTS_AND_FINDINGS.md) | Experiments, including negative results |
| [`docs/BUSINESS_CASE.md`](docs/BUSINESS_CASE.md) | Original business case and the evidence since |
| [`docs/DATA_AND_PROVENANCE.md`](docs/DATA_AND_PROVENANCE.md) | Datasets, licences, periods, evidence classes |
| [`docs/ASSUMPTIONS_AND_LIMITATIONS.md`](docs/ASSUMPTIONS_AND_LIMITATIONS.md) | Assumptions and unsupported capabilities |
| [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) | Using the website |
| [`docs/API_AND_ARCHITECTURE.md`](docs/API_AND_ARCHITECTURE.md) | Frontend, backend, endpoints, data flow |
| [`docs/judge/`](docs/judge/) | Demonstration script, scenario, results, limitations, screenshots |
| [`docs/submission/`](docs/submission/) | Status register, publication review, readiness report |
| [`RELEASE_NOTES.md`](RELEASE_NOTES.md) | Submission version, tests, commits |
| `docs/STAGE*.md` and other reports | Detailed stage reports, kept unchanged |
| [`RESULTS.md`](RESULTS.md) | October 2026 prototype claims ledger (generated) |
| [`docs/PROTOTYPE_README_OCT2026.md`](docs/PROTOTYPE_README_OCT2026.md) | The October 2026 prototype README (historical) |
