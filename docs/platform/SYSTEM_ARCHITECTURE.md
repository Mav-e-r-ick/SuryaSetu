# System architecture

Diagrams:

- `diagrams/architecture.svg`: components.
- `diagrams/dataflow.svg`: the data path.
- `diagrams/automation_state.svg`: the execution state machine.

## Layers

| Layer | Modules (`suryasetu/platform/`) | Notes |
|---|---|---|
| Interface | `web/platform/index.html`, `app.css`, `charts.js`, `app.js` | Single-page app with no framework and no external hosts. Labels on every simulated item. |
| API | `app.py` (FastAPI, port 8096) | Bearer sessions. Handlers for 403 / 422 / 409. About 45 routes. |
| Security | `security.py` | Users, roles, permissions, sessions, isolation, consent, pseudonyms, input validation. |
| Services | `service.py` | Dashboard, plan, scenarios, investments. Builds the site context from the database. |
| Domain | `balance.py`, `solar.py`, `forecasting.py`, `flexibility.py`, `scheduler.py`, `recommend.py`, `triggers.py`, `automation.py`, `aggregation.py`, `economics.py`, `scenarios.py`, `assets.py`, `quality.py` | Pure functions plus one stateful `Automation` class. |
| Integrations | `integrations.py` | Contract per integration type. Adapters are MOCK or PROTOCOL ENCODER. |
| Persistence | `db.py` | SQLite (26 tables, JSON columns). The path is set by `SURYASETU_PLATFORM_DB`, default `var/platform.db` (git-ignored). |
| Demonstration | `demo.py`, `seed.py` | DT-01 end-to-end run; personas and showcase sites. |
| Engine (unchanged) | `realdt.py`, `twin.py`, `simulate.py`, `forecast.py`, `thermal.py`, `mv.py`, `dlms.py`, `openadr.py`, `ocpp.py`, `gridfeeds.py` | Reused through imports only. |

## Key design decisions

1. **Wrap the engine; do not edit it.** The judge run stays reproducible, and the 613 engine tests keep guarding it.
2. **One MILP for every site type.** Device kinds (run, store, ev, thermal, battery, fixed) cover the residential,
   commercial and industrial templates. Settlement is modelled exactly inside the MILP: under net metering,
   per-ToD-zone positive and surplus variables. That keeps the optimiser's objective identical to the bill the customer
   pays.
3. **Safety is a pipeline, not a flag.** Each gate raises a typed `Gate` exception. The blocked step is recorded as
   `blocked_<step>`, and an audit entry is always written.
4. **Data classes travel with values.** MEASURED, MODELLED, ESTIMATED, ASSUMED, SIMULATED and MOCK appear in storage,
   API responses and the UI.
5. **Aggregates are public; household detail is local.** `results/platform/*.json` holds aggregates only. Per-home
   arrays go to `var/demo_households.json` (git-ignored). A public checkout rebuilds the database from
   `showcase_inputs.json` (public weather and a 150-home average).

## Deployment shape (target, not built)

Production would replace:

- SQLite with Postgres (the schema is portable);
- session tokens with the DISCOM's identity provider (OIDC);
- MOCK adapters with certified gateways (DLMS head-end or MDM API, OCPP central system, BACnet/Modbus edge, OpenADR VEN
  certification).

Device commands would go through an edge gateway with local safe rules (trigger GRD-4). This document claims no part
of that deployment.
