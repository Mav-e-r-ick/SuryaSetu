# SuryaSetu: competition-readiness handover (18 Dec 2026)

- **Branch:** `platform/demonstrator`, local only. Nothing pushed or deployed; `main` untouched.
- **Rollback point:** tag `recovery/pre-competition-2026-12-18` (at `d47a359`) and bundle `/home/claude/recovery/suryasetu_pre_competition.bundle`. All earlier recovery tags and bundles are kept.
- **Status:** a demonstration on a hypothetical 300-site network with synthetic data and simulated execution. **It has not been field-validated and is not production-ready.**

## 1. Executive product summary

SuryaSetu is not a demand forecaster. It is the layer that turns many small consumer decisions into a network-aware, measurable flexibility resource. The decisions are things like a household moving an EV charge, an office re-timing water treatment, or a fertiliser plant re-timing a packing line. The demonstration proves the proposition in one place: the **Neighbourhood Flexibility Live Simulation** (`#live/sim`).

The evaluator works through it in this order:
1. Identify the tightest residential transformer, BANK-003.
2. Open its 28 connected homes.
3. Inspect each home's flexible and locked equipment.
4. Read a recommendation, with its reasons, expected effect, constraints, uncertainty and failure conditions.
5. Approve or reject a set of recommendations.
6. Recalculate once.

The engine then re-plans all 300 sites and issues **one new run ID**. The transformer, feeder, substation, DISCOM ledger, SLDC aggregate, scenario comparison and party economics all report that same run.

In the reference demonstration run, nine approvals and one rejection on BANK-003 change the bank as follows. All figures are simulated and compared with the stored-equivalent reference:

| Measure | Before → after |
|---|---|
| Peak loading | 50.8 % → 36.8 % |
| Evening energy | 105.9 → 89.3 kWh |
| Moved energy | 13.8 → 30.2 kWh |

## 2. What was added in this round

| Capability | Where |
|---|---|
| Neighbourhood Flexibility Live Simulation (11 steps, one run ID) | `#live/sim` (new "Live Simulation" button) |
| Substation hero on the landing page ("Move flexible demand. Protect the transformer.") | `#start/welcome` |
| Energy-flow ledger (Sankey): taken out → segment and job → put back | Live Simulation step 9; DISCOM › Flexibility |
| Economics workspace (financial engine) | `#econ/overview`, `#econ/consumer`, `#econ/discom`, `#econ/aggregator`, `#econ/system`, `#econ/assumptions`, `#econ/original`, `#econ/sensitivity`; package method kept at `#econ/portfolio` |
| Architecture and technical differentiation | `#integ/architecture` |
| Security and consent (eight live access probes) | `#integ/security` |
| Red team (nine engine stress runs + 13 verdicts) | `#integ/redteam` |
| Deployment roadmap and pilot acceptance criteria | `#integ/roadmap` |

New API endpoints under `/api/s300`:

| Method | Endpoint | Notes |
|---|---|---|
| GET | `/live/constraints` | |
| GET | `/live/bank/{bank}` | |
| POST | `/live/decide` | Several decisions become one run; planner only |
| GET | `/flow` | |
| GET | `/hero` | |
| GET | `/economics` | |
| GET | `/economics/sensitivity` | |
| GET | `/redteam` | |

Back end: `suryasetu/s300/evaluator.py`. Front end: `web/v3/evaluator.js`.

There are no database changes; the Surya300 package stays read-only and its checksum is unchanged.

**About the earlier graphs.** The Sankey, the substation hero with "How the plan is built", and the network constraint view came back where the Surya300 data supports them. The market-position, curtailment and incentive-budget pages need IEX and Grid-India data that the Surya300 package does not hold. They remain on the earlier networks, which you reach through the header network selector, and are not faked for Surya300.

## 3. Architecture

`#integ/architecture` shows the layers:
- **Field:** none connected.
- **Integration:** sandbox encoders, mocks and designs.
- **SuryaSetu core:**
  - data foundation;
  - forecasting;
  - flexibility inventory;
  - constraint planner;
  - scenario orchestrator;
  - network impact;
  - M&V and settlement.
- **Role-scoped experiences.**
- **Command path:** explicitly empty.

Each decision becomes an engine input. The engine re-plans the sites and aggregates them on coincident 15-minute intervals with losses. The resulting run is cached and activated, and every portal reads that run.

## 4. Technical novelty and differentiation

The forecast is not the novelty. The novelty is the **chain**:
- an asset-level inventory with consent;
- a planner that respects site, process and network limits;
- one scenario identity that carries a household's decision to the transformer, the DISCOM ledger and the SLDC aggregate;
- the economics of every party computed from that same run.

The architecture page lists 11 capabilities, each with its status and a link to where it can be seen. Measurement and verification is **DESIGN**: no metered verification exists in this build. Rebound management is **MONITORED**: rebound is counted, but there is no per-bank cap yet.

## 5. Demonstration script (about 12 minutes)

1. **Landing (1 min).** Show the GRID-001 profile. The change bars show the evening falling and the solar hours rising. Net energy change about −10 kWh/day: shifted, not saved.
2. **Live Simulation (6 min).** Click "Open the Live Simulation".
   - **Step 1.** Say plainly that no bank is overloaded; the constraint is headroom.
   - **Steps 2–5.** BANK-003. Click Modelled Home 63 (EV charger). Read Why, Constraints and Failure conditions.
   - **Step 6.** "Stage approval for all 9 awaiting". Optionally reject one scheduled home.
   - **Step 7.** Recalculate. The run ID changes once.
   - **Steps 8–11.** Point to the bank's peak loading falling, the Sankey (evening → EV, pump, washer → daytime), the comparison table with "Active run" highlighted, and the party ledger.
3. **Economics (3 min).**
   - **Portfolio:** the whole system is positive but the DISCOM is negative. Show the bridge, then move the settlement lever to about 20 %.
   - **Original case:** the 9.4-month deck becomes 14.8 months with physics and real prices, and negative once revenue pass-through is counted.
   - **Sensitivity:** the delivering share drives value.
4. **Trust (2 min).** Red team (communication loss gives zero delivery and zero claim), security probes (all enforced), pilot acceptance criteria.
5. **Reset.** Use "Reset to reference" on the Live Simulation, or the guided tour's Reset.

The earlier 12-step guided demonstration (Consumer → DISCOM → SLDC) is still available from the landing page.

## 6. Commercial model (financial engine, updated 18 Dec 2026)

The economics now come from `suryasetu/s300/finance.py`. The method is in `docs/finance/FINANCIAL_MODEL_METHODOLOGY.md`; all figures are generated in `ECONOMICS.md`. How the engine works:
- **Four accounts:** consumers, aggregator, DISCOM, SLDC.
- **Consolidated account:** transfers are eliminated.
- **Defaults:** consumer incentive ₹0; unsupported benefits held at zero.
- **Labels:** every line carries an evidence class and a TRANSFER or REAL type.

**DISCOM result, per 28 days:**

| Arrangement | Status | DISCOM net |
|---|---|---|
| Package method (before) | superseded | −₹45,711 |
| A · existing ToD tariff, ₹0 incentive | default, calculated | −₹23,656 |
| B · flat retail tariff | conditional tariff sensitivity | +₹1,42,817 |
| C · contracted flexibility service | proposed arrangement | +₹75,158 |
| D · custom tariff | user input | — |

The brief expected +₹1,50,618 for B. The engine gives ₹7,801 less: a flat tariff still lowers consumers' bills because coordinated operation changes their net imported energy.

**Consolidated real value** (scenario A, identical for A, B and C):
- ₹1,63,895 per 28 days, ₹21.36 lakh/yr conditional.
- Capital ₹46.25 lakh; five-year NPV ₹34.74 lakh.

**The earlier ₹22.80 lakh/yr figure** had no double counting: transfers already cancelled. But it included an unsupported SLDC value (₹11,028 per 28 days) and charged hardware to the 67 sites that are not enrolled.

**Why the DISCOM case is hard.** Under the ToD tariff, the DISCOM hands most of its avoided purchase back to consumers as lower bills. It becomes positive only through:
- a tariff that does not pass the whole timing saving through, or
- a contracted service priced below the purchase cost it avoids.

Both need regulatory or contractual approval, and neither is validated.

**Sell first to shopping malls.** A mall saves about ₹1.93 lakh/yr against a ₹16,425 subscription and ₹1.8 lakh implementation, a payback of about 1.05 years (CALCULATED on the ASSUMED tariff). No DISCOM budget is needed. Approach the DISCOM with a platform contract or flexibility service once metered pilot evidence exists.

## 7. Pilot roadmap

| Stage | Period | Scope |
|---|---|---|
| Demonstration | now | this build |
| Pilot | 0–6 months | one DISCOM; a small DT cluster with RDSS meters; read-only MDMS; opt-in single devices; randomised holdout |
| Integration | 6–18 months | OCPP and OpenADR certification; BMS read-only; CIM import; metered settlement |
| Scale | 18–36 months | only if the pilot criteria hold |

There are seven acceptance criteria, listed on `#integ/roadmap`. Their thresholds are to be agreed with the DISCOM.

## 8. Red team summary

See `RED_TEAM.md` and `#integ/redteam`.

**Handled:**
- low participation;
- asset unavailability;
- infeasible schedules;
- consumer overrides;
- communication loss, which falls back to usual operation.

**Partly handled:**
- forecast error (uncalibrated bands).

**Monitored:**
- rebound peaks.

**Not handled:**
- physical delivery and M&V.

**Not modelled:**
- voltage, phase imbalance and protection.

## 9. Limitations

- **Network and data:** the network is hypothetical and the data synthetic. Execution is simulated, and no command reaches any device. Verified physical delivery is unavailable everywhere.
- **Economics:** prices, tariffs, fees and capital costs are package assumptions. Annualisation is 28 days × 365/28, which is conditional.
- **Original case:** its experiment uses one 2020 load day and non-contemporaneous prices. Its annual result was not computed.
- **Roles:** role scoping is enforced per endpoint but has no authentication.
- **Network model:** it gives loading against firm kVA only. There is no voltage, phase or protection model, and the thermal screen is an assumed proxy.
- **Rebound:** counted but not capped per bank.

## 10. Startup and recovery

- **Windows:** double-click `run_surya300.bat`. It opens http://127.0.0.1:8097 on the landing page.
- **Linux/macOS:** `SURYASETU_DATA_ROOT=<Surya300 folder> python -m suryasetu.v3`
- **Reset the demonstration state:** use "Reset to reference" on the Live Simulation, or call `POST /api/s300/demo/reset`.
- **Roll back the code:** `git reset --hard recovery/pre-competition-2026-12-18`, or clone `/home/claude/recovery/suryasetu_pre_competition.bundle`.

## 11. Test evidence

See `TEST_REPORT.md`. The screenshots are in `docs/competition/screenshots/`.
