# Existing architecture (as found)

```
data/external (git-ignored: CEEW meters, NASA POWER, IEX DAM, Grid-India mix)
        │  realdata.py / realdt.py
        ▼
RealDT (84 real meters → 150 modelled homes on DT #4417)  ── scenario.py (+ scenarios/*.json)
        │
        ├── forecast.py  DTForecaster (LightGBM quantile, 96 blocks, P10/P50/P90)
        ├── twin.py      Device / Home / DayInputs        thermal.py  IEC 60076-7
        ├── optimiser.py rolling-horizon DT optimiser
        ├── simulate.py  run_day(mode = baseline | tariff | tariff_diverse | offline | static_guarded | suryasetu)
        ├── mv*.py       counterfactual and deployable-baseline M&V, policy
        └── economics.py + econ/*  unit economics, appraisal, emissions (CEA v21)
        │
        ├── feeder.py / feeder_opt.py      several DTs on one feeder (Stage 4A/4B)
        └── city*.py / sectors.py / grid_reliability.py / choice_sim.py   synthetic reference city (Stage 11)
        │
results/*.json  (batch outputs, judge run 2bdbb2a7df23e367)
        │
        ├── api.py           FastAPI DER API (read-mostly, single token)
        ├── web/suryasetu    product website (static, reads results)
        ├── web/fullsite     full-site demonstrator (FastAPI fullsite server)
        └── dashboard/       static HTML builds
Protocol encoders: dlms.py, openadr.py, ocpp.py, edge.py, lake.py, messages.py, gridfeeds.py, fleet.py
```

How the existing system works:

- **Batch, not transactional.** Each study is a script in `tools/` or `run_prototype.py` that reads data, runs the
  engine and writes results. The websites only display results.
- **Transformer-centric.** The unit of analysis is a distribution transformer with its homes. Device models are
  household appliance classes (AC, pump, geyser, inverter battery, EV).
- **Simulation-only control.** `simulate.py` applies the optimiser's set-points to simulated devices. The OpenADR,
  OCPP and DLMS modules produce real protocol messages, but nothing sends them to a device.
- **No identity.** There are no users, roles or tenants. `api.py` checks one `x-api-token` for household endpoints.

Strengths: reproducible runs, real data, physics-based models and strong tests.
Weaknesses for a product: no state, no users, residential only at the device level, and settlement and bills were
simplified.
