# Data model

Entity-relationship diagram: `diagrams/er.svg`. Schema source: `suryasetu/platform/db.py` (26 tables).

## Entities and why they exist

| Group | Tables | Purpose |
|---|---|---|
| Network | `organisations`, `network_units` (circle / division / subdivision), `feeders`, `transformers` | The DISCOM hierarchy down to the DT, with rating, power factor and operating threshold |
| Customers | `customers`, `customer_pii`, `tariffs` | Segment and tariff. PII is kept in its own table so that utility views never join it. |
| Sites and equipment | `sites`, `meters`, `assets`, `connectors` | Connection, contract demand and solar status. Equipment parameters as JSON, with a data class for each field. Criticality, controller, status. Integration health. |
| Time series | `measurements`, `weather`, `forecasts` | Long format with `quantity`, `unit`, `tz`, `source`, `quality` flag and `data_class` |
| Decisions | `recommendations`, `approvals`, `automation_rules`, `control_commands` | The full chain from proposal to execution, with status constraints |
| Utility | `flex_events`, `mv_records`, `transactions` | Events, verified results, bills and rewards (each with a `verified` flag) |
| Trust | `consents`, `users`, `sessions`, `audit_log`, `settings` | Purpose-based consent, roles, hashed session tokens, append-only audit, per-install secrets |

## Status vocabularies (enforced by CHECK constraints)

- `recommendations.status`: proposed, approved, rejected, expired, scheduled, executed, failed, overridden, infeasible.
- `automation_rules.status`: active, expired, revoked, suspended.
- `control_commands.execution_mode`: simulation, hil, live. **`live` is never written by this build.**
- `connectors.mode`: mock, live. **Only `mock` is written.**
- `meters.kind`: consumer, dt, feeder, submeter.

## Quality and data-class flags

| Flag (`quality`) | Meaning |
|---|---|
| GOOD | Passed every check |
| ESTIMATED | Filled by linear interpolation (gap ≤ 4 intervals) |
| MISSING | Gap too long; left empty |
| SUSPECT | Kept but flagged (isolated spike, stuck value) |
| REJECTED | Impossible value (negative consumption, above the physical limit). The flag stays even when the value column carries an estimate. |

| Data class | Meaning |
|---|---|
| MEASURED | Real data: CEEW meters, NASA POWER weather, IEX prices |
| USER_ENTERED | Typed by the customer |
| ESTIMATED | Template default or an aggregate stand-in (Meena's history = the average of 150 modelled homes) |
| MODELLED | Engine output (PV from irradiance, schedules, DT profiles) |
| ASSUMED | Parameter without a measured source (tariffs, costs, incentives) |
| SIMULATED | Device execution, delivery |
| MOCK | Integration adapter without a live endpoint |
