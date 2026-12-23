# SuryaSetu V3 architecture

One product server, `python -m suryasetu.v3` (port 8097), combines three layers without changing them:

```mermaid
flowchart LR
  subgraph UI["web/v3 (SuryaSetu design system)"]
    O[Operations] --- S[Simulation Studio] --- P[Flexibility Planner] --- I[Impact & Performance] --- R[Renewable & Market] --- C[Customer & Plant] --- E[Verification & Evidence]
  end
  subgraph V3["suryasetu/v3 (new)"]
    L[Equipment & process library] --> K[Facility cases]
    K --> M[(results/v3/cases.json)]
    FB[Forecast benchmark] --> FJ[(results/v3/forecast_benchmark.json)]
    SR[Source register] --- IR[Integration registry]
  end
  subgraph FS["Full-site backend (unchanged)"]
    J[Joint network LP, city map, impact, market, reliability]
  end
  subgraph PL["Platform API (V1/V2)"]
    SCH[Site MILP scheduler] --- AUT[8-gate simulated automation] --- NW[Network + feeder engine F-2] --- AMI[MDMS adapter, mode B]
  end
  K --> SCH
  UI --> V3 & FS & PL
```

| Layer | Path | Role |
|---|---|---|
| UI | `web/v3/` (`index.html`, `core.js`, `ops.js`, `sim.js`, `planner.js`, `impact.js`, `remarket.js`, `stage13.js`, `evidence.js`, `v3.js`, `app.css`, `logo.svg`) | Earlier SuryaSetu product site (same colours, charts, map) extended with V3 pages; `web/suryasetu` is kept unchanged |
| V3 API | `/api/v3/library`, `/sources`, `/cases`, `/case/{id}`, `POST /case/{id}/run`, `/forecast`, `/network`, `/integrations`, `/overview` | library, facility models, live re-planning, benchmark, network hierarchy, registries |
| Full-site | `/api/run`, `/api/runs`, `/api/impact`, `/api/re/*`, `/api/city/layout`, … | synthetic city network (SS-1) |
| Platform | `/api/auth/*`, `/api/sites/*`, `/api/studio/*`, `/api/network/*`, `/api/integrations/*`, … | customers, recommendations, permissions, simulated automation, DISCOM/SLDC, admin; signed-in UI at `/platform` |

Engine change in V3: `scheduler.compare` gained an optional `weights` argument passed through to `optimise` (default unchanged; all V1/V2 tests pass). No production-engine module was modified.

Network: SS-1 (full-site synthetic network: feeders PF-1..3, FDR-01, DTs, facilities, BESS) and SS-2 (demonstration network: F-1 with DT-01, F-2 with three DTs from the Stage 4A/4B feeder engine). Feeder loads are coincident sums. Integration path for a real deployment: meter → HES → MDMS → authorised interface (see V2 AMI document); every connector in the registry shows "demo adapter", "mock adapter", "historical file", "configured" or "not connected", never "connected".
