"""
SuryaSetu platform layer: the product around the existing engine.

The engine (suryasetu/*.py: realdt, twin, optimiser, simulate, thermal, mv, dlms, openadr, ocpp, edge, consent, lake)
is reused unchanged. This package adds what a product needs on top of it:

    db            multi-tenant data model (SQLite): organisations, DISCOM hierarchy, feeders, transformers, customers,
                  sites, meters, assets, tariffs, measurements, forecasts, recommendations, approvals, automation
                  rules, commands, flexibility events, M&V records, transactions, consents, users, audit log
    security      accounts, roles, permissions, customer / organisation isolation, consent checks, audit
    quality       time-series data-quality checks (missing, duplicated, out-of-order, impossible, resets, spikes, drift)
    balance       energy balance and settlement (net metering, net billing, gross metering) and bills
    tariffs       state / category tariff configuration (config/tariffs.json)
    solar         PV physics (solar position, plane-of-array transposition, temperature derate)
    forecasting   next-day solar and demand forecasts with chronological validation and uncertainty bands
    assets        equipment templates for residential, commercial and industrial sites
    scheduler     cost-aware MILP scheduler for one site (strategies A-E, rebound-peak penalty, hard vs soft)
    flexibility   theoretical / controllable / approved flexibility inventory
    triggers      configurable trigger engine with hysteresis, priority and permission requirements
    automation    eight-step safe execution pipeline, control modes, standing permissions, emergency stop
    integrations  connector contracts and labelled MOCK adapters (DLMS, inverter, BMS, OCPP, Modbus, OpenADR, weather)
    aggregation   transformer / feeder aggregation, uncertainty propagation, DISCOM and SLDC reports
    economics     consumer bills and investments (NPV, IRR, payback, sensitivity), DISCOM economics (low/base/high)
    scenarios     the scenario matrix (solar, demand, grid, behaviour, economic)
    demo          the reproducible end-to-end demonstration (one DT, 150 modelled households from 84 real meters)
    app           FastAPI application and the persona web interface (web/platform/)

Evidence labels used everywhere: MEASURED, ESTIMATED, USER_ENTERED, MODELLED, ASSUMED, SIMULATED, MOCK.
"""

LABELS = ("MEASURED", "ESTIMATED", "USER_ENTERED", "MODELLED", "ASSUMED", "SIMULATED", "MOCK", "NOT_COMPUTED")
