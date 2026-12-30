# Project overview

## 1. The problem

India's electricity system increasingly has more solar power at midday than it can use, and a shortage in the evening.
Exchange prices reflect this: on most days in the recorded IEX data, solar-hour prices are below evening prices.
Distribution transformers in residential areas carry their highest load in the evening and late at night, when
air conditioners, pumps and EV chargers coincide. Two costs follow:
- the DISCOM buys expensive evening power;
- local transformers and feeders are loaded close to or above their ratings.

## 2. The original idea (October 2026 pitch)

Some household equipment does not need to run at a fixed time:
- a water pump can fill its tank earlier;
- an air conditioner can pre-cool a room within a comfort band;
- an EV can charge at any time before departure.

If enough of this equipment is re-timed into solar hours, a neighbourhood transformer behaves like a "virtual battery".
The DISCOM buys less evening power and the transformer is relieved.

The pitch (`docs/original_pitch/SuryaSetu_YuvaYodha_2026.pptx`) estimated 45 kW of flexibility per 250 kVA transformer,
a 25 % evening-peak cut, ₹1.65 lakh a year of gross value and a payback of about nine months on ₹1.2 lakh of hardware.
`BUSINESS_CASE.md` preserves those figures and sets them beside the evidence.

## 3. How the prototype evolved

| Phase | What was built | What it showed |
|---|---|---|
| Prototype, October 2026 | DT #4417 replay: 251 modelled homes from 84 CEEW meters, 15-minute re-planning, DER API, OpenADR and OCPP messages, relay firmware, household and lineman views | The direction holds, but recorded homes have much less shiftable load than assumed (about 0.076 kW instead of 0.3 kW). Most of the modelled peak cut comes from EVs. |
| Stages 1–4E, November 2026 | Measurement and verification rules, a synthetic three-transformer feeder, feeder optimisation, forecasting, fallback objectives | Transformer-level verification is valid only for day-ahead committed events. An earlier verification claim was withdrawn. Forecasting and objective variants were tested; none was promoted without review. |
| Stages 11–11E, Nov–Dec 2026 | A representative synthetic city: substation, feeders, 408 homes, hospital, industry, commerce, water pumping, EV depot, BESS; reliability, customer choice, economics; complete-city joint optimisation | Value concentrates in facilities with large inventories. The price-optimal schedule creates a new substation peak and can compromise hospital restoration. No whole-city commercial profit is demonstrated. |
| Product website, December 2026 | One website over both datasets: operations, Simulation Studio, planner, impact, evidence | Every figure comes from a backend run or the recorded replay, with evidence labels |
| Stage 12 | Renewable and market layer: DAM, G-DAM and RTM position, renewable absorption, flexibility vs BESS, adoption, non-delivery | Market-position benefit is separated from procurement-cost reduction. Trading profit is not computed. Non-delivery can turn the benefit negative. |
| Stage 13 | Customer-led flexibility and feasibility-first operation | A feasible plan exists only with an assumed 88 % participation. Customer decisions change the backend run. |
| Stage 14 (uncommitted) | Historical transformer evidence audit | No physical transformer can be identified. The system is classified as a historical-data-driven representative simulation (class 3). |

## 4. Product architecture

```
 Customers (modelled)          Network (synthetic)            Markets (recorded prices, assumed contracts)
 AC, pumps, EVs, facilities    SS-1 → PF-1/2/3 → FDR-01 →      DAM, G-DAM, RTM; contracted solar and
 decisions: accept / decline   DT-01/02/03; BESS-1; TIE-12     conventional block
          \                           |                                /
           \                          |                               /
            ──────────►  Joint optimisation (feasibility first)  ◄────
                         network → service → energy → cost
                                      |
                    Plan status (10 checks) · run ID · results
                                      |
     Customer app · DISCOM view · Studio · Impact · Renewable & market · Evidence
```

Software: Python (NumPy, SciPy/HiGHS, pandas), FastAPI backend, plain JavaScript frontend with Chart.js. See
`API_AND_ARCHITECTURE.md`.

## 5. Current position

SuryaSetu is a working **decision-support prototype**. It runs a joint optimisation on a historical-data-driven
representative distribution network and shows the consequences for the network, procurement, customers and carbon on
consistent pages. Its classification is **historical-data-driven representative distribution-network simulation**.

**Not yet demonstrated:**
- a physical transformer twin;
- live control;
- real customer participation;
- a utility deployment.

**What a pilot would need to measure:**
- real flexible load per home;
- participation and delivery rates;
- transformer-side loading for calibration;
- the price spread over a full year.

The README's limitations section and `docs/competition/` give the current status of each capability and its evidence.
