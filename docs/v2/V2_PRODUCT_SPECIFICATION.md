# SuryaSetu V2 product specification

Status: demonstrator (mode B). Every page carries provenance labels; nothing shown is live electricity data.
V2 extends the V1 platform demonstrator (`docs/platform/PRODUCT_SPECIFICATION.md`) without rebuilding it. Production
engines (`simulate.run_day`, `feeder.Network`, `feeder_opt.chain_feeder`, `thermal.day_cycle`, `realdt`, `mv.verify`,
`dlms`, `openadr`, `ocpp`, `gridfeeds`) are called, never modified.

## 1. What the product does

SuryaSetu turns interval-meter data, a weather forecast and a customer's equipment list into a next-day schedule that
moves flexible consumption into solar hours and out of the evening peak, asks the customer's permission, carries out
the approved actions through an eight-gate control chain, measures what really happened against a counterfactual, and
gives the distribution company (DISCOM) a consented, pseudonymous view by distribution transformer (DT) and feeder.

## 2. Users and surfaces

| Surface | Route / view | Who | New in V2 |
|---|---|---|---|
| Demo Studio | `/demo-studio` | anyone (no sign-in in demo mode) | yes |
| Customer: Tomorrow & recommendations | `plan` | residential, commercial, industrial | Tomorrow chart, full recommendation fields, modify time, no-action card |
| Customer: Automation & control | `automation` | same | visual eight-gate history |
| DISCOM: Network & feeders | `grid` | DISCOM operator | yes: hierarchy, risk ranking, multi-select compare, feeder F-2 head, what-if |
| DISCOM: report | `report` | DISCOM operator | auditable Markdown report with SHA-256 |
| Pricing calculator | `pricing` | DISCOM, admin | yes |
| SLDC information view | `sldc` | SLDC analyst | geography adds F-2 |
| Admin | `ami`, `keys`, `models`, `dq`, `support` | platform admin | yes |

## 3. Demo Studio

- Five roles: residential (Meena, 3 kWp), commercial (Orchid Arcade, 120 kWp + battery), industrial (Ganga Foods,
  500 kWp, cold chain), DISCOM (DT-01 + feeder F-2), SLDC (informational).
- Site controls (12): solar, weather, surprise on the day, demand, EV, battery, customer approval, tariff
  (`tod`, `flat`, `up_reported`), export compensation, automation mode (standing, one-time, recommendation-only,
  manual), communications (reliable, degraded, outage), evening override. Each one changes engine inputs
  (`suryasetu/platform/studio.py::_apply`); none rescales an output.
- DISCOM / SLDC controls (participation 25/50/100 %, strategy, feeder mode) select among **stored** full engine runs.
  Nothing is interpolated, because one run takes minutes.
- Timeline: 10 steps for sites, 9 for DISCOM, from the previous evening's forecast to the end-of-day aggregate.
  Controls: previous, next, play, pause, run complete, reset; click any step.
- Guided walkthrough text per step (toggle), system event log, charts revealed up to the current step, KPIs with
  their provenance class.
- Failure injection: cloudy day, solar dip and demand surge on the day, degraded or lost communications (no-ack,
  retries, release), customer override, half approval.

Measured studio results (17 Dec 2026, demo day 2020-06-19):

| Case | Planned saving | Measured saving | Evening cut | Executed / failed |
|---|---|---|---|---|
| Residential, defaults | ₹32.72 | ₹33.97 | 11.32 kWh | 4 / 0 |
| Residential: cloudy, both surprises, degraded comms, override, half approval | ₹21.50 | −₹1.25 | 0.00 kWh | 1 / 1 |
| Residential, manual mode | ₹21.50 | ₹0.00 | 0.00 kWh | 0 / 0 |
| Commercial, defaults | ₹1,420.87 | ₹1,420.87 | 75.07 kWh | 5 / 0 |
| Industrial, defaults | ₹5,036.58 | ₹3,765.25 | 454.47 kWh | 5 / 1 |
| Industrial, comms outage | – | – | – | 0 / all blocked at compatibility |
| DISCOM | DT-01 peak 105.3 kW, 2 intervals above 80 %; funnel 161 / 137 / 25.9 / 14.3 kWh; F-2 head 288.8 kW vs 265.2 kW | | | |

The stress case shows the product's honesty rule: a bad day is reported as a loss, not hidden.

## 4. Consumer experience

- **Tomorrow chart**: solar forecast P50 with P10–P90 band, demand with today's habits (strategy A), demand after
  optimisation (strategy E), grid import, grid export, battery (+ charge / − discharge).
- **Recommendation fields**: identified condition, supporting data, window, usual window, energy moved, evening cut,
  saving alone and within the plan, export given up (kWh and ₹), comfort / service impact, confidence with reason,
  risk, alternative, approval required. If nothing is worth ₹0.50 the customer sees "no change recommended".
- **Actions**: approve once, approve with standing permission (window may be overnight, e.g. 22:00 → 06:00; maximum
  runtime; days valid; condition; standing or assisted), reject, modify time (re-billed, must stay inside the
  device's own window), run (simulated), one-tap override, emergency stop, withdraw automation consent.
- **History**: every command shows the eight gates as coloured steps; red marks where it stopped and why.

## 5. DISCOM experience

- Hierarchy: DISCOM → circle → division → subdivision → feeder → DT. Feeder F-1 carries DT-01 (platform demo);
  feeder F-2 carries three DTs computed by the Stage 4A/4B feeder engine with a shared head limit.
- Risk ranking (project screening convention, not a standard): 0.40 × peak loading + 0.20 × intervals above 80 % +
  0.25 × hot-spot above 70 °C + 0.15 × forecast peak loading. Current ranking: F2-DT-02 (56, medium), DT-01 (56,
  medium), F2-DT-03 (32, low), F2-DT-01 (31, low).
- Feeder aggregation uses the **coincident** head series, never the sum of DT peaks. Sum of peaks is shown only to
  expose the diversity factor (1.037–1.048 on F-2).
- What-if head capacity re-checks the limit-blind strategies (baseline, independent) against any capacity.
- Event planner for any DT (F-1 and F-2), rebound, economics, OpenADR-shaped message (simulated).
- Auditable report: Markdown with provenance and SHA-256 content hash; generation is written to the audit log.

## 6. Integration (AMI / HES / MDMS)

Mode A (real) is not configured. Mode B ingests a labelled demonstration MDMS export, stores rows as SYNTHETIC with
processing history, and shows connector health. See `V2_AMI_HES_MDMS_INTEGRATION.md`.

## 7. Non-goals in this release

Real device control; live AMI; DISCOM data agreement; voltage / losses / reactive power; published prices;
production hosting. These are listed with owners in `V2_KNOWN_LIMITATIONS.md` and `V2_COMMERCIAL_PILOT_PLAN.md`.
