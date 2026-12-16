# SuryaSetu

**Distribution-level flexibility planning: moving flexible household and facility demand into solar hours within
network limits.**

Yuva Yodha Energy Tech Hackathon 2026 (Schneider Electric) · Challenge 03, Grid reliability · Team Aura, IIT Mandi

> **Status.** SuryaSetu is a simulation and decision-support prototype. It runs on a **historical-data-driven
> representative distribution-network simulation**: household loads are recorded CEEW smart-meter profiles, while the
> network, appliances, participation, contracts and costs are modelled or assumed. It is not a real city or a DISCOM
> network, it has no live connection or physical relay, and it has not been deployed. See
> [`docs/submission/PROJECT_STATUS_REGISTER.md`](docs/submission/PROJECT_STATUS_REGISTER.md).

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
