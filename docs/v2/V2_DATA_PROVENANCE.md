# Data provenance (V2)

Every number the product shows carries a class. V2 adds the nine classes the brief requires and keeps the three V1
process classes. Catalogue: `GET /api/provenance`; code: `suryasetu/platform/provenance.py`.

| Class | Meaning | Examples in this repo |
|---|---|---|
| REAL_MEASURED | interval data from a real meter or device | 84 CEEW 2020 smart meters; a customer's own upload |
| REAL_PUBLIC_AGGREGATE | published aggregate statistics | IEX DAM hourly means; CEA CO₂ baseline v21 |
| REAL_WEATHER | historical observations / reanalysis | Mathura 2020 irradiance and temperature |
| WEATHER_FORECAST | weather used as a forecast | persistence of yesterday's observed weather |
| MODELLED_PHYSICAL | physics model output | PV from irradiance; thermal RC; IEC 60076-7 hot-spot; MILP schedules |
| MODELLED_STATISTICAL | statistical forecasts | demand baselines; quantile bands |
| SCALED_REAL | real data re-used or scaled | 150 DT-01 homes built from 84 meters; F-2 homes repeated from the same meters |
| SYNTHETIC | generated for the demonstration | C&I equipment histories; injected surprises; mode B MDMS file |
| ASSUMED | parameter without a measured source | illustrative tariffs, costs, incentives, behaviour script |
| SIMULATED | outcome of a simulated process | device execution; delivery; the studio's "actual" day |
| MOCK | adapter with the real contract but no live endpoint | OCPP, inverter API, BMS, OpenADR, MDMS mode B |
| REPORTED | from a published secondary source, not verified against the primary order | UP tariffs from PVVNL notice and press |

## Rules enforced in code or tests

1. Simulated values are never labelled as live: the banner says "DEMO ENVIRONMENT" on every page and `/api/health`
   returns `integration_mode`.
2. Missing real data is never silently filled with synthetic readings: gaps up to one hour may be interpolated and are
   flagged ESTIMATED; longer gaps stay MISSING and forecasts fall back with low confidence.
3. Mode B ingested rows are stored as SYNTHETIC even though they pass the real pipeline.
4. DT-01 households are described as modelled from 84 real meters, never as 150 measured consumers.
5. IEX 15-minute curves stay internal; only hourly means are published. Household-level CEEW-derived data stays in
   `var/` (git-ignored).
6. CO₂ is reported only from a net energy change with a stated factor; a pure time shift claims no avoided
   generation.

## Processing history

Rows ingested through the MDMS adapter carry `processing`, the ordered list of steps applied, so an auditor can see
what was converted, flagged or estimated.
