# SuryaSetu with Surya300: architecture and components

```mermaid
flowchart LR
  subgraph PKG["Surya300 package (read-only, SURYASETU_DATA_ROOT)"]
    DB[("S300-28-balanced/<br/>suryasetu.duckdb")]
    PQ[("Parquet: meter_intervals,<br/>node_intervals, …")]
    BAT["batch-all / batch-SITE-300<br/>(stored comparisons)"]
    ANN[("S300-365-balanced<br/>27 Parquet parts")]
    MAN["manifest.json · config.json<br/>validation.json · checks.json"]
  end
  subgraph APP["suryasetu/s300 (new)"]
    PRV["provider.py<br/>Surya300Provider · LegacyProvider<br/>read-only DuckDB, cursor per thread,<br/>cached masters, SHA-256 integrity"]
    ENG["engine.py<br/>package method: schedule · storage ·<br/>coincident aggregation + losses ·<br/>plant balance · economics"]
    SVC["service.py<br/>run identity, active run, views:<br/>portfolio, site, node, VB, DISCOM,<br/>SLDC, plant, accounts"]
    DAY["dayahead.py<br/>replay | day-ahead scenario"]
    BT["batch.py<br/>stored vs live batches"]
    API["api.py  /api/s300/*"]
  end
  subgraph V3["Existing product (unchanged engines)"]
    SRV["suryasetu/v3/server.py<br/>(mounts /api/s300 + legacy routes)"]
    LEG["Final full-site, platform API,<br/>V3 facility cases, V3.2 integrated run"]
  end
  subgraph UI["web/v3"]
    S3["s300.js: Surya Nagar 300 pages<br/>(network selector default)"]
    OLD["core.js · v3.js · v32.js · …<br/>earlier networks (selector)"]
  end
  DB --> PRV; PQ --> PRV; BAT --> PRV; ANN --> PRV; MAN --> PRV
  PRV --> ENG --> SVC --> API
  PRV --> DAY --> API
  ENG --> BT --> API
  API --> SRV --> S3
  LEG --> SRV --> OLD
```

## Data flow for one run

1. `POST /api/s300/run {mode, scenario, plant, opt_out, unavailable, overrides, finance}` validates the inputs and derives the run ID: `S300R-reference` for the default inputs, otherwise `S300R-<hash of inputs>`.
2. `engine.execute` recomputes 300 sites × 2,688 intervals with the package's documented method. This takes about 1.8 s; the first call also loads 8 input arrays of about 52 MB.
3. The same `Run` object feeds every view:

   ```
   site plan → bank (virtual battery) → feeder → station → GRID-001 → DISCOM account → SLDC aggregate
             → stakeholder accounts → batch
   ```

   Every response carries `run_id`, and the UI passes `run=<id>` on every call.
4. Runs are cached (the last 3 in memory) and recorded in `var/s300/runs/*.json`. The active run is stored in `var/s300/active.json`, and runs are recomputed deterministically on demand.

## Provider switch

| Setting | Effect |
|---|---|
| `SURYASETU_PROVIDER=surya300` (default) | The product opens on Surya Nagar 300. |
| `SURYASETU_PROVIDER=legacy` | The product opens on the earlier networks. |
| Header "Network" selector | Switches network at any time. |

The Final full-site network, the V3.2 SS-A network and the cement case are untouched and remain available through the selector.

If the Surya300 package is missing or incomplete:

- the status endpoint and header chip say so;
- the Surya300 pages show the reason;
- no legacy number is substituted.

## Engine positioning

- **What it is.** Discrete greedy site scheduling with network checks after aggregation.
- **What it is not.** It is not a global multi-site optimum, and the product never presents it as one.
- **Path to network-aware optimisation:**
  1. Feed bank and feeder headroom per interval (already computed in `Run.node`) back as constraints into the start-time choice.
  2. Replace the per-site greedy choice with a joint assignment, for example a MILP over the 5 candidate starts × sites per day, with coincident bank and feeder capacity rows.
  3. Keep the package method as the reproducible baseline and report both.
