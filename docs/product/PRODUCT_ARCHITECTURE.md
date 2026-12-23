# SuryaSetu Home & SuryaSetu Business — product architecture

Two products on one engine. **SuryaSetu Home** is a mobile-first household app (Today, My Energy, My Plan, My Devices,
Savings, Reports, Settings). **SuryaSetu Business** is a facility app with a portfolio selector (Overview, Energy
Performance, Tomorrow's Plan, Equipment & Flexibility, Recommendations, Cost & Savings, Reports, Site Settings).
Both share onboarding, the equipment catalogue, the planner, the command service, consent and audit.

```
browser (web/v3/product.js)  ──X-SuryaSetu-Account──▶  /api/product/*  (suryasetu/product/api.py)
                                                          │
            ┌─────────────────────────────────────────────┼──────────────────────────────┐
            ▼                         ▼                    ▼                              ▼
   store.py (accounts,      service.py (screens,     planner.py (site MILP,        commands.py (11-step
   sites, consent, audit)   savings, reports,        HiGHS via scipy.milp)         sequence, adapters,
            │               assistant)  │             catalogue.py, tariff.py       timeout/retry/stop)
            ▼                           ▼
   var/product/accounts/*.json   Surya300 package (read-only)  ·  customer uploads (CSV / bill)
```

## Data model and provenance
- Units: kW, kWh, kVA, °C, INR, IST; 15-minute slots (96 a day).
- Every site carries `data_sources` with status, interval, last update, quality, missing intervals, import/export
  and provenance. Labels: **SIMULATED** (Surya300 demonstration data), **CUSTOMER UPLOAD**, **CUSTOMER ENTERED** (bills).
  The smart-meter source is shown as **NOT CONNECTED**; `data/connect` returns NOT AVAILABLE. Missing intervals are counted, never filled.
- Demonstration accounts: `ACC-HOME-DEMO` (SITE-001) and `ACC-BIZ-DEMO` (SITE-281 mall, SITE-291 office, SITE-300 plant).
  The replay "today" is 2026-03-26 (IST clock applied); tomorrow is 2026-03-27.

## Forecast and uncertainty
- Demonstration sites use the package's q10/q50/q90 demand and solar.
- Uploaded sites use the spread of the same weekday over up to four weeks. Solar is ESTIMATED from the system size,
  with a wide band and no weather feed.
- The plan is optimised on q50. The site limit is checked on the stressed case (q90 demand, q10 solar), and the
  saving is also reported for that case.
- No accuracy claim is made from synthetic data.

## Planner
- Mixed-integer programme per site and day (`planner.plan`). Variables: import, export, billed peak, a penalised
  over-limit slack and each planned asset's power. The asset models are listed in the methodology document.
- Objective: energy cost minus export credit, plus a daily share of the demand charge, wear cost and small comfort or
  start-time penalties.
- The MIP gap is 0.2 % with a 10 s time limit. A time-limited solve is reported as "best plan found within the time
  limit", not as optimal.
- If the combined programme is infeasible, every asset keeps its usual schedule and a note explains this.
- Savings are attributed marginally: the bill with only that asset returned to its usual schedule, minus the plan
  bill. Each attribution is split into an energy part and a demand-charge part. The demand-charge part is flagged
  because it is realised only if tomorrow would set the month's maximum demand.

## Workflow and states
- The 15 states are fixed in `catalogue.STATES`: Not connected, Connected but monitoring only, Eligible for
  scheduling, Available for flexibility, Recommended, Awaiting approval, Approved, Scheduled, Command sent, Command
  acknowledged, Action observed, Unavailable, Rejected, Manually overridden, Failed safely.
- Customer actions: approve, approve all safe, modify (start hour from feasible options only), keep usual
  (reject), undo, pause automation, emergency stop.
- "Safe" means class A or D, or class B under pre-cool only (never a cold room).

## Command service
- Steps: generated → validated → permission → approval → prepared → compatibility → transmitted → acknowledged →
  observed → measured → reconciled. Each step is recorded on the command and in the audit trail.
- Adapter status:
  - OCPP: SANDBOX ENCODER.
  - SunSpec and Modbus: MOCK ENCODER.
  - Smart plug, OEM API, IR and BACnet: DESIGN ONLY, so the command fails safely.
  - PLC: NOT PERMITTED.
- Transport is simulation only. Acknowledgements are labelled SIMULATED. Observed, measured and reconciled are always
  "not observed / not measured / estimated only".
- Without the `send_commands` permission an approved action is **Scheduled** and nothing is sent.
- Communication failure: two retries after 30 s timeouts, then **Failed safely** with the usual operation kept.
- Withdrawing a permission, pausing automation or pressing emergency stop sets pending commands to **Manually
  overridden**.

## Consent
Eight permissions, each with a purpose, retention period, time of change, source and history:
- read meter
- read inverter
- read equipment
- generate recommendations
- share with utility or aggregator (off by default)
- schedule equipment
- send device commands (off)
- standing automation (off)

## Security note
The account header is demonstration scoping only (site isolation returns 403); it is **not** production
authentication.
