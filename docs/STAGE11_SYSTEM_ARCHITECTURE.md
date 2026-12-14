# Stage 11: system architecture (as built through 11B)

One configuration, one 15-minute clock (96 blocks, one representative periodic day), separate engines behind small interfaces. Engine 2 (the Stage 4A–4D feeder engine) remains the canonical residential and distribution simulation. The 251-home Engine 1 application stays a separate historical tool.

```
cities/reference_city.json  ──►  city.City (topology, validation)          ──►  sectors.build (assets)
cities/reference_city_reliability.json ──► grid_reliability.GridModel
                                            (component states, customer groups, sectionalisers, ties, backup)
           │
           ├─ congestion path (City PoC, unchanged):  city_opt.plan → execute → city_orch (node_metrics)
           │
           └─ reliability path (11B):
                 reliability_sim.ReliabilitySim.nofault(method)        (cached per method)
                 GridModel.restoration(scenario, expected loads)       → supply masks, events, proposals
                 dispatch_backup (DG; battery only if grid-forming + islanding switch declared)
                 sector execution with supply=mask (same pre-fault plans)
                 Engine 2 via city_adapter.run(..., supply={DT: mask})  (only when FDR-01 is affected)
                 reliability_metrics (records → SAIDI/SAIFI/CAIDI/CI/CHI/ENS, critical availability)
                 node_metrics on realised loads → congestion records (separate)
                 → results/stage11/reliability/<scenario>__<method>.json
                 tools/audit_reliability.py (independent recalculation) → results/stage11/audit/
```

## Interfaces added in 11B (all default-off)

| Interface | Where | Default | Guarantee |
|---|---|---|---|
| `supply` (bool[96] per transformer) | `feeder_opt.run_feeder_day` (`txs[i]["supply"]`), `chain_feeder(supply=)`, `simulate.run_day(supply=)`, `run_prototype.chain(supply=)`, `city_adapter.run(supply=)` | `None` | Bit-identical when absent, `None` or all-True (tests) |
| `simulate.physics_unsupplied` | new function | used only with `supply` | `physics()` is unchanged |
| `supply` (bool[96]) | `sectors.default_schedule`, `city_opt.execute`, `city_opt.unmanaged` | `None` | Identical when absent (tests) |
| Reliability configuration | `cities/reference_city_reliability.json` (separate file) | not loaded by the City PoC | City PoC configuration and results untouched |

## Not built yet (requires separate approval)

- **11C:** customer choice.
- **11D:** economic ledgers.
- **11E:** common event timeline, plus R5 and R7–R10.
- **11F:** seven-method comparison.
- **11G:** interactive dashboard.
- **11H:** red team.

The "event log" written in 11B is limited to the reliability sequence of each scenario. It is not the city-wide timeline.
